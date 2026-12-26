"""Capture real LangGraph runs locally or publish the same two mock fixtures to LangSmith."""
import json
import os
import time
from getpass import getpass
from pathlib import Path
from uuid import uuid4

from langchain_core.exceptions import OutputParserException
from langchain_core.language_models.fake_chat_models import FakeListChatModel
from langchain_core.tracers.run_collector import RunCollectorCallbackHandler
from langchain_core.tracers.langchain import LangChainTracer, wait_for_all_tracers
from langsmith import Client, tracing_context

from .plan import DAY, initial, build_graph


def summary(run):
    # Keep mock inputs and the root result. Exclude internal metadata and absolute file paths.
    item = {"name": run.name, "id": str(run.id), "type": run.run_type,
            "start": run.start_time.isoformat(), "end": run.end_time.isoformat(),
            "error": run.error.splitlines()[0][:140] if run.error else None,
            "children": [summary(c) for c in run.child_runs]}
    return item


def examples(directory: Path, publish=False):
    directory.mkdir(parents=True, exist_ok=True)
    client = None
    if publish:
        key = os.getenv("LANGSMITH_API_KEY") or getpass("LangSmith API key (hidden, used once): ").strip()
        if not key:
            raise SystemExit("A LangSmith key is needed for hosted links.")
        client = Client(api_key=key)
    links = {}
    for failure in (False, True):
        label = "failed" if failure else "success"
        model = FakeListChatModel(responses=["malformed response"]) if failure else None
        graph = build_graph(model)
        state = initial(DAY["visits"][1], [])
        run_id = uuid4()
        collector = RunCollectorCallbackHandler()
        callbacks = [collector]
        if client:
            callbacks.append(LangChainTracer(client=client, project_name="repair-visit-demo"))
        config = {"callbacks": callbacks, "run_id": run_id, "run_name": f"repair-{label}"}
        output = None
        # No background uploads for the default, offline command.
        with tracing_context(enabled=publish, client=client, project_name="repair-visit-demo"):
            try:
                output = graph.invoke(state, config)
            except OutputParserException:
                if not failure:
                    raise
        root = next(r for r in collector.traced_runs if str(r.id) == str(run_id))
        if bool(root.error) != failure or (not failure and output["decision"]["code"] != "confirmed"):
            raise RuntimeError("Trace did not match the intended outcome.")
        record = dict(capture="Local LangSmith run tree via LangChain callbacks", inputs=state,
                      outputs=output, run=summary(root))
        (directory / f"trace-{label}.json").write_text(json.dumps(record, ensure_ascii=False, indent=2))
        if client:
            wait_for_all_tracers()
            client.flush()
            for attempt in range(12):
                try:
                    remote = client.read_run(run_id)
                    if remote.end_time and bool(remote.error) == failure:
                        break
                except Exception:
                    if attempt == 11:
                        raise
                time.sleep(2)
            else:
                raise RuntimeError("Hosted run incomplete. Check the LangSmith project.")
            links[label] = client.share_run(run_id)
            (directory / "links.json").write_text(json.dumps(links, indent=2))
            print(label, links[label])
    return links
