"""What every edit operation shares: amounts, neighbours, limits, cutting a clip and closing gaps."""
from __future__ import annotations

from copy import deepcopy
import hashlib
import math

from .. import anim as motion, migrate, timeline as tl

NEAR = 1e-3      # two clips this close touch
ENDLESS = 1e9


def fps_of(p, ctx):
    return migrate.rate(p.get('fps') or ctx.get('fps') or 30)


def amount(p, ctx, name='delta'):
    """The asked-for seconds: ``delta`` seconds, or a whole number of ``frames``."""
    if p.get('frames') is not None:
        if isinstance(p['frames'], bool) or not isinstance(p['frames'], int):
            raise ValueError('frames must be a whole number')
        return migrate.seconds_at(p['frames'], fps_of(p, ctx))
    if p.get(name) is None:
        raise ValueError('Give ' + name + ' in seconds, or frames')
    return tl.number(p[name], name)


def limited(wanted, low, high, p, ctx):
    """wanted inside what the footage and neighbours allow; frames stay whole frames."""
    value = min(max(wanted, min(0., low)), max(0., high))
    if value != wanted and p.get('frames') is not None:
        value = migrate.seconds_at(math.trunc(value * fps_of(p, ctx) + (1e-6 if value > 0 else -1e-6)), fps_of(p, ctx))
    return value


def moved(wanted, value):
    """What to tell the caller about an edit that may have hit a limit."""
    out = dict(applied=value)
    if abs(value - wanted) > 1e-6:
        out['limited'] = True
    return out


def clip_of(state, ident):
    return tl.unlocked(state, [ident])[0]


def picked(state, p, ctx, partners=False):
    """The clips an edit is about; with partners also what is linked to or grouped with them, unless ``alone``."""
    ids = list(p.get('clip_ids') or ([p['clip_id']] if p.get('clip_id') else ctx.get('selection', ctx.get('sel', []))))
    if not ids:
        raise ValueError('Select a clip first')
    return tl.unlocked(state, tl.together(state, ids) if partners and not p.get('alone') else ids)


def mates(state, clip, p):
    """The clip and what is linked to it (its sound), which is trimmed the same way unless ``alone``."""
    return [clip] if p.get('alone') else tl.unlocked(state, tl.together(state, [clip['id']], groups=False))


def nested_length(state, ident):
    """Seconds a video of this project plays."""
    return tl.duration(next((q for q in tl.sequence_list(state) if q['id'] == ident), {}))


def reaches(state, ident, goal):
    """Whether video ``ident`` is ``goal`` or has it inside, at any depth."""
    videos, open_, seen = {q['id']: q for q in tl.sequence_list(state)}, [ident], set()
    while open_:
        now = open_.pop()
        if now == goal:
            return True
        if now not in seen:
            seen.add(now)
            open_ += [c['seqId'] for c in videos.get(now, {}).get('clips') or [] if c.get('seqId')]
    return False


def bounded(state, clip):
    """What the clip plays when that ends somewhere (a picture or a title does not), with its duration."""
    if clip.get('kind') == 'seq':
        return dict(kind='seq', duration=nested_length(state, clip.get('seqId')))
    m = tl.media(state, clip.get('mediaId'))
    return m if m and m.get('kind') in ('video', 'audio') else None


def plain(clip):
    if tl.own_clock(clip):
        raise ValueError('This clip has its own timing (a ramp, reverse or freeze). Take that off before changing its edges.')
    return clip


def neighbours(state, clip):
    """(clip that ends where this one starts, clip that starts where this one ends), None for a gap."""
    same = [c for c in state['clips'] if c['track'] == clip['track'] and c['id'] != clip['id']]
    left = next((c for c in same if abs(tl.end(c) - clip['start']) <= NEAR), None)
    right = next((c for c in same if abs(c['start'] - tl.end(clip)) <= NEAR), None)
    return left, right


def head_room(state, clip, shortest):
    """How far the left edge may move, in timeline seconds: (earlier as a negative number, later)."""
    earlier = clip['in'] / clip['speed'] if bounded(state, clip) else ENDLESS
    return -earlier, tl.length(clip) - shortest


def tail_room(state, clip, shortest):
    m = bounded(state, clip)
    return shortest - tl.length(clip), (m['duration'] - clip['out']) / clip['speed'] if m else ENDLESS


def move_head(state, clip, by):
    """Other footage at the left edge; ``start`` is the caller's."""
    if bounded(state, clip):
        clip['in'] = max(0, clip['in'] + by * clip['speed'])
    else:
        # A picture or title has no footage before it: only its length changes.
        clip['out'] -= by * clip['speed']


def move_tail(state, clip, by):
    m = bounded(state, clip)
    clip['out'] += by * clip['speed']
    if m:
        clip['out'] = min(clip['out'], m['duration'])


# --- cutting ------------------------------------------------------------------------------------

def later_keys(keys, offset):
    """The animation from ``offset`` seconds on, as keys counted from there; the curve stays the same.
    A curved step that is cut through is followed with short straight steps."""
    if not isinstance(keys, list) or not keys:
        return keys
    # The values a key sets: x, scale… on a clip, the effect's own settings in an effect.
    props = sorted({k for key in keys for k, v in key.items() if k != 't' and isinstance(v, (int, float)) and not isinstance(v, bool)})
    known = {'t', *props}

    def value(prop, at):
        if prop in motion.PROPS:
            return motion.value(keys, prop, at)
        return motion.value([dict({k: v for k, v in key.items() if k not in props}, x=key[prop]) for key in keys if prop in key], 'x', at)

    def build(steps):
        rows = []
        for prop in props:
            points = [k for k in keys if prop in k]
            rows.append({'t': 0, prop: round(value(prop, offset), 4)})
            coming = [k for k in points if k['t'] > offset]
            for index, key in enumerate(coming):
                how = {k: v for k, v in key.items() if k not in known}
                if index == 0 and points[0]['t'] > offset:
                    how = {}   # before the first key the value stands still
                elif index == 0 and how.get('ease', 'linear') != 'linear':
                    span = key['t'] - offset
                    for i in range(1, steps + 1):
                        at = span * i / (steps + 1)
                        rows.append({'t': round(at, 4), prop: round(value(prop, offset + at), 4)})
                    how = {}
                rows.append({'t': round(key['t'] - offset, 4), prop: key[prop], **how})
        merged = {}
        for row in rows:
            how = tuple(sorted((k, repr(v)) for k, v in row.items() if k not in known))
            merged.setdefault((row['t'], how), {}).update(row)
        return sorted(merged.values(), key=lambda k: k['t'])
    for steps in (11, 7, 3, 1):
        rows = build(steps)
        if len(rows) <= motion.MAX_KEYS:
            break
    return rows


def without_head(clip, by):
    """Move everything that counts seconds from the clip's start after ``by`` seconds were cut off."""
    if clip.get('anim'):
        clip['anim'] = later_keys(clip['anim'], by)
    if isinstance(clip.get('fx'), list):
        rows = []
        for fx in clip['fx']:
            fx = dict(fx)
            if isinstance(fx.get('end'), (int, float)) and fx['end'] > 0:
                if fx['end'] <= by:
                    continue
                fx['end'] -= by
            if isinstance(fx.get('start'), (int, float)):
                fx['start'] = max(0, fx['start'] - by)
            if fx.get('anim'):
                fx['anim'] = later_keys(fx['anim'], by)
            rows.append(fx)
        clip['fx'] = rows


def cut(clip, at, make_id):
    """The two halves of a clip cut at timeline second ``at``. They show what the clip showed."""
    plain(clip)
    offset = at - clip['start']
    source = clip['in'] + offset * clip['speed']
    a, b = deepcopy(clip), deepcopy(clip)
    a.update(out=source, fadeOut=0)
    if a.get('transOut', 'none') != 'none':
        a['transOut'] = 'none'
    b.update({'id': make_id(), 'start': at, 'in': source, 'fadeIn': 0, 'trans': 'none'})
    if clip.get('link'):
        # Picture and sound cut at the same moment stay partners; the two halves are no longer linked.
        b['link'] = hashlib.sha1(('%s@%d' % (clip['link'], round(at * 1000))).encode()).hexdigest()[:12]
    without_head(b, offset)
    return a, b


def carve(state, track, start, stop, make_id):
    """Empty a stretch of a track; clips that reach into it keep what lies outside."""
    kept = []
    for c in state['clips']:
        if c['track'] != track or c['start'] >= stop - NEAR or tl.end(c) <= start + NEAR:
            kept.append(c)
            continue
        ident, rest = c['id'], c
        if c['start'] < start - NEAR:
            left, rest = cut(c, start, make_id)
            kept.append(left)
            ident = rest['id']
        if tl.end(c) > stop + NEAR:
            right = cut(rest, stop, make_id)[1]
            right['id'] = ident
            kept.append(right)
    state['clips'] = kept


def open_at(state, track, at, make_id):
    """Cut the clip that plays at ``at`` in two, so something fits in between."""
    def plays(c):
        return c['start'] < at - NEAR and tl.end(c) > at + NEAR
    ids = tl.together(state, [c['id'] for c in state['clips'] if c['track'] == track and plays(c)], groups=False)
    tl.unlocked(state, ids)
    clips = []
    for c in state['clips']:
        inside = c['id'] in ids and plays(c)
        clips.extend(cut(c, at, make_id) if inside else [c])
    state['clips'] = clips


def merged(ranges):
    out = []
    for a, b in sorted(ranges):
        if out and a <= out[-1][1] + NEAR:
            out[-1][1] = max(out[-1][1], b)
        else:
            out.append([a, b])
    return out


def close_up(state, removed):
    """Close the holes ``[(track, start, stop)]`` left behind. A track that keeps in sync moves once,
    also when picture and sound were removed together."""
    tracks = {}
    for track, a, b in removed:
        tracks.setdefault(track, []).append((a, b))
    along = tl.synced(state) - set(tracks)
    whole = merged([(a, b) for _, a, b in removed])
    holes = {**{t: merged(rows) for t, rows in tracks.items()}, **{t: whole for t in along}}
    tl.displace(state, lambda c: sum(a - b for a, b in holes.get(c['track'], ()) if b <= c['start'] + NEAR))


def affected(before, after):
    """The stretches of the video that look or sound different, as [[start, end]]."""
    old, new = {c['id']: c for c in before['clips']}, {c['id']: c for c in after['clips']}
    spans = []
    for ident in set(old) | set(new):
        a, b = old.get(ident), new.get(ident)
        if a != b:
            spans += [(c['start'], tl.end(c)) for c in (a, b) if c]
    return [[round(a, 6), round(b, 6)] for a, b in merged(spans)]
