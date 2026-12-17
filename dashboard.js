
const $=id=>document.getElementById(id), names={copilot:'Copilot SDK',openai:'OpenAI',replay:'Scripted check'};
const esc=s=>String(s??'').replaceAll('&','&amp;').replaceAll('<','&lt;').replaceAll('>','&gt;').replaceAll('"','&quot;');
const percent=x=>x==null?'—':Math.round(100*x)+'%';
let selected,previous,latest=[],account;
function render(data){
 latest=data;
 const busy=data.some(r=>['queued','running','cancelling'].includes(r.status));
  $('guestStart').disabled=busy||!account?.providers.includes('copilot')||account.role==='viewer'||!$('guestSite').value;
  $('start').disabled=$('external').disabled=busy||!account||account.role==='viewer';
 $('cancel').hidden=!busy||!account||account.role==='viewer';
 $('empty').hidden=!!data.length;
 const current=data.find(r=>r.id===selected)||data.find(r=>r.status==='running')||data.at(-1);
 $('rows').innerHTML=[...data].reverse().map(r=>{
   const s=r.score, usage=k=>{const a=r.events.map(e=>e[k]).filter(Number.isFinite);return a.length?a.reduce((x,y)=>x+y,0).toLocaleString():'—'};
   const seconds=r.duration??(r.started?Math.max(0,Date.now()/1000-r.started):null);
   return '<tr data-id="'+r.id+'" class="'+(r===current?'active':'')+'"><td><button>'+esc(r.batch.slice(0,8))+' / '+esc(names[r.provider]||r.provider)+'</button></td><td>'+esc((r.domain||'store')+' / '+(r.fixture|| (r.compare?'Compare':r.domain==='external'?'External':r.origin==='https://app.test/'?'Blind':'Guest')))+'</td><td><span class="tag '+r.status+'">'+r.status+'</span></td><td>'+(seconds==null?'—':seconds.toFixed(1)+'s')+'</td><td>'+usage('input_tokens')+' / '+usage('output_tokens')+'</td><td>'+(s?.tp??'—')+'</td><td>'+(s?.fp??'—')+'</td><td>'+percent(s?.precision)+'</td><td>'+percent(s?.recall)+'</td></tr>'
 }).join('');
 if(!current||previous===JSON.stringify(current))return;
 previous=JSON.stringify(current);
 const r=current,o=r.observation||{},a=[...r.events].reverse(),goal=o.goal||a.find(e=>e.goal)?.goal;
 const opened=new Set([...document.querySelectorAll('details[open]')].map(d=>d.id));
 $('details').innerHTML='<div class=grid><section class=box><b>Outcome</b><p>'+esc(r.classification||r.status)+' &middot; '+esc(o.outcome||o.termination||'pending')+'</p><p>'+esc(r.metrics?.successful_actions??0)+' verified actions / '+esc(r.metrics?.failed_actions??0)+' failed &middot; '+esc(r.metrics?.reasoning_calls??0)+' usage events &middot; cached '+esc(r.metrics?.cached_tokens??'unknown')+' &middot; cost '+esc(r.metrics?.estimated_usd?.toFixed(4)??'unpriced')+'</p><b>Customer goal</b><p>'+esc(goal||'Waiting for a goal')+'</p>'+(r.price_check?'<b>Price check</b><p>'+esc(r.price_check)+'</p>':'')+'<b>Report</b><p>'+esc(r.error||o.report||o.termination||r.status)+'</p><b>Findings</b><ul>'+
 (o.findings||[]).map((f,i)=>'<li>'+esc(f.field)+' &middot; expected '+esc(f.expected)+', observed '+esc(f.observed)+' &middot; #'+f.evidence+'<br>'+esc((r.score||r.partial_evidence)?.verdicts[i]||r.investigation?.[i]?.classification||f.kind||'scripted')+' &middot; '+esc(f.impact)+'</li>').join('')+'</ul>'+
 (o.findings?.length===0&&r.status==='completed'?'No discrepancies reported.':'')+'</section><section class=box><b>Actions &amp; evidence</b><ol reversed>'+
 a.filter(e=>!['decision','sdk_usage','invocation','usage'].includes(e.action)).map(e=>{
 const id='ev'+r.id+'-'+e.evidence;
 return '<li>'+(e.evidence?'<details id="'+id+'" '+(opened.has(id)?'open':'')+'><summary>Observation #'+e.evidence+'</summary>'+(e.screenshot?'<a target="_blank" rel="noopener" href="/evidence/'+r.id+'/'+e.evidence+'">Screenshot</a>':'')+(e.replay_screenshot?'<a href="/evidence/'+r.id+'/'+e.evidence+'?replay=true" target="_blank" rel="noopener"> Replay screenshot</a>':'')+'<pre>'+esc(e.url+'\n'+e.text)+'</pre></details>':esc(e.result?.operation||e.action)+' '+esc(e.error||e.result?.label||e.result?.error||e.result?.url||e.result||'')+(e.value?' &middot; '+esc(e.value):''))+'</li>'
 }).join('')+'</ol></section></div>';
}
$('rows').onclick=e=>{selected=e.target.closest('tr')?.dataset.id;render(latest)};
async function refresh(){
 try{const res=await fetch('/patrols');if(!res.ok)throw Error();render(await res.json())}
 catch{$('message').textContent='Cannot refresh runs. Check the server.'}
}
async function launch(path){
 $('message').textContent='';selected=null;
 try{$('guestStart').disabled=$('start').disabled=$('external').disabled=true;
 const res=await fetch(path,{method:'POST',headers:{'X-QuestPilot':'1','Idempotency-Key':crypto.randomUUID()}});if(!res.ok)$('message').textContent=(await res.json()).detail}
 catch{$('message').textContent='Could not start the run.'}
 await refresh()
}
$('start').onclick=()=>launch('/benchmark/'+$('mode').value+'?domain='+$('domain').value);
$('external').onclick=()=>launch('/patrols');
$('cancel').onclick=()=>{
 const active=latest.find(r=>['queued','running'].includes(r.status));
 if(active)launch('/batches/'+active.batch+'/cancel');
};
async function campaignSummary(){
 const response=await fetch('/benchmark-summary');
 if(!response.ok)return;
 const report=await response.json();
 if(!report)return;
 const rows=[...Object.entries(report.domains),['Overall',report.totals]];
 for(const [domain,m] of rows){
    const row=$('matrix').insertRow();
    for(const value of [domain,m.achieved+' / '+m.attempts,percent(m.interaction_success),
      m.strict_hits+' / '+m.seed_opportunities,m.exposures,m.quote_supported+' / '+m.seed_opportunities,
      m.healthy_with_claims+' / '+m.healthy_completed,m.average_tokens==null?'Unknown':Math.round(m.average_tokens).toLocaleString()]){
      row.insertCell().textContent=value;
    }
 }
 $('sample').textContent=report.provider+' / '+report.batch+' / '+report.totals.attempts+' attempts';
 $('campaign').hidden=false;
}
async function init(){
 const response=await fetch('/session');
 if(!response.ok)throw Error();
 account=await response.json();
 $('identity').textContent=account.tenant+' / '+account.name+' / '+account.role;
 for(const key of Object.keys(account.guests||{})) $('guestSite').add(new Option(key,key));
 if($('guestSite').value){
   $('guestPanel').hidden=false;
   $('guestSite').onchange=()=>{$('guestLink').textContent=$('guestLink').href=account.guests[$('guestSite').value];
     const supported=account.comparisons?.includes($('guestSite').value);
     $('journey').options[1].disabled=!supported;
     if(!supported)$('journey').value='browse';
   };
   $('guestSite').onchange();
   $('guestStart').onclick=()=>launch('/guest/'+encodeURIComponent($('guestSite').value)+($('journey').value==='compare'?'?compare=true':''));
 }
 for(const opt of $('mode').options){
    opt.disabled=!(opt.value==='both'?['openai','copilot']:[opt.value]).every(p=>account.providers.includes(p));
 }
 if($('mode').selectedOptions[0].disabled)$('mode').value='replay';
 await refresh();setInterval(refresh,2500);await campaignSummary();
}
init().catch(()=>{$('message').textContent='Session unavailable. Sign in again.'})
