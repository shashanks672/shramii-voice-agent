"""Run from the project root with python -m agent --help."""
import argparse
import json
import sys
from pathlib import Path
from .detail import OllamaChat, ROOT
from .graph import MENU, ASK
from .plan import plan, simulate, case_results, audit
from .storage import blocked_visits, documents, persist, sync
from .traces import examples


def dump(data):
    return json.dumps(data, ensure_ascii=False, indent=2)


def write(folder, name, data):
    folder.mkdir(exist_ok=True, parents=True)
    (folder / name).write_text(dump(data) + "\n", encoding="utf8")


def show(batch):
    print("REPAIR VISITS  / ", batch["date"], " IST")
    for t, slot, vid, name, status, _ in batch["schedule"]:
        print(f"{batch['technicians'][t]:<8} {slot}:00   {vid}   {name:<10} {status}")
    print(f"{len(batch['schedule'])} dispatches  /  {len(batch['holds'])} held")
    print("\nCALL LOG")
    for c in batch["calls"]:
        d = c["decision"]
        print(f"{c['visit']}  {d['code']:<14}  {d['reason']}")


def main():
    parser = argparse.ArgumentParser(description="Repair visit simulator. Use fictional replies only.")
    parser.add_argument("command", choices=["day", "call", "cases", "sync", "traces", "web"])
    parser.add_argument("--db", action="store_true", help="Persist day and isolated cases in PostgreSQL + MongoDB")
    parser.add_argument("--ollama", action="store_true", help="Use local qwen2.5:3b for day, call or web")
    parser.add_argument("--share", action="store_true", help="Upload and publicly share only the two trace fixtures")
    parser.add_argument("--out", type=Path, default=ROOT / "runtime")
    parser.add_argument("--key", help="1, 2, 3, wrong key or 'none' for no answer")
    parser.add_argument("--reply", help="Fictional customer reply")
    args = parser.parse_args()
    if args.share and args.command != "traces":
        parser.error("--share is only valid for traces")
    if args.db and args.command != "day":
        parser.error("--db is only valid for day")
    model = OllamaChat() if args.ollama else None
    if args.command == "call":
        key = args.key
        if key is None:
            print(MENU)
            key = input("Key (Enter = no answer): ").strip()
        key = None if key in ("none", "") else key
        reply = args.reply
        if reply is None and key in ("1", "3"):
            print(ASK)
            reply = input("Reply: ")
        print(dump(audit(simulate(key, reply or "", model))))
    elif args.command == "traces":
        examples(args.out, args.share)
        print("Wrote two trace trees to", args.out)
    elif args.command == "sync":
        print(dump(sync()))
    elif args.command == "web":
        from .web import serve
        serve(model)
    elif args.command == "cases":
        cases = case_results()
        write(args.out, "cases.json", cases)
        for c in cases:
            print(f"{c['case']}  {c['decision']['code']:<16} {'PASS' if c['passed'] else 'FAIL'}")
        if not all(c["passed"] for c in cases):
            sys.exit(1)
    else:
        batch = plan(model, blocked_visits() if args.db else ())
        cases = case_results()
        write(args.out, "day.json", batch)
        write(args.out, "documents.json", list(documents(batch, cases, "preview")))
        show(batch)
        if args.db:
            run = persist(batch, cases)
            print("PostgreSQL committed. Batch", run)
            try:
                evidence = sync(run)
            except Exception:
                print("PostgreSQL saved. Fix MongoDB, then run python -m agent sync.", file=sys.stderr)
                raise
            write(args.out, "database.json", evidence)
            print(dump(evidence))


if __name__ == "__main__":
    main()
