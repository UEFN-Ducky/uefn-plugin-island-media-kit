const fs=require('fs'),vm=require('vm'),path=require('path'),assert=require('assert');
// Follow in a UEFN Ducky live group: the host's screen comes as the window event ducky-live-goto
// (detail.view = their data-live-view, "<project>:<tab>"), and the panel opens that project and tab.
// Anything else (another PC's text) is ignored; a project not here yet is left for the next try.
const code=fs.readFileSync(path.join(__dirname,'..','..','ui','logic.js'),'utf8');
class RC{constructor(p){this.props=p||{};this.state={}}setState(u,cb){const v=typeof u==='function'?u(this.state):u;this.state={...this.state,...v};cb&&cb()}}
const listeners={};
const ctx={console,setTimeout:()=>0,clearTimeout(){},setInterval:()=>0,clearInterval(){},requestAnimationFrame:()=>0,cancelAnimationFrame(){},performance:{now:()=>0},URL:{createObjectURL:()=>'blob:x'},
  React:{Component:RC,createRef:()=>({current:null}),createElement:()=>null},ReactDOM:{createRoot:()=>({render(){}})},document:{getElementById:()=>({})},IMKTemplate:{render:()=>null},
  IMK:{attach(){},detach(){},errorSummary:e=>({message:String(e.message)}),readiness:async()=>{}},
  addEventListener(t,f){listeners[t]=f},removeEventListener(t,f){if(listeners[t]===f)delete listeners[t]}};
ctx.window=ctx;vm.createContext(ctx);vm.runInContext(code,ctx);
const c=new ctx.window.IMKComponent({}),opened=[];
c.state={...c.state,pid:'a',tab:'thumbs',projects:[{id:'a',name:'A'},{id:'b',name:'B'}]};
c.openProject=async p=>{opened.push(p.id);c.setState({pid:p.id})};c.save=async()=>true;
const go=view=>listeners['ducky-live-goto']({detail:{view}});
(async()=>{
  ctx.addEventListener('ducky-live-goto',c.onLiveGoto);  // as componentDidMount does
  await go('b:video');
  assert.deepEqual(opened,['b'],'the host\'s project opens');assert.equal(c.state.tab,'video','on the host\'s tab');
  await go('b:rules');
  assert.deepEqual(opened,['b'],'same project: only the tab changes');assert.equal(c.state.tab,'rules');
  for(const bad of ['', 'b', ':video', 'b:<img>', 'b:video:x', 'nope:video']) await go(bad);
  assert.deepEqual(opened,['b'],'nothing else opens');assert.equal(c.state.tab,'rules','and the tab stays');
  await go('b:home');assert.equal(c.state.tab,'home','the host is on the project list');
  await go('list:thumbs');assert.equal(c.state.tab,'home','no project open on the host: the list too');
  console.log('PASS live Follow opens the host\'s project and tab, nothing else');
})().catch(e=>{console.error('FAIL',e.stack||e.message);process.exitCode=1});
