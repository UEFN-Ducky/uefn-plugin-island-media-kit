/* Markup of the Captions tab (captions.js): the transcript that cuts the video, and the caption tracks. */
(()=>{
'use strict';
const field='width:100%;box-sizing:border-box;background:var(--input-bg);border:1px solid var(--border);border-radius:4px;color:var(--fg);font:inherit;font-size:12px;padding:8px 10px;outline:none';
const small='border:1px solid var(--border-subtle);border-radius:4px;background:var(--btn-bg);color:var(--fg);font:inherit;font-size:11px;font-weight:600;padding:6px 9px;cursor:pointer;white-space:nowrap';
const main='border:0;border-radius:4px;background:var(--accent);color:var(--fg-inverse);font:inherit;font-size:12px;font-weight:700;padding:9px 12px;cursor:pointer';
const bare='border:0;background:transparent;font:inherit;font-size:11px;padding:2px 0;cursor:pointer';
const note='font-size:11px;color:var(--muted);line-height:1.5;text-wrap:pretty';
const time='font-family:var(--font-mono);font-size:10px;color:var(--muted)';
const seg=(list,columns=0)=>`<div style="${columns?'display:grid;grid-template-columns:repeat('+columns+',minmax(0,1fr))':'display:flex'};gap:4px"><sc-for list="{{ ${list} }}" as="o" hint-placeholder-count="2"><button sc-camel-on-click="{{ o.onClick }}" style="flex:1;border:0;cursor:pointer;font:inherit;font-size:11px;font-weight:600;padding:7px 6px;border-radius:3px;white-space:nowrap;background:{{ o.bg }};color:{{ o.fg }}">{{ o.label }}</button></sc-for></div>`;
const pick=(value,change,opts,title)=>`<sc-raw-select value="{{ ${value} }}" sc-camel-on-change="{{ ${change} }}" title="${title}" aria-label="${title}" style="${field};cursor:pointer"><sc-for list="{{ ${opts} }}" as="op" hint-placeholder-count="0"><option value="{{ op.v }}">{{ op.label }}</option></sc-for></sc-raw-select>`;

const text=`<div style="display:flex;flex-direction:column;gap:12px">
  <sc-if value="{{ bk.cpNoClips }}"><span style="${note}">Put a video with speech on the timeline. Its words show up here, and cutting them cuts the video.</span></sc-if>
  <sc-if value="{{ bk.cpLoading }}"><span style="${note}">Looking for the words…</span></sc-if>
  <sc-if value="{{ bk.cpCanHear }}"><button sc-camel-on-click="{{ bk.cpHear }}" disabled="{{ bk.cpOff }}" style="${main}">{{ bk.cpHearLabel }}</button></sc-if>
  <sc-if value="{{ bk.cpHearing }}"><div role="status" style="display:flex;flex-direction:column;gap:6px"><div style="display:flex;align-items:center;gap:8px"><span style="font-size:12px;color:var(--fg);min-width:0;overflow:hidden;text-overflow:ellipsis;white-space:nowrap">{{ bk.cpHearingText }}</span><span style="${time};margin-left:auto">{{ bk.cpProgress }}</span><button sc-camel-on-click="{{ bk.cpStop }}" style="${small}">Stop</button></div>
    <div style="height:4px;border-radius:2px;background:var(--bg-hover);overflow:hidden"><div style="height:100%;width:{{ bk.cpProgress }};background:var(--accent);transition:width .3s"></div></div></div></sc-if>
  <sc-if value="{{ bk.cpAsks }}" leave=""><div data-anim="swap" style="display:flex;flex-direction:column;gap:8px"><span style="font-size:12px;line-height:1.5;color:var(--fg)">{{ bk.cpAskText }}</span><div style="display:flex;gap:6px"><button sc-camel-on-click="{{ bk.cpAskYes }}" style="${main};flex:1">{{ bk.cpAskLabel }}</button><button sc-camel-on-click="{{ bk.cpAskNo }}" style="${small}">No</button></div></div></sc-if>
  <sc-if value="{{ bk.cpHasWords }}"><div style="display:flex;flex-direction:column;gap:12px">
    <div style="display:flex;align-items:center;gap:8px"><input value="{{ bk.cpFind }}" sc-camel-on-change="{{ bk.cpOnFind }}" sc-camel-on-key-down="{{ bk.cpFindKey }}" placeholder="Find what is said" aria-label="Find what is said" title="Enter: next, Shift+Enter: previous" sc-camel-spell-check="false" style="${field};flex:1" style-focus="border-color:var(--accent)"><span style="${time};white-space:nowrap">{{ bk.cpHits }}</span></div>
    <sc-if value="{{ bk.cpHasPauses }}"><button sc-camel-on-click="{{ bk.cpPauses }}" style="${small}">{{ bk.cpPausesLabel }}</button></sc-if>
    <div style="position:sticky;top:0;z-index:1;display:flex;flex-direction:column;gap:8px;padding:8px 0;background:var(--card)">
      <sc-if value="{{ bk.cpHint }}"><span style="${note}">Click a word to go there. Shift+click takes everything up to it, a time takes the sentence.</span></sc-if>
      <sc-if value="{{ bk.cpHasPick }}"><div style="display:flex;flex-direction:column;gap:8px">
        <div style="display:flex;align-items:baseline;gap:8px"><span style="font-size:12px;font-weight:600;color:var(--fg)">{{ bk.cpPickText }}</span><button sc-camel-on-click="{{ bk.cpDrop }}" style="${bare};margin-left:auto;color:var(--muted)" style-hover="color:var(--fg)">Clear</button></div>
        <sc-if value="{{ bk.cpNotFixing }}"><div style="display:flex;gap:6px;flex-wrap:wrap"><button sc-camel-on-click="{{ bk.cpDelete }}" title="Cuts it out of the video (Delete)" style="${small}">Cut out</button><button sc-camel-on-click="{{ bk.cpShort }}" title="A new upright video of just this" style="${small}">Make a short</button><button sc-camel-on-click="{{ bk.cpStartFix }}" title="Only the spelling changes, never the video" style="${small}">Correct</button></div></sc-if>
        <sc-if value="{{ bk.cpFixing }}"><div style="display:flex;gap:6px"><input value="{{ bk.cpFix }}" sc-camel-auto-focus="{{ true }}" sc-camel-on-change="{{ bk.cpOnFix }}" sc-camel-on-key-down="{{ bk.cpFixKey }}" aria-label="Correct spelling" style="${field};flex:1" style-focus="border-color:var(--accent)"><button sc-camel-on-click="{{ bk.cpFixSave }}" disabled="{{ bk.cpOff }}" style="${small}">Save</button></div></sc-if>
      </div></sc-if>
    </div>
    <sc-if value="{{ bk.cpHasBefore }}"><button sc-camel-on-click="{{ bk.cpBefore }}" style="${small}">Earlier</button></sc-if>
    <div style="display:flex;flex-direction:column;gap:10px"><sc-for list="{{ bk.cpRows }}" as="r" hint-placeholder-count="0"><div style="display:flex;gap:8px">
      <button sc-camel-on-click="{{ r.onAll }}" title="Take the whole sentence" style="${bare};${time};flex:0 0 42px;align-self:flex-start;padding:0;text-align:left;line-height:20px" style-hover="color:var(--fg)">{{ r.at }}</button>
      <div style="min-width:0;flex:1"><sc-if value="{{ r.hasWho }}"><div style="font-size:11px;font-weight:600;color:var(--fg-dim);line-height:20px">{{ r.who }}</div></sc-if>
        <div style="font-size:13px;line-height:20px"><sc-for list="{{ r.words }}" as="w" hint-placeholder-count="0"><span sc-camel-on-click="{{ w.onClick }}" title="{{ w.title }}" style="display:inline-block;padding:0 2px;cursor:pointer;user-select:none;background:{{ w.bg }};color:{{ w.fg }}">{{ w.text }}</span></sc-for></div></div>
    </div></sc-for></div>
    <sc-if value="{{ bk.cpHasAfter }}"><button sc-camel-on-click="{{ bk.cpAfter }}" style="${small}">Later</button></sc-if>
  </div></sc-if>
</div>`;

const file=`<label style="${small};text-align:center">Add a file<input type="file" accept=".srt,.vtt" sc-camel-on-change="{{ bk.cpOpenFile }}" style="display:none"></label>`;
const cues=`<div style="display:flex;flex-direction:column;gap:12px">
  <sc-if value="{{ bk.cpNoTrack }}"><div style="display:flex;flex-direction:column;gap:10px">
    ${pick('bk.cpKind','bk.cpOnKind','bk.cpKindOpts','What the captions say')}
    ${seg('bk.cpLooksNew',3)}
    <button sc-camel-on-click="{{ bk.cpMake }}" disabled="{{ bk.cpOff }}" style="${main}">{{ bk.cpMakeLabel }}</button>
    ${file}
    <span style="${note}">Captions follow every cut and speed change by themselves.</span>
  </div></sc-if>
  <sc-if value="{{ bk.cpHasTrack }}"><div style="display:flex;flex-direction:column;gap:12px">
    <sc-if value="{{ bk.cpHasTracks }}">${pick('bk.cpTrackId','bk.cpOnTrack','bk.cpTrackOpts','Caption track')}</sc-if>
    <label style="display:flex;align-items:center;gap:8px;font-size:12px;color:var(--fg);cursor:pointer"><input type="checkbox" checked="{{ bk.cpShown }}" sc-camel-on-change="{{ bk.cpOnShown }}" style="accent-color:var(--accent)">Show in the video and its export</label>
    ${seg('bk.cpPresets',3)}
    ${seg('bk.cpPlaces')}
    <label style="display:flex;align-items:center;gap:10px;font-size:12px;color:var(--fg-dim)">Size<input type="range" min="16" max="140" value="{{ bk.cpSize }}" sc-camel-on-change="{{ bk.cpOnSize }}" style="flex:1;min-width:0"><span style="${time};flex:0 0 24px;text-align:right">{{ bk.cpSizeLabel }}</span></label>
    <div style="display:grid;grid-template-columns:1fr 1fr;gap:6px"><sc-if value="{{ bk.cpCanAgain }}"><button sc-camel-on-click="{{ bk.cpAgain }}" disabled="{{ bk.cpOff }}" title="From the words as they are now. Kept ones stay." style="${small};grid-column:1/-1">Make again</button></sc-if><button sc-camel-on-click="{{ bk.cpCheck }}" disabled="{{ bk.cpOff }}" style="${small}">Check</button><button sc-camel-on-click="{{ bk.cpSrt }}" disabled="{{ bk.cpOff }}" style="${small}">Save SRT</button><button sc-camel-on-click="{{ bk.cpVtt }}" disabled="{{ bk.cpOff }}" style="${small}">Save VTT</button>${file}</div>
    <sc-if value="{{ bk.cpHasFound }}" leave=""><div data-anim="swap" style="display:flex;flex-direction:column;gap:4px"><span style="font-size:12px;font-weight:600;color:var(--amber)">Worth a look</span><sc-for list="{{ bk.cpFound }}" as="q" hint-placeholder-count="0"><button sc-camel-on-click="{{ q.onGo }}" style="${bare};display:flex;gap:8px;text-align:left;color:var(--fg);line-height:1.45" style-hover="color:var(--accent)"><span style="${time};flex:0 0 42px;line-height:16px">{{ q.at }}</span><span>{{ q.text }}</span></button></sc-for></div></sc-if>
    <div style="display:flex;align-items:baseline;gap:8px"><span style="font-size:12px;font-weight:600;color:var(--fg)">Captions</span><span style="${time}">{{ bk.cpCueCount }}</span><button sc-camel-on-click="{{ bk.cpRemove }}" style="${bare};margin-left:auto;color:var(--muted)" style-hover="color:var(--red)">Remove this track</button></div>
    <sc-if value="{{ bk.cpNoCues }}"><span style="${note}">None of these words are in the video now.</span></sc-if>
    <sc-if value="{{ bk.cpHasEarlier }}"><button sc-camel-on-click="{{ bk.cpEarlier }}" style="${small}">Earlier</button></sc-if>
    <div style="display:flex;flex-direction:column;gap:8px"><sc-for list="{{ bk.cpCues }}" as="r" hint-placeholder-count="0"><div style="display:flex;gap:8px;align-items:flex-start">
      <button sc-camel-on-click="{{ r.onGo }}" title="Go there" style="${bare};${time};flex:0 0 42px;text-align:left;line-height:26px" style-hover="color:var(--fg)">{{ r.at }}</button>
      <div style="min-width:0;flex:1"><sc-if value="{{ r.canEdit }}"><textarea value="{{ r.text }}" rows="{{ r.rows }}" sc-camel-on-change="{{ r.onText }}" sc-camel-on-blur="{{ r.onDone }}" sc-camel-on-key-down="{{ r.onKey }}" aria-label="Caption" title="Enter keeps it, Shift+Enter starts a new line" style="${field};padding:5px 7px;resize:none;line-height:1.35;field-sizing:content" style-focus="border-color:var(--accent)"></textarea></sc-if>
        <sc-if value="{{ r.isPart }}"><span title="A cut runs through this caption" style="display:block;font-size:12px;line-height:26px;color:var(--fg-dim)">{{ r.text }}</span></sc-if></div>
      <button sc-camel-on-click="{{ r.onLock }}" title="{{ r.lockTitle }}" style="${bare};line-height:22px;color:{{ r.lockColor }}">{{ r.lockGlyph }}</button><button sc-camel-on-click="{{ r.onRemove }}" title="Remove this caption" aria-label="Remove this caption" style="${bare};line-height:22px;color:var(--muted)" style-hover="color:var(--red)">✕</button>
    </div></sc-for></div>
    <sc-if value="{{ bk.cpHasLater }}"><button sc-camel-on-click="{{ bk.cpLater }}" style="${small}">Later</button></sc-if>
  </div></sc-if>
</div>`;

IMKExt.block('captions',`<div style="display:flex;flex-direction:column;gap:14px">
  <sc-if value="{{ bk.cpNoProject }}"><span style="${note}">Open a project first.</span></sc-if>
  ${seg('bk.cpViews')}
  <sc-if value="{{ bk.cpHasError }}"><span role="alert" style="font-size:11px;line-height:1.45;color:var(--fg);padding:8px 10px;border-radius:6px;background:color-mix(in srgb, var(--red) 14%, var(--bg));overflow-wrap:anywhere">{{ bk.cpError }}</span></sc-if>
  <sc-if value="{{ bk.cpIsText }}">${text}</sc-if>
  <sc-if value="{{ bk.cpIsCues }}">${cues}</sc-if>
</div>`.replace(/ disabled="/g,' style-disabled="opacity:.45;cursor:default" disabled="'));
})();
