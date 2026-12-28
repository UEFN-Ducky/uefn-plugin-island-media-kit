// The Generate tab: nothing starts without a shown price and a yes, takes side by side, storyboard cards to a video.
const vm=require('vm'),assert=require('assert'),panel=require('./panel-code.cjs');
class RC{constructor(p){this.props=p||{};this.state={}}setState(u,cb){const v=typeof u==='function'?u(this.state):u;this.state={...this.state,...(v||{})};cb&&cb()}}
const calls=[],sent=m=>calls.filter(x=>x[0]===m).map(x=>x[1]);let answers={},timers=[];
const rpc=async(m,p)=>{calls.push([m,p]);const a=answers[m],r=typeof a==='function'?a(p):a||{ok:true,items:[]};if(r.ok===false){const e=Error(r.error);e.code=r.code;e.result=r;throw e}return r};
const IMK={attach(){},detach(){},errorSummary:e=>({message:String(e&&e.message||e)}),hue:()=>'#333',alpha:()=>'#333',artwork:{ensureSoon(){}},voice:{voices:async()=>({voices:[]})},rpc,host:async()=>({ok:true}),
  projects:{put:async p=>p,variant:async()=>true,idle:async()=>{calls.push(['idle'])},refresh:async()=>{calls.push(['refresh'])}}};
const ctx={console,setTimeout:(f,ms)=>{timers.push([f,ms]);return timers.length},clearTimeout(){},setInterval:()=>7,clearInterval(){},requestAnimationFrame:()=>0,cancelAnimationFrame(){},performance:{now:()=>Date.now()},URL:{createObjectURL:()=>'blob:x'},
  React:{Component:RC,createRef:()=>({current:null}),createElement:()=>null},ReactDOM:{createRoot:()=>({render(){}})},document:{getElementById:()=>({}),body:{getAttribute(){},setAttribute(){}}},IMKTemplate:{render:()=>null},IMK,addEventListener(){},removeEventListener(){}};
ctx.window=ctx;vm.createContext(ctx);vm.runInContext(panel(),ctx);
const tick=async()=>{for(let i=0;i<6;i++)await new Promise(r=>setImmediate(r))};
const c=new ctx.window.IMKComponent({});c.draw=c.queue=c.zoomFit=c.seek=()=>{};c.toast=m=>{c.toasted=m};c.save=async()=>{calls.push(['save']);return true};
const pic='data:image/jpeg;base64,AA';
c.state={...c.state,pid:'p',projName:'Duck',tab:'video',lTab:'generate',lOpen:true,t:0,vMode:'trailer',seqs:[{id:'s1',name:'Trailer 1',vMode:'trailer'},{id:'s2',name:'Duck Island',vMode:'trailer',clips:[{id:'h1',kind:'text',text:'Missing shot\nHook',track:'V1',start:0,in:0,out:3,speed:1}],lanes:[{id:'V1',main:true}]}],seqCur:'s1',
  media:[{id:'v1',name:'run.mp4',kind:'video',duration:60,asset_ref:'rv',frames:[pic]},{id:'mus',name:'bed.wav',kind:'audio',duration:30,asset_ref:'rm'}],lanes:[{id:'V1',main:true}],
  clips:[{id:'c1',mediaId:'v1',track:'V1',start:0,in:0,out:4,speed:1},{id:'c2',mediaId:'mus',track:'V1',start:4,in:0,out:4,speed:1},{id:'t1',kind:'text',text:'Title',track:'V1',start:8,in:0,out:2,speed:1}],markers:[],inPt:null,outPt:null,target:24,ga:{},aspect:'16:9',exports:{},sel:[]};
c.H=c.newHist();c.serverSynced();
const bk=()=>c.gnVals(c.state),type=(f,v)=>bk()[f]({target:{value:v,checked:v}});
const maker={id:'mock',kind:'video',label:'Mock Video',models:[],paid:true,capabilities:{modes:['text','image'],durations:[5,10],aspects:['16:9']}};
const quoted=(more={},cost='about 0.40 USD')=>({ok:true,needs_confirm:true,price_known:true,over_ceiling:false,...more,job:{id:'g1',status:'quoted',provider_label:'Mock Video',options:{duration:5},cost:{text:cost,ceiling:{text:'0.40 USD'}},sends:['your description'],rights:{terms:'Yours to use'},retention:'30 days',left_out:[]}});
const A={take:'A',media_id:'v1',name:'run.mp4',original:true,readable:true,in_use:true,duration:60,cost:{text:'Original'},rights:{},mark:''},B={take:'B',media_id:'m2',original:false,readable:true,in_use:false,duration:5,job_id:'g1',prompt:'A duck lands',cost:{text:'0.40 USD'},rights:{provider:'Mock Video'},mark:''};
answers={imk_generate_options:{ok:true,items:[maker]},imk_generate_takes:p=>({ok:true,clip_id:p.clip_id,items:[A],spent:[],keep:'yellow duck'}),imk_generate_status:{ok:true,items:[],unfinished:0,unknown:0},imk_generate_quote:quoted()};
(async()=>{
  // The tab is in the rail and its block is drawn; no clip, no settings.
  let vals=c.renderVals();assert.ok(vals.leftRail.some(r=>r.key==='generate'&&r.label==='Generate'));assert.equal(vals.leftTitle,'Generate');assert.equal(vals.leftBlocks[0].is_generate,true);
  await tick();assert.equal(sent('imk_generate_options').length,1);assert.equal(bk().gnNoShot,true);
  c.setState({sel:['t1']});assert.equal(bk().gnNoShot,true,'a title is not a shot');
  c.setState({sel:['c1']});c.renderVals();await tick();c.renderVals();await tick();assert.equal(sent('imk_generate_takes').length,1,'read once per shot');
  // No words, no price; no price, no way to start.
  let v=bk();assert.equal(v.gnCantAsk,true);assert.equal(v.gnCanMake,false);assert.equal(v.gnKeep,'yellow duck');await v.gnMake();assert.equal(sent('imk_generate_make').length,0);
  type('gnOnPrompt','A duck lands');type('gnOnFirst',true);await bk().gnAsk();
  assert.deepEqual(calls.slice(-3).map(x=>x[0]),['save','idle','imk_generate_quote'],'the shot on screen is saved before it is priced');
  let q=sent('imk_generate_quote')[0];assert.deepEqual([q.clip_id,q.provider,q.reference,q.aspect_ratio,q.keep,q.ceiling],['c1','mock','first_frame','16:9','',0]);
  v=bk();assert.equal(v.gnPrice,'about 0.40 USD');assert.equal(v.gnMakeLabel,'Make again, about 0.40 USD');assert.equal(v.gnQuoteRows.find(r=>r.k==='Kept by the maker').v,'30 days');assert.equal(sent('imk_generate_make').length,0,'a price is not a yes');
  // Any change makes the price void.
  for(const[f,x]of [['gnOnPrompt','A duck flies'],['gnOnKeep',''],['gnOnCeiling','1,5'],['gnOnSeconds','10'],['gnOnFirst',false]]){await bk().gnAsk();const old=bk();assert.equal(old.gnCanMake,true);type(f,x);assert.equal(bk().gnCanMake,false,f);await old.gnMake()}
  await bk().gnAsk();c.setState({sel:['c2']});assert.equal(bk().gnHasQuote,false,'the price belongs to its shot');assert.equal(bk().gnNoMaker,true);await bk().gnMake?.();c.setState({sel:['c1']});
  assert.equal(sent('imk_generate_make').length,0);q=sent('imk_generate_quote').pop();assert.deepEqual([q.keep,q.ceiling,q.duration],[' ',1.5,10]);
  // Over the limit there is no button; an unknown price is said and passed on.
  c.gnSet({});answers.imk_generate_quote=quoted({over_ceiling:true});await bk().gnAsk();assert.equal(bk().gnCanMake,false);assert.match(bk().gnQuoteNote,/more than your limit/);await bk().gnMake();assert.equal(sent('imk_generate_make').length,0);
  c.gnSet({});answers.imk_generate_quote=quoted({price_known:false},'unknown');await bk().gnAsk();assert.equal(bk().gnMakeLabel,'Make again, price not known');
  answers.imk_generate_make={ok:false,code:'may_pay_twice',error:'Already ordered.',job:{id:'g0'}};await bk().gnMake();assert.equal(sent('imk_generate_make')[0].accept_unknown_price,true);
  v=bk();assert.equal(v.gnError,'Already ordered.');assert.equal(v.gnHasTwin,true);assert.equal(v.gnCanMake,false);
  // The yes: made once, followed until the take is there, the project read again.
  c.gnSet({});answers.imk_generate_quote=quoted();answers.imk_generate_make={ok:true,job:{id:'g1',status:'submitting',take:'B'}};answers.imk_generate_status={ok:true,items:[{id:'g1',status:'running',take:'B',cost:{text:'about 0.40 USD'}}],unfinished:1,unknown:0};
  await bk().gnAsk();const before=sent('imk_generate_make').length;await Promise.all([bk().gnMake(),bk().gnMake()]);
  assert.deepEqual(sent('imk_generate_make').slice(before),[{project_id:'p',job_id:'g1',confirm:true,accept_unknown_price:false,again:false}],'two clicks, one call');
  v=bk();assert.equal(v.gnHasQuote,false);assert.equal(v.gnJobRows[0].title,'Take B · Being made');
  answers.imk_generate_takes=p=>({ok:true,clip_id:p.clip_id,items:[A,B],spent:['0.40 USD'],keep:'',before:null,after:{media_id:'mus'}});answers.imk_generate_status={ok:true,items:[{id:'g1',status:'done'}],unfinished:0,unknown:0};
  calls.length=0;await timers.filter(t=>t[1]===3000).pop()[0]();assert.ok(calls.some(x=>x[0]==='refresh'));assert.equal(c.toasted,'A new take is ready');
  // Side by side, with what each cost; use, reject.
  v=bk();assert.deepEqual(Array.from(v.gnTakes,t=>[t.letter,t.cost,t.inUse,t.canUse]),[['A','Original',true,false],['B','0.40 USD',false,true]]);assert.equal(v.gnTakes[0].hasPic,true);assert.equal(v.gnSpent,'0.40 USD');assert.equal(v.gnHasJobs,false);assert.deepEqual(Array.from(v.gnNear,n=>n.label),['This shot','After']);
  answers.imk_generate_use={ok:true,take:'B',short_by:1.5};calls.length=0;await v.gnTakes[1].onUse();assert.equal(calls[0][0],'save');assert.deepEqual([sent('imk_generate_use')[0].take,sent('imk_generate_use')[0].clip_id],['g1','c1']);assert.equal(c.toasted,'Take B is 1.5 s shorter than the shot');
  await bk().gnTakes[1].onMark();assert.equal(sent('imk_generate_note')[0].mark,'rejected');
  // Storyboard: script to cards, own shot into a card, the video opened, a card to its shot.
  const card=(n,more)=>({id:'k'+n,number:n,purpose:n===1?'Hook':'Ending',seconds:3,say:'Hi',show:'A bus',clip_id:'',state:'missing',source:null,media:null,cost:'',take:'',making:0,...more});
  const item=(more={},cards=[card(1),card(2,{state:'ready',media:{id:'v1'}})])=>({id:'st',name:'Duck Island',text:'2 cards, 1 missing',seconds:6,missing:1,sheet:{},brief_lacks:[],sequence_id:'',cards,...more});
  bk().gnViews[1].onClick();v=bk();assert.equal(v.gnFresh,true);assert.equal(v.gnCantPlan,true);type('gnOnText','Hi there.');type('gnOnLocal',true);
  answers.imk_storyboard_make={ok:true,item:item()};answers.imk_storyboard_get=p=>p.story_id?{ok:true,item:item()}:{ok:true,items:[{id:'st',name:'Duck Island',count:2}]};await bk().gnPlan();
  assert.deepEqual([sent('imk_storyboard_make')[0].source,sent('imk_storyboard_make')[0].allow_paid],['script',false]);v=bk();assert.equal(v.gnHasStory,true);assert.equal(v.gnSummary,'2 cards, 1 missing · 6 s');assert.deepEqual(Array.from(v.gnCards,q=>q.state),['Missing','Own shot']);assert.equal(v.gnCards[0].canOpen,false);
  answers.imk_storyboard_edit={ok:true,item:item()};await v.gnCards[0].onOwn({target:{value:'v1'}});assert.equal(sent('imk_storyboard_edit')[0].fields.source.media_id,'v1');
  answers.imk_storyboard_build={ok:true,item:item({sequence_id:'s2'},[card(1,{clip_id:'h1',start:0})])};await bk().gnBuild();assert.equal(c.state.seqCur,'s2');v=bk();assert.equal(v.gnHolesText,'1 placeholder keeps this video from being exported.');assert.equal(v.gnBuildLabel,'Make another video from it');
  v.gnCards[0].onOpen();v=bk();assert.equal(v.gnIsShot,true);assert.equal(v.gnHole,true);assert.equal(v.gnShotName,'Hook');assert.equal(v.gnPromptText,'A bus');assert.equal(v.gnCanFirst,false);
  // A failure is shown and the tab goes on.
  answers.imk_generate_quote={ok:false,code:'local_only',error:'This storyboard uses no paid makers.'};await bk().gnAsk();assert.equal(bk().gnError,'This storyboard uses no paid makers.');assert.equal(c.state.gnBusy,null);
  assert.ok(!/#[0-9a-f]{3,8}\b|rgba?\(|border-left/i.test(['generate.js','generate-template.js'].map(f=>require('fs').readFileSync(__dirname+'/../../ui/'+f,'utf8')).join('')),'theme colours only');
  console.log('PASS Generate tab: price before the yes, void after any change, one call per yes, takes side by side, storyboard to video');
})().catch(e=>{console.error('FAIL',e&&e.stack||e);process.exit(1)});
