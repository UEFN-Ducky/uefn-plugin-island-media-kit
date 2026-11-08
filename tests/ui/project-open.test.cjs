const fs=require('fs'),vm=require('vm'),path=require('path'),assert=require('assert'),crypto=require('crypto');
// A project with more stored images than one bundle holds must still load them all in bundles: the ids
// past the first 400 used to be dropped, and each then took its own two calls while the project opened.
const root=path.join(__dirname,'..','..'),listeners={},fetched=new Set(),calls=[];
const ids=Array.from({length:900},(_,i)=>'a'+i),sha=crypto.createHash('sha256').update(Buffer.from([0])).digest('hex');
const project={id:'p',name:'Full',revision:1,thumbs:{list:ids.map(asset_ref=>({asset_ref}))},video:{media:[]}};
const server={imk_project_get:()=>({ok:true,item:project}),
  imk_asset_bundle:({asset_ids})=>{assert.ok(asset_ids.length<=400,'bundle over 400 ids');const now=asset_ids.slice(0,150);now.forEach(id=>fetched.add(id));return {ok:true,items:now.map(id=>({id,b64:'AA==',size:1,sha256:sha,mime:'image/png'})),remaining:asset_ids.slice(150)}}};
class FileReader{readAsDataURL(){this.result='data:image/png;base64,AA==';this.onload()}}
const ctx={parent:{postMessage:m=>{if(!m.method)return;setTimeout(()=>{let result={ok:true};if(m.method==='plugin.call'){calls.push(m.params.method);const f=server[m.params.method];if(f)result=f(m.params.params||{})}listeners.message({data:{channel:'uefn-plugin-ui',id:m.id,ok:true,result}})},0)}},
  document:{createElement:()=>({style:{},getContext:()=>({})}),fonts:{add(){},ready:Promise.resolve(),check:()=>true},body:{appendChild(){},append(){}},getElementById:()=>null},
  CanvasRenderingContext2D:function(){},CanvasGradient:function(){},HTMLCanvasElement:function(){},FontFace:function(){},crypto:{randomUUID:()=>'x',subtle:crypto.webcrypto.subtle},getComputedStyle:()=>({color:''}),FileReader,
  URL,Blob,TextEncoder,TextDecoder,atob,btoa,setTimeout,clearTimeout,setInterval,clearInterval,console,Promise,Map,Set,WeakMap,JSON,Math,Date,Object,Array,Error,Number,String,Uint8Array,ArrayBuffer,fetch:async()=>({}),
  addEventListener(t,f){listeners[t]=f},removeEventListener(){},IMKBoot:{uuid:()=>'00000000-0000-4000-8000-000000000000',mark(){},failure(){}}};
ctx.CanvasRenderingContext2D.prototype={};ctx.CanvasGradient.prototype={addColorStop(){}};
ctx.window=ctx;ctx.self=ctx;vm.createContext(ctx);vm.runInContext(fs.readFileSync(path.join(root,'ui/bridge.js'),'utf8'),ctx,{filename:'ui/bridge.js'});
ctx.IMK.projects.get('p',true).then(()=>{
  assert.equal(fetched.size,900,'every stored image comes down in bundles');
  assert.equal(calls.filter(c=>c==='imk_asset_get').length,0,'no image falls back to its own calls');
  // One image over the launcher's 1 MiB message limit comes down in parts that each fit it.
  const big=Buffer.alloc(2000000,7);
  server.imk_asset_get=({index,offset,length})=>{if(index===undefined)return {ok:true,item:{chunk_count:1,mime:'image/png'}};assert.ok(length>0&&length<=524288,'a part fits one message');const part=big.subarray(offset,offset+length);return {ok:true,b64:part.toString('base64'),size:part.length,sha256:crypto.createHash('sha256').update(part).digest('hex'),chunk_size:big.length}};
  return ctx.IMK.assets.download('big',false);
}).then(async blob=>{
  assert.equal(blob.size,2000000,'every part of the image arrives');
  assert.deepEqual(Buffer.from(await blob.arrayBuffer()),Buffer.alloc(2000000,7),'parts join in order');
  console.log('PASS a project with 900 stored images opens in bundles only; an image over the message limit comes down in parts');process.exit(0);
}).catch(e=>{console.log('FAIL',e.message);process.exit(1)});
