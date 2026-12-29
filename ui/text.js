/* Titles with any font, color, gradient, shadow and moving words. The first half draws them and knows nothing of
   the panel: the export loads this same file into its Edge page (backend/edit/export_canvas.py), so the preview and
   the finished video come from one piece of code. A title that uses none of these fields is drawn as it always was.
   Lengths are in letter sizes (tracking, leading, bgPad, bgRadius) or in pixels of a 720-line frame (shadows). */
(()=>{
'use strict';
const FIELDS=['gradient','tracking','leading','shadows','fontFile','bgPad','bgRadius','outlineJoin','tanim'],LEADING=1.12,PAD=.32,RADIUS=.16,FAR=20000;
const clamp=(v,a=0,b=1)=>Math.max(a,Math.min(b,v)),easeOut=k=>1-Math.pow(1-k,3),back=k=>1+2.70158*Math.pow(k-1,3)+1.70158*Math.pow(k-1,2);
const styled=c=>FIELDS.some(k=>c[k]!=null&&!(Array.isArray(c[k])&&!c[k].length));
const localFamily=sha=>'IMKLocal-'+String(sha).slice(0,20);
const familyOf=c=>(c.fontFile?"'"+localFamily(c.fontFile.sha256)+"', ":'')+(c.font==='Geist Mono'?"'Geist Mono', monospace":"'"+(c.font||'Geist')+"', sans-serif");
const words=t=>String(t||'').match(/\S+/g)||[];
// Where a moving title is: 0 to 1 while it moves, null at rest. backend/edit/export_text.py moment() is the same.
function moment(c,p,L){const a=c.tanim;if(!a)return null;
  if(a.kind==='highlight'){const n=words(c.text).length;return n?(Math.min(n-1,Math.floor(Math.max(0,p)/L*n))+.5)/n:null}
  const D=Math.min(a.dur||1,L),q=a.out?Math.min(p,L-p):p;return q>=D?null:Math.max(0,q/D)}
// Numbers count up from zero and keep their decimals and commas.
const counted=(text,k)=>String(text).replace(/\d+(?:,\d{3})*(?:\.\d+)?/g,t=>{const dot=t.indexOf('.'),places=dot<0?0:t.length-dot-1,v=(parseFloat(t.replace(/,/g,''))*k).toFixed(places);
  return t.includes(',')?v.replace(/\B(?=(\d{3})+(?!\d))/g,','):v});
const letters=typeof Intl!=='undefined'&&Intl.Segmenter?t=>[...new Intl.Segmenter(undefined,{granularity:'grapheme'}).segment(t)].map(s=>s.segment):t=>[...t];
const RIGHT_TO_LEFT=/[\u0590-\u08FF\uFB1D-\uFDFF\uFE70-\uFEFC]/;
const spaced=(x,px)=>{if('letterSpacing' in x)x.letterSpacing=px+'px'};

function layout(x,c,W,H,zoom,family){
  const u=Math.min(W,H)/720,k=u*zoom*(c.scale||1),size=(c.size||56)*k,track=(c.tracking||0)*size,lh=size*(c.leading||LEADING),al=c.align||'center';
  x.font=(c.weight||800)+' '+size+'px '+(family||familyOf(c));x.textAlign='left';x.textBaseline='middle';spaced(x,track);
  const ax=(al==='left'?W*.07:al==='right'?W*.93:W/2)+(c.x||0)/100*W,ay=H*(c.ty!=null?c.ty:.5)+(c.y||0)/100*H,texts=String(c.text||'').split('\n'),top=ay-lh*(texts.length-1)/2;
  const lines=texts.map((text,i)=>{const m=x.measureText(text),w=Math.max(0,m.width-(text?track:0));
    return{text,w,x:al==='left'?ax:al==='right'?ax-w:ax-w/2,y:top+i*lh,ink:[m.actualBoundingBoxLeft||0,m.actualBoundingBoxAscent||0,m.actualBoundingBoxRight||0,m.actualBoundingBoxDescent||0]}});
  const left=Math.min(...lines.map(l=>l.x)),right=Math.max(...lines.map(l=>l.x+l.w)),pad=size*(c.bgPad!=null?c.bgPad:PAD);
  return{u,k,size,track,lh,ax,ay,lines,left,right,top:top-lh/2,bottom:top+lh*(lines.length-.5),outline:(c.outline||0)*2*u,
    box:[left-pad,top-lh/2-pad*.35,right-left+pad*2,lh*lines.length+pad*.7],radius:size*(c.bgRadius!=null?c.bgRadius:RADIUS)}}
const turn=(x,c,l)=>{if(c.rot){x.translate(l.ax,l.ay);x.rotate(c.rot*Math.PI/180);x.translate(-l.ax,-l.ay)}};

const shadowsOf=(c,l,soft)=>c.shadows&&c.shadows.length?c.shadows.map(s=>({x:(s.x||0)*l.k,y:(s.y||0)*l.k,blur:(s.blur||0)*l.k,color:s.color||'#000000'}))
  :[{x:0,y:0,blur:l.size*(c.glow?.6:.15),color:c.glow?c.color||'var(--fg-inverse)':soft||'color-mix(in srgb, var(--bg) 45%, transparent)'}];
function fillOf(x,c,l){const g=c.gradient;if(!g||!g.stops||g.stops.length<2)return c.color||'var(--fg-inverse)';
  const a=(g.angle!=null?g.angle:90)*Math.PI/180,w=l.right-l.left,h=l.bottom-l.top,r=(Math.abs(Math.cos(a))*w+Math.abs(Math.sin(a))*h)/2||1,cx=(l.left+l.right)/2,cy=(l.top+l.bottom)/2;
  const fill=x.createLinearGradient(cx-Math.cos(a)*r,cy-Math.sin(a)*r,cx+Math.cos(a)*r,cy+Math.sin(a)*r);for(const[at,color]of g.stops)fill.addColorStop(clamp(at),color);return fill}

// What is drawn and how each piece stands at q: whole lines at rest, else words, letters or lines.
function pieces(x,c,l,q){const whole=l.lines.map(n=>({text:n.text,x:n.x,y:n.y,w:n.w}));if(q==null)return whole;
  const a=c.tanim,kind=a.kind;if(kind==='counter')return whole;
  if(kind==='tracking'){const k=easeOut(q),extra=(1-k)*.6*l.size;return whole.map(n=>{const grow=extra*Math.max(0,letters(n.text).length-1),al=c.align||'center';return{...n,x:n.x-(al==='left'?0:al==='right'?grow:grow/2),spacing:l.track+extra,alpha:k}})}
  const by=kind==='highlight'?'word':a.by||'word',out=[];
  for(const n of whole){const add=(text,from)=>out.push({text,x:n.x+x.measureText(n.text.slice(0,from)).width,y:n.y,w:Math.max(0,x.measureText(text).width-l.track)});
    // Letters that join up or run right to left stay together: the line moves as one.
    if(by==='line'||RIGHT_TO_LEFT.test(n.text))out.push(n);
    else if(by==='word')for(const m of n.text.matchAll(/\S+/g))add(m[0],m.index);
    else{let from=0;for(const t of letters(n.text)){if(t.trim())add(t,from);from+=t.length}}}
  const N=out.length;if(kind==='highlight'){const on=Math.floor(q*N);return out.map((p,i)=>i===on?{...p,fill:a.color||'var(--amber)'}:p)}
  if(kind==='typewriter')return out.slice(0,Math.floor(q*N+1e-6));
  const own=N>1?.5:1;
  return out.map((p,i)=>{const k=clamp((q-(N>1?i/(N-1)*(1-own):0))/own);
    if(kind==='bounce')return{...p,scale:Math.max(0,back(k)),alpha:clamp(k*4)};
    if(kind==='slide')return{...p,dy:(1-easeOut(k))*.7*l.size,alpha:k};
    return{...p,dy:(1-easeOut(k))*l.lh,clip:true}}).filter(p=>p.alpha!==0&&p.scale!==0)}

function paint(x,c,W,H,zoom=1,{q=null,family='',soft=''}={}){
  if(q!=null&&c.tanim.kind==='counter')c={...c,text:counted(c.text,easeOut(q))};
  x.save();const l=layout(x,c,W,H,zoom,family);turn(x,c,l);
  if(c.bg){x.fillStyle=c.bg;x.beginPath();x.roundRect(...l.box,Math.min(l.radius,l.box[2]/2,l.box[3]/2));x.fill()}
  const fill=fillOf(x,c,l),alpha=x.globalAlpha,list=pieces(x,c,l,q);
  const each=draw=>{for(const p of list){x.save();
    if(p.clip){x.beginPath();x.rect(p.x-l.size,p.y-l.lh/2,p.w+l.size*2,l.lh);x.clip()}
    if(p.dy)x.translate(0,p.dy);if(p.scale!=null){x.translate(p.x+p.w/2,p.y);x.scale(p.scale,p.scale);x.translate(-p.x-p.w/2,-p.y)}
    if(p.alpha!=null)x.globalAlpha=alpha*p.alpha;if(p.spacing!=null)spaced(x,p.spacing);draw(p);x.restore()}};
  const stroke=p=>{x.lineJoin=c.outlineJoin||'round';x.miterLimit=4;x.lineWidth=l.outline;x.strokeStyle=c.outlineColor||'var(--bg)';x.strokeText(p.text,p.x,p.y)};
  // The shadow alone: the letters are drawn far outside and only their shadow falls into the picture.
  for(const s of shadowsOf(c,l,soft).reverse())each(p=>{const m=x.getTransform();x.setTransform(new DOMMatrix([1,0,0,1,-FAR,0]).multiply(m));
    x.shadowColor=s.color;x.shadowBlur=s.blur;x.shadowOffsetX=FAR+s.x;x.shadowOffsetY=s.y;x.fillStyle='#000';x.fillText(p.text,p.x,p.y);if(l.outline){x.lineJoin=c.outlineJoin||'round';x.miterLimit=4;x.lineWidth=l.outline;x.strokeStyle='#000';x.strokeText(p.text,p.x,p.y)}});
  if(l.outline)each(stroke);
  each(p=>{x.fillStyle=p.fill||fill;x.fillText(p.text,p.x,p.y)});
  x.restore()}

// The frame a title needs, rotation included: [left, top, right, bottom], never too small.
function bounds(x,c,W,H,zoom=1,{q=null,family='',soft=''}={}){
  x.save();const l=layout(x,c,W,H,zoom,family);turn(x,c,l);const m=x.getTransform();x.restore();
  const box=[Infinity,Infinity,-Infinity,-Infinity],cover=(a,b,d,e,p)=>{for(const[px,py]of[[a,b],[d,b],[a,e],[d,e]]){const t=m.transformPoint(new DOMPoint(px,py));box[0]=Math.min(box[0],t.x-p[0]);box[1]=Math.min(box[1],t.y-p[1]);box[2]=Math.max(box[2],t.x+p[2]);box[3]=Math.max(box[3],t.y+p[3])}};
  let sides=[0,0,0,0];for(const s of shadowsOf(c,l,soft)){const b=s.blur*2;sides=[Math.max(sides[0],b-s.x),Math.max(sides[1],b-s.y),Math.max(sides[2],b+s.x),Math.max(sides[3],b+s.y)]}
  const wide=q==null?0:c.tanim.kind==='tracking'?l.size*.6*Math.max(...l.lines.map(n=>n.text.length)):l.size*1.2,room=sides.map(s=>s+l.outline*2+4+wide);
  if(c.bg)cover(l.box[0],l.box[1],l.box[0]+l.box[2],l.box[1]+l.box[3],[4,4,4,4]);
  for(const n of l.lines)cover(n.x-n.ink[0],n.y-n.ink[1],n.x+n.ink[2],n.y+n.ink[3],room);
  return box}
window.IMKText={styled,moment,layout,paint,bounds,counted,localFamily,familyOf};
if(!window.IMKExt)return;

// ---------- the panel ----------
const EXT=window.IMKExt,WEIGHTS={Geist:[400,600,700,800,900],'Geist Mono':[400,500],Bungee:[400],Anton:[400]},BUNDLED=[['Geist','Geist'],['Bungee','Bungee'],['Anton','Anton'],['Geist Mono','Geist Mono']];
const BASIC=['var(--fg-inverse)','var(--bg)','var(--amber)','var(--red)','var(--green)','var(--blue)'],PART=384*1024;
const near=(list,v)=>list.reduce((a,b)=>Math.abs(b-v)<Math.abs(a-v)?b:a);
const NO_SHADOW=[{x:0,y:0,blur:0,color:'#00000000'}],same=(a,b)=>JSON.stringify(a)===JSON.stringify(b);
const unpack=s=>{const t=atob(s),b=new Uint8Array(t.length);for(let i=0;i<t.length;i++)b[i]=t.charCodeAt(i);return b};
const pack=b=>{let s='';for(let i=0;i<b.length;i+=8192)s+=String.fromCharCode(...b.subarray(i,i+8192));return btoa(s)};
// What the browser makes of a color, as #RRGGBB and how solid it is (0 to 1).
function read(value){if(!value)return{hex:'#ffffff',alpha:1};const cv=read.cv=read.cv||Object.assign(document.createElement('canvas'),{width:1,height:1}),x=read.x=read.x||cv.getContext('2d',{willReadFrequently:true});
  x.clearRect(0,0,1,1);x.fillStyle='#ffffff';x.fillStyle=value;x.fillRect(0,0,1,1);const d=x.getImageData(0,0,1,1).data;return{hex:'#'+[d[0],d[1],d[2]].map(v=>v.toString(16).padStart(2,'0')).join(''),alpha:d[3]/255}}
const write=(hex,alpha)=>(hex+(alpha<.998?Math.round(clamp(alpha)*255).toString(16).padStart(2,'0'):'')).toUpperCase();
const typed=t=>{const m=String(t).trim().match(/^#?([0-9a-f]{3}|[0-9a-f]{4}|[0-9a-f]{6}|[0-9a-f]{8})$/i);if(!m)return null;const h=m[1];return'#'+(h.length<5?[...h].map(v=>v+v).join(''):h).toUpperCase()};

const field='background:var(--input-bg);border:1px solid var(--border);border-radius:3px;color:var(--fg);font:inherit;font-size:12px;height:28px;padding:0 8px;outline:none;min-width:0',btn='border:1px solid var(--border-subtle);background:var(--btn-bg);color:var(--fg);font:inherit;font-size:12px;height:28px;padding:0 10px;border-radius:3px;cursor:pointer;white-space:nowrap';
EXT.block('txColor',`<div style="display:flex;flex-direction:column;gap:7px">
  <div style="display:flex;gap:7px;flex-wrap:wrap"><sc-for list="{{ bk.items }}" as="sw" hint-placeholder-count="6"><button data-film="" sc-camel-on-click="{{ sw.onClick }}" title="{{ sw.label }}" style="width:24px;height:24px;border-radius:50%;background:{{ sw.c }};box-shadow:{{ sw.ring }};border:1px solid var(--border);cursor:pointer;padding:0;color:var(--muted);font-size:12px;line-height:1">{{ sw.glyph }}</button></sc-for></div>
  <div style="display:flex;gap:6px;align-items:center"><input type="color" value="{{ bk.hex }}" sc-camel-on-change="{{ bk.onHex }}" title="Choose any color" aria-label="{{ bk.pickLabel }}" style="width:34px;height:28px;padding:2px;border:1px solid var(--border);border-radius:3px;background:var(--input-bg);cursor:pointer"><input value="{{ bk.text }}" sc-camel-on-change="{{ bk.onText }}" sc-camel-on-blur="{{ bk.onTextDone }}" sc-camel-on-key-down="{{ bk.onTextKey }}" placeholder="#FFD400" aria-label="{{ bk.codeLabel }}" sc-camel-spell-check="false" style="${field};flex:1;width:80px;font-family:var(--font-mono);font-size:11px"><button sc-camel-on-click="{{ bk.onPick }}" title="Take a color from the picture" style="${btn}">{{ bk.pickText }}</button></div></div>`);
EXT.block('txFile',`<label style="${btn};display:flex;align-items:center;justify-content:center;font-weight:600"><input type="file" accept=".ttf,.otf,.woff,.woff2" sc-camel-on-change="{{ bk.onFile }}" style="display:none">{{ bk.text }}</label>`);
EXT.block('txLine',`<div style="display:flex;gap:6px"><input value="{{ bk.value }}" sc-camel-on-change="{{ bk.onChange }}" sc-camel-on-key-down="{{ bk.onKey }}" placeholder="{{ bk.hint }}" aria-label="{{ bk.hint }}" style="${field};flex:1"><button sc-camel-on-click="{{ bk.onClick }}" style="${btn}">{{ bk.button }}</button></div>`);

EXT.block('txInput',`<input value="{{ bk.value }}" sc-camel-on-change="{{ bk.onChange }}" aria-label="{{ bk.name }}" style="${field};width:100%;box-sizing:border-box">`);
EXT.block('txImage',`<div style="display:flex;gap:6px"><label style="${btn};flex:1;display:flex;align-items:center;justify-content:center"><input type="file" accept="image/*" sc-camel-on-change="{{ bk.onFile }}" style="display:none">{{ bk.text }}</label><sc-if value="{{ bk.filled }}"><button sc-camel-on-click="{{ bk.onClear }}" style="${btn}">Remove</button></sc-if></div>`);
EXT.block('txScene',`<div ref="{{ bk.host }}" style="position:relative;aspect-ratio:{{ bk.ar }};max-height:300px;border-radius:3px;overflow:hidden;background:var(--bg-hover)"></div>`);

// A scene of our own templates in a frame that reaches nothing outside: `script` draws it.
const SEALED="default-src 'none'; img-src data:; style-src 'unsafe-inline'; script-src 'unsafe-inline'";
const sealed=(html,script)=>'<!doctype html><meta http-equiv="Content-Security-Policy" content="'+SEALED+'"><style>html,body{margin:0;height:100%;overflow:hidden;background:transparent!important}#stage{display:block;width:100%;height:100%;object-fit:contain}</style>'+html+'<script>'+script+'<\/script>';
const playing=html=>sealed(html,'addEventListener("load",()=>{const c=document.getElementById("stage"),x=c.getContext("2d"),w=c.width,h=c.height,t0=performance.now();(function go(){x.setTransform(1,0,0,1,0,0);x.globalAlpha=1;x.clearRect(0,0,w,h);render(((performance.now()-t0)/1000)%(DUR+0.6),x,w,h);requestAnimationFrame(go)})()})');
// One picture of a scene, as a data: address.
function still(html,at){return new Promise((ok,bad)=>{const el=document.createElement('iframe'),end=()=>{clearTimeout(timer);window.removeEventListener('message',hear);el.remove()},timer=setTimeout(()=>{end();bad(Error('The template did not draw.'))},8000);
  const hear=e=>{if(e.source!==el.contentWindow||!e.data||!e.data.imkStill)return;end();ok(e.data.imkStill)};window.addEventListener('message',hear);
  el.setAttribute('sandbox','allow-scripts');el.setAttribute('aria-hidden','true');el.tabIndex=-1;el.style.cssText='position:fixed;left:-10000px;top:0;width:16px;height:16px;border:0;opacity:0;pointer-events:none';
  el.srcdoc=sealed(html,'addEventListener("load",()=>{const c=document.getElementById("stage");c.width=320;c.height=180;render('+(+at||0)+',c.getContext("2d"),320,180);parent.postMessage({imkStill:c.toDataURL("image/png")},"*")})');document.body.appendChild(el)})}
// A picked picture, small enough for a scene: the longest side first, then the quality.
async function shrink(file){const img=await createImageBitmap(file),MOST=225000;for(const side of [1280,960,720,480,320]){const f=Math.min(1,side/Math.max(img.width,img.height)),cv=Object.assign(document.createElement('canvas'),{width:Math.max(1,Math.round(img.width*f)),height:Math.max(1,Math.round(img.height*f))});cv.getContext('2d').drawImage(img,0,0,cv.width,cv.height);
  for(const q of [.9,.75,.6]){const url=cv.toDataURL('image/webp',q);if(url.length<=MOST)return url}}throw Error('This picture is too large.')}
const SHAPES={'16:9':[1280,720],'9:16':[720,1280],'1:1':[960,960],'4:5':[864,1080]};

EXT.mixin(Base=>class extends Base{
  // ---------- templates ----------
  async txTemplates(){if(this.txTplAsked)return;this.txTplAsked=true;
    // The old lower third sits on a green screen: placed, it covers the video. Name tag is the same bar with nothing behind it.
    try{const r=await IMK.rpc('imk_text_template',{}),all=(r.templates||[]).filter(t=>t.id!=='lower_third');this.setState({txTemplates:all});
      for(const t of all){try{const url=await still(t.html,t.at);this.setState(s=>({txStills:{...s.txStills,[t.id]:url}}))}catch(e){}}}
    catch(e){this.txTplAsked=false}}
  txSize(){return(SHAPES[this.state.aspect]||SHAPES['16:9']).join('x')}
  txOpen(t){this.txScene='';this.setState({txTpl:{id:t.id,params:{}},txTplError:''});this.txPreview()}
  // The preview follows the form a moment after the last change.
  txPreview(){clearTimeout(this.txWait);this.txWait=setTimeout(async()=>{const q=this.state.txTpl;if(!q)return;const params={...q.params,size:this.txSize()};
    try{const r=await IMK.rpc('imk_text_template',{template:q.id,params});if(this.state.txTpl===q){this.txScene=playing(r.html);this.txShow();this.setState({txDocSize:params.size,txTplError:''})}}catch(e){if(this.state.txTpl===q)this.setState({txTplError:e.message})}},250)}
  // The playing scene sits in a frame of its own; the markup only keeps its place.
  txHost=el=>{this.txSpot=el;if(el)this.txShow()};
  txShow(){const el=this.txSpot;if(!el||!this.txScene||el.firstChild&&el.firstChild.srcdoc===this.txScene)return;const f=document.createElement('iframe');f.setAttribute('sandbox','allow-scripts');f.title='Preview';f.tabIndex=-1;f.style.cssText='position:absolute;inset:0;width:100%;height:100%;border:0;pointer-events:none';
    f.srcdoc=this.txScene;f.onload=()=>{while(el.firstChild&&el.firstChild!==f)el.firstChild.remove()};el.appendChild(f)}
  txClose(){this.txScene='';this.setState({txTpl:null,txDocSize:'',txTplError:''})}
  txParam(name,value){this.setState(s=>s.txTpl?{txTpl:{...s.txTpl,params:{...s.txTpl.params,[name]:value}}}:null);this.txPreview()}
  async txPlace(t){const s=this.state,q=s.txTpl;if(!s.pid||!q||s.txPlacing)return;const pid=s.pid,at=this.tNow||0;this.setState({txPlacing:true,txTplError:''});
    try{const made=await IMK.rpc('imk_motion_generate',{project_id:pid,template:q.id,params:{...q.params,size:this.txSize()},name:t.label});await IMK.projects.idle();
      let r=await IMK.rpc('imk_motion_place',{project_id:pid,scene_id:made.scene.id,sequence_id:s.seqCur||'',at,fps:30,transparent:!!t.overlay,track:t.overlay?'__top':''});
      while(r.status==='running')r=await IMK.rpc('imk_motion_place',{job_id:r.job_id});
      await IMK.projects.refresh();this.toast(r.placed?t.label+' placed at the playhead':r.place_error||'Added to Media')}
    catch(e){this.setState({txTplError:e.message})}finally{this.setState({txPlacing:false})}}
  renderClip(x,c,p,...rest){this.txAt=p;return super.renderClip(x,c,p,...rest)}
  drawText(x,c,W,H,zoom){if(!styled(c))return super.drawText(x,c,W,H,zoom);if(!IMK.fontsReady)return;if(c.fontFile)this.txFont(c.fontFile);
    paint(x,c,W,H,zoom,{q:moment(c,this.txAt||0,EXT.length(c))})}
  // The handles go around what is drawn.
  gzBox(c,W,H){const b=super.gzBox(c,W,H);if(!b||!c||c.kind!=='text'||!styled(c))return b;
    const x=this.txMeasure=this.txMeasure||document.createElement('canvas').getContext('2d'),a=c.anim&&c.anim.length&&window.IMKAnim?window.IMKAnim.at(c,(this.tNow!=null?this.tNow:this.state.t||0)-c.start).clip:c,l=layout(x,a,W,H,1);
    const room=a.bg?0:l.size*.08,q=[l.box[0],l.box[1],l.box[0]+l.box[2],l.box[1]+l.box[3]],z=a.bg?q:[l.left-room,l.top,l.right+room,l.bottom],r=(a.rot||0)*Math.PI/180,at=(px,py)=>[l.ax+(px-l.ax)*Math.cos(r)-(py-l.ay)*Math.sin(r),l.ay+(px-l.ax)*Math.sin(r)+(py-l.ay)*Math.cos(r)];
    return{...b,corners:[at(z[0],z[1]),at(z[2],z[1]),at(z[2],z[3]),at(z[0],z[3])],pivot:[l.ax,l.ay],center:at((z[0]+z[2])/2,(z[1]+z[3])/2)}}
  // ---------- fonts of this PC ----------
  txFont(file){const all=this.txLoaded=this.txLoaded||new Map();if(all.has(file.sha256))return all.get(file.sha256);
    const work=(async()=>{const parts=[];for(let i=0,n=1;i<n;i++){const r=await IMK.rpc('imk_text_font_data',{sha256:file.sha256,part:i});n=r.parts;parts.push(unpack(r.b64))}
      const face=new FontFace(localFamily(file.sha256),await new Blob(parts).arrayBuffer(),{weight:'1 1000'});await face.load();document.fonts.add(face);this.dirty=true;this.setState({txLost:{...this.state.txLost,[file.sha256]:false}})})();
    all.set(file.sha256,work);work.catch(()=>{this.setState({txLost:{...this.state.txLost,[file.sha256]:true}});setTimeout(()=>all.delete(file.sha256),15000)});return work}
  async txList(){if(this.txAsked)return;this.txAsked=true;try{const r=await IMK.rpc('imk_text_fonts',{}),p=await IMK.rpc('imk_text_palettes',{});this.setState({txFonts:r.added||[],txInstalled:r.installed||[],txPalettes:p.palettes||[]})}catch(e){this.txAsked=false}}
  txUse(row,note){this.txLoaded?.delete(row.sha256);this.setState(s=>({txFonts:[...(s.txFonts||[]).filter(f=>f.sha256!==row.sha256),row],txNote:note||''}));
    this.setPicked(c=>({fontFile:{sha256:row.sha256,name:row.name,style:row.style},font:'Geist',weight:near(WEIGHTS.Geist,c.weight||800)}))}
  async txPickFont(v){if(!v)return;
    if(v.startsWith('b:')){const font=v.slice(2);this.setPicked(c=>({font,fontFile:undefined,weight:near(WEIGHTS[font],c.weight||800)}));this.setState({txNote:''});return}
    if(v.startsWith('l:')){const row=(this.state.txFonts||[]).find(f=>f.sha256===v.slice(2));if(row)this.txUse(row,'');return}
    this.setState({txBusy:true});try{const r=await IMK.rpc('imk_text_font_add',{path:v.slice(2)});this.txUse(r.font,r.note)}catch(e){this.toast(e.message)}finally{this.setState({txBusy:false})}}
  async txAddFile(file){if(!file)return;if(file.size>40*1024*1024){this.toast('The font is larger than 40 MB');return}this.setState({txBusy:true});
    try{const bytes=new Uint8Array(await file.arrayBuffer()),parts=Math.max(1,Math.ceil(bytes.length/PART)),id=String(Date.now())+Math.random();let r;
      for(let i=0;i<parts;i++)r=await IMK.rpc('imk_text_font_upload',{name:file.name,part:i,parts,upload_id:id,b64:pack(bytes.subarray(i*PART,(i+1)*PART))});this.txUse(r.font,r.note)}
    catch(e){this.toast(e.message)}finally{this.setState({txBusy:false})}}
  // ---------- a color from the picture: the next click on the preview ----------
  txPick(done,key){this.txPickEnd?.();const over=e=>{const cv=this.canvasRef.current;if(!cv)return null;const r=cv.getBoundingClientRect(),px=(e.clientX-r.left)/r.width,py=(e.clientY-r.top)/r.height;return px>=0&&py>=0&&px<1&&py<1?[Math.floor(px*cv.width),Math.floor(py*cv.height)]:null};
    const down=e=>{e.preventDefault();e.stopImmediatePropagation();const at=over(e);end();if(!at)return;
      // One pixel on a canvas of its own: reading the preview itself would take it off the graphics card.
      try{const one=Object.assign(document.createElement('canvas'),{width:1,height:1}),x=one.getContext('2d',{willReadFrequently:true});x.drawImage(this.canvasRef.current,at[0],at[1],1,1,0,0,1,1);const d=x.getImageData(0,0,1,1).data;done('#'+[d[0],d[1],d[2]].map(v=>v.toString(16).padStart(2,'0')).join('').toUpperCase())}
      catch(err){this.toast('This picture does not give its colors away. Type the color instead.')}};
    const stop=e=>{if(e.key==='Escape'){e.preventDefault();e.stopImmediatePropagation();end()}},end=()=>{window.removeEventListener('pointerdown',down,true);window.removeEventListener('keydown',stop,true);document.body.style.cursor='';this.txPickEnd=null;this.setState({txPicking:null})};
    this.txPickEnd=end;window.addEventListener('pointerdown',down,true);window.addEventListener('keydown',stop,true);document.body.style.cursor='crosshair';this.setState({txPicking:key});this.toast('Click a color in the picture')}
  componentWillUnmount(){this.txPickEnd?.();clearTimeout(this.txWait);super.componentWillUnmount?.()}
});

// A color row: swatches, saved palettes, the system picker, a code field and the picture picker.
function colorRow(c,s,k,label,key,value,set,{none=false,list=BASIC}={}){const now=read(value),code=value?/^#/.test(value)?value.toUpperCase():write(now.hex,now.alpha):'',edit=s.txCode,mine=edit&&edit.key===key;
  const saved=[...new Set((s.txPalettes||[]).flatMap(p=>p.colors))].filter(v=>!list.includes(v)).slice(0,18),ring='0 0 0 2px var(--accent)';
  const finish=()=>{const q=c.state.txCode;if(!q||q.key!==key)return;c.setState({txCode:null});if(q.text===code||!q.text.trim())return;const v=typed(q.text);if(v)set(v);else c.toast('Type a color like #FFD400')};
  return k.Bk('txColor',{label,hex:now.hex,text:mine?edit.text:code,pickLabel:label+' picker',codeLabel:label+' code',pickText:s.txPicking===key?'Click…':'Pick',
    items:[...(none?[{c:'transparent',glyph:'⌀',label:'None',ring:value?'none':ring,onClick:()=>set(null)}]:[]),...[...list,...saved].map(v=>({c:v,glyph:'',label:v,ring:value===v?ring:'none',onClick:()=>set(v)}))],
    onHex:e=>set(write(e.target.value,now.alpha||1)),onText:e=>c.setState({txCode:{key,text:e.target.value}}),onTextDone:finish,onTextKey:e=>{if(e.key==='Enter')e.currentTarget.blur();else if(e.key==='Escape'){c.setState({txCode:null})}},
    onPick:()=>c.txPick(v=>set(v),key)})}
// A slider inside a list or an object (a shadow, a gradient): the whole value is written back.
function part(c,k,label,value,min,max,step,unit,put,rest){const v=Number.isFinite(value)?value:rest,go=n=>put(clamp(n,min,max)),q=c.state.txNum,mine=q&&q.label===label,
    done=()=>{const e=c.state.txNum;if(!e||e.label!==label)return;c.setState({txNum:null});const n=parseFloat(e.text.replace(',','.'));if(e.text!==v+unit&&Number.isFinite(n))go(n)};
  return k.Bk('slider',{label,value:v,min,max,step,track:'var(--border-light)',num:mine?q.text:v+unit,numHint:'',numTitle:'Type a value, or use the arrow keys',onChange:e=>go(+e.target.value),onReset:()=>put(rest),onNumDown:()=>{},onNumReset:()=>put(rest),onNumFocus:e=>e.currentTarget.select(),onNum:e=>c.setState({txNum:{label,text:e.target.value}}),onNumBlur:done,
    onNumKey:e=>{if(e.key==='ArrowUp'||e.key==='ArrowDown'){e.preventDefault();go(+(v+step*(e.shiftKey?10:1)*(e.key==='ArrowUp'?1:-1)).toFixed(3))}else if(e.key==='Enter')e.currentTarget.blur();else if(e.key==='Escape')c.setState({txNum:null})}})}
const MOVES=[['none','None'],['typewriter','Typewriter'],['highlight','Word highlight'],['bounce','Bounce'],['slide','Slide up'],['reveal','Rise from a line'],['counter','Count up'],['tracking','Letters close up']];

EXT.leftTab({key:'templates',glyph:'▤',label:'Templates',count:(c,s)=>s.txTemplates?s.txTemplates.length:'',blocks(c,s,k){
  c.txTemplates();const{Bk,TI}=k,all=s.txTemplates||[],q=s.txTpl,t=q&&all.find(r=>r.id===q.id);if(!all.length)return[Bk('note',{text:'Loading the templates…'})];
  if(!t)return[Bk('note',{text:'Pick one, fill it in and place it at the playhead.'}),Bk('tiles',{min:'104px',items:all.map(r=>TI({label:r.label,ar:'16 / 9',hasImg:!!s.txStills?.[r.id],img:s.txStills?.[r.id]?'url('+s.txStills[r.id]+')':'none',hasBadge:!!r.overlay,badge:'overlay',onClick:()=>c.txOpen(r)}))})];
  if(s.txDocSize&&s.txDocSize!==c.txSize()&&!s.txTplError)Promise.resolve().then(()=>c.txPreview());
  const out=[Bk('button',{text:'‹  All templates',onClick:()=>c.txClose()}),Bk('txScene',{label:t.label,host:c.txHost,ar:(SHAPES[s.aspect]||SHAPES['16:9']).join(' / ')}),Bk('note',{text:t.about+(t.overlay?' It lies over your video.':'')})];
  for(const f of t.fields){const v=q.params[f.name]!==undefined?q.params[f.name]:f.default,put=n=>c.txParam(f.name,n);
    if(f.kind==='text')out.push(Bk('txInput',{label:f.label,name:f.label,value:v,onChange:e=>put(e.target.value)}));
    else if(f.kind==='list')out.push(Bk('text',{label:f.label,value:Array.isArray(v)?v.join('\n'):v,onChange:e=>put(e.target.value)}));
    else if(f.kind==='choice')out.push(Bk('select',{label:f.label,value:v,onChange:e=>put(e.target.value),options:f.choices.map(o=>({v:o,label:o==='none'?'Nobody':t.fields.find(g=>g.name===o)?String(q.params[o]!==undefined?q.params[o]:t.fields.find(g=>g.name===o).default):o}))}));
    else if(f.kind==='color')out.push(colorRow(c,s,k,f.label,'tpl-'+f.name,v,n=>put(n.slice(0,7).toLowerCase()),{list:[]}));
    else if(f.kind==='image')out.push(Bk('txImage',{label:f.label,filled:!!v,text:v?'Change picture':'Choose picture',onClear:()=>put(''),onFile:async e=>{const file=e.target.files[0];e.target.value='';if(!file)return;try{put(await shrink(file))}catch(err){c.toast(err.message||'This picture can\'t be read')}}}));
    else out.push(f.hi>1000?Bk('txInput',{label:f.label,name:f.label,value:v,onChange:e=>put(e.target.value)}):part(c,k,f.label,v,f.lo,f.name==='duration'?30:f.hi,f.name==='duration'?.5:1,'',put,f.default))}
  if(s.txTplError)out.push(Bk('note',{text:s.txTplError}));
  out.push(Bk('button',{text:s.txPlacing?'Making the clip…':s.pid?'Place at the playhead':'Open a project first',onClick:()=>c.txPlace(t)}));return out}});

EXT.rightTab({key:'text',glyph:'T',label:'Text',kinds:['text'],blocks(c,s,clip,k){
  c.txList();const{Bk,S,SG}=k,set=patch=>c.setPicked(patch),of=(key,def)=>clip[key]!=null?clip[key]:def,row=(label,key,opt)=>colorRow(c,s,k,label,key,clip[key]||null,v=>set({[key]:v==null?null:v}),opt),out=[];
  const local=clip.fontFile,added=s.txFonts||[],known=added.find(f=>f.sha256===local?.sha256),lost=local&&s.txLost?.[local.sha256];
  out.push(Bk('text',{label:'Content',value:clip.text||'',onChange:e=>c.setClip(clip.id,{text:e.target.value})}));
  const name=f=>f.name+(f.style&&f.style!=='Regular'?' '+f.style:''),have=new Set(added.map(name));
  out.push(Bk('select',{label:'Font',value:local?'l:'+local.sha256:'b:'+(clip.font||'Geist'),onChange:e=>c.txPickFont(e.target.value),options:[...BUNDLED.map(([v,l])=>({v:'b:'+v,label:l})),
    ...(local&&!known?[{v:'l:'+local.sha256,label:name(local)}]:[]),...added.map(f=>({v:'l:'+f.sha256,label:name(f)})),...(s.txInstalled||[]).filter(f=>!have.has(name(f))).map(f=>({v:'p:'+f.path,label:name(f)+' · on this PC'}))]}));
  out.push(Bk('txFile',{text:s.txBusy?'Adding…':'Add a font file',onFile:e=>{const f=e.target.files[0];e.target.value='';c.txAddFile(f)}}));
  if(lost)out.push(Bk('note',{text:'"'+local.name+'" is not on this PC, so the title shows in Geist and can\'t be exported. Add the font file or pick another font.'}));
  else if(local)out.push(Bk('note',{text:(s.txNote||(known?.restricted?'This font says it may not be embedded. Check its licence before you publish the video.':'Check that the licence of this font allows videos.'))+(known?.licence?' It says: '+known.licence.slice(0,160):'')}));
  const weights=local?known&&!known.variable?[]:WEIGHTS.Geist:WEIGHTS[clip.font||'Geist']||[];if(weights.length>1)out.push(SG('Weight',weights.map(w=>[w,String(w)]),of('weight',800),w=>set({weight:w})));
  out.push(S('Size','size',16,220,1,1,'px',56),S('Letter spacing','tracking',-10,60,1,100,'%',0,null,{limits:[-.5,5]}),S('Line height','leading',70,220,1,100,'%',LEADING,null,{limits:[.3,5]}),
    SG('Align',[['left','Left'],['center','Center'],['right','Right']],of('align','center'),v=>set({align:v})),S('Vertical position','ty',5,95,1,100,'%',.5));
  out.push(row('Color','color'));
  const g=clip.gradient,grad=v=>set({gradient:v||undefined});
  out.push(SG('Gradient',[[false,'Off'],[true,'On']],!!g,on=>grad(on?{stops:[[0,write(read(clip.color).hex,1)],[1,write(read('var(--amber)').hex,1)]],angle:90}:null)));
  if(g){g.stops.forEach((q,i)=>out.push(colorRow(c,s,k,'Gradient color '+(i+1),'g'+i,q[1],v=>grad({...g,stops:g.stops.map((o,j)=>j===i?[o[0],v]:o)}))));
    out.push(part(c,k,'Direction',g.angle,0,360,5,'°',v=>grad({...g,angle:v}),90),SG('Gradient colors',[[2,'2'],[3,'3'],[4,'4']],g.stops.length,n=>grad({...g,stops:Array.from({length:n},(_,i)=>[i/(n-1),(g.stops[i]||g.stops[g.stops.length-1])[1]])})))}
  out.push(S('Outline','outline',0,16,1,1,'px',0));if(clip.outline)out.push(row('Outline color','outlineColor'),SG('Outline corners',[['round','Round'],['miter','Sharp'],['bevel','Cut']],of('outlineJoin','round'),v=>set({outlineJoin:v==='round'?undefined:v})));
  const sh=clip.shadows||[],mode=!sh.length?clip.glow?'glow':'soft':same(sh,NO_SHADOW)?'none':'own',shade=v=>set({shadows:v});
  out.push(SG('Shadow',[['none','None'],['soft','Soft'],['glow','Glow'],['own','Own']],mode,v=>set(v==='own'?{glow:false,shadows:[{x:0,y:6,blur:0,color:'#000000'}]}:{glow:v==='glow',shadows:v==='none'?NO_SHADOW:undefined})));
  if(mode==='own'){sh.forEach((q,i)=>{const put=patch=>shade(sh.map((o,j)=>j===i?{...o,...patch}:o)),n=sh.length>1?' '+(i+1):'';
      out.push(colorRow(c,s,k,'Shadow color'+n,'s'+i,q.color,v=>put({color:v})),part(c,k,'Right'+n,q.x,-60,60,1,'px',v=>put({x:v}),0),part(c,k,'Down'+n,q.y,-60,60,1,'px',v=>put({y:v}),6),part(c,k,'Blur'+n,q.blur,0,80,1,'px',v=>put({blur:v}),0));
      if(sh.length>1)out.push(Bk('button',{text:'Remove shadow'+n,onClick:()=>shade(sh.filter((_,j)=>j!==i))}))});
    if(sh.length<6)out.push(Bk('button',{text:'Add a shadow',onClick:()=>shade([...sh,{x:0,y:0,blur:24,color:write(read(clip.color).hex,.6)}])}))}
  out.push(row('Background','bg',{none:true,list:['color-mix(in srgb, var(--bg) 75%, transparent)',...BASIC]}));
  if(clip.bg){const b=read(clip.bg);out.push(part(c,k,'Background strength',Math.round(b.alpha*100),0,100,1,'%',v=>set({bg:write(b.hex,Math.max(.01,v/100))}),100),S('Background space','bgPad',0,150,1,100,'%',PAD,null,{limits:[0,5]}),S('Background corners','bgRadius',0,120,1,100,'%',RADIUS,null,{limits:[0,5]}))}
  const a=clip.tanim,move=patch=>set({tanim:{...a,...patch}});
  out.push(Bk('select',{label:'Word animation',value:a?a.kind:'none',onChange:e=>{const v=e.target.value;set({tanim:v==='none'?undefined:{by:v==='typewriter'?'letter':'word',dur:1,...a,kind:v}})},options:MOVES.map(([v,label])=>({v,label}))}));
  if(a&&a.kind==='highlight')out.push(colorRow(c,s,k,'Highlight color','hl',a.color||'var(--amber)',v=>move({color:v})));
  else if(a){if(!['counter','tracking'].includes(a.kind))out.push(SG('One after another',[['letter','Letters'],['word','Words'],['line','Lines']],a.by||'word',v=>move({by:v})));
    out.push(part(c,k,'Animation length',a.dur||1,.1,Math.max(.2,Math.round(EXT.length(clip)*10)/10),.1,'s',v=>move({dur:v}),1),SG('At the end',[[false,'Stay'],[true,'Leave the same way']],!!a.out,v=>set({tanim:{...a,out:v||undefined}})))}
  const used=[...new Set([clip.color,clip.outline?clip.outlineColor:null,clip.bg,...(g?g.stops.map(q=>q[1]):[])].filter(Boolean))].map(v=>{const q=read(v);return write(q.hex,q.alpha)}),keep=async body=>{try{const r=await IMK.rpc('imk_text_palettes',body);c.setState({txPalettes:r.palettes||[],txPalette:''})}catch(e){c.toast(e.message)}},save=()=>{const n=(c.state.txPalette||'').trim();if(n)keep({name:n,colors:[...new Set(used)]});else c.toast('Name the palette first')};
  out.push(Bk('txLine',{label:'Save these colors',value:s.txPalette||'',hint:'Palette name',button:'Save',onChange:e=>c.setState({txPalette:e.target.value}),onClick:save,onKey:e=>{if(e.key==='Enter')save()}}));
  for(const p of s.txPalettes||[])out.push(Bk('button',{text:'Remove palette '+p.name,onClick:()=>keep({name:p.name,remove:true})}));
  return out}});
})();
