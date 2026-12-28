/* Submission tab: the deliveries (ui/delivery.js), what other features add, then Epic's own package. */
(()=>{
const pill='border:1px solid var(--border);border-radius:999px;background:var(--card);color:var(--fg);font:inherit;font-size:12px;font-weight:600;padding:6px 12px;cursor:pointer;white-space:nowrap';
const main='border:1px solid transparent;border-radius:999px;background:var(--accent);color:var(--fg-inverse);font:inherit;font-size:12px;font-weight:700;padding:8px 15px;cursor:pointer;white-space:nowrap';
const field='background:var(--bg);border:1px solid var(--border);border-radius:10px;color:var(--fg);font:inherit;font-size:13px;padding:8px 11px;outline:none;min-width:0';
const pick=(value,change,list,title)=>`<sc-raw-select value="{{ r.${value} }}" sc-camel-on-change="{{ r.${change} }}" title="${title}" aria-label="${title}" style="${pill};max-width:240px"><sc-for list="{{ r.${list} }}" as="op" hint-placeholder-count="0"><option value="{{ op.v }}">{{ op.label }}</option></sc-for></sc-raw-select>`;
const findings=list=>`<sc-for list="{{ r.${list} }}" as="f" hint-placeholder-count="0"><div style="display:flex;align-items:baseline;gap:8px;font-size:12px;line-height:1.45">
        <sc-if value="{{ f.jump }}"><button sc-camel-on-click="{{ f.go }}" title="Open this frame" style="border:0;background:transparent;font:inherit;text-align:left;padding:0;cursor:pointer;color:{{ f.color }}" style-hover="text-decoration:underline"><b style="font-family:var(--font-mono);font-weight:600">{{ f.time }}</b>&nbsp; {{ f.text }}</button></sc-if>
        <sc-if value="{{ f.still }}"><span style="color:{{ f.color }}">{{ f.text }}</span></sc-if>
        <sc-if value="{{ f.linked }}"><a href="{{ f.source }}" target="_blank" rel="noopener" style="font-size:11px;white-space:nowrap">Rule</a></sc-if></div></sc-for>`;
const deliveries=`<sc-if value="{{ dl.on }}"><section style="display:flex;flex-direction:column;gap:14px">
  <div style="display:flex;align-items:center;gap:10px;flex-wrap:wrap"><div style="display:flex;flex-direction:column;gap:4px;flex:1;min-width:200px"><h1 style="margin:0;font-size:22px;font-weight:700;letter-spacing:-0.02em">Deliveries</h1><span style="font-size:13px;color:var(--muted)">{{ dl.note }}</span></div>
    <button sc-camel-on-click="{{ dl.toggleAdd }}" style="${pill}" style-hover="background:var(--bg-hover)">{{ dl.addLabel }}</button>
    <sc-if value="{{ dl.has }}"><button sc-camel-on-click="{{ dl.exportAll }}" disabled="{{ dl.cantExport }}" style="${main}">{{ dl.exportLabel }}</button></sc-if></div>
  <sc-if value="{{ dl.hasError }}"><div role="alert" style="display:flex;gap:10px;align-items:center;font-size:12px;color:var(--red);overflow-wrap:anywhere"><span style="flex:1">{{ dl.error }}</span><sc-if value="{{ dl.canRetry }}"><button sc-camel-on-click="{{ dl.retry }}" style="${pill}">Try again</button></sc-if></div></sc-if>
  <sc-if value="{{ dl.adding }}" leave><div data-anim="menu" style="display:flex;flex-direction:column;gap:12px;padding:16px;border-radius:12px;background:var(--card)"><sc-for list="{{ dl.groups }}" as="g" hint-placeholder-count="0"><div style="display:flex;flex-direction:column;gap:7px"><span style="font-size:12px;font-weight:600;color:var(--muted)">{{ g.label }}</span><div role="group" aria-label="{{ g.label }}" style="display:flex;gap:6px;flex-wrap:wrap"><sc-for list="{{ g.places }}" as="p" hint-placeholder-count="0"><button sc-camel-on-click="{{ p.toggle }}" aria-pressed="{{ p.pressed }}" style="border:1px solid var(--border);border-radius:999px;background:{{ p.bg }};color:{{ p.fg }};font:inherit;font-size:12px;font-weight:600;padding:6px 12px;cursor:pointer">{{ p.label }}</button></sc-for></div></div></sc-for></div></sc-if>
  <sc-if value="{{ dl.empty }}"><div style="font-size:13px;color:var(--muted)">Choose the places this video goes to. Each gets its own file and checks.</div></sc-if>
  <sc-if value="{{ dl.has }}"><div style="display:flex;flex-direction:column;gap:8px"><input value="{{ dl.title }}" sc-camel-on-change="{{ dl.onTitle }}" maxlength="200" aria-label="Title for every post" placeholder="Title for every post" style="${field}" style-focus="border-color:var(--accent)">
    <textarea value="{{ dl.words }}" sc-camel-on-change="{{ dl.onWords }}" maxlength="5000" rows="2" aria-label="Text for every post" placeholder="Text for every post" style="${field};resize:vertical" style-focus="border-color:var(--accent)"></textarea>
    <input value="{{ dl.tags }}" sc-camel-on-change="{{ dl.onTags }}" maxlength="500" aria-label="Hashtags" placeholder="#hashtags" style="${field}" style-focus="border-color:var(--accent)"></div></sc-if>
  <sc-for list="{{ dl.rows }}" as="r" hint-placeholder-count="0"><div style="display:flex;flex-direction:column;gap:9px;padding:14px 16px;border-radius:12px;background:var(--card)">
    <div style="display:flex;align-items:center;gap:8px;flex-wrap:wrap"><span style="font-size:14px;font-weight:700">{{ r.label }}</span><span role="status" style="font-size:12px;font-weight:600;color:{{ r.color }}">{{ r.state }}</span>
      <span style="margin-left:auto;display:flex;gap:6px"><sc-if value="{{ r.canShow }}"><button sc-camel-on-click="{{ r.reveal }}" style="${pill}">Show in folder</button></sc-if><sc-if value="{{ r.canStop }}"><button sc-camel-on-click="{{ r.stop }}" style="${pill}">Stop</button></sc-if><sc-if value="{{ r.canExport }}"><button sc-camel-on-click="{{ r.exportOne }}" style="${pill}">{{ r.exportLabel }}</button></sc-if><button sc-camel-on-click="{{ r.remove }}" title="{{ r.removeTitle }}" aria-label="{{ r.removeTitle }}" style="border:0;background:transparent;color:var(--muted);font:inherit;font-size:15px;padding:4px 6px;cursor:pointer">×</button></span></div>
    <div style="display:flex;align-items:center;gap:6px;flex-wrap:wrap">${pick('video','onVideo','videos','Video')}${pick('kind','onKind','kinds','Format')}${pick('lines','onLines','sizes','Resolution')}<sc-if value="{{ r.ownRate }}">${pick('fps','onFps','rates','Frame rate')}</sc-if><sc-if value="{{ r.ownBits }}">${pick('bits','onBits','bitrates','Bitrate')}</sc-if>
      <span style="font-size:12px;color:var(--muted)">{{ r.meta }}</span><button sc-camel-on-click="{{ r.onCover }}" style="border:0;background:transparent;color:var(--fg-dim);font:inherit;font-size:12px;padding:4px;cursor:pointer" style-hover="color:var(--fg)">{{ r.cover }}</button></div>
    <sc-if value="{{ r.hasError }}"><span role="alert" style="font-size:12px;line-height:1.45;color:var(--red);overflow-wrap:anywhere">{{ r.error }}</span></sc-if>
    ${findings('loud')}
    <sc-if value="{{ r.hasQuiet }}"><button sc-camel-on-click="{{ r.toggleQuiet }}" style="align-self:flex-start;border:0;background:transparent;color:var(--muted);font:inherit;font-size:12px;padding:0;cursor:pointer" style-hover="color:var(--fg)">{{ r.quietLabel }}</button></sc-if>
    <sc-if value="{{ r.quietOpen }}" leave><div data-anim="menu" style="display:flex;flex-direction:column;gap:5px">${findings('quiet')}</div></sc-if>
  </div></sc-for>
</section></sc-if>`;
window.IMK_TEMPLATE=window.IMK_TEMPLATE.replace('@@IMK_PART_SUBMIT@@',()=>String.raw`<sc-if value="{{ isSubmit }}">
<main data-anim="page" style="padding:28px 24px 48px;display:flex;flex-direction:column;gap:22px;max-width:860px;width:100%;margin:0 auto">
@@IMK_DELIVERIES@@
@@IMK_SLOT_submit@@  <div style="display:flex;flex-direction:column;gap:6px">
    <h2 style="margin:0;font-size:18px;font-weight:700">Submission package</h2>
    <p style="margin:0;font-size:13px;color:var(--muted);line-height:1.5;text-wrap:pretty">Everything the Creator Portal's Promotional Media screen asks for. Upload these when you publish.</p>
  </div>
  <div style="display:flex;align-items:center;gap:14px;border:1px solid var(--border);border-radius:4px;padding:16px;background:var(--card)">
    <div style="font-size:30px;font-weight:800;font-family:var(--font-mono)">{{ readyCount }}</div>
    <div style="display:flex;flex-direction:column;gap:2px;flex:1"><span style="font-size:13px;font-weight:600">Required assets ready</span><span style="font-size:12px;color:var(--muted)">Trailer is optional but needed for Hero carousel &amp; Epic's Picks</span></div>
    <button sc-camel-on-click="{{ downloadAll }}" disabled="{{ noOut }}" style="border:0;background:var(--accent);color:var(--fg-inverse);font:inherit;font-size:13px;font-weight:700;padding:9px 14px;border-radius:3px;cursor:pointer">Download thumbnails</button>
  </div>
  <div style="display:flex;flex-direction:column;border:1px solid var(--border);border-radius:4px;overflow:hidden">
    <sc-for list="{{ subRows }}" as="r" hint-placeholder-count="7">
      <div style="display:flex;align-items:center;gap:14px;padding:12px 16px;border-bottom:1px solid var(--border-subtle)">
        <span style="width:18px;height:18px;border-radius:50%;background:{{ r.bg }};color:var(--fg-inverse);font-size:11px;font-weight:800;display:grid;place-items:center;flex-shrink:0">{{ r.mark }}</span>
        <div style="display:flex;flex-direction:column;gap:2px;flex:1;min-width:0"><span style="font-size:13px;font-weight:600">{{ r.label }}</span><span style="font-size:11px;color:var(--muted)">{{ r.sub }}</span></div>
        <span style="font-family:var(--font-mono);font-size:11px;color:var(--muted)">{{ r.spec }}</span>
        <button sc-camel-on-click="{{ r.onGo }}" style="border:1px solid var(--border);background:transparent;color:var(--fg);font:inherit;font-size:12px;padding:5px 10px;border-radius:3px;cursor:pointer" style-hover="border-color:var(--accent)">{{ r.action }}</button>
      </div>
    </sc-for>
  </div>
</main>
</sc-if>`.replace('@@IMK_DELIVERIES@@',()=>deliveries));
})();
