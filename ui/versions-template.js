/* Markup of Versions: the button above the preview and the side by side comparison. */
window.IMKExt.part('stageBar',String.raw`<button sc-camel-on-click="{{ vrShow }}" title="This video in other formats, side by side (Shift+V)" style="border:1px solid var(--border);background:var(--card);color:var(--fg);font:inherit;font-size:12px;font-weight:600;height:30px;padding:0 10px;border-radius:3px;cursor:pointer;display:flex;align-items:center;gap:6px;white-space:nowrap" style-hover="background:var(--bg-hover)">Versions<sc-if value="{{ vrMany }}"><span style="font-family:var(--font-mono);font-size:11px;color:var(--muted)">{{ vrCount }}</span></sc-if></button>
`);
window.IMKExt.part('dialogs',String.raw`<sc-if value="{{ vrOpen }}" leave="">
<div data-anim="shade" sc-camel-on-click="{{ vrClose }}" style="position:fixed;inset:0;background:color-mix(in srgb, var(--bg) 65%, transparent);z-index:50;display:grid;place-items:center;padding:16px">
  <div role="dialog" aria-modal="true" aria-label="{{ vrTitle }}" sc-camel-on-click="{{ vrStop }}" style="width:min(1500px,100%);max-height:calc(100vh - 32px);overflow:auto;background:var(--card);border:1px solid var(--border);border-radius:4px;padding:16px;display:flex;flex-direction:column;gap:14px">
    <div style="display:flex;align-items:center;gap:12px">
      <div style="flex:1;min-width:0;display:flex;flex-direction:column;gap:2px"><span style="font-size:16px;font-weight:700;overflow:hidden;text-overflow:ellipsis;white-space:nowrap">{{ vrTitle }}</span><span style="font-size:12px;color:var(--muted)">{{ vrInfo }}</span></div>
      <button sc-camel-on-click="{{ vrPinToggle }}" title="Drag a box on the main video around what every format must show" style="border:1px solid var(--border);background:{{ vrPinBg }};color:{{ vrPinColor }};font:inherit;font-size:12px;font-weight:600;height:30px;padding:0 12px;border-radius:3px;cursor:pointer;white-space:nowrap">Mark what stays in</button>
      <sc-if value="{{ vrCanFrame }}"><button sc-camel-on-click="{{ vrFrame }}" disabled="{{ vrFraming }}" title="Frame the versions on show: marked boxes stay in, otherwise the crop follows what moves" style="border:1px solid var(--border);background:transparent;color:var(--fg);font:inherit;font-size:12px;font-weight:600;height:30px;padding:0 12px;border-radius:3px;cursor:pointer;white-space:nowrap" style-hover="background:var(--bg-hover)">{{ vrFrameLabel }}</button></sc-if>
      <sc-if value="{{ vrCanUp }}"><button sc-camel-on-click="{{ vrUp }}" title="See what changed in the main video and bring it to the versions on show" style="border:1px solid var(--border);background:transparent;color:var(--fg);font:inherit;font-size:12px;font-weight:600;height:30px;padding:0 12px;border-radius:3px;cursor:pointer;white-space:nowrap" style-hover="background:var(--bg-hover)">Update versions</button></sc-if>
      <button sc-camel-on-click="{{ vrClose }}" title="Close (Esc)" aria-label="Close" style="border:0;background:transparent;color:var(--muted);font:inherit;font-size:20px;line-height:1;width:32px;height:32px;border-radius:3px;cursor:pointer;padding:0" style-hover="background:var(--bg-hover);color:var(--fg)">×</button>
    </div>
    <div style="display:flex;align-items:center;gap:8px;flex-wrap:wrap">
      <div style="display:flex;gap:2px;background:var(--bg-panel);border-radius:3px;padding:2px">
        <sc-for list="{{ vrStrip }}" as="v" hint-placeholder-count="0"><button sc-camel-on-click="{{ v.onClick }}" title="{{ v.title }}" aria-pressed="{{ v.pressed }}" style="border:0;cursor:pointer;font:inherit;font-size:12px;font-weight:700;height:28px;padding:0 10px;border-radius:2px;background:{{ v.bg }};color:{{ v.color }};display:flex;align-items:center;gap:6px;white-space:nowrap">{{ v.label }}<span style="font-size:10px;font-weight:500;opacity:.8">{{ v.sub }}</span></button></sc-for>
      </div>
      <sc-for list="{{ vrAdd }}" as="a" hint-placeholder-count="0"><button sc-camel-on-click="{{ a.onClick }}" title="{{ a.title }}" style="border:1px dashed var(--border-light);background:transparent;color:var(--fg-dim);cursor:pointer;font:inherit;font-size:12px;font-weight:600;height:30px;padding:0 10px;border-radius:3px;white-space:nowrap" style-hover="background:var(--bg-hover);color:var(--fg)">{{ a.label }}</button></sc-for>
      <div style="margin-left:auto;display:flex;align-items:center;gap:8px;flex-wrap:wrap"><span style="font-size:11px;color:var(--muted)">{{ vrFeedNote }}</span><span style="font-size:12px;font-weight:600">Safe area</span>
        <div style="display:flex;gap:2px;background:var(--bg-panel);border-radius:3px;padding:2px">
          <sc-for list="{{ vrFeeds }}" as="o" hint-placeholder-count="0"><button sc-camel-on-click="{{ o.onClick }}" style="border:0;cursor:pointer;font:inherit;font-size:11px;font-weight:600;height:24px;padding:0 8px;border-radius:2px;background:{{ o.bg }};color:{{ o.color }};white-space:nowrap">{{ o.label }}</button></sc-for>
        </div>
      </div>
    </div>
    <sc-if value="{{ vrUpOpen }}" leave=""><div data-anim="bar" role="region" aria-label="Update versions" style="display:flex;flex-direction:column;gap:10px;background:var(--bg-panel);border-radius:4px;padding:12px 14px">
      <div style="display:flex;align-items:center;gap:10px;flex-wrap:wrap"><span style="flex:1;min-width:160px;font-size:13px;font-weight:700">{{ vrUpTitle }}</span>
        <sc-if value="{{ vrUpAsk }}"><div style="display:flex;align-items:center;gap:8px"><span style="font-size:12px;color:var(--muted)">Changed on both sides</span><div style="display:flex;gap:2px"><sc-for list="{{ vrUpChoices }}" as="o" hint-placeholder-count="0"><button sc-camel-on-click="{{ o.onClick }}" style="border:0;cursor:pointer;font:inherit;font-size:11px;font-weight:600;height:26px;padding:0 9px;border-radius:2px;background:{{ o.bg }};color:{{ o.color }};white-space:nowrap">{{ o.label }}</button></sc-for></div></div></sc-if>
        <sc-if value="{{ vrUpCan }}"><button sc-camel-on-click="{{ vrUpTake }}" style="border:0;background:var(--accent);color:var(--fg-inverse);font:inherit;font-size:12px;font-weight:700;height:30px;padding:0 14px;border-radius:3px;cursor:pointer;white-space:nowrap">Update the ones on show</button></sc-if>
        <button sc-camel-on-click="{{ vrUpHide }}" style="border:0;background:transparent;color:var(--muted);font:inherit;font-size:12px;font-weight:600;height:30px;padding:0 8px;border-radius:3px;cursor:pointer" style-hover="background:var(--bg-hover);color:var(--fg)">Hide</button>
      </div>
      <sc-if value="{{ vrUpHasError }}"><span role="alert" style="font-size:12px;color:var(--red)">{{ vrUpError }}</span></sc-if>
      <div style="display:flex;gap:24px;flex-wrap:wrap;max-height:180px;overflow:auto"><sc-for list="{{ vrUpRows }}" as="u" hint-placeholder-count="0"><div style="display:flex;flex-direction:column;gap:3px;min-width:180px"><span style="font-size:12px;font-weight:700">{{ u.format }}</span>
        <sc-for list="{{ u.lines }}" as="l" hint-placeholder-count="0"><span style="font-size:12px">{{ l.name }} <span style="color:{{ l.color }}">{{ l.what }}</span></span></sc-for><span style="font-size:11px;color:var(--muted)">{{ u.more }}</span></div></sc-for></div>
    </div></sc-if>
    <div style="display:flex;align-items:flex-start;gap:14px;width:{{ vrWidth }};margin:0 auto">
      <sc-for list="{{ vrCards }}" as="v" hint-placeholder-count="0"><div data-version="{{ v.format }}" style="flex:{{ v.grow }} 1 0;min-width:0;display:flex;flex-direction:column;gap:8px">
        <div style="position:relative;background:var(--bg);aspect-ratio:{{ v.ar }};overflow:hidden">
          <canvas ref="{{ v.ref }}" width="{{ v.w }}" height="{{ v.h }}" aria-label="{{ v.name }}" style="width:100%;height:100%;display:block"></canvas>
          <sc-for list="{{ v.zones }}" as="z" hint-placeholder-count="0"><div data-zone="" style="position:absolute;left:{{ z.l }};top:{{ z.t }};width:{{ z.w }};height:{{ z.h }};background:color-mix(in srgb, var(--red) 34%, transparent);color:var(--fg);font-size:10px;font-weight:600;display:grid;place-items:center;text-align:center;overflow:hidden;pointer-events:none">{{ z.label }}</div></sc-for>
          <sc-if value="{{ v.pin }}"><div data-pin="" sc-camel-on-pointer-down="{{ onPinDown }}" sc-camel-on-pointer-move="{{ onPinMove }}" sc-camel-on-pointer-up="{{ onPinUp }}" style="position:absolute;inset:0;cursor:crosshair;touch-action:none"><sc-for list="{{ vrPinRects }}" as="b" hint-placeholder-count="0"><div data-box="" style="position:absolute;left:{{ b.l }};top:{{ b.t }};width:{{ b.w }};height:{{ b.h }};outline:2px solid {{ b.color }};pointer-events:none"><span style="position:absolute;left:0;bottom:100%;font-size:10px;font-weight:700;color:{{ b.color }};white-space:nowrap">{{ b.name }}</span></div></sc-for></div></sc-if>
        </div>
        <div style="display:flex;align-items:center;gap:6px;flex-wrap:wrap">
          <span title="{{ v.name }}" style="font-size:13px;font-weight:700">{{ v.format }}</span><sc-if value="{{ v.isMain }}"><span style="font-size:11px;color:var(--muted)">{{ v.role }}</span></sc-if><span style="font-family:var(--font-mono);font-size:11px;color:var(--muted)">{{ v.length }}</span>
          <div style="margin-left:auto;display:flex;align-items:center;gap:2px">
            <button sc-camel-on-click="{{ v.onHear }}" title="{{ v.hearTitle }}" aria-label="{{ v.hearTitle }}" style="border:0;background:transparent;font:inherit;font-size:13px;width:26px;height:26px;border-radius:3px;cursor:pointer;padding:0;color:var(--fg)" style-hover="background:var(--bg-hover)">{{ v.hearGlyph }}</button>
            <button sc-camel-on-click="{{ v.onEdit }}" title="Open this version in the editor" style="border:0;background:transparent;font:inherit;font-size:12px;font-weight:600;height:26px;padding:0 8px;border-radius:3px;cursor:pointer;color:var(--fg)" style-hover="background:var(--bg-hover)">Edit</button>
          </div>
        </div>
        <sc-if value="{{ v.pin }}"><div style="display:flex;flex-wrap:wrap;align-items:center;gap:4px"><span style="font-size:11px;color:var(--muted)">Drag on the picture. Pick a box to follow it at another moment.</span>
          <sc-for list="{{ vrPinBoxes }}" as="k" hint-placeholder-count="0"><span style="display:flex;align-items:center;background:{{ k.bg }};border-radius:3px"><button sc-camel-on-click="{{ k.onPick }}" title="{{ k.title }}" style="border:0;background:transparent;color:var(--fg);font:inherit;font-size:11px;font-weight:600;height:24px;padding:0 4px 0 7px;cursor:pointer">{{ k.name }}</button><button sc-camel-on-click="{{ k.onDrop }}" title="Take this box away" aria-label="Take this box away" style="border:0;background:transparent;color:var(--muted);font:inherit;font-size:14px;width:22px;height:24px;cursor:pointer;padding:0" style-hover="color:var(--red)">×</button></span></sc-for></div></sc-if>
        <span style="font-size:11px;color:var(--muted)">{{ v.said }} <span style="color:var(--amber)">{{ v.bad }}</span></span>
        <div style="display:flex;flex-wrap:wrap;gap:4px">
          <sc-for list="{{ v.parts }}" as="p" hint-placeholder-count="0"><button sc-camel-on-click="{{ p.onClick }}" title="{{ p.title }}" aria-label="{{ p.title }}" style="border:0;background:{{ p.bg }};color:{{ p.color }};font:inherit;font-size:11px;font-weight:600;height:24px;padding:0 7px;border-radius:3px;cursor:pointer;display:flex;align-items:center;gap:4px;white-space:nowrap" style-hover="background:var(--bg-hover)"><span style="font-size:11px;line-height:1">{{ p.icon }}</span>{{ p.label }}<sc-if value="{{ p.differs }}"><span style="width:6px;height:6px;border-radius:50%;background:var(--accent)"></span></sc-if></button></sc-for>
        </div>
        <sc-if value="{{ v.canFree }}"><div style="display:flex;align-items:center;gap:8px;min-height:24px">
          <button sc-camel-on-click="{{ v.onFree }}" title="{{ v.freeTitle }}" style="border:0;background:transparent;color:var(--fg-dim);font:inherit;font-size:11px;font-weight:600;height:24px;padding:0 7px;border-radius:3px;cursor:pointer;white-space:nowrap" style-hover="background:var(--bg-hover)">{{ v.freeLabel }}</button>
          <sc-if value="{{ v.loose }}"><input type="range" min="0" max="{{ v.max }}" step="0.01" value="{{ v.own }}" aria-label="Time of this version" sc-camel-on-change="{{ v.onOwn }}" style="flex:1;min-width:0"><span style="font-family:var(--font-mono);font-size:11px;color:var(--muted)">{{ v.ownLabel }}</span></sc-if>
        </div></sc-if>
      </div></sc-for>
    </div>
    <div style="display:flex;align-items:center;gap:12px">
      <button sc-camel-on-click="{{ vrToggle }}" title="Play or pause all (Space)" aria-label="{{ vrPlayLabel }}" style="width:36px;height:36px;border-radius:50%;border:0;background:var(--accent);color:var(--fg-inverse);font:inherit;font-size:13px;font-weight:800;cursor:pointer;padding:0;flex-shrink:0">{{ vrGlyph }}</button>
      <span style="font-family:var(--font-mono);font-size:12px;white-space:nowrap">{{ vrTime }}</span>
      <input type="range" min="0" max="{{ vrMax }}" step="0.01" value="{{ vrT }}" aria-label="Time of all versions" sc-camel-on-change="{{ vrSeek }}" style="flex:1">
      <span style="font-family:var(--font-mono);font-size:12px;color:var(--muted);white-space:nowrap">{{ vrEnd }}</span>
    </div>
  </div>
</div></sc-if>
`);
