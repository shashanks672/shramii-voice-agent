"""One LangGraph invocation per customer. Only the scheduler mutates the roster."""
import re
from typing import TypedDict

from langgraph.graph import END, START, StateGraph
from langchain_core.runnables import RunnableLambda

from .detail import extract, grounded_reply, rules, SLOTS

MENU = "Press 1 to confirm tomorrow’s visit, 2 to cancel, 3 to reschedule."
ASK = ("What is the appliance problem, a nearby landmark and your preferred time "
       "(9 am, 11 am, 2 pm or 4 pm)? You can reply in Hindi or English.")
ACK = {"1": "Thanks for confirming. Let’s check the details.",
       "2": "Your visit is cancelled. Thank you for letting us know.",
       "3": "Let’s check another time for tomorrow."}


class State(TypedDict, total=False):
    visit: str
    original: list[str]  # technician, time
    key: str | None
    reply: str
    blocked: bool
    available: list[list[str]]
    transcript: list[dict]
    fields: dict | None
    faq: dict | None
    decision: dict
    ticket: dict
    path: list[str]


def line(who, text):
    return {"speaker": who, "text": text}


def call(s):
    if s.get("blocked"):
        return {"transcript": [line("system", "Suppressed before dial.")], "path": ["calling"]}
    key = s["key"]
    log = [line("agent", MENU)]
    if key is None:
        log.append(line("system", "No answer."))
    else:
        log += [line("customer", key), line("agent", ACK.get(key, "Invalid key. Please choose 1, 2 or 3."))]
        if key in ("1", "3"):
            log.append(line("agent", ASK))
        if s["reply"]:
            log.append(line("customer", s["reply"]))
    return {"transcript": log, "path": ["calling"]}


def after_call(s):
    if not s.get("blocked") and s["key"] is not None and (s["key"] in ("1", "3") or s["reply"]):
        return "detail"
    return "decision"


def details(s, model):
    fields = extract(s["reply"], model)
    log = list(s["transcript"])
    answer = None
    if fields.question and fields.intent != "opt_out" and not fields.urgent:
        hindi = bool(re.search("[\u0900-\u097f]", s["reply"]))
        answer = RunnableLambda(lambda q: grounded_reply(q, hindi, model),
                                name="faq_retrieval").invoke(fields.question)
        log.append(line("agent", answer["answer"]))
    return {"fields": fields.model_dump(), "faq": answer, "transcript": log,
            "path": s["path"] + ["detail"]}


def choose(s):
    """reserve = keep original capacity, never dispatch. release = reusable vacancy."""
    def outcome(code, reason, action="reserve", human=True, target=None):
        return dict(code=code, reason=reason, action=action, human=human, target=target,
                    suppress=suppress)

    f = s.get("fields") or {}
    key = s["key"]
    suppress = bool(s.get("blocked") or f.get("intent") == "opt_out" or
                    (key is not None and rules(key).intent == "opt_out"))
    if f.get("urgent") or (key and rules(key).urgent):
        return outcome("urgent", "Potential hazard. Escalate immediately and pause dispatch.")
    if suppress:
        return outcome("opt_out", "Stop calls. Review the existing booking without phoning.")
    if key is None:
        return outcome("no_answer", "No answer. Hold the booking for a limited retry.", human=False)
    if key == "2" or f.get("intent") == "cancel":
        return outcome("cancelled", "Customer cancelled. Release the slot.", "release", False)
    if key not in ("1", "3"):
        return outcome("invalid_key", "Invalid key. Keep the booking for one retry.", human=False)
    if f["intent"] == "away":
        return outcome("away", "Customer will be away. Release tomorrow’s slot and arrange a new date.", "release")
    if s.get("faq") and not s["faq"]["source"]:
        return outcome("unknown_faq", "No verified answer. Send the question to a person.")
    if f["intent"] == "unclear":
        return outcome("unclear", "Could not safely interpret the reply. Request human review.")
    if f["slot"] not in SLOTS:
        return outcome("unclear_time", "No single definite time. Ask a person to clarify.")
    if not (f["problem"] and f["landmark"]):
        return outcome("incomplete", "Missing problem or landmark. Verify details before dispatch.")
    if f["slot"] == s["original"][1]:
        if key == "3":
            return outcome("same_slot", "Reschedule request repeats the original time. Clarify the change.")
        return outcome("confirmed", "Details complete. Keep the requested time.", "book", False, s["original"])
    choices = [pair for pair in s["available"] if pair[1] == f["slot"]]
    if not choices:
        return outcome("slot_full", "All three technicians are busy. Hold the original slot for review.")
    chosen = min(choices, key=lambda pair: pair[0] != s["original"][0])
    return outcome("rescheduled", "Requested time is open. Release the previous slot.", "book", False, chosen)


def decide(s):
    result = choose(s)
    log = list(s["transcript"])
    code = result["code"]
    answer = None
    if code in ("confirmed", "rescheduled"):
        answer = f"Your visit is {code} for tomorrow at {result['target'][1]}:00 IST."
    elif code == "cancelled" and s["key"] != "2":
        answer = ACK["2"]
    elif code == "urgent":
        answer = "This needs urgent human attention. I am escalating it now."
    elif code == "opt_out":
        answer = "We will stop calling you."
    elif code == "slot_full":
        answer = "That time is full. Our team will help you choose another time."
    elif code == "away":
        answer = "We won't send a technician tomorrow. Our team will help arrange a new day."
    elif result["human"] and code != "unknown_faq":
        answer = "A team member will clarify the details before a visit."
    if answer and not s.get("blocked"):
        log.append(line("agent", answer))
    return {"decision": result, "transcript": log, "path": s["path"] + ["decision"]}


def handoff(s):
    d = s["decision"]
    return {"ticket": {"visit": s["visit"], "priority": "urgent" if d["code"] == "urgent" else "normal",
                       "phone_allowed": not d["suppress"], "reason": d["reason"], "status": "open"},
            "path": s["path"] + ["human"]}


def build_graph(model=None):
    builder = StateGraph(State)
    builder.add_node("calling", call)
    builder.add_node("detail", lambda state: details(state, model))
    builder.add_node("decision", decide)
    builder.add_node("human", handoff)
    builder.add_edge(START, "calling")
    builder.add_conditional_edges("calling", after_call, ["detail", "decision"])
    builder.add_edge("detail", "decision")
    builder.add_conditional_edges("decision", lambda s: "human" if s["decision"]["human"] else END,
                                  ["human", END])
    builder.add_edge("human", END)
    return builder.compile()
