const fs=require('fs'),vm=require('vm'),path=require('path'),assert=require('assert');
// A UEFN Ducky live group shares the player and the picked clips (live.share, through the group's
// leader): play, pause and seeks made here go to the group, a drag at most 10 times a second; a
// pause of this PC's own (a hidden panel, the end, another sequence) never does. A teammate's value
// lands here without going back out, starts where the group is now, and only on the same sequence.
// The tabs carry data-live-nav with a stable data-live-id, so the group's screen clicks them too.
const ui=path.join(__dirname,'..','..','ui'),code=fs.readFileSync(path.join(ui,'logic.js'),'utf8');
class RC{constructor(p){this.props=p||{};this.state={}}setState(u,cb){const v=typeof u==='function'?u(this.state):u;this.state={...this.state,...v};cb&&cb()}}
let now=1000;const timers=[],shares=[];
const ctx={console,setTimeout:f=>{timers.push(f);return timers.length},clearTimeout(){},setInterval:()=>0,clearInterval(){},requestAnimationFrame:()=>0,cancelAnimationFrame(){},
  performance:{now:()=>now},URL:{createObjectURL:()=>'blob:x'},
  React:{Component:RC,createRef:()=>({current:null}),createElement:()=>null},ReactDOM:{createRoot:()=>({render(){}})},
  document:{getElementById:()=>({}),body:{getAttribute:()=>null,setAttribute(){}}},IMKTemplate:{render:()=>null},
  IMK:{live:true,attach(){},detach(){},errorSummary:e=>({message:String(e.message)}),readiness:async()=>{},
    host:async(method,params)=>{if(method==='live.share'){shares.push(params);return{ok:true}}
      if(method==='live.shared')return{ok:true,values:{player:{value:{pid:'a',seq:'s2',playing:false,t:7},by:{name:'Mo'}}}};return{}}},
  addEventListener(){},removeEventListener(){}};
ctx.window=ctx;vm.createContext(ctx);vm.runInContext(code,ctx);
const c=new ctx.window.IMKComponent({});
c.state={...c.state,pid:'a',seqCur:'s1',tab:'video',playing:false,t:0,sel:[],clips:[{id:'c1'},{id:'c2'}],inPt:null,outPt:null};
c.pool={};c.dur=()=>60;c.scheduleSettle=()=>{};
const players=()=>shares.filter(p=>p.key==='player').map(p=>p.value);
const update=ps=>c.componentDidUpdate({},{...c.state,...ps});
(async()=>{
  c.play();
  assert.deepEqual(players().at(-1),{pid:'a',seq:'s1',playing:true,t:0,at:players().at(-1).at},'play goes to the group');
  now+=200;c.pause('quiet');
  assert.equal(players().length,1,'a pause of this PC\'s own never does');
  now+=200;c.pause();
  assert.equal(players().at(-1).playing,false,'the person\'s pause does');
  now+=200;c.seek(12);
  assert.deepEqual([players().at(-1).playing,players().at(-1).t],[false,12],'a seek does, where it went');
  // A drag: a share at most every 100 ms, and the last place it went always goes.
  const before=players().length;now+=200;c.seek(13);now+=20;c.seek(14);now+=20;c.seek(15);
  assert.equal(players().length,before+1,'the drag\'s first seek at once, the rest wait');
  now+=200;timers.splice(0).forEach(f=>f());
  assert.equal(players().at(-1).t,15,'then where it ended');
  // A teammate's value: lands here, never goes back out, starts where the group is now.
  const n=shares.length;
  c.liveShared({key:'player',value:{pid:'a',seq:'s1',playing:true,t:20,at:Date.now()-2000},by:{name:'Mo',device:'d2'}});
  assert.equal(c.state.playing,true,'plays with the group');
  assert.ok(c.tNow>=21.9&&c.tNow<23,'from where the group is now ('+c.tNow+')');
  assert.equal(shares.length,n,'and isn\'t shared back');
  c.liveShared({key:'player',value:{pid:'a',seq:'s1',playing:false,t:30},by:{name:'Mo',device:'d2'}});
  assert.deepEqual([c.state.playing,c.tNow],[false,30],'pauses with the group');
  c.liveShared({key:'player',value:{pid:'a',seq:'s9',playing:true,t:1},by:{name:'Mo'}});
  c.liveShared({key:'player',value:{pid:'b',seq:'s1',playing:true,t:1},by:{name:'Mo'}});
  c.liveShared({key:'player',value:{pid:'a',seq:'s1',playing:true,t:1},by:{name:'You',me:true}});
  assert.deepEqual([c.state.playing,c.tNow],[false,30],'another sequence, another project or this PC\'s own echo: nothing');
  assert.equal(shares.length,n,'nothing shared meanwhile');
  // Picked clips.
  let ps={...c.state};c.setState({sel:['c2']});c.componentDidUpdate({},ps);
  assert.deepEqual(shares.at(-1),{key:'pick',value:{pid:'a',seq:'s1',sel:['c2']}},'a pick made here goes to the group');
  ps={...c.state};c.liveShared({key:'pick',value:{pid:'a',seq:'s1',sel:['c1','gone']},by:{name:'Mo'}});c.componentDidUpdate({},ps);
  assert.deepEqual(c.state.sel,['c1'],'the group\'s pick lands (clips not here are left out)');
  assert.equal(shares.filter(p=>p.key==='pick').length,1,'and isn\'t shared back');
  // Opening another sequence: its empty pick isn't the group's; what the group plays there comes in.
  ps={...c.state};c.setState({seqCur:'s2',sel:[]});c.componentDidUpdate({},ps);await new Promise(r=>setImmediate(r));
  assert.equal(shares.filter(p=>p.key==='pick').length,1,'no empty pick shared');
  assert.deepEqual([c.state.playing,c.tNow],[false,7],'caught up with the group on that sequence');
  // Not live: nothing goes out.
  ctx.IMK.live=false;const m=shares.length;now+=500;c.play();c.seek(3);
  assert.equal(shares.length,m,'not live: the player is this PC\'s own');
  // Tabs: each one a nav control the group's screen clicks too, with an anchor that matches on every PC.
  const tpl=fs.readFileSync(path.join(ui,'template.js'),'utf8');
  for(const [list,id] of [['tabs','imk-tab-{{ t.key }}'],['leftRail','imk-left-{{ r.key }}'],['rightRail','imk-right-{{ r.key }}']])
    assert.ok(tpl.includes('data-live-nav=\\"\\" data-live-id=\\"'+id+'\\"'),list+' are nav controls with a stable id');
  assert.ok(/\.map\(\(\[k,l,c\]\)=>\(\{key:k,label:l/.test(code)&&/leftRail=LT\.map\(\(\[k,g,l\]\)=>\(\{key:k,/.test(code)&&/rightRail=rTabs\.map\(k=>\(\{key:k,/.test(code),'every tab item carries its key');
  console.log('PASS live group: the player and picked clips go through the leader, tabs are nav controls');
})().catch(e=>{console.error('FAIL',e.stack||e.message);process.exitCode=1});
