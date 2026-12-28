/* Studio panels markup (left rail: Motion, Record, Go Live), spliced into the panel template
   before it is compiled. Values come from IMKStudioMixin.stPanel (studio.js). */
(()=>{
const card='display:flex;flex-direction:column;gap:10px;padding:12px;border-radius:10px;border:1px solid var(--border);background:var(--sidebar)';
const field='width:100%;box-sizing:border-box;background:var(--bg);border:1px solid var(--border);border-radius:999px;color:var(--fg);font:inherit;font-size:12px;padding:7px 12px;outline:none';
const pill='border:1px solid var(--border);border-radius:999px;font:inherit;font-size:11px;font-weight:600;padding:6px 11px;cursor:pointer;white-space:nowrap';
const main='flex:1;border:1px solid transparent;border-radius:999px;background:var(--accent);color:var(--fg-inverse);font:inherit;font-size:12px;font-weight:700;padding:8px 12px;cursor:pointer';
const head='font-size:13px;font-weight:700;color:var(--fg)';
const note='font-size:11px;color:var(--muted);line-height:1.45;text-wrap:pretty';
const label='font-size:11px;font-weight:600;color:var(--muted);text-transform:uppercase;letter-spacing:.06em';
window.IMK_TEMPLATE=window.IMK_TEMPLATE.replace('@@IMK_PART_STUDIO@@',()=>String.raw`<div style="display:flex;flex-direction:column;gap:14px">
  <sc-if value="{{ bk.stHasError }}"><span role="alert" style="font-size:11px;line-height:1.45;color:var(--fg);padding:7px 10px;border-radius:10px;border:1px solid color-mix(in srgb, var(--red) 50%, var(--border));background:color-mix(in srgb, var(--red) 10%, var(--bg));overflow-wrap:anywhere">{{ bk.stError }}</span></sc-if>
  <sc-if value="{{ bk.stIsMotion }}"><div style="display:flex;flex-direction:column;gap:14px">
    <div style="${card}">
      <div style="display:flex;align-items:center;gap:8px"><span style="${head}">New motion scene</span><span style="margin-left:auto;font-family:var(--font-mono);font-size:11px;color:var(--muted)">{{ bk.stAtLabel }}</span></div>
      <sc-raw-select value="{{ bk.stTemplate }}" sc-camel-on-change="{{ bk.stOnTemplate }}" title="Template" style="${field};cursor:pointer"><sc-for list="{{ bk.stTemplateOpts }}" as="op" hint-placeholder-count="0"><option value="{{ op.v }}">{{ op.label }}</option></sc-for></sc-raw-select>
      <input value="{{ bk.stMotionTitle }}" sc-camel-on-change="{{ bk.stOnMotionTitle }}" placeholder="Words on screen, e.g. Season 2 is here" style="${field}" style-focus="border-color:var(--accent)">
      <button sc-camel-on-click="{{ bk.stMotionGenerate }}" disabled="{{ bk.stCantGen }}" title="Make a code-drawn scene from the template" style="${main}">{{ bk.stGenLabel }}</button>
      <span style="${note}">Scenes are drawn by code, frame by frame. Place one and it is rendered to a video clip at the playhead.</span>
    </div>
    <div style="${card}">
      <span style="${head}">Generate with a provider</span>
      <div style="display:flex;gap:6px;flex-wrap:wrap"><sc-for list="{{ bk.stGenKinds }}" as="m" hint-placeholder-count="0"><button sc-camel-on-click="{{ m.onClick }}" style="${pill};background:{{ m.bg }};color:{{ m.fg }}">{{ m.label }}</button></sc-for></div>
      <sc-if value="{{ bk.stNoProviders }}"><span style="${note}">{{ bk.stProviderNote }}</span></sc-if>
      <sc-if value="{{ bk.stHasProviders }}"><div style="display:flex;flex-direction:column;gap:10px">
        <sc-raw-select value="{{ bk.stGenProvider }}" sc-camel-on-change="{{ bk.stOnGenProvider }}" title="Provider" style="${field};cursor:pointer"><sc-for list="{{ bk.stProviderOpts }}" as="op" hint-placeholder-count="0"><option value="{{ op.v }}">{{ op.label }}</option></sc-for></sc-raw-select>
        <textarea value="{{ bk.stGenPrompt }}" sc-camel-on-change="{{ bk.stOnGenPrompt }}" rows="2" placeholder="What to make, e.g. a duck surfing a neon wave" style="${field};border-radius:10px;resize:vertical" style-focus="border-color:var(--accent)"></textarea>
        <sc-if value="{{ bk.stGenIsVideo }}"><input type="number" min="1" max="60" value="{{ bk.stGenSeconds }}" sc-camel-on-change="{{ bk.stOnGenSeconds }}" title="Seconds" style="${field}"></sc-if>
        <sc-if value="{{ bk.stHasCost }}"><div role="alert" style="display:flex;align-items:center;gap:8px;padding:7px 10px;border-radius:10px;border:1px solid color-mix(in srgb, var(--amber) 45%, var(--border));background:color-mix(in srgb, var(--amber) 9%, var(--bg))">
          <span style="font-size:11px;color:var(--fg);flex:1">{{ bk.stCostNote }}</span>
          <button sc-camel-on-click="{{ bk.stConfirmCost }}" style="${pill};background:var(--accent);color:var(--fg-inverse);border-color:transparent">Generate</button>
          <button sc-camel-on-click="{{ bk.stCancelCost }}" style="${pill};background:var(--card);color:var(--fg)">Cancel</button>
        </div></sc-if>
        <button sc-camel-on-click="{{ bk.stProviderGo }}" disabled="{{ bk.stCantProvider }}" style="${main}">{{ bk.stProviderLabel }}</button>
      </div></sc-if>
    </div>
    <span style="${label}">Scenes</span>
    <sc-if value="{{ bk.stNoScenes }}"><div style="padding:16px 14px;border-radius:10px;border:1px dashed var(--border-light);text-align:center;font-size:12px;line-height:1.5;color:var(--muted)">No motion scenes yet. Make one above, or ask the chat for a title card.</div></sc-if>
    <sc-for list="{{ bk.stScenes }}" as="it" hint-placeholder-count="0"><div style="display:flex;align-items:center;gap:10px;padding:10px;border-radius:10px;border:1px solid var(--border);background:var(--bg)">
      <div style="min-width:0;flex:1;display:flex;flex-direction:column;gap:3px"><span style="font-size:12.5px;color:var(--fg);overflow:hidden;text-overflow:ellipsis;white-space:nowrap">{{ it.name }}</span><span style="font-size:11px;color:var(--muted)">{{ it.meta }}</span></div>
      <button sc-camel-on-click="{{ it.onPlace }}" disabled="{{ it.cantPlace }}" title="Render and place at the playhead" style="${pill};background:var(--card);color:var(--fg)" style-hover="border-color:var(--accent)">{{ it.placeLabel }}</button>
    </div></sc-for>
  </div></sc-if>
  <sc-if value="{{ bk.stIsRecord }}"><div style="display:flex;flex-direction:column;gap:14px">
    <div style="${card}">
      <span style="${head}">Record</span>
      <div style="display:flex;gap:6px;flex-wrap:wrap"><sc-for list="{{ bk.stModes }}" as="m" hint-placeholder-count="0"><button sc-camel-on-click="{{ m.onClick }}" style="${pill};background:{{ m.bg }};color:{{ m.fg }}">{{ m.label }}</button></sc-for></div>
      <sc-raw-select value="{{ bk.stRecTarget }}" sc-camel-on-change="{{ bk.stOnRecTarget }}" title="What to record" style="${field};cursor:pointer"><sc-for list="{{ bk.stTargetOpts }}" as="op" hint-placeholder-count="0"><option value="{{ op.v }}">{{ op.label }}</option></sc-for></sc-raw-select>
      <sc-if value="{{ bk.stPickWindow }}" leave><div data-anim="menu" style="display:flex;flex-direction:column;gap:8px">
        <div style="display:flex;align-items:center;gap:8px"><span style="${label}">Window</span><button sc-camel-on-click="{{ bk.stWinLoad }}" disabled="{{ bk.stWinBusy }}" title="Look for open windows again" style="margin-left:auto;${pill};background:var(--card);color:var(--fg)">{{ bk.stWinLabel }}</button></div>
        <div style="display:grid;grid-template-columns:repeat(2,minmax(0,1fr));gap:8px;max-height:320px;overflow:auto;padding:2px"><sc-for list="{{ bk.stWins }}" as="w" hint-placeholder-count="0"><button sc-camel-on-click="{{ w.onPick }}" disabled="{{ w.cant }}" aria-pressed="{{ w.on }}" title="{{ w.title }}" style="min-width:0;display:flex;flex-direction:column;gap:5px;padding:6px;border:0;border-radius:10px;background:var(--bg);color:var(--fg);font:inherit;text-align:center;cursor:pointer;box-shadow:{{ w.ring }}">
          <sc-if value="{{ w.has }}"><img src="{{ w.thumb }}" alt="" draggable="false" style="display:block;width:100%;aspect-ratio:16 / 9;object-fit:contain;border-radius:6px"></sc-if>
          <sc-if value="{{ w.none }}"><span style="display:block;width:100%;aspect-ratio:16 / 9;border-radius:6px;background:var(--card)"></span></sc-if>
          <span style="font-size:11.5px;overflow:hidden;text-overflow:ellipsis;white-space:nowrap">{{ w.title }}</span><span style="font-size:10.5px;color:var(--muted)">{{ w.meta }}</span>
        </button></sc-for></div>
        <span role="status" style="${note}">{{ bk.stWinNote }}</span>
      </div></sc-if>
      <sc-raw-select value="{{ bk.stRecFps }}" sc-camel-on-change="{{ bk.stOnRecFps }}" title="Frame rate" style="${field};cursor:pointer"><sc-for list="{{ bk.stFpsOpts }}" as="op" hint-placeholder-count="0"><option value="{{ op.v }}">{{ op.label }}</option></sc-for></sc-raw-select>
      <sc-if value="{{ bk.stIsTake }}"><sc-raw-select value="{{ bk.stRecLen }}" sc-camel-on-change="{{ bk.stOnRecLen }}" title="Longest recording" style="${field};cursor:pointer"><sc-for list="{{ bk.stLenOpts }}" as="op" hint-placeholder-count="0"><option value="{{ op.v }}">{{ op.label }}</option></sc-for></sc-raw-select></sc-if>
      <sc-if value="{{ bk.stIsReplay }}"><sc-raw-select value="{{ bk.stReplayLen }}" sc-camel-on-change="{{ bk.stOnReplayLen }}" title="Replay length" style="${field};cursor:pointer"><sc-for list="{{ bk.stReplayOpts }}" as="op" hint-placeholder-count="0"><option value="{{ op.v }}">{{ op.label }}</option></sc-for></sc-raw-select></sc-if>
      <span style="${label}">Sound</span>
      <div style="display:flex;gap:6px;flex-wrap:wrap"><sc-for list="{{ bk.stSoundModes }}" as="m" hint-placeholder-count="0"><button sc-camel-on-click="{{ m.onClick }}" style="${pill};background:{{ m.bg }};color:{{ m.fg }}">{{ m.label }}</button></sc-for></div>
      <sc-for list="{{ bk.stSounds }}" as="x" hint-placeholder-count="0"><div style="display:flex;flex-direction:column;gap:5px">
        <div style="display:flex;align-items:center;gap:8px"><button sc-camel-on-click="{{ x.toggle }}" disabled="{{ x.cant }}" aria-pressed="{{ x.on }}" title="{{ x.label }}" style="${pill};min-width:0;overflow:hidden;text-overflow:ellipsis;background:{{ x.bg }};color:{{ x.fg }}">{{ x.label }}</button><span style="margin-left:auto;font-size:11px;text-align:right;color:{{ x.noteColor }}">{{ x.note }}</span></div>
        <sc-if value="{{ x.hasBar }}"><div style="height:4px;border-radius:2px;overflow:hidden;background:var(--border-light);opacity:{{ x.dim }}"><div style="height:100%;width:{{ x.width }};background:{{ x.barColor }}"></div></div></sc-if>
      </div></sc-for>
      <sc-if value="{{ bk.stSoundWarn }}"><span role="alert" style="font-size:11px;line-height:1.45;color:var(--red)">{{ bk.stSoundWarnText }}</span></sc-if>
      <sc-if value="{{ bk.stHasOwn }}" leave><div data-anim="bar" style="display:flex;align-items:center;gap:6px;flex-wrap:wrap"><span style="font-size:11px;color:var(--muted);flex:1">Changed for the next take</span>
        <button sc-camel-on-click="{{ bk.stKeepOwn }}" title="Use these for every take" style="${pill};background:var(--card);color:var(--fg)">Always use</button>
        <button sc-camel-on-click="{{ bk.stDropOwn }}" title="Back to the saved settings" style="${pill};background:var(--card);color:var(--fg)">Undo</button></div></sc-if>
      <button sc-camel-on-click="{{ bk.stMoreToggle }}" aria-expanded="{{ bk.stMoreOpen }}" style="${pill};align-self:flex-start;background:var(--card);color:var(--fg)">{{ bk.stMoreLabel }}</button>
      <sc-if value="{{ bk.stMoreOpen }}" leave><div data-anim="menu" style="display:flex;flex-direction:column;gap:8px">
        <sc-for list="{{ bk.stMore }}" as="f" hint-placeholder-count="0"><label style="display:grid;grid-template-columns:minmax(0,.8fr) minmax(0,1.2fr);align-items:center;gap:8px;font-size:12px;color:var(--fg)">{{ f.label }}<sc-raw-select value="{{ f.value }}" sc-camel-on-change="{{ f.onChange }}" title="{{ f.label }}" style="${field};cursor:pointer"><sc-for list="{{ f.opts }}" as="op" hint-placeholder-count="0"><option value="{{ op.v }}">{{ op.label }}</option></sc-for></sc-raw-select></label></sc-for>
        <input value="{{ bk.stFolder }}" sc-camel-on-change="{{ bk.stOnFolder }}" sc-camel-on-blur="{{ bk.stFolderDone }}" title="Folder for recordings" placeholder="Folder (empty: the usual one)" style="${field}" style-focus="border-color:var(--accent)">
        <span style="${note}">These are saved for every recording. A clean up always asks first and keeps pinned takes and takes your projects use.</span>
      </div></sc-if>
      <sc-if value="{{ bk.stLowDisk }}"><span role="alert" style="font-size:11px;line-height:1.45;color:var(--amber)">{{ bk.stLowDiskText }}</span></sc-if>
      <button sc-camel-on-click="{{ bk.stRecStart }}" disabled="{{ bk.stCantRec }}" style="${main};display:flex;align-items:center;justify-content:center;gap:7px"><span style="width:8px;height:8px;border-radius:999px;background:var(--red)"></span>{{ bk.stRecLabel }}</button>
      <span style="${note}">{{ bk.stRecHint }}</span>
    </div>
    <sc-for list="{{ bk.stRecs }}" as="it" hint-placeholder-count="0"><div style="display:flex;flex-direction:column;gap:8px;padding:10px;border-radius:10px;border:1px solid var(--border);background:var(--bg)">
      <div style="display:flex;flex-direction:column;gap:3px"><span style="font-size:12.5px;color:var(--fg)">{{ it.label }}</span><span role="status" style="font-size:11px;color:{{ it.metaColor }}">{{ it.meta }}</span></div>
      <sc-if value="{{ it.active }}"><div style="display:flex;gap:6px;flex-wrap:wrap">
        <button sc-camel-on-click="{{ it.onStop }}" disabled="{{ it.cant }}" style="${pill};background:var(--red);color:var(--fg-inverse);border-color:transparent">{{ it.stopLabel }}</button>
        <sc-if value="{{ it.isReplay }}"><button sc-camel-on-click="{{ it.onReplay }}" disabled="{{ it.cant }}" title="Save the replay; buffering goes on" style="${pill};background:var(--card);color:var(--fg)">{{ it.replayLabel }}</button></sc-if>
        <button sc-camel-on-click="{{ it.onStream }}" title="Use this source in Go Live" style="${pill};background:var(--card);color:var(--fg)">Stream this</button>
      </div></sc-if>
    </div></sc-for>
    <div style="display:flex;align-items:center;gap:8px;min-height:28px"><span style="${label}">Takes</span><span style="font-size:11px;color:var(--muted)">{{ bk.stTakesMeta }}</span>
      <sc-if value="{{ bk.stHasTakes }}"><button sc-camel-on-click="{{ bk.stCleanAsk }}" disabled="{{ bk.stStopBusy }}" title="Shows what would be removed first" style="margin-left:auto;${pill};background:var(--card);color:var(--fg)">Clean up</button></sc-if></div>
    <sc-if value="{{ bk.stHasCut }}" leave><div data-anim="bar" role="status" style="display:flex;align-items:center;gap:8px;padding:8px 10px;border-radius:10px;background:color-mix(in srgb, var(--amber) 12%, var(--bg))"><span style="flex:1;font-size:11px;line-height:1.45;color:var(--fg)">{{ bk.stCutText }}</span><button sc-camel-on-click="{{ bk.stRecover }}" disabled="{{ bk.stStopBusy }}" style="${pill};background:var(--card);color:var(--fg)">Recover</button></div></sc-if>
    <sc-if value="{{ bk.stCleanOpen }}" leave><div data-anim="menu" style="display:flex;flex-direction:column;gap:8px;padding:12px;border-radius:10px;background:var(--bg)">
      <span style="${head}">{{ bk.stCleanTitle }}</span>
      <div style="display:flex;flex-direction:column;gap:4px;max-height:180px;overflow:auto"><sc-for list="{{ bk.stCleanRows }}" as="x" hint-placeholder-count="0"><span style="font-size:11px;line-height:1.45;color:var(--fg);overflow-wrap:anywhere">{{ x.text }}</span></sc-for></div>
      <div style="display:flex;gap:8px"><sc-if value="{{ bk.stCleanSome }}"><button sc-camel-on-click="{{ bk.stCleanGo }}" disabled="{{ bk.stStopBusy }}" style="${pill};background:var(--red);color:var(--fg-inverse);border-color:transparent">Remove</button></sc-if><button sc-camel-on-click="{{ bk.stCleanCancel }}" style="${pill};background:var(--card);color:var(--fg)">Close</button></div>
    </div></sc-if>
    <sc-if value="{{ bk.stNoRecs }}"><div style="padding:16px 14px;border-radius:10px;border:1px dashed var(--border-light);text-align:center;font-size:12px;line-height:1.5;color:var(--muted)">Nothing recorded yet.</div></sc-if>
    <sc-for list="{{ bk.stTakes }}" as="it" hint-placeholder-count="0"><div style="display:flex;flex-direction:column;gap:8px;padding:10px;border-radius:10px;border:1px solid var(--border);background:var(--bg)">
      <div style="display:flex;flex-direction:column;gap:3px"><span style="font-size:12.5px;color:var(--fg);overflow-wrap:anywhere">{{ it.label }}</span><span style="font-size:11px;color:{{ it.metaColor }}">{{ it.meta }}</span></div>
      <sc-if value="{{ it.hasError }}"><span style="font-size:11px;line-height:1.45;color:var(--red);overflow-wrap:anywhere">{{ it.error }}</span></sc-if>
      <div style="display:flex;gap:6px;flex-wrap:wrap">
        <sc-if value="{{ it.canAdd }}"><button sc-camel-on-click="{{ it.onAdd }}" disabled="{{ it.cant }}" title="Add this take to the open project's Media" style="${pill};background:var(--card);color:var(--fg)" style-hover="border-color:var(--accent)">{{ it.addLabel }}</button></sc-if>
        <button sc-camel-on-click="{{ it.onPin }}" disabled="{{ it.cantPin }}" aria-pressed="{{ it.pinned }}" title="A pinned take is never cleaned up" style="${pill};background:var(--card);color:var(--fg)">{{ it.pinLabel }}</button>
      </div>
    </div></sc-for>
  </div></sc-if>
  <sc-if value="{{ bk.stIsLive }}"><div style="display:flex;flex-direction:column;gap:14px">
    <div style="${card}">
      <div style="display:flex;align-items:center;gap:8px"><span style="${head}">Go Live</span><span role="status" style="margin-left:auto;font-size:11px;font-weight:600;text-align:right;color:{{ bk.stHealthColor }}">{{ bk.stHealth }}</span></div>
      <sc-if value="{{ bk.stShowPic }}" leave><div data-anim="menu" style="display:flex;flex-direction:column;gap:6px">
        <sc-if value="{{ bk.stHasPic }}"><img src="{{ bk.stPic }}" alt="{{ bk.stPicNote }}" draggable="false" style="display:block;width:100%;aspect-ratio:16 / 9;object-fit:contain;border-radius:10px;background:var(--bg)"></sc-if>
        <sc-if value="{{ bk.stNoPic }}"><div role="status" style="width:100%;aspect-ratio:16 / 9;border-radius:10px;background:var(--bg);display:grid;place-items:center;font-size:12px;color:var(--muted)">{{ bk.stPicWait }}</div></sc-if>
        <span style="${note}">{{ bk.stPicNote }}</span>
        <sc-if value="{{ bk.stHidden }}"><div role="alert" style="display:flex;align-items:center;gap:8px;padding:8px 10px;border-radius:10px;background:color-mix(in srgb, var(--amber) 14%, var(--bg))"><span style="flex:1;font-size:11px;line-height:1.45;color:var(--fg)">Hidden and silent. {{ bk.stHiddenText }}</span><button sc-camel-on-click="{{ bk.stShow }}" style="${pill};background:var(--card);color:var(--fg)">Show again</button></div></sc-if>
        <sc-if value="{{ bk.stHasProblem }}"><span role="alert" style="font-size:11px;line-height:1.45;color:var(--red)">{{ bk.stProblem }}</span></sc-if>
        <sc-if value="{{ bk.stCanHide }}"><button sc-camel-on-click="{{ bk.stHide }}" title="Hides the picture and mutes every sound at once (Ctrl+Shift+H)" style="${main};flex:none;background:var(--amber)">Hide everything (Ctrl+Shift+H)</button></sc-if>
        <sc-if value="{{ bk.stHasKeyNote }}"><span style="${note}">{{ bk.stKeyNote }}</span></sc-if>
      </div></sc-if>
      <sc-if value="{{ bk.stFailed }}"><span role="alert" style="font-size:11px;line-height:1.45;color:var(--red);overflow-wrap:anywhere">{{ bk.stFailedText }}</span></sc-if>
      <sc-for list="{{ bk.stServices }}" as="x" hint-placeholder-count="0"><div style="display:flex;flex-direction:column;gap:2px;font-size:12px"><div style="display:flex;gap:8px"><span style="font-weight:600;color:var(--fg)">{{ x.name }}</span><span style="margin-left:auto;color:{{ x.color }}">{{ x.text }}</span></div>
        <sc-if value="{{ x.hasReason }}"><span style="${note}">{{ x.reason }}</span></sc-if><span style="font-size:11px;color:var(--muted)">{{ x.more }}</span></div></sc-for>
      <div style="display:flex;gap:12px;flex-wrap:wrap"><sc-for list="{{ bk.stStats }}" as="x" hint-placeholder-count="0"><span style="font-size:11px;color:var(--muted)">{{ x.k }} <span style="font-family:var(--font-mono);color:var(--fg)">{{ x.v }}</span></span></sc-for></div>
      <sc-if value="{{ bk.stOffline }}"><div style="display:flex;flex-direction:column;gap:10px">
        <span style="${label}">Quality</span>
        <div style="display:flex;gap:6px;flex-wrap:wrap"><sc-for list="{{ bk.stPresets }}" as="m" hint-placeholder-count="0"><button sc-camel-on-click="{{ m.onClick }}" style="${pill};background:{{ m.bg }};color:{{ m.fg }}">{{ m.label }}</button></sc-for></div>
        <span style="${label}">Source</span>
        <div style="display:flex;gap:6px;flex-wrap:wrap"><sc-for list="{{ bk.stSources }}" as="m" hint-placeholder-count="0"><button sc-camel-on-click="{{ m.onClick }}" style="${pill};background:{{ m.bg }};color:{{ m.fg }}">{{ m.label }}</button></sc-for></div>
        <sc-if value="{{ bk.stIsFile }}"><input value="{{ bk.stSourcePath }}" sc-camel-on-change="{{ bk.stOnSourcePath }}" placeholder="Video file path" style="${field}" style-focus="border-color:var(--accent)"></sc-if>
        <sc-if value="{{ bk.stIsWindow }}" leave><div data-anim="menu" style="display:flex;flex-direction:column;gap:8px">
          <button sc-camel-on-click="{{ bk.stWinLoad }}" disabled="{{ bk.stWinBusy }}" title="Look for open windows again" style="${pill};align-self:flex-end;background:var(--card);color:var(--fg)">{{ bk.stWinLabel }}</button>
          <div style="display:grid;grid-template-columns:repeat(2,minmax(0,1fr));gap:8px;max-height:320px;overflow:auto;padding:2px"><sc-for list="{{ bk.stLiveWins }}" as="w" hint-placeholder-count="0"><button sc-camel-on-click="{{ w.onPick }}" disabled="{{ w.cant }}" aria-pressed="{{ w.on }}" title="{{ w.title }}" style="min-width:0;display:flex;flex-direction:column;gap:5px;padding:6px;border:0;border-radius:10px;background:var(--bg);color:var(--fg);font:inherit;text-align:center;cursor:pointer;box-shadow:{{ w.ring }}">
            <sc-if value="{{ w.has }}"><img src="{{ w.thumb }}" alt="" draggable="false" style="display:block;width:100%;aspect-ratio:16 / 9;object-fit:contain;border-radius:6px"></sc-if>
            <sc-if value="{{ w.none }}"><span style="display:block;width:100%;aspect-ratio:16 / 9;border-radius:6px;background:var(--card)"></span></sc-if>
            <span style="font-size:11.5px;overflow:hidden;text-overflow:ellipsis;white-space:nowrap">{{ w.title }}</span><span style="font-size:10.5px;color:var(--muted)">{{ w.meta }}</span>
          </button></sc-for></div>
          <span role="status" style="${note}">{{ bk.stWinNote }}</span>
        </div></sc-if>
        <input value="{{ bk.stOverlayPath }}" sc-camel-on-change="{{ bk.stOnOverlayPath }}" placeholder="Overlay (optional): a rendered motion .webm, .mov or .png" style="${field}" style-focus="border-color:var(--accent)">
      </div></sc-if>
      <sc-if value="{{ bk.stIsScene }}"><div style="display:flex;flex-direction:column;gap:8px">
        <div style="display:flex;align-items:center;gap:6px"><span style="${label}">Scenes</span>
          <button sc-camel-on-click="{{ bk.stSceneChange }}" title="Change the picked scene" style="margin-left:auto;${pill};background:var(--card);color:var(--fg)">Change</button><button sc-camel-on-click="{{ bk.stSceneNew }}" style="${pill};background:var(--card);color:var(--fg)">New</button></div>
        <div style="display:flex;gap:6px;flex-wrap:wrap"><sc-for list="{{ bk.stSceneBtns }}" as="m" hint-placeholder-count="0"><button sc-camel-on-click="{{ m.onClick }}" disabled="{{ m.cant }}" aria-pressed="{{ m.on }}" style="${pill};background:{{ m.bg }};color:{{ m.fg }}">{{ m.label }}</button></sc-for></div>
        <sc-if value="{{ bk.stLive }}"><div style="display:flex;align-items:center;gap:6px"><span style="font-size:11px;color:var(--muted)">Change by</span><sc-for list="{{ bk.stFades }}" as="m" hint-placeholder-count="0"><button sc-camel-on-click="{{ m.onClick }}" style="${pill};background:{{ m.bg }};color:{{ m.fg }}">{{ m.label }}</button></sc-for></div></sc-if>
        <sc-if value="{{ bk.stEditing }}" leave><div data-anim="menu" style="display:flex;flex-direction:column;gap:10px;padding:12px;border-radius:10px;background:var(--bg)">
          <input value="{{ bk.stDraftName }}" sc-camel-on-change="{{ bk.stOnDraftName }}" placeholder="Name of the scene" style="${field}" style-focus="border-color:var(--accent)">
          <sc-for list="{{ bk.stDraftParts }}" as="x" hint-placeholder-count="0"><div style="display:flex;flex-direction:column;gap:6px">
            <div style="display:flex;align-items:center;gap:6px"><button sc-camel-on-click="{{ x.onPicked }}" aria-expanded="{{ x.picked }}" title="Settings of this source" style="flex:1;min-width:0;border:0;background:none;padding:6px 0;font:inherit;font-size:12px;font-weight:600;text-align:left;color:var(--fg);cursor:pointer">{{ x.label }}</button><button sc-camel-on-click="{{ x.toggle }}" aria-pressed="{{ x.on }}" style="${pill};background:{{ x.bg }};color:{{ x.fg }}">{{ x.onLabel }}</button>
              <button sc-camel-on-click="{{ x.onDown }}" disabled="{{ x.first }}" title="Move behind" style="${pill};background:var(--card);color:var(--fg)">Behind</button><button sc-camel-on-click="{{ x.onRemove }}" title="Take it out of the scene" style="${pill};background:var(--card);color:var(--fg)">Remove</button></div>
            <sc-if value="{{ x.picked }}" leave><div data-anim="menu" style="display:flex;flex-direction:column;gap:6px">
            <sc-if value="{{ x.isText }}"><input value="{{ x.value }}" sc-camel-on-change="{{ x.onValue }}" placeholder="{{ x.hint }}" style="${field}" style-focus="border-color:var(--accent)"></sc-if>
            <sc-if value="{{ x.isPick }}"><sc-raw-select value="{{ x.pick }}" sc-camel-on-change="{{ x.onPick }}" title="{{ x.label }}" style="${field};cursor:pointer"><sc-for list="{{ x.picks }}" as="op" hint-placeholder-count="0"><option value="{{ op.v }}">{{ op.label }}</option></sc-for></sc-raw-select></sc-if>
            <sc-if value="{{ x.isWeb }}"><button sc-camel-on-click="{{ x.onNet }}" aria-pressed="{{ x.net }}" title="A web page can only load when it may use the internet" style="${pill};align-self:flex-start;background:var(--card);color:var(--fg)">{{ x.netLabel }}</button></sc-if>
            <sc-raw-select value="{{ x.place }}" sc-camel-on-change="{{ x.onPlace }}" title="Place in the picture" style="${field};cursor:pointer"><sc-for list="{{ x.places }}" as="op" hint-placeholder-count="0"><option value="{{ op.v }}">{{ op.label }}</option></sc-for></sc-raw-select>
            <sc-if value="{{ x.hasFit }}"><div style="display:flex;align-items:center;gap:8px"><sc-raw-select value="{{ x.fit }}" sc-camel-on-change="{{ x.onFit }}" title="How it fills its place" style="${field};cursor:pointer"><sc-for list="{{ x.fits }}" as="op" hint-placeholder-count="0"><option value="{{ op.v }}">{{ op.label }}</option></sc-for></sc-raw-select><button sc-camel-on-click="{{ x.onMirror }}" aria-pressed="{{ x.mirror }}" style="${pill};background:var(--card);color:var(--fg)">{{ x.mirrorLabel }}</button></div></sc-if>
            <div style="display:flex;align-items:center;gap:8px;font-size:11px;color:var(--muted)">Opacity<input type="range" min="0" max="100" value="{{ x.opacity }}" aria-label="Opacity" sc-camel-on-change="{{ x.onOpacity }}" style="flex:1;min-width:0"><input type="number" min="0" max="100" value="{{ x.opacity }}" aria-label="Opacity in percent" sc-camel-on-change="{{ x.onOpacity }}" style="${field};width:68px;padding:5px 8px" style-focus="border-color:var(--accent)">%</div>
            </div></sc-if>
          </div></sc-for>
          <div style="display:flex;gap:6px;flex-wrap:wrap"><sc-for list="{{ bk.stAdds }}" as="m" hint-placeholder-count="0"><button sc-camel-on-click="{{ m.onClick }}" style="${pill};background:var(--card);color:var(--fg)">{{ m.label }}</button></sc-for></div>
          <div style="display:flex;gap:6px"><button sc-camel-on-click="{{ bk.stSceneSave }}" disabled="{{ bk.stSceneBusy }}" style="${main}">Save scene</button><button sc-camel-on-click="{{ bk.stSceneCancel }}" style="${pill};background:var(--card);color:var(--fg)">Cancel</button>
            <sc-if value="{{ bk.stCanDelete }}"><button sc-camel-on-click="{{ bk.stSceneDelete }}" disabled="{{ bk.stSceneBusy }}" style="${pill};background:var(--card);color:var(--red)">{{ bk.stDeleteLabel }}</button></sc-if></div>
        </div></sc-if>
      </div></sc-if>
      <span style="${label}">Sound</span>
      <sc-raw-select value="{{ bk.stMic }}" sc-camel-on-change="{{ bk.stOnMic }}" title="Microphone" style="${field};cursor:pointer"><sc-for list="{{ bk.stMicOpts }}" as="op" hint-placeholder-count="0"><option value="{{ op.v }}">{{ op.label }}</option></sc-for></sc-raw-select>
      <sc-if value="{{ bk.stMicOn }}"><div style="display:flex;align-items:center;gap:8px"><button sc-camel-on-click="{{ bk.stMicMute }}" aria-pressed="{{ bk.stMicMuted }}" style="${pill};background:var(--card);color:var(--fg)">{{ bk.stMicMuteLabel }}</button>
        <sc-raw-select value="{{ bk.stMicGain }}" sc-camel-on-change="{{ bk.stOnMicGain }}" title="Microphone level" style="${field};cursor:pointer"><sc-for list="{{ bk.stMicGains }}" as="op" hint-placeholder-count="0"><option value="{{ op.v }}">{{ op.label }}</option></sc-for></sc-raw-select></div></sc-if>
      <label style="display:flex;align-items:center;gap:8px;font-size:12px;color:var(--fg);white-space:nowrap">Game level<sc-raw-select value="{{ bk.stGameGain }}" sc-camel-on-change="{{ bk.stOnGameGain }}" title="Level of the app or computer sound" style="${field};cursor:pointer"><sc-for list="{{ bk.stGameGains }}" as="op" hint-placeholder-count="0"><option value="{{ op.v }}">{{ op.label }}</option></sc-for></sc-raw-select></label>
      <sc-for list="{{ bk.stLiveSounds }}" as="x" hint-placeholder-count="0"><div style="display:flex;flex-direction:column;gap:5px">
        <div style="display:flex;align-items:center;gap:8px;font-size:12px;color:var(--fg)">{{ x.label }}<span style="margin-left:auto;font-size:11px;text-align:right;color:{{ x.noteColor }}">{{ x.note }}</span><button sc-camel-on-click="{{ x.onMute }}" aria-pressed="{{ x.muted }}" style="${pill};background:var(--card);color:var(--fg)">{{ x.muteLabel }}</button></div>
        <div style="height:4px;border-radius:2px;overflow:hidden;background:var(--border-light)"><div style="height:100%;width:{{ x.width }};background:{{ x.barColor }}"></div></div>
        <sc-if value="{{ x.canDelay }}"><div title="Plays this sound later, to match the picture" style="display:flex;align-items:center;gap:8px;font-size:11px;color:var(--muted)">Delay<input type="range" min="0" max="2000" step="10" value="{{ x.delay }}" aria-label="{{ x.label }} delay" sc-camel-on-change="{{ x.onDelay }}" style="flex:1;min-width:0"><input type="number" min="0" max="2000" step="10" value="{{ x.delay }}" aria-label="{{ x.label }} delay in ms" sc-camel-on-change="{{ x.onDelay }}" style="${field};width:76px;padding:5px 8px" style-focus="border-color:var(--accent)">ms</div></sc-if>
      </div></sc-for>
      <sc-if value="{{ bk.stAsk }}"><button sc-camel-on-click="{{ bk.stGoLive }}" title="Shows what will be sent before anything starts" style="${main};flex:none">Go live</button></sc-if>
      <sc-if value="{{ bk.stReview }}" leave><div data-anim="menu" style="display:flex;flex-direction:column;gap:8px;padding:12px;border-radius:10px;background:var(--bg)">
        <span style="${head}">This will be sent</span>
        <sc-for list="{{ bk.stPlanLines }}" as="x" hint-placeholder-count="0"><div style="display:flex;gap:10px;font-size:12px;line-height:1.4"><span style="flex:0 0 58px;color:var(--muted)">{{ x.k }}</span><span style="min-width:0;color:var(--fg);overflow-wrap:anywhere">{{ x.v }}</span></div></sc-for>
        <sc-for list="{{ bk.stPlanStops }}" as="x" hint-placeholder-count="0"><span role="alert" style="font-size:11px;line-height:1.45;color:var(--red)">{{ x.text }}</span></sc-for>
        <span role="status" style="${note}">{{ bk.stPlanWait }}</span>
        <div style="display:flex;gap:8px"><button sc-camel-on-click="{{ bk.stStartLive }}" disabled="{{ bk.stCantStart }}" style="${main}">{{ bk.stStartLabel }}</button><button sc-camel-on-click="{{ bk.stCancelReview }}" style="${pill};background:var(--card);color:var(--fg)">Back</button></div>
      </div></sc-if>
      <sc-if value="{{ bk.stLive }}"><button sc-camel-on-click="{{ bk.stStopLive }}" disabled="{{ bk.stCantEnd }}" style="${main};flex:none;background:var(--red)">{{ bk.stEndLabel }}</button></sc-if>
    </div>
    <span style="${label}">Services</span>
    <sc-if value="{{ bk.stNoTargets }}"><span style="${note}">Loading services…</span></sc-if>
    <sc-for list="{{ bk.stTargets }}" as="it" hint-placeholder-count="0"><div style="display:flex;flex-direction:column;gap:8px;padding:10px;border-radius:10px;border:1px solid var(--border);background:var(--bg)">
      <div style="display:flex;align-items:center;gap:8px"><span style="font-size:12.5px;font-weight:600;color:var(--fg)">{{ it.label }}</span>
        <button sc-camel-on-click="{{ it.toggle }}" aria-pressed="{{ it.on }}" style="margin-left:auto;${pill};background:{{ it.bg }};color:{{ it.fg }}">{{ it.onLabel }}</button></div>
      <sc-if value="{{ it.hasGets }}"><span style="font-size:11px;color:var(--fg)">{{ it.gets }}</span></sc-if>
      <sc-if value="{{ it.hasNote }}"><span style="font-size:11px;line-height:1.45;color:var(--amber)">{{ it.note }}</span></sc-if>
      <input value="{{ it.server }}" sc-camel-on-change="{{ it.onServer }}" sc-camel-on-blur="{{ it.onServerDone }}" title="RTMP(S) server" style="${field};font-family:var(--font-mono);font-size:11px" style-focus="border-color:var(--accent)">
      <input type="number" min="0" max="50000" step="500" value="{{ it.max }}" sc-camel-on-change="{{ it.onMax }}" sc-camel-on-blur="{{ it.onMaxDone }}" title="Never send more than this many kbps" placeholder="Highest kbps (empty: the service's own limit)" style="${field}" style-focus="border-color:var(--accent)">
      <span style="font-size:11px;color:{{ it.keyColor }}">{{ it.keyNote }}</span>
    </div></sc-for>
    <span style="${label}">Copies this PC makes</span>
    <div style="display:flex;gap:6px;flex-wrap:wrap"><sc-for list="{{ bk.stShares }}" as="m" hint-placeholder-count="0"><button sc-camel-on-click="{{ m.onClick }}" style="${pill};background:{{ m.bg }};color:{{ m.fg }}">{{ m.label }}</button></sc-for></div>
    <span style="${note}">Automatic gives each service the best it takes. One for all is easier for a slow PC.</span>
    <div style="display:flex;align-items:center;gap:6px;min-height:28px"><span style="${label}">OBS</span><span role="status" style="font-size:11px;color:var(--muted)">{{ bk.stObsNote }}</span>
      <sc-if value="{{ bk.stObsOn }}"><button sc-camel-on-click="{{ bk.stObsOffNow }}" style="margin-left:auto;${pill};background:var(--card);color:var(--fg)">Disconnect</button></sc-if></div>
    <sc-if value="{{ bk.stObsOff }}"><div style="display:flex;align-items:center;gap:8px"><input type="number" min="1" max="65535" value="{{ bk.stObsPort }}" sc-camel-on-change="{{ bk.stOnObsPort }}" title="Port of the OBS WebSocket server" style="${field}" style-focus="border-color:var(--accent)"><button sc-camel-on-click="{{ bk.stObsConnect }}" disabled="{{ bk.stObsBusy }}" title="Use the scenes of the OBS on this PC" style="${pill};background:var(--card);color:var(--fg)">{{ bk.stObsLabel }}</button></div></sc-if>
    <sc-if value="{{ bk.stObsOn }}"><div style="display:flex;gap:6px;flex-wrap:wrap"><sc-for list="{{ bk.stObsScenes }}" as="m" hint-placeholder-count="0"><button sc-camel-on-click="{{ m.onClick }}" disabled="{{ bk.stObsBusy }}" aria-pressed="{{ m.on }}" style="${pill};background:{{ m.bg }};color:{{ m.fg }}">{{ m.label }}</button></sc-for></div></sc-if>
    <sc-if value="{{ bk.stHasObsError }}"><span role="alert" style="font-size:11px;line-height:1.45;color:var(--red)">{{ bk.stObsError }}</span></sc-if>
    <span style="${note}">Stream keys live in Settings → Island Media Kit → Live stream keys, never in this panel or a chat.</span>
  </div></sc-if>
</div>`);
})();
