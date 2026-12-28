/* Posting in Submission: drafts, the approval of each post, sending, and what became of it.
   Everything is decided by backend/publish; this only shows it. All values live under pb. */
(()=>{
'use strict';
const COLORS={draft:'var(--amber)',approved:'var(--blue)',scheduled:'var(--blue)',sending:'var(--blue)',processing:'var(--blue)',published:'var(--green)',needs_user:'var(--amber)',failed:'var(--red)',unknown:'var(--amber)',cancelled:'var(--muted)'};
const MODES=[['now','Now'],['native','At a time, by the service'],['ducky','At a time, by Ducky'],['reminder','Remind me']];
const NOTES={now:'You send it with the Send button.',native:'The service publishes it at the time, also with this PC off.',ducky:'Ducky sends it at the time. This PC must be on with Ducky open.',reminder:'Ducky reminds you at the time and you post it yourself.'};
const said=e=>{try{return IMK.errorSummary(e).message}catch(_){return String(e&&e.message||e||'Something went wrong.')}};
const zone=()=>{try{return Intl.DateTimeFormat().resolvedOptions().timeZone||''}catch(_){return''}};
const chip=on=>({bg:on?'var(--accent)':'var(--bg)',fg:on?'var(--fg-inverse)':'var(--fg)'});
// A wall time with this PC's offset at that moment, for when the backend does not know the zone's name.
const withOffset=at=>{const min=-new Date(at).getTimezoneOffset(),a=Math.abs(min),two=n=>String(n).padStart(2,'0');return at+(min<0?'-':'+')+two(Math.floor(a/60))+':'+two(a%60)};
const busy=p=>p.state==='sending'||p.state==='processing';

class Panel{
  constructor(c){this.c=c;this.s={posts:[],targets:[],places:{},title:'',words:'',account:'',privacy:'private',mode:'now',at:'',kids:'',links:{},working:''};this.pid=null;this.timer=0}
  set(patch){Object.assign(this.s,patch);this.c.setState({pbTick:(this.c.state.pbTick||0)+1})}
  async call(key,method,params){if(this.s.working)return null;const pid=this.pid;this.set({working:key,error:''});
    try{const r=await IMK.rpc(method,params);return this.pid===pid?r:null}catch(e){this.set({error:said(e)});return null}finally{this.set({working:''})}}
  // Follows the open project; looks again only while something is on its way.
  follow(pid){if(this.pid===pid)return;this.pid=pid;clearTimeout(this.timer);Object.assign(this.s,{posts:[],file:null,links:{},error:''});
    Promise.resolve().then(()=>{if(!this.s.targets.length)IMK.rpc('imk_publish_targets',{}).then(r=>this.set({targets:r.targets||[]})).catch(e=>this.set({error:said(e)}));return this.load()})}
  async load(){clearTimeout(this.timer);const pid=this.pid;if(!pid)return;
    try{const r=await IMK.rpc('imk_publish_list',{project_id:pid});if(this.pid!==pid)return;this.set({posts:r.posts||[]})}catch(e){if(this.pid===pid)this.set({error:said(e)});return}
    if(!IMK.hidden&&this.s.posts.some(p=>busy(p)||p.next_try))this.timer=setTimeout(()=>this.poll(),4000)}
  async poll(){for(const p of this.s.posts)if(p.state==='processing')await IMK.rpc('imk_publish_check',{post_id:p.id}).catch(()=>{});return this.load()}
  async act(p,name,params){await this.call(p.id,'imk_publish_'+name,{post_id:p.id,...params});return this.load()}
  chosen(){return this.s.targets.filter(t=>this.s.places[t.service])}
  file(){const st=this.c.state;return this.s.file||(st.savedJob&&st.savedPath?{job:st.savedJob,name:String(st.savedPath).split(/[\\/]/).pop()}:null)}
  pick=async()=>{try{const r=await IMK.host('files.pick',{accept:'video',multiple:false}),f=(r&&r.files||[])[0];if(!f)return;
      if(!f.path){this.set({error:'That file has no place on this PC. Save it first, then choose it.'});return}this.set({file:{path:f.path,name:f.name||String(f.path).split(/[\\/]/).pop()},error:''})}
    catch(e){this.set({error:said(e)})}};
  posts(offset){const s=this.s,at=s.mode==='now'?'':offset?withOffset(s.at):s.at;
    return this.chosen().map(t=>({service:t.service,privacy:s.privacy,mode:s.mode,...(at?{at,zone:zone()}:{}),text:{title:s.title.trim(),description:s.words.trim()},
      ...(t.direct&&t.key_saved?{options:s.kids?{made_for_kids:s.kids==='yes'}:{}}:{account:s.account.trim()})}))}
  add=async()=>{const f=this.file();if(!f||this.s.working)return;const params={project_id:this.pid||'',...(f.job?{job_id:f.job}:{file_path:f.path})};
    let r=await this.call('add','imk_publish_add',{...params,posts:this.posts(false)});
    if(!r&&/time zone is not known/.test(this.s.error||''))r=await this.call('add','imk_publish_add',{...params,posts:this.posts(true)});
    if(r)this.set({open:false});return this.load()};
  // The button of each step. Approving signs the fingerprint of what is on screen.
  actions(p){const off=!!this.s.working,out=[],put=(label,run,title,strong)=>out.push({label,run,title:title||label,off,...(strong?chip(true):chip(false))}),blocked=(p.checks||[]).some(c=>c.level==='block');
    if(p.state==='draft'){const code=p.problem&&p.problem.code;
      if(code==='account_changed')put('Use the new account',()=>this.act(p,'edit',{fields:{account:''}}));
      if(code==='missed')put('Send now instead',()=>this.act(p,'edit',{fields:{mode:'now'}}));
      if(!blocked)put('Approve',()=>this.act(p,'approve',{fingerprint:p.fingerprint}),'Approve exactly this account, file and text',true)}
    if(p.state==='needs_user'||p.state==='unknown'){
      if(p.handoff&&p.handoff.url)put('Open '+p.service_label,()=>window.open(p.handoff.url,'_blank','noopener'));
      if(p.handoff)put('Copy text',()=>navigator.clipboard.writeText([(p.text||{}).title,(p.text||{}).description].filter(Boolean).join('\n\n')).then(()=>this.c.toast('Copied')));
      if(p.state==='unknown')put('Look again',()=>this.act(p,'check'),'Asks the service. Never posts.',true);
      put(p.handoff?'I posted it':'It is posted',()=>this.act(p,'resolve',{posted:true,url:(this.s.links[p.id]||'').trim()}),'',!!p.handoff);
      if(p.state==='unknown')put('It is not there',()=>this.act(p,'resolve',{posted:false}),'Only after you looked on the service')}
    if(p.state==='failed'||p.state==='needs_user'&&!p.handoff)put('Try again',()=>this.act(p,'retry'),'',true);
    if(p.receipt&&p.receipt.url)put('Open post',()=>window.open(p.receipt.url,'_blank','noopener'));
    if(p.state==='published')put('Post again',()=>this.act(p,'repost'),'Makes a new draft that needs your OK');
    if(['draft','approved','failed','needs_user'].includes(p.state)||p.state==='scheduled'&&!p.receipt)put('Remove',()=>this.act(p,'cancel'));
    return out}
  vals(){const s=this.s,chosen=this.chosen(),byHand=chosen.some(t=>!(t.direct&&t.key_saved)),direct=chosen.some(t=>t.direct&&t.key_saved),f=this.file(),timed=s.mode!=='now';
    const on=k=>e=>this.set({[k]:e.target.value}),opts=l=>l.map(([v,label])=>({v,label})),groups=new Map();
    for(const p of s.posts){if(p.state==='cancelled')continue;if(!groups.has(p.batch))groups.set(p.batch,[]);groups.get(p.batch).push(p)}
    const batches=[...groups.values()].reverse().map(list=>{const id=list[0].batch,ready=list.filter(p=>p.state==='approved'),n=k=>list.filter(p=>p.state===k).length;
      return{file:list[0].file.name,sum:n('published')+' of '+list.length+' posted',canRetry:n('failed')>0&&!s.working,retry:()=>this.call(id,'imk_publish_retry',{batch:id}).then(()=>this.load()),
        canSend:ready.length>0&&!s.working,sendLabel:ready.length>1?'Send '+ready.length+' posts':'Send',send:()=>this.call(id,'imk_publish_send',{batch:id}).then(()=>this.load()),
        posts:list.map(p=>({place:p.service_label,account:(p.account||{}).name||'',label:p.label,color:COLORS[p.state],title:(p.text||{}).title||'',
          meta:[p.privacy,p.when&&p.when.local,p.when&&p.when.utc,p.state==='sending'&&p.progress!=null?Math.round(p.progress*100)+'%':''].filter(Boolean).join(' · '),
          problem:p.problem?p.problem.text:'',checks:(p.checks||[]).filter(c=>!(p.problem&&p.problem.text===c.text)).map(c=>({text:c.text,color:c.level==='block'?'var(--red)':'var(--amber)'})),
          settle:p.state==='unknown'||p.state==='needs_user'&&!!p.handoff,link:s.links[p.id]||'',onLink:e=>this.set({links:{...s.links,[p.id]:e.target.value}}),actions:this.actions(p)}))}});
    return{open:!!s.open,toggle:()=>this.set({open:!s.open}),toggleLabel:s.open?'Close':'New post',error:s.error||'',pick:this.pick,fileLabel:f?f.name:'Export the video first, or choose a finished file.',
      places:s.targets.map(t=>({label:t.label,note:t.direct&&t.key_saved?'Ducky posts it for you':t.direct?'By hand. Save a key in Settings and Ducky posts it for you.':'You post it by hand; Ducky hands you the file and the text',pressed:s.places[t.service]?'true':'false',...chip(!!s.places[t.service]),toggle:()=>this.set({places:{...s.places,[t.service]:!s.places[t.service]}})})),
      title:s.title,onTitle:on('title'),words:s.words,onWords:on('words'),account:s.account,onAccount:on('account'),byHand,direct,
      privacy:s.privacy,onPrivacy:on('privacy'),privacyOpts:opts([['private','Private'],['unlisted','Unlisted'],['public','Public']]),
      mode:s.mode,onMode:on('mode'),modeOpts:opts(MODES),modeNote:NOTES[s.mode],timed,at:s.at,onAt:on('at'),zone:zone(),
      kids:s.kids,onKids:on('kids'),kidsOpts:opts([['','Made for kids?'],['no','Not made for kids'],['yes','Made for kids']]),
      add:this.add,cantAdd:!f||!chosen.length||!s.title.trim()||timed&&!s.at||!!s.working,addLabel:s.working==='add'?'Adding…':'Add as draft',
      batches,empty:!batches.length}}
}
const panels=new WeakMap();
function vals(c,s){let p=panels.get(c);if(!p)panels.set(c,p=new Panel(c));if((s||c.state).tab==='submit')p.follow((s||c.state).pid||null);return{pb:p.vals()}}
window.IMKPublish={Panel,vals};
if(window.IMKExt){IMKExt.part('submit',window.IMK_PUBLISH_TEMPLATE);IMKExt.vals(vals)}
})();
