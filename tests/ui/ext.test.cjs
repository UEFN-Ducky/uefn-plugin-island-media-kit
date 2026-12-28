// ui/ext.js: a feature adds tabs, tools, keys, markup and drawing without touching a shared file, and one that fails is left out.
const assert=require('assert'),panel=require('./panel-code.cjs');
const make=()=>{const w={};new Function('window','console',require('fs').readFileSync(__dirname+'/../../ui/ext.js','utf8'))(w,{error:m=>errors.push(m)});return w.IMKExt},errors=[];
const E=make();
E.leftTab({key:'demo',label:'Demo',blocks:()=>[]});E.leftTab({key:'demo',label:'Demo 2',blocks:()=>[]});assert.equal(E.lists.left.length,1);assert.equal(E.lists.left[0].label,'Demo 2');
E.part('dialogs','<b>one</b>');E.part('dialogs','<i>two</i>');E.block('curve','<u>{{ bk.curve }}</u>');assert.throws(()=>E.part('nowhere',''));
assert.equal(E.assemble('<div>@@IMK_SLOT_dialogs@@@@IMK_SLOT_header@@|@@IMK_SLOT_blocks@@</div>'),'<div><b>one</b><i>two</i>|<sc-if value="{{ bk.is_curve }}"><u>{{ bk.curve }}</u></sc-if></div>');
assert.throws(()=>E.part('dialogs','late'),/while the scripts load/);
// Time: the plain clock, then a feature's own.
const c={id:'a',in:2,out:6,start:0,speed:2};assert.equal(E.length(c),2);assert.equal(E.at(c,1),4);assert.equal(E.rate(c,1),2);
E.timing({match:q=>q.rev,length:q=>q.out-q.in,source:(q,p)=>q.out-p,rate:()=>-1});const r={...c,rev:true};assert.equal(E.length(r),4);assert.equal(E.at(r,1),5);assert.equal(E.at(c,1),4);
// Drawing: only what matches, in order; a failing one is reported once and skipped.
E.draw({stage:'source',match:q=>q.crop,run:f=>({...f,sw:f.sw/2})});assert.equal(E.source({src:1,sw:10,sh:5},{crop:1},{}).sw,5);assert.equal(E.source({src:1,sw:10,sh:5},{},{}).sw,10);
E.draw({stage:'placed',run:()=>{throw Error('boom')}});let drawn=0;E.draw({stage:'placed',run:()=>drawn++});E.paint('placed',{},null);E.paint('placed',{},null);assert.equal(drawn,2);assert.equal(errors.length,1);
// Keys come before the built-in ones only while they apply.
let hit=0;E.key('Ctrl+K',()=>hit++,(x,s)=>s.on);const ev={key:'k',ctrlKey:true,preventDefault(){}};assert.equal(E.pressed({state:{on:false}},ev),false);assert.equal(E.pressed({state:{on:true}},ev),true);assert.equal(hit,1);
// What counts as an edit of a gameplay take; tests/render/test_epic_rules.py holds the lists to the backend's.
const edited=new Function('window',require('fs').readFileSync(__dirname+'/../../ui/editor/model.js','utf8')+';return retouched')({IMKExt:E}),take={id:'a',in:0,out:20,start:0,speed:1};
for(const p of [{},{volume:.5,fit:'cover',gainDb:-3,group:'g',transDir:'left',ax:.2,sx:1,masks:[],anim:[],tracked:{items:[{}]}},{fx:[{id:'glow',on:false}]},{key:{kind:'chroma',on:false}}])assert.equal(edited({...take,...p}),false,JSON.stringify(p));
for(const p of [{speed:2},{flip:true},{transOut:'cross'},{anim:[{t:0}]},{fx:[{id:'glow'}]},{masks:[{}]},{key:{kind:'chroma'}},{tracked:{zoom:{}}},{rev:true},{ramp:[{t:0,v:2}]},{crop:{l:.1}},{corners:[[0,0]]},{sy:.9},{skx:5},{layout:{kind:'split'}}])assert.equal(edited({...take,...p}),true,JSON.stringify(p));
// The page loads every script it names, and no slot or part is left in the markup.
const html=panel.template();assert.ok(!/@@IMK_PART_/.test(html));for(const slot of ['header','stageBar','previewOverlay','laneHeader','clip','belowTimeline','submit','dialogs','blocks'])assert.ok(html.includes('@@IMK_SLOT_'+slot+'@@'),'no slot '+slot);
console.log('PASS ui/ext.js: tabs, slots, blocks, clocks, drawing stages and keys; a failing feature is left out; what makes a take edited');
