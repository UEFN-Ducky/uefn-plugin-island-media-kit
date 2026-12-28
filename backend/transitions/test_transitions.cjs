// ui/transitions.js: the same sums as backend/transitions/plan.py, and the preview plays both clips over the cut.
const assert=require('assert'),fs=require('fs'),path=require('path'),ui=path.join(__dirname,'..','..','ui');
const window={};new Function('window','console',['ext.js','transitions.js'].map(f=>fs.readFileSync(path.join(ui,f),'utf8')).join('\n;\n'))(window,console);
if(process.argv[2]==='looks'){// for the Python test: the rows, and every reveal and movement worked out here
  const {ROWS,LOOKS,posMap,lookWay,lookEase,pose}=window.IMKTransitions,out={rows:ROWS,maps:{},poses:{}};
  for(const name in LOOKS)for(const d of ['','left','up','down']){const way=lookWay(name,d),pos=LOOKS[name].pos;if(pos&&!/\bl\b/.test(pos))out.maps[name+' '+d]=[...posMap(name,way,32,18)];const v={k:.3,e:lookEase(name,.3,''),dx:{left:-1,right:1}[way]||0,dy:{up:-1,down:1}[way]||0};out.poses[name+' '+d]=[pose(name,'in',v),pose(name,'out',v)]}
  process.stdout.write(JSON.stringify(out));process.exit(0)}
const {cuts,widen,gain}=window.IMKTransitions,EXT=window.IMKExt;
const media={a:{id:'a',kind:'video',duration:3,fps:'30'},b:{id:'b',kind:'video',duration:3,fps:'30'}},md=id=>media[id];
const pair=(patch={},a={})=>[{id:'p',mediaId:'a',track:'v',start:0,in:0,out:2,speed:1,...a},{id:'n',mediaId:'b',track:'v',start:2,in:1,out:3,speed:1,trans:'cross',transDur:.4,transAlign:'center',...patch}];
// 12 frames sit 6 and 6, at the start and the end all on one side.
for(const [align,pre,post] of [['center',6,6],['start',0,12],['end',12,0]]){const r=cuts(pair({transAlign:align}),md,30)[0];assert.deepEqual([r.frames,r.before,r.after],[12,pre,post],align)}
const [a,b]=widen(pair(),md,30);
assert.ok(Math.abs(a.out-2.2)<1e-6&&Math.abs(b.start-1.8)<1e-6&&Math.abs(b.in-.8)<1e-6);
assert.ok(Math.abs(gain(a,2)**2+gain(b,.2)**2-1)<1e-6,'equal power');
// Short footage: the longest that fits; none at all: a hard cut. Without the field nothing changes.
assert.equal(cuts(pair({},{out:2.9}).map((c,i)=>i?{...c,start:2.9}:c),md,30)[0].frames,6);
assert.equal(widen(pair({},{}).map((c,i)=>i?{...c,start:3}:{...c,out:3}),md,30)[1].trans,'none');
const old=pair({transAlign:undefined});assert.equal(widen(old,md,30),old);
// The component draws with the widened clips and gets its own back, also when drawing fails.
let seen=null;const Base=class{constructor(){this.state={clips:pair(),media:Object.values(media)}}md(id){return media[id]}draw(){seen=this.state.clips;if(this.fail)throw Error('x')}sync(){}setClip(id,p){this.patch=p}composite(){}};
const C=EXT.lists.mixins.reduce((B,m)=>m(B),Base),c=new C(),state=c.state;c.draw(2);assert.equal(seen[1].start<2,true);assert.equal(c.state,state);c.fail=true;assert.throws(()=>c.draw(2));assert.equal(c.state,state);
c.setClip('n',{transDir:'',transEase:'in'});assert.deepEqual(JSON.parse(JSON.stringify(c.patch)),{transEase:'in'});
// Every look with every direction draws on a canvas; a centred push moves both clips the same way.
let moves=[],stops=[],handed=0;const canvas=()=>{const g={addColorStop:(at,color)=>stops.push([at,color])},own={translate:(x,y)=>moves.push([x,y])};
  const x=new Proxy(own,{get:(o,k)=>k in o?o[k]:/Gradient$/.test(String(k))?(...n)=>{assert.ok(n.every(Number.isFinite),String(k));return g}:()=>{},set:(o,k,v)=>{o[k]=v;return true}});return{getContext:()=>x}};
globalThis.document={createElement:canvas};
const V=EXT.lists.mixins.reduce((B,m)=>m(B),class extends Base{composite(){handed++}renderClip(){return true}pixelateLayer(){}}),v=new V(),x=canvas().getContext();v.layer=canvas();v.state={...v.state,clips:v.trClips()};
const shot=(c,p,tr,k)=>{moves=[];stops=[];v.composite(x,c,p,1,640,360,tr,k,null,0)};
for(const tr of ['cross','wipe','wipeDown','iris','slide','push','zoom','pixelate','wipeLeft','wipeUp','split','diagonal','clock','slideRight','slideUp','slideDown','whip','zoomOut','spin','blurDissolve'])for(const transDir of ['','left','right','up','down'])for(const k of [0,.5,.999]){
  shot({id:'n',track:'v',transDir,transEase:'inOut',transSoft:.3},k,tr,k);assert.ok(stops.every(([at])=>at>=0&&at<=1),tr);for(let i=1;i<stops.length;i++)assert.ok(stops[i][0]>=stops[i-1][0],tr+' stops in order')}
assert.equal(handed,0);
const [out,into]=widen(pair({trans:'push',transDir:'up',transEase:'linear'}),md,30);
shot(out,2,null,1);assert.ok(Math.abs(moves[0][1]+180)<=1);shot(into,.2,'push',.5);assert.ok(Math.abs(moves[0][1]-180)<=1);
shot({id:'q',track:'v'},.2,'cross',.5);assert.equal(handed,1,'the look without new fields is drawn by the editor');
// What moves is drawn here with and without the fields, on whole pixels like the export.
for(const tr of ['slide','push','whip'])for(const k of [.11,.37,.71]){shot({id:'q',track:'v'},k,tr,k);assert.ok(moves.length&&moves[0].every(Number.isInteger),tr)}
for(const tr of ['cube','flip','pushZoom','tvOff','snapZoom','whipTilt','rgbSplit'])for(const k of [.13,.61]){shot({id:'q',track:'v'},k,tr,k);if(moves.length)assert.ok(moves[0].every(v=>Number.isInteger(v*2)),tr)}
assert.equal(handed,1);
console.log('PASS ui/transitions.js: frames on both sides of the cut, longest length, equal power, preview clips');
