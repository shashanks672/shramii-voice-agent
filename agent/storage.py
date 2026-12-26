"""Relational state commits first. A retryable outbox bridges the two databases."""
import json
import os
from uuid import uuid4

from .detail import ROOT
from .plan import DAY

PG_URL = "postgresql://repair:repair@127.0.0.1:55432/repair"
MONGO_URL = "mongodb://127.0.0.1:27027/repair"
SCHEMA = (ROOT / "sql/schema.sql").read_text()
QUERY = (ROOT / "sql/tomorrow.sql").read_text()


def documents(batch, cases, run):
    for call in batch["calls"] + cases:
        scenario = "case-" + str(call["case"]) if "case" in call else "day"
        yield {"_id": f"{run}:{scenario}:{call['visit']}", "date": batch["date"],
               "scenario": scenario, **call}
    for w in batch["waiting"]:
        yield {"_id": f"{run}:waiting:{w['visit']}", "date": batch["date"],
               "scenario": "waiting", "visit": w["visit"], "fields": w,
               "decision": {"code": "standby" if w["assigned"] else "waiting",
                            "human": False, "reason": w["reason"]}}


def statements(batch, docs):
    """Yield the SQL and bound parameters used to atomically replace one mock day."""
    day = batch["date"]
    calls = {r["visit"]: r["decision"] for r in batch["calls"]}
    for tech, name in batch["technicians"].items():
        yield "INSERT INTO technicians VALUES (%s,%s) ON CONFLICT (id) DO UPDATE SET name=excluded.name", (tech, name)
    people = [r[:4] for r in DAY["visits"]] + [
        [w["visit"], w["name"], None, w["slot"]] for w in batch["waiting"]]
    waiting = {w["visit"]: w for w in batch["waiting"]}
    for vid, name, tech, slot in people:
        decision = calls.get(vid)
        status = decision["code"] if decision else ("standby" if waiting[vid]["assigned"] else "waiting")
        suppress = bool(decision and decision["suppress"])
        # Stable IDs in this fixture map one visit to one mock customer.
        customer = "C-" + vid
        yield """INSERT INTO customers VALUES (%s,%s,%s) ON CONFLICT (id)
                 DO UPDATE SET do_not_call = customers.do_not_call OR excluded.do_not_call""", (customer, name, suppress)
        yield """INSERT INTO visits VALUES (%s,%s,%s,%s,%s,%s)
                 ON CONFLICT (service_day,id) DO UPDATE SET status=excluded.status""", (
            day, vid, customer, tech, slot, status)
    for index, w in enumerate(batch["waiting"], 1):
        yield """INSERT INTO waiting_list VALUES (%s,%s,%s,%s) ON CONFLICT (service_day,visit_id)
                 DO UPDATE SET assigned=excluded.assigned""", (day, w["visit"], index, w["assigned"])
    yield "DELETE FROM schedule WHERE service_day=%s", (day,)
    for tech, slot, vid, _, status, reason in batch["schedule"]:
        yield "INSERT INTO schedule VALUES (%s,%s,%s,%s,%s,%s)", (day, tech, slot, vid, status, reason)
    for tech, slot, vid in batch["holds"]:
        yield "INSERT INTO schedule VALUES (%s,%s,%s,%s,'hold',%s)", (day, tech, slot, vid, calls[vid]["reason"])
    for doc in docs:
        if doc["scenario"] != "waiting":
            yield """INSERT INTO call_responses
                (event_id,service_day,visit_id,scenario,key_pressed,reply,outcome)
                VALUES (%s,%s,%s,%s,%s,%s,%s)""", (
                doc["_id"], day, doc["visit"], doc["scenario"], doc["key"], doc["reply"], doc["decision"]["code"])
        yield "INSERT INTO outbox VALUES (%s,%s::jsonb)", (doc["_id"], json.dumps(doc, ensure_ascii=False))


def connect():
    import psycopg
    return psycopg.connect(os.getenv("DATABASE_URL", PG_URL), connect_timeout=5, autocommit=True)


def persist(batch, cases):
    run = str(uuid4())
    with connect() as pg, pg.transaction():
        pg.execute(SCHEMA)
        pg.execute("LOCK TABLE schedule IN SHARE ROW EXCLUSIVE MODE")
        for sql, args in statements(batch, documents(batch, cases, run)):
            pg.execute(sql, args)
    return run


def blocked_visits():
    with connect() as pg:
        pg.execute(SCHEMA)
        return {row[0].removeprefix("C-") for row in pg.execute(
            "SELECT id FROM customers WHERE do_not_call")}


def deliver(pg, collection):
    # A crash between upsert and delete is safe. Redelivery uses the same Mongo _id.
    for ident, payload in pg.execute("SELECT event_id, payload FROM outbox").fetchall():
        collection.replace_one({"_id": ident}, payload, upsert=True)
        pg.execute("DELETE FROM outbox WHERE event_id=%s", (ident,))


def sync(run=None):
    from pymongo import MongoClient
    with connect() as pg, MongoClient(os.getenv("MONGO_URL", MONGO_URL), serverSelectionTimeoutMS=5000) as mongo:
        calls = mongo.get_default_database().calls
        calls.create_index([("scenario", 1), ("decision.human", 1), ("date", -1)])
        deliver(pg, calls)
        query = {"scenario": "day", "decision.human": True}
        if run:
            query["_id"] = {"$regex": "^" + run + ":"}
        return {"tomorrow": pg.execute(QUERY).fetchall(),
                "sample": calls.find_one({**query, "visit": "V08"}),
                "handoffs": list(calls.find(query, {"visit": 1, "ticket": 1, "_id": 0}).limit(20))}
