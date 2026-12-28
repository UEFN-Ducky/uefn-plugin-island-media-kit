/* On-screen transform handles for the video preview: click a picture, video, motion clip or title
   in the preview to select it, drag it to move, drag a corner to resize, drag the round knob to
   rotate. It snaps to the frame's centre lines (and 15° angles) and writes the clip's x / y / scale
   (titles: size) / rot through setClip, so a drag is one undo step and saves like any other edit.
   With the Transform tab on Crop or Shape the handles cut the edges or pull the corners instead. Guides
   (safe areas, thirds) are drawn here too.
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
/* What crop, corner pin, width and height, skew and anchor do to a clip's picture: the same math as
   backend/transform/shape.py. (u, v) is a point of the picture, 0 to 1 from its top left. */
const UNIT=[[0,0],[1,0],[1,1],[0,1]],ONE=[1,0,0,0,1,0,0,0,1],num=(v,d)=>v==null?d:v;
const Shape=window.IMKShape={
  mul:(a,b)=>a.map((_,i)=>{const r=i-i%3,c=i%3;return a[r]*b[c]+a[r+1]*b[c+3]+a[r+2]*b[c+6]}),
  inv(m){const[a,b,c,d,e,f,g,h,i]=m,t=a*(e*i-f*h)-b*(d*i-f*g)+c*(d*h-e*g);return Math.abs(t)<1e-9?null:[e*i-f*h,c*h-b*i,b*f-c*e,f*g-d*i,a*i-c*g,c*d-a*f,d*h-e*g,b*g-a*h,a*e-b*d].map(v=>v/t)},
  at(m,x,y){const w=m[6]*x+m[7]*y+m[8]||1e-9;return[(m[0]*x+m[1]*y+m[2])/w,(m[3]*x+m[4]*y+m[5])/w]},
  crop:c=>['l','t','r','b'].map(k=>(c.crop&&c.crop[k])||0),
  pins:c=>UNIT.map((p,i)=>[p[0]+(c.corners?c.corners[i][0]:0),p[1]+(c.corners?c.corners[i][1]:0)]),
  convex:p=>p.every((a,i)=>{const b=p[(i+1)%4],c=p[(i+2)%4];return(b[0]-a[0])*(c[1]-b[1])-(b[1]-a[1])*(c[0]-b[0])>1e-3}),
  pinned(c){if(!c.corners)return ONE;const[[x0,y0],[x1,y1],[x2,y2],[x3,y3]]=Shape.pins(c),a=x1-x2,b=x3-x2,s=x0-x1+x2-x3,d=y1-y2,e=y3-y2,t=y0-y1+y2-y3,n=a*e-b*d,g=(s*e-b*t)/n,h=(a*t-s*d)/n;
    return[x1-x0+g*x1,x3-x0+h*x3,x0,y1-y0+g*y1,y3-y0+h*y3,y0,g,h,1]},
  slant(c){const sx=num(c.sx,1),sy=num(c.sy,1),t=d=>Math.tan(num(d,0)*Math.PI/180);return[sx,t(c.skx)*sy,t(c.sky)*sx,sy]},
  // Width, height, skew and anchor; without the corners.
  flat(c,w,h){const[a,b,d,e]=Shape.slant(c),ax=num(c.ax,.5),ay=num(c.ay,.5);return[a*w,b*h,-a*ax*w-b*ay*h,d*w,e*h,-d*ax*w-e*ay*h,0,0,1]},
  // (u, v) -> pixels of the frame, for a picture that is w x h there at 100 %.
  frame(c,w,h,W,H,corners=true){const s=num(c.scale,1),f=c.flip?-1:1,r=num(c.rot,0)*Math.PI/180,C=Math.cos(r)*s,S=Math.sin(r)*s;
    const m=Shape.mul([C*f,-S,W/2+num(c.x,0)/100*W,S*f,C,H/2+num(c.y,0)/100*H,0,0,1],Shape.flat(c,w,h));return corners?Shape.mul(m,Shape.pinned(c)):m},
  outline(c,m,cut=true){const[l,t,r,b]=cut?Shape.crop(c):[0,0,0,0];return[[l,t],[1-r,t],[1-r,1-b],[l,1-b]].map(p=>Shape.at(m,p[0],p[1]))},
  // x and y that keep the picture where it is when the anchor goes to ax, ay.
  anchorTo(c,ax,ay,w,h,W,H){const m=Shape.frame({...c,x:0,y:0},w,h,W,H,false),u=ax-num(c.ax,.5),v=ay-num(c.ay,.5),k=n=>Math.round(n*1e4)/1e4;
    return{ax,ay,x:k(num(c.x,0)+(m[0]*u+m[1]*v)/W*100),y:k(num(c.y,0)+(m[3]*u+m[4]*v)/H*100)}},
  // How far the pulled corners reach past the picture, as a factor around its middle.
  reach:c=>Math.max(1,...Shape.pins(c).map(p=>2*Math.max(Math.abs(p[0]-.5),Math.abs(p[1]-.5)))),
  isShaped:c=>!!(c.corners||c.crop||[c.sx,c.sy].some(v=>v!=null&&v!==1)||[c.ax,c.ay].some(v=>v!=null&&v!==.5)||c.skx||c.sky),
  /* The picture with pulled corners, drawn as a net of small triangles: a canvas can only slant. */
  warp(cv,src,sw,sh,c){const k=Math.min(1,1920/Math.max(sw,sh)),R=Shape.reach(c),w=sw*k,h=sh*k,N=14;cv.width=Math.max(2,Math.round(w*R));cv.height=Math.max(2,Math.round(h*R));
    const x=cv.getContext('2d'),P=Shape.pinned(c),[l,t,r,b]=Shape.crop(c),ox=cv.width/2-w/2,oy=cv.height/2-h/2,pt=(i,j)=>{const u=l+(1-r-l)*i/N,v=t+(1-b-t)*j/N,q=Shape.at(P,u,v);return[u*sw,v*sh,ox+q[0]*w,oy+q[1]*h]};
    const tri=(A,B,C)=>{const mx=(A[2]+B[2]+C[2])/3,my=(A[3]+B[3]+C[3])/3;x.save();x.beginPath();
      // A little larger than it is, so no seams show between neighbours.
      for(const q of [A,B,C]){const dx=q[2]-mx,dy=q[3]-my,g=1+.8/(Math.hypot(dx,dy)||1);x.lineTo(mx+dx*g,my+dy*g)}x.clip();
      const d=(B[0]-A[0])*(C[1]-A[1])-(C[0]-A[0])*(B[1]-A[1]),f=i=>{const p=((B[i]-A[i])*(C[1]-A[1])-(C[i]-A[i])*(B[1]-A[1]))/d,q=((C[i]-A[i])*(B[0]-A[0])-(B[i]-A[i])*(C[0]-A[0]))/d;return[p,q,A[i]-p*A[0]-q*A[1]]},X=f(2),Y=f(3);
      x.transform(X[0],Y[0],X[1],Y[1],X[2],Y[2]);x.drawImage(src,0,0,sw,sh);x.restore()};
    for(let j=0;j<N;j++)for(let i=0;i<N;i++){const A=pt(i,j),B=pt(i+1,j),C=pt(i+1,j+1),D=pt(i,j+1);tri(A,B,C);tri(A,C,D)}
    return{src:cv,sw:cv.width,sh:cv.height}},
  // Just before the picture is drawn, w x h around the middle.
  place(x,c,w,h){const[a,b,d,e]=Shape.slant(c);x.transform(a,d,b,e,0,0);x.translate(-(num(c.ax,.5)-.5)*w,-(num(c.ay,.5)-.5)*h);
    if(c.corners){const R=Shape.reach(c);x.scale(R,R)}else if(c.crop){const[l,t,r,q]=Shape.crop(c);x.beginPath();x.rect(-w/2+l*w,-h/2+t*h,(1-l-r)*w,(1-t-q)*h);x.clip()}},
  // Preview only; drawn on the overlay, never on what is recorded.
  guides(x,W,H,mode,dpr){if(!mode)return;x.save();x.lineWidth=dpr;x.strokeStyle='var(--fg-inverse)';x.globalAlpha=.55;
    if(mode!=='grid')for(const k of [.9,.8])x.strokeRect(W*(1-k)/2,H*(1-k)/2,W*k,H*k);
    if(mode!=='safe'){x.beginPath();for(const k of [1/3,2/3]){x.moveTo(W*k,0);x.lineTo(W*k,H);x.moveTo(0,H*k);x.lineTo(W,H*k)}x.stroke()}x.restore()}};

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
    const fk=c.fit==='cover'?Math.max(W/sw,H/sh):Math.min(W/sw,H/sh),w=sw*fk,h=sh*fk,cx=W/2+(c.x||0)/100*W,cy=H/2+(c.y||0)/100*H;
    // A mirrored picture keeps its first corner at the top left, where the knob and the cursors expect it.
    const onto=Shape.frame(c,w,h,W,H),q=Shape.outline(c,onto),corners=c.flip?[q[1],q[0],q[3],q[2]]:q;
    const xs=q.map(p=>p[0]),ys=q.map(p=>p[1]),mid=a=>(Math.min(...a)+Math.max(...a))/2;
    return {corners,pivot:[cx,cy],center:[mid(xs),mid(ys)],rot,text:false,w,h,m:onto};
  }
  /* Crop: the edges and corners of what is left. Shape: the four corners of the picture. */
  gzSpots(c,b){const mode=this.gzMode(c);if(mode==='shape')return Shape.outline(c,b.m,false).map((p,i)=>({p,pin:i}));if(mode!=='crop')return[];
    const[l,t,r,q]=Shape.crop(c),mx=(l+1-r)/2,my=(t+1-q)/2;
    return[[l,t,'lt'],[1-r,t,'rt'],[1-r,1-q,'rb'],[l,1-q,'lb'],[mx,t,'t'],[1-r,my,'r'],[mx,1-q,'b'],[l,my,'l']].map(([u,v,side])=>({p:Shape.at(b.m,u,v),side}))}
  gzMode(c){const s=this.state;return c&&c.kind!=='text'&&s.rOpen&&s.rTab==='transform'&&['crop','shape'].includes(s.xfMode)?s.xfMode:'box'}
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
      if(b&&this.gzMode(chosen)!=='box'){let best=null,near=HANDLE*2.2*px;for(const q of this.gzSpots(chosen,b)){const d=Math.hypot(p[0]-q.p[0],p[1]-q.p[1]);if(d<near){near=d;best=q}}
        if(best)return {clip:chosen,box:b,mode:best.side?'crop':'pin',spot:best};if(inside(p,b.corners))return {clip:chosen,box:b,mode:'move'}}
      else if(b){const k=this.gzKnob(b,px);if(Math.hypot(p[0]-k[0],p[1]-k[1])<=HANDLE*2*px)return {clip:chosen,box:b,mode:'rot'};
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
    this.gzDrag={id:c.id,mode:hit.mode,start:p,box:hit.box,x:c.x||0,y:c.y||0,scale:c.scale||1,size:c.size||56,rot:c.rot||0,text:c.kind==='text',ty:c.ty!=null?c.ty:.5,pointer:e.pointerId,clip:c,spot:hit.spot};
    this.gzDirty=true;
  };
  gzMove=e=>{
    const cv=this.canvasRef.current;if(!cv)return;const p=this.gzPoint(e),d=this.gzDrag;
    if(!d){const hit=this.state.tab==='video'&&!this.state.playing?this.gzHit(p):null;
      cv.style.cursor=!hit?'':hit.mode==='rot'?'grab':hit.mode==='crop'||hit.mode==='pin'?'crosshair':hit.mode==='scale'?((hit.corner%2)?'nesw-resize':'nwse-resize'):'move';return}
    e.preventDefault();const W=cv.width,H=cv.height,patch={};this.gzGuides=[];
    // A handle grabbed beside its middle does not jump to the pointer.
    const spot=d.spot&&[d.spot.p[0]+p[0]-d.start[0],d.spot.p[1]+p[1]-d.start[1]];
    if(d.mode==='crop'){
      const back=Shape.inv(d.box.m);if(!back)return;const[u,v]=Shape.at(back,spot[0],spot[1]),[l,t,r,b]=Shape.crop(d.clip),n={l,t,r,b},side=d.spot.side,k=q=>Math.round(q*1e4)/1e4;
      if(side.includes('l'))n.l=k(clamp(u,0,.99-r));if(side.includes('r'))n.r=k(clamp(1-u,0,.99-l));if(side.includes('t'))n.t=k(clamp(v,0,.99-b));if(side.includes('b'))n.b=k(clamp(1-v,0,.99-t));
      patch.crop=n.l||n.t||n.r||n.b?n:undefined;
    }else if(d.mode==='pin'){
      const back=Shape.inv(Shape.frame(d.clip,d.box.w,d.box.h,W,H,false));if(!back)return;const q=Shape.at(back,spot[0],spot[1]),i=d.spot.pin,k=n=>Math.round(clamp(n,-2,2)*1e4)/1e4;
      const corners=UNIT.map((_,j)=>j===i?[k(q[0]-UNIT[i][0]),k(q[1]-UNIT[i][1])]:d.clip.corners?[...d.clip.corners[j]]:[0,0]);
      if(!Shape.convex(Shape.pins({corners})))return;patch.corners=corners.some(a=>a[0]||a[1])?corners:undefined;
    }else if(d.mode==='move'){
      let x=d.x+(p[0]-d.start[0])/W*100,y=d.y+(p[1]-d.start[1])/H*100;
      // Snap the box centre to the frame's centre lines.
      const cx=d.box.center[0]+(x-d.x)/100*W,cy=d.box.center[1]+(y-d.y)/100*H;
      if(Math.abs(cx-W/2)<W*SNAP){x+=(W/2-cx)/W*100;this.gzGuides.push('v')}
      if(Math.abs(cy-H/2)<H*SNAP){y+=(H/2-cy)/H*100;this.gzGuides.push('h')}
      // With the thirds on it also snaps to those.
      if(this.state.guides==='grid'||this.state.guides==='both')for(const k of [1/3,2/3]){const gx=d.box.center[0]+(x-d.x)/100*W-W*k,gy=d.box.center[1]+(y-d.y)/100*H-H*k;if(Math.abs(gx)<W*SNAP)x-=gx/W*100;if(Math.abs(gy)<H*SNAP)y-=gy/H*100}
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
  gzFlush(){const q=this.gzPending;this.gzPending=null;if(!q)return;if(this.setPicked)this.setPicked(q.patch,[q.id]);else if(this.setClip)this.setClip(q.id,q.patch);this.dirty=true}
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
    const show=!!(c&&this.gzVisible().includes(c)),key=show?JSON.stringify([c.x,c.y,c.scale,c.size,c.rot,c.ty,c.text,c.align,c.fit,c.flip,c.crop,c.corners,c.sx,c.sy,c.ax,c.ay,c.skx,c.sky,this.gzMode(c),s.guides,c.id,this.tNow,o.width]):'guides '+s.guides+' '+o.width;
    if(!this.gzDirty&&key===this.gzKey)return;
    this.gzKey=key;this.gzDirty=false;this.gzShown=show;
    const x=o.getContext('2d');x.setTransform(1,0,0,1,0,0);x.clearRect(0,0,o.width,o.height);if(s.tab==='video')Shape.guides(x,o.width,o.height,s.guides,window.devicePixelRatio||1);if(!show)return;
    const b=this.gzBox(c,cv.width,cv.height);if(!b)return;
    const f=o.width/cv.width,dpr=window.devicePixelRatio||1,P=pt=>[pt[0]*f,pt[1]*f];
    x.lineWidth=1.5*dpr;x.strokeStyle='var(--accent)';
    for(const g of (this.gzGuides||[])){x.save();x.setLineDash([6*dpr,6*dpr]);x.beginPath();if(g==='v'){x.moveTo(o.width/2,0);x.lineTo(o.width/2,o.height)}else{x.moveTo(0,o.height/2);x.lineTo(o.width,o.height/2)}x.stroke();x.restore()}
    const cs=b.corners.map(P);x.beginPath();cs.forEach((q,i)=>i?x.lineTo(q[0],q[1]):x.moveTo(q[0],q[1]));x.closePath();x.stroke();
    const spots=this.gzSpots(c,b);
    if(spots.length){
      if(this.gzMode(c)==='crop'&&c.crop){x.save();x.setLineDash([4*dpr,4*dpr]);x.globalAlpha=.6;x.beginPath();Shape.outline(c,b.m,false).map(P).forEach((q,i)=>i?x.lineTo(q[0],q[1]):x.moveTo(q[0],q[1]));x.closePath();x.stroke();x.restore()}
      x.fillStyle='var(--fg-inverse)';for(const q of spots){const p=P(q.p),r=HANDLE*dpr*(q.side&&q.side.length===1?.55:.8);x.beginPath();if(q.side)x.rect(p[0]-r,p[1]-r,r*2,r*2);else x.arc(p[0],p[1],r,0,Math.PI*2);x.fill();x.stroke()}
      return}
    const knob=P(this.gzKnob(b,1/f*dpr)),top=[(cs[0][0]+cs[1][0])/2,(cs[0][1]+cs[1][1])/2];
    x.beginPath();x.moveTo(top[0],top[1]);x.lineTo(knob[0],knob[1]);x.stroke();
    x.fillStyle='var(--fg-inverse)';
    for(const q of cs){x.beginPath();x.rect(q[0]-HANDLE*dpr/2*1.4,q[1]-HANDLE*dpr/2*1.4,HANDLE*dpr*1.4,HANDLE*dpr*1.4);x.fill();x.stroke()}
    x.beginPath();x.arc(knob[0],knob[1],HANDLE*dpr*.8,0,Math.PI*2);x.fill();x.stroke();
  }
};
})();
