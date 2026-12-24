const fs=require('fs'),vm=require('vm'),path=require('path'),assert=require('assert'),crypto=require('crypto');
// One stored preview whose file was gone from this PC kept a whole project shut ("Stored chunk failed
// integrity verification."). It opens with that picture blank, and a save never clears what it stands for.
const root=path.join(__dirname,'..','..'),ui=f=>fs.readFileSync(path.join(root,'ui',f),'utf8');
const byte=Buffer.from([0]),sha=crypto.createHash('sha256').update(byte).digest('hex'),gone=new Set(['f1','art','w1','vo2']);
const calls=[],listeners=[],styles={};
const project=()=>({id:'p',name:'Kit',revision:1,vCur:'A',policy:{},thumbs:{vCur:'A',src:{asset_ref:'art'},ownLogo:{asset_ref:'logo'}},
  video:{seqs:[],media:[{id:'m1',kind:'video',mime:'video/mp4',asset_ref:'v1',frame_refs:['f0','f1','f2'],wave_ref:'w1'},
    {id:'m2',kind:'audio',mime:'audio/wav',asset_ref:'vo2'},{id:'m3',kind:'audio',mime:'audio/wav',asset_ref:'vo3'}]}});
let down=false;
const lost={ok:false,code:'invalid_or_unavailable',error:'Stored chunk failed integrity verification.'};
const server={imk_project_get:()=>({ok:true,item:project()}),
  imk_asset_bundle:({asset_ids})=>({ok:true,items:asset_ids.filter(id=>!gone.has(id)).map(id=>({id,b64:'AA==',size:1,sha256:sha,mime:'image/png'})),skipped:asset_ids.filter(id=>gone.has(id)),remaining:[]}),
  imk_asset_get:({asset_id,index})=>down?{ok:false,code:'storage_error',error:'Media storage could not complete the action.'}:index===undefined?{ok:true,item:{chunk_count:1,mime:'image/png'}}:gone.has(asset_id)?lost:{ok:true,b64:'AA==',size:1,sha256:sha,chunk_size:1},
  imk_project_save:({fields})=>({ok:true,item:{...project(),video:fields.video,thumbs:fields.thumbs}})};
class FileReader{readAsDataURL(){this.result='data:image/png;base64,AA==';this.onload()}}
const reply=(m,result)=>listeners.forEach(f=>f({data:{channel:'uefn-plugin-ui',id:m.id,ok:true,result}}));
const ctx={parent:{postMessage:m=>{if(!m.method)return;setTimeout(()=>{let result={ok:true};if(m.method==='theme.get')result={vars:{bg:'#0a0a0a','--fg':'#ededed',n:3}};if(m.method==='plugin.call'){calls.push(m.params);const f=server[m.params.method];if(f)result=f(m.params.params||{})}reply(m,result)},0)}},
  document:{readyState:'complete',documentElement:{style:{setProperty:(k,v)=>{styles[k]=v}}},createElement:()=>({style:{},getContext:()=>({})}),fonts:{add(){},ready:Promise.resolve(),check:()=>true},body:{appendChild(){},append(){}},getElementById:()=>null},
  CanvasRenderingContext2D:function(){},CanvasGradient:function(){},HTMLCanvasElement:function(){},FontFace:function(){},crypto:{randomUUID:()=>crypto.randomUUID(),subtle:crypto.webcrypto.subtle},getComputedStyle:()=>({color:''}),FileReader,
  URL:class extends URL{static createObjectURL(){return 'blob:x'}static revokeObjectURL(){}},Blob,TextEncoder,TextDecoder,atob,btoa,setTimeout,clearTimeout,setInterval,clearInterval,console,Promise,Map,Set,WeakMap,JSON,Math,Date,Object,Array,Error,Number,String,Uint8Array,ArrayBuffer,fetch:async()=>({}),
  addEventListener(t,f){if(t==='message')listeners.push(f)},removeEventListener(){}};
ctx.CanvasRenderingContext2D.prototype={};ctx.CanvasGradient.prototype={addColorStop(){}};
ctx.window=ctx;ctx.self=ctx;vm.createContext(ctx);
for(const f of ['boot.js','hash.js','bridge.js'])vm.runInContext(ui(f),ctx,{filename:'ui/'+f});
const wait=ms=>new Promise(r=>setTimeout(r,ms));
(async()=>{
  // The theme comes without the shared kit script: asked for at load, and on every change.
  await wait(20);assert.equal(styles['--bg'],'#0a0a0a');assert.equal(styles['--fg'],'#ededed');assert.ok(!('--n' in styles));
  listeners.forEach(f=>f({data:{channel:'uefn-plugin-ui',event:{type:'appearance_theme',vars:{bg:'#ffffff'}}}}));assert.equal(styles['--bg'],'#ffffff');

  const p=await ctx.IMK.projects.get('p',true),[m1]=p.video.media;
  assert.equal(m1.frames.length,2,'the frames that are here show');assert.equal(m1.wave,null);assert.equal(p.thumbs.src,null);assert.ok(p.thumbs.ownLogo.startsWith('data:'));
  assert.deepEqual([...m1.frame_refs],['f0','f1','f2'],'every reference stays');

  const toasts=[],c={state:{pid:'p',vCur:'A',media:p.video.media.map(m=>({...m})),clips:[],projects:[]},pool:{},toast:t=>toasts.push(t),setState(s,done){Object.assign(this.state,typeof s==='function'?s(this.state):s);done?.()},forceUpdate(){},queue(){},draw(){}};
  ctx.IMK.attach(c);await ctx.IMK.projects.later(c,p);
  assert.equal(c.state.media.find(m=>m.id==='m3').url,'blob:x','a missing sound never stops the ones after it');
  assert.ok(toasts.some(t=>/^4 stored pictures or sounds aren't on this PC/.test(t)),toasts.join('|'));

  calls.length=0;await ctx.IMK.projects.put({id:'p',name:'Kit',vCur:'A',thumbs:{...p.thumbs,policy:{}},video:p.video});
  const wrote=calls.map(x=>x.method);
  for(const m of ['imk_artwork_clear','imk_artwork_override','imk_media_put','imk_media_remove'])assert.ok(!wrote.includes(m),'a save with blanks sent '+m);
  const saved=calls.find(x=>x.method==='imk_project_save').params.fields;
  assert.equal(saved.thumbs.src.asset_ref,'art');assert.deepEqual([...saved.video.media[0].frame_refs],['f0','f1','f2']);

  // The files are back: the next open has them, not a remembered blank.
  gone.clear();const again=await ctx.IMK.projects.get('p',true);
  assert.equal(again.video.media[0].frames.length,3);assert.ok(again.thumbs.src.startsWith('data:'));

  // Storage that doesn't answer is no missing file: the open still fails and says so.
  server.imk_asset_bundle=()=>({ok:false,code:'storage_error',error:'x'});down=true;
  await assert.rejects(ctx.IMK.assets.hydrate({asset_ref:'never-loaded'},'p'),/could not complete/);
  console.log('PASS a project opens with missing previews blank, keeps their references on save, and draws the theme without the kit');process.exit(0);
})().catch(e=>{console.log('FAIL',e.stack||e.message);process.exit(1)});
