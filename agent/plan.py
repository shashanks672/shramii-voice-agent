"""Batch orchestration. All fixture names, IDs and replies are fictional."""
import json
from datetime import datetime, timedelta
from zoneinfo import ZoneInfo
from .detail import ROOT, SLOTS
from .graph import build_graph

DAY = json.loads((ROOT / "data/day.json").read_text(encoding="utf8"))
CASES = json.loads((ROOT / "data/cases.json").read_text(encoding="utf8"))


def tomorrow():
    return str(datetime.now(ZoneInfo("Asia/Kolkata")).date() + timedelta(days=1))


def initial(row, available, blocked=False):
    vid, _, tech, slot, key, reply = row
    return dict(visit=vid, original=[tech, slot], key=None if blocked else key,
                reply="" if blocked else reply, available=available, blocked=blocked)


def simulate(key, reply, model=None):
    """Independent call against V04's original roster. All three 09:00 slots are full."""
    taken = {(r[2], r[3]) for r in DAY["visits"]}
    available = [[t, s] for t in DAY["technicians"] for s in SLOTS if (t, s) not in taken]
    row = DAY["visits"][3][:4] + [key, reply]
    return build_graph(model).invoke(initial(row, available))


def audit(state):
    return {k: v for k, v in state.items() if k != "available"}


def plan(model=None, blocked=(), day=None):
    graph = build_graph(model)
    visits, team = DAY["visits"], DAY["technicians"]
    occupied = {(r[2], r[3]): r[0] for r in visits}
    if len(occupied) != len(visits):
        raise ValueError("Duplicate seed reservation")
    roster, records, vacancies = [], {}, []

    # Process explicit cancellations first. Hold unanswered calls and unprocessed visits.
    for row in sorted(visits, key=lambda r: r[4] != "2"):
        vid, name, tech, slot, _, _ = row
        available = [[t, s] for t in team for s in SLOTS if (t, s) not in occupied]
        event = graph.invoke(initial(row, available, vid in blocked),
                             {"run_name": "repair_" + vid})
        records[vid] = audit(event)
        d = event["decision"]
        if d["action"] == "release" or d["code"] == "rescheduled":
            del occupied[tech, slot]
            vacancies.append((tech, slot))
        if d["action"] == "book":
            target = tuple(d["target"])
            if occupied.get(target) not in (None, vid):
                raise ValueError("Occupied target")
            occupied[target] = vid
            roster.append([*target, vid, name, d["code"], d["reason"]])

    # These four mock customers have already accepted their one specific standby time.
    standby = []
    for wid, name, requested, problem, landmark in DAY["waiting"]:
        match = next((p for p in sorted(set(vacancies)) if p[1] == requested and p not in occupied), None)
        why = "No released slot matches the requested time."
        if match:
            occupied[match] = wid
            why = "First compatible standby customer for this released slot."
            roster.append([*match, wid, name, "standby", why])
        standby.append({"visit": wid, "name": name, "slot": requested, "problem": problem,
                        "landmark": landmark, "assigned": bool(match), "reason": why})
    return dict(date=day or tomorrow(), technicians=team, schedule=sorted(roster),
                calls=[records[k] for k in sorted(records)], waiting=standby,
                holds=[[t, s, v] for (t, s), v in sorted(occupied.items())
                       if v in records and records[v]["decision"]["action"] == "reserve"])


def case_results():
    out = []
    for i, (key, text, expected) in enumerate(CASES, start=1):
        result = audit(simulate(key, text))
        out.append(dict(case=i, expected=expected, passed=result["decision"]["code"] == expected, **result))
    return out
