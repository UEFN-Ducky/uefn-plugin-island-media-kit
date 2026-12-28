/* Generate video wizard markup, spliced into the panel template before it is compiled. Its styles are
   scoped under .imkwz and use only the panel's colour tokens. */
window.IMK_TEMPLATE=window.IMK_TEMPLATE.replace('@@IMK_PART_WIZARD@@',()=>String.raw`<sc-if value="{{ atOpen }}" leave="">
  <div class="imkwz" data-anim="shade" sc-camel-on-click="{{ atClose }}">
    <style>
.imkwz{position:fixed;inset:0;z-index:50;display:grid;place-items:center;padding:24px;background:color-mix(in srgb, var(--bg) 72%, transparent);backdrop-filter:blur(3px);font-family:var(--font-ui);font-size:13px;color:var(--fg)}
.imkwz *{box-sizing:border-box}
:where(.imkwz) :where(button,input,textarea,select){font:inherit;color:inherit}
:where(.imkwz) :where(button){cursor:pointer}
.wz-dialog{position:relative;width:min(1040px,100%);height:min(820px,94vh);display:flex;flex-direction:column;background:var(--card);border:1px solid var(--border);border-radius:14px;box-shadow:0 24px 64px color-mix(in srgb, var(--bg) 55%, transparent);overflow:hidden}
.wz-head{padding:22px 28px 0;display:flex;flex-direction:column;gap:14px}
.wz-top{display:flex;align-items:flex-start;gap:16px}
.wz-eyebrow{font-size:12px;font-weight:600;color:var(--muted)}
.wz-title{font-size:24px;font-weight:800;letter-spacing:-.01em;line-height:1.2}
.wz-x{margin-left:auto;flex:none;width:36px;height:36px;border-radius:999px;border:0;background:transparent;color:var(--muted);font-size:22px;line-height:1;display:grid;place-items:center}
.wz-x:hover{background:var(--bg-hover);color:var(--fg)}
.wz-progress{height:4px;border-radius:999px;background:color-mix(in srgb, var(--fg) 10%, transparent);overflow:hidden}
.wz-progress>span{display:block;height:100%;border-radius:999px;background:var(--accent);transition:width .3s ease}
.wz-steps{display:flex;gap:6px;flex-wrap:wrap;padding-bottom:16px;border-bottom:1px solid var(--border-subtle)}
.wz-step{display:inline-flex;align-items:center;gap:8px;height:34px;padding:0 14px 0 6px;border-radius:999px;border:1px solid transparent;background:transparent;color:var(--muted);font-size:12px;font-weight:700;cursor:default}
.wz-step b{width:22px;height:22px;border-radius:999px;display:grid;place-items:center;font-size:11px;background:color-mix(in srgb, var(--fg) 8%, transparent)}
.wz-step.seen{color:var(--fg);border-color:var(--border);cursor:pointer}
.wz-step.seen:hover{background:var(--bg-hover);border-color:var(--border-light)}
.wz-step.cur{background:var(--accent);border-color:var(--accent);color:var(--fg-inverse)}
.wz-step.cur b{background:color-mix(in srgb, var(--fg-inverse) 22%, transparent)}
.wz-bodywrap{position:relative;flex:1;min-height:0;display:flex}
.wz-body{flex:1;min-width:0;overflow:auto;padding:24px 28px 32px}
.wz-stack{display:flex;flex-direction:column;gap:28px}
.wz-sec{display:flex;flex-direction:column;gap:14px}
.wz-row{display:flex;align-items:center;gap:10px;flex-wrap:wrap}
.wz-col{display:flex;flex-direction:column;gap:4px;min-width:0}
.wz-sp{flex:1}
.wz-h2{font-size:20px;font-weight:800;letter-spacing:-.01em;line-height:1.25}
.wz-label{font-size:13px;font-weight:700}
.wz-meta{font-size:12px;color:var(--muted);line-height:1.5}
.wz-count{display:inline-flex;align-items:center;height:22px;padding:0 9px;border-radius:999px;font-size:11px;font-weight:700;color:var(--fg-dim);background:color-mix(in srgb, var(--fg) 8%, transparent)}
.wz-note{display:flex;align-items:center;gap:10px;flex-wrap:wrap;padding:12px 16px;border-radius:10px;border:1px solid var(--border);background:color-mix(in srgb, var(--fg) 3%, var(--card));font-size:12px;color:var(--fg-dim);line-height:1.5}
.wz-note.warn{border-color:color-mix(in srgb, var(--amber) 55%, var(--border));color:var(--fg)}
.wz-link{border:0;background:transparent;padding:0;color:var(--accent);font-size:12px;font-weight:700}
.wz-link:hover{text-decoration:underline}
.wz-pill{display:inline-flex;align-items:center;justify-content:center;gap:6px;height:32px;padding:0 14px;border-radius:999px;border:1px solid var(--border);background:transparent;color:var(--fg-dim);font-size:12px;font-weight:700;white-space:nowrap;transition:border-color .15s,background .15s,color .15s}
.wz-pill:hover{border-color:var(--border-light);background:var(--bg-hover);color:var(--fg)}
.wz-pill.on{background:var(--accent);border-color:var(--accent);color:var(--fg-inverse)}
.wz-pill.sm{height:26px;padding:0 10px;font-size:11px}
.wz-pill.danger:hover{border-color:var(--red);color:var(--red);background:transparent}
.wz-pill:disabled{opacity:.5;cursor:default}
.wz-btn{display:inline-flex;align-items:center;justify-content:center;gap:8px;height:40px;padding:0 18px;border-radius:8px;border:1px solid var(--border);background:color-mix(in srgb, var(--fg) 6%, transparent);color:var(--fg);font-size:13px;font-weight:700;white-space:nowrap;transition:background .15s,border-color .15s}
.wz-btn:hover{background:color-mix(in srgb, var(--fg) 12%, transparent);border-color:var(--border-light)}
.wz-btn:disabled{opacity:.5;cursor:default}
.wz-cta{display:inline-flex;align-items:center;justify-content:center;gap:8px;height:40px;padding:0 22px;border-radius:8px;border:0;background:var(--accent);color:var(--fg-inverse);font-size:14px;font-weight:800;white-space:nowrap;transition:filter .15s}
.wz-cta:hover{filter:brightness(1.1)}
.wz-cta:disabled{opacity:.55;cursor:default;filter:none}
.wz-cta.wide{width:100%;height:48px;font-size:15px}
.wz-field{display:flex;flex-direction:column;gap:8px;min-width:0}
.wz-input{width:100%;min-width:0;height:40px;padding:0 12px;border-radius:8px;border:1px solid var(--border);background:var(--bg);color:var(--fg);font-size:13px;outline:none;transition:border-color .15s}
.wz-input:hover{border-color:var(--border-light)}
.wz-input:focus{border-color:var(--accent)}
textarea.wz-input{height:auto;min-height:84px;padding:10px 12px;resize:vertical;line-height:1.5}
.wz-input.sm{height:32px;padding:0 10px;font-size:12px}
.wz-input.num{width:62px;text-align:center}
.wz-grid2{display:grid;grid-template-columns:repeat(auto-fit,minmax(240px,1fr));gap:16px}
.wz-range{flex:1;max-width:420px}
.wz-kinds{display:grid;grid-template-columns:repeat(auto-fit,minmax(260px,1fr));gap:14px}
.wz-kind{position:relative;display:flex;gap:16px;align-items:flex-start;text-align:left;padding:20px;border-radius:10px;border:1px solid var(--border);background:color-mix(in srgb, var(--fg) 3%, var(--card));transition:border-color .15s,background .15s}
.wz-kind:hover{border-color:color-mix(in srgb, var(--fg) 30%, var(--border))}
.wz-kind.on{border-color:var(--accent);background:color-mix(in srgb, var(--accent) 9%, var(--card));box-shadow:0 0 0 1px var(--accent)}
.wz-kind-ico{flex:none;width:48px;height:48px;border-radius:12px;display:grid;place-items:center;font-size:20px;background:color-mix(in srgb, var(--fg) 8%, transparent)}
.wz-kind.on .wz-kind-ico{background:var(--accent);color:var(--fg-inverse)}
.wz-radio{position:absolute;top:16px;right:16px;width:20px;height:20px;border-radius:999px;border:2px solid var(--border-light)}
.wz-kind.on .wz-radio{border-color:var(--accent);background:radial-gradient(circle, var(--accent) 0 40%, transparent 46%)}
.wz-media-grid{display:grid;grid-template-columns:repeat(auto-fill,minmax(220px,1fr));gap:20px 16px}
.wz-media-grid.sm{grid-template-columns:repeat(auto-fill,minmax(160px,1fr));gap:16px 12px}
.wz-mcard{display:flex;flex-direction:column;gap:10px;min-width:0;cursor:pointer;outline:none}
.wz-mcard.static{cursor:default}
.wz-thumb{position:relative;aspect-ratio:16 / 9;border-radius:10px;overflow:hidden;border:1px solid var(--border);background-color:var(--bg);background-position:center;background-size:cover;background-repeat:no-repeat;transition:border-color .15s,opacity .15s}
.wz-thumb.contain{background-size:contain}
.wz-mcard:hover .wz-thumb,.wz-mcard:focus-visible .wz-thumb{border-color:color-mix(in srgb, var(--fg) 40%, var(--border))}
.wz-mcard.static:hover .wz-thumb{border-color:var(--border)}
.wz-mcard.on .wz-thumb{border-color:var(--accent);box-shadow:0 0 0 1px var(--accent)}
.wz-mcard.off .wz-thumb{opacity:.72}
.wz-mcard.off:hover .wz-thumb{opacity:1}
.wz-mcard.missing .wz-thumb{border-style:dashed;opacity:.6}
.wz-fill{position:absolute;inset:0;width:100%;height:100%;object-fit:cover;display:block}
.wz-glyph{position:absolute;inset:0;display:grid;place-items:center;font-size:24px;color:var(--muted)}
.wz-dur{position:absolute;right:8px;bottom:8px;padding:2px 7px;border-radius:6px;font-family:var(--font-mono);font-size:11px;font-weight:700;color:var(--fg);background:color-mix(in srgb, var(--bg) 80%, transparent)}
.wz-check{position:absolute;top:8px;right:8px;width:26px;height:26px;border-radius:999px;display:grid;place-items:center;background:var(--accent);color:var(--fg-inverse);font-size:13px;font-weight:900;box-shadow:0 0 0 2px color-mix(in srgb, var(--bg) 60%, transparent)}
.wz-prog{position:absolute;inset:0;display:flex;flex-direction:column;align-items:center;justify-content:center;gap:10px;background:color-mix(in srgb, var(--bg) 66%, transparent);font-size:12px;font-weight:700}
.wz-bar{width:64%;height:4px;border-radius:999px;background:color-mix(in srgb, var(--fg) 18%, transparent);overflow:hidden}
.wz-bar>span{display:block;height:100%;border-radius:999px;background:var(--accent);transition:width .4s}
.wz-minfo{display:flex;align-items:flex-start;gap:10px;min-width:0}
.wz-minfo>.wz-col{flex:1;gap:2px}
.wz-mname{font-size:13px;font-weight:700;white-space:nowrap;overflow:hidden;text-overflow:ellipsis}
.wz-cardfoot{display:flex;align-items:center;gap:8px;min-width:0}
.wz-cardfoot>.wz-meta{flex:1;min-width:0;white-space:nowrap;overflow:hidden;text-overflow:ellipsis}
.wz-empty{display:flex;flex-direction:column;align-items:center;justify-content:center;gap:14px;text-align:center;padding:64px 24px;border:2px dashed var(--border-light);border-radius:14px;background:color-mix(in srgb, var(--fg) 2%, transparent)}
.wz-empty-ico{width:56px;height:56px;border-radius:999px;display:grid;place-items:center;font-size:24px;background:color-mix(in srgb, var(--accent) 16%, transparent);color:var(--accent)}
.wz-dropmask{position:absolute;inset:12px;z-index:5;border-radius:14px;border:2px dashed var(--accent);background:color-mix(in srgb, var(--accent) 7%, var(--card));display:grid;place-items:center;pointer-events:none}
.wz-dropmask>div{display:flex;flex-direction:column;align-items:center;gap:14px;font-size:16px;font-weight:800}
.wz-acards{display:grid;grid-template-columns:repeat(auto-fill,minmax(270px,1fr));gap:12px}
.wz-acard{position:relative;display:flex;align-items:center;gap:14px;padding:14px 16px;border-radius:10px;border:1px solid var(--border);background:color-mix(in srgb, var(--fg) 3%, var(--card));cursor:pointer;min-width:0;outline:none;transition:border-color .15s,background .15s}
.wz-acard:hover,.wz-acard:focus-visible{border-color:color-mix(in srgb, var(--fg) 35%, var(--border))}
.wz-acard.on{border-color:var(--accent);box-shadow:0 0 0 1px var(--accent);background:color-mix(in srgb, var(--accent) 8%, var(--card))}
.wz-acard .wz-col{flex:1;gap:2px}
.wz-acard .wz-check{position:static;flex:none;width:24px;height:24px;font-size:12px;box-shadow:none}
.wz-playbtn{flex:none;width:42px;height:42px;border-radius:999px;border:0;display:grid;place-items:center;background:color-mix(in srgb, var(--fg) 9%, transparent);font-size:13px;transition:background .15s,color .15s}
.wz-playbtn:hover,.wz-playbtn.on{background:var(--accent);color:var(--fg-inverse)}
.wz-playbtn:disabled{opacity:.4;cursor:default;background:color-mix(in srgb, var(--fg) 9%, transparent);color:inherit}
.wz-playbtn.ghost{cursor:inherit;color:var(--muted)}
.wz-playbtn.ghost:hover{background:color-mix(in srgb, var(--fg) 9%, transparent);color:var(--muted)}
.wz-wave{height:20px;margin-top:6px;border-radius:4px;background-position:center;background-size:100% 100%;background-repeat:no-repeat;opacity:.75}
.wz-toggle{display:flex;align-items:flex-start;justify-content:flex-start;gap:16px;width:100%;padding:18px 20px;border-radius:10px;border:1px solid var(--border);background:color-mix(in srgb, var(--fg) 3%, var(--card));text-align:left;transition:border-color .15s,background .15s}
.wz-toggle:hover{border-color:color-mix(in srgb, var(--fg) 35%, var(--border))}
.wz-toggle>.wz-col{flex:1 1 auto;align-items:flex-start}
.wz-toggle.on{border-color:var(--accent);background:color-mix(in srgb, var(--accent) 7%, var(--card))}
.wz-switch{flex:none;position:relative;width:42px;height:24px;margin-top:1px;border-radius:999px;background:var(--border-light);transition:background .15s}
.wz-switch::after{content:'';position:absolute;top:3px;left:3px;width:18px;height:18px;border-radius:999px;background:var(--fg);transition:left .15s}
.wz-toggle.on .wz-switch{background:var(--accent)}
.wz-toggle.on .wz-switch::after{left:21px;background:var(--fg-inverse)}
.wz-roles{display:flex;flex-direction:column;gap:10px}
.wz-role{display:flex;align-items:center;gap:14px;flex-wrap:wrap;padding:14px 16px;border-radius:10px;border:1px solid var(--border);background:color-mix(in srgb, var(--fg) 3%, var(--card));transition:border-color .15s}
.wz-role.open{border-color:var(--accent)}
.wz-role-ico{flex:none;width:42px;height:42px;border-radius:10px;display:grid;place-items:center;font-size:18px;background:color-mix(in srgb, var(--accent) 15%, transparent);color:var(--accent)}
.wz-role>.wz-col{flex:1 1 220px;gap:2px}
.wz-role-pick{display:flex;align-items:center;gap:12px;margin-left:auto}
.wz-model{display:inline-flex;align-items:center;gap:10px;max-width:290px;height:38px;padding:0 12px 0 14px;border-radius:8px;border:1px solid var(--border);background:var(--bg);font-size:12px;font-weight:700;transition:border-color .15s}
.wz-model:hover,.wz-role.open .wz-model{border-color:var(--accent)}
.wz-model>span{overflow:hidden;text-overflow:ellipsis;white-space:nowrap}
.wz-model>i{font-style:normal;color:var(--muted)}
.wz-pick-veil{position:fixed;inset:0;z-index:60}
.wz-pick{position:fixed;z-index:61;width:340px;display:flex;flex-direction:column;border-radius:12px;border:1px solid var(--border);background:var(--card);box-shadow:0 18px 48px color-mix(in srgb, var(--bg) 70%, transparent);overflow:hidden}
.wz-pick-head{padding:12px 12px 8px;display:flex;flex-direction:column;gap:8px;border-bottom:1px solid var(--border-subtle)}
.wz-pick-title{font-size:12px;font-weight:700;color:var(--fg-dim)}
.wz-search{height:36px;padding:0 12px;border-radius:8px;border:1px solid var(--accent);background:var(--bg);outline:none;font-size:13px}
.wz-pick-list{flex:1;min-height:0;overflow:auto;padding:6px}
.wz-pick-group{display:flex;align-items:center;justify-content:space-between;padding:12px 10px 4px;font-size:11px;font-weight:800;letter-spacing:.06em;text-transform:uppercase;color:var(--muted)}
.wz-opt{display:flex;align-items:center;gap:8px;width:100%;padding:8px 10px;border:0;border-radius:8px;background:transparent;text-align:left;font-size:13px}
.wz-opt:hover{background:var(--bg-hover)}
.wz-opt.on{background:color-mix(in srgb, var(--accent) 15%, transparent)}
.wz-opt>.wz-col{flex:1;gap:1px}
.wz-opt .wz-oname{font-weight:600;white-space:nowrap;overflow:hidden;text-overflow:ellipsis}
.wz-opt small{font-size:11px;color:var(--muted);white-space:nowrap;overflow:hidden;text-overflow:ellipsis}
.wz-tag{flex:none;font-style:normal;font-size:10px;font-weight:700;padding:2px 7px;border-radius:999px;border:1px solid var(--border);color:var(--fg-dim)}
.wz-ok{flex:none;width:14px;color:var(--accent);font-weight:900}
.wz-pick-note{padding:10px 14px;font-size:11px;color:var(--muted);line-height:1.5;border-top:1px solid var(--border-subtle)}
.wz-endcard{display:grid;grid-template-columns:minmax(0,360px) minmax(0,1fr);gap:24px;align-items:start;padding:20px;border-radius:12px;border:1px solid var(--border);background:color-mix(in srgb, var(--fg) 3%, var(--card))}
.wz-endprev{position:relative;aspect-ratio:16 / 9;border-radius:10px;overflow:hidden;border:1px solid var(--border);background:var(--bg);display:flex;flex-direction:column;align-items:center;justify-content:center;gap:8px;padding:12px}
.wz-endlogo{width:55%;height:52%;background-position:center;background-size:contain;background-repeat:no-repeat}
.wz-endtext{font-size:13px;font-weight:800;letter-spacing:.06em}
.wz-endtitle{font-size:22px;font-weight:900;text-align:center;line-height:1.15}
.wz-divider{height:1px;background:var(--border-subtle)}
.wz-ask{display:flex;flex-direction:column;gap:12px;padding:14px 16px;border-radius:10px;border:1px solid color-mix(in srgb, var(--accent) 55%, var(--border));background:color-mix(in srgb, var(--accent) 8%, var(--card));font-size:12px;line-height:1.5}
.wz-hero{display:grid;grid-template-columns:minmax(0,1fr) 300px;gap:20px;align-items:stretch}
.wz-hero-art{position:relative;aspect-ratio:16 / 9;border-radius:12px;overflow:hidden;border:1px solid var(--border);background-color:var(--bg);background-position:center;background-size:cover;background-repeat:no-repeat}
.wz-hero-art.blank{background-image:linear-gradient(135deg, color-mix(in srgb, var(--accent) 40%, var(--bg)), var(--bg) 72%)}
.wz-hero-shade{position:absolute;inset:0;display:flex;flex-direction:column;justify-content:flex-end;align-items:flex-start;gap:10px;padding:24px;background:linear-gradient(to top, color-mix(in srgb, var(--bg) 94%, transparent), color-mix(in srgb, var(--bg) 45%, transparent) 48%, transparent 78%)}
.wz-hero-title{font-size:28px;font-weight:900;letter-spacing:-.02em;line-height:1.1}
.wz-hero-idea{font-size:13px;color:var(--fg-dim);line-height:1.5;max-width:560px;display:-webkit-box;-webkit-line-clamp:2;-webkit-box-orient:vertical;overflow:hidden}
.wz-badge{display:inline-flex;align-items:center;height:24px;padding:0 10px;border-radius:999px;font-size:11px;font-weight:700;background:color-mix(in srgb, var(--bg) 70%, transparent);border:1px solid color-mix(in srgb, var(--fg) 20%, transparent);white-space:nowrap}
.wz-badge.acc{background:var(--accent);border-color:var(--accent);color:var(--fg-inverse)}
.wz-badge.mono{font-family:var(--font-mono)}
.wz-make{display:flex;flex-direction:column;gap:12px;padding:20px;border-radius:12px;border:1px solid var(--border);background:color-mix(in srgb, var(--fg) 3%, var(--card))}
.wz-kv{display:flex;justify-content:space-between;align-items:baseline;gap:12px;padding:10px 0;border-bottom:1px solid var(--border-subtle);font-size:13px}
.wz-kv>span:first-child{flex:none;color:var(--muted)}
.wz-kv>span:last-child{font-weight:700;text-align:right;min-width:0;overflow-wrap:anywhere}
.wz-sums{display:grid;grid-template-columns:repeat(auto-fit,minmax(250px,1fr));gap:16px}
.wz-sum{display:flex;flex-direction:column;gap:14px;padding:18px;border-radius:10px;border:1px solid var(--border);background:color-mix(in srgb, var(--fg) 3%, var(--card));min-width:0;transition:border-color .15s}
.wz-sum:hover{border-color:var(--border-light)}
.wz-sum-head{display:flex;align-items:center;gap:10px}
.wz-strip{display:grid;grid-template-columns:repeat(4,1fr);gap:6px}
.wz-strip>div{aspect-ratio:16 / 9;border-radius:6px;border:1px solid var(--border);background-color:var(--bg);background-position:center;background-size:cover;display:grid;place-items:center;font-size:12px;font-weight:800;color:var(--fg-dim)}
.wz-line{display:flex;align-items:center;gap:10px;font-size:13px;min-width:0}
.wz-line>b{font-weight:600;overflow:hidden;text-overflow:ellipsis;white-space:nowrap}
.wz-ico{flex:none;width:30px;height:30px;border-radius:8px;display:grid;place-items:center;background:color-mix(in srgb, var(--fg) 8%, transparent);font-size:13px}
.wz-minithumb{flex:none;width:72px;aspect-ratio:16 / 9;border-radius:6px;border:1px solid var(--border);background-color:var(--bg);background-position:center;background-size:contain;background-repeat:no-repeat;display:grid;place-items:center;font-weight:900;color:var(--muted)}
.wz-timeline{display:flex;gap:4px;height:54px}
.wz-seg{min-width:56px;border-radius:8px;border:1px solid var(--border);padding:8px 10px;display:flex;flex-direction:column;justify-content:center;gap:2px;overflow:hidden}
.wz-seg>span{white-space:nowrap;overflow:hidden;text-overflow:ellipsis}
.wz-section{display:flex;flex-direction:column;gap:14px;padding:18px;border-radius:10px;border:1px solid var(--border);background:color-mix(in srgb, var(--fg) 3%, var(--card))}
.wz-dot{flex:none;width:10px;height:10px;border-radius:999px}
.wz-mini{display:inline-flex;align-items:center;gap:6px;font-size:12px;color:var(--muted)}
.wz-mini.wide{display:flex}
.wz-mini.wide>.wz-input{flex:1}
.wz-shots{display:grid;grid-template-columns:repeat(auto-fill,minmax(150px,1fr));gap:12px}
.wz-shot{display:flex;flex-direction:column;gap:8px;min-width:0}
.wz-shot .wz-thumb{border-radius:8px}
.wz-shot.skip .wz-thumb{opacity:.35}
.wz-take{display:flex;gap:18px;align-items:center;flex-wrap:wrap;padding:18px;border-radius:10px;border:1px solid var(--border);background:color-mix(in srgb, var(--fg) 3%, var(--card))}
.wz-take>.wz-thumb{width:260px;flex:none}
.wz-vo{display:grid;grid-template-columns:64px minmax(70px,120px) minmax(0,1fr) auto;gap:10px;align-items:center}
.wz-time{font-family:var(--font-mono);font-size:12px;font-weight:700;padding:5px 8px;border-radius:6px;text-align:center;background:color-mix(in srgb, var(--fg) 8%, transparent)}
.wz-iconbtn{width:32px;height:32px;border-radius:999px;border:1px solid var(--border);background:transparent;color:var(--muted);font-size:16px;line-height:1}
.wz-iconbtn:hover{border-color:var(--red);color:var(--red)}
.wz-busy{display:flex;align-items:center;gap:12px;padding:12px 28px;font-size:12px;font-weight:700;color:var(--fg-dim);border-top:1px solid var(--border-subtle)}
.wz-busy-bar{position:relative;flex:none;width:120px;height:4px;border-radius:999px;overflow:hidden;background:color-mix(in srgb, var(--accent) 18%, transparent)}
.wz-busy-bar::after{content:'';position:absolute;top:0;bottom:0;width:40%;border-radius:999px;background:var(--accent);animation:wz-sweep 1.1s ease-in-out infinite}
@keyframes wz-sweep{0%{left:-40%}100%{left:100%}}
.wz-err{display:flex;align-items:flex-start;gap:10px;margin:0 28px 12px;padding:12px 16px;border-radius:10px;border:1px solid color-mix(in srgb, var(--red) 60%, var(--border));background:color-mix(in srgb, var(--red) 12%, var(--card));font-size:12px;line-height:1.5}
.wz-err>b{color:var(--red)}
.wz-foot{display:flex;align-items:center;gap:12px;padding:16px 28px;border-top:1px solid var(--border-subtle)}
@media (max-width:760px){.wz-hero,.wz-endcard{grid-template-columns:1fr}.wz-head{padding:18px 18px 0}.wz-body{padding:20px 18px 28px}.wz-foot{padding:14px 18px}.wz-vo{grid-template-columns:56px minmax(0,1fr) auto}.wz-vo>.wz-meta{display:none}}
@media (prefers-reduced-motion:reduce){.imkwz *{transition:none!important;animation:none!important}}
    </style>
    <div class="wz-dialog" role="dialog" aria-modal="true" aria-label="{{ atTitleText }}" sc-camel-on-click="{{ atStop }}" sc-camel-on-key-down="{{ atKey }}">
      <div class="wz-head">
        <div class="wz-top">
          <div class="wz-col"><span class="wz-eyebrow">{{ atStepLabel }}</span><span class="wz-title">{{ atTitleText }}</span></div>
          <button class="wz-x" title="Close" sc-camel-on-click="{{ atClose }}">×</button>
        </div>
        <div class="wz-progress"><span style="width:{{ atProgress }}"></span></div>
        <div class="wz-steps"><sc-for list="{{ atStepper }}" as="p"><button class="wz-step {{ p.cls }}" title="{{ p.title }}" sc-camel-on-click="{{ p.onClick }}"><b>{{ p.num }}</b>{{ p.label }}</button></sc-for></div>
      </div>
      <div class="wz-bodywrap" sc-camel-on-drag-over="{{ atDragOver }}" sc-camel-on-drag-leave="{{ atDragLeave }}" sc-camel-on-drop="{{ atDrop }}">
        <div class="wz-body" sc-camel-on-scroll="{{ atOnScroll }}">

          <sc-if value="{{ atIsVideo }}">
            <div class="wz-stack">
              <div class="wz-sec"><span class="wz-h2">What are you making?</span>
                <div class="wz-kinds"><sc-for list="{{ atKinds }}" as="k"><button class="wz-kind {{ k.cls }}" sc-camel-on-click="{{ k.onClick }}"><span class="wz-kind-ico">{{ k.icon }}</span><span class="wz-col" style="gap:6px;padding-right:24px"><span style="font-size:16px;font-weight:800">{{ k.label }}</span><span class="wz-meta">{{ k.sub }}</span></span><span class="wz-radio"></span></button></sc-for></div>
              </div>
              <div class="wz-sec"><span class="wz-h2">About your island</span>
                <div class="wz-grid2">
                  <label class="wz-field"><span class="wz-label">Title</span><input class="wz-input" value="{{ atTitle }}" sc-camel-on-change="{{ atOnTitle }}" placeholder="Island title"></label>
                  <label class="wz-field"><span class="wz-label">Island code</span><input class="wz-input" value="{{ atCode }}" sc-camel-on-change="{{ atOnCode }}" placeholder="1234-5678-9012" style="font-family:var(--font-mono)"></label>
                </div>
                <label class="wz-field"><span class="wz-label">Idea</span><textarea class="wz-input" value="{{ atIdea }}" sc-camel-on-change="{{ atOnIdea }}" placeholder="What the video should say about your island, for example: race across the sky through rings of fire"></textarea></label>
              </div>
              <sc-if value="{{ atIsTrailer }}"><div class="wz-sec"><span class="wz-h2">Style</span>
                <sc-for list="{{ atStyleGroups }}" as="g"><div class="wz-row"><span class="wz-label" style="width:64px">{{ g.label }}</span><sc-for list="{{ g.pills }}" as="q"><button class="wz-pill {{ q.cls }}" sc-camel-on-click="{{ q.onClick }}">{{ q.label }}</button></sc-for></div></sc-for>
                <div class="wz-row"><span class="wz-label" style="width:64px">Kind</span><sc-for list="{{ atRecipes }}" as="q"><button class="wz-pill {{ q.cls }}" sc-camel-on-click="{{ q.onClick }}">{{ q.label }}</button></sc-for></div>
                <sc-if value="{{ atIsShort }}"><div class="wz-row"><span class="wz-label" style="width:64px">Length</span><input class="wz-range" type="range" min="15" max="30" step="1" value="{{ atTarget }}" sc-camel-on-change="{{ atOnTarget }}"><span class="wz-count">{{ atTargetLabel }}</span><button class="wz-link" sc-camel-on-click="{{ atMakeLong }}">Make it longer</button></div></sc-if>
                <sc-if value="{{ atIsLong }}"><div class="wz-row"><span class="wz-label" style="width:64px">Length</span><input class="wz-input sm num" type="number" min="5" max="10800" value="{{ atTarget }}" sc-camel-on-change="{{ atOnTarget }}"><span class="wz-meta">seconds, up to 3 hours</span></div>
                <label class="wz-field"><span class="wz-label">Chapters</span><textarea class="wz-input" value="{{ atChapters }}" sc-camel-on-change="{{ atOnChapters }}" placeholder="One name per line, in order. Leave it empty for about one a minute."></textarea></label></sc-if>
              </div></sc-if>
              <sc-if value="{{ atIsGameplay }}"><div class="wz-sec"><span class="wz-h2">Length</span>
                <div class="wz-row"><input class="wz-range" type="range" min="15" max="180" step="5" value="{{ atGpLen }}" sc-camel-on-change="{{ atOnGpLen }}"><span class="wz-count">{{ atGpLenLabel }}</span></div>
              </div></sc-if>
            </div>
          </sc-if>

          <sc-if value="{{ atIsArtwork }}">
            <div class="wz-stack">
              <div class="wz-sec">
                <div class="wz-row" style="align-items:flex-end"><div class="wz-col" style="flex:1;min-width:220px"><span class="wz-h2">Your artwork</span><span class="wz-meta">Made in the Thumbnails tab from your key art. Used for Discover and for the end card.</span></div><button class="wz-pill" sc-camel-on-click="{{ atGoThumbs }}">Edit artwork ↗</button></div>
                <div class="wz-media-grid sm"><sc-for list="{{ atAssets }}" as="a"><div class="wz-mcard static {{ a.cls }}"><div class="wz-thumb contain" style="background-image:{{ a.img }}"><sc-if value="{{ a.noImg }}"><span class="wz-glyph">+</span></sc-if></div><div class="wz-minfo"><div class="wz-col"><span class="wz-mname">{{ a.label }}</span><span class="wz-meta">{{ a.sub }}</span></div></div></div></sc-for></div>
              </div>
              <sc-if value="{{ atIsTrailer }}"><div class="wz-sec">
                <div class="wz-col"><span class="wz-h2">End card</span><span class="wz-meta">The last seconds of your trailer: a logo or picture with the island code under it. Drop a PNG here to use it.</span></div>
                <div class="wz-endcard">
                  <div class="wz-endprev">
                    <sc-if value="{{ atHasEndImg }}"><div class="wz-endlogo" style="background-image:{{ atEndImg }}"></div><span class="wz-endtext">{{ atEndText }}</span></sc-if>
                    <sc-if value="{{ atNoEndImg }}"><span class="wz-endtitle">{{ atEndTitle }}</span><span class="wz-endtext">{{ atEndCode }}</span></sc-if>
                  </div>
                  <div class="wz-sec">
                    <div class="wz-col"><span class="wz-label">{{ atLogoStatus }}</span><span class="wz-meta">{{ atLogoHint }}</span></div>
                    <div class="wz-row">
                      <sc-if value="{{ atHasProjectLogo }}"><button class="wz-pill" sc-camel-on-click="{{ atUseProjectLogo }}">Use project logo</button></sc-if>
                      <label class="wz-pill">Upload PNG<input type="file" accept="image/png,image/jpeg,image/webp" sc-camel-on-change="{{ atUploadLogo }}" style="display:none"></label>
                      <sc-if value="{{ atHasLogo }}"><button class="wz-pill danger" sc-camel-on-click="{{ atClearLogo }}">× Remove</button></sc-if>
                    </div>
                    <div class="wz-divider"></div>
                    <sc-for list="{{ atImageRole }}" as="r"><div class="wz-role {{ r.cls }}"><span class="wz-role-ico">{{ r.icon }}</span><div class="wz-col"><span class="wz-label">{{ r.title }}</span><span class="wz-meta">{{ r.desc }}</span></div><div class="wz-role-pick"><sc-if value="{{ r.hasAlt }}"><button class="wz-link" sc-camel-on-click="{{ r.onAlt }}">{{ r.altLabel }}</button></sc-if><button class="wz-model" title="Choose a model" sc-camel-on-click="{{ r.onChoose }}"><span>{{ r.value }}</span><i>▾</i></button></div></div></sc-for>
                    <div class="wz-row"><button class="wz-btn" disabled="{{ atCantPicture }}" sc-camel-on-click="{{ atMakePicture }}">{{ atPicLabel }}</button><span class="wz-meta" style="flex:1;min-width:180px">{{ atPictureHint }}</span></div>
                    <sc-if value="{{ atImgAsk }}"><div class="wz-ask"><span>{{ atImgAskText }}</span><div class="wz-row"><button class="wz-cta" sc-camel-on-click="{{ atPictureGo }}">Make the picture</button><button class="wz-pill" sc-camel-on-click="{{ atPictureCancel }}">Cancel</button></div></div></sc-if>
                  </div>
                </div>
              </div></sc-if>
              <sc-if value="{{ atIsGameplay }}"><div class="wz-note">Gameplay videos show only the game, so no logo or text is added. Your artwork is used for the Discover thumbnails.</div></sc-if>
            </div>
          </sc-if>

          <sc-if value="{{ atIsFootage }}">
            <div class="wz-stack">
              <div class="wz-row" style="align-items:flex-end"><div class="wz-col" style="flex:1;min-width:240px"><span class="wz-h2">{{ atFootageTitle }}</span><span class="wz-meta">{{ atFootageHint }}</span></div><button class="wz-btn" sc-camel-on-click="{{ atAddFootage }}">+ Add your own footage</button></div>
              <sc-if value="{{ atNoFootage }}"><div class="wz-empty"><span class="wz-empty-ico">⤓</span><span style="font-size:16px;font-weight:800">Drop your recordings here</span><span class="wz-meta" style="max-width:440px">Or add them from your PC: long captures are linked in place, so even hour-long videos add instantly.</span><button class="wz-cta" sc-camel-on-click="{{ atAddFootage }}">+ Add your own footage</button></div></sc-if>
              <sc-if value="{{ atNoneChosen }}"><div class="wz-note">No videos in this trailer yet. Add one from the list below, or drop new videos here.</div></sc-if>
              <sc-if value="{{ atHasGridA }}"><div class="wz-sec">
                <div class="wz-row"><span class="wz-label">{{ atGridATitle }}</span><span class="wz-count">{{ atGridACount }}</span></div>
                <div class="wz-media-grid"><sc-for list="{{ atGridA }}" as="f"><div class="wz-mcard {{ f.cls }}" role="button" sc-camel-tab-index="0" title="{{ f.name }}" sc-camel-on-click="{{ f.onClick }}" sc-camel-on-mouse-enter="{{ f.onEnter }}" sc-camel-on-mouse-leave="{{ f.onLeave }}">
                  <div class="wz-thumb" style="background-image:{{ f.poster }}" sc-camel-on-mouse-move="{{ f.onMove }}">
                    <sc-if value="{{ f.posterVideo }}"><video class="wz-fill" src="{{ f.url }}" muted="{{ true }}" preload="metadata" sc-camel-plays-inline="{{ true }}" sc-camel-on-loaded-metadata="{{ atPosterSeek }}"></video></sc-if>
                    <sc-if value="{{ f.playing }}"><video class="wz-fill" src="{{ f.url }}" muted="{{ true }}" loop="{{ true }}" sc-camel-auto-play="{{ true }}" sc-camel-plays-inline="{{ true }}" preload="auto" sc-camel-on-loaded-metadata="{{ atVidStart }}"></video></sc-if>
                    <sc-if value="{{ f.noPicture }}"><span class="wz-glyph">▶</span></sc-if>
                    <sc-if value="{{ f.processing }}"><div class="wz-prog"><span>{{ f.pctLabel }}</span><div class="wz-bar"><span style="width:{{ f.pct }}"></span></div></div></sc-if>
                    <sc-if value="{{ f.failed }}"><div class="wz-prog"><span style="color:var(--red)">Could not be processed</span><button class="wz-pill sm" sc-camel-on-click="{{ f.onRetry }}">Retry</button></div></sc-if>
                    <sc-if value="{{ f.hasDur }}"><span class="wz-dur">{{ f.dur }}</span></sc-if>
                    <sc-if value="{{ f.on }}"><span class="wz-check">✓</span></sc-if>
                  </div>
                  <div class="wz-col" style="gap:6px"><span class="wz-mname">{{ f.name }}</span><div class="wz-cardfoot"><span class="wz-meta">{{ f.sub }}</span><button class="wz-pill sm {{ f.actCls }}" title="{{ f.actTitle }}" sc-camel-on-click="{{ f.onAct }}">{{ f.actLabel }}</button></div></div>
                </div></sc-for></div>
              </div></sc-if>
              <sc-if value="{{ atHasGridB }}"><div class="wz-sec">
                <div class="wz-row"><span class="wz-label">{{ atGridBTitle }}</span><span class="wz-count">{{ atGridBCount }}</span></div>
                <div class="wz-media-grid"><sc-for list="{{ atGridB }}" as="f"><div class="wz-mcard {{ f.cls }}" role="button" sc-camel-tab-index="0" title="{{ f.name }}" sc-camel-on-click="{{ f.onClick }}" sc-camel-on-mouse-enter="{{ f.onEnter }}" sc-camel-on-mouse-leave="{{ f.onLeave }}">
                  <div class="wz-thumb" style="background-image:{{ f.poster }}" sc-camel-on-mouse-move="{{ f.onMove }}">
                    <sc-if value="{{ f.posterVideo }}"><video class="wz-fill" src="{{ f.url }}" muted="{{ true }}" preload="metadata" sc-camel-plays-inline="{{ true }}" sc-camel-on-loaded-metadata="{{ atPosterSeek }}"></video></sc-if>
                    <sc-if value="{{ f.playing }}"><video class="wz-fill" src="{{ f.url }}" muted="{{ true }}" loop="{{ true }}" sc-camel-auto-play="{{ true }}" sc-camel-plays-inline="{{ true }}" preload="auto" sc-camel-on-loaded-metadata="{{ atVidStart }}"></video></sc-if>
                    <sc-if value="{{ f.noPicture }}"><span class="wz-glyph">▶</span></sc-if>
                    <sc-if value="{{ f.processing }}"><div class="wz-prog"><span>{{ f.pctLabel }}</span><div class="wz-bar"><span style="width:{{ f.pct }}"></span></div></div></sc-if>
                    <sc-if value="{{ f.failed }}"><div class="wz-prog"><span style="color:var(--red)">Could not be processed</span><button class="wz-pill sm" sc-camel-on-click="{{ f.onRetry }}">Retry</button></div></sc-if>
                    <sc-if value="{{ f.hasDur }}"><span class="wz-dur">{{ f.dur }}</span></sc-if>
                  </div>
                  <div class="wz-col" style="gap:6px"><span class="wz-mname">{{ f.name }}</span><div class="wz-cardfoot"><span class="wz-meta">{{ f.sub }}</span><button class="wz-pill sm {{ f.actCls }}" title="{{ f.actTitle }}" sc-camel-on-click="{{ f.onAct }}">{{ f.actLabel }}</button></div></div>
                </div></sc-for></div>
              </div></sc-if>
              <sc-if value="{{ atIsGameplay }}"><div class="wz-note"><span>Start at</span><input class="wz-input sm num" value="{{ atGpStart }}" sc-camel-on-change="{{ atOnGpStart }}"><span>seconds into the recording (0 is the lobby, as Epic asks).</span></div></sc-if>
            </div>
          </sc-if>

          <sc-if value="{{ atIsAudio }}">
            <sc-if value="{{ atIsGameplay }}"><div class="wz-empty"><span class="wz-empty-ico">♪</span><span style="font-size:16px;font-weight:800">The game’s own sound</span><span class="wz-meta" style="max-width:460px">Epic does not allow added music, sound effects or voice-over in gameplay videos, so there is nothing to add here.</span></div></sc-if>
            <sc-if value="{{ atIsTrailer }}"><div class="wz-stack">
              <div class="wz-sec">
                <div class="wz-row" style="align-items:flex-end"><div class="wz-col" style="flex:1;min-width:240px"><span class="wz-h2">Music</span><span class="wz-meta">Pick one audio file as the music: it fades in and out and drops under the voice-over. For Discover, use music from Fortnite’s Licensed Music Box.</span></div><button class="wz-btn" sc-camel-on-click="{{ atAddMusic }}">+ Add music file</button></div>
                <div class="wz-acards">
                  <div class="wz-acard {{ atNoMusic.cls }}" role="button" sc-camel-tab-index="0" sc-camel-on-click="{{ atNoMusic.onPick }}"><span class="wz-playbtn ghost">∅</span><div class="wz-col"><span class="wz-mname">No music</span><span class="wz-meta">Only the footage’s own sound and the voice-over</span></div><sc-if value="{{ atNoMusic.on }}"><span class="wz-check">✓</span></sc-if></div>
                  <sc-for list="{{ atMusicCards }}" as="a"><div class="wz-acard {{ a.cls }}" role="button" sc-camel-tab-index="0" title="{{ a.name }}" sc-camel-on-click="{{ a.onPick }}">
                    <button class="wz-playbtn {{ a.playCls }}" title="{{ a.playTitle }}" disabled="{{ a.cantPlay }}" sc-camel-on-click="{{ a.onPlay }}">{{ a.playIcon }}</button>
                    <div class="wz-col"><span class="wz-mname">{{ a.name }}</span><span class="wz-meta">{{ a.sub }}</span><sc-if value="{{ a.hasWave }}"><div class="wz-wave" style="background-image:{{ a.wave }}"></div></sc-if></div>
                    <sc-if value="{{ a.on }}"><span class="wz-check">✓</span></sc-if>
                    <sc-if value="{{ a.playing }}"><audio src="{{ a.url }}" sc-camel-auto-play="{{ true }}" sc-camel-on-ended="{{ atStopAudio }}" sc-camel-on-error="{{ atStopAudio }}"></audio></sc-if>
                  </div></sc-for>
                </div>
                <sc-if value="{{ atNoAudio }}"><span class="wz-meta">No audio files in this project yet. Add one, or drop MP3, WAV or OGG files anywhere on this step.</span></sc-if>
              </div>
              <div class="wz-sec">
                <span class="wz-h2">Voice-over</span>
                <button class="wz-toggle {{ atAiVoCls }}" role="switch" aria-checked="{{ atAiVo }}" sc-camel-on-click="{{ atToggleAiVo }}"><span class="wz-switch"></span><span class="wz-col"><span class="wz-label">Let the AI write and place voice-over lines</span><span class="wz-meta">An AI model writes short lines from your title and idea and places each one at the right moment. You read and change them before Create.</span></span></button>
                <sc-if value="{{ atAiVo }}"><div class="wz-roles">
                  <div class="wz-role {{ atVoiceOpen }}"><span class="wz-role-ico">🎙</span><div class="wz-col"><span class="wz-label">Voice</span><span class="wz-meta">Who speaks the lines.</span></div><div class="wz-role-pick"><button class="wz-model" title="Choose a voice" sc-camel-on-click="{{ atChooseVoice }}"><span>{{ atVoiceLabel }}</span><i>▾</i></button></div></div>
                  <sc-for list="{{ atScriptRole }}" as="r"><div class="wz-role {{ r.cls }}"><span class="wz-role-ico">{{ r.icon }}</span><div class="wz-col"><span class="wz-label">{{ r.title }}</span><span class="wz-meta">{{ r.desc }}</span></div><div class="wz-role-pick"><sc-if value="{{ r.hasAlt }}"><button class="wz-link" sc-camel-on-click="{{ r.onAlt }}">{{ r.altLabel }}</button></sc-if><button class="wz-model" title="Choose a model" sc-camel-on-click="{{ r.onChoose }}"><span>{{ r.value }}</span><i>▾</i></button></div></div></sc-for>
                </div></sc-if>
                <div class="wz-note"><span>Write or record your own lines in the Voice-over panel (🎙) in the editor.</span><button class="wz-link" sc-camel-on-click="{{ atOpenVoicePanel }}">Open it</button></div>
              </div>
            </div></sc-if>
          </sc-if>

          <sc-if value="{{ atIsOverview }}">
            <div class="wz-stack">
              <div class="wz-hero">
                <div class="wz-hero-art {{ atHeroCls }}" style="background-image:{{ atHeroImg }}">
                  <div class="wz-hero-shade">
                    <div class="wz-row" style="gap:6px"><span class="wz-badge acc">{{ atKindLabel }}</span><sc-if value="{{ atHasCode }}"><span class="wz-badge mono">{{ atCode }}</span></sc-if></div>
                    <span class="wz-hero-title">{{ atHeroTitle }}</span>
                    <sc-if value="{{ atHasIdea }}"><span class="wz-hero-idea">{{ atIdea }}</span></sc-if>
                    <div class="wz-row" style="gap:6px"><sc-for list="{{ atHeroChips }}" as="c"><span class="wz-badge">{{ c.label }}</span></sc-for></div>
                  </div>
                </div>
                <div class="wz-make">
                  <span class="wz-label">What will be made</span>
                  <div><sc-for list="{{ atMakeRows }}" as="r"><div class="wz-kv"><span>{{ r.k }}</span><span>{{ r.v }}</span></div></sc-for></div>
                  <span class="wz-sp"></span>
                  <button class="wz-cta wide" disabled="{{ atIsBusy }}" sc-camel-on-click="{{ atOverviewGo }}">{{ atPlanCta }}</button>
                  <span class="wz-meta" style="text-align:center">{{ atPlanNote }}</span>
                </div>
              </div>
              <div class="wz-sums">
                <div class="wz-sum"><div class="wz-sum-head"><span class="wz-label">Footage</span><span class="wz-sp"></span><button class="wz-pill sm" sc-camel-on-click="{{ atEditFootage }}">Edit</button></div>
                  <sc-if value="{{ atHasSumThumbs }}"><div class="wz-strip"><sc-for list="{{ atSumThumbs }}" as="t"><div style="background-image:{{ t.img }}">{{ t.text }}</div></sc-for></div></sc-if>
                  <span class="wz-meta">{{ atSumFootage }}</span></div>
                <div class="wz-sum"><div class="wz-sum-head"><span class="wz-label">Audio</span><span class="wz-sp"></span><button class="wz-pill sm" sc-camel-on-click="{{ atEditAudio }}">Edit</button></div>
                  <div class="wz-line"><span class="wz-ico">♪</span><b>{{ atSumMusic }}</b></div>
                  <div class="wz-line"><span class="wz-ico">🎙</span><b>{{ atSumVo }}</b></div></div>
                <div class="wz-sum"><div class="wz-sum-head"><span class="wz-label">Artwork</span><span class="wz-sp"></span><button class="wz-pill sm" sc-camel-on-click="{{ atEditArtwork }}">Edit</button></div>
                  <div class="wz-line"><div class="wz-minithumb" style="background-image:{{ atSumLogoImg }}">{{ atSumLogoGlyph }}</div><b>{{ atSumLogo }}</b></div></div>
              </div>
              <div class="wz-sum">
                <div class="wz-col"><span class="wz-label">AI team</span><span class="wz-meta">Pick a model for each job. The built-in planner works without AI.</span></div>
                <div class="wz-roles"><sc-for list="{{ atRoles }}" as="r"><div class="wz-role {{ r.cls }}"><span class="wz-role-ico">{{ r.icon }}</span><div class="wz-col"><span class="wz-label">{{ r.title }}</span><span class="wz-meta">{{ r.desc }}</span></div><div class="wz-role-pick"><sc-if value="{{ r.hasAlt }}"><button class="wz-link" sc-camel-on-click="{{ r.onAlt }}">{{ r.altLabel }}</button></sc-if><button class="wz-model" title="Choose a model" sc-camel-on-click="{{ r.onChoose }}"><span>{{ r.value }}</span><i>▾</i></button></div></div></sc-for></div>
              </div>
            </div>
          </sc-if>

          <sc-if value="{{ atIsPlan }}">
            <div class="wz-stack">
              <div class="wz-col"><span class="wz-h2">Your video, part by part</span><span class="wz-meta">Change anything you like, then Create. Nothing is added to your project until you do, and everything stays editable afterwards.</span></div>
              <div class="wz-timeline"><sc-for list="{{ atBar }}" as="p"><div class="wz-seg" style="flex:{{ p.flex }};background:{{ p.bg }};border-color:{{ p.border }}"><span style="font-size:12px;font-weight:800">{{ p.name }}</span><span class="wz-meta" style="font-size:11px">{{ p.len }}</span></div></sc-for></div>
              <sc-if value="{{ atHasOpenings }}"><div class="wz-row"><span class="wz-label">Opening</span><sc-for list="{{ atOpenings }}" as="q"><button class="wz-pill {{ q.cls }}" sc-camel-on-click="{{ q.onClick }}">{{ q.label }}</button></sc-for></div></sc-if>
              <sc-if value="{{ atHasWarn }}"><div class="wz-note warn">⚠ {{ atWarn }}</div></sc-if>
              <sc-if value="{{ atHasVoNote }}"><div class="wz-note warn">🎙 {{ atVoNote }}</div></sc-if>
              <sc-if value="{{ atHasTake }}"><div class="wz-take"><div class="wz-thumb" style="background-image:{{ atTakeThumb }}"></div><div class="wz-sec" style="gap:10px"><span class="wz-label">{{ atTakeName }}</span>
                <div class="wz-row"><label class="wz-mini">Start <input class="wz-input sm num" value="{{ atTakeIn }}" sc-camel-on-change="{{ atOnTakeIn }}"> s</label><label class="wz-mini">Length <input class="wz-input sm num" value="{{ atTakeLen }}" sc-camel-on-change="{{ atOnTakeLen }}"> s</label></div>
                <span class="wz-meta">One unedited take: no cuts, text or added sound.</span></div></div></sc-if>
              <sc-if value="{{ atHasVo }}"><div class="wz-section">
                <div class="wz-row"><span class="wz-label">Voice-over</span><span class="wz-count">{{ atVoCount }}</span><span class="wz-sp"></span><span class="wz-meta">{{ atVoVoice }}</span></div>
                <sc-for list="{{ atVoLines }}" as="l"><div class="wz-vo"><span class="wz-time">{{ l.time }}</span><span class="wz-meta" style="white-space:nowrap;overflow:hidden;text-overflow:ellipsis">{{ l.section }}</span><input class="wz-input sm" value="{{ l.text }}" sc-camel-on-change="{{ l.onText }}"><button class="wz-iconbtn" title="Remove this line" sc-camel-on-click="{{ l.onRemove }}">×</button></div></sc-for>
              </div></sc-if>
              <sc-for list="{{ atSections }}" as="p">
                <div class="wz-section">
                  <div class="wz-row">
                    <span class="wz-dot" style="background:{{ p.color }}"></span>
                    <input class="wz-input sm" value="{{ p.name }}" sc-camel-on-change="{{ p.onName }}" style="width:180px;font-weight:800">
                    <span class="wz-sp"></span>
                    <label class="wz-mini">Length <input class="wz-input sm num" value="{{ p.length }}" sc-camel-on-change="{{ p.onLength }}"> s</label>
                    <sc-if value="{{ p.hasShots }}"><label class="wz-mini">Cut every <input class="wz-input sm num" value="{{ p.cut }}" sc-camel-on-change="{{ p.onCut }}"> s</label><label class="wz-mini">Energy <input type="range" min="0" max="1" step="0.05" value="{{ p.energy }}" sc-camel-on-change="{{ p.onEnergy }}" style="width:90px"></label></sc-if>
                    <label class="wz-mini">Transition <select class="wz-input sm" value="{{ p.transition }}" sc-camel-on-change="{{ p.onTransition }}" style="width:auto"><sc-for list="{{ atTransOpts }}" as="q"><option value="{{ q.id }}">{{ q.label }}</option></sc-for></select></label>
                  </div>
                  <label class="wz-mini wide">Text <input class="wz-input sm" value="{{ p.text }}" sc-camel-on-change="{{ p.onText }}" placeholder="{{ p.textHint }}"></label>
                  <sc-if value="{{ p.hasShots }}"><div class="wz-shots"><sc-for list="{{ p.shots }}" as="q"><div class="wz-shot {{ q.cls }}"><div class="wz-thumb" style="background-image:{{ q.thumb }}"><span class="wz-dur">{{ q.at }}</span></div><div class="wz-row" style="gap:6px;flex-wrap:nowrap"><button class="wz-pill sm {{ q.useCls }}" sc-camel-on-click="{{ q.onUse }}">{{ q.useLabel }}</button><button class="wz-pill sm" title="Swap for another shot" sc-camel-on-click="{{ q.onSwap }}">⇄ Swap</button></div><span class="wz-meta" style="white-space:nowrap;overflow:hidden;text-overflow:ellipsis">{{ q.label }}</span></div></sc-for></div></sc-if>
                </div>
              </sc-for>
            </div>
          </sc-if>

        </div>
        <sc-if value="{{ atDragging }}"><div class="wz-dropmask"><div><span class="wz-empty-ico">⤓</span><span>{{ atDropText }}</span></div></div></sc-if>
      </div>
      <sc-if value="{{ atIsBusy }}"><div class="wz-busy"><span class="wz-busy-bar"></span><span>{{ atBusy }}</span></div></sc-if>
      <sc-if value="{{ atHasError }}"><div class="wz-err"><b>⚠</b><span>{{ atError }}</span></div></sc-if>
      <div class="wz-foot">
        <sc-if value="{{ atShowBack }}"><button class="wz-btn" sc-camel-on-click="{{ atBack }}">‹ Back</button></sc-if>
        <span class="wz-sp"></span>
        <sc-if value="{{ atHasFootNote }}"><span class="wz-meta">{{ atFootNote }}</span></sc-if>
        <sc-if value="{{ atShowRepick }}"><button class="wz-btn" disabled="{{ atIsBusy }}" sc-camel-on-click="{{ atRepick }}">↻ Re-pick shots</button></sc-if>
        <sc-if value="{{ atShowNext }}"><button class="wz-cta" disabled="{{ atIsBusy }}" sc-camel-on-click="{{ atNext }}">{{ atNextLabel }}</button></sc-if>
        <sc-if value="{{ atIsPlan }}"><button class="wz-cta" disabled="{{ atIsBusy }}" sc-camel-on-click="{{ atBuild }}">{{ atCreateLabel }}</button></sc-if>
      </div>
      <sc-if value="{{ atPickOpen }}" leave="">
        <div class="wz-pick-veil" sc-camel-on-click="{{ atPickClose }}"></div>
        <div class="wz-pick" data-anim="menu" style="{{ atPickPos }}">
          <div class="wz-pick-head"><span class="wz-pick-title">{{ atPickTitle }}</span><input class="wz-search" value="{{ atPickQ }}" placeholder="Search…" sc-camel-auto-focus="{{ true }}" sc-camel-spell-check="{{ false }}" sc-camel-on-change="{{ atPickQuery }}" sc-camel-on-key-down="{{ atPickKey }}"></div>
          <div class="wz-pick-list">
            <sc-for list="{{ atPickTop }}" as="o"><button class="wz-opt {{ o.cls }}" sc-camel-on-click="{{ o.onClick }}"><span class="wz-col"><span class="wz-oname">{{ o.name }}</span><small>{{ o.sub }}</small></span><b class="wz-ok">{{ o.mark }}</b></button></sc-for>
            <sc-for list="{{ atPickGroups }}" as="g"><div class="wz-pick-group"><span>{{ g.name }}</span><span>{{ g.count }}</span></div><sc-for list="{{ g.items }}" as="o"><button class="wz-opt {{ o.cls }}" sc-camel-on-click="{{ o.onClick }}"><span class="wz-col"><span class="wz-oname">{{ o.name }}</span><small>{{ o.sub }}</small></span><sc-for list="{{ o.tags }}" as="t"><em class="wz-tag">{{ t }}</em></sc-for><b class="wz-ok">{{ o.mark }}</b></button></sc-for></sc-for>
            <sc-if value="{{ atPickEmpty }}"><div class="wz-meta" style="padding:14px 10px">Nothing matches your search.</div></sc-if>
          </div>
          <sc-if value="{{ atHasPickNote }}"><div class="wz-pick-note">{{ atPickNote }}</div></sc-if>
        </div>
      </sc-if>
    </div>
  </div>
</sc-if>
`);
