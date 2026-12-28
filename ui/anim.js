/* Keyframed clip motion in the preview: the same curves as backend/edit/anim.py (which the export
   uses). A clip's anim is [{t, x?, y?, scale?, rot?, opacity?, ease?}]: x/y add to the clip's x/y
   (percent of the frame), scale and opacity multiply, rot adds degrees; each value eases into the
   later key with that key's ease and holds before the first and after the last key. An ease can be a
   curve of its own, bezier(x1,y1,x2,y2) like CSS: 24 straight pieces, the same ones the export uses. */
(()=>{
'use strict';
const PROPS=['x','y','scale','rot','opacity'],ID={x:0,y:0,scale:1,rot:0,opacity:1},RANGES={x:[-150,150],y:[-150,150],scale:[0,6],rot:[-1440,1440],opacity:[0,1]},MAX_KEYS=500,PIECES=24;
const ease=(n,k)=>{k=Math.max(0,Math.min(1,k));if(n==='in')return k*k*k;if(n==='out')return 1-Math.pow(1-k,3);
  if(n==='inOut')return k<.5?4*k*k*k:1-Math.pow(-2*k+2,3)/2;if(n==='back')return 1+2.70158*Math.pow(k-1,3)+1.70158*Math.pow(k-1,2);return k};
// The four numbers of a bezier ease, or null when it is not a valid one.
function bezier(e){const m=typeof e==='string'&&/^bezier\(([^,()]+),([^,()]+),([^,()]+),([^,()]+)\)$/.exec(e);if(!m)return null;const p=m.slice(1).map(Number),y=v=>v>=-2&&v<=3;return p[0]>=0&&p[0]<=1&&p[2]>=0&&p[2]<=1&&y(p[1])&&y(p[3])?p:null}
function curve(p,prop,t0,v0,t1,v1,at){const [lo,hi]=RANGES[prop];let t=t0,v=v0;
  for(let i=1;i<=PIECES;i++){const u=i/PIECES,a=3*(1-u)*(1-u)*u,b=3*(1-u)*u*u,c=u*u*u;let nt=t0+(t1-t0)*(a*p[0]+b*p[2]+c),nv=Math.min(hi,Math.max(lo,v0+(v1-v0)*(a*p[1]+b*p[3]+c)));if(i===PIECES){nt=t1;nv=v1}
    if(nt>t&&at<nt)return v+(nv-v)*Math.max(0,Math.min(1,(at-t)/(nt-t)));t=nt;v=nv}return v1}
// The keys of one value, kept per list: a clip's anim is replaced, never changed in place.
const lists=new WeakMap();
function points(anim,prop){if(!anim)return[];let all=lists.get(anim);if(!all)lists.set(anim,all={});return all[prop]||(all[prop]=anim.filter(k=>k&&typeof k[prop]==='number').map(k=>[+k.t||0,k[prop],k.ease||'linear']))}
function value(anim,prop,t){
  const pts=points(anim,prop);
  if(!pts.length)return ID[prop];if(t<=pts[0][0])return pts[0][1];
  for(let i=1;i<pts.length;i++){const [t0,v0]=pts[i-1],[t1,v1,e]=pts[i];if(t<t1){const p=bezier(e);return p?curve(p,prop,t0,v0,t1,v1,t):v0+(v1-v0)*ease(e,t1>t0?(t-t0)/(t1-t0):1)}}
  return pts[pts.length-1][1];
}
function at(c,t){
  const a=c.anim,v={};for(const p of PROPS)v[p]=value(a,p,t);
  return {clip:{...c,x:(c.x||0)+v.x,y:(c.y||0)+v.y,scale:(c.scale==null?1:c.scale)*v.scale,rot:(c.rot||0)+v.rot},opacity:Math.max(0,Math.min(1,v.opacity))};
}
/* Same presets as backend/edit/anim.py, for the inspector's Animation picker. */
function preset(name,L){
  L=Math.max(.2,+L||1);const end=Math.max(.1,L-.45),r=v=>Math.round(v*1000)/1000;
  const loop=[],pulse=[],wig=[];for(let i=0;i<=Math.floor(Math.min(L,28)/.9);i++)loop.push({t:r(i*.9),y:i%2?-1.6:1.6,ease:'inOut'});
  for(let i=0;i<=Math.floor(Math.min(L,15)/.5);i++)pulse.push({t:r(i*.5),scale:i%2?1.06:1,ease:'out'});
  for(let i=0;i<=Math.floor(Math.min(L,3.6)/.12);i++)wig.push({t:r(i*.12),rot:i%2?4:-4,ease:'inOut'});wig.push({t:Math.min(L,3.72),rot:0});
  const T={popIn:[{t:0,scale:0,opacity:0},{t:.12,opacity:1},{t:.45,scale:1,ease:'back'}],
    popOut:[{t:end,scale:1,opacity:1},{t:L,scale:0,opacity:0,ease:'in'}],
    fadeIn:[{t:0,opacity:0},{t:.5,opacity:1,ease:'out'}],fadeOut:[{t:Math.max(0,L-.5),opacity:1},{t:L,opacity:0,ease:'in'}],
    slideInLeft:[{t:0,x:-60,opacity:0},{t:.2,opacity:1},{t:.6,x:0,ease:'out'}],slideInRight:[{t:0,x:60,opacity:0},{t:.2,opacity:1},{t:.6,x:0,ease:'out'}],
    slideInUp:[{t:0,y:40,opacity:0},{t:.2,opacity:1},{t:.6,y:0,ease:'back'}],dropIn:[{t:0,y:-60},{t:.55,y:0,ease:'back'}],
    zoomIn:[{t:0,scale:1.6,opacity:0},{t:.5,scale:1,opacity:1,ease:'out'}],spinIn:[{t:0,rot:-180,scale:0,opacity:0},{t:.6,rot:0,scale:1,opacity:1,ease:'back'}],
    kenBurns:[{t:0,scale:1,x:-2},{t:L,scale:1.12,x:2}],float:loop,pulse,wiggle:wig};
  return name in T?T[name].slice(0,MAX_KEYS):null;
}
const NAMES=[['none','None'],['popIn','Pop in'],['popOut','Pop out'],['fadeIn','Fade in'],['fadeOut','Fade out'],['slideInLeft','Slide in left'],
  ['slideInRight','Slide in right'],['slideInUp','Slide in up'],['dropIn','Drop in'],['zoomIn','Zoom in'],['spinIn','Spin in'],['kenBurns','Ken Burns'],
  ['float','Float'],['pulse','Pulse'],['wiggle','Wiggle']];
window.IMKAnim={value,at,preset,bezier,NAMES,MAX_KEYS};
})();
