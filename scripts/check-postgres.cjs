// Optional embedded SQL verification. Needs Node, @electric-sql/pglite and the Python environment.
const { PGlite } = require("@electric-sql/pglite");
const { execFileSync } = require("node:child_process");
const assert = require("node:assert/strict");
const fs = require("node:fs");
const py = process.env.PYTHON || "python";
const fixture = JSON.parse(execFileSync(py, ["-c", [
  "import json",
  "from agent.plan import plan, case_results",
  "from agent.storage import statements,documents",
  "b=plan()",
  "print(json.dumps([b['date'],list(statements(b,documents(b,case_results(),'pg_check')))]))"
].join("\n")], { encoding:"utf8" }));
(async()=>{
  const db = new PGlite();
  const [day, statements] = fixture;
  await db.exec(fs.readFileSync("sql/schema.sql","utf8"));
  await db.transaction(async tx => {
    await tx.exec("LOCK TABLE schedule IN SHARE ROW EXCLUSIVE MODE");
    for(const [q, params] of statements) {
      let i=0;
      await tx.query(q.replace(/%s/g,()=>"$"+(++i)),params);
    }
  });
  const {rows} = await db.query(fs.readFileSync("sql/tomorrow.sql","utf8"));
  assert.equal(rows.length,8);
  const counts={};
  for(const name of ["customers","technicians","visits","waiting_list","call_responses","schedule","outbox"]) {
    counts[name]=(await db.query("SELECT count(*)::int AS n FROM "+name)).rows[0].n;
  }
  assert.equal(counts.call_responses,18);
  assert.equal(counts.schedule,11);
  assert.equal(counts.outbox,22);
  const violations=[];
  for(const [tech,slot,visit] of [["T1","09","W04"],["T3","16","V01"]]){
    try {
      await db.query("INSERT INTO schedule VALUES ($1,$2,$3,$4,'standby','test')",[day,tech,slot,visit]);
    } catch(e) {violations.push(e.code)}
  }
  assert.deepEqual(violations,["23505","23505"]);
  const result={engine:(await db.query("select version() as v")).rows[0].v.split(" on ")[0]+" / PGlite",
    day,counts,rows,duplicateSlotSQLSTATE:violations[0],duplicateVisitSQLSTATE:violations[1]};
  console.log(JSON.stringify(result,null,2));
  await db.close();
})().catch(e=>{console.error(e);process.exitCode=1});
