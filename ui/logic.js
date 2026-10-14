
const clamp=(v,a,b)=>Math.max(a,Math.min(b,v));
const mk=(w,h)=>{const c=document.createElement('canvas');c.width=Math.max(1,Math.round(w));c.height=Math.max(1,Math.round(h));return c};
const fmtT=t=>{t=Math.max(0,t||0);const m=Math.floor(t/60),s=t-m*60;return m+':'+(s<10?'0':'')+s.toFixed(1)};
const fmtS=t=>{t=Math.max(0,t||0);const m=Math.floor(t/60),s=Math.floor(t%60);return m+':'+String(s).padStart(2,'0')};
const tc=t=>{t=Math.max(0,t||0);const m=Math.floor(t/60),s=Math.floor(t%60),f=Math.min(29,Math.floor((t%1)*30+1e-6));return String(m).padStart(2,'0')+':'+String(s).padStart(2,'0')+':'+String(f).padStart(2,'0')};
const lum=(r,g,b)=>{const f=v=>{v/=255;return v<=.03928?v/12.92:Math.pow((v+.055)/1.055,2.4)};return .2126*f(r)+.7152*f(g)+.0722*f(b)};
const ACC='var(--accent)',INK='var(--fg-inverse)',MUTED='var(--muted)',OK='var(--green)',BAD='var(--red)';
const TAGS=[['Hero moment',.95],['Combat',.9,'GA risk: visible hits'],['Build fight',.82],['Flythrough',.78],['Objective',.7],['Traversal',.6],['Low light',.35,'Too dark'],['Idle / menus',.12]];
const GA=['No sexualized depictions of characters','No jump scares, dread or grotesque creatures','No realistic pain reactions (crying out, collapsing)','No characters visibly hit or killed by gunfire/explosions','No blood of any kind'];
const GP=['No text overlays, title or end slates','Music only from Licensed Music Box; no outside SFX or voice','No exploits or unofficial content','Shows real gameplay incl. in-game UI'];
const DB={all:()=>IMK.projects.all(),put:p=>IMK.projects.put(p),del:id=>IMK.projects.del(id)};
// A content signature: equal content gives an equal signature whatever objects hold it, so a re-render,
// a refresh, a theme push or a tab change never looks like an edit. Long strings (pictures as data
// URLs) are sampled; two different pictures differ in the sample.
const SIG=v=>{let a=2166136261>>>0,b=5381>>>0;const mix=x=>{a=Math.imul(a^x,16777619)>>>0;b=(Math.imul(b,33)+x)>>>0};
  const str=t=>{const n=t.length;mix(n&65535);mix(n>>>16);if(n<=4096){for(let i=0;i<n;i++)mix(t.charCodeAt(i))}else{const step=Math.floor(n/2048);for(let i=0;i<n;i+=step)mix(t.charCodeAt(i));for(let i=n-512;i<n;i++)mix(t.charCodeAt(i))}};
  const walk=x=>{if(x===null||x===undefined){mix(1);return}const t=typeof x;if(t==='string'){mix(2);str(x)}else if(t==='number'){mix(3);str(String(x))}else if(t==='boolean')mix(x?4:5);else if(Array.isArray(x)){mix(6);mix(x.length);for(const y of x)walk(y)}else if(t==='object'){if(typeof Blob!=='undefined'&&x instanceof Blob){mix(7);mix(x.size);return}mix(8);for(const k of Object.keys(x).sort()){if(x[k]===undefined)continue;str(k);walk(x[k])}}else mix(9)};
  walk(v);return a.toString(36)+'.'+b.toString(36)};
const MEDIA_KEY=m=>m.source_kind==='linked'?{id:m.id,name:m.name,asset_ref:m.asset_ref,hue:m.hue,scenes:m.scenes??null}:{...m,url:undefined,blob:undefined,frames:undefined,wave:undefined,ingest_stage:undefined,ingest_progress:undefined,ingest_error:undefined};
// History labels: what changed, in words.
const HQ=v=>'“'+String(v||'').slice(0,36)+'”';
const ADJN={exp:'exposure',con:'contrast',sat:'saturation',warm:'warmth',vig:'vignette',zoomL:'landscape zoom',zoomP:'portrait zoom',shadow:'logo shadow',outline:'logo outline',lx:'logo position',ly:'logo position'};
const HSWAP=(a,b,what)=>!a&&b?'Added '+what:a&&!b?'Removed '+what:'Replaced '+what;
function thumbsLabel(a,b){const L=[],ch=k=>a[k]!==b[k]&&SIG(a[k])!==SIG(b[k]);
  if(ch('src'))L.push(HSWAP(a.src,b.src,'picture'));if(ch('ownLogo'))L.push(HSWAP(a.ownLogo,b.ownLogo,'logo'));if(ch('ownArt'))L.push(HSWAP(a.ownArt,b.ownArt,'own artwork'));
  if(ch('box'))L.push('Moved logo selection');if(ch('keyBg'))L.push(b.keyBg?'Background removal on':'Background removal off');if(ch('threshold'))L.push('Background threshold '+b.threshold);
  if(ch('logoPos'))L.push('Logo on '+b.logoPos);if(ch('logoScaleL')||ch('logoScaleP'))L.push('Resized logo');if(ch('focalL')||ch('focalP')||ch('focalLB'))L.push('Moved focus point');
  if(ch('lobbyLogo'))L.push(b.lobbyLogo?'Logo on lobby background':'No logo on lobby background');
  if(ch('adj')){const A=a.adj||{},B=b.adj||{},n=[...new Set(Object.keys({...ADJ0,...A,...B}).filter(k=>A[k]!==B[k]).map(k=>ADJN[k]||k))];L.push(n.length?'Adjusted '+n.slice(0,2).join(' and '):'Adjusted artwork')}
  if(ch('policy'))L.push('Updated the artwork checklist');
  return L.length?L:['Edited artwork']}
const CLIPF=[[['text','font','weight','size','color','outline','outlineColor','bg','align'],'Edited'],[['start','track'],'Moved'],[['in','out'],'Trimmed'],[['trans','transDur','transOut','transOutDur'],'Changed transition of'],[['exp','con','sat','temp','filter'],'Changed look of'],[['effect'],'Changed effect of'],[['volume','muted','fadeIn','fadeOut'],'Changed audio of'],[['speed'],'Changed speed of'],[['scale','x','y','rot','flip','fit','opacity','blend','tx','ty'],'Changed framing of']];
function seqLabel(a,b,mediaName){const nm=q=>HQ(q&&q.name);
  if(!a)return['Added video '+nm(b)];if(!b)return['Deleted video '+nm(a)];
  const L=[];if(a.name!==b.name)L.push('Renamed '+nm(a)+' to '+nm(b));if(a.vMode!==b.vMode)L.push(nm(b)+' is now a '+(b.vMode==='gameplay'?'gameplay video':'trailer'));
  const ca=a.clips||[],cb=b.clips||[],ia=new Map(ca.map(c=>[c.id,c])),ib=new Map(cb.map(c=>[c.id,c]));
  const added=cb.filter(c=>!ia.has(c.id)),gone=ca.filter(c=>!ib.has(c.id)),what=c=>c.kind==='text'?'title '+HQ(c.text):'clip '+HQ(mediaName(c.mediaId)||'clip');
  const split=added.length===1&&!gone.length&&ca.some(c=>{const n=ib.get(c.id);return n&&n.mediaId===added[0].mediaId&&n.out!==c.out});
  if(split)L.push('Split '+what(added[0]));
  else{if(added.length)L.push(added.length===1?'Added '+what(added[0]):'Added '+added.length+' clips');if(gone.length)L.push(gone.length===1?'Deleted '+what(gone[0]):'Deleted '+gone.length+' clips')}
  if(!split){const kinds=new Map();for(const c of cb){const o=ia.get(c.id);if(!o||SIG(o)===SIG(c))continue;const k=(CLIPF.find(([f])=>f.some(x=>SIG(o[x])!==SIG(c[x])))||[null,'Edited'])[1];kinds.set(k,(kinds.get(k)||[]).concat([c]))}
    for(const[k,list]of kinds)L.push(list.length===1?k+' '+what(list[0]):k+' '+list.length+' clips')}
  const ma=a.markers||[],mb=b.markers||[];if(SIG(ma)!==SIG(mb))L.push(mb.length>ma.length?'Added marker':mb.length<ma.length?'Removed marker':'Moved marker');
  if(a.inPt!==b.inPt)L.push(b.inPt==null?'Cleared in point':'Set in point');if(a.outPt!==b.outPt)L.push(b.outPt==null?'Cleared out point':'Set out point');
  if(a.target!==b.target)L.push('Target length '+b.target+' s');if(a.aspect!==b.aspect)L.push('Aspect '+b.aspect);
  const la=a.lanes||[],lb=b.lanes||[];if(SIG(la)!==SIG(lb))L.push(lb.length>la.length?'Added track':lb.length<la.length?'Removed track':'Changed track settings');
  if(SIG(a.ga)!==SIG(b.ga))L.push('Updated the gameplay checklist');
  return L.length?L:['Edited '+nm(b)]}
function mediaLabel(a,b){const ia=new Map(a.map(m=>[m.id,m])),ib=new Map(b.map(m=>[m.id,m])),add=b.filter(m=>!ia.has(m.id)),rem=a.filter(m=>!ib.has(m.id)),ren=b.filter(m=>ia.has(m.id)&&ia.get(m.id).name!==m.name),L=[];
  if(add.length)L.push(add.length===1?'Imported '+HQ(add[0].name):'Imported '+add.length+' files');if(rem.length)L.push(rem.length===1?'Removed '+HQ(rem[0].name):'Removed '+rem.length+' files');
  if(ren.length)L.push('Renamed '+HQ(ia.get(ren[0].id).name)+' to '+HQ(ren[0].name));return L.length?L:['Changed media']}
const HKEY=p=>p.kind==='thumbs'?'thumbs:'+p.variant:p.kind==='seq'?'seq:'+p.id:'media';
const ago=t=>{const s=(Date.now()-t)/1000;if(s<60)return'just now';if(s<3600)return Math.floor(s/60)+'m ago';if(s<86400)return Math.floor(s/3600)+'h ago';return Math.floor(s/86400)+'d ago'};
const uid=()=>Math.random().toString(36).slice(2,9);
const ADJ0={exp:100,con:100,sat:100,warm:0,vig:0,zoomL:100,zoomP:100,shadow:0,outline:0,lx:0,ly:0};
const TK=['src','srcName','srcW','srcH','box','keyBg','threshold','ownLogo','ownArt','logoPos','logoScaleL','logoScaleP','focalL','focalP','focalLB','lobbyLogo','adj'];
const POLICY=['Suitable for a general audience','No outside IP: third-party logos, brands or trademarks','No photos of real people or identifiable personal info','Accurately represents the actual island experience','No weapon crosshairs over a character’s face or head'];
const fmtB=b=>!b?'':b>=1048576?(b/1048576).toFixed(2)+' MB':Math.max(1,Math.round(b/1024))+' KB';
const b64=u=>Math.round((u.length-u.indexOf(',')-1)*.75);
const VK=['media','clips','markers','inPt','outPt','vMode','target','ga','exports','lanes','aspect','seqs','seqCur'];
const SK=['clips','markers','inPt','outPt','vMode','target','ga','lanes','aspect'];
const SEQ0=(mode,n)=>({id:Math.random().toString(36).slice(2,9),name:(mode==='gameplay'?'Gameplay ':'Trailer ')+n,clips:[],markers:[],inPt:null,outPt:null,vMode:mode,target:mode==='gameplay'?30:24,ga:{},lanes:[{id:'V1',main:true,hide:false,mute:false,lock:false}],aspect:'16:9'});
const DEF_T=()=>({src:null,srcName:'',srcW:0,srcH:0,box:{x:.2,y:.62,w:.6,h:.26},keyBg:true,threshold:60,ownLogo:null,ownArt:null,logoPos:'bottom',logoScaleL:50,logoScaleP:80,focalL:{x:.5,y:.5},focalP:{x:.5,y:.5},focalLB:{x:.62,y:.5},lobbyLogo:false,adj:{...ADJ0},out:{},crops:{},contrast:{}});
const LANES0=()=>[{id:'V1',main:true,hide:false,mute:false,lock:false}];
const DEF_V=()=>({seqs:[],seqCur:null,media:[],clips:[],markers:[],inPt:null,outPt:null,vMode:'trailer',target:24,ga:{},exports:{},lanes:LANES0(),aspect:'16:9',sel:[],t:0,playing:false,rendering:false,rProg:0,recording:false,recProg:0});
const CLIP0={speed:1,volume:1,muted:false,fadeIn:0,fadeOut:0,opacity:1,scale:1,x:0,y:0,rot:0,flip:false,fit:'contain',exp:1,con:1,sat:1,temp:0,blend:'source-over',effect:'none',trans:'none',transDur:.5,transOut:'none',transOutDur:.5};
const HUES=[48,200,330,140,20,270];
const clen=c=>(c.out-c.in)/c.speed,cend=c=>c.start+clen(c);
const ASPECTS={'16:9':[1280,720],'9:16':[720,1280],'1:1':[960,960],'4:5':[864,1080]};
const EFFECTS=[['none','None',''],['flash','Flash','brightness(1.6)'],['pulse','Pulse','brightness(1.25)'],['vhs','VHS','contrast(1.2) saturate(1.4)'],['vapor','Vaporwave','hue-rotate(280deg) saturate(1.6)'],['chroma','Chromatic','saturate(2) contrast(1.1)'],['crash','Crash zoom','',1.3],['slow','Slow zoom','',1.12],['bw','Black & white','grayscale(1)'],['blur','Blur','blur(2px)'],['filmic','Filmic','sepia(.3) contrast(1.15)'],['glitch','Glitch','hue-rotate(-30deg) contrast(1.4)'],['shift','Color shift','hue-rotate(120deg)'],['comic','Comic','contrast(1.8) saturate(1.8)'],['vignette','Vignette','brightness(.8)'],['panLeft','Pan left','',1.1],['panRight','Pan right','',1.1],['panUp','Pan up','',1.1],['panDown','Pan down','',1.1],['shake','Camera shake',''],['strobe','Strobe','brightness(1.5)'],['letterbox','Letterbox',''],['mirror','Mirror',''],['pixelate','Pixelate',''],['glow','Glow','brightness(1.15)']];
const PANS={panLeft:[-1,0],panRight:[1,0],panUp:[0,-1],panDown:[0,1]};
const TRANS=[['none','None','⌀'],['cross','Crossfade','⇄'],['dipBlack','Dip to black','◐'],['dipWhite','Dip to white','◑'],['wipe','Wipe','▤'],['wipeDown','Wipe down','▥'],['iris','Iris','◯'],['slide','Slide','⇥'],['push','Push','⇉'],['zoom','Zoom in','⤢'],['pixelate','Pixelate','▦']];
const OUTROS=[['none','None','⌀'],['cross','Fade out','⇄'],['dipBlack','Fade to black','◐'],['dipWhite','Fade to white','◑'],['pixelate','Pixelate out','▦']];
const PIXEL_BLOCK=(W,H)=>Math.max(4,Math.round(Math.min(W,H)/24));
const RESOLUTIONS=[[480,'480p'],[720,'720p'],[1080,'1080p'],[1440,'1440p · 2K'],[2160,'2160p · 4K']];
const FILTERS=[['orig','Original',{exp:1,con:1,sat:1,temp:0}],['vivid','Vivid',{exp:1.05,con:1.15,sat:1.45,temp:0}],['warm','Golden hour',{exp:1.05,con:1.05,sat:1.15,temp:45}],['cool','Night ops',{exp:.9,con:1.15,sat:.9,temp:-45}],['punch','Punchy',{exp:1,con:1.35,sat:1.25,temp:5}],['fade','Faded',{exp:1.1,con:.8,sat:.75,temp:10}],['mono','Mono',{exp:1,con:1.2,sat:0,temp:0}],['bright','Bright day',{exp:1.2,con:1,sat:1.1,temp:10}],['cinema','Cinematic',{exp:.98,con:1.25,sat:.85,temp:-12}],['bleach','Bleach bypass',{exp:1.05,con:1.35,sat:.45,temp:0}],['noir','Noir',{exp:.95,con:1.45,sat:0,temp:0}],['dream','Dream',{exp:1.12,con:.8,sat:1.25,temp:18}]];
const TEXTP=[{id:'title',name:'Title',text:'YOUR ISLAND',font:'Geist',weight:900,size:96,color:'var(--fg-inverse)',ty:.5},{id:'bold',name:'Bold outline',text:'SKY RUSH',font:'Bungee',weight:400,size:104,color:'var(--amber)',outline:7,outlineColor:'var(--blue)',ty:.5},{id:'poster',name:'Poster',text:'DROP IN',font:'Anton',weight:400,size:130,color:'var(--fg-inverse)',ty:.45},{id:'sub',name:'Subtitle',text:'Season 2 is live',font:'Geist',weight:600,size:44,color:'var(--fg-inverse)',ty:.82},{id:'lower',name:'Lower third',text:'Speedrun route',font:'Geist',weight:700,size:38,color:'var(--fg-inverse)',bg:'color-mix(in srgb, var(--bg) 75%, transparent)',align:'left',ty:.8},{id:'created',name:'Created by',text:'Created by You',font:'Geist',weight:700,size:48,color:'var(--fg-inverse)',ty:.85},{id:'code',name:'Island code',text:'1234-5678-9012',font:'Geist Mono',weight:500,size:52,color:'var(--bg)',bg:'var(--amber)',ty:.82},{id:'neon',name:'Neon',text:'GAME ON',font:'Bungee',weight:400,size:84,color:'var(--green)',glow:true,ty:.5}];
const FONTS=[['Geist','Geist'],['Bungee','Bungee'],['Anton','Anton'],['Geist Mono','Mono']];
const fontCss=f=>f==='Geist Mono'?"'Geist Mono', monospace":"'"+(f||'Geist')+"', sans-serif";
const BLENDS=[['source-over','Normal'],['multiply','Multiply'],['screen','Screen'],['overlay','Overlay'],['lighten','Lighten'],['darken','Darken'],['difference','Difference'],['color-dodge','Color dodge']];
const COLORS=['var(--fg-inverse)','var(--bg)','var(--amber)','var(--red)','var(--green)','var(--amber)','var(--amber)'];
const RING='0 0 0 2px var(--accent)';
const RT={adjust:['◑','Adjust'],effects:['✦','Effects'],fade:['◢','Fade'],transition:['⇄','Transition'],speed:['»','Speed'],audio:['♪','Audio'],transform:['⤢','Transform'],text:['T','Text']};
const LT=[['media','▦','Media'],['text','T','Text'],['effects','✦','Effects'],['transitions','⇄','Transitions'],['filters','◐','Filters']];
const fcss=v=>'brightness('+v.exp+') contrast('+v.con+') saturate('+v.sat+')'+(v.temp>0?' sepia('+(v.temp/150)+')':v.temp<0?' hue-rotate('+(v.temp*.5)+'deg)':'');
const HW=20;

class Component extends React.Component {
  render(){return IMKTemplate.render(this.renderVals(),this)}
  state={tab:'thumbs',...DEF_T(),busy:false,safe:false,projects:[],pid:null,projName:'',menuOpen:false,saveState:'',...DEF_V(),pps:40,snap:true,ripple:false,tool:'select',rightTab:'inspect',analyzing:false,aProg:0,aStage:'',importing:0,copied:false,snapX:null,recUrl:null,lOpen:true,lTab:'media',rOpen:true,rTab:'adjust',exportOpen:false,exportKind:'prores',toast:null,hoverT:null,tlH:null,float:false,fw:null,histOpen:false,histFilter:'all',seqMenu:false};
  boxWrap=React.createRef();canvasRef=React.createRef();viewerRef=React.createRef();mainRef=React.createRef();tlRef=React.createRef();cache={};pool={};imgs={};tNow=0;histories=new Map();
  async componentDidMount(){window.addEventListener('keydown',this.onKey);window.addEventListener('pointerdown',this.onPtrDown,true);window.addEventListener('pointerup',this.onPtrUp,true);window.addEventListener('pointermove',this.onPtrMove,true);window.addEventListener('blur',this.onPtrUp);window.addEventListener('wheel',this.onWheel,{passive:false});this.last=performance.now();this.loop();IMK.attach(this);
    try{const all=(await DB.all()).sort((a,b)=>b.updated-a.updated);this.setState({projects:all});if(all[0])this.openProject(all[0])}catch(e){this.setState({panelError:e.message});this.toast(e.message)}}
  componentWillUnmount(){this.answerConfirmation(false);IMK.detach(this);window.removeEventListener('keydown',this.onKey);window.removeEventListener('pointerdown',this.onPtrDown,true);window.removeEventListener('pointerup',this.onPtrUp,true);window.removeEventListener('pointermove',this.onPtrMove,true);window.removeEventListener('blur',this.onPtrUp);window.removeEventListener('wheel',this.onWheel);cancelAnimationFrame(this.raf);clearInterval(this.ai);clearInterval(this.ri);clearTimeout(this.st);clearTimeout(this.qt);clearTimeout(this.tt);Object.values(this.pool).forEach(e=>e.pause())}
  mediaEdited(a,b){if(a===b)return false;if(!Array.isArray(a)||!Array.isArray(b)||a.length!==b.length)return true;const key=m=>JSON.stringify(m.source_kind==='linked'?{id:m.id,name:m.name,asset_ref:m.asset_ref,hue:m.hue,scenes:m.scenes??null}:{...m,url:undefined,blob:undefined,frames:undefined,wave:undefined,ingest_stage:undefined,ingest_progress:undefined,ingest_error:undefined});return a.some((m,i)=>key(m)!==key(b[i]))}
  componentDidUpdate(pp,ps){if(ps.clips!==this.state.clips||ps.lanes!==this.state.lanes||ps.media!==this.state.media||ps.aspect!==this.state.aspect||ps.sel!==this.state.sel||ps.t!==this.state.t)this.dirty=true;if(!this.state.pid||this.loading||this.referenceCapture)return;
    // Only what the project stores is watched, and settle() compares content: re-rendered previews,
    // refreshes, theme pushes, tab changes and variant switches never start a save.
    const ks=[...TK,...VK,'projName','policy'];if(ks.some(k=>k==='media'?this.mediaEdited(ps.media,this.state.media):ps[k]!==this.state[k])){if(this.state.submission)this.setState({submission:null});this.scheduleSettle()}}
  onPtrDown=()=>{this.ptrDown=performance.now()};onPtrUp=()=>{this.ptrDown=0};onPtrMove=e=>{if(this.ptrDown&&!e.buttons)this.ptrDown=0};
  dragging(){return !!this.ptrDown&&performance.now()-this.ptrDown<20000}
  scheduleSettle(ms=700){clearTimeout(this.st);this.st=setTimeout(this.settle,ms)}
  // An edit is saved once it settles (no change for a moment, mouse released), and only when the
  // stored content really differs from what the server has.
  settle=()=>{if(!this.state.pid)return;if(this.loading||this.dragging()||this.referenceCapture){this.scheduleSettle(400);return}this.commitHistory();if(this.persistSig()===this.savedSig){if(this.state.saveState==='Unsaved')this.setState({saveState:'Saved'});return}this.save()};
  persistSlice(s=this.state){const t={};TK.forEach(k=>t[k]=s[k]);const cur={};SK.forEach(k=>cur[k]=s[k]);
    return{name:s.projName||'',t,policy:s.policy||{},seqs:(s.seqs||[]).map(q=>q.id===s.seqCur?{...q,...cur}:q),media:(s.media||[]).map(MEDIA_KEY),exports:s.exports||{}}}
  persistSig(s=this.state){return SIG(this.persistSlice(s))}
  artSig(s=this.state){const o={};TK.forEach(k=>o[k]=s[k]);return SIG(o)}
  // The state on screen now equals the server's (opened, merged, variant switched by the server).
  serverSynced(){this.savedSig=this.persistSig();this.sigEpoch=(this.sigEpoch|0)+1;this.savedArt=this.artSig();this.histBase=this.histSnap()}
  save(force){const s=this.state;this.lastSaveError=null;if(!s.pid)return Promise.resolve(false);
    const sig=this.persistSig(s);
    if(!force&&sig===this.savedSig&&!this.inflight){if(s.saveState!=='Saved')this.setState({saveState:'Saved',saveError:null});return Promise.resolve(true)}
    if(!force&&this.inflight&&sig===this.inflightSig)return this.inflight;
    const cur=(s.projects||[]).find(p=>p.id===s.pid)||{};
    const thumbs={};TK.forEach(k=>thumbs[k]=s[k]);thumbs.out=s.out;thumbs.crops=s.crops;thumbs.contrast=s.contrast;thumbs.policy=s.policy||{};thumbs.vCur=s.vCur||'A';thumbs.variants=s.variants||{};const video={};VK.forEach(k=>video[k]=s[k]);video.seqs=this.seqList();video.media=(s.media||[]).map(m=>({...m,url:null}));
    const rec={id:s.pid,name:s.projName||'Untitled island',created:cur.created||Date.now(),updated:Date.now(),preview:(s.out&&s.out.preview)||(s.src?cur.preview:null)||null,thumbs,video};
    const pid=s.pid,epoch=this.sigEpoch|0,seq=this.saveSeq=(this.saveSeq|0)+1,art=this.artSig(s);
    // "Saving…" only shows when a save takes long enough to notice.
    clearTimeout(this.savingTimer);this.savingTimer=setTimeout(()=>{if(this.inflight&&this.state.pid===pid&&this.state.saveState!=='Saving…')this.setState({saveState:'Saving…'})},350);
    const task=DB.put(rec).then(()=>{if(this.state.pid!==pid)return true;const latest=seq===this.saveSeq;if(latest&&(this.sigEpoch|0)===epoch)this.savedSig=sig;
        const clean=this.persistSig()===this.savedSig,row={id:rec.id,name:rec.name,created:rec.created,updated:rec.updated,preview:rec.preview,_summary:true,summary:{art:!!(s.src||s.ownArt),previews:Object.entries(s.out||{}).filter(([k,v])=>k!=='sizes'&&k!=='preview'&&v).length,media:(s.media||[]).length,videos:(rec.video.seqs||[]).length}};
        this.setState(st=>({saveState:latest?(clean?'Saved':'Unsaved'):st.saveState,saveError:null,projects:[row,...(st.projects||[]).filter(p=>p.id!==rec.id)]}));
        if(latest&&!clean)this.scheduleSettle();
        // Artwork edits render the six export images once, in the background, after they settle.
        if(art!==this.savedArt){this.savedArt=art;IMK.artwork.ensureSoon?.(this)}
        return true},
      e=>{const saveError=IMK.errorSummary(e);if(this.state.pid===pid){this.lastSaveError=saveError;this.setState({saveState:'Save failed',saveError,panelError:saveError.operation+': '+saveError.message});this.toast(saveError.message)}else this.toast('Could not save '+rec.name+': '+saveError.message);return false});
    const tracked=task.finally(()=>{clearTimeout(this.savingTimer);if(this.inflight===tracked){this.inflight=null;this.inflightSig=null}});
    this.inflight=tracked;this.inflightSig=sig;return tracked}
  // ---------- history: every change to thumbnails and videos, undoable (Ctrl+Z / Ctrl+Y) ----------
  newHist(){return{list:[],redo:[],n:0}}
  hist(){if(!this.H)this.H=this.newHist();return this.H}
  histSnap(s=this.state){const t={};TK.forEach(k=>t[k]=s[k]);t.policy=s.policy||{};const seqs={},order=[],cur={};SK.forEach(k=>cur[k]=s[k]);
    (s.seqs||[]).forEach(q=>{seqs[q.id]=q.id===s.seqCur?{...q,...cur}:q;order.push(q.id)});
    const media=s.media||[];if(!this.mediaSeen)this.mediaSeen=new Map();for(const m of media)this.mediaSeen.set(m.id,m);
    return{t,variant:s.vCur||'A',seqs,order,media,sigT:SIG(t),sigS:Object.fromEntries(order.map(id=>[id,SIG(seqs[id])])),sigM:SIG(media.map(m=>[m.id,m.name]))}}
  commitHistory(source='you'){const base=this.histBase;if(!base||!this.state.pid)return null;const now=this.histSnap(),parts=[],labels=[];
    const mediaName=id=>{const m=now.media.find(x=>x.id===id)||base.media.find(x=>x.id===id);return m&&m.name};
    if(now.sigT!==base.sigT&&now.variant===base.variant){parts.push({kind:'thumbs',variant:now.variant,before:base.t,after:now.t});labels.push(...thumbsLabel(base.t,now.t))}
    for(const id of new Set([...base.order,...now.order])){const a=base.seqs[id]||null,b=now.seqs[id]||null;if(a&&b&&base.sigS[id]===now.sigS[id])continue;
      parts.push({kind:'seq',id,name:(b||a).name,before:a,after:b,beforeIndex:base.order.indexOf(id),afterIndex:now.order.indexOf(id)});labels.push(...seqLabel(a,b,mediaName))}
    if(now.sigM!==base.sigM){parts.push({kind:'media',before:base.media,after:now.media});labels.push(...mediaLabel(base.media,now.media))}
    this.histBase=now;if(!parts.length)return null;
    const H=this.hist(),keys=new Set(parts.map(HKEY));
    // A new change replaces the redo steps that touched the same thing.
    H.list=H.list.filter(x=>!(x.undone&&x.parts.some(p=>keys.has(HKEY(p)))));H.redo=H.redo.filter(x=>H.list.includes(x));
    const uniq=[...new Set(labels)],e={id:++H.n,time:Date.now(),source,label:(source==='ai'?'AI: ':'')+uniq.slice(0,2).join(' · ')+(uniq.length>2?' +'+(uniq.length-2)+' more':''),parts,undone:false};
    H.list.push(e);if(H.list.length>400)H.list.splice(0,H.list.length-400);this.setState(st=>({histTick:(st.histTick|0)+1}));return e}
  histWork(){const s=this.state,t={};TK.forEach(k=>t[k]=s[k]);t.policy=s.policy||{};return{t,tChanged:false,seqs:this.seqList(),seqCur:s.seqCur,media:s.media||[]}}
  histApply(w,e,side){for(const p of e.parts){const v=p[side];
      if(p.kind==='thumbs'){w.t={...w.t,...v};w.tChanged=true}
      else if(p.kind==='seq'){const i=w.seqs.findIndex(q=>q.id===p.id);if(v==null){if(i>=0&&w.seqs.length>1)w.seqs=w.seqs.filter(q=>q.id!==p.id)}else if(i>=0)w.seqs=w.seqs.map(q=>q.id===p.id?v:q);else{const at=Math.max(0,Math.min(w.seqs.length,side==='before'?p.beforeIndex:p.afterIndex));w.seqs=[...w.seqs.slice(0,at),v,...w.seqs.slice(at)]}}
      else if(p.kind==='media'){const live=new Map(w.media.map(m=>[m.id,m]));w.media=v.map(m=>live.get(m.id)||this.mediaSeen?.get(m.id)||m)}}
    return w}
  histCommitWork(w){const seqCur=w.seqs.some(q=>q.id===w.seqCur)?w.seqCur:w.seqs[0].id,q=w.seqs.find(x=>x.id===seqCur),V={};SK.forEach(k=>{if(q[k]!==undefined)V[k]=q[k]});if(!Array.isArray(V.lanes)||!V.lanes.length)V.lanes=LANES0();if(!Array.isArray(V.clips))V.clips=[];
    if(seqCur!==this.state.seqCur&&this.state.playing)this.pause();
    this.loading=true;this.setState(st=>({...(w.tChanged?w.t:{}),seqs:w.seqs,seqCur,...V,media:w.media,sel:[],histTick:(st.histTick|0)+1}),()=>{this.loading=false;this.histBase=this.histSnap();this.scheduleSettle(300);if(w.tChanged)this.queue();this.draw?.(this.tNow||0)})}
  async histVariant(e){const p=e.parts.find(x=>x.kind==='thumbs');if(p&&p.variant!==(this.state.vCur||'A')){await this.switchVariant(p.variant);await new Promise(r=>this.setState({},r))}}
  canUndo(){return this.hist().list.some(e=>!e.undone)}
  canRedo(){const H=this.hist();return H.redo.some(e=>e.undone&&H.list.includes(e))}
  undo=async()=>{if(this.loading||!this.state.pid)return;this.commitHistory();const H=this.hist(),e=[...H.list].reverse().find(x=>!x.undone);if(!e){this.toast('Nothing to undo');return}
    await this.histVariant(e);const w=this.histApply(this.histWork(),e,'before');e.undone=true;H.redo.push(e);this.histCommitWork(w);this.toast('Undone: '+e.label)};
  redo=async()=>{if(this.loading||!this.state.pid)return;this.commitHistory();const H=this.hist();let e;while((e=H.redo.pop())&&!(e.undone&&H.list.includes(e)));if(!e){this.toast('Nothing to redo');return}
    await this.histVariant(e);const w=this.histApply(this.histWork(),e,'after');e.undone=false;this.histCommitWork(w);this.toast('Redone: '+e.label)};
  histMatch(e,f){return !f||f==='all'||(f==='thumbs'?e.parts.some(p=>p.kind==='thumbs'):f==='videos'?e.parts.some(p=>p.kind!=='thumbs'):e.parts.some(p=>p.kind==='seq'&&'seq:'+p.id===f))}
  // A click on a step: everything after it (in the list being looked at) is undone, or undone steps up
  // to it are redone. Steps of other videos or of the thumbnails stay as they are.
  histJump=async(target,filter)=>{if(this.loading||!this.state.pid)return;this.commitHistory();const H=this.hist(),match=e=>this.histMatch(e,filter);let w=null;
    const step=async(e,side)=>{const p=e.parts.find(x=>x.kind==='thumbs');if(p&&p.variant!==(this.state.vCur||'A')){if(w){this.histCommitWork(w);await new Promise(r=>this.setState({},r));w=null}await this.histVariant(e)}if(!w)w=this.histWork();this.histApply(w,e,side)};
    if(!target||!target.undone){for(const e of [...H.list].reverse()){if(e===target)break;if(!e.undone&&match(e)){await step(e,'before');e.undone=true;H.redo.push(e)}}}
    else{for(const e of H.list){if(e.undone&&match(e)){await step(e,'after');e.undone=false;H.redo=H.redo.filter(x=>x!==e)}if(e===target)break}}
    if(w)this.histCommitWork(w);else this.setState(st=>({histTick:(st.histTick|0)+1}))};
  histVals(s){const H=this.hist(),f=s.histFilter||'all',seqL=this.seqList(),seqName=id=>(seqL.find(q=>q.id===id)||{}).name;
    const scope=e=>[...new Set(e.parts.map(p=>p.kind==='thumbs'?'Thumbnails'+(p.variant==='B'?' B':''):p.kind==='seq'?(seqName(p.id)||p.name||'Video'):'Media'))].slice(0,2).join(' · ');
    const dot=e=>e.source==='ai'?'var(--amber)':e.parts.some(p=>p.kind==='thumbs')?'var(--purple)':e.parts.some(p=>p.kind==='media')?'var(--blue)':'var(--accent)';
    const filters=[['all','All'],['thumbs','Thumbnails'],['videos','Videos'],...seqL.map(q=>['seq:'+q.id,q.name])].map(([k,l])=>{const on=k===f;return{label:l,count:String(H.list.filter(e=>this.histMatch(e,k)).length),bg:on?'var(--accent)':'transparent',color:on?'var(--fg-inverse)':'var(--fg-dim)',border:on?'var(--accent)':'var(--border)',onClick:()=>this.setState({histFilter:k})}});
    const list=H.list.filter(e=>this.histMatch(e,f)),last=[...list].reverse().find(e=>!e.undone);
    const rows=[...list].reverse().map(e=>({label:e.label,title:e.label+(e.undone?' (undone: click to redo up to here)':' (click to go back to right after this)'),meta:[scope(e),ago(e.time),e.source==='ai'?'AI agent':'You',e.undone?'undone':''].filter(Boolean).join(' · '),dot:dot(e),bg:e===last?'var(--bg-hover)':'transparent',opacity:e.undone?'.5':'1',strike:e.undone?'line-through':'none',isCurrent:e===last,onClick:()=>this.histJump(e,f)}));
    rows.push({label:'Start',title:'Go back to how this was when you opened the project',meta:f==='all'?'How the project was when you opened it':'How this was when you opened the project',dot:'var(--muted)',bg:!last?'var(--bg-hover)':'transparent',opacity:'1',strike:'none',isCurrent:!last,onClick:()=>this.histJump(null,f)});
    const nextUndo=[...H.list].reverse().find(e=>!e.undone),nextRedo=[...H.redo].reverse().find(e=>e.undone&&H.list.includes(e));
    return{histOpen:!!s.histOpen,toggleHist:()=>{this.commitHistory();this.setState({histOpen:!s.histOpen,menuOpen:false,seqMenu:false})},closeHist:()=>this.setState({histOpen:false}),
      histUndo:()=>this.undo(),histRedo:()=>this.redo(),cantUndo:!nextUndo,cantRedo:!nextRedo,undoColor:nextUndo?'var(--fg)':'var(--muted)',redoColor:nextRedo?'var(--fg)':'var(--muted)',
      undoTitle:nextUndo?'Undo '+nextUndo.label+' (Ctrl+Z)':'Nothing to undo',redoTitle:nextRedo?'Redo '+nextRedo.label+' (Ctrl+Y)':'Nothing to redo',
      histCount:String(H.list.filter(e=>!e.undone).length),histFilters:filters,histRows:rows,histEmpty:!list.length,histEmptyText:f==='all'?'Nothing changed yet. Every change to the thumbnails and videos shows up here, also the ones an AI agent makes.':'Nothing changed here yet.'}}
  normalizeProject(p){const t=p.thumbs||{},v=p.video||{};const T={out:t.out||{},crops:t.crops||{},contrast:t.contrast||{}};TK.forEach(k=>{if(t[k]!==undefined)T[k]=t[k]});T.adj={...ADJ0,...(T.adj||{})};
    const V={};VK.forEach(k=>{if(v[k]!==undefined)V[k]=v[k]});if(!Array.isArray(V.media))V.media=[];V.media=V.media.map(m=>({...m,url:m.blob?URL.createObjectURL(m.blob):(m.url||null)}));
    // A project without videos gets its first two; existing projects are taken as they are (adding a
    // missing kind on every open made a new, unsaved video each time).
    let synth=false;if(!Array.isArray(V.seqs)||!V.seqs.length){const m0=V.vMode==='gameplay'?'gameplay':'trailer',q={...SEQ0(m0,1)};SK.forEach(k=>{if(V[k]!==undefined)q[k]=V[k]});q.vMode=m0;const o=SEQ0(m0==='trailer'?'gameplay':'trailer',1);V.seqs=m0==='trailer'?[q,o]:[o,q];V.seqCur=q.id;synth=true}
    const q=V.seqs.find(x=>x.id===V.seqCur)||V.seqs[0];V.seqCur=q.id;SK.forEach(k=>{if(q[k]!==undefined)V[k]=q[k]});if(!Array.isArray(V.lanes)||!V.lanes.length)V.lanes=LANES0();if(!Array.isArray(V.clips))V.clips=[];
    return{T,V,policy:p.policy||t.policy||{},vCur:p.vCur||t.vCur||'A',variants:p.variants||t.variants||{},variantKeys:p._variantKeys||[],name:p.name,synth}}
  // Someone else changed the open project: their change comes in, what is on screen stays, and an edit
  // made here that was not saved yet is kept (and saved on top).
  mergeServer(p){if(!p||p.id!==this.state.pid)return;this.commitHistory();const s=this.state,dirty=this.persistSig()!==this.savedSig,N=this.normalizeProject(p);
    let seqs=N.V.seqs,seqCur=seqs.some(q=>q.id===s.seqCur)?s.seqCur:N.V.seqCur;
    if(dirty){const mine=this.seqList().find(q=>q.id===s.seqCur);if(mine){seqs=seqs.some(q=>q.id===mine.id)?seqs.map(q=>q.id===mine.id?mine:q):[...seqs,mine];seqCur=mine.id}}
    const q=seqs.find(x=>x.id===seqCur)||seqs[0];seqCur=q.id;const V={};SK.forEach(k=>{if(q[k]!==undefined)V[k]=q[k]});if(!Array.isArray(V.lanes)||!V.lanes.length)V.lanes=LANES0();if(!Array.isArray(V.clips))V.clips=[];
    const old=new Map((s.media||[]).map(m=>[m.id,m]));let media=N.V.media.map(m=>{const o=old.get(m.id);return o&&o.asset_ref===m.asset_ref&&!m.url&&o.url?{...m,url:o.url,blob:o.blob||m.blob,frames:m.frames||o.frames,wave:m.wave||o.wave}:m});
    if(dirty)for(const m of s.media||[])if(!media.some(x=>x.id===m.id))media.push(m);
    for(const id of Object.keys(this.pool)){const c=V.clips.find(x=>x.id===id),was=(s.clips||[]).find(x=>x.id===id);if(!c||!was||c.mediaId!==was.mediaId){try{this.pool[id].pause()}catch(_){}delete this.pool[id]}}
    const art=dirty?{}:{...N.T,policy:N.policy,vCur:N.vCur,projName:N.name,variants:N.variants,variantKeys:N.variantKeys},artChanged=!dirty&&this.artSig(N.T)!==this.artSig(s);
    this.loading=true;this.setState({...art,media,seqs,seqCur,...V,exports:N.V.exports||s.exports||{},sel:(s.sel||[]).filter(id=>V.clips.some(c=>c.id===id)),submission:null},()=>{this.loading=false;
      if(!dirty){this.savedSig=this.persistSig();this.sigEpoch=(this.sigEpoch|0)+1;this.savedArt=this.artSig()}else this.scheduleSettle();
      this.commitHistory('ai');if(artChanged)this.queue();this.draw?.(this.tNow||0)})}
  async confirmAction(message){const pid=this.state.pid;
    // Confirmations are Ducky's own modal; the in-panel bar only remains for a host without ui.confirm.
    try{const r=await IMK.host('ui.confirm',{title:'Island Media Kit',message,confirm:'Confirm',cancel:'Cancel',danger:/delete|remove|cannot be undone/i.test(message)});return !!r?.confirmed&&this.state.pid===pid}
    catch(e){if(!/unknown method/i.test(String(e?.message||'')))return false}
    this.answerConfirmation(false);return new Promise(resolve=>{this.confirmResolver=accepted=>resolve(accepted&&this.state.pid===pid);this.setState({confirmation:message})})}
  answerConfirmation=(accepted)=>{const resolve=this.confirmResolver;this.confirmResolver=null;if(this.state.confirmation)this.setState({confirmation:null});resolve?.(accepted===true)};
  async openProject(p){const request=this.projectRequest=(this.projectRequest||0)+1,prev=this.state.pid;
    // Leaving a project never waits for its save: the save is queued with a snapshot of the old state.
    clearTimeout(this.st);if(prev){this.commitHistory();if(prev!==p.id&&this.persistSig()!==this.savedSig)this.save()}
    this.loading=true;this.setState({menuOpen:false,seqMenu:false,histOpen:false,playing:false,projectLoading:p.id});Object.values(this.pool).forEach(e=>e.pause());
    try{if(IMK.projects.pending?.(p.id))await IMK.projects.idle();if(p._summary)p=await IMK.projects.get(p.id,true)}catch(e){if(request===this.projectRequest){this.loading=false;this.setState({projectLoading:null});this.toast(e.message)}return false}
    if(request!==this.projectRequest)return false;Object.values(this.pool).forEach(e=>e.pause());this.pool={};this.imgs={};this.tNow=0;
    const N=this.normalizeProject(p),d=DEF_V();
    this.setState({...DEF_T(),...d,...N.T,policy:N.policy,vCur:N.vCur,variants:N.variants,variantKeys:N.variantKeys,submission:null,projectLoading:null,renderJob:null,renderError:'',renderFailure:null,panelError:null,...N.V,pid:p.id,projName:N.name,menuOpen:false,saveState:'Saved',saveError:null,tab:this.state.tab==='home'?'thumbs':this.state.tab},()=>{this.loading=false;
      this.H=this.histories.get(p.id)||this.newHist();this.histories.set(p.id,this.H);this.serverSynced();if(N.synth){this.savedSig='';this.scheduleSettle()}
      // Rendered previews come with the project: re-rendering them on every open re-encoded six images,
      // marked the project changed and uploaded them again (a save on every open and project switch).
      const o=this.state.out||{};if(!['logo','landArt','landLogo','portArt','portLogo'].every(k=>o[k]))this.queue();
      IMK.readiness(this).catch(e=>this.toast(e.message));IMK.projects.later?.(this,p)})}
  newProject=async(sample)=>{const n=(this.state.projects||[]).length+1;const rec={id:Date.now().toString(36),name:'Untitled island '+n,created:Date.now(),updated:Date.now(),preview:null,thumbs:{},video:{}};
    await DB.put(rec);this.setState(s=>({projects:[rec,...(s.projects||[])],tab:'thumbs'}));this.openProject(rec);if(sample===true)setTimeout(()=>this.loadSample(),50)};
  dupProject(p){return async e=>{e.stopPropagation();try{const rec=await IMK.projects.duplicate(p);this.setState(s=>({projects:[rec,...s.projects]}))}catch(error){this.toast(error.message)}}}
  delProject(p){return async e=>{e.stopPropagation();if(!await this.confirmAction('Delete this project? This cannot be undone.'))return;await DB.del(p.id);
    this.setState(s=>({projects:s.projects.filter(x=>x.id!==p.id),...(s.pid===p.id?{pid:null,...DEF_T(),...DEF_V(),tab:'home'}:{})}))}}

  img(src){if(!this.cache[src])this.cache[src]=new Promise((res,rej)=>{const i=new Image();i.onload=()=>res(i);i.onerror=rej;i.src=src});return this.cache[src]}
  readFile(f){return new Promise(r=>{const fr=new FileReader();fr.onload=()=>r(fr.result);fr.readAsDataURL(f)})}
  queue=()=>{this.dirty=true;clearTimeout(this.qt);this.qt=setTimeout(()=>this.renderAll(),120)};
  async setSrc(url,name,box){const i=await this.img(url);this.setState({src:url,srcName:name,srcW:i.naturalWidth,srcH:i.naturalHeight,...(box?{box}:{})},this.queue)}
  onSrcFile=async e=>{const f=e.target.files&&e.target.files[0];if(f)return this.setSrc(await this.readFile(f),f.name)};
  onSrcDrop=async e=>{e.preventDefault();const f=e.dataTransfer.files[0];if(f&&f.type.startsWith('image'))return this.setSrc(await this.readFile(f),f.name)};
  prevent=e=>e.preventDefault();
  loadSample=async()=>{try{await IMK.fonts()}catch(e){this.toast(e.message);return}const W=1920,H=1080,c=mk(W,H),x=c.getContext('2d');
    let g=x.createLinearGradient(0,0,0,H*.62);g.addColorStop(0,'var(--amber)');g.addColorStop(1,'var(--purple)');x.fillStyle=g;x.fillRect(0,0,W,H);
    x.fillStyle='var(--amber)';x.beginPath();x.arc(1380,330,120,0,7);x.fill();
    x.fillStyle='var(--purple)';x.beginPath();x.moveTo(0,620);x.quadraticCurveTo(420,380,860,600);x.quadraticCurveTo(1300,420,1920,610);x.lineTo(1920,H);x.lineTo(0,H);x.fill();
    x.fillStyle='var(--purple)';x.fillRect(820,300,90,330);x.fillRect(780,280,170,40);
    x.fillStyle='var(--purple)';x.fillRect(0,660,W,H-660);
    x.textAlign='center';x.textBaseline='middle';x.font='900 210px Geist, sans-serif';x.lineJoin='round';
    x.lineWidth=26;x.strokeStyle='var(--amber)';x.strokeText('SKY RUSH',W/2,815);x.fillStyle='var(--amber)';x.fillText('SKY RUSH',W/2,815);
    this.setSrc(c.toDataURL('image/jpeg',.92),'sample_keyart.jpg',{x:.17,y:.64,w:.66,h:.24})};
  clearSrc=()=>this.setState({src:null,out:{},crops:{}});
  drag(e,mode){e.preventDefault();e.stopPropagation();const r=this.boxWrap.current.getBoundingClientRect();
    const sx=e.clientX,sy=e.clientY;let b0={...this.state.box};
    if(mode==='draw'){b0={x:clamp((sx-r.left)/r.width,0,.95),y:clamp((sy-r.top)/r.height,0,.96),w:.05,h:.04};this.setState({box:b0});mode='size'}
    const mv=ev=>{const dx=(ev.clientX-sx)/r.width,dy=(ev.clientY-sy)/r.height,b={...b0};
      if(mode==='move'){b.x=clamp(b0.x+dx,0,1-b0.w);b.y=clamp(b0.y+dy,0,1-b0.h)}else{b.w=clamp(b0.w+dx,.05,1-b0.x);b.h=clamp(b0.h+dy,.04,1-b0.y)}
      this.setState({box:b},this.queue)};
    const up=()=>{window.removeEventListener('mousemove',mv);window.removeEventListener('mouseup',up)};
    window.addEventListener('mousemove',mv);window.addEventListener('mouseup',up)}
  onBoxDown=e=>this.drag(e,'move');onHandleDown=e=>this.drag(e,'size');onWrapDown=e=>this.drag(e,'draw');
  onOwnLogo=async e=>{const f=e.target.files[0];if(f)this.setState({ownLogo:await this.readFile(f)},this.queue)};
  onOwnArt=async e=>{const f=e.target.files[0];if(f)this.setState({ownArt:await this.readFile(f)},this.queue)};
  clearOverrides=()=>this.setState({ownLogo:null,ownArt:null},this.queue);
  setAdj(k,v){this.setState(st=>({adj:{...ADJ0,...st.adj,[k]:v}}),this.queue)}
  resetAdj=()=>this.setState({adj:{...ADJ0}},this.queue);
  keyLogo(S,b){const c=mk(b.w,b.h),x=c.getContext('2d');x.drawImage(S,b.x,b.y,b.w,b.h,0,0,c.width,c.height);
    if(!this.state.keyBg)return c;
    const d=x.getImageData(0,0,c.width,c.height),p=d.data,W=c.width,H=c.height;let r=0,g=0,bl=0,n=0;
    const add=i=>{r+=p[i];g+=p[i+1];bl+=p[i+2];n++};
    for(let i=0;i<W;i+=2){add(i*4);add(((H-1)*W+i)*4)}for(let j=0;j<H;j+=2){add(j*W*4);add((j*W+W-1)*4)}
    r/=n;g/=n;bl/=n;const t=this.state.threshold,soft=t*.5+1;
    for(let i=0;i<p.length;i+=4){const dd=Math.hypot(p[i]-r,p[i+1]-g,p[i+2]-bl);p[i+3]=Math.round(clamp((dd-t)/soft,0,1)*p[i+3])}
    x.putImageData(d,0,0);return c}
  trim(c){const x=c.getContext('2d'),d=x.getImageData(0,0,c.width,c.height).data,W=c.width,H=c.height;
    let x0=W,y0=H,x1=-1,y1=-1,L=0,A=0;
    for(let y=0;y<H;y++)for(let i=0;i<W;i++){const k=(y*W+i)*4,a=d[k+3];if(a>24){if(i<x0)x0=i;if(i>x1)x1=i;if(y<y0)y0=y;if(y>y1)y1=y}
      if(a>24&&((i+y)&3)===0){L+=lum(d[k],d[k+1],d[k+2])*a;A+=a}}
    if(x1<0)return{c,l:.5};const o=mk(x1-x0+1,y1-y0+1);o.getContext('2d').drawImage(c,x0,y0,o.width,o.height,0,0,o.width,o.height);return{c:o,l:A?L/A:.5}}
  fillArt(S,b){const W=S.naturalWidth,H=S.naturalHeight,c=mk(W,H),x=c.getContext('2d');x.drawImage(S,0,0);
    const t=mk(W,H),tx=t.getContext('2d');tx.drawImage(S,0,0);const sh=Math.max(4,b.h*.18);
    const ay=Math.max(0,b.y-sh),by=Math.min(H-sh,b.y+b.h);
    tx.drawImage(S,b.x,ay,b.w,sh,b.x-2,b.y,b.w+4,b.h/2+1);tx.drawImage(S,b.x,by,b.w,sh,b.x-2,b.y+b.h/2,b.w+4,b.h/2);
    const bl=mk(W,H),bx=bl.getContext('2d');bx.filter='blur('+(Math.round(Math.max(b.w,b.h)*.04)+10)+'px)';bx.drawImage(t,0,0);
    const pad=Math.max(12,b.h*.12);bx.filter='blur('+Math.round(pad/1.5)+'px)';bx.globalCompositeOperation='destination-in';
    bx.fillStyle='var(--fg-inverse)';bx.fillRect(b.x-pad*.5,b.y-pad*.5,b.w+pad,b.h+pad);x.drawImage(bl,0,0);return c}
  compose(art,W,H,f,logo,scale,pos,zoom,adj){const c=mk(W,H),x=c.getContext('2d'),aw=art.width,ah=art.height,s=Math.max(W/aw,H/ah)*(zoom||1),dw=aw*s,dh=ah*s;
    const dx=clamp(W/2-f.x*dw,W-dw,0),dy=clamp(H/2-f.y*dh,H-dh,0);
    x.filter='brightness('+adj.exp+'%) contrast('+adj.con+'%) saturate('+adj.sat+'%)';x.drawImage(art,dx,dy,dw,dh);x.filter='none';
    if(adj.warm){x.globalCompositeOperation='soft-light';x.fillStyle=adj.warm>0?IMK.alpha('amber',adj.warm/100*.7):IMK.alpha('blue',-adj.warm/100*.7);x.fillRect(0,0,W,H);x.globalCompositeOperation='source-over'}
    if(adj.vig){const g=x.createRadialGradient(W/2,H/2,Math.min(W,H)*.35,W/2,H/2,Math.hypot(W,H)/2);g.addColorStop(0,'transparent');g.addColorStop(1,IMK.alpha('bg',adj.vig/100*.85));x.fillStyle=g;x.fillRect(0,0,W,H)}
    const crop={dx,dy,dw,dh,W,H};let ratio=null;
    if(logo){let lw=W*scale,lh=lw*logo.c.height/logo.c.width;const mh=H*.3;if(lh>mh){lh=mh;lw=lh*logo.c.width/logo.c.height}
      const lx=(W-lw)/2+adj.lx/100*W,ly=(pos==='top'?H*.15:H*.85-lh)+adj.ly/100*H;
      const gx=clamp(lx,0,W-1),gy=clamp(ly,0,H-1),d=x.getImageData(gx,gy,Math.max(1,Math.min(lw,W-gx)),Math.max(1,Math.min(lh,H-gy))).data;let Lm=0,n=0;for(let i=0;i<d.length;i+=64){Lm+=lum(d[i],d[i+1],d[i+2]);n++}
      const bg=Lm/Math.max(1,n);ratio=(Math.max(bg,logo.l)+.05)/(Math.min(bg,logo.l)+.05);const u=W/1920;
      if(adj.outline){const sil=mk(lw,lh),sx=sil.getContext('2d');sx.drawImage(logo.c,0,0,sil.width,sil.height);sx.globalCompositeOperation='source-in';sx.fillStyle='var(--bg)';sx.fillRect(0,0,sil.width,sil.height);const r=adj.outline*u;for(let i=0;i<16;i++){const a=i/16*Math.PI*2;x.drawImage(sil,lx+Math.cos(a)*r,ly+Math.sin(a)*r,lw,lh)}}
      if(adj.shadow){x.shadowColor='color-mix(in srgb, var(--bg) 65%, transparent)';x.shadowBlur=adj.shadow*u;x.shadowOffsetY=adj.shadow*.35*u}
      x.drawImage(logo.c,lx,ly,lw,lh);x.shadowColor='transparent';x.shadowBlur=0;x.shadowOffsetY=0}
    return{c,crop,ratio}}
  async renderAll(){const s=this.state;if(!s.src&&!(s.ownArt&&s.ownLogo))return;this.setState({busy:true,artworkError:''});const adj={...ADJ0,...(s.adj||{})};
    try{await IMK.fonts();const S=s.src?await this.img(s.src):null,W=S?S.naturalWidth:1,H=S?S.naturalHeight:1,b={x:s.box.x*W,y:s.box.y*H,w:s.box.w*W,h:s.box.h*H};
      let raw;if(s.ownLogo){const Lg=await this.img(s.ownLogo);raw=mk(Lg.naturalWidth,Lg.naturalHeight);raw.getContext('2d').drawImage(Lg,0,0)}else raw=this.keyLogo(S,b);
      const logo=this.trim(raw);
      const lo=mk(1440,608),lx=lo.getContext('2d'),pad=.06,sc=Math.min(1440*(1-2*pad)/logo.c.width,608*(1-2*pad)/logo.c.height);
      lx.drawImage(logo.c,(1440-logo.c.width*sc)/2,(608-logo.c.height*sc)/2,logo.c.width*sc,logo.c.height*sc);
      let art;if(s.ownArt){const A=await this.img(s.ownArt);art=mk(A.naturalWidth,A.naturalHeight);art.getContext('2d').drawImage(A,0,0)}else art=this.fillArt(S,b);
      const zl=adj.zoomL/100,zp=adj.zoomP/100;
      const la=this.compose(art,1920,1080,s.focalL,null,0,'',zl,adj),ll=this.compose(art,1920,1080,s.focalL,logo,s.logoScaleL/100,s.logoPos,zl,adj);
      const pa=this.compose(art,1440,1920,s.focalP,null,0,'',zp,adj),pl=this.compose(art,1440,1920,s.focalP,logo,s.logoScaleP/100,s.logoPos,zp,adj);
      const pv=mk(384,216);pv.getContext('2d').drawImage(ll.c,0,0,384,216);
      const lb=this.compose(art,2048,1024,s.focalLB||{x:.62,y:.5},s.lobbyLogo?logo:null,.34,'bottom',1,{...adj,lx:adj.lx+20});
      const enc=(c,max)=>{let q=.92,u=c.toDataURL('image/jpeg',q);while(b64(u)>max&&q>.5){q-=.08;u=c.toDataURL('image/jpeg',q)}return u};
      const M5=5*1048576,out={logo:lo.toDataURL('image/png'),landArt:enc(la.c,M5),landLogo:enc(ll.c,M5),portArt:enc(pa.c,M5),portLogo:enc(pl.c,M5),lobby:enc(lb.c,10*1048576),preview:pv.toDataURL('image/jpeg',.8)};
      const sizes={};['logo','landArt','landLogo','portArt','portLogo','lobby'].forEach(k=>sizes[k]=b64(out[k]));
      this.outFor=this.artSig(s);this.setState({busy:false,out:{...out,sizes},crops:{L:la.crop,P:pa.crop,LB:lb.crop},contrast:{L:ll.ratio,P:pl.ratio,LB:lb.ratio}})
    }catch(err){this.setState({busy:false,artworkError:err.message});this.toast(err.message)}}
  pick(fmt){return e=>{const cr=this.state.crops[fmt];if(!cr)return;const r=e.currentTarget.getBoundingClientRect();
    const cx=(e.clientX-r.left)/r.width*cr.W,cy=(e.clientY-r.top)/r.height*cr.H;
    const f={x:clamp((cx-cr.dx)/cr.dw,0,1),y:clamp((cy-cr.dy)/cr.dh,0,1)};this.setState({[{L:'focalL',P:'focalP',LB:'focalLB'}[fmt]]:f},this.queue)}}
  focalPos(fmt){const cr=(this.state.crops||{})[fmt],f=this.state[{L:'focalL',P:'focalP',LB:'focalLB'}[fmt]]||{x:.5,y:.5};if(!cr)return{fx:'50%',fy:'50%'};
    return{fx:((f.x*cr.dw+cr.dx)/cr.W*100)+'%',fy:((f.y*cr.dh+cr.dy)/cr.H*100)+'%'}}
  fname(f){const v=this.state.variants||{},hasB=!!(v.B||this.state.vCur==='B'||(this.state.variantKeys||[]).includes('B'));return hasB?f.replace(/(\.\w+)$/,'_'+(this.state.vCur||'A')+'$1'):f}
  downloadAll=()=>IMK.artwork.download(this);
  downloadSet(o,sfx){o=o||{};[[o.landLogo,'landscape_art-logo_1920x1080.jpg'],[o.landArt,'landscape_art-only_1920x1080.jpg'],[o.portLogo,'portrait_art-logo_1440x1920.jpg'],[o.portArt,'portrait_art-only_1440x1920.jpg'],[o.logo,'logo_1440x608.png'],[o.lobby,'lobby_background_2048x1024.jpg']]
    .forEach(([hh,n],i)=>{if(!hh)return;setTimeout(()=>{const a=document.createElement('a');a.href=hh;a.download=sfx?n.replace(/(\.\w+)$/,'_'+sfx+'$1'):n;document.body.appendChild(a);a.click();a.remove()},i*250)})};
  snapVariant(){const s=this.state,v={};TK.forEach(k=>v[k]=s[k]);v.out=s.out;v.crops=s.crops;v.contrast=s.contrast;return v}
  switchVariant=async k=>{let s=this.state;const cur=s.vCur||'A',pid=s.pid;if(k===cur||this.variantServerOnly)return;
    // Edits to this variant are queued for the server with a snapshot; the switch does not wait for them.
    this.commitHistory();if(this.persistSig()!==this.savedSig)this.save();
    if((s.variantKeys||[]).includes(k)&&this.variantsReady?.pid===pid){this.setState({variantLoading:k});const vars=await this.variantsReady.promise;
      if(this.state.pid!==pid||(this.state.vCur||'A')!==cur){this.setState({variantLoading:null});return}
      await new Promise(r=>this.setState(st=>({variantLoading:null,variantKeys:[],variants:{...(vars||{}),...(st.variants||{})}}),r));s=this.state}
    const keys=[...TK,'out','crops','contrast'],snap={};keys.forEach(x=>snap[x]=s[x]);
    const cache=this.variantCache&&this.variantCache.pid===pid?this.variantCache:{pid};cache[cur]=snap;this.variantCache=cache;
    // The project's other variant arrives with the project (hydrated images); a brand-new B starts as a copy of A.
    const saved=(s.variants||{})[k];const fromSaved=saved&&typeof saved==='object'?Object.fromEntries(keys.filter(x=>saved[x]!==undefined).map(x=>[x,saved[x]])):null;
    const pendingK=(s.variantKeys||[]).includes(k);
    const cached=cache[k]||fromSaved||(k==='B'&&!pendingK?{...snap}:null);
    if(cached){
      // Instant: the variant comes back from memory; the server follows, queued and quiet.
      const variants={...(s.variants||{}),[cur]:snap};delete variants[k];
      this.loading=true;this.setState({...cached,vCur:k,variants},()=>{this.loading=false;this.serverSynced()});
      IMK.projects.variant(this,k,false,true).catch(e=>this.toast(IMK.errorSummary(e).message));return}
    this.variantServerOnly=true;this.setState({variantLoading:k});try{await IMK.projects.variant(this,k)}finally{this.variantServerOnly=false;this.setState({variantLoading:null})}};
  removeB=async()=>{if(!await this.confirmAction('Remove variant B?'))return;if(this.variantCache)delete this.variantCache.B;await IMK.projects.variant(this,'A',true)};

  // ---------- video editor ----------
  dur(){return (this.state.clips||[]).reduce((a,c)=>Math.max(a,cend(c)),0)}
  md(id){return (this.state.media||[]).find(m=>m.id===id)}
  kindOf(c){if(c.kind)return c.kind;const m=this.md(c.mediaId);return m?m.kind:'video'}
  lane(id){return (this.state.lanes||[]).find(l=>l.id===id)}
  laneOf(c){return this.lane(c.track)||{}}
  mainId(){return ((this.state.lanes||[]).find(l=>l.main)||{}).id||'V1'}
  mkLane(){return{id:uid(),hide:false,mute:false,lock:false}}
  laneFits(lanes,id){return !!lanes.find(q=>q.id===id)}
  freeAt(st,lanes,clip,ids){const end=cend(clip);return ids.map(id=>lanes.find(l=>l.id===id)).find(l=>l&&!st.clips.some(c=>c.track===l.id&&c.start<end-1e-3&&cend(c)>clip.start+1e-3))}
  closeGap(id,a,len){this.edit(st=>({clips:st.clips.map(c=>c.track===id&&c.start>=a+len-1e-3?{...c,start:c.start-len}:c)}))}
  snapshot(){return JSON.stringify({clips:this.state.clips,markers:this.state.markers,lanes:this.state.lanes})}
  // Every discrete edit closes the step before it, so each shows up as its own history step.
  edit(fn){this.commitHistory();this.setState(fn)}
  resolve(cl){const out=[];[...new Set(cl.map(c=>c.track))].forEach(k=>{let e=0;cl.filter(c=>c.track===k).sort((a,b)=>a.start-b.start).forEach(c=>{const st=Math.max(c.start,e-1e-6);const n=st!==c.start?{...c,start:st}:c;out.push(n);e=cend(n)})});return out}
  tidy=()=>{this.setState(st=>{const used=new Set(st.clips.map(c=>c.track));const ln=st.lanes.filter(l=>l.main||used.has(l.id));return ln.length!==st.lanes.length?{lanes:ln}:null})};
  toast(msg){this.setState({toast:msg});clearTimeout(this.tt);this.tt=setTimeout(()=>this.setState({toast:null}),1800)}
  setClip(id,patch){if(!this.burst)this.commitHistory();clearTimeout(this.burst);this.burst=setTimeout(()=>{this.burst=null},600);
    this.setState(st=>({clips:this.resolve(st.clips.map(c=>c.id===id?{...c,...patch}:c))}))}
  snapPoints(ex){const s=this.state,p=[0,this.tNow,...s.markers];if(s.inPt!=null)p.push(s.inPt);if(s.outPt!=null)p.push(s.outPt);s.clips.forEach(c=>{if(!ex.includes(c.id))p.push(c.start,cend(c))});return p}
  snapT(t,ex){if(!this.state.snap)return t;const thr=8/this.state.pps;let best=null;this.snapPoints(ex).forEach(q=>{if(Math.abs(q-t)<thr&&(best==null||Math.abs(q-t)<Math.abs(best-t)))best=q});return best!=null?best:t}
  wait(el,ev,ms){return new Promise(r=>{let done=false;const fin=()=>{if(!done){done=true;el.removeEventListener(ev,fin);r()}};el.addEventListener(ev,fin);setTimeout(fin,ms)})}
  async peaksOf(blob){try{if(!blob||blob.size>400e6)return null;const AC=window.AudioContext||window.webkitAudioContext;this.decCtx=this.decCtx||new AC();const buf=await this.decCtx.decodeAudioData(await blob.arrayBuffer());
    const ch=buf.getChannelData(0),N=800,step=Math.max(1,Math.floor(ch.length/N)),out=[];let mx=0;for(let i=0;i<N;i++){let m=0;for(let j=i*step;j<(i+1)*step&&j<ch.length;j+=16){const v=Math.abs(ch[j]);if(v>m)m=v}out.push(m);if(m>mx)mx=m}return out.map(v=>mx?v/mx:0)}catch(e){return null}}
  fakePeaks(n,seed){let s=seed||7,v=.5;const out=[];for(let i=0;i<n;i++){s=(s*16807)%2147483647;v=clamp(v+((s/2147483647)-.5)*.35,.08,1);out.push(v*(.6+.4*Math.abs(Math.sin(i*.37))))}return out}
  waveImg(p,color){const c=mk(p.length,48),x=c.getContext('2d');x.fillStyle=color;p.forEach((v,i)=>{const hh=Math.max(1,v*44);x.fillRect(i,24-hh/2,1,hh)});return c.toDataURL('image/png')}
  async probe(f,i){if(f.type.startsWith('video'))throw Error('Select this video with the native media picker so it can be processed in place.');const kind=f.type.startsWith('video')?'video':f.type.startsWith('audio')?'audio':'image';const url=URL.createObjectURL(f);
    const base={id:uid(),name:f.name,kind,url,blob:f,hue:HUES[i%HUES.length],scenes:null,frames:[],wave:null,w:0,h:0,duration:5};
    if(kind==='image'){const im=await this.img(url);const c=mk(160,90),x=c.getContext('2d');const k=Math.max(160/im.naturalWidth,90/im.naturalHeight);x.drawImage(im,(160-im.naturalWidth*k)/2,(90-im.naturalHeight*k)/2,im.naturalWidth*k,im.naturalHeight*k);return{...base,w:im.naturalWidth,h:im.naturalHeight,frames:[c.toDataURL('image/jpeg',.7)]}}
    const v=document.createElement(kind==='audio'?'audio':'video');v.muted=true;v.preload='auto';v.src=url;await this.wait(v,'loadedmetadata',8000);if(!Number.isFinite(v.duration)){const end=this.wait(v,'seeked',8000);v.currentTime=Number.MAX_SAFE_INTEGER;await end;if(Number.isFinite(v.duration)){const reset=this.wait(v,'seeked',8000);v.currentTime=0;await reset}}const d=Number.isFinite(v.duration)?v.duration:0;
    if(!d||(kind==='video'&&(!v.videoWidth||!v.videoHeight))){URL.revokeObjectURL(url);throw Error('The selected media could not be decoded; no duration or dimensions were invented.')}const out={...base,duration:d,w:v.videoWidth||0,h:v.videoHeight||0,metadata_origin:'browser_probe_unverified',decode_verified:false,fps:null,timebase:null};
    if(kind==='video'&&d&&v.videoWidth){for(let k=0;k<8;k++){v.currentTime=d*(k+.5)/8;await this.wait(v,'seeked',2500);try{const c=mk(160,90),x=c.getContext('2d'),sw=v.videoWidth,sh=v.videoHeight,q=Math.max(160/sw,90/sh);x.drawImage(v,(160-sw*q)/2,(90-sh*q)/2,sw*q,sh*q);out.frames.push(c.toDataURL('image/jpeg',.6))}catch(e){}}}
    v.removeAttribute('src');v.load();const pk=await this.peaksOf(f);if(pk)out.wave=this.waveImg(pk,kind==='audio'?'var(--amber)':'color-mix(in srgb, var(--fg-inverse) 85%, transparent)');return out}
  async importFiles(files,place){const video=f=>f.type.startsWith('video')||/\.(mp4|mov|webm|avi)$/i.test(f.name||'');const arr=[...files].filter(f=>video(f)||/^(audio|image)\//.test(f.type));if(!arr.length){this.toast('Unsupported file type');return}this.setState(s=>({importing:s.importing+arr.length,lOpen:true,lTab:'media'}));let t=place?place.t:0;const dropped=IMK.media.dropped?await IMK.media.dropped(this,arr.filter(video).map(f=>f.name)):[];for(const f of arr){try{let m;if(video(f)){const hit=dropped.find(d=>d.name===f.name);if(hit)m=await IMK.media.link(this,hit);else{this.toast('Select '+f.name+' in the native picker to link it in place.');m=await IMK.media.pick(this)}}else m=await this.probe(f,this.state.media.length);if(!m)continue;this.setState(s=>({media:[...s.media,m]}));if(place){this.placeMedia(m,place.track,t);t+=m.kind==='image'?5:(m.duration||0)}}catch(e){this.toast(e.message)}finally{this.setState(s=>({importing:Math.max(0,s.importing-1)}))}}}
  onPickMedia=async e=>{e.preventDefault();const input=e.currentTarget.querySelector('input[type="file"]');try{const m=await IMK.media.pick(this);if(!m)return;this.loading=true;this.setState(s=>({media:[...s.media,m],lOpen:true,lTab:'media'}),()=>{this.loading=false})}catch(error){if(String(error.message)==='unknown method: files.pick'){this.toast('Native media selection is unavailable in this host. Local video linking requires files.pick.');return}this.toast(error.message)}};
  onMediaFiles=e=>{const fs=e.target.files;if(fs&&fs.length)this.importFiles(fs);e.target.value=''};
  onBinDrop=e=>{e.preventDefault();if(e.dataTransfer.files.length)this.importFiles(e.dataTransfer.files)};
  addDemo=async()=>{if(!this.state.pid||!IMK.media.demo)return;this.setState(s=>({importing:s.importing+4,lOpen:true,lTab:'media'}));
    try{const rows=await IMK.media.demo(this);this.setState(s=>({media:[...s.media,...rows.filter(r=>!s.media.some(m=>m.id===r.id))]}));this.toast(rows.length?'Demo footage added · thumbnails and proxies are processing':'Demo footage is already in this project')}catch(e){this.toast(IMK.errorSummary(e).message)}finally{this.setState(s=>({importing:Math.max(0,s.importing-4)}))}};
  async removeMedia(m){const used=this.state.clips.some(c=>c.mediaId===m.id);if(used&&!await this.confirmAction('Remove this media and its clips from the timeline?'))return;
    this.edit(st=>({media:st.media.filter(x=>x.id!==m.id),clips:st.clips.filter(c=>c.mediaId!==m.id),sel:[]}));setTimeout(this.tidy,0)}
  placeMedia(m,trk,t){if(m.source_kind==='linked'&&(!(m.duration>0)||!Number.isFinite(m.duration))){this.toast('Media metadata is still processing.');return}const kind=m.kind,c={...CLIP0,id:uid(),mediaId:m.id,start:Math.max(0,t),in:0,out:kind==='image'?5:m.duration};
    this.edit(st=>{let lanes=st.lanes,id=trk;
      if(!(id&&this.laneFits(lanes,id))){if(id==='__top'){const nl=this.mkLane();lanes=[nl,...lanes];id=nl.id}else if(id==='__bottom'){const nl=this.mkLane();lanes=[...lanes,nl];id=nl.id}
        else if(kind==='audio'){const mi=lanes.findIndex(l=>l.main),below=lanes.slice(mi+1).map(l=>l.id);const fl=this.freeAt(st,lanes,c,below);if(fl)id=fl.id;else{const nl=this.mkLane();lanes=[...lanes,nl];id=nl.id}}
        else id=(lanes.find(l=>l.main)||lanes[0]).id}
      return{lanes,clips:this.resolve([...st.clips,{...c,track:id}]),sel:[c.id],...(this.isNarrow()?{rOpen:false}:{rOpen:true})}})}
  isNarrow(){return typeof window!=='undefined'&&window.innerWidth<1200}
  appendMedia(m){const s=this.state;if(m.kind==='audio'){const mi=s.lanes.findIndex(l=>l.main),below=s.lanes.slice(mi+1).filter(l=>s.clips.some(c=>c.track===l.id&&this.kindOf(c)==='audio'));
      if(below.length){const l=below[0],end=s.clips.filter(c=>c.track===l.id).reduce((a,c)=>Math.max(a,cend(c)),0);this.placeMedia(m,l.id,end)}else this.placeMedia(m,'__bottom',0);return}
    const id=this.mainId(),end=s.clips.filter(c=>c.track===id).reduce((a,c)=>Math.max(a,cend(c)),0);this.placeMedia(m,id,end)}
  textClip(p,t){return{...CLIP0,id:uid(),mediaId:null,kind:'text',text:p.text,font:p.font||'Geist',weight:p.weight||800,size:p.size||56,color:p.color||'var(--fg-inverse)',outline:p.outline||0,outlineColor:p.outlineColor||'var(--bg)',bg:p.bg||null,align:p.align||'center',ty:p.ty!=null?p.ty:.5,glow:!!p.glow,start:Math.max(0,t),in:0,out:3,track:null}}
  placeOnFree(st,clip){let lanes=st.lanes;const mi=lanes.findIndex(l=>l.main),cand=lanes.slice(0,Math.max(0,mi)).reverse(),end=cend(clip);
    let l=cand.find(q=>!st.clips.some(c=>c.track===q.id&&c.start<end-1e-3&&cend(c)>clip.start+1e-3));if(!l){l=this.mkLane();lanes=[l,...lanes]}
    return{lanes,clips:this.resolve([...st.clips,{...clip,track:l.id}])}}
  addText(p,laneId,t){const c=this.textClip(p,t!=null?t:this.tNow);
    this.edit(st=>{if(laneId&&laneId!=='__top'&&laneId!=='__bottom'&&this.laneFits(st.lanes,laneId))return{clips:this.resolve([...st.clips,{...c,track:laneId}]),sel:[c.id],rTab:'text',...(this.isNarrow()?{rOpen:false}:{rOpen:true})};
      if(laneId==='__top'||laneId==='__bottom'){const nl=this.mkLane(),top=laneId==='__top';return{lanes:top?[nl,...st.lanes]:[...st.lanes,nl],clips:[...st.clips,{...c,track:nl.id}],sel:[c.id],rTab:'text',...(this.isNarrow()?{rOpen:false}:{rOpen:true})}}
      return{...this.placeOnFree(st,c),sel:[c.id],rTab:'text',...(this.isNarrow()?{rOpen:false}:{rOpen:true})}})}
  addTitle=()=>this.addText(TEXTP[0]);
  laneDrop(id){return e=>{e.preventDefault();const r=e.currentTarget.getBoundingClientRect();const t=Math.max(0,(e.clientX-r.left)/this.state.pps);const d=e.dataTransfer.getData('text/plain');
    if(d&&d.indexOf('media:')===0){const m=this.md(d.slice(6));if(m)this.placeMedia(m,id,this.snapT(t,[]))}
    else if(d&&d.indexOf('text:')===0){const p=TEXTP.find(q=>q.id===d.slice(5));if(p)this.addText(p,id,this.snapT(t,[]))}
    else if(e.dataTransfer.files.length)this.importFiles(e.dataTransfer.files,{track:id,t})}}
  laneDown=e=>{if(e.target!==e.currentTarget)return;const r=e.currentTarget.getBoundingClientRect();this.seek((e.clientX-r.left)/this.state.pps);this.setState({sel:[]})};
  rulerDown=e=>{e.stopPropagation();const r=e.currentTarget.getBoundingClientRect();if(this.state.playing)this.pause();const f=ev=>this.seek(this.snapT((ev.clientX-r.left)/this.state.pps,[]));f(e);
    const up=()=>{window.removeEventListener('mousemove',f);window.removeEventListener('mouseup',up)};window.addEventListener('mousemove',f);window.addEventListener('mouseup',up)};
  onTlMove=e=>{const el=this.tlRef.current;if(!el)return;const r=el.getBoundingClientRect(),t=(e.clientX-r.left-HW+el.scrollLeft)/this.state.pps;const v=t>=0?Math.round(t*30)/30:null;if(v===this.state.hoverT)return;this.hoverPending=v;if(!this.hoverRaf)this.hoverRaf=requestAnimationFrame(()=>{this.hoverRaf=null;if(this.hoverPending!==this.state.hoverT)this.setState({hoverT:this.hoverPending})})};
  onTlLeave=()=>this.setState({hoverT:null});
  defTlH(){return clamp(Math.round((window.innerHeight||800)*.38),250,400)}
  defFw(){const m=this.mainRef.current,mw=m?m.clientWidth:900,mh=m?m.clientHeight:600,[W,H]=ASPECTS[this.state.aspect||'16:9']||ASPECTS['16:9'],w=Math.round(clamp(mw*.34,260,440)),hh=w*H/W+32;return{x:Math.max(0,mw-w-24),y:Math.max(0,mh-hh-70),w}}
  onSplitDown=e=>{e.preventDefault();const m=this.mainRef.current;if(!m)return;const mh=m.clientHeight,sy=e.clientY,h0=this.state.float?mh:(this.state.tlH||this.defTlH());
    const mv=ev=>{const nh=clamp(h0-(ev.clientY-sy),160,mh);if(mh-nh<240){if(!this.state.float)this.setState({float:true,tlH:Math.max(160,mh-260),fw:this.state.fw||this.defFw()})}else this.setState({float:false,tlH:nh})};
    const up=()=>{window.removeEventListener('mousemove',mv);window.removeEventListener('mouseup',up)};window.addEventListener('mousemove',mv);window.addEventListener('mouseup',up)};
  toggleFloat=()=>{if(this.state.float)this.setState({float:false,tlH:this.defTlH()});else this.setState({float:true,fw:this.state.fw||this.defFw()})};
  dockPreview=()=>this.setState({float:false,tlH:this.defTlH()});
  onFwDrag=e=>{if(e.target.closest('button'))return;e.preventDefault();const m=this.mainRef.current;if(!m)return;const f0=this.state.fw||this.defFw(),sx=e.clientX,sy=e.clientY,mw=m.clientWidth,mh=m.clientHeight;
    const mv=ev=>this.setState({fw:{...f0,x:clamp(f0.x+ev.clientX-sx,0,mw-f0.w),y:clamp(f0.y+ev.clientY-sy,0,mh-40)}});
    const up=()=>{window.removeEventListener('mousemove',mv);window.removeEventListener('mouseup',up)};window.addEventListener('mousemove',mv);window.addEventListener('mouseup',up)};
  onFwResize=e=>{e.preventDefault();e.stopPropagation();const m=this.mainRef.current;if(!m)return;const f0=this.state.fw||this.defFw(),sx=e.clientX,mw=m.clientWidth;
    const mv=ev=>this.setState({fw:{...f0,w:clamp(f0.w+ev.clientX-sx,220,Math.min(mw-f0.x,1100))}});
    const up=()=>{window.removeEventListener('mousemove',mv);window.removeEventListener('mouseup',up)};window.addEventListener('mousemove',mv);window.addEventListener('mouseup',up)};
  onTlDown=e=>{if(e.button!==0||e.target.closest('[data-clip]'))return;const wrap=e.currentTarget,r=wrap.getBoundingClientRect(),x0=e.clientX-r.left,y0=e.clientY-r.top,add=e.shiftKey||e.metaKey||e.ctrlKey,base=add?this.state.sel.slice():[];let moved=false;
    const mv=ev=>{const x1=ev.clientX-r.left,y1=ev.clientY-r.top;if(!moved&&Math.hypot(x1-x0,y1-y0)<4)return;moved=true;
      const L=Math.min(ev.clientX,e.clientX),Rr=Math.max(ev.clientX,e.clientX),T=Math.min(ev.clientY,e.clientY),Bt=Math.max(ev.clientY,e.clientY);
      const hit=[...wrap.querySelectorAll('[data-clip]')].filter(el=>{const id=el.getAttribute('data-clip');if(!id)return false;const b=el.getBoundingClientRect();return b.right>L&&b.left<Rr&&b.bottom>T&&b.top<Bt}).map(el=>el.getAttribute('data-clip'));
      this.setState({marq:{l:Math.min(x0,x1),t:Math.min(y0,y1),w:Math.abs(x1-x0),h:Math.abs(y1-y0)},sel:[...new Set([...base,...hit])]})};
    const up=()=>{window.removeEventListener('mousemove',mv);window.removeEventListener('mouseup',up);if(moved)this.setState({marq:null});else{const t2=(x0-HW)/this.state.pps;if(t2>=0)this.seek(this.snapT(t2,[]));if(!add)this.setState({sel:[]})}};
    window.addEventListener('mousemove',mv);window.addEventListener('mouseup',up)};
  zoomAt(p,clientX){const el=this.tlRef.current,np=clamp(p,4,200);if(!el){this.setState({pps:np});return}const r=el.getBoundingClientRect(),ox=clientX-r.left,at=(ox-HW+el.scrollLeft)/this.state.pps;this.setState({pps:np},()=>{el.scrollLeft=Math.max(0,at*np+HW-ox)})}
  onWheel=e=>{const el=this.tlRef.current;if(!el||this.state.tab!=='video'||!el.contains(e.target))return;
    if(e.ctrlKey||e.metaKey){e.preventDefault();this.zoomAt(this.state.pps*Math.exp(-e.deltaY*.0018),e.clientX);return}
    if(!e.shiftKey&&Math.abs(e.deltaY)>Math.abs(e.deltaX)&&el.scrollHeight<=el.clientHeight+2){e.preventDefault();el.scrollLeft+=e.deltaY}};
  onThumbDown=e=>{e.stopPropagation();e.preventDefault();const el=this.tlRef.current;if(!el)return;const tr=e.currentTarget.parentElement.getBoundingClientRect(),sx=e.clientX,s0=el.scrollLeft,ratio=el.scrollWidth/tr.width;
    const mv=ev=>{el.scrollLeft=s0+(ev.clientX-sx)*ratio};const up=()=>{window.removeEventListener('mousemove',mv);window.removeEventListener('mouseup',up)};window.addEventListener('mousemove',mv);window.addEventListener('mouseup',up)};
  onTrackDown=e=>{const el=this.tlRef.current;if(!el)return;const tr=e.currentTarget.getBoundingClientRect();el.scrollTo({left:(e.clientX-tr.left)/tr.width*el.scrollWidth-el.clientWidth/2,behavior:'smooth'})};
  clipDown(c){return e=>{if(e.button!==0)return;e.stopPropagation();const s=this.state;const lane=e.currentTarget.closest('[data-lane]');const rect=lane.getBoundingClientRect();const lk=this.laneOf(c).lock;
    if(s.tool==='blade'){if(!lk)this.splitAt([c.id],this.snapT((e.clientX-rect.left)/s.pps,[]));return}
    if(e.shiftKey||e.metaKey||e.ctrlKey){this.setState({sel:s.sel.includes(c.id)?s.sel.filter(i=>i!==c.id):[...s.sel,c.id]});return}
    const sel=s.sel.includes(c.id)?s.sel:[c.id];this.setState({sel,rOpen:true});if(lk)return;
    const snap=this.commitHistory(),orig=s.clips.filter(x=>sel.includes(x.id)&&!this.laneOf(x).lock).map(x=>({...x})),sx=e.clientX;let moved=false;
    const mv=ev=>{if(!moved&&Math.abs(ev.clientX-sx)<3&&Math.abs(ev.clientY-e.clientY)<6)return;moved=true;const pps=this.state.pps;let d=(ev.clientX-sx)/pps;const minS=Math.min(...orig.map(o=>o.start));if(minS+d<0)d=-minS;
      let best=null;if(this.state.snap){const pts=this.snapPoints(sel),thr=8/pps;orig.forEach(o=>[o.start+d,cend(o)+d].forEach(p=>pts.forEach(q=>{const df=q-p;if(Math.abs(df)<thr&&(!best||Math.abs(df)<Math.abs(best.df)))best={df,at:q}})))}
      if(best)d+=best.df;let trk=null;if(orig.length===1){const el=document.elementFromPoint(ev.clientX,ev.clientY),row=el&&el.closest('[data-track]');if(row){const id=row.getAttribute('data-track');
        if(id==='__top'||id==='__bottom')trk=id;else if(id&&this.laneFits(this.state.lanes,id)&&!(this.lane(id)||{}).lock)trk=id}}
      this.setState(st=>({snapX:best?best.at:null,clips:st.clips.map(x=>{const o=orig.find(q=>q.id===x.id);return o?{...x,start:Math.max(0,o.start+d),track:trk||o.track}:x})}))};
    const up=()=>{window.removeEventListener('mousemove',mv);window.removeEventListener('mouseup',up);if(moved){
      this.setState(st=>{let lanes=st.lanes,cl=st.clips;['__top','__bottom'].forEach(k=>{if(cl.some(q=>q.track===k)){const nl=this.mkLane();lanes=k==='__top'?[nl,...lanes]:[...lanes,nl];cl=cl.map(q=>q.track===k?{...q,track:nl.id}:q)}});return{snapX:null,lanes,clips:this.resolve(cl)}},this.tidy)}};
    window.addEventListener('mousemove',mv);window.addEventListener('mouseup',up)}}
  trimDown(c,side){return e=>{if(e.button!==0)return;e.stopPropagation();e.preventDefault();const s=this.state;if(this.laneOf(c).lock||s.tool==='blade')return;this.setState({sel:[c.id],rOpen:true});
    const snap=this.commitHistory(),o={...c},base=s.clips.map(x=>({...x})),m=this.md(c.mediaId),bounded=m&&(m.kind==='video'||m.kind==='audio'),maxOut=bounded?m.duration:1e5;
    const same=s.clips.filter(x=>x.track===c.track&&x.id!==c.id),prevEnd=same.filter(x=>cend(x)<=o.start+1e-3).reduce((a,x)=>Math.max(a,cend(x)),0),nextStart=same.filter(x=>x.start>=cend(o)-1e-3).reduce((a,x)=>Math.min(a,x.start),1e9);
    const sx=e.clientX;let moved=false;
    const mv=ev=>{moved=true;const pps=this.state.pps,dt=(ev.clientX-sx)/pps;
      if(side==='r'){const end=this.snapT(cend(o)+dt,[c.id]);let out=clamp(o.in+(end-o.start)*o.speed,o.in+.1,maxOut);if(!this.state.ripple)out=Math.min(out,o.in+(nextStart-o.start)*o.speed);const delta=(out-o.out)/o.speed,oe=cend(o);
        this.setState({snapX:end,clips:base.map(x=>x.id===c.id?{...x,out}:(this.state.ripple&&x.track===c.track&&x.start>=oe-1e-3?{...x,start:x.start+delta}:x))})}
      else{const st0=this.snapT(o.start+dt,[c.id]);let lo=o.in-(o.start-prevEnd)*o.speed;if(bounded)lo=Math.max(0,lo);const inn=clamp(o.in+(st0-o.start)*o.speed,lo,o.out-.1);
        this.setState({snapX:st0,clips:base.map(x=>x.id===c.id?{...x,in:inn,start:o.start+(inn-o.in)/o.speed}:x)})}};
    const up=()=>{window.removeEventListener('mousemove',mv);window.removeEventListener('mouseup',up);if(moved){this.setState(st=>({snapX:null,clips:this.resolve(st.clips)}))}};
    window.addEventListener('mousemove',mv);window.addEventListener('mouseup',up)}}
  splitAt(ids,t){const s=this.state;const hit=s.clips.filter(c=>ids.includes(c.id)&&t>c.start+.03&&t<cend(c)-.03);if(!hit.length){this.toast('Move the playhead over a clip to split');return}
    this.edit(st=>({clips:this.resolve(st.clips.flatMap(c=>{if(!hit.find(x=>x.id===c.id))return[c];const cut=c.in+(t-c.start)*c.speed;return[{...c,out:cut,fadeOut:0},{...c,id:uid(),start:t,in:cut,fadeIn:0,trans:'none'}]})),sel:[]}))}
  split=()=>{const s=this.state,t=this.tNow;const ids=s.sel.length?s.sel:s.clips.filter(c=>!this.laneOf(c).lock&&t>c.start&&t<cend(c)).map(c=>c.id);this.splitAt(ids,t)};
  del(ripple){const s=this.state;if(!s.sel.length)return;const rm=s.clips.filter(c=>s.sel.includes(c.id));
    this.edit(st=>{let cl=st.clips.filter(c=>!st.sel.includes(c.id));if(ripple)rm.sort((a,b)=>b.start-a.start).forEach(r=>{const Ln=clen(r),re=cend(r);cl=cl.map(c=>c.track===r.track&&c.start>=re-1e-3?{...c,start:c.start-Ln}:c)});return{clips:cl,sel:[]}});setTimeout(this.tidy,0)}
  dup=()=>{const s=this.state;if(!s.sel.length)return;const src=s.clips.filter(c=>s.sel.includes(c.id));const off=Math.max(...src.map(cend))-Math.min(...src.map(c=>c.start));const nc=src.map(c=>({...c,id:uid(),start:c.start+off}));this.edit(st=>({clips:this.resolve([...st.clips,...nc]),sel:nc.map(c=>c.id)}))};
  addMarker=()=>{const t=this.tNow;this.edit(st=>({markers:[...st.markers.filter(m=>Math.abs(m-t)>.05),t].sort((a,b)=>a-b)}))};
  setIn=()=>this.setState(s=>({inPt:this.tNow,outPt:s.outPt!=null&&s.outPt<=this.tNow?null:s.outPt}));
  setOut=()=>this.setState(s=>({outPt:this.tNow,inPt:s.inPt!=null&&s.inPt>=this.tNow?null:s.inPt}));
  edits(){const p=new Set([0]);this.state.clips.forEach(c=>{p.add(+c.start.toFixed(3));p.add(+cend(c).toFixed(3))});this.state.markers.forEach(m=>p.add(m));return[...p].sort((a,b)=>a-b)}
  prevEdit=()=>{const t=this.tNow,p=this.edits().filter(x=>x<t-.02);this.seek(p.length?p[p.length-1]:0)};
  nextEdit=()=>{const t=this.tNow,p=this.edits().find(x=>x>t+.02);if(p!=null)this.seek(p)};
  setZoom(p){const el=this.tlRef.current,old=this.state.pps,np=clamp(p,4,200);if(el){const tc0=this.tNow*old+HW-el.scrollLeft;this.setState({pps:np},()=>{el.scrollLeft=Math.max(0,this.tNow*np+HW-tc0)})}else this.setState({pps:np})}
  zoomFit=()=>{const el=this.tlRef.current;const w=(el?el.clientWidth:900)-HW-40;this.setZoom(w/Math.max(this.dur(),10));if(el)el.scrollLeft=0};
  seek(t){t=clamp(t||0,0,Math.max(this.dur()+30,30));this.tNow=t;this.setState({t})}
  play=()=>{const s=this.state;const end=s.outPt!=null?s.outPt:this.dur();if(end<=0)return;if(this.tNow>=end-.02||(s.inPt!=null&&this.tNow<s.inPt))this.tNow=s.inPt!=null?s.inPt:0;this.last=performance.now();if(this.actx)this.actx.resume();this.setState({playing:true,t:this.tNow})};
  pause=()=>{if(this.rec){try{this.rec.stop()}catch(e){}this.rec=null}Object.values(this.pool).forEach(e=>e.pause());this.setState({playing:false,t:this.tNow})};
  togglePlay=()=>{this.state.playing?this.pause():this.play()};
  follow(t){const el=this.tlRef.current;if(!el)return;const x=HW+t*this.state.pps;if(x>el.scrollLeft+el.clientWidth-40||x<el.scrollLeft+HW)el.scrollLeft=Math.max(0,x-HW-60)}
  loop=()=>{if(IMK.hidden){this.last=performance.now();return;}this.raf=requestAnimationFrame(this.loop);const now=performance.now(),dt=Math.min(.1,(now-this.last)/1000);this.last=now;const s=this.state;
    if(s.tab!=='video'||!s.pid){if(s.playing)this.pause();return}
    const tl=this.tlRef.current;if(tl&&now-(this.lastScr||0)>50){const sx=Math.round(tl.scrollLeft),sw=tl.scrollWidth,cw=tl.clientWidth,ls=s.scr||{};if(ls.sx!==sx||ls.sw!==sw||ls.cw!==cw){this.lastScr=now;this.setState({scr:{sx,sw,cw}})}}
    const waiting=s.playing?Object.values(this.pool).filter(e=>e._active&&!e._stallIgnored&&!e.error&&(e.seeking||e.readyState<3)):[];
    if(waiting.length){if(!this.stallSince)this.stallSince=now;if(now-this.stallSince<1500){this.sync(this.tNow,true);return}waiting.forEach(e=>{e._stallIgnored=true})}else this.stallSince=0;
    if(s.playing){const end=s.outPt!=null?s.outPt:this.dur();let t=this.tNow+dt;if(t>=end){this.tNow=end;this.sync(end,false);this.draw(end);this.pause();return}this.tNow=t;
      if(now-(this.lastSet||0)>66){this.lastSet=now;const rs=s.recording?{recProg:clamp((t-this.recA)/Math.max(.01,end-this.recA)*100,0,100)}:{};this.setState({t,...rs});this.follow(t)}}
    else this.tNow=s.t;
    this.sync(this.tNow,s.playing);
    // Paused: the canvas only redraws when the time, the edit or a source frame changed; an idle editor costs nothing.
    const seeking=Object.values(this.pool).some(e=>e.seeking||e.readyState<2);
    if(s.playing||this.dirty||seeking||this.lastDrawT!==this.tNow){this.draw(this.tNow);this.dirty=seeking;this.lastDrawT=this.tNow}};
  el(c,m){let e=this.pool[c.id];if(e&&e._url===m.url)return e;if(e)e.pause();e=document.createElement(m.kind==='audio'?'audio':'video');e.preload=m.source_kind==='linked'?'none':'auto';e.playsInline=true;e.crossOrigin='anonymous';e.preservesPitch=true;const mark=()=>{this.dirty=true;if(e.readyState>=3)e._stallIgnored=false};e.addEventListener('seeked',mark);e.addEventListener('loadeddata',mark);e.addEventListener('canplay',mark);e.src=m.url;e._url=m.url;this.pool[c.id]=e;if(this.actx)this.connect(e);return e}
  sync(t,playing){const s=this.state,ids=new Set();
    for(const c of s.clips){const m=this.md(c.mediaId);if(!m||!m.url||(m.kind!=='video'&&m.kind!=='audio'))continue;ids.add(c.id);const e=this.el(c,m),Ln=clen(c),p=t-c.start,act=p>=0&&p<Ln;
      e._active=act;
      const near=p>-3&&p<Ln+1;if(near&&e.preload!=='auto'){e.preload='auto';if(e.readyState===0)try{e.load()}catch(err){}}
      if(e.readyState>=3)e._stallIgnored=false;
      if(act){const target=c.in+p*c.speed;let v=c.volume;if(c.fadeIn&&p<c.fadeIn)v*=p/c.fadeIn;if(c.fadeOut&&Ln-p<c.fadeOut)v*=(Ln-p)/c.fadeOut;e.volume=clamp(v,0,1);e.muted=!!(c.muted||this.laneOf(c).mute);
        if(playing){if(Math.abs(e.playbackRate-c.speed)>.01)e.playbackRate=c.speed;if(e.paused){if(!e.seeking&&Math.abs(e.currentTime-target)>.05)e.currentTime=target;e.play().catch(()=>{})}else if(!e.seeking&&e.readyState>=3&&Math.abs(e.currentTime-target)>.3)e.currentTime=target}
        else{if(!e.paused)e.pause();if(!e.seeking&&Math.abs(e.currentTime-target)>.02)e.currentTime=target}}
      else{if(!e.paused)e.pause();const hold=p>=Ln&&p<Ln+2?c.out-.04:(p<0&&p>-2?c.in:null);if(hold!=null&&!e.seeking&&Math.abs(e.currentTime-hold)>.1)e.currentTime=hold}}
    for(const k in this.pool)if(!ids.has(k)){this.pool[k].pause();delete this.pool[k]}}
  draw(t){const cv=this.canvasRef.current;if(!cv)return;const x=cv.getContext('2d'),W=cv.width,H=cv.height,s=this.state;
    if(!this.layer||this.layer.width!==W||this.layer.height!==H){this.layer=mk(W,H);this.layer2=mk(W,H)}
    x.save();x.setTransform(1,0,0,1,0,0);x.globalAlpha=1;x.globalCompositeOperation='source-over';x.filter='none';x.fillStyle='var(--bg)';x.fillRect(0,0,W,H);
    const vis=(s.lanes||[]).filter(l=>!l.hide).slice().reverse();
    for(const l of vis){const on=s.clips.filter(c=>c.track===l.id).sort((a,b)=>a.start-b.start);
      for(const c of on){const Ln=clen(c),p=t-c.start;if(p<0||p>=Ln)continue;let a=c.opacity;if(c.fadeIn&&p<c.fadeIn)a*=p/c.fadeIn;if(c.fadeOut&&Ln-p<c.fadeOut)a*=(Ln-p)/c.fadeOut;
        let tr=null,k=1;if(c.trans&&c.trans!=='none'&&p<c.transDur){k=p/c.transDur;tr=c.trans}
        let to=null,ko=0;const od=Math.min(c.transOutDur||.5,Ln);if(c.transOut&&c.transOut!=='none'&&Ln-p<od){ko=1-(Ln-p)/od;to=c.transOut}
        if(tr&&tr!=='dipBlack'&&tr!=='dipWhite'){const prev=on.find(q=>q!==c&&Math.abs(cend(q)-c.start)<.05);if(prev)this.composite(x,prev,clen(prev)-.001,prev.opacity,W,H,tr==='push'?'pushPrev':tr==='pixelate'?'pixelPrev':null,k)}
        this.composite(x,c,p,a,W,H,tr,k,to,ko)}}
    if(!s.clips.length){x.fillStyle='var(--border-light)';x.font='500 '+Math.round(W/48)+'px Geist, sans-serif';x.textAlign='center';x.textBaseline='middle';x.fillText('Drop footage onto the timeline to start editing',W/2,H/2)}
    x.restore()}
  pixelateLayer(L,W,H,B){const w=Math.max(1,Math.ceil(W/B)),h=Math.max(1,Math.ceil(H/B));if(!this.pxCv||this.pxCv.width!==w||this.pxCv.height!==h)this.pxCv=mk(w,h);const px=this.pxCv.getContext('2d');px.imageSmoothingEnabled=true;px.clearRect(0,0,w,h);px.drawImage(L,0,0,w,h);
    const lx=L.getContext('2d');lx.save();lx.setTransform(1,0,0,1,0,0);lx.clearRect(0,0,W,H);lx.imageSmoothingEnabled=false;lx.drawImage(this.pxCv,0,0,w,h,0,0,w*B,h*B);lx.restore()}
  composite(x,c,p,a,W,H,tr,k,to,ko){if(a<=.001)return;const L=this.layer,lx=L.getContext('2d');lx.setTransform(1,0,0,1,0,0);lx.globalAlpha=1;lx.globalCompositeOperation='source-over';lx.filter='none';lx.clearRect(0,0,W,H);
    if(!this.renderClip(lx,c,p,W,H))return;const e=1-Math.pow(1-k,3),blk=PIXEL_BLOCK(W,H);
    if(tr==='pixelate'||tr==='pixelPrev')this.pixelateLayer(L,W,H,k<.6?blk:Math.max(2,Math.floor(blk/3)));
    else if(to==='pixelate')this.pixelateLayer(L,W,H,ko<.4?Math.max(2,Math.floor(blk/3)):blk);
    x.save();x.globalCompositeOperation=c.blend||'source-over';let al=a;if(tr==='pixelate')al*=k;if(to==='cross'||to==='pixelate')al*=1-ko;
    if(tr==='cross')al*=k;if(tr==='wipe'){x.beginPath();x.rect(0,0,W*e,H);x.clip()}if(tr==='wipeDown'){x.beginPath();x.rect(0,0,W,H*e);x.clip()}if(tr==='iris'){x.beginPath();x.arc(W/2,H/2,e*Math.hypot(W,H)/2,0,Math.PI*2);x.clip()}if(tr==='slide'||tr==='push')x.translate((1-e)*W,0);if(tr==='pushPrev')x.translate(-e*W,0);if(tr==='zoom'){const z=.6+.4*e;x.translate(W/2,H/2);x.scale(z,z);x.translate(-W/2,-H/2);al*=k}
    x.globalAlpha=clamp(al,0,1);x.drawImage(L,0,0);x.restore();
    if(tr==='dipBlack'||tr==='dipWhite'){x.save();x.globalAlpha=1-k;x.fillStyle=tr==='dipBlack'?'var(--bg)':'var(--fg-inverse)';x.fillRect(0,0,W,H);x.restore()}
    if(to==='dipBlack'||to==='dipWhite'){x.save();x.globalAlpha=clamp(ko,0,1);x.fillStyle=to==='dipBlack'?'var(--bg)':'var(--fg-inverse)';x.fillRect(0,0,W,H);x.restore()}}
  renderClip(x,c,p,W,H){const st=c.in+p*c.speed,fx=c.effect||'none';let zs=1,br=1,dx=0,dy=0;
    if(fx==='crash')zs=1+.3*(1-Math.pow(1-Math.min(1,p/.25),3));if(fx==='slow')zs=1+.035*p;if(fx==='pulse')br=1+.2*Math.max(0,Math.sin(p*Math.PI*2));if(fx==='strobe')br=(p*8)%1<.5?1.8:1;
    if(PANS[fx]){zs=1.1;const Ln=Math.max(.001,clen(c)),travel=.04*(1-2*Math.min(1,Math.max(0,p/Ln)));dx=-PANS[fx][0]*travel*W;dy=-PANS[fx][1]*travel*H}
    if(fx==='shake'){let r=Math.floor(p*30)*9301+49297;const rnd=()=>((r=(r*9301+49297)%233280)/233280);dx=(rnd()-.5)*2*.03*W;dy=(rnd()-.5)*2*.03*H}
    const ex={bw:' grayscale(1)',blur:' blur(6px)',vapor:' hue-rotate(280deg) saturate(1.5)',shift:' hue-rotate('+Math.round((p*120)%360)+'deg)',filmic:' sepia(.25) contrast(1.12)',comic:' contrast(1.7) saturate(1.8)',vhs:' saturate(1.3) contrast(1.1)'}[fx]||'';
    x.save();x.filter='brightness('+(c.exp*br)+') contrast('+c.con+') saturate('+c.sat+')'+ex;
    if(c.kind==='text')this.drawText(x,c,W,H,zs);
    else{const m=this.md(c.mediaId);if(!m||m.kind==='audio'){x.restore();return false}let src=null,sw=0,sh=0;
      if(m.demo){if(!this.demoCv)this.demoCv=mk(1280,720);const dx=this.demoCv.getContext('2d');this.drawDemo(dx,m,st,1280,720);src=this.demoCv;sw=1280;sh=720}
      else if(m.kind==='video'){const e=this.pool[c.id];if(e&&e.readyState>=2){src=e;sw=e.videoWidth;sh=e.videoHeight}}
      else if(m.kind==='image'){const im=this.imgOf(m);if(im&&im.complete&&im.naturalWidth){src=im;sw=im.naturalWidth;sh=im.naturalHeight}}
      if(!src||!sw){x.restore();return false}
      const fk=c.fit==='cover'?Math.max(W/sw,H/sh):Math.min(W/sw,H/sh),w=sw*fk,hh=sh*fk;
      x.translate(W/2+c.x/100*W+dx,H/2+c.y/100*H+dy);x.rotate((c.rot||0)*Math.PI/180);x.scale(c.scale*zs*(c.flip?-1:1),c.scale*zs);x.drawImage(src,-w/2,-hh/2,w,hh)}
    x.restore();
    if(fx==='mirror'){x.save();x.setTransform(1,0,0,1,0,0);x.globalCompositeOperation='source-over';x.clearRect(W/2,0,W/2,H);x.translate(W,0);x.scale(-1,1);x.drawImage(x.canvas,0,0,W/2,H,0,0,W/2,H);x.restore()}
    x.save();x.globalCompositeOperation='source-atop';
    if(c.temp){x.globalAlpha=Math.abs(c.temp)/100*.4;x.fillStyle=c.temp>0?'var(--amber)':'var(--amber)';x.fillRect(0,0,W,H)}
    if(fx==='vapor'){x.globalAlpha=.18;x.fillStyle='var(--amber)';x.fillRect(0,0,W,H)}
    if(fx==='vhs'){x.globalAlpha=.2;x.fillStyle='var(--bg)';for(let y=0;y<H;y+=4)x.fillRect(0,y,W,2);x.globalAlpha=.12;x.fillStyle='var(--fg-inverse)';x.fillRect(0,((p*.35)%1)*H,W,H*.04)}
    if(fx==='flash'){const f=1-((p%1)/.25);if(f>0){x.globalAlpha=f*.85;x.fillStyle='var(--fg-inverse)';x.fillRect(0,0,W,H)}}
    if(fx==='letterbox'){x.globalAlpha=1;x.fillStyle='var(--bg)';const bar=Math.round(H*.1255);x.fillRect(0,0,W,bar);x.fillRect(0,H-bar,W,bar)}
    if(fx==='vignette'||fx==='filmic'){const g=x.createRadialGradient(W/2,H/2,Math.min(W,H)*.3,W/2,H/2,Math.hypot(W,H)/2);g.addColorStop(0,'transparent');g.addColorStop(1,'color-mix(in srgb, var(--bg) 75%, transparent)');x.globalAlpha=1;x.fillStyle=g;x.fillRect(0,0,W,H)}
    x.restore();
    if(fx==='chroma'||fx==='glitch'||fx==='pixelate'||fx==='glow'){const L2=this.layer2,l2=L2.getContext('2d');l2.setTransform(1,0,0,1,0,0);l2.globalCompositeOperation='source-over';l2.globalAlpha=1;l2.filter='none';l2.clearRect(0,0,W,H);l2.drawImage(x.canvas,0,0);
      if(fx==='pixelate'){const sw=Math.max(1,Math.round(W/16)),sh=Math.max(1,Math.round(H/16));if(!this.pixCv){this.pixCv=mk(sw,sh)}if(this.pixCv.width!==sw||this.pixCv.height!==sh){this.pixCv.width=sw;this.pixCv.height=sh}const px=this.pixCv.getContext('2d');px.clearRect(0,0,sw,sh);px.drawImage(L2,0,0,sw,sh);x.save();x.setTransform(1,0,0,1,0,0);x.globalCompositeOperation='source-over';x.clearRect(0,0,W,H);x.imageSmoothingEnabled=false;x.drawImage(this.pixCv,0,0,sw,sh,0,0,W,H);x.imageSmoothingEnabled=true;x.restore()}
      else if(fx==='glow'){x.save();x.setTransform(1,0,0,1,0,0);x.globalCompositeOperation='screen';x.globalAlpha=.6;x.filter='blur(12px) brightness(1.2)';x.drawImage(L2,0,0);x.restore()}
      else if(fx==='chroma'){x.save();x.globalCompositeOperation='screen';x.globalAlpha=.55;x.filter='sepia(1) saturate(6) hue-rotate(-40deg)';x.drawImage(L2,-7,0);x.filter='sepia(1) saturate(6) hue-rotate(150deg)';x.drawImage(L2,7,0);x.restore()}
      else{let r=Math.floor(p*10)*9301+49297;const rnd=()=>((r=(r*9301+49297)%233280)/233280);if(rnd()<.55){x.clearRect(0,0,W,H);x.drawImage(L2,0,0);for(let i=0;i<7;i++){const y=rnd()*H,hh=rnd()*H*.08+4,dx=(rnd()-.5)*W*.1;x.drawImage(L2,0,y,W,hh,dx,y,W,hh)}}}}
    return true}
  drawText(x,c,W,H,zs){if(!IMK.fontsReady)return;const u=Math.min(W,H)/720,sz=(c.size||56)*u*zs*(c.scale||1);x.font=(c.weight||800)+' '+sz+'px '+fontCss(c.font);const lines=String(c.text||'').split('\n'),lh=sz*1.12,al=c.align||'center';
    x.textAlign=al;x.textBaseline='middle';const cy=H*(c.ty!=null?c.ty:.5)+c.y/100*H,ax=(al==='left'?W*.07:al==='right'?W*.93:W/2)+c.x/100*W,top=cy-lh*(lines.length-1)/2;
    if(c.rot){x.translate(ax,cy);x.rotate(c.rot*Math.PI/180);x.translate(-ax,-cy)}
    if(c.bg){const wm=Math.max(...lines.map(l=>x.measureText(l).width)),pad=sz*.32,bx=al==='left'?ax-pad:al==='right'?ax-wm-pad:ax-wm/2-pad,by=top-lh/2-pad*.35,bw=wm+pad*2,bh=lh*lines.length+pad*.7;x.fillStyle=c.bg;x.beginPath();if(x.roundRect)x.roundRect(bx,by,bw,bh,sz*.16);else x.rect(bx,by,bw,bh);x.fill()}
    lines.forEach((ln,i)=>{const y=top+i*lh;if(c.outline){x.lineJoin='round';x.lineWidth=c.outline*2*u;x.strokeStyle=c.outlineColor||'var(--bg)';x.strokeText(ln,ax,y)}
      x.shadowColor=c.glow?c.color:'color-mix(in srgb, var(--bg) 45%, transparent)';x.shadowBlur=c.glow?sz*.6:sz*.15;x.fillStyle=c.color||'var(--fg-inverse)';x.fillText(ln,ax,y);x.shadowBlur=0})}
  imgOf(m){let i=this.imgs[m.id];if(!i&&m.url){i=new Image();i.src=m.url;this.imgs[m.id]=i}return i}
  drawDemo(x,m,st,W,H){if(!IMK.fontsReady)return;const hu=m.hue||200,g=x.createLinearGradient(0,0,W,H);g.addColorStop(0,IMK.hue(hu));g.addColorStop(1,IMK.hue(hu+40,true));x.fillStyle=g;x.fillRect(0,0,W,H);
    x.strokeStyle='color-mix(in srgb, var(--fg-inverse) 7%, transparent)';x.lineWidth=40;const off=(st*120)%160;for(let i=-H;i<W+H;i+=160){x.beginPath();x.moveTo(i+off,0);x.lineTo(i+off-H,H);x.stroke()}
    const sc=m.scenes&&m.scenes.find(q=>st>=q.start&&st<q.end);x.fillStyle='var(--fg-inverse)';x.textAlign='center';x.textBaseline='middle';x.font='700 '+(H*.075)+'px Geist, sans-serif';x.fillText(m.name,W/2,H*.44);
    x.font='500 '+(H*.045)+'px Geist Mono, monospace';x.fillStyle='color-mix(in srgb, var(--fg-inverse) 78%, transparent)';x.fillText(tc(st)+(sc?'  ·  '+sc.tag:''),W/2,H*.56);
    x.font='500 '+(H*.028)+'px Geist, sans-serif';x.fillStyle='color-mix(in srgb, var(--fg-inverse) 45%, transparent)';x.fillText('DEMO FOOTAGE',W/2,H*.9)}
  autoCut=async()=>{if(await IMK.jobs.analyze(this))this.assemble()};
  retryIngest=async m=>{try{const r=await IMK.rpc('imk_media_ingest_retry',{project_id:this.state.pid,media_id:m.id});const row={...m,ingest_job_id:r.item?.id||m.ingest_job_id,ingest_status:'queued',ingest_stage:'queued',ingest_progress:0,ingest_error:null};this.setState(s=>({media:s.media.map(x=>x.id===m.id?row:x)}));IMK.media.watch(row,this.state.pid);this.toast('Import restarted for '+m.name)}catch(e){this.toast(e.message)}};
  // ---- Generate video: one wizard for trailers and gameplay videos. Steps: Video, Artwork, Footage,
  // Audio, Overview, Plan. Nothing is created until Create video on the last step.
  openAutoTrailer=async opts=>{const s=this.state;if(!s.pid){this.toast('Open a project first');return}
    const o=opts&&typeof opts==='object'&&!opts.nativeEvent&&!opts.target?opts:{};const kind=o.kind||(s.vMode==='gameplay'?'gameplay_video':'trailer');
    const vids=s.media.filter(m=>m.kind==='video'&&!m.demo);const cur=(s.clips||[]).filter(c=>c.track===this.mainId());
    this.setState({atOpen:true,atStep:'video',atVisited:{video:true},atBusy:'',atError:'',atKind:kind,atNewSeq:o.newSeq===true||cur.length>0,
      atTitle:s.atTitle??(s.projName||''),atIdea:s.atIdea??'',atCode:s.atCode??'',atType:s.atType||'gameplay',atMood:s.atMood||'hype',atLook:s.atLook||'vibrant',atTarget:s.atTarget||24,
      atGpMedia:s.atGpMedia&&vids.some(m=>m.id===s.atGpMedia)?s.atGpMedia:((vids.slice().sort((a,b)=>(b.duration||0)-(a.duration||0))[0])||{}).id||'',atGpStart:s.atGpStart||0,atGpLen:s.atGpLen||30,
      atMusic:s.atMusic??'',atVoice:s.atVoice??'',atLogo:s.atLogo??((s.media.find(m=>m.kind==='image'&&/logo/i.test(m.name||''))||{}).id||''),atMedia:s.atMedia&&s.atMedia.length?s.atMedia.filter(id=>vids.some(m=>m.id===id)):vids.map(m=>m.id),
      atPlanner:s.atPlanner||'',atPlannerName:s.atPlannerName||'',atPlan:null});
    if(!s.atVoices){IMK.rpc('imk_voices',{}).then(r=>this.setState({atVoices:r.voices||[],atVoiceId:this.state.atVoiceId||r.default||''})).catch(()=>this.setState({atVoices:[]}))}
    if(!s.atModels){try{const r=await IMK.trailer.models();this.setState({atModels:r.models||[]})}catch(e){this.setState({atModels:[]})}}};
  AT_STEPS=[['video','Video'],['artwork','Artwork'],['footage','Footage'],['audio','Audio'],['overview','Overview'],['plan','Plan']];
  atGo=step=>this.setState(s=>({atStep:step,atError:'',atVisited:{...(s.atVisited||{}),[step]:true}}));
  atNext=()=>{const order=this.AT_STEPS.map(x=>x[0]),i=order.indexOf(this.state.atStep);const err=this.atStepError(this.state.atStep);if(err){this.setState({atError:err});return}if(order[i+1]==='plan'){this.atPlanRun();return}this.atGo(order[Math.min(order.length-1,i+1)])};
  atBack=()=>{const order=this.AT_STEPS.map(x=>x[0]),i=order.indexOf(this.state.atStep);this.atGo(order[Math.max(0,i-1)])};
  atStepError(step){const s=this.state,gp=s.atKind==='gameplay_video';
    if(step==='footage'){const vids=s.media.filter(m=>m.kind==='video'&&!m.demo);if(!vids.length)return 'Add a recording first: "Add your own footage".';if(gp&&!s.atGpMedia)return 'Pick the recording for the gameplay video.';if(!gp&&!(s.atMedia||[]).length)return 'Pick at least one recording.'}
    return ''}
  atField=k=>e=>this.setState({[k]:e.target.type==='range'?+e.target.value:e.target.value});
  atToggleMedia=id=>()=>this.setState(s=>({atMedia:(s.atMedia||[]).includes(id)?s.atMedia.filter(x=>x!==id):[...(s.atMedia||[]),id]}));
  atAddedImage=async files=>{const before=new Set(this.state.media.map(m=>m.id));await this.importFiles(files);await new Promise(r=>setTimeout(r,80));const added=this.state.media.find(m=>m.kind==='image'&&!before.has(m.id));if(added)this.setState({atLogo:added.id});return added};
  atUseProjectLogo=async()=>{const url=this.state.out?.logo;if(!url)return;try{const blob=await (await fetch(url)).blob();await this.atAddedImage([new File([blob],'island-logo.png',{type:blob.type||'image/png'})])}catch(e){this.toast(IMK.errorSummary(e).message)}};
  atUploadLogo=async e=>{const files=[...(e.target.files||[])];e.target.value='';if(files.length)await this.atAddedImage(files)};
  atAddFootage=async()=>{try{this.setState({atBusy:'Opening the file picker…',atError:''});const m=await IMK.media.pick(this,'video');this.setState({atBusy:''});if(!m)return;
    this.setState(s=>({media:s.media.some(x=>x.id===m.id)?s.media:[...s.media,m],atMedia:[...new Set([...(s.atMedia||[]),m.id])],atGpMedia:s.atKind==='gameplay_video'?m.id:s.atGpMedia}));this.toast(m.name+' added · it is processed in the background')}
    catch(e){this.setState({atBusy:'',atError:IMK.errorSummary(e).message})}};
  atAddMusic=async()=>{try{this.setState({atBusy:'Opening the file picker…',atError:''});const m=await IMK.media.pick(this,'audio');this.setState({atBusy:''});if(!m)return;
    this.setState(s=>({media:s.media.some(x=>x.id===m.id)?s.media:[...s.media,m],atMusic:m.id}))}catch(e){this.setState({atBusy:'',atError:IMK.errorSummary(e).message})}};
  atAddVoice=async(row,label)=>{const pid=this.state.pid;const hydrated=await IMK.assets.hydrate(row,pid);this.setState(s=>({media:s.media.some(x=>x.id===hydrated.id)?s.media:[...s.media,hydrated],atVoice:hydrated.id,atBusy:''}));this.toast(label)};
  atGenerateVoice=async()=>{const s=this.state;if(!(s.atScript||'').trim()){this.setState({atError:'Write the voice-over script first.'});return}
    this.setState({atBusy:'Speaking the voice-over…',atError:''});
    try{if(await this.save()!==true)throw Error('Save the project first.');const r=await IMK.rpc('imk_voiceover_generate',{project_id:s.pid,text:s.atScript,voice:s.atVoiceId||''});await this.atAddVoice(r.item,'Voice-over ready')}
    catch(e){this.setState({atBusy:'',atError:IMK.errorSummary(e).message})}};
  atRecord=async()=>{const s=this.state;
    if(s.atRecording){this.setState({atBusy:'Saving the recording…'});try{const take=await IMK.host('audio.recordStop',{id:s.atRecording.id});this.setState({atRecording:null});if(await this.save()!==true)throw Error('Save the project first.');
        const r=await IMK.rpc('imk_voiceover_save',{project_id:s.pid,b64:take.b64,mime:take.mime,name:'Voice-over recording'});await this.atAddVoice(r.item,'Recording added ('+take.seconds+' s)')}
      catch(e){this.setState({atRecording:null,atBusy:'',atError:IMK.errorSummary(e).message})}return}
    try{const r=await IMK.host('audio.recordStart',{});this.setState({atRecording:{id:r.id,started:Date.now()},atError:''})}
    catch(e){const m=String(e?.message||'');this.setState({atError:/unknown method/i.test(m)?'Recording from the microphone arrives with the next Ducky update. Generate the voice-over from the script for now.':IMK.errorSummary(e).message})}};
  atPickModel=async()=>{try{const r=await IMK.host('ui.pickModel',{purpose:'video',current:this.state.atPlanner||'',title:'Pick the model that plans your video'});if(r&&r.model)this.setState({atPlanner:r.model,atPlannerName:r.name||r.model,atModelSelect:false})}
    catch(e){if(/unknown method/i.test(String(e?.message||'')))this.setState({atModelSelect:true});else this.toast(IMK.errorSummary(e).message)}};
  atPlannerSelect=e=>{const v=e.target.value;const m=(this.state.atModels||[]).find(x=>x.id===v);this.setState({atPlanner:v==='builtin'?'':v,atPlannerName:v==='builtin'?'':v==='default'?'Default model':(m?.name||v)})};
  atBrief(){const s=this.state;return{video_type:s.atKind,title:s.atTitle||'',idea:s.atIdea||'',island_code:s.atCode||'',style:{type:s.atType||'gameplay',mood:s.atMood||'hype',look:s.atLook||'vibrant'},
    music_media_id:s.atKind==='trailer'?(s.atMusic||null):null,voice_media_id:s.atKind==='trailer'?(s.atVoice||null):null,logo_media_id:s.atLogo||null,gameplay_media_id:s.atGpMedia||null,gameplay_start:+s.atGpStart||0}}
  atPlanRun=async seed=>{const s=this.state;if(s.atBusy)return;const gp=s.atKind==='gameplay_video';
    const chosen=s.media.filter(m=>m.kind==='video'&&!m.demo&&(gp?m.id===s.atGpMedia:(s.atMedia||[]).includes(m.id)));if(!chosen.length){this.setState({atError:'Pick footage first.',atStep:'footage'});return}
    const notReady=chosen.filter(m=>m.source_kind==='linked'&&m.ingest_status!=='ready');if(notReady.length){this.setState({atError:notReady.map(m=>m.name).join(', ')+' '+(notReady.length>1?'are':'is')+' still processing. Wait for it to finish (the tile shows its progress), then plan.'});return}
    this.setState({atBusy:'Preparing footage…',atError:''});
    try{const missing=gp?[]:chosen.filter(m=>!m.scenes||!m.scenes.length);
      if(missing.length){this.setState({atBusy:'Analysing '+missing.length+' clip'+(missing.length>1?'s':'')+' for its best moments…'});const ok=await IMK.jobs.analyze(this,missing.map(m=>m.id));if(!ok)throw Error('Scene analysis did not complete.')}
      const brief=this.atBrief(),ids=chosen.map(m=>m.id),target=gp?(+s.atGpLen||30):(s.atTarget||24),useSeed=seed??(s.atSeed||1);let draft=null;
      if(s.atPlanner){this.setState({atBusy:'Asking '+(s.atPlannerName||'the model')+' for a plan…'});draft=await IMK.trailer.draft(this,brief,target,ids,s.atPlanner==='default'?'':s.atPlanner)}
      this.setState({atBusy:gp?'Placing the take…':'Picking shots…'});const plan=await IMK.trailer.plan(this,brief,target,useSeed,ids,draft);
      this.setState(st=>({atPlan:plan,atStep:'plan',atVisited:{...(st.atVisited||{}),plan:true},atSeed:useSeed,atBusy:''}))}
    catch(e){this.setState({atBusy:'',atError:IMK.errorSummary(e).message})}};
  atRepick=()=>this.atPlanRun((this.state.atSeed||1)+1);
  atSection=(id,key)=>e=>{const v=['length','cut_every','energy'].includes(key)?+e.target.value:e.target.value;this.setState(s=>({atPlan:{...s.atPlan,sections:s.atPlan.sections.map(q=>q.id===id?{...q,[key]:v}:q)}}))};
  atTake=key=>e=>{const v=+e.target.value;this.setState(s=>({atPlan:{...s.atPlan,sections:s.atPlan.sections.map(q=>{if(q.role!=='take')return q;const shots=q.shots.map(x=>{const m=this.md(x.media_id)||{},dur=m.duration||1e9;let a=x.in,b=x.out;if(key==='in'){const len=b-a;a=Math.max(0,Math.min(v,dur-1));b=Math.min(dur,a+len)}else b=Math.min(dur,a+Math.max(5,v));return{...x,in:+a.toFixed(3),out:+b.toFixed(3)}});return{...q,shots:shots,length:+(shots[0]?shots[0].out-shots[0].in:0).toFixed(1)}})}}))};
  atUse=(id,i)=>()=>this.setState(s=>({atPlan:{...s.atPlan,sections:s.atPlan.sections.map(q=>q.id===id?{...q,shots:q.shots.map((x,j)=>j===i?{...x,use:!x.use}:x)}:q)}}));
  atSwap=(id,i)=>()=>{const s=this.state,plan=s.atPlan,sec=plan.sections.find(q=>q.id===id),shot=sec.shots[i],want=shot.out-shot.in;const usedKeys=new Set(plan.sections.flatMap(q=>q.shots.map(x=>x.media_id+':'+x.in)));const pool=[];
    for(const m of s.media.filter(x=>x.kind==='video'&&(s.atMedia||[]).includes(x.id)&&x.scenes))for(const sc of m.scenes){if(sc.flag||sc.tag==='Lobby'||sc.tag==='Idle / menus')continue;const span=sc.end-sc.start,n=Math.max(1,Math.ceil(span/2));
      for(let k=0;k<n;k++){const a0=sc.start+k*span/n,b0=sc.start+(k+1)*span/n,len=Math.min(want,b0-a0);if(len<.4)continue;const a=+Math.max(a0,Math.min((a0+b0)/2-len/2,b0-len)).toFixed(3);if(usedKeys.has(m.id+':'+a))continue;const energy=(sc.score>1?sc.score/100:sc.score)||0;
        pool.push({media_id:m.id,in:a,out:+(a+len).toFixed(3),score:energy,tag:sc.tag||'Scene',use:true,d:Math.abs(energy-sec.energy)+(m.id===shot.media_id&&Math.abs(a-shot.in)<20?.35:0)+Math.random()*.05})}}
    if(!pool.length){this.toast('No other shot to swap in');return}pool.sort((a,b)=>a.d-b.d);const next=pool[0];delete next.d;
    this.setState(st=>({atPlan:{...st.atPlan,sections:st.atPlan.sections.map(q=>q.id===id?{...q,shots:q.shots.map((x,j)=>j===i?next:x)}:q)}}))};
  atBuild=async()=>{const s=this.state;if(s.atBusy||!s.atPlan)return;const gp=s.atKind==='gameplay_video';this.setState({atBusy:'Creating the video…',atError:''});
    try{const name=(s.atTitle||'').trim()?(s.atTitle.trim()+(gp?' · gameplay':' · trailer')):'';const r=await IMK.trailer.build(this,s.atPlan,{newSequence:!!s.atNewSeq,name});
      this.setState({atOpen:false,atBusy:'',atPlan:null,tab:'video'});this.toast((gp?'Gameplay video':'Trailer')+' created · '+(r.clips||0)+' clip'+(r.clips===1?'':'s')+' · '+(+(r.duration||0)).toFixed(1)+' s. Everything stays editable.');this.tNow=0;this.setState({t:0},()=>this.zoomFit())}
    catch(e){this.setState({atBusy:'',atError:IMK.errorSummary(e).message})}};
  atView(){const s=this.state;if(!s.atOpen)return{atOpen:false};const gp=s.atKind==='gameplay_video',step=s.atStep||'video';
    const inp='border:1px solid var(--border);background:var(--input-bg);color:var(--fg);font:inherit;font-size:12px;padding:6px 8px;border-radius:3px;outline:none;min-width:0';
    const btn='border:1px solid var(--border);background:transparent;color:var(--fg);font:inherit;font-size:12px;padding:6px 10px;border-radius:3px;cursor:pointer;white-space:nowrap';
    const primary='border:0;background:var(--accent);color:var(--fg-inverse);font:inherit;font-size:12px;font-weight:700;padding:8px 14px;border-radius:3px;cursor:pointer;white-space:nowrap';
    const chip=(group,id,label)=>{const on=s[group]===id;return{label,onClick:()=>this.setState({[group]:id}),bg:on?ACC:'transparent',color:on?INK:'var(--fg-dim)',border:on?ACC:'var(--border)'}};
    const chips=[['atType','gameplay','Gameplay'],['atType','cinematic','Cinematic'],['atType','short','Short'],['atMood','hype','mood: hype'],['atMood','chill','mood: chill'],['atMood','epic','mood: epic'],['atMood','funny','mood: funny'],['atLook','vibrant','look: vibrant'],['atLook','cinema','look: cinema'],['atLook','warm','look: warm'],['atLook','night','look: night'],['atLook','noir','look: noir'],['atLook','dream','look: dream'],['atLook','original','look: original']].map(([g,i,l])=>chip(g,i,l));
    const kinds=[['trailer','Trailer','15–30 s · cuts, text, music and voice-over · for the Hero carousel and Epic’s Picks'],['gameplay_video','Gameplay video','One unedited take of real gameplay with the game’s own sound']].map(([id,label,sub])=>{const on=s.atKind===id;return{label,sub,onClick:()=>this.setState({atKind:id}),bg:on?'var(--blue-dim)':'transparent',border:on?ACC:'var(--border)',mark:on?'●':'○'}});
    const vids=s.media.filter(m=>m.kind==='video'&&!m.demo),audio=s.media.filter(m=>m.kind==='audio'&&!m.demo);
    const status=m=>m.source_kind==='linked'&&m.ingest_status!=='ready'?(m.ingest_status==='failed'?'failed · click its tile to retry':'processing '+Math.round((m.ingest_progress||0)*100)+'%'):m.scenes&&m.scenes.length?m.scenes.length+' scenes found':gp?'ready':'ready · analysed when you plan';
    const footage=vids.map(m=>{const on=gp?s.atGpMedia===m.id:(s.atMedia||[]).includes(m.id);const f=(m.frames||[])[0];return{name:m.name,dur:tc(m.duration||0),sub:status(m),thumb:f?'url("'+f+'")':'none',mark:on?'✓':'',onClick:gp?()=>this.setState({atGpMedia:m.id}):this.atToggleMedia(m.id),border:on?ACC:'var(--border)',bg:on?'var(--blue-dim)':'transparent'}});
    const o=s.out||{},asset=(label,img,has,hint)=>({label,img:img?'url("'+img+'")':'none',has,mark:has?'':'—',sub:has?'Ready':hint,border:has?'var(--border)':'var(--border-light)',opacity:has?'1':'.55'});
    const logoMedia=s.media.find(m=>m.id===s.atLogo);
    const assets=[asset('Key art',s.src,!!s.src,'Add in Thumbnails'),asset('Island logo',o.logo,!!o.logo,'Made from key art'),asset('Landscape',o.landLogo,!!o.landLogo,'Rendered in Thumbnails'),asset('Portrait',o.portLogo,!!o.portLogo,'Rendered in Thumbnails'),asset('Lobby background',o.lobby,!!o.lobby,'Optional')];
    const voices=(s.atVoices||[]).map(v=>({id:v.id,label:(v.provider==='Windows'?'Windows':v.provider)+' · '+v.label+(v.lang?' ('+v.lang+')':'')}));
    const voiceMedia=s.media.find(m=>m.id===s.atVoice),musicMedia=s.media.find(m=>m.id===s.atMusic);
    const plan=s.atPlan||{sections:[]},total=plan.sections.reduce((n,q)=>n+(+q.length||0),0)||1;
    const colors={hook:'var(--blue-dim)',feature:'color-mix(in srgb, var(--blue-dim) 70%, var(--card))',montage:'var(--blue-dim)',end:'var(--green-dim)',take:'var(--blue-dim)'};
    const sections=plan.sections.filter(q=>q.role!=='take').map(q=>{const role=q.role||'feature';return{name:q.name,length:String(q.length),cut:String(q.cut_every),energy:String(q.energy),transition:q.transition,text:q.text||'',textHint:role==='montage'?'No text (leave empty)':role==='end'?'Island code or call to action':'A few punchy words',hasShots:role!=='end',
      onName:this.atSection(q.id,'name'),onLength:this.atSection(q.id,'length'),onCut:this.atSection(q.id,'cut_every'),onEnergy:this.atSection(q.id,'energy'),onTransition:this.atSection(q.id,'transition'),onText:this.atSection(q.id,'text'),
      shots:(q.shots||[]).map((x,i)=>{const m=this.md(x.media_id)||{};const frames=m.frames||[],fi=frames.length?Math.min(frames.length-1,Math.floor((x.in/(m.duration||1))*frames.length)):-1;return{thumb:fi>=0?'url("'+frames[fi]+'")':'none',label:(m.name||'?')+' · '+tc(x.in),opacity:x.use?'1':'.45',useLabel:x.use?'✓ use':'skip',useBg:x.use?ACC:'transparent',useColor:x.use?INK:'var(--fg-dim)',useBorder:x.use?ACC:'var(--border)',onUse:this.atUse(q.id,i),onSwap:this.atSwap(q.id,i)}})}});
    const takeSec=plan.sections.find(q=>q.role==='take'),take=takeSec&&takeSec.shots[0],takeM=take?this.md(take.media_id)||{}:{};
    const skipped=plan.skipped||{},warn=[skipped.flagged?skipped.flagged+' flagged moment'+(skipped.flagged>1?'s were':' was')+' skipped (not allowed in UEFN trailers)':'',skipped.idle?skipped.idle+' lobby / idle scene'+(skipped.idle>1?'s':'')+' skipped':''].filter(Boolean).join(' · ');
    const order=this.AT_STEPS.map(x=>x[0]),idx=order.indexOf(step);
    const stepper=this.AT_STEPS.map(([id,label],i)=>{const cur=id===step,seen=!!(s.atVisited||{})[id]&&id!=='plan';return{label:(i+1)+' · '+label,onClick:seen&&!cur?()=>this.atGo(id):()=>{},bg:cur?ACC:'transparent',color:cur?INK:seen?'var(--fg)':'var(--muted)',cursor:seen&&!cur?'pointer':'default'}});
    const plannerLabel=s.atPlanner?(s.atPlannerName||s.atPlanner):'Built-in planner (no AI)';
    const overview=[['Video',gp?'Gameplay video':'Trailer','video'],['Title',s.atTitle||'—','video'],['Idea',s.atIdea||'—','video'],['Island code',s.atCode||'—','video'],...(gp?[['Length',(s.atGpLen||30)+' s from '+tc(+s.atGpStart||0),'video']]:[['Style',[s.atType,s.atMood,s.atLook].join(' · '),'video'],['Length',(s.atTarget||24)+' s','video']]),
      ['Logo on the end card',gp?'— (no overlays in gameplay videos)':logoMedia?logoMedia.name:'none','artwork'],['Footage',gp?((vids.find(m=>m.id===s.atGpMedia)||{}).name||'—'):((s.atMedia||[]).length+' recording'+((s.atMedia||[]).length===1?'':'s')),'footage'],
      ...(gp?[['Sound','The game’s own sound','audio']]:[['Music',musicMedia?musicMedia.name:'none','audio'],['Voice-over',voiceMedia?voiceMedia.name:'none','audio']]),['Creates',s.atNewSeq?'a new '+(gp?'gameplay video':'trailer')+' in this project':'into the current, empty video','overview']].map(([k,v,st])=>({k,v,onEdit:()=>this.atGo(st)}));
    return{atOpen:true,atClose:()=>{if(s.atRecording)IMK.host('audio.recordCancel',{id:s.atRecording.id}).catch(()=>{});this.setState({atOpen:false,atRecording:null})},atTitleText:gp?'Generate a gameplay video':'Generate a trailer',atStepper:stepper,
      atIsVideo:step==='video',atIsArtwork:step==='artwork',atIsFootage:step==='footage',atIsAudio:step==='audio',atIsOverview:step==='overview',atIsPlan:step==='plan',atIsTrailer:!gp,atIsGameplay:gp,
      atInput:inp,atBtn:btn,atPrimary:primary,atSelect:inp,atRow:'display:flex;gap:6px;align-items:center;font-size:12px;flex-wrap:wrap',
      atKinds:kinds,atTitle:s.atTitle||'',atOnTitle:this.atField('atTitle'),atIdea:s.atIdea||'',atOnIdea:this.atField('atIdea'),atCode:s.atCode||'',atOnCode:this.atField('atCode'),atChips:chips,
      atTarget:String(s.atTarget||24),atTargetLabel:(s.atTarget||24)+' s',atOnTarget:this.atField('atTarget'),atGpLen:String(s.atGpLen||30),atGpLenLabel:(s.atGpLen||30)+' s',atOnGpLen:this.atField('atGpLen'),atGpStart:String(s.atGpStart||0),atOnGpStart:this.atField('atGpStart'),
      atAssets:assets,atGoThumbs:()=>this.setState({atOpen:false,tab:'thumbs'}),atLogoStatus:logoMedia?logoMedia.name+' goes on the end card':o.logo?'Your project logo is ready to use':'No logo yet · upload one, or make one in Thumbnails',atLogoColor:logoMedia?'var(--fg)':'var(--muted)',atHasProjectLogo:!!o.logo&&!logoMedia,atUseProjectLogo:this.atUseProjectLogo,atUploadLogo:this.atUploadLogo,atClearLogo:()=>this.setState({atLogo:''}),atHasLogo:!!logoMedia,
      atFootage:footage,atNoFootage:!vids.length,atAddFootage:this.atAddFootage,atFootageHint:gp?'Pick the one recording to use. Epic asks that it opens at the start of the capture (the lobby).':'Pick the recordings the trailer can cut from. Long recordings are fine: only their best moments are used.',
      atMusic:s.atMusic||'',atOnMusic:this.atField('atMusic'),atAudioOpts:audio.filter(m=>m.id!==s.atVoice).map(m=>({id:m.id,name:m.name})),atAddMusic:this.atAddMusic,
      atVoices:voices,atNoVoices:!voices.length,atVoiceId:s.atVoiceId||'',atOnVoiceId:this.atField('atVoiceId'),atScript:s.atScript||'',atOnScript:this.atField('atScript'),atGenerateVoice:this.atGenerateVoice,
      atRecordLabel:s.atRecording?'■ Stop recording':'● Record with microphone',atRecordStyle:s.atRecording?'border:0;background:var(--red);color:#fff;font:inherit;font-size:12px;font-weight:700;padding:6px 10px;border-radius:3px;cursor:pointer':btn,atRecord:this.atRecord,
      atHasVoice:!!voiceMedia,atVoiceName:voiceMedia?voiceMedia.name+' · '+tc(voiceMedia.duration||0):'',atVoiceUrl:voiceMedia?.url||'',atClearVoice:()=>this.setState({atVoice:''}),
      atOverview:overview,atPlannerLabel:plannerLabel,atPickModel:this.atPickModel,atModelSelect:!!s.atModelSelect,atPlanner:s.atPlanner||'builtin',atOnPlanner:this.atPlannerSelect,
      atModels:(s.atModels||[]).filter(m=>m.supports_vision!==false).map(m=>({id:m.provider_key?m.provider_key+':'+m.id:m.id,label:(m.name||m.id)+(m.provider?' ('+m.provider+')':'')})),atUseBuiltin:()=>this.setState({atPlanner:'',atPlannerName:''}),
      atBar:plan.sections.map(q=>({name:q.name,len:(+q.length||((q.shots||[])[0]?(q.shots[0].out-q.shots[0].in):0)).toFixed(1)+'s',flex:String(Math.max(.6,(+q.length||1)/total*10)),bg:colors[q.role||'feature']})),atHasWarn:!!warn,atWarn:warn,atSections:sections,atTransOpts:TRANS.map(([id,label])=>({id,label})),
      atHasTake:!!take,atTakeName:takeM.name||'',atTakeIn:String(take?take.in:0),atTakeLen:String(take?Math.round(take.out-take.in):30),atOnTakeIn:this.atTake('in'),atOnTakeLen:this.atTake('len'),atTakeThumb:(takeM.frames||[])[0]?'url("'+takeM.frames[0]+'")':'none',
      atPlanNote:(plan.planner||'built-in')+' planner · '+plan.sections.reduce((n,q)=>n+(q.shots||[]).filter(x=>x.use).length,0)+' shot'+(gp?'':'s')+' · '+(gp&&take?(take.out-take.in):total).toFixed(1)+' s',atRepick:this.atRepick,atBuild:this.atBuild,atCreateLabel:'✦ Create '+(gp?'gameplay video':'trailer'),
      atShowBack:idx>0,atBack:this.atBack,atNext:this.atNext,atShowNext:step!=='plan',atNextLabel:step==='overview'?'Plan my video ›':'Next ›',atShowRepick:step==='plan'&&!gp,
      atIsBusy:!!s.atBusy,atBusy:s.atBusy||'',atHasError:!!s.atError,atError:s.atError||''}}
  assemble(){const s=this.state,vids=s.media.filter(m=>m.kind==='video'&&m.scenes),main=this.mainId();if(!vids.length)return;let clips=[];
    if(s.vMode==='gameplay'){const m=vids.reduce((a,b)=>b.duration>a.duration?b:a);clips=[{...CLIP0,id:uid(),mediaId:m.id,track:main,start:0,in:0,out:Math.min(m.duration,s.target)}]}
    else{const pool=[];vids.forEach((m,mi)=>m.scenes.forEach(sc=>{if(!sc.flag&&sc.tag!=='Lobby'&&sc.tag!=='Idle / menus')pool.push({...sc,m,mi})}));pool.sort((a,b)=>b.score-a.score);let tot=0;const pick=[];
      for(const sc of pool){if(tot>=s.target-.05)break;let len=Math.min(3.5,sc.end-sc.start);if(tot+len>s.target)len=s.target-tot;if(len<1)continue;const mid=(sc.start+sc.end)/2,a=clamp(mid-len/2,sc.start,sc.end-len);pick.push({m:sc.m,mi:sc.mi,a,b:a+len});tot+=len}
      pick.sort((p,q)=>p.mi-q.mi||p.a-q.a);let t=0;clips=pick.map((p,i)=>{const c={...CLIP0,id:uid(),mediaId:p.m.id,track:main,start:t,in:p.a,out:p.b,trans:i===0?'dipBlack':'cross',transDur:i===0?.6:.25,fadeOut:i===pick.length-1?.8:0};t+=p.b-p.a;return c})}
    this.edit(st=>({clips:[...st.clips.filter(c=>c.track!==main),...clips],sel:[],inPt:null,outPt:null}));this.tNow=0;this.setState({t:0},()=>this.zoomFit())}
  snapSeq(){const s=this.state,o={};SK.forEach(k=>o[k]=s[k]);return o}
  seqList(){const s=this.state;return (s.seqs||[]).map(q=>q.id===s.seqCur?{...q,...this.snapSeq()}:q)}
  loadSeq(list,q){if(this.state.playing)this.pause();this.tNow=0;const V={};SK.forEach(k=>V[k]=q[k]);if(!Array.isArray(V.lanes)||!V.lanes.length)V.lanes=LANES0();if(!Array.isArray(V.clips))V.clips=[];
    this.setState({seqs:list,seqCur:q.id,...V,sel:[],t:0},()=>this.zoomFit&&this.zoomFit())}
  switchSeq(id){if(id===this.state.seqCur)return;const list=this.seqList(),q=list.find(x=>x.id===id);if(q)this.loadSeq(list,q)}
  newSeq(mode){const list=this.seqList(),q=SEQ0(mode,list.filter(x=>x.vMode===mode).length+1);this.loadSeq([...list,q],q);this.toast('New '+(mode==='gameplay'?'gameplay':'trailer')+' video')}
  async delSeq(id){const list=this.seqList();if(list.length<2)return;const q=list.find(x=>x.id===id);if(q&&q.clips&&q.clips.length&&!await this.confirmAction('Delete this sequence?'))return;const rest=list.filter(x=>x.id!==id);
    if(id===this.state.seqCur)this.loadSeq(rest,rest[0]);else this.setState({seqs:rest})}
  renameSeq(id,name){this.setState(s=>({seqs:(s.seqs||[]).map(q=>q.id===id?{...q,name}:q)}))}
  tagSeq(id,m){const rn=n=>/^(Trailer|Gameplay) \d+$/.test(n)?n.replace(/^\w+/,m==='gameplay'?'Gameplay':'Trailer'):n;
    if(id===this.state.seqCur){this.setState(s=>({seqs:(s.seqs||[]).map(q=>q.id===id?{...q,name:rn(q.name)}:q)}));if(this.state.vMode!==m)this.setMode(m);return}
    this.setState(s=>({seqs:(s.seqs||[]).map(q=>q.id===id&&q.vMode!==m?{...q,vMode:m,name:rn(q.name),ga:{},target:m==='gameplay'?30:24}:q)}))}
  setMode(m){if(this.state.playing)this.pause();this.setState({vMode:m,ga:{},target:m==='gameplay'?30:24})}
  onTarget=e=>this.setState({target:+e.target.value});
  ensureAudio(){if(!this.actx){const AC=window.AudioContext||window.webkitAudioContext;if(!AC)return;this.actx=new AC();this.dest=this.actx.createMediaStreamDestination();Object.values(this.pool).forEach(e=>this.connect(e))}this.actx.resume()}
  connect(e){if(e._src||!this.actx)return;try{e._src=this.actx.createMediaElementSource(e);e._src.connect(this.actx.destination);e._src.connect(this.dest)}catch(err){}}
  recordWebM=()=>IMK.jobs.record(this);
  buildCmd(){const s=this.state,main=this.mainId(),v1=s.clips.filter(c=>c.track===main&&c.mediaId).sort((a,b)=>a.start-b.start);if(!v1.length)return'# Add clips to the main video track to generate the render command';
    const ins=[];v1.forEach(c=>{if(!ins.includes(c.mediaId))ins.push(c.mediaId)});const nm=id=>{const m=this.md(id);return m?m.name:'missing'};
    let f='';v1.forEach((c,i)=>{const k=ins.indexOf(c.mediaId),a=c.in.toFixed(2),b=c.out.toFixed(2),sp=c.speed;f+='['+k+':v]trim='+a+':'+b+',setpts=(PTS-STARTPTS)/'+sp+'[v'+i+'];['+k+':a]atrim='+a+':'+b+',asetpts=PTS-STARTPTS'+(sp!==1?',atempo='+clamp(sp,.5,2):'')+'[a'+i+'];'});
    f+=v1.map((c,i)=>'[v'+i+'][a'+i+']').join('')+'concat=n='+v1.length+':v=1:a=1[v][a]';
    const k=s.exportKind||'prores',codec=k==='mp4'?' -c:v h264 -pix_fmt yuv420p -c:a aac -b:a 256k -ac 2 -movflags +faststart':k==='webm'?' -c:v libvpx-vp9 -crf 18 -b:v 0 -c:a libopus -b:a 192k -ac 2':' -c:v prores_ks -profile:v 3 -c:a pcm_s16le -ac 2';return'ffmpeg '+ins.map(id=>'-i "'+nm(id)+'"').join(' ')+' -filter_complex "'+f+'" -map "[v]" -map "[a]"'+codec+' -fps_mode passthrough '+this.outFile()}
  outFile(){const k=this.state.exportKind||'prores';return (this.state.vMode==='trailer'?'trailer':'gameplay')+(k==='mp4'?'.mp4':k==='webm'?'.webm':'.mov')}
  copyCmd=()=>{navigator.clipboard&&navigator.clipboard.writeText(this.buildCmd());this.setState({copied:true});setTimeout(()=>this.setState({copied:false}),1500)};
  loadExportFolder=async()=>{try{const r=await IMK.rpc('imk_export_folder',{});this.setState({exportFolder:r.folder})}catch(e){}};
  setExportFolder=async folder=>{const f=String(folder||'').trim();if(!f)return;try{const r=await IMK.rpc('imk_export_folder',{folder:f});this.setState({exportFolder:r.folder,folderEditing:false,folderDraft:undefined});this.toast('Exports go to '+r.folder)}catch(e){this.toast(IMK.errorSummary(e).message)}};
  changeExportFolder=async()=>{try{const r=await IMK.host('files.pickFolder',{});if(r&&r.folder)await this.setExportFolder(r.folder)}catch(e){if(/unknown method/i.test(String(e?.message||'')))this.setState({folderEditing:true,folderDraft:this.state.exportFolder||''});else this.toast(IMK.errorSummary(e).message)}};
  revealSaved=async()=>{try{await IMK.rpc('imk_export_reveal',{path:this.state.savedPath})}catch(e){this.toast(IMK.errorSummary(e).message)}};
  saveExportNow=async()=>{const job=this.state.renderJob;if(!job||job.status!=='succeeded')return;try{const r=await IMK.rpc('imk_export_save',{job_id:job.id});this.setState({savedPath:r.path,savedJob:job.id});this.toast('Saved to '+r.path)}catch(e){this.toast(IMK.errorSummary(e).message)}};
  exportRes(){const s=this.state,k=s.exportKind||'prores';return Number(s.exportRes)||(k==='webm'?720:1080)}
  resDims(res){const b={'16:9':[1920,1080],'9:16':[1080,1920],'1:1':[1080,1080],'4:5':[1080,1350]}[this.state.aspect||'16:9']||[1920,1080],f=res/Math.min(...b),ev=v=>Math.max(2,Math.round(v*f/2)*2);return [ev(b[0]),ev(b[1])]}
  renderVid=()=>IMK.jobs.render(this,this.state.exportKind||'prores',this.exportRes());
  selectExportKind=e=>this.setState({exportKind:['webm','mp4'].includes(e.target.value)?e.target.value:'prores'});
  cancelRender=()=>IMK.jobs.cancel(this);
  downloadMaster=async()=>{try{const job=(await IMK.rpc('imk_render_get',{job_id:this.state.renderJob?.id})).item;if(job?.status!=='succeeded'||!job.outputs?.[0]?.asset_ref)throw Error('Verified export unavailable.');const blob=await IMK.assets.download(job.outputs[0].asset_ref),href=URL.createObjectURL(blob),link=document.createElement('a');link.href=href;link.download=job.outputs[0].filename||(job.request.sequence.vMode==='gameplay'?'gameplay':'trailer')+(job.kind==='webm'?'.webm':job.kind==='mp4'?'.mp4':'.mov');document.body.appendChild(link);link.click();link.remove();setTimeout(()=>URL.revokeObjectURL(href),60000);return true}catch(e){this.toast(e.message);return false}};
  toggleLane(id,k){this.setState(st=>({lanes:st.lanes.map(l=>l.id===id?{...l,[k]:!l[k]}:l)}))}
  selClip(){const s=this.state;return s.clips.find(c=>c.id===s.sel[0])}
  applyEffect(id){const c=this.selClip();if(!c||this.kindOf(c)==='audio'){this.toast('Select a video, image or text clip first');return}this.setClip(c.id,{effect:id});this.setState({rOpen:true})}
  applyOutro(id){const c=this.selClip();if(!c||this.kindOf(c)==='audio'){this.toast('Select a clip first');return}this.setClip(c.id,{transOut:id,transOutDur:c.transOutDur||.5})}
  applyTrans(id){if(this.state.trEdge==='out'){if(OUTROS.some(([k])=>k===id))return this.applyOutro(id);this.toast('Outros can fade out, fade to black or white, or pixelate out');return}const c=this.selClip();if(!c||this.kindOf(c)==='audio'){this.toast('Select a clip, or click ⇄ between two clips');return}this.setClip(c.id,{trans:id,transDur:c.transDur||.5})}
  applyFilter(v){const c=this.selClip();if(!c||this.kindOf(c)==='audio'){this.toast('Select a video or image clip first');return}this.setClip(c.id,v)}
  fullscreen=()=>{const el=this.viewerRef.current;if(el&&el.requestFullscreen)el.requestFullscreen()};
  onKey=e=>{const s=this.state;if(!s.pid||s.exportOpen||s.atOpen)return;const tg=e.target;if(tg&&((tg.tagName==='INPUT'&&tg.type!=='range')||tg.tagName==='TEXTAREA'||tg.tagName==='SELECT'||tg.isContentEditable))return;
    const k=e.key.length===1?e.key.toLowerCase():e.key,mod=e.metaKey||e.ctrlKey;
    if(mod&&(k==='z'||k==='y')){e.preventDefault();(k==='y'||e.shiftKey)?this.redo():this.undo();return}
    if(s.tab!=='video')return;
    if(mod&&k==='d'){e.preventDefault();this.dup();return}
    if(mod&&(k==='='||k==='+'||k==='-'||k==='0')){e.preventDefault();if(k==='0')this.zoomFit();else this.setZoom(s.pps*(k==='-'?1/1.25:1.25));return}
    if(mod&&k==='a'){e.preventDefault();this.setState({sel:s.clips.map(c=>c.id)});return}
    if(mod)return;
    const map={' ':this.togglePlay,'k':this.pause,'l':this.play,'j':()=>{this.pause();this.seek(this.tNow-2)},'v':()=>this.setState({tool:'select'}),'b':()=>this.setState({tool:'blade'}),'s':this.split,'n':()=>this.setState({snap:!s.snap}),'m':this.addMarker,'i':this.setIn,'o':this.setOut,'t':this.addTitle,
      'Delete':()=>this.del(e.shiftKey||s.ripple),'Backspace':()=>this.del(e.shiftKey||s.ripple),'ArrowLeft':()=>this.seek(this.tNow-(e.shiftKey?1:1/30)),'ArrowRight':()=>this.seek(this.tNow+(e.shiftKey?1:1/30)),'ArrowUp':this.prevEdit,'ArrowDown':this.nextEdit,
      'Home':()=>this.seek(0),'End':()=>this.seek(this.dur()),'=':()=>this.setZoom(s.pps*1.25),'+':()=>this.setZoom(s.pps*1.25),'-':()=>this.setZoom(s.pps/1.25),'Escape':()=>this.setState({sel:[]})};
    const fn=map[k];if(fn){e.preventDefault();fn()}};

  renderVals(){const s=this.state,o=s.out||{},has=!!o.landArt,hasP=!!s.pid,tab=hasP?s.tab:'home',go=t=>async()=>{this.setState({tab:t});if(t==='submit'&&await this.save()===true)await IMK.readiness(this)};const adj={...ADJ0,...(s.adj||{})};
    const ex=s.exports||{},thumbsReady=['landLogo','landArt','portLogo','portArt','logo','lobby'].filter(k=>o[k]).length;
    const tabs=[['thumbs','Thumbnails',thumbsReady+'/6'],['video','Video',(ex.trailer?1:0)+(ex.gameplay?1:0)+'/2'],['submit','Submission',''],['rules','Rules','']].map(([k,l,c])=>({label:l,count:c,onClick:go(k),bg:tab===k?ACC:'transparent',color:tab===k?'var(--fg-inverse)':MUTED}));
    const days=Math.ceil((new Date('2026-10-15T00:00:00')-new Date())/864e5);
    const warn=r=>r!=null&&r<3;
    const vCur=s.vCur||'A',vars={...Object.fromEntries((s.variantKeys||[]).map(k=>[k,{}])),...(s.variants||{})},hasB=!!(vars.B||vCur==='B'),sizes=o.sizes||{};
    const card=(fmt,key,title,file,logo)=>{const fp=this.focalPos(fmt),r=logo?(s.contrast||{})[fmt]:null,sz=sizes[key],lim=key==='lobby'?10*1048576:5*1048576;return{title,onDownload:async e=>{e.preventDefault();await IMK.artwork.download(this,undefined,key)},file:this.fname(file),img:o[key]||'',has:!!o[key],empty:!o[key],safe:s.safe,onPick:this.pick(fmt),...fp,warn:warn(r),warnText:'Low logo contrast '+(r?r.toFixed(1):'')+':1',sizeLabel:sz?fmtB(sz)+' / '+(lim/1048576)+' MB max':'',sizeColor:sz>lim?BAD:'var(--muted)'}};
    const outOf=k=>k===vCur?o:((vars[k]||{}).out||{});
    const abCards=['A','B'].map(k=>{const oo=outOf(k),cur=k===vCur;return{key:k,title:cur?'Editing now':'Variant '+k,img:oo.landLogo||'',has:!!oo.landLogo,empty:!oo.landLogo,badgeBg:cur?ACC:'var(--border-light)',badgeFg:cur?INK:'var(--fg)',border:cur?ACC:'var(--border-light)',editLabel:cur?'Editing':'Edit '+k,onEdit:()=>this.switchVariant(k)}});
    const va=vCur==='A'?this.snapVariant():vars.A||{},vb=vCur==='B'?this.snapVariant():vars.B||{},abDiffs=[];
    if(hasB){if(va.src!==vb.src)abDiffs.push('Different source art');if(va.logoPos!==vb.logoPos)abDiffs.push('Logo '+va.logoPos+' vs '+vb.logoPos);if(va.logoScaleL!==vb.logoScaleL)abDiffs.push('Logo size '+va.logoScaleL+'% vs '+vb.logoScaleL+'%');
      const aa={...ADJ0,...(va.adj||{})},ab={...ADJ0,...(vb.adj||{})};[['exp','Exposure'],['con','Contrast'],['sat','Saturation'],['warm','Warmth'],['vig','Vignette'],['zoomL','Zoom'],['shadow','Logo shadow'],['outline','Logo outline']].forEach(([k,l])=>{if(aa[k]!==ab[k])abDiffs.push(l+' '+aa[k]+' vs '+ab[k])});
      if(JSON.stringify(va.focalL)!==JSON.stringify(vb.focalL))abDiffs.push('Focal point');if(!abDiffs.length)abDiffs.push('Identical so far. Open B and change something')}
    const pol=s.policy||{},polN=POLICY.filter((p,i)=>pol[i]).length,polOk=polN===POLICY.length;
    const seg=(opts,cur,fn)=>opts.map(([k,l])=>({label:l,onClick:()=>fn(k),bg:cur===k?ACC:'var(--btn-bg)',color:cur===k?INK:'var(--fg-dim)'}));
    const AF=(label,key,min,max,unit)=>({label,value:adj[key],val:adj[key]+unit,min,max,step:1,onChange:e=>this.setAdj(key,+e.target.value),onReset:()=>this.setAdj(key,ADJ0[key])});
    const adjGroups=[{title:'Art',fields:[AF('Exposure','exp',50,150,'%'),AF('Contrast','con',50,150,'%'),AF('Saturation','sat',0,200,'%'),AF('Warmth','warm',-100,100,''),AF('Vignette','vig',0,100,'%'),AF('Zoom · landscape','zoomL',100,200,'%'),AF('Zoom · portrait','zoomP',100,200,'%')]},
      {title:'Logo',fields:[AF('Drop shadow','shadow',0,60,'px'),AF('Outline','outline',0,24,'px'),AF('Nudge X','lx',-25,25,'%'),AF('Nudge Y','ly',-15,15,'%')]}];
    // video
    const media=s.media||[],clips=s.clips||[],lanes=s.lanes||LANES0(),pps=s.pps,dur=this.dur(),isT=s.vMode==='trailer',A=s.inPt!=null?s.inPt:0,B=s.outPt!=null?s.outPt:dur,plen=Math.max(0,B-A),mainId=this.mainId();
    const total=Math.max(dur+30,60),steps=[.5,1,2,5,10,15,30,60,120,300,600,900,1800,3600],step=steps.find(x=>x*pps>=80)||3600,ticks=[],dots=[];
    // Long recordings make hundreds of thousands of pixels of timeline; only the ticks around the visible window exist in the DOM.
    const scr=s.scr||{sx:0,cw:3000},vis0=Math.max(0,(scr.sx-scr.cw-HW)/pps),vis1=Math.min(total,(scr.sx+2*scr.cw)/pps);
    for(let x=Math.floor(vis0/step)*step;x<=vis1;x+=step){ticks.push({left:x*pps+'px',label:x===0?'0':fmtS(x)});for(let j=1;j<5;j++)dots.push({left:(x+step*j/5)*pps+'px'})}
    const Bk=(type,o)=>({hasLabel:!!o.label&&type!=='slider',sliderLabel:o.label||'',isSlider:type==='slider',isSeg:type==='seg',isSwatches:type==='sw',isTiles:type==='tiles',isSelect:type==='select',isText:type==='text',isButton:type==='button',isDrop:type==='drop',isNote:type==='note',isRows:type==='rows',...o});
    const TI=o=>({ar:'16 / 9',bgc:'var(--bg-hover)',img:'none',hasImg:false,filter:'none',tf:'none',ring:'none',hasSample:false,hasGlyph:false,hasBadge:false,hasRemove:false,onClick:()=>{},onDragStart:e=>e.preventDefault(),onMove:()=>{},onLeave:()=>{},label:'',...o});
    const sc=clips.find(c=>c.id===s.sel[0]),scKind=sc?this.kindOf(sc):null,scM=sc?this.md(sc.mediaId):null;
    const fr=(scM&&scM.frames&&scM.frames[0])||((media.find(m=>m.frames&&m.frames[0])||{}).frames||[])[0];
    const thumb=fr?'url('+fr+')':'linear-gradient(135deg,var(--purple-dim),var(--blue-dim))';
    const fxTiles=EFFECTS.map(([id,label,css,z])=>TI({label,img:thumb,hasImg:id!=='none',filter:css||'none',tf:z?'scale('+z+')':'none',hasGlyph:id==='none',glyph:'⌀',ring:sc&&(sc.effect||'none')===id?RING:'none',onClick:()=>this.applyEffect(id)}));
    const trTiles=TRANS.map(([id,label,g])=>TI({label,hasGlyph:true,glyph:g,ring:sc&&(sc.trans||'none')===id?RING:'none',onClick:()=>this.applyTrans(id)}));
    const outTiles=OUTROS.map(([id,label,g])=>TI({label,hasGlyph:true,glyph:g,ring:sc&&(sc.transOut||'none')===id?RING:'none',onClick:()=>this.applyOutro(id)}));
    const flTiles=FILTERS.map(([id,label,v])=>TI({label,img:thumb,hasImg:true,filter:fcss(v),ring:sc&&sc.exp===v.exp&&sc.con===v.con&&sc.sat===v.sat&&(sc.temp||0)===v.temp?RING:'none',onClick:()=>this.applyFilter(v)}));
    const txTiles=TEXTP.map(p=>TI({label:p.name,hasSample:true,sample:p.text,font:fontCss(p.font),weight:String(p.weight||800),color:p.color,stroke:p.outline?'1px '+p.outlineColor:'0',sbg:p.bg||'transparent',bgc:'var(--bg)',onClick:()=>this.addText(p),onDragStart:e=>{e.dataTransfer.setData('text/plain','text:'+p.id);e.dataTransfer.effectAllowed='copy'}}));
    const mdTiles=media.map(m=>{const hov=s.hoverTile||{},frames=m.frames||[],hovering=hov.id===m.id&&frames.length>0,f0=hovering?frames[clamp(hov.fi,0,frames.length-1)]:frames[0],failed=m.ingest_status==='failed',pending=m.source_kind==='linked'&&!failed&&m.ingest_status!=='ready',stage=m.ingest_stage||'queued',progress=Math.round(clamp(Number(m.ingest_progress)||0,0,1)*100),statusText=failed?'Import failed: '+(m.ingest_error||'Media processing failed.')+' · click to retry':pending?'Processing · '+stage+' · '+progress+'%':'',picked=s.pickedMedia===m.id;return TI({hasStatus:!!statusText,statusText,statusColor:failed?BAD:'var(--muted)',label:m.name,img:f0?'url('+f0+')':(m.wave?'url('+m.wave+')':'none'),hasImg:!!(f0||m.wave),hasGlyph:!f0&&!m.wave,glyph:m.kind==='audio'?'♪':'▶',bgc:m.kind==='audio'?'var(--purple-dim)':IMK.hue(m.hue,true),hasBadge:true,badge:failed?'Failed':pending?'Processing':hovering?tc(hov.fi/frames.length*(m.duration||0)):fmtS(m.duration),hasRemove:true,ring:picked?RING:'none',
      onRemove:e=>{e.stopPropagation();this.removeMedia(m)},onClick:()=>failed?this.retryIngest(m):this.setState({pickedMedia:picked?null:m.id}),onDragStart:e=>{e.dataTransfer.setData('text/plain','media:'+m.id);e.dataTransfer.effectAllowed='copy'},
      onMove:e=>{if(!frames.length||m.kind==='audio')return;const r=e.currentTarget.getBoundingClientRect(),fi=clamp(Math.floor((e.clientX-r.left)/Math.max(1,r.width)*frames.length),0,frames.length-1);if(hov.id!==m.id||hov.fi!==fi)this.setState({hoverTile:{id:m.id,fi}})},onLeave:()=>{if(hov.id===m.id)this.setState({hoverTile:null})}})});
    const lt=s.lTab||'media',canFx=sc&&scKind!=='audio';
    const seqL=this.seqList(),curQ=seqL.find(q=>q.id===s.seqCur)||seqL[0]||{},curGp=curQ.vMode==='gameplay',seqBk={...Bk('note',{text:''}),isNote:false,isSeqs:true,count:String(seqL.length),
      open:!!s.seqMenu,toggle:e=>{const r=e&&e.currentTarget&&e.currentTarget.getBoundingClientRect?e.currentTarget.getBoundingClientRect():{left:16,bottom:120,width:320};this.setState({seqMenu:!s.seqMenu,seqMenuAt:{x:Math.round(r.left),y:Math.round(r.bottom+4),w:Math.round(Math.max(r.width,340))},menuOpen:false,histOpen:false})},
      menuLeft:((s.seqMenuAt||{}).x||16)+'px',menuTop:((s.seqMenuAt||{}).y||120)+'px',menuWidth:((s.seqMenuAt||{}).w||340)+'px',close:()=>this.setState({seqMenu:false}),
      curName:curQ.name||'Video',curTag:curGp?'Gameplay':'Trailer',curTagColor:curGp?'var(--green)':'var(--accent)',curDot:curGp?'var(--green)':'var(--accent)',curLen:fmtS((curQ.clips||[]).reduce((a,c)=>Math.max(a,cend(c)),0)),curBorder:s.seqMenu?'var(--accent)':'var(--border)',
      addTrailer:()=>{this.setState({seqMenu:false});this.openAutoTrailer({kind:'trailer',newSeq:true})},addGameplay:()=>{this.setState({seqMenu:false});this.openAutoTrailer({kind:'gameplay_video',newSeq:true})},
      items:seqL.map(q=>{const cur=q.id===s.seqCur,d=(q.clips||[]).reduce((a,c)=>Math.max(a,cend(c)),0);return{name:q.name,len:fmtS(d),weight:cur?'700':'500',bg:cur?'var(--bg-hover)':'transparent',border:cur?'var(--blue)':'var(--border)',dot:q.vMode==='gameplay'?'var(--green)':'var(--accent)',
        onOpen:()=>{this.setState({seqMenu:false});this.switchSeq(q.id)},stop:e=>e.stopPropagation(),onRename:e=>this.renameSeq(q.id,e.target.value),canDel:seqL.length>1,onDel:e=>{e.stopPropagation();this.delSeq(q.id)},
        tags:[['trailer','Trailer'],['gameplay','Gameplay']].map(([k,l])=>{const on=q.vMode===k;return{label:l,title:'Tag as '+l.toLowerCase(),bg:on?(k==='gameplay'?'var(--green-dim)':'var(--accent)'):'transparent',color:on?'var(--fg-inverse)':'var(--muted)',onClick:e=>{e.stopPropagation();this.tagSeq(q.id,k)}}})}})};
    const LB={media:[seqBk,Bk('drop',{text:'Import media',sub:'Drop several clips, music or stills — or click to browse',onFiles:this.onMediaFiles,onPick:this.onPickMedia,onDrop:this.onBinDrop}),...(s.importing?[Bk('note',{text:'Indexing '+s.importing+' file'+(s.importing===1?'':'s')+' · frames + waveform…'})]:[]),...(media.length?[Bk('tiles',{min:'104px',items:mdTiles}),Bk('note',{text:'Hover to scrub · drag onto a track, or onto the empty row above for a new track. Nothing is placed by clicking.'})]:[Bk('button',{text:'+ Add your own footage',onClick:this.onPickMedia})])],
      text:[Bk('note',{text:'Click to add at the playhead, or drag onto a track. Edit the words in the Text panel on the right.'}),Bk('tiles',{min:'104px',items:txTiles})],
      effects:[Bk('note',{text:canFx?'Applies to the selected clip.':'Select a video, image or text clip to apply an effect.'}),Bk('tiles',{min:'72px',items:fxTiles})],
      transitions:[Bk('note',{text:canFx?'Plays at the start of the selected clip.':'Select a clip, or click ⇄ where two clips meet.'}),Bk('tiles',{min:'72px',items:trTiles})],
      filters:[Bk('note',{text:canFx?'One-click color looks for the selected clip.':'Select a video or image clip to apply a look.'}),Bk('tiles',{min:'72px',items:flTiles})]};
    const narrow=typeof window!=='undefined'&&window.innerWidth<1200,rShow=!!(s.rOpen&&sc),lShow=!!s.lOpen&&!(narrow&&rShow),leftRail=LT.map(([k,g,l])=>({glyph:g,label:l,onClick:()=>this.setState(st=>{const open=st.lTab===k&&lShow?false:true;return{lTab:k,lOpen:open,...(open&&narrow?{rOpen:false}:{})}}),bg:lShow&&lt===k?ACC:'transparent',color:lShow&&lt===k?'var(--fg-inverse)':'var(--fg-dim)'}));
    const GR={exp:'linear-gradient(90deg,var(--bg-hover),var(--fg))',con:'linear-gradient(90deg,var(--fg-dim),var(--fg))',sat:'linear-gradient(90deg,var(--blue),var(--green))',temp:'linear-gradient(90deg,var(--amber),var(--blue),var(--amber))'};
    let rightBlocks=[],rTabs=[],rightTitle='Properties';
    if(sc){const S=(label,key,min,max,stp,mult,unit,def,track)=>{const v=sc[key]!=null?sc[key]:def;return Bk('slider',{label,value:+(v*mult).toFixed(2),val:(Math.round(v*mult*10)/10)+unit,min,max,step:stp,track:track||'var(--border-light)',onChange:e=>this.setClip(sc.id,{[key]:+e.target.value/mult}),onReset:()=>this.setClip(sc.id,{[key]:def})})};
      const SG=(label,opts,cur,fn)=>Bk('seg',{label,opts:seg(opts,cur,fn)});
      const swatch=(label,key,list,none)=>Bk('sw',{label,items:[...(none?[{c:'transparent',glyph:'⌀',label:'None',ring:!sc[key]?RING:'none',onClick:()=>this.setClip(sc.id,{[key]:null})}]:[]),...list.map(c=>({c,glyph:'',label:c,ring:sc[key]===c?RING:'none',onClick:()=>this.setClip(sc.id,{[key]:c})}))]});
      const P={adjust:['Adjust colors',[S('Exposure','exp',50,150,1,100,'%',1,GR.exp),S('Contrast','con',50,150,1,100,'%',1,GR.con),S('Saturation','sat',0,200,1,100,'%',1,GR.sat),S('Temperature','temp',-100,100,1,1,'',0,GR.temp),
          Bk('slider',{label:'Transparency',value:Math.round((1-sc.opacity)*100),val:Math.round((1-sc.opacity)*100)+'%',min:0,max:100,step:1,track:'var(--border-light)',onChange:e=>this.setClip(sc.id,{opacity:1-e.target.value/100}),onReset:()=>this.setClip(sc.id,{opacity:1})}),
          Bk('select',{label:'Blend mode',value:sc.blend||'source-over',onChange:e=>this.setClip(sc.id,{blend:e.target.value}),options:BLENDS.map(([v,l])=>({v,label:l}))}),Bk('button',{text:'↺  Reset',onClick:()=>this.setClip(sc.id,{exp:1,con:1,sat:1,temp:0,opacity:1,blend:'source-over'})})]],
        effects:['Effects',[Bk('tiles',{min:'68px',items:fxTiles})]],
        fade:['Fade',[S('Fade in','fadeIn',0,3,.1,1,'s',0),S('Fade out','fadeOut',0,3,.1,1,'s',0),Bk('note',{text:'Fades ramp opacity and audio together.'})]],
        transition:['Transition',[SG('Edge',[['in','In · how it starts'],['out','Out · how it ends']],s.trEdge==='out'?'out':'in',k=>this.setState({trEdge:k})),
          ...(s.trEdge==='out'?[Bk('tiles',{min:'68px',items:outTiles}),S('Outro length','transOutDur',.1,3,.05,1,'s',.5),Bk('note',{text:'How this clip leaves over its last seconds. Use it on the last shot for the ending, or before a gap.'})]
            :[Bk('tiles',{min:'68px',items:trTiles}),S('Blend length','transDur',.1,2,.05,1,'s',.5),Bk('note',{text:'Blends from the clip before. On the first clip it is the intro, from black. A longer blend mixes the two shots for longer.'})])]],
        speed:['Speed',[S('Speed','speed',25,400,5,100,'%',1),SG('Presets',[[.5,'0.5×'],[1,'1×'],[1.5,'1.5×'],[2,'2×'],[4,'4×']],sc.speed,k=>this.setClip(sc.id,{speed:k})),Bk('note',{text:'Clip length on timeline: '+clen(sc).toFixed(2)+'s'})]],
        audio:['Audio',[S('Volume','volume',0,100,1,100,'%',1),SG('Mute',[[false,'Off'],[true,'On']],!!sc.muted,k=>this.setClip(sc.id,{muted:k})),S('Fade in','fadeIn',0,3,.1,1,'s',0),S('Fade out','fadeOut',0,3,.1,1,'s',0)]],
        transform:['Transform',[S('Scale','scale',25,300,1,100,'%',1),S('Position X','x',-50,50,.5,1,'%',0),S('Position Y','y',-50,50,.5,1,'%',0),S('Rotation','rot',-180,180,1,1,'°',0),...(scKind==='text'?[]:[SG('Fit',[['contain','Fit'],['cover','Fill']],sc.fit||'contain',k=>this.setClip(sc.id,{fit:k})),SG('Flip',[[false,'Normal'],[true,'Mirrored']],!!sc.flip,k=>this.setClip(sc.id,{flip:k}))]),Bk('button',{text:'↺  Reset transform',onClick:()=>this.setClip(sc.id,{scale:1,x:0,y:0,rot:0,flip:false})})]],
        text:['Text',[Bk('text',{label:'Content',value:sc.text||'',onChange:e=>this.setClip(sc.id,{text:e.target.value})}),SG('Font',FONTS,sc.font||'Geist',k=>this.setClip(sc.id,{font:k})),S('Size','size',16,220,1,1,'px',56),swatch('Color','color',COLORS,false),S('Outline','outline',0,16,1,1,'px',0),swatch('Outline color','outlineColor',COLORS,false),swatch('Background','bg',['color-mix(in srgb, var(--bg) 75%, transparent)',...COLORS],true),SG('Align',[['left','Left'],['center','Center'],['right','Right']],sc.align||'center',k=>this.setClip(sc.id,{align:k})),S('Vertical position','ty',5,95,1,100,'%',.5),SG('Glow',[[false,'Off'],[true,'On']],!!sc.glow,k=>this.setClip(sc.id,{glow:k}))]]};
      rTabs=scKind==='text'?['text','effects','fade','transition','transform','adjust']:scKind==='audio'?['audio','speed','fade']:scKind==='image'?['adjust','effects','fade','transition','transform']:['adjust','effects','fade','transition','speed','audio','transform'];
      const cur=rTabs.includes(s.rTab)?s.rTab:rTabs[0];rightTitle=P[cur][0];rightBlocks=P[cur][1];
      var rightRail=rTabs.map(k=>({glyph:RT[k][0],label:RT[k][1],onClick:()=>this.setState({rTab:k,rOpen:true}),bg:s.rOpen&&cur===k?ACC:'transparent',color:s.rOpen&&cur===k?'var(--fg-inverse)':'var(--fg-dim)'}))}
    else{rightTitle='Project';rightBlocks=[Bk('note',{text:'Click a clip on the timeline to adjust colors, add effects, fades, transitions, speed and more.'}),
      Bk('rows',{items:[['Duration',tc(dur)],['Clips',String(clips.length)],['Media',String(media.length)],['Tracks',String(lanes.length)],['Size',s.aspect||'16:9'],['Mode',isT?'Trailer':'Gameplay']].map(([v,k])=>({k,v}))}),
      Bk('rows',{label:'Shortcuts',items:[['Space','Play / pause'],['J K L','Back · stop · play'],['← →','Frame step (⇧ 1s)'],['↑ ↓','Prev / next edit'],['V  B','Select · blade'],['S','Split'],['⌫  ⇧⌫','Delete · ripple'],['⌘D','Duplicate'],['T','Add title'],['M','Marker'],['I  O','In · out'],['⌘Z','Undo'],['⌘A','Select all'],['Drag empty area','Box select'],['⌘ + scroll','Zoom timeline'],['⌘ + / −','Zoom timeline']].map(([k,v])=>({k,v}))})]}
    const TBn=(label,on,fn,title)=>({label,title,onClick:fn,bg:on?ACC:'var(--bg-hover)',color:on?INK:'var(--muted)'});
    const laneRow=l=>{const mine=clips.filter(c=>c.track===l.id),ks=mine.map(c=>this.kindOf(c)),hh=ks.some(k=>k==='video'||k==='image')||(l.main&&!mine.length)?70:ks.some(k=>k==='audio')?44:36,btns=[];
      const gaps=[];let ge=0;mine.slice().sort((a,b)=>a.start-b.start).forEach((c,i)=>{if((i>0||l.main)&&c.start-ge>.05&&(c.start-ge)*pps>22)gaps.push({left:ge*pps+'px',width:(c.start-ge)*pps+'px',icon:'⌫',onDown:(a=>e=>{e.stopPropagation();this.closeGap(l.id,a,c.start-a)})(ge)});ge=Math.max(ge,cend(c))});
      const sorted=mine.slice().sort((a,b)=>a.start-b.start),joins=[];sorted.forEach((c,i)=>{if(this.kindOf(c)==='audio')return;const pv=sorted[i-1],nx=sorted[i+1],touch=pv&&Math.abs(cend(pv)-c.start)<.05,w=clen(c)*pps,inset=Math.min(12,w/4);
        const pick=edge=>e=>{e.stopPropagation();this.setState({sel:[c.id],lOpen:true,lTab:'transitions',rOpen:true,rTab:'transition',trEdge:edge})};
        // The marker sits inside the clip it belongs to: a clip owns how it comes IN (left edge).
        if((touch||i===0)&&w>=24){const on=c.trans&&c.trans!=='none';joins.push({left:(c.start*pps+inset)+'px',bg:on?ACC:'var(--card)',fg:on?INK:'var(--fg)',glyph:touch?'⇄':'▶',title:touch?'Transition into this clip':'Intro: how the video starts',onDown:pick('in')})}
        // Only the last clip on the track gets an outro marker, at its end.
        if(!nx&&w>=48){const on=c.transOut&&c.transOut!=='none';joins.push({left:(cend(c)*pps-inset)+'px',bg:on?ACC:'var(--card)',fg:on?INK:'var(--fg)',glyph:'■',title:'Outro: how the video ends',onDown:pick('out')})}});
      return{id:l.id,h:hh+'px',pad:'3px',bg:'var(--bg-panel)',border:'1px solid transparent',btns,gaps,onDrop:this.laneDrop(l.id),empty:!mine.length,hint:'Drag media or text here',joins,
        clips:mine.map(c=>{const m=this.md(c.mediaId),kind=c.kind||(m&&m.kind)||'video',sel=s.sel.includes(c.id),Ln=clen(c),wpx=Math.max(6,Ln*pps),film=(kind==='video'||kind==='image')&&m&&m.frames&&m.frames.length>0,wave=(kind==='video'||kind==='audio')&&m&&m.wave;
          const n=film?Math.min(80,Math.ceil(wpx/80)):0,tiles=[];const scr=s.scr||{sx:0,cw:3000},cx0=c.start*pps,tv0=scr.sx-scr.cw-HW-cx0,tv1=scr.sx+2*scr.cw-cx0;for(let i=0;i<n;i++){const px=i*80;if(px+80<tv0||px>tv1)continue;const tt=c.in+((px+40)/pps)*c.speed,fi=kind==='image'?0:clamp(Math.floor(tt/m.duration*m.frames.length),0,m.frames.length-1);tiles.push({img:'url('+m.frames[fi]+')',left:px+'px'})}
          const fxn=c.effect&&c.effect!=='none'?(EFFECTS.find(q=>q[0]===c.effect)||[])[1]:'';
          return{cid:c.id,left:c.start*pps+'px',width:wpx+'px',bg:kind==='text'?'var(--purple-dim)':kind==='audio'?'var(--blue-dim)':(m&&m.demo?IMK.hue(m.hue,true):'var(--border-light)'),
            ring:sel?'0 0 0 2px var(--accent)':'inset 0 0 0 1px color-mix(in srgb, var(--fg-inverse) 8%, transparent)',isFilm:film,tiles,hasWave:!!wave,wave:wave?'url('+m.wave+')':'none',waveH:kind==='audio'?'100%':'16px',waveBg:kind==='audio'?'transparent':'color-mix(in srgb, var(--bg) 45%, transparent)',
            waveSize:(m?m.duration/c.speed*pps:0)+'px 100%',wavePos:(m?-(c.in/c.speed)*pps:0)+'px 0',labelH:kind==='audio'?'18px':(kind==='text'?'100%':'22px'),labelBg:kind==='text'?'transparent':'linear-gradient(color-mix(in srgb, var(--bg) 55%, transparent),transparent)',
            icon:kind==='text'?'T':kind==='audio'?'♪':kind==='image'?'▣':'▶',label:kind==='text'?(c.text||'').split('\n')[0]:(m?m.name:'Missing media'),sub:Ln.toFixed(1)+'s'+(c.speed!==1?' · '+Math.round(c.speed*100)+'%':''),hasFx:!!fxn,fx:'✦ '+fxn,sel,
            fadeInW:(c.fadeIn||0)*pps+'px',fadeOutW:(c.fadeOut||0)*pps+'px',flags:m&&m.scenes?m.scenes.filter(q=>q.flag&&q.end>c.in&&q.start<c.out).map(q=>({left:(Math.max(q.start,c.in)-c.in)/c.speed*pps+'px',width:(Math.min(q.end,c.out)-Math.max(q.start,c.in))/c.speed*pps+'px'})):[],
            cursor:s.tool==='blade'?'crosshair':(l.lock?'not-allowed':'grab'),dim:(l.hide||(l.mute&&kind==='audio'))?.45:1,onDown:this.clipDown(c),onTrimL:this.trimDown(c,'l'),onTrimR:this.trimDown(c,'r')}})}};
    const newRow=(id)=>{const has=clips.some(c=>c.track===id);return{id,h:has?'40px':'16px',pad:'2px',bg:has?'color-mix(in srgb, var(--accent) 6%, transparent)':'transparent',border:'1px solid transparent',btns:[],gaps:[],onDrop:this.laneDrop(id),empty:false,hint:'',joins:[],clips:clips.filter(c=>c.track===id).map(c=>({cid:'',left:c.start*pps+'px',width:Math.max(6,clen(c)*pps)+'px',bg:'var(--border-light)',ring:RING,isFilm:false,tiles:[],hasWave:false,labelH:'100%',labelBg:'transparent',icon:'+',label:'New track',sub:'',hasFx:false,sel:false,fadeInW:'0px',fadeOutW:'0px',flags:[],cursor:'grabbing',dim:1}))}};
    const laneRows=[newRow('__top'),...lanes.map(laneRow),newRow('__bottom')];
    const progClips=clips.filter(c=>c.start<B-1e-3&&cend(c)>A+1e-3);
    const usedV=[...new Set(progClips.map(c=>c.mediaId).filter(Boolean))].map(id=>this.md(id)).filter(m=>m&&m.kind==='video');
    const arOk=usedV.length>0&&usedV.every(m=>m.demo||(m.h&&Math.abs(m.w/m.h-16/9)<.02));
    const flaggedN=progClips.reduce((n,c)=>{const m=this.md(c.mediaId);if(!m||!m.scenes)return n;return n+m.scenes.filter(q=>q.flag&&q.end>c.in&&q.start<c.out).length},0);
    const analyzed=usedV.length>0&&usedV.every(m=>m.scenes);
    const chk=(ok,label,detail)=>({bg:ok?OK:BAD,mark:ok?'✓':'!',label,detail});
    const autoChecks=[chk(plen>=15&&plen<=30,'Length 15–30 seconds',plen.toFixed(1)+'s'),chk((s.aspect||'16:9')==='16:9','Project size 16:9',s.aspect||'16:9'),chk(arOk,'16:9 sources',usedV.length?usedV.length+' source'+(usedV.length>1?'s':''):'none')];
    if(isT)autoChecks.push(chk(flaggedN===0,'No GA-flagged moments',analyzed?flaggedN+' flagged by scene analysis':'Manual review · confirm the GA rules below'));
    else{const v1=progClips.filter(c=>c.track===mainId),others=progClips.filter(c=>c.track!==mainId&&this.kindOf(c)!=='audio'),single=v1.length===1&&!others.length&&v1.every(c=>c.speed===1&&(c.trans||'none')==='none'&&!c.fadeIn&&!c.fadeOut&&c.exp===1&&c.con===1&&c.sat===1&&!c.temp&&c.scale===1&&(c.effect||'none')==='none');
      autoChecks.push(chk(single,'Single unedited take',v1.length+' clip'+(v1.length===1?'':'s')+(others.length?' + overlays':'')));autoChecks.push(chk(!!(v1[0]&&v1[0].in<1),'Opens at start of capture (lobby)',v1[0]?tc(v1[0].in):'—'));autoChecks.push(chk(!progClips.some(c=>c.kind==='text'),'No text overlays',''))}
    const list=isT?GA:GP,ga=s.ga||{},confirms=list.map((l,i)=>{const on=!!ga[i];return{label:l,mark:on?'✓':'',bg:on?ACC:'var(--input-bg)',border:on?ACC:'var(--border-light)',onClick:()=>this.setState(st=>({ga:{...st.ga,[i]:!st.ga[i]}}))}});
    const allConf=list.every((l,i)=>ga[i]),autoOk=autoChecks.every(c=>c.bg===OK),canExport=!!progClips.length&&(s.exportKind!=='prores'||(autoOk&&allConf))&&!s.rendering,fails=autoChecks.filter(c=>c.bg!==OK).length;
    const done=ex[s.vMode];
    const ek=s.exportKind||'prores',DELIV={'16:9':'1920×1080','9:16':'1080×1920','1:1':'1080×1080','4:5':'1080×1350'},resLabel=this.resDims(this.exportRes()).join('×'),specRows=(ek==='mp4'?[['File type','MP4'],['Codec','H.264 + AAC'],['Resolution',resLabel],['Frame rate','Native source'],['Audio','AAC stereo · −14 LUFS'],['Use','Share anywhere · not the Discover master']]:ek==='webm'?[['File type','WebM'],['Codec','VP9 + Opus'],['Resolution',resLabel],['Use','Review copy']]:[['Length','15–30 s'],['File type','MOV'],['Codec','ProRes 422 HQ'],['Resolution',resLabel],['Frame rate','Native source'],['Audio','Uncompressed stereo'],['Use','Epic Discover trailer / gameplay master']]).map(([k,vv])=>({k,v:vv}));
    const TL=(glyph,label,fn,title,on)=>({glyph,label,onClick:fn,title,bg:on?ACC:'transparent',color:on?'var(--fg-inverse)':'var(--fg-dim)'});
    const [cvW,cvH]=ASPECTS[s.aspect||'16:9']||ASPECTS['16:9'];
    const IMG=[['Landscape · art + logo','1920×1080','landLogo'],['Landscape · art only','1920×1080','landArt'],['Portrait · art + logo','1440×1920','portLogo'],['Portrait · art only','1440×1920','portArt'],['Island name logo','1440×608 PNG','logo']];
    const req=[...(hasB?['A','B'].flatMap(k=>IMG.map(([l,sp,key])=>[l+' · '+k,sp,!!outOf(k)[key],'thumbs',k])):IMG.map(([l,sp,key])=>[l,sp,!!o[key],'thumbs'])),['Gameplay video','MOV · ProRes',!!ex.gameplay,'video']];
    let subRows=[...req.map(([l,sp,ok,t,vk])=>({label:l,spec:sp,sub:ok?'Ready':'Required',bg:ok?OK:'var(--border-light)',mark:ok?'✓':'',action:ok?'View':'Create',onGo:()=>{this.setState({tab:t});if(vk)this.switchVariant(vk);if(l==='Gameplay video')this.setMode('gameplay')}})),
      {label:'Trailer video',spec:'MOV · ProRes',sub:ex.trailer?'Ready · GA-checked':"Optional · needed for Hero carousel & Epic's Picks",bg:ex.trailer?OK:'var(--border-light)',mark:ex.trailer?'✓':'',action:ex.trailer?'View':'Create',onGo:()=>{this.setState({tab:'video'});this.setMode('trailer')}},
      ...(hasB?['A','B']:['']).map(k=>{const lo=(k?outOf(k):o).lobby;return{label:'Lobby background'+(k?' · '+k:''),spec:'2048×1024 · ≤10 MB',sub:lo?'Ready':'Recommended',bg:lo?OK:'var(--border-light)',mark:lo?'✓':'',action:lo?'View':'Create',onGo:()=>{this.setState({tab:'thumbs'});if(k)this.switchVariant(k)}}}),
      ...(hasB?[]:[{label:'A/B variant B',spec:'All thumbnail sizes',sub:hasB?'Ready to test':'Optional · test a second look',bg:hasB?OK:'var(--border-light)',mark:hasB?'✓':'',action:hasB?'View':'Create',onGo:()=>{this.setState({tab:'thumbs'});if(!hasB)this.switchVariant('B')}}])];
    // Submission readiness comes only from inspected backend artwork/video artifacts.
    if(s.submission?.items){
      const labels={landLogo:'Landscape · art & logo',landArt:'Landscape · art only',portLogo:'Portrait · art & logo',portArt:'Portrait · art only',logo:'Island name logo',lobby:'Lobby background',gameplay:'Gameplay video',trailer:'Trailer video'};
      subRows=s.submission.items.map(row=>({label:(labels[row.key]||row.key)+(hasB&&row.variant?' · '+row.variant:''),spec:row.kind==='video'?'MOV · ProRes':row.asset?row.asset.width+'×'+row.asset.height:row.key==='logo'?'1440×608':row.key==='lobby'?'2048×1024':row.key.startsWith('land')?'1920×1080':'1440×1920',sub:row.ready?'Ready · verified':row.required?'Required':'Optional',bg:row.ready?OK:'var(--border-light)',mark:row.ready?'✓':'',action:row.ready?'View':'Create',onGo:async()=>{this.setState({tab:row.kind==='video'?'video':'thumbs'});if(row.variant)await this.switchVariant(row.variant);if(row.kind==='video')this.setMode(row.key)}}));
    }else subRows=subRows.map(row=>({...row,sub:'Verification pending',bg:'var(--border-light)',mark:'',action:'Create'}));
    const rt=s.rightTab||'inspect';
    return{
      ...this.atView(),
      hasConfirmation:!!s.confirmation,confirmation:s.confirmation||'',acceptConfirmation:()=>this.answerConfirmation(true),cancelConfirmation:()=>this.answerConfirmation(false),hasPanelError:!!s.panelError,panelError:s.panelError||'',dismissPanelError:()=>this.setState({panelError:''}),hasProject:hasP,noProject:!hasP,projName:s.projName||'',onRename:e=>this.setState({projName:e.target.value}),isHome:tab==='home',
      menuOpen:!!s.menuOpen,toggleMenu:()=>this.setState({menuOpen:!s.menuOpen,histOpen:false,seqMenu:false}),closeMenu:()=>this.setState({menuOpen:false}),goHome:()=>this.setState({tab:'home',menuOpen:false}),
      newProject:()=>this.newProject(),newSample:()=>this.newProject(true),saveState:s.saveState||'',saveNow:()=>{clearTimeout(this.st);this.commitHistory();return this.save(true)},...this.histVals(s),saveLabel:s.saveState==='Saving…'?'Saving…':s.saveState==='Unsaved'?'Save':s.saveState==='Save failed'?'Retry save':'Saved',saveDot:s.saveState==='Unsaved'?ACC:s.saveState==='Save failed'?BAD:OK,
      projCountLabel:(s.projects||[]).length?(s.projects.length+' project'+(s.projects.length===1?'':'s')):'Projects',noProjects:!(s.projects||[]).length,
      projList:(s.projects||[]).map(p=>{const t=p.thumbs||{},v=p.video||{},pe=v.exports||{},sm=p.summary||{};const verified=sm.previews??Object.values(t.out||{}).filter(Boolean).length,media=sm.media??(Array.isArray(v.media)?v.media.length:0),videos=sm.videos??(Array.isArray(v.seqs)?v.seqs.length:0);const bits=[verified?verified+' artwork previews':(sm.art??t.src)?'Source art':'No art'];if(videos)bits.push(videos+' video'+(videos===1?'':'s'));if(media)bits.push(media+' file'+(media===1?'':'s'));if(pe.trailer)bits.push('trailer');if(pe.gameplay)bits.push('gameplay');
        return{name:p.name,meta:bits.join(' · ')+' · '+ago(p.updated),preview:p.preview||'',hasPreview:!!p.preview,noPreview:!p.preview,current:p.id===s.pid,bg:p.id===s.pid?'var(--blue-dim)':'transparent',onOpen:()=>this.openProject(p),onDup:this.dupProject(p),onDelete:this.delProject(p)}}),
      tabs,daysLeft:days>0?days+' day'+(days===1?'':'s')+' left':'now required',isThumbs:tab==='thumbs',isVideo:tab==='video',isSubmit:tab==='submit',isRules:tab==='rules',
      prevent:this.prevent,noSrc:!s.src,hasSrc:!!s.src,src:s.src||'',srcName:s.srcName,srcDims:s.srcW+'×'+s.srcH,onSrcFile:this.onSrcFile,onSrcDrop:this.onSrcDrop,loadSample:this.loadSample,clearSrc:this.clearSrc,
      boxWrap:this.boxWrap,onWrapDown:this.onWrapDown,onBoxDown:this.onBoxDown,onHandleDown:this.onHandleDown,
      boxL:s.box.x*100+'%',boxT:s.box.y*100+'%',boxW:s.box.w*100+'%',boxH:s.box.h*100+'%',
      keyBg:s.keyBg,keyTrack:s.keyBg?ACC:'var(--border-light)',keyKnob:s.keyBg?'16px':'2px',toggleKey:()=>this.setState({keyBg:!s.keyBg},this.queue),
      threshold:s.threshold,onThreshold:e=>this.setState({threshold:+e.target.value},this.queue),
      onOwnLogo:this.onOwnLogo,onOwnArt:this.onOwnArt,ownLogoLabel:s.ownLogo?'Logo PNG ✓':'Have a logo PNG?',ownArtLabel:s.ownArt?'Art-only ✓':'Have clean art?',hasOverrides:!!(s.ownLogo||s.ownArt),clearOverrides:this.clearOverrides,
      posOpts:seg([['top','Logo on top'],['bottom','Logo on bottom']],s.logoPos,k=>this.setState({logoPos:k},this.queue)),
      logoScaleL:s.logoScaleL,logoScaleP:s.logoScaleP,onScaleL:e=>this.setState({logoScaleL:+e.target.value},this.queue),onScaleP:e=>this.setState({logoScaleP:+e.target.value},this.queue),
      adjGroups,resetAdj:this.resetAdj,
      outStatus:s.artworkError?'Artwork unavailable: '+s.artworkError:!s.src&&!(s.ownArt&&s.ownLogo)?'Upload a source, or your own artwork and logo, to generate 6 assets':s.busy?'Rendering…':thumbsReady+'/6 assets · rendered locally',
      safe:s.safe,safeTrack:s.safe?ACC:'var(--border-light)',safeKnob:s.safe?'16px':'2px',toggleSafe:()=>this.setState({safe:!s.safe}),downloadAll:this.downloadAll,noOut:!has,
      variantOpts:['A','B'].map(k=>({label:k==='B'&&!hasB?'+ Variant B':'Variant '+k,title:k==='B'&&!hasB?'Create variant B from A':'Edit variant '+k,onClick:()=>this.switchVariant(k),bg:vCur===k?ACC:'transparent',color:vCur===k?INK:'var(--fg-dim)'})),hasB,removeB:this.removeB,abCards,abDiffs:abDiffs.map(t=>({t})),
      dlAllLabel:'Download all 6'+(hasB?' · '+vCur:''),downloadAB:async()=>{for(const k of ['A','B'])await IMK.artwork.download(this,k)},logoSize:fmtB(sizes.logo),
      lobby:card('LB','lobby','Custom lobby background','lobby_background_2048x1024.jpg',s.lobbyLogo),lobbyTrack:s.lobbyLogo?ACC:'var(--border-light)',lobbyKnob:s.lobbyLogo?'14px':'2px',toggleLobbyLogo:()=>this.setState({lobbyLogo:!s.lobbyLogo},this.queue),
      specTable:[['Landscape · art + logo','1920×1080','16:9','PNG / JPG','5 MB',o.landLogo],['Landscape · art only','1920×1080','16:9','PNG / JPG','5 MB',o.landArt],['Portrait · art + logo','1440×1920','3:4','PNG / JPG','5 MB',o.portLogo],['Portrait · art only','1440×1920','3:4','PNG / JPG','5 MB',o.portArt],['Island name logo','1440×608','2.37:1','Transparent PNG','—',o.logo],['Lobby background','2048×1024','2:1','PNG / JPG','10 MB',o.lobby],['Trailer · gameplay','16:9','16:9','MOV · ProRes','15–30 s',null]].map(([a,sz,r,f,m,ok])=>({a,s:sz,r,f,m,dot:ok?OK:'var(--border-light)'})),
      policyItems:POLICY.map((l,i)=>{const on=!!pol[i];return{label:l,mark:on?'✓':'',bg:on?ACC:'var(--input-bg)',border:on?ACC:'var(--border-light)',onClick:()=>this.setState(st=>({policy:{...(st.policy||{}),[i]:!(st.policy||{})[i]}}))}}),policyStatus:polN+'/'+POLICY.length+' confirmed',policyColor:polOk?OK:MUTED,
      landCards:[card('L','landLogo','With art & logo','landscape_art-logo_1920x1080.jpg',true),card('L','landArt','Art only','landscape_art-only_1920x1080.jpg',false)],
      portCards:[card('P','portLogo','With art & logo','portrait_art-logo_1440x1920.jpg',true),card('P','portArt','Art only','portrait_art-only_1440x1920.jpg',false)],
      hasLogo:!!o.logo,noLogo:!o.logo,logoImg:o.logo||'',downloadLogo:async e=>{e.preventDefault();await IMK.artwork.download(this,undefined,'logo')},
      // video
      leftRail,lOpen:lShow,leftTitle:{media:'Your media',text:'Text',effects:'Effects',transitions:'Transitions',filters:'Filters'}[lt],leftCount:lt==='media'?String(media.length):'',leftBlocks:LB[lt]||[],closeLeft:()=>this.setState({lOpen:false}),
      rOpen:rShow,rightTitle,rightBlocks,rightRail:sc?rightRail:[],closeRight:()=>this.setState({rOpen:false}),hasSel:!!sc,noSel:!sc,selChip:sc?(scKind==='text'?'T':scKind==='audio'?'♪':'▶')+' '+s.sel.length:'',
      undo:this.undo,redo:this.redo,aspectOpts:seg([['16:9','16:9'],['9:16','9:16'],['1:1','1:1'],['4:5','4:5']],s.aspect||'16:9',k=>this.setState({aspect:k})),
      seqName:(seqL.find(q=>q.id===s.seqCur)||{}).name||'',modeOpts:seg([['trailer','Trailer'],['gameplay','Gameplay']],s.vMode,k=>this.tagSeq(s.seqCur,k)),target:s.target,onTarget:this.onTarget,
      checksDot:fails?BAD:(allConf?OK:ACC),checksLabel:fails?fails+' issue'+(fails>1?'s':''):(allConf?'Ready':'Confirm rules'),exportOpen:!!s.exportOpen,openExport:()=>{this.setState({exportOpen:true});this.loadExportFolder()},closeExport:()=>this.setState({exportOpen:false}),stop:e=>e.stopPropagation(),
      viewerRef:this.viewerRef,canvasRef:this.canvasRef,cvW:String(cvW),cvH:String(cvH),fullscreen:this.fullscreen,hasToast:!!s.toast,toast:s.toast||'',
      analyzing:s.analyzing,aStageLabel:s.aStage||'Analyzing',aProgPct:s.aProg+'%',recording:!!s.recording,recPct:(s.recProg||0)+'%',recPctLabel:Math.round(s.recProg||0)+'%',
      tlTools:[TL('✦','Generate video',()=>this.openAutoTrailer(),'Plan and create a trailer or gameplay video from your footage'),TL('✂','',this.split,'Split at playhead (S)'),TL('⌫','',()=>this.del(s.ripple),'Delete (⌫)'),TL('⧉','',this.dup,'Duplicate (⌘D)'),TL('◆','',this.addMarker,'Add marker (M)'),TL('[','In',this.setIn,'Set in point (I)',s.inPt!=null),TL(']','Out',this.setOut,'Set out point (O)',s.outPt!=null),...((s.inPt!=null||s.outPt!=null||(s.markers||[]).length)?[TL('×','Clear',()=>this.setState({inPt:null,outPt:null,markers:[]}),'Clear in/out and markers')]:[])],
      tlToggles:[TL('↖','',()=>this.setState({tool:'select'}),'Select tool (V)',s.tool==='select'),TL('⌇','',()=>this.setState({tool:'blade'}),'Blade tool (B)',s.tool==='blade'),TL('⊹','Snap',()=>this.setState({snap:!s.snap}),'Snapping (N)',s.snap),TL('⇤','Ripple',()=>this.setState({ripple:!s.ripple}),'Ripple edits close gaps',s.ripple),TL('⧉','Float',this.toggleFloat,'Float the preview and give the timeline the full height',!!s.float)],
      transport:[{label:'|◀',title:'Previous edit (↑)',onClick:this.prevEdit},{label:'↺',title:'Back 5s',onClick:()=>this.seek(this.tNow-5)},{label:s.playing?'❚❚':'▶',title:'Play / pause (Space)',onClick:this.togglePlay,primary:true},{label:'↻',title:'Forward 5s',onClick:()=>this.seek(this.tNow+5)},{label:'▶|',title:'Next edit (↓)',onClick:this.nextEdit}].map(b=>({...b,bg:b.primary?'var(--fg)':'transparent',color:b.primary?'var(--bg)':'var(--fg-dim)',w:b.primary?'34px':'28px'})),
      tcNow:tc(s.t),tcDur:tc(dur),pps,onZoom:e=>this.setZoom(+e.target.value),zoomIn:()=>this.setZoom(pps*1.25),zoomOut:()=>this.setZoom(pps/1.25),zoomFit:this.zoomFit,
      tlRef:this.tlRef,tlWidth:(HW+total*pps)+'px',onRulerDown:this.rulerDown,onLaneDown:this.laneDown,onTlMove:this.onTlMove,onTlLeave:this.onTlLeave,ticks,dots,
      markerList:(s.markers||[]).map(m=>({left:m*pps+'px'})),inOutBand:(s.inPt!=null||s.outPt!=null)?[{left:A*pps+'px',width:Math.max(0,plen*pps)+'px'}]:[],
      playheadX:s.t*pps+'px',playheadLineX:(HW+s.t*pps)+'px',phLabel:s.t.toFixed(2)+'s',hasHover:s.hoverT!=null,hoverX:(s.hoverT||0)*pps+'px',hoverLineX:(HW+(s.hoverT||0)*pps)+'px',hoverLabel:tc(s.hoverT||0),
      mainRef:this.mainRef,notFloat:!s.float,isFloat:!!s.float,tlFlex:s.float?'1 1 auto':'0 0 '+(s.tlH||this.defTlH())+'px',onSplitDown:this.onSplitDown,
      fwL:((s.fw||{}).x||24)+'px',fwT:((s.fw||{}).y||24)+'px',fwW:((s.fw||{}).w||400)+'px',cvAR:cvW+' / '+cvH,playGlyph:s.playing?'❚❚':'▶',dockPreview:this.dockPreview,onFwDrag:this.onFwDrag,onFwResize:this.onFwResize,
      onTlDown:this.onTlDown,hasMarq:!!s.marq,mqL:(s.marq||{}).l+'px',mqT:(s.marq||{}).t+'px',mqW:(s.marq||{}).w+'px',mqH:(s.marq||{}).h+'px',
      hasHScroll:!!(s.scr&&s.scr.sw>s.scr.cw+2),thumbL:(s.scr?s.scr.sx/s.scr.sw*100:0)+'%',thumbW:(s.scr?s.scr.cw/s.scr.sw*100:100)+'%',onThumbDown:this.onThumbDown,onTrackDown:this.onTrackDown,
      hasSnap:s.snapX!=null,snapLineX:(HW+(s.snapX||0)*pps)+'px',laneRows,
      autoChecks,confirms,confirmTitle:isT?'Confirm GA rules':'Confirm gameplay rules',checksTitle:(isT?'Trailer':'Gameplay video')+' checks',
      modeBlurb:isT?"15–30s, General Audience-safe to qualify for the Hero carousel and Epic's Picks.":'One unedited take of real gameplay with UI. No cuts, overlays or outside audio.',
      rangeLabel:tc(A)+' → '+tc(B)+'  ('+plen.toFixed(1)+'s)',recordWebM:this.recordWebM,cantRecord:!clips.length||!!s.recording,recLabel:s.recording?'Recording… '+Math.round(s.recProg||0)+'%':'Render WebM preview',
      hasRec:!!s.recUrl,recUrl:s.recUrl||'',recFile:(isT?'trailer':'gameplay')+'_preview.webm',
      specRows,outFile:this.outFile(),
      formatOpts:seg([['prores','ProRes MOV'],['mp4','MP4'],['webm','WebM']],ek,k=>{if(!this.state.rendering)this.setState({exportKind:k})}),
      resOpts:seg(RESOLUTIONS,this.exportRes(),k=>{if(!this.state.rendering)this.setState({exportRes:k})}),
      formatNote:ek==='prores'?'Epic Discover master: ProRes 422 HQ, uncompressed audio.':ek==='mp4'?'Plays everywhere: Discord, socials, YouTube, your phone.':'Small review copy for sharing a draft.',
      hasResNote:(ek==='prores'&&this.exportRes()!==1080)||this.exportRes()===2160,resNote:ek==='prores'&&this.exportRes()!==1080?'Epic Discover expects 1920×1080; other sizes are for your own use.':'4K takes about four times as long as 1080p to render and verify.',cmd:this.buildCmd(),copyCmd:this.copyCmd,copyLabel:s.copied?'Copied':'Copy',showCmd:!!s.showCmd,toggleCmd:()=>this.setState({showCmd:!s.showCmd}),cmdToggleLabel:s.showCmd?'Hide ffmpeg command':'Show ffmpeg command',
      exportKind:s.exportKind||'prores',selectExportKind:this.selectExportKind,downloadExportLabel:s.renderJob?.kind==='webm'?'Download verified WebM':s.renderJob?.kind==='mp4'?'Download verified MP4':'Download verified MOV',cancelRender:this.cancelRender,canCancelRender:['queued','running'].includes(s.renderJob?.status)&&!s.renderJob?.cancel_requested,renderStatus:s.renderError?s.renderError:s.renderJob?.cancel_requested?'Cancellation requested':({queued:'Waiting to start…',running:'Rendering…',succeeded:'Rendered and verified',failed:'Failed',cancelled:'Cancelled'})[s.renderJob?.status]||'',renderStatusColor:s.renderError?'var(--red)':'var(--muted)',
      exportFolder:s.exportFolder||'Videos\\Island Media Kit',changeExportFolder:this.changeExportFolder,folderEditing:!!s.folderEditing,folderDraft:s.folderDraft??(s.exportFolder||''),onFolderDraft:e=>this.setState({folderDraft:e.target.value}),useFolderDraft:()=>this.setExportFolder(this.state.folderDraft),cancelFolderDraft:()=>this.setState({folderEditing:false}),
      hasSavedPath:!!s.savedPath&&s.savedJob===s.renderJob?.id,savedPath:s.savedPath||'',revealSaved:this.revealSaved,saveAgain:this.saveExportNow,canSaveNow:s.renderJob?.status==='succeeded'&&s.savedJob!==s.renderJob?.id,downloadMaster:this.downloadMaster,hasMaster:s.renderJob?.status==='succeeded'&&!!s.renderJob.outputs?.[0]?.asset_ref,renderVid:this.renderVid,cantExport:!canExport,exportBg:canExport?ACC:'var(--border-light)',exportFg:canExport?INK:'var(--fg-dim)',
      exportLabel:s.rendering?'Rendering '+Math.round(s.rProg)+'%':s.exportKind==='webm'?'Export WebM · '+this.exportRes()+'p':s.exportKind==='mp4'?'Export MP4 · '+this.exportRes()+'p':done?'Rendered ✓ · Re-render MOV · '+this.exportRes()+'p':'Render ProRes MOV · '+this.exportRes()+'p',rendering:s.rendering,rProgPct:s.rProg+'%',
      exportBlocked:!canExport&&!s.rendering&&progClips.length>0,blockReason:!autoOk?'Fix the failing checks on the left first.':'Confirm every rule on the left to enable.',
      readyCount:s.submission?s.submission.ready_count+'/'+s.submission.required_count:'Checking…',subRows
    }}
}

window.IMKComponent=Component;
ReactDOM.createRoot(document.getElementById('imk-root')).render(React.createElement(Component));
