/* The sound mixer. A clip plays through its own gain, effects and pan into its track, the track into a bus
   (dialogue, music, game, effects), the buses into the master. Plugs in through ui/ext.js.

   Stored, each only when it is not at its default:
     clip      gainDb, pan (-1..1), inserts[], gainEnv [{t, db}] (t in seconds of the source, so a trim or split keeps it),
               fadeInCurve, fadeOutCurve
     lane      mute, solo, bus
     sequence  audio {tracks: {laneId: {gainDb, pan, inserts}}, buses: {bus or master: {gainDb, pan, mute, solo, inserts}},
               duck: {db, lead, hold, release, bus, speech: {media id: [[from, to, 0 when left out]]}},
               softCuts, loudness: {off} or {lufs, peak}}; the last two only change the export
     insert    {id, kind, on: false when bypassed, params: only those that differ from KINDS}
   Solo is for listening: it never reaches a recording or the export. -60 dB is silence. A project without any of this
   plays exactly as before: it never enters the graph. The export makes the same sound: backend/audio (route, inserts, duck). */
(()=>{
'use strict';
const FLOOR=-60,TOP=12,EMPTY={},LUFS_OFF=-0.691;
const BUSES=[['dialogue','Dialogue'],['music','Music'],['game','Game'],['effects','Effects']];
const CURVES=[['linear','Straight'],['equal','Even power'],['s','Soft'],['slow','Slow start']];
// kind: [name, {param: [label, default, low, high, step, unit]}]
const KINDS={
 eq:['Equaliser',{low:['Low',0,-24,24,.5,'dB'],lowHz:['Low at',120,20,1000,5,'Hz'],mid:['Mid',0,-24,24,.5,'dB'],midHz:['Mid at',1000,100,10000,10,'Hz'],midQ:['Mid width',1,.1,10,.1,'Q'],high:['High',0,-24,24,.5,'dB'],highHz:['High at',8000,1000,18000,50,'Hz']}],
 highpass:['Low cut',{freq:['Below',80,20,2000,5,'Hz']}],
 lowpass:['High cut',{freq:['Above',12000,200,20000,50,'Hz']}],
 denoise:['Noise removal',{threshold:['Noise under',-50,-80,-20,.5,'dB'],amount:['Lower by',12,0,40,1,'dB']}],
 gate:['Gate',{threshold:['Opens at',-45,-80,0,.5,'dB'],ratio:['Ratio',4,1,20,.5,':1'],range:['Closed',-40,-60,0,1,'dB'],attack:['Attack',5,.1,200,.5,'ms'],release:['Release',150,10,2000,5,'ms']}],
 comp:['Compressor',{threshold:['Threshold',-20,-60,0,.5,'dB'],ratio:['Ratio',3,1,20,.1,':1'],attack:['Attack',10,.1,200,.5,'ms'],release:['Release',150,10,2000,5,'ms'],knee:['Knee',2.8,1,8,.1,''],makeup:['Make-up',0,0,24,.5,'dB']}],
 deess:['De-esser',{freq:['Above',5500,2000,12000,50,'Hz'],threshold:['Threshold',-30,-60,0,.5,'dB'],ratio:['Ratio',4,1,20,.5,':1'],release:['Release',60,10,500,5,'ms']}],
 hum:['Hum filter',{freq:['Mains',50,40,70,1,'Hz'],harmonics:['Overtones',4,1,8,1,''],q:['Width',30,5,60,1,'Q']}],
 reverb:['Reverb',{time:['Length',1.2,.2,5,.1,'s'],mix:['Mix',20,0,100,1,'%']}],
 delay:['Delay',{time:['Time',250,20,2000,5,'ms'],feedback:['Repeats',30,0,90,1,'%'],mix:['Mix',25,0,100,1,'%']}],
 limit:['Limiter',{ceiling:['Ceiling',-1,-24,0,.1,'dB'],release:['Release',50,1,1000,1,'ms']}]};
const DYNAMIC=new Set(['gate','comp','deess','limit','denoise']),BANDS=[200,800,2500,7000],DUCK={db:8,lead:.08,hold:.2,release:.35};
const between=(v,a,b)=>Math.max(a,Math.min(b,v));
const amp=db=>db<=FLOOR?0:Math.pow(10,db/20),toDb=v=>v>0?20*Math.log10(v):-Infinity;
// Where a level sits on a fader and its meter (0 bottom, 1 top): 0 dB at three quarters.
const pos=db=>db<=FLOOR?0:db<=0?.75*Math.pow((db-FLOOR)/-FLOOR,1.6):Math.min(1,.75+.25*db/TOP);
const unpos=x=>x<=0?FLOOR:x<=.75?FLOOR-FLOOR*Math.pow(x/.75,1/1.6):Math.min(TOP,(x-.75)*4*TOP);
const say=db=>db<=FLOOR?'-∞':(db>0?'+':'')+(Math.round(db*10)/10);
const curve=(name,x)=>name==='equal'?Math.sin(x*Math.PI/2):name==='s'?.5-.5*Math.cos(x*Math.PI):name==='slow'?x*x:x;
const paramsOf=i=>{const out={};for(const[k,d]of Object.entries(KINDS[i.kind][1]))out[k]=i.params?.[k]??d[1];return out};
const known=list=>(list||[]).filter(i=>KINDS[i.kind]),live=list=>known(list).filter(i=>i.on!==false);
// The volume points of a clip in dB at a second of its source: straight lines in dB, flat before the first and after the last.
function envAt(env,t){if(!env||!env.length)return 0;if(t<=env[0].t)return env[0].db;for(let i=1;i<env.length;i++){const a=env[i-1],b=env[i];if(t<b.t)return a.db+(b.db-a.db)*(t-a.t)/(b.t-a.t)}return env[env.length-1].db}
const shaped=c=>c.gainDb||c.gainEnv?.length||c.fadeInCurve||c.fadeOutCurve;
// What a clip's own settings make of its volume; the panel has already put the straight fades into v.
function level(c,p,v){const len=window.IMKExt.length(c),fit=(name,x)=>x>0&&x<1&&name?curve(name,x)/x:1;
 if(c.fadeIn)v*=fit(c.fadeInCurve,p/c.fadeIn);if(c.fadeOut)v*=fit(c.fadeOutCurve,(len-p)/c.fadeOut);
 return v*amp(c.gainDb||0)*amp(c.gainEnv?.length?envAt(c.gainEnv,window.IMKExt.at(c,p)):0)}
const audioOf=s=>(s.seqs||[]).find(q=>q.id===s.seqCur)?.audio||EMPTY;
// Drops what is at its default, so an untouched project stores nothing.
function tidy(o){const out={};for(const[k,v]of Object.entries(o)){if(v===undefined||v===null||v===false||v===0||Array.isArray(v)&&!v.length||typeof v==='object'&&!Array.isArray(v)&&!Object.keys(v).length)continue;out[k]=v}return out}
// The bus of a track nobody has chosen one for: voice-over is dialogue, tracks with video are the game, the rest is music.
function autoBus(c,lane){const media=(c.state.clips||[]).filter(q=>q.track===lane.id).map(q=>c.md(q.mediaId)).filter(Boolean);return lane.vo||media.some(m=>m.vo)?'dialogue':media.some(m=>m.kind==='video')||lane.main&&!media.length?'game':'music'}
const busOf=(c,lane)=>BUSES.some(([k])=>k===lane.bus)?lane.bus:autoBus(c,lane);
function busy(s){const a=audioOf(s);return !!(s.mxOpen||a.tracks||a.buses||a.duck||(s.lanes||[]).some(l=>l.bus)||(s.clips||[]).some(c=>c.pan||c.inserts?.length))}

// ---------- ducking: backend/audio/duck.py makes the same curve ----------
// Where source seconds a..b play on a clip, in clip seconds.
function onClip(c,a,b){const X=window.IMKExt;if(!window.IMKRetime?.retimed(c))return[[(Math.max(a,c.in)-c.in)/c.speed,(Math.min(b,c.out)-c.in)/c.speed]];
 const len=X.length(c),n=Math.max(1,Math.ceil(len/.02)),out=[];let from=null;for(let i=0;i<=n;i++){const p=len*i/n,s=X.at(c,p),on=s>=a&&s<=b;if(on&&from===null)from=p;else if(!on&&from!==null){out.push([from,p]);from=null}}if(from!==null)out.push([from,len]);return out}
// [[from, to]] on the timeline where these clips talk. Two lines closer than one dip are one: the music does not pump.
function spoken(clips,duck){const d={...DUCK,...duck},rows=[],near=d.lead+d.hold+d.release,out=[];
 for(const c of clips){const said=d.speech?.[c.mediaId];for(const r of said?.length?said:[[c.in,c.out]]){if(r.length>2&&!r[2]||r[1]<=c.in||r[0]>=c.out)continue;for(const[p,q]of onClip(c,r[0],r[1]))if(q>p)rows.push([c.start+p,c.start+q])}}
 rows.sort((x,y)=>x[0]-y[0]||x[1]-y[1]);for(const[a,b]of rows){const l=out[out.length-1];if(l&&a-l[1]<=near)l[1]=Math.max(l[1],b);else out.push([a,b])}return out}
const dips=(clips,duck)=>{const d={...DUCK,...duck};return spoken(clips,d).flatMap(([a,b])=>[{t:a-d.lead,db:0},{t:a,db:-d.db},{t:b+d.hold,db:-d.db},{t:b+d.hold+d.release,db:0}])};
// The value of a curve at t, found by halving: a long video has thousands of points.
function dipAt(rows,t){if(!rows.length||t<=rows[0].t||t>=rows[rows.length-1].t)return 0;let a=0,b=rows.length-1;while(b-a>1){const m=(a+b)>>1;if(rows[m].t<=t)a=m;else b=m}const p=rows[a],q=rows[b];return p.db+(q.db-p.db)*(t-p.t)/(q.t-p.t)}
// The clips that lower the music: what is heard of the tracks on the dialogue bus.
function voices(c,s){const on=new Set((s.lanes||[]).filter(l=>!l.mute&&busOf(c,l)==='dialogue').map(l=>l.id));return(s.clips||[]).filter(q=>{const m=on.has(q.track)&&!q.muted&&q.volume&&c.md(q.mediaId);return m&&(m.kind==='audio'||m.kind==='video')&&m.has_audio!==false})}

// Reflections of the reverb, as backend/audio/inserts.py makes them: [ms, strength].
function taps(first,share,count,seed,seconds){const out=[];let x=seed;for(let i=0;i<count;i++){x=x*16807%2147483647;const ms=first+(seconds*1000*share-first)*(i+x/2147483647)/count;out.push([Math.round(ms*48)/48,Math.pow(10,-3*ms/1000/seconds)])}
 const loud=Math.sqrt(out.reduce((a,[,d])=>a+d*d,0));return out.map(([ms,d])=>[ms,d/loud])}

// ---------- the graph ----------
const stereo=(actx,gain=1)=>{const g=actx.createGain();g.channelCount=2;g.channelCountMode='explicit';g.channelInterpretation='speakers';g.gain.value=gain;return g};
const glide=(param,v,actx)=>{if(Math.abs(param.value-v)>1e-5)param.setTargetAtTime(v,actx.currentTime,.008)};
// One effect: {in, out, set(params)}. Null while the sound thread is not loaded, then it is left out.
function effect(actx,kind,ready){
 const filter=(type,freq)=>{const f=actx.createBiquadFilter();f.type=type;if(freq){f.frequency.value=freq;f.Q.value=20*Math.log10(Math.SQRT1_2)}return f},nyq=actx.sampleRate/2-1;
 // Taken apart into five bands that add up to the sound itself; each closes by itself when only noise is left in it.
 if(kind==='denoise'){if(!ready)return null;const input=stereo(actx),out=stereo(actx),gates=[];let rest=input;for(let i=0;i<=BANDS.length;i++){const g=effect(actx,'gate',true);gates.push(g);g.out.connect(out);if(i===BANDS.length){rest.connect(g.in);break}
   const low=filter('lowpass',BANDS[i]),minus=stereo(actx,-1),next=stereo(actx);rest.connect(low);low.connect(g.in);low.connect(minus);rest.connect(next);minus.connect(next);rest=next}
  return{in:input,out,set(p){for(const g of gates)g.set({threshold:p.threshold,ratio:3,range:-p.amount,attack:5,release:120})},stop(){for(const g of gates)g.stop()}}}
 if(kind==='reverb'){const input=stereo(actx),out=stereo(actx),wet=stereo(actx,0),hp=filter('highpass',150),lp=filter('lowpass',6000),split=actx.createChannelSplitter(2),join=actx.createChannelMerger(2),conv=[0,1,2].map(()=>{const c=actx.createConvolver();c.normalize=false;return c});
  input.connect(out);input.connect(hp);hp.connect(lp);lp.connect(split);split.connect(conv[0],0);split.connect(conv[1],1);conv[0].connect(join,0,0);conv[1].connect(join,0,1);join.connect(conv[2]);conv[2].connect(wet);wet.connect(out);
  const room=rows=>{const at=ms=>Math.round(ms*actx.sampleRate/1000),b=actx.createBuffer(1,at(rows[rows.length-1][0])+1,actx.sampleRate),d=b.getChannelData(0);for(const[ms,v]of rows)d[at(ms)]+=v;return b};let time=0;
  return{in:input,out,set(p){glide(wet.gain,p.mix/100,actx);if(time===p.time)return;time=p.time;conv[0].buffer=room(taps(11,.25,24,17,time));conv[1].buffer=room(taps(11,.25,24,43,time));conv[2].buffer=room(taps(3,.6,24,71,time))},stop(){hp.disconnect()}}}
 if(DYNAMIC.has(kind)){if(!ready)return null;let n=null;const io={in:stereo(actx),out:stereo(actx),set(p){if(n)n.port.postMessage({mode:kind,p});else{n=new AudioWorkletNode(actx,'imk-dynamics',{numberOfInputs:1,numberOfOutputs:1,outputChannelCount:[2],channelCount:2,channelCountMode:'explicit',processorOptions:{mode:kind,p}});io.in.connect(n);n.connect(io.out)}},stop(){n?.port.postMessage('stop')}};return io}
 const chain=list=>{for(let i=1;i<list.length;i++)list[i-1].connect(list[i]);return{in:list[0],out:list[list.length-1]}};
 if(kind==='eq'){const[a,b,c]=[filter('lowshelf'),filter('peaking'),filter('highshelf')];return{...chain([a,b,c]),set(p){glide(a.frequency,p.lowHz,actx);glide(a.gain,p.low,actx);glide(b.frequency,p.midHz,actx);glide(b.gain,p.mid,actx);glide(b.Q,p.midQ,actx);glide(c.frequency,Math.min(nyq,p.highHz),actx);glide(c.gain,p.high,actx)}}}
 // Web Audio takes the Q of these two in dB: -3 dB is the flat one.
 if(kind==='highpass'||kind==='lowpass'){const f=filter(kind);f.Q.value=20*Math.log10(Math.SQRT1_2);return{in:f,out:f,set(p){glide(f.frequency,Math.min(nyq,p.freq),actx)}}}
 if(kind==='hum'){const list=Array.from({length:8},()=>filter('notch')),pass=stereo(actx);let n=0;return{in:pass,out:null,set(p){for(let i=0;i<8;i++){glide(list[i].frequency,p.freq*(i+1),actx);glide(list[i].Q,p.q,actx)}
    if(n===p.harmonics)return;n=p.harmonics;pass.disconnect();for(const f of list)f.disconnect();const used=chain([pass,...list.slice(0,n)]);if(!this.out)this.out=stereo(actx);used.out.connect(this.out)}}}
 // One delay per repeat, as in the export: a loop would come round one block of samples late each time.
 const input=stereo(actx),out=stereo(actx),wet=stereo(actx,0),echoes=[];input.connect(out);wet.connect(out);
 return{in:input,out,set(p){let n=0;for(let v=p.mix/100;v>.001&&n<64;v*=p.feedback/100)n++;
   while(echoes.length>n){const e=echoes.pop();(echoes.length?echoes[echoes.length-1].d:input).disconnect(e.g);e.d.disconnect()}
   while(echoes.length<n){const g=stereo(actx),d=actx.createDelay(2.1);d.delayTime.value=p.time/1000;(echoes.length?echoes[echoes.length-1].d:input).connect(g);g.connect(d);d.connect(wet);echoes.push({g,d})}
   echoes.forEach((e,i)=>{glide(e.d.delayTime,p.time/1000,actx);glide(e.g.gain,i?p.feedback/100:1,actx)});glide(wet.gain,p.mix/100,actx)}}}
// A row of effects between two nodes. It is only put together anew when an effect comes, goes or moves.
class Rack{
 constructor(actx,from,to){Object.assign(this,{actx,from,to,sig:null,units:[]})}
 set(list,ready){const on=live(list),sig=on.map(i=>i.id+i.kind).join('|')+(ready&&on.some(i=>DYNAMIC.has(i.kind))?'+':'');
  if(sig!==this.sig){this.sig=sig;this.from.disconnect();for(const u of this.units){u.out?.disconnect();u.stop?.()}
   this.units=on.map(i=>{const u=effect(this.actx,i.kind,ready);if(u)u.id=i.id;return u}).filter(Boolean);for(const u of this.units)u.set(paramsOf(on.find(i=>i.id===u.id)));
   let at=this.from;for(const u of this.units){at.connect(u.in);at=u.out}at.connect(this.to);this.seen=list;return}
  if(this.seen===list)return;this.seen=list;for(const u of this.units)u.set(paramsOf(on.find(i=>i.id===u.id)))}
 drop(){this.from.disconnect();for(const u of this.units){u.out?.disconnect();u.stop?.()}this.units=[];this.sig=null}
}
class Strip{
 constructor(actx,to){this.actx=actx;this.in=stereo(actx);this.fader=stereo(actx);this.pan=actx.createStereoPanner();this.rack=new Rack(actx,this.in,this.fader);this.rack.set([],false);this.dip=stereo(actx);this.fader.connect(this.dip);this.dip.connect(this.pan);
  const split=actx.createChannelSplitter(2);this.pan.connect(split);this.ears=[0,1].map(i=>{const a=actx.createAnalyser();a.fftSize=2048;split.connect(a,i);return a});this.buf=new Float32Array(2048);this.shown=[0,0];this.peak=0;this.route(to)}
 route(to){if(this.to===to)return;if(this.to)this.pan.disconnect(this.to);this.to=to;if(to)this.pan.connect(to)}
 set({gain,pan,inserts},ready){glide(this.fader.gain,gain,this.actx);glide(this.pan.pan,pan,this.actx);this.rack.set(inserts,ready)}
 // The highest sample since about 40 ms ago, per channel; a frame comes sooner than that, so no peak is missed.
 read(){return this.ears.map(a=>{a.getFloatTimeDomainData(this.buf);let m=0;for(const v of this.buf){const x=v<0?-v:v;if(x>m)m=x}return m})}
 drop(){this.rack.drop();this.fader.disconnect();this.dip.disconnect();this.pan.disconnect()}
}

const toLufs=power=>power>0?LUFS_OFF+10*Math.log10(power):-Infinity,mean=a=>a.reduce((x,y)=>x+y,0)/a.length;
// Integrated loudness: 400 ms blocks every 100 ms, without silence and without what is 10 LU below the rest.
function integrated(blocks){let on=blocks.filter(p=>toLufs(p)>-70);if(!on.length)return -Infinity;const gate=toLufs(mean(on))-10;on=on.filter(p=>toLufs(p)>gate);return toLufs(mean(on))}

// ---------- the panel's mixer ----------
class Mixer{
 constructor(c){this.c=c;this.strips=new Map();this.blocks=[];this.steps=[];this.ready=false}
 start(){const actx=this.c.actx;if(!actx||this.actx===actx)return;this.actx=actx;this.strips.clear();
  const m=this.strip('b:master',actx.destination);if(this.c.dest)m.pan.connect(this.c.dest);
  for(const[k]of BUSES)this.strip('b:'+k,m.in);
  if(!actx.audioWorklet){this.failed=true;return}
  actx.audioWorklet.addModule(new URL('mixer-worklet.js',document.baseURI).href).then(()=>{this.ready=true;const n=new AudioWorkletNode(actx,'imk-loudness',{numberOfInputs:1,numberOfOutputs:0,channelCount:2,channelCountMode:'explicit'});m.pan.connect(n);
    n.port.onmessage=e=>this.heard(e.data);this.tell()}).catch(()=>{this.failed=true;this.tell()})}
 tell(){this.last=null;this.c.setState(s=>({mxTick:(s.mxTick|0)+1}))}
 strip(key,to){let q=this.strips.get(key);if(!q)this.strips.set(key,q=new Strip(this.actx,to));else q.route(to);return q}
 // 100 ms of sound at the master. Only what plays counts towards the loudness of the video.
 heard(power){if(!this.c.state.playing)return;const n=this.steps;n.push(power);if(n.length>30)n.shift();if(n.length>=4)this.blocks.push(mean(n.slice(-4)))}
 resetLoudness(){this.blocks=[];this.steps=[];for(const q of this.strips.values())q.peak=0}
 loudness(){const n=this.steps;return{now:n.length>=4?toLufs(mean(n.slice(-4))):-Infinity,short:n.length?toLufs(mean(n)):-Infinity,whole:integrated(this.blocks)}}
 // Brings the graph to what is stored. Runs with every frame, works only after a change.
 apply(s=this.c.state){if(!this.actx)return;const a=audioOf(s),lanes=s.lanes||[],listening=!s.recording&&!this.c.referenceCapture;if(this.last&&this.last.a===a&&this.last.listening===listening&&this.last.lanes===lanes&&this.last.clips===s.clips&&this.last.media===s.media)return;this.last={a,listening,lanes,clips:s.clips,media:s.media};
  const tracks=a.tracks||EMPTY,buses=a.buses||EMPTY,busSolo=listening&&BUSES.some(([k])=>buses[k]?.solo),out=(q,on)=>({gain:on&&!q.mute?amp(q.gainDb||0):0,pan:q.pan||0,inserts:q.inserts||[]});
  // A soloed track silences the players of the others itself (ui/editor/timeline.js).
  for(const l of lanes)this.strip('t:'+l.id,this.strips.get('b:'+busOf(this.c,l)).in).set(out(tracks[l.id]||EMPTY,true),this.ready);
  for(const[k]of BUSES)this.strips.get('b:'+k).set(out(buses[k]||EMPTY,!busSolo||buses[k]?.solo),this.ready);
  this.strips.get('b:master').set(out(buses.master||EMPTY,true),this.ready);
  this.dips=a.duck?dips(voices(this.c,s),a.duck):[];this.ducked='b:'+(a.duck?.bus||'music');
  for(const[key,q]of this.strips)if(key[0]==='t'&&!lanes.some(l=>'t:'+l.id===key)){q.drop();this.strips.delete(key)}}
 // The dip of this moment. A frame is short enough for the curve; the glide takes the steps out.
 duck(t){for(const[k]of BUSES){const key='b:'+k,q=this.strips.get(key);if(q)glide(q.dip.gain,this.dips?.length&&key===this.ducked?amp(dipAt(this.dips,t+.02)):1,this.actx)}}
 // A player goes through its clip's effects and pan into its track, instead of straight to the speakers.
 wire(e,clip){if(!e._src||!e._gain||e._wired===clip&&e._wiredReady===this.ready)return;const to=this.strips.get('t:'+clip.track);if(!to)return;
  // Taking over a player that already sounds clicks once; that click is no peak of the video (see paint).
  if(!e._mx){if(!e.paused)this.joined=performance.now();e._gain.disconnect();const end=window.IMKExt.route(this.actx,e._gain,clip,this.c),from=stereo(this.actx),pan=this.actx.createStereoPanner();end.connect(from);e._mx={pan,rack:new Rack(this.actx,from,pan),to:null}}
  const x=e._mx;x.rack.set(clip.inserts||[],this.ready);glide(x.pan.pan,clip.pan||0,this.actx);if(x.to!==to.in){x.pan.disconnect();x.pan.connect(to.in);x.to=to.in}e._wired=clip;e._wiredReady=this.ready}
 unwire(e){if(!e||!e._mx)return;try{e._gain.disconnect();e._mx.rack.drop();e._mx.pan.disconnect()}catch(_){}e._mx=null;e._wired=null}

 // ---------- meters: painted straight onto the page, the panel is not redrawn for them ----------
 watch(){if(this.raf||!this.c.state.mxOpen||IMK.hidden)return;this.raf=requestAnimationFrame(()=>{this.raf=0;if(this.paint())this.watch()})}
 paint(){const root=document.getElementById('imk-mixer');if(!root||!this.actx)return this.c.state.mxOpen&&this.c.state.playing;
  const now=performance.now(),dt=Math.min(.1,(now-(this.painted||now))/1000);this.painted=now;if(this.joined&&now-this.joined>250){this.joined=0;for(const q of this.strips.values())q.peak=0}let moving=this.c.state.playing;const text=now-(this.wrote||0)>120||!moving;if(text)this.wrote=now;
  for(const el of root.querySelectorAll('[data-mx-meter]')){const q=this.strips.get(el.getAttribute('data-mx-meter'));if(!q)continue;const got=q.read();
   got.forEach((v,i)=>{q.shown[i]=Math.max(v,q.shown[i]*Math.pow(10,-dt*26/20));if(q.shown[i]<.0005)q.shown[i]=0;else moving=true;if(this.c.state.playing)q.peak=Math.max(q.peak,v);const bar=el.children[i];if(bar)bar.style.clipPath='inset('+((1-pos(toDb(q.shown[i])))*100).toFixed(1)+'% 0 0 0)'});
   if(text){const num=el.parentElement.parentElement.querySelector('[data-mx-peak]');if(num){const db=toDb(q.peak);num.textContent=db>FLOOR?db.toFixed(1):'-∞';num.style.color=db>0?'var(--red)':db>-1?'var(--amber)':'var(--muted)'}}}
  if(text){const L=this.loudness();for(const el of root.querySelectorAll('[data-mx-lufs]')){const v=L[el.getAttribute('data-mx-lufs')];el.textContent=v>-70?v.toFixed(1):'–'}}
  return moving}

 // ---------- changes ----------
 // One undo step per control: only a drag or repeated keys on the same one belong together.
 step(what){const c=this.c;if(!this.burst||this.stepped!==what)c.commitHistory();this.stepped=what;clearTimeout(this.burst);this.burst=setTimeout(()=>{this.burst=null},600)}
 read(key,s=this.c.state){const a=audioOf(s),id=key.slice(2);if(key[0]==='c')return(s.clips||[]).find(q=>q.id===id)||EMPTY;const q=(key[0]==='t'?a.tracks:a.buses)?.[id]||EMPTY;if(key[0]!=='t')return q;const l=(s.lanes||[]).find(x=>x.id===id)||EMPTY;return{...q,mute:l.mute,solo:l.solo}}
 set(key,patch){const id=key.slice(2);if(key[0]==='c'){this.c.setClip(id,patch);return}this.step(key+Object.keys(patch));
  if(key[0]==='t'&&('mute' in patch||'solo' in patch||'bus' in patch)){this.c.setState(s=>({lanes:s.lanes.map(l=>{if(l.id!==id)return l;const n={...l,...patch};if(!n.solo)delete n.solo;if(!n.bus)delete n.bus;return n})}));return}
  this.c.setState(s=>({seqs:s.seqs.map(q=>{if(q.id!==s.seqCur)return q;const a=q.audio||EMPTY,group=key[0]==='t'?'tracks':'buses',rows={...a[group],[id]:tidy({...a[group]?.[id],...patch})};
    if(group==='tracks')for(const k of Object.keys(rows))if(!s.lanes.some(l=>l.id===k))delete rows[k];const audio=tidy({...a,[group]:tidy(rows)}),n={...q,audio};if(!Object.keys(audio).length)delete n.audio;return n})}))}
 audio(patch,what){this.step(what||Object.keys(patch)+'');this.c.setState(s=>({seqs:s.seqs.map(q=>{if(q.id!==s.seqCur)return q;const audio=tidy({...q.audio,...patch}),n={...q,audio};if(!Object.keys(audio).length)delete n.audio;return n})}))}
 // Ducking on: every voice lowers the music at once, over the whole clip; then its files are listened to for where someone talks.
 async listen(again){const c=this.c,pid=c.state.pid,seq=c.state.seqCur,had=audioOf(c.state).duck,ids=[...new Set(voices(c,c.state).map(q=>q.mediaId))].filter(id=>again||!had?.speech?.[id]);if(!had)this.audio({duck:{...DUCK}},'duck');
  this.duckNote=ids.length?'Listening…':voices(c,c.state).length?'':'Send the track with the voice to the Dialogue bus.';this.tell();
  for(const id of ids){let rows,note='';try{if(c.state.saveState!=='Saved')await c.save();const r=await IMK.rpc('imk_audio_listen',{project_id:pid,media_id:id});rows=r.speech;if(!rows?.length)note='No voice was found in '+(c.md(id)?.name||'a file')+'. The music is lowered under all of it.'}catch(e){note=e?.message||'The voice could not be listened to.'}
   const now=audioOf(c.state).duck;if(c.state.pid!==pid||c.state.seqCur!==seq||!now)return;this.duckNote=note;if(rows?.length)this.audio({duck:{...now,speech:{...now.speech,[id]:rows}}},'duck');else this.tell()}}
 // One stretch of speech left out of the ducking, or taken in again.
 leave(id,i){const d=audioOf(this.c.state).duck;if(!d)return;this.audio({duck:{...d,speech:{...d.speech,[id]:d.speech[id].map((r,j)=>j!==i?r:r.length>2&&!r[2]?[r[0],r[1]]:[r[0],r[1],0])}}},'speech'+id+i)}
 inserts(key,fn){this.set(key,{inserts:fn(known(this.read(key).inserts))})}
 toggle(open=!this.c.state.mxOpen){const c=this.c,s=c.state;if(open===!!s.mxOpen)return;
  if(open){c.ensureAudio();const h=s.tlH||c.defTlH(),room=(c.mainRef.current?.clientHeight||900)-240;this.before=s.float?null:{from:s.tlH,to:Math.max(h,Math.min(h+190,room))};c.setState({mxOpen:true,...(this.before?{tlH:this.before.to}:{})},()=>this.watch())}
  else{const b=this.before;this.before=null;c.setState({mxOpen:false,...(b&&s.tlH===b.to?{tlH:b.from}:{})})}}

 // ---------- what the markup reads ----------
 // A number that can be typed. The text being typed belongs to the field until Enter, Tab or a click elsewhere.
 field(id,value,show,lo,hi,step,put){const d=this.draft,on=d&&d.id===id,write=text=>{this.draft={id,text};this.c.setState(s=>({mxTick:(s.mxTick|0)+1}))},parse=t=>/∞|inf/i.test(t)?lo:parseFloat(String(t).replace(',','.'));
  return{num:on?d.text:show,onFocus:e=>{const el=e.currentTarget;write(String(value));setTimeout(()=>{try{el.select()}catch(_){}},0)},onNum:e=>write(e.target.value),
   onBlur:()=>{const q=this.draft;this.draft=null;const v=q&&q.id===id&&q.text!==String(value)?parse(q.text):NaN;if(Number.isFinite(v))put(between(v,lo,hi));else this.c.setState(s=>({mxTick:(s.mxTick|0)+1}))},
   onKey:e=>{if(e.key==='Enter')e.currentTarget.blur();else if(e.key==='Escape'){this.draft=null;e.currentTarget.blur()}else if(e.key==='ArrowUp'||e.key==='ArrowDown'){e.preventDefault();const now=parse(this.draft?.text??value),v=between(+((Number.isFinite(now)?now:value)+(e.key==='ArrowUp'?1:-1)*step*(e.shiftKey?10:1)).toFixed(3),lo,hi);put(v);this.draft={id,text:String(v)}}}}}
 row(key,name,s,extra){const q=this.read(key,s),db=q.gainDb||0,pan=Math.round((q.pan||0)*100),n=known(q.inserts).length,off=known(q.inserts).filter(i=>i.on===false).length,put=v=>this.set(key,{gainDb:+v.toFixed(2)});
  const flip=(k,color)=>({on:q[k]?'true':'false',bg:q[k]?color:'var(--btn-bg)',fg:q[k]?'var(--fg-inverse)':'var(--fg-dim)',run:()=>this.set(key,{[k]:!q[k]})});
  return{key,name,isBus:false,hasSwitches:key!=='b:master',bg:s.mxSel===key?'var(--bg-hover)':'transparent',weight:s.mxSel===key?'700':'600',pick:()=>this.c.setState({mxSel:key}),
   thumb:(pos(db)*100).toFixed(1)+'%',level:db,levelText:say(db)+' dB',down:e=>this.drag(e,put),reset:()=>put(0),keys:e=>{const d={ArrowUp:1,ArrowRight:1,ArrowDown:-1,ArrowLeft:-1,PageUp:6,PageDown:-6}[e.key];if(e.key==='Home'||d){e.preventDefault();e.stopPropagation();put(e.key==='Home'?0:between((this.read(key).gainDb||0)+d*(e.shiftKey?.1:1),FLOOR,24))}},
   gain:this.field(key+'.gain',db,say(db),FLOOR,24,.5,put),pan,panText:pan?(pan<0?'L ':'R ')+Math.abs(pan):'Middle',onPan:e=>this.set(key,{pan:+e.target.value/100}),panReset:()=>this.set(key,{pan:0}),
   mute:flip('mute','var(--red)'),solo:flip('solo','var(--amber)'),fx:n?'FX '+(off?n-off+'/':'')+n:'FX',fxColor:n>off?'var(--accent)':'var(--fg-dim)',clearPeak:()=>{const x=this.strips.get(key);if(x)x.peak=0;this.wrote=0;this.watch()},...extra}}
 drag(e,put){if(e.button)return;e.preventDefault();const r=e.currentTarget.getBoundingClientRect(),at=ev=>{let db=unpos(1-(ev.clientY-r.top)/r.height);if(ev.shiftKey===false&&Math.abs(db)<.6)db=0;put(Math.round(db*10)/10)};e.currentTarget.focus?.();at(e);
  const up=()=>{window.removeEventListener('pointermove',at);window.removeEventListener('pointerup',up);window.removeEventListener('pointercancel',up)};window.addEventListener('pointermove',at);window.addEventListener('pointerup',up);window.addEventListener('pointercancel',up)}
 rack(key,name){const list=known(this.read(key).inserts);return{name,empty:!list.length,note:this.failed&&list.some(i=>DYNAMIC.has(i.kind))?'Noise removal, gate, compressor, de-esser and limiter can not be heard here. The export has them.':'',
   kinds:[{v:'',label:'Add an effect…'},...Object.entries(KINDS).map(([v,k])=>({v,label:k[0]}))],add:e=>{const kind=e.target.value;if(KINDS[kind])this.inserts(key,l=>[...l,{id:Math.random().toString(36).slice(2,9),kind}])},
   list:list.map((i,at)=>{const on=i.on!==false,p=paramsOf(i),change=(k,v)=>this.inserts(key,l=>l.map(x=>{if(x.id!==i.id)return x;const params={...x.params,[k]:v};if(v===KINDS[i.kind][1][k][1])delete params[k];const n={...x,params};if(!Object.keys(params).length)delete n.params;return n}));
    return{name:KINDS[i.kind][0],on:on?'true':'false',dim:on?1:.45,dot:on?'var(--accent)':'transparent',ring:on?'var(--accent)':'var(--muted)',title:on?'On. Click to bypass':'Bypassed. Click to turn on',flip:()=>this.inserts(key,l=>l.map(x=>{if(x.id!==i.id)return x;const n={...x};if(on)n.on=false;else delete n.on;return n})),
     first:at===0,up:()=>this.inserts(key,l=>{const n=[...l];n.splice(at-1,0,n.splice(at,1)[0]);return n}),remove:()=>this.inserts(key,l=>l.filter(x=>x.id!==i.id)),
     params:Object.entries(KINDS[i.kind][1]).map(([k,[label,def,min,max,step,unit]])=>({label,min,max,step,value:p[k],onChange:e=>change(k,+e.target.value),reset:()=>change(k,def),...this.field(i.id+'.'+k,p[k],String(+(+p[k]).toFixed(2))+(unit?' '+unit:''),min,max,step,v=>change(k,v))}))}})}}
 vals(s){if(!s.mxOpen)return{open:false};const lanes=s.lanes||[],sel=s.mxSel&&(s.mxSel[0]!=='t'||lanes.some(l=>'t:'+l.id===s.mxSel))?s.mxSel:null,opts=BUSES.map(([v,label])=>({v,label}));
  const tracks=lanes.map((l,i)=>this.row('t:'+l.id,this.c.laneName(l,i),s,{isBus:true,bus:busOf(this.c,l),busOpts:opts,onBus:e=>this.set('t:'+l.id,{bus:e.target.value})})),buses=BUSES.map(([k,label])=>this.row('b:'+k,label,s)),master=this.row('b:master','Master',s),picked=[...tracks,...buses,master].find(r=>r.key===sel);
  return{open:true,close:()=>this.toggle(false),groups:[{title:'Tracks',strips:tracks},{title:'Buses',strips:buses},{title:'Output',strips:[master]}],duck:this.duckVals(s),out:this.outVals(s),hasRack:!!picked,rack:picked?this.rack(sel,picked.name):{list:[],kinds:[]},resetLoudness:()=>{this.resetLoudness();this.wrote=0;this.watch()}}}
 duckVals(s){const d=audioOf(s).duck,num=(k,label,lo,hi,step,mult,unit)=>({label,...this.field('duck.'+k,+((d?.[k]??DUCK[k])*mult).toFixed(2),+((d?.[k]??DUCK[k])*mult).toFixed(2)+' '+unit,lo*mult,hi*mult,step,v=>this.audio({duck:{...audioOf(this.c.state).duck,[k]:+(v/mult).toFixed(4)}},'duck.'+k))});
  return{on:d?'true':'false',isOn:!!d,label:d?'On':'Off',bg:d?'var(--accent)':'var(--btn-bg)',fg:d?'var(--fg-inverse)':'var(--fg-dim)',run:()=>{if(d){this.duckNote='';this.audio({duck:null},'duck')}else this.listen()},again:()=>this.listen(true),note:this.duckNote||'',hasNote:!!this.duckNote,
   nums:d?[num('db','Lower by',0,40,1,1,'dB'),num('lead','Early',0,2,10,1000,'ms'),num('hold','Hold',0,5,10,1000,'ms'),num('release','Back in',.01,5,10,1000,'ms')]:[]}}
 outVals(s){const a=audioOf(s),l=a.loudness,v=!l?'':l.off?'off':String(l.lufs),opts=[['','Set by the format'],['-14','-14 LUFS'],['-16','-16 LUFS'],['-23','-23 LUFS'],['off','As mixed']];if(!opts.some(o=>o[0]===v))opts.push([v,v+' LUFS']);
  return{level:v,opts:opts.map(([v,label])=>({v,label})),onLevel:e=>{const v=e.target.value;this.audio({loudness:!v?null:v==='off'?{off:true}:{lufs:+v,peak:-1.5}},'loudness')},soft:!!a.softCuts,onSoft:e=>this.audio({softCuts:e.target.checked},'softCuts')}}
 // Under the clips while the mixer is open: the dips on the music, and on a voice where someone talks (faint: left out).
 marks(s,c,h,pps){const d=audioOf(s).duck;if(!s.mxOpen||!d)return null;const bus=busOf(this.c,this.c.laneOf(c)),scr=s.scr||{sx:0,cw:3000},x0=scr.sx-scr.cw-c.start*pps,x1=scr.sx+2*scr.cw-c.start*pps,len=window.IMKExt.length(c);
  if(bus===(d.bus||'music')){const inside=(this.dips||[]).filter(k=>{const x=(k.t-c.start)*pps;return k.t>c.start&&k.t<c.start+len&&x>x0&&x<x1}).map(k=>[k.t-c.start,k.db]),ends=[0,len].map(p=>[p,dipAt(this.dips||[],c.start+p)]);
   return{dip:[ends[0],...inside,ends[1]].map(([p,db])=>(p*pps).toFixed(1)+','+((1-pos(db))*h).toFixed(1)).join(' '),said:[]}}
  if(bus!=='dialogue')return null;const said=[];(d.speech?.[c.mediaId]||[]).forEach((r,i)=>{if(r[1]<=c.in||r[0]>=c.out)return;const off=r.length>2&&!r[2];for(const[p,q]of onClip(c,r[0],r[1]))if(q*pps>x0&&p*pps<x1)said.push({x:(p*pps).toFixed(1),w:Math.max(2,(q-p)*pps).toFixed(1),y:h-5,dim:off?.3:1,title:off?'Left out of the ducking. Click to take it in':'The music is lowered here. Click to leave it out',run:e=>{e.stopPropagation();this.leave(c.mediaId,i)}})});return{dip:'',said}}

 // ---------- volume points on a clip ----------
 // Where a second of the source shows on the clip. Clips with a ramp, reverse or freeze know it themselves (ui/retime.js).
 place(c,t){const R=window.IMKRetime;return R?.retimed(c)?R.when(c,t):(t-c.in)/c.speed}
 line(c,h,pps){const X=window.IMKExt,len=X.length(c),env=c.gainEnv||[],y=db=>(1-pos(db))*h,own=window.IMKRetime?.retimed(c),at=[0,len],shown=env.map((k,i)=>({k,i,p:this.place(c,k.t)})).filter(q=>q.p>=0&&q.p<=len);
  if(env.length)for(let i=0;i<=(own?64:0);i++)at.push(len*i/64);for(const q of shown)at.push(q.p);
  // Straight in dB is not straight on the fader's scale, so long lines get steps in between.
  if(env.length>1)for(let i=1;i<shown.length;i++)for(let j=1;j<8;j++)at.push(shown[i-1].p+(shown[i].p-shown[i-1].p)*j/8);
  if(env.length)for(const k of env){const p=this.place(c,k.t);if(p>0&&p<len)at.push(p)}
  return{points:at.sort((a,b)=>a-b).map(p=>(p*pps).toFixed(1)+','+y(envAt(env,X.at(c,p))).toFixed(1)).join(' '),zero:y(0).toFixed(1),add:e=>this.dragPoint(e,c.id,-1),
   dots:shown.map(q=>({x:(q.p*pps).toFixed(1),y:y(q.k.db).toFixed(1),title:say(q.k.db)+' dB. Drag it, double-click removes it',down:e=>this.dragPoint(e,c.id,q.i),remove:e=>{e.stopPropagation();this.c.commitHistory();this.points(c.id,l=>l.filter((_,i)=>i!==q.i))}}))}}
 points(id,fn){this.c.guarded(s=>({clips:s.clips.map(c=>{if(c.id!==id)return c;const env=fn(c.gainEnv||[]),n={...c,gainEnv:env};if(!env.length)delete n.gainEnv;return n})}))}
 dragPoint(e,id,index){if(e.button)return;e.stopPropagation();e.preventDefault();const c=this.c,clip=c.state.clips.find(q=>q.id===id);if(!clip||c.laneOf(clip).lock)return;const box=e.currentTarget.closest('svg').getBoundingClientRect(),X=window.IMKExt,len=X.length(clip);c.commitHistory();
  const spot=ev=>{const p=between((ev.clientX-box.left)/c.state.pps,0,len);let db=unpos(between(1-(ev.clientY-box.top)/box.height,0,1));if(Math.abs(db)<.8)db=0;return{t:+X.at(clip,p).toFixed(4),db:+db.toFixed(1)}};
  const start=clip.gainEnv||[];if(index<0){const k=spot(e);k.db=+envAt(start,k.t).toFixed(1);const list=[...start,k].sort((a,b)=>a.t-b.t);index=list.indexOf(k);this.points(id,()=>list)}
  const move=ev=>{const k=spot(ev);this.points(id,l=>l.map((q,i)=>i!==index?q:{t:between(k.t,i?l[i-1].t+.01:-1e9,i<l.length-1?l[i+1].t-.01:1e9),db:k.db}))},up=()=>{window.removeEventListener('mousemove',move);window.removeEventListener('mouseup',up)};window.addEventListener('mousemove',move);window.addEventListener('mouseup',up)}
}
const mixers=new WeakMap(),of=c=>{let m=mixers.get(c);if(!m)mixers.set(c,m=new Mixer(c));return m};
const DEFAULTS={gainDb:0,pan:0,fadeInCurve:'linear',fadeOutCurve:'linear'};

const Mixin=Base=>class extends Base{
 connect(e){super.connect(e);const m=mixers.get(this),clip=m&&m.actx&&this.state.clips.find(q=>q.id===e._clip);if(clip)m.wire(e,clip)}
 // Once the graph exists it follows every change, also one that takes the last setting away.
 sync(t,playing){const s=this.state;if(busy(s)||mixers.get(this)?.actx){const m=of(this);if(!this.actx&&(playing||s.mxOpen))this.ensureAudio();m.start();m.apply(s);
   m.duck(t);super.sync(t,playing);if(m.actx)for(const c of s.clips){const e=this.pool[c.id];if(!e||!e._near)continue;if(!e._src)this.connect(e);m.wire(e,c)}
   if(playing&&!m.wasPlaying&&t<=(s.inPt||0)+.2)m.resetLoudness();m.wasPlaying=playing;if(playing)m.watch()}
  else super.sync(t,playing)}
 dropPlayer(id){mixers.get(this)?.unwire(this.pool[id]);super.dropPlayer(id)}
 // A default is not stored.
 setClip(id,patch){const p={...patch};for(const k in DEFAULTS)if(p[k]===DEFAULTS[k])p[k]=undefined;if(p.inserts&&!p.inserts.length)p.inserts=undefined;super.setClip(id,p)}
 laneVals(s,o){const r=super.laneVals(s,o),m=of(this);for(const row of r.laneRows)for(const v of row.clips){const c=v.cid&&s.clips.find(q=>q.id===v.cid),kind=c&&this.kindOf(c),show=c&&(kind==='video'||kind==='audio')&&(c.gainEnv?.length||s.mxOpen&&v.sel);v.hasMxLine=!!show;const h=parseFloat(row.h)-2*parseFloat(row.pad)-2;if(show)v.mx=m.line(c,h,s.pps);const k=c&&(kind==='video'||kind==='audio')?m.marks(s,c,h,s.pps):null;v.hasMxMarks=!!k;if(k)v.mk=k}return r}
};

window.IMKMixer={BUSES,KINDS,CURVES,FLOOR,amp,toDb,pos,unpos,curve,envAt,level,integrated,toLufs,paramsOf,busOf,audioOf,tidy,taps,spoken,dips,dipAt,of};
if(window.IMKExt){
 LIMITS.gainDb=[FLOOR,24];LIMITS.pan=[-1,1];
 IMKExt.mixin(Mixin);IMKExt.sound({match:shaped,level});
 IMKExt.part('belowTimeline',window.IMK_MIXER_TEMPLATE);IMKExt.part('clip',window.IMK_MIXER_CLIP_TEMPLATE);IMKExt.block('mxRack',window.IMK_MIXER_RACK_TEMPLATE);
 IMKExt.vals((c,s)=>({mx:of(c).vals(s)}));
 IMKExt.tool({key:'mixer',glyph:'🎚',label:'Mixer',title:'Levels, pan, buses and sound effects',side:'right',on:(c,s)=>!!s.mxOpen,run:c=>of(c).toggle()});
 IMKExt.rightTab({key:'audio',glyph:'♪',label:'Audio',title:'Audio',kinds:['video','audio'],after:'speed',blocks:(c,s,q,k)=>[
  k.S('Volume','volume',0,100,1,100,'%',1),k.S('Gain','gainDb',-24,12,.5,1,'dB',0),k.S('Pan','pan',-100,100,1,100,'',0),k.SG('Mute',[[false,'Off'],[true,'On']],!!q.muted,v=>c.setClip(q.id,{muted:v})),
  k.S('Fade in','fadeIn',0,3,.1,1,'s',0),...(q.fadeIn?[k.SG('Fade in shape',CURVES,q.fadeInCurve||'linear',v=>c.setClip(q.id,{fadeInCurve:v}))]:[]),
  k.S('Fade out','fadeOut',0,3,.1,1,'s',0),...(q.fadeOut?[k.SG('Fade out shape',CURVES,q.fadeOutCurve||'linear',v=>c.setClip(q.id,{fadeOutCurve:v}))]:[]),
  ...(q.gainEnv?.length?[k.Bk('button',{text:'Remove the volume points',onClick:()=>{c.commitHistory();of(c).points(q.id,()=>[])}})]:[k.Bk('note',{text:'Open the mixer and click the line on the clip to add volume points.'})]),
  k.Bk('mxRack',{label:'Sound effects',rack:of(c).rack('c:'+q.id,'')})]});
}
})();
