/* Posting, inside Submission: write the post once, pick the places, then change, approve and send each one. */
window.IMK_PUBLISH_TEMPLATE=(()=>{
'use strict';
const field='background:var(--bg);border:1px solid var(--border);border-radius:10px;color:var(--fg);font:inherit;font-size:13px;padding:8px 11px;outline:none;min-width:0';
const pill='border:1px solid var(--border);border-radius:999px;background:var(--card);color:var(--fg);font:inherit;font-size:12px;font-weight:600;padding:6px 12px;cursor:pointer;white-space:nowrap';
const main='border:1px solid transparent;border-radius:999px;background:var(--accent);color:var(--fg-inverse);font:inherit;font-size:12px;font-weight:700;padding:8px 15px;cursor:pointer;white-space:nowrap';
const focus='style-focus="border-color:var(--accent)"';
const select=(value,change,list,title)=>`<sc-raw-select value="{{ ${value} }}" sc-camel-on-change="{{ ${change} }}" title="${title}" aria-label="${title}" style="${pill}"><sc-for list="{{ ${list} }}" as="op" hint-placeholder-count="0"><option value="{{ op.v }}">{{ op.label }}</option></sc-for></sc-raw-select>`;
return `<sc-if value="{{ pb.on }}"><section style="display:flex;flex-direction:column;gap:14px">
  <div style="display:flex;align-items:center;gap:10px;flex-wrap:wrap"><div style="display:flex;flex-direction:column;gap:4px;flex:1;min-width:200px"><h2 style="margin:0;font-size:18px;font-weight:700">Post it</h2><span style="font-size:13px;color:var(--muted)">Nothing goes out before you approve it.</span></div>
    <button sc-camel-on-click="{{ pb.toggle }}" style="${pill}" style-hover="background:var(--bg-hover)">{{ pb.toggleLabel }}</button></div>
  <sc-if value="{{ pb.error }}" leave><div data-anim="bar" role="alert" style="font-size:12px;color:var(--red);overflow-wrap:anywhere">{{ pb.error }}</div></sc-if>
  <sc-if value="{{ pb.open }}" leave><div data-anim="menu" style="display:flex;flex-direction:column;gap:12px;padding:16px;border-radius:12px;background:var(--card)">
    <div style="display:flex;gap:8px;align-items:center;flex-wrap:wrap"><button sc-camel-on-click="{{ pb.pick }}" style="${pill}" style-hover="background:var(--bg-hover)">Choose file</button><span style="font-size:12px;color:var(--fg-dim);overflow-wrap:anywhere">{{ pb.fileLabel }}</span></div>
    <div role="group" aria-label="Where to post" style="display:flex;gap:6px;flex-wrap:wrap"><sc-for list="{{ pb.places }}" as="p" hint-placeholder-count="0"><button sc-camel-on-click="{{ p.toggle }}" aria-pressed="{{ p.pressed }}" title="{{ p.note }}" style="border:1px solid var(--border);border-radius:999px;background:{{ p.bg }};color:{{ p.fg }};font:inherit;font-size:12px;font-weight:600;padding:6px 12px;cursor:pointer">{{ p.label }}</button></sc-for></div>
    <input value="{{ pb.title }}" sc-camel-on-change="{{ pb.onTitle }}" aria-label="Title" placeholder="Title" style="${field}" ${focus}>
    <textarea value="{{ pb.words }}" sc-camel-on-change="{{ pb.onWords }}" aria-label="Description" rows="3" placeholder="Description" style="${field};resize:vertical" ${focus}></textarea>
    <sc-if value="{{ pb.byHand }}"><span style="font-size:12px;line-height:1.45;color:var(--muted)">{{ pb.handNote }}</span><input value="{{ pb.account }}" sc-camel-on-change="{{ pb.onAccount }}" aria-label="Your account name" placeholder="Your account name, e.g. @island" style="${field}" ${focus}></sc-if>
    <div style="display:flex;gap:8px;flex-wrap:wrap;align-items:center">${select('pb.privacy','pb.onPrivacy','pb.privacyOpts','Who can see it')}<span style="flex:1;font-size:12px;color:var(--muted)">Time, tags, cover and disclosures are set on each post.</span>
      <button sc-camel-on-click="{{ pb.add }}" disabled="{{ pb.cantAdd }}" style="${main}">{{ pb.addLabel }}</button></div>
  </div></sc-if>
  <sc-if value="{{ pb.empty }}"><div style="font-size:13px;color:var(--muted)">No posts yet.</div></sc-if>
  <sc-for list="{{ pb.batches }}" as="b" hint-placeholder-count="0"><div style="display:flex;flex-direction:column;gap:4px;padding:14px 16px;border-radius:12px;background:var(--card)">
    <div style="display:flex;align-items:center;gap:8px;flex-wrap:wrap;padding-bottom:6px"><span style="font-size:14px;font-weight:700;overflow-wrap:anywhere">{{ b.file }}</span><span style="font-size:12px;color:var(--muted)">{{ b.sum }}</span>
      <span style="margin-left:auto;display:flex;gap:6px;flex-wrap:wrap"><sc-if value="{{ b.canRetry }}"><button sc-camel-on-click="{{ b.retry }}" title="Only the ones that did not go out" style="${pill}">Try failed ones again</button></sc-if><sc-if value="{{ b.canApprove }}"><button sc-camel-on-click="{{ b.approve }}" title="Approves exactly what the chosen posts show now" style="${main}">{{ b.approveLabel }}</button></sc-if><sc-if value="{{ b.canSend }}"><button sc-camel-on-click="{{ b.send }}" style="${main}">{{ b.sendLabel }}</button></sc-if></span></div>
    <sc-for list="{{ b.posts }}" as="p" hint-placeholder-count="0"><div style="display:flex;flex-direction:column;gap:7px;padding:12px 0;border-top:1px solid var(--border)">
      <div style="display:flex;align-items:center;gap:8px;flex-wrap:wrap"><sc-if value="{{ p.canPick }}"><input type="checkbox" checked="{{ p.picked }}" sc-camel-on-change="{{ p.onPick }}" aria-label="{{ p.pickLabel }}" style="width:16px;height:16px;margin:0;accent-color:var(--accent);cursor:pointer"></sc-if><span style="font-size:13px;font-weight:700">{{ p.place }}</span><span style="font-size:13px;color:var(--fg-dim)">{{ p.account }}</span><span role="status" style="font-size:12px;font-weight:600;color:{{ p.color }}">{{ p.label }}</span><span style="margin-left:auto;font-size:11px;color:var(--muted)">{{ p.nth }}</span></div>
      <span style="font-size:13px;overflow-wrap:anywhere">{{ p.title }}</span>
      <span style="font-size:12px;color:var(--muted);overflow-wrap:anywhere">{{ p.meta }}</span>
      <sc-if value="{{ p.problem }}"><span style="font-size:12px;line-height:1.45;color:{{ p.color }};overflow-wrap:anywhere">{{ p.problem }}</span></sc-if>
      <sc-for list="{{ p.checks }}" as="c" hint-placeholder-count="0"><span style="font-size:12px;line-height:1.45;color:{{ c.color }}">{{ c.text }}</span></sc-for>
      <sc-for list="{{ p.links }}" as="l" hint-placeholder-count="0"><a href="{{ l.url }}" target="_blank" rel="noopener" style="font-size:12px;overflow-wrap:anywhere">{{ l.url }}</a></sc-for>
      <sc-if value="{{ p.settle }}"><input value="{{ p.link }}" sc-camel-on-change="{{ p.onLink }}" aria-label="Link to the post" placeholder="Link to the post (optional)" style="${field}" ${focus}></sc-if>
      <sc-if value="{{ p.editing }}" leave><div data-anim="menu" style="display:grid;grid-template-columns:repeat(auto-fit,minmax(190px,1fr));gap:10px"><sc-for list="{{ p.fields }}" as="f" hint-placeholder-count="0"><label style="display:flex;flex-direction:column;gap:4px;font-size:12px;color:var(--muted);grid-column:{{ f.span }}">{{ f.label }}
        <sc-if value="{{ f.isLine }}"><input type="{{ f.type }}" value="{{ f.value }}" sc-camel-on-change="{{ f.on }}" placeholder="{{ f.hint }}" style="${field}" ${focus}></sc-if>
        <sc-if value="{{ f.isLong }}"><textarea value="{{ f.value }}" sc-camel-on-change="{{ f.on }}" rows="3" style="${field};resize:vertical" ${focus}></textarea></sc-if>
        <sc-if value="{{ f.isPick }}"><sc-raw-select value="{{ f.value }}" sc-camel-on-change="{{ f.on }}" style="${field};cursor:pointer"><sc-for list="{{ f.opts }}" as="op" hint-placeholder-count="0"><option value="{{ op.v }}">{{ op.label }}</option></sc-for></sc-raw-select></sc-if></label></sc-for></div></sc-if>
      <div style="display:flex;gap:6px;flex-wrap:wrap"><sc-for list="{{ p.actions }}" as="a" hint-placeholder-count="0"><button sc-camel-on-click="{{ a.run }}" disabled="{{ a.off }}" title="{{ a.title }}" style="border:1px solid var(--border);border-radius:999px;background:{{ a.bg }};color:{{ a.fg }};font:inherit;font-size:12px;font-weight:600;padding:6px 12px;cursor:pointer">{{ a.label }}</button></sc-for></div>
    </div></sc-for>
  </div></sc-for>
</section></sc-if>`})();
