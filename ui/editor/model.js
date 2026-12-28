/* What a clip, a track and a video are: defaults, limits, the lists of effects, transitions, looks and
   titles, and small helpers. Plain top-level names: every editor file and logic.js use them. */
const clamp=(v,a,b)=>Math.max(a,Math.min(b,v));
const QUIET='quiet';  // pause(QUIET): this PC's player only, never the live group's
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
const POLICY=['Suitable for a general audience','No outside IP: third-party logos, brands or trademarks','No photos of real people or identifiable personal info','Accurately represents the actual island experience','No weapon crosshairs over a character’s face or head',
  // Appended, never reordered: projects store their confirmations by position (same list as backend/artwork/spec.py).
  'No guns pointed at the viewer','No guns pointed at a character’s head','No targeted gunfire: no bullet hits on a character, no bullet trails toward a head','No blood of any kind, realistic or not','No sexualized depictions of characters','Nothing that feels like threat, dread or terror, such as grotesque creatures','No realistic violence, crude humor, gambling or strong language'];
const fmtB=b=>!b?'':b>=1048576?(b/1048576).toFixed(2)+' MB':Math.max(1,Math.round(b/1024))+' KB';
const b64=u=>Math.round((u.length-u.indexOf(',')-1)*.75);
const VK=['media','clips','markers','inPt','outPt','vMode','target','ga','exports','lanes','aspect','seqs','seqCur'];
const SK=['clips','markers','inPt','outPt','vMode','target','ga','lanes','aspect'];
const SEQ0=(mode,n)=>({id:Math.random().toString(36).slice(2,9),name:(mode==='gameplay'?'Gameplay ':'Trailer ')+n,clips:[],markers:[],inPt:null,outPt:null,vMode:mode,target:mode==='gameplay'?30:24,ga:{},lanes:[{id:'V1',main:true,hide:false,mute:false,lock:false}],aspect:'16:9'});
const DEF_T=()=>({src:null,srcName:'',srcW:0,srcH:0,box:{x:.2,y:.62,w:.6,h:.26},keyBg:true,threshold:60,ownLogo:null,ownArt:null,logoPos:'bottom',logoScaleL:50,logoScaleP:80,focalL:{x:.5,y:.5},focalP:{x:.5,y:.5},focalLB:{x:.62,y:.5},lobbyLogo:false,adj:{...ADJ0},out:{},crops:{},contrast:{}});
const LANES0=()=>[{id:'V1',main:true,hide:false,mute:false,lock:false}];
const DEF_V=()=>({seqs:[],seqCur:null,media:[],clips:[],markers:[],inPt:null,outPt:null,vMode:'trailer',target:24,ga:{},exports:{},lanes:LANES0(),aspect:'16:9',sel:[],t:0,playing:false,rendering:false,rProg:0,recording:false,recProg:0});
const CLIP0={speed:1,volume:1,muted:false,fadeIn:0,fadeOut:0,opacity:1,scale:1,x:0,y:0,rot:0,flip:false,fit:'contain',exp:1,con:1,sat:1,temp:0,blend:'source-over',effect:'none',trans:'none',transDur:.5,transOut:'none',transOutDur:.5};
// For the submission checks: added clip fields that change the picture, and the effects that write on it (same lists as backend/render/readiness.py).
const RETOUCHES=['fx','masks','key','stab','tracked','rev','ramp','hold','crop','corners','sx','sy','skx','sky','layout'],TEXT_FX=['timecode','badge'];
const UNSEEN=['volume','muted','fit','transDur','transOutDur'];// sound, and settings that do nothing on their own
const changes=(k,v)=>k==='sx'||k==='sy'?(v??1)!==1:k==='tracked'?!!(v?.zoom||v?.follow):Array.isArray(v)?v.some(e=>e?.on!==false):v&&typeof v==='object'?v.on!==false&&Object.keys(v).length>0:!!v;
const retouched=c=>Object.keys(CLIP0).some(k=>!UNSEEN.includes(k)&&(c[k]??CLIP0[k])!==CLIP0[k])||!!c.anim?.length||RETOUCHES.some(k=>changes(k,c[k]));
const HUES=[48,200,330,140,20,270];
const EXT=window.IMKExt;  // ui/ext.js: what each feature adds
const clen=c=>EXT.length(c),cend=c=>c.start+clen(c);
const ASPECTS={'16:9':[1280,720],'9:16':[720,1280],'1:1':[960,960],'4:5':[864,1080]};
const EFFECTS=[['none','None',''],['flash','Flash','brightness(1.6)'],['pulse','Pulse','brightness(1.25)'],['vhs','VHS','contrast(1.2) saturate(1.4)'],['vapor','Vaporwave','hue-rotate(280deg) saturate(1.6)'],['chroma','Chromatic','saturate(2) contrast(1.1)'],['crash','Crash zoom','',1.3],['slow','Slow zoom','',1.12],['bw','Black & white','grayscale(1)'],['blur','Blur','blur(2px)'],['filmic','Filmic','sepia(.3) contrast(1.15)'],['glitch','Glitch','hue-rotate(-30deg) contrast(1.4)'],['shift','Color shift','hue-rotate(120deg)'],['comic','Comic','contrast(1.8) saturate(1.8)'],['vignette','Vignette','brightness(.8)'],['panLeft','Pan left','',1.1],['panRight','Pan right','',1.1],['panUp','Pan up','',1.1],['panDown','Pan down','',1.1],['shake','Camera shake',''],['strobe','Strobe','brightness(1.5)'],['letterbox','Letterbox',''],['mirror','Mirror',''],['pixelate','Pixelate',''],['glow','Glow','brightness(1.15)'],['grain','Film grain',''],['blurIn','Focus in',''],['punch','Beat punch','',1.08]];
const PANS={panLeft:[-1,0],panRight:[1,0],panUp:[0,-1],panDown:[0,1]};
const TRANS=[['none','None','⌀'],['cross','Crossfade','⇄'],['dipBlack','Dip to black','◐'],['dipWhite','Dip to white','◑'],['wipe','Wipe','▤'],['wipeDown','Wipe down','▥'],['iris','Iris','◯'],['slide','Slide','⇥'],['push','Push','⇉'],['zoom','Zoom in','⤢'],['pixelate','Pixelate','▦'],['wipeLeft','Wipe left','◧'],['wipeUp','Wipe up','⬒'],['split','Split','⇹'],['diagonal','Diagonal','◩'],['clock','Clock','◔'],['slideRight','Slide right','⇤'],['slideUp','Slide up','⇡'],['slideDown','Slide down','⇣'],['whip','Whip pan','➠'],['zoomOut','Zoom out','⤡'],['spin','Spin','↻'],['blurDissolve','Blur dissolve','◌']];
const OUTROS=[['none','None','⌀'],['cross','Fade out','⇄'],['dipBlack','Fade to black','◐'],['dipWhite','Fade to white','◑'],['pixelate','Pixelate out','▦']];
const PIXEL_BLOCK=(W,H)=>Math.max(4,Math.round(Math.min(W,H)/24));
const RESOLUTIONS=[[480,'480p'],[720,'720p'],[1080,'1080p'],[1440,'1440p · 2K'],[2160,'2160p · 4K']];
const FILTERS=[['orig','Original',{exp:1,con:1,sat:1,temp:0}],['vivid','Vivid',{exp:1.05,con:1.15,sat:1.45,temp:0}],['warm','Golden hour',{exp:1.05,con:1.05,sat:1.15,temp:45}],['cool','Night ops',{exp:.9,con:1.15,sat:.9,temp:-45}],['punch','Punchy',{exp:1,con:1.35,sat:1.25,temp:5}],['fade','Faded',{exp:1.1,con:.8,sat:.75,temp:10}],['mono','Mono',{exp:1,con:1.2,sat:0,temp:0}],['bright','Bright day',{exp:1.2,con:1,sat:1.1,temp:10}],['cinema','Cinematic',{exp:.98,con:1.25,sat:.85,temp:-12}],['bleach','Bleach bypass',{exp:1.05,con:1.35,sat:.45,temp:0}],['noir','Noir',{exp:.95,con:1.45,sat:0,temp:0}],['dream','Dream',{exp:1.12,con:.8,sat:1.25,temp:18}]];
const TEXTP=[{id:'title',name:'Title',text:'YOUR ISLAND',font:'Geist',weight:900,size:96,color:'var(--fg-inverse)',ty:.5},{id:'bold',name:'Bold outline',text:'SKY RUSH',font:'Bungee',weight:400,size:104,color:'var(--amber)',outline:7,outlineColor:'var(--blue)',ty:.5},{id:'poster',name:'Poster',text:'DROP IN',font:'Anton',weight:400,size:130,color:'var(--fg-inverse)',ty:.45},{id:'sub',name:'Subtitle',text:'Season 2 is live',font:'Geist',weight:600,size:44,color:'var(--fg-inverse)',ty:.82},{id:'lower',name:'Lower third',text:'Speedrun route',font:'Geist',weight:700,size:38,color:'var(--fg-inverse)',bg:'color-mix(in srgb, var(--bg) 75%, transparent)',align:'left',ty:.8},{id:'created',name:'Created by',text:'Created by You',font:'Geist',weight:700,size:48,color:'var(--fg-inverse)',ty:.85},{id:'code',name:'Island code',text:'1234-5678-9012',font:'Geist Mono',weight:500,size:52,color:'var(--bg)',bg:'var(--amber)',ty:.82},{id:'neon',name:'Neon',text:'GAME ON',font:'Bungee',weight:400,size:84,color:'var(--green)',glow:true,ty:.5}];
const FONTS=[['Geist','Geist'],['Bungee','Bungee'],['Anton','Anton'],['Geist Mono','Mono']];
const fontCss=f=>f==='Geist Mono'?"'Geist Mono', monospace":"'"+(f||'Geist')+"', sans-serif";
const BLENDS=[['source-over','Normal'],['multiply','Multiply'],['screen','Screen'],['overlay','Overlay'],['lighten','Lighten'],['darken','Darken'],['difference','Difference'],['color-dodge','Color dodge']];
const COLORS=['var(--fg-inverse)','var(--bg)','var(--amber)','var(--red)','var(--green)','var(--blue)'];// only colors an export knows: COLOR_KEYS in backend/render/context.py
const RING='0 0 0 2px var(--accent)';
const RT={adjust:['◑','Adjust'],effects:['✦','Effects'],fade:['◢','Fade'],transition:['⇄','Transition'],speed:['»','Speed'],audio:['♪','Audio'],transform:['⤢','Transform'],text:['T','Text']};
const LT=[['media','▦','Media'],['voice','🎙','Voice-over'],['motion','◈','Motion'],['text','T','Text'],['effects','✦','Effects'],['transitions','⇄','Transitions'],['filters','◐','Filters'],['record','⏺','Record'],['live','📡','Go Live']];
const fcss=v=>'brightness('+v.exp+') contrast('+v.con+') saturate('+v.sat+')'+(v.temp>0?' sepia('+(v.temp/150)+')':v.temp<0?' hue-rotate('+(v.temp*.5)+'deg)':'');
const HW=20;
// What a typed value may be. The sliders cover the everyday range; these are the real ends (stored units, same as PROPERTY_LIMITS in backend/edit/presets.py).
const LIMITS={speed:[.05,100],volume:[0,10],scale:[.01,10],x:[-500,500],y:[-500,500],rot:[-3600,3600],fadeIn:[0,600],fadeOut:[0,600],transDur:[.05,60],transOutDur:[.05,60],exp:[0,5],con:[0,5],sat:[0,8],temp:[-250,250],opacity:[0,1],size:[4,2000],outline:[0,200],ty:[-1,2]};
const ZOOM=[.05,800],zoomOf=p=>clamp(p,ZOOM[0],ZOOM[1]);
// A browser plays 1/16x to 16x; past that the preview steps through the source frame by frame.
const PLAYABLE=[.0625,16];
// Effects that only move or scale the picture: such a clip is drawn straight onto the preview.
const PLAIN_FX=new Set(['none','crash','slow','punch','shake','panLeft','panRight','panUp','panDown']);
// Blocks of the side panels, tiles and button groups.
const seg=(opts,cur,fn)=>opts.map(([k,l])=>({label:l,onClick:()=>fn(k),bg:cur===k?ACC:'var(--btn-bg)',color:cur===k?INK:'var(--fg-dim)'}));
// A group too wide for one row becomes even columns: alone on its row, the last button was as wide as the panel.
const segRows=opts=>{const w=opts.map(o=>String(o.label||'').length*6.2+10),n=opts.length;if(w.reduce((a,b)=>a+b+4,-4)<=232)return{segD:'flex',segC:'none'};
  let best=1,left=n;for(let c=Math.max(1,Math.floor(236/(Math.max(...w)+4)));c>1;c--){const empty=(c-n%c)%c;if(empty<left){best=c;left=empty}}return{segD:'grid',segC:'repeat('+best+',minmax(0,1fr))'}};
const Bk=(type,o)=>({...(type==='seg'?segRows(o.opts||[]):{segD:'flex',segC:'none'}),hasLabel:!!o.label&&type!=='slider',sliderLabel:o.label||'',isSlider:type==='slider',isSeg:type==='seg',isSwatches:type==='sw',isTiles:type==='tiles',isSelect:type==='select',isText:type==='text',isButton:type==='button',isDrop:type==='drop',isNote:type==='note',isRows:type==='rows',isVoice:type==='voice',isStudio:type==='studio',['is_'+type]:true,...o});
const TI=o=>({ar:'16 / 9',bgc:'var(--bg-hover)',img:'none',hasImg:false,filter:'none',tf:'none',ring:'none',hasSample:false,hasGlyph:false,hasBadge:false,hasRemove:false,onClick:()=>{},onDragStart:e=>e.preventDefault(),onMove:()=>{},onLeave:()=>{},label:'',...o});
