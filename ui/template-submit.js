/* Submission tab. */
window.IMK_TEMPLATE=window.IMK_TEMPLATE.replace('@@IMK_PART_SUBMIT@@',()=>String.raw`<sc-if value="{{ isSubmit }}">
<main data-anim="page" style="padding:28px 24px 48px;display:flex;flex-direction:column;gap:22px;max-width:860px;width:100%;margin:0 auto">
@@IMK_SLOT_submit@@  <div style="display:flex;flex-direction:column;gap:6px">
    <h1 style="margin:0;font-size:22px;font-weight:700;letter-spacing:-0.02em">Submission package</h1>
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
</sc-if>`);
