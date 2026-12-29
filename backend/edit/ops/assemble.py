"""Putting footage in and taking it out: insert, overwrite, append, replace, fit to fill, lift, extract,
paste attributes and freeze. Where footage goes in, ``sequence_id`` puts another video of the project there."""
from __future__ import annotations

from copy import deepcopy
import math

from .. import anim as motion, fields, timeline as tl
from ..presets import CLIP0, PROPERTY_LIMITS
from .common import NEAR, bounded, carve, clip_of, close_up, fps_of, mates, nested_length, open_at, picked, plain, reaches

SOUND = {'volume', 'muted', 'fadeIn', 'fadeOut', 'gainDb', 'pan', 'inserts', 'fadeInCurve', 'fadeOutCurve'}
TITLE = ('font', 'weight', 'size', 'color', 'outline', 'outlineColor', 'bg', 'align', 'ty', 'glow',
         'tanim', 'gradient', 'tracking', 'leading', 'shadows')
# What belongs to one clip's place, footage or timing and is never pasted onto another.
OWN = {'speed', 'group', 'link', 'seqId', 'takes', 'take', 'rev', 'ramp', 'hold', 'sampling', 'stab', 'track', *TITLE}


def _source(s, p):
    if p.get('sequence_id'):
        if p['sequence_id'] not in {q['id'] for q in s.get('seqs') or []}:
            raise ValueError('Unknown video')
        if reaches(s, p['sequence_id'], s.get('seqCur')):
            raise ValueError('That video has this one inside it already, so it would never end')
        length = nested_length(s, p['sequence_id'])
        if length <= 0:
            raise ValueError('That video is empty')
        return dict(id=None, kind='seq', duration=length, seqId=p['sequence_id'])
    m = tl.media(s, p.get('media_id'))
    if m is None:
        raise ValueError('Unknown media')
    tl.timed(m)
    return m


def _track(s, p, m, make_id):
    if p.get('track'):
        return tl.require_lane(s, p['track'])['id']
    if m['kind'] != 'audio':
        return tl.require_lane(s, tl.main_id(s))['id']
    if m.get('vo'):
        return tl.require_lane(s, tl.voiceover_lane(s, make_id)['id'])['id']
    below = s['lanes'][next((i for i, l in enumerate(s['lanes']) if l.get('main')), -1) + 1:]
    used = {c['track'] for c in s['clips'] if tl.kind(s, c) == 'audio'}
    found = next((l for l in below if l['id'] in used and not l.get('lock') and not l.get('vo')), None)
    if found is None:
        found = tl.new_lane(make_id)
        s['lanes'].append(found)
    return found['id']


def _piece(s, p, ctx, make_id):
    """The new clip from any three of: source in, source out, start on the timeline (at), end there (until)."""
    m = _source(s, p)
    timed = m['kind'] in ('video', 'audio', 'seq')
    a, b, at, until = (tl.number(p[k], k) if p.get(k) is not None else None for k in ('in', 'out', 'at', 'until'))
    if at is None and not (until is not None and a is not None and b is not None):
        at = tl.number(ctx.get('tNow', 0), 'tNow')
    if at is not None and until is not None:
        if until <= at:
            raise ValueError('until must come after at')
        if a is None and b is not None:
            a = b - (until - at)
        elif b is None:
            a = a or 0
            b = a + until - at
        elif abs((b - a) - (until - at)) > 1e-3:
            raise ValueError('The footage is %.2f s and the place %.2f s; use fit to change its speed' % (b - a, until - at))
    a = 0 if a is None else a
    b = (m['duration'] if timed else a + 5) if b is None else b
    if at is None:
        at = until - (b - a)
    if a < 0 or b <= a or at < 0 or (timed and b > m['duration'] + 1e-6):
        raise ValueError('That part is not in the footage')
    c = deepcopy(CLIP0)
    c.update({'id': make_id(), 'mediaId': m['id'], 'start': at, 'in': a, 'out': b, 'track': _track(s, p, m, make_id)})
    if m['kind'] == 'seq':
        c.update(kind='seq', seqId=m['seqId'])
    return c


def _add(s, c, p):
    s['clips'].append(c)
    if p.get('patch'):
        tl.clip_patch(s, c['id'], p['patch'])
    return [c['id']]


def insert(s, p, ctx, make_id):
    """media_id, in, out, at, track: put footage in; what plays there moves later."""
    c = _piece(s, p, ctx, make_id)
    open_at(s, c['track'], c['start'], make_id)
    tl.shift(s, {c['track']} | tl.synced(s), c['start'], tl.length(c))
    return _add(s, c, p), {}


def overwrite(s, p, ctx, make_id):
    """media_id, in, out, at, track: put footage over what plays there; nothing else moves."""
    c = _piece(s, p, ctx, make_id)
    carve(s, c['track'], c['start'], tl.end(c), make_id)
    return _add(s, c, p), {}


def append(s, p, ctx, make_id):
    """media_id, in, out, track: put footage after the last clip of the track."""
    c = _piece(s, dict(p, at=0, until=None), ctx, make_id)
    c['start'] = max([0] + [tl.end(x) for x in s['clips'] if x['track'] == c['track']])
    return _add(s, c, p), {}


def _swap(s, c, m):
    if not c.get('mediaId') or m['kind'] == 'seq':
        raise ValueError('Only footage can be replaced with footage')
    if (tl.kind(s, c) == 'audio') != (m['kind'] == 'audio'):
        raise ValueError('Replace picture with picture and sound with sound')
    c['mediaId'] = m['id']


def replace(s, p, ctx, make_id):
    """clip_id, media_id, in: other footage in the same place; look, sound, animation and length stay."""
    c, m = clip_of(s, p['clip_id']), _source(s, p)
    span, a = c['out'] - c['in'], tl.number(p.get('in') or 0, 'in')
    if m['kind'] in ('video', 'audio') and a + span > m['duration'] + 1e-6:
        raise ValueError('The new footage is %.2f s too short; use fit to change its speed' % (a + span - m['duration']))
    if a < 0:
        raise ValueError('That part is not in the footage')
    _swap(s, c, m)
    c.update({'in': a, 'out': a + span})
    return [c['id']], {}


def fit(s, p, ctx, make_id):
    """clip_id, and media_id, in, out or length: change the speed so the footage fills the place."""
    c = plain(clip_of(s, p['clip_id']))
    room = tl.number(p['length'], 'length') if p.get('length') is not None else tl.length(c)
    if room <= 0:
        raise ValueError('length must be above zero')
    m = _source(s, p) if p.get('media_id') else tl.media(s, c.get('mediaId'))
    if m is None or m['kind'] not in ('video', 'audio'):
        raise ValueError('Only video and sound can be fitted by speed')
    fresh = m['id'] != c.get('mediaId')
    a = tl.number(p['in'] if p.get('in') is not None else 0 if fresh else c['in'], 'in')
    b = tl.number(p['out'] if p.get('out') is not None else m['duration'] if fresh else c['out'], 'out')
    if a < 0 or b <= a or b > m['duration'] + 1e-6:
        raise ValueError('That part is not in the footage')
    speed, (low, high) = (b - a) / room, PROPERTY_LIMITS['speed']
    if not low <= speed <= high:
        raise ValueError('That needs a speed of %.2f; it goes from %s to %s' % (speed, low, high))
    # Its own sound changes speed with it.
    rows = [c] if fresh else [plain(x) for x in mates(s, c, p) if (x.get('mediaId'), x['in'], x['out']) == (c['mediaId'], c['in'], c['out'])]
    if fresh:
        _swap(s, c, m)
    old = tl.end(c)
    for x in rows:
        x.update({'in': a, 'out': b, 'speed': speed})
    tl.shift(s, {x['track'] for x in rows} | tl.synced(s), old, tl.end(c) - old, [x['id'] for x in rows])
    return [c['id']], dict(speed=speed)


def _take(s, p, ctx, make_id):
    """Remove clips, or a stretch of time, and return the holes [(track, start, stop)]."""
    if p.get('start') is None and p.get('stop') is None:
        rows = picked(s, p, ctx, partners=True)
        ids = {c['id'] for c in rows}
        s['clips'] = [c for c in s['clips'] if c['id'] not in ids]
        return [(c['track'], c['start'], tl.end(c)) for c in rows]
    a, b = tl.number(p.get('start'), 'start'), tl.number(p.get('stop'), 'stop')
    if a < 0 or b <= a:
        raise ValueError('stop must come after start')
    tracks = [tl.require_lane(s, t)['id'] for t in p['tracks']] if p.get('tracks') else [l['id'] for l in s['lanes'] if not l.get('lock')]
    for track in tracks:
        carve(s, track, a, b, make_id)
    return [(track, a, b) for track in tracks]


def lift(s, p, ctx, make_id):
    """clip_ids, or start, stop and tracks: take footage out and leave the gap."""
    _take(s, p, ctx, make_id)
    tl.tidy(s)
    return [], {}


def extract(s, p, ctx, make_id):
    """clip_ids, or start, stop and tracks: take footage out and close the gap."""
    close_up(s, _take(s, p, ctx, make_id))
    tl.tidy(s)
    return [], {}


def paste_attributes(s, p, ctx, make_id):
    """from_id, clip_ids, fields: give clips the look and sound of another; footage and timing stay."""
    source = next((c for c in s['clips'] if c['id'] == p.get('from_id')), None)
    if source is None:
        raise ValueError('Unknown clip to copy from')
    known = (set(CLIP0) | {'anim'} | fields.known('clip')) - OWN
    asked = set(p.get('fields') or known)
    targets = [c for c in picked(s, p, ctx) if c['id'] != source['id']]
    if asked - known - set(TITLE):
        raise ValueError('Can not paste ' + ', '.join(sorted(asked - known - set(TITLE))))
    for c in targets:
        names = set(asked)
        kinds = {tl.kind(s, c), tl.kind(s, source)}
        if kinds == {'text'}:
            names |= set(TITLE) & (fields.known('clip') | set(source)) if not p.get('fields') else set()
        else:
            names -= set(TITLE)
        if 'audio' in kinds:
            names &= SOUND
        added = fields.known('clip')
        patch = {}
        for name in names:
            if name in source or name in CLIP0:
                patch[name] = deepcopy(source.get(name, CLIP0.get(name)))
            elif name in c:
                if name in added:
                    patch[name] = None
                else:
                    c.pop(name)
        tl.clip_patch(s, c['id'], patch)
    return [c['id'] for c in targets], {}


def freeze(s, p, ctx, make_id):
    """clip_id, at, length: hold the picture at that moment; the rest plays after it."""
    c = plain(clip_of(s, p['clip_id']))
    at, hold = tl.number(p.get('at', ctx.get('tNow', 0)), 'at'), tl.number(p.get('length', 1), 'length')
    if tl.kind(s, c) != 'video' or not bounded(s, c):
        raise ValueError('Only a video can be frozen')
    if hold <= 0:
        raise ValueError('length must be above zero')
    if not c['start'] <= at < tl.end(c):
        raise ValueError('Move the playhead over the clip')
    if 'hold' not in fields.known('clip'):
        raise ValueError('Freezing is not in this build')
    if at > c['start'] + NEAR:
        open_at(s, c['track'], at, make_id)
        c = next(x for x in s['clips'] if x['track'] == c['track'] and x['start'] == at)
    still = deepcopy(c)
    still.pop('link', None)
    c.update(fadeIn=0, trans='none')
    frame = min(float(c['speed'] / fps_of(p, ctx)), c['out'] - c['in'])
    stands = math.ceil((hold - frame / c['speed']) * 1e4) / 1e4  # a freeze is kept to four digits; the one frame plays for the rest
    if stands >= .01:
        frame = (hold - stands) * c['speed']
    still.update({'id': make_id(), 'out': still['in'] + frame, 'fadeOut': 0, 'transOut': 'none', 'muted': True})
    if still.get('anim'):
        now = {prop: motion.value(still['anim'], prop, 0) for prop in motion.PROPS if any(prop in k for k in still['anim'])}
        still['anim'] = [dict(t=0, **now)]
    if stands >= .01:
        fields.apply('clip', still, dict(hold=[dict(t=still['in'], d=stands)]))
    grown = tl.length(still)
    tl.shift(s, {c['track']} | tl.synced(s), at, grown)
    s['clips'].append(still)
    return [still['id']], dict(length=grown)


OPS = dict(insert=insert, overwrite=overwrite, append=append, replace=replace, fit=fit, lift=lift, extract=extract,
           paste_attributes=paste_attributes, freeze=freeze)
