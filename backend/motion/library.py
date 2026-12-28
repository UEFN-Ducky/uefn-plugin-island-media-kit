"""Fifteen more motion templates, each with its own fields. ``templates`` checks and builds them.

``overlay`` ones draw no background: placed as a transparent clip they lie over the video. Sizes come from the
shorter side, so every template also works upright; long texts get smaller, then break or end in dots.
"""
from __future__ import annotations

PRELUDE = """
const U=(w,h)=>Math.min(w,h);
const enter=(t,a,l=0.6)=>easeOut(seg(t,a,a+l)), stay=t=>1-easeInOut(seg(t,DUR-0.5,DUR-0.05));
const mix=(c,a)=>c+Math.round(clamp(a)*255).toString(16).padStart(2,'0');
function fit(ctx,text,max,px,weight,least=0.55){let s=px;ctx.font=font(s,weight);const w=ctx.measureText(text).width;if(w>max)s=Math.max(px*least,Math.floor(px*max/w*0.99));ctx.font=font(s,weight);return s}
function cut(ctx,text,max){text=String(text);if(ctx.measureText(text).width<=max)return text;while(text&&ctx.measureText(text+'\\u2026').width>max)text=text.slice(0,-1);return text.trimEnd()+'\\u2026'}
function lines(ctx,text,max,most){const out=[''];for(const word of String(text).split(/\\s+/)){const next=(out[out.length-1]+' '+word).trim();if(ctx.measureText(next).width<=max||!out[out.length-1])out[out.length-1]=next;else out.push(word)}
  if(out.length>most){out[most-1]=cut(ctx,out.slice(most-1).join(' '),max);out.length=most}return out.map(l=>cut(ctx,l,max))}
function say(ctx,text,x,y,max,px,weight,color,align='left'){fit(ctx,text,max,px,weight);ctx.textAlign=align;ctx.textBaseline='middle';ctx.fillStyle=color;ctx.fillText(cut(ctx,text,max),x,y)}
function box(ctx,x,y,w,h,r,color){ctx.beginPath();ctx.roundRect(x,y,Math.max(0,w),Math.max(0,h),Math.min(r,Math.max(0,w)/2,Math.max(0,h)/2));if(color){ctx.fillStyle=color;ctx.fill()}}
const pic=id=>{const e=document.getElementById(id);return e&&e.naturalWidth?e:null};
function cover(ctx,img,x,y,w,h){const k=Math.max(w/img.naturalWidth,h/img.naturalHeight),sw=w/k,sh=h/k;ctx.drawImage(img,(img.naturalWidth-sw)/2,(img.naturalHeight-sh)/2,sw,sh,x,y,w,h)}
function photo(ctx,id,x,y,w,h,r,a,b){ctx.save();box(ctx,x,y,w,h,r);ctx.clip();const img=pic(id);if(img)cover(ctx,img,x,y,w,h);
  else{const g=ctx.createLinearGradient(x,y,x+w,y+h);g.addColorStop(0,a);g.addColorStop(1,b);ctx.fillStyle=g;ctx.fillRect(x,y,w,h)}ctx.restore()}
"""

BODIES = {}

BODIES["chapter_card"] = """
function render(t,ctx,w,h){
  bg(ctx,w,h,t); const u=U(w,h), out=stay(t), a=enter(t,0.1,0.8), b=enter(t,0.4), c=enter(t,0.65);
  ctx.globalAlpha=out*a*0.16; ctx.textAlign='center'; ctx.textBaseline='middle'; ctx.fillStyle=P.accent;
  ctx.font=font(u*0.72,900); ctx.fillText(P.number,w/2,h/2+(1-a)*u*0.08);
  ctx.globalAlpha=out*b; say(ctx,P.label+' '+P.number,w/2,h*0.5-u*0.14,w*0.8,u*0.045,700,P.accent,'center');
  ctx.font=font(u*0.12,900); const s=fit(ctx,P.title,w*1.5,u*0.12,900), rows=lines(ctx,P.title,w*0.84,2);
  ctx.textAlign='center'; ctx.fillStyle=P.fg; rows.forEach((l,i)=>ctx.fillText(l,w/2,h*0.5+(i-(rows.length-1)/2)*s*1.1+(1-b)*u*0.05));
  ctx.globalAlpha=out*c; say(ctx,P.subtitle,w/2,h*0.5+s*1.1*rows.length/2+u*0.07,w*0.8,u*0.042,500,P.fg,'center'); ctx.globalAlpha=1;
}"""

BODIES["feature_list"] = """
function render(t,ctx,w,h){
  bg(ctx,w,h,t); const u=U(w,h), out=stay(t), n=P.items.length, x=w*0.5-Math.min(w*0.42,u*0.75), wide=Math.min(w*0.84,u*1.5);
  const gap=Math.min(u*0.125,h*0.6/Math.max(1,n)), top=h*0.5-gap*(n-1)/2+u*0.06;
  ctx.globalAlpha=out*enter(t,0.1); say(ctx,P.title,x,top-gap*0.6-u*0.08,wide,u*0.09,900,P.fg);
  P.items.forEach((item,i)=>{const k=enter(t,0.5+i*Math.min(0.45,(DUR-2)/Math.max(1,n))), y=top+i*gap, r=gap*0.26;
    ctx.globalAlpha=out*k; ctx.beginPath(); ctx.arc(x+r,y,r*back(k),0,Math.PI*2); ctx.fillStyle=P.accent; ctx.fill();
    ctx.strokeStyle=P.bg; ctx.lineWidth=r*0.24; ctx.lineCap='round'; ctx.lineJoin='round'; ctx.beginPath(); ctx.moveTo(x+r*0.55,y); ctx.lineTo(x+r*0.9,y+r*0.35); ctx.lineTo(x+r*1.5,y-r*0.38); ctx.stroke();
    say(ctx,item,x+r*3+(1-k)*u*0.05,y,wide-r*3,gap*0.46,600,P.fg)}); ctx.globalAlpha=1;
}"""

BODIES["split_screen"] = """
function render(t,ctx,w,h){
  const u=U(w,h), up=h>w, k=easeInOut(seg(t,0.05,0.7))*stay(t), g=u*0.012, half=up?[w,h/2]:[w/2,h];
  [['image',P.left,0],['image2',P.right,1]].forEach(([id,name,i])=>{
    const x=up?0:i*w/2, y=up?i*h/2:0, off=(1-k)*(i?1:-1), dx=up?0:off*w/2, dy=up?off*h/2:0;
    if(pic(id))photo(ctx,id,x+dx,y+dy,half[0],half[1],0,P.bg,P.bg2);
    ctx.font=font(u*0.042,700); const label=cut(ctx,name,half[0]*0.7), tw=ctx.measureText(label).width, ph=u*0.075;
    if(name){ctx.globalAlpha=k; box(ctx,x+dx+half[0]/2-tw/2-ph*0.45,y+dy+half[1]-ph*1.7,tw+ph*0.9,ph,ph/2,P.bg);
      ctx.textAlign='center'; ctx.textBaseline='middle'; ctx.fillStyle=P.fg; ctx.fillText(label,x+dx+half[0]/2,y+dy+half[1]-ph*1.18); ctx.globalAlpha=1}});
  ctx.fillStyle=P.accent; if(up)ctx.fillRect(w/2-w/2*k,h/2-g/2,w*k,g); else ctx.fillRect(w/2-g/2,h/2-h/2*k,g,h*k);
}"""

BODIES["before_after"] = """
function render(t,ctx,w,h){
  const u=U(w,h), a=easeInOut(seg(t,0.4,DUR*0.42)), b=easeInOut(seg(t,DUR*0.5,DUR*0.82)), x=w*(0.5+0.42*a-0.84*b)+(1-enter(t,0,0.4))*0;
  photo(ctx,'image2',0,0,w,h,0,P.bg2,P.accent);
  ctx.save(); ctx.beginPath(); ctx.rect(0,0,x,h); ctx.clip(); photo(ctx,'image',0,0,w,h,0,P.bg,P.bg2); ctx.restore();
  ctx.fillStyle=P.fg; ctx.fillRect(x-u*0.004,0,u*0.008,h);
  ctx.beginPath(); ctx.arc(x,h/2,u*0.045,0,Math.PI*2); ctx.fill(); ctx.fillStyle=P.bg;
  for(const s of [-1,1]){ctx.beginPath(); ctx.moveTo(x+s*u*0.028,h/2); ctx.lineTo(x+s*u*0.01,h/2-u*0.016); ctx.lineTo(x+s*u*0.01,h/2+u*0.016); ctx.fill()}
  [[P.left,0,x>w*0.24],[P.right,1,x<w*0.76]].forEach(([name,i,on])=>{if(!name)return; ctx.font=font(u*0.042,700); const label=cut(ctx,name,w*0.4), tw=ctx.measureText(label).width, ph=u*0.075, px=i?w-u*0.05-tw-ph*0.9:u*0.05;
    ctx.globalAlpha=on?1:0.25; box(ctx,px,h-u*0.05-ph,tw+ph*0.9,ph,ph/2,P.bg); ctx.textAlign='left'; ctx.textBaseline='middle'; ctx.fillStyle=P.fg; ctx.fillText(label,px+ph*0.45,h-u*0.05-ph*0.48)}); ctx.globalAlpha=1;
}"""

BODIES["product_card"] = """
function render(t,ctx,w,h){
  const u=U(w,h), k=back(seg(t,0.1,0.75)), out=stay(t), cw=Math.min(w*0.86,u*0.92), ch=u*0.34, x=(w-cw)/2, y=h*(h>w?0.68:0.6)+(1-Math.min(1,k))*u*0.2, p=ch*0.12;
  ctx.globalAlpha=clamp(seg(t,0.1,0.3))*out; ctx.save(); ctx.translate(w/2,y+ch/2); ctx.scale(0.9+0.1*k,0.9+0.1*k); ctx.translate(-w/2,-y-ch/2);
  ctx.shadowColor=mix(P.bg,0.6); ctx.shadowBlur=u*0.04; ctx.shadowOffsetY=u*0.012; box(ctx,x,y,cw,ch,u*0.03,P.bg2); ctx.shadowColor='transparent';
  const s=ch-p*2; photo(ctx,'image',x+p,y+p,s,s,u*0.02,P.accent,P.bg); const tx=x+s+p*2.4, tw=cw-s-p*3.8;
  say(ctx,P.title,tx,y+ch*0.27,tw,ch*0.19,800,P.fg); say(ctx,P.subtitle,tx,y+ch*0.47,tw,ch*0.115,500,mix(P.fg,0.75));
  const b=back(seg(t,0.7,1.15)); ctx.font=font(ch*0.15,800); const label=cut(ctx,P.price,tw-p*2), lw=ctx.measureText(label).width+p*2;
  if(b>0&&P.price){ctx.save(); ctx.translate(tx+lw/2,y+ch*0.75); ctx.scale(b,b); box(ctx,-lw/2,-ch*0.13,lw,ch*0.26,ch*0.13,P.accent); ctx.textAlign='center'; ctx.textBaseline='middle'; ctx.fillStyle=P.bg; ctx.fillText(label,0,ch*0.01); ctx.restore()}
  ctx.restore(); ctx.globalAlpha=1;
}"""

BODIES["tutorial_steps"] = """
function render(t,ctx,w,h){
  const u=U(w,h), out=stay(t)*enter(t,0.05,0.5), n=Math.max(1,P.items.length), each=(DUR-1)/n, i=Math.min(n-1,Math.floor(Math.max(0,t-0.4)/each)), local=seg(t-0.4-i*each,0,0.35);
  const bw=Math.min(w*0.9,u*1.3), bh=u*0.16, x=(w-bw)/2, y=h-bh-u*0.07+(1-out)*u*0.1;
  ctx.globalAlpha=out; box(ctx,x,y,bw,bh,bh*0.22,P.bg2);
  const r=bh*0.3; ctx.beginPath(); ctx.arc(x+bh*0.5,y+bh*0.46,r*(0.8+0.2*back(local)),0,Math.PI*2); ctx.fillStyle=P.accent; ctx.fill();
  ctx.textAlign='center'; ctx.textBaseline='middle'; ctx.fillStyle=P.bg; ctx.font=font(r*1.15,900); ctx.fillText(String(i+1),x+bh*0.5,y+bh*0.48);
  ctx.globalAlpha=out*easeOut(local); say(ctx,P.items[i]||'',x+bh+(1-easeOut(local))*u*0.03,y+bh*0.46,bw-bh*1.3,bh*0.32,700,P.fg);
  ctx.globalAlpha=out; const seglen=(bw-bh*0.4)/n; for(let j=0;j<n;j++){const px=x+bh*0.2+j*seglen; box(ctx,px+u*0.004,y+bh*0.87,seglen-u*0.008,bh*0.05,bh,mix(P.fg,0.2)); const f=clamp((t-0.4-j*each)/each); if(f>0)box(ctx,px+u*0.004,y+bh*0.87,(seglen-u*0.008)*f,bh*0.05,bh,P.accent)}
  ctx.globalAlpha=1;
}"""

BODIES["diagram"] = """
function render(t,ctx,w,h){
  bg(ctx,w,h,t); const u=U(w,h), out=stay(t), up=h>w, n=Math.max(1,P.items.length), step=Math.min(0.9,(DUR-1.6)/n);
  ctx.globalAlpha=out*enter(t,0.1); say(ctx,P.title,w/2,h*0.15,w*0.86,u*0.075,900,P.fg,'center');
  const span=up?h*0.68:w*0.9, bw=up?w*0.62:Math.min(span/n*0.74,u*0.5), bh=up?Math.min(span/n*0.58,u*0.17):u*0.2, at=i=>up?[w/2,h*0.26+span/n*(i+0.5)]:[w*0.05+span/n*(i+0.5),h*0.54];
  P.items.forEach((item,i)=>{const s=0.4+i*step, k=back(seg(t,s,s+0.45)), [x,y]=at(i);
    if(i){const [px,py]=at(i-1), g=easeInOut(seg(t,s-0.3,s+0.1)), a=up?py+bh/2:px+bw/2, b=up?y-bh/2:x-bw/2, m=u*0.012, e=a+m+(b-a-m*2)*g;
      ctx.globalAlpha=out*clamp(g*3); ctx.strokeStyle=ctx.fillStyle=P.accent; ctx.lineWidth=u*0.007; ctx.beginPath(); if(up){ctx.moveTo(x,a+m);ctx.lineTo(x,e)}else{ctx.moveTo(a+m,y);ctx.lineTo(e,y)} ctx.stroke();
      ctx.beginPath(); if(up){ctx.moveTo(x,e+m);ctx.lineTo(x-m,e-m*0.6);ctx.lineTo(x+m,e-m*0.6)}else{ctx.moveTo(e+m,y);ctx.lineTo(e-m*0.6,y-m);ctx.lineTo(e-m*0.6,y+m)} ctx.fill()}
    if(k<=0)return; ctx.save(); ctx.globalAlpha=out*clamp(k*2); ctx.translate(x,y); ctx.scale(k,k); box(ctx,-bw/2,-bh/2,bw,bh,u*0.025,i===n-1?P.accent:mix(P.fg,0.14));
    const ink=i===n-1?P.bg:P.fg; ctx.font=font(u*0.042,700); const rows=lines(ctx,item,bw*0.86,2); ctx.textAlign='center'; ctx.textBaseline='middle'; ctx.fillStyle=ink; rows.forEach((l,j)=>ctx.fillText(l,0,(j-(rows.length-1)/2)*u*0.05)); ctx.restore()});
  ctx.globalAlpha=1;
}"""

BODIES["map_route"] = """
function render(t,ctx,w,h){
  bg(ctx,w,h,t); const u=U(w,h), out=stay(t), n=Math.max(2,P.items.length), names=P.items.length>1?P.items:[P.items[0]||'',''];
  ctx.globalAlpha=0.12*out; ctx.strokeStyle=P.fg; ctx.lineWidth=u*0.002; for(let i=1;i<12;i++){ctx.beginPath();ctx.moveTo(w*i/12,0);ctx.lineTo(w*i/12,h);ctx.stroke();ctx.beginPath();ctx.moveTo(0,h*i/12);ctx.lineTo(w,h*i/12);ctx.stroke()}
  ctx.fillStyle=P.fg; ctx.globalAlpha=0.06*out; for(let i=0;i<5;i++){ctx.beginPath();ctx.ellipse(w*(0.12+0.2*i),h*(0.32+0.38*((i*7)%5)/5),u*(0.16+0.05*((i*3)%4)),u*(0.1+0.03*((i*5)%4)),i,0,Math.PI*2);ctx.fill()}
  const pts=names.map((_,i)=>[w*(0.12+0.76*i/(n-1)),h*(0.56+(i%2?-0.13:0.13)*(i===0||i===n-1?0.6:1))]), way=[];
  for(let i=0;i<n-1;i++)for(let j=0;j<40;j++){const f=j/40,e=f*f*(3-2*f);way.push([lerp(pts[i][0],pts[i+1][0],f),lerp(pts[i][1],pts[i+1][1],e)])} way.push(pts[n-1]);
  const go=easeInOut(seg(t,0.5,DUR-1.2)), last=go*(way.length-1), k=Math.floor(last);
  ctx.globalAlpha=out*0.35; ctx.strokeStyle=P.fg; ctx.lineWidth=u*0.008; ctx.lineCap='round'; ctx.setLineDash([u*0.004,u*0.025]); ctx.beginPath(); way.forEach((p,i)=>i?ctx.lineTo(...p):ctx.moveTo(...p)); ctx.stroke(); ctx.setLineDash([]);
  const f=last-k, tip=k<way.length-1?[lerp(way[k][0],way[k+1][0],f),lerp(way[k][1],way[k+1][1],f)]:way[k];
  ctx.globalAlpha=out; ctx.strokeStyle=P.accent; ctx.lineWidth=u*0.012; ctx.beginPath(); ctx.moveTo(...way[0]); for(let i=1;i<=k;i++)ctx.lineTo(...way[i]); ctx.lineTo(...tip); ctx.stroke();
  names.forEach((name,i)=>{const near=i*40<=last+0.5, b=near?back(seg(last-i*40,-0.5,6)):0; ctx.beginPath(); ctx.arc(pts[i][0],pts[i][1],u*(0.014+0.01*b),0,Math.PI*2); ctx.fillStyle=near?P.accent:P.fg; ctx.fill();
    ctx.globalAlpha=out*(near?1:0.45); const below=pts[i][1]>h*0.56; ctx.font=font(u*0.04,700); const max=w*0.76/(n-1)*0.95; say(ctx,name,clamp(pts[i][0],w*0.04+Math.min(max,ctx.measureText(name).width)/2,w*0.96-Math.min(max,ctx.measureText(name).width)/2),pts[i][1]+(below?1:-1)*u*0.065,max,u*0.04,700,P.fg,'center'); ctx.globalAlpha=out});
  ctx.beginPath(); ctx.arc(...tip,u*0.018,0,Math.PI*2); ctx.fillStyle=P.fg; ctx.fill();
  ctx.globalAlpha=out*enter(t,0.1); say(ctx,P.title,w/2,h*0.14,w*0.86,u*0.075,900,P.fg,'center'); ctx.globalAlpha=1;
}"""

BODIES["podcast"] = """
function render(t,ctx,w,h){
  bg(ctx,w,h,t); const u=U(w,h), out=stay(t), up=h>w, k=enter(t,0.1,0.8), s=u*0.36, x=up?w/2:w*0.27, y=up?h*0.3:h*0.44, b=t*BPM/60, hit=Math.pow(1-(b-Math.floor(b)),3);
  ctx.globalAlpha=out*k*0.25; ctx.beginPath(); ctx.arc(x,y,s*(0.56+0.04*hit),0,Math.PI*2); ctx.fillStyle=P.accent; ctx.fill();
  ctx.globalAlpha=out*k; photo(ctx,'image',x-s/2,y-s/2,s,s,s/2,P.accent,P.bg2);
  if(!pic('image')){ctx.fillStyle=P.bg; box(ctx,x-s*0.1,y-s*0.24,s*0.2,s*0.32,s*0.1,P.bg); ctx.strokeStyle=P.bg; ctx.lineWidth=s*0.035; ctx.lineCap='round'; ctx.beginPath(); ctx.arc(x,y-s*0.02,s*0.17,0,Math.PI); ctx.moveTo(x,y+s*0.15); ctx.lineTo(x,y+s*0.24); ctx.stroke()}
  const tx=up?w/2:w*0.47, al=up?'center':'left', tw=up?w*0.86:w*0.47, ty=up?h*0.56:h*0.38; say(ctx,P.title,tx,ty,tw,u*0.085,900,P.fg,al); say(ctx,P.subtitle,tx,ty+u*0.085,tw,u*0.045,500,P.accent,al);
  const n=48, bx=w*0.07, bw=w*0.86/n, by=h*0.82; for(let i=0;i<n;i++){const v=0.5+0.5*Math.sin(i*0.9+t*5.1)*Math.sin(i*0.37-t*3.3), q=(0.12+0.88*v*(0.55+0.45*hit))*u*0.16*k; box(ctx,bx+i*bw+bw*0.2,by-q/2,bw*0.6,q,bw,i/n<t/DUR?P.accent:mix(P.fg,0.35))}
  ctx.globalAlpha=1;
}"""

BODIES["end_screen"] = """
function render(t,ctx,w,h){
  bg(ctx,w,h,t); const u=U(w,h), up=h>w, a=enter(t,0.1), b=enter(t,0.4), c=back(seg(t,0.7,1.2)), d=enter(t,1.1);
  ctx.globalAlpha=a; say(ctx,P.title,w/2,h*(up?0.16:0.17)+(1-a)*u*0.04,w*0.86,u*0.1,900,P.fg,'center');
  ctx.globalAlpha=b; say(ctx,P.subtitle,w/2,h*(up?0.16:0.17)+u*0.085,w*0.8,u*0.042,500,mix(P.fg,0.8),'center');
  if(P.code&&c>0){ctx.globalAlpha=clamp(c); ctx.font=font(u*0.06,800); const label=cut(ctx,P.code,w*0.7), bw=ctx.measureText(label).width+u*0.1, y=h*(up?0.3:0.37); ctx.save(); ctx.translate(w/2,y); ctx.scale(c,c); box(ctx,-bw/2,-u*0.055,bw,u*0.11,u*0.055,P.accent); ctx.textAlign='center'; ctx.textBaseline='middle'; ctx.fillStyle=P.bg; ctx.fillText(label,0,u*0.004); ctx.restore()}
  const fw=up?w*0.8:w*0.36, fh=fw*9/16, spots=up?[[w/2,h*0.52],[w/2,h*0.52+fh+u*0.1]]:[[w*0.28,h*0.69],[w*0.72,h*0.69]];
  [[P.left,'image'],[P.right,'image2']].forEach(([name,id],i)=>{ctx.globalAlpha=d; const [x,y]=spots[i], z=1+0.012*Math.sin((t*BPM/60+i*0.5)*Math.PI), W=fw*z, H=fh*z; photo(ctx,id,x-W/2,y-H/2,W,H,u*0.02,mix(P.fg,0.16),mix(P.fg,0.06));
    ctx.strokeStyle=mix(P.accent,0.9); ctx.lineWidth=u*0.006; box(ctx,x-W/2,y-H/2,W,H,u*0.02); ctx.stroke(); say(ctx,name,x,pic(id)?y+H/2+u*0.035:y,W*0.86,u*0.042,700,P.fg,'center')}); ctx.globalAlpha=1;
}"""

BODIES["scorebug"] = """
function render(t,ctx,w,h){
  const u=U(w,h), k=easeOut(seg(t,0.05,0.6))*stay(t), bh=u*0.085, team=u*0.3, sw=bh*1.15, cw=P.clock>0?bh*1.9:0, bw=team*2+sw*2+cw, x=(w-bw)/2, y=u*0.045-(1-k)*bh*2;
  ctx.save(); box(ctx,x,y,bw,bh,bh*0.2); ctx.clip(); ctx.fillStyle=P.bg2; ctx.fillRect(x,y,bw,bh); ctx.fillStyle=P.accent; ctx.fillRect(x+team,y,sw,bh); ctx.fillRect(x+team+sw+cw,y,sw,bh); ctx.fillStyle=P.bg; ctx.fillRect(x+team+sw,y,cw,bh); ctx.restore();
  const m=y+bh*0.53; say(ctx,P.left,x+team/2,m,team*0.86,bh*0.42,800,P.fg,'center'); say(ctx,P.right,x+bw-team/2,m,team*0.86,bh*0.42,800,P.fg,'center');
  const at=DUR*0.5, up=P.goal==='left'?0:P.goal==='right'?1:-1, pop=back(seg(t,at,at+0.4));
  [[P.score,x+team+sw/2],[P.score2,x+team+sw*1.5+cw]].forEach(([v,cx],i)=>{const on=i===up, hot=on&&t>=at; ctx.save(); ctx.translate(cx,m); const s=hot?0.4+0.6*pop:1; ctx.scale(s,s); say(ctx,String(v+(hot?1:0)),0,0,sw*0.9,bh*0.58,900,P.bg,'center'); ctx.restore()});
  if(cw){const left=Math.max(0,Math.ceil(P.clock-t)); say(ctx,Math.floor(left/60)+':'+String(left%60).padStart(2,'0'),x+team+sw+cw/2,m,cw*0.86,bh*0.44,700,P.fg,'center')}
}"""

BODIES["stream_alert"] = """
function render(t,ctx,w,h){
  const u=U(w,h), k=back(seg(t,0.05,0.6)), out=stay(t), bw=Math.min(w*0.86,u*0.95), bh=u*0.19, x=w/2, y=h*0.2;
  for(let i=0;i<26;i++){const a=i*2.399, v=u*(0.25+0.32*((i*37)%17)/17), s=seg(t,0.25,1.5), px=x+Math.cos(a)*v*easeOut(s)*1.35, py=y+Math.sin(a)*v*easeOut(s)*0.6+s*s*u*0.16; if(s<=0||s>=1)continue;
    ctx.globalAlpha=1-s; ctx.save(); ctx.translate(px,py); ctx.rotate(a+t*6); ctx.fillStyle=i%3?P.accent:P.fg; ctx.fillRect(-u*0.009,-u*0.005,u*0.018,u*0.01); ctx.restore()}
  if(k<=0)return; ctx.globalAlpha=out; ctx.save(); ctx.translate(x,y-(1-out)*u*0.1); ctx.scale(k,k); box(ctx,-bw/2,-bh/2,bw,bh,bh*0.24,P.bg2);
  const r=bh*0.28, beat=1+0.08*Math.max(0,Math.sin(t*BPM/60*Math.PI*2)); ctx.save(); ctx.translate(-bw/2+bh*0.5,0); ctx.scale(beat,beat); ctx.fillStyle=P.accent; ctx.beginPath(); for(let i=0;i<10;i++){const a=-Math.PI/2+i*Math.PI/5, q=i%2?r*0.45:r; ctx.lineTo(Math.cos(a)*q,Math.sin(a)*q)} ctx.closePath(); ctx.fill(); ctx.restore();
  say(ctx,P.title,-bw/2+bh,-bh*0.15,bw-bh*1.3,bh*0.32,900,P.fg); say(ctx,P.subtitle,-bw/2+bh,bh*0.2,bw-bh*1.3,bh*0.2,600,P.accent); ctx.restore(); ctx.globalAlpha=1;
}"""

BODIES["name_tag"] = """
function render(t,ctx,w,h){
  const u=U(w,h), k=easeInOut(seg(t,0.1,0.7))*stay(t), a=enter(t,0.5)*stay(t), bh=u*0.15; ctx.font=font(bh*0.42,800); const one=ctx.measureText(P.title).width; ctx.font=font(bh*0.24,600);
  const bw=Math.min(w*0.88,Math.max(one,ctx.measureText(P.subtitle).width)+bh*0.9), x=w*0.06, y=h*(h>w?0.72:0.76);
  if(k<=0)return; box(ctx,x,y,bw*k,bh,bh*0.24,P.bg2); ctx.save(); box(ctx,x,y,bw*k,bh,bh*0.24); ctx.clip(); ctx.globalAlpha=a;
  say(ctx,P.title,x+bh*0.42,y+bh*0.38+(1-a)*bh*0.3,bw-bh*0.8,bh*0.42,800,P.fg); say(ctx,P.subtitle,x+bh*0.42,y+bh*0.74+(1-a)*bh*0.3,bw-bh*0.8,bh*0.24,600,P.accent); ctx.restore(); ctx.globalAlpha=1;
}"""

BODIES["big_number"] = """
function render(t,ctx,w,h){
  bg(ctx,w,h,t); const u=U(w,h), out=stay(t), k=easeOut(seg(t,0.2,Math.min(DUR-1,2.4))), count=v=>P.before+String(v).replace(/\\B(?=(\\d{3})+(?!\\d))/g,',')+P.after, done=seg(t,Math.min(DUR-1,2.4),Math.min(DUR-1,2.4)+0.35);
  ctx.save(); ctx.globalAlpha=out*enter(t,0.05,0.4); ctx.translate(w/2,h*0.46); const s=1+0.06*Math.sin(done*Math.PI); ctx.scale(s,s);
  fit(ctx,count(P.value),w*0.86,u*0.26,900,0.2); ctx.textAlign='center'; ctx.textBaseline='middle'; ctx.fillStyle=P.accent; ctx.fillText(count(Math.round(P.value*k)),0,0); ctx.restore();
  ctx.globalAlpha=out*enter(t,0.4); say(ctx,P.title,w/2,h*0.46+u*0.2,w*0.84,u*0.065,700,P.fg,'center'); ctx.globalAlpha=1;
}"""

BODIES["quote_card"] = """
function render(t,ctx,w,h){
  bg(ctx,w,h,t); const u=U(w,h), out=stay(t); let s=u*0.085, rows; for(;;){ctx.font=font(s,700); rows=lines(ctx,P.title,w*0.8,9); if(rows.length*s*1.25<h*0.5||s<u*0.04)break; s*=0.92}
  ctx.globalAlpha=out*enter(t,0.05)*0.9; ctx.textAlign='center'; ctx.textBaseline='middle'; ctx.fillStyle=P.accent; ctx.font=font(u*0.26,900); ctx.fillText('\\u201C',w/2,h*0.5-rows.length*s*0.625-u*0.03);
  ctx.font=font(s,700); const all=rows.join(' ').split(' ').length, per=Math.min(0.12,(DUR-2.2)/all); let i=0; ctx.textAlign='left';
  rows.forEach((row,r)=>{let x=w/2-ctx.measureText(row).width/2; const y=h*0.5+(r-(rows.length-1)/2)*s*1.25; for(const word of row.split(' ')){const k=enter(t,0.35+i++*per,0.4); ctx.globalAlpha=out*k; ctx.fillStyle=P.fg; ctx.fillText(word,x,y+(1-k)*s*0.35); x+=ctx.measureText(word+' ').width}});
  ctx.globalAlpha=out*enter(t,0.5+all*per); say(ctx,P.subtitle,w/2,h*0.5+rows.length*s*0.625+u*0.07,w*0.8,u*0.045,600,P.accent,'center'); ctx.globalAlpha=1;
}"""

# fields: (name, kind, label, default). Colors, length, beat and size come on top for every template.
SPECS = {
    "chapter_card": dict(label="Chapter card", about="Part number and name between two sections.", duration=4,
                         fields=[("label", "text", "Word before the number", "Part"), ("number", "text", "Number", "1"), ("title", "text", "Title", "The first drop"),
                                 ("subtitle", "text", "Line below", "Everything starts here")]),
    "feature_list": dict(label="Feature list", about="Points that appear one after another with a check mark.", duration=7,
                         fields=[("title", "text", "Title", "What's new"), ("items", "list", "Points, one per line", ["Two new islands", "Faster cars", "Ranked mode", "Daily quests"])]),
    "split_screen": dict(label="Split-screen frame", about="Two halves with name tags. Without pictures the halves stay clear for your videos.", duration=8, overlay=True,
                         fields=[("left", "text", "First name", "Gameplay"), ("right", "text", "Second name", "Reaction"), ("image", "image", "First picture", ""), ("image2", "image", "Second picture", "")]),
    "before_after": dict(label="Before and after", about="A slider wipes between two pictures.", duration=6,
                         fields=[("image", "image", "Before", ""), ("image2", "image", "After", ""), ("left", "text", "Name of the first", "Before"), ("right", "text", "Name of the second", "After")]),
    "product_card": dict(label="Product card", about="Picture, name and price on a card over the video.", duration=5, overlay=True,
                         fields=[("image", "image", "Picture", ""), ("title", "text", "Name", "Turbo kart"), ("subtitle", "text", "Line below", "Limited skin"), ("price", "text", "Price or button", "Free this week")]),
    "tutorial_steps": dict(label="Tutorial steps", about="Numbered steps at the bottom, each with its share of the time.", duration=9, overlay=True,
                           fields=[("items", "list", "Steps, one per line", ["Open the map", "Pick a landing spot", "Grab the first chest"])]),
    "diagram": dict(label="Diagram", about="Boxes joined by arrows, drawn in order.", duration=6,
                    fields=[("title", "text", "Title", "How a round works"), ("items", "list", "Boxes, one per line", ["Drop in", "Collect", "Upgrade", "Win"])]),
    "map_route": dict(label="Map route", about="A line travels from stop to stop.", duration=6,
                      fields=[("title", "text", "Title", "The fastest route"), ("items", "list", "Stops, one per line", ["Spawn", "Bridge", "Tunnel", "Finish"])]),
    "podcast": dict(label="Podcast visualizer", about="Cover, title and moving bars. The bars follow the beat, not the sound.", duration=10,
                    fields=[("title", "text", "Title", "Island talk"), ("subtitle", "text", "Line below", "Episode 12"), ("image", "image", "Cover", "")]),
    "end_screen": dict(label="End screen", about="Thanks, island code and two places for the next videos.", duration=8,
                       fields=[("title", "text", "Title", "Thanks for watching"), ("subtitle", "text", "Line below", "Play it yourself"), ("code", "text", "Island code", "1234-5678-9012"),
                               ("left", "text", "First place", "Watch next"), ("right", "text", "Second place", "Subscribe"), ("image", "image", "First picture", ""), ("image2", "image", "Second picture", "")]),
    "scorebug": dict(label="Scorebug", about="Two teams, their points and a clock at the top.", duration=8, overlay=True,
                     fields=[("left", "text", "First team", "RED"), ("score", "number", "Points of the first", 2, 0, 9999), ("right", "text", "Second team", "BLUE"), ("score2", "number", "Points of the second", 1, 0, 9999),
                             ("clock", "number", "Clock in seconds, 0 for none", 90, 0, 5999), ("goal", "choice", "One point more half way", "none", ("none", "left", "right"))]),
    "stream_alert": dict(label="Stream alert", about="Name and thanks with confetti.", duration=4, overlay=True,
                         fields=[("title", "text", "Name", "New follower"), ("subtitle", "text", "Line below", "Thanks for joining")]),
    "name_tag": dict(label="Name tag", about="Lower third over the video, no green screen needed.", duration=5, overlay=True,
                     fields=[("title", "text", "Name", "Your name"), ("subtitle", "text", "Line below", "Island creator")]),
    "big_number": dict(label="Big number", about="A number counts up to its value.", duration=5,
                       fields=[("value", "number", "Number", 1200000, 0, 999999999999), ("before", "text", "In front", ""), ("after", "text", "Behind", "+"), ("title", "text", "What it counts", "plays in the first week")]),
    "quote_card": dict(label="Quote", about="A sentence word by word, with who said it.", duration=6,
                       fields=[("title", "text", "Quote", "The best parkour island this year"), ("subtitle", "text", "Who said it", "A player")]),
}
