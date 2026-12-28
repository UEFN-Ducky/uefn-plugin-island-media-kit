const fs=require('fs'),vm=require('vm'),path=require('path'),assert=require('assert');
const {setTimeout,clearTimeout,settled}=require('./settled.cjs')();
// A teammate's changes synced into the same copy (UEFN Ducky's team sync, reason "synced") are merged into
// the open project: it stays open. Only a switch of whose data it is (reason "switched", or an older Ducky
// that sends no reason) starts over on the project list. This PC's own qa.* items never sync, so a note
// listing only those is ignored. The app's own push of that name (it lists "plugins": every sync round,
// lock and mode change) is not for panels and never closes the project; the panel doesn't subscribe to it.
const root=path.join(__dirname,'..','..');
const listeners={},calls=[],merged=[];let revision=5,subscribed=null;
const project=()=>({id:'p',name:'Island',revision,thumbs:{vCur:'A',variants:{}},vCur:'A',variants:{},policy:{},video:{seqs:[{id:'s1',name:'Trailer 1',vMode:'trailer',clips:[]}],seqCur:'s1',media:[]}});
const server={imk_project_get:p=>({ok:true,item:{...project(),id:p.project_id}}),
  imk_project_list:()=>({ok:true,items:[{id:'p',name:'Island',revision}]})};
const ctx={parent:{postMessage:m=>{if(!m.method)return;if(m.method==='plugin.subscribe')subscribed=m.params.types;setTimeout(()=>{let result;if(m.method==='plugin.call'){calls.push(m.params.method);const f=server[m.params.method];result=f?f(m.params.params||{}):{ok:true}}else result={ok:true};listeners.message({data:{channel:'uefn-plugin-ui',id:m.id,ok:true,result}})},0)}},
  document:{createElement:()=>({style:{},getContext:()=>({})}),fonts:{add(){},ready:Promise.resolve(),check:()=>true},body:{appendChild(){},append(){}},getElementById:()=>null},
  CanvasRenderingContext2D:function(){},CanvasGradient:function(){},HTMLCanvasElement:function(){},FontFace:function(){},crypto:{randomUUID:()=>'x',subtle:{}},getComputedStyle:()=>({color:''}),
  URL,Blob,TextEncoder,TextDecoder,atob,btoa,setTimeout,clearTimeout,setInterval,clearInterval,console,Promise,Map,Set,WeakMap,JSON,Math,Date,Object,Array,Error,Number,String,Uint8Array,ArrayBuffer,fetch:async()=>({}),
  addEventListener(t,f){listeners[t]=f},removeEventListener(){},IMKBoot:{uuid:()=>'00000000-0000-4000-8000-000000000000',mark(){},failure(){}}};
ctx.CanvasRenderingContext2D.prototype={};ctx.CanvasGradient.prototype={addColorStop(){}};
ctx.window=ctx;ctx.self=ctx;vm.createContext(ctx);vm.runInContext(fs.readFileSync(path.join(root,'ui/bridge.js'),'utf8'),ctx,{filename:'ui/bridge.js'});
const app={state:{pid:'p',tab:'video',projects:[],vCur:'A',clips:[]},loading:false,inflight:null,pool:{},setState(u,cb){this.state={...this.state,...(typeof u==='function'?u(this.state):u)};cb&&cb()},
  toast(){},forceUpdate(){},queue(){},draw(){},md(){},pause(){},mergeServer(p){merged.push(p.revision)}};
const scope=e=>listeners.message({data:{channel:'uefn-plugin-ui',event:{type:'plugin_scope_changed',scope:{kind:'shared',label:'test'},...e}}});
(async()=>{
  ctx.IMK.attach(app);await settled();
  await ctx.IMK.projects.get('p',true);await settled();calls.length=0;
  scope({reason:'synced',keys:['qa.boot.1','qa.panel.2']});await settled();
  assert.deepEqual(calls,[],'only this PC\'s own qa items: nothing to read');
  revision++;scope({reason:'synced',keys:['project.p','sequence.p.s1']});await settled();
  assert.equal(app.state.pid,'p','a teammate\'s change keeps the project open');
  assert.equal(app.state.tab,'video','and the tab the person is on');
  assert.ok(calls.includes('imk_project_list')&&calls.includes('imk_project_get'),'the list and the open project are read again: '+calls.join(','));
  assert.deepEqual(merged,[revision],'merged in place, once');
  calls.length=0;revision++;scope({reason:'synced'});await settled();
  assert.equal(app.state.pid,'p','no keys (unknown): read it all, still open');assert.deepEqual(merged.slice(-1),[revision]);
  assert.ok(Array.isArray(subscribed)&&!subscribed.includes('plugin_scope_changed'),"the app's raw scope push is not subscribed: "+subscribed);
  for(const raw of [{plugins:[],synced:true},{plugins:['island-media-kit'],status:true},{plugins:['forge'],switched:true}]){
    listeners.message({data:{channel:'uefn-plugin-ui',event:{type:'plugin_scope_changed',...raw}}});await settled();
    assert.equal(app.state.pid,'p',"the app's raw push "+JSON.stringify(raw)+' keeps the project open');assert.equal(app.state.tab,'video');
  }
  scope({reason:'switched'});await settled();
  assert.equal(app.state.pid,null,'a switch of whose data it is starts over');
  app.state.pid='p';scope({});await settled();
  assert.equal(app.state.pid,null,'an older Ducky without a reason: starts over as before');
  console.log('PASS team sync: a teammate\'s change merges into the open project; only a switch starts over');
  process.exit(0);
})().catch(e=>{console.error('FAIL',e.stack||e.message);process.exit(1)});
