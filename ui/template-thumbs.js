/* Thumbnails tab. */
window.IMK_TEMPLATE=window.IMK_TEMPLATE.replace('@@IMK_PART_THUMBS@@',()=>String.raw`<sc-if value="{{ isThumbs }}" hint-placeholder-val="{{ true }}">
<main data-anim="page" style="display:flex;flex-wrap:wrap;flex:1">
  <aside style="border-right:1px solid var(--border-subtle);padding:22px;display:flex;flex-direction:column;gap:22px;flex:1 1 340px;max-width:400px;min-width:0">
    <section style="display:flex;flex-direction:column;gap:12px;padding-bottom:20px;border-bottom:1px solid var(--border-subtle)">
      <div style="display:flex;align-items:center;gap:2px;background:var(--input-bg);border:1px solid var(--border);border-radius:4px;padding:3px">
        <sc-for list="{{ variantOpts }}" as="o" hint-placeholder-count="2"><button sc-camel-on-click="{{ o.onClick }}" title="{{ o.title }}" style="flex:1;border:0;cursor:pointer;font:inherit;font-size:13px;font-weight:700;height:32px;padding:0 12px;border-radius:3px;background:{{ o.bg }};color:{{ o.color }};white-space:nowrap">{{ o.label }}</button></sc-for>
        <sc-if value="{{ hasB }}"><button sc-camel-on-click="{{ removeB }}" title="Remove variant B" style="border:0;background:transparent;color:var(--muted);font:inherit;font-size:14px;width:28px;height:32px;cursor:pointer;padding:0" style-hover="color:var(--red)">×</button></sc-if>
      </div>
      <div sc-camel-on-click="{{ toggleSafe }}" style="display:flex;align-items:center;justify-content:space-between;gap:12px;cursor:pointer">
        <div style="display:flex;flex-direction:column;gap:2px"><span style="font-size:13px">Safe areas</span><span style="font-size:11px;color:var(--muted)">Show where the in-game UI covers your art</span></div>
        <div style="width:34px;height:20px;border-radius:10px;background:{{ safeTrack }};position:relative;flex-shrink:0"><div style="position:absolute;top:2px;left:{{ safeKnob }};width:16px;height:16px;border-radius:50%;background:var(--fg)"></div></div>
      </div>
    </section>

    <section style="display:flex;flex-direction:column;gap:12px">
      <div style="display:flex;align-items:baseline;gap:8px"><span style="font-family:var(--font-mono);font-size:11px;color:var(--accent)">01</span><h2 style="margin:0;font-size:14px;font-weight:600">Source thumbnail</h2></div>
      <p style="margin:0;font-size:12px;color:var(--muted);line-height:1.5;text-wrap:pretty">Upload your finished key art with the logo on it. We split it into art-only, a transparent logo, and every required size.</p>
      <sc-if value="{{ noSrc }}" hint-placeholder-val="{{ true }}">
        <label sc-camel-on-drag-over="{{ prevent }}" sc-camel-on-drop="{{ onSrcDrop }}" style="display:flex;flex-direction:column;align-items:center;justify-content:center;gap:6px;border:1.5px dashed var(--border-light);border-radius:4px;padding:28px 16px;cursor:pointer;background:var(--card);text-align:center" style-hover="border-color:var(--accent)">
          <input type="file" accept="image/png,image/jpeg" sc-camel-on-change="{{ onSrcFile }}" style="display:none">
          <div style="font-size:13px;font-weight:600">Drop thumbnail or click to browse</div>
          <div style="font-size:11px;color:var(--muted)">PNG or JPG · 1920×1080 or larger recommended</div>
        </label>
        <button sc-camel-on-click="{{ loadSample }}" style="align-self:flex-start;border:1px solid var(--border);background:transparent;color:var(--muted);font:inherit;font-size:12px;padding:6px 10px;border-radius:3px;cursor:pointer;white-space:nowrap" style-hover="color:var(--fg);border-color:var(--border-light)">Try with a sample image</button>
      </sc-if>
      <sc-if value="{{ hasSrc }}">
        <div style="font-size:11px;color:var(--muted);display:flex;justify-content:space-between;gap:8px"><span style="overflow:hidden;text-overflow:ellipsis;white-space:nowrap">{{ srcName }}</span><span style="font-family:var(--font-mono)">{{ srcDims }}</span></div>
        <div ref="{{ boxWrap }}" sc-camel-on-mouse-down="{{ onWrapDown }}" style="position:relative;border-radius:3px;overflow:hidden;cursor:crosshair;user-select:none;border:1px solid var(--border)">
          <img src="{{ src }}" draggable="false" style="display:block;width:100%;pointer-events:none">
          <div sc-camel-on-mouse-down="{{ onBoxDown }}" style="position:absolute;left:{{ boxL }};top:{{ boxT }};width:{{ boxW }};height:{{ boxH }};border:1.5px solid var(--accent);box-shadow:0 0 0 9999px color-mix(in srgb, var(--bg) 45%, transparent);cursor:move">
            <div style="position:absolute;top:-20px;left:-1.5px;background:var(--accent);color:var(--fg-inverse);font-size:10px;font-weight:700;padding:2px 6px;border-radius:3px 3px 0 0;white-space:nowrap">LOGO</div>
            <div sc-camel-on-mouse-down="{{ onHandleDown }}" style="position:absolute;right:-6px;bottom:-6px;width:12px;height:12px;background:var(--accent);border-radius:2px;cursor:nwse-resize"></div>
          </div>
        </div>
        <div style="font-size:11px;color:var(--muted);line-height:1.5">Drag the box to fit your logo, or click-drag on the image to redraw it.</div>
        <button sc-camel-on-click="{{ clearSrc }}" style="align-self:flex-start;border:1px solid var(--border);background:transparent;color:var(--muted);font:inherit;font-size:12px;padding:6px 10px;border-radius:3px;cursor:pointer" style-hover="color:var(--fg)">Replace source</button>
      </sc-if>
    </section>

    <section style="display:flex;flex-direction:column;gap:12px;border-top:1px solid var(--border-subtle);padding-top:20px">
      <div style="display:flex;align-items:baseline;gap:8px"><span style="font-family:var(--font-mono);font-size:11px;color:var(--accent)">02</span><h2 style="margin:0;font-size:14px;font-weight:600">Logo separation</h2></div>
      <div sc-camel-on-click="{{ toggleKey }}" style="display:flex;align-items:center;justify-content:space-between;gap:12px;cursor:pointer">
        <div style="display:flex;flex-direction:column;gap:2px"><span style="font-size:13px">Remove background behind logo</span><span style="font-size:11px;color:var(--muted)">Keys out the colour around the logo for a transparent PNG</span></div>
        <div style="width:34px;height:20px;border-radius:4px;background:{{ keyTrack }};position:relative;flex-shrink:0"><div style="position:absolute;top:2px;left:{{ keyKnob }};width:16px;height:16px;border-radius:50%;background:var(--fg)"></div></div>
      </div>
      <sc-if value="{{ keyBg }}">
        <div style="display:flex;flex-direction:column;gap:6px">
          <div style="display:flex;justify-content:space-between;font-size:12px;color:var(--muted)"><span>Key tolerance</span><span style="font-family:var(--font-mono)">{{ threshold }}</span></div>
          <input type="range" min="10" max="160" value="{{ threshold }}" sc-camel-on-change="{{ onThreshold }}">
        </div>
      </sc-if>
      <div style="display:grid;grid-template-columns:1fr 1fr;gap:8px">
        <label style="display:flex;flex-direction:column;gap:2px;border:1px solid var(--border);border-radius:3px;padding:10px;cursor:pointer;background:var(--card)" style-hover="border-color:var(--border-light)">
          <input type="file" accept="image/png" sc-camel-on-change="{{ onOwnLogo }}" style="display:none">
          <span style="font-size:12px;font-weight:600">{{ ownLogoLabel }}</span><span style="font-size:11px;color:var(--muted)">Override with your own PNG</span>
        </label>
        <label style="display:flex;flex-direction:column;gap:2px;border:1px solid var(--border);border-radius:3px;padding:10px;cursor:pointer;background:var(--card)" style-hover="border-color:var(--border-light)">
          <input type="file" accept="image/png,image/jpeg" sc-camel-on-change="{{ onOwnArt }}" style="display:none">
          <span style="font-size:12px;font-weight:600">{{ ownArtLabel }}</span><span style="font-size:11px;color:var(--muted)">Skip auto-fill of logo area</span>
        </label>
      </div>
      <sc-if value="{{ hasOverrides }}"><button sc-camel-on-click="{{ clearOverrides }}" style="align-self:flex-start;border:0;background:transparent;color:var(--muted);font:inherit;font-size:11px;padding:0;cursor:pointer;text-decoration:underline">Clear overrides</button></sc-if>
    </section>

    <section style="display:flex;flex-direction:column;gap:12px;border-top:1px solid var(--border-subtle);padding-top:20px">
      <div style="display:flex;align-items:baseline;gap:8px"><span style="font-family:var(--font-mono);font-size:11px;color:var(--accent)">03</span><h2 style="margin:0;font-size:14px;font-weight:600">Logo placement</h2></div>
      <div style="display:flex;gap:4px;background:var(--card);border:1px solid var(--border);border-radius:3px;padding:3px">
        <sc-for list="{{ posOpts }}" as="o" hint-placeholder-count="2">
          <button sc-camel-on-click="{{ o.onClick }}" style="flex:1;border:0;cursor:pointer;font:inherit;font-size:12px;font-weight:600;padding:7px;border-radius:2px;background:{{ o.bg }};color:{{ o.color }}">{{ o.label }}</button>
        </sc-for>
      </div>
      <div style="display:flex;flex-direction:column;gap:6px">
        <div style="display:flex;justify-content:space-between;font-size:12px;color:var(--muted)"><span>Logo width · landscape</span><span style="font-family:var(--font-mono)">{{ logoScaleL }}%</span></div>
        <input type="range" min="25" max="80" value="{{ logoScaleL }}" sc-camel-on-change="{{ onScaleL }}">
      </div>
      <div style="display:flex;flex-direction:column;gap:6px">
        <div style="display:flex;justify-content:space-between;font-size:12px;color:var(--muted)"><span>Logo width · portrait</span><span style="font-family:var(--font-mono)">{{ logoScaleP }}%</span></div>
        <input type="range" min="40" max="95" value="{{ logoScaleP }}" sc-camel-on-change="{{ onScaleP }}">
      </div>
      <p style="margin:0;font-size:11px;color:var(--muted);line-height:1.5;text-wrap:pretty">Logos are trimmed and kept inside the 15% top/bottom UI zones, matching how Discover composites art-only tiles.</p>
    </section>
    <section style="display:flex;flex-direction:column;gap:14px;border-top:1px solid var(--border-subtle);padding-top:20px">
      <div style="display:flex;align-items:baseline;gap:8px"><span style="font-family:var(--font-mono);font-size:11px;color:var(--accent)">04</span><h2 style="margin:0;font-size:14px;font-weight:600">Adjust</h2><button sc-camel-on-click="{{ resetAdj }}" style="margin-left:auto;border:0;background:transparent;color:var(--muted);font:inherit;font-size:11px;cursor:pointer;text-decoration:underline;padding:0">Reset all</button></div>
      <sc-for list="{{ adjGroups }}" as="g" hint-placeholder-count="2">
        <div style="display:flex;flex-direction:column;gap:10px">
          <span style="font-size:11px;color:var(--muted);text-transform:uppercase;letter-spacing:.06em">{{ g.title }}</span>
          <sc-for list="{{ g.fields }}" as="f" hint-placeholder-count="4"><div style="display:flex;flex-direction:column;gap:4px"><div style="display:flex;justify-content:space-between;font-size:12px;color:var(--muted)"><span>{{ f.label }}</span><span style="font-family:var(--font-mono);color:var(--fg)">{{ f.val }}</span></div><input type="range" min="{{ f.min }}" max="{{ f.max }}" step="{{ f.step }}" value="{{ f.value }}" sc-camel-on-change="{{ f.onChange }}" sc-camel-on-double-click="{{ f.onReset }}"></div></sc-for>
        </div>
      </sc-for>
      <p style="margin:0;font-size:11px;color:var(--muted)">Double-click any slider to reset it.</p>
    </section>
  </aside>

  <section style="padding:22px 24px 40px;display:flex;flex-direction:column;gap:26px;min-width:0;flex:999 1 480px">
    <div style="display:flex;align-items:center;gap:12px;flex-wrap:wrap">
      <h1 style="margin:0;font-size:20px;font-weight:700;letter-spacing:-0.02em">Thumbnails</h1>
      <div style="margin-left:auto;display:flex;gap:12px;align-items:center;flex-wrap:wrap">
        <sc-if value="{{ hasB }}"><button sc-camel-on-click="{{ downloadAB }}" style="border:1px solid var(--border-subtle);background:var(--btn-bg);color:var(--fg);font:inherit;font-size:13px;font-weight:700;padding:9px 14px;border-radius:3px;cursor:pointer;white-space:nowrap">Download A + B</button></sc-if>
    <button sc-camel-on-click="{{ downloadAll }}" disabled="{{ noOut }}" style="border:0;background:var(--accent);color:var(--fg-inverse);font:inherit;font-size:13px;font-weight:700;padding:8px 14px;border-radius:3px;cursor:pointer">{{ dlAllLabel }}</button>
      </div>
    </div>

    <div style="display:flex;flex-direction:column;gap:12px">
      <div style="display:flex;align-items:baseline;gap:10px"><h3 style="margin:0;font-size:13px;font-weight:600">Landscape</h3><span style="font-size:11px;color:var(--muted)">Creator page, Discover · click a preview to set focal point</span></div>
      <div style="display:grid;grid-template-columns:repeat(auto-fit,minmax(min(100%,300px),1fr));gap:16px">
        <sc-for list="{{ landCards }}" as="c" hint-placeholder-count="2">
          <div style="display:flex;flex-direction:column;gap:8px;min-width:0">
            <div sc-camel-on-click="{{ c.onPick }}" style="position:relative;aspect-ratio:16 / 9;background:var(--card);border:1px solid var(--border);border-radius:3px;overflow:hidden;cursor:crosshair">
              <sc-if value="{{ c.has }}"><img src="{{ c.img }}" draggable="false" style="position:absolute;inset:0;width:100%;height:100%;display:block"></sc-if>
              <sc-if value="{{ c.empty }}"><div style="position:absolute;inset:0;display:grid;place-items:center;font-family:var(--font-mono);font-size:12px;color:var(--fg-dim)">1920 × 1080</div></sc-if>
              <sc-if value="{{ c.safe }}">
                <div style="position:absolute;left:0;right:0;top:0;height:15%;background:repeating-linear-gradient(135deg,color-mix(in srgb, var(--bg) 18%, transparent) 0 6px,transparent 6px 12px);border-bottom:1px dashed var(--accent)"></div>
                <div style="position:absolute;left:0;right:0;bottom:0;height:15%;background:repeating-linear-gradient(135deg,color-mix(in srgb, var(--bg) 18%, transparent) 0 6px,transparent 6px 12px);border-top:1px dashed var(--accent)"></div>
              </sc-if>
              <sc-if value="{{ c.has }}"><div style="position:absolute;left:{{ c.fx }};top:{{ c.fy }};width:14px;height:14px;margin:-7px 0 0 -7px;border:2px solid var(--fg-inverse);border-radius:50%;box-shadow:0 0 0 1px color-mix(in srgb, var(--bg) 50%, transparent)"></div></sc-if>
            </div>
            <div style="display:flex;align-items:center;gap:8px;flex-wrap:wrap">
              <div style="display:flex;flex-direction:column;gap:1px;min-width:0"><span style="font-size:13px;font-weight:600">{{ c.title }}</span><span style="font-family:var(--font-mono);font-size:11px;color:var(--muted)">{{ c.file }}</span><span style="font-family:var(--font-mono);font-size:10px;color:{{ c.sizeColor }}">{{ c.sizeLabel }}</span></div>
              <sc-if value="{{ c.warn }}"><span style="font-size:11px;color:var(--red);border:1px solid var(--red-dim);background:var(--red-dim);padding:2px 7px;border-radius:2px">{{ c.warnText }}</span></sc-if>
              <a href="#" sc-camel-on-click="{{ c.onDownload }}" style="margin-left:auto;font-size:12px;font-weight:600;border:1px solid var(--border);padding:6px 10px;border-radius:3px;color:var(--fg)" style-hover="border-color:var(--accent)">Download</a>
            </div>
          </div>
        </sc-for>
      </div>
    </div>

    <div style="display:flex;flex-direction:column;gap:12px">
      <div style="display:flex;align-items:baseline;gap:10px"><h3 style="margin:0;font-size:13px;font-weight:600">Portrait &amp; logo</h3><span style="font-size:11px;color:var(--muted)">Feature spots, mobile</span></div>
      <div style="display:flex;flex-wrap:wrap;gap:16px;align-items:flex-start">
        <sc-for list="{{ portCards }}" as="c" hint-placeholder-count="2">
          <div style="display:flex;flex-direction:column;gap:8px;flex:1 1 200px;max-width:280px;min-width:0">
            <div sc-camel-on-click="{{ c.onPick }}" style="position:relative;aspect-ratio:3 / 4;background:var(--card);border:1px solid var(--border);border-radius:3px;overflow:hidden;cursor:crosshair">
              <sc-if value="{{ c.has }}"><img src="{{ c.img }}" draggable="false" style="position:absolute;inset:0;width:100%;height:100%;display:block"></sc-if>
              <sc-if value="{{ c.empty }}"><div style="position:absolute;inset:0;display:grid;place-items:center;font-family:var(--font-mono);font-size:12px;color:var(--fg-dim)">1440 × 1920</div></sc-if>
              <sc-if value="{{ c.safe }}">
                <div style="position:absolute;left:0;right:0;top:0;height:15%;background:repeating-linear-gradient(135deg,color-mix(in srgb, var(--bg) 18%, transparent) 0 6px,transparent 6px 12px);border-bottom:1px dashed var(--accent)"></div>
                <div style="position:absolute;left:0;right:0;bottom:0;height:15%;background:repeating-linear-gradient(135deg,color-mix(in srgb, var(--bg) 18%, transparent) 0 6px,transparent 6px 12px);border-top:1px dashed var(--accent)"></div>
              </sc-if>
              <sc-if value="{{ c.has }}"><div style="position:absolute;left:{{ c.fx }};top:{{ c.fy }};width:14px;height:14px;margin:-7px 0 0 -7px;border:2px solid var(--fg-inverse);border-radius:50%;box-shadow:0 0 0 1px color-mix(in srgb, var(--bg) 50%, transparent)"></div></sc-if>
            </div>
            <div style="display:flex;flex-direction:column;gap:6px">
              <div style="display:flex;flex-direction:column;gap:1px;min-width:0"><span style="font-size:13px;font-weight:600">{{ c.title }}</span><span style="font-family:var(--font-mono);font-size:11px;color:var(--muted);overflow:hidden;text-overflow:ellipsis">{{ c.file }}</span><span style="font-family:var(--font-mono);font-size:10px;color:{{ c.sizeColor }}">{{ c.sizeLabel }}</span></div>
              <div style="display:flex;gap:8px;align-items:center;flex-wrap:wrap">
                <sc-if value="{{ c.warn }}"><span style="font-size:11px;color:var(--red);border:1px solid var(--red-dim);background:var(--red-dim);padding:2px 7px;border-radius:2px">{{ c.warnText }}</span></sc-if>
                <a href="#" sc-camel-on-click="{{ c.onDownload }}" style="margin-left:auto;font-size:12px;font-weight:600;border:1px solid var(--border);padding:6px 10px;border-radius:3px;color:var(--fg)" style-hover="border-color:var(--accent)">Download</a>
              </div>
            </div>
          </div>
        </sc-for>
        <div style="display:flex;flex-direction:column;gap:8px;flex:2 1 300px;min-width:0">
          <div style="position:relative;aspect-ratio:1440 / 608;border:1px solid var(--border);border-radius:3px;overflow:hidden;background-color:var(--bg-hover);background-image:conic-gradient(var(--bg-hover) 25%,var(--bg-hover) 0 50%,var(--bg-hover) 0 75%,var(--bg-hover) 0);background-size:18px 18px">
            <sc-if value="{{ hasLogo }}"><img src="{{ logoImg }}" style="position:absolute;inset:0;width:100%;height:100%;display:block"></sc-if>
            <sc-if value="{{ noLogo }}"><div style="position:absolute;inset:0;display:grid;place-items:center;font-family:var(--font-mono);font-size:12px;color:var(--fg-dim)">1440 × 608 · transparent</div></sc-if>
          </div>
          <div style="display:flex;align-items:center;gap:8px">
            <div style="display:flex;flex-direction:column;gap:1px"><span style="font-size:13px;font-weight:600">Island name logo</span><span style="font-family:var(--font-mono);font-size:11px;color:var(--muted)">logo_1440x608.png</span><span style="font-family:var(--font-mono);font-size:10px;color:var(--muted)">{{ logoSize }}</span></div>
            <a href="#" sc-camel-on-click="{{ downloadLogo }}" style="margin-left:auto;font-size:12px;font-weight:600;border:1px solid var(--border);padding:6px 10px;border-radius:3px;color:var(--fg)" style-hover="border-color:var(--accent)">Download</a>
          </div>
        </div>
      </div>
    </div>

    <div style="display:flex;flex-direction:column;gap:12px">
      <div style="display:flex;align-items:center;gap:10px;flex-wrap:wrap"><h3 style="margin:0;font-size:13px;font-weight:600">Lobby background</h3>
        <div sc-camel-on-click="{{ toggleLobbyLogo }}" style="margin-left:auto;display:flex;align-items:center;gap:8px;cursor:pointer;font-size:12px;color:var(--muted)"><div style="width:30px;height:18px;border-radius:4px;background:{{ lobbyTrack }};position:relative"><div style="position:absolute;top:2px;left:{{ lobbyKnob }};width:14px;height:14px;border-radius:50%;background:var(--fg)"></div></div>Include logo</div>
      </div>
      <div style="display:flex;flex-wrap:wrap;gap:16px;align-items:flex-start">
        <div style="display:flex;flex-direction:column;gap:8px;flex:1 1 420px;max-width:760px;min-width:0">
          <div sc-camel-on-click="{{ lobby.onPick }}" style="position:relative;aspect-ratio:2 / 1;background:var(--card);border:1px solid var(--border);border-radius:3px;overflow:hidden;cursor:crosshair">
            <sc-if value="{{ lobby.has }}"><img src="{{ lobby.img }}" draggable="false" style="position:absolute;inset:0;width:100%;height:100%;display:block"></sc-if>
            <sc-if value="{{ lobby.empty }}"><div style="position:absolute;inset:0"></div></sc-if>
            <sc-if value="{{ safe }}">
              <div style="position:absolute;left:0;right:0;top:0;height:9%;border-radius:0;background:color-mix(in srgb, var(--bg) 62%, transparent);border:1px solid color-mix(in srgb, var(--bg) 55%, transparent);border-radius:4px;display:flex;align-items:center;justify-content:center;font-size:9px;font-weight:700;color:var(--accent);letter-spacing:.04em;text-transform:uppercase"></div> <div style="position:absolute;left:3%;top:16%;width:11%;height:66%;background:color-mix(in srgb, var(--bg) 62%, transparent);border:1px solid color-mix(in srgb, var(--bg) 55%, transparent);border-radius:4px;display:flex;align-items:center;justify-content:center;font-size:9px;font-weight:700;color:var(--accent);letter-spacing:.04em;text-transform:uppercase"></div> <div style="position:absolute;left:15%;top:22%;width:9%;height:56%;background:color-mix(in srgb, var(--bg) 62%, transparent);border:1px solid color-mix(in srgb, var(--bg) 55%, transparent);border-radius:4px;display:flex;align-items:center;justify-content:center;font-size:9px;font-weight:700;color:var(--accent);letter-spacing:.04em;text-transform:uppercase"></div> <div style="position:absolute;left:25%;top:28%;width:8%;height:48%;background:color-mix(in srgb, var(--bg) 62%, transparent);border:1px solid color-mix(in srgb, var(--bg) 55%, transparent);border-radius:4px;display:flex;align-items:center;justify-content:center;font-size:9px;font-weight:700;color:var(--accent);letter-spacing:.04em;text-transform:uppercase"></div> <div style="position:absolute;right:1.5%;top:22%;width:3.5%;height:40%;background:color-mix(in srgb, var(--bg) 62%, transparent);border:1px solid color-mix(in srgb, var(--bg) 55%, transparent);border-radius:4px;display:flex;align-items:center;justify-content:center;font-size:9px;font-weight:700;color:var(--accent);letter-spacing:.04em;text-transform:uppercase"></div>
              <div style="position:absolute;left:44%;top:16%;width:48%;height:70%;border:1.5px dashed var(--green);border-radius:3px;pointer-events:none"></div>
            </sc-if>
            <sc-if value="{{ lobby.has }}"><div style="position:absolute;left:{{ lobby.fx }};top:{{ lobby.fy }};width:14px;height:14px;margin:-7px 0 0 -7px;border:2px solid var(--fg-inverse);border-radius:50%;box-shadow:0 0 0 1px color-mix(in srgb, var(--bg) 50%, transparent)"></div></sc-if>
          </div>
          <div style="display:flex;align-items:center;gap:8px;flex-wrap:wrap">
            <div style="display:flex;flex-direction:column;gap:1px;min-width:0"><span style="font-size:13px;font-weight:600">Custom lobby background</span><span style="font-family:var(--font-mono);font-size:11px;color:var(--muted)">{{ lobby.file }}</span><span style="font-family:var(--font-mono);font-size:10px;color:{{ lobby.sizeColor }}">{{ lobby.sizeLabel }}</span></div>
            <sc-if value="{{ lobby.warn }}"><span style="font-size:11px;color:var(--red);border:1px solid var(--red-dim);background:var(--red-dim);padding:2px 7px;border-radius:2px">{{ lobby.warnText }}</span></sc-if>
            <a href="#" sc-camel-on-click="{{ lobby.onDownload }}" style="margin-left:auto;font-size:12px;font-weight:600;border:1px solid var(--border);padding:6px 10px;border-radius:3px;color:var(--fg)" style-hover="border-color:var(--accent)">Download</a>
          </div>
        </div>
      </div>
    </div>

    <sc-if value="{{ hasB }}">
    <div style="display:flex;flex-direction:column;gap:12px">
      <div style="display:flex;align-items:baseline;gap:10px;flex-wrap:wrap"><h3 style="margin:0;font-size:13px;font-weight:600">A/B test</h3><span style="font-size:11px;color:var(--muted)">Compare both variants before uploading them</span></div>
      <div style="display:grid;grid-template-columns:repeat(auto-fit,minmax(min(100%,280px),1fr));gap:16px">
        <sc-for list="{{ abCards }}" as="v" hint-placeholder-count="2">
          <div style="display:flex;flex-direction:column;gap:8px;min-width:0">
            <div style="display:flex;align-items:center;gap:8px"><span style="width:22px;height:22px;border-radius:3px;background:{{ v.badgeBg }};color:{{ v.badgeFg }};font-size:12px;font-weight:800;display:grid;place-items:center">{{ v.key }}</span><span style="font-size:13px;font-weight:600">{{ v.title }}</span><button sc-camel-on-click="{{ v.onEdit }}" style="margin-left:auto;border:1px solid var(--border);background:transparent;color:var(--fg);font:inherit;font-size:12px;font-weight:600;padding:5px 10px;border-radius:3px;cursor:pointer">{{ v.editLabel }}</button></div>
            <div style="position:relative;aspect-ratio:16 / 9;background:var(--card);border:1px solid {{ v.border }};border-radius:3px;overflow:hidden">
              <sc-if value="{{ v.has }}"><img src="{{ v.img }}" style="position:absolute;inset:0;width:100%;height:100%;display:block"></sc-if>
              <sc-if value="{{ v.empty }}"><div style="position:absolute;inset:0;display:grid;place-items:center;font-size:12px;color:var(--fg-dim)">Open this variant to render it</div></sc-if>
            </div>
          </div>
        </sc-for>
      </div>
      <div style="display:flex;align-items:center;gap:6px;flex-wrap:wrap"><span style="font-size:12px;color:var(--muted)">What's different:</span><sc-for list="{{ abDiffs }}" as="d" hint-placeholder-count="0"><span style="font-size:11px;border:1px solid var(--border);background:var(--card);padding:3px 8px;border-radius:2px">{{ d.t }}</span></sc-for></div>
    </div>
    </sc-if>

  </section>
</main>
</sc-if>`);
