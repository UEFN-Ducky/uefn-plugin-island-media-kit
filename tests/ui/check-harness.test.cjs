/* Run with node; exercise the actual mounted diagnostics module. */
const fs=require('fs'),vm=require('vm'),assert=require('assert');
const source=fs.readFileSync(require('path').join(__dirname,'../../ui/diagnostics.js'),'utf8');
const listeners={},intervals=[],claims=[],finished=[],docs=new Map();
let request={id:'first',type:'imk_qa_request',time:Date.now()-60000};
const root={querySelectorAll:()=>[],getBoundingClientRect:()=>({width:1,height:1})};
const window={addEventListener:(n,f)=>(listeners[n]??=[]).push(f),IMKBoot:{failure(){},mark(){}}};
const IMK={hidden:true,origin:'panel',errorSummary:e=>({message:e.message}),host:async(method,p)=>method==='data.get'?{value:p.key==='qa.request'?request:docs.get(p.key)}:method==='data.put'?(docs.set(p.key,p.value),{ok:true}):method==='plugin.info'?{pluginId:'island-media-kit'}:{scope:{}},rpc:async(method,p)=>{if(method==='imk_qa_claim'){claims.push(p.request_id);return {claimed:true}}if(method==='imk_qa_finish'){finished.push(p.request_id);return {ok:true,item:{terminal:true}}}if(method==='imk_qa_get')return {terminal:true,status:'completed'};return {ok:true,items:[]}}};
const context={window,IMK,document:{getElementById:()=>root,fonts:[]},IMKTemplate:{diagnostics:()=>({live:[]})},MutationObserver:class{observe(){}disconnect(){}},setInterval:f=>(intervals.push(f),intervals.length),clearInterval(){},setTimeout:()=>1,clearTimeout(){},Date,innerWidth:1,innerHeight:1};
vm.runInNewContext(source,context);
const tick=()=>new Promise(r=>setImmediate(r));
(async()=>{const firstComponent={state:{tab:'home'}};window.IMKDiagnostics.attach(firstComponent);for(let i=0;i<20;i++)await tick();assert.deepEqual(claims,['first']);assert.deepEqual(finished,['first']);request={...request,id:'second'};for(const f of intervals)f();for(let i=0;i<20;i++)await tick();assert.deepEqual(finished,['first','second']);const c={state:{tab:'home'}};window.IMKDiagnostics.detach(firstComponent);request={...request,id:'third'};window.IMKDiagnostics.attach(c);for(let i=0;i<20;i++)await tick();assert(finished.includes('third'));request={...request,id:'interactive',run_acceptance:true};for(const f of intervals)f();for(let i=0;i<20;i++)await tick();assert(!claims.includes('interactive'));console.log('PASS hidden consecutive checks, pending remount check, hidden interactive guard');})().catch(e=>{console.error(e);process.exitCode=1});
