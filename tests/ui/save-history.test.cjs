const fs=require('fs'),vm=require('vm'),path=require('path'),assert=require('assert');
// Saving follows content, not object identity: re-rendered previews, refreshes, theme pushes and tab
// changes never save. Every real change becomes one labelled history step that Ctrl+Z / Ctrl+Y undo
// and redo, per video too, and a change made by an AI agent is merged in without a save back.
const code=fs.readFileSync(path.join(__dirname,'..','..','ui','logic.js'),'utf8');
class RC{constructor(p){this.props=p||{};this.state={}}setState(u,cb){const v=typeof u==='function'?u(this.state):u;const prev=this.state;this.state={...this.state,...(v||{})};if(this.componentDidUpdate)this.componentDidUpdate(this.props,prev);cb&&cb()}}
const timers=[],puts=[];
const ctx={console,setTimeout:(f,ms)=>{timers.push(f);return timers.length},clearTimeout(){},setInterval:()=>0,clearInterval(){},requestAnimationFrame:()=>0,cancelAnimationFrame(){},performance:{now:()=>Date.now()},URL:{createObjectURL:()=>'blob:x'},
  React:{Component:RC,createRef:()=>({current:null}),createElement:()=>null},ReactDOM:{createRoot:()=>({render(){}})},document:{getElementById:()=>({}),body:{getAttribute(){},setAttribute(){}}},IMKTemplate:{render:()=>null},
  IMK:{attach(){},detach(){},errorSummary:e=>({message:String(e.message)}),artwork:{ensureSoon(){}},projects:{put:async p=>{puts.push(p);return p},variant:async()=>true}},
  addEventListener(){},removeEventListener(){}};
ctx.window=ctx;vm.createContext(ctx);vm.runInContext(code,ctx);
const flush=()=>{while(timers.length)timers.shift()()};
const tick=()=>new Promise(r=>setImmediate(r));
function fresh(){const c=new ctx.window.IMKComponent({});c.draw=()=>{};c.queue=()=>{c.queued=(c.queued|0)+1};c.toast=m=>{c.toasted=m};
  const clip=(id,start)=>({id,mediaId:'m1',track:'V1',start,in:0,out:2,speed:1});
  c.state={...c.state,pid:'p',projName:'Island',saveState:'Saved',src:'data:image/png;base64,AAAA',box:{x:.2,y:.6,w:.6,h:.2},out:{logo:'data:L1'},policy:{},vCur:'A',
    media:[{id:'m1',name:'run.mp4',kind:'video',asset_ref:'a1',source_kind:'linked'}],
    seqs:[{id:'s1',name:'Trailer 1',vMode:'trailer'},{id:'s2',name:'Gameplay 1',vMode:'gameplay',clips:[],lanes:[{id:'V1',main:true}]}],seqCur:'s1',
    clips:[clip('c1',0),clip('c2',2)],markers:[],lanes:[{id:'V1',main:true}],inPt:null,outPt:null,vMode:'trailer',target:24,ga:{},aspect:'16:9',exports:{}};
  c.H=c.newHist();c.serverSynced();return c}
(async()=>{
  // 1. Nothing stored changed: no save, whatever else moves.
  let c=fresh();
  c.setState({out:{logo:'data:L2'}});c.setState({tab:'video'});c.setState({t:3});c.setState({media:c.state.media.map(m=>({...m}))});flush();await tick();
  assert.equal(puts.length,0,'re-render, tab change, playhead and identical media rows never save');
  assert.equal(await c.save(),true);assert.equal(puts.length,0,'save() with nothing new is free');
  // 2. A real edit saves once; the same content is not saved twice.
  c.setState({box:{x:.25,y:.6,w:.6,h:.2}});flush();await tick();
  assert.equal(puts.length,1,'a real edit saves');assert.equal(c.persistSig(),c.savedSig);
  c.setState({box:{x:.25,y:.6,w:.6,h:.2}});flush();await tick();assert.equal(puts.length,1,'equal content in a new object does not save');
  // 3. History: the edit is a labelled step; undo and redo restore it.
  const H=c.hist();assert.equal(H.list.length,1);assert.equal(H.list[0].label,'Moved logo selection');
  await c.undo();assert.equal(c.state.box.x,.2);assert.ok(c.queued,'artwork re-renders after an undo');
  flush();await tick();assert.equal(puts.length,2,'the undo is saved');
  await c.redo();assert.equal(c.state.box.x,.25);flush();await tick();assert.equal(puts.length,3);
  c.setState({src:null});flush();assert.equal(H.list[H.list.length-1].label,'Removed picture');
  await c.undo();assert.ok(c.state.src.startsWith('data:image/png'),'Ctrl+Z brings the picture back');
  // 4. Videos: a deleted clip, a deleted video, per-video history.
  c=fresh();const H2=c.hist();
  c.edit(st=>({clips:st.clips.filter(x=>x.id!=='c2')}));flush();
  assert.equal(H2.list[0].label,'Deleted clip “run.mp4”');assert.ok(H2.list[0].parts.some(p=>p.kind==='seq'&&p.id==='s1'));
  c.edit(()=>({seqs:c.seqList().filter(q=>q.id!=='s2')}));flush();
  assert.equal(H2.list[1].label,'Deleted video “Gameplay 1”');
  await c.undo();assert.ok(c.state.seqs.some(q=>q.id==='s2'),'undo brings the deleted video back');
  await c.undo();assert.equal(c.state.clips.length,2,'and then the deleted clip');
  await c.redo();assert.equal(c.state.clips.length,1);
  // Per video: going back in Trailer 1 leaves the thumbnails alone.
  c.setState({box:{x:.3,y:.6,w:.6,h:.2}});flush();
  await c.histJump(null,'seq:s1');assert.equal(c.state.clips.length,2,'Trailer 1 is back to how it was opened');assert.equal(c.state.box.x,.3,'the thumbnail edit stays');
  const rows=c.histVals(c.state);assert.ok(rows.histFilters.some(f=>f.label==='Trailer 1'));assert.equal(rows.histRows[rows.histRows.length-1].label,'Start');
  // 5. Media removal and its undo.
  c=fresh();c.edit(st=>({media:[],clips:[]}));flush();const last=c.hist().list.pop();c.hist().list.push(last);
  assert.ok(/Removed “run.mp4”/.test(last.label),last.label);await c.undo();assert.equal(c.state.media.length,1);assert.equal(c.state.clips.length,2);
  // 6. An AI agent's change is merged in, shown as an AI step, and not saved back.
  flush();await tick();c=fresh();const before=puts.length;
  const server={id:'p',name:'Island',revision:9,thumbs:{...Object.fromEntries(['src','box'].map(k=>[k,c.state[k]])),out:{logo:'data:L1'}},video:{media:c.state.media,seqs:[{...c.seqList()[0],clips:[...c.state.clips,{id:'c3',mediaId:'m1',track:'V1',start:4,in:2,out:4,speed:1}]},c.seqList()[1]],seqCur:'s1'}};
  c.mergeServer(server);flush();await tick();
  assert.equal(c.state.clips.length,3,'the agent clip is on screen');assert.equal(puts.length,before,'no save back');
  const ai=c.hist().list.pop();assert.equal(ai.source,'ai');assert.ok(ai.label.startsWith('AI: Added clip'),ai.label);
  // A local unsaved edit survives the merge and is saved on top.
  c=fresh();c.setState({clips:c.state.clips.slice(0,1)});c.mergeServer({...server,video:{...server.video,seqs:[c.seqList()[0],{...c.seqList()[1],name:'Gameplay renamed'}]}});flush();await tick();
  assert.equal(c.state.clips.length,1,'local edit kept');assert.ok(c.state.seqs.some(q=>q.name==='Gameplay renamed'),'agent rename merged');
  console.log('PASS saves follow content (no save on re-render, tab, refresh); history labels, undo/redo, per-video jump, media undo, AI merge');
})().catch(e=>{console.error('FAIL',e.stack||e.message);process.exitCode=1});
