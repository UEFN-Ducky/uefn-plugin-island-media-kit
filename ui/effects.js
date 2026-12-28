/* The effect stack of a clip (Effects): the library on the left, the stack with every setting on the right.
   What an effect is and how it is drawn is in effects-draw.js. Plugs in through ui/ext.js. */
(()=>{
'use strict';
const FX=window.IMKFx,X=window.IMKExt,MAX=16,NEAR=.02;
const round=(v,n=1e4)=>Math.round(v*n)/n;
const byName=(a,b)=>a.name.localeCompare(b.name,undefined,{sensitivity:'base'});
// A change of the stack has its own name in the history.
CLIPF.find(([keys])=>keys.includes('effect'))[0].push('fx');

// Only what differs from the default is stored.
function tidy(e){const d=FX.BY[e.id],out={id:e.id};if(e.on===false)out.on=false;if(e.mix!=null&&e.mix!==1)out.mix=e.mix;
  const params={};for(const[k,v]of Object.entries(e.params||{})){const s=d&&d.params.find(q=>q.key===k);if(!s||v!==s.def)params[k]=v}if(Object.keys(params).length)out.params=params;
  if(e.seed!=null&&e.seed!==1)out.seed=e.seed;if(e.start)out.start=e.start;if(e.end!=null)out.end=e.end;
  const anim=(e.anim||[]).filter(k=>Object.keys(k).some(q=>q!=='t'&&q!=='ease')).sort((a,b)=>a.t-b.t);if(anim.length)out.anim=anim;return out}
const withKey=(e,key,t,v)=>{const anim=(e.anim||[]).map(k=>({...k})),near=anim.find(k=>Math.abs(k.t-t)<NEAR);if(near)near[key]=v;else anim.push({t,[key]:v,ease:'inOut'});return{...e,anim}};

X.mixin(Base=>class extends Base{
  fxClip(id){return this.state.clips.find(c=>c.id===id)}
  // Seconds into the clip at the playhead.
  fxNow(c){return round(clamp((this.state.playing?this.tNow:this.state.t)-c.start,0,clen(c)),1e3)}
  // One change of a stack, as a step of its own in the history.
  fxEdit(id,fn){if(!this.unlocked([id]).length)return;this.commitHistory();clearTimeout(this.burst);this.burst=null;
    this.setState(st=>({clips:st.clips.map(c=>{if(c.id!==id)return c;const{fx,...rest}=c,next=(fn((fx||[]).slice(),c)||[]).map(tidy);return next.length?{...rest,fx:next}:rest})}))}
  fxPatch(id,i,patch){this.fxEdit(id,fx=>fx.map((e,j)=>j===i?(typeof patch==='function'?patch(e):{...e,...patch}):e))}
  // A setting with keyframes gets its new value at the playhead; without them it holds for the whole clip.
  fxWith(c,i,key,v){const now=this.fxNow(c),len=clen(c);
    return(c.fx||[]).map((e,j)=>{if(j!==i)return e;if(key==='start'){const s=round(clamp(v,0,Math.max(0,FX.span(e,len)[1]-.05)));return{...e,start:s}}
      if(key==='end'){const end=round(Math.max(v,FX.span(e,len)[0]+.05));return{...e,end:end>=len-.001?null:end}}
      if(key==='seed')return{...e,seed:Math.round(v)};if(FX.keyed(e,key))return withKey(e,key,now,v);
      return key==='mix'?{...e,mix:v}:{...e,params:{...e.params,[key]:v}}}).map(tidy)}
  fxSet(id,i,key,v){this.fxEdit(id,(_,c)=>this.fxWith(c,i,key,v))}
  fxKey(id,i,key){const c=this.fxClip(id);if(!c)return;const now=this.fxNow(c);this.fxPatch(id,i,e=>{const v=key==='mix'?FX.mixAt(e,now):FX.values(e,now)[key],near=(e.anim||[]).find(k=>Math.abs(k.t-now)<NEAR&&typeof k[key]==='number');
    if(!near)return withKey(e,key,now,round(v));
    const next={...e,anim:e.anim.map(k=>{if(k!==near)return k;const{[key]:_,...rest}=k;return rest})};
    // The last key of a setting leaves its value behind, so nothing jumps.
    return FX.keyed(next,key)?next:key==='mix'?{...next,mix:round(v)}:{...next,params:{...next.params,[key]:round(v)}}})}
  // The panel's number fields (inspector.js) reach a stack's settings as "fx.<place>.<setting>": typing, dragging, steps and undo are theirs.
  fxRange(c,key){const[,i,k]=key.split('.'),e=(c.fx||[])[+i];if(k==='mix')return[0,1];if(k==='seed')return[1,99999];if(k==='start'||k==='end')return[0,clen(c)];const s=e&&FX.BY[e.id]&&FX.BY[e.id].params.find(q=>q.key===k);return s?s.hard:[0,0]}
  numOf(c,f){if(!f.key.startsWith('fx.'))return super.numOf(c,f);const[,i,k]=f.key.split('.'),e=(c.fx||[])[+i];if(!e)return f.def;const now=this.fxNow(c),len=clen(c);
    return k==='mix'?FX.mixAt(e,now):k==='seed'?(e.seed==null?1:e.seed):k==='start'?FX.span(e,len)[0]:k==='end'?FX.span(e,len)[1]:FX.values(e,now)[k]}
  numPatch(c,f,want,held){if(!f.key.startsWith('fx.'))return super.numPatch(c,f,want,held);const[lo,hi]=this.fxRange(c,f.key),v=round(clamp(want,lo,hi)),[,i,k]=f.key.split('.');if(held&&Math.abs(v-want)>1e-3)held.push([lo,hi]);return{fx:this.fxWith(c,+i,k,v)}}
  // Escape while dragging a number gives the whole stack back.
  numDown(e,f){if(f.key.startsWith('fx.')){const id=f.ids[0],fx=this.fxClip(id)?.fx,back=ev=>{if(ev.key==='Escape'&&this.scrubbing)this.setState(st=>({clips:st.clips.map(c=>c.id===id?{...c,fx}:c)}))},off=()=>{window.removeEventListener('keydown',back,true);window.removeEventListener('mouseup',off)};
      window.addEventListener('keydown',back,true);window.addEventListener('mouseup',off)}
    return super.numDown(e,f)}

  fxAdd(entries){const picked=this.state.clips.filter(c=>(this.state.sel||[]).includes(c.id)&&this.kindOf(c)!=='audio').map(c=>c.id);if(!picked.length){this.toast('Select a video, image or text clip first');return}
    const to=this.unlocked(picked);if(!to.length)return;
    if(to.some(c=>(c.fx||[]).length+entries.length>MAX)){this.toast('A clip takes up to '+MAX+' effects');return}
    this.commitHistory();const own=new Set(to.map(c=>c.id)),first=to[0];
    this.setState(st=>({clips:st.clips.map(c=>own.has(c.id)?{...c,fx:[...(c.fx||[]),...entries.map(e=>tidy(JSON.parse(JSON.stringify(e))))]}:c),fxOpen:{clip:first.id,i:(first.fx||[]).length},rTab:'effects',...(this.isNarrow()?{}:{rOpen:true})}));
    this.toast((entries.length===1?FX.BY[entries[0].id]?.label||'Effect':entries.length+' effects')+' added'+(to.length>1?' to '+to.length+' clips':''))}
  applyEffect(id){if(FX.BY[id])this.fxAddNew([{id}])}
  // Each new random effect starts with a pattern of its own.
  fxAddNew(entries){this.fxAdd(entries.map(e=>FX.BY[e.id].seeded?{...e,seed:1+Math.floor(Math.random()*9999)}:e))}
  fxMove(id,from,to){if(to===from||to<0||to>=(this.fxClip(id)?.fx||[]).length)return;this.fxEdit(id,fx=>{const[e]=fx.splice(from,1);fx.splice(to,0,e);return fx});
    this.setState(s=>{const o=s.fxOpen;if(!o||o.clip!==id)return null;let i=o.i;if(i===from)i=to;else{if(i>from)i--;if(i>=to)i++}return{fxOpen:{clip:id,i}}})}
  fxGrip(id,i){return e=>{if(e.button!==0)return;e.preventDefault();e.stopPropagation();let gap=i;
    const mv=ev=>{const row=document.elementFromPoint(ev.clientX,ev.clientY)?.closest('[data-fx-row]');if(!row)return;const r=row.getBoundingClientRect(),g=+row.getAttribute('data-fx-row')+(ev.clientY>r.top+r.height/2?1:0);if(g!==gap||!this.state.fxDrag){gap=g;this.setState({fxDrag:{i,gap}})}};
    const up=()=>{window.removeEventListener('mousemove',mv);window.removeEventListener('mouseup',up);const moved=this.state.fxDrag;this.setState({fxDrag:null});if(moved)this.fxMove(id,i,gap>i?gap-1:gap)};
    window.addEventListener('mousemove',mv);window.addEventListener('mouseup',up)}}

  // ---------- presets and favorites ----------
  fxLoad(){if(this.fxAsked)return;this.fxAsked=true;IMK.rpc('imk_effect_saved',{}).then(r=>this.fxGot(r)).catch(()=>{})}
  fxGot(r){if(r&&Array.isArray(r.presets))this.setState({fxPresets:r.presets.filter(p=>p&&p.name&&Array.isArray(p.fx)).sort(byName),fxFavs:r.favorites||[]})}
  async fxCall(method,params){try{this.fxGot(await IMK.rpc(method,params));return true}catch(e){this.toast(IMK.errorSummary(e).message);return false}}
  fxSave=async()=>{const c=this.selClip(),name=(this.state.fxName||'').trim();if(!c||!(c.fx||[]).length)return;if(!name){this.toast('Give the preset a name');return}
    if(await this.fxCall('imk_effect_preset_save',{name,fx:c.fx}))this.toast('Saved “'+name+'”. It is in Effects on the left, under Saved.')};
  async fxForget(name){if(await this.confirmAction('Delete the preset “'+name+'”? Clips that use it keep their effects.'))await this.fxCall('imk_effect_preset_delete',{name})}
  fxFavorite(id,on){this.setState(s=>({fxFavs:on?[...(s.fxFavs||[]),id]:(s.fxFavs||[]).filter(q=>q!==id)}));this.fxCall('imk_effect_favorite',{effect_id:id,on})}

  // ---------- small pictures: every effect on a frame of the selected clip ----------
  fxSource(s,c){const m=c&&this.md(c.mediaId),of=m=>m&&((m.frames||[])[(m.frames||[]).length>>1]||m.kind==='image'&&m.url),url=of(m)||of((s.media||[]).find(q=>(q.frames||[])[0]))||'';const now=this.fxPic;if(now&&now.url===url)return now;
    const pic=this.fxPic={url,img:null,shots:new Map(),queue:[]};if(url){const im=new Image();if(/^https?:/.test(url))im.crossOrigin='anonymous';im.onload=()=>{pic.img=im;pic.shots.clear();if(this.fxPic===pic)this.setState(q=>({fxTick:(q.fxTick|0)+1}))};im.src=url}return pic}
  fxShot(pic,fx,p){try{if(!this.fxCv)this.fxCv=mk(160,90);const x=this.fxCv.getContext('2d');x.setTransform(1,0,0,1,0,0);x.globalAlpha=1;x.globalCompositeOperation='source-over';x.filter='none';x.clearRect(0,0,160,90);
      if(pic.img){const w=pic.img.naturalWidth,h=pic.img.naturalHeight,k=Math.max(160/w,90/h);x.drawImage(pic.img,(160-w*k)/2,(90-h*k)/2,w*k,h*k)}
      else{const g=x.createLinearGradient(0,0,160,90);g.addColorStop(0,'var(--purple)');g.addColorStop(1,'var(--blue)');x.fillStyle=g;x.fillRect(0,0,160,90);x.fillStyle='var(--amber)';x.beginPath();x.arc(108,34,16,0,7);x.fill();x.fillStyle='var(--fg)';x.fillRect(28,44,34,46)}
      FX.run(x,fx,160,90,p,4);return this.fxCv.toDataURL('image/jpeg',.8)}catch(e){return pic.url}}
  // Made a few at a time after the panel is drawn, so opening the tab never waits for them.
  fxThumb(pic,key,fx,p){const got=pic.shots.get(key);if(got)return got;if(!pic.queue.some(q=>q[0]===key))pic.queue.push([key,fx,p]);
    if(!this.fxTimer)this.fxTimer=setTimeout(()=>{this.fxTimer=null;const now=this.fxPic;for(const[k,f,at]of now.queue.splice(0,6))now.shots.set(k,this.fxShot(now,f,at));this.setState(q=>({fxTick:(q.fxTick|0)+1}))},16);return pic.url}
});

const sample=d=>[{id:d.id,seed:3,...(d.show?{params:d.show}:{})}];
const matches=(d,words)=>{const text=(d.label+' '+d.find+' '+d.group).toLowerCase();return words.every(w=>text.includes(w))};

// ---------- left: find an effect ----------
function library(c,s,k){c.fxLoad();const can=k.sc&&k.scKind!=='audio',favs=s.fxFavs||[],saved=s.fxPresets||[],words=(s.fxFind||'').toLowerCase().split(/\s+/).filter(Boolean),group=s.fxGroup||'all',pic=c.fxSource(s,k.sc),hover=s.fxHover||{};
  const tile=(key,label,fx,p,more)=>{const still='url("'+c.fxThumb(pic,key,fx,p)+'")',moving=hover.key===key&&hover.img;
    return{key,label,img:moving?'url("'+moving+'")':still,onMove:e=>{const r=e.currentTarget.getBoundingClientRect(),t=round(clamp((e.clientX-r.left)/Math.max(1,r.width),0,1)*1.5,20);if(hover.key!==key||hover.t!==t)c.setState({fxHover:{key,t,img:c.fxShot(pic,fx,t)}})},onLeave:()=>c.setState({fxHover:null}),star:false,del:false,title:label,...more}};
  const own=['all','saved'].includes(group)?saved.filter(p=>words.every(w=>p.name.toLowerCase().includes(w))):[];
  const list=group==='saved'?[]:FX.LIST.filter(d=>(group==='all'||(group==='fav'?favs.includes(d.id):d.group===group))&&matches(d,words));
  const ready=group==='saved'||group==='fav'?[]:FX.RECIPES.filter(d=>(group==='all'||d.group===group)&&matches(d,words)),names=fx=>fx.map(e=>FX.BY[e.id]?.label||e.id).join(', ');
  const tiles=[...own.map(p=>tile('preset:'+p.name+SIG(p.fx),p.name,p.fx,.3,{del:true,title:'Add “'+p.name+'”: '+names(p.fx),onClick:()=>c.fxAdd(p.fx),onDel:e=>{e.stopPropagation();c.fxForget(p.name)}})),
    ...list.map(d=>{const on=favs.includes(d.id);return tile(d.id,d.label,sample(d),d.at,{star:true,glyph:on?'★':'☆',starColor:on?'var(--amber)':'var(--fg)',starTitle:on?'Take out of favorites':'Add to favorites',onStar:e=>{e.stopPropagation();c.fxFavorite(d.id,!on)},onClick:()=>c.applyEffect(d.id)})}),
    ...ready.map(d=>tile('ready:'+d.id,d.label,d.fx,.3,{title:d.label+' is made of: '+names(d.fx),onClick:()=>c.fxAddNew(d.fx)}))];
  const chips=[['all','All'],['fav','★ '+favs.length],['saved','Saved '+saved.length],...FX.GROUPS].map(([key,label])=>({label,title:{fav:'Favorites',saved:'Your presets'}[key]||label,bg:group===key?ACC:'var(--btn-bg)',color:group===key?INK:'var(--fg-dim)',onClick:()=>c.setState({fxGroup:key})}));
  const none=group==='saved'&&!saved.length?'No presets yet. Build a stack on the right and save it with a name.':group==='fav'&&!favs.length?'No favorites yet. Click the ☆ on an effect.':'Nothing found.';
  return[k.Bk('fxfind',{find:s.fxFind||'',onFind:e=>c.setState({fxFind:e.target.value}),chips}),k.Bk('note',{text:can?'Click to add to the selected clip'+((s.sel||[]).length>1?'s':'')+'. Move over a picture to see it run.':'Select a video, image or text clip to add effects.'}),
    ...(tiles.length?[k.Bk('fxtiles',{tiles})]:[k.Bk('note',{text:none})])]}

// ---------- right: the stack ----------
const px=(q,c)=>{const[W,H]=c.resDims(c.exportRes());return{w:W,h:H,s:Math.min(W,H)}[q.of]};
function settings(c,s,clip,e,i,k){const d=FX.BY[e.id],now=c.fxNow(clip),q=FX.values(e,now),len=clen(clip),[a,b]=FX.span(e,len);
  const num=(key,label,unit,v,def,lo,hi,step,mult,more={})=>{const at='fx.'+i+'.'+key,shown=String(round(v*mult,100))+unit,keyed=FX.keyed(e,key),here=keyed&&e.anim.some(r=>Math.abs(r.t-now)<NEAR&&typeof r[key]==='number');
    const field={ids:[clip.id],key:at,mult,unit,step,def},f=c.numField(clip,field),typing=s.numEdit&&s.numEdit.id===clip.id+'.'+at;
    const sideTitle=more.sideTitle||(here?'Remove this keyframe':keyed?'Add a keyframe here':'Animate: add a keyframe at the playhead');
    return{isNum:true,label,min:lo,max:hi,step,value:round(v*mult),...f,num:typing?f.num:shown,title:[more.off,more.tip,more.of&&'= '+Math.round(v/100*px(more,c))+' px in the export','Double-click the slider for the default'].filter(Boolean).join('. '),dim:more.off?.45:1,
      onChange:ev=>{const to=+ev.target.value/mult;c.setNum(field,()=>to)},onReset:()=>c.setNum(field,()=>def),
      side:more.side||(here?'◆':'◇'),sideColor:more.side?'var(--muted)':here?ACC:keyed?'var(--fg)':'var(--muted)',sideTitle,sideLabel:sideTitle+': '+label,onSide:more.onSide||(()=>c.fxKey(clip.id,i,key)),hasSide:more.side!==''}};
  const plain={side:''},rows=[num('mix','Mix','%',FX.mixAt(e,now),1,0,100,1,100,{tip:'How much of this effect is mixed in'})];
  for(const p of d?d.params:[]){const off=p.off?p.off(q):'';
    if(p.kind==='num')rows.push(num(p.key,p.label,p.unit,q[p.key],p.def,p.lo,p.hi,p.step,1,{off,tip:p.tip,of:p.of,...(p.still?plain:{})}));
    else if(p.kind==='choice')rows.push({isChoice:true,label:p.label,title:p.tip||p.label,value:q[p.key],options:p.options.map(([v,label])=>({v,label})),onChange:ev=>c.fxSet(clip.id,i,p.key,ev.target.value)});
    else rows.push({isColor:true,label:p.label,items:[...(p.none?[{c:'transparent',glyph:'⌀',label:'None',full:p.label+' none',ring:q[p.key]?'none':RING,onClick:()=>c.fxSet(clip.id,i,p.key,null)}]:[]),...[...new Set([p.def,...COLORS])].filter(Boolean).map(v=>({c:v,glyph:'',label:v.replace(/^var\(--|\)$/g,''),full:p.label+' '+v.replace(/^var\(--|\)$/g,''),ring:q[p.key]===v?RING:'none',onClick:()=>c.fxSet(clip.id,i,p.key,v)}))]})}
  if(d&&d.seeded)rows.push(num('seed','Pattern','',e.seed==null?1:e.seed,1,1,9999,1,1,{tip:'Each number gives another pattern, the same one every time',side:'↻',sideTitle:'Another pattern',onSide:()=>c.fxSet(clip.id,i,'seed',1+Math.floor(Math.random()*9999))}));
  rows.push(num('start','From','s',a,0,0,round(len,100),.05,1,plain),num('end','Until','s',b,len,0,round(len,100),.05,1,plain));
  const anim=e.anim||[],near=anim.find(r=>Math.abs(r.t-now)<NEAR);
  return{rows,note:d&&d.note?d.note(q):'',hasNote:!!(d&&d.note&&d.note(q)),hasKeys:anim.length>0,nowX:(len?now/len*100:0)+'%',keys:anim.map(r=>({left:clamp(r.t/len*100,0,100)+'%',color:r===near?ACC:'var(--fg-dim)',title:'Go to the keyframe at '+r.t.toFixed(2)+'s',onClick:()=>c.seek(clip.start+Math.min(r.t,len-.001))})),
    hasNear:!!near,ease:near&&near.ease||'linear',eases:[['linear','Even'],['in','Slow start'],['out','Slow end'],['inOut','Smooth'],['back','Overshoot']].map(([v,label])=>({v,label})),onEase:ev=>{const ease=ev.target.value;c.fxPatch(clip.id,i,x=>({...x,anim:x.anim.map(r=>Math.abs(r.t-now)<NEAR?{...r,ease}:r)}))},
    onReset:()=>c.fxPatch(clip.id,i,x=>({id:x.id,on:x.on,seed:x.seed}))}}
function stack(c,s,clip,k){c.fxLoad();const fx=clip.fx||[],old=clip.effect&&clip.effect!=='none'?EFFECTS.find(q=>q[0]===clip.effect):null,open=s.fxOpen&&s.fxOpen.clip===clip.id?s.fxOpen.i:-1,drag=s.fxDrag;
  const rows=fx.map((e,i)=>{const d=FX.BY[e.id],on=e.on!==false,shown=open===i,m=FX.mixAt(e,c.fxNow(clip));
    return{i:String(i),name:d?d.label:e.id,sub:!d?'Not in this version':!on?'Off':(e.anim||[]).length?'Animated':m<1?Math.round(m*100)+'%':'',open:shown,arrow:shown?'▾':'▸',eye:on?'◉':'○',eyeTitle:on?'Turn off':'Turn on',eyeLabel:(on?'Turn off ':'Turn on ')+(d?d.label:e.id),eyeColor:on?'var(--fg)':'var(--muted)',dim:drag&&drag.i===i?.4:on?1:.55,
      lineTop:drag&&drag.gap===i?ACC:'transparent',lineEnd:drag&&drag.gap===fx.length&&i===fx.length-1?ACC:'transparent',
      onOpen:()=>c.setState({fxOpen:shown?null:{clip:clip.id,i}}),onEye:()=>c.fxPatch(clip.id,i,{on:!on}),onGrip:c.fxGrip(clip.id,i),
      onGripKey:ev=>{if(ev.key!=='ArrowUp'&&ev.key!=='ArrowDown')return;ev.preventDefault();ev.stopPropagation();c.fxMove(clip.id,i,i+(ev.key==='ArrowUp'?-1:1))},
      onCopy:()=>{if(fx.length>=MAX){c.toast('A clip takes up to '+MAX+' effects');return}c.fxEdit(clip.id,list=>{list.splice(i+1,0,JSON.parse(JSON.stringify(list[i])));return list});c.setState({fxOpen:{clip:clip.id,i:i+1}})},
      onDel:()=>{c.fxEdit(clip.id,list=>list.filter((_,j)=>j!==i));c.setState(st=>({fxOpen:st.fxOpen&&st.fxOpen.i>i?{clip:clip.id,i:st.fxOpen.i-1}:st.fxOpen&&st.fxOpen.i===i?null:st.fxOpen}))},
      ...(shown?settings(c,s,clip,e,i,k):{rows:[],keys:[],eases:[]})}});
  const name=s.fxName||'',known=(s.fxPresets||[]).some(p=>p.name.toLowerCase()===name.trim().toLowerCase()),blocks=[];
  blocks.push(k.Bk('button',{text:'+ Add effect',onClick:()=>c.setState({lOpen:true,lTab:'effects',...(c.isNarrow()?{rOpen:false}:{})})}));
  if(old)blocks.push(k.Bk('fxold',{name:old[1],onOpen:()=>{const e=FX.fromOld(clip.effect);if(!e)return;c.fxEdit(clip.id,(list,q)=>[e,...list]);c.setState(st=>({clips:st.clips.map(q=>q.id===clip.id?{...q,effect:'none'}:q),fxOpen:{clip:clip.id,i:0}}))},onDel:()=>c.setPicked({effect:'none'},[clip.id])}));
  if((s.sel||[]).length>1&&rows.length)blocks.push(k.Bk('note',{text:'Settings here change the first selected clip. A new effect goes to all of them.'}));
  if(rows.length)blocks.push(k.Bk('fxstack',{rows}));else if(!old)blocks.push(k.Bk('note',{text:'No effects on this clip yet.'}));
  if(rows.length>1)blocks.push(k.Bk('note',{text:'Drawn from top to bottom. Drag ⠿ to change the order.'}));
  if(rows.length)blocks.push(k.Bk('fxsave',{name,onName:e=>c.setState({fxName:e.target.value}),onKey:e=>{if(e.key==='Enter')c.fxSave()},onSave:c.fxSave,text:known?'Update':'Save'}));
  return blocks}

X.leftTab({key:'effects',glyph:'✦',label:'Effects',title:'Effects',count:()=>String(FX.LIST.length+FX.RECIPES.length),blocks:library});
X.rightTab({key:'effects',glyph:'✦',label:'Effects',title:'Effects',kinds:['video','image','text'],blocks:stack});

// ---------- markup ----------
const ICON='border:0;background:transparent;font:inherit;font-size:12px;line-height:1;width:20px;height:24px;border-radius:3px;cursor:pointer;padding:0;flex-shrink:0';
const BTN='border:1px solid var(--border-subtle);background:var(--btn-bg);color:var(--fg);font:inherit;font-size:12px;font-weight:600;padding:7px 10px;border-radius:3px;cursor:pointer;white-space:nowrap';
const FIELD='background:var(--input-bg);border:1px solid var(--border);border-radius:3px;color:var(--fg);font:inherit;font-size:12px;padding:7px 9px;outline:none;min-width:0';
X.block('fxfind',String.raw`<div style="display:flex;flex-direction:column;gap:8px"><input type="search" value="{{ bk.find }}" sc-camel-on-change="{{ bk.onFind }}" placeholder="Search effects" aria-label="Search effects" sc-camel-spell-check="false" style="${FIELD};width:100%" style-focus="border-color:var(--accent)">
<div style="display:flex;flex-wrap:wrap;gap:4px"><sc-for list="{{ bk.chips }}" as="ch" hint-placeholder-count="0"><button sc-camel-on-click="{{ ch.onClick }}" title="{{ ch.title }}" style="border:0;cursor:pointer;font:inherit;font-size:11px;font-weight:600;padding:5px 8px;border-radius:2px;background:{{ ch.bg }};color:{{ ch.color }};white-space:nowrap">{{ ch.label }}</button></sc-for></div></div>`);
X.block('fxtiles',String.raw`<div style="display:grid;grid-template-columns:repeat(auto-fill,minmax(104px,1fr));gap:10px"><sc-for list="{{ bk.tiles }}" as="ft" hint-placeholder-count="0"><div data-fx-tile="{{ ft.label }}" sc-camel-on-click="{{ ft.onClick }}" sc-camel-on-mouse-move="{{ ft.onMove }}" sc-camel-on-mouse-leave="{{ ft.onLeave }}" title="{{ ft.title }}" style="display:flex;flex-direction:column;gap:5px;cursor:pointer;min-width:0">
<div style="position:relative;aspect-ratio:16 / 9;border-radius:3px;overflow:hidden;background-color:var(--bg-hover);background-image:{{ ft.img }};background-size:cover;background-position:center" style-hover="box-shadow:0 0 0 1px var(--border-light)">
<sc-if value="{{ ft.star }}"><button sc-camel-on-click="{{ ft.onStar }}" title="{{ ft.starTitle }}" aria-label="{{ ft.starTitle }}" style="position:absolute;top:4px;right:4px;width:20px;height:20px;border-radius:4px;border:0;background:color-mix(in srgb, var(--bg) 65%, transparent);color:{{ ft.starColor }};font:inherit;font-size:12px;line-height:1;cursor:pointer;padding:0">{{ ft.glyph }}</button></sc-if>
<sc-if value="{{ ft.del }}"><button sc-camel-on-click="{{ ft.onDel }}" title="Delete this preset" aria-label="Delete this preset" style="position:absolute;top:4px;right:4px;width:20px;height:20px;border-radius:4px;border:0;background:color-mix(in srgb, var(--bg) 65%, transparent);color:var(--fg);font:inherit;font-size:12px;line-height:1;cursor:pointer;padding:0" style-hover="color:var(--red)">×</button></sc-if></div>
<span style="font-size:11px;color:var(--fg-dim);overflow:hidden;text-overflow:ellipsis;white-space:nowrap">{{ ft.label }}</span></div></sc-for></div>`);
X.block('fxold',String.raw`<div style="display:flex;align-items:center;gap:6px;background:var(--bg-elevated);border-radius:3px;padding:4px 6px 4px 10px"><span style="flex:1;min-width:0;font-size:12px;font-weight:600;overflow:hidden;text-overflow:ellipsis;white-space:nowrap">{{ bk.name }}</span><button sc-camel-on-click="{{ bk.onOpen }}" title="Turns this older effect into one with settings. The look can change a little." style="${BTN};font-size:11px;padding:4px 8px" style-hover="border-color:var(--accent)">Get settings</button><button sc-camel-on-click="{{ bk.onDel }}" title="Remove" aria-label="Remove {{ bk.name }}" style="${ICON};color:var(--muted)" style-hover="color:var(--red)">×</button></div>`);
X.block('fxstack',String.raw`<div style="display:flex;flex-direction:column;gap:2px"><sc-for list="{{ bk.rows }}" as="r" hint-placeholder-count="0"><div data-fx-row="{{ r.i }}" style="opacity:{{ r.dim }}">
<div style="height:2px;border-radius:1px;background:{{ r.lineTop }}"></div>
<div style="background:var(--bg-elevated);border-radius:3px">
<div style="display:flex;align-items:center;gap:2px;padding:3px 4px"><button sc-camel-on-mouse-down="{{ r.onGrip }}" sc-camel-on-key-down="{{ r.onGripKey }}" title="Drag to change the order, or press ↑ ↓" aria-label="Move {{ r.name }}" style="${ICON};color:var(--muted);cursor:grab" style-hover="color:var(--fg)">⠿</button>
<button sc-camel-on-click="{{ r.onOpen }}" aria-expanded="{{ r.open }}" style="border:0;background:transparent;color:var(--fg);font:inherit;font-size:12px;font-weight:600;flex:1;min-width:0;display:flex;align-items:center;justify-content:flex-start;gap:6px;padding:5px 2px;cursor:pointer;text-align:left"><span style="overflow:hidden;text-overflow:ellipsis;white-space:nowrap">{{ r.name }}</span><span style="font-size:10px;font-weight:500;color:var(--muted);white-space:nowrap">{{ r.sub }}</span><span style="margin-left:auto;font-size:10px;color:var(--muted)">{{ r.arrow }}</span></button>
<button sc-camel-on-click="{{ r.onEye }}" title="{{ r.eyeTitle }}" aria-label="{{ r.eyeLabel }}" style="${ICON};color:{{ r.eyeColor }}" style-hover="background:var(--bg-hover)">{{ r.eye }}</button><button sc-camel-on-click="{{ r.onCopy }}" title="Duplicate" aria-label="Duplicate {{ r.name }}" style="${ICON};color:var(--muted)" style-hover="color:var(--fg)">⧉</button><button sc-camel-on-click="{{ r.onDel }}" title="Remove" aria-label="Remove {{ r.name }}" style="${ICON};color:var(--muted)" style-hover="color:var(--red)">×</button></div>
<sc-if value="{{ r.open }}" leave=""><div data-anim="bar" style="display:flex;flex-direction:column;gap:4px;padding:2px 6px 8px 10px">
<sc-for list="{{ r.rows }}" as="q" hint-placeholder-count="0"><div>
<sc-if value="{{ q.isNum }}"><div title="{{ q.title }}" style="display:flex;align-items:center;gap:6px;min-height:26px;opacity:{{ q.dim }}"><span style="flex:0 0 68px;font-size:11px;line-height:1.2;color:var(--fg-dim)">{{ q.label }}</span><input type="range" min="{{ q.min }}" max="{{ q.max }}" step="{{ q.step }}" value="{{ q.value }}" aria-label="{{ q.label }} slider" sc-camel-on-change="{{ q.onChange }}" sc-camel-on-double-click="{{ q.onReset }}" style="flex:1;min-width:0"><input value="{{ q.num }}" title="{{ q.numTitle }}" sc-camel-on-mouse-down="{{ q.onNumDown }}" sc-camel-on-double-click="{{ q.onNumReset }}" aria-label="{{ q.label }}" inputmode="decimal" sc-camel-spell-check="false" sc-camel-on-focus="{{ q.onNumFocus }}" sc-camel-on-change="{{ q.onNum }}" sc-camel-on-blur="{{ q.onNumBlur }}" sc-camel-on-key-down="{{ q.onNumKey }}" style="font-family:var(--font-mono);font-size:11px;color:var(--fg);flex:0 0 52px;width:52px;min-width:0;text-align:right;background:var(--input-bg);border:1px solid var(--border);border-radius:3px;padding:3px 5px;outline:none;cursor:ew-resize" style-hover="border-color:var(--border-light)" style-focus="border-color:var(--accent);cursor:text"><span style="flex:0 0 18px"><sc-if value="{{ q.hasSide }}"><button sc-camel-on-click="{{ q.onSide }}" title="{{ q.sideTitle }}" aria-label="{{ q.sideLabel }}" style="border:0;background:transparent;font:inherit;font-size:13px;line-height:1;width:18px;height:22px;padding:0;cursor:pointer;color:{{ q.sideColor }}" style-hover="color:var(--accent)">{{ q.side }}</button></sc-if></span></div></sc-if>
<sc-if value="{{ q.isChoice }}"><div title="{{ q.title }}" style="display:flex;align-items:center;gap:6px;min-height:28px"><span style="flex:0 0 68px;font-size:11px;line-height:1.2;color:var(--fg-dim)">{{ q.label }}</span><sc-raw-select value="{{ q.value }}" aria-label="{{ q.label }}" sc-camel-on-change="{{ q.onChange }}" style="${FIELD};flex:1;padding:5px 7px"><sc-for list="{{ q.options }}" as="op" hint-placeholder-count="0"><option value="{{ op.v }}">{{ op.label }}</option></sc-for></sc-raw-select></div></sc-if>
<sc-if value="{{ q.isColor }}"><div style="display:flex;align-items:center;gap:6px;min-height:30px"><span style="flex:0 0 68px;font-size:11px;line-height:1.2;color:var(--fg-dim)">{{ q.label }}</span><div style="flex:1;display:flex;gap:5px;flex-wrap:wrap"><sc-for list="{{ q.items }}" as="sw" hint-placeholder-count="0"><button data-film="" sc-camel-on-click="{{ sw.onClick }}" title="{{ sw.label }}" aria-label="{{ sw.full }}" style="width:18px;height:18px;border-radius:50%;background:{{ sw.c }};box-shadow:{{ sw.ring }};border:1px solid var(--border);cursor:pointer;padding:0;color:var(--muted);font-size:11px;line-height:1">{{ sw.glyph }}</button></sc-for></div></div></sc-if>
</div></sc-for>
<sc-if value="{{ r.hasKeys }}"><div style="position:relative;height:18px;margin:2px 6px 0"><div style="position:absolute;left:0;right:0;top:8px;height:2px;border-radius:1px;background:var(--border-light)"></div><div style="position:absolute;top:2px;width:1px;height:14px;background:var(--accent);left:{{ r.nowX }}"></div><sc-for list="{{ r.keys }}" as="ky" hint-placeholder-count="0"><button data-fx-key="" sc-camel-on-click="{{ ky.onClick }}" title="{{ ky.title }}" aria-label="{{ ky.title }}" style="position:absolute;top:0;left:{{ ky.left }};transform:translateX(-50%);border:0;background:transparent;color:{{ ky.color }};font:inherit;font-size:12px;line-height:18px;width:14px;height:18px;padding:0;cursor:pointer">◆</button></sc-for></div></sc-if>
<sc-if value="{{ r.hasNear }}"><div style="display:flex;align-items:center;gap:6px;min-height:28px"><span style="flex:0 0 68px;font-size:11px;line-height:1.2;color:var(--fg-dim)">Into this key</span><sc-raw-select value="{{ r.ease }}" aria-label="Into this key" sc-camel-on-change="{{ r.onEase }}" style="${FIELD};flex:1;padding:5px 7px"><sc-for list="{{ r.eases }}" as="op" hint-placeholder-count="0"><option value="{{ op.v }}">{{ op.label }}</option></sc-for></sc-raw-select></div></sc-if>
<sc-if value="{{ r.hasNote }}"><span style="font-size:11px;color:var(--muted);line-height:1.45">{{ r.note }}</span></sc-if>
<button sc-camel-on-click="{{ r.onReset }}" style="align-self:flex-start;border:0;background:transparent;color:var(--muted);font:inherit;font-size:11px;padding:3px 0;cursor:pointer" style-hover="color:var(--fg)">↺ Reset settings</button></div></sc-if>
</div><div style="height:2px;border-radius:1px;background:{{ r.lineEnd }}"></div></div></sc-for></div>`);
X.block('fxsave',String.raw`<div style="display:flex;gap:6px"><input value="{{ bk.name }}" sc-camel-on-change="{{ bk.onName }}" sc-camel-on-key-down="{{ bk.onKey }}" placeholder="Preset name" aria-label="Preset name" maxlength="60" sc-camel-spell-check="false" style="${FIELD};flex:1" style-focus="border-color:var(--accent)"><button sc-camel-on-click="{{ bk.onSave }}" title="Save this stack to use on other clips" style="${BTN}" style-hover="border-color:var(--accent)">{{ bk.text }}</button></div>`);
})();
