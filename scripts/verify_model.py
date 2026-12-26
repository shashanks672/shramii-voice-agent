"""Opt-in end-to-end model check. Start Ollama and pull qwen2.5:3b first."""
import json
from agent.detail import OllamaChat, PROMPT, PARSER
from agent.plan import DAY, audit, simulate


def main():
    model = OllamaChat()
    reply = DAY["visits"][1][-1].replace("9 am", "11 am")
    # Run the raw chain separately, so an unavailable model cannot pass via fallback.
    raw = (PROMPT | model | PARSER).invoke({"reply": reply})
    print("Qwen output", raw.model_dump_json())
    assert raw.problem and raw.landmark
    confirmed = audit(simulate("1", reply, model))
    assert confirmed["decision"]["code"] == "confirmed"
    assert confirmed["faq"]["source"] == "fee" and "₹249" in confirmed["faq"]["answer"]
    hazard = audit(simulate("1", "ओवन से जलने की गंध आ रही है।", model))
    assert hazard["ticket"]["priority"] == "urgent"
    print(json.dumps({"english": confirmed, "hindi": hazard}, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
