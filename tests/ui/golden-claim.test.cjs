const fs=require('fs'),vm=require('vm'),assert=require('assert');
const source=fs.readFileSync(__dirname+'/../../ui/golden.js','utf8');
async function scenario(code, shaped=true){
 let tick, id='old', claims=0, toasts=[];
 const context={window:{addEventListener(){}},setInterval(fn){tick=fn;return 1},clearInterval(){},setTimeout,clearTimeout,IMK:{
 origin:'panel',host:async()=>({value:{id}}),
 rpc:async()=>{claims++;const e=Error('claim '+code);e.result=shaped?{ok:false,claimed:false,code}:undefined;throw e},
 errorSummary:e=>({message:e.message})
 }};
 vm.runInNewContext(source,context);context.window.IMKGolden.attach({toast:s=>toasts.push(s)});
 await new Promise(r=>setImmediate(r));await tick();await tick();
 if(shaped&&['terminal','expired','cancelled','not_current'].includes(code)){assert.equal(claims,1);assert.equal(toasts.length,0);id='fresh';await tick();assert.equal(claims,2)}
 else {assert.equal(claims,3);assert.equal(toasts.length,3)}
}
(async()=>{for(const c of ['terminal','expired','cancelled','not_current','scope_read_only','invalid_arguments'])await scenario(c);await scenario('terminal',false);console.log('PASS terminal lifecycle consumed once, fresh requests serviced, real faults preserved')})().catch(e=>{console.error(e);process.exitCode=1});
