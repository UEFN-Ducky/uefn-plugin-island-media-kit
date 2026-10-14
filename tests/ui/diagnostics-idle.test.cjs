/* An idle panel writes nothing: an expired QA request left in storage is acknowledged once (it was
   re-acknowledged on every poll, two report writes each time), and DOM changes and heartbeats only
   publish reports while a QA request is running. */
const fs=require('fs'),vm=require('vm'),assert=require('assert');
const source=fs.readFileSync(require('path').join(__dirname,'../../ui/diagnostics.js'),'utf8');
const listeners={},intervals=[],puts=[],rpcs=[],observers=[];let timers=[];
const request={id:'old',type:'imk_qa_request',time:Date.now()-20*60*1000};
const root={querySelectorAll:()=>[],getBoundingClientRect:()=>({width:1,height:1})};
const window={addEventListener:(n,f)=>(listeners[n]??=[]).push(f),IMKBoot:{failure(){},mark(){}}};
const IMK={hidden:false,origin:'panel',errorSummary:e=>({message:e.message}),
  host:async(method,p)=>method==='data.get'?{value:p.key==='qa.request'?request:(puts.find(x=>x.key===p.key)||{}).value}:method==='data.put'?(puts.push({key:p.key,value:p.value}),{ok:true}):method==='plugin.info'?{pluginId:'island-media-kit'}:{scope:{}},
  rpc:async(method,p)=>{rpcs.push(method);if(method==='imk_qa_get')return {terminal:true,status:'expired'};return {ok:true,items:[]}}};
const context={window,IMK,document:{getElementById:()=>root,fonts:[]},IMKTemplate:{diagnostics:()=>({live:[{}]})},
  MutationObserver:class{constructor(f){observers.push(f)}observe(){}disconnect(){}},setInterval:f=>(intervals.push(f),intervals.length),clearInterval(){},setTimeout:f=>(timers.push(f),timers.length),clearTimeout(){},Date,innerWidth:1,innerHeight:1};
vm.runInNewContext(source,context);
const tick=async(n=30)=>{for(let i=0;i<n;i++)await new Promise(r=>setImmediate(r))};
const runTimers=async()=>{const t=timers;timers=[];for(const f of t)f();await tick()};
(async()=>{window.IMKDiagnostics.attach({state:{tab:'video'}});await tick();await runTimers();
  const afterMount=puts.length,rpcAfterMount=rpcs.filter(m=>m==='imk_qa_get').length;
  assert.ok(rpcAfterMount<=1,'the expired request is acknowledged at most once on mount');
  for(let round=0;round<5;round++){for(const f of intervals)f();for(const f of observers)f();await tick();await runTimers()}
  assert.equal(rpcs.filter(m=>m==='imk_qa_get').length,rpcAfterMount,'no repeated acknowledgement of the same expired request');
  assert.equal(puts.length,afterMount,'polls, heartbeats and DOM changes write nothing while no QA request runs');
  console.log('PASS idle panel: expired QA request acknowledged once; no report writes on polls, heartbeats or DOM changes');
})().catch(e=>{console.error('FAIL',e.stack||e.message);process.exitCode=1});
