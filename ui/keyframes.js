/* Keyframe lanes and curves under the selected clip (Timeline screen). The markup is in template-timeline.js
   (tr.kf), the curves themselves are ui/anim.js = backend/edit/anim.py, so what is drawn is what is exported.

   IMKKeys works on a clip's anim without touching it. split() gives one list per value, [{t, v, e}], where e is
   how the value arrives at that key; join() makes the stored list again. A key is named "scale@0.5000". */
(()=>{
'use strict';
const PROPS=[['scale','Scale',100,'%',0,6],['x','Position X',1,'%',-150,150],['y','Position Y',1,'%',-150,150],['rot','Rotation',1,'°',-1440,1440],['opacity','Opacity',100,'%',0,1]];
const P=Object.fromEntries(PROPS.map(q=>[q[0],q])),r4=v=>Math.round(v*1e4)/1e4,NEAR=1/60,cl=(v,a,b)=>Math.max(a,Math.min(b,v));
const id=(p,t)=>p+'@'+t.toFixed(4),max=()=>window.IMKAnim.MAX_KEYS||32,curves=()=>typeof window.IMKAnim.bezier==='function';
function split(anim){const out={};for(const [p] of PROPS)out[p]=[];for(const k of anim||[])for(const [p] of PROPS)if(typeof k[p]==='number')out[p].push({t:+k.t||0,v:k[p],e:k.ease||'linear'});for(const [p] of PROPS)out[p].sort((a,b)=>a.t-b.t);return out}
// Values that share a time and an ease are stored as one key.
function join(tracks){const rows=new Map();for(const [p] of PROPS)for(const k of tracks[p]||[]){const t=r4(k.t),key=t+'|'+k.e;let row=rows.get(key);if(!row)rows.set(key,row={t,...(k.e!=='linear'?{ease:k.e}:{})});row[p]=r4(k.v)}return[...rows.values()].sort((a,b)=>a.t-b.t)}
const each=(tracks,fn)=>Object.fromEntries(PROPS.map(([p])=>[p,fn(tracks[p]||[],p)]));
function set(tracks,p,t,v){t=r4(t);v=cl(v,P[p][4],P[p][5]);return each(tracks,(l,q)=>{if(q!==p)return l;const at=l.findIndex(k=>Math.abs(k.t-t)<NEAR);if(at>=0)return l.map((k,i)=>i===at?{...k,v}:k);const next=l.find(k=>k.t>t);return[...l,{t,v,e:next?next.e:'linear'}].sort((a,b)=>a.t-b.t)})}
const remove=(tracks,ids)=>each(tracks,(l,p)=>l.filter(k=>!ids.has(id(p,k.t))));
// Picked keys get new times and values; one that lands on another key replaces it.
function change(tracks,ids,fn){const picked=new Set(),out=each(tracks,(l,p)=>{const moved=l.filter(k=>ids.has(id(p,k.t))).map(k=>{const n={...k,...fn(k,p)};n.t=r4(n.t);n.v=cl(n.v,P[p][4],P[p][5]);return n}),rest=l.filter(k=>!ids.has(id(p,k.t))&&!moved.some(m=>Math.abs(m.t-k.t)<1e-3));
  for(const m of moved)picked.add(id(p,m.t));return[...rest,...moved].sort((a,b)=>a.t-b.t)});return{tracks:out,ids:picked}}
function span(tracks,ids){let a=Infinity,b=-Infinity;for(const [p] of PROPS)for(const k of tracks[p])if(ids.has(id(p,k.t))){a=Math.min(a,k.t);b=Math.max(b,k.t)}return[a,b]}
const points=e=>{const m=/^bezier\(([^)]+)\)$/.exec(e);return m?m[1].split(',').map(Number):{in:[.32,0,.67,0],out:[.33,1,.68,1],inOut:[.65,0,.35,1],back:[.34,1.56,.64,1]}[e]||[.3333,.3333,.6667,.6667]};
const bezier=q=>'bezier('+q.map((v,i)=>+(i%2?v:cl(v,0,1)).toFixed(4)).join(',')+')';
// Played backwards, the way into a key becomes the way out of it.
function turned(e){if(e==='in')return'out';if(e==='out')return'in';if(e==='linear'||e==='inOut')return e;if(!curves())return'in';const [a,b,c,d]=points(e);return bezier([1-c,1-d,1-a,1-b])}
function reverse(tracks,ids){const [a,b]=span(tracks,ids);const ease=new Map();for(const [p] of PROPS){const l=tracks[p].filter(k=>ids.has(id(p,k.t)));l.forEach((k,i)=>ease.set(id(p,k.t),i+1<l.length?turned(l[i+1].e):l[0].e))}
  return change(tracks,ids,(k,p)=>({t:a+b-k.t,e:ease.get(id(p,k.t))}))}
window.IMKKeys={PROPS,split,join,set,remove,change,span,reverse,id,points,bezier};

const EXT=window.IMKExt;if(!EXT)return;
const GRAPH=112;
EXT.tool({key:'keys',glyph:'◇',label:'Keys',title:'Keyframes of the selected clip (Shift+K)',side:'right',on:(c,s)=>!!s.kfOpen,run:c=>c.kfToggle()});
const open=(c,s)=>s.tab==='video'&&!!c.kfClip(s),picked=(c,s)=>open(c,s)&&c.kfIds(s).size>0;
EXT.key('Shift+K',c=>c.kfToggle(),(c,s)=>s.tab==='video');
EXT.key(['Delete','Backspace'],c=>c.kfDelete(),picked);EXT.key('Escape',c=>c.setState({kfSel:null}),picked);
EXT.key('Ctrl+C',c=>c.kfCopy(),picked);EXT.key('Ctrl+V',c=>c.kfPaste(),(c,s)=>open(c,s)&&!!c.kfBoard);
EXT.mixin(Base=>class extends Base{
  // The lane stays on its clip until another one is picked: an undo empties the selection.
  kfClip(s=this.state){if(!s.kfOpen)return null;const first=(s.sel||[])[0];if(first)this.kfLast=first;const c=(s.clips||[]).find(q=>q.id===this.kfLast);return c&&!['audio','seq','adjust'].includes(this.kindOf(c))?c:null}
  kfIds(s=this.state){const c=this.kfClip(s),q=s.kfSel;if(!c||!q||q.clip!==c.id||!q.ids.length)return new Set();const tracks=split(c.anim),live=new Set();for(const [p] of PROPS)for(const k of tracks[p])live.add(id(p,k.t));return new Set(q.ids.filter(k=>live.has(k)))}
  kfToggle(){const s=this.state;if(!s.kfOpen){const c=s.clips.find(q=>q.id===s.sel[0]);if(!c||this.kindOf(c)==='audio'){this.toast('Select a video, picture or title first');return}}this.setState({kfOpen:!s.kfOpen,kfSel:null})}
  // Every change of keys goes through here: the length limit, the lock and one undo step (none while dragging).
  kfPut(c,tracks,ids,live){const anim=join(tracks);if(anim.length>max()){this.toast('A clip holds up to '+max()+' keys');return false}
    const put=st=>({clips:st.clips.map(q=>q.id===c.id?{...q,anim}:q),...(ids?{kfSel:{clip:c.id,ids:[...ids]}}:{})});live?this.guarded(put):this.edit(put);return true}
  kfNow(c){return (this.state.playing?this.tNow:this.state.t)-c.start}
  kfAt(c){const t=this.kfNow(c);if(t<-1e-6||t>clen(c)+1e-6){this.toast('Move the playhead over the clip first');return null}return Math.max(0,t)}
  kfAdd(p,at,value){const c=this.kfClip(),t=at!=null?at:c&&this.kfAt(c);if(!c||t==null)return;const v=value!=null?value:window.IMKAnim.value(c.anim,p,t),tracks=set(split(c.anim),p,t,v),k=tracks[p].find(q=>Math.abs(q.t-t)<NEAR);this.kfPut(c,tracks,[id(p,k.t)])}
  // The diamond beside a value: a key at the playhead, or none when there is one.
  kfSwitch(p){const c=this.kfClip(),t=c&&this.kfAt(c);if(!c||t==null)return;const tracks=split(c.anim),k=tracks[p].find(q=>Math.abs(q.t-t)<NEAR);this.setState({kfCurve:p});k?this.kfPut(c,remove(tracks,new Set([id(p,k.t)])),[]):this.kfAdd(p)}
  kfStep(p,way){const c=this.kfClip();if(!c)return;const t=this.kfNow(c),l=split(c.anim)[p],k=way<0?l.filter(q=>q.t<t-1e-3).pop():l.find(q=>q.t>t+1e-3);if(k)this.seek(c.start+k.t)}
  kfDelete(){const c=this.kfClip();if(c)this.kfPut(c,remove(split(c.anim),this.kfIds()),[])}
  kfEase(e){const c=this.kfClip(),ids=this.kfIds();if(!c)return;if(!ids.size){this.toast('Pick a key first');return}const r=change(split(c.anim),ids,()=>({e}));this.kfPut(c,r.tracks,r.ids)}
  kfReverse(){const c=this.kfClip(),ids=this.kfIds();if(!c)return;if(ids.size<2){this.toast('Pick two or more keys to reverse');return}const r=reverse(split(c.anim),ids);this.kfPut(c,r.tracks,r.ids)}
  kfCopy(){const c=this.kfClip(),ids=this.kfIds();if(!c||!ids.size){this.toast('Pick a key first');return}const tracks=split(c.anim),[a]=span(tracks,ids);this.kfBoard=each(tracks,(l,p)=>l.filter(k=>ids.has(id(p,k.t))).map(k=>({...k,t:k.t-a})));this.toast(ids.size===1?'Key copied':ids.size+' keys copied')}
  // Pasted keys start at the playhead; what would fall behind the end of the clip is left out.
  kfPaste(){const c=this.kfClip();if(!c)return;if(!this.kfBoard){this.toast('Copy keys first');return}const at=this.kfAt(c);if(at==null)return;const end=clen(c)+1e-6,ids=new Set();let left=0;
    const tracks=each(split(c.anim),(l,p)=>{const add=this.kfBoard[p].map(k=>({...k,t:r4(k.t+at)})).filter(k=>k.t<=end||!++left);add.forEach(k=>ids.add(id(p,k.t)));return[...l.filter(k=>!add.some(q=>Math.abs(q.t-k.t)<1e-3)),...add].sort((a,b)=>a.t-b.t)});
    if(!ids.size){this.toast('No room for these keys here');return}if(this.kfPut(c,tracks,ids)&&left)this.toast(left+(left===1?' key':' keys')+' did not fit')}
  kfLocked(c){if(!this.laneOf(c).lock)return false;this.toast('This track is locked');return true}
  kfDrag(mv,end){const up=()=>{window.removeEventListener('mousemove',mv);window.removeEventListener('mouseup',up);if(end)end()};window.addEventListener('mousemove',mv);window.addEventListener('mouseup',up)}
  // Drag a key: all picked ones move along. Alt stretches them from the other end. In the curve it also changes the value.
  kfKeyDown(c,p,k,graph){return e=>{if(e.button!==0)return;e.stopPropagation();e.preventDefault();const me=id(p,k.t);let ids=this.kfIds();
    if(e.shiftKey||e.ctrlKey||e.metaKey){ids.has(me)?ids.delete(me):ids.add(me);this.setState({kfSel:{clip:c.id,ids:[...ids]},kfCurve:p});return}
    if(!ids.has(me))ids=new Set([me]);this.setState({kfSel:{clip:c.id,ids:[...ids]},kfCurve:p});if(this.kfLocked(c))return;
    const base=split(c.anim),[a,b]=span(base,ids),L=clen(c),x0=e.clientX,y0=e.clientY,now=this.kfNow(c),others=[0,L,now];for(const [q] of PROPS)for(const o of base[q])if(!ids.has(id(q,o.t)))others.push(o.t);let moved=false;
    this.kfDrag(ev=>{if(!moved&&Math.hypot(ev.clientX-x0,ev.clientY-y0)<3)return;if(!moved){moved=true;this.commitHistory()}const pps=this.state.pps;
      let t=k.t+(ev.clientX-x0)/pps;t=Math.round((c.start+t)*30)/30-c.start;if(this.state.snap){const near=others.filter(o=>Math.abs(o-t)<8/pps).sort((m,n)=>Math.abs(m-t)-Math.abs(n-t))[0];if(near!=null)t=near}
      if(Math.abs(ev.clientX-x0)<3)t=k.t;let time;
      if(ev.altKey&&b-a>1e-6){const from=k.t-a>=b-k.t?a:b,f=Math.max(.02,(cl(t,0,L)-from)/(k.t-from));time=q=>cl(from+(q-from)*f,0,L)}else{const d=cl(t-k.t,-a,L-b);time=q=>q+d}
      const dv=graph&&!ev.altKey?-(ev.clientY-y0)/graph.h*(graph.hi-graph.lo):0,r=change(base,ids,(q,prop)=>({t:time(q.t),v:prop===p?q.v+dv:q.v}));
      if(graph)this.kfFrame=graph;this.kfPut(c,r.tracks,r.ids,true)},()=>{this.kfFrame=null;if(moved)this.setState({})})}}
  // Drag over empty space picks keys; a click moves the playhead there; a double click adds a key.
  kfBoxDown=e=>{if(e.button!==0)return;e.stopPropagation();const c=this.kfClip(),box=e.currentTarget,x0=e.clientX,y0=e.clientY,base=e.shiftKey?[...this.kfIds()]:[],r=box.getBoundingClientRect();let moved=false;
    this.kfDrag(ev=>{if(!moved&&Math.hypot(ev.clientX-x0,ev.clientY-y0)<4)return;moved=true;const [l,h]=[Math.min(x0,ev.clientX),Math.max(x0,ev.clientX)],[t,b]=[Math.min(y0,ev.clientY),Math.max(y0,ev.clientY)];
      const hit=[...box.querySelectorAll('[data-key]')].filter(el=>{const q=el.getBoundingClientRect(),x=q.left+q.width/2,y=q.top+q.height/2;return x>=l&&x<=h&&y>=t&&y<=b}).map(el=>el.getAttribute('data-key'));
      this.setState({kfSel:{clip:c.id,ids:[...new Set([...base,...hit])]},kfBox:{l:l-r.left+'px',t:t-r.top+'px',w:h-l+'px',h:b-t+'px'}})},
     ()=>{if(moved)this.setState({kfBox:null});else{this.setState({kfSel:null});this.seek((x0-r.left)/this.state.pps)}})};
  kfRowTwice(c,p){return e=>{e.stopPropagation();if(this.kfLocked(c))return;const t=(e.clientX-e.currentTarget.getBoundingClientRect().left)/this.state.pps-c.start;if(t>=0&&t<=clen(c))this.kfAdd(p,Math.round(t*30)/30)}}
  kfHandleDown(c,p,k,which,frame){return e=>{if(e.button!==0)return;e.stopPropagation();e.preventDefault();if(this.kfLocked(c))return;const base=split(c.anim),l=base[p],i=l.findIndex(q=>q.t===k.t),a=l[i-1],q=points(k.e),x0=e.clientX,y0=e.clientY,ids=new Set([id(p,k.t)]);let moved=false;
    this.kfDrag(ev=>{if(!moved){moved=true;this.commitHistory()}const n=q.slice(),dv=k.v-a.v;n[which*2]=cl(q[which*2]+(ev.clientX-x0)/this.state.pps/(k.t-a.t),0,1);if(Math.abs(dv)>1e-9)n[which*2+1]=cl(q[which*2+1]-(ev.clientY-y0)/frame.h*(frame.hi-frame.lo)/dv,-2,3);
      this.kfFrame=frame;this.kfPut(c,change(base,ids,()=>({e:bezier(n)})).tracks,null,true)},()=>{this.kfFrame=null;if(moved)this.setState({})})}}
  // Typed value of a row: a key at the playhead with that value.
  kfTyped(p){const q=this.state.kfEdit;if(!q||q.p!==p)return;this.setState({kfEdit:null});if(q.text===q.from)return;const v=parseFloat(String(q.text).replace(',','.')),[,,mult,unit,lo,hi]=P[p];if(!Number.isFinite(v))return;if(v/mult<lo||v/mult>hi)this.toast('Goes from '+lo*mult+unit+' to '+hi*mult+unit);this.kfAdd(p,null,v/mult)}
  kfVals(s,l,pps){const c=this.kfClip(s);if(!c||c.track!==l.id)return null;const A=window.IMKAnim,tracks=split(c.anim),L=clen(c),now=(s.playing?this.tNow:s.t)-c.start,at=cl(now,0,L),over=now>=-1e-6&&now<=L+1e-6,ids=this.kfIds(s);
    const curve=s.kfCurve||(PROPS.find(([p])=>tracks[p].length)||PROPS[0])[0],show=(p,v)=>+(v*P[p][2]).toFixed(1)+P[p][3];
    const rows=PROPS.map(([p,label])=>{const list=tracks[p],here=over&&list.some(k=>Math.abs(k.t-now)<NEAR),q=s.kfEdit&&s.kfEdit.p===p?s.kfEdit:null,shown=show(p,A.value(c.anim,p,at));
      return{p,label,on:p===curve,color:p===curve?'var(--fg)':'var(--fg-dim)',bg:p===curve?'color-mix(in srgb, var(--accent) 8%, transparent)':'transparent',has:here,glyph:here?'◆':'◇',dia:here?ACC:list.length?'var(--fg)':'var(--muted)',addTitle:here?'Remove the key at the playhead':'Add a key at the playhead',val:q?q.text:shown,
        onPick:()=>this.setState({kfCurve:p}),onAdd:()=>this.kfSwitch(p),onPrev:()=>this.kfStep(p,-1),onNext:()=>this.kfStep(p,1),onTwice:this.kfRowTwice(c,p),
        onFocus:e=>{const el=e.currentTarget;this.setState({kfEdit:{p,text:shown,from:shown},kfCurve:p});setTimeout(()=>{try{el.select()}catch(_){}},0)},onType:e=>this.setState({kfEdit:{p,text:e.target.value,from:q?q.from:shown}}),onBlur:()=>this.kfTyped(p),
        onKey:e=>{if(e.key==='Enter')e.currentTarget.blur();else if(e.key==='Escape'){e.stopPropagation();const el=e.currentTarget;this.setState({kfEdit:null},()=>el.blur())}},
        keys:list.map(k=>{const me=id(p,k.t);return{id:me,left:(c.start+k.t)*pps+'px',bg:ids.has(me)?ACC:'var(--fg-dim)',title:label+' '+show(p,k.v)+' at '+k.t.toFixed(2)+'s',onDown:this.kfKeyDown(c,p,k)}})}});
    // The curve of one value. While dragging, its frame stays put so the key follows the mouse.
    const list=tracks[curve],pts=[];if(list.length){pts.push([0,list[0].v]);list.forEach((k,i)=>{const b=list[i-1];const n=!b||k.e==='linear'?1:cl(Math.ceil((k.t-b.t)*pps/3),1,24);for(let j=1;j<n;j++){const t=b.t+(k.t-b.t)*j/n;pts.push([t,A.value(c.anim,curve,t)])}pts.push([k.t,k.v])});pts.push([L,list[list.length-1].v])}else pts.push([0,A.value([],curve,0)],[L,A.value([],curve,0)]);
    let lo=Math.min(...pts.map(q=>q[1])),hi=Math.max(...pts.map(q=>q[1]));if(hi-lo<1e-6){const d=Math.abs(P[curve][5]-P[curve][4])/20;lo-=d;hi+=d}const pad=(hi-lo)*.18,frame=this.kfFrame||{lo:lo-pad,hi:hi+pad,h:GRAPH};
    const Y=v=>+((1-(v-frame.lo)/(frame.hi-frame.lo))*GRAPH).toFixed(2),X=t=>+(t*pps).toFixed(2),one=list.findIndex(k=>ids.has(id(curve,k.t))),handles=[],lines=[];
    if(curves()&&one>0&&ids.size===1){const k=list[one],b=list[one-1],q=points(k.e);[[0,b],[1,k]].forEach(([w,end])=>{const x=X(b.t+(k.t-b.t)*q[w*2]),y=Y(b.v+(k.v-b.v)*q[w*2+1]);lines.push({d:'M'+X(end.t)+' '+Y(end.v)+'L'+x+' '+y});handles.push({which:String(w),left:c.start*pps+x+'px',top:y+'px',onDown:this.kfHandleDown(c,curve,k,w,frame)})})}
    const sel=[];for(const [p] of PROPS)for(const k of tracks[p])if(ids.has(id(p,k.t)))sel.push(k);const same=sel.length&&sel.every(k=>k.e===sel[0].e)?sel[0].e:'';
    const eases=[['linear','Linear'],['in','In'],['out','Out'],['inOut','Smooth'],['back','Back'],...(curves()?[['bezier','Curve']]:[])].map(([k,label])=>{const on=k==='bezier'?/^bezier/.test(same):same===k;return{label,title:{linear:'Even speed',in:'Starts slowly',out:'Ends softly',inOut:'Starts and ends softly',back:'Goes a little past, then settles',bezier:'Your own curve: drag the two handles'}[k],bg:on?ACC:'var(--btn-bg)',color:on?INK:'var(--fg-dim)',onClick:()=>this.kfEase(k==='bezier'?bezier(points(same||'inOut')):k)}});
    return{rows,eases,actions:[['Copy','Copy the picked keys (Ctrl+C)',()=>this.kfCopy()],['Paste','Paste at the playhead (Ctrl+V)',()=>this.kfPaste()],['Reverse','Play the picked keys backwards',()=>this.kfReverse()],['Delete','Delete the picked keys (Del)',()=>this.kfDelete()]].map(([label,title,onClick])=>({label,title,onClick})),
      onBox:this.kfBoxDown,hasBox:!!s.kfBox,box:s.kfBox||{},clipL:c.start*pps+'px',clipW:Math.max(1,L*pps)+'px',path:'M'+pts.map(([t,v])=>X(t)+' '+Y(v)).join('L'),lines,handles,graphH:GRAPH+'px',top:show(curve,frame.hi),bottom:show(curve,frame.lo),
      dots:list.map(k=>{const me=id(curve,k.t);return{id:me,left:(c.start+k.t)*pps+'px',top:Y(k.v)+'px',bg:ids.has(me)?ACC:'var(--fg)',title:show(curve,k.v)+' at '+k.t.toFixed(2)+'s',onDown:this.kfKeyDown(c,curve,k,frame)}})}}
});
})();
