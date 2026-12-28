/* The Generate tab (left rail): one shot made again with its price first and its takes side by side, and
   storyboards whose cards become a video. The work is in backend/generate; this file only asks and shows.
   gnMake is the one place that starts a maker, and it needs the price on screen for exactly these settings.
   Plugs in through ui/ext.js; markup in generate-template.js. */
(()=>{
'use strict';
const MARK='Missing shot';  // backend/gateway/placeholders.py
const said=e=>{try{return IMK.errorSummary(e).message}catch(_){return String(e&&e.message||e||'Something went wrong.')}};
const secs=n=>(+(+n||0).toFixed(1))+' s';
const blank=c=>!!c&&c.kind==='text'&&!c.mediaId&&String(c.text||'').startsWith(MARK);
const chip=on=>({bg:on?'var(--accent)':'var(--btn-bg)',fg:on?'var(--fg-inverse)':'var(--fg-dim)'});
const STATE={quoted:'Priced',submitting:'Sending',running:'Being made',saving:'Adding it to the project',done:'Ready',failed:'Not made',cancelled:'Cancelled',unknown:'No answer yet'};
const COLOR={done:'var(--green)',failed:'var(--red)',cancelled:'var(--muted)',unknown:'var(--amber)'};
const CARD={missing:['Missing','var(--amber)'],ready:['Own shot','var(--green)'],made:['Made','var(--green)'],removed:['Not in the video','var(--muted)']};
const MODES=[['video','Video'],['image','Picture']];
const PLANS=[['script','Script'],['brief','Brief'],['recording','Recording']];
const HINTS={script:'Paste the script. A blank line starts a new scene; [brackets] say what is seen.',brief:'Title: …\nObjective: …\nAudience: …\nEach other line is a point.\nCall to action: …'};
const never=()=>{};

IMKExt.mixin(Base=>class extends Base{
  // What is on screen is saved first, so the backend works on the same video; its change then comes in as one undo step.
  async gnSaved(){clearTimeout(this.st);this.commitHistory();if(await this.save()===false&&this.state.pid)throw Error(this.lastSaveError?.message||'The project could not be saved.');await IMK.projects.idle?.()}
  async gnRun(busy,work){if(this.state.gnBusy)return null;const pid=this.state.pid;if(!pid)return null;this.setState({gnBusy:busy,gnError:'',gnTwin:null});
    try{return await work(pid)}catch(e){if(this.state.pid===pid)this.setState({gnError:said(e),...(e&&e.code==='may_pay_twice'?{gnTwin:{id:e.result?.job?.id||''}}:{})});return null}finally{this.setState({gnBusy:null})}}
  gnClip(s=this.state){const c=(s.clips||[]).find(q=>q.id===(s.sel||[])[0]);return c&&(c.mediaId||blank(c))?c:null}
  gnKind(s,c){return this.kindOf(c)==='audio'?'music':s.gnKind==='image'?'image':'video'}
  gnMakers(s,kind){return(s.gnOffers||[]).filter(o=>o.kind===kind)}
  gnMaker(s,kind){const list=this.gnMakers(s,kind);return list.find(o=>o.id===s.gnProvider)||list[0]||null}
  // Every setting goes through here: a changed one makes the shown price void.
  gnSet(patch){this.setState({...patch,gnQuote:null,gnTwin:null,gnError:''})}

  gnLoad(){const s=this.state,c=this.gnClip(s);if(!s.pid)return;
    if(this.gnFor!==s.pid){this.gnFor=s.pid;this.setState({gnTakes:null,gnJobs:[],gnStory:null,gnStories:[],gnQuote:null,gnPrompts:{}});
      IMK.rpc('imk_generate_options',{}).then(r=>this.setState({gnOffers:r.items||[]})).catch(e=>this.setState({gnOffers:[],gnError:said(e)}));this.gnStories()}
    const key=s.pid+'|'+(c?c.id+'|'+(c.mediaId||''):'');if(c&&this.gnShot!==key){this.gnShot=key;if(this.gnLast!==c.id){this.gnLast=c.id;this.setState({gnKeep:null,gnTwin:null})}this.gnCompare(c.id)}else if(!c)this.gnShot=key}
  gnCompare(clip){const pid=this.state.pid;return Promise.all([IMK.rpc('imk_generate_takes',{project_id:pid,clip_id:clip}),IMK.rpc('imk_generate_status',{project_id:pid,clip_id:clip})])
    .then(([takes,jobs])=>{if(this.state.pid!==pid)return;this.setState({gnTakes:takes,gnJobs:jobs.items||[]});if(jobs.unfinished||jobs.unknown)this.gnPoll(clip,jobs.unfinished?3000:15000)})
    .catch(()=>{if(this.state.pid===pid)this.setState({gnTakes:null,gnJobs:[]})})}  // a clip placed a moment ago is not saved yet
  gnPoll(clip,ms){clearTimeout(this.gnTimer);this.gnTimer=setTimeout(async()=>{const s=this.state;if(s.lTab!=='generate'||!s.lOpen||this.gnClip(s)?.id!==clip){this.gnShot=null;return}if(IMK.hidden){this.gnPoll(clip,ms);return}
    const before=(s.gnTakes?.items||[]).length;await this.gnCompare(clip);if((this.state.gnTakes?.items||[]).length>before){await IMK.projects.refresh();this.toast('A new take is ready')}},ms)}

  // ---------- one shot ----------
  gnAsk=()=>{const s=this.state,c=this.gnClip(s);if(!c)return;const kind=this.gnKind(s,c),maker=this.gnMaker(s,kind),prompt=this.gnPrompt(s,c).trim();if(!maker||!prompt)return;
    return this.gnRun('quote',async pid=>{await this.gnSaved();const first=kind==='video'&&!!s.gnFirst&&!!c.mediaId,shapes=maker.capabilities?.aspects||[];
      const r=await IMK.rpc('imk_generate_quote',{project_id:pid,clip_id:c.id,prompt,kind,provider:maker.id,model:s.gnModel&&maker.models.includes(s.gnModel)?s.gnModel:'',duration:kind==='video'?+(s.gnSeconds||0):0,
        aspect_ratio:kind!=='music'&&shapes.includes(s.aspect||'16:9')?s.aspect||'16:9':'',reference:first?'first_frame':'',ceiling:Math.max(0,parseFloat(String(s.gnCeiling||'').replace(',','.'))||0),keep:s.gnKeep==null?'':s.gnKeep.trim()||' '});  // ' ' = nothing any more, '' = as remembered
      if(this.state.pid===pid&&this.gnClip()?.id===c.id)this.setState({gnQuote:{clip:c.id,job:r.job,known:r.price_known!==false,over:!!r.over_ceiling,paid:!!r.needs_confirm}})})};
  // The yes: the button that carries the price. No shown price for this shot, no call.
  gnMake=again=>{const s=this.state,c=this.gnClip(s),q=s.gnQuote;if(!c||!q||q.clip!==c.id||q.over||q.job.status!=='quoted')return;
    return this.gnRun('make',async pid=>{const r=await IMK.rpc('imk_generate_make',{project_id:pid,job_id:q.job.id,confirm:true,accept_unknown_price:!q.known,again:again===true});
      this.setState({gnQuote:null});this.toast('Take '+(r.job?.take||'')+' is being made');await this.gnCompare(c.id);if(r.job?.status==='done')await IMK.projects.refresh()})};
  gnUse=take=>{const c=this.gnClip();if(!c)return;return this.gnRun('use',async pid=>{await this.gnSaved();const r=await IMK.rpc('imk_generate_use',{project_id:pid,clip_id:c.id,take,origin_id:''});
    await IMK.projects.refresh();this.gnShot=null;await this.gnCompare(c.id);this.toast(r.short_by?'Take '+r.take+' is '+secs(r.short_by)+' shorter than the shot':'Take '+r.take+' is in the shot')})};
  gnReject=t=>this.gnRun('mark',async pid=>{await IMK.rpc('imk_generate_note',{project_id:pid,job_id:t.job_id,mark:t.mark==='rejected'?'':'rejected',note:t.note||''});const c=this.gnClip();if(c)await this.gnCompare(c.id)});
  gnStop=id=>this.gnRun('cancel',async pid=>{const r=await IMK.rpc('imk_generate_cancel',{project_id:pid,job_id:id});if(r.note)this.toast(r.note);const c=this.gnClip();if(c)await this.gnCompare(c.id)});
  gnCheck=()=>{const c=this.gnClip();if(!c)return;return this.gnRun('check',async()=>{await this.gnCompare(c.id);await IMK.projects.refresh()})};
  gnPrompt(s,c){const own=(s.gnPrompts||{})[c.id];if(own!=null)return own;const card=(s.gnStory?.cards||[]).find(q=>q.clip_id===c.id);return card?card.show||card.say||'':''}

  // ---------- storyboards ----------
  gnStories(){const pid=this.state.pid;return IMK.rpc('imk_storyboard_get',{project_id:pid}).then(r=>{if(this.state.pid!==pid)return;const items=r.items||[];this.setState({gnStories:items});if(items.length&&!this.state.gnStory)return this.gnOpen(items[0].id)}).catch(never)}
  gnOpen(id){const pid=this.state.pid;if(!id){this.setState({gnStory:null});return}return IMK.rpc('imk_storyboard_get',{project_id:pid,story_id:id}).then(r=>{if(this.state.pid===pid)this.setState({gnStory:r.item})}).catch(e=>this.setState({gnError:said(e)}))}
  gnPlan=()=>{const s=this.state,source=s.gnFrom||'script',text=(s.gnText||'').trim(),video=(s.media||[]).filter(m=>m.kind==='video'),media=video.find(m=>m.id===s.gnMedia)||video[0];if(source==='recording'?!media:!text)return;
    return this.gnRun('plan',async pid=>{await this.gnSaved();const r=await IMK.rpc('imk_storyboard_make',{project_id:pid,source,text:source==='recording'?'':text,media_id:source==='recording'?media.id:'',seconds:+(s.gnTotal||0),aspect:s.aspect||'16:9',allow_paid:!s.gnLocal});
      this.setState({gnStory:r.item,gnNew:false,gnText:''});await this.gnStories()})};
  gnEdit=(params,done)=>{const story=this.state.gnStory;if(!story)return;return this.gnRun('edit',async pid=>{await this.gnSaved();const r=await IMK.rpc('imk_storyboard_edit',{project_id:pid,story_id:story.id,...params});this.setState({gnStory:r.item});if(r.revision)await IMK.projects.refresh();if(done)this.toast(done)})};
  gnBuild=again=>{const story=this.state.gnStory;if(!story)return;return this.gnRun('build',async pid=>{await this.gnSaved();const r=await IMK.rpc('imk_storyboard_build',{project_id:pid,story_id:story.id,again:again===true});
    await IMK.projects.refresh();await new Promise(ok=>this.setState({gnStory:r.item},ok));this.switchSeq(r.item.sequence_id);this.toast('Video made: '+r.item.text)})};
  gnGoTo(card){const s=this.state;if(!card.clip_id)return;if(s.gnStory?.sequence_id)this.switchSeq(s.gnStory.sequence_id);this.setState({sel:[card.clip_id],gnView:'shot',gnQuote:null});if(card.start!=null)this.seek?.(card.start+.05)}

  // ---------- what the markup reads ----------
  gnPic(m){const f=m&&m.frames||[],src=f[f.length>>1];return src?{hasPic:true,noPic:false,pic:'url("'+src+'")'}:{hasPic:false,noPic:true,pic:'none'}}
  gnShotVals(s){const c=this.gnClip(s);if(!c)return{gnNoShot:!!s.pid,gnHasShot:false};
    const kind=this.gnKind(s,c),makers=this.gnMakers(s,kind),maker=this.gnMaker(s,kind),busy=s.gnBusy||'',prompt=this.gnPrompt(s,c),can=maker?.capabilities||{},hole=blank(c);
    const q=s.gnQuote&&s.gnQuote.clip===c.id?s.gnQuote:null,takes=s.gnTakes&&s.gnTakes.clip_id===c.id?s.gnTakes:null,jobs=takes?s.gnJobs||[]:[],twin=s.gnTwin;
    const again=hole?'Make this shot':'Make again',cost=q?q.job.cost.text:'';
    const items=(takes?.items||[]).map(t=>({letter:t.take,...this.gnPic(this.md(t.media_id)),name:t.original?t.name||'Original':t.prompt||'',cost:t.cost?.text||'',length:t.duration?secs(t.duration):'',
      from:t.original?'':t.rights?.provider||'',ring:t.in_use?'0 0 0 2px var(--accent)':'0 0 0 1px var(--border-subtle)',dim:t.mark==='rejected'?'.45':'1',
      inUse:!!t.in_use,canUse:!t.in_use,cantUse:!!busy||!t.readable,useLabel:t.readable?'Use this one':'Cannot be played',onUse:()=>this.gnUse(t.original?'A':t.job_id),
      isTake:!t.original,markLabel:t.mark==='rejected'?'Take it back':'Reject',onMark:()=>this.gnReject(t)}));
    const near=[['Before',takes?.before],['This shot',{media_id:c.mediaId}],['After',takes?.after]].filter(x=>x[1]).map(([label,p])=>({label,...this.gnPic(this.md(p.media_id))}));
    const running=jobs.filter(j=>j.status!=='done').slice(-6).map(j=>({title:(j.take?'Take '+j.take+' · ':'')+(STATE[j.status]||j.status),color:COLOR[j.status]||'var(--fg)',cost:j.cost?.text||'',hasError:!!j.error,error:j.error||'',
      canStop:j.status==='running',onStop:()=>this.gnStop(j.id),canCheck:j.status==='unknown'||j.status==='saving',onCheck:this.gnCheck,busy:!!busy}));
    const lengths=(can.durations||[]).map(d=>({v:String(d),label:secs(d)}));
    return{gnNoShot:false,gnHasShot:true,gnShotName:hole?String(c.text).split('\n').slice(1,2)[0]||'Missing shot':this.md(c.mediaId)?.name||'Shot',gnShotLength:secs(IMKExt.length(c)),gnHole:hole,
      gnAskKind:kind!=='music',gnKinds:MODES.map(([v,l])=>({label:l,...chip(kind===v),onClick:()=>this.gnSet({gnKind:v,gnProvider:'',gnModel:'',gnSeconds:''})})),
      gnNoMaker:!!s.gnOffers&&!makers.length,gnHasMaker:!!maker,gnNoMakerText:'No maker for this is connected. Install one from the Store (Higgsfield makes video), or put your own shot in from Media.',
      gnMakerOpts:makers.map(o=>({v:o.id,label:o.label+(o.paid?' · paid':' · free')})),gnMakerId:maker?.id||'',gnOnMaker:e=>this.gnSet({gnProvider:e.target.value,gnModel:'',gnSeconds:''}),
      gnHasModels:(maker?.models||[]).length>1,gnModelOpts:[{v:'',label:'Usual model'},...(maker?.models||[]).map(v=>({v,label:v}))],gnModel:s.gnModel||'',gnOnModel:e=>this.gnSet({gnModel:e.target.value}),
      gnHasLengths:kind==='video'&&!!lengths.length,gnLengthOpts:[{v:'',label:'As long as the shot'},...lengths],gnSeconds:s.gnSeconds||'',gnOnSeconds:e=>this.gnSet({gnSeconds:e.target.value}),
      gnPromptText:prompt,gnOnPrompt:e=>{const v=e.target.value;this.gnSet({gnPrompts:{...(s.gnPrompts||{}),[c.id]:v}})},
      gnCanFirst:kind==='video'&&!!c.mediaId&&(!can.modes||can.modes.includes('image')),gnFirst:!!s.gnFirst,gnOnFirst:e=>this.gnSet({gnFirst:e.target.checked}),
      gnKeep:s.gnKeep??takes?.keep??'',gnOnKeep:e=>this.gnSet({gnKeep:e.target.value}),gnCeiling:s.gnCeiling||'',gnOnCeiling:e=>this.gnSet({gnCeiling:e.target.value}),
      gnAsk:this.gnAsk,gnCantAsk:!maker||!prompt.trim()||!!busy,gnAskLabel:busy==='quote'?'Asking…':'Show the price',gnNoQuote:!q&&!!maker,
      gnHasQuote:!!q,gnPrice:q?(q.known?cost:'Price not known'):'',gnQuoteBy:q?q.job.provider_label+(q.job.options?.duration?' · '+secs(q.job.options.duration):''):'',
      gnQuoteRows:q?[['Sent',(q.job.sends||[]).join(', ')],['At most',q.job.cost.ceiling?.text||'No limit'],['Your rights',q.job.rights?.terms||'Not stated'],['Kept by the maker',q.job.retention||'Not stated'],...((q.job.left_out||[]).length?[['Not used',q.job.left_out.join(', ')]]:[])].map(([k,v])=>({k,v})):[],
      gnQuoteNote:!q?'':q.over?'This is more than your limit. Raise the limit or change the shot.':!q.known?'The maker names no price before it bills you.':q.paid?'Paid once, also when the answer gets lost.':'',gnHasQuoteNote:!!q&&(q.over||!q.known||q.paid),
      gnCanMake:!!q&&!q.over&&!twin,gnMake:()=>this.gnMake(false),gnMakeBusy:!!busy,gnMakeLabel:busy==='make'?'Starting…':!q?'':q.known?again+(q.paid?', '+cost:', free'):again+', price not known',gnDropQuote:()=>this.gnSet({}),
      gnHasTwin:!!twin,gnCheck:this.gnCheck,gnAgain:()=>this.gnMake(true),gnAgainLabel:'Pay again'+(q&&q.known?', '+cost:''),
      gnTakes:items,gnHasTakes:items.length>1,gnTakeCount:items.length>1?String(items.length-1):'',gnSpent:(takes?.spent||[]).join(' + '),gnHasSpent:!!(takes?.spent||[]).length,gnNear:near,gnHasNear:items.length>1&&near.length>1,gnJobRows:running,gnHasJobs:!!running.length}}
  gnStoryVals(s){const story=s.gnStory,busy=s.gnBusy||'',fresh=!story||!!s.gnNew,from=s.gnFrom||'script',videos=(s.media||[]).filter(m=>m.kind==='video'),shots=(s.media||[]).filter(m=>m.kind==='video'||m.kind==='image'),built=!!story?.sequence_id&&(s.seqs||[]).some(q=>q.id===story.sequence_id);
    const ready=!!s.pid&&!busy&&(from==='recording'?!!videos.length:!!(s.gnText||'').trim());
    const cards=(story?.cards||[]).map(card=>{const[state,color]=CARD[card.state]||CARD.missing,near=(card.suggested||[]).map(x=>x.media_id),opts=[...shots].sort((a,b)=>near.includes(b.id)-near.includes(a.id));
      return{number:String(card.number),purpose:card.purpose,length:secs(card.seconds),state:card.making?'Being made':state,stateColor:card.making?'var(--blue)':color,show:card.show||card.say||'No description',hasSay:!!(card.say&&card.show),say:card.say||'',...this.gnPic(this.md(card.media?.id)),
        cost:[card.take&&'Take '+card.take,card.cost].filter(Boolean).join(' · '),canOpen:!!card.clip_id&&card.state!=='removed',onOpen:()=>this.gnGoTo(card),openLabel:card.state==='missing'?'Make this shot':'Takes',
        canPut:card.state!=='removed'&&!!opts.length,own:card.source?.media_id||'',ownOpts:[{v:'',label:'Use my own shot…'},...opts.map(m=>({v:m.id,label:(near.includes(m.id)?'★ ':'')+m.name}))],onOwn:e=>{const id=e.target.value;if(id)return this.gnEdit({card_id:card.id,fields:{source:{media_id:id,start:0}}},'Shot '+card.number+' is yours')}}});
    return{gnFresh:fresh,gnHasStory:!fresh,gnPlans:PLANS.map(([v,l])=>({label:l,...chip(from===v),onClick:()=>this.setState({gnFrom:v})})),gnIsText:from!=='recording',gnIsRecording:from==='recording',gnText:s.gnText||'',gnOnText:e=>this.setState({gnText:e.target.value}),gnTextHint:HINTS[from]||'',
      gnMediaOpts:videos.map(m=>({v:m.id,label:m.name})),gnMedia:videos.some(m=>m.id===s.gnMedia)?s.gnMedia:videos[0]?.id||'',gnOnMedia:e=>this.setState({gnMedia:e.target.value}),gnNoVideos:from==='recording'&&!videos.length,gnTotal:String(s.gnTotal||''),gnOnTotal:e=>this.setState({gnTotal:e.target.value}),
      gnLocal:!!s.gnLocal,gnOnLocal:e=>this.setState({gnLocal:e.target.checked}),gnPlan:this.gnPlan,gnCantPlan:!ready,gnPlanLabel:busy==='plan'?'Planning…':'Make the storyboard',gnCanBack:!!story&&fresh,gnBack:()=>this.setState({gnNew:false}),
      gnStoryOpts:(s.gnStories||[]).map(q=>({v:q.id,label:q.name+' · '+q.count})),gnStoryId:story?.id||'',gnOnStory:e=>this.gnOpen(e.target.value),gnNewStory:()=>this.setState({gnNew:true}),
      gnSummary:story?story.text+' · '+secs(story.seconds):'',gnLacks:(story?.brief_lacks||[]).length?'The brief says nothing about: '+story.brief_lacks.join(', ')+'.':'',gnHasLacks:!!(story?.brief_lacks||[]).length,gnCards:cards,
      gnBuild:()=>this.gnBuild(built),gnCantBuild:!!busy||!s.pid,gnBuildLabel:busy==='build'?'Making…':built?'Make another video from it':'Make the video',gnHoles:built&&story.missing>0,gnHolesText:built?(story.missing===1?'1 placeholder keeps':story.missing+' placeholders keep')+' this video from being exported.':'',
      gnSheet:SHEET.map(([k,label,hint])=>({label,hint,value:s.gnSheet?.[k]??story?.sheet?.[k]??'',onChange:e=>this.setState({gnSheet:{...(s.gnSheet||{}),[k]:e.target.value}})})),gnSheetDirty:!!s.gnSheet,
      gnSaveSheet:()=>this.gnEdit({sheet:{...(story?.sheet||{}),...(s.gnSheet||{})}},'Every new shot keeps to this').then(()=>{if(!this.state.gnError)this.setState({gnSheet:null})}),gnSheetOpen:!!s.gnSheetOpen,gnToggleSheet:()=>this.setState({gnSheetOpen:!s.gnSheetOpen}),gnSheetGlyph:s.gnSheetOpen?'▾':'▸'}}
  gnVals(s){if(s.lTab==='generate'&&s.lOpen)Promise.resolve().then(()=>this.gnLoad());else this.gnShot=null;const view=s.gnView||'shot';
    return{gnNoProject:!s.pid,gnViews:[['shot','Shot'],['story','Storyboard']].map(([v,l])=>({label:l,...chip(view===v),onClick:()=>{this.setState({gnView:v,gnError:''});if(v==='story'&&s.gnStory)this.gnOpen(s.gnStory.id)}})),
      gnIsShot:view==='shot'&&!!s.pid,gnIsStory:view==='story'&&!!s.pid,gnHasError:!!s.gnError,gnError:s.gnError||'',...(view==='shot'?this.gnShotVals(s):this.gnStoryVals(s))}}
});
const SHEET=[['colors','Colours','yellow, teal'],['wardrobe','Clothes','red cap'],['lighting','Light','low sun'],['camera','Camera','moves left to right'],['environment','Place','harbour at dusk'],['objects','Things in it','one boat']];

IMKExt.leftTab({key:'generate',glyph:'✧',label:'Generate',title:'Generate',count:(c,s)=>s.gnView==='story'&&s.gnStory?s.gnStory.cards.length:'',blocks:(c,s,k)=>[k.Bk('generate',c.gnVals(s))]});
})();
