// ui/publish.js: one post per account, changed and approved on its own; a change takes the approval away.
const assert=require('assert'),fs=require('fs');
const read=f=>fs.readFileSync(__dirname+'/../../ui/'+f,'utf8'),tick=()=>new Promise(r=>setTimeout(r,2)),settle=async()=>{for(let i=0;i<8;i++)await tick()};
const NAMES={youtube:'YouTube',tiktok:'TikTok',x:'X',discord:'Discord'};
const LABEL={draft:'Waiting for your OK',approved:'Ready to send',published:'Posted',needs_user:'Needs you',failed:'Not posted',unknown:'Not sure it posted'};

// A stand-in backend that keeps the one rule this page is about: an edit makes a draft again.
function make(state={}){
  const calls=[],parts=[],values=[],window={open(){}};let n=0,zoneKnown=true;
  const posts=[],print=p=>p.id+JSON.stringify([p.text,p.options,p.privacy,p.mode,p.at]),post=p=>({batch:'b1',project_id:'p1',route:'by_hand',account:{name:'@me'},text:{},options:{},privacy:'public',mode:'now',at:'',zone:'',state:'draft',checks:[],problem:null,receipt:null,handoff:null,file:{name:'drive.mp4'},...p,id:p.id||'n'+(++n)});
  const show=p=>({...p,service_label:NAMES[p.service],label:LABEL[p.state],fingerprint:print(p),approved:p.approval===print(p),when:p.at?{utc:p.at,local:'2027-07-01 18:00 '+p.zone}:null});
  const IMK={hidden:false,errorSummary:e=>({message:e.message}),host:async()=>({files:[{path:'D:/out/other.mp4'}]}),rpc:async(name,q)=>{calls.push([name,q]);const p=posts.find(x=>x.id===q.post_id);
    if(name==='imk_publish_targets')return{targets:Object.keys(NAMES).map(service=>({service,label:NAMES[service],direct:service!=='x',key_saved:service==='youtube'}))};
    if(name==='imk_publish_list')return{posts:posts.map(show)};if(name==='imk_publish_add'){q.posts.forEach(x=>posts.push(post({...x,account:{name:x.account||'Channel'}})));return{}}
    if(name==='imk_publish_approve'){if(q.fingerprint!==print(p))throw Error('The post changed since you saw it.');p.approval=print(p);p.state='approved';return{}}
    if(name==='imk_publish_edit'){const f=q.fields;if(f.zone==='Mars/Base'&&!/[+-]\d\d:\d\d$/.test(f.at))throw Error('That time zone is not known here; give the time with its offset.');
      Object.assign(p,f,{text:{...p.text,...f.text},options:{...p.options,...f.options},account:f.account!=null?{name:f.account}:p.account,state:'draft',approval:null});return{}}
    if(name==='imk_publish_resolve'){Object.assign(p,{state:q.posted?'published':'failed',receipt:q.posted?{url:q.url}:null});return{}}return{}}};
  const IMKExt={part:(slot,html)=>parts.push([slot,html]),vals:f=>values.push(f)};
  for(const f of ['publish-template.js','publish.js'])new Function('window','IMK','IMKExt','navigator',read(f))(window,IMK,IMKExt,{});
  const c={state:{tab:'submit',pid:'p1',savedJob:'j1',savedPath:'D:\\out\\drive.mp4',...state},setState(v){Object.assign(this.state,v)},toast(){}};
  return{calls,posts,post,parts,c,html:parts[0][1],pb:()=>values[0](c,c.state).pb,row:i=>values[0](c,c.state).pb.batches[0].posts[i],made:m=>calls.filter(x=>x[0]==='imk_publish_'+m).map(x=>x[1])};
}
const press=(r,label)=>{const a=r.actions.find(x=>x.label===label);assert.ok(a,label+' not in '+r.actions.map(x=>x.label));return a.run()};
const type=(t,i,label,value)=>{const f=t.row(i).fields.find(x=>x.label===label);assert.ok(f,label);f.on({target:{value}})};

(async()=>{
  // Four places, one text: four drafts, the account asked for only where it is posted by hand.
  let t=make();assert.equal(t.parts[0][0],'submit');t.pb();await settle();assert.ok(t.pb().empty&&t.pb().cantAdd);
  t.pb().toggle();assert.ok(!t.pb().byHand);t.pb().places.forEach(p=>p.toggle());assert.ok(t.pb().byHand);assert.equal(t.pb().handNote,'You post by hand: TikTok, X, Discord. Ducky hands you the file and the text. With a key in Settings → Island Media Kit, Ducky sends TikTok, Discord for you.');
  t.pb().onTitle({target:{value:'Shortcut'}});t.pb().onAccount({target:{value:'@island'}});t.pb().onPrivacy({target:{value:'public'}});assert.equal(t.pb().fileLabel,'drive.mp4');await t.pb().add();
  const sent=t.made('add')[0];assert.equal(sent.job_id,'j1');assert.deepEqual(sent.posts.map(p=>[p.service,p.account]),[['youtube',undefined],['tiktok','@island'],['x','@island'],['discord','@island']]);
  assert.ok(!t.pb().open);assert.equal(t.row(1).nth,'Post 2 of 4');assert.equal(t.pb().batches[0].sum,'0 of 4 posted');

  // Two chosen, two approved, each with its own fingerprint; the others stay drafts.
  t.row(0).onPick();t.row(2).onPick();let b=t.pb().batches[0];assert.equal(b.approveLabel,'Approve 2 of 4');await b.approve();
  assert.deepEqual(t.posts.map(p=>p.state),['approved','draft','approved','draft']);assert.equal(new Set(t.made('approve').map(a=>a.fingerprint)).size,2);
  b=t.pb().batches[0];assert.ok(!b.canApprove&&b.canSend);assert.equal(b.sendLabel,'Send 2 posts');

  // Changing a text clears that post's approval, and only that one's.
  press(t.row(0),'Edit');assert.ok(t.row(0).editing);type(t,0,'Title','New words');assert.equal(t.posts[0].state,'approved','nothing is saved while typing');
  await press(t.row(0),'Save');assert.deepEqual(t.made('edit')[0].fields,{text:{title:'New words'}});
  assert.equal(t.row(0).label,'Waiting for your OK');assert.ok(!t.row(0).editing&&t.row(0).canPick&&!t.row(0).picked);assert.equal(t.posts[2].state,'approved');assert.equal(t.pb().batches[0].sendLabel,'Send');
  // Opening the editor and saving nothing keeps the approval.
  press(t.row(2),'Edit');await press(t.row(2),'Save');assert.equal(t.made('edit').length,1);assert.equal(t.posts[2].state,'approved');

  // Tags, cover, disclosures, time and zone of one post.
  press(t.row(1),'Edit');assert.ok(!t.row(1).canPick,'unsaved changes cannot be approved');type(t,1,'Tags','driving, , short cut');type(t,1,'Cover frame, in seconds','2,5');type(t,1,'Realistic AI content','yes');type(t,1,'Made for kids','no');type(t,1,'Paid promotion','yes');type(t,1,'Account','@other');
  assert.ok(!t.row(1).fields.some(f=>f.label==='Time'));type(t,1,'When','reminder');type(t,1,'Time','2027-07-01T18:00');type(t,1,'Time zone','Europe/Berlin');await press(t.row(1),'Save');
  assert.deepEqual(t.made('edit').pop().fields,{text:{tags:['driving','short cut']},options:{made_for_kids:false,synthetic:true,paid:true,cover:2.5},account:'@other',mode:'reminder',zone:'Europe/Berlin',at:'2027-07-01T18:00'});
  const meta=t.row(1).meta;for(const words of ['Public','2027-07-01 18:00 Europe/Berlin','#driving','cover at 2.5 s','AI content','paid promotion'])assert.ok(meta.includes(words),meta);
  // A zone the backend does not know: the same time again with its offset.
  press(t.row(3),'Edit');type(t,3,'When','reminder');type(t,3,'Time','2027-07-01T18:00');type(t,3,'Time zone','Mars/Base');await press(t.row(3),'Save');assert.match(t.made('edit').pop().fields.at,/^2027-07-01T18:00[+-]\d\d:\d\d$/);assert.equal(t.pb().error,'');

  // An approval of something else is refused and said; the rest goes through.
  t=make();t.posts.push(t.post({id:'a',service:'youtube'}),t.post({id:'b',service:'x'}));t.pb();await settle();t.row(0).onPick();t.row(1).onPick();t.posts[0].text={title:'Changed elsewhere'};await t.pb().batches[0].approve();
  assert.deepEqual(t.posts.map(p=>p.state),['draft','approved']);assert.match(t.pb().error,/^YouTube: The post changed/);

  // What became of it: receipts link, an unsure one is only looked up, one that needs you is settled by you.
  t=make();t.posts.push(t.post({id:'a',service:'youtube',state:'published',receipt:{url:'https://www.youtube.com/watch?v=1',posted_at:'2027-01-01T10:00:00Z'}}),t.post({id:'b',service:'tiktok',state:'needs_user',handoff:{url:'https://www.tiktok.com/upload'}}),
    t.post({id:'c',service:'x',state:'unknown',problem:{code:'answer_lost',text:'It may have been posted.',candidates:['https://x.com/i/1','javascript:alert(1)']}}),t.post({id:'d',service:'discord',checks:[{level:'block',text:'Choose public.'},{level:'review',text:'Look.'}]}));t.pb();await settle();
  assert.deepEqual(t.row(0).links,[{url:'https://www.youtube.com/watch?v=1'}]);assert.ok(!t.row(0).actions.some(a=>/Edit|Remove|Try/.test(a.label)));assert.equal(t.pb().batches[0].sum,'1 of 4 posted');
  let labels=t.row(2).actions.map(a=>a.label);assert.deepEqual(labels,['Look again','It is posted','It is not there']);assert.deepEqual(t.row(2).links,[{url:'https://x.com/i/1'}]);
  assert.ok(!t.row(3).canPick&&!t.row(3).actions.some(a=>a.label==='Approve'));assert.deepEqual(t.row(3).checks.map(x=>x.color),['var(--red)','var(--amber)']);
  t.row(1).onLink({target:{value:'https://www.tiktok.com/@me/1'}});await press(t.row(1),'I posted it');assert.deepEqual(t.made('resolve')[0],{post_id:'b',posted:true,url:'https://www.tiktok.com/@me/1'});assert.equal(t.row(1).label,'Posted');

  // Every value the markup reads exists; no fixed colours, no line at the left. Nothing runs on another tab.
  press(t.row(3),'Edit');const pb=t.pb(),html=t.html,first=pb.batches[0],has={pb,b:first,c:t.row(3).checks[0],l:t.row(0).links[0],a:t.row(3).actions[0],f:t.row(3).fields[0],op:{v:1,label:1}};
  for(const [,a,k] of html.matchAll(/{{ (\w+)\.(\w+) }}/g))assert.ok(a==='p'?k in t.row(3)||k in pb.places[0]:k in has[a],a+'.'+k);
  assert.ok(!/border-left|#[0-9a-f]{3,8}\b|rgb/i.test(html));for(const tag of ['div','span','button','sc-if','sc-for','sc-raw-select','section','label','a'])assert.equal(html.split('<'+tag+' ').length,html.split('</'+tag+'>').length,tag);
  t=make({tab:'video'});assert.equal(t.pb().on,false);await settle();assert.equal(t.calls.length,0);
  console.log('PASS posting: a change clears only its own approval, chosen posts are approved with what is on screen, unsure posts are never repeated');
  process.exit(0);
})().catch(e=>{console.error(e);process.exit(1)});
