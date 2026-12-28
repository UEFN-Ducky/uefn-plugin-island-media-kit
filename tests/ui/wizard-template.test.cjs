const assert=require('assert');
// Generate video wizard markup: well formed, styled only with the panel's tokens, and every binding it
// uses resolves to a value (handlers to functions) in atView() for the states the wizard can be in.
const {boot,tick,MEDIA,wizardTemplate}=require('./wizard-harness.cjs');
const tpl=wizardTemplate(),css=tpl.slice(tpl.indexOf('<style>'),tpl.indexOf('</style>')),markup=tpl.replace(/<style>[\s\S]*?<\/style>/,'');

// ---- static checks
assert.ok(!/#[0-9a-f]{3,8}\b/i.test(tpl),'colours come from the panel tokens, never hex');
assert.ok(!/rgba?\(|hsla?\(/i.test(css),'no literal colours in the wizard styles');
assert.ok(!/https?:\/\//.test(tpl),'nothing is loaded from the internet');
assert.ok(!/border-(left|right)\s*:/.test(css),'cards have equal borders: no side stripes');
assert.ok(!css.includes('{{'),'the stylesheet holds no template bindings');
for(const token of (css.match(/var\(--[a-z-]+/g)||[]).map(x=>x.slice(4)))assert.ok(['--bg','--card','--sidebar','--bg-hover','--fg','--fg-dim','--muted','--border','--border-light','--border-subtle','--accent','--fg-inverse','--green','--red','--amber','--blue','--font-ui','--font-mono'].includes(token),'unknown token '+token);

// ---- a tiny parser: the markup must nest correctly
function parse(src){const root={tag:'#root',attrs:{},kids:[]},st=[root],voids=new Set(['input','img','br','hr','source']);
  for(const m of src.matchAll(/<!--[\s\S]*?-->|<\/?[a-zA-Z][^>]*>|[^<]+/g)){const t=m[0];if(t.startsWith('<!--'))continue;
    if(t.startsWith('</')){const name=t.slice(2,-1).trim().toLowerCase(),top=st.pop();assert.equal(top.tag,name,'closing </'+name+'> does not match <'+top.tag+'>');continue}
    if(t.startsWith('<')){const name=t.match(/^<([a-zA-Z][\w-]*)/)[1].toLowerCase(),attrs={};for(const a of t.matchAll(/([\w-]+)="([^"]*)"/g))attrs[a[1]]=a[2];const node={tag:name,attrs,kids:[]};st[st.length-1].kids.push(node);if(!voids.has(name))st.push(node);continue}
    st[st.length-1].kids.push({text:t})}
  assert.equal(st.length,1,'unclosed <'+st[st.length-1].tag+'>');return root}
const tree=parse(markup);

// ---- walk the markup the way the interpreter renders it
const all=new Set(),reached=new Set();
const binds=s=>[...String(s).matchAll(/{{([\s\S]*?)}}/g)].map(m=>m[1].trim());
(function collect(n){if(n.text!=null)binds(n.text).forEach(b=>all.add(b));else{Object.values(n.attrs).forEach(v=>binds(v).forEach(b=>all.add(b)));n.kids.forEach(collect)}})(tree);
function val(scope,p){if(p==='true')return true;if(p==='false')return false;if(p[0]==='!')return !val(scope,p.slice(1));if(/^[-+]?[\d.]+$/.test(p))return +p;let cur=scope;for(const k of p.split('.'))cur=cur==null?undefined:cur[k];return cur}
function walk(n,scope,where,bad){
  const use=(p,attr)=>{reached.add(p);const v=val(scope,p);if(v===undefined)bad.push(where+': {{ '+p+' }} is undefined');else if(/^sc-camel-on-/.test(attr||'')&&typeof v!=='function')bad.push(where+': {{ '+p+' }} on '+attr+' is not a function')};
  if(n.text!=null){binds(n.text).forEach(p=>use(p));return}
  if(n.tag==='sc-if'){const p=binds(n.attrs.value)[0];use(p);if(val(scope,p))n.kids.forEach(k=>walk(k,scope,where,bad));return}
  if(n.tag==='sc-for'){const p=binds(n.attrs.list)[0];use(p);const list=val(scope,p);if(!Array.isArray(list)){bad.push(where+': {{ '+p+' }} is not a list');return}list.forEach(item=>n.kids.forEach(k=>walk(k,{...scope,[n.attrs.as]:item},where,bad)));return}
  for(const [k,v] of Object.entries(n.attrs))binds(v).forEach(p=>use(p,k));n.kids.forEach(k=>walk(k,scope,where,bad))}

(async()=>{const bad=[];
  const states=[];const snap=(name,c)=>states.push([name,c.atView()]);
  // trailer, every step, with a full project
  let {c}=boot({host:async m=>{if(m==='models.list')return{default_model:'openai:gpt-6',models:[{id:'gpt-6',name:'GPT-6',provider:'OpenAI',provider_key:'openai',supports_vision:false},{id:'claude-x',name:'Claude X',provider:'Anthropic',provider_key:'anthropic',supports_vision:false}]};throw Error('unknown method: '+m)},
    voice:{writeLines:async(cc,{plan})=>({...plan,voiceover:[{id:'l1',section_id:'hook',text:'Drop in.',at:.4,voice:'windows:David'}]})}});
  c.state.media=MEDIA();c.state.out={logo:'data:image/png;base64,L',landArt:'data:image/png;base64,A'};c.state.src='data:image/png;base64,S';
  await c.openAutoTrailer({kind:'trailer',newSeq:true});c.setState({atLogo:'i1'});
  for(const step of ['video','artwork','footage','audio','overview'])c.setState({atStep:step,atVisited:{video:true,artwork:true,footage:true,audio:true,overview:true}}),snap('trailer '+step,c);
  c.setState({atStep:'footage',atHover:'v1',atDrag:true});snap('footage hover + drag',c);
  c.setState({atHover:null,atDrag:false,atScrub:{id:'v2',fi:3},atMedia:[]});snap('footage nothing chosen',c);
  c.setState({atMedia:['v1','v2','v3'],atScrub:null,atStep:'audio',atAiVo:true,atPlaying:'a1',atMusic:'a1'});snap('audio with AI voice-over',c);
  c.setState({atStep:'artwork',atImgAsk:true,atBusy:'Working…',atError:'Something failed.'});snap('artwork asking to spend',c);
  c.setState({atImgAsk:false,atBusy:'',atError:'',atLogo:''});snap('artwork without a logo',c);
  for(const role of ['plan','script','images','voice']){c.setState({atStep:'overview',atPick:{role,q:'',at:{left:10,top:20,bottom:null,maxH:300}}});snap('picker '+role,c)}
  c.setState({atPick:{role:'plan',q:'zzz',at:{left:10,top:null,bottom:20,maxH:300}}});snap('picker no match',c);
  c.setState({atPick:null,atStep:'overview',atMedia:['v1','v2']});await c.atPlanRun();assert.equal(c.state.atStep,'plan',c.state.atError);snap('trailer plan with voice-over',c);
  c.setState({atVoNote:'No voice-over this time.',atPlan:{...c.state.atPlan,skipped:{flagged:2,idle:1}}});snap('plan with notes',c);
  c.setState({atPlan:{...c.state.atPlan,openings:[{id:'action',name:'Straight into the action',current:true,shots:[]},{id:'reveal',name:'Reveal the place',current:false,shots:[]}]}});snap('plan with openings',c);
  c.setState({atStep:'video',atRecipe:'tutorial',atTarget:300});snap('a recipe with chapters',c);
  // an empty project
  ({c}=boot());await c.openAutoTrailer({kind:'trailer',newSeq:true});for(const step of ['footage','audio','overview'])c.setState({atStep:step}),snap('empty '+step,c);
  // gameplay video
  ({c}=boot());c.state.media=MEDIA();await c.openAutoTrailer({kind:'gameplay_video',newSeq:false});
  for(const step of ['video','artwork','footage','audio','overview'])c.setState({atStep:step}),snap('gameplay '+step,c);
  await c.atPlanRun();assert.equal(c.state.atStep,'plan',c.state.atError);snap('gameplay plan',c);
  // the model list cannot be read on this Ducky
  ({c}=boot());await c.openAutoTrailer({kind:'trailer'});c.setState({atStep:'overview',atPick:{role:'plan',q:'',at:{left:0,top:0,bottom:null,maxH:200}}});snap('no model list',c);

  for(const [name,v] of states)walk(tree,v,name,bad);
  assert.deepEqual(bad,[],'bindings that do not resolve:\n'+bad.join('\n'));
  const never=[...all].filter(p=>!reached.has(p));assert.deepEqual(never,[],'bindings no state reached (add a state above): '+never.join(', '));
  assert.equal(boot().c.atView().atOpen,false,'a closed wizard binds nothing else');
  console.log('PASS Wizard markup: well formed, panel tokens only, every binding resolves in '+states.length+' states');
})().catch(e=>{console.error('FAIL',e.message);process.exitCode=1});
