/* Linked versions of a video (Versions). Plugs in through ui/ext.js.
   A version is an ordinary sequence with version={of:<main sequence id>, states:{cuts,crop,titles,captions,sound,look}, lang, base};
   a part without a state follows the main video, 'override' keeps its own values, 'locked' is never touched. A clip
   keeps its id in every version: the same id means the same clip. base holds what was last taken from the main video, as
   fingerprints; the parts, the fingerprint and the update itself are in backend/versions/link.py.
   The comparison draws every version with its own off-screen panel component (as the exporters do), all on one clock. */
(()=>{
'use strict';
const X=window.IMKExt,FORMATS=['16:9','9:16','1:1','4:5'];
// What follows, stays or is locked: the values each part is made of.
const PICTURE=c=>!['text','audio','adjust'].includes(c.kind);
const CUTS=new Set('start in out speed track rev ramp hold sampling trans transDur transOut transOutDur mediaId kind seqId group link takes take'.split(' '));
const SOUND=new Set('volume muted fadeIn fadeOut gainDb pan inserts fadeInCurve fadeOutCurve'.split(' '));
const CROP=new Set('fit scale x y rot flip crop sx sy ax ay skx sky corners anim layout'.split(' '));
const TITLES=new Set('text font weight size color outline outlineColor bg align glow ty x y scale rot anim tanim gradient tracking leading shadows fit flip'.split(' '));
const partOf=(k,c)=>CUTS.has(k)?'cuts':SOUND.has(k)?'sound':c.kind==='text'?TITLES.has(k)?'titles':'look':CROP.has(k)?'crop':'look';
const VIDEO={markers:'cuts',inPt:'cuts',outPt:'cuts',target:'cuts',audio:'sound',captions:'captions'};
const PARTS={cuts:{label:'Cuts'},crop:{label:'Crop'},titles:{label:'Titles'},captions:{label:'Captions'},sound:{label:'Sound'},look:{label:'Look'}};
const text=v=>v==null?'n':v===true?'t':v===false?'f':typeof v==='number'?String(Math.floor(v*1e6+.5)):typeof v==='string'?'"'+v+'"':Array.isArray(v)?'['+v.map(text).join(',')+']':'{'+Object.keys(v).sort().filter(k=>v[k]!=null).map(k=>k+':'+text(v[k])).join(',')+'}';
const fingerprint=v=>{const t=text(v);let h=2166136261;for(let i=0;i<t.length;i++)h=Math.imul(h^t.charCodeAt(i),16777619)>>>0;return h.toString(16)};
const values=(c,part)=>Object.fromEntries(Object.entries(c).filter(([k,v])=>k!=='id'&&k!=='keep'&&v!=null&&partOf(k,c)===part));
const videoValues=(q,part)=>Object.fromEntries(Object.entries(VIDEO).filter(([k,p])=>p===part&&q[k]!=null).map(([k])=>[k,q[k]]));
function baseOf(q){const out={};for(const c of q.clips||[])out[c.id]=Object.fromEntries(['cuts',c.kind==='text'?'titles':'crop','sound','look'].map(p=>[p,fingerprint(values(c,p))]));
 for(const l of q.lanes||[])out['lane:'+l.id]={cuts:fingerprint(l)};out.video=Object.fromEntries(['cuts','sound','captions'].map(p=>[p,fingerprint(videoValues(q,p))]));return out}
const STATES={follow:['↳','follows the main video'],override:['✎','is its own here'],locked:['🔒','is locked: nothing changes it']};
const NEXT={follow:'override',override:'locked',locked:'follow'};
const stateOf=(q,part)=>q.version?.states?.[part]||'follow';
const same=(a,b)=>a===b||JSON.stringify(a??null)===JSON.stringify(b??null);
// How many clips differ from the main video in one part (a clip only one of them has counts as a different cut).
// Counted once per edit: the panel asks for it while playing.
const counted=new WeakMap();
function differs(main,q,part){const seen=[main.clips,...Object.keys(VIDEO).flatMap(k=>[main[k],q[k]])],key=q.clips||q,last=counted.get(key);
 if(last&&last.seen.every((v,i)=>v===seen[i]))return last.n[part];
 const n={cuts:0,crop:0,titles:0,captions:0,sound:0,look:0},mine=new Map((q.clips||[]).map(c=>[c.id,c]));
 for(const c of main.clips||[]){const o=mine.get(c.id);if(!o){n.cuts++;continue}mine.delete(c.id);const parts=new Set();for(const k of Object.keys({...c,...o}))if(k!=='keep'&&!same(c[k],o[k]))parts.add(partOf(k,c));for(const p of parts)n[p]++}
 n.cuts+=mine.size;for(const p of ['cuts','sound','captions'])if(!same(videoValues(main,p),videoValues(q,p)))n[p]++;
 counted.set(key,{seen,n});return n[part]}
// The main video of the open one, then its versions in the order of the formats.
function family(c){const list=c.seqList(),cur=list.find(q=>q.id===c.state.seqCur)||list[0];if(!cur)return[];
 const main=list.find(q=>q.id===cur.version?.of)||cur,at=q=>{const i=FORMATS.indexOf(q.aspect||'16:9');return i<0?FORMATS.length:i};
 return[main,...list.filter(q=>q!==main&&q.version?.of===main.id).sort((a,b)=>at(a)-at(b))]}
const length=q=>(q.clips||[]).reduce((a,c)=>Math.max(a,cend(c)),0);
function setState(c,id,part,state){c.setState(s=>({seqs:(s.seqs||[]).map(q=>{if(q.id!==id||!q.version)return q;const states={...q.version.states};if(state==='follow')delete states[part];else states[part]=state;
 const version={...q.version,states};if(!Object.keys(states).length)delete version.states;return{...q,version}})}))}
// A new format starts as the main video, filling its frame from the middle: from then on that crop is its own.
function make(main,format){const q={...main,id:uid(),name:(main.name||'Video')+' · '+format,aspect:format,ga:{},clips:(main.clips||[]).map(c=>PICTURE(c)&&c.fit!=='cover'?{...c,fit:'cover'}:{...c})};q.version={of:main.id,base:baseOf(q),states:{crop:'override'}};return q}
function add(c,format){const main=family(c)[0];if(!main)return;const q=make(main,format);
 // Beside the main video's last version in the list of videos; the open video stays open.
 c.setState(()=>{const list=c.seqList(),at=list.reduce((a,x,i)=>x.id===main.id||x.version?.of===main.id?i+1:a,list.length);return{seqs:[...list.slice(0,at),q,...list.slice(at)]}})}

// Where an app covers the picture, as shares of the frame [left, top, width, height]. Apps move these with
// updates and by phone, so they are shown as estimates.
const TALL=(top,bottom,right)=>[['Top bar',0,0,1,top],['Caption and controls',0,1-bottom,1,bottom],['Buttons',1-right,.45,right,.55-bottom]];
const FEEDS={
 off:{label:'Off'},
 shorts:{label:'Shorts',zones:{'9:16':TALL(.08,.2,.14)}},
 reels:{label:'Reels',zones:{'9:16':TALL(.12,.21,.12)}},
 tiktok:{label:'TikTok',zones:{'9:16':TALL(.07,.2,.13)}},
 player:{label:'Player',zones:{'16:9':[['Player bar',0,.88,1,.12]]}},
 grid:{label:'Profile grid',cut:3/4},
 title:{label:'Title area',margin:.1}};
function zones(feed,aspect,ratio){const F=FEEDS[feed];if(!F)return[];
 if(F.cut){const w=Math.min(1,F.cut/ratio),h=Math.min(1,ratio/F.cut),x=(1-w)/2,y=(1-h)/2;return w<1?[['Cut off',0,0,x,1],['Cut off',1-x,0,x,1]]:h<1?[['Cut off',0,0,1,y],['Cut off',0,1-y,1,y]]:[]}
 if(F.margin){const m=F.margin/2;return[['Edge',0,0,1,m],['',0,1-m,1,m],['',0,m,m,1-2*m],['',1-m,m,m,1-2*m]]}
 return F.zones?.[aspect]||[]}

// Every version drawn and heard together. Versions that show the same moment of a clip share one player, so they cannot
// drift apart; one with another cut or its own playhead gets its own. While one waits for its footage the clock waits too.
class Players{
 constructor(c){this.c=c;this.rows=new Map();this.imgs={};this.refs=new Map();this.shared=new Map();this.t=0;this.playing=false;this.stall=0;this.free={}}
 ref(id){let r=this.refs.get(id);if(!r)this.refs.set(id,r=React.createRef());return r}
 worker(q){const c=this.c,w=new IMKComponent({});w.setState=(u,done)=>{w.state={...w.state,...(typeof u==='function'?u(w.state):u)};done?.()};w.toast=()=>{};
  w.ensureAudio=()=>{c.ensureAudio();w.actx=c.actx;w.dest=c.dest};w.imgs=this.imgs;w.canvasRef=this.ref(q.id);w.cpSeq=()=>w.state;  // its own captions are drawn
  const create=w.el.bind(w);w.el=(clip,m)=>this.player(w,q.id,clip,m,create);w.dropPlayer=id=>{delete w.pool[id]};return w}
 player(w,id,c,m,create){const key=JSON.stringify([c.id,c.mediaId,c.start,c.in,c.out,c.speed,c.rev,c.ramp,c.hold,this.free[id]||0]);let e=this.shared.get(key);
  if(e&&e._url===m.url){w.pool[c.id]=e;return e}
  delete w.pool[c.id];e=create(c,m);this.shared.set(key,e);
  const fresh=()=>{for(const r of this.rows.values())r.w.dirty=true};for(const name of ['seeked','loadeddata','canplay'])e.addEventListener(name,()=>{fresh();e.requestVideoFrameCallback?.(fresh)});return e}
 // Players no version uses any more are let go.
 sweep(){const used=new Set();for(const r of this.rows.values())for(const e of Object.values(r.w.pool))used.add(e);
  for(const[key,e]of this.shared)if(!used.has(e)){this.shared.delete(key);try{e.pause();e.removeAttribute('src');e.load()}catch(_){}}}
 // The versions on show now; the sequences are compared by identity, so an edit is redrawn and nothing else.
 set(list,media){const keep=new Set(list.map(q=>q.id));for(const[id,r]of this.rows)if(!keep.has(id)){this.drop(r);this.rows.delete(id)}
  for(const q of list){let r=this.rows.get(q.id);if(!r)this.rows.set(q.id,r={w:this.worker(q)});
   if(r.clips!==q.clips||r.lanes!==q.lanes||r.aspect!==q.aspect||r.captions!==q.captions||r.media!==media){Object.assign(r,{clips:q.clips,lanes:q.lanes,aspect:q.aspect,captions:q.captions,media,length:length(q)});
    r.w.state={...r.w.state,...q,captions:q.captions,clips:q.clips||[],lanes:q.lanes||LANES0(),media,tab:'video',sel:[]};r.w.dirty=true}}}
 drop(r){for(const id of Object.keys(r.w.pool))r.w.dropPlayer(id)}
 get length(){let n=0;for(const[id,r]of this.rows)n=Math.max(n,r.length-(this.free[id]||0));return n}
 at(id,r){return clamp(this.t+(this.free[id]||0),0,Math.max(0,r.length-.02))}
 play(){const end=this.length;if(end<=0)return;if(this.t>=end-.02)this.t=0;this.playing=true;this.stall=0;this.last=null;this.c.actx?.resume()}
 pause(){this.playing=false;for(const r of this.rows.values())for(const e of Object.values(r.w.pool))e.pause()}
 seek(t){this.t=clamp(t||0,0,Math.max(0,this.length))}
 waiting(){const out=[];for(const r of this.rows.values())for(const e of Object.values(r.w.pool))if(e._active&&!e._step&&!e._stallIgnored&&!e.error&&(e.seeking||e.readyState<3))out.push(e);return out}
 // After a wait a player that is nearly in place just goes on: a jump of a few frames would be the next wait.
 resume(){for(const[id,r]of this.rows){const t=this.at(id,r);for(const c of r.w.state.clips){const e=r.w.pool[c.id];if(e?.paused&&e._active&&!e._step&&!e.seeking&&Math.abs(e.currentTime-X.at(c,t-c.start))<.2)e.play().catch(()=>{})}}}
 // One frame for all of them. Returns true when the end was reached.
 frame(now,hear){const dt=this.last==null?0:Math.min(1,(now-this.last)/1000); // the players run on through a slow frame, so the clock does too
  this.last=now;let ended=false;
  if(this.playing){const slow=this.waiting();
   if(slow.length&&!this.stall)this.stall=now;
   if(!slow.length||now-this.stall>=1500){slow.forEach(e=>{e._stallIgnored=true});if(this.stall){this.stall=0;this.resume()}else this.t+=dt;const end=this.length;if(this.t>=end){this.t=end;ended=true}}}
  if(ended)this.pause();
  // Waiting: every player stops (a stopped one still loads), and the last pictures stay.
  if(this.stall){for(const r of this.rows.values())for(const e of Object.values(r.w.pool))if(!e.paused)e.pause();return false}
  let dirty=false;for(const r of this.rows.values())if(r.w.dirty)dirty=true;
  // The one that is heard comes last: a shared player keeps its loudness.
  const put=(id,r)=>{const t=r.now=this.at(id,r);r.w.tNow=t;r.w.sync(t,this.playing&&this.t+(this.free[id]||0)<r.length)},heard=this.rows.get(hear);
  for(const[id,r]of this.rows)if(r!==heard)put(id,r);if(heard)put(hear,heard);
  const loud=new Set(heard?Object.values(heard.w.pool):[]);for(const r of this.rows.values())for(const e of Object.values(r.w.pool))if(!loud.has(e))e.muted=true;
  this.sweep();
  for(const r of this.rows.values()){const w=r.w,t=r.now,soon=Object.values(w.pool).some(e=>e._near&&!e.error&&(e.seeking||e.readyState<2)),cv=w.canvasRef.current;
   // Paused, a version is drawn again only when its time, its edit or a picture changed.
   // A picture that is still being fetched leaves the last one standing, for a moment.
   const late=Object.values(w.pool).some(e=>e._active&&!e.error&&!e._stallIgnored&&e.readyState<2);r.late=late?r.late||now:0;
   if(late&&r.drawn!=null&&r.canvas===cv&&now-r.late<1500)continue;
   if(cv&&(this.playing||dirty||soon||r.drawn!==t||r.canvas!==cv)){w.draw(t);r.drawn=t;r.canvas=cv;w.dirty=soon}else if(cv)w.dirty=false}
  return ended}
 close(){this.pause();for(const r of this.rows.values())this.drop(r);this.sweep();this.rows.clear()}
}

const isOpen=(c,s=c.state)=>!!s.vrOpen&&s.vrOpen===s.pid&&s.tab==='video';
const shown=(c,s=c.state,all=family(c))=>{const out=all.filter(q=>!(s.vrHide||{})[q.id]);return out.length?out:all.slice(0,1)};
function tick(c){const P=c.vrPlayers;if(!P)return;
 if(!isOpen(c)){P.close();c.vrPlayers=null;return}
 c.vrRaf=requestAnimationFrame(()=>tick(c));
 if(window.IMK?.hidden){if(P.playing){P.pause();c.setState({vrPlay:false,vrT:P.t})}return}
 const list=shown(c),now=performance.now();P.set(list,c.state.media);
 const hear=list.some(q=>q.id===c.state.vrHear)?c.state.vrHear:list[0]?.id,ended=P.frame(now,hear);
 if(ended)c.setState({vrPlay:false,vrT:P.t});else if(P.playing&&now-(c.vrSet||0)>100){c.vrSet=now;c.setState({vrT:P.t})}}
function open(c){const s=c.state;if(!s.pid||c.vrPlayers)return;if(s.playing)c.pause(QUIET);c.vrPlayers=new Players(c);c.vrPlayers.t=c.tNow||0;
 c.setState({vrOpen:s.pid,vrPlay:false,vrT:c.tNow||0,vrFree:{},vrHear:null,vrUp:null,vrPin:false,vrBox:null,vrDrag:null,vrSaid:{},seqMenu:false,menuOpen:false,histOpen:false},()=>tick(c))}
const close=(c,then)=>c.setState({vrOpen:null,vrPlay:false},()=>{cancelAnimationFrame(c.vrRaf);tick(c);then?.()});
const toggle=c=>{const P=c.vrPlayers;if(!P)return;P.playing?P.pause():P.play();c.setState({vrPlay:P.playing,vrT:P.t})};
const seek=(c,t)=>{const P=c.vrPlayers;if(!P)return;P.seek(t);c.setState({vrT:P.t})};
// A version on its own time keeps its distance to the others while they play.
const unhook=(c,id)=>{const P=c.vrPlayers;if(!P)return;const free={...P.free};if(id in free)delete free[id];else free[id]=0;P.free=free;P.seek(P.t);c.setState({vrFree:free,vrT:P.t})};
const shift=(c,id,t)=>{const P=c.vrPlayers;if(!P)return;P.free={...P.free,[id]:t-P.t};c.setState({vrFree:P.free})};

// What changed in the main video since the versions last took from it: looked up first, then taken over for the ones on show.
const chosen=c=>shown(c).filter(q=>q.version).map(q=>q.id);
async function ask(c,method,extra){const pid=c.state.pid,main=family(c)[0];c.setState(s=>({vrUp:{...(s.vrUp||{}),busy:true,error:''}}));
 try{if(await c.save()!==true)throw Error('Save the project first.');const r=await IMK.rpc(method,{project_id:pid,sequence_id:main.id,version_ids:chosen(c),...extra});if(r?.ok===false)throw Error(r.error||'The versions could not be updated.');return c.state.pid===pid?r:null}
 catch(e){if(c.state.pid===pid)c.setState(s=>({vrUp:{...(s.vrUp||{}),busy:false,error:e.message}}));return null}}
async function look(c){const r=await ask(c,'imk_version_preview',{});if(r)c.setState(s=>({vrUp:{busy:false,error:'',items:r.items,revision:r.revision,resolve:s.vrUp?.resolve||''}}))}
async function take(c){const up=c.state.vrUp;if(!up?.items||up.busy)return;const r=await ask(c,'imk_version_apply',{resolve:up.resolve||'',expected_revision:up.revision});if(!r)return;
 await IMK.projects.refresh?.(true);const open=r.items.reduce((a,q)=>a+(up.resolve?0:q.conflicts),0),n=r.items.reduce((a,q)=>a+q.changes,0);
 c.setState({vrUp:open?{busy:false,error:'',items:r.items.map(q=>({...q,changes:0})),revision:r.revision,resolve:''}:null});c.toast(n?n+' change'+(n===1?'':'s')+' brought to the versions':'The versions were up to date')}
const KINDS={update:'changed',add:'comes in',remove:'goes out',move:'moves',own:'kept as it is here',conflict:'changed on both sides'};
function upVals(c,s){const up=s.vrUp;if(!up)return{vrUpOpen:false};const items=up.items||[],conflicts=items.reduce((a,q)=>a+q.conflicts,0),n=items.reduce((a,q)=>a+q.changes,0);
 return{vrUpOpen:true,vrUpBusy:!!up.busy,vrUpError:up.error||'',vrUpHasError:!!up.error,vrUpTitle:up.busy?'Comparing with the main video…':!up.items?'':n||conflicts?n+' change'+(n===1?'':'s')+' to bring over'+(conflicts?' · '+conflicts+' to decide':''):'Everything here is up to date',
  vrUpRows:items.filter(q=>q.changes||q.conflicts||q.own).map(q=>({format:q.format+(q.language?' · '+q.language:''),lines:[...q.rows].sort((a,b)=>(b.kind==='conflict')-(a.kind==='conflict')).slice(0,8).map(r=>({name:r.name||'Clip',what:(['update','own','conflict'].includes(r.kind)&&!/^Removed/.test(r.why||'')?(PARTS[r.part]?.label||'').toLowerCase()+' ':'')+(r.why?r.why.toLowerCase():KINDS[r.kind]),color:r.kind==='conflict'?'var(--amber)':'var(--muted)'})),more:q.rows.length>8?'and '+(q.rows.length-8)+' more':''})),
  vrUpAsk:conflicts>0,vrUpChoices:seg([['','Decide later'],['main','Take the main video'],['mine','Keep these']],up.resolve||'',k=>c.setState(st=>({vrUp:{...st.vrUp,resolve:k}}))),vrUpCan:!up.busy&&(n>0||conflicts>0&&!!up.resolve),vrUpTake:()=>take(c),vrUpHide:()=>c.setState({vrUp:null})}}

// A layout (split, inset, whole picture on a soft copy) drawn as one picture; backend/versions/reframe.py draws the same panes in the export.
X.draw({stage:'source',match:c=>!!c.layout?.panes,run({src,sw,sh},clip,{W,H},c){const cv=c.vrLay&&c.vrLay.width===W&&c.vrLay.height===H?c.vrLay:(c.vrLay=mk(W,H)),x=cv.getContext('2d');x.clearRect(0,0,W,H);
 if(clip.layout.ground){const s=c.vrSoft||(c.vrSoft=mk(160,90)),y=s.getContext('2d'),k=Math.max(W/160,H/90);y.clearRect(0,0,160,90);y.filter='blur(4px)';y.drawImage(src,-8,-4.5,176,99);y.filter='none';x.filter='brightness(.6)';x.drawImage(s,(W-160*k)/2,(H-90*k)/2,160*k,90*k);x.filter='none'}
 for(const{src:a,dst:b}of clip.layout.panes)x.drawImage(src,a[0]*sw,a[1]*sh,a[2]*sw,a[3]*sh,b[0]*W,b[1]*H,b[2]*W,b[3]*H);return{src:cv,sw:W,sh:H}}});

// What must stay in the picture: boxes dragged on the main video, kept on the clip in shares of its source.
function boxAt(row,t){if(t<(row.from??-1e9)-1e-6||t>(row.to??1e9)+1e-6)return null;const k=row.keys;if(t<=k[0].t)return k[0].box;for(let i=1;i<k.length;i++)if(t<k[i].t){const p=(t-k[i-1].t)/(k[i].t-k[i-1].t);return k[i-1].box.map((v,j)=>v+(k[i].box[j]-v)*p)}return k[k.length-1].box}
// The picture on top at this moment and how the frame looks at it: [middle, seen] of the source, across and down.
function under(c,q,t){const[W,H]=ASPECTS[q.aspect]||ASPECTS['16:9'];for(const l of (q.lanes||[]).filter(l=>!l.hide))for(const k of q.clips||[]){const p=t-k.start,m=k.track===l.id&&p>=0&&p<clen(k)&&PICTURE(k)?c.md(k.mediaId):null;if(!m||m.kind==='audio'||!m.w)continue;
  const A=k.anim?.length&&window.IMKAnim?window.IMKAnim.at(k,p).clip:k,fit=A.fit==='cover'?Math.max(W/m.w,H/m.h):Math.min(W/m.w,H/m.h),sx=W/(m.w*fit*A.scale),sy=H/(m.h*fit*A.scale);
  return{clip:k,at:X.at(k,p),flat:!A.rot&&!A.flip&&!k.layout,view:[.5-(A.x||0)/100*sx,sx,.5-(A.y||0)/100*sy,sy]}}return null}
const toSource=(v,r)=>{const x=v[0]-v[1]/2+r[0]*v[1],y=v[2]-v[3]/2+r[1]*v[3],l=clamp(x,0,1),t=clamp(y,0,1),w=clamp(x+r[2]*v[1],0,1)-l,h=clamp(y+r[3]*v[3],0,1)-t;return[l,t,w,h].map(n=>Math.round(n*1e5)/1e5)};
const toFrame=(v,b)=>[(b[0]-v[0]+v[1]/2)/v[1],(b[1]-v[2]+v[3]/2)/v[3],b[2]/v[1],b[3]/v[3]];
function patchClip(c,seqId,id,patch){const put=list=>list.map(k=>{if(k.id!==id)return k;const n={...k,...patch};for(const p in patch)if(patch[p]===undefined)delete n[p];return n});
 c.setState(s=>s.seqCur===seqId?{clips:put(s.clips)}:{seqs:s.seqs.map(q=>q.id===seqId?{...q,clips:put(q.clips||[])}:q)})}
function mark(c,rect){const main=family(c)[0],P=c.vrPlayers,u=main&&P&&under(c,main,P.at(main.id,{length:length(main)}));if(!u){c.toast('There is no picture here');return}if(!u.flat){c.toast('Mark it where the clip is not turned or mirrored');return}
 const box=toSource(u.view,rect);if(box[2]<.005||box[3]<.005)return;const keep=u.clip.keep||[],old=keep.find(r=>r.name===c.state.vrBox);let n=1;while(keep.some(r=>r.name==='Box '+n))n++;
 const name=old?old.name:'Box '+n,keys=[...(old?.keys||[]).filter(k=>Math.abs(k.t-u.at)>.02),{t:Math.round(u.at*1e4)/1e4,box}].sort((a,b)=>a.t-b.t);
 patchClip(c,main.id,u.clip.id,{keep:[...keep.filter(r=>r!==old),{...(old||{hard:true}),name,keys}]});c.setState({vrBox:name})}
function unmark(c,name){const main=family(c)[0],u=under(c,main,c.vrPlayers.at(main.id,{length:length(main)}));if(!u)return;const keep=(u.clip.keep||[]).filter(r=>r.name!==name);patchClip(c,main.id,u.clip.id,{keep:keep.length?keep:undefined});if(c.state.vrBox===name)c.setState({vrBox:null})}
const share=e=>{const r=e.currentTarget.getBoundingClientRect();return[clamp((e.clientX-r.left)/r.width,0,1),clamp((e.clientY-r.top)/r.height,0,1)]};
function pinVals(c,s,main){const out={vrPin:!!s.vrPin,vrPinToggle:()=>{const P=c.vrPlayers;if(P?.playing)toggle(c);c.setState({vrPin:!s.vrPin,vrDrag:null})},vrPinBg:s.vrPin?ACC:'transparent',vrPinColor:s.vrPin?INK:'var(--fg)',vrPinBoxes:[],vrPinRects:[],
  onPinDown:e=>{e.preventDefault();const[x,y]=share(e);try{e.currentTarget.setPointerCapture(e.pointerId)}catch(_){}c.setState({vrDrag:[x,y,x,y]})},onPinMove:e=>{if(!c.state.vrDrag)return;const[x,y]=share(e);c.setState(st=>({vrDrag:[st.vrDrag[0],st.vrDrag[1],x,y]}))},
  onPinUp:()=>{const v=c.state.vrDrag;if(!v)return;c.setState({vrDrag:null});mark(c,[Math.min(v[0],v[2]),Math.min(v[1],v[3]),Math.abs(v[2]-v[0]),Math.abs(v[3]-v[1])])}};
 const P=c.vrPlayers,u=P&&under(c,main,clamp(P.t+(P.free[main.id]||0),0,Math.max(0,length(main)-.02)));if(!u)return out;const keep=u.clip.keep||[];
 const rects=u.flat?keep.map(r=>[r.name,boxAt(r,u.at)]).filter(r=>r[1]).map(([name,b])=>[name,toFrame(u.view,b)]):[],d=s.vrDrag;
 if(d)rects.push(['',[Math.min(d[0],d[2]),Math.min(d[1],d[3]),Math.abs(d[2]-d[0]),Math.abs(d[3]-d[1])]]);
 return Object.assign(out,{vrPinRects:rects.map(([name,b])=>({name,l:b[0]*100+'%',t:b[1]*100+'%',w:b[2]*100+'%',h:b[3]*100+'%',color:name===s.vrBox||!name?'var(--accent)':'var(--amber)'})),
  vrPinBoxes:keep.map(r=>({name:r.name,bg:r.name===s.vrBox?'var(--bg-hover)':'transparent',title:'Pick it, go to another moment and drag again when it moves',onPick:()=>c.setState({vrBox:r.name===s.vrBox?null:r.name}),onDrop:()=>unmark(c,r.name)}))})}
// Frame the versions on show: the marked boxes stay in, without any the crop follows what moves.
const LAID={crop:'crop',split:'two parts',inset:'small part on top',full:'whole picture'};
async function frame(c){const pid=c.state.pid,todo=shown(c).filter(q=>q.version&&stateOf(q,'crop')!=='locked'&&(q.clips||[]).some(PICTURE));if(!todo.length||c.state.vrFraming){if(!todo.length)c.toast('The crop of every version here is locked');return}
 c.setState({vrFraming:true});const said={};try{if(await c.save()!==true)throw Error('Save the project first.');let rev=(await IMK.rpc('imk_versions_get',{project_id:pid,sequence_id:todo[0].id})).revision;
  for(const q of todo){const r=await IMK.rpc('imk_version_reframe',{project_id:pid,version_id:q.id,expected_revision:rev});if(r?.ok===false)throw Error(r.error||'The versions could not be framed.');rev=r.revision;
   const n={};for(const i of r.items)n[i.layout]=(n[i.layout]||0)+1;const bad=r.items.flatMap(i=>i.problems.map(p=>p.name+' leaves the picture in '+(i.name||'a clip')));
   said[q.id]={text:Object.entries(n).map(([k,v])=>v+' × '+LAID[k]).join(', '),bad:[...new Set(bad)].slice(0,3).join(' · ')}}
  await IMK.projects.refresh?.(true)}catch(e){c.toast(e.message)}if(c.state.pid===pid)c.setState({vrFraming:false,vrSaid:said})}

X.mixin(Base=>class extends Base{
 // While the comparison is open its keys are the only ones: a Delete must not reach the timeline behind it.
 onKey=(before=>e=>{if(!isOpen(this))return before?.(e);const tg=e.target,mod=e.ctrlKey||e.metaKey;if(mod&&/^[zy]$/i.test(e.key))return before?.(e);if(mod||e.altKey)return;
  if(tg&&((tg.tagName==='INPUT'&&tg.type!=='range')||tg.tagName==='TEXTAREA'||tg.tagName==='SELECT'))return;
  const by=e.shiftKey?1:1/30,run={' ':()=>toggle(this),Escape:()=>close(this),ArrowLeft:()=>seek(this,this.vrPlayers.t-by),ArrowRight:()=>seek(this,this.vrPlayers.t+by),Home:()=>seek(this,0),End:()=>seek(this,this.vrPlayers.length)}[e.key];
  if(run){e.preventDefault();run()}})(this.onKey);
 componentWillUnmount(){cancelAnimationFrame(this.vrRaf);this.vrPlayers?.close();this.vrPlayers=null;super.componentWillUnmount?.()}
});
X.key('Shift+V',c=>open(c),(c,s)=>s.tab==='video'&&!!s.pid);
X.vals((c,s)=>{const out={vrOpen:isOpen(c,s),vrShow:()=>open(c),vrStop:e=>e.stopPropagation()};if(s.tab!=='video'||!s.pid)return out;
 const all=family(c),main=all[0];Object.assign(out,{vrCount:String(all.length),vrMany:all.length>1});if(!out.vrOpen||!main)return out;
 const list=shown(c,s,all),P=c.vrPlayers,end=P?Math.max(P.length,...list.map(q=>length(q)-((s.vrFree||{})[q.id]||0))):0,t=s.vrT||0,feed=FEEDS[s.vrFeed]?s.vrFeed:'off',hear=list.some(q=>q.id===s.vrHear)?s.vrHear:list[0].id;
 const ratio=q=>{const[w,h]=ASPECTS[q.aspect]||ASPECTS['16:9'];return w/h},sum=list.reduce((a,q)=>a+ratio(q),0),have=new Set(all.map(q=>q.aspect||'16:9'));
 let covered=false;
 const cards=list.map(q=>{const[w,h]=ASPECTS[q.aspect]||ASPECTS['16:9'],child=q!==main,loose=q.id in (s.vrFree||{}),own=clamp(t+((s.vrFree||{})[q.id]||0),0,length(q)),z=zones(feed,q.aspect||'16:9',w/h);if(z.length)covered=true;
  return{key:q.id,ref:P?P.ref(q.id):null,w:String(w),h:String(h),ar:w+' / '+h,grow:String(Math.round(w/h*1000)/1000),name:q.name||'Video',format:(q.aspect||'16:9')+(q.version?.lang?' · '+q.version.lang:''),role:child?'':'Main video',isMain:!child,pin:!child&&!!s.vrPin,said:(s.vrSaid||{})[q.id]?.text||'',bad:(s.vrSaid||{})[q.id]?.bad||'',length:fmtT(length(q)),
   zones:z.map(([label,x,y,zw,zh])=>({label,l:x*100+'%',t:y*100+'%',w:zw*100+'%',h:zh*100+'%'})),
   parts:child?Object.entries(PARTS).map(([part,p])=>{const st=stateOf(q,part),n=differs(main,q,part);return{key:part,label:p.label,icon:STATES[st][0],title:p.label+' '+STATES[st][1]+(n?' · differs from the main video':' · same as the main video')+'. Click to change.',differs:n>0,
    bg:st==='follow'?'transparent':'var(--bg-hover)',color:st==='follow'?'var(--fg-dim)':'var(--fg)',onClick:()=>setState(c,q.id,part,NEXT[st])}}):[],
   heard:q.id===hear,hearGlyph:q.id===hear?'🔊':'🔈',hearTitle:q.id===hear?'You hear this one':'Hear this one',onHear:()=>c.setState({vrHear:q.id}),
   canFree:list.length>1,loose,freeLabel:loose?'Own time':'Together',freeTitle:loose?'Play it at the same time as the others again':'Give this one its own playhead',onFree:()=>unhook(c,q.id),own:String(own),max:String(length(q)),ownLabel:fmtT(own),onOwn:e=>shift(c,q.id,+e.target.value),
   onEdit:()=>{const at=P?P.at(q.id,{length:length(q)}):0;close(c,()=>{c.switchSeq(q.id);c.seek(at)})}}});
 const kept=all.slice(1).reduce((a,q)=>a+Object.keys(q.version?.states||{}).length,0);
 return Object.assign(out,upVals(c,s),pinVals(c,s,main),{vrCanFrame:all.length>1,vrFrame:()=>frame(c),vrFrameLabel:s.vrFraming?'Framing…':'Frame automatically',vrFraming:!!s.vrFraming,vrCanUp:all.length>1&&!s.vrUp,vrUp:()=>look(c),vrTitle:'Versions of '+(main.name||'Video'),vrInfo:all.length<2?'Add a format to see it beside the main video.':all.length+' formats'+(kept?' · '+kept+' part'+(kept===1?'':'s')+' kept apart from the main video':' · everything follows the main video'),
  vrStrip:all.map(q=>{const on=list.includes(q),only=on&&list.length===1,n=q===main?0:Object.keys(PARTS).filter(p=>differs(main,q,p)).length;return{key:q.id,label:(q.aspect||'16:9')+(q.version?.lang?' · '+q.version.lang:''),sub:q===main?'Main':n?n+' different':'Same',title:(q.name||'Video')+(only?'':on?' · click to hide':' · click to show'),pressed:String(on),bg:on?'var(--accent)':'transparent',color:on?'var(--fg-inverse)':'var(--fg-dim)',onClick:()=>{if(!only)c.setState(st=>({vrHide:{...(st.vrHide||{}),[q.id]:on}}))}}}),
  vrAdd:FORMATS.filter(f=>!have.has(f)).map(f=>({key:f,label:'+ '+f,title:'Make a '+f+' version that follows the main video',onClick:()=>add(c,f)})),
  vrFeeds:seg(Object.entries(FEEDS).map(([k,f])=>[k,f.label]),feed,k=>c.setState({vrFeed:k})),vrFeedNote:feed==='off'?'':covered?(feed==='title'?'Keep titles inside this area':'Estimated: apps change this'):'Not used by the formats on show',
  vrCards:cards,vrWidth:'min(100%, calc((100vh - 330px) * '+sum.toFixed(3)+'))',vrToggle:()=>toggle(c),vrGlyph:s.vrPlay?'❚❚':'▶',vrPlayLabel:s.vrPlay?'Pause all':'Play all',vrTime:tc(t),vrEnd:tc(end),vrT:String(t),vrMax:String(end),vrSeek:e=>seek(c,+e.target.value),vrClose:()=>close(c)})});
window.IMKVersions={PARTS,fingerprint,baseOf,look,take,under,mark,unmark,frame,boxAt,family,differs,make,zones,stateOf,Players,open,close,toggle,seek,shift,unhook,add,setState,tick};
})();
