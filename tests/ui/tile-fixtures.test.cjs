const fs=require('fs'),vm=require('vm'),assert=require('assert');
if(!process.argv[2]){console.log('PASS tile fixtures: no proof file given, nothing to replay (pass a captured tile proof JSON to check it)');process.exit(0);}
const proof=JSON.parse(fs.readFileSync(process.argv[2],'utf8')),root=__dirname+'/../..';
const bridge=fs.readFileSync(root+'/ui/bridge.js','utf8'),logic=fs.readFileSync(root+'/ui/logic.js','utf8');
const timers=[],c={state:{pid:'p',media:[proof.initial]},setState(f){Object.assign(this.state,typeof f==='function'?f(this.state):f)},toast(){}};
let response={item:{status:'queued',stage:'queued',progress:0}};
const ctx={app:c,scopeGeneration:0,IMK:{hidden:false},chain:Promise.resolve(),revisions:new Map(),pickedPreviews:new Map(),setTimeout:f=>(timers.push(f),timers.length),clearTimeout(){},errorSummary:e=>({message:e.message}),download:async id=>proof.frames[id],blobData:async x=>x,imageData:async id=>proof.frames[id],rpc:async n=>n==='imk_media_ingest_get'?response:proof.ready};
vm.runInNewContext(bridge.slice(bridge.indexOf('const linkedWatches='),bridge.indexOf('async function pickMedia(c)'))+bridge.slice(bridge.indexOf('async function hydrate('),bridge.indexOf('async function get(pid)'))+';globalThis.hydrateMedia=hydrate;',ctx);
const tileCode=logic.slice(logic.indexOf('const mdTiles=media.map('),logic.indexOf("const lt=s.lTab"));
function tile(row){const t={media:[row],TI:x=>x,BAD:'var(--red)',IMK:{hue:()=>''},clamp:(v,a,b)=>Math.max(a,Math.min(b,v)),fmtS:n=>Math.floor(n/60)+':'+String(Math.floor(n%60)).padStart(2,'0')};vm.runInNewContext(tileCode+';globalThis.result=mdTiles[0];',t);return t.result;}
(async()=>{
 c.state.media=[await ctx.hydrateMedia(proof.initial,'p')];assert.equal(tile(c.state.media[0]).badge,'Processing');
 let progresses=0;
 for(response of proof.snapshots){const tick=timers.shift();assert(tick);await tick();const rendered=tile(c.state.media[0]);if(response.item.status!=='completed'){assert(rendered.hasStatus);assert(rendered.statusText.includes(response.item.stage));progresses++;}}
 const ready=tile(c.state.media[0]);assert.equal(ready.badge,'0:'+proof.expected_duration);assert(ready.hasImg);assert(ready.img.includes('data:image/png;base64,'));assert.equal(ready.hasStatus,false);assert.equal(c.state.media[0].blob,null);assert(progresses>0);
 console.log(JSON.stringify({ok:true,source_bytes:proof.source_size,progress_snapshots:progresses,badge:ready.badge,decoded_png_thumbnail:true,original_blob_absent:true}));
})().catch(e=>{console.error(e);process.exitCode=1});
