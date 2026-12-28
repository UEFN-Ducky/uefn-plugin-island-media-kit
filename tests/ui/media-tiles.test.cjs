const fs=require('fs'),vm=require('vm'),assert=require('assert');
const root=__dirname+'/../..',bridge=fs.readFileSync(root+'/ui/bridge.js','utf8'),logic=fs.readFileSync(root+'/ui/logic.js','utf8');
const tiles=logic.slice(logic.indexOf('const mdTiles=media.filter(m=>!m.vo).map('),logic.indexOf("const lt=s.lTab"));
const template={};vm.runInNewContext(fs.readFileSync(root+'/ui/template.js','utf8'),{window:template});
assert(template.IMK_TEMPLATE.includes('it.hasStatus'));assert(template.IMK_TEMPLATE.includes('it.statusText'));
function tile(row){const c={media:[row],s:{},tc:t=>String(t),RING:'',TI:x=>x,BAD:'var(--red)',IMK:{hue:()=>''},clamp:(v,a,b)=>Math.max(a,Math.min(b,v)),fmtS:t=>Math.floor(t/60)+':'+String(Math.floor(t%60)).padStart(2,'0')};vm.runInNewContext(tiles+';globalThis.result=mdTiles[0];',c);return c.result;}
function harness(row){const timers=[],c={state:{pid:'p',media:[row]},setState(fn){Object.assign(this.state,typeof fn==='function'?fn(this.state):fn)},toast(){}};
const ctx={app:c,scopeGeneration:0,IMK:{hidden:false},chain:Promise.resolve(),revisions:new Map(),pickedPreviews:new Map(),setTimeout:fn=>(timers.push(fn),timers.length),clearTimeout(){},errorSummary:e=>({message:e.message}),linkOf:()=>null,download:async id=>id,blobData:async b=>'data:image/png;base64,'+b,imageData:async id=>id};
vm.runInNewContext(bridge.slice(bridge.indexOf('const linkedWatches='),bridge.indexOf('async function pickMedia(c'))+bridge.slice(bridge.indexOf('async function hydrate('),bridge.indexOf('async function get(pid'))+';globalThis.hydrateMedia=hydrate;globalThis.watchMedia=watchLinked;',ctx);
return {ctx,c,tick:async()=>{const fn=timers.shift();assert(fn,'poll scheduled');await fn();}};}
(async()=>{
const row={id:'m',asset_ref:'original',kind:'video',name:'clip',source_kind:'linked',ingest_job_id:'j',ingest_status:'pending',duration:0};
let job={status:'running',stage:'probe',progress:.12},ready={...row,ingest_status:'ready',duration:20,frame_refs:['thumb']};
const h=harness(row);h.ctx.rpc=async n=>n==='imk_media_ingest_get'?{item:job}:{item:ready,revision:3};
const pending=await h.ctx.hydrateMedia(row,'p');h.c.state.media=[pending];
assert.equal(tile(pending).badge,'Processing');assert.equal(tile(pending).statusText,'Processing · probe · 12%');
job={status:'running',stage:'proxy',progress:.6};await h.tick();assert.equal(tile(h.c.state.media[0]).statusText,'Processing · proxy · 60%');
job={status:'completed',stage:'ready',progress:1};await h.tick();const done=tile(h.c.state.media[0]);assert.equal(done.badge,'0:20');assert(done.hasImg);assert.equal(done.hasStatus,false);
const stale=harness(row);stale.ctx.rpc=h.ctx.rpc;const refreshed=await stale.ctx.hydrateMedia(row,'p');assert.equal(refreshed.duration,20);assert(refreshed.frames[0]);
const fail=harness(row);fail.ctx.rpc=async()=>({item:{status:'failed',error:'Decoder failed'}});fail.ctx.watchMedia(row,'p');await fail.tick();assert.equal(tile(fail.c.state.media[0]).badge,'Failed');assert(tile(fail.c.state.media[0]).statusText.includes('Decoder failed'));
const broken=harness(row);broken.ctx.rpc=async()=>{throw Error('Connection interrupted')};broken.ctx.watchMedia(row,'p');await broken.tick();assert(tile(broken.c.state.media[0]).statusText.includes('Connection interrupted'));
console.log('PASS actual tile/hydration/polling code: pending, measured progress, ready thumbnail and 0:20, stale completed metadata, worker failure, polling failure');
})().catch(e=>{console.error(e);process.exitCode=1});
