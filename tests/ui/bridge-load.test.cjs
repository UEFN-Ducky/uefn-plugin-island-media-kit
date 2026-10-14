const fs=require('fs'),vm=require('vm'),path=require('path');
// The whole bridge script must run to its last line: code appended after its closure once threw
// on every panel load (Oct 14 2026) and left the Auto Trailer button without its API.
const root=path.join(__dirname,'..','..'),file='ui/bridge.js';
const posted=[];
const ctx={parent:{postMessage:(m)=>posted.push(m.method)},document:{createElement:()=>({style:{},getContext:()=>({})}),fonts:{add(){},ready:Promise.resolve(),check:()=>true},body:{appendChild(){},append(){}},getElementById:()=>null},
  CanvasRenderingContext2D:function(){},CanvasGradient:function(){},HTMLCanvasElement:function(){},FontFace:function(){},crypto:{randomUUID:()=>'x',subtle:{}},
  URL,Blob,TextEncoder,TextDecoder,atob,btoa,setTimeout,clearTimeout,setInterval,clearInterval,console,Promise,Map,Set,WeakMap,JSON,Math,Date,Object,Array,Error,Number,String,Uint8Array,ArrayBuffer,fetch:async()=>({}),
  addEventListener(){},removeEventListener(){},IMKBoot:{uuid:()=>'00000000-0000-4000-8000-000000000000',mark(){},failure(k,l){posted.push('FAILURE:'+k)}}};
ctx.CanvasRenderingContext2D.prototype={};ctx.CanvasGradient.prototype={addColorStop(){}};
ctx.window=ctx;ctx.self=ctx;vm.createContext(ctx);
try{vm.runInContext(fs.readFileSync(path.join(root,file),'utf8'),ctx,{filename:file});
  for(const k of ['trailer','media','jobs','projects'])if(!ctx.IMK||!ctx.IMK[k])throw Error('IMK.'+k+' missing after load');
  for(const k of ['plan','build','models','draft'])if(typeof ctx.IMK.trailer[k]!=='function')throw Error('IMK.trailer.'+k+' missing');
  if(posted.some(m=>String(m).startsWith('FAILURE')))throw Error('boot failure reported: '+posted.join(','));
  console.log('PASS bridge.js runs to its last line; IMK.trailer, media, jobs and projects are attached')}
catch(e){console.log('LOAD ERROR',e.message,'|',(e.stack||'').split('\n')[1]);process.exit(1)}
