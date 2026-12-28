/* Timeline: tools, ruler, tracks and zoom. */
window.IMK_TEMPLATE=window.IMK_TEMPLATE.replace('@@IMK_PART_TIMELINE@@',()=>String.raw`<div style="flex:{{ tlFlex }};display:flex;flex-direction:column;min-height:0;background:var(--bg-panel)">
    <div sc-camel-on-mouse-down="{{ onSplitDown }}" title="Drag to resize the timeline" style="flex:0 0 8px;cursor:row-resize;display:flex;align-items:center;justify-content:center;border-top:1px solid var(--border-subtle)" style-hover="background:color-mix(in srgb, var(--bg) 8%, transparent)"><div style="width:44px;height:3px;border-radius:2px;background:var(--muted)"></div></div>
    <div style="display:flex;align-items:center;gap:4px;padding:5px 10px;flex-wrap:wrap">
      <div style="display:flex;gap:2px;flex:1 1 auto;min-width:0;flex-wrap:wrap">
        <sc-for list="{{ tlTools }}" as="b" hint-placeholder-count="7"><button sc-camel-on-click="{{ b.onClick }}" title="{{ b.title }}" style="border:0;background:transparent;color:var(--fg-dim);font:inherit;font-size:12px;font-weight:600;height:28px;padding:0 9px;border-radius:3px;cursor:pointer;display:flex;align-items:center;gap:5px;white-space:nowrap;background:{{ b.bg }};color:{{ b.color }}" style-hover="background:var(--bg-hover)"><span style="font-size:13px">{{ b.glyph }}</span>{{ b.label }}</button></sc-for>
      </div>
      <div style="display:flex;align-items:center;gap:4px">
        <sc-for list="{{ transport }}" as="b" hint-placeholder-count="5"><button sc-camel-on-click="{{ b.onClick }}" title="{{ b.title }}" style="border:0;width:{{ b.w }};height:{{ b.w }};border-radius:50%;background:{{ b.bg }};color:{{ b.color }};font:inherit;font-size:12px;font-weight:700;cursor:pointer;padding:0" style-hover="filter:brightness(1.25)">{{ b.label }}</button></sc-for>
        <span ref="{{ tcRef }}" style="font-family:var(--font-mono);font-size:12px;margin-left:8px;font-weight:500">{{ tcNow }}</span><span style="font-family:var(--font-mono);font-size:12px;color:var(--fg-dim)">/ {{ tcDur }}</span>
      </div>
      <div style="display:flex;gap:2px;flex:1 1 auto;justify-content:flex-end;min-width:0;flex-wrap:wrap">
        <sc-for list="{{ tlToggles }}" as="b" hint-placeholder-count="4"><button sc-camel-on-click="{{ b.onClick }}" title="{{ b.title }}" style="border:0;background:transparent;color:var(--fg-dim);font:inherit;font-size:12px;font-weight:600;height:28px;padding:0 9px;border-radius:3px;cursor:pointer;display:flex;align-items:center;gap:5px;white-space:nowrap;background:{{ b.bg }};color:{{ b.color }}" style-hover="background:var(--bg-hover)"><span style="font-size:13px">{{ b.glyph }}</span>{{ b.label }}</button></sc-for>
      </div>
    </div>
    <div style="flex:1;min-height:0;position:relative">
      <div data-heads="1" sc-camel-on-wheel="{{ onHeadWheel }}" style="position:absolute;left:0;top:30px;bottom:0;width:{{ headW }};overflow:hidden;user-select:none">
        <div ref="{{ headRef }}">
          <sc-for list="{{ laneRows }}" as="tr" hint-placeholder-count="3">
            <div style="height:{{ tr.h }};padding:{{ tr.pad }} 0 {{ tr.pad }} 8px">
              <sc-if value="{{ tr.isHead }}"><div data-head="{{ tr.id }}" sc-camel-on-mouse-down="{{ tr.onHead }}" style="position:relative;height:100%;display:flex;align-items:center;gap:5px;padding:0 5px 0 7px;border-radius:3px;background:var(--bg-hover);cursor:grab;overflow:hidden;opacity:{{ tr.headDim }};box-shadow:{{ tr.line }}">
                <button sc-camel-on-click="{{ tr.onDot }}" title="Track colour" aria-label="Track colour" style="flex:0 0 12px;width:12px;height:12px;border:0;border-radius:50%;padding:0;cursor:pointer;background:{{ tr.dot }}"></button>
                <sc-if value="{{ tr.editing }}"><input aria-label="Track name" sc-camel-auto-focus="{{ true }}" sc-camel-default-value="{{ tr.name }}" sc-camel-on-blur="{{ tr.onNamed }}" sc-camel-on-key-down="{{ tr.onNameKey }}" sc-camel-max-length="60" style="flex:1;min-width:0;height:22px;border:1px solid var(--accent);border-radius:3px;background:var(--input-bg);color:var(--fg);font:inherit;font-size:11px;padding:0 5px;outline:none"></sc-if>
                <sc-if value="{{ tr.naming }}"><div data-name="1" sc-camel-on-double-click="{{ tr.onName }}" title="Double click to rename, drag to reorder" style="flex:1;min-width:0;overflow:hidden;text-overflow:ellipsis;white-space:nowrap;font-size:11px;font-weight:600;color:var(--fg)">{{ tr.name }}</div></sc-if>
                <sc-if value="{{ tr.notPicking }}"><div style="display:flex;flex:none"><sc-for list="{{ tr.btns }}" as="b" hint-placeholder-count="5"><button data-switch="{{ b.key }}" sc-camel-on-click="{{ b.onClick }}" title="{{ b.title }}" aria-label="{{ b.title }}" aria-pressed="{{ b.on }}" style="width:20px;height:20px;border:0;border-radius:3px;padding:0;display:grid;place-items:center;cursor:pointer;font:inherit;font-size:10px;font-weight:700;background:{{ b.bg }};color:{{ b.color }}" style-hover="filter:brightness(1.25)"><sc-if value="{{ b.hasIcon }}"><svg viewBox="0 0 16 16" width="14" height="14" style="fill:none;stroke:currentColor;stroke-width:1.4;stroke-linecap:round;stroke-linejoin:round"><path d="{{ b.d }}"></path></svg></sc-if>{{ b.label }}</button></sc-for></div></sc-if>
                <sc-if value="{{ tr.picking }}"><div style="display:flex;flex:none;gap:4px"><sc-for list="{{ tr.swatches }}" as="q" hint-placeholder-count="7"><button sc-camel-on-click="{{ q.onClick }}" title="{{ q.label }}" aria-label="{{ q.label }}" style="width:12px;height:12px;border:0;border-radius:50%;padding:0;cursor:pointer;background:{{ q.c }};box-shadow:{{ q.ring }}"></button></sc-for></div></sc-if>
@@IMK_SLOT_laneHeader@@                <div data-size="1" sc-camel-on-mouse-down="{{ tr.onSize }}" sc-camel-on-double-click="{{ tr.onAutoSize }}" title="Drag to change the height, double click to reset" style="position:absolute;left:0;right:0;bottom:0;height:5px;cursor:ns-resize"></div>
              </div></sc-if>
            </div>
          </sc-for>
        </div>
      </div>
      <div ref="{{ tlRef }}" sc-camel-on-scroll="{{ onTlScroll }}" sc-camel-on-mouse-move="{{ onTlMove }}" sc-camel-on-mouse-leave="{{ onTlLeave }}" style="position:absolute;inset:0 0 0 {{ headW }};overflow:auto;user-select:none;scrollbar-width:none;overscroll-behavior:contain">
        <div sc-camel-on-mouse-down="{{ onTlDown }}" style="position:relative;width:{{ tlWidth }};min-width:100%;min-height:100%;padding-bottom:44px">
          <div style="display:flex;height:30px;position:sticky;top:0;z-index:6;background:var(--bg-panel)">
            <div style="flex:0 0 20px;position:sticky;left:0;z-index:7;background:var(--bg-panel)"></div>
            <div sc-camel-on-mouse-down="{{ onRulerDown }}" style="position:relative;flex:1;cursor:ew-resize">
              <sc-for list="{{ inOutBand }}" as="r" hint-placeholder-count="0"><div style="position:absolute;top:6px;height:18px;left:{{ r.left }};width:{{ r.width }};background:color-mix(in srgb, var(--bg) 12%, transparent);border-radius:4px;pointer-events:none"></div></sc-for>
              <sc-for list="{{ ticks }}" as="k" hint-placeholder-count="0"><div style="position:absolute;top:0;bottom:0;left:{{ k.left }};transform:translateX(-50%);font-family:var(--font-mono);font-size:10px;color:var(--muted);display:flex;align-items:center;pointer-events:none">{{ k.label }}</div></sc-for>
              <sc-for list="{{ dots }}" as="k" hint-placeholder-count="0"><div style="position:absolute;top:14px;left:{{ k.left }};width:2px;height:2px;border-radius:50%;background:var(--muted);pointer-events:none"></div></sc-for>
              <sc-for list="{{ markerList }}" as="mk" hint-placeholder-count="0"><div style="position:absolute;top:2px;left:{{ mk.left }};width:8px;height:8px;margin-left:-4px;background:var(--green);transform:rotate(45deg);pointer-events:none"></div></sc-for>
              <sc-if value="{{ hasHover }}"><div style="position:absolute;top:5px;left:{{ hoverX }};transform:translateX(-50%);background:var(--bg);border:1px solid var(--border);color:var(--fg);font-family:var(--font-mono);font-size:10px;padding:2px 6px;border-radius:2px;pointer-events:none;white-space:nowrap;z-index:2">{{ hoverLabel }}</div></sc-if>
              <div ref="{{ phDotRef }}" style="position:absolute;top:7px;left:{{ playheadX }};width:15px;height:15px;margin-left:-7.5px;border-radius:50%;background:var(--fg);box-shadow:0 1px 4px color-mix(in srgb, var(--bg) 60%, transparent);pointer-events:none;z-index:3"></div>
              <div ref="{{ phTagRef }}" style="position:absolute;top:6px;left:{{ playheadX }};margin-left:12px;background:var(--accent);color:var(--fg-inverse);font-family:var(--font-mono);font-size:10px;padding:2px 6px;border-radius:2px;pointer-events:none;white-space:nowrap;z-index:3">{{ phLabel }}</div>
            </div>
          </div>
          <sc-for list="{{ laneRows }}" as="tr" hint-placeholder-count="3">
            <div data-track="{{ tr.id }}" style="display:flex;height:{{ tr.h }};padding:{{ tr.pad }} 12px {{ tr.pad }} 0">
              <div style="flex:0 0 20px"></div>
              <div data-lane="1" sc-camel-on-drag-over="{{ prevent }}" sc-camel-on-drop="{{ tr.onDrop }}" style="position:relative;flex:1;background:{{ tr.bg }};border-radius:3px;border:{{ tr.border }}">
                <sc-if value="{{ tr.empty }}"><div style="position:absolute;left:12px;top:50%;transform:translateY(-50%);font-size:11px;color:var(--muted);pointer-events:none;white-space:nowrap">{{ tr.hint }}</div></sc-if>
                <sc-for list="{{ tr.gaps }}" as="g" hint-placeholder-count="0"><div sc-camel-on-mouse-down="{{ g.onDown }}" title="Delete this gap" style="position:absolute;top:0;bottom:0;left:{{ g.left }};width:{{ g.width }};border-radius:3px;background:repeating-linear-gradient(135deg,color-mix(in srgb, var(--fg) 6%, transparent) 0 6px,transparent 6px 12px);display:grid;place-items:center;color:var(--muted);font-size:13px;cursor:pointer" style-hover="background:repeating-linear-gradient(135deg,color-mix(in srgb, var(--bg) 20%, transparent) 0 6px,transparent 6px 12px);color:var(--red)">{{ g.icon }}</div></sc-for>
                <sc-for list="{{ tr.clips }}" as="c" hint-placeholder-count="0">
                  <div data-clip="{{ c.cid }}" sc-camel-on-mouse-down="{{ c.onDown }}" style="position:absolute;top:0;bottom:0;left:{{ c.left }};width:{{ c.width }};background:{{ c.bg }};border-radius:3px;overflow:hidden;cursor:{{ c.cursor }};opacity:{{ c.dim }};box-shadow:{{ c.ring }}">
                    <sc-if value="{{ c.isFilm }}"><div style="position:absolute;inset:0;display:flex;pointer-events:none"><sc-for list="{{ c.tiles }}" as="ti" hint-placeholder-count="0"><div style="position:absolute;left:{{ ti.left }};top:0;bottom:0;width:80px;background-image:{{ ti.img }};background-size:cover;background-position:center;border-right:1px solid color-mix(in srgb, var(--bg) 30%, transparent)"></div></sc-for></div></sc-if>
                    <sc-if value="{{ c.hasWave }}"><div style="position:absolute;left:0;right:0;bottom:0;height:{{ c.waveH }};background-color:{{ c.waveBg }};background-image:{{ c.wave }};background-size:{{ c.waveSize }};background-position:{{ c.wavePos }};background-repeat:no-repeat;pointer-events:none"></div></sc-if>
                    <div style="position:absolute;left:0;top:0;bottom:0;width:{{ c.fadeInW }};background:linear-gradient(to bottom right,color-mix(in srgb, var(--bg) 65%, transparent) 50%,transparent 50%);pointer-events:none"></div>
                    <div style="position:absolute;right:0;top:0;bottom:0;width:{{ c.fadeOutW }};background:linear-gradient(to bottom left,color-mix(in srgb, var(--bg) 65%, transparent) 50%,transparent 50%);pointer-events:none"></div>
                    <sc-for list="{{ c.flags }}" as="fl" hint-placeholder-count="0"><div style="position:absolute;top:0;height:3px;left:{{ fl.left }};width:{{ fl.width }};background:var(--red);pointer-events:none"></div></sc-for>
                    <div style="position:relative;display:flex;align-items:center;gap:6px;padding:0 12px;height:{{ c.labelH }};background:{{ c.labelBg }};font-size:11px;font-weight:600;color:var(--fg-inverse);white-space:nowrap;overflow:hidden;text-shadow:0 1px 2px color-mix(in srgb, var(--bg) 70%, transparent);pointer-events:none"><span style="opacity:.85">{{ c.icon }}</span>{{ c.label }}<span style="font-weight:400;opacity:.7">{{ c.sub }}</span><sc-if value="{{ c.hasFx }}"><span style="color:var(--accent)">{{ c.fx }}</span></sc-if></div>
@@IMK_SLOT_clip@@                    <div sc-camel-on-mouse-down="{{ c.onTrimL }}" style="position:absolute;left:0;top:0;bottom:0;width:9px;cursor:ew-resize;display:flex;align-items:center;justify-content:center"><sc-if value="{{ c.sel }}"><div style="width:4px;height:60%;max-height:28px;border-radius:2px;background:var(--accent)"></div></sc-if></div>
                    <div sc-camel-on-mouse-down="{{ c.onTrimR }}" style="position:absolute;right:0;top:0;bottom:0;width:9px;cursor:ew-resize;display:flex;align-items:center;justify-content:center"><sc-if value="{{ c.sel }}"><div style="width:4px;height:60%;max-height:28px;border-radius:2px;background:var(--accent)"></div></sc-if></div>
                  </div>
                </sc-for>
                <sc-for list="{{ tr.joins }}" as="j" hint-placeholder-count="0"><div sc-camel-on-mouse-down="{{ j.onDown }}" title="{{ j.title }}" style="position:absolute;top:50%;left:{{ j.left }};width:20px;height:20px;margin:-10px 0 0 -10px;border-radius:2px;background:{{ j.bg }};color:{{ j.fg }};border:1.5px solid var(--fg);z-index:2;display:grid;place-items:center;font-size:10px;font-weight:800;cursor:pointer">{{ j.glyph }}</div></sc-for>
              </div>
            </div>
          </sc-for>
          <div ref="{{ phLineRef }}" style="position:absolute;top:22px;bottom:0;left:{{ playheadLineX }};width:2px;margin-left:-1px;background:var(--fg);z-index:3;pointer-events:none"></div>
          <sc-if value="{{ hasHover }}"><div style="position:absolute;top:30px;bottom:0;left:{{ hoverLineX }};width:1px;background:color-mix(in srgb, var(--fg) 35%, transparent);z-index:3;pointer-events:none"></div></sc-if>
          <sc-if value="{{ hasSnap }}"><div style="position:absolute;top:30px;bottom:0;left:{{ snapLineX }};width:1px;background:var(--accent);z-index:3;pointer-events:none"></div></sc-if>
          <sc-if value="{{ hasMarq }}"><div style="position:absolute;left:{{ mqL }};top:{{ mqT }};width:{{ mqW }};height:{{ mqH }};border:1px solid var(--accent);background:color-mix(in srgb, var(--bg) 8%, transparent);border-radius:4px;z-index:5;pointer-events:none"></div></sc-if>
        </div>
      </div>
      <sc-if value="{{ hasHScroll }}"><div sc-camel-on-mouse-down="{{ onTrackDown }}" style="position:absolute;left:{{ headScrollLeft }};right:270px;bottom:14px;height:10px;z-index:8;cursor:pointer;border-radius:2px" style-hover="background:color-mix(in srgb, var(--fg) 4%, transparent)"><div sc-camel-on-mouse-down="{{ onThumbDown }}" style="position:absolute;top:2px;height:6px;left:{{ thumbL }};width:{{ thumbW }};min-width:24px;border-radius:3px;background:var(--muted);cursor:grab" style-hover="background:var(--muted)"></div></div></sc-if>
      <div style="position:absolute;right:14px;bottom:10px;display:flex;align-items:center;gap:2px;background:var(--bg-hover);border:1px solid var(--border);border-radius:3px;padding:3px;z-index:8">
        <button sc-camel-on-click="{{ zoomOut }}" title="Zoom out (−)" style="border:0;background:transparent;color:var(--fg-dim);font:inherit;font-size:12px;font-weight:600;height:28px;padding:0 9px;border-radius:3px;cursor:pointer;display:flex;align-items:center;gap:5px;white-space:nowrap;height:26px;font-size:14px" style-hover="background:var(--border-light)">−</button>
        <input type="range" min="{{ zoomLo }}" max="{{ zoomHi }}" step="0.01" value="{{ zoomAtNow }}" sc-camel-on-change="{{ onZoom }}" style="width:90px;margin:0 4px">
        <button sc-camel-on-click="{{ zoomIn }}" title="Zoom in (+)" style="border:0;background:transparent;color:var(--fg-dim);font:inherit;font-size:12px;font-weight:600;height:28px;padding:0 9px;border-radius:3px;cursor:pointer;display:flex;align-items:center;gap:5px;white-space:nowrap;height:26px;font-size:14px" style-hover="background:var(--border-light)">+</button>
        <button sc-camel-on-click="{{ zoomFit }}" title="Fit timeline" style="border:0;background:transparent;color:var(--fg-dim);font:inherit;font-size:12px;font-weight:600;height:28px;padding:0 9px;border-radius:3px;cursor:pointer;display:flex;align-items:center;gap:5px;white-space:nowrap;height:26px" style-hover="background:var(--border-light)">↔ Fit</button>
      </div>
    </div>
@@IMK_SLOT_belowTimeline@@  </div>

  `);
