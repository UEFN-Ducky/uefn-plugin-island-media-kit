// On-screen transform handles (ui/gizmo.js): click selects, drag moves, a corner resizes, the knob
// rotates, titles change size, and an animated clip is boxed where it is drawn.
const fs=require('fs'),path=require('path'),vm=require('vm'),assert=require('assert');
const ui=f=>fs.readFileSync(path.join(__dirname,'..','..','ui',f),'utf8');
const measure={font:'',measureText:s=>({width:String(s).length*10})};
const ctx={window:{devicePixelRatio:1},document:{createElement:()=>({getContext:()=>measure})},Math,JSON};
ctx.window.window=ctx.window;
// A clip's own clock: `lasts` stands for a ramp, a freeze or a reversed clip.
ctx.window.IMKExt={length:c=>c.lasts||(c.out-c.in)/c.speed};
vm.createContext(ctx);vm.runInNewContext(ui('anim.js'),{window:ctx.window,Math});
vm.runInContext('window=this.window;'+ui('gizmo.js'),ctx);

function panel(clips,sel=[]){
  const Base=class{constructor(){this.state={tab:'video',playing:false,sel,clips,lanes:[{id:'top'},{id:'V1'}],media:[{id:'m',kind:'video',w:1920,h:1080}],t:0};this.tNow=1;this.pool={};this.patches=[];
    this.canvasRef={current:{width:640,height:360,style:{},getBoundingClientRect:()=>({left:0,top:0,width:320,height:180}),setPointerCapture(){},releasePointerCapture(){}}}}
    setState(p){this.state={...this.state,...(typeof p==='function'?p(this.state):p)}}
    md(id){return this.state.media.find(m=>m.id===id)}
    setClip(id,patch){this.patches.push([id,patch]);this.state.clips=this.state.clips.map(c=>c.id===id?{...c,...patch}:c)}};
  return new (ctx.window.IMKGizmoMixin(Base))();
}
const ev=(x,y,extra={})=>({button:0,clientX:x,clientY:y,pointerId:1,shiftKey:false,preventDefault(){},stopPropagation(){},...extra});
const media=(o={})=>({id:'a',mediaId:'m',track:'V1',start:0,in:0,out:5,speed:1,x:0,y:0,scale:1,rot:0,...o});

// Click selects; drag moves by the dragged share of the frame.
{const p=panel([media()]);p.gzDown(ev(160,90));assert.strictEqual(JSON.stringify(p.state.sel),'["a"]');
 p.gzMove(ev(200,90));p.gzUp(ev(200,90));
 const [id,patch]=p.patches.at(-1);assert.strictEqual(id,'a');assert.strictEqual(patch.x,12.5);assert.strictEqual(patch.y,0)}

// Near the centre line it snaps there.
{const p=panel([media({x:10})],['a']);p.gzDown(ev(176,90));p.gzMove(ev(146,90));p.gzUp(ev(146,90));
 assert.strictEqual(p.patches.at(-1)[1].x,0)}

// A corner resizes about the centre.
{const p=panel([media({scale:.5})],['a']);p.gzDown(ev(80,45));p.gzMove(ev(40,22.5));p.gzUp(ev(40,22.5));
 assert.strictEqual(p.patches.at(-1)[1].scale,.75)}

// The knob above the box rotates (a quarter turn to the right).
{const p=panel([media({scale:.5})],['a']);p.gzDown(ev(160,19));p.gzMove(ev(250,90));p.gzUp(ev(250,90));
 assert.strictEqual(p.patches.at(-1)[1].rot,90)}

// A title's corner changes its size, not its scale.
{const p=panel([{id:'t',kind:'text',text:'HELLO',size:56,track:'top',start:0,in:0,out:5,speed:1,x:0,y:0,ty:.5}],['t']);
 const b=p.gzBox(p.state.clips[0],640,360);const c=b.corners[1];p.gzDown(ev(c[0]/2,c[1]/2));
 p.gzMove(ev((c[0]+(c[0]-320))/2,(c[1]+(c[1]-180))/2));p.gzUp(ev(0,0));
 const patch=p.patches.at(-1)[1];assert.ok(patch.size>100&&patch.size<=112,JSON.stringify(patch));assert.strictEqual(patch.scale,undefined)}

// An animated clip is boxed where it is drawn now.
{const p=panel([media({scale:.5,anim:[{t:0,x:25}]})],['a']);const b=p.gzBox(p.state.clips[0],640,360);
 assert.ok(Math.abs(b.center[0]-480)<1e-6,String(b.center[0]))}

// Clicking empty space clears the selection only once handles were shown; hidden lanes do not hit.
{const p=panel([media({scale:.25})],['a']);p.gzShown=true;p.gzDown(ev(10,10));assert.strictEqual(JSON.stringify(p.state.sel),'[]')}
{const p=panel([media()]);p.state.lanes=[{id:'V1',hide:true}];p.gzDown(ev(160,90));assert.strictEqual(JSON.stringify(p.state.sel),'[]')}

// A clip with its own clock can be picked for as long as it shows, not longer.
{const p=panel([media({lasts:20})]);p.tNow=12;p.gzDown(ev(160,90));assert.strictEqual(JSON.stringify(p.state.sel),'["a"]')}
{const p=panel([media({lasts:2})]);p.tNow=3;p.gzDown(ev(160,90));assert.strictEqual(JSON.stringify(p.state.sel),'[]')}
console.log('gizmo ok');
