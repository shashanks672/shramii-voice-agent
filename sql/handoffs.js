// mongosh --quiet mongodb://127.0.0.1:27027/repair sql/handoffs.js
printjson(db.calls.findOne({scenario: "day", visit: "V08"}))
printjson(db.calls.find(
  {scenario: "day", "decision.human": true},
  {_id: 0, date: 1, visit: 1, "ticket.priority": 1, "decision.reason": 1}
).sort({date: -1, visit: 1}).limit(20).toArray())
