/* Video tab: rails, preview and where its parts go. */
window.IMK_TEMPLATE=window.IMK_TEMPLATE.replace('@@IMK_PART_VIDEO@@',()=>String.raw`<sc-if value="{{ isVideo }}">
<main data-anim="screen" ref="{{ mainRef }}" style="flex:1;display:flex;flex-direction:column;min-height:620px;background:var(--bg);position:relative">
  <sc-if value="{{ notFloat }}">
  <div style="flex:1 1 0;min-height:0;display:flex;overflow:clip;border-bottom:1px solid var(--border-subtle)">
    <nav style="position:relative;z-index:2;flex:0 0 66px;border-right:1px solid var(--border-subtle);display:flex;flex-direction:column;align-items:center;gap:2px;padding:6px 0;background:var(--sidebar);overflow:hidden auto;scrollbar-width:none">
      <sc-for list="{{ leftRail }}" as="r" hint-placeholder-count="5"><button data-live-nav="" data-live-id="imk-left-{{ r.key }}" sc-camel-on-click="{{ r.onClick }}" style="flex:0 1 52px;min-height:42px;width:56px;border:0;border-radius:3px;background:{{ r.bg }};color:{{ r.color }};cursor:pointer;font:inherit;display:flex;flex-direction:column;align-items:center;justify-content:center;gap:4px;padding:0" style-hover="background:var(--bg-hover)"><span style="font-size:17px;line-height:1;font-weight:700">{{ r.glyph }}</span><span style="font-size:10px;font-weight:600">{{ r.label }}</span></button></sc-for>
    </nav>
    @@IMK_PART_LIBRARY@@
    <section style="flex:1 1 auto;min-width:0;display:flex;flex-direction:column">
      <div style="display:flex;align-items:center;gap:8px;padding:7px 10px;border-bottom:1px solid var(--border-subtle);flex-wrap:wrap">
        <button sc-camel-on-click="{{ undo }}" title="Undo (⌘Z)" style="border:0;background:transparent;color:var(--fg-dim);font:inherit;font-size:12px;font-weight:600;height:28px;padding:0 9px;border-radius:3px;cursor:pointer;display:flex;align-items:center;gap:5px;white-space:nowrap;font-size:15px" style-hover="background:var(--bg-hover)">↶</button>
        <button sc-camel-on-click="{{ redo }}" title="Redo (⇧⌘Z)" style="border:0;background:transparent;color:var(--fg-dim);font:inherit;font-size:12px;font-weight:600;height:28px;padding:0 9px;border-radius:3px;cursor:pointer;display:flex;align-items:center;gap:5px;white-space:nowrap;font-size:15px" style-hover="background:var(--bg-hover)">↷</button>
        <div style="display:flex;gap:2px;background:var(--card);border:1px solid var(--border);border-radius:3px;padding:2px" title="Project size">
          <sc-for list="{{ aspectOpts }}" as="o" hint-placeholder-count="4"><button sc-camel-on-click="{{ o.onClick }}" style="border:0;cursor:pointer;font:inherit;font-size:11px;font-weight:600;padding:4px 8px;border-radius:2px;background:{{ o.bg }};color:{{ o.color }}">{{ o.label }}</button></sc-for>
        </div>
        <div style="display:flex;align-items:center;gap:6px;font-size:11px;color:var(--muted);width:150px"><span style="white-space:nowrap">Target {{ target }}s</span><input type="range" min="15" max="30" value="{{ target }}" sc-camel-on-change="{{ onTarget }}"></div>
        <div style="margin-left:auto;display:flex;gap:6px;align-items:center">
@@IMK_SLOT_stageBar@@          <sc-if value="{{ agentShown }}"><div title="{{ agentTitle }}" style="display:flex;align-items:center;gap:6px;height:30px;padding:0 4px 0 10px;border:1px solid {{ agentBorder }};border-radius:999px;background:{{ agentBg }};font-size:12px;white-space:nowrap;max-width:420px;min-width:0"><span style="width:8px;height:8px;border-radius:50%;background:{{ agentDot }};flex-shrink:0"></span><span style="font-weight:600;overflow:hidden;text-overflow:ellipsis;min-width:0">{{ agentLabel }}</span><button sc-camel-on-click="{{ agentWatch }}" title="Show the agent's chat" style="border:1px solid var(--border);background:transparent;color:var(--fg);font:inherit;font-size:11px;font-weight:700;height:22px;padding:0 10px;border-radius:999px;cursor:pointer">Watch</button><sc-if value="{{ agentRunning }}"><button sc-camel-on-click="{{ agentStop }}" title="Stop the agent" style="border:1px solid var(--border);background:transparent;color:var(--muted);font:inherit;font-size:11px;font-weight:700;height:22px;padding:0 10px;border-radius:999px;cursor:pointer" style-hover="color:var(--red)">Stop</button></sc-if><sc-if value="{{ agentDone }}"><button sc-camel-on-click="{{ agentDismiss }}" title="Hide" style="border:0;background:transparent;color:var(--muted);font:inherit;font-size:14px;width:22px;height:22px;border-radius:999px;cursor:pointer;padding:0">×</button></sc-if></div></sc-if>
          <button sc-camel-on-click="{{ openExport }}" title="Submission checks" style="border:1px solid var(--border);background:var(--card);color:var(--fg);font:inherit;font-size:12px;font-weight:600;height:30px;padding:0 10px;border-radius:3px;cursor:pointer;display:flex;align-items:center;gap:6px;white-space:nowrap"><span style="width:8px;height:8px;border-radius:50%;background:{{ checksDot }}"></span>{{ checksLabel }}</button>
          <button sc-camel-on-click="{{ openExport }}" style="border:0;background:var(--accent);color:var(--fg-inverse);font:inherit;font-size:12px;font-weight:700;height:30px;padding:0 14px;border-radius:3px;cursor:pointer;white-space:nowrap">Export</button>
        </div>
      </div>
      <div ref="{{ viewerRef }}" style="flex:1;min-height:0;position:relative;padding:14px;background:color-mix(in srgb, var(--fg) 7%, var(--bg));display:flex;align-items:center;justify-content:center">
        <canvas ref="{{ canvasRef }}" width="{{ cvW }}" height="{{ cvH }}" style="max-width:100%;max-height:100%;width:auto;height:auto;aspect-ratio:{{ cvAR }};display:block;background:var(--bg-panel);box-shadow:0 0 0 1px var(--border),0 10px 30px color-mix(in srgb, var(--bg) 45%, transparent)"></canvas>
@@IMK_SLOT_previewOverlay@@        <sc-if value="{{ analyzing }}">
          <div style="position:absolute;inset:0;background:color-mix(in srgb, var(--bg) 85%, transparent);display:flex;flex-direction:column;align-items:center;justify-content:center;gap:12px">
            <div style="font-size:14px;font-weight:600">{{ aStageLabel }}</div>
            <div style="width:min(60%,300px);height:4px;background:var(--border-light);border-radius:2px;overflow:hidden"><div style="height:100%;width:{{ aProgPct }};background:var(--accent)"></div></div>
            <div style="font-family:var(--font-mono);font-size:11px;color:var(--muted)">on-device · nothing uploaded</div>
          </div>
        </sc-if>
        <sc-if value="{{ recording }}"><div style="position:absolute;top:22px;left:22px;background:var(--red);color:var(--fg-inverse);font-size:11px;font-weight:700;padding:3px 8px;border-radius:4px">● REC {{ recPctLabel }}</div></sc-if>
        <sc-if value="{{ hasToast }}" leave=""><div data-anim="toast" style="position:absolute;left:50%;bottom:24px;z-index:4;transform:translateX(-50%);background:var(--fg);color:var(--bg);font-size:12px;font-weight:600;padding:7px 12px;border-radius:3px;white-space:nowrap">{{ toast }}</div></sc-if>
        <button sc-camel-on-click="{{ fullscreen }}" title="Fullscreen" style="position:absolute;right:14px;bottom:12px;width:30px;height:30px;border-radius:3px;border:1px solid var(--border);background:color-mix(in srgb, var(--bg) 85%, transparent);color:var(--fg);cursor:pointer;font:inherit;font-size:14px;padding:0">⛶</button>
      </div>
    </section>
    @@IMK_PART_INSPECTOR@@
    <nav style="position:relative;z-index:2;flex:0 0 62px;border-left:1px solid var(--border-subtle);display:flex;flex-direction:column;align-items:center;gap:2px;padding:6px 0;background:var(--sidebar);overflow:hidden auto;scrollbar-width:none">
      <sc-for list="{{ rightRail }}" as="r" hint-placeholder-count="0"><button data-live-nav="" data-live-id="imk-right-{{ r.key }}" sc-camel-on-click="{{ r.onClick }}" style="flex:0 1 50px;min-height:40px;width:52px;border:0;border-radius:3px;background:{{ r.bg }};color:{{ r.color }};cursor:pointer;font:inherit;display:flex;flex-direction:column;align-items:center;justify-content:center;gap:4px;padding:0" style-hover="background:var(--bg-hover)"><span style="font-size:15px;line-height:1;font-weight:700">{{ r.glyph }}</span><span style="font-size:9.5px;font-weight:600">{{ r.label }}</span></button></sc-for>
      <sc-if value="{{ noSel }}"><span style="font-size:10px;color:var(--fg-dim);text-align:center;padding:8px 6px;line-height:1.4">Select a clip</span></sc-if>
    </nav>
  </div>

  </sc-if>
  @@IMK_PART_TIMELINE@@<sc-if value="{{ isFloat }}">
    <div data-anim="menu" style="position:absolute;left:{{ fwL }};top:{{ fwT }};width:{{ fwW }};z-index:30;background:var(--card);border:1px solid var(--border);border-radius:4px;box-shadow:0 18px 50px color-mix(in srgb, var(--bg) 60%, transparent);overflow:hidden;display:flex;flex-direction:column">
      <div sc-camel-on-mouse-down="{{ onFwDrag }}" style="height:32px;display:flex;align-items:center;gap:8px;padding:0 6px 0 10px;cursor:move;border-bottom:1px solid var(--border-subtle);user-select:none">
        <span style="font-size:11px;font-weight:600;color:var(--muted)">Preview</span><span ref="{{ tcFloatRef }}" style="font-family:var(--font-mono);font-size:11px">{{ tcNow }}</span>
        <button sc-camel-on-click="{{ togglePlay }}" title="Play / pause (Space)" style="width:24px;height:24px;border-radius:50%;border:0;background:var(--fg);color:var(--bg);font:inherit;font-size:10px;font-weight:800;cursor:pointer;padding:0">{{ playGlyph }}</button>
        <button sc-camel-on-click="{{ dockPreview }}" title="Dock the preview back above the timeline" style="margin-left:auto;border:1px solid var(--border);background:transparent;color:var(--fg);font:inherit;font-size:11px;font-weight:600;height:24px;padding:0 9px;border-radius:3px;cursor:pointer">Dock</button>
      </div>
      <div style="position:relative;background:var(--bg);aspect-ratio:{{ cvAR }}">
        <canvas ref="{{ canvasRef }}" width="{{ cvW }}" height="{{ cvH }}" style="width:100%;height:100%;display:block"></canvas>
        <div sc-camel-on-mouse-down="{{ onFwResize }}" title="Drag to resize" style="position:absolute;right:0;bottom:0;width:18px;height:18px;cursor:nwse-resize;background:linear-gradient(135deg,transparent 55%,color-mix(in srgb, var(--fg) 70%, transparent) 55%)"></div>
      </div>
    </div>
  </sc-if>
  @@IMK_PART_WIZARD@@@@IMK_PART_EXPORT@@
</main>
</sc-if>`);
