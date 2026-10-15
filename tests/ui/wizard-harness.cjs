// Shared loader for the Generate video wizard tests: the real panel code (wizard, voice-over panel,
// logic.js) in a vm, with a stub IMK bridge and a minimal React. Not a test by itself.
const fs=require('fs'),vm=require('vm'),path=require('path');
const code=require('./panel-code.cjs')();
const root=path.join(__dirname,'..','..');

function wizardTemplate(){const w={IMK_TEMPLATE:'@@IMK_PART_WIZARD@@'};vm.runInNewContext(fs.readFileSync(path.join(root,'ui','template-wizard.js'),'utf8'),{window:w});return w.IMK_TEMPLATE}

// A fresh panel component. `imk` overrides parts of the stub bridge; `calls` records what was asked.
function boot(imk={}){
  const calls=[],toasts=[];
  class RC{constructor(p){this.props=p||{};this.state={}}setState(u,cb){const v=typeof u==='function'?u(this.state):u;if(v)this.state={...this.state,...v};cb&&cb()}}
  const IMK={attach(){},detach(){},errorSummary:e=>({message:String((e&&e.message)||e)}),hue:()=>'#333',alpha:()=>'#333',
    rpc:async(m,p)=>{calls.push(['rpc',m,p]);if(m==='imk_voices')return{voices:[{id:'windows:David',label:'Microsoft David',provider:'Windows'},{id:'eleven:rachel',label:'Rachel',provider:'ElevenLabs'}],default:'windows:David'};
      if(m==='imk_gateway_capabilities')return{ok:true,image_gateways:[{id:'openai.image',label:'GPT Image',model:'gpt-image-1',provider:'OpenAI',available:true},{id:'off.image',label:'Off',available:false}]};
      if(m==='imk_gateway_generate')return{ok:true,state:'assets_persisted',items:[{asset_ref:'img1',mime:'image/png',width:1024,height:1024}],count:1};return{}},
    host:async(m,p)=>{calls.push(['host',m,p]);throw Error('unknown method: '+m)},
    trailer:{plan:async(c,brief,target,seed,ids,draft)=>{calls.push(['plan',brief,target,ids,draft]);return brief.video_type==='gameplay_video'
        ?{kind:'gameplay_video',planner:'built-in',sections:[{id:'take',role:'take',name:'Gameplay take',length:30,shots:[{media_id:ids[0],in:0,out:30,use:true}]}]}
        :{kind:'gameplay',planner:'built-in',sections:[{id:'hook',role:'hook',name:'Hook',length:3,cut_every:1.5,energy:.9,transition:'cross',text:'Duck',shots:[{media_id:ids[0],in:4,out:5.5,use:true}]},{id:'end',role:'end',name:'End card',length:4,cut_every:0,energy:0,transition:'none',text:'',shots:[]}]}},
      build:async(c,plan,opts)=>{calls.push(['build',plan,opts]);return{clips:3,duration:7}},draft:async(c,brief,target,ids,model)=>{calls.push(['draft',model]);return null}},
    jobs:{analyze:async()=>{calls.push(['analyze']);return true}},media:{pick:async()=>null},assets:{hydrate:async r=>r},...imk};
  const ctx={console,setTimeout:(f)=>{Promise.resolve().then(f);return 0},clearTimeout(){},setInterval:()=>0,clearInterval(){},requestAnimationFrame:()=>0,cancelAnimationFrame(){},performance:{now:()=>0},URL:{createObjectURL:()=>'blob:x'},
    React:{Component:RC,createRef:()=>({current:null}),createElement:()=>null},ReactDOM:{createRoot:()=>({render(){}})},document:{getElementById:()=>({})},IMKTemplate:{render:()=>null},IMK,addEventListener(){},removeEventListener(){},
    fetch:async()=>({blob:async()=>({type:'image/png'})}),File:class{constructor(parts,name,o){this.name=name;this.type=(o&&o.type)||''}}};
  ctx.window=ctx;vm.createContext(ctx);vm.runInContext(code,ctx);
  const c=new ctx.window.IMKComponent({});c.zoomFit=()=>{};c.save=async()=>true;c.toast=m=>toasts.push(m);
  c.state={...c.state,pid:'p',projName:'Duck',vMode:'trailer',lanes:[{id:'V1',main:true}],clips:[],seqs:[{id:'s1',name:'Trailer 1',vMode:'trailer'}],seqCur:'s1',media:[]};
  return{c,ctx,IMK,calls,toasts};
}
const tick=()=>new Promise(r=>setImmediate(r));
const frames=n=>Array.from({length:n},(_,i)=>'data:image/jpeg;base64,F'+i);
// A project with every kind of footage the cards must show, two music files and a logo.
const MEDIA=()=>[
  {id:'v1',kind:'video',name:'lobby.mp4',duration:720,url:'blob:v1',frames:frames(8),source_kind:'linked',ingest_status:'ready',scenes:[{start:0,end:10,score:.8},{start:20,end:30,score:.6}]},
  {id:'v2',kind:'video',name:'combat.mp4',duration:75.4,url:null,frames:frames(8),source_kind:'linked',ingest_status:'ready'},
  {id:'v3',kind:'video',name:'capture.mp4',duration:0,url:null,frames:[],source_kind:'linked',ingest_status:'processing',ingest_progress:.34},
  {id:'v4',kind:'video',name:'broken.mov',duration:84,url:null,frames:[],source_kind:'linked',ingest_status:'failed'},
  {id:'v5',kind:'video',name:'hour.mp4',duration:3725,url:'blob:v5',frames:[],source_kind:'linked',ingest_status:'ready'},
  {id:'a1',kind:'audio',name:'sky-run.mp3',duration:95,url:'blob:a1',wave:'data:image/png;base64,W'},
  {id:'a2',kind:'audio',name:'hype.ogg',duration:61,url:null},
  {id:'i1',kind:'image',name:'island-logo.png',url:'blob:i1',frames:['data:image/png;base64,L']}];
module.exports={boot,tick,frames,MEDIA,wizardTemplate};
