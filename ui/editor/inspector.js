/* Right side of the video editor: the settings of the selected clips. Numbers are typed or dragged, several clips
   change together, settings are copied from clip to clip. Mixed into the panel component (logic.js). */
{
// Which kinds of clip a setting is for. One that is not listed goes to clips of the same kind as the first selected one.
const PICTURE=['video','image'],SEEN=['video','image','text'],HEARD=['video','audio'],FOR={};
for(const[kinds,keys]of [[['text'],'text font weight size color outline outlineColor bg align ty glow tanim gradient tracking leading shadows'],[HEARD,'speed volume muted gainDb pan inserts fadeInCurve fadeOutCurve'],
  [['video','image','text','audio'],'fadeIn fadeOut'],[PICTURE,'fit flip crop corners masks key sx sy ax ay skx sky'],[SEEN,'exp con sat temp opacity blend effect fx trans transDur transOut transOutDur anim scale x y rot']])for(const k of keys.split(' '))FOR[k]=kinds;
// Copied from clip to clip: how it looks and sounds. What it shows and when (words, media, place, trim, speed) stays.
const COPIED=Object.keys(FOR).filter(k=>k!=='text'&&k!=='speed');
// What the Before button takes away; on the Transform tab also where the clip sits.
const BEFORE={exp:1,con:1,sat:1,temp:0,effect:'none',fx:undefined,masks:undefined,key:undefined},UNSHAPED={crop:undefined,sx:undefined,sy:undefined,ax:undefined,ay:undefined,skx:undefined,sky:undefined,corners:undefined},BEFORE_PLACE={scale:1,x:0,y:0,rot:0,flip:false,...UNSHAPED};
// Every clip has always stored these; any other setting is only stored when it is not at its default.
const STORED=new Set([...Object.keys(CLIP0),'size','outline','ty']);
const MIXED='Mixed',tidyNum=v=>Math.round(v*1e5)/1e5;
window.IMKInspectorMixin=Base=>class extends Base{
  // ---------- changing the selected clips ----------
  suits(c,key,first){const k=this.kindOf(c);return FOR[key]?FOR[key].includes(k):!first||k===this.kindOf(first)}
  // Values that are undefined leave the clip: a setting at its default is not stored.
  patched(c,patch){const n={...c,...patch};for(const k in patch)if(patch[k]===undefined)delete n[k];return n}
  unlocked(ids){const all=this.state.clips.filter(c=>ids.includes(c.id)),open=all.filter(c=>!this.laneOf(c).lock);if(all.length&&!open.length)this.toast('This track is locked');return open}
  // One press of the mouse is one undo step, however long it takes; without one, changes in quick succession are.
  oneStep(){const pull=this.gzDrag;if(pull){if(!pull.stepped)this.commitHistory();pull.stepped=true;return}
    const press=this.ptrDown||0;if(press){if(this.press!==press)this.commitHistory();this.press=press;return}
    if(!this.burst)this.commitHistory();clearTimeout(this.burst);this.burst=setTimeout(()=>{this.burst=null},600)}
  // patch: values, or clip => values. Every selected clip takes the settings that suit it; locked tracks keep theirs.
  setPicked(patch,ids=this.state.sel){const first=this.state.clips.find(c=>c.id===ids[0]),next=new Map();
    for(const c of this.unlocked(ids)){const mine=Object.entries(typeof patch==='function'?patch(c):patch).filter(([k])=>this.suits(c,k,first));if(mine.length)next.set(c.id,Object.fromEntries(mine))}
    if(!next.size)return 0;this.oneStep();this.setState(st=>({clips:this.resolve(st.clips.map(c=>next.has(c.id)?this.patched(c,next.get(c.id)):c))}));return next.size}
  // ---------- numbers: f = {ids, key, mult, unit, step, def, flip, limits, part, also} ----------
  // flip: the field shows the opposite of what is stored (transparency is 1 - opacity). limits: [lo, hi] or clip => [lo, hi].
  // part: one number inside an object (crop.l). also(clip, value): what has to change along with it.
  limitOf(c,key,own){let[lo,hi]=(typeof own==='function'?own(c):own)||LIMITS[key]||[-1e6,1e6];if(key==='speed')hi=Math.min(hi,Math.max(1,(c.out-c.in)*30));if(key==='fadeIn'||key==='fadeOut')hi=Math.min(hi,clen(c));return[lo,hi]}
  numOf(c,f){const v=f.part?c[f.key]?.[f.part]:c[f.key];return v!=null?v:f.def}
  numPatch(c,f,want,held){const[lo,hi]=this.limitOf(c,f.key,f.limits),v=tidyNum(clamp(want,lo,hi));if(held&&Math.abs(v-want)>1e-4)held.push([lo,hi]);
    if(f.part){const all={l:0,t:0,r:0,b:0,...c[f.key],[f.part]:v};return{[f.key]:Object.values(all).some(Boolean)?all:undefined}}
    return{...f.also?.(c,v),[f.key]:v===f.def&&!STORED.has(f.key)?undefined:v}}
  // next: the value now -> the value wanted, for each clip.
  setNum(f,next){const held=[],n=this.setPicked(c=>this.suits(c,f.key,this.state.clips.find(q=>q.id===f.ids[0]))?this.numPatch(c,f,next(this.numOf(c,f)),held):{},f.ids);
    if(held.length){const r=v=>Math.round((f.flip?1-v:v)*f.mult*100)/100+f.unit,[lo,hi]=held[0],ends=[r(lo),r(hi)];if(f.flip)ends.reverse();this.toast('Goes from '+ends[0]+' to '+ends[1])}return n}
  // Typed text -> stored value: 8x for speed and scale, 12f / 500ms / 1:30 for times.
  numValue(text,f){const t=String(text||'').trim().toLowerCase().replace(',','.'),n=parseFloat(t);if(!Number.isFinite(n))return NaN;let v=n/f.mult;
    if(f.mult===100&&/[x×]$/.test(t))v=n;
    if(f.unit==='s'){const m=t.match(/^(\d+):(\d+(?:\.\d+)?)$/);if(m)v=+m[1]*60+ +m[2];else if(/ms$/.test(t))v=n/1000;else if(/f(r|rames?)?$/.test(t))v=n/30}
    return f.flip?1-v:v}
  numCommit=()=>{const q=this.state.numEdit,skip=this.numSkip;this.numSkip=false;if(!q)return;this.setState({numEdit:null});if(skip||q.text===q.from||!q.text.trim())return;
    const v=this.numValue(q.text,q.f);if(Number.isFinite(v))this.setNum(q.f,()=>v);else this.toast('Type a number, like '+(q.from||'100')+q.f.unit)};
  numField(c,f){const id=c.id+'.'+f.key+(f.part||''),q=this.state.numEdit,mixed=this.isMixed(f.key,f.def,f.part),v=this.numOf(c,f),text=n=>String(+((f.flip?1-n:n)*f.mult).toFixed(2)),raw=mixed?'':text(v),sign=f.flip?-1:1,edit=t=>({id,f,from:raw,text:t});
    return{num:q&&q.id===id?q.text:mixed?MIXED:(Math.round((f.flip?1-v:v)*f.mult*10)/10)+f.unit,numHint:mixed?MIXED:'',numTitle:'Drag to change, Shift for fine steps. Click to type any value, ↑ ↓ to step, double-click to reset.',
      onNumDown:e=>this.numDown(e,f),onNumReset:e=>{const el=e.currentTarget,q=this.state.numEdit;if(q&&q.text!==q.from)return;if(document.activeElement===el){this.numSkip=true;el.blur()}this.setNum(f,()=>f.def)},
      onNumFocus:e=>{const el=e.currentTarget;this.setState({numEdit:edit(raw)});setTimeout(()=>{if(document.activeElement===el)el.select()},0)},onNum:e=>{const t=e.target.value;this.setState(s=>({numEdit:s.numEdit&&s.numEdit.id===id?{...s.numEdit,text:t}:edit(t)}))},onNumBlur:this.numCommit,
      onNumKey:e=>{if(e.key==='Enter'){e.currentTarget.blur();return}if(e.key==='Escape'){this.numSkip=true;e.currentTarget.blur();return}if(e.key!=='ArrowUp'&&e.key!=='ArrowDown')return;e.preventDefault();
        // A number typed but not entered yet is the start for every clip; otherwise each clip steps from its own.
        const now=this.state.numEdit,typed=now&&now.id===id&&now.text!==now.from?this.numValue(now.text,f):NaN,d=f.step*(e.shiftKey?10:1)/f.mult*(e.key==='ArrowUp'?1:-1)*sign;
        if(!this.setNum(f,was=>(Number.isFinite(typed)?typed:was)+d))return;
        this.setState(s=>{const p=s.clips.find(q=>q.id===c.id),t=p&&!(mixed&&!Number.isFinite(typed))?text(this.numOf(p,f)):'';return{numEdit:{...edit(t),from:t}}})}}}
  // ---------- dragging on a number: always worked out from the values at the start, so going back gives them back ----------
  numDown(e,f){const el=e.currentTarget;if(e.button||document.activeElement===el)return;e.preventDefault();document.activeElement?.blur?.();window.focus();this.scrubEnd?.();
    const x0=e.clientX,step=Math.min(f.step,1)/f.mult*(f.flip?-1:1);let last=x0,way=0,from=null,starts=null;
    const move=ev=>{if(!ev.buttons){end();return}const dx=ev.clientX-last;
      if(!from){if(Math.abs(ev.clientX-x0)<3)return;const first=this.state.clips.find(c=>c.id===f.ids[0]),open=this.unlocked(f.ids).filter(c=>this.suits(c,f.key,first));if(!open.length){stop();return}
        this.commitHistory();this.scrubbing=true;from=new Map(open.map(c=>[c.id,c]));starts=new Map(this.state.clips.map(c=>[c.id,c.start]))}
      last=ev.clientX;way+=dx*(ev.shiftKey?.1:1);const d=tidyNum(way*step);
      put(b=>this.numPatch(b,f,this.numOf(b,f)+d))};
    const put=make=>this.setState(st=>({clips:this.resolve(st.clips.map(c=>{const b=from.get(c.id),start=starts.has(c.id)?starts.get(c.id):c.start;return b?this.patched({...c,start},make(b)):start===c.start?c:{...c,start}}))}));
    const key=ev=>{if(ev.key==='Shift')return;if(ev.key==='Escape'){ev.preventDefault();ev.stopPropagation();if(from)put(b=>Object.fromEntries(Object.keys(this.numPatch(b,f,this.numOf(b,f))).map(k=>[k,b[k]])));stop()}else stop()};
    const stop=()=>{window.removeEventListener('mousemove',move);window.removeEventListener('mouseup',end);window.removeEventListener('blur',stop);window.removeEventListener('keydown',key,true);this.scrubEnd=null;if(!from)return;
      this.scrubbing=false;this.setState({},()=>this.commitHistory())};
    const end=()=>{const click=!from;stop();if(click)el.focus()};
    this.scrubEnd=stop;window.addEventListener('mousemove',move);window.addEventListener('mouseup',end);window.addEventListener('blur',stop);window.addEventListener('keydown',key,true)}
  // Nothing in the middle of a drag becomes a step of its own; a teammate's change ends the drag first.
  commitHistory(source){return this.scrubbing&&source!=='ai'?null:super.commitHistory(source)}
  mergeServer(p){this.scrubEnd?.();return super.mergeServer(p)}
  // ---------- several clips with different values ----------
  isMixed(key,def,part){const s=this.state,ids=s.sel;if(ids.length<2)return false;const first=this.selClip();if(!first)return false;const of=c=>this.numOf(c,{key,def,part}),v=of(first);return s.clips.some(c=>c!==first&&ids.includes(c.id)&&this.suits(c,key,first)&&of(c)!==v)}
  // ---------- copy and paste settings, before and after ----------
  copySettings=()=>{const c=this.selClip();if(!c){this.toast('Select a clip first');return}const values={};for(const k of COPIED)if(this.suits(c,k)&&c[k]!==undefined)values[k]=c[k];
    this.copiedLook={kind:this.kindOf(c),values:JSON.parse(JSON.stringify(values))};this.toast('Settings copied');this.setState({lookCopied:true})};
  pasteSettings=()=>{const q=this.copiedLook;if(!q){this.toast('Copy the settings of a clip first');return}if(!this.selClip()){this.toast('Select a clip first');return}
    const n=this.setPicked(c=>{const mine=JSON.parse(JSON.stringify(q.values)),out={};for(const k of COPIED)if(FOR[k].includes(q.kind)&&FOR[k].includes(this.kindOf(c)))out[k]=k in mine?mine[k]:CLIP0[k];
      for(const k of ['fadeIn','fadeOut'])if(out[k])out[k]=clamp(out[k],...this.limitOf(c,k));return out});
    if(n)this.toast('Settings pasted to '+(n===1?'1 clip':n+' clips'))};
  // Held down: the preview shows the selected clips as they were without their colours and effects.
  compare(on){const ids=on?new Set(this.state.sel):null;if(!on&&!this.beforeIds)return;this.beforeIds=ids;this.dirty=true;this.setState({comparing:!!on});
    if(on){const off=()=>{window.removeEventListener('pointerup',off);window.removeEventListener('blur',off);this.compare(false)};window.addEventListener('pointerup',off);window.addEventListener('blur',off)}}
  composite(x,c,...rest){return super.composite(x,this.beforeIds?.has(c.id)?this.patched(c,{...BEFORE,...(this.state.rTab==='transform'?BEFORE_PLACE:{})}):c,...rest)}
  // ---------- where clips sit on the frame ----------
  frameSize(){return ASPECTS[this.state.aspect||'16:9']||ASPECTS['16:9']}
  // The clip where it stands without its animation.
  boxOf(c){const[W,H]=this.frameSize();return this.gzBox({...c,anim:null},W,H)}
  // to: left center right top middle bottom, or spread_x / spread_y (equal distances, the outer two stay). Same as imk_clip_align.
  lineUp(to){const[W,H]=this.frameSize(),rows=[];for(const c of this.unlocked(this.state.sel)){const b=this.kindOf(c)==='audio'?null:this.boxOf(c);if(!b)continue;const xs=b.corners.map(p=>p[0]/W),ys=b.corners.map(p=>p[1]/H);rows.push({c,l:Math.min(...xs),r:Math.max(...xs),t:Math.min(...ys),b:Math.max(...ys)})}
    const go=new Map(),spread=to.startsWith('spread'),across=to==='spread_x',mid=q=>across?(q.l+q.r)/2:(q.t+q.b)/2;if(!rows.length)return;
    if(spread){if(rows.length<3){this.toast('Select three clips or more');return}rows.sort((a,b)=>mid(a)-mid(b));const a=mid(rows[0]),z=mid(rows[rows.length-1]);rows.forEach((q,i)=>{const d=a+(z-a)*i/(rows.length-1)-mid(q);go.set(q.c.id,across?[d,0]:[0,d])})}
    else for(const q of rows)go.set(q.c.id,{left:[-q.l,0],center:[.5-(q.l+q.r)/2,0],right:[1-q.r,0],top:[0,-q.t],middle:[0,.5-(q.t+q.b)/2],bottom:[0,1-q.b]}[to]);
    this.setPicked(c=>{const d=go.get(c.id);return d?{x:Math.round(((c.x||0)+d[0]*100)*1e4)/1e4,y:Math.round(((c.y||0)+d[1]*100)*1e4)/1e4}:{}})}
  transformBlocks(s,sc,{S,SG,set,cur1,anTiles}){
    const text=this.kindOf(sc)==='text',mode=text?'place':['crop','shape'].includes(s.xfMode)?s.xfMode:'place',shape=window.IMKShape;
    const head=text?[]:[Bk('seg',{label:'',opts:seg([['place','Place'],['crop','Crop'],['shape','Shape']],mode,k=>this.setState({xfMode:k}))})];
    if(mode==='crop'){const edge=(label,part,other)=>S(label,'crop',0,90,1,100,'%',0,null,{part,limits:c=>[0,Math.round((.99-(c.crop?.[other]||0))*1e4)/1e4]});
      return[...head,edge('Left','l','r'),edge('Top','t','b'),edge('Right','r','l'),edge('Bottom','b','t'),Bk('button',{text:'↺  Reset crop',onClick:()=>set({crop:undefined})}),Bk('note',{text:'Or drag the square handles in the preview.'})]}
    if(mode==='shape'){const skew={limits:[-75,75]};
      return[...head,S('Skew X','skx',-45,45,1,1,'°',0,null,skew),S('Skew Y','sky',-45,45,1,1,'°',0,null,skew),Bk('note',{text:'Drag the round corners in the preview to fit the picture onto a sign or a screen.'}),Bk('button',{text:'↺  Reset shape',onClick:()=>set({skx:undefined,sky:undefined,corners:undefined})})]}
    // The picture stays where it is while its anchor moves.
    const pivot=(label,key)=>S(label,key,0,100,1,100,'%',.5,null,{limits:[0,1],also:(c,v)=>{const[W,H]=this.frameSize(),b=this.boxOf(c);if(!b||!b.w)return{};const to=shape.anchorTo(c,key==='ax'?v:c.ax??.5,key==='ay'?v:c.ay??.5,b.w,b.h,W,H);return{x:to.x,y:to.y}}});
    const lines=[[['left','Left'],['center','Center'],['right','Right']],[['top','Top'],['middle','Middle'],['bottom','Bottom']],...(s.sel.length>2?[[['spread_x','Spread ↔'],['spread_y','Spread ↕']]]:[])];
    return[...head,S('Scale','scale',25,300,1,100,'%',1),...(text?[]:[S('Width','sx',10,300,1,100,'%',1,null,{limits:[.01,10]}),S('Height','sy',10,300,1,100,'%',1,null,{limits:[.01,10]})]),S('Position X','x',-50,50,.5,1,'%',0),S('Position Y','y',-50,50,.5,1,'%',0),S('Rotation','rot',-180,180,1,1,'°',0),
      ...(text?[]:[pivot('Anchor X','ax'),pivot('Anchor Y','ay'),SG('Fit',[['contain','Fit'],['cover','Fill']],cur1('fit','contain'),k=>set({fit:k})),SG('Flip',[[false,'Normal'],[true,'Mirrored']],cur1('flip',false),k=>set({flip:k}))]),
      ...lines.map((row,i)=>Bk('seg',{label:i?'':'Line up',opts:seg(row,null,k=>this.lineUp(k))})),Bk('button',{text:'↺  Reset transform',onClick:()=>set({scale:1,x:0,y:0,rot:0,flip:false,...UNSHAPED})}),
      Bk('note',{text:'Animation: how it moves while on screen. Drag it in the preview to place it; the animation plays around that spot.'}),Bk('tiles',{min:'86px',items:anTiles})]}
  applyEffect(id){const c=this.selClip();if(!c||this.kindOf(c)==='audio'){this.toast('Select a video, image or text clip first');return}this.setPicked({effect:id});this.setState({rOpen:true})}
  applyAnim(id){const c=this.selClip();if(!c||this.kindOf(c)==='audio'){this.toast('Select a clip first');return}
    if(this.setPicked(q=>({anim:id==='none'?[]:(window.IMKAnim&&window.IMKAnim.preset(id,clen(q)))||[]}))&&id!=='none')this.tryAnim(c,id)}
  // A picked animation plays once, then the playhead rests where the clip is in full view: at the start of a Pop in there is nothing to see.
  tryAnim(c,name){const s=this.state,L=clen(c);if(s.playing||IMK.live||L<.3)return;const out=name.endsWith('Out'),loop=['float','pulse','wiggle','kenBurns'].includes(name),here=clamp(this.tNow-c.start,0,L-.05);
    const from=out?Math.max(0,L-1):loop?Math.min(here,Math.max(0,L-2)):0,to=Math.min(L-.02,from+(loop?2:1));if((s.inPt!=null&&c.start+from<s.inPt)||(s.outPt!=null&&c.start+to>s.outPt))return;
    this.seek(c.start+from);this.play();this.trial={to:c.start+to,back:c.start+(loop?here:out?Math.max(0,L-1):Math.min(1,L-.05))}}
  applyOutro(id){const c=this.selClip();if(!c||this.kindOf(c)==='audio'){this.toast('Select a clip first');return}this.setPicked(q=>({transOut:id,transOutDur:q.transOutDur||.5}))}
  applyTrans(id){if(this.state.trEdge==='out'){if(OUTROS.some(([k])=>k===id))return this.applyOutro(id);this.toast('Outros can fade out, fade to black or white, or pixelate out');return}const c=this.selClip();if(!c||this.kindOf(c)==='audio'){this.toast('Select a clip, or click ⇄ between two clips');return}this.setPicked(q=>({trans:id,transDur:q.transDur||.5}))}
  applyFilter(v){const c=this.selClip();if(!c||this.kindOf(c)==='audio'){this.toast('Select a video or image clip first');return}this.setPicked(v)}
  // The right side: the settings of the selected clip, by tab.
  inspectorVals(s,{media,clips,lanes,dur,isT,sc,scKind,scM,fxTiles,trTiles,anTiles,outTiles}){
    const GR={exp:'linear-gradient(90deg,var(--bg-hover),var(--fg))',con:'linear-gradient(90deg,var(--fg-dim),var(--fg))',sat:'linear-gradient(90deg,var(--blue),var(--green))',temp:'linear-gradient(90deg,var(--blue),var(--fg-dim),var(--amber))'};
    let rightBlocks=[],rTabs=[],rightTitle='Properties',rightKey='none';
    if(sc){
      // S(label, key, slider from, to, step, shown = stored x mult, unit, default, track colour, {limits, flip, part, also}: see numOf)
      const ids=s.sel,set=patch=>this.setPicked(patch),S=(label,key,min,max,step,mult,unit,def,track,{limits,flip=false,part,also}={})=>{const f={ids,key,mult,unit,step,def,flip,limits,part,also},v=this.numOf(sc,f),n=this.numField(sc,f);
        return Bk('slider',{label,value:+((flip?1-v:v)*mult).toFixed(2),val:n.num,...n,min,max,step,track:track||'var(--border-light)',onChange:e=>{const to=+e.target.value/mult;this.setNum(f,()=>flip?1-to:to)},onReset:()=>this.setNum(f,()=>def)})};
      // The value for a group of buttons; clips that differ light up none of them.
      const cur1=(key,def)=>this.isMixed(key,def)?MIXED:sc[key]!=null?sc[key]:def;
      const SG=(label,opts,cur,fn)=>Bk('seg',{label,opts:seg(opts,cur,fn)});
      const swatch=(label,key,list,none)=>Bk('sw',{label,items:[...(none?[{c:'transparent',glyph:'⌀',label:'None',ring:!cur1(key,null)?RING:'none',onClick:()=>set({[key]:null})}]:[]),...list.map(c=>({c,glyph:'',label:c,ring:cur1(key,null)===c?RING:'none',onClick:()=>set({[key]:c})}))]});
      const P={adjust:['Adjust colors',[S('Exposure','exp',50,150,1,100,'%',1,GR.exp),S('Contrast','con',50,150,1,100,'%',1,GR.con),S('Saturation','sat',0,200,1,100,'%',1,GR.sat),S('Temperature','temp',-100,100,1,1,'',0,GR.temp),
          S('Transparency','opacity',0,100,1,100,'%',1,null,{flip:true}),
          Bk('select',{label:'Blend mode',value:cur1('blend','source-over'),onChange:e=>{if(e.target.value!==MIXED)set({blend:e.target.value})},options:[...(cur1('blend','source-over')===MIXED?[[MIXED,MIXED]]:[]),...BLENDS].map(([v,l])=>({v,label:l}))}),Bk('button',{text:'↺  Reset',onClick:()=>set({exp:1,con:1,sat:1,temp:0,opacity:1,blend:'source-over'})})]],
        effects:['Effects',[Bk('tiles',{min:'68px',items:fxTiles})]],
        fade:['Fade',[S('Fade in','fadeIn',0,3,.1,1,'s',0),S('Fade out','fadeOut',0,3,.1,1,'s',0),Bk('note',{text:'Fades ramp opacity and audio together.'})]],
        transition:['Transition',[SG('Edge',[['in','In · how it starts'],['out','Out · how it ends']],s.trEdge==='out'?'out':'in',k=>this.setState({trEdge:k})),
          ...(s.trEdge==='out'?[Bk('tiles',{min:'68px',items:outTiles}),S('Outro length','transOutDur',.1,3,.05,1,'s',.5),Bk('note',{text:'How this clip leaves over its last seconds. Use it on the last shot for the ending, or before a gap.'})]
            :[Bk('tiles',{min:'68px',items:trTiles}),S('Blend length','transDur',.1,2,.05,1,'s',.5),Bk('note',{text:'Blends from the clip before. On the first clip it is the intro, from black. A longer blend mixes the two shots for longer.'})])]],
        speed:['Speed',[S('Speed','speed',25,400,5,100,'%',1),SG('Presets',[[.25,'0.25×'],[.5,'0.5×'],[1,'1×'],[1.5,'1.5×'],[2,'2×'],[4,'4×'],[8,'8×'],[16,'16×']],cur1('speed',1),k=>this.setNum({ids,key:'speed',mult:100,unit:'%',step:5,def:1},()=>k)),Bk('note',{text:'Clip length on timeline: '+clen(sc).toFixed(2)+'s. Type a speed for anything from 5% to 10000%.'})]],
        audio:['Audio',[S('Volume','volume',0,100,1,100,'%',1),SG('Mute',[[false,'Off'],[true,'On']],cur1('muted',false),k=>set({muted:k})),S('Fade in','fadeIn',0,3,.1,1,'s',0),S('Fade out','fadeOut',0,3,.1,1,'s',0)]],
        transform:['Transform',scKind==='audio'?[]:this.transformBlocks(s,sc,{S,SG,set,cur1,anTiles})],
        text:['Text',[Bk('text',{label:'Content',value:sc.text||'',onChange:e=>this.setClip(sc.id,{text:e.target.value})}),SG('Font',FONTS,cur1('font','Geist'),k=>set({font:k})),S('Size','size',16,220,1,1,'px',56),swatch('Color','color',COLORS,false),S('Outline','outline',0,16,1,1,'px',0),swatch('Outline color','outlineColor',COLORS,false),swatch('Background','bg',['color-mix(in srgb, var(--bg) 75%, transparent)',...COLORS],true),SG('Align',[['left','Left'],['center','Center'],['right','Right']],cur1('align','center'),k=>set({align:k})),S('Vertical position','ty',5,95,1,100,'%',.5),SG('Glow',[[false,'Off'],[true,'On']],cur1('glow',false),k=>set({glow:k}))]]};
      rTabs=scKind==='text'?['text','effects','fade','transition','transform','adjust']:scKind==='audio'?['audio','speed','fade']:scKind==='image'?['adjust','effects','fade','transition','transform']:['adjust','effects','fade','transition','speed','audio','transform'];
      // Tabs other features bring: a known key takes that tab over, a new one goes behind `after` or to the end.
      const own={},kit={Bk,TI,seg,S,SG,swatch,sc,scKind,scM,fxTiles,trTiles,anTiles,outTiles};
      for(const t of EXT.lists.right){if(!t.kinds.includes(scKind)||t.show&&!t.show(this,s,sc))continue;own[t.key]=t;if(!rTabs.includes(t.key)){const i=rTabs.indexOf(t.after);rTabs.splice(i<0?rTabs.length:i+1,0,t.key)}}
      const cur=rTabs.includes(s.rTab)?s.rTab:rTabs[0],mine=own[cur];rightTitle=mine?mine.title||mine.label:P[cur][0];rightBlocks=mine?EXT.guard('settings '+cur,()=>mine.blocks(this,s,sc,kit),[]):P[cur][1];rightKey=cur;
      var rightRail=rTabs.map(k=>({key:k,glyph:own[k]?.glyph||RT[k][0],label:own[k]?.label||RT[k][1],onClick:()=>this.setState({rTab:k,rOpen:true}),bg:s.rOpen&&cur===k?ACC:'transparent',color:s.rOpen&&cur===k?'var(--fg-inverse)':'var(--fg-dim)'}))}
    else{rightTitle='Project';rightBlocks=[Bk('note',{text:'Click a clip on the timeline to adjust colors, add effects, fades, transitions, speed and more.'}),
      Bk('rows',{items:[['Duration',tc(dur)],['Clips',String(clips.length)],['Media',String(media.length)],['Tracks',String(lanes.length)],['Size',s.aspect||'16:9'],['Mode',isT?'Trailer':'Gameplay']].map(([v,k])=>({k,v}))}),
      Bk('rows',{label:'Shortcuts',items:[['Space','Play / pause'],['J K L','Back · stop · play'],['← →','Frame step (⇧ 1s)'],['↑ ↓','Prev / next edit'],['V  B','Select · blade'],['S','Split'],['⌫  ⇧⌫','Delete · ripple'],['⌘D','Duplicate'],['T','Add title'],['M','Marker'],['I  O','In · out'],['⌘Z','Undo'],['⌘A','Select all'],['Drag empty area','Box select'],['⌘ + scroll','Zoom timeline'],['⌘ + / −','Zoom timeline']].map(([k,v])=>({k,v}))})]}
    return{rightBlocks,rightTitle,rightKey,rightRail}}
};
EXT.vals((c,s)=>({copyLook:c.copySettings,pasteLook:c.pasteSettings,noLook:!s.lookCopied,pasteLookFg:s.lookCopied?'var(--fg)':'var(--muted)',compareBg:s.comparing?ACC:'transparent',compareFg:s.comparing?INK:'var(--fg)',
  compareOn:()=>c.compare(true),compareKey:e=>{if(e.key!==' '&&e.key!=='Enter')return;e.preventDefault();e.stopPropagation();if(!e.repeat)c.compare(true)},compareOff:()=>c.compare(false)}));
// Preview only: safe areas (90 % and 80 % of the frame) and thirds, on the overlay that is never recorded.
const GUIDES=[[undefined,'Guides off'],['safe','Safe areas'],['grid','Thirds'],['both','Safe areas and thirds']];
EXT.tool({key:'guides',side:'right',glyph:'⌗',title:'Guides over the preview: safe areas, thirds, both, off',on:(c,s)=>!!s.guides,
  run:(c,s)=>{const[k,name]=GUIDES[(GUIDES.findIndex(q=>q[0]===s.guides)+1)%GUIDES.length];c.setState({guides:k});c.toast(name)}});
// Registered when the component is put together, after every feature's file: keying and masks get the picture as it was
// filmed and the shape comes last, like in the export (backend/transform).
const make=window.IMKInspectorMixin;
window.IMKInspectorMixin=Base=>{const shape=window.IMKShape,mine=c=>c.kind!=='text'&&shape.isShaped(c);
  if(shape){EXT.draw({stage:'source',match:c=>mine(c)&&!!c.corners,run:({src,sw,sh},c,info,panel)=>shape.warp(panel.warpCv||(panel.warpCv=mk(2,2)),src,sw,sh,c)});
    EXT.draw({stage:'place',match:mine,run:(x,c,{w,h})=>shape.place(x,c,w,h)})}
  return make(Base)};
const withClip=(c,s)=>s.tab==='video'&&!!s.sel.length;
EXT.key('Ctrl+Alt+C',c=>c.copySettings(),withClip);EXT.key('Ctrl+Alt+V',c=>c.pasteSettings(),withClip);
}
