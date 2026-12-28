// ui/versions.js: versions of a video beside each other on one clock, what follows and what is locked, safe areas.
const fs=require('fs'),path=require('path'),vm=require('vm'),assert=require('assert');
const ui=f=>fs.readFileSync(path.join(__dirname,'..','..','ui',f),'utf8');
let now=0,frames=[];const made=[],players=[];
class Panel{ // the part of the component a drawing worker uses
 constructor(){this.state={};this.pool={};this.imgs={};this.canvasRef={current:null};this.drawn=[];this.synced=[];made.push(this)}
 sync(t,playing){this.synced.push([t,playing]);for(const c of this.state.clips)if(c.mediaId){const e=this.el(c,{id:c.mediaId,url:'u'});e._active=t>=c.start&&t<c.start+(c.out-c.in);e._near=true;e.muted=false}}
 el(c,m){return this.pool[c.id]=players[players.push({_url:m.url,readyState:4,muted:false,pause(){this.stopped=true},addEventListener(){},removeAttribute(){this.gone=true},load(){}})-1]}
 draw(t){this.drawn.push(t)}
 dropPlayer(id){delete this.pool[id]}
}
const ctx={window:{},React:{createRef:()=>({current:null})},document:{},performance:{now:()=>now},requestAnimationFrame:f=>frames.push(f),cancelAnimationFrame(){frames=[]},console,Math,JSON,IMKComponent:Panel};
ctx.window.React=ctx.React;vm.createContext(ctx);
vm.runInContext(ui('ext.js')+'\n;'+ui('editor/model.js')+'\n;'+ui('versions-template.js')+'\n;'+ui('versions.js'),ctx);
const V=ctx.window.IMKVersions,X=ctx.window.IMKExt,plain=v=>JSON.parse(JSON.stringify(v));

const clip=(id,o={})=>({id,mediaId:'m',track:'V1',start:0,in:0,out:4,speed:1,fit:'contain',x:0,y:0,scale:1,volume:1,...o});
const main={id:'s1',name:'Trailer 1',aspect:'16:9',vMode:'trailer',lanes:[{id:'V1'}],clips:[clip('a'),clip('b',{start:4}),clip('t',{mediaId:undefined,kind:'text',text:'GO',start:1})]};
function app(seqs=[main]){const keys=[];const Base=class{state={pid:'p',tab:'video',seqs,seqCur:'s1',media:[{id:'m'}],t:0};tNow=0;onKey=e=>keys.push(e.key);
 setState(u,done){this.state={...this.state,...(typeof u==='function'?u(this.state):u)};done?.()}
 md(id){return this.state.media.find(m=>m.id===id)}
 seqList(){return this.state.seqs.map(q=>q.id===this.state.seqCur?{...q}:q)} // the open one is a fresh copy every time, as in the panel
 pause(){} switchSeq(id){this.state.seqCur=id} seek(t){this.tNow=t}};
 const c=new(X.mixins.reduce((B,m)=>m(B),Base))();c.keys=keys;return c}
const step=ms=>{now+=ms;const f=frames;frames=[];f.forEach(x=>x())};
const vals=c=>X.values(c,c.state,{});
const press=(c,key,o={})=>c.onKey({key,preventDefault(){},target:{tagName:'BODY'},...o});

// A new format: the main video, filling its frame; that crop is its own from the start and the main video is untouched.
{const c=app();for(const f of ['4:5','9:16','1:1'])V.add(c,f);const all=V.family(c);
 assert.deepEqual(plain(all.map(q=>q.aspect)),['16:9','9:16','1:1','4:5']);assert.equal(c.state.seqCur,'s1');assert.equal(c.state.seqs[0].clips,main.clips);assert.equal(main.version,undefined);
 const tall=all[1];{const{base,...v}=plain(tall.version);assert.deepEqual(v,{of:'s1',states:{crop:'override'}});assert.deepEqual(Object.keys(base),['a','b','t','lane:V1','video'])}assert.equal(tall.clips[0].fit,'cover');assert.equal(tall.clips[2].fit,'contain');assert.equal(tall.clips[0].id,'a');
 // From inside a version it is the same family.
 c.state.seqCur=tall.id;assert.equal(V.family(c)[0].id,'s1');
 // A version whose main video was deleted stands on its own.
 c.state.seqs=c.state.seqs.slice(1);assert.deepEqual(plain(V.family(c).map(q=>q.id)),[tall.id])}

// What differs from the main video, per part.
{const q=V.make(main,'9:16');assert.equal(V.differs(main,q,'crop'),2);for(const p of ['cuts','titles','captions','sound','look'])assert.equal(V.differs(main,q,p),0,p);
 const e={...q,captions:{tracks:[1]},clips:[{...q.clips[0],out:3,volume:.5},{...q.clips[2],text:'NOW'},clip('new')]};
 assert.equal(V.differs(main,e,'cuts'),3);assert.equal(V.differs(main,e,'sound'),1);assert.equal(V.differs(main,e,'titles'),1);assert.equal(V.differs(main,e,'captions'),1)}

// The same moment of a clip has one player for all of them; another cut or an own playhead has its own.
{const c=app();for(const f of ['9:16','1:1','4:5'])V.add(c,f);made.length=players.length=0;V.open(c);vals(c).vrCards.forEach(k=>{k.ref.current={}});step(16);
 assert.equal(players.length,2);assert.ok(made.every(w=>w.pool.a===players[0]));assert.equal(players[0].muted,false);
 const[,x,y]=c.state.seqs;c.state.seqs=c.state.seqs.map(q=>q===x?{...q,clips:q.clips.map(k=>k.id==='a'?{...k,in:1}:k)}:q);step(16);assert.equal(players.length,3);assert.notEqual(made[1].pool.a,players[0]);assert.equal(made[1].pool.b,players[1]);assert.equal(made[1].pool.a.muted,true);assert.equal(players[0].muted,false);
 V.unhook(c,y.id);V.shift(c,y.id,2);step(16);assert.equal(players.length,5);assert.equal(players[0].gone,undefined);V.unhook(c,y.id);step(16);assert.equal(made[2].pool.a,players[0]);assert.equal(players[3].gone,true,'one nobody uses is let go');
 V.close(c);assert.ok(players.every(e=>e.gone))}

// Four formats play together, here each with its own cut: one clock, one sound, and all wait for the slowest.
{const c=app();for(const f of ['9:16','1:1','4:5'])V.add(c,f);c.state.seqs=c.state.seqs.map((q,i)=>i?{...q,clips:q.clips.map(k=>k.id==='a'?{...k,in:i/10,out:4+i/10}:k)}:q);made.length=0;V.open(c);const v=vals(c);assert.equal(v.vrOpen,true);assert.equal(v.vrCards.length,4);assert.deepEqual(plain(v.vrCards.map(k=>[k.isMain,k.parts.length])),[[true,0],[false,6],[false,6],[false,6]]);v.vrCards.forEach(k=>{k.ref.current={}});
 step(16);assert.equal(made.length,4);made.forEach(w=>assert.equal(w.drawn.length,1));
 step(16);made.forEach(w=>assert.equal(w.drawn.length,1,'paused and unchanged: nothing is drawn again'));
 press(c,' ');assert.equal(c.state.vrPlay,true);step(16);step(50);step(50);
 const at=made.map(w=>w.drawn.at(-1));assert.ok(at[0]>.09&&at.every(t=>t===at[0]),String(at));
 assert.deepEqual(made.map(w=>w.pool.a.muted),[false,true,true,true]);
 const n=made[2].drawn.length;made.forEach(w=>{w.pool.a.stopped=false});made[2].pool.a.readyState=1;step(50);step(50);assert.equal(made[2].drawn.length,n,'no empty picture meanwhile');assert.deepEqual(made.map(w=>w.pool.a.stopped),[true,true,true,true]);assert.ok(made.every(w=>w.drawn.at(-1)===at[0]),'the clock waits for the slow one');
 Object.assign(made[0].pool.a,{paused:true,currentTime:at[0]+.1,play(){this.went=true;return Promise.resolve()}});made[2].pool.a.readyState=4;step(50);assert.equal(made[0].pool.a.went,true,'nearly in place: it goes on without a jump');step(50);assert.ok(made.every(w=>w.drawn.at(-1)>at[0]));
 made[1].pool.a.readyState=1;step(50);const held=made[0].drawn.at(-1);for(let i=0;i<32;i++)step(50);assert.ok(made[0].drawn.at(-1)>held,'but not for ever');made[1].pool.a.readyState=4;
 // Another one is heard.
 vals(c).vrCards[1].onHear();step(16);assert.deepEqual(made.map(w=>w.pool.a.muted),[true,false,true,true]);
 // The end stops all of them.
 V.seek(c,7.99);step(16);step(50);assert.equal(c.state.vrPlay,false);assert.equal(c.state.vrT,8);
 // One on its own time keeps its distance; back together it is where the others are.
 V.seek(c,1);const id=vals(c).vrCards[3].key;V.unhook(c,id);V.shift(c,id,3);step(16);assert.equal(made[3].drawn.at(-1),3);V.seek(c,2);step(16);assert.equal(made[3].drawn.at(-1),4);assert.equal(made[0].drawn.at(-1),2);
 V.unhook(c,id);step(16);assert.equal(made[3].drawn.at(-1),2);
 // A hidden one lets its players go; the last one on show stays.
 vals(c).vrStrip[2].onClick();step(16);assert.equal(vals(c).vrCards.length,3);assert.equal(Object.keys(made[2].pool).length,0);
 for(const i of [0,1])vals(c).vrStrip[i].onClick();vals(c).vrStrip[3].onClick();assert.equal(vals(c).vrCards.length,1);
 // Its keys are the only ones, except undo; closing lets everything go and gives them back.
 press(c,'Delete');assert.deepEqual(c.keys,[]);press(c,'z',{ctrlKey:true});assert.deepEqual(c.keys,['z']);
 press(c,'Escape');assert.equal(vals(c).vrOpen,false);assert.equal(c.vrPlayers,null);assert.ok(made.every(w=>!Object.keys(w.pool).length));press(c,'Delete');assert.deepEqual(c.keys,['z','Delete'])}

// An edit made while it is open is drawn; opening one in the editor keeps the moment.
{const c=app();V.add(c,'9:16');made.length=0;V.open(c);vals(c).vrCards.forEach(k=>{k.ref.current={}});step(16);const n=made[1].drawn.length,q=c.state.seqs[1];
 c.state.seqs=[main,{...q,clips:q.clips.slice(0,1)}];step(16);assert.equal(made[1].drawn.length,n+1);assert.equal(made[1].state.clips.length,1);
 V.seek(c,2.5);vals(c).vrCards[1].onEdit();assert.equal(c.state.seqCur,q.id);assert.equal(c.tNow,2.5);assert.equal(c.vrPlayers,null)}

// Follow, own, locked and back; "follow" is not stored.
{const c=app();V.add(c,'9:16');V.open(c);const part=()=>vals(c).vrCards[1].parts.find(p=>p.key==='titles'),states=()=>plain(c.state.seqs[1].version.states||null);
 assert.equal(part().icon,'↳');part().onClick();assert.deepEqual(states(),{crop:'override',titles:'override'});part().onClick();assert.equal(part().icon,'🔒');assert.match(part().title,/locked/);part().onClick();assert.deepEqual(states(),{crop:'override'});
 V.setState(c,c.state.seqs[1].id,'crop','follow');assert.equal(c.state.seqs[1].version.states,undefined);assert.equal(vals(c).vrCards[0].parts.length,0);V.close(c)}

// Safe areas: only where the app shows that format, always inside the frame.
{assert.equal(V.zones('tiktok','9:16',9/16).length,3);assert.equal(V.zones('tiktok','16:9',16/9).length,0);assert.equal(V.zones('off','9:16',9/16).length,0);
 for(const feed of ['shorts','reels','tiktok','player','grid','title'])for(const[a,r]of [['16:9',16/9],['9:16',9/16],['1:1',1],['4:5',.8]])for(const[,x,y,w,h]of V.zones(feed,a,r))assert.ok(x>=0&&y>=0&&w>0&&h>0&&x+w<=1+1e-9&&y+h<=1+1e-9,feed+a);
 const cut=V.zones('grid','9:16',9/16);assert.ok(Math.abs(cut[0][4]-.125)<1e-9,'a 3:4 grid hides an eighth above and below a tall video');
 const c=app();V.add(c,'9:16');V.open(c);vals(c).vrFeeds.find(f=>f.label==='Reels').onClick();const v=vals(c);assert.equal(v.vrCards[0].zones.length,0);assert.equal(v.vrCards[1].zones.length,3);assert.match(v.vrFeedNote,/Estimated/);V.close(c)}

// The same number as backend/versions/test_versions.py: both sides must agree what changed.
assert.equal(V.fingerprint({b:[1,.5,-2.25],a:'Ü',c:null,d:{on:true}}),'39ae8789');

// Another project or tab closes it; a project without versions pays for nothing.
{const c=app();V.open(c);step(16);c.state.pid='other';step(16);assert.equal(c.vrPlayers,null);assert.equal(vals(c).vrOpen,false);const v=vals(app());assert.equal(v.vrCards,undefined);assert.equal(v.vrMany,false)}

// Marking what stays in: a drag on the main video becomes a box of the source, a second one at another moment a key.
{const c=app();c.state.media=[{id:'m',kind:'video',w:1920,h:1080}];c.toast=()=>{};c.state.clips=main.clips;V.add(c,'9:16');V.open(c);V.seek(c,1);const list=c.seqList;c.seqList=()=>list.call(c).map(q=>q.id==='s1'?{...q,clips:c.state.clips}:q);
 V.mark(c,[.1,.2,.3,.4]);let row=c.state.clips[0].keep[0];assert.equal(row.name,'Box 1');assert.equal(row.hard,true);assert.deepEqual(plain(row.keys),[{t:1,box:[.1,.2,.3,.4]}]);
 V.seek(c,3);V.mark(c,[.5,.2,.3,.4]);row=c.state.clips[0].keep[0];assert.equal(row.keys.length,2);assert.ok(Math.abs(V.boxAt(row,2)[0]-.3)<1e-9);
 // A zoomed clip: the box is where the source is, not where the frame is.
 c.state.clips=c.state.clips.map(k=>k.id==='a'?{...k,scale:2,keep:undefined}:k);c.state.vrBox=null;V.mark(c,[0,0,.5,.5]);assert.deepEqual(plain(c.state.clips[0].keep[0].keys[0].box),[.25,.25,.25,.25]);
 V.unmark(c,'Box 1');assert.equal('keep' in c.state.clips[0],false);V.close(c)}

// A layout is drawn pane by pane.
{const calls=[];ctx.document.createElement=()=>({getContext:()=>({clearRect(){},drawImage:(...a)=>calls.push(a)})});
 const f=X.source({src:'film',sw:1920,sh:1080},{layout:{kind:'split',ground:false,panes:[{src:[.5,0,.5,.5],dst:[0,0,1,.3]},{src:[0,0,.5,1],dst:[0,.3,1,.7]}]}},{W:720,H:1280},{});
 assert.equal(f.sw,720);assert.equal(f.sh,1280);assert.deepEqual(calls[0],['film',960,0,960,540,0,0,720,384]);assert.equal(calls.length,2)}

// The markup reads only values that exist.
{const c=app();V.add(c,'9:16');V.open(c);c.state.vrUp={items:[{format:'9:16',changes:1,conflicts:1,own:0,rows:[{kind:'conflict',part:'look',name:'car'}]}],revision:3};const v=vals(c),html=X.assemble('@@IMK_SLOT_stageBar@@@@IMK_SLOT_dialogs@@'),rows={v:{...v.vrCards[1],...v.vrStrip[0]},a:v.vrAdd[0],o:v.vrFeeds[0],p:v.vrCards[1].parts[0],b:{l:'',t:'',w:'',h:'',color:'',name:''},k:{bg:'',name:'',title:'',onPick:1,onDrop:1},u:v.vrUpRows[0],l:v.vrUpRows[0].lines[0],z:{label:'',l:'',t:'',w:'',h:''}};
 for(const[,p]of html.matchAll(/{{ ([\w.]+) }}/g)){const[a,b]=p.split('.');assert.ok(b?b in rows[a]:a in v,'no value for '+p)}V.close(c)}
// Update: saved first, looked up, conflicts decided, then taken for the versions on show at that revision.
(async()=>{const c=app();for(const f of ['9:16','1:1'])V.add(c,f);V.open(c);const calls=[],said=[];c.save=async()=>{calls.push('save');return true};c.toast=m=>said.push(m);
 const items=[{format:'9:16',changes:2,conflicts:1,own:0,rows:[{kind:'update',part:'cuts',name:'car'},{kind:'conflict',part:'look',name:'map',why:'Changed in the main video and here'}]}];
 ctx.IMK={rpc:async(m,p)=>{calls.push([m,p]);return{ok:true,revision:7,items}},projects:{refresh:async()=>calls.push('refresh')}};
 vals(c).vrStrip[2].onClick();await V.look(c);let v=vals(c);assert.equal(calls[0],'save');assert.equal(calls[1][0],'imk_version_preview');assert.deepEqual(plain(calls[1][1].version_ids),[c.state.seqs[1].id]);
 assert.equal(v.vrUpTitle,'2 changes to bring over · 1 to decide');assert.equal(v.vrUpRows[0].lines[0].name,'map','what has to be decided is on top');assert.equal(v.vrCanUp,false);
 v.vrUpChoices[1].onClick();await V.take(c);const p=calls.find(x=>x[0]==='imk_version_apply')[1];assert.equal(p.resolve,'main');assert.equal(p.expected_revision,7);assert.equal(calls.at(-1),'refresh');assert.equal(c.state.vrUp,null);assert.match(said[0],/2 changes/);
 ctx.IMK.rpc=async()=>({ok:false,error:'The project changed.'});await V.look(c);v=vals(c);assert.equal(v.vrUpError,'The project changed.');assert.equal(v.vrUpBusy,false);
 // Framing: every version on show in turn, each at the revision the one before made; what still leaves the picture is said.
 vals(c).vrStrip[2].onClick();calls.length=0;let rev=10;ctx.IMK.rpc=async(m,p)=>{calls.push([m,p.version_id,p.expected_revision]);return m==='imk_versions_get'?{revision:rev}:{ok:true,revision:++rev,items:[{layout:'split',name:'car',problems:[]},{layout:'crop',name:'map',problems:[{name:'Box 1'}]}]}};
 await V.frame(c);assert.deepEqual(calls.filter(x=>x[0]==='imk_version_reframe').map(x=>x[2]),[10,11]);v=vals(c);assert.equal(v.vrCards[1].said,'1 × two parts, 1 × crop');assert.equal(v.vrCards[1].bad,'Box 1 leaves the picture in map');assert.equal(v.vrFraming,false);V.close(c)
console.log('PASS versions: four formats on one clock, own playheads, follow and lock per part, differences, safe areas, keys kept inside, updates from the main video');
})().catch(e=>{console.error(e);process.exit(1)});
