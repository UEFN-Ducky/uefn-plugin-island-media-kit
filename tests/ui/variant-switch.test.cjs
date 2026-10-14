const fs=require('fs'),vm=require('vm'),path=require('path'),assert=require('assert');
// Switching artwork variant A/B must be instant: the other variant's images already came with the
// project, so the swap happens from memory and only the server record follows (queued, quiet).
const code=fs.readFileSync(path.join(__dirname,'..','..','ui','logic.js'),'utf8');
class RC{constructor(p){this.props=p||{};this.state={}}setState(u,cb){const v=typeof u==='function'?u(this.state):u;this.state={...this.state,...v};cb&&cb()}}
const calls=[];
const ctx={console,setTimeout:()=>0,clearTimeout(){},setInterval:()=>0,clearInterval(){},requestAnimationFrame:()=>0,cancelAnimationFrame(){},performance:{now:()=>0},URL:{createObjectURL:()=>'blob:x'},
  React:{Component:RC,createRef:()=>({current:null}),createElement:()=>null},ReactDOM:{createRoot:()=>({render(){}})},document:{getElementById:()=>({})},IMKTemplate:{render:()=>null},
  IMK:{attach(){},detach(){},errorSummary:e=>({message:String(e.message)}),projects:{variant:async(c,k,remove,quiet)=>{calls.push([k,!!remove,!!quiet]);return true}}},
  addEventListener(){},removeEventListener(){}};
ctx.window=ctx;vm.createContext(ctx);vm.runInContext(code,ctx);
const c=new ctx.window.IMKComponent({});
c.state={...c.state,pid:'p',vCur:'A',saveState:'Saved',src:'data:A',out:{logo:'data:logoA'},ownLogo:null,variants:{B:{src:'data:B',out:{logo:'data:logoB'},ownLogo:'data:ownB',logoPos:'top'}}};
c.savedSig=c.persistSig();c.save=async()=>{throw Error('must not save when nothing changed')};
(async()=>{
  await c.switchVariant('B');
  assert.equal(c.state.vCur,'B');assert.equal(c.state.src,'data:B');assert.equal(c.state.out.logo,'data:logoB');assert.equal(c.state.logoPos,'top');
  assert.deepEqual(calls[0],['B',false,true]);
  assert.equal(c.state.variants.A.src,'data:A');assert.equal(c.state.variants.B,undefined);
  await c.switchVariant('A');  // a second click right away is not dropped
  assert.equal(c.state.vCur,'A');assert.equal(c.state.src,'data:A');assert.deepEqual(calls[1],['A',false,true]);
  await c.switchVariant('B');await c.switchVariant('A');await c.switchVariant('B');assert.equal(c.state.vCur,'B');assert.equal(calls.length,5);
  // First click on a variant that is still downloading: it waits for that download, never saves and
  // never takes the slow server path.
  const d=new ctx.window.IMKComponent({});let resolve;
  d.state={...d.state,pid:'q',vCur:'A',saveState:'Saved',src:'data:A',out:{logo:'data:logoA'},variants:{},variantKeys:['B']};
  d.variantsReady={pid:'q',promise:new Promise(r=>{resolve=r})};d.savedSig=d.persistSig();d.save=async()=>{throw Error('must not save')};
  const before=calls.length,click=d.switchVariant('B');
  assert.equal(d.state.variantLoading,'B');resolve({B:{src:'data:B2',out:{logo:'data:logoB2'}}});await click;
  assert.equal(d.state.vCur,'B');assert.equal(d.state.src,'data:B2');assert.equal(d.state.variantLoading,null);assert.deepEqual(calls[before],['B',false,true]);
  assert.equal(d.persistSig(),d.savedSig,'a switch is not an unsaved change');
  console.log('PASS variant A/B switch is instant from memory; the server switch is quiet');
})().catch(e=>{console.error('FAIL',e.message);process.exitCode=1});
