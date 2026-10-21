const fs=require('fs'),vm=require('vm'),path=require('path'),assert=require('assert');
// Voice-over panel: the composer generates and records lines that land on the voice-over track at
// the playhead (one undo step each), lines are listed as cards (listen, place, drag, edit and
// re-speak, delete), timeline clips show their words, and IMK.voice.writeLines fits a text model's
// lines to the plan's sections (built-in lines when the model fails).
const code=require('./panel-code.cjs')();
class RC{constructor(p){this.props=p||{};this.state={}}setState(u,cb){const v=typeof u==='function'?u(this.state):u;const prev=this.state;this.state={...this.state,...(v||{})};if(this.componentDidUpdate)this.componentDidUpdate(this.props,prev);cb&&cb()}}
class FakeAudio{constructor(){this.on={}}addEventListener(k,f){this.on[k]=f}pause(){this.paused=true}play(){this.paused=false;this.played=this.src;return Promise.resolve()}}
const calls=[];let hostImpl=async m=>{throw Error('unknown method: '+m)},n=0;
const line=(text,voice,source)=>{n++;return {id:'L'+n,name:'Voice-over - '+text+'.wav',kind:'audio',duration:.5*text.split(/\s+/).length,url:'blob:L'+n,asset_ref:'a'+n,vo:{text,voice,source}}};
const IMK={attach(){},detach(){},errorSummary:e=>({message:String(e&&e.message||e)}),hue:()=>'#333',alpha:()=>'#333',artwork:{ensureSoon(){}},projects:{put:async p=>p,variant:async()=>true},
  voice:{voices:async()=>{calls.push(['voices']);return {voices:[{id:'windows:David',label:'David',provider:'Windows',lang:'en-US'},{id:'plugin:el:rachel',label:'Rachel',provider:'elevenlabs'}],default:'windows:David'}},
    generate:async(c,{text,voice})=>{calls.push(['generate',text,voice]);return line(text,voice,'tts')},
    save:async(c,{b64,mime,text})=>{calls.push(['save',b64,mime,text]);return {...line(text||'take','', 'mic'),duration:1.5}}},
  host:(m,p)=>{calls.push(['host',m,p]);return hostImpl(m,p)}};
const timers=[];
const ctx={console,setTimeout:(f)=>{timers.push(f);return timers.length},clearTimeout(){},setInterval:()=>7,clearInterval(){},requestAnimationFrame:()=>0,cancelAnimationFrame(){},performance:{now:()=>Date.now()},URL:{createObjectURL:()=>'blob:x'},Audio:FakeAudio,
  React:{Component:RC,createRef:()=>({current:null}),createElement:()=>null},ReactDOM:{createRoot:()=>({render(){}})},document:{getElementById:()=>({}),body:{getAttribute(){},setAttribute(){}}},IMKTemplate:{render:()=>null},IMK,addEventListener(){},removeEventListener(){}};
ctx.window=ctx;vm.createContext(ctx);vm.runInContext(code,ctx);
const tick=()=>new Promise(r=>setImmediate(r));
const c=new ctx.window.IMKComponent({});c.draw=()=>{};c.queue=()=>{};c.zoomFit=()=>{};c.toast=m=>{c.toasted=m};
c.state={...c.state,pid:'p',projName:'Duck',lTab:'voice',lOpen:true,t:0,vMode:'trailer',seqs:[{id:'s1',name:'Trailer 1',vMode:'trailer'},{id:'s2',name:'Trailer 2',vMode:'trailer',clips:[],lanes:[{id:'V1',main:true}]}],seqCur:'s1',
  media:[{id:'v1',name:'run.mp4',kind:'video',duration:60,asset_ref:'rv',source_kind:'linked'},{id:'mus',name:'bed.wav',kind:'audio',duration:30,asset_ref:'rm'}],
  lanes:[{id:'V1',main:true,hide:false,mute:false,lock:false},{id:'A1',hide:false,mute:false,lock:false}],
  clips:[{id:'c1',mediaId:'v1',track:'V1',start:0,in:0,out:20,speed:1},{id:'c2',mediaId:'mus',track:'A1',start:0,in:0,out:20,speed:1}],markers:[],inPt:null,outPt:null,target:24,ga:{},aspect:'16:9',exports:{}};
c.H=c.newHist();c.serverSynced();
const panel=()=>c.voPanel(c.state);
const voLane=()=>c.state.lanes.find(l=>l.vo);
const onVo=()=>c.state.clips.filter(x=>voLane()&&x.track===voLane().id).sort((a,b)=>a.start-b.start);
(async()=>{
  // 1. Opening the tab loads the voices once; nothing can be generated without words.
  let bk=panel();assert.equal(bk.voVoicesNote,'Loading voices…');assert.equal(bk.voEmpty,true);assert.equal(bk.voCantGen,true);
  await tick();await tick();bk=panel();
  assert.equal(calls.filter(x=>x[0]==='voices').length,1,'voices load once');
  assert.deepEqual(bk.voVoiceOpts.map(o=>o.v),['windows:David','plugin:el:rachel']);assert.equal(bk.voVoice,'windows:David');
  assert.equal(bk.voVoiceOpts[1].label,'elevenlabs · Rachel');assert.equal(bk.voHasVoicesNote,false);
  // The Voice-over tab has its own header title and line count.
  const vals=c.renderVals();assert.equal(vals.leftTitle,'Voice-over');assert.equal(vals.leftCount,'0');assert.equal(vals.leftBlocks[0].isVoice,true);
  // 2. Generate: the line is spoken, joins the list and lands at the playhead on a new voice-over track under the main track.
  bk.voOnText({target:{value:'Welcome to Duck Island'}});bk.voOnVoice({target:{value:'plugin:el:rachel'}});c.tNow=2.5;
  assert.equal(panel().voCantGen,false);
  await panel().voGenerate();
  assert.deepEqual(calls.find(x=>x[0]==='generate'),['generate','Welcome to Duck Island','plugin:el:rachel']);
  assert.deepEqual(c.state.lanes.map(l=>l.id).slice(0,1),['V1']);assert.ok(c.state.lanes[1].vo,'the voice-over track sits right under the main track');assert.equal(c.state.lanes[2].id,'A1');
  let vo=onVo();assert.equal(vo.length,1);assert.equal(vo[0].start,2.5);assert.equal(vo[0].in,0);assert.equal(vo[0].out,2);assert.equal(vo[0].mediaId,'L1');
  assert.equal(c.state.voDraft,'');assert.match(c.toasted,/0:02\.5/);
  c.commitHistory();assert.equal(c.hist().list.length,1,'the new line and its clip are one undo step');assert.deepEqual(c.hist().list[0].parts.map(p=>p.kind).sort(),['media','seq']);assert.match(c.hist().list[0].label,/Added clip/);
  // Timeline clips of a line show its words, a microphone icon and their own colour.
  const look=c.voClip(vo[0],c.md('L1'));assert.equal(look.label,'Welcome to Duck Island');assert.equal(look.icon,'🎙');assert.match(look.bg,/var\(--amber\)/);
  assert.equal(c.voClip(c.state.clips[1],c.md('mus')),null,'music is not a voice-over clip');
  // 3. A second line that would talk over the first starts when the first ends; music stays on its own track.
  panel().voOnText({target:{value:'Build and battle'}});c.tNow=3;await panel().voGenerate();
  vo=onVo();assert.equal(vo.length,2);assert.ok(Math.abs(vo[1].start-4.5)<1e-3,'starts when the first line ends');
  assert.ok(c.state.clips.some(x=>x.id==='c2'&&x.track==='A1'));
  // 4. The cards: words, voice, length, where it sits; place at playhead; drag onto the timeline.
  bk=panel();assert.equal(bk.voCount,'2');assert.equal(bk.voLines[0].text,'Welcome to Duck Island');assert.equal(bk.voLines[0].meta,'Rachel · 2.0 s');assert.equal(bk.voLines[0].where,'On the timeline at 0:02.5');
  const dt={data:{},setData(k,v){this.data[k]=v}};bk.voLines[0].onDragStart({dataTransfer:dt,preventDefault(){}});assert.equal(dt.data['text/plain'],'media:L1','reuses the media bin drag');
  c.tNow=10;bk.voLines[0].onPlace();assert.equal(onVo().filter(x=>x.mediaId==='L1').length,2);assert.match(panel().voLines[0].where,/2×/);
  // 5. Listen and stop.
  panel().voLines[0].onPlay({stopPropagation(){}});assert.equal(c.state.voPlaying,'L1');assert.equal(c.voAudio.played,'blob:L1');assert.equal(panel().voLines[0].playGlyph,'■');
  panel().voLines[0].onPlay({stopPropagation(){}});assert.equal(c.state.voPlaying,null);
  // 6. Edit and re-speak: the new take replaces the line everywhere; its clips keep their start and take the new length.
  panel().voLines[0].onEdit();bk=panel();assert.equal(bk.voLines[0].editing,true);assert.equal(bk.voLines[0].draft,'Welcome to Duck Island');assert.equal(bk.voLines[0].editVoice,'plugin:el:rachel');assert.equal(bk.voLines[0].draggable,false);
  bk.voLines[0].onDraft({target:{value:'Welcome to Duck Island, the wildest island'}});await panel().voLines[0].onRegen();
  assert.ok(!c.md('L1'),'the old take is gone');const fresh=c.state.media.find(m=>m.vo&&m.vo.text.startsWith('Welcome to Duck Island,'));assert.ok(fresh);
  assert.equal(c.state.media.filter(m=>m.vo).indexOf(fresh),0,'the line keeps its place in the list');
  const refit=c.state.clips.filter(x=>x.mediaId===fresh.id).sort((a,b)=>a.start-b.start);assert.deepEqual(refit.map(x=>[x.start,x.out]),[[2.5,fresh.duration],[10,fresh.duration]]);
  assert.ok(onVo().find(x=>x.mediaId==='L2').start>=2.5+fresh.duration-1e-3,'the next line moves along');
  assert.equal(panel().voLines[0].editing,false);
  // 7. Recording: an app without the recorder says so clearly; with it, Stop saves the take with the typed words.
  await panel().voRecord();assert.match(c.state.voRecNote,/next Ducky update/);assert.equal(panel().voRecording,false);
  hostImpl=async(m,p)=>m==='audio.recordStart'?{id:'rec1'}:m==='audio.recordStop'?{b64:'AAAA',mime:'audio/webm',seconds:1.5}:m==='ui.confirm'?{confirmed:true}:{ok:true};
  panel().voOnText({target:{value:'Thanks for playing'}});c.tNow=20;await panel().voRecord();
  bk=panel();assert.equal(bk.voRecording,true);assert.equal(bk.voRecClock,'0:00');assert.equal(bk.voHasRecNote,false);
  c.tNow=0;await panel().voStop();
  assert.deepEqual(calls.find(x=>x[0]==='save'),['save','AAAA','audio/webm','Thanks for playing']);
  const take=c.state.media.find(m=>m.vo&&m.vo.source==='mic');assert.ok(take);assert.equal(onVo().find(x=>x.mediaId===take.id).start,20,'placed where the playhead was when recording started');
  assert.equal(panel().voLines.find(l=>l.id===take.id).meta,'Microphone · 1.5 s');
  await panel().voRecord();panel().voCancelRec();await tick();assert.ok(calls.some(x=>x[0]==='host'&&x[1]==='audio.recordCancel'&&x[2].id==='rec1'));assert.equal(panel().voRecording,false);
  // 8. Delete removes the line and its clips (after Ducky's confirm).
  const before=panel().voLines.length;await panel().voLines.find(l=>l.id===take.id).onDelete();
  assert.equal(panel().voLines.length,before-1);assert.ok(!c.state.clips.some(x=>x.mediaId===take.id));
  // 9. A locked voice-over track keeps the line in the list without placing it.
  c.setState({lanes:c.state.lanes.map(l=>l.vo?{...l,lock:true}:l)});const clipsBefore=c.state.clips.length;
  panel().voOnText({target:{value:'Locked out line'}});await panel().voGenerate();
  assert.equal(c.state.clips.length,clipsBefore);assert.ok(panel().voLines.some(l=>l.text==='Locked out line'));assert.match(c.toasted,/locked/);
  // 10. Failures show in the panel and never throw.
  IMK.voice.generate=async()=>{throw Error('The elevenlabs voice plugin is not turned on.')};
  panel().voOnText({target:{value:'One more'}});await panel().voGenerate();assert.equal(panel().voError,'The elevenlabs voice plugin is not turned on.');assert.equal(c.state.voBusy,null);
  console.log('PASS Voice-over panel: generate, record, list, place, drag, re-speak, delete; clips show their words');
  await writeLinesChecks();
})().catch(e=>{console.error('FAIL',e&&e.stack||e);process.exit(1)});

async function writeLinesChecks(){
  const root=path.join(__dirname,'..','..'),listeners=[];let answer=()=>({ok:false,error:'no model'}),asked=null,ids=0;
  const bctx={parent:{postMessage:m=>{if(m.method!=='llm.complete')return;asked=m.params;setTimeout(()=>listeners.forEach(f=>f({source:null,data:{channel:m.channel,id:m.id,ok:true,result:answer(m.params)}})),0)}},
    document:{createElement:()=>({style:{},getContext:()=>({})}),fonts:{add(){},ready:Promise.resolve(),check:()=>true},body:{appendChild(){},append(){}},getElementById:()=>null},
    CanvasRenderingContext2D:function(){},CanvasGradient:function(){},HTMLCanvasElement:function(){},FontFace:function(){},crypto:{randomUUID:()=>'x',subtle:{}},getComputedStyle:()=>({color:''}),
    URL,Blob,TextEncoder,TextDecoder,atob,btoa,setTimeout,clearTimeout,setInterval,clearInterval,console,Promise,Map,Set,WeakMap,JSON,Math,Date,Object,Array,Error,Number,String,Uint8Array,ArrayBuffer,
    addEventListener:(k,f)=>{if(k==='message')listeners.push(f)},removeEventListener(){},IMKBoot:{uuid:()=>'id-'+(++ids),mark(){},failure(){}}};
  bctx.CanvasRenderingContext2D.prototype={};bctx.CanvasGradient.prototype={addColorStop(){}};bctx.window=bctx;bctx.self=bctx;vm.createContext(bctx);
  vm.runInContext(fs.readFileSync(path.join(root,'ui','bridge.js'),'utf8'),bctx,{filename:'ui/bridge.js'});
  const V=bctx.IMK.voice;assert.equal(typeof V.writeLines,'function');assert.equal(typeof V.generate,'function');assert.equal(typeof V.save,'function');
  const plan={kind:'gameplay',brief:{title:'Duck Island',island_code:'1234-5678-9012',ai_voiceover:true,voice:'windows:David'},sections:[{id:'hook',role:'hook',name:'Hook',length:3},{id:'f1',role:'feature',name:'Feature 1',length:4},{id:'montage',role:'montage',name:'Action montage',length:9},{id:'end',role:'end',name:'End card',length:4}],
    voiceover:[{id:'vo-hook',section_id:'hook',text:'Welcome to Duck Island.',at:.3,voice:'windows:David'}]};
  const brief={title:'Duck Island',idea:'Build forts, battle friends',island_code:'1234-5678-9012',ai_voiceover:true,voice:'windows:Zira'};
  // The model's lines are fitted: one per section, inside it, with the brief's voice.
  answer=()=>({ok:true,model:'gpt-test',text:'Here: {"lines":[{"section_id":"hook","text":"Drop into Duck Island!","at":0.2},{"section_id":"hook","text":"Second hook line","at":1},{"section_id":"f1","text":"Build forts in seconds.","at":99},{"section_id":"end","text":"Code 1234-5678-9012.","at":16.4},{"text":"","at":5}]}'});
  let out=await V.writeLines({},{brief,plan,model:'gpt-test'});
  assert.equal(asked.model,'gpt-test');const sent=JSON.parse(asked.user);assert.deepEqual(sent.sections.map(s=>[s.id,s.start,s.length]),[['hook',0,3],['f1',3,4],['montage',7,9],['end',16,4]]);
  assert.deepEqual(out.voiceover.map(l=>[l.section_id,l.text,l.at,l.voice]),[['hook','Drop into Duck Island!',.2,'windows:Zira'],['f1','Build forts in seconds.',6.5,'windows:Zira'],['end','Code 1234-5678-9012.',16.4,'windows:Zira']]);
  assert.equal(out.voiceover_writer,'ai:gpt-test');assert.equal(out.brief.ai_voiceover,true);assert.equal(out.brief.voice,'windows:Zira');assert.equal(out.sections,plan.sections,'the plan is otherwise unchanged');
  // A failing model keeps the plan's built-in lines; with none, the bridge writes them.
  answer=()=>({ok:false,error:'model offline'});
  out=await V.writeLines({},{brief,plan,model:''});assert.equal(out.voiceover_writer,'built-in');assert.match(out.voiceover_error,/model offline/);assert.equal(out.voiceover[0].text,'Welcome to Duck Island.');
  out=await V.writeLines({},{brief,plan:{...plan,voiceover:undefined},model:''});
  assert.deepEqual(out.voiceover.map(l=>l.section_id),['hook','f1','end']);assert.equal(out.voiceover[1].text,'Build forts.');assert.match(out.voiceover[2].text,/1234-5678-9012/);
  // Gameplay videos have no voice-over.
  const gp={kind:'gameplay_video',sections:[{id:'take',length:30}]};assert.equal(await V.writeLines({},{brief,plan:gp}),gp);
  console.log('PASS IMK.voice.writeLines fits the model\'s lines to the sections and falls back to built-in lines');
}
