/* The Captions tab (left rail): what is said, as text that cuts the video, and the caption tracks made from it.
   Recognition, making and translating are in backend/speech; cutting and correcting happen here, each as one
   undo step. Where a caption shows is worked out exactly like backend/speech/captions.py (tests/ui/captions-fixture.json
   holds both to it). Plugs in through ui/ext.js; markup in captions-template.js. */
(()=>{
'use strict';
const E=window.IMKExt,STYLE={font:'Geist',weight:700,size:34,color:'var(--fg-inverse)',outline:2,outlineColor:'var(--bg)',bg:null,y:.86,chars:42,lines:2,mode:'plain',hi:'var(--amber)',upper:false};
const STYLES={clean:['Clean',{}],box:['Box',{outline:0,bg:'color-mix(in srgb, var(--bg) 75%, transparent)'}],highlight:['Highlight',{weight:800,size:44,mode:'word',chars:26,y:.8}],karaoke:['Karaoke',{weight:800,size:44,mode:'fill',chars:26,y:.8}],punch:['One word',{font:'Anton',weight:400,size:84,outline:4,mode:'pop',y:.72,upper:true}]};
const KINDS=[['verbatim','Every word'],['condensed','Without um and uh'],['speakers','With names'],['sounds','With sounds']];
const PAUSE=.8,KEEP=.25,PAGE=60;  // a pause is longer than PAUSE seconds; KEEP of it stays
const last=c=>c.start+E.length(c);
const said=e=>{try{return IMK.errorSummary(e).message}catch(_){return String(e&&e.message||e||'Something went wrong.')}};
const chip=on=>({bg:on?'var(--accent)':'var(--btn-bg)',fg:on?'var(--fg-inverse)':'var(--fg-dim)'});
const secs=n=>(+(+n||0).toFixed(1))+' s';
const short=t=>{t=Math.max(0,t||0);const m=Math.floor(t/60),s=(Math.floor((t-m*60)*10)/10).toFixed(1);return m+':'+s.padStart(4,'0')};
const plain=t=>String(t||'').toLowerCase().replace(/[^\p{L}\p{N}_]+/gu,'');
const own=c=>E.lists.clocks.some(q=>q.match(c));
const newId=()=>Math.random().toString(36).slice(2,10);

// ---------- where a caption shows (same as backend/speech/captions.py) ----------
function audible(lanes,c){const l=lanes.find(q=>q.id===c.track)||{};if(c.muted||l.mute||(c.volume??1)<=0)return false;return !!l.solo||!lanes.some(q=>q.solo)}
// source second -> second into the clip; null for a clip that plays (partly) backwards
function clock(c){if(!own(c)){const v=c.speed||1;return x=>(x-c.in)/v}
  const len=E.length(c),n=Math.max(2,Math.min(20000,Math.floor(len*20)+2)),times=[],source=[];for(let i=0;i<n;i++){times.push(len*i/(n-1));source.push(E.at(c,times[i]))}
  for(let i=1;i<n;i++)if(source[i]<source[i-1]-1e-4)return null;
  return x=>{let a=0,b=n;while(a<b){const m=(a+b)>>1;if(source[m]<=x)a=m+1;else b=m}const i=Math.min(n-2,Math.max(0,a-1)),gap=source[i+1]-source[i];return times[i]+(times[i+1]-times[i])*(gap>1e-9?Math.min(1,Math.max(0,(x-source[i])/gap)):0)}}
const wordsOf=text=>String(text||'').split(/\s+/).filter(Boolean);
function pieces(seq,track){const out=[],seen=new Set(),by=new Map();
  for(const q of track.cues||[]){if(q.m){if(!by.has(q.m))by.set(q.m,[]);by.get(q.m).push(q)}else{const w=wordsOf(q.text);out.push({cue:q.id,start:q.at/1000,end:q.to/1000,text:q.text,words:q.w.map((v,i)=>[(q.at+v)/1000,w[i]])})}}
  for(const c of seq.clips||[]){const cues=by.get(c.mediaId);if(!cues||!audible(seq.lanes||[],c))continue;let at=null;
    for(const q of cues){if(q.e/1000<=c.in||q.s/1000>=c.out)continue;const w=wordsOf(q.text),inside=[];q.w.forEach((v,i)=>{const x=(q.s+v+60)/1000;if(c.in<=x&&x<c.out)inside.push(i)});if(!inside.length)continue;
      at=at||clock(c);if(!at)break;const first=inside[0],end=inside[inside.length-1],a=Math.max(c.in,(q.s+(first?q.w[first]:0))/1000),b=Math.min(c.out,end+1<w.length?(q.s+q.w[end+1])/1000:q.e/1000);
      const row={cue:q.id,start:c.start+at(a),end:c.start+at(b),clip:c.id,text:inside.length===w.length?q.text:inside.map(i=>w[i]).join(' '),words:inside.map(i=>[c.start+at(Math.max(c.in,(q.s+q.w[i])/1000)),w[i]])},key=q.id+'|'+row.start.toFixed(1);
      if(row.end-row.start>.02&&!seen.has(key)){seen.add(key);out.push(row)}}}
  return out.sort((a,b)=>a.start-b.start||a.end-b.end)}
function wrap(text,chars){if(text.includes('\n'))return text.split('\n');const w=wordsOf(text);if(text.length<=chars||w.length<2)return[text];
  let best=1,gap=Infinity;for(let i=1;i<w.length;i++){const d=Math.abs(w.slice(0,i).join(' ').length-w.slice(i).join(' ').length);if(d<gap){gap=d;best=i}}
  const two=[w.slice(0,best).join(' '),w.slice(best).join(' ')];if(Math.max(two[0].length,two[1].length)<=chars)return two;
  const lines=[''];for(const x of w){if(lines[lines.length-1]&&lines[lines.length-1].length+1+x.length>chars)lines.push('');lines[lines.length-1]=(lines[lines.length-1]+' '+x).trim()}return lines}
// what is on screen when: [start, end, lines, lit words (first, last) or null]
function looks(rows,st){const out=[];rows.forEach((r,i)=>{const stop=i+1<rows.length?Math.min(r.end,rows[i+1].start):r.end;if(stop<=r.start)return;
    const edge=[r.start,...r.words.slice(1).map(w=>Math.max(r.start,w[0])),stop],add=(k,lines,lit)=>{const e=Math.min(stop,edge[k+1]);if(e>edge[k])out.push([edge[k],e,lines,lit])};
    if(st.mode==='pop'){r.words.forEach((w,k)=>add(k,[w[1]],null));return}const lines=wrap(r.text,st.chars);
    if(st.mode==='plain')out.push([r.start,stop,lines,null]);else r.words.forEach((_,k)=>add(k,lines,[st.mode==='word'?k:0,k]))});return out}
// starts of words nobody timed, by their length
const spread=(text,span)=>{const w=wordsOf(text),all=w.reduce((n,x)=>n+x.length+1,0);let at=0;return w.map(x=>{const v=Math.floor(at);at+=span*(x.length+1)/all;return v})};

// ---------- the words of the video, in the order they are heard ----------
function talk(seq,docs){const out=[],seen=new Set();
  for(const c of seq.clips||[]){const doc=docs[c.mediaId];if(!doc?.words||!audible(seq.lanes||[],c))continue;const at=clock(c);if(!at)continue;
    for(const w of doc.words){const x=w.start+.06;if(x<c.in||x>=c.out||!w.text)continue;const a=c.start+at(Math.max(c.in,w.start)),b=c.start+at(Math.min(c.out,Math.max(w.end,w.start))),key=c.mediaId+'|'+w.index+'|'+a.toFixed(1);
      if(seen.has(key))continue;seen.add(key);out.push({key:c.id+':'+w.index,clip:c.id,media:c.mediaId,index:w.index,count:w.count||1,a,b,text:w.text,sure:w.confidence,speaker:w.speaker||''})}}
  return out.sort((p,q)=>p.a-q.a)}
function paragraphs(words){const out=[];words.forEach((w,i)=>{const p=words[i-1];if(!p||p.clip!==w.clip||p.speaker!==w.speaker||w.a-p.b>.7||/[.!?…]$/.test(p.text))out.push({first:i,last:i});else out[out.length-1].last=i});return out}
// Words from..to as parts of clips to take out. The pause before stays; the one after goes, up to half a second.
function cutOf(words,from,to,clips){const out=[];for(let i=from;i<=to;i++){const w=words[i],r=out[out.length-1];if(r&&r.clip===w.clip){r.last=i;continue}out.push({clip:w.clip,first:i,last:i})}
  return out.map(r=>{const next=words[r.last+1],end=words[r.last].b,c=clips.find(q=>q.id===r.clip);return{clip:r.clip,a:words[r.first].a,b:next&&next.clip===r.clip?Math.max(end,Math.min(next.a,end+.5)):Math.min(last(c),end+.3)}})}
function pauses(words){const out=[];words.forEach((w,i)=>{const p=words[i-1];if(p&&p.clip===w.clip&&w.a-p.b>PAUSE)out.push({clip:w.clip,a:p.b+KEEP/2,b:w.a-KEEP/2})});return out}
// Take the parts out. The same recording on another track (its own sound) is cut with it; synced tracks move along.
// null when a clip in the way has a speed ramp or plays backwards.
function cutOut(clips,lanes,parts,make=newId){let list=clips;
  for(const r of [...parts].sort((x,y)=>y.a-x.a)){const host=list.find(c=>c.id===r.clip);if(!host)continue;let a=Math.max(r.a,host.start),b=Math.min(r.b,last(host));if(a-host.start<.04)a=host.start;if(last(host)-b<.04)b=last(host);if(b-a<.01)continue;
    const locked=id=>!!lanes.find(l=>l.id===id)?.lock,twin=q=>q.id===host.id||(q.track!==host.track&&!locked(q.track)&&q.start<b&&last(q)>a&&((host.link&&q.link===host.link)||(!!host.mediaId&&q.mediaId===host.mediaId&&Math.abs(E.at(q,a-q.start)-E.at(host,a-host.start))<.05)));
    const cut=new Set(list.filter(twin).map(q=>q.id));if(list.some(q=>cut.has(q.id)&&own(q)))return null;
    const moves=new Set(list.filter(q=>cut.has(q.id)).map(q=>q.track));for(const l of lanes)if(l.sync&&!l.lock)moves.add(l.id);
    list=list.flatMap(q=>{if(!cut.has(q.id))return[moves.has(q.track)&&q.start>=b-1e-3?{...q,start:Math.max(0,q.start-(b-a))}:q];
      const v=q.speed||1,end=last(q),left=a-q.start>.03?{...q,out:q.in+(a-q.start)*v,fadeOut:0,transOut:'none'}:null,right=end-b>.03?{...q,id:left?make():q.id,start:a,in:q.in+(b-q.start)*v,fadeIn:0,trans:'none'}:null;return[left,right].filter(Boolean)})}
  return list}
// Only a..b of a video, from 0.
function excerpt(seq,a,b,make=newId){const clips=(seq.clips||[]).flatMap(c=>{const s=Math.max(a,c.start),e=Math.min(b,last(c));if(e-s<.03)return[];if(own(c)&&(s>c.start+.001||e<last(c)-.001))return[null];
    const v=c.speed||1;return[{...c,id:make(),start:s-a,...(own(c)?{}:{in:c.in+(s-c.start)*v,out:c.in+(e-c.start)*v}),...(s>c.start+.001?{fadeIn:0,trans:'none'}:{}),...(e<last(c)-.001?{fadeOut:0,transOut:'none'}:{})}]});
  return clips.includes(null)?null:clips}
window.IMKCaptions={pieces,wrap,looks,spread,talk,paragraphs,cutOf,pauses,cutOut,excerpt,STYLES};

E.mixin(Base=>class extends Base{
  cpDocs={};
  cpSeq(s=this.state){return (s.seqs||[]).find(q=>q.id===s.seqCur)}
  cpTracks(s=this.state){return this.cpSeq(s)?.captions?.tracks||[]}
  cpTrack(s=this.state){const t=this.cpTracks(s);return t.find(q=>q.id===s.cpTrackId)||t[0]||null}
  cpUsed(s=this.state){return[...new Set((s.clips||[]).filter(c=>audible(s.lanes||[],c)).map(c=>c.mediaId))].map(id=>(s.media||[]).find(m=>m.id===id)).filter(m=>m&&(m.kind==='video'||m.kind==='audio')&&!m.music&&!m.sfx)}
  cpWords(s=this.state){const m=this.cpMemo;if(m&&m.clips===s.clips&&m.lanes===s.lanes&&m.tick===s.cpTick&&m.pid===s.pid)return m.words;const words=talk(s,this.cpDocs);this.cpMemo={clips:s.clips,lanes:s.lanes,tick:s.cpTick,pid:s.pid,words,parts:paragraphs(words),pauses:pauses(words)};return words}
  cpPicked(s=this.state){const sel=s.cpSel;if(!sel)return null;const w=this.cpWords(s),a=w.findIndex(q=>q.key===sel[0]),b=w.findIndex(q=>q.key===sel[1]);return a<0||b<0?null:[Math.min(a,b),Math.max(a,b)]}
  // One change to the caption tracks of this video, as one undo step.
  cpChange(fn){this.commitHistory();this.setState(st=>({seqs:st.seqs.map(q=>{if(q.id!==st.seqCur)return q;const tracks=fn(q.captions?.tracks||[]),{captions,...rest}=q;return tracks.length?{...rest,captions:{tracks}}:rest})}),()=>this.draw?.(this.tNow||0))}
  async cpSaved(){clearTimeout(this.st);this.commitHistory();if(await this.save()===false&&this.state.pid)throw Error(this.lastSaveError?.message||'The project could not be saved.');await IMK.projects.idle?.()}
  async cpRun(busy,work){if(this.state.cpBusy)return null;const pid=this.state.pid;if(!pid)return null;this.setState({cpBusy:busy,cpError:'',cpAsk:null});
    try{return await work(pid)}catch(e){if(this.state.pid===pid)this.setState({cpError:said(e)});return null}finally{this.setState({cpBusy:null})}}

  // ---------- transcripts ----------
  cpLoad(){const s=this.state;if(!s.pid)return;if(this.cpFor!==s.pid){this.cpFor=s.pid;this.cpDocs={};this.setState({cpSel:null,cpFind:'',cpPage:0,cpTick:(s.cpTick|0)+1})}
    for(const m of this.cpUsed(s))if(!this.cpDocs[m.id])this.cpRead(m.id)}
  async cpRead(mid){const pid=this.state.pid,old=this.cpDocs[mid];this.cpDocs[mid]={...old,loading:true};
    try{const words=[];let offset=0,item=null;do{const r=await IMK.rpc('imk_transcript_get',{project_id:pid,media_id:mid,offset,limit:5000});item=r.item;words.push(...r.words);offset=r.next_offset}while(offset);if(this.state.pid===pid)this.cpDocs[mid]={words,item}}
    catch(_){if(this.state.pid===pid)this.cpDocs[mid]={none:true}}  // nothing written down yet
    if(this.state.pid===pid)this.setState(st=>({cpTick:(st.cpTick|0)+1}))}
  cpHear=(paid,again)=>this.cpRun('hear',async pid=>{await this.cpSaved();const list=this.cpUsed().filter(m=>again||!this.cpDocs[m.id]?.words);
    for(let i=0;i<list.length;i++){const m=list[i],name=(list.length>1?(i+1)+' of '+list.length+' · ':'')+m.name;this.setState({cpHearing:name,cpProgress:0});let r;
      try{r=await IMK.rpc('imk_transcribe',{project_id:pid,media_id:m.id,wait:1,again:!!again,...(paid?{engine:paid,approve:true}:{})})}
      catch(e){const other=(e.result?.engines||[]).find(q=>!q.local);if(e.code==='engine_unavailable'&&other){const total=list.slice(i).reduce((n,q)=>n+(q.duration||0),0);this.setState({cpAsk:{engine:other.id,label:other.label,length:short(total)}});return}throw e}
      while(r.state==='waiting'||r.state==='running'){this.setState({cpProgress:r.progress||0});await new Promise(ok=>setTimeout(ok,1200));if(this.state.pid!==pid)return;r=await IMK.rpc('imk_transcribe_status',{project_id:pid,media_id:m.id})}
      if(r.state==='stopped')return;await this.cpRead(m.id)}
    this.toast('Everything said is written down')}).finally(()=>this.setState({cpHearing:null}));
  cpStop=()=>{const m=this.cpUsed().find(q=>this.state.cpHearing?.endsWith(q.name));if(m)IMK.rpc('imk_transcribe_stop',{project_id:this.state.pid,media_id:m.id}).catch(e=>this.toast(said(e)))};

  // ---------- editing by text ----------
  cpPick(i,more){const w=this.cpWords()[i],sel=this.state.cpSel;if(!w)return;this.setState({cpSel:more&&sel?[sel[0],w.key]:[w.key,w.key],cpFix:null,sel:[]});if(!more)this.seek?.(w.a+.001)}
  cpPickPart(p,more){const w=this.cpWords(),sel=this.state.cpSel;this.setState({cpSel:[more&&sel?sel[0]:w[p.first].key,w[p.last].key],cpFix:null,sel:[]});if(!more)this.seek?.(w[p.first].a+.001)}
  cpTake(parts,done){if(!parts.length)return;let ramp=false;this.commitHistory();
    this.guarded(st=>{const clips=cutOut(st.clips,st.lanes,parts);if(!clips){ramp=true;return null}return{clips:this.resolve(clips),sel:[],cpSel:null}});
    if(ramp){this.toast('A clip here has a speed ramp or plays backwards. Take that off first.');return}
    if(this.state.cpSel===null||done){this.commitHistory();setTimeout(this.tidy,0);if(done&&!this.state.toast)this.toast(done)}}
  cpDelete=()=>{const p=this.cpPicked();if(!p)return;const words=this.cpWords();this.seek?.(words[p[0]].a);this.cpTake(cutOf(words,p[0],p[1],this.state.clips))};
  cpPauses=()=>{this.cpWords();const list=this.cpMemo.pauses,n=list.length;this.cpTake(list,n+(n===1?' pause':' pauses')+' removed')};
  cpShort=()=>{const p=this.cpPicked(),s=this.state;if(!p)return;const words=this.cpWords(),a=Math.max(0,words[p[0]].a-.1),b=Math.min(this.dur(),words[p[1]].b+.3),clips=excerpt(s,a,b);if(!clips){this.toast('A clip here has a speed ramp or plays backwards. Take that off first.');return}
    this.commitHistory();const list=this.seqList(),from=this.cpSeq(s),used=new Set(clips.map(c=>c.track)),wide=c=>['video','image'].includes(this.kindOf(c));let n=1;while(list.some(q=>q.name==='Short '+n))n++;
    const q={...SEQ0(s.vMode,n),name:'Short '+n,aspect:'9:16',clips:clips.map(c=>wide(c)?{...c,fit:'cover'}:c),lanes:s.lanes.filter(l=>l.main||used.has(l.id)),...(from?.captions?{captions:JSON.parse(JSON.stringify(from.captions))}:{})};
    this.setState({cpSel:null});this.loadSeq([...list,q],q);this.toast('Short '+n+' made, '+secs(b-a))};
  cpFixSave=()=>{const p=this.cpPicked(),text=(this.state.cpFix||'').trim();if(!p||!text)return;const words=this.cpWords(),a=words[p[0]],b=words[p[1]];if(a.clip!==b.clip){this.toast('Pick words of one clip');return}
    return this.cpRun('fix',async pid=>{await IMK.rpc('imk_transcript_correct',{project_id:pid,media_id:a.media,index:a.index,text,count:b.index+b.count-a.index});await this.cpRead(a.media);this.setState({cpFix:null,cpSel:null});if(this.cpTracks().length)this.toast('Corrected. Make the captions again to use it.')})};
  cpNext=back=>{const s=this.state,ask=String(s.cpFind||'').split(/\s+/).map(plain).filter(Boolean),w=this.cpWords(s);if(!ask.length||!w.length)return;const flat=[];w.forEach((q,i)=>q.text.split(/\s+/).forEach(x=>{if(plain(x))flat.push([plain(x),i])}));
    const hits=[];for(let k=0;k+ask.length<=flat.length;k++)if(ask.every((x,j)=>j===ask.length-1?flat[k+j][0].startsWith(x):flat[k+j][0]===x))hits.push([flat[k][1],flat[k+ask.length-1][1]]);
    if(!hits.length){this.setState({cpHits:'Not said'});return}const p=this.cpPicked(s),from=p?p[0]:-1,at=back?hits.findLastIndex(h=>h[0]<from):hits.findIndex(h=>h[0]>from),i=at<0?(back?hits.length-1:0):at,h=hits[i];
    this.setState({cpHits:(i+1)+' of '+hits.length,cpSel:[w[h[0]].key,w[h[1]].key],cpFix:null,sel:[],cpPage:Math.floor(this.cpMemo.parts.findIndex(q=>q.last>=h[0])/PAGE)});this.seek?.(w[h[0]].a+.001)};

  // ---------- caption tracks ----------
  cpMake=again=>this.cpRun('make',async pid=>{await this.cpSaved();const s=this.state,t=this.cpTrack(s);const r=await IMK.rpc('imk_captions_make',{project_id:pid,sequence_id:s.seqCur,kind:s.cpKind||'verbatim',style:s.cpLook||'clean',...(again&&t?{track_id:t.id}:{})});
    await IMK.projects.refresh();this.setState({cpTrackId:r.track_id});this.toast(r.captions+(r.captions===1?' caption':' captions')+((r.no_transcript||[]).length?', '+r.no_transcript.length+' clips have no words yet':''))});
  cpEdit(id,patch){const t=this.cpTrack();if(!t)return;this.cpChange(list=>list.map(q=>q.id!==t.id?q:{...q,cues:patch?q.cues.map(c=>c.id===id?{...c,...patch(c)}:c):q.cues.filter(c=>c.id!==id)}))}
  cpWrite(id){const d=this.state.cpDraft;if(!d||d.id!==id)return;this.setState({cpDraft:null});const text=String(d.text).split('\n').map(l=>l.trim().replace(/\s+/g,' ')).filter(Boolean).join('\n'),cue=this.cpTrack()?.cues.find(c=>c.id===id);if(!cue||!text||text===cue.text)return;
    this.cpEdit(id,c=>({text,lock:true,w:wordsOf(text).length===c.w.length?c.w:spread(text,(c.e??c.to)-(c.s??c.at))}))}
  cpStyle(patch){const t=this.cpTrack();if(!t)return;this.cpChange(list=>list.map(q=>q.id!==t.id?q:{...q,...patch(q)}))}
  cpFile=form=>this.cpRun('file',async pid=>{await this.cpSaved();const r=await IMK.rpc('imk_captions_export',{project_id:pid,sequence_id:this.state.seqCur,track_id:this.cpTrack()?.id||'',format:form});
    const link=document.createElement('a'),href=URL.createObjectURL(new Blob([r.text],{type:'text/plain;charset=utf-8'}));link.href=href;link.download=r.name;document.body.appendChild(link);link.click();link.remove();setTimeout(()=>URL.revokeObjectURL(href),5000);
    this.toast(r.shown_in_picture?'Saved. These captions are in the picture too.':'Saved '+r.name)});
  cpOpenFile=e=>{const file=e.target.files&&e.target.files[0];e.target.value='';if(!file)return;return this.cpRun('file',async pid=>{const text=await file.text();await this.cpSaved();const r=await IMK.rpc('imk_captions_import',{project_id:pid,sequence_id:this.state.seqCur,text,name:file.name.replace(/\.\w+$/,'')});await IMK.projects.refresh();this.setState({cpTrackId:r.track_id});this.toast(r.captions+' captions added')})};
  cpCheck=()=>this.cpRun('check',async pid=>{await this.cpSaved();const t=this.cpTrack(),r=await IMK.rpc('imk_captions_check',{project_id:pid,sequence_id:this.state.seqCur,track_id:t?.id||''});this.setState({cpFound:{track:t?.id,list:r.problems,total:r.total}});if(!r.total)this.toast('Nothing to fix')});

  // ---------- the preview ----------
  cpLooks(track,s){if(!this.cpDrawn)this.cpDrawn=new WeakMap();const m=this.cpDrawn.get(track);if(m&&m.clips===s.clips&&m.lanes===s.lanes)return m;const style={...STYLE,...track.style},made={clips:s.clips,lanes:s.lanes,style,list:looks(pieces(s,track),style)};this.cpDrawn.set(track,made);return made}
  cpDraw(x,t,W,H){const s=this.state;if(!IMK.fontsReady)return;for(const track of this.cpTracks(s)){if(!track.show)continue;const{style:st,list}=this.cpLooks(track,s);let a=0,b=list.length;while(a<b){const m=(a+b)>>1;if(list[m][1]<=t)a=m+1;else b=m}const hit=list[a];if(!hit||hit[0]>t)continue;this.cpPaint(x,st,hit[2],hit[3],W,H)}}
  cpPaint(x,st,rows,lit,W,H){const u=Math.min(W,H)/720,css=n=>st.weight+' '+n+'px '+fontCss(st.font),lines=st.upper?rows.map(l=>l.toUpperCase()):rows;let size=st.size*u;x.save();x.letterSpacing='0.001px';/* any spacing keeps letters like ff apart, as the export draws them */x.font=css(size);let wide=lines.map(l=>x.measureText(l).width),most=Math.max(0,...wide);const room=W*.94-size*.64;
    if(most>room){size*=room/most*.99;x.font=css(size);wide=lines.map(l=>x.measureText(l).width);most=Math.max(...wide)}
    const lead=size*1.16,pad=size*.32,box=st.size*u*1.16*st.lines+st.size*u*.64+st.outline*u*2,mid=Math.min(H-box/2,Math.max(box/2,st.y*H)),top=mid-lead*lines.length/2;x.textAlign='left';x.textBaseline='alphabetic';
    if(st.bg&&most){x.fillStyle=st.bg;x.beginPath();x.roundRect(W/2-most/2-pad,top-pad*.35,most+pad*2,lead*lines.length+pad*.7,size*.16);x.fill()}
    const gap=x.measureText(' ').width,each=fn=>{let n=0;lines.forEach((l,i)=>{let at=W/2-wide[i]/2;for(const w of wordsOf(l)){fn(w,at,top+lead*(i+.5)+size*.35,n++);at+=x.measureText(w).width+gap}})};
    if(st.outline){x.lineJoin='round';x.lineWidth=st.outline*2*u;x.strokeStyle=st.outlineColor;each((w,px,py)=>x.strokeText(w,px,py))}
    each((w,px,py,n)=>{x.fillStyle=lit&&n>=lit[0]&&n<=lit[1]?st.hi:st.color;x.fillText(w,px,py)});x.restore()}

  // ---------- what the markup reads ----------
  cpTextVals(s){const words=this.cpWords(s),{parts,pauses:gaps}=this.cpMemo,p=this.cpPicked(s),busy=s.cpBusy||'',used=this.cpUsed(s),loading=used.some(m=>this.cpDocs[m.id]?.loading&&!this.cpDocs[m.id]?.words),missing=used.filter(m=>this.cpDocs[m.id]?.none),page=Math.max(0,Math.min(s.cpPage|0,Math.floor((parts.length-1)/PAGE)));
    const rows=parts.slice(page*PAGE,(page+1)*PAGE).map((q,k)=>{const w=words[q.first],prev=k?words[parts[page*PAGE+k-1].first]:null;return{at:short(w.a),onAll:e=>this.cpPickPart(q,e.shiftKey),hasWho:!!w.speaker&&w.speaker!==prev?.speaker,who:w.speaker,
      words:words.slice(q.first,q.last+1).map((v,j)=>{const i=q.first+j,on=p&&i>=p[0]&&i<=p[1];return{text:v.text,title:short(v.a)+(v.sure==null?'':' · '+v.sure+'% sure'),bg:on?'var(--accent)':'transparent',fg:on?'var(--fg-inverse)':v.sure!=null&&v.sure<50?'var(--amber)':'var(--fg)',onClick:e=>this.cpPick(i,e.shiftKey)}})}});
    const cut=gaps.reduce((n,g)=>n+g.b-g.a,0),picked=p?words.slice(p[0],p[1]+1).map(w=>w.text).join(' '):'';
    return{cpNoClips:!used.length,cpLoading:loading&&!words.length,cpCanHear:!!missing.length&&!s.cpHearing&&!s.cpAsk,cpHear:()=>this.cpHear(),cpHearLabel:missing.length===1?'Write down what is said':'Write down what is said in '+missing.length+' files',
      cpHearing:!!s.cpHearing,cpHearingText:s.cpHearing||'',cpProgress:(s.cpProgress|0)+'%',cpStop:this.cpStop,cpAsks:!!s.cpAsk,cpAskText:s.cpAsk?'This PC has no speech recognizer ready. '+s.cpAsk.label+' can do it: up to '+s.cpAsk.length+' of sound is sent there and billed to your key.':'',cpAskYes:()=>this.cpHear(s.cpAsk.engine),cpAskLabel:s.cpAsk?'Send it to '+s.cpAsk.label:'',cpAskNo:()=>this.setState({cpAsk:null}),
      cpHasWords:!!words.length,cpFind:s.cpFind||'',cpOnFind:e=>this.setState({cpFind:e.target.value,cpHits:''}),cpFindKey:e=>{if(e.key==='Enter'){e.preventDefault();this.cpNext(e.shiftKey)}},cpHits:s.cpHits||'',cpHasPauses:!!gaps.length,cpPauses:this.cpPauses,cpPausesLabel:'Remove '+gaps.length+(gaps.length===1?' pause':' pauses')+' · '+secs(cut),
      cpHint:!p,cpHasPick:!!p,cpPickText:p?(p[1]-p[0]+1)+(p[1]===p[0]?' word':' words')+' · '+secs(words[p[1]].b-words[p[0]].a):'',cpDelete:this.cpDelete,cpShort:this.cpShort,cpFixing:s.cpFix!=null&&!!p,cpNotFixing:s.cpFix==null,cpStartFix:()=>this.setState({cpFix:picked}),cpFix:s.cpFix||'',cpOnFix:e=>this.setState({cpFix:e.target.value}),cpFixKey:e=>{if(e.key==='Enter'){e.preventDefault();this.cpFixSave()}else if(e.key==='Escape')this.setState({cpFix:null})},cpFixSave:this.cpFixSave,cpDrop:()=>this.setState({cpSel:null,cpFix:null}),
      cpRows:rows,cpHasBefore:page>0,cpBefore:()=>this.setState({cpPage:page-1}),cpHasAfter:(page+1)*PAGE<parts.length,cpAfter:()=>this.setState({cpPage:page+1}),cpOff:!!busy}}
  cpCueVals(s){const tracks=this.cpTracks(s),t=this.cpTrack(s),busy=s.cpBusy||'',st=t?{...STYLE,...t.style}:STYLE,made=t&&t.kind!=='import'&&t.kind!=='translation',locks=new Map((t?.cues||[]).map(c=>[c.id,c.lock])),all=t?pieces(s,t):[],page=Math.max(0,Math.min(s.cpCuePage|0,Math.floor((all.length-1)/PAGE))),found=s.cpFound&&s.cpFound.track===t?.id?s.cpFound:null,seen=new Set();
    const cues=all.slice(page*PAGE,(page+1)*PAGE).map(r=>{const whole=!seen.has(r.cue);seen.add(r.cue);const cue=t.cues.find(c=>c.id===r.cue),cutUp=cue.text!==r.text,d=s.cpDraft&&s.cpDraft.id===r.cue?s.cpDraft:null;return{at:short(r.start),onGo:()=>this.seek?.(r.start+.001),text:cutUp?r.text:d?d.text:r.text,canEdit:whole&&!cutUp,isPart:!whole||cutUp,rows:String(Math.max(1,wrap(r.text,20).length)),
        onText:e=>this.setState({cpDraft:{id:r.cue,text:e.target.value}}),onDone:()=>this.cpWrite(r.cue),onKey:e=>{if(e.key==='Enter'&&!e.shiftKey){e.preventDefault();e.target.blur()}else if(e.key==='Escape'){this.setState({cpDraft:null})}},
        lockGlyph:locks.get(r.cue)?'Kept':'Keep',lockTitle:locks.get(r.cue)?'Stays as it is when the captions are made again. Click to let it change.':'Keep it as it is when the captions are made again',lockColor:locks.get(r.cue)?'var(--green)':'var(--muted)',onLock:()=>this.cpEdit(r.cue,c=>({lock:!c.lock})),onRemove:()=>this.cpEdit(r.cue)}});
    const preset=Object.keys(STYLES).find(k=>['font','weight','mode','bg','chars','upper'].every(f=>({...STYLE,...STYLES[k][1]})[f]===st[f]));
    return{cpNoTrack:!t,cpHasTrack:!!t,cpKindOpts:KINDS.map(([v,label])=>({v,label})),cpKind:s.cpKind||'verbatim',cpOnKind:e=>this.setState({cpKind:e.target.value}),cpLooksNew:Object.entries(STYLES).map(([k,[label]])=>({label,...chip((s.cpLook||'clean')===k),onClick:()=>this.setState({cpLook:k})})),
      cpMake:()=>this.cpMake(false),cpMakeLabel:busy==='make'?'Making…':'Make captions',cpTrackOpts:tracks.map(q=>({v:q.id,label:q.name+(q.lang?' · '+q.lang:'')})),cpTrackId:t?.id||'',cpOnTrack:e=>this.setState({cpTrackId:e.target.value,cpCuePage:0}),cpHasTracks:tracks.length>1,cpCanAgain:!!made,cpAgain:()=>this.cpMake(true),cpRemove:()=>this.cpChange(list=>list.filter(q=>q.id!==t.id&&q.of!==t.id)),
      cpShown:!!t?.show,cpOnShown:e=>{const on=e.target.checked;this.cpStyle(()=>({show:on}))},cpPresets:Object.entries(STYLES).map(([k,[label,style]])=>({label,...chip(preset===k),onClick:()=>this.cpStyle(()=>({style:{...style}}))})),cpSizeLabel:Math.round(st.size)+'',cpSize:String(st.size),cpOnSize:e=>{const v=+e.target.value;this.cpStyle(q=>({style:{...q.style,size:v}}))},
      cpPlaces:[[.14,'Top'],[.5,'Middle'],[.86,'Bottom']].map(([y,label])=>({label,...chip(Math.abs(st.y-y)<.15),onClick:()=>this.cpStyle(q=>({style:{...q.style,y}}))})),
      cpCues:cues,cpNoCues:!!t&&!all.length,cpCueCount:all.length?String(all.length):'',cpHasEarlier:page>0,cpEarlier:()=>this.setState({cpCuePage:page-1}),cpHasLater:(page+1)*PAGE<all.length,cpLater:()=>this.setState({cpCuePage:page+1}),
      cpSrt:()=>this.cpFile('srt'),cpVtt:()=>this.cpFile('vtt'),cpOpenFile:this.cpOpenFile,cpCheck:this.cpCheck,cpHasFound:!!found?.total,cpFound:(found?.list||[]).slice(0,30).map(q=>({at:short(q.at),text:q.text,onGo:()=>this.seek?.(q.at+.001)})),cpOff:!!busy}}
  cpVals(s){if(s.lTab==='captions'&&s.lOpen&&(this.cpFor!==s.pid||this.cpUsed(s).some(m=>!this.cpDocs[m.id])))Promise.resolve().then(()=>this.cpLoad());const view=s.cpView||'text';
    return{cpNoProject:!s.pid,cpViews:[['text','Transcript'],['cues','Captions']].map(([v,label])=>({label,...chip(view===v),onClick:()=>this.setState({cpView:v,cpError:''})})),cpIsText:view==='text'&&!!s.pid,cpIsCues:view==='cues'&&!!s.pid,cpHasError:!!s.cpError,cpError:s.cpError||'',...(view==='text'?this.cpTextVals(s):this.cpCueVals(s))}}
});
E.draw({stage:'overlay',run:(x,{t,W,H},c)=>c.cpDraw(x,t,W,H)});
const typing=()=>/^(INPUT|TEXTAREA|SELECT)$/.test(document.activeElement?.tagName||'');
E.key(['Delete','Backspace'],c=>c.cpDelete(),(c,s)=>s.lTab==='captions'&&!!s.lOpen&&!!s.cpSel&&!(s.sel||[]).length&&!typing());
E.leftTab({key:'captions',glyph:'❝',label:'Captions',title:'Transcript and captions',count:(c,s)=>{const t=c.cpTrack(s);return s.cpView==='cues'&&t?t.cues.length:''},blocks:(c,s,k)=>[k.Bk('captions',c.cpVals(s))]});
})();
