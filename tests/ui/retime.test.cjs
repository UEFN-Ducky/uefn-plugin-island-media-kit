// ui/retime.js: a clip's length is the integral of its ramp, trims and splits keep the curve on the footage,
// and dragging a point, freezing and reversing change the clip on the timeline while it happens.
const fs=require('fs'),path=require('path'),vm=require('vm'),assert=require('assert');
const ui=f=>fs.readFileSync(path.join(__dirname,'..','..','ui',f),'utf8'),on={};
const ctx={console,setTimeout:()=>0,clearTimeout(){},requestAnimationFrame:()=>0,performance:{now:()=>0},document:{createElement:()=>({getContext:()=>({})}),elementFromPoint:()=>null},IMK:{hue:()=>''},React:{Component:class{},createRef:()=>({current:null})},
  addEventListener:(t,f)=>{(on[t]=on[t]||new Set()).add(f)},removeEventListener:(t,f)=>on[t]?.delete(f)};
ctx.window=ctx;vm.createContext(ctx);for(const f of ['ext.js','editor/model.js','editor/timeline.js','editor/inspector.js','retime.js'])vm.runInContext(ui(f),ctx,{filename:f});
const R=ctx.IMKRetime,E=ctx.IMKExt,near=(a,b,e=1e-6,why='')=>assert.ok(Math.abs(a-b)<=e,why+' '+a+' is not '+b),plain=x=>JSON.parse(JSON.stringify(x));
const clip=(o={})=>({id:'a',mediaId:'m',track:'V1',start:0,in:0,out:4,speed:1,volume:1,opacity:1,...o});
const slow=[{t:1,v:1,e:'smooth'},{t:1.7,v:.3,e:'smooth'},{t:2.3,v:.3,e:'smooth'},{t:3,v:1}];
const sum=(c,n=200000)=>{let a=0;const h=(c.out-c.in)/n;for(let i=0;i<n;i++)a+=h/R.speedAt(c,c.in+(i+.5)*h);return a};

// A clip nobody retimed keeps the plain clock.
assert.ok(!R.retimed(clip({speed:2})));assert.equal(E.length(clip({speed:2})),2);assert.ok(!R.retimed(clip({kind:'text',rev:true})));
// Length = the integral of the ramp; straight: ln(2) for 1 to 2 over one second.
near(R.length(clip({out:1,ramp:[{t:0,v:1},{t:1,v:2}]})),Math.LN2,1e-12);
for(const c of [clip({ramp:slow}),clip({ramp:slow,speed:2,in:.5,out:3.2}),clip({ramp:[{t:1,v:2,e:'hold'},{t:2,v:.5}]})])near(R.length(c),sum(c),1e-4,'length');
// Source and time are each other's opposite, forwards and backwards; the source never jumps.
for(const c of [clip({ramp:slow}),clip({ramp:slow,rev:true}),clip({rev:true,speed:.5})]){const L=R.length(c);let last=null;
  for(let i=0;i<=400;i++){const p=L*i/400,s=R.source(c,p);near(R.when(c,s),p,1e-6,'when');if(last!=null)assert.ok(c.rev?s<last:s>last);last=s}
  near(R.source(c,0),c.rev?4:0);near(R.source(c,L),c.rev?0:4,1e-9);const p=L*.4,d=1e-5;near((R.source(c,p+d)-R.source(c,p-d))/(2*d),R.rate(c,p),1e-3,'rate')}
near(R.length(clip({ramp:slow,rev:true})),R.length(clip({ramp:slow})),1e-9);
// A freeze stands still for exactly its time.
{const c=clip({hold:[{t:2,d:1}]});near(R.length(c),5);near(R.source(c,1.5),1.5);near(R.source(c,2.5),2);assert.equal(R.rate(c,2.5),0);near(R.source(c,3.5),2.5);near(R.when(c,2),2)}
{const c=clip({rev:true,hold:[{t:3,d:1}]});near(R.source(c,1.5),3);near(R.source(c,3),2)}
// Cut anywhere: both parts together play what the whole one played.
for(const c of [clip({ramp:slow}),clip({ramp:slow,rev:true}),clip({ramp:slow,hold:[{t:2,d:1}]}),clip({rev:true,ramp:slow,hold:[{t:2,d:1},{t:1,d:.5}]})])for(const at of [.4,.5,.55,.8]){const L=R.length(c),p=L*at,[a,b]=R.cut(c,p);near(R.length(a),p,2e-3,'before the cut');near(R.length(a)+R.length(b),L,4e-3,'both');
  for(let i=1;i<20;i++){const q=L*i/20;if(Math.abs(q-p)>.01)near(q<p?R.source(a,q):R.source(b,q-p),R.source(c,q),4e-3,'picture')}}
// A new point leaves the curve where it was; the first one brings its two ends.
{const a=R.addPoint(clip({speed:2}),1);assert.equal(a.ramp.length,3);assert.equal(a.i,1);near(R.length(clip({speed:2,ramp:a.ramp})),2)}

// ---------- in the panel ----------
let Panel=E.mixins.reduce((B,m)=>m(B),ctx.IMKInspectorMixin(ctx.IMKTimelineMixin(class{
  constructor(clips,o={}){this.tNow=0;this.steps=0;this.said=[];this.state={clips,markers:[],lanes:[{id:'V1',main:true}],media:[{id:'m',kind:'video',duration:10,frames:['0','1','2','3','4','5','6','7','8','9'],wave:'w'}],sel:['a'],pps:100,snap:false,ripple:false,scr:{sx:0,cw:3000},...o}}
  setState(p,then){const v=typeof p==='function'?p(this.state):p;if(v)this.state={...this.state,...v};then?.()}commitHistory(){this.steps++}toast(t){this.said.push(t)}})));
const ev=(x,y,el)=>({button:0,clientX:x,clientY:y,shiftKey:true,currentTarget:el,target:{},stopPropagation(){},preventDefault(){}}),move=(x,y)=>[...on.mousemove].forEach(f=>f(ev(x,y))),up=()=>[...on.mouseup].forEach(f=>f(ev(0,0)));
const graph={closest:()=>graph,getBoundingClientRect:()=>({left:0,top:0,width:200,height:100})};
const kit={Bk:vm.runInContext('Bk',ctx),S:(label,key)=>({label,key}),SG:(label,opts,cur,fn)=>({label,opts,cur,fn})},tab=p=>p.rtBlocks(p.state,p.state.clips[0],kit),block=(p,kind)=>tab(p).find(b=>b['is_'+kind]),first=p=>p.state.clips[0];

// Dragging a point down slows the footage: the clip grows while the mouse moves and the next clip makes room.
{const p=new Panel([clip({ramp:[{t:0,v:1},{t:2,v:1},{t:4,v:1}]}),clip({id:'b',start:4})]);block(p,'ramp').points[1].onDown(ev(100,50,graph));
  move(100,60);const one=E.length(first(p));assert.ok(one>4.2,'longer: '+one);move(100,75);const two=E.length(first(p));assert.ok(two>one+.3,'longer still: '+two);near(p.state.clips[1].start,two,1e-4);
  move(100,51);assert.ok(E.length(first(p))<one);near(p.state.clips[1].start,E.length(first(p)),1e-4,'the drag starts from where it began');move(150,75);near(first(p).ramp[1].t,3,.01);up();assert.equal(on.mousemove.size,0);assert.equal(p.steps,1,'one undo step')}
// Clicking the line adds a point there and drags it at once; a double click removes it, below two points the ramp is gone.
{const p=new Panel([clip()]);block(p,'ramp').onAdd(ev(50,50,graph));assert.equal(first(p).ramp.length,3);near(first(p).ramp[1].t,1);near(E.length(first(p)),4);move(50,25);assert.ok(E.length(first(p))<4);up();
  const stop={stopPropagation(){}};block(p,'ramp').points[1].onRemove(stop);assert.equal(first(p).ramp.length,2);block(p,'ramp').points[1].onRemove(stop);assert.ok(!('ramp' in first(p)),'a default is not stored')}
// Freeze here holds 1 s; again on the same picture, 2 s; its length can be typed; the marker behind it stays on its picture.
{const p=new Panel([clip()],{markers:[1,3]});p.tNow=2;p.rtFreeze('a');near(E.length(first(p)),5);near(E.at(first(p),2.5),2);assert.deepEqual(plain(p.state.markers),[1,4]);p.rtFreeze('a');near(E.length(first(p)),6);
  let f=block(p,'rtrow').fields[0];f.onFocus({currentTarget:{}});f.onChange({target:{value:'0,5'}});block(p,'rtrow').fields[0].onBlur();near(E.length(first(p)),4.5);block(p,'rtrow').onRemove();assert.ok(!('hold' in first(p)));
  p.tNow=50;p.rtFreeze('a');assert.equal(p.said.length,1);assert.ok(!('hold' in first(p)))}
// Reversed and back; ready curves; linked sound gets the same change; ripple closes the gap again.
{const p=new Panel([clip({link:'x'}),clip({id:'s',track:'A1',link:'x'}),clip({id:'b',start:4})],{ripple:true}),pick=(label,v)=>tab(p).find(b=>b.label===label).fn(v);
  pick('Direction',true);assert.equal(p.state.clips.filter(c=>c.rev).length,2);near(E.at(first(p),0),4);pick('Direction',false);assert.ok(!('rev' in first(p)));pick('Slow parts in the export','flow');assert.equal(first(p).sampling,'flow');pick('Slow parts in the export','sharp');assert.ok(!('sampling' in first(p)));
  p.tNow=2;pick('','slow');near(R.speedAt(first(p),2),.3);const L=E.length(first(p));assert.ok(L>5);const of=id=>p.state.clips.find(c=>c.id===id);near(E.length(of('s')),L);near(of('b').start,L,1e-4);pick('','off');near(of('b').start,4,1e-4)}
// A locked track keeps its clip; with ripple a track in sync moves along; the speed buttons still set the speed.
{const p=new Panel([clip()],{lanes:[{id:'V1',main:true,lock:true}]});p.tNow=2;p.rtFreeze('a');assert.ok(!('hold' in first(p)));assert.equal(p.said.length,1)}
{const p=new Panel([clip(),clip({id:'t',track:'T',start:4})],{ripple:true,lanes:[{id:'V1',main:true},{id:'T',sync:true}]});p.tNow=2;p.rtFreeze('a');near(p.state.clips.find(c=>c.id==='t').start,5);
  tab(p).find(b=>b.label==='Presets').fn(2);assert.equal(first(p).speed,2)}
// Trimming a reversed clip: its right end is the footage's beginning, and the start stays on its picture.
{const p=new Panel([clip({in:2,out:6,rev:true})]);p.trimDown(first(p),'r')(ev(400,0));move(300,0);up();near(first(p).in,3);near(first(p).out,6);p.trimDown(first(p),'r')(ev(300,0));move(900,0);up();near(first(p).in,0);
  p.trimDown(first(p),'l')(ev(0,0));move(200,0);up();near(first(p).out,4);near(first(p).start,2)}
{const c=clip({ramp:slow}),p=new Panel([c]),L=R.length(c);p.trimDown(first(p),'l')(ev(0,0));move(200,0);up();near(first(p).start,2,1e-3);near(first(p).in,R.source(c,2),1e-3);near(first(p).start+E.length(first(p)),L,1e-3)}
// Split at the playhead; plain clips go the old way.
{const c=clip({ramp:slow,rev:true}),p=new Panel([c]),L=R.length(c);p.splitAt(['a'],2);const[a,b]=p.state.clips;assert.notEqual(a.id,b.id);near(b.start,2);near(b.start+E.length(b),L,3e-3);assert.equal(a.out,4);assert.equal(b.in,0)}
{const p=new Panel([clip()]);p.splitAt(['a'],1);assert.equal(p.state.clips[0].out,1);assert.equal(p.state.clips[1].in,1)}
// The clip on the timeline: pictures and sound in the new order, a point to drag; a plain clip has none of it.
{const p=new Panel([clip({rev:true,ramp:slow}),clip({id:'b',start:20})]),row=p.laneVals(p.state,{clips:p.state.clips,lanes:p.state.lanes,pps:100,dur:30}).laneRows[1],[a,b]=row.clips;
  assert.equal(a.tiles[0].img,'url(3)');assert.ok(a.rt.waves.every(w=>w.flip==='scaleX(-1)'));assert.equal(a.rt.points.length,4);assert.ok(a.sub.includes('reversed'));assert.ok(!b.rt&&b.hasWave);
  const bar={parentElement:{getBoundingClientRect:()=>({left:0,top:0,width:R.length(first(p))*100,height:40})}},before=E.length(first(p));a.rt.points[1].onDown(ev(300,20,bar));move(300,36);assert.ok(E.length(first(p))>before);up()}
// The tab replaces the plain Speed tab, for footage and sound only.
assert.deepEqual(plain(E.lists.right.map(t=>[t.key,t.kinds])),[['speed',['video','audio']]]);
console.log('PASS ui/retime.js: length is the integral of the ramp; drag, freeze, reverse, trim and split keep picture and time together');
