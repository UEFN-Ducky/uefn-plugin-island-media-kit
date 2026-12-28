/* Posting in Submission: drafts, the approval of each post, sending, and what became of it.
   Everything is decided by backend/publish; this only shows it. All values live under pb. */
(()=>{
'use strict';
const COLORS={draft:'var(--amber)',approved:'var(--blue)',scheduled:'var(--blue)',sending:'var(--blue)',processing:'var(--blue)',published:'var(--green)',needs_user:'var(--amber)',failed:'var(--red)',unknown:'var(--amber)',cancelled:'var(--muted)'};
const PRIVACY=[['private','Private'],['unlisted','Unlisted'],['public','Public']],YES_NO=[['','Not said'],['no','No'],['yes','Yes']];
const MODES=[['now','When I press Send'],['native','At a time, by the service'],['ducky','At a time, by Ducky (PC on)'],['reminder','Remind me, I post it']];
const said=e=>{try{return IMK.errorSummary(e).message}catch(_){return String(e&&e.message||e||'Something went wrong.')}};
const zone=()=>{try{return Intl.DateTimeFormat().resolvedOptions().timeZone||''}catch(_){return''}};
const chip=on=>({bg:on?'var(--accent)':'var(--bg)',fg:on?'var(--fg-inverse)':'var(--fg)'});
const opts=l=>l.map(([v,label])=>({v,label})),yes=v=>v===true?'yes':v===false?'no':'',bool=v=>v==='yes'?true:v==='no'?false:'';
const base=path=>String(path).split(/[\\/]/).pop();
// A wall time with this PC's offset at that moment, for when the backend does not know the zone's name.
const withOffset=at=>{const min=-new Date(at).getTimezoneOffset(),a=Math.abs(min),two=n=>String(n).padStart(2,'0');return at+(min<0?'-':'+')+two(Math.floor(a/60))+':'+two(a%60)};
const changing=p=>['draft','approved','failed'].includes(p.state)||(p.state==='scheduled'||p.state==='needs_user')&&!p.receipt;
const blocked=p=>(p.checks||[]).some(c=>c.level==='block');

// What a post says, as the fields of its editor, and only what changed as the edit to save.
function formOf(p){const t=p.text||{},o=p.options||{};return{account:(p.account||{}).name||'',title:t.title||'',description:t.description||'',tags:(t.tags||[]).join(', '),privacy:p.privacy||'',mode:p.mode,
  at:p.when?p.when.local.slice(0,16).replace(' ','T'):'',zone:p.when&&/ UTC$/.test(p.when.local)?'UTC':p.zone||zone(),kids:yes(o.made_for_kids),ai:yes(o.synthetic),paid:yes(o.paid),cover:o.cover==null?'':String(o.cover)}}
function changes(p,form,offset){const was=formOf(p),d=k=>form[k]!==was[k],out={},text={},options={};
  if(d('title'))text.title=form.title.trim();if(d('description'))text.description=form.description.trim();if(d('tags'))text.tags=form.tags.split(',').map(x=>x.trim()).filter(Boolean);
  if(d('kids'))options.made_for_kids=bool(form.kids);if(d('ai'))options.synthetic=bool(form.ai);if(d('paid'))options.paid=bool(form.paid);if(d('cover'))options.cover=form.cover.trim()===''?'':Math.max(0,parseFloat(form.cover.replace(',','.'))||0);
  if(Object.keys(text).length)out.text=text;if(Object.keys(options).length)out.options=options;
  if(d('account')&&p.route==='by_hand')out.account=form.account.trim();if(d('privacy'))out.privacy=form.privacy;if(d('mode'))out.mode=form.mode;
  if(form.mode!=='now'&&form.at&&(d('at')||d('zone')||d('mode'))){out.zone=form.zone.trim();out.at=offset?withOffset(form.at):form.at}
  return out}

// Which of the chosen places the person posts to, and which of those a key would hand to Ducky.
function handNote(chosen){const names=l=>l.map(t=>t.label).join(', '),hand=chosen.filter(t=>!(t.direct&&t.key_saved)),keys=hand.filter(t=>t.direct);
  return hand.length?'You post by hand: '+names(hand)+'. Ducky hands you the file and the text.'+(keys.length?' With a key in Settings → Island Media Kit, Ducky sends '+names(keys)+' for you.':''):''}

class Panel{
  constructor(c){this.c=c;this.s={posts:[],targets:[],places:{},title:'',words:'',account:'',privacy:'private',links:{},picked:{},forms:{},working:''};this.pid=null;this.timer=0}
  set(patch){Object.assign(this.s,patch);this.c.setState({pbTick:(this.c.state.pbTick||0)+1})}
  async call(key,method,params){if(this.s.working)return null;const pid=this.pid;this.set({working:key,error:''});
    try{const r=await IMK.rpc(method,params);return this.pid===pid?r:null}catch(e){this.set({error:said(e)});return null}finally{this.set({working:''})}}
  // Follows the open project; looks again only while something is on its way.
  follow(pid){if(this.pid===pid)return;this.pid=pid;clearTimeout(this.timer);Object.assign(this.s,{posts:[],file:null,links:{},picked:{},forms:{},error:''});
    Promise.resolve().then(()=>{if(!this.s.targets.length)IMK.rpc('imk_publish_targets',{}).then(r=>this.set({targets:r.targets||[]})).catch(e=>this.set({error:said(e)}));return this.load()})}
  async load(){clearTimeout(this.timer);const pid=this.pid;if(!pid)return;
    try{const r=await IMK.rpc('imk_publish_list',{project_id:pid});if(this.pid!==pid)return;this.set({posts:r.posts||[]})}catch(e){if(this.pid===pid)this.set({error:said(e)});return}
    if(!IMK.hidden&&this.c.state.tab==='submit'&&this.s.posts.some(p=>p.state==='sending'||p.state==='processing'||p.next_try))this.timer=setTimeout(()=>this.poll(),4000)}
  async poll(){for(const p of this.s.posts)if(p.state==='processing')await IMK.rpc('imk_publish_check',{post_id:p.id}).catch(()=>{});return this.load()}
  async act(p,name,params){const r=await this.call(p.id,'imk_publish_'+name,{post_id:p.id,...params});await this.load();return r}
  chosen(){return this.s.targets.filter(t=>this.s.places[t.service])}
  file(){const st=this.c.state;return this.s.file||(st.savedJob&&st.savedPath?{job:st.savedJob,name:base(st.savedPath)}:null)}
  pick=async()=>{try{const r=await IMK.host('files.pick',{accept:'video',multiple:false}),f=(r&&r.files||[])[0];if(!f)return;
      if(!f.path){this.set({error:'That file has no place on this PC. Save it first, then choose it.'});return}this.set({file:{path:f.path,name:f.name||base(f.path)},error:''})}
    catch(e){this.set({error:said(e)})}};
  add=async()=>{const f=this.file(),s=this.s;if(!f||s.working)return;
    const posts=this.chosen().map(t=>({service:t.service,privacy:s.privacy,text:{title:s.title.trim(),description:s.words.trim()},...(t.direct&&t.key_saved?{}:{account:s.account.trim()})}));
    if(await this.call('add','imk_publish_add',{project_id:this.pid||'',...(f.job?{job_id:f.job}:{file_path:f.path}),posts}))this.set({open:false,places:{}});return this.load()};
  // Saving an edit takes the approval away (the backend does); an edit that changed nothing is not sent.
  form(p,k,v){this.set({forms:{...this.s.forms,[p.id]:{...this.s.forms[p.id],[k]:v}}})}
  close(p){const forms={...this.s.forms};delete forms[p.id];this.set({forms})}
  save=async p=>{const form=this.s.forms[p.id];if(!form||this.s.working)return;const fields=changes(p,form,false);if(!Object.keys(fields).length)return this.close(p);
    let r=await this.act(p,'edit',{fields});if(!r&&fields.at&&/time zone is not known/.test(this.s.error||''))r=await this.act(p,'edit',{fields:changes(p,form,true)});
    if(r){const picked={...this.s.picked};delete picked[p.id];this.set({picked});this.close(p)}};
  ready(p){return p.state==='draft'&&!blocked(p)&&!this.s.forms[p.id]}
  // Each approval signs the fingerprint of the post as it is on screen; one refusal leaves the others alone.
  approve=async list=>{if(this.s.working)return;const wrong=[];for(const p of list)if(!await this.call('approve','imk_publish_approve',{post_id:p.id,fingerprint:p.fingerprint}))wrong.push(p.service_label+': '+this.s.error);
    await this.load();this.set({picked:{},error:wrong.join(' ')})};
  fields(p){const f=this.s.forms[p.id],timed=f.mode!=='now',row=(k,label,more={})=>({label,value:f[k],on:e=>this.form(p,k,e.target.value),type:'text',hint:'',opts:[],span:'auto',isLine:!more.opts&&!more.long,isLong:!!more.long,isPick:!!more.opts,...more});
    return[...(p.route==='by_hand'?[row('account','Account')]:[]),row('title','Title',{span:'1 / -1'}),row('description','Description',{long:true,span:'1 / -1'}),row('tags','Tags',{hint:'driving, shortcut'}),
      row('privacy','Who can see it',{opts:opts([...(p.privacy?[]:[['','Not said']]),...PRIVACY])}),row('mode','When',{opts:opts(MODES)}),...(timed?[row('at','Time',{type:'datetime-local'}),row('zone','Time zone',{hint:'Europe/Berlin'})]:[]),
      row('cover','Cover frame, in seconds',{hint:'2.5'}),row('kids','Made for kids',{opts:opts(YES_NO)}),row('ai','Realistic AI content',{opts:opts(YES_NO)}),row('paid','Paid promotion',{opts:opts(YES_NO)})]}
  actions(p){const off=!!this.s.working,out=[],put=(label,run,title,strong)=>out.push({label,run,title:title||label,off,...(strong?chip(true):chip(false))}),code=(p.problem||{}).code;
    if(this.s.forms[p.id]){put('Save',()=>this.save(p),p.approved?'Changing the post takes your approval away':'Save the changes',true);put('Discard',()=>this.close(p));return out}
    if(p.state==='draft'){
      if(code==='account_changed')put('Use the new account',()=>this.act(p,'edit',{fields:{account:''}}));
      if(code==='missed')put('Send now instead',()=>this.act(p,'edit',{fields:{mode:'now'}}));
      if(!blocked(p))put('Approve',()=>this.approve([p]),'Approve exactly this account, file and text',true)}
    if(p.state==='needs_user'||p.state==='unknown'){
      if(p.handoff&&p.handoff.url)put('Open '+p.service_label,()=>window.open(p.handoff.url,'_blank','noopener'));
      if(p.handoff)put('Copy text',()=>navigator.clipboard.writeText([(p.text||{}).title,(p.text||{}).description,((p.text||{}).tags||[]).map(t=>'#'+t.replace(/\s+/g,'')).join(' ')].filter(Boolean).join('\n\n')).then(()=>this.c.toast('Copied')));
      if(p.state==='unknown'||p.receipt)put('Look again',()=>this.act(p,'check'),'Asks the service. Never posts.',p.state==='unknown');
      if(p.handoff||p.state==='unknown')put(p.handoff?'I posted it':'It is posted',()=>this.act(p,'resolve',{posted:true,url:(this.s.links[p.id]||'').trim()}),'',!!p.handoff);
      if(p.state==='unknown')put('It is not there',()=>this.act(p,'resolve',{posted:false}),'Only after you looked on the service')}
    if(p.state==='failed'||p.state==='needs_user'&&!p.handoff)put('Try again',()=>this.act(p,'retry'),'',true);
    if(changing(p))put('Edit',()=>this.set({forms:{...this.s.forms,[p.id]:formOf(p)}}),p.approved?'Changing the post takes your approval away':'Change the post');
    if(p.state==='published')put('Post again',()=>this.act(p,'repost'),'Makes a new draft that needs your OK');
    if(changing(p))put('Remove',()=>this.act(p,'cancel'));
    return out}
  post(p,i,n){const s=this.s,o=p.options||{},r=p.receipt||{},ready=this.ready(p);
    const meta=[(PRIVACY.find(x=>x[0]===p.privacy)||[])[1],p.when&&p.when.local,p.when&&p.when.utc!==p.when.local&&p.when.utc.replace('T',' ').replace(/:\d\dZ$/,' UTC'),((p.text||{}).tags||[]).map(t=>'#'+t).join(' '),o.cover!=null&&'cover at '+o.cover+' s',
      o.made_for_kids===true&&'made for kids',o.synthetic===true&&'AI content',o.paid===true&&'paid promotion',p.state==='sending'&&p.progress!=null&&Math.round(p.progress*100)+'%',r.posted_at&&'posted '+r.posted_at.slice(0,16).replace('T',' ')+' UTC'];
    return{place:p.service_label,account:(p.account||{}).name||'',label:p.label,color:COLORS[p.state],nth:'Post '+i+' of '+n,title:(p.text||{}).title||(p.text||{}).description||'No text yet',meta:meta.filter(Boolean).join(' · '),
      problem:p.problem?p.problem.text:'',checks:(p.checks||[]).filter(c=>!(p.problem&&p.problem.text===c.text)).map(c=>({text:c.text,color:c.level==='block'?'var(--red)':'var(--amber)'})),
      links:[r.url,...((p.problem||{}).candidates||[])].filter(u=>/^https?:/.test(u||'')).map(url=>({url})),
      settle:p.state==='unknown'||p.state==='needs_user'&&!!p.handoff,link:s.links[p.id]||'',onLink:e=>this.set({links:{...s.links,[p.id]:e.target.value}}),
      canPick:ready,picked:!!s.picked[p.id],onPick:()=>this.set({picked:{...s.picked,[p.id]:!s.picked[p.id]}}),pickLabel:'Choose the '+p.service_label+' post',
      editing:!!s.forms[p.id],fields:s.forms[p.id]?this.fields(p):[],actions:this.actions(p)}}
  batch(list){const s=this.s,id=list[0].batch,n=k=>list.filter(p=>p.state===k).length,ready=n('approved'),picked=list.filter(p=>s.picked[p.id]&&this.ready(p));
    return{file:list[0].file.name,sum:n('published')+' of '+list.length+' posted',canRetry:n('failed')>0&&!s.working,retry:()=>this.call(id,'imk_publish_retry',{batch:id}).then(()=>this.load()),
      canApprove:picked.length>0&&!s.working,approveLabel:'Approve '+picked.length+' of '+list.length,approve:()=>this.approve(picked),
      canSend:ready>0&&!s.working,sendLabel:ready>1?'Send '+ready+' posts':'Send',send:()=>this.call(id,'imk_publish_send',{batch:id}).then(()=>this.load()),posts:list.map((p,i)=>this.post(p,i+1,list.length))}}
  vals(){const s=this.s,chosen=this.chosen(),f=this.file(),groups=new Map(),on=k=>e=>this.set({[k]:e.target.value});
    for(const p of s.posts)if(p.state!=='cancelled')groups.set(p.batch,[...(groups.get(p.batch)||[]),p]);
    const batches=[...groups.values()].reverse().map(list=>this.batch(list));
    return{on:!!this.pid,open:!!s.open,toggle:()=>this.set({open:!s.open}),toggleLabel:s.open?'Close':'New post',error:s.error||'',pick:this.pick,fileLabel:f?f.name:'Export the video first, or choose a finished file.',
      places:s.targets.map(t=>({label:t.label,note:t.direct&&t.key_saved?'Ducky sends it for you':t.direct?'By hand, until you save its key in Settings':'You post it by hand; Ducky hands you the file and the text',pressed:s.places[t.service]?'true':'false',...chip(!!s.places[t.service]),toggle:()=>this.set({places:{...s.places,[t.service]:!s.places[t.service]}})})),
      title:s.title,onTitle:on('title'),words:s.words,onWords:on('words'),account:s.account,onAccount:on('account'),byHand:chosen.some(t=>!(t.direct&&t.key_saved)),handNote:handNote(chosen),
      privacy:s.privacy,onPrivacy:on('privacy'),privacyOpts:opts(PRIVACY),add:this.add,cantAdd:!f||!chosen.length||!s.title.trim()||!!s.working,addLabel:s.working==='add'?'Adding…':'Add as draft',batches,empty:!batches.length}}
}
const panels=new WeakMap();
function vals(c,s){let p=panels.get(c);if(!p)panels.set(c,p=new Panel(c));if((s||c.state).tab!=='submit')return{pb:{on:false}};p.follow((s||c.state).pid||null);return{pb:p.vals()}}
window.IMKPublish={Panel,vals};
IMKExt.part('submit',window.IMK_PUBLISH_TEMPLATE);IMKExt.vals(vals);
})();
