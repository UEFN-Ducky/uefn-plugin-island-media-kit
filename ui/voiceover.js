/* Voice-over panel (left rail): many short lines per video, each spoken by a Ducky voice or recorded
   from the microphone. A line is an audio media row that keeps its words (m.vo = {text, voice,
   source}) and plays as clips on the voice-over track: the lane flagged vo, right under the main
   track, made when the first line is placed. Mixed into the panel component. */
(()=>{
'use strict';
const VO_BG='color-mix(in srgb, var(--amber) 30%, var(--bg))';
const at=t=>{t=Math.max(0,t||0);const m=Math.floor(t/60),s=t-m*60;return m+':'+(s<10?'0':'')+s.toFixed(1)};
const clock=t=>{t=Math.max(0,Math.floor(t||0));return Math.floor(t/60)+':'+String(t%60).padStart(2,'0')};
const rid=()=>Math.random().toString(36).slice(2,9);
const unknown=e=>/unknown method/i.test(String(e&&e.message||e||''));
const said=e=>{try{return IMK.errorSummary(e).message}catch(_){return String(e&&e.message||e||'Something went wrong.')}};
const CLIP_BASE={speed:1,volume:1,muted:false,fadeIn:0,fadeOut:0,opacity:1,scale:1,x:0,y:0,rot:0,flip:false,fit:'contain',exp:1,con:1,sat:1,temp:0,blend:'source-over',effect:'none',trans:'none',transDur:.5,transOut:'none',transOutDur:.5};

window.IMKVoiceMixin=Base=>class extends Base{
  voLines(s){return (s.media||[]).filter(m=>m&&m.kind==='audio'&&m.vo&&typeof m.vo==='object')}
  voCount(s){return String(this.voLines(s).length)}
  voVoiceId(s){const list=s.voVoices||[];if(s.voVoice&&list.some(v=>v.id===s.voVoice))return s.voVoice;return (list.some(v=>v.id===s.voVoiceDefault)&&s.voVoiceDefault)||(list[0]||{}).id||''}
  voLoadVoices(){if(this.voVoicesBusy)return;this.voVoicesBusy=true;this.setState({voVoicesState:'loading'});
    Promise.resolve().then(()=>IMK.voice.voices()).then(r=>this.setState({voVoices:r.voices||[],voVoiceDefault:r.default||'',voVoicesState:'ready'}))
      .catch(e=>this.setState({voVoicesState:'error',voVoicesError:said(e)})).finally(()=>{this.voVoicesBusy=false})}
  // The state after a clip of line m is put at t on the voice-over track (made under the main track when missing).
  voPlaced(st,m,t){let lanes=st.lanes||[],lane=lanes.find(l=>l.vo);
    if(!lane){lane={id:rid(),vo:true,hide:false,mute:false,lock:false};const mi=lanes.findIndex(l=>l.main);lanes=[...lanes.slice(0,mi+1),lane,...lanes.slice(mi+1)]}
    const base=typeof CLIP0!=='undefined'?CLIP0:CLIP_BASE,c={...base,id:rid(),mediaId:m.id,start:Math.max(0,t),in:0,out:m.duration,track:lane.id};
    return{lanes,clips:this.resolve([...(st.clips||[]),c])}}
  voLocked(){const lane=(this.state.lanes||[]).find(l=>l.vo);return !!(lane&&lane.lock)}
  // A new line joins the list and, unless the track is locked, the timeline: one undo step.
  voAdd(row,t){const place=!this.voLocked()&&row.duration>0;
    this.edit(st=>{const has=(st.media||[]).some(x=>x.id===row.id),media=has?st.media.map(x=>x.id===row.id?{...x,...row}:x):[...(st.media||[]),row];return place?{media,...this.voPlaced({...st,media},row,t)}:{media}});
    if(!place)this.toast('The voice-over track is locked. The line is in the list.');return place}
  voPlace(m){if(!this.state.pid)return;if(this.voLocked()){this.toast('The voice-over track is locked.');return}if(!(m.duration>0)){this.toast('This line has no length yet.');return}
    const t=this.tNow||0;this.edit(st=>this.voPlaced(st,m,t));this.toast('Placed at '+at(t))}
  // A re-spoken line replaces the old one everywhere: its clips keep their start and take the new length.
  voReplace(old,row){const fit=clips=>this.resolve((clips||[]).map(c=>c.mediaId===old.id?{...c,mediaId:row.id,in:0,out:row.duration}:c));
    this.edit(st=>{const list=st.media||[],i=list.findIndex(x=>x.id===old.id),rest=list.filter(x=>x.id!==old.id&&x.id!==row.id),media=i<0?[...rest,row]:[...rest.slice(0,i),row,...rest.slice(i)];
      return{media,clips:fit(st.clips),seqs:(st.seqs||[]).map(q=>q.id===st.seqCur||!Array.isArray(q.clips)?q:{...q,clips:fit(q.clips)})}})}
  voGenerate=async()=>{const s=this.state,text=(s.voDraft||'').trim();if(!s.pid||!text||s.voBusy||s.voRec)return;
    const voice=this.voVoiceId(s),t=this.tNow||0,pid=s.pid;this.setState({voBusy:'generate',voError:''});
    try{const row=await IMK.voice.generate(this,{text,voice});if(this.state.pid!==pid)return;if(this.voAdd(row,t))this.toast('Line placed at '+at(t));this.setState({voDraft:''})}
    catch(e){if(this.state.pid===pid)this.setState({voError:said(e)})}
    finally{if(this.state.voBusy==='generate')this.setState({voBusy:null})}};
  voRecord=async()=>{const s=this.state;if(!s.pid||s.voBusy||s.voRec)return;this.setState({voError:'',voRecNote:''});
    try{const r=await IMK.host('audio.recordStart',{});this.voT0=Date.now();this.voRecAt=this.tNow||0;this.voRecPid=this.state.pid;this.setState({voRec:{id:(r&&r.id)||''},voRecSecs:0});
      clearInterval(this.voTimer);this.voTimer=setInterval(()=>{if(!this.state.voRec){clearInterval(this.voTimer);return}this.setState({voRecSecs:(Date.now()-this.voT0)/1000})},250)}
    catch(e){this.setState({voRecNote:unknown(e)?'Recording from the microphone arrives with the next Ducky update. Generate the line with a voice for now.':said(e)})}};
  voStop=async()=>{const rec=this.state.voRec;if(!rec)return;clearInterval(this.voTimer);const text=(this.state.voDraft||'').trim(),t=this.voRecAt||0,pid=this.voRecPid;this.setState({voRec:null,voBusy:'record'});
    try{const take=await IMK.host('audio.recordStop',{id:rec.id});if(this.state.pid!==pid)return;
      const row=await IMK.voice.save(this,{b64:take.b64,mime:take.mime,text});if(this.state.pid!==pid)return;
      if(this.voAdd(row,t))this.toast('Recording placed at '+at(t));this.setState({voDraft:''})}
    catch(e){if(this.state.pid===pid)this.setState({voError:said(e)})}
    finally{if(this.state.voBusy==='record')this.setState({voBusy:null})}};
  voCancelRec=()=>{const rec=this.state.voRec;clearInterval(this.voTimer);this.setState({voRec:null,voRecSecs:0});if(rec)Promise.resolve().then(()=>IMK.host('audio.recordCancel',{id:rec.id})).catch(()=>{})};
  voPlay(m){try{if(this.state.voPlaying===m.id){if(this.voAudio)this.voAudio.pause();this.setState({voPlaying:null});return}
      if(!m.url){this.toast('This line is still loading.');return}
      if(!this.voAudio){this.voAudio=typeof Audio!=='undefined'?new Audio():document.createElement('audio');const done=()=>this.setState({voPlaying:null});this.voAudio.addEventListener('ended',done);this.voAudio.addEventListener('error',done)}
      const el=this.voAudio;el.pause();el.src=m.url;const p=el.play();if(p&&p.catch)p.catch(()=>this.setState({voPlaying:null}));this.setState({voPlaying:m.id})}
    catch(e){this.setState({voPlaying:null})}}
  voEditStart(m){this.setState(st=>({voEdit:{...(st.voEdit||{}),[m.id]:{text:m.vo.text||'',voice:m.vo.source==='tts'&&m.vo.voice?m.vo.voice:this.voVoiceId(st)}}}))}
  voEditSet(id,k,v){this.setState(st=>{const e=(st.voEdit||{})[id];return e?{voEdit:{...st.voEdit,[id]:{...e,[k]:v}}}:null})}
  voEditEnd(id){this.setState(st=>{const e={...(st.voEdit||{})};delete e[id];return{voEdit:e}})}
  voRegenerate=async m=>{const s=this.state,e=(s.voEdit||{})[m.id];if(!e||s.voBusy||!s.pid)return;const text=(e.text||'').trim();if(!text){this.toast('Write the line first.');return}
    const pid=s.pid,busy='line:'+m.id;this.setState({voBusy:busy,voError:''});
    try{const row=await IMK.voice.generate(this,{text,voice:e.voice||this.voVoiceId(this.state)});if(this.state.pid!==pid)return;this.voReplace(m,row);this.voEditEnd(m.id);this.toast('Line re-spoken')}
    catch(err){if(this.state.pid===pid)this.setState({voError:said(err)})}
    finally{if(this.state.voBusy===busy)this.setState({voBusy:null})}};
  voDelete(m){if(this.state.voPlaying===m.id){try{this.voAudio.pause()}catch(_){}this.setState({voPlaying:null})}return this.removeMedia(m)}
  // Timeline look of a voice-over clip: its words as the label, a microphone icon, its own colour.
  voClip(c,m){if(!m||!m.vo||typeof m.vo!=='object')return null;const words=String(m.vo.text||'').split('\n')[0].trim();
    return{label:words||(m.vo.source==='mic'?'Microphone take':m.name||'Voice-over'),icon:'🎙',bg:VO_BG}}
  voPanel(s){
    // The voices load once, when the Voice-over tab is first opened (after render, never inside it).
    if(s.lTab==='voice'&&!s.voVoicesState&&!this.voVoicesAsked){this.voVoicesAsked=true;Promise.resolve().then(()=>this.voLoadVoices())}
    const voices=s.voVoices||[],voice=this.voVoiceId(s),busy=s.voBusy||null,rec=s.voRec||null,text=s.voDraft||'',edits=s.voEdit||{},clips=s.clips||[],noVoices=!voices.length;
    const canGen=!!s.pid&&!!text.trim()&&!busy&&!rec&&!noVoices,canRec=!!s.pid&&!busy&&!rec;
    const voiceOpts=voices.map(v=>({v:v.id,label:(v.provider&&v.provider!=='Windows'?v.provider+' · ':'')+v.label+(v.lang?' ('+v.lang+')':'')}));
    const nameOf=id=>{const v=voices.find(x=>x.id===id);return v?v.label:String(id||'').replace(/^windows:|^plugin:[^:]*:/,'')};
    const voicesNote=s.voVoicesState==='loading'||!s.voVoicesState?'Loading voices…':s.voVoicesState==='error'?'Voices are unavailable: '+(s.voVoicesError||'try again later'):noVoices?'No voices on this PC. Add Windows voices, or turn on a voice plugin such as ElevenLabs.':'';
    const lines=this.voLines(s).map(m=>{const used=clips.filter(c=>c.mediaId===m.id).sort((a,b)=>a.start-b.start),e=edits[m.id],editing=!!e,playing=s.voPlaying===m.id,speaking=busy==='line:'+m.id,mic=m.vo.source==='mic',ready=!busy&&!!e&&!!e.text.trim()&&!noVoices;
      return{id:m.id,text:m.vo.text||(mic?'Microphone take, no words typed':'No words'),textColor:m.vo.text?'var(--fg)':'var(--muted)',
        meta:(mic?'Microphone':nameOf(m.vo.voice)||'Voice')+' · '+(+m.duration||0).toFixed(1)+' s',
        where:used.length?(used.length===1?'On the timeline at '+at(used[0].start):'On the timeline '+used.length+'× · first at '+at(used[0].start)):'Not on the timeline yet',whereColor:used.length?'var(--green)':'var(--muted)',
        border:speaking||playing?'var(--accent)':'var(--border)',draggable:!editing,cursor:editing?'default':'grab',
        playGlyph:playing?'■':'▶',playTitle:playing?'Stop':'Listen',playBg:playing?'var(--accent)':'var(--card)',playFg:playing?'var(--fg-inverse)':'var(--fg)',
        onPlay:ev=>{if(ev&&ev.stopPropagation)ev.stopPropagation();this.voPlay(m)},onPlace:()=>this.voPlace(m),onEdit:()=>this.voEditStart(m),onDelete:()=>this.voDelete(m),
        onDragStart:ev=>{if(editing){ev.preventDefault();return}ev.dataTransfer.setData('text/plain','media:'+m.id);ev.dataTransfer.effectAllowed='copy'},
        editing,notEditing:!editing,draft:e?e.text:'',editVoice:e?e.voice:'',onDraft:ev=>this.voEditSet(m.id,'text',ev.target.value),onEditVoice:ev=>this.voEditSet(m.id,'voice',ev.target.value),
        onRegen:()=>this.voRegenerate(m),onCancel:()=>this.voEditEnd(m.id),cantRegen:!ready,regenLabel:speaking?'Speaking…':'Regenerate',
        regenBg:ready?'var(--accent)':'var(--bg-hover)',regenFg:ready?'var(--fg-inverse)':'var(--muted)'}});
    return{voNoProject:!s.pid,voText:text,voOnText:e=>this.setState({voDraft:e.target.value}),voVoiceOpts:voiceOpts,voVoice:voice,voOnVoice:e=>this.setState({voVoice:e.target.value}),voNoVoices:noVoices,
      voHasVoicesNote:!!voicesNote,voVoicesNote:voicesNote,voAtLabel:'at '+at(s.t),
      voGenerate:this.voGenerate,voCantGen:!canGen,voGenLabel:busy==='generate'?'Speaking…':'Generate',voGenBg:canGen?'var(--accent)':'var(--bg-hover)',voGenFg:canGen?'var(--fg-inverse)':'var(--muted)',voGenCursor:canGen?'pointer':'default',
      voRecording:!!rec,voNotRecording:!rec,voRecord:this.voRecord,voCantRec:!canRec,voRecLabel:busy==='record'?'Saving…':'Record',voStop:this.voStop,voCancelRec:this.voCancelRec,voRecClock:clock(s.voRecSecs||0),
      voHasRecNote:!!s.voRecNote,voRecNote:s.voRecNote||'',voHasError:!!s.voError,voError:s.voError||'',
      voHint:rec?'Say the line now. Stop puts the take on the voice-over track at '+at(this.voRecAt)+' with the words above.':'Generate speaks the words with the voice; Record takes them from your microphone. Either lands on the voice-over track at the playhead.',
      voLines:lines,voEmpty:!lines.length,voCount:String(lines.length)}}
};
})();
