const assert=require('assert');
// Generate video wizard, footage and audio: cards show the video itself with an m:ss length, add and
// remove buttons, processing progress, hover play; files dropped from Explorer take the media bin's
// path and become selected; audio is files only, with a preview that does not change the choice.
const {boot,tick,MEDIA}=require('./wizard-harness.cjs');
(async()=>{
  let {c,toasts}=boot();c.state.media=MEDIA();
  await c.openAutoTrailer({kind:'trailer',newSeq:true});
  assert.deepEqual(c.state.atMedia,['v1','v2','v3','v4','v5'],'every recording starts in the trailer');
  c.setState({atStep:'footage',atMedia:['v1','v3']});
  let v=c.atView(),card=id=>[...v.atGridA,...v.atGridB].find(f=>f.id===id);
  assert.deepEqual(v.atGridA.map(f=>f.id),['v1','v3'],'chosen videos first');assert.deepEqual(v.atGridB.map(f=>f.id),['v2','v4','v5'],'the rest below, ready to add');
  assert.equal(card('v1').dur,'12:00');assert.equal(card('v2').dur,'1:15');assert.equal(card('v5').dur,'1:02:05','durations read m:ss, h:mm:ss past an hour (never 00:12:00)');
  assert.match(card('v1').poster,/^url\("data:image\/jpeg/);assert.equal(card('v1').posterVideo,false,'a thumbnail is the poster');
  assert.equal(card('v5').posterVideo,true,'no thumbnail yet: the video itself is the poster');assert.equal(card('v5').noPicture,false);
  assert.equal(card('v3').processing,true);assert.equal(card('v3').pct,'34%');assert.equal(card('v3').hasDur,false);assert.equal(card('v3').noPicture,false,'the progress overlay replaces the placeholder');
  assert.equal(card('v4').failed,true);assert.equal(card('v1').on,true);assert.equal(card('v2').on,false,'the check badge shows only on chosen videos');
  assert.equal(card('v1').actLabel,'× Remove');assert.equal(card('v2').actLabel,'+ Add');
  // remove and add; a click on the button never also counts as a click on the card
  let stopped=0;const ev={stopPropagation:()=>stopped++};
  card('v1').onAct(ev);assert.deepEqual(c.state.atMedia,['v3']);assert.equal(stopped,1);
  v=c.atView();card('v2').onAct(ev);assert.deepEqual(c.state.atMedia,['v3','v2']);
  v=c.atView();card('v1').onClick();assert.ok(c.state.atMedia.includes('v1'),'a click on the card toggles it too');
  // hover plays the video (muted) when it has one, scrubs the thumbnails when it does not
  v=c.atView();card('v1').onEnter();v=c.atView();assert.equal(card('v1').playing,true);card('v1').onLeave();v=c.atView();assert.equal(card('v1').playing,false);
  c.atScrubMove('v2',8)({clientX:75,currentTarget:{getBoundingClientRect:()=>({left:0,width:100})}});v=c.atView();assert.match(card('v2').poster,/F6/,'scrubbing shows the frame under the mouse');
  const vid={muted:false,duration:600,currentTime:0,play:()=>{vid.played=true;return Promise.resolve()}};c.atVidStart({currentTarget:vid});assert.equal(vid.muted,true);assert.equal(vid.played,true);assert.equal(vid.currentTime,90,'long captures preview from a little way in');
  // drag and drop from Explorer: a highlight while dragging, videos join the trailer, other files are refused
  const files=[{name:'new.mp4',type:'video/mp4'},{name:'notes.txt',type:'text/plain'},{name:'song.mp3',type:'audio/mpeg'}];
  let imported=null;c.importFiles=async fs=>{imported=fs.map(f=>f.name);for(const f of fs)c.setState(s=>({media:[...s.media,{id:'n-'+f.name,kind:f.type.startsWith('video')?'video':'audio',name:f.name,duration:5,source_kind:'linked',ingest_status:'processing'}]}))};
  let prevented=0;const dt={types:['Files'],files,dropEffect:''};
  c.atDragOver({dataTransfer:dt,preventDefault:()=>prevented++});assert.equal(c.state.atDrag,true);assert.equal(prevented,1);assert.equal(c.atView().atDragging,true);assert.match(c.atView().atDropText,/Drop videos/);
  c.atDragOver({dataTransfer:{types:['text/plain']},preventDefault:()=>prevented++});assert.equal(prevented,1,'only files can be dropped');
  c.atDragLeave({relatedTarget:{},currentTarget:{contains:()=>true}});assert.equal(c.state.atDrag,true,'moving over a child keeps the highlight');
  await c.atDrop({dataTransfer:dt,preventDefault:()=>prevented++});
  assert.equal(c.state.atDrag,false);assert.deepEqual(imported,['new.mp4','song.mp3'],'videos and audio go through the media bin import');
  assert.ok(c.state.atMedia.includes('n-new.mp4'),'a dropped video is selected for the trailer');assert.equal(c.state.atMusic,'n-song.mp3','a dropped song becomes the music when none was chosen');
  assert.match(toasts.pop(),/2 files added/);
  imported=null;await c.atAddFiles([{name:'a.txt',type:'text/plain'}]);assert.equal(imported,null);assert.match(c.state.atError,/Drop video files/);
  c.setState({atStep:'video'});prevented=0;c.atDragOver({dataTransfer:dt,preventDefault:()=>prevented++});assert.equal(prevented,0,'steps without media take no drops');
  // gameplay: one recording, picked by click
  c.setState({atStep:'footage',atKind:'gameplay_video',atGpMedia:'v1'});v=c.atView();assert.equal(v.atGridB.length,0);assert.equal(card('v1').actLabel,'✓ Selected');
  card('v2').onClick();assert.equal(c.state.atGpMedia,'v2');
  await c.atAddFiles([{name:'take.mp4',type:'video/mp4'}]);assert.equal(c.state.atGpMedia,'n-take.mp4','a dropped recording becomes the gameplay take');

  // audio: files only; preview plays without changing the music; no script box or record button here
  ({c}=boot());c.state.media=[...MEDIA(),{id:'vo1',kind:'audio',name:'Voice-over line',duration:2,url:'blob:vo',vo:{text:'Drop in.',voice:'windows:David',source:'tts'}}];
  c.state.atMusic='vo1';await c.openAutoTrailer({kind:'trailer'});c.setState({atStep:'audio'});
  v=c.atView();assert.deepEqual(v.atMusicCards.map(a=>a.name),['sky-run.mp3','hype.ogg'],'voice-over lines from the Voice-over panel are not music');assert.equal(v.atNoMusic.on,true);assert.equal(c.state.atMusic,'');
  assert.equal(v.atMusicCards[0].sub,'1:35');assert.equal(v.atMusicCards[1].cantPlay,true,'no preview until the file can play');
  stopped=0;v.atMusicCards[0].onPlay(ev);assert.equal(c.state.atPlaying,'a1');assert.equal(c.state.atMusic,'',"preview does not pick the music");assert.equal(stopped,1);
  v=c.atView();assert.equal(v.atMusicCards[0].playing,true);assert.equal(v.atMusicCards[0].playIcon,'■');v.atStopAudio();assert.equal(c.state.atPlaying,null);
  v.atMusicCards[0].onPick();assert.equal(c.state.atMusic,'a1');v=c.atView();assert.equal(v.atMusicCards[0].on,true);assert.equal(v.atNoMusic.on,false);
  v.atNoMusic.onPick();assert.equal(c.state.atMusic,'');
  assert.ok(!('atScript' in v)&&!('atRecord' in v)&&!('atGenerateVoice' in v),'writing and recording lines live in the Voice-over panel now');
  assert.equal(c.atBrief().voice_media_id,null);
  c.atGo('overview');assert.equal(c.state.atPlaying,null,'leaving the step stops the preview');
  v=c.atView();v.atOpenVoicePanel();assert.equal(c.state.atOpen,false);assert.equal(c.state.lTab,'voice','the link opens the Voice-over panel in the editor');
  console.log('PASS Wizard footage and audio: video cards, m:ss, add / remove, hover play, drop from Explorer, music files with preview');
})().catch(e=>{console.error('FAIL',e.message);process.exitCode=1});
