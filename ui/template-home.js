/* The project list. */
window.IMK_TEMPLATE=window.IMK_TEMPLATE.replace('@@IMK_PART_HOME@@',()=>String.raw`<sc-if value="{{ isHome }}">
<main data-anim="page" style="padding:28px 24px 48px;display:flex;flex-direction:column;gap:22px;max-width:1100px;width:100%;margin:0 auto">
  <div style="display:flex;align-items:flex-end;gap:12px;flex-wrap:wrap">
    <div style="display:flex;flex-direction:column;gap:6px"><h1 style="margin:0;font-size:22px;font-weight:700;letter-spacing:-0.02em">Projects</h1><p style="margin:0;font-size:13px;color:var(--muted)">One project per island: thumbnails, logo, trailer and gameplay. Saved on this device.</p></div>
    <button sc-camel-on-click="{{ newProject }}" style="margin-left:auto;border:0;background:var(--accent);color:var(--fg-inverse);font:inherit;font-size:13px;font-weight:700;padding:9px 14px;border-radius:3px;cursor:pointer;white-space:nowrap">+ New project</button>
  </div>
  <sc-if value="{{ noProjects }}">
    <div style="border:1.5px dashed var(--border-light);border-radius:2px;padding:48px 24px;display:flex;flex-direction:column;align-items:center;gap:10px;text-align:center">
      <div style="font-size:15px;font-weight:600">No projects yet</div>
      <div style="font-size:13px;color:var(--muted);max-width:380px;line-height:1.5;text-wrap:pretty">Create a project, drop in your key art and footage, and everything autosaves here.</div>
      <div style="display:flex;gap:8px;margin-top:6px;flex-wrap:wrap;justify-content:center">
        <button sc-camel-on-click="{{ newProject }}" style="border:0;background:var(--accent);color:var(--fg-inverse);font:inherit;font-size:13px;font-weight:700;padding:9px 14px;border-radius:3px;cursor:pointer;white-space:nowrap">Create project</button>
        <button sc-camel-on-click="{{ newSample }}" style="border:1px solid var(--border);background:transparent;color:var(--fg);font:inherit;font-size:13px;font-weight:600;padding:9px 14px;border-radius:3px;cursor:pointer;white-space:nowrap">Start from sample</button>
      </div>
    </div>
  </sc-if>
  <div style="display:grid;grid-template-columns:repeat(auto-fill,minmax(min(100%,240px),1fr));gap:16px">
    <sc-for list="{{ projList }}" as="p" hint-placeholder-count="0">
      <div style="display:flex;flex-direction:column;gap:10px;border:1px solid var(--border);border-radius:4px;background:var(--card);padding:10px">
        <div sc-camel-on-click="{{ p.onOpen }}" style="position:relative;aspect-ratio:16 / 9;border-radius:3px;overflow:hidden;background:var(--bg);cursor:pointer;display:grid;place-items:center">
          <sc-if value="{{ p.hasPreview }}"><img src="{{ p.preview }}" style="position:absolute;inset:0;width:100%;height:100%;object-fit:cover"></sc-if>
          <sc-if value="{{ p.noPreview }}"><span style="font-family:var(--font-mono);font-size:11px;color:var(--fg-dim)">No thumbnail yet</span></sc-if>
        </div>
        <div style="display:flex;flex-direction:column;gap:2px;padding:0 2px"><span style="font-size:14px;font-weight:600;overflow:hidden;text-overflow:ellipsis;white-space:nowrap">{{ p.name }}</span><span style="font-size:11px;color:var(--muted)">{{ p.meta }}</span></div>
        <div style="display:flex;gap:6px;padding:0 2px 2px">
          <button sc-camel-on-click="{{ p.onOpen }}" style="flex:1;border:1px solid var(--border);background:var(--bg-hover);color:var(--fg);font:inherit;font-size:12px;font-weight:600;padding:6px;border-radius:3px;cursor:pointer" style-hover="border-color:var(--accent)">Open</button>
          <button sc-camel-on-click="{{ p.onDup }}" style="border:1px solid var(--border);background:transparent;color:var(--muted);font:inherit;font-size:12px;padding:6px 10px;border-radius:3px;cursor:pointer" style-hover="color:var(--fg)">Duplicate</button>
          <button sc-camel-on-click="{{ p.onDelete }}" style="border:1px solid var(--border);background:transparent;color:var(--muted);font:inherit;font-size:12px;padding:6px 10px;border-radius:3px;cursor:pointer" style-hover="color:var(--red);border-color:var(--red-dim)">Delete</button>
        </div>
      </div>
    </sc-for>
  </div>
</main>
</sc-if>`);
