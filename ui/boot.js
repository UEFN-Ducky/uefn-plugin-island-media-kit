/* Boot evidence is separate from rendered-panel evidence. */
(()=>{
'use strict';
const pending=new Map(),channel='uefn-plugin-ui',errors=[];
let phase='boot',transport='pending';
function uuid(){if(globalThis.crypto?.randomUUID)return crypto.randomUUID();const bytes=new Uint8Array(16);if(globalThis.crypto?.getRandomValues)crypto.getRandomValues(bytes);else for(let i=0;i<16;i++)bytes[i]=Math.floor(Math.random()*256);return Array.from(bytes,n=>n.toString(16).padStart(2,'0')).join('')}
const instance=uuid(),key='qa.boot.last';
function host(method,params={}){const id=uuid();return new Promise((resolve,reject)=>{const timer=setTimeout(()=>{pending.delete(id);reject(Error('Panel bridge timed out.'))},10000);pending.set(id,{resolve,reject,timer});parent.postMessage({channel,id,method,params},'*')})}
// Applied here too, not only by the shared kit script: a panel whose kit didn't load had no colours or fonts at all.
function theme(vars){if(!vars||typeof vars!=='object')return;for(const [key,value]of Object.entries(vars))if(typeof value==='string')document.documentElement.style.setProperty('--'+key.replace(/^--/,''),value)}
window.addEventListener('message',e=>{if(e.source&&e.source!==parent||e.data?.channel!==channel)return;const d=e.data;if(d.event?.type==='appearance_theme')theme(d.event.vars);const p=pending.get(d.id);if(!p)return;clearTimeout(p.timer);pending.delete(d.id);d.ok?p.resolve(d.result):p.reject(Error('Panel bridge rejected the request.'))});
function status(message){const el=document.getElementById('imk-boot-status');if(el){el.hidden=!message;el.textContent=message||''}}
async function publish(){try{const result=await host('data.put',{key,value:{schema_version:1,panel_instance:instance,phase,observed_at:Date.now(),document_ready:document.readyState,secure_context:!!globalThis.isSecureContext,crypto_digest:!!globalThis.crypto?.subtle,dependencies:{react:!!window.React,react_dom:!!window.ReactDOM,template:!!window.IMK_TEMPLATE,interpreter:!!window.IMKTemplate,bridge:!!window.IMK,diagnostics:!!window.IMKDiagnostics,component:!!window.IMKComponent},errors:errors.slice(-10),coverage_claim:'Boot lifecycle only; this is not rendered UI or interaction acceptance.'}});if(result?.ok===false)throw Error('Storage rejected');transport='ok'}catch(e){transport='failed'}}  // QA evidence only: a failed write never alarms the person
// One record per PC, written when the panel stands (or fails): four writes of a new record at every load slowed the first open.
window.IMKBoot={uuid,instance,mark(value){const first=phase!==value;phase=value;if(first&&value==='react-mounted')publish()},failure(kind,line){errors.push({kind,line:line||null});publish();status('The panel could not complete this operation. See plugin diagnostics.')} ,transport:()=>transport,status};
window.addEventListener('error',e=>IMKBoot.failure(e.target?.localName==='script'?'script-load':'uncaught',e.lineno),true);
window.addEventListener('unhandledrejection',()=>IMKBoot.failure('promise'));
window.addEventListener('DOMContentLoaded',()=>{if(phase==='boot'){phase='dom-ready-without-mount';publish()}});
host('theme.get').then(r=>theme(r?.vars)).catch(()=>{});
})();
