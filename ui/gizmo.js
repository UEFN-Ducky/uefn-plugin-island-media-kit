/* On-screen transform handles for the video preview: click a picture, video, motion clip or title
   in the preview to select it, drag it to move, drag a corner to resize, drag the round knob to
   rotate. It snaps to the frame's centre lines (and 15° angles) and writes the clip's x / y / scale
   (titles: size) / rot through setClip, so a drag is one undo step and saves like any other edit.
   The handles live on their own overlay canvas above the preview, never on the canvas that is drawn
   or recorded for an export. Mixed into the panel component. */
(()=>{
'use strict';
const clamp=(v,a,b)=>Math.max(a,Math.min(b,v));
const clen=c=>(c.out-c.in)/(c.speed||1);
const fontCss=f=>f==='Geist Mono'?"'Geist Mono', monospace":"'"+(f||'Geist')+"', sans-serif";
const HANDLE=7,KNOB=26,SNAP=.012;
const rotate=(px,py,ox,oy,a)=>{const c=Math.cos(a),s=Math.sin(a),dx=px-ox,dy=py-oy;return [ox+dx*c-dy*s,oy+dx*s+dy*c]};
const inside=(pt,poly)=>{let hit=false;for(let i=0,j=poly.length-1;i<poly.length;j=i++){const a=poly[i],b=poly[j];if(((a[1]>pt[1])!==(b[1]>pt[1]))&&(pt[0]<(b[0]-a[0])*(pt[1]-a[1])/(b[1]-a[1])+a[0]))hit=!hit}return hit};
let measure=null;

window.IMKGizmoMixin=Base=>class extends Base{
  /* The clip's box on the preview canvas (canvas pixels): its four corners, pivot and angle. */
  gzBox(c,W,H){
    if(!c||c.kind==='audio')return null;
    // An animated clip is boxed where it is drawn now; a drag still edits its base x/y/scale/rot.
    if(c.anim&&c.anim.length&&window.IMKAnim)c=window.IMKAnim.at(c,(this.tNow!=null?this.tNow:(this.state.t||0))-c.start).clip;
    const rot=(c.rot||0)*Math.PI/180;
    if(c.kind==='text'){
      if(!measure)measure=document.createElement('canvas').getContext('2d');
      const u=Math.min(W,H)/720,sz=(c.size||56)*u*(c.scale||1);measure.font=(c.weight||800)+' '+sz+'px '+fontCss(c.font);
      const lines=String(c.text||'').split('\n'),lh=sz*1.12,al=c.align||'center',wm=Math.max(8,...lines.map(l=>measure.measureText(l).width));
      const cy=H*(c.ty!=null?c.ty:.5)+(c.y||0)/100*H,ax=(al==='left'?W*.07:al==='right'?W*.93:W/2)+(c.x||0)/100*W;
      const pad=c.bg?sz*.32:sz*.08,left=(al==='left'?ax:al==='right'?ax-wm:ax-wm/2)-pad,right=left+wm+pad*2,top=cy-lh*lines.length/2-pad*.35,bottom=cy+lh*lines.length/2+pad*.35;
      const corners=[[left,top],[right,top],[right,bottom],[left,bottom]].map(p=>rotate(p[0],p[1],ax,cy,rot));
      return {corners,pivot:[ax,cy],center:rotate((left+right)/2,(top+bottom)/2,ax,cy,rot),rot,text:true};
    }
    const m=this.md&&this.md(c.mediaId);if(!m||m.kind==='audio')return null;
    let sw=m.w||0,sh=m.h||0;const e=this.pool&&this.pool[c.id];if(e&&e.videoWidth){sw=e.videoWidth;sh=e.videoHeight}
    if(!sw||!sh){sw=W;sh=H}
    const fk=c.fit==='cover'?Math.max(W/sw,H/sh):Math.min(W/sw,H/sh),s=c.scale||1,w=sw*fk*s,h=sh*fk*s;
    const cx=W/2+(c.x||0)/100*W,cy=H/2+(c.y||0)/100*H;
    const corners=[[cx-w/2,cy-h/2],[cx+w/2,cy-h/2],[cx+w/2,cy+h/2],[cx-w/2,cy+h/2]].map(p=>rotate(p[0],p[1],cx,cy,rot));
    return {corners,pivot:[cx,cy],center:[cx,cy],rot,text:false};
  }
  /* Clips on screen at the playhead, top lane first (the order a click should pick them in). */
  gzVisible(){
    const s=this.state,t=this.tNow!=null?this.tNow:(s.t||0),out=[];
    for(const l of (s.lanes||[])){if(l.hide||l.lock)continue;
      for(const c of (s.clips||[]))if(c.track===l.id&&t>=c.start&&t<c.start+clen(c))out.push(c)}
    return out;
  }
  gzPoint(e){const cv=this.canvasRef.current,r=cv.getBoundingClientRect();return [(e.clientX-r.left)*cv.width/r.width,(e.clientY-r.top)*cv.height/r.height,cv.width/r.width]}
  /* What is under the pointer: a handle of the selected clip, the selected clip, or another clip. */
  gzHit(p){
    const cv=this.canvasRef.current,W=cv.width,H=cv.height,px=p[2],sel=(this.state.sel||[])[0];
    const chosen=sel&&(this.state.clips||[]).find(c=>c.id===sel),vis=this.gzVisible();
    if(chosen&&vis.includes(chosen)){const b=this.gzBox(chosen,W,H);
      if(b){const k=this.gzKnob(b,px);if(Math.hypot(p[0]-k[0],p[1]-k[1])<=HANDLE*2*px)return {clip:chosen,box:b,mode:'rot'};
        for(let i=0;i<4;i++){const q=b.corners[i];if(Math.hypot(p[0]-q[0],p[1]-q[1])<=HANDLE*2*px)return {clip:chosen,box:b,mode:'scale',corner:i}}
        if(inside(p,b.corners))return {clip:chosen,box:b,mode:'move'}}}
    for(const c of vis){const b=this.gzBox(c,W,H);if(b&&inside(p,b.corners))return {clip:c,box:b,mode:'move'}}
    return null;
  }
  gzKnob(b,px){const top=[(b.corners[0][0]+b.corners[1][0])/2,(b.corners[0][1]+b.corners[1][1])/2],up=[Math.sin(b.rot),-Math.cos(b.rot)];return [top[0]+up[0]*KNOB*px,top[1]+up[1]*KNOB*px]}
  gzDown=e=>{
    if(e.button!==0||this.state.tab!=='video'||this.state.playing)return;
    const p=this.gzPoint(e),hit=this.gzHit(p);
    if(!hit){if((this.state.sel||[]).length&&this.gzShown){this.setState({sel:[]});this.gzDirty=true}return}
    e.preventDefault();e.stopPropagation();
    if(!(this.state.sel||[]).includes(hit.clip.id))this.setState({sel:[hit.clip.id]});
    const c=hit.clip,cv=this.canvasRef.current;try{cv.setPointerCapture(e.pointerId)}catch(_){}
    this.gzDrag={id:c.id,mode:hit.mode,start:p,box:hit.box,x:c.x||0,y:c.y||0,scale:c.scale||1,size:c.size||56,rot:c.rot||0,text:c.kind==='text',ty:c.ty!=null?c.ty:.5,pointer:e.pointerId};
    this.gzDirty=true;
  };
  gzMove=e=>{
    const cv=this.canvasRef.current;if(!cv)return;const p=this.gzPoint(e),d=this.gzDrag;
    if(!d){const hit=this.state.tab==='video'&&!this.state.playing?this.gzHit(p):null;
      cv.style.cursor=!hit?'':hit.mode==='rot'?'grab':hit.mode==='scale'?((hit.corner%2)?'nesw-resize':'nwse-resize'):'move';return}
    e.preventDefault();const W=cv.width,H=cv.height,patch={};this.gzGuides=[];
    if(d.mode==='move'){
      let x=d.x+(p[0]-d.start[0])/W*100,y=d.y+(p[1]-d.start[1])/H*100;
      // Snap the box centre to the frame's centre lines.
      const cx=d.box.center[0]+(x-d.x)/100*W,cy=d.box.center[1]+(y-d.y)/100*H;
      if(Math.abs(cx-W/2)<W*SNAP){x+=(W/2-cx)/W*100;this.gzGuides.push('v')}
      if(Math.abs(cy-H/2)<H*SNAP){y+=(H/2-cy)/H*100;this.gzGuides.push('h')}
      patch.x=Math.round(clamp(x,-500,500)*10)/10;patch.y=Math.round(clamp(y,-500,500)*10)/10;
    }else if(d.mode==='scale'){
      const r0=Math.hypot(d.start[0]-d.box.pivot[0],d.start[1]-d.box.pivot[1])||1,r1=Math.hypot(p[0]-d.box.pivot[0],p[1]-d.box.pivot[1]),k=r1/r0;
      if(d.text)patch.size=Math.round(clamp(d.size*k,4,2000));else patch.scale=Math.round(clamp(d.scale*k,.01,10)*100)/100;
    }else{
      const a0=Math.atan2(d.start[1]-d.box.pivot[1],d.start[0]-d.box.pivot[0]),a1=Math.atan2(p[1]-d.box.pivot[1],p[0]-d.box.pivot[0]);
      let deg=d.rot+(a1-a0)*180/Math.PI;deg=((deg+540)%360)-180;
      const step=e.shiftKey?15:0,near=Math.round(deg/15)*15;if(step?true:Math.abs(deg-near)<2.5)deg=near;
      patch.rot=Math.round(clamp(deg,-180,180));
    }
    this.gzPending={id:d.id,patch};this.gzDirty=true;
  };
  gzUp=e=>{if(!this.gzDrag)return;const cv=this.canvasRef.current;try{cv&&cv.releasePointerCapture(this.gzDrag.pointer)}catch(_){}
    this.gzFlush();this.gzDrag=null;this.gzGuides=[];this.gzDirty=true};
  gzFlush(){const q=this.gzPending;this.gzPending=null;if(q&&this.setClip){this.setClip(q.id,q.patch);this.dirty=true}}
  gzAttach(cv){
    if(this.gzCanvas===cv)return;
    if(this.gzCanvas){const o=this.gzCanvas;o.removeEventListener('pointerdown',this.gzDown);o.removeEventListener('pointermove',this.gzMove);o.removeEventListener('pointerup',this.gzUp);o.removeEventListener('pointercancel',this.gzUp)}
    this.gzCanvas=cv;if(!cv)return;
    cv.addEventListener('pointerdown',this.gzDown);cv.addEventListener('pointermove',this.gzMove);cv.addEventListener('pointerup',this.gzUp);cv.addEventListener('pointercancel',this.gzUp);
    cv.style.touchAction='none';
  }
  gzOverlay(cv){
    const parent=cv.parentElement;if(!parent)return null;
    let o=this.gzLayer;if(!o||o.parentElement!==parent){if(o&&o.parentElement)o.parentElement.removeChild(o);o=document.createElement('canvas');o.className='imk-gizmo';o.setAttribute('aria-hidden','true');
      o.style.cssText='position:absolute;pointer-events:none;z-index:2';parent.appendChild(o);this.gzLayer=o}
    const dpr=window.devicePixelRatio||1,w=Math.round(cv.offsetWidth*dpr),h=Math.round(cv.offsetHeight*dpr);
    if(o.width!==w||o.height!==h){o.width=w;o.height=h;this.gzDirty=true}
    const l=cv.offsetLeft+'px',t=cv.offsetTop+'px',ww=cv.offsetWidth+'px',hh=cv.offsetHeight+'px';
    if(o.style.left!==l||o.style.top!==t||o.style.width!==ww||o.style.height!==hh){o.style.left=l;o.style.top=t;o.style.width=ww;o.style.height=hh;this.gzDirty=true}
    return o;
  }
  /* Called once per animation frame by the panel loop. */
  gizmoTick(){
    const cv=this.canvasRef&&this.canvasRef.current;this.gzAttach(cv||null);if(!cv)return;
    if(this.gzPending)this.gzFlush();
    const o=this.gzOverlay(cv);if(!o)return;
    const s=this.state,sel=(s.sel||[])[0],c=sel&&s.tab==='video'&&!s.playing?(s.clips||[]).find(q=>q.id===sel):null;
    const show=!!(c&&this.gzVisible().includes(c)),key=show?JSON.stringify([c.x,c.y,c.scale,c.size,c.rot,c.ty,c.text,c.align,c.fit,c.id,this.tNow,o.width]):'';
    if(!this.gzDirty&&key===this.gzKey)return;
    this.gzKey=key;this.gzDirty=false;this.gzShown=show;
    const x=o.getContext('2d');x.setTransform(1,0,0,1,0,0);x.clearRect(0,0,o.width,o.height);if(!show)return;
    const b=this.gzBox(c,cv.width,cv.height);if(!b)return;
    const f=o.width/cv.width,dpr=window.devicePixelRatio||1,P=pt=>[pt[0]*f,pt[1]*f];
    x.lineWidth=1.5*dpr;x.strokeStyle='var(--accent)';
    for(const g of (this.gzGuides||[])){x.save();x.setLineDash([6*dpr,6*dpr]);x.beginPath();if(g==='v'){x.moveTo(o.width/2,0);x.lineTo(o.width/2,o.height)}else{x.moveTo(0,o.height/2);x.lineTo(o.width,o.height/2)}x.stroke();x.restore()}
    const cs=b.corners.map(P);x.beginPath();cs.forEach((q,i)=>i?x.lineTo(q[0],q[1]):x.moveTo(q[0],q[1]));x.closePath();x.stroke();
    const knob=P(this.gzKnob(b,1/f*dpr)),top=[(cs[0][0]+cs[1][0])/2,(cs[0][1]+cs[1][1])/2];
    x.beginPath();x.moveTo(top[0],top[1]);x.lineTo(knob[0],knob[1]);x.stroke();
    x.fillStyle='var(--fg-inverse)';
    for(const q of cs){x.beginPath();x.rect(q[0]-HANDLE*dpr/2*1.4,q[1]-HANDLE*dpr/2*1.4,HANDLE*dpr*1.4,HANDLE*dpr*1.4);x.fill();x.stroke()}
    x.beginPath();x.arc(knob[0],knob[1],HANDLE*dpr*.8,0,Math.PI*2);x.fill();x.stroke();
  }
};
})();
