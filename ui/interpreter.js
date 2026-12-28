/* Independently implemented safe renderer for the reference's finite template grammar.
   The template is compiled once: every {{ path }} becomes a getter and every inline style a ready list
   of declarations. Blocks (sc-if bodies, sc-for rows, larger elements) remember the values they were
   drawn from and hand React the same element back while those are unchanged, so moving the playhead or
   hovering redraws only what moved. Handlers are looked up in the newest values when they fire, so a
   block that was not redrawn never calls an old one. */
(function(){
'use strict';
const h=React.createElement,F=React.Fragment;const bindingDefs=[],invoked=new Map(),operations=[];let operationSequence=0;
const camel=s=>s.replace(/-([a-z])/g,(_,c)=>c.toUpperCase());
const HANDLER=/^on[A-Z]/,BLOCK_NODES=8,LEAVE_MS=170;
// Getters read an env: env.v the values of this render, env.items / env.idx the rows of the loops around.
function getter(path,scope){path=String(path).trim();
 if(path==='true')return{get:()=>true};if(path==='false')return{get:()=>false};if(path==='null')return{get:()=>null};if(path==='undefined')return{get:()=>undefined};
 if(path[0]==='!'){const g=getter(path.slice(1),scope);return{...g,read:g.read||g.get,get:env=>!g.get(env)}}
 if(/^[-+]?[\d.]+$/.test(path)){const n=Number(path);return{get:()=>n}}
 const keys=path.replace(/\[['"]?([^\]'"]+)['"]?\]/g,'.$1').split('.');
 if(keys.some(k=>!k||['__proto__','prototype','constructor'].includes(k)))return{get:()=>undefined};
 let depth=-1,row=false;for(let i=scope.length-1;i>=0;i--){if(keys[0]===scope[i].alias){depth=i;row=true;break}if(keys[0]==='$index'){depth=i;break}}
 const [a,b,c]=keys,n=keys.length;
 if(depth>=0&&!row)return{get:env=>env.idx[depth],depth,path};
 if(depth>=0){const rest=keys.slice(1);
  if(n===1)return{get:env=>env.items[depth],depth,path};
  if(n===2)return{get:env=>{const o=env.items[depth];return o==null?undefined:o[b]},depth,path};
  return{get:env=>{let cur=env.items[depth];for(const k of rest)cur=cur==null?undefined:cur[k];return cur},depth,path}}
 if(n===1)return{get:env=>env.v[a],depth:-1,path};
 if(n===2)return{get:env=>{const o=env.v[a];return o==null?undefined:o[b]},depth:-1,path};
 return{get:env=>{let cur=env.v;for(const k of keys)cur=cur==null?undefined:cur[k];return cur},depth:-1,path}}
// An attribute: one {{ path }} keeps the value's type, text with paths in it becomes a string.
function attr(raw,scope,deps){const full=raw.match(/^\s*{{([\s\S]*?)}}\s*$/);if(full){const g=getter(full[1],scope);need(deps,g);return g.get}
 if(!raw.includes('{{'))return null;
 const parts=raw.split(/{{([\s\S]*?)}}/g).map((p,i)=>{if(!(i%2))return p;const g=getter(p,scope);need(deps,g);return g.get});
 return env=>{let s='';for(let i=0;i<parts.length;i++){if(!(i%2)){s+=parts[i];continue}const v=parts[i](env);s+=v??''}return s}}
function need(deps,g,strict){if(g.depth===undefined)return;const key=g.depth+'|'+g.path+(strict?'|=':'');if(!deps.has(key))deps.set(key,{get:g.read||g.get,depth:g.depth,strict:!!strict})}
function declarations(css){const s=String(css);if(s.indexOf('(')<0&&s.indexOf('"')<0&&s.indexOf("'")<0)return s.split(';');const out=[];let depth=0,q='',start=0;for(let i=0;i<s.length;i++){const c=s[i];if(q){if(c===q)q='';continue}if(c==='"'||c==="'"){q=c;continue}if(c==='(')depth++;else if(c===')')depth=Math.max(0,depth-1);else if(c===';'&&depth===0){out.push(s.slice(start,i));start=i+1}}out.push(s.slice(start));return out;}
// A ';' inside url("data:image/png;base64,...") or a quoted value is part of the value, not a declaration end.
function style(css){const out={};for(const decl of declarations(css)){const at=decl.indexOf(':');if(at<0)continue;const k=decl.slice(0,at).trim();if(k)out[k.startsWith('--')?k:camel(k)]=decl.slice(at+1).trim();}return out;}
// A style with {{ }} inside its values: the declarations are split once, only the values are filled in.
function styleOf(raw,scope,deps){if(!raw.includes('{{')){const fixed=style(raw);return()=>fixed}
 if(/^\s*{{[\s\S]*?}}\s*$/.test(raw)||declarations(raw).some(d=>d.trim()&&(!d.includes(':')||d.slice(0,d.indexOf(':')).includes('{{')))){const get=attr(raw,scope,deps);return env=>{const v=get(env);return typeof v==='string'?style(v):v}}
 const rows=declarations(raw).map(d=>{const at=d.indexOf(':'),k=at<0?'':d.slice(0,at).trim();if(!k)return null;const text=d.slice(at+1).trim(),get=attr(text,scope,deps);return[k.startsWith('--')?k:camel(k),get?null:text,get]}).filter(Boolean);
 return env=>{const out={};for(const[k,text,get]of rows)out[k]=get?String(get(env)??'').trim():text;return out}}
const sheet=document.createElement('style');document.head.appendChild(sheet);let pi=0,ids=0;const pseudo=new Map();
function pseudoClass(name,css){const key=name+'|'+css;if(pseudo.has(key))return pseudo.get(key);const cls='imk-p'+pi++;const declarations=css.split(';').filter(Boolean).map(s=>s.replace(/\s*!important\s*$/,'')+' !important').join(';');sheet.sheet.insertRule('.'+cls+':'+name+'{'+declarations+'}',sheet.sheet.cssRules.length);pseudo.set(key,cls);return cls;}
const inline=new Set('a abbr b bdi bdo br cite code del dfn em i ins kbd mark q s samp small span strike strong sub sup u var wbr'.split(' '));
const never=new Set('script style textarea option title select canvas iframe video audio'.split(' '));
function contentKey(el){const copy=el.cloneNode(true);for(const e of copy.querySelectorAll('*'))for(const a of [...e.attributes])e.removeAttribute(a.name);const str=copy.innerHTML;let hash=5381;for(let i=0;i<str.length;i++)hash=(hash<<5)+hash+str.charCodeAt(i)|0;return str.length+'.'+(hash>>>0).toString(36);}
// Same data? Functions count as equal (handlers are looked up when they fire); anything that is not plain
// data (a ref, a React element, a Blob) only equals itself.
function same(a,b){if(a===b)return true;const t=typeof a;if(t!==typeof b)return false;if(t==='function')return true;if(t!=='object'||a===null||b===null)return a!==a&&b!==b;
 if(Array.isArray(a)){if(!Array.isArray(b)||a.length!==b.length)return false;for(let i=0;i<a.length;i++)if(!same(a[i],b[i]))return false;return true}
 if(Object.getPrototypeOf(a)!==Object.prototype||Object.getPrototypeOf(b)!==Object.prototype||a.$$typeof||b.$$typeof)return false;
 let n=0;for(const k in a){n++;if(!same(a[k],b[k])||(b[k]===undefined&&!(k in b)))return false}for(const _ in b)n--;return n===0}
// One block: `make` runs only when a value it reads changed. st is the memory of the loop row around it.
function block(id,deps,make){const list=[...deps.values()],n=list.length;
 return(env,key,st)=>{const last=st[id];
  if(last&&last.key===key){let i=0;for(;i<n;i++){const v=list[i].get(env);if(!(list[i].strict?v===last.seen[i]:same(last.seen[i],v)))break}if(i===n)return last.out}
  const seen=new Array(n);for(let i=0;i<n;i++)seen[i]=list[i].get(env);
  const out=make(env,key,st);st[id]={key,seen,out};return out}}
function failed(operation,error,ctx){operation.status='failed';operation.finished_at=Date.now();operation.error=window.IMK?.errorSummary(error)||{code:'handler_error',operation:'template-handler',message:'The action failed.'};ctx?.setState?.({panelError:error.message||'Action unavailable.'});ctx?.toast?.(error.message||'Action unavailable.');return null}
// A handler finds its function again in the newest values: the loops around it, row by row, then the path.
function handler(bindingKey,get,loops,env){const idx=env.idx.slice(0,loops.length),root=env.root;
 return(...args)=>{const now={v:root.v,items:[],idx,root};for(let d=0;d<loops.length;d++){const list=loops[d](now);now.items[d]=Array.isArray(list)?list[idx[d]]:undefined}
  const fn=get(now),ctx=root.ctx;if(typeof fn!=='function')return undefined;
  invoked.set(bindingKey,(invoked.get(bindingKey)||0)+1);const operation={sequence:++operationSequence,binding:bindingKey,started_at:Date.now(),status:'running'};operations.push(operation);if(operations.length>100)operations.shift();
  try{const result=fn.apply(ctx,args);if(result&&typeof result.then==='function')return result.then(value=>{operation.status='completed';operation.finished_at=Date.now();return value}).catch(error=>failed(operation,error,ctx));operation.status='completed';operation.finished_at=Date.now();return result}catch(error){return failed(operation,error,ctx)}}}
const calm=()=>typeof matchMedia==='function'&&matchMedia('(prefers-reduced-motion: reduce)').matches;
// <sc-if leave>: what it showed stays for a moment with .imk-leave, so it can slide or fade out (style.css).
class Presence extends React.Component{
 constructor(p){super(p);this.state={kids:p.show?p.kids:null,leaving:false}}
 static getDerivedStateFromProps(p,s){if(p.show)return{kids:p.kids,leaving:false};return s.kids&&!s.leaving?{leaving:true}:null}
 componentDidUpdate(){if(this.state.leaving&&!this.timer)this.timer=setTimeout(()=>{this.timer=null;if(this.state.leaving)this.setState({kids:null,leaving:false})},calm()?0:LEAVE_MS);else if(!this.state.leaving&&this.timer){clearTimeout(this.timer);this.timer=null}}
 componentWillUnmount(){clearTimeout(this.timer)}
 render(){const{kids,leaving}=this.state;if(!kids)return null;return leaving?kids.map(k=>React.isValidElement(k)&&typeof k.type==='string'?React.cloneElement(k,{className:((k.props.className||'')+' imk-leave').trim(),'aria-hidden':true}):k):kids}
}
// compile(node) -> {make(env,key,st), size, deps}: size counts nodes, deps are the values the block reads.
function compile(node,scope,loops){
 if(node.nodeType===3){const raw=node.nodeValue,deps=new Map();if(!raw.includes('{{'))return{make:()=>raw,size:0,deps};
  const parts=raw.split(/{{([\s\S]*?)}}/g).map((p,i)=>{if(!(i%2))return p;const g=getter(p,scope);need(deps,g);return g.get});
  return{size:1,deps,make:(env,key)=>h(F,{key},...parts.map((p,i)=>{if(!(i%2))return p;const v=p(env);if(v==null||typeof v==='boolean')return null;if(Array.isArray(v)||React.isValidElement(v))return h(F,{key:i},v);return h('span',{key:i,className:'sc-interp'},String(v))}))}}
 if(node.nodeType!==1)return null;
 const tag=node.localName,id=ids++,deps=new Map();if(['script','iframe','object','embed'].includes(tag))throw Error('Unsupported executable template element.');
 const take=kids=>{let size=1;for(const k of kids){size+=k.size;for(const[key,d]of k.deps)deps.set(key,d)}return size};
 if(tag==='sc-for'){const listDeps=new Map(),listGet=attr(node.getAttribute('list')||'',scope,listDeps)||(()=>undefined),alias=node.getAttribute('as')||'item',depth=scope.length;
  const inner=[...scope,{alias}],kids=[...node.childNodes].map(k=>compile(k,inner,[...loops,listGet])).filter(Boolean),size=take(kids);
  // Rows depend on their own item (the whole of it) and on whatever they read from outside the loop.
  const rowDeps=new Map([['row',{get:env=>env.items[depth]}]]);for(const[key,d]of deps)if(d.depth<depth||key===depth+'|$index')rowDeps.set(key,d);
  for(const[key,d]of [...deps])if(d.depth>=depth)deps.delete(key);for(const[key,d]of listDeps)deps.set(key,d);
  const row=block('row',rowDeps,(env,key,st)=>h(F,{key},...kids.map((k,j)=>k.make(env,j,st))));
  return{size,deps,make:(env,key,st)=>{const got=listGet(env),list=Array.isArray(got)?got:[],rows=st[id]||(st[id]=[]);if(rows.length>list.length)rows.length=list.length;
   const keepItem=env.items[depth],keepIdx=env.idx[depth],out=new Array(list.length);
   for(let i=0;i<list.length;i++){env.items[depth]=list[i];env.idx[depth]=i;out[i]=row(env,i,rows[i]||(rows[i]={}))}
   env.items[depth]=keepItem;env.idx[depth]=keepIdx;return h(F,{key},...out)}}}
 const kids=[...node.childNodes].map(k=>compile(k,scope,loops)).filter(Boolean);
 if(tag==='sc-if'){const test=attr(node.getAttribute('value')||'',scope,deps)||(()=>node.getAttribute('value')||''),size=take(kids),leave=node.hasAttribute('leave');
  const body=(env,st)=>kids.map((k,i)=>k.make(env,i,st));
  const make=leave?(env,key,st)=>h(Presence,{key,show:!!test(env),kids:test(env)?body(env,st):null})
   :(env,key,st)=>test(env)?h(F,{key},...body(env,st)):null;
  return{size,deps,make:size>2?block(id,deps,make):make}}
 const real=tag==='sc-raw-select'?'select':tag,props=[],classes=[],handlers=[];let keyGet=null;
 for(const a of [...node.attributes]){let name=a.name;if(name==='hint-placeholder-count'||name==='hint-placeholder-val')continue;
  if(name==='anim-key'){keyGet=attr(a.value,scope,deps);continue}
  if(name.startsWith('style-')){classes.push(pseudoClass(name.slice(6),a.value));continue;}if(name.startsWith('sc-camel-'))name=camel(name.slice(9));if(name==='class')name='className';if(name==='for')name='htmlFor';if(name==='dangerouslySetInnerHTML')throw Error('Unsafe template HTML insertion.');
  if(HANDLER.test(name)){bindingDefs.push({templateId:String(id),event:name,binding:a.value});const full=a.value.match(/^\s*{{([\s\S]*?)}}\s*$/);if(!full)continue;const g=getter(full[1],scope);need(deps,g);handlers.push([name,g.get,id+':'+name]);continue}
  if(name==='style'){props.push([name,styleOf(a.value,scope,deps)]);continue}
  if(name==='ref'){const full=a.value.match(/^\s*{{([\s\S]*?)}}\s*$/),g=full&&getter(full[1],scope);if(g){need(deps,g,true);props.push([name,g.get])}continue}
  const get=attr(a.value,scope,deps),fixed=a.value;props.push([name,get||(()=>fixed)]);}
 const onlyInline=node.childNodes.length&&!never.has(real)&&[...node.querySelectorAll('*')].every(e=>inline.has(e.localName));const suffix=onlyInline?'|'+contentKey(node):'';
 const className=classes.join(' '),size=take(kids),tpl=String(id);
 const make=(env,key,st)=>{const out={key:keyGet?key+suffix+'|'+keyGet(env):key+suffix,'data-dc-tpl':tpl};
  for(const[k,get]of props){let v=get(env);if((k==='value'||k==='checked')&&v===undefined)v=k==='checked'?false:'';out[k]=v}
  for(const[k,get,bindingKey]of handlers){const v=get(env);out[k]=typeof v==='function'?handler(bindingKey,get,loops,env):v}
  if(className)out.className=out.className?out.className+' '+className:className;
  return h(real,out,...kids.map((k,i)=>k.make(env,i,st)))};
 return{size,deps,make:size>=BLOCK_NODES||!deps.size?block(id,deps,make):make}}
// Compiled at the first draw, when every feature (ui/ext.js) has put its markup in.
let builders=null;
function ready(){if(builders)return builders;const holder=document.createElement('template'),html=window.IMK_TEMPLATE;holder.innerHTML=window.IMKExt?window.IMKExt.assemble(html):html;return builders=[...holder.content.childNodes].map(n=>compile(n,[],[])).filter(Boolean)}
const memory=new WeakMap();
function render(vals,ctx){let root=ctx&&memory.get(ctx);if(!root){root={v:vals,ctx,st:{}};if(ctx)memory.set(ctx,root)}root.v=vals;
 const env={v:vals,items:[],idx:[],root};return ready().map((f,i)=>f.make(env,i,root.st))}
// What is bound right now is read from the page itself, only when a check asks for it.
function live(){const out=[],on=new Map(),root=document.getElementById('imk-root');if(!root?.querySelectorAll)return out;
 for(const el of root.querySelectorAll('[data-dc-tpl]')){const id=el.getAttribute('data-dc-tpl');if(!on.has(id))on.set(id,el)}
 for(const d of bindingDefs){const el=on.get(d.templateId);if(!el)continue;const key=Object.keys(el).find(k=>k.startsWith('__reactProps$'));out.push({templateId:d.templateId,event:d.event,resolved:typeof (key&&el[key]?.[d.event])==='function'})}
 return out}
window.IMKTemplate={render,get nodeCount(){ready();return ids},operations:()=>operations.map(row=>({...row})),diagnostics:()=>(ready(),{definitions:bindingDefs,live:live(),invoked:[...invoked].map(([binding,count])=>({binding,count}))})};
})();
