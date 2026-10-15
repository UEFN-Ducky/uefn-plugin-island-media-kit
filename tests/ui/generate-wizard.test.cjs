const fs=require('fs'),vm=require('vm'),path=require('path'),assert=require('assert');
// Generate video: + Trailer / + Gameplay open the wizard without creating anything; footage is
// required; Create builds into a NEW video; gameplay plans one take without the shot analysis.
const code=require('./panel-code.cjs')();
class RC{constructor(p){this.props=p||{};this.state={}}setState(u,cb){const v=typeof u==='function'?u(this.state):u;this.state={...this.state,...v};cb&&cb()}}
const calls=[];
const IMK={attach(){},detach(){},errorSummary:e=>({message:String(e.message)}),hue:()=>'#333',alpha:()=>'#333',
  rpc:async(m,p)=>{calls.push(['rpc',m]);if(m==='imk_voices')return {voices:[{id:'windows:David',label:'David',provider:'Windows'}],default:'windows:David'};return {}},
  host:async(m)=>{calls.push(['host',m]);throw Error('unknown method: '+m)},
  trailer:{models:async()=>({models:[]}),plan:async(c,brief,target)=>{calls.push(['plan',brief.video_type,target,brief]);return {kind:brief.video_type,planner:'built-in',sections:[{id:'take',role:'take',name:'Gameplay take',length:30,shots:[{media_id:'v1',in:0,out:30,use:true}]}]}},
    build:async(c,plan,opts)=>{calls.push(['build',!!opts.newSequence,opts.name]);return {clips:1,duration:30}},draft:async()=>null},
  jobs:{analyze:async()=>{calls.push(['analyze']);return true}},media:{pick:async()=>null},assets:{hydrate:async r=>r}};
const ctx={console,setTimeout:(f)=>0,clearTimeout(){},setInterval:()=>0,clearInterval(){},requestAnimationFrame:()=>0,cancelAnimationFrame(){},performance:{now:()=>0},URL:{createObjectURL:()=>'blob:x'},
  React:{Component:RC,createRef:()=>({current:null}),createElement:()=>null},ReactDOM:{createRoot:()=>({render(){}})},document:{getElementById:()=>({})},IMKTemplate:{render:()=>null},IMK,addEventListener(){},removeEventListener(){}};
ctx.window=ctx;vm.createContext(ctx);vm.runInContext(code,ctx);
const c=new ctx.window.IMKComponent({});c.zoomFit=()=>{};c.save=async()=>true;
c.state={...c.state,pid:'p',projName:'Duck',vMode:'trailer',lanes:[{id:'V1',main:true}],clips:[],seqs:[{id:'s1',name:'Trailer 1',vMode:'trailer'}],seqCur:'s1',media:[]};
(async()=>{
  const seqsBefore=JSON.stringify(c.state.seqs);
  await c.openAutoTrailer({kind:'trailer',newSeq:true});
  assert.equal(c.state.atOpen,true);assert.equal(c.state.atStep,'video');assert.equal(c.state.atKind,'trailer');assert.equal(c.state.atNewSeq,true);
  assert.equal(JSON.stringify(c.state.seqs),seqsBefore,'+ Trailer must not create a video before Create');
  c.atNext();c.atNext();assert.equal(c.state.atStep,'footage');
  c.atNext();assert.equal(c.state.atStep,'footage');assert.match(c.state.atError,/Add a recording first/);
  // a recording arrives (e.g. Add your own footage), switch to a gameplay video
  c.setState({media:[{id:'v1',kind:'video',name:'rec.mp4',duration:300,source_kind:'linked',ingest_status:'ready',frames:[]}],atKind:'gameplay_video',atGpMedia:'v1'});
  c.atNext();assert.equal(c.state.atStep,'audio');c.atNext();assert.equal(c.state.atStep,'overview');
  c.atNext();await new Promise(r=>setImmediate(r));
  assert.equal(c.state.atStep,'plan');assert.ok(calls.some(x=>x[0]==='plan'&&x[1]==='gameplay_video'&&x[2]===30));assert.ok(!calls.some(x=>x[0]==='analyze'),'gameplay takes need no shot analysis');
  const brief=calls.find(x=>x[0]==='plan')[3];
  assert.equal(brief.ai_voiceover,false,'gameplay videos never get AI voice-over');assert.deepEqual(brief.models,{plan:'',script:'',images:'none'},'the AI team travels on the brief; empty is built-in, a gameplay video makes no pictures');
  assert.equal(brief.music_media_id,null);assert.equal(brief.voice_media_id,null);assert.equal(brief.voice,'windows:David');
  await c.atBuild();
  assert.deepEqual(calls.find(x=>x[0]==='build'),['build',true,'Duck · gameplay']);assert.equal(c.state.atOpen,false);
  console.log('PASS Generate video: nothing is created until Create; footage required; gameplay plans one take and builds into a new video');
})().catch(e=>{console.error('FAIL',e.message);process.exitCode=1});
