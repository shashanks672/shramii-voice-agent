import io
import json
from unittest.mock import patch

import pytest
from langchain_core.language_models.fake_chat_models import FakeListChatModel
from agent.detail import ROOT, Fields, OllamaChat, extract, rules
from agent.plan import DAY, CASES, plan, simulate
from agent.traces import examples


@pytest.mark.parametrize("key,text,expected", CASES)
def test_assignment(key, text, expected):
    r = simulate(key, text)
    assert r["decision"]["code"] == expected
    assert r["decision"]["action"] != "book"
    assert r["key"] == key and r["reply"] == text
    assert ("ticket" in r) == (expected not in {"invalid_key", "no_answer"})
    if expected == "urgent":
        assert r["ticket"]["priority"] == "urgent"
    if expected == "opt_out":
        assert r["decision"]["suppress"] and not r["ticket"]["phone_allowed"]
    if expected == "unknown_faq":
        assert r["faq"]["source"] is None and "₹" not in r["faq"]["answer"]


def test_english_and_hindi_and_faq():
    batch = plan()
    hi, en = batch["calls"][:2]
    assert hi["fields"]["landmark"] == "मंदिर" and hi["fields"]["slot"] == "09"
    assert en["fields"]["landmark"] == "City Park"
    assert en["faq"]["source"] == "fee" and "₹249" in en["faq"]["answer"]
    assert simulate("1", "जाँच शुल्क कितना है?")["faq"]["source"] == "fee"


def test_unique_roster_and_waitlist():
    b = plan()
    all_rows = b["schedule"] + b["holds"]
    assert len(set((r[0],r[1]) for r in all_rows)) == len(all_rows) == 11
    assert len({r[2] for r in all_rows}) == len(all_rows)
    assert [w["visit"] for w in b["waiting"] if w["assigned"]] == ["W01","W02","W03"]
    assert {r[2] for r in b["holds"]} == {"V06","V07","V08"}
    assert [r[:3] for r in b["schedule"] if r[2] == "V04"] == [["T1","14","V04"]]
    assert b["calls"][4]["path"] == ["calling", "decision"]


def test_block_before_dial():
    call = plan(blocked={"V01"})["calls"][0]
    assert call["decision"]["suppress"] and call["key"] is None
    assert all(msg["speaker"] == "system" for msg in call["transcript"])


@pytest.mark.parametrize("text,code", [
    ("Fridge leaks, near Lake, 11 am or 4 pm", "unclear_time"),
    ("AC leaks, 11 am", "incomplete"),
    ("फोन मत करो", "opt_out"),
    ("घर पर नहीं रहूंगा", "away"),
    ("ओवन से जलने की गंध आ रही है", "urgent"),
    ("What is the inspection fee and total repair cost?", "unknown_faq"),
    ("Do you offer a warranty?", "unknown_faq"),
    ("Washer leaks, near North Gate, 11 am", "confirmed"),
])
def test_other_cases(text, code):
    assert simulate("1", text)["decision"]["code"] == code


def test_model_cannot_override_hazard_or_invent_data():
    fake = Fields(problem="made up", landmark="made up", slot="11", intent="visit",
                  urgent=False, question=None)
    fields = extract("Burning smell, maybe", FakeListChatModel(responses=[fake.model_dump_json()]))
    assert fields.urgent and fields.slot is None and fields.landmark is None


def test_chat_adapter_with_stubbed_http_response():
    text = "Washer leaks, near City Park, 11 am"
    response = {"message": {"content": rules(text).model_dump_json()}}
    with patch("agent.detail.urlopen", return_value=io.BytesIO(json.dumps(response).encode())) as http:
        result = simulate("1", text, OllamaChat())
        body = json.loads(http.call_args.args[0].data)
    assert "properties" in body["format"] and body["messages"][-1]["content"] == text
    assert result["decision"]["code"] == "confirmed"


def test_run_trees(tmp_path):
    examples(tmp_path)
    good, bad = [json.loads((tmp_path / f"trace-{name}.json").read_text()) for name in ("success","failed")]
    assert good["outputs"]["decision"]["code"] == "confirmed"
    assert any(n["name"] == "detail" for n in good["run"]["children"])
    assert "OutputParserException" in bad["run"]["error"] and bad["outputs"] is None


def test_training_examples():
    rows = (ROOT/"data/training.jsonl").read_text().splitlines()
    assert len(rows) == 10
    for line in rows:
        sample = json.loads(line)
        assert Fields.model_validate(sample["output"]) == rules(sample["input"])


def test_public_trace_transport_with_stub_client(tmp_path):
    from unittest.mock import Mock
    client = Mock()
    client.read_run.side_effect = [Mock(error=None, end_time=True), Mock(error="parse", end_time=True)]
    client.share_run.return_value = "stub"
    with patch("agent.traces.Client", return_value=client), patch("agent.traces.getpass", return_value="test"):
        examples(tmp_path, True)
    posted = {str(c.kwargs.get("id")) for c in client.create_run.call_args_list}
    shared = {str(c.args[0]) for c in client.share_run.call_args_list}
    assert len(shared) == 2 and shared.issubset(posted)
    assert client.update_run.call_count >= 2


def test_web_handler_and_input_bounds():
    from agent.web import process
    assert process({"key": "2"})["decision"]["code"] == "cancelled"
    assert process({"key": None})["decision"]["code"] == "no_answer"
    with pytest.raises(ValueError):
        process({"key": "3", "reply": "a" * 501})


def test_ollama_error_holds_and_hands_off():
    with patch("agent.detail.urlopen", side_effect=TimeoutError):
        record = simulate("1", "Washer leaks, near Park, 11 am", OllamaChat())
    assert record["decision"]["code"] == "unclear"
    assert "ticket" in record and record["decision"]["action"] == "reserve"


def test_grounded_answer_rejects_model_price():
    from agent.detail import grounded_reply
    response = {"message": {"content": json.dumps({"answer": "The price is ₹999."})}}
    with patch("agent.detail.urlopen", return_value=io.BytesIO(json.dumps(response).encode())):
        answer = grounded_reply("What is the inspection fee?",False,OllamaChat())
    assert "₹249" in answer["answer"] and "999" not in answer["answer"]
