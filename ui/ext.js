/* Where a feature plugs into the panel without editing its shared files. Load order: this file, the templates,
   interpreter.js, the editor, then every feature's own file, then logic.js. Everything is registered while the
   scripts load; the template is put together and compiled at the first draw.

   IMKExt.leftTab({key, glyph, label, title, count(c,s), blocks(c,s,k)})        a tab on the left (an existing key replaces it)
   IMKExt.rightTab({key, glyph, label, title, kinds, blocks(c,s,clip,k)})       a tab for the selected clip; kinds: video image text audio
   IMKExt.tool({key, glyph, label, title, side, on(c,s), show(c,s), run(c,s)})  a timeline button, side 'left' (tools) or 'right' (switches)
   IMKExt.key('Ctrl+K', run(c,event), when(c,s))                                a shortcut, before the built-in ones
   IMKExt.vals((c,s,k) => ({...}))                                              values and handlers for your own markup
   IMKExt.part(slot, html)                                                      markup in a slot: header stageBar previewOverlay laneHeader clip belowTimeline submit dialogs
   IMKExt.block(kind, html)                                                     a kind of block for both side panels; k.Bk(kind, {...}) makes one, html reads {{ bk.* }}
   IMKExt.draw({stage, match(clip), run})                                       the preview, see STAGES
   IMKExt.timing({match(clip), length(clip), source(clip,p), rate(clip,p)})     another clock for a clip (ramps, reverse, freeze); p is seconds into the clip
   IMKExt.sound({match(clip), level(clip,p,volume,c), route(actx,node,clip,c)}) loudness and Web Audio nodes of a playing clip
   IMKExt.mixin(Base => class extends Base {...})                               methods and fields for the component

   k holds what the side panels are built from: Bk, TI, seg, S (slider with a typed value), SG (button group), swatch,
   sc, scKind, scM. STAGES, in drawing order; info = {W, H, p, source}:
     source   run({src, sw, sh}, clip, info, c) -> {src, sw, sh}   another picture instead of the clip's frame (crop, keying)
     grade    run(clip, info, c) -> css filter text                 added to the clip's colour filter
     place    run(x, clip, {w, h, W, H, p}, c)                       more transform, right before the picture is drawn
     placed   run(x, clip, info, c)                                  on the clip's own full-size layer, before it is blended in
     overlay  run(x, {t, W, H}, c)                                   above everything */
(()=>{
'use strict';
const E={left:[],right:[],tools:[],keys:[],values:[],parts:{},blocks:[],draws:{source:[],grade:[],place:[],placed:[],overlay:[]},clocks:[],sounds:[],mixins:[]};
const SLOTS=['header','stageBar','previewOverlay','laneHeader','clip','belowTimeline','submit','dialogs'];
const put=(list,row)=>{const i=list.findIndex(x=>x.key===row.key);if(i<0)list.push(row);else list[i]=row};
const all=()=>true;let started=false;
// One feature that fails must not take the panel with it: it is reported once and left out.
const broken=new Set();
function guard(what,fn,fallback){try{return fn()}catch(e){if(!broken.has(what)){broken.add(what);console.error('Island Media Kit '+what+': '+(e?.message||e))}return fallback}}
const combo=e=>[(e.ctrlKey||e.metaKey)&&'Ctrl',e.altKey&&'Alt',e.shiftKey&&'Shift',e.key.length===1?e.key.toUpperCase():e.key].filter(Boolean).join('+');
const clock=c=>{for(const q of E.clocks)if(q.match(c))return q;return null};
window.IMKExt={
 leftTab:t=>put(E.left,t),rightTab:t=>put(E.right,{kinds:['video','image','text','audio'],...t}),tool:t=>put(E.tools,{side:'left',...t}),
 key:(keys,run,when=all)=>E.keys.push({keys,run,when}),vals:fn=>E.values.push(fn),
 part(slot,html){if(!SLOTS.includes(slot))throw Error('Unknown slot '+slot);if(started)throw Error('Markup is registered while the scripts load.');(E.parts[slot]=E.parts[slot]||[]).push(html)},
 block(kind,html){if(started)throw Error('Markup is registered while the scripts load.');E.blocks.push([kind,html])},
 draw:d=>{if(!E.draws[d.stage])throw Error('Unknown drawing stage '+d.stage);E.draws[d.stage].push({match:all,...d})},
 timing:t=>E.clocks.push(t),sound:t=>E.sounds.push({match:all,...t}),mixin:fn=>E.mixins.push(fn),
 // ---- used by the panel itself ----
 lists:E,mixins:E.mixins,
 assemble(html){started=true;const kinds=E.blocks.map(([kind,body])=>'<sc-if value="{{ bk.is_'+kind+' }}">'+body+'</sc-if>').join('');
  return html.replace(/@@IMK_SLOT_(\w+)@@/g,(_,slot)=>slot==='blocks'?kinds:(E.parts[slot]||[]).join(''))},
 values(c,s,k){const out={};for(const fn of E.values)Object.assign(out,guard('values',()=>fn(c,s,k),null)||{});return out},
 pressed(c,e){const now=combo(e);for(const q of E.keys)if((q.keys===now||Array.isArray(q.keys)&&q.keys.includes(now))&&q.when(c,c.state)){e.preventDefault();guard('shortcut '+now,()=>q.run(c,e));return true}return false},
 has:(stage,clip)=>E.draws[stage].some(d=>d.match(clip)),
 paint(stage,clip,...args){for(const d of E.draws[stage])if(d.match(clip))guard('drawing '+stage,()=>d.run(...args))},
 source(frame,clip,info,c){for(const d of E.draws.source)if(d.match(clip))frame=guard('drawing source',()=>d.run(frame,clip,info,c),frame)||frame;return frame},
 grade(clip,info,c){let out='';for(const d of E.draws.grade)if(d.match(clip))out+=' '+(guard('drawing grade',()=>d.run(clip,info,c),'')||'');return out},
 guard,
 length(c){const q=clock(c);return q?q.length(c):(c.out-c.in)/c.speed},
 at(c,p){const q=clock(c);return q?q.source(c,p):c.in+p*c.speed},
 rate(c,p){const q=clock(c);return q?q.rate(c,p):c.speed},
 level(c,p,v,panel){for(const q of E.sounds)if(q.level&&q.match(c))v=guard('sound level',()=>q.level(c,p,v,panel),v);return v},
 route(actx,node,c,panel){for(const q of E.sounds)if(q.route&&q.match(c))node=guard('sound route',()=>q.route(actx,node,c,panel),node)||node;return node}
};
})();
