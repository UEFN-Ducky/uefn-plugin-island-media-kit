/* The panel component: state, opening projects and what the screens share. The editor itself is mixed in from
   ui/editor/*.js, the wizard, voice-over, studio, handles and each lane's own file. */
const WITH=name=>(typeof window!=='undefined'&&window[name])||(B=>B);
const MIXINS=['IMKWizardMixin','IMKVoiceMixin','IMKStudioMixin','IMKGizmoMixin','IMKHistoryMixin','IMKArtworkMixin','IMKLibraryMixin','IMKPreviewMixin','IMKTimelineMixin','IMKInspectorMixin','IMKViewMixin'];
class Component extends (window.IMKExt?.mixins||[]).reduce((Base,mix)=>mix(Base),MIXINS.reduce((Base,name)=>WITH(name)(Base),React.Component)) {
  render(){return IMKTemplate.render(this.renderVals(),this)}
  state={tab:'thumbs',...DEF_T(),busy:false,safe:false,projects:[],pid:null,projName:'',menuOpen:false,saveState:'',...DEF_V(),pps:40,snap:true,ripple:false,tool:'select',rightTab:'inspect',analyzing:false,aProg:0,aStage:'',importing:0,copied:false,snapX:null,recUrl:null,lOpen:true,lTab:'media',rOpen:true,rTab:'adjust',exportOpen:false,exportKind:'prores',toast:null,hoverT:null,tlH:null,float:false,fw:null,histOpen:false,histFilter:'all',seqMenu:false};
  boxWrap=React.createRef();canvasRef=React.createRef();viewerRef=React.createRef();mainRef=React.createRef();tlRef=React.createRef();phDotRef=React.createRef();phTagRef=React.createRef();phLineRef=React.createRef();tcRef=React.createRef();tcFloatRef=React.createRef();cache={};pool={};imgs={};tNow=0;histories=new Map();
  async componentDidMount(){window.addEventListener('keydown',this.onKey);window.addEventListener('pointerdown',this.onPtrDown,true);window.addEventListener('pointerup',this.onPtrUp,true);window.addEventListener('pointermove',this.onPtrMove,true);window.addEventListener('blur',this.onPtrUp);window.addEventListener('wheel',this.onWheel,{passive:false});window.addEventListener('ducky-live-goto',this.onLiveGoto);this.last=performance.now();this.loop();IMK.attach(this);
    try{const all=(await DB.all()).sort((a,b)=>b.updated-a.updated);this.setState(s=>({projects:all,tab:all.length?'home':s.tab}))}catch(e){this.setState({panelError:e.message});this.toast(e.message)}}
  componentWillUnmount(){this.answerConfirmation(false);IMK.detach(this);window.removeEventListener('keydown',this.onKey);window.removeEventListener('pointerdown',this.onPtrDown,true);window.removeEventListener('pointerup',this.onPtrUp,true);window.removeEventListener('pointermove',this.onPtrMove,true);window.removeEventListener('blur',this.onPtrUp);window.removeEventListener('wheel',this.onWheel);window.removeEventListener('ducky-live-goto',this.onLiveGoto);cancelAnimationFrame(this.raf);clearInterval(this.ai);clearInterval(this.ri);clearTimeout(this.st);clearTimeout(this.qt);clearTimeout(this.tt);Object.values(this.pool).forEach(e=>e.pause())}
  // Follow in a live group: the host is on another project or tab ("<project>:<tab>", their data-live-view
  // from another PC), so open it here. A project that hasn't synced here yet is tried again by the host script.
  onLiveGoto=e=>this.followView(String(e?.detail?.view||''));
  async followView(v){const i=v.lastIndexOf(':'),pid=v.slice(0,i),tab=v.slice(i+1);if(i<1||!['home','thumbs','video','submit','rules'].includes(tab))return;
    if(tab==='home'||pid==='list'){if(this.state.tab!=='home')this.setState({tab:'home',menuOpen:false});return}
    if(pid!==this.state.pid){if(this.state.projectLoading===pid)return;const p=(this.state.projects||[]).find(x=>x.id===pid);if(!p||await this.openProject(p)===false)return}
    if(this.state.tab!==tab){this.setState({tab});if(tab==='submit'&&await this.save()===true)await IMK.readiness(this)}}
  componentDidUpdate(pp,ps){
    this.paintTime(this.state.playing?this.tNow:this.state.t);
    // UEFN Ducky's live script keeps teammates' locks and pointers to the same project and tab.
    const view=(this.state.pid||'list')+':'+this.state.tab;if(document.body.getAttribute('data-live-view')!==view)document.body.setAttribute('data-live-view',view);
    // A pick made here is the group's; opening another sequence (picks start empty) isn't one.
    if(ps.pid!==this.state.pid||ps.seqCur!==this.state.seqCur){this.liveSel=JSON.stringify((this.state.sel||[]).slice(0,20));this.liveCatchUp()}
    else if(ps.tab!==this.state.tab&&this.state.tab==='video')this.liveCatchUp();
    else if(ps.sel!==this.state.sel)this.sharePick();
   if(ps.clips!==this.state.clips||ps.lanes!==this.state.lanes||ps.media!==this.state.media||ps.aspect!==this.state.aspect||ps.sel!==this.state.sel||ps.t!==this.state.t)this.dirty=true;if(!this.state.pid||this.loading||this.referenceCapture)return;
    // Only what the project stores is watched, and settle() compares content: re-rendered previews,
    // refreshes, theme pushes, tab changes and variant switches never start a save.
    const ks=[...TK,...VK,'projName','policy'];if(ks.some(k=>k==='media'?this.mediaEdited(ps.media,this.state.media):ps[k]!==this.state[k])){if(this.state.submission)this.setState({submission:null});this.scheduleSettle()}}
  onPtrDown=()=>{this.ptrDown=performance.now()};onPtrUp=()=>{this.ptrDown=0};onPtrMove=e=>{if(this.ptrDown&&!e.buttons)this.ptrDown=0};
  dragging(){return !!this.ptrDown&&performance.now()-this.ptrDown<20000}
  async confirmAction(message){const pid=this.state.pid;
    // Confirmations are Ducky's own modal; the in-panel bar only remains for a host without ui.confirm.
    try{const r=await IMK.host('ui.confirm',{title:'Island Media Kit',message,confirm:'Confirm',cancel:'Cancel',danger:/delete|remove|cannot be undone/i.test(message)});return !!r?.confirmed&&this.state.pid===pid}
    catch(e){if(!/unknown method/i.test(String(e?.message||'')))return false}
    this.answerConfirmation(false);return new Promise(resolve=>{this.confirmResolver=accepted=>resolve(accepted&&this.state.pid===pid);this.setState({confirmation:message})})}
  answerConfirmation=(accepted)=>{const resolve=this.confirmResolver;this.confirmResolver=null;if(this.state.confirmation)this.setState({confirmation:null});resolve?.(accepted===true)};
  async openProject(p){const request=this.projectRequest=(this.projectRequest||0)+1,prev=this.state.pid;
    // Leaving a project never waits for its save: the save is queued with a snapshot of the old state.
    clearTimeout(this.st);if(prev){this.commitHistory();if(prev!==p.id&&this.persistSig()!==this.savedSig)this.save()}
    this.loading=true;this.setState({menuOpen:false,seqMenu:false,histOpen:false,playing:false,projectLoading:p.id});Object.values(this.pool).forEach(e=>e.pause());
    // The toast only exists inside the preview, so a project that fails from the list needs the banner.
    const failed=e=>{if(request===this.projectRequest){this.loading=false;this.setState({projectLoading:null,panelError:'Could not open '+(p.name||'this project')+': '+e.message});this.toast(e.message)}return false};
    try{if(IMK.projects.pending?.(p.id))await IMK.projects.idle();if(p._summary)p=await IMK.projects.get(p.id,true)}catch(e){return failed(e)}
    if(request!==this.projectRequest)return false;Object.values(this.pool).forEach(e=>e.pause());this.pool={};this.imgs={};this.tNow=0;
    let N,d;try{N=this.normalizeProject(p);d=DEF_V()}catch(e){return failed(e)}
    this.setState({...DEF_T(),...d,...N.T,policy:N.policy,vCur:N.vCur,variants:N.variants,variantKeys:N.variantKeys,submission:null,projectLoading:null,renderJob:null,renderError:'',renderFailure:null,panelError:null,...N.V,pid:p.id,projName:N.name,menuOpen:false,saveState:'Saved',saveError:null,tab:this.state.tab==='home'?'thumbs':this.state.tab},()=>{this.loading=false;
      this.H=this.histories.get(p.id)||this.newHist();this.histories.set(p.id,this.H);this.serverSynced();if(N.synth){this.savedSig='';this.scheduleSettle()}
      // Rendered previews come with the project: re-rendering them on every open re-encoded six images,
      // marked the project changed and uploaded them again (a save on every open and project switch).
      const o=this.state.out||{};if(!['logo','landArt','landLogo','portArt','portLogo'].every(k=>o[k]))this.queue();
      IMK.readiness(this).catch(e=>this.toast(e.message));IMK.projects.later?.(this,p)})}
  newProject=async(sample)=>{const n=(this.state.projects||[]).length+1;const rec={id:Date.now().toString(36),name:'Untitled island '+n,created:Date.now(),updated:Date.now(),preview:null,thumbs:{},video:{}};
    await DB.put(rec);this.setState(s=>({projects:[rec,...(s.projects||[])],tab:'thumbs'}));this.openProject(rec);if(sample===true)setTimeout(()=>this.loadSample(),50)};
  dupProject(p){return async e=>{e.stopPropagation();try{const rec=await IMK.projects.duplicate(p);this.setState(s=>({projects:[rec,...s.projects]}))}catch(error){this.toast(error.message)}}}
  delProject(p){return async e=>{e.stopPropagation();if(!await this.confirmAction('Delete this project? This cannot be undone.'))return;await DB.del(p.id);
    this.setState(s=>({projects:s.projects.filter(x=>x.id!==p.id),...(s.pid===p.id?{pid:null,...DEF_T(),...DEF_V(),tab:'home'}:{})}))}}

  toast(msg){this.setState({toast:msg});clearTimeout(this.tt);this.tt=setTimeout(()=>this.setState({toast:null}),1800)}
}

window.IMKComponent=Component;
ReactDOM.createRoot(document.getElementById('imk-root')).render(React.createElement(Component));
