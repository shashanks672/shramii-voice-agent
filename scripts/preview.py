"""Create a read-only, self-contained HTML report from real simulator outputs."""
import json
from pathlib import Path

root = Path(__file__).resolve().parents[1]
results = root / "results"
base = (root / "web/index.html").read_text(encoding="utf8")
style = base[base.index("<style>"):base.index("</style>")+8]
js = base[base.index("function render(c)"):base.index("el('run').onclick")]
data = {name: json.loads((results / (name+".json")).read_text()) for name in ["day","cases","postgres"]}
payload = json.dumps(data, ensure_ascii=False).replace("<", "\\u003c")
html = """<!doctype html>
<html lang="en"><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<title>Repair visits · Shashank S</title>""" + style + """
<style>
h1{margin-top:18px}.pick{display:flex;width:100%;justify-content:space-between;align-items:center;margin:8px 0;text-align:left;gap:8px}
.pick small{color:inherit}.pick b{font-size:15px}.pick span{font-size:13px}
.columns{grid-template-columns:minmax(270px,.85fr) minmax(0,1.5fr);align-items:start}.row{margin:12px 0}.numbers{padding:20px 0 12px;display:flex;gap:38px;flex-wrap:wrap}
.numbers b{display:block;font-size:30px;line-height:1.1}
@media(max-width:760px){.columns{grid-template-columns:1fr}.numbers{gap:15px}.pick{margin:4px 0;padding:8px 12px}}
</style>
<header><b class="brand">◖)) &nbsp; Visit desk</b><nav><button data-id="calls">Call records</button><button data-id="schedule">Schedule</button><button data-id="cases">Test cases</button></nav><small>Shashank S</small></header>
<main><small id="stamp"></small><h1 id="heading"></h1><p id="intro"></p>
<div id="metrics"></div><div class="columns" id="columns"><aside id="menu"></aside><article id="detail"></article></div>
<section id="table" class="scroll"></section>
<p class="fine">Recorded text simulation · Mock data only. To try new replies, run <code>python -m agent web</code> from the project directory.</p></main>
<script>
const data=""" + payload + """;
const el=id=>document.getElementById(id),esc=s=>String(s??'').replaceAll('&','&amp;').replaceAll('<','&lt;').replaceAll('>','&gt;');
const pretty=d=>'<pre>'+esc(JSON.stringify(d,null,2))+'</pre>';
""" + js + """
const d=data.day;
el('stamp').textContent=d.date+'   /   IST   /   Recorded results';
function table(headers,rows){return '<article class="scroll"><table><thead><tr>'+headers.map(h=>'<th>'+esc(h)+'</th>').join('')+'</tr></thead><tbody>'+rows.map(r=>'<tr>'+r.map(c=>'<td>'+esc(c)+'</td>').join('')+'</tr>').join('')+'</tbody></table></article>'}
function show(id){
 document.querySelectorAll('nav button').forEach(b=>b.setAttribute('aria-pressed',b.dataset.id===id));
 el('columns').style.display=id==='schedule'?'none':'grid';
 el('table').innerHTML=el('metrics').innerHTML='';
 if(id==='schedule'){
 el('heading').textContent='Eight dispatches, three holds';
 el('intro').textContent='PostgreSQL 17.5 · Schedule query executed with PGlite. Both duplicate inserts were rejected.';
 el('table').innerHTML=table(['Technician','Start','Visit','Customer','Status'],data.postgres.rows.map(Object.values))+
 '<h2 class="row">Reserved without dispatch</h2>'+table(['Technician','Start','Visit','Reason'],d.holds.map(([t,s,v])=>[d.technicians[t],s+':00',v,d.calls.find(c=>c.visit===v).decision.reason]))+
 '<h2 class="row">Waiting list</h2>'+table(['Visit','Customer','Start','Status','Reason'],d.waiting.map(w=>[w.visit,w.name,w.slot+':00',w.assigned?'Assigned':'Waiting',w.reason]));return;
 }
 const tests=id==='cases',records=tests?data.cases:d.calls;
 el('heading').textContent=tests?'Eight required cases':'Voice AI Agent';
 el('intro').textContent=tests?'Select a case to see the customer reply, agent response and decision. Each starts from the same original booking.':'Explore the ten calls, including Hindi extraction, FAQ retrieval and human review. Select a visit to read the transcript.';
 el('metrics').innerHTML='<div class="numbers">'+(tests?[[records.filter(r=>r.passed).length+'/8','passed'],[records.filter(r=>r.ticket).length,'human reviews']]:[[d.calls.length,'calls'],[d.schedule.length,'dispatches'],[d.waiting.filter(w=>w.assigned).length,'from standby'],[d.holds.length,'holds']]).map(([n,l])=>'<div><b>'+n+'</b><small>'+l+'</small></div>').join('')+'</div>';
 el('menu').innerHTML=records.map((r,i)=>'<button class="pick" data-index="'+i+'"><b>'+(tests?'Case '+r.case:r.visit)+' &nbsp; '+esc(r.decision.code.replaceAll('_',' '))+'</b><span>'+(tests?(r.passed?'PASS':'FAIL'):r.ticket?'Review':esc(r.decision.action))+'</span></button>').join('');
 function select(i){
  document.querySelectorAll('.pick').forEach(b=>b.setAttribute('aria-pressed',Number(b.dataset.index)===i));
  el('detail').innerHTML=render(records[i]);
 }
 document.querySelectorAll('.pick').forEach(b=>b.onclick=()=>{select(Number(b.dataset.index));if(innerWidth<=760)el('detail').scrollIntoView()});select(tests?0:1)
}
document.querySelectorAll('nav button').forEach(b=>b.onclick=()=>show(b.dataset.id));show('calls');
</script></html>"""
(results / "Visit-Desk.html").write_text(html, encoding="utf8")
