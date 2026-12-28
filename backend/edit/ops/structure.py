"""Clips that belong together: groups, linked picture and sound, nested videos, adjustment clips, other takes
and several cameras."""
from __future__ import annotations

from copy import deepcopy

from .. import fields, timeline as tl
from ..presets import CLIP0
from .common import NEAR, bounded, carve, clip_of, mates, picked, plain

SOUND_FIELDS = ('volume', 'fadeIn', 'fadeOut', 'gainDb', 'pan', 'inserts', 'fadeInCurve', 'fadeOutCurve', 'rev', 'ramp', 'hold', 'sampling')


def _mark(name, least):
    def mark(s, p, ctx, make_id):
        rows = picked(s, p, ctx)
        if len(rows) < least:
            raise ValueError('Select at least %d clips' % least)
        value = make_id()
        for c in rows:
            c[name] = value
        return [c['id'] for c in rows], {name: value}
    return mark


def _unmark(name):
    def unmark(s, p, ctx, make_id):
        rows = picked(s, p, ctx)
        values = {c[name] for c in rows if c.get(name)}
        for c in s['clips']:
            if c.get(name) in values:
                tl.unlocked(s, [c['id']])
                c.pop(name)
        return [c['id'] for c in rows], {}
    return unmark


group, ungroup, link, unlink = _mark('group', 2), _unmark('group'), _mark('link', 2), _unmark('link')
group.__doc__ = "clip_ids: move, delete and copy these clips as one."
ungroup.__doc__ = "clip_ids: take their groups apart."
link.__doc__ = "clip_ids: tie picture and sound together; they are also trimmed together."
unlink.__doc__ = "clip_ids: let picture and sound go their own ways."


def detach_sound(s, p, ctx, make_id):
    """clip_id, track: the sound of a video becomes a linked clip of its own; the picture turns silent."""
    c = clip_of(s, p['clip_id'])
    m = tl.media(s, c.get('mediaId'))
    if c.get('kind') or not m or m.get('kind') != 'video' or m.get('has_audio') is False:
        raise ValueError('This clip has no sound to detach')
    if c.get('muted'):
        raise ValueError('The sound of this clip is off')
    sound = deepcopy(CLIP0)
    sound.update({k: deepcopy(c[k]) for k in ('mediaId', 'start', 'in', 'out', 'speed', *SOUND_FIELDS) if k in c})
    sound.update(id=make_id(), kind='audio', link=c.get('link') or make_id())
    if c.get('group'):
        sound['group'] = c['group']
    if p.get('track'):
        track = tl.require_lane(s, p['track'])['id']
        if tl.free_at(s, sound, [track]) is None:
            raise ValueError('That track is not free there')
    else:
        below = s['lanes'][next((i for i, l in enumerate(s['lanes']) if l['id'] == c['track']), -1) + 1:]
        track = tl.free_at(s, sound, [l['id'] for l in below if not l.get('main') and not l.get('vo')])
        if track is None:
            made = tl.new_lane(make_id)
            s['lanes'].append(made)
            track = made['id']
    sound['track'] = track
    c.update(muted=True, link=sound['link'])
    s['clips'].append(sound)
    return [c['id'], sound['id']], dict(sound=sound['id'])


def resync(s, p, ctx, make_id):
    """clip_id: move the linked clips of the same footage so they run in time with this one again."""
    c = plain(clip_of(s, p['clip_id']))
    rows = [plain(x) for x in mates(s, c, {}) if x['id'] != c['id'] and x.get('mediaId') == c.get('mediaId') and c.get('mediaId')]
    if not rows:
        raise ValueError('Nothing of the same footage is linked to this clip')
    off = 0
    for x in rows:
        at = c['start'] + (x['in'] - c['in']) / c['speed']
        if at < 0:
            raise ValueError('The sound would start before the video does')
        off = max(off, abs(at - x['start']))
        x.update(start=at, speed=c['speed'])
    return [c['id']], dict(moved=off)


def nest(s, p, ctx, make_id):
    """clip_ids, name: put clips into a video of their own; one clip that plays it takes their place."""
    if not isinstance(s.get('seqs'), list) or not s.get('seqCur'):
        raise ValueError('This video is not part of a project')
    rows = picked(s, p, ctx, partners=True)
    ids = {c['id'] for c in rows}
    start, stop = min(c['start'] for c in rows), max(tl.end(c) for c in rows)
    lanes = [deepcopy(l) for l in s['lanes'] if l['id'] in {c['track'] for c in rows}]
    sights = [l for l in lanes if any(c['track'] == l['id'] and tl.kind(s, c) != 'audio' for c in rows)]
    main = next((l for l in lanes if l.get('main')), sights[-1] if sights else lanes[0])
    if any(c['track'] == main['id'] and c['id'] not in ids and c['start'] < stop - NEAR and tl.end(c) > start + NEAR for c in s['clips']):
        raise ValueError('Other clips play in between; select everything from the first to the last')
    outer = tl.lane(s, main['id'])
    for l in lanes:
        l.pop('main', None)
    main['main'] = True
    main.update(hide=False, mute=False)
    current = next(q for q in tl.sequence_list(s) if q['id'] == s['seqCur'])
    ident = make_id()
    inner = [dict(c, start=max(0, c['start'] - start)) for c in deepcopy(rows)]
    s['seqs'].append(dict(id=ident, name=str(p.get('name') or 'Nested video').strip()[:60] or 'Nested video', clips=inner, markers=[], inPt=None, outPt=None,
                          vMode=current.get('vMode', 'trailer'), target=round(stop - start, 1), ga={}, lanes=lanes, aspect=s.get('aspect') or '16:9'))
    s['clips'] = [c for c in s['clips'] if c['id'] not in ids]
    c = deepcopy(CLIP0)
    c.update({'id': make_id(), 'mediaId': None, 'kind': 'seq', 'seqId': ident, 'start': start, 'in': 0, 'out': stop - start, 'track': outer['id']})
    s['clips'].append(c)
    tl.tidy(s)
    return [c['id']], dict(sequence_id=ident)


def adjustment(s, p, ctx, make_id):
    """fx (a stack of effects), start and stop, or start and length, track: the effects apply to every picture
    below for that stretch."""
    start = tl.number(p.get('start', ctx.get('tNow', 0)), 'start')
    span = tl.number(p['stop'], 'stop') - start if p.get('stop') is not None else tl.number(p.get('length', 5), 'length')
    if start < 0 or span <= 0:
        raise ValueError('stop must come after start')
    if 'fx' not in fields.known('clip'):
        raise ValueError('Effect stacks are not in this build')
    c = deepcopy(CLIP0)
    c.update({'id': make_id(), 'mediaId': None, 'kind': 'adjust', 'start': start, 'in': 0, 'out': span, 'track': None})
    fields.apply('clip', c, dict(fx=p.get('fx') or []))
    return tl.place(s, c, p.get('track') or None, True, make_id), {}


# --- other footage for the same place -------------------------------------------------------------

def _takes(c):
    return deepcopy(c.get('takes') or [dict(mediaId=c['mediaId'], shift=0)])


def _show(s, c, takes, index):
    """Show one of the takes: the same moment of their common clock, in other footage."""
    if isinstance(index, bool) or not isinstance(index, int) or not 0 <= index < len(takes):
        raise ValueError('This clip has %d takes' % len(takes))
    now, then = takes[c.get('take') or 0], takes[index]
    m = tl.media(s, then['mediaId'])
    if m is None:
        raise ValueError('That take is no longer in the project')
    if (m['kind'] == 'audio') != (tl.kind(s, c) == 'audio'):
        raise ValueError('Replace picture with picture and sound with sound')
    a = c['in'] - now['shift'] + then['shift']
    b = a + c['out'] - c['in']
    if a < -1e-6 or (m['kind'] in ('video', 'audio') and b > m['duration'] + 1e-6):
        raise ValueError('That take does not cover this part')
    c.update({'mediaId': m['id'], 'in': max(0, a), 'out': b})
    fields.apply('clip', c, dict(takes=takes, take=index))


def add_take(s, p, ctx, make_id):
    """clip_id, media_id, in: keep the footage as a take and show another in its place."""
    c = clip_of(s, p['clip_id'])
    if not c.get('mediaId'):
        raise ValueError('Only footage has takes')
    takes, a = _takes(c), tl.number(p.get('in') or 0, 'in')
    takes.append(dict(mediaId=p['media_id'], shift=a - (c['in'] - takes[c.get('take') or 0]['shift'])))
    _show(s, c, takes, len(takes) - 1)
    return [c['id']], dict(takes=len(takes))


def take(s, p, ctx, make_id):
    """clip_id, index: show another take, or another camera of a multicam clip."""
    c = clip_of(s, p['clip_id'])
    if not c.get('takes'):
        raise ValueError('This clip has one take')
    _show(s, c, _takes(c), p['index'])
    return [c['id']], {}


def multicam(s, p, ctx, make_id):
    """angles [{media_id, offset}], sound (a media id), cuts [{at, media_id}], start, stop, track: lay several
    cameras of one moment over a stretch, cut between them, and keep one sound running through. offset is the
    second of the common clock at which that recording starts; imk_multicam_align finds it. ``take`` changes
    the camera of a cut later."""
    angles = []
    for row in p['angles']:
        m = tl.media(s, row.get('media_id'))
        if m is None or m['kind'] != 'video':
            raise ValueError('Every camera must be a video')
        angles.append(dict(mediaId=m['id'], shift=-tl.number(row.get('offset') or 0, 'offset'), duration=m['duration']))
    ids = [a['mediaId'] for a in angles]
    if len(angles) < 2 or len(set(ids)) != len(ids):
        raise ValueError('Give two or more different cameras')
    base = tl.media(s, p.get('sound') or ids[0])
    if base is None or base['kind'] not in ('video', 'audio') or base.get('has_audio') is False:
        raise ValueError('The sound must come from a recording that has some')
    offset = -next((a['shift'] for a in angles if a['mediaId'] == base['id']), 0) if base['id'] in ids else tl.number(p.get('sound_offset') or 0, 'sound_offset')
    first = max(0, offset)                       # where on the common clock the scene starts
    start = tl.number(p.get('start', ctx.get('tNow', 0)), 'start')
    stop = tl.number(p['stop'], 'stop') if p.get('stop') is not None else start + offset + base['duration'] - first
    if start < 0 or stop <= start:
        raise ValueError('stop must come after start')
    cuts = sorted(({'at': tl.number(c['at'], 'at'), 'media_id': c['media_id']} for c in p.get('cuts') or []), key=lambda c: c['at'])
    if not cuts or cuts[0]['at'] > start + NEAR:
        cuts.insert(0, dict(at=start, media_id=ids[0]))
    if any(c['media_id'] not in ids or not start - NEAR <= c['at'] < stop for c in cuts):
        raise ValueError('Every cut needs one of the cameras and a time inside the scene')
    track = tl.require_lane(s, p.get('track') or tl.main_id(s))['id']
    carve(s, track, start, stop, make_id)
    bundle, made = make_id(), []
    takes = [dict(mediaId=a['mediaId'], shift=a['shift']) for a in angles]
    for cut, after in zip(cuts, cuts[1:] + [dict(at=stop)]):
        index = ids.index(cut['media_id'])
        a = first + cut['at'] - start + angles[index]['shift']
        b = a + after['at'] - cut['at']
        if a < -1e-6 or b > angles[index]['duration'] + 1e-6:
            raise ValueError('Camera %d does not cover %.2f to %.2f s' % (index + 1, cut['at'], after['at']))
        c = deepcopy(CLIP0)
        c.update({'id': make_id(), 'mediaId': cut['media_id'], 'track': track, 'start': cut['at'], 'in': max(0, a), 'out': b, 'muted': True, 'group': bundle})
        fields.apply('clip', c, dict(takes=takes, take=index))
        made.append(c)
    a = first - offset
    sound = deepcopy(CLIP0)
    sound.update({'id': make_id(), 'mediaId': base['id'], 'start': start, 'in': a, 'out': a + stop - start, 'group': bundle})
    if sound['out'] > base['duration'] + 1e-6:
        raise ValueError('The sound ends before the scene does')
    if base['kind'] == 'video':
        sound['kind'] = 'audio'
    below = s['lanes'][next(i for i, l in enumerate(s['lanes']) if l['id'] == track) + 1:]
    home = tl.free_at(s, sound, [l['id'] for l in below if not l.get('main') and not l.get('vo')])
    if home is None:
        s['lanes'].append(tl.new_lane(make_id))
        home = s['lanes'][-1]['id']
    sound['track'] = home
    s['clips'] += made + [sound]
    return [c['id'] for c in made], dict(cuts=len(made), sound=sound['id'])


def track_patch(s, p, ctx, make_id):
    """track, and name, color (blue, purple, green, amber, yellow or red), height (28 to 240), solo or sync: the
    switches of a track's header. An empty text or 0 takes a setting off. solo is for listening, not for exports."""
    lane = tl.lane(s, p['track'])
    if not lane:
        raise ValueError('Unknown track')
    patch = {k: p[k] for k in ('name', 'color', 'height', 'solo', 'sync') if k in p}
    if not patch:
        raise ValueError('Give a name, color, height, solo or sync')
    fields.apply('lane', lane, patch)
    return [], {}


OPS = dict(group=group, ungroup=ungroup, link=link, unlink=unlink, detach_sound=detach_sound, resync=resync, nest=nest,
           adjustment=adjustment, add_take=add_take, take=take, multicam=multicam,
           track_patch=track_patch)
