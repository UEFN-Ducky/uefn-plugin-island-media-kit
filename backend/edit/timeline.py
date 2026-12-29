"""Pure reference timeline algorithms. All times are seconds, not a forced frame grid.
Reference decoded template offsets: helpers 176000, gestures 191593, operations 195476,
sequence lifecycle 210370. Intentional repairs: lock guards, media-complete history,
and export invalidation. No filesystem, provider or registration side effects.
"""
from copy import deepcopy
import math
import re
import uuid
from . import fields
from .presets import CLIP0, SK, CLIP_KEYS, EFFECTS, TRANS, FILTERS, TEXTP, ASPECTS, FONTS, BLENDS, lanes0, sequence0, OUTROS

# A track's colour and height as the panel stores them (ui/editor/timeline.js).
LANE_COLORS = ('blue','purple','green','amber','yellow','red')

def _lane_color(value):
    name = value.strip().removeprefix('var(--').removesuffix(')')
    if name and name not in LANE_COLORS:
        raise ValueError('color must be one of '+', '.join(LANE_COLORS))
    return 'var(--'+name+')' if name else ''

def _lane_height(value):
    if value and value < 28:
        raise ValueError('height goes from 28 to 240')
    return value

fields.register('edit',
    # group: selected and moved together. link: picture and its sound, trimmed together too. takes: other footage
    # for the same place as [{mediaId, shift}], shift seconds from their common clock; take is the one that shows.
    clip=dict(group=fields.Field(''), link=fields.Field(''), seqId=fields.Field(''),
              takes=fields.Field([]), take=fields.Field(0, 0, 200)),
    lane=dict(solo=fields.Field(False), sync=fields.Field(False), name=fields.Field('', check=lambda v: v.strip()[:60]),
              height=fields.Field(0, 0, 240, check=_lane_height), color=fields.Field('', check=_lane_color), bus=fields.Field('')))

def uid():
    return uuid.uuid4().hex[:12]

def number(value, label='time'):
    if isinstance(value, bool) or not isinstance(value, (float, int)) or not math.isfinite(value):
        raise ValueError(label + ' must be finite')
    return value

def clamp(value, low, high):
    return max(low, min(high, value))

def own_clock(clip):
    """The clock of a clip a feature times itself (a ramp, reverse, freeze), or None."""
    from ..render.hooks import clock_of
    return clock_of(clip)

def length(clip):
    clock = own_clock(clip)
    return float(clock['length'](clip)) if clock else (clip['out'] - clip['in']) / clip['speed']

def end(clip):
    return clip['start'] + length(clip)

def duration(state):
    return max([0] + [end(c) for c in state.get('clips', [])])

def media(state, ident):
    return next((m for m in state.get('media', []) if m['id'] == ident), None)

def kind(state, clip):
    return clip.get('kind') or (media(state, clip.get('mediaId')) or {}).get('kind', 'video')

def lane(state, ident):
    return next((l for l in state.get('lanes', []) if l['id'] == ident), {})

def main_id(state):
    return next((l['id'] for l in state.get('lanes', []) if l.get('main')), 'V1')

def new_lane(make_id=uid):
    return dict(id=make_id(), hide=False, mute=False, lock=False)

def resolve(clips):
    result = []
    for track in dict.fromkeys(c['track'] for c in clips):
        cursor = 0
        for clip in sorted((c for c in clips if c['track'] == track), key=lambda c:c['start']):
            c = deepcopy(clip)
            c['start'] = max(c['start'], cursor - 1e-6)
            result.append(c)
            cursor = end(c)
    return result

def tidy(state):
    used = {c['track'] for c in state['clips']}
    state['lanes'] = [l for l in state['lanes'] if l.get('main') or l.get('name') or l['id'] in used]

def synced(state):
    """Tracks that move along when another one ripples; a locked one stays."""
    return {l['id'] for l in state['lanes'] if l.get('sync') and not l.get('lock')}

def displace(state, delta, skip=()):
    """Move each clip by ``delta(clip)`` seconds; a clip linked to a moved one goes along."""
    moves = {c['id']: delta(c) for c in state['clips'] if c['id'] not in skip}
    links = {c['link']: moves[c['id']] for c in state['clips'] if c.get('link') and moves.get(c['id'])}
    for c in state['clips']:
        by = moves.get(c['id'])
        if by == 0 and c.get('link') in links:
            if lane(state, c['track']).get('lock'):
                raise ValueError('The linked clip is on a locked track')
            by = links[c['link']]
        if by:
            c['start'] = max(0, c['start']+by)

def shift(state, tracks, start, by, skip=()):
    """Move every clip on these tracks that starts at ``start`` or later."""
    displace(state, lambda c: by if c['track'] in tracks and c['start'] >= start-1e-3 else 0, skip)

def together(state, ids, groups=True):
    """These clips and everything linked to or grouped with them, in timeline order."""
    found = set(ids)
    while True:
        links = {c['link'] for c in state['clips'] if c['id'] in found and c.get('link')}
        sets = {c['group'] for c in state['clips'] if groups and c['id'] in found and c.get('group')}
        more = {c['id'] for c in state['clips'] if c.get('link') in links or c.get('group') in sets}
        if more <= found:
            return [i for i in ids] + [c['id'] for c in state['clips'] if c['id'] in found and c['id'] not in ids]
        found |= more

def free_at(state, clip, track_ids):
    for ident in track_ids:
        if lane(state, ident) and not lane(state, ident).get('lock') and not any(
            c['track'] == ident and c['start'] < end(clip)-1e-3 and end(c) > clip['start']+1e-3
            for c in state['clips']):
            return ident
    return None

def snap_points(state, context, excluded=()):
    result = [0, context.get('tNow', 0)] + state.get('markers', [])
    result += [state[k] for k in ('inPt','outPt') if state.get(k) is not None]
    for c in state['clips']:
        if c['id'] not in excluded:
            result += [c['start'], end(c)]
    return result

def snap_time(state, time, context, excluded=()):
    if not context.get('snap', True):
        return time
    threshold = 8 / number(context.get('pps', 40), 'pps')
    best = None
    for point in snap_points(state, context, excluded):
        if abs(point-time) < threshold and (best is None or abs(point-time) < abs(best-time)):
            best = point
    return time if best is None else best

def unlocked(state, clip_ids):
    selected = [c for c in state['clips'] if c['id'] in clip_ids]
    if len(selected) != len(set(clip_ids)):
        raise ValueError('Unknown clip')
    if any(lane(state, c['track']).get('lock') for c in selected):
        raise ValueError('Track is locked')
    return selected

def require_lane(state, ident):
    result = lane(state, ident)
    if not result:
        raise ValueError('Unknown track')
    if result.get('lock'):
        raise ValueError('Track is locked')
    return result

def snapshot(state):
    # Approved repair: removing media must not leave restored clips dangling on undo.
    return deepcopy({k:state.get(k, []) for k in ('clips','markers','lanes','media')})

def validate(state):
    if not state.get('lanes'):
        raise ValueError('Timeline needs a track')
    for key in ('clips','lanes','media'):
        values = [item['id'] for item in state.get(key, [])]
        if len(set(values)) != len(values):
            raise ValueError('Duplicate '+key+' id')
    tracks = {l['id'] for l in state['lanes']}
    for c in state['clips']:
        for key in ('start','in','out','speed'):
            number(c.get(key), key)
        if c['start'] < -1e-6 or c['speed'] <= 0 or c['out'] <= c['in'] or c['track'] not in tracks:
            raise ValueError('Invalid clip timing or track')
        m = media(state, c.get('mediaId'))
        if c.get('mediaId') and m is None:
            raise ValueError('Missing clip media')
        if m and m.get('kind') in ('video','audio') and (c['in'] < 0 or c['out'] > m['duration']+1e-6):
            raise ValueError('Clip outside source media')
    for t in state.get('markers', []):
        number(t, 'marker')
    for k in ('inPt','outPt'):
        if state.get(k) is not None:
            number(state[k], k)

def clip_patch(state, ident, patch):
    clips = unlocked(state, [ident])
    added = fields.known('clip')
    if clips[0].get('kind') in ('seq', 'adjust') and isinstance(patch, dict):
        free = {'start', 'in', 'out', 'group', 'link'} | ({'speed', 'volume', 'muted'} if clips[0]['kind'] == 'seq' else {'fx'})
        if set(patch) - free:
            raise ValueError('A nested video can be timed, sped up and made louder or quieter; change its look inside it'
                             if clips[0]['kind'] == 'seq' else 'An adjustment clip carries effects (fx) only')
    if not isinstance(patch, dict) or set(patch)-CLIP_KEYS-added or set(patch)&{'id','mediaId','track','kind','seqId'}:
        raise ValueError('Unsupported clip patch')
    extra = {k: patch[k] for k in patch if k in added}
    patch = {k: v for k, v in patch.items() if k not in added}
    for k in ('text','font','color','outlineColor','align','fit','blend','effect','trans','transOut'):
        if k in patch and not isinstance(patch[k],str):
            raise ValueError(k+' must be text')
    if 'bg' in patch and patch['bg'] is not None and not isinstance(patch['bg'],str):
        raise ValueError('Background must be a content color or null')
    for k in ('muted','flip','glow'):
        if k in patch and not isinstance(patch[k],bool):
            raise ValueError(k+' must be boolean')
    if 'align' in patch and patch['align'] not in ('left','center','right'):
        raise ValueError('Unknown text alignment')
    for k, value in patch.items():
        if k in ('speed','volume','fadeIn','fadeOut','opacity','scale','x','y','rot','exp','con','sat','temp',
                 'transDur','transOutDur','size','outline','ty','weight','start','in','out'):
            number(value, k)
    if 'effect' in patch and patch['effect'] not in {x[0] for x in EFFECTS}:
        raise ValueError('Unknown effect')
    if 'trans' in patch and patch['trans'] not in {x[0] for x in TRANS}:
        raise ValueError('Unknown transition')
    if 'transOut' in patch and patch['transOut'] not in {x[0] for x in OUTROS}:
        raise ValueError('Unknown outro')
    if 'fit' in patch and patch['fit'] not in ('contain','cover'):
        raise ValueError('Unknown fit')
    if 'blend' in patch and patch['blend'] not in {x[0] for x in BLENDS}:
        raise ValueError('Unknown blend')
    if 'font' in patch and patch['font'] not in {x[0] for x in FONTS}:
        raise ValueError('Unknown font')
    if 'anim' in patch:
        # Keys (or a preset name, expanded for this clip's length) checked and sorted.
        from .anim import normalize
        merged = {**clips[0], **{k: patch[k] for k in ('in', 'out', 'speed') if k in patch}}
        length = (float(merged.get('out', 0)) - float(merged.get('in', 0))) / float(merged.get('speed') or 1)
        patch = dict(patch, anim=normalize(patch['anim'], length))
    if extra:
        fields.apply('clip', clips[0], extra)
    clips[0].update(deepcopy(patch))
    state['clips'] = resolve(state['clips'])

def timed(m):
    """Refuse footage whose length is not known yet: a linked file is read in the background first."""
    if m.get('kind') in ('video','audio') and not m.get('duration'):
        name = m.get('name') or 'This file'
        raise ValueError(name+' could not be read. Read it again first (imk_media_ingest_retry).' if m.get('ingest_status') == 'failed'
                         else name+' is still being read. Try again in a moment (imk_media_ingest_get tells when it is done).')

def place(state, clip, track, is_text, make_id):
    tracks = state['lanes']
    if track in ('__top','__bottom'):
        new = new_lane(make_id)
        tracks.insert(0 if track == '__top' else len(tracks), new)
        track = new['id']
    elif track:
        require_lane(state, track)
    elif is_text:
        index = next((i for i,l in enumerate(tracks) if l.get('main')), -1)
        track = free_at(state, clip, [l['id'] for l in reversed(tracks[:max(0,index)])])
        if not track:
            new = new_lane(make_id)
            tracks.insert(0, new)
            track = new['id']
    elif kind(state, clip) == 'audio' and (media(state, clip.get('mediaId')) or {}).get('vo'):
        # A voice-over line goes to the voice-over track.
        track = voiceover_lane(state, make_id)['id']
        require_lane(state, track)
    elif kind(state, clip) == 'audio':
        index = next((i for i,l in enumerate(tracks) if l.get('main')), -1)
        # Music and other audio never land on the voice-over track.
        track = free_at(state, clip, [l['id'] for l in tracks[index+1:] if not l.get('vo')])
        if not track:
            new = new_lane(make_id)
            tracks.append(new)
            track = new['id']
    else:
        track = next((l['id'] for l in tracks if l.get('main')), tracks[0]['id'])
        require_lane(state, track)
    clip['track'] = track
    state['clips'] = resolve(state['clips']+[clip])
    return [clip['id']]

def voiceover_lane(state, make_id=uid):
    """The sequence's voice-over track (the lane flagged ``vo``), created right under the main
    track when it is missing. Changes ``state['lanes']`` in place and returns the lane."""
    lanes = state.setdefault('lanes', [])
    found = next((l for l in lanes if l.get('vo')), None)
    if found:
        return found
    made = new_lane(make_id)
    made['vo'] = True
    index = next((i for i, l in enumerate(lanes) if l.get('main')), len(lanes) - 1)
    lanes.insert(index + 1, made)
    return made

def place_voiceover(state, media_id, at=None, make_id=uid):
    """Put a voice-over line (an audio media row) on the voice-over track at ``at`` seconds, or
    after the last line when ``at`` is None. A line that would overlap the one before it starts
    when that one ends. Returns (new state, clip id); the input is not changed."""
    s = deepcopy(state)
    m = media(s, media_id)
    if m is None or m.get('kind') != 'audio':
        raise ValueError('A voice-over line must be an audio media row')
    track = voiceover_lane(s, make_id)
    if track.get('lock'):
        raise ValueError('The voice-over track is locked')
    if at is None:
        at = max([0] + [end(c) for c in s.get('clips', []) if c['track'] == track['id']])
    at = number(at, 'at')
    if at < 0:
        raise ValueError('at must be zero or more seconds')
    c = deepcopy(CLIP0)
    c.update({'id': make_id(), 'mediaId': m['id'], 'start': at, 'in': 0, 'out': m['duration'], 'track': track['id']})
    s['clips'] = resolve(s.get('clips', []) + [c])
    validate(s)
    return s, c['id']

def refit_voiceover(clips, media_id, duration):
    """Clips that play a re-spoken line keep their start and take the line's new length; lines
    after a longer one on the same track move along. Returns (clips, number refitted)."""
    tracks, out = set(), []
    for c in clips:
        if c.get('mediaId') == media_id:
            c = dict(c, **{'in': 0, 'out': duration})
            tracks.add(c['track'])
        out.append(c)
    if not tracks:
        return out, 0
    moved = resolve([c for c in out if c['track'] in tracks])
    return [c for c in out if c['track'] not in tracks] + moved, sum(1 for c in clips if c.get('mediaId') == media_id)

def reduce(state, action, payload=None, context=None, make_id=uid):
    """Return new state, selection, history policy and transient UI effects; never mutate input."""
    s = deepcopy(state)
    p, ctx = deepcopy(payload or {}), dict(context or {})
    sel = list(ctx.get('selection', ctx.get('sel', [])))
    t = number(p.get('time', ctx.get('tNow', 0)))
    history = 'edit'
    ui = {}
    if ctx.get('pps',40) <= 0:
        raise ValueError('pps must be positive')
    if action == 'clip_patch':
        clip_patch(s, p['clip_id'], p.get('patch', {}))
        history = 'burst'
    elif action in ('effect','transition','filter'):
        ident = p.get('clip_id') or (sel[0] if sel else '')
        clip = next(iter(unlocked(s, [ident])))
        if kind(s, clip) == 'audio':
            raise ValueError('Select a video, image or text clip first')
        if action == 'effect':
            patch = {'effect':p['preset_id']}
        elif action == 'transition':
            patch = {'trans':p['preset_id'], 'transDur':clip.get('transDur') or .5}
        else:
            row = next((v for v in FILTERS if v[0] == p['preset_id']), None)
            if row is None:
                raise ValueError('Unknown filter')
            patch = row[2]
        clip_patch(s, ident, patch)
        history = 'burst'
    elif action in ('trim_left','trim_right'):
        ident = p['clip_id']
        o = deepcopy(unlocked(s, [ident])[0])
        base = deepcopy(s['clips'])
        m = media(s, o.get('mediaId'))
        bounded = m and m.get('kind') in ('video','audio')
        max_out = m['duration'] if bounded else 1e5
        same = [c for c in base if c['track'] == o['track'] and c['id'] != ident]
        previous = max([0]+[end(c) for c in same if end(c) <= o['start']+1e-3])
        following = min([1e9]+[c['start'] for c in same if c['start'] >= end(o)-1e-3])
        dt = number(p.get('delta',0), 'delta')
        if action == 'trim_right':
            edge = snap_time(s, end(o)+dt, ctx, [ident])
            out = clamp(o['in']+(edge-o['start'])*o['speed'], o['in']+.1, max_out)
            if not ctx.get('ripple',False):
                out = min(out, o['in']+(following-o['start'])*o['speed'])
            delta = (out-o['out'])/o['speed']
            if ctx.get('ripple',False):
                shift(dict(s,clips=base), {o['track']}|synced(s), end(o), delta, [ident])
            for c in base:
                if c['id'] == ident:
                    c['out'] = out
        else:
            edge = snap_time(s, o['start']+dt, ctx, [ident])
            low = o['in']-(o['start']-previous)*o['speed']
            if bounded:
                low = max(0,low)
            inn = clamp(o['in']+(edge-o['start'])*o['speed'], low, o['out']-.1)
            for c in base:
                if c['id'] == ident:
                    c.update({'in':inn,'start':o['start']+(inn-o['in'])/o['speed']})
        s['clips'] = resolve(base)
        sel = [ident]
        history = 'gesture'
        ui['snapX'] = edge
    elif action == 'move':
        asked = p.get('clip_ids',sel)
        ids = asked if p.get('alone') else together(s,asked)
        orig = deepcopy(unlocked(s,ids))
        if not orig:
            raise ValueError('Select clips to move')
        d = number(p.get('delta',0),'delta')
        d = max(d,-min(c['start'] for c in orig))
        best = None
        if ctx.get('snap',True):
            points = snap_points(s,ctx,ids)
            for c in orig:
                for at in (c['start']+d,end(c)+d):
                    for q in points:
                        df = q-at
                        if abs(df)<8/ctx.get('pps',40) and (best is None or abs(df)<abs(best[0])):
                            best=(df,q)
        if best:
            d += best[0]
        track = p.get('track')
        if track and len(asked) != 1:
            raise ValueError('Only one clip can move across tracks')
        if track in ('__top','__bottom'):
            new = new_lane(make_id)
            s['lanes'].insert(0 if track=='__top' else len(s['lanes']),new)
            track=new['id']
        elif track:
            require_lane(s,track)
        for c in s['clips']:
            if c['id'] in ids:
                c['start']=max(0,c['start']+d)
                if track and c['id'] in asked:
                    c['track']=track
        s['clips']=resolve(s['clips'])
        tidy(s)
        sel=list(ids)
        history='gesture'
        ui['snapX']=best[1] if best else None
    elif action == 'split':
        ids=p.get('clip_ids',sel)
        if not ids:
            ids=[c['id'] for c in s['clips'] if not lane(s,c['track']).get('lock') and c['start']<t<end(c)]
        elif not p.get('alone'):
            ids=together(s,ids,groups=False)
        targets=unlocked(s,ids)
        hit={c['id'] for c in targets if t>c['start']+.03 and t<end(c)-.03}
        if not hit:
            raise ValueError('Move the playhead over a clip to split')
        clips=[]
        for c in s['clips']:
            if c['id'] not in hit:
                clips.append(c)
                continue
            from .ops.common import cut
            clips.extend(cut(c,t,make_id))
        s['clips']=resolve(clips)
        sel=[]
    elif action == 'delete':
        ids=p.get('clip_ids',sel)
        if not p.get('alone'):
            ids=together(s,ids)
        removed=unlocked(s,ids)
        s['clips']=[c for c in s['clips'] if c['id'] not in ids]
        if p.get('ripple',ctx.get('ripple',False)):
            from .ops.common import close_up
            close_up(s,[(r['track'],r['start'],end(r)) for r in removed])
            s['clips']=resolve(s['clips'])
        tidy(s)
        sel=[]
    elif action == 'duplicate':
        ids=p.get('clip_ids',sel)
        orig=unlocked(s,ids if p.get('alone') else together(s,ids))
        if not orig:
            raise ValueError('Select clips to duplicate')
        fresh={}
        offset=max(end(c) for c in orig)-min(c['start'] for c in orig)
        clones=[]
        for c in orig:
            n=deepcopy(c)
            n.update(id=make_id(),start=c['start']+offset)
            for k in ('group','link'):
                if n.get(k):
                    n[k]=fresh.setdefault((k,n[k]),make_id())
            clones.append(n)
        s['clips']=resolve(s['clips']+clones)
        sel=[c['id'] for c in clones]
    elif action == 'close_gap':
        track=p['track']
        require_lane(s,track)
        a,span=number(p['start']),number(p['length'])
        if span<0:
            raise ValueError('Gap length must be nonnegative')
        shift(s,{track}|synced(s),a+span,-span)
        s['clips']=resolve(s['clips'])
    elif action == 'marker_add':
        s['markers']=sorted([m for m in s.get('markers',[]) if abs(m-t)>.05]+[t])
    elif action == 'marker_remove':
        s['markers']=[m for m in s.get('markers',[]) if m!=t]
    elif action == 'range_in':
        s['inPt']=t
        if s.get('outPt') is not None and s['outPt']<=t:
            s['outPt']=None
        history='none'
    elif action == 'range_out':
        s['outPt']=t
        if s.get('inPt') is not None and s['inPt']>=t:
            s['inPt']=None
        history='none'
    elif action == 'range_clear':
        s.update(inPt=None,outPt=None,markers=[])
        history='none'
    elif action == 'track_toggle':
        target=lane(s,p['track'])
        if not target or p['key'] not in ('lock','mute','hide','solo','sync'):
            raise ValueError('Unknown track or setting')
        if p['key'] in ('solo','sync'):
            fields.apply('lane',target,{p['key']:not target.get(p['key'],False)})
        else:
            target[p['key']]=not target.get(p['key'],False)
        history='none'
    elif action == 'place_media':
        m=media(s,p['media_id'])
        if m is None:
            raise ValueError('Unknown media')
        timed(m)
        c=deepcopy(CLIP0)
        c.update({'id':make_id(),'mediaId':m['id'],'start':max(0,t),'in':0,
                  'out':5 if m['kind']=='image' else m['duration']})
        track=p.get('track')
        if p.get('append'):
            track=main_id(s)
            if m['kind']=='audio' and m.get('vo'):
                track=voiceover_lane(s,make_id)['id']
            elif m['kind']=='audio':
                mi=next((i for i,l in enumerate(s['lanes']) if l.get('main')),-1)
                matches=[l for l in s['lanes'][mi+1:] if not l.get('vo') and any(c['track']==l['id'] and kind(s,c)=='audio' for c in s['clips'])]
                track=matches[0]['id'] if matches else '__bottom'
            c['start']=max([0]+[end(x) for x in s['clips'] if x['track']==track])
        sel=place(s,c,track,False,make_id)
    elif action == 'place_text':
        preset=next((q for q in TEXTP if q['id']==p.get('preset_id','title')),None)
        if preset is None:
            raise ValueError('Unknown text preset')
        q=deepcopy(preset)
        c=deepcopy(CLIP0)
        c.update({'id':make_id(),'mediaId':None,'kind':'text','text':q['text'],'font':q.get('font') or 'Geist',
                  'weight':q.get('weight') or 800,'size':q.get('size') or 56,'color':q.get('color') or TEXTP[0]['color'],
                  'outline':q.get('outline') or 0,'outlineColor':q.get('outlineColor') or TEXTP[6]['color'],
                  'bg':q.get('bg'),'align':q.get('align') or 'center','ty':q.get('ty',.5),'glow':bool(q.get('glow')),
                  'start':max(0,t),'in':0,'out':3,'track':None})
        sel=place(s,c,p.get('track'),True,make_id)
    elif action == 'remove_media':
        ident=p['media_id']
        if media(s,ident) is None:
            raise ValueError('Unknown media')
        unlocked(s,[c['id'] for c in s['clips'] if c.get('mediaId')==ident])
        s['media']=[m for m in s['media'] if m['id']!=ident]
        s['clips']=[c for c in s['clips'] if c.get('mediaId')!=ident]
        tidy(s)
        sel=[]
    elif action == 'aspect':
        if p['value'] not in ASPECTS:
            raise ValueError('Unknown aspect')
        s['aspect']=p['value']
        history='none'
    elif action == 'target':
        s['target']=number(p['value'],'target')
        history='none'
    elif action == 'mode':
        if p['value'] not in ('trailer','gameplay'):
            raise ValueError('Unknown mode')
        s.update(vMode=p['value'],ga={},target=30 if p['value']=='gameplay' else 24)
        history='none'
        ui['pause']=True
    elif action == 'attest':
        from .presets import GA, GP
        index=p['index']
        rules=GP if s['vMode']=='gameplay' else GA
        if isinstance(index,bool) or not isinstance(index,int) or not 0<=index<len(rules):
            raise ValueError('Invalid rule index')
        if not isinstance(p.get('value'),bool):
            raise ValueError('Attestation requires an explicit boolean')
        s.setdefault('ga',{})[str(index)]=p['value']
        history='none'
    else:
        from . import ops
        if action not in ops.OPS:
            raise ValueError('Unknown timeline action')
        sel,ui=ops.run(s,action,p,ctx,make_id)
    validate(s)
    return dict(state=s,selection=sel,historyEffect=history,uiEffects=ui)

def sequence_list(video):
    return [dict(q,**{k:deepcopy(video.get(k)) for k in SK}) if q['id']==video.get('seqCur') else deepcopy(q)
            for q in video.get('seqs',[])]

def load_sequence(video, sequences, selected):
    result=deepcopy(video)
    result.update(seqs=deepcopy(sequences),seqCur=selected['id'])
    for k in SK:
        result[k]=deepcopy(selected.get(k))
    if not result.get('lanes'):
        result['lanes']=lanes0()
    if not isinstance(result.get('clips'),list):
        result['clips']=[]
    return result

def normalize_video(video, make_id=uid):
    """Source openProject migration; media blobs/URLs handled by media/core adapters."""
    v=deepcopy(video or {})
    if not isinstance(v.get('media'),list):
        v['media']=[]
    if not isinstance(v.get('clips'),list):
        v['clips']=[]
    if not v.get('lanes'):
        v['lanes']=lanes0()
    defaults=sequence0('trailer',1,make_id())
    for k in SK:
        v.setdefault(k,deepcopy(defaults[k]))
    v.setdefault('exports',{})
    if not isinstance(v.get('seqs'),list) or not v['seqs']:
        mode='gameplay' if v.get('vMode')=='gameplay' else 'trailer'
        q=sequence0(mode,1,make_id())
        q.update({k:deepcopy(v[k]) for k in SK})
        q['vMode']=mode
        other=sequence0('gameplay' if mode=='trailer' else 'trailer',1,make_id())
        v['seqs']=[q,other] if mode=='trailer' else [other,q]
        v['seqCur']=q['id']
    else:
        for mode in ('trailer','gameplay'):
            if not any(q['vMode']==mode for q in v['seqs']):
                v['seqs'].append(sequence0(mode,1,make_id()))
        q=next((q for q in v['seqs'] if q['id']==v.get('seqCur')),v['seqs'][0])
        v['seqCur']=q['id']
        for k in SK:
            if k in q:
                v[k]=deepcopy(q[k])
    return v

def sequence_action(video, action, payload=None, make_id=uid):
    v=deepcopy(video)
    p=payload or {}
    sequences=sequence_list(v)
    ident=p.get('sequence_id',v.get('seqCur'))
    q=next((x for x in sequences if x['id']==ident),None)
    changed=False
    reset=False
    if action=='new':
        mode=p.get('mode','trailer')
        q=sequence0(mode,1+sum(x['vMode']==mode for x in sequences),make_id())
        if str(p.get('name') or '').strip():
            q['name']=str(p['name']).strip()
        sequences.append(q)
        v=load_sequence(v,sequences,q)
        changed=reset=True
    elif q is None:
        raise ValueError('Unknown sequence')
    elif action=='switch':
        if ident!=v.get('seqCur'):
            v=load_sequence(v,sequences,q)
            changed=reset=True
    elif action=='delete':
        if len(sequences)<2:
            return dict(state=v,resetHistory=False,changed=False)
        users=[x.get('name','') for x in sequences if x['id']!=ident and any(c.get('seqId')==ident for c in x.get('clips') or [])]
        if users:
            raise ValueError('This video plays inside '+', '.join(users[:3])+'; take it out there first')
        sequences=[x for x in sequences if x['id']!=ident]
        if ident==v.get('seqCur'):
            v=load_sequence(v,sequences,sequences[0])
            reset=True
        else:
            v['seqs']=sequences
        changed=True
    elif action=='rename':
        if not isinstance(p.get('name'),str):
            raise ValueError('Sequence name must be text')
        q['name']=p['name']
        v['seqs']=sequences
        changed=True
    elif action=='tag':
        mode=p['mode']
        if mode not in ('trailer','gameplay'):
            raise ValueError('Unknown mode')
        if re.fullmatch(r'(Trailer|Gameplay) \d+',q['name']):
            q['name']=re.sub(r'^\w+','Gameplay' if mode=='gameplay' else 'Trailer',q['name'])
        if q['vMode']!=mode:
            q.update(vMode=mode,ga={},target=30 if mode=='gameplay' else 24)
            if ident==v.get('seqCur'):
                v.update(vMode=mode,ga={},target=q['target'])
        v['seqs']=sequences
        changed=True
    else:
        raise ValueError('Unknown sequence action')
    return dict(state=v,resetHistory=reset,changed=changed)

def select_clips(state, action, payload=None, current=()):
    """Source selection behavior independent of persistence and undo."""
    p=payload or {}
    all_ids=[c['id'] for c in state.get('clips',[])]
    ids=p.get('clip_ids',[])
    if not isinstance(ids,list) or any(i not in all_ids for i in ids):
        raise ValueError('Unknown selection clip')
    if action=='all':
        return all_ids
    if action=='clear':
        return []
    if action=='replace':
        return list(dict.fromkeys(ids))
    if action=='add':
        return list(dict.fromkeys(list(current)+ids))
    if action=='toggle':
        result=list(current)
        for ident in ids:
            if ident in result:
                result.remove(ident)
            else:
                result.append(ident)
        return result
    raise ValueError('Unknown selection action')

def edit_points(state):
    # JS toFixed(3) semantics for nonnegative timestamps, not Python bankers rounding.
    points={0}
    for c in state['clips']:
        points.add(math.floor(c['start']*1000+.5)/1000)
        points.add(math.floor(end(c)*1000+.5)/1000)
    points.update(state.get('markers',[]))
    return sorted(points)

def navigation(state, action, time=0, context=None):
    """Source seek/edit/frame stepping and snap queries; no source-media alteration."""
    t=number(time)
    ctx=context or {}
    if action=='previous':
        prior=[p for p in edit_points(state) if p<t-.02]
        t=prior[-1] if prior else 0
    elif action=='next':
        t=next((p for p in edit_points(state) if p>t+.02),t)
    elif action=='seek':
        pass
    elif action=='frame_left':
        t-=1 if ctx.get('shift') else 1/30
    elif action=='frame_right':
        t+=1 if ctx.get('shift') else 1/30
    elif action=='home':
        t=0
    elif action=='end':
        t=duration(state)
    elif action=='snap':
        return snap_time(state,t,ctx,ctx.get('excluded',[]))
    else:
        raise ValueError('Unknown navigation action')
    return clamp(t or 0,0,max(duration(state)+30,30))
