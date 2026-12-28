/* The panel's markup: header, menus and bars; each screen is its own template-*.js, put in at its @@IMK_PART_*@@. */
window.IMK_TEMPLATE=String.raw`

<div style="min-height:100vh;display:flex;flex-direction:column;background:var(--bg);color:var(--fg);font-family:var(--font-ui)">

<header class="imk-top" style="display:grid;grid-template-columns:minmax(max-content,1fr) auto minmax(max-content,1fr);align-items:center;gap:16px;padding:10px 16px;border-bottom:1px solid var(--border-subtle)">
  <div style="justify-self:start;position:relative;display:flex;align-items:center;gap:2px;border:1px solid var(--border);border-radius:4px;background:var(--card);padding:3px;min-width:0">
    <sc-if value="{{ hasProject }}">
      <input value="{{ projName }}" sc-camel-on-change="{{ onRename }}" sc-camel-spell-check="false" style="border:0;outline:none;background:transparent;color:var(--fg);font:inherit;font-size:13px;font-weight:600;padding:6px 8px;width:clamp(110px,16vw,240px);text-overflow:ellipsis;border-radius:2px" style-focus="background:var(--bg-hover)">
    </sc-if>
    <sc-if value="{{ noProject }}"><span style="font-size:13px;font-weight:600;padding:6px 8px;color:var(--muted);white-space:nowrap">No project open</span></sc-if>
    <button sc-camel-on-click="{{ toggleMenu }}" title="Switch project" style="border:0;cursor:pointer;background:transparent;color:var(--muted);font:inherit;font-size:12px;padding:6px 8px;border-radius:2px;display:flex;align-items:center;gap:6px;white-space:nowrap" style-hover="background:var(--bg-hover);color:var(--fg)">{{ projCountLabel }}<span style="font-size:9px">▼</span></button>
    <sc-if value="{{ menuOpen }}" leave="">
      <div sc-camel-on-click="{{ closeMenu }}" style="position:fixed;inset:0;z-index:20"></div>
      <div data-anim="menu" style="position:absolute;top:calc(100% + 6px);left:0;z-index:21;width:340px;max-width:calc(100vw - 32px);background:var(--card);border:1px solid var(--border);border-radius:4px;box-shadow:0 18px 40px color-mix(in srgb, var(--bg) 50%, transparent);padding:6px;display:flex;flex-direction:column;gap:2px">
        <div style="font-size:11px;color:var(--muted);text-transform:uppercase;letter-spacing:.06em;padding:8px 8px 4px">Saved projects</div>
        <sc-if value="{{ noProjects }}"><div style="font-size:12px;color:var(--muted);padding:10px 8px 12px;line-height:1.5">Nothing saved yet. Projects save automatically on this device.</div></sc-if>
        <div style="display:flex;flex-direction:column;gap:2px;max-height:min(320px, calc(100vh - 190px));overflow:auto">
          <sc-for list="{{ projList }}" as="p" hint-placeholder-count="0">
            <div sc-camel-on-click="{{ p.onOpen }}" style="display:flex;align-items:center;gap:10px;padding:7px 8px;border-radius:3px;cursor:pointer;background:{{ p.bg }}" style-hover="background:var(--bg-hover)">
              <div style="width:56px;aspect-ratio:16 / 9;border-radius:4px;overflow:hidden;background:var(--bg);border:1px solid var(--border);flex-shrink:0;position:relative">
                <sc-if value="{{ p.hasPreview }}"><img src="{{ p.preview }}" style="position:absolute;inset:0;width:100%;height:100%;object-fit:cover"></sc-if>
              </div>
              <div style="display:flex;flex-direction:column;gap:1px;min-width:0;flex:1"><span style="font-size:13px;font-weight:600;overflow:hidden;text-overflow:ellipsis;white-space:nowrap">{{ p.name }}</span><span style="font-size:11px;color:var(--muted)">{{ p.meta }}</span></div>
              <sc-if value="{{ p.current }}"><span style="width:6px;height:6px;border-radius:50%;background:var(--accent);flex-shrink:0"></span></sc-if>
              <button sc-camel-on-click="{{ p.onDelete }}" title="Delete project" style="border:0;background:transparent;color:var(--muted);font:inherit;font-size:16px;line-height:1;width:24px;height:24px;padding:0;border-radius:3px;cursor:pointer;flex-shrink:0" style-hover="color:var(--red);background:var(--bg-hover)">×</button>
            </div>
          </sc-for>
        </div>
        <div style="height:1px;background:var(--border-light);margin:4px 0"></div>
        <button sc-camel-on-click="{{ newProject }}" style="border:0;background:transparent;color:var(--fg);font:inherit;font-size:13px;font-weight:600;display:flex;align-items:center;justify-content:flex-start;width:100%;text-align:left;padding:8px;border-radius:3px;cursor:pointer;white-space:nowrap" style-hover="background:var(--bg-hover)">+ New project</button>
        <button sc-camel-on-click="{{ goHome }}" style="border:0;background:transparent;color:var(--muted);font:inherit;font-size:13px;font-weight:500;display:flex;align-items:center;justify-content:flex-start;width:100%;text-align:left;padding:8px;border-radius:3px;cursor:pointer;white-space:nowrap" style-hover="background:var(--bg-hover);color:var(--fg)">All projects</button>
      </div>
    </sc-if>
  </div>
  <div style="justify-self:center">
  <sc-if value="{{ hasProject }}">
  <nav style="display:flex;gap:4px;background:var(--card);border:1px solid var(--border);border-radius:4px;padding:3px">
    <sc-for list="{{ tabs }}" as="t" hint-placeholder-count="3">
      <button data-live-nav="" data-live-id="imk-tab-{{ t.key }}" sc-camel-on-click="{{ t.onClick }}" style="border:0;cursor:pointer;font:inherit;font-size:13px;font-weight:600;padding:7px 14px;border-radius:3px;background:{{ t.bg }};color:{{ t.color }};display:flex;gap:8px;align-items:center">{{ t.label }}<span data-count="" style="font-family:var(--font-mono);font-size:11px;opacity:.8">{{ t.count }}</span></button>
    </sc-for>
  </nav>
  </sc-if>
  </div>
  <div style="justify-self:end;position:relative;display:flex;align-items:center;gap:6px">
@@IMK_SLOT_header@@  <sc-if value="{{ hasProject }}">
    <div style="display:flex;align-items:stretch;height:34px;border:1px solid var(--border);border-radius:3px;background:var(--card);overflow:hidden">
      <button sc-camel-on-click="{{ histUndo }}" disabled="{{ cantUndo }}" title="{{ undoTitle }}" aria-label="Undo" style="border:0;background:transparent;color:{{ undoColor }};font:inherit;font-size:16px;width:32px;cursor:pointer;padding:0" style-hover="background:var(--bg-hover)">↶</button>
      <button sc-camel-on-click="{{ histRedo }}" disabled="{{ cantRedo }}" title="{{ redoTitle }}" aria-label="Redo" style="border:0;background:transparent;color:{{ redoColor }};font:inherit;font-size:16px;width:32px;cursor:pointer;padding:0" style-hover="background:var(--bg-hover)">↷</button>
      <button sc-camel-on-click="{{ toggleHist }}" title="Every change to the thumbnails and videos" style="border:0;border-left:1px solid var(--border);background:transparent;color:var(--fg);font:inherit;font-size:12px;font-weight:600;padding:0 10px;cursor:pointer;display:flex;align-items:center;gap:6px;white-space:nowrap" style-hover="background:var(--bg-hover)">History<span style="font-family:var(--font-mono);font-size:11px;color:var(--muted)">{{ histCount }}</span><span style="font-size:9px;color:var(--muted)">▼</span></button>
    </div>
    <button sc-camel-on-click="{{ saveNow }}" title="Projects save by themselves after each change · click to save now" style="border:1px solid var(--border);background:var(--card);color:var(--fg);font:inherit;font-size:12px;font-weight:600;height:34px;padding:0 12px;border-radius:3px;cursor:pointer;display:flex;align-items:center;gap:8px;white-space:nowrap" style-hover="border-color:var(--border-light)">
      <span style="width:7px;height:7px;border-radius:50%;background:{{ saveDot }}"></span>{{ saveLabel }}
    </button>
    <sc-if value="{{ histOpen }}" leave="">
      <div sc-camel-on-click="{{ closeHist }}" style="position:fixed;inset:0;z-index:20"></div>
      <div data-anim="menu" role="dialog" aria-label="History" style="position:absolute;z-index:21;background:var(--card);border:1px solid var(--border);border-radius:4px;box-shadow:0 18px 40px color-mix(in srgb, var(--bg) 50%, transparent);padding:6px;display:flex;flex-direction:column;gap:2px;top:calc(100% + 6px);right:0;width:400px;max-width:calc(100vw - 32px);gap:6px">
        <div style="display:flex;align-items:center;gap:8px;padding:6px 8px 0"><span style="flex:1;text-align:left;font-size:11px;color:var(--muted);text-transform:uppercase;letter-spacing:.06em">History</span><span style="font-size:11px;color:var(--muted)">Ctrl+Z undo · Ctrl+Y redo</span></div>
        <div style="display:flex;flex-wrap:wrap;gap:4px;padding:2px 6px 4px;justify-content:flex-start">
          <sc-for list="{{ histFilters }}" as="f" hint-placeholder-count="0"><button sc-camel-on-click="{{ f.onClick }}" style="border:1px solid {{ f.border }};background:{{ f.bg }};color:{{ f.color }};font:inherit;font-size:11px;font-weight:600;padding:4px 8px;border-radius:3px;cursor:pointer;white-space:nowrap;max-width:160px;overflow:hidden;text-overflow:ellipsis">{{ f.label }}<span style="font-family:var(--font-mono);opacity:.75;margin-left:6px">{{ f.count }}</span></button></sc-for>
        </div>
        <sc-if value="{{ histEmpty }}"><div style="font-size:12px;color:var(--muted);padding:6px 8px 10px;line-height:1.5;text-align:left">{{ histEmptyText }}</div></sc-if>
        <div style="display:flex;flex-direction:column;gap:1px;max-height:min(420px, calc(100vh - 200px));overflow:auto">
          <sc-for list="{{ histRows }}" as="h" hint-placeholder-count="0">
            <button sc-camel-on-click="{{ h.onClick }}" title="{{ h.title }}" style="border:0;background:{{ h.bg }};color:var(--fg);font:inherit;text-align:left;display:flex;align-items:flex-start;justify-content:flex-start;gap:10px;padding:7px 8px;border-radius:3px;cursor:pointer;width:100%;opacity:{{ h.opacity }}" style-hover="background:var(--bg-hover)">
              <span style="width:7px;height:7px;border-radius:50%;margin-top:5px;background:{{ h.dot }};flex-shrink:0"></span>
              <span style="display:flex;flex-direction:column;align-items:flex-start;gap:2px;min-width:0;flex:1;text-align:left">
                <span style="font-size:12px;font-weight:600;text-decoration:{{ h.strike }};max-width:100%;overflow:hidden;text-overflow:ellipsis;white-space:nowrap">{{ h.label }}</span>
                <span style="font-size:11px;color:var(--muted);max-width:100%;overflow:hidden;text-overflow:ellipsis;white-space:nowrap">{{ h.meta }}</span>
              </span>
              <sc-if value="{{ h.isCurrent }}"><span style="font-size:10px;font-weight:700;color:var(--accent);text-transform:uppercase;letter-spacing:.04em;margin-top:3px;flex-shrink:0">Now</span></sc-if>
            </button>
          </sc-for>
        </div>
        <div style="font-size:11px;color:var(--muted);padding:4px 8px 6px;text-align:left;line-height:1.45">Click a step to go back to it; click an undone step to bring it back. History is kept while Ducky is open.</div>
      </div>
    </sc-if>
  </sc-if>
  </div>
</header>
<sc-if value="{{ hasConfirmation }}" leave=""><div data-anim="bar" role="alertdialog" aria-label="Confirm action" style="display:flex;align-items:center;gap:12px;padding:12px 16px;background:var(--card);color:var(--fg);border-bottom:1px solid var(--border)"><span style="flex:1;font-size:13px">{{ confirmation }}</span><button sc-camel-on-click="{{ cancelConfirmation }}" style="background:transparent;color:var(--fg);border:1px solid var(--border);border-radius:3px;padding:6px 10px;font:inherit;cursor:pointer">Cancel</button><button sc-camel-on-click="{{ acceptConfirmation }}" style="background:var(--accent);color:var(--fg-inverse);border:0;border-radius:3px;padding:6px 10px;font:inherit;cursor:pointer">Confirm</button></div></sc-if>
<sc-if value="{{ isOpening }}" leave=""><div data-anim="opening" role="status" class="imk-opening"><div class="imk-opening-bar"></div><div class="imk-opening-text">{{ openingText }}</div></div></sc-if>
<sc-if value="{{ hasPanelError }}" leave=""><div data-anim="bar" role="alert" style="display:flex;align-items:center;gap:12px;padding:10px 16px;background:var(--red-dim);color:var(--fg);border-bottom:1px solid var(--red)"><span style="flex:1;min-width:0;font-size:12px">{{ panelError }}</span><button sc-camel-on-click="{{ dismissPanelError }}" aria-label="Dismiss error" style="background:transparent;color:var(--fg);border:1px solid var(--border);border-radius:3px;padding:4px 8px;font:inherit;cursor:pointer">Dismiss</button></div></sc-if>

@@IMK_PART_HOME@@

@@IMK_PART_THUMBS@@

@@IMK_PART_VIDEO@@

@@IMK_PART_RULES@@

@@IMK_PART_SUBMIT@@
@@IMK_SLOT_dialogs@@</div>
`;
