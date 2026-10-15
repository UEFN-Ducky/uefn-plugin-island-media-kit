/* Voice-over panel markup (left rail), spliced into the panel template before it is compiled:
   a composer (words, voice, Generate, Record with a live timer) and the video's lines as cards
   (listen, place at the playhead, drag onto the timeline, edit and re-speak, delete). */
window.IMK_TEMPLATE=window.IMK_TEMPLATE.replace('@@IMK_PART_VOICE@@',()=>String.raw`<div style="display:flex;flex-direction:column;gap:14px">
  <div style="display:flex;flex-direction:column;gap:10px;padding:12px;border-radius:10px;border:1px solid var(--border);background:var(--sidebar)">
    <div style="display:flex;align-items:center;gap:8px"><span style="font-size:13px;font-weight:700;color:var(--fg)">New line</span><span style="margin-left:auto;font-family:var(--font-mono);font-size:11px;color:var(--muted)">{{ bk.voAtLabel }}</span></div>
    <textarea value="{{ bk.voText }}" sc-camel-on-change="{{ bk.voOnText }}" rows="3" placeholder="What the voice says, e.g. Welcome to Duck Island!" style="background:var(--bg);border:1px solid var(--border);border-radius:10px;color:var(--fg);font:inherit;font-size:13px;line-height:1.45;padding:9px 11px;outline:none;resize:vertical;min-height:66px" style-focus="border-color:var(--accent)"></textarea>
    <sc-raw-select value="{{ bk.voVoice }}" sc-camel-on-change="{{ bk.voOnVoice }}" disabled="{{ bk.voNoVoices }}" title="Voice" style="width:100%;background:var(--bg);border:1px solid var(--border);border-radius:999px;color:var(--fg);font:inherit;font-size:12px;padding:7px 12px;outline:none;cursor:pointer" style-focus="border-color:var(--accent)"><sc-for list="{{ bk.voVoiceOpts }}" as="op" hint-placeholder-count="0"><option value="{{ op.v }}">{{ op.label }}</option></sc-for></sc-raw-select>
    <sc-if value="{{ bk.voHasVoicesNote }}"><span style="font-size:11px;color:var(--muted);line-height:1.45">{{ bk.voVoicesNote }}</span></sc-if>
    <sc-if value="{{ bk.voNotRecording }}"><div style="display:flex;gap:8px">
      <button sc-camel-on-click="{{ bk.voGenerate }}" disabled="{{ bk.voCantGen }}" title="Speak the words with the voice and place the line at the playhead" style="flex:1;border:1px solid transparent;border-radius:999px;background:{{ bk.voGenBg }};color:{{ bk.voGenFg }};font:inherit;font-size:12px;font-weight:700;padding:8px 12px;cursor:{{ bk.voGenCursor }}">{{ bk.voGenLabel }}</button>
      <button sc-camel-on-click="{{ bk.voRecord }}" disabled="{{ bk.voCantRec }}" title="Record the line with your microphone" style="display:flex;align-items:center;gap:7px;border:1px solid var(--border);border-radius:999px;background:var(--card);color:var(--fg);font:inherit;font-size:12px;font-weight:600;padding:8px 14px;cursor:pointer" style-hover="background:var(--bg-hover)"><span style="width:8px;height:8px;border-radius:999px;background:var(--red)"></span>{{ bk.voRecLabel }}</button>
    </div></sc-if>
    <sc-if value="{{ bk.voRecording }}"><div role="status" style="display:flex;align-items:center;gap:8px;padding:5px 5px 5px 12px;border-radius:999px;border:1px solid color-mix(in srgb, var(--red) 50%, var(--border));background:color-mix(in srgb, var(--red) 10%, var(--bg))">
      <span style="width:9px;height:9px;border-radius:999px;background:var(--red);box-shadow:0 0 0 3px color-mix(in srgb, var(--red) 25%, transparent)"></span>
      <span style="font-family:var(--font-mono);font-size:13px;font-weight:600;color:var(--fg)">{{ bk.voRecClock }}</span>
      <button sc-camel-on-click="{{ bk.voStop }}" title="Stop and keep the take" style="margin-left:auto;border:1px solid transparent;border-radius:999px;background:var(--red);color:var(--fg-inverse);font:inherit;font-size:12px;font-weight:700;padding:6px 14px;cursor:pointer">Stop</button>
      <button sc-camel-on-click="{{ bk.voCancelRec }}" title="Discard the take" style="width:28px;height:28px;border:1px solid var(--border);border-radius:999px;background:var(--card);color:var(--fg-dim);font:inherit;font-size:13px;line-height:1;cursor:pointer;padding:0" style-hover="color:var(--fg)">×</button>
    </div></sc-if>
    <sc-if value="{{ bk.voHasRecNote }}"><span role="status" style="font-size:11px;line-height:1.45;color:var(--fg-dim);padding:7px 10px;border-radius:10px;border:1px solid color-mix(in srgb, var(--amber) 45%, var(--border));background:color-mix(in srgb, var(--amber) 9%, var(--bg))">{{ bk.voRecNote }}</span></sc-if>
    <sc-if value="{{ bk.voHasError }}"><span role="alert" style="font-size:11px;line-height:1.45;color:var(--fg);padding:7px 10px;border-radius:10px;border:1px solid color-mix(in srgb, var(--red) 50%, var(--border));background:color-mix(in srgb, var(--red) 10%, var(--bg));overflow-wrap:anywhere">{{ bk.voError }}</span></sc-if>
    <span style="font-size:11px;color:var(--muted);line-height:1.45;text-wrap:pretty">{{ bk.voHint }}</span>
  </div>
  <div style="display:flex;align-items:center;gap:8px"><span style="font-size:11px;font-weight:600;color:var(--muted);text-transform:uppercase;letter-spacing:.06em">Lines</span><span style="font-family:var(--font-mono);font-size:11px;color:var(--muted)">{{ bk.voCount }}</span><span style="margin-left:auto;font-size:11px;color:var(--muted)">Drag onto the timeline</span></div>
  <sc-if value="{{ bk.voEmpty }}"><div style="padding:16px 14px;border-radius:10px;border:1px dashed var(--border-light);text-align:center;font-size:12px;line-height:1.5;color:var(--muted)">No lines yet. Write one above, or tick AI voice-over in Generate video and the lines are written and placed for you.</div></sc-if>
  <sc-for list="{{ bk.voLines }}" as="it" hint-placeholder-count="0"><div draggable="{{ it.draggable }}" sc-camel-on-drag-start="{{ it.onDragStart }}" title="Drag onto the timeline" style="display:flex;flex-direction:column;gap:9px;padding:10px;border-radius:10px;border:1px solid {{ it.border }};background:var(--bg);cursor:{{ it.cursor }}" style-hover="border-color:var(--border-light)">
    <div style="display:flex;gap:10px;align-items:flex-start">
      <button sc-camel-on-click="{{ it.onPlay }}" title="{{ it.playTitle }}" style="flex:0 0 30px;width:30px;height:30px;border-radius:999px;border:1px solid var(--border);background:{{ it.playBg }};color:{{ it.playFg }};font:inherit;font-size:11px;line-height:1;cursor:pointer;padding:0;display:grid;place-items:center">{{ it.playGlyph }}</button>
      <div style="min-width:0;flex:1;display:flex;flex-direction:column;gap:3px">
        <span style="font-size:12.5px;line-height:1.4;color:{{ it.textColor }};display:-webkit-box;-webkit-line-clamp:3;-webkit-box-orient:vertical;overflow:hidden;overflow-wrap:anywhere">{{ it.text }}</span>
        <span style="font-size:11px;color:var(--muted)">{{ it.meta }}</span>
        <span style="font-size:11px;color:{{ it.whereColor }}">{{ it.where }}</span>
      </div>
    </div>
    <sc-if value="{{ it.notEditing }}"><div style="display:flex;gap:6px;align-items:center">
      <button sc-camel-on-click="{{ it.onPlace }}" title="Put this line on the voice-over track at the playhead" style="border:1px solid var(--border);border-radius:999px;background:var(--card);color:var(--fg);font:inherit;font-size:11px;font-weight:600;padding:6px 11px;cursor:pointer;white-space:nowrap" style-hover="border-color:var(--accent)">Place at playhead</button>
      <button sc-camel-on-click="{{ it.onEdit }}" title="Change the words or the voice" style="border:1px solid var(--border);border-radius:999px;background:var(--card);color:var(--fg);font:inherit;font-size:11px;font-weight:600;padding:6px 11px;cursor:pointer" style-hover="border-color:var(--accent)">Edit</button>
      <button sc-camel-on-click="{{ it.onDelete }}" title="Delete this line and its clips" style="margin-left:auto;width:28px;height:28px;border:1px solid var(--border);border-radius:999px;background:var(--card);color:var(--fg-dim);font:inherit;font-size:13px;line-height:1;cursor:pointer;padding:0" style-hover="color:var(--red);border-color:var(--red)">×</button>
    </div></sc-if>
    <sc-if value="{{ it.editing }}"><div style="display:flex;flex-direction:column;gap:8px">
      <textarea value="{{ it.draft }}" sc-camel-on-change="{{ it.onDraft }}" rows="3" style="background:var(--card);border:1px solid var(--border);border-radius:10px;color:var(--fg);font:inherit;font-size:12.5px;line-height:1.45;padding:8px 10px;outline:none;resize:vertical" style-focus="border-color:var(--accent)"></textarea>
      <sc-raw-select value="{{ it.editVoice }}" sc-camel-on-change="{{ it.onEditVoice }}" title="Voice" style="width:100%;background:var(--card);border:1px solid var(--border);border-radius:999px;color:var(--fg);font:inherit;font-size:11px;padding:6px 11px;outline:none;cursor:pointer"><sc-for list="{{ bk.voVoiceOpts }}" as="op" hint-placeholder-count="0"><option value="{{ op.v }}">{{ op.label }}</option></sc-for></sc-raw-select>
      <div style="display:flex;gap:6px">
        <button sc-camel-on-click="{{ it.onRegen }}" disabled="{{ it.cantRegen }}" title="Speak the new words; the line keeps its place and takes the new length" style="flex:1;border:1px solid transparent;border-radius:999px;background:{{ it.regenBg }};color:{{ it.regenFg }};font:inherit;font-size:11px;font-weight:700;padding:6px 11px;cursor:pointer">{{ it.regenLabel }}</button>
        <button sc-camel-on-click="{{ it.onCancel }}" style="border:1px solid var(--border);border-radius:999px;background:var(--card);color:var(--fg);font:inherit;font-size:11px;font-weight:600;padding:6px 11px;cursor:pointer" style-hover="background:var(--bg-hover)">Cancel</button>
      </div>
    </div></sc-if>
  </div></sc-for>
</div>`);
