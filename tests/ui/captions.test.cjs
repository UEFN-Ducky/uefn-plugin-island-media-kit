// The Captions tab: deleting words cuts the video in one undo step, pauses go, a short is made, a corrected
// caption never touches a clip, and the preview shows captions exactly where the export does (captions-fixture.json).
const fs=require('fs'),vm=require('vm'),assert=require('assert');
const code=require('./panel-code.cjs')(),fixture=JSON.parse(fs.readFileSync(__dirname+'/captions-fixture.json','utf8'));
class RC{constructor(p){this.props=p||{};this.state={}}setState(u,cb){const v=typeof u==='function'?u(this.state):u;const prev=this.state;this.state={...this.state,...(v||{})};if(this.componentDidUpdate)this.componentDidUpdate(this.props,prev);cb&&cb()}}
const timers=[],puts=[],calls=[];let answer=()=>({});
const ctx={console,setTimeout:f=>{timers.push(f);return timers.length},clearTimeout(){},setInterval:()=>0,clearInterval(){},requestAnimationFrame:()=>0,cancelAnimationFrame(){},performance:{now:()=>Date.now()},URL:{createObjectURL:()=>'blob:x',revokeObjectURL(){}},Blob,
  React:{Component:RC,createRef:()=>({current:null}),createElement:()=>null},ReactDOM:{createRoot:()=>({render(){}})},document:{activeElement:null,getElementById:()=>({}),createElement:()=>({style:{},click(){},remove(){}}),body:{appendChild(){},getAttribute(){},setAttribute(){}}},IMKTemplate:{render:()=>null},
  IMK:{attach(){},detach(){},fontsReady:true,on(){},errorSummary:e=>({message:String(e.message)}),artwork:{ensureSoon(){}},rpc:async(name,p)=>{calls.push([name,p]);return answer(name,p)},projects:{put:async p=>{puts.push(p);return p},idle:async()=>{},refresh:async()=>{},variant:async()=>true}},
  addEventListener(){},removeEventListener(){}};
ctx.window=ctx;vm.createContext(ctx);vm.runInContext(code,ctx);
const flush=()=>{while(timers.length)timers.shift()()},tick=()=>new Promise(r=>setImmediate(r)),same=(a,b,m)=>assert.deepEqual(JSON.parse(JSON.stringify(a)),b,m),near=v=>Math.round(v*1000)/1000;
const X=ctx.IMKCaptions;
const word=(index,start,end,text,confidence=90)=>({index,count:1,start,end,text,confidence,speaker:'Speaker 1'});
const WORDS=[word(0,.5,.8,'Welcome'),word(1,.8,1.4,'home.'),word(2,3,3.4,'Cut'),word(3,3.4,3.7,'this'),word(4,3.7,4.2,'out.',40),word(5,4.5,4.9,'Then'),word(6,4.9,5.5,'jump!',91)];
function fresh(extra={}){const c=new ctx.IMKComponent({});c.draw=()=>{};c.queue=()=>{};c.toast=m=>{c.toasted=m};c.seek=t=>{c.tNow=t;c.sought=t};
  c.state={...c.state,pid:'p',projName:'Island',saveState:'Saved',policy:{},vCur:'A',out:{},lTab:'captions',lOpen:true,sel:[],
    media:[{id:'m1',name:'talk.mp4',kind:'video',duration:10,asset_ref:'a1',source_kind:'linked'},{id:'m2',name:'song.mp3',kind:'audio',duration:10,asset_ref:'a2',source_kind:'linked',music:{}}],
    seqs:[{id:'s1',name:'Trailer 1',vMode:'trailer',captions:{tracks:[{id:'t1',name:'Captions',lang:'en',kind:'verbatim',show:true,style:{},cues:[{id:'c1',m:'m1',s:500,e:1800,text:'Welcome home.',w:[0,300]},{id:'c2',m:'m1',s:3000,e:4500,text:'Cut this out.',w:[0,400,700]},{id:'c3',m:'m1',s:4500,e:5900,text:'Then jump!',w:[0,400]}]}]}}],seqCur:'s1',
    clips:[{id:'v',mediaId:'m1',track:'V1',start:0,in:0,out:10,speed:1},{id:'song',mediaId:'m2',track:'A1',start:0,in:0,out:10,speed:1}],markers:[],lanes:[{id:'V1',main:true},{id:'A1'}],inPt:null,outPt:null,vMode:'trailer',target:24,ga:{},aspect:'16:9',exports:{},...extra};
  c.cpFor='p';c.cpDocs={m1:{words:WORDS,item:{}}};c.H=c.newHist();c.serverSynced();return c}
const clips=c=>c.state.clips.filter(q=>q.track==='V1').map(q=>[near(q.start),near(q.in),near(q.out)]);
(async()=>{
  // The preview and the export agree on every caption: same cuts, ramps, mutes, line breaks and lit words.
  for(const q of fixture.cases){ctx.IMKExt.lists.clocks.length=0;if(q.ramp)ctx.IMKExt.timing({match:()=>true,length:()=>5,source:(_,p)=>p*p*10/25,rate:()=>1});
    const rows=X.pieces(q.seq,q.track),style={mode:q.mode,chars:q.chars};
    same(X.looks(rows,style).map(l=>[Math.round(l[0]*100)/100,Math.round(l[1]*100)/100,l[2],l[3]]),q.looks,q.name)}
  ctx.IMKExt.lists.clocks.length=0;

  // A sentence is taken out of the video, and one undo brings it back.
  let c=fresh();c.cpPick(4);assert.equal(near(c.sought),3.701,'a click goes there');c.cpPickPart(c.cpMemo.parts[1]);
  same(c.cpPicked(),[2,4]);assert.equal(c.cpTextVals(c.state).cpPickText,'3 words · 1.2 s');
  c.cpDelete();same(clips(c),[[0,0,3],[3,4.5,10]]);assert.equal(c.state.clips.find(q=>q.id==='song').out,10,'music on a track that is not synced stays');
  same(X.pieces(c.state,c.cpTrack()).map(r=>r.text),['Welcome home.','Then jump!'],'captions follow');assert.equal(near(X.pieces(c.state,c.cpTrack())[1].start),3);
  flush();await tick();assert.equal(c.hist().list.length,1,'one step');assert.equal(puts.length,1,'and it is saved');
  await c.undo();same(clips(c),[[0,0,10]]);assert.equal(X.pieces(c.state,c.cpTrack()).length,3);
  await c.redo();assert.equal(clips(c).length,2);

  // The sound of the same recording on its own track, and a synced track, go along; a locked one refuses.
  c=fresh({lanes:[{id:'V1',main:true},{id:'A1',sync:true}],clips:[{id:'v',mediaId:'m1',track:'V1',start:0,in:0,out:10,speed:1,muted:true},{id:'a',mediaId:'m1',track:'A1',start:0,in:0,out:10,speed:1},{id:'later',mediaId:'m2',track:'A1',start:10,in:0,out:2,speed:1}]});
  c.cpPickPart((c.cpWords(),c.cpMemo.parts[1]));c.cpDelete();same(clips(c),[[0,0,3],[3,4.5,10]]);same(c.state.clips.filter(q=>q.track==='A1').map(q=>near(q.start)),[0,3,8.5]);
  c=fresh({lanes:[{id:'V1',main:true,lock:true},{id:'A1'}]});c.cpPick(2);c.cpDelete();same(clips(c),[[0,0,10]]);assert.equal(c.toasted,'This track is locked');
  c=fresh();ctx.IMKExt.timing({match:q=>q.id==='v',length:()=>10,source:(_,p)=>p,rate:()=>1});c.cpPick(2);c.cpDelete();same(clips(c),[[0,0,10]]);assert.ok(/speed ramp/.test(c.toasted));ctx.IMKExt.lists.clocks.length=0;

  // Pauses: all in one step, a little of each stays.
  c=fresh();assert.equal(c.cpTextVals(c.state).cpPausesLabel,'Remove 1 pause · 1.4 s');c.cpPauses();same(clips(c),[[0,0,1.525],[1.525,2.875,10]]);assert.equal(c.toasted,'1 pause removed');assert.equal(c.cpTextVals(c.state).cpHasPauses,false);
  flush();assert.equal(c.hist().list.length,1);await c.undo();same(clips(c),[[0,0,10]]);

  // Search goes from match to match.
  c=fresh();c.state.cpFind='jum';c.cpNext();assert.equal(near(c.sought),4.901);assert.equal(c.state.cpHits,'1 of 1');c.state.cpFind='cut this';c.cpNext();same(c.cpPicked(),[2,3]);c.state.cpFind='castle';c.cpNext();assert.equal(c.state.cpHits,'Not said');

  // A short: just the picked words, upright, with its captions; the video it came from is as it was.
  c=fresh();c.cpPick(5);c.cpPick(6,true);c.cpShort();assert.equal(c.state.aspect,'9:16');same(clips(c),[[0,4.4,5.8]]);assert.equal(c.state.clips.find(q=>q.track==='V1').fit,'cover');same(X.pieces(c.state,c.cpTrack()).map(r=>[near(r.start),r.text]),[[.1,'Then jump!']]);
  assert.equal(c.state.seqs.find(q=>q.id==='s1').clips.length,2);flush();await c.undo();assert.equal(c.state.seqs.length,1);

  // Correcting a caption or a word changes no clip.
  c=fresh();const before=JSON.stringify(c.state.clips);c.state.cpDraft={id:'c2',text:' Cut  this right out. '};c.cpWrite('c2');let cue=c.cpTrack().cues[1];assert.equal(cue.text,'Cut this right out.');assert.equal(cue.w.length,4);assert.equal(cue.lock,true);assert.equal(cue.e,4500);
  flush();assert.equal(JSON.stringify(c.state.clips),before);assert.equal(c.hist().list.length,1);await c.undo();assert.equal(c.cpTrack().cues[1].text,'Cut this out.');
  answer=name=>name==='imk_transcript_get'?{item:{},words:WORDS,next_offset:null}:{ok:true};c.cpPick(2);c.cpPick(4,true);c.state.cpFix='Cut that.';await c.cpFixSave();same(calls.find(q=>q[0]==='imk_transcript_correct')[1],{project_id:'p',media_id:'m1',index:2,text:'Cut that.',count:3});assert.equal(JSON.stringify(c.state.clips),before);
  // Looks, and a track taken away leaves nothing behind.
  c.cpCueVals(c.state).cpPresets[2].onClick();assert.equal(c.cpTrack().style.mode,'word');c.cpCueVals(c.state).cpRemove();assert.ok(!('captions' in c.state.seqs[0]));

  // Sound goes to a paid service only after the button that says so.
  c=fresh();c.cpDocs={m1:{none:true}};calls.length=0;answer=(name,p)=>{if(name==='imk_transcribe'&&!p.approve)throw Object.assign(Error('none here'),{code:'engine_unavailable',result:{engines:[{id:'openai',label:'OpenAI',local:false}]}});return name==='imk_transcribe'?{state:'done'}:{item:{},words:WORDS,next_offset:null}};
  assert.equal(c.cpTextVals(c.state).cpCanHear,true);await c.cpHear();assert.ok(!calls.some(q=>q[1].approve));const v=c.cpTextVals(c.state);assert.ok(/OpenAI/.test(v.cpAskText)&&/0:10\.0/.test(v.cpAskText),v.cpAskText);await v.cpAskYes();assert.ok(calls.some(q=>q[1].approve===true&&q[1].engine==='openai'));assert.equal(c.cpTextVals(c.state).cpHasWords,true);

  // The preview paints the shown track, nothing between captions, nothing when it is off.
  c=fresh();const drawn=[];const x=new Proxy({measureText:t=>({width:t.length*10})},{get:(o,k)=>k in o?o[k]:k==='fillText'?t=>drawn.push(t):()=>{},set:(o,k,v2)=>{o[k]=v2;return true}});
  c.cpDraw(x,1,1280,720);same(drawn,['Welcome','home.']);drawn.length=0;c.cpDraw(x,2.5,1280,720);same(drawn,[]);c.cpStyle(()=>({show:false}));c.cpDraw(x,1,1280,720);same(drawn,[]);

  // Every value the markup reads is there.
  const blocks=[];new Function('window','IMKExt',fs.readFileSync(__dirname+'/../../ui/captions-template.js','utf8'))({}, {block:(_,h)=>blocks.push(h)});const has=new Set();c=fresh();for(const cpView of['text','cues']){for(const track of[true,false]){if(!track)c.state.seqs=[{id:'s1'}];Object.keys(c.cpVals({...c.state,cpView})).forEach(k=>has.add(k))}c=fresh()}
  for(const[,k]of blocks[0].matchAll(/\bbk\.(\w+)/g))assert.ok(has.has(k),'the markup reads '+k);
  console.log('PASS captions tab: cut by text with one undo, twins and synced tracks, pauses, search, shorts, corrections without cuts, approval, preview equals export');
})().catch(e=>{console.error('FAIL',e.stack||e.message);process.exitCode=1});
