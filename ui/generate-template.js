/* Markup of the Generate tab (generate.js): the shot view (settings, price, takes) and the storyboard view. */
(()=>{
'use strict';
const field='width:100%;box-sizing:border-box;background:var(--input-bg);border:1px solid var(--border);border-radius:4px;color:var(--fg);font:inherit;font-size:12px;padding:8px 10px;outline:none';
const small='border:1px solid var(--border-subtle);border-radius:4px;background:var(--btn-bg);color:var(--fg);font:inherit;font-size:11px;font-weight:600;padding:6px 9px;cursor:pointer;white-space:nowrap';
const main='border:0;border-radius:4px;background:var(--accent);color:var(--fg-inverse);font:inherit;font-size:12px;font-weight:700;padding:9px 12px;cursor:pointer';
const note='font-size:11px;color:var(--muted);line-height:1.5;text-wrap:pretty';
const name='font-size:12px;font-weight:600;color:var(--fg)';
const label='display:flex;flex-direction:column;gap:5px;font-size:11px;color:var(--fg-dim)';
const box='display:flex;flex-direction:column;gap:10px;padding:12px;border-radius:6px;background:var(--sidebar);border:1px solid var(--border-subtle)';
const seg=list=>`<div style="display:flex;gap:4px"><sc-for list="{{ ${list} }}" as="o" hint-placeholder-count="2"><button sc-camel-on-click="{{ o.onClick }}" style="flex:1;border:0;cursor:pointer;font:inherit;font-size:11px;font-weight:600;padding:7px 4px;border-radius:3px;background:{{ o.bg }};color:{{ o.fg }}">{{ o.label }}</button></sc-for></div>`;
const pick=(value,change,opts,title)=>`<sc-raw-select value="{{ ${value} }}" sc-camel-on-change="{{ ${change} }}" title="${title}" aria-label="${title}" style="${field};cursor:pointer"><sc-for list="{{ ${opts} }}" as="op" hint-placeholder-count="0"><option value="{{ op.v }}">{{ op.label }}</option></sc-for></sc-raw-select>`;
const picture=(it,ratio)=>`<div style="position:relative;aspect-ratio:${ratio};border-radius:4px;overflow:hidden;background:var(--bg-hover);display:grid;place-items:center"><sc-if value="{{ ${it}.hasPic }}"><div style="position:absolute;inset:0;background-image:{{ ${it}.pic }};background-size:cover;background-position:center"></div></sc-if><sc-if value="{{ ${it}.noPic }}"><span style="font-size:11px;color:var(--muted)">No picture</span></sc-if></div>`;

const shot=`<div style="display:flex;flex-direction:column;gap:14px">
  <sc-if value="{{ bk.gnNoShot }}"><span style="${note}">Click a clip on the timeline to make that shot again. The shot you have now always stays.</span></sc-if>
  <sc-if value="{{ bk.gnHasShot }}"><div style="display:flex;flex-direction:column;gap:14px">
    <div style="display:flex;align-items:baseline;gap:8px"><span style="${name};min-width:0;overflow:hidden;text-overflow:ellipsis;white-space:nowrap">{{ bk.gnShotName }}</span><span style="margin-left:auto;font-family:var(--font-mono);font-size:11px;color:var(--muted)">{{ bk.gnShotLength }}</span></div>
    <sc-if value="{{ bk.gnAskKind }}">${seg('bk.gnKinds')}</sc-if>
    <sc-if value="{{ bk.gnNoMaker }}"><span style="${note}">{{ bk.gnNoMakerText }}</span></sc-if>
    <sc-if value="{{ bk.gnHasMaker }}"><div style="display:flex;flex-direction:column;gap:10px">
      ${pick('bk.gnMakerId','bk.gnOnMaker','bk.gnMakerOpts','Maker')}
      <sc-if value="{{ bk.gnHasModels }}">${pick('bk.gnModel','bk.gnOnModel','bk.gnModelOpts','Model')}</sc-if>
      <sc-if value="{{ bk.gnHasLengths }}">${pick('bk.gnSeconds','bk.gnOnSeconds','bk.gnLengthOpts','Length')}</sc-if>
      <label style="${label}">What the shot shows<textarea value="{{ bk.gnPromptText }}" sc-camel-on-change="{{ bk.gnOnPrompt }}" rows="3" placeholder="A duck lands on the roof, camera low" style="${field};resize:vertical;line-height:1.45" style-focus="border-color:var(--accent)"></textarea></label>
      <sc-if value="{{ bk.gnCanFirst }}"><label style="display:flex;align-items:center;gap:8px;font-size:12px;color:var(--fg);cursor:pointer"><input type="checkbox" checked="{{ bk.gnFirst }}" sc-camel-on-change="{{ bk.gnOnFirst }}" style="accent-color:var(--accent)">Start from this shot's first picture</label></sc-if>
      <label style="${label}">What stays the same<input value="{{ bk.gnKeep }}" sc-camel-on-change="{{ bk.gnOnKeep }}" placeholder="yellow duck, evening light" style="${field}" style-focus="border-color:var(--accent)"></label>
      <label style="${label}">Costs at most<input value="{{ bk.gnCeiling }}" sc-camel-on-change="{{ bk.gnOnCeiling }}" inputmode="decimal" placeholder="the shown price" style="${field}" style-focus="border-color:var(--accent)"></label>
      <sc-if value="{{ bk.gnNoQuote }}"><button sc-camel-on-click="{{ bk.gnAsk }}" disabled="{{ bk.gnCantAsk }}" style="${main}">{{ bk.gnAskLabel }}</button></sc-if>
    </div></sc-if>
    <sc-if value="{{ bk.gnHasQuote }}" leave=""><div data-anim="swap" role="status" style="${box}">
      <div style="display:flex;align-items:baseline;gap:8px;flex-wrap:wrap"><span style="font-size:17px;font-weight:700;color:var(--fg)">{{ bk.gnPrice }}</span><span style="font-size:11px;color:var(--fg-dim)">{{ bk.gnQuoteBy }}</span></div>
      <div style="display:flex;flex-direction:column;gap:4px"><sc-for list="{{ bk.gnQuoteRows }}" as="r" hint-placeholder-count="0"><div style="display:flex;gap:10px;font-size:11px;line-height:1.45"><span style="flex:0 0 84px;color:var(--muted)">{{ r.k }}</span><span style="min-width:0;color:var(--fg);overflow-wrap:anywhere">{{ r.v }}</span></div></sc-for></div>
      <sc-if value="{{ bk.gnHasQuoteNote }}"><span style="${note}">{{ bk.gnQuoteNote }}</span></sc-if>
      <sc-if value="{{ bk.gnHasTwin }}"><div style="display:flex;gap:6px;flex-wrap:wrap"><button sc-camel-on-click="{{ bk.gnCheck }}" disabled="{{ bk.gnMakeBusy }}" style="${small}">Check the first one</button><button sc-camel-on-click="{{ bk.gnAgain }}" disabled="{{ bk.gnMakeBusy }}" style="${small};color:var(--red)">{{ bk.gnAgainLabel }}</button></div></sc-if>
      <div style="display:flex;gap:6px"><sc-if value="{{ bk.gnCanMake }}"><button sc-camel-on-click="{{ bk.gnMake }}" disabled="{{ bk.gnMakeBusy }}" style="${main};flex:1">{{ bk.gnMakeLabel }}</button></sc-if><button sc-camel-on-click="{{ bk.gnDropQuote }}" style="${small}">No</button></div>
    </div></sc-if>
    <sc-if value="{{ bk.gnHasJobs }}"><div style="display:flex;flex-direction:column;gap:8px"><sc-for list="{{ bk.gnJobRows }}" as="j" hint-placeholder-count="0"><div style="display:flex;flex-direction:column;gap:5px;padding:9px 10px;border-radius:6px;background:var(--sidebar)">
      <div style="display:flex;align-items:baseline;gap:8px"><span style="font-size:12px;font-weight:600;color:{{ j.color }}">{{ j.title }}</span><span style="margin-left:auto;text-align:right;font-size:11px;color:var(--fg-dim)">{{ j.cost }}</span></div>
      <sc-if value="{{ j.hasError }}"><span style="${note};overflow-wrap:anywhere">{{ j.error }}</span></sc-if>
      <sc-if value="{{ j.canStop }}"><button sc-camel-on-click="{{ j.onStop }}" disabled="{{ j.busy }}" title="It may still be charged" style="${small};align-self:flex-start">Stop</button></sc-if>
      <sc-if value="{{ j.canCheck }}"><button sc-camel-on-click="{{ j.onCheck }}" disabled="{{ j.busy }}" style="${small};align-self:flex-start">Check now</button></sc-if>
    </div></sc-for></div></sc-if>
    <sc-if value="{{ bk.gnHasTakes }}"><div style="display:flex;flex-direction:column;gap:10px">
      <div style="display:flex;align-items:baseline;gap:8px"><span style="${name}">Takes</span><span style="font-family:var(--font-mono);font-size:11px;color:var(--muted)">{{ bk.gnTakeCount }}</span><sc-if value="{{ bk.gnHasSpent }}"><span style="margin-left:auto;font-size:11px;color:var(--fg-dim)">Paid {{ bk.gnSpent }}</span></sc-if></div>
      <div style="display:grid;grid-template-columns:1fr 1fr;gap:12px"><sc-for list="{{ bk.gnTakes }}" as="t" hint-placeholder-count="0"><div style="display:flex;flex-direction:column;gap:5px;min-width:0;opacity:{{ t.dim }}">
        <div style="border-radius:4px;box-shadow:{{ t.ring }}">${picture('t','16 / 9')}</div>
        <div style="display:flex;align-items:baseline;gap:6px"><span style="${name}">{{ t.letter }}</span><span style="font-family:var(--font-mono);font-size:10px;color:var(--muted)">{{ t.length }}</span><span style="margin-left:auto;font-size:11px;color:var(--fg)">{{ t.cost }}</span></div>
        <span title="{{ t.name }}" style="font-size:11px;color:var(--fg-dim);overflow:hidden;text-overflow:ellipsis;white-space:nowrap">{{ t.name }}</span>
        <sc-if value="{{ t.canUse }}"><button sc-camel-on-click="{{ t.onUse }}" disabled="{{ t.cantUse }}" style="${small}">{{ t.useLabel }}</button></sc-if>
        <sc-if value="{{ t.inUse }}"><span style="font-size:11px;font-weight:600;color:var(--green);padding:7px 0;text-align:center">In the video</span></sc-if>
        <sc-if value="{{ t.isTake }}"><button sc-camel-on-click="{{ t.onMark }}" title="{{ t.from }}" style="border:0;background:transparent;color:var(--muted);font:inherit;font-size:11px;padding:2px;cursor:pointer" style-hover="color:var(--fg)">{{ t.markLabel }}</button></sc-if>
      </div></sc-for></div>
      <sc-if value="{{ bk.gnHasNear }}"><div style="display:flex;gap:6px"><sc-for list="{{ bk.gnNear }}" as="n" hint-placeholder-count="0"><div style="flex:1;min-width:0;display:flex;flex-direction:column;gap:4px">${picture('n','16 / 9')}<span style="font-size:10px;color:var(--muted);text-align:center">{{ n.label }}</span></div></sc-for></div></sc-if>
    </div></sc-if>
  </div></sc-if>
</div>`;

const story=`<div style="display:flex;flex-direction:column;gap:14px">
  <sc-if value="{{ bk.gnFresh }}"><div style="display:flex;flex-direction:column;gap:10px">
    ${seg('bk.gnPlans')}
    <sc-if value="{{ bk.gnIsText }}"><textarea value="{{ bk.gnText }}" sc-camel-on-change="{{ bk.gnOnText }}" rows="8" aria-label="Text for the storyboard" placeholder="{{ bk.gnTextHint }}" style="${field};resize:vertical;line-height:1.5" style-focus="border-color:var(--accent)"></textarea></sc-if>
    <sc-if value="{{ bk.gnIsRecording }}"><div style="display:flex;flex-direction:column;gap:10px">
      <sc-if value="{{ bk.gnNoVideos }}"><span style="${note}">Add a recording to Media first.</span></sc-if>
      ${pick('bk.gnMedia','bk.gnOnMedia','bk.gnMediaOpts','Recording')}
      <label style="${label}">Length in seconds<input value="{{ bk.gnTotal }}" sc-camel-on-change="{{ bk.gnOnTotal }}" inputmode="numeric" placeholder="30" style="${field}" style-focus="border-color:var(--accent)"></label>
    </div></sc-if>
    <label style="display:flex;align-items:center;gap:8px;font-size:12px;color:var(--fg);cursor:pointer"><input type="checkbox" checked="{{ bk.gnLocal }}" sc-camel-on-change="{{ bk.gnOnLocal }}" style="accent-color:var(--accent)">Only my own media and free makers</label>
    <button sc-camel-on-click="{{ bk.gnPlan }}" disabled="{{ bk.gnCantPlan }}" style="${main}">{{ bk.gnPlanLabel }}</button>
    <sc-if value="{{ bk.gnCanBack }}"><button sc-camel-on-click="{{ bk.gnBack }}" style="${small}">Back to the storyboard</button></sc-if>
  </div></sc-if>
  <sc-if value="{{ bk.gnHasStory }}"><div style="display:flex;flex-direction:column;gap:14px">
    <div style="display:flex;gap:6px"><div style="flex:1;min-width:0">${pick('bk.gnStoryId','bk.gnOnStory','bk.gnStoryOpts','Storyboard')}</div><button sc-camel-on-click="{{ bk.gnNewStory }}" style="${small}">New</button></div>
    <span style="font-size:12px;color:var(--fg-dim)">{{ bk.gnSummary }}</span>
    <sc-if value="{{ bk.gnHasLacks }}"><span style="${note}">{{ bk.gnLacks }}</span></sc-if>
    <button sc-camel-on-click="{{ bk.gnBuild }}" disabled="{{ bk.gnCantBuild }}" style="${main}">{{ bk.gnBuildLabel }}</button>
    <sc-if value="{{ bk.gnHoles }}"><span style="${note}">{{ bk.gnHolesText }}</span></sc-if>
    <div style="display:flex;flex-direction:column;gap:8px">
      <button sc-camel-on-click="{{ bk.gnToggleSheet }}" aria-expanded="{{ bk.gnSheetOpen }}" style="border:0;background:transparent;color:var(--fg);font:inherit;font-size:12px;font-weight:600;padding:2px 0;cursor:pointer;text-align:left">{{ bk.gnSheetGlyph }} What stays the same in every shot</button>
      <sc-if value="{{ bk.gnSheetOpen }}" leave=""><div data-anim="swap" style="display:flex;flex-direction:column;gap:8px">
        <sc-for list="{{ bk.gnSheet }}" as="r" hint-placeholder-count="0"><label style="display:flex;align-items:center;gap:8px;font-size:11px;color:var(--fg-dim)"><span style="flex:0 0 74px">{{ r.label }}</span><input value="{{ r.value }}" sc-camel-on-change="{{ r.onChange }}" placeholder="{{ r.hint }}" style="${field};padding:6px 8px" style-focus="border-color:var(--accent)"></label></sc-for>
        <sc-if value="{{ bk.gnSheetDirty }}"><button sc-camel-on-click="{{ bk.gnSaveSheet }}" style="${small}">Save</button></sc-if>
      </div></sc-if>
    </div>
    <div style="display:flex;flex-direction:column;gap:12px"><sc-for list="{{ bk.gnCards }}" as="q" hint-placeholder-count="0"><div style="${box};gap:8px;padding:10px">
      <div style="display:flex;align-items:baseline;gap:7px"><span style="font-family:var(--font-mono);font-size:11px;color:var(--muted)">{{ q.number }}</span><span style="${name};min-width:0;overflow:hidden;text-overflow:ellipsis;white-space:nowrap">{{ q.purpose }}</span><span style="margin-left:auto;font-family:var(--font-mono);font-size:11px;color:var(--muted);white-space:nowrap">{{ q.length }}</span></div>
      <sc-if value="{{ q.hasPic }}">${picture('q','16 / 9')}</sc-if>
      <span style="font-size:12px;line-height:1.45;color:var(--fg);overflow-wrap:anywhere">{{ q.show }}</span>
      <sc-if value="{{ q.hasSay }}"><span style="${note}">“{{ q.say }}”</span></sc-if>
      <div style="display:flex;align-items:baseline;gap:8px;font-size:11px"><span style="font-weight:600;color:{{ q.stateColor }}">{{ q.state }}</span><span style="margin-left:auto;color:var(--fg-dim)">{{ q.cost }}</span></div>
      <sc-if value="{{ q.canPut }}">${pick('q.own','q.onOwn','q.ownOpts','Own shot')}</sc-if>
      <sc-if value="{{ q.canOpen }}"><button sc-camel-on-click="{{ q.onOpen }}" style="${small}">{{ q.openLabel }}</button></sc-if>
    </div></sc-for></div>
  </div></sc-if>
</div>`;

IMKExt.block('generate',`<div style="display:flex;flex-direction:column;gap:14px">
  <sc-if value="{{ bk.gnNoProject }}"><span style="${note}">Open a project first.</span></sc-if>
  ${seg('bk.gnViews')}
  <sc-if value="{{ bk.gnHasError }}"><span role="alert" style="font-size:11px;line-height:1.45;color:var(--fg);padding:8px 10px;border-radius:6px;background:color-mix(in srgb, var(--red) 14%, var(--bg));overflow-wrap:anywhere">{{ bk.gnError }}</span></sc-if>
  <sc-if value="{{ bk.gnIsShot }}">${shot}</sc-if>
  <sc-if value="{{ bk.gnIsStory }}">${story}</sc-if>
</div>`.replace(/ disabled="/g,' style-disabled="opacity:.45;cursor:default" disabled="'));
})();
