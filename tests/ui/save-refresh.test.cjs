const fs=require('fs'),vm=require('vm'),path=require('path'),assert=require('assert');
const {setTimeout,clearTimeout,settled}=require('./settled.cjs')();
// A save at a revision the panel already knows is a couple of small writes: no project read before or
// after it and no artwork render inside it. Change events only reload the open project, only when
// someone else moved it past what the panel has, and the change is merged in place (no reopen).
const root=path.join(__dirname,'..','..');
const listeners={},calls=[],merged=[];let revision=5;
const project=()=>({id:'p',name:'Island',revision,thumbs:{vCur:'A',variants:{}},vCur:'A',variants:{},policy:{},video:{seqs:[{id:'s1',name:'Trailer 1',vMode:'trailer',clips:[]}],seqCur:'s1',media:[]}});
const server={imk_project_get:p=>({ok:true,item:p.project_id==='p'?project():{...project(),id:p.project_id}}),
  imk_project_save:()=>{revision++;return {ok:true,item:project(),revision}},imk_project_list:()=>({ok:true,items:[{id:'p',name:'Island',revision},{id:'q',name:'Other',revision:1}]}),
  imk_policy_attest:()=>{revision++;return {ok:true,item:project(),revision}}};
const ctx={parent:{postMessage:m=>{if(!m.method)return;setTimeout(()=>{let result;if(m.method==='plugin.call'){calls.push(m.params.method);const f=server[m.params.method];result=f?f(m.params.params||{}):{ok:true}}else result={ok:true};listeners.message({data:{channel:'uefn-plugin-ui',id:m.id,ok:true,result}})},0)}},
  document:{createElement:()=>({style:{},getContext:()=>({})}),fonts:{add(){},ready:Promise.resolve(),check:()=>true},body:{appendChild(){},append(){}},getElementById:()=>null},
  CanvasRenderingContext2D:function(){},CanvasGradient:function(){},HTMLCanvasElement:function(){},FontFace:function(){},crypto:{randomUUID:()=>'x',subtle:{}},getComputedStyle:()=>({color:''}),
  URL,Blob,TextEncoder,TextDecoder,atob,btoa,setTimeout,clearTimeout,setInterval,clearInterval,console,Promise,Map,Set,WeakMap,JSON,Math,Date,Object,Array,Error,Number,String,Uint8Array,ArrayBuffer,fetch:async()=>({}),
  addEventListener(t,f){listeners[t]=f},removeEventListener(){},IMKBoot:{uuid:()=>'00000000-0000-4000-8000-000000000000',mark(){},failure(){}}};
ctx.CanvasRenderingContext2D.prototype={};ctx.CanvasGradient.prototype={addColorStop(){}};
ctx.window=ctx;ctx.self=ctx;vm.createContext(ctx);vm.runInContext(fs.readFileSync(path.join(root,'ui/bridge.js'),'utf8'),ctx,{filename:'ui/bridge.js'});
const app={state:{pid:'p',projects:[],vCur:'A',clips:[]},loading:false,inflight:null,pool:{},setState(u,cb){this.state={...this.state,...(typeof u==='function'?u(this.state):u)};cb&&cb()},
  toast(){},forceUpdate(){},queue(){},draw(){},md(){},mergeServer(p){merged.push(p.revision)}};
const event=e=>listeners.message({data:{channel:'uefn-plugin-ui',event:{type:'imk_project_changed',...e}}});
(async()=>{
  ctx.IMK.attach(app);await settled();
  await ctx.IMK.projects.get('p',true);await settled();calls.length=0;
  const rec={id:'p',name:'Island',thumbs:{vCur:'A',variants:{},policy:{0:true}},video:{seqs:project().video.seqs,seqCur:'s1',media:[]}};
  await ctx.IMK.projects.put(rec);
  assert.deepEqual(calls,['imk_policy_attest','imk_project_save'],'a known revision needs no read before or after: '+calls.join(','));
  assert.ok(!calls.some(c=>/artwork/.test(c)),'no artwork render inside a save');
  await settled();calls.length=0;
  event({project_id:'q',revision:2,origin_id:'someone'});await settled();
  assert.ok(!calls.includes('imk_project_get'),'another project changing does not reload the open one');assert.ok(calls.includes('imk_project_list'),'the list row updates');
  calls.length=0;event({project_id:'p',revision:revision,origin_id:'someone'});await settled();
  assert.ok(!calls.includes('imk_project_get'),'an event the panel is already past is ignored');
  event({project_id:'p',revision:revision+1,origin_id:'00000000-0000-4000-8000-000000000000'});await settled();
  assert.ok(!calls.includes('imk_project_get'),'its own saves are ignored');
  revision++;event({project_id:'p',revision,origin_id:'agent'});await settled();
  assert.deepEqual(merged,[revision],'an agent change is merged in place, once');
  console.log('PASS save is two small writes at a known revision; refresh only for the open project, only when moved on, merged in place');
  process.exit(0);
})().catch(e=>{console.error('FAIL',e.stack||e.message);process.exit(1)});
