import os
from unittest.mock import Mock
import pytest
from agent.plan import plan, case_results
from agent.storage import deliver, connect, persist, sync, documents


def test_mongo_outbox_retry():
    pg, collection = Mock(), Mock()
    pg.execute.return_value.fetchall.return_value = [("e", {"_id": "e"})]
    collection.replace_one.side_effect = [TimeoutError, None]
    with pytest.raises(TimeoutError):
        deliver(pg, collection)
    assert pg.execute.call_count == 1
    deliver(pg, collection)
    assert collection.replace_one.call_args_list[0] == collection.replace_one.call_args_list[1]
    assert "DELETE FROM outbox" in pg.execute.call_args.args[0]


def test_document_coverage():
    docs = list(documents(plan(),case_results(),"test"))
    assert len({d["_id"] for d in docs}) == len(docs) == 22
    assert [d["visit"] for d in docs if d["scenario"]=="day" and d["decision"]["human"]] == ["V06","V08","V09"]


@pytest.mark.skipif(os.getenv("RUN_DATABASE_TESTS")!="1", reason="requires disposable PostgreSQL and MongoDB")
def test_real_databases():
    from psycopg.errors import UniqueViolation
    batch = plan()
    run = persist(batch, case_results())
    evidence = sync(run)
    assert len(evidence["tomorrow"]) == 8 and len(evidence["handoffs"]) == 3
    assert evidence["sample"]["ticket"]["priority"] == "urgent"
    with connect() as pg:
        assert pg.execute("SELECT count(*) FROM outbox").fetchone()[0] == 0
        assert pg.execute("SELECT count(*) FROM call_responses WHERE event_id LIKE %s",(run+":%",)).fetchone()[0] == 18
        with pytest.raises(UniqueViolation):
            pg.execute("INSERT INTO schedule VALUES (%s,'T1','09','W04','standby','conflict')",(batch["date"],))
