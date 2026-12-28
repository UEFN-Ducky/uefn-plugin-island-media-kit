"""Trims. Amounts are timeline seconds (``delta``) or whole ``frames``; an edit stops where the footage or
the neighbour ends and says so with ``limited``. Linked picture and sound are trimmed together; ``alone``
trims one of them, for a sound that starts before or runs on after its picture."""
from __future__ import annotations

from .. import timeline as tl
from .common import (ENDLESS, NEAR, amount, clip_of, bounded, fps_of, head_room, limited, mates, move_head, move_tail,
                     moved, neighbours, plain, tail_room)


def shortest(p, ctx):
    return float(1 / fps_of(p, ctx))


def allowed(rooms):
    return max(r[0] for r in rooms), min(r[1] for r in rooms)


def ripple(s, p, ctx, make_id):
    """clip_id, edge "in" or "out", delta: the clip gets shorter or longer and what follows moves along."""
    c = plain(clip_of(s, p['clip_id']))
    edge, wanted = p.get('edge', 'out'), amount(p, ctx)
    if edge not in ('in', 'out'):
        raise ValueError('edge must be in or out')
    where = (lambda x: x['start']) if edge == 'in' else tl.end
    rows = [plain(x) for x in mates(s, c, p) if abs(where(x) - where(c)) <= NEAR]
    by = limited(wanted, *allowed([(head_room if edge == 'in' else tail_room)(s, x, shortest(p, ctx)) for x in rows]), p, ctx)
    old = {x['track']: tl.end(x) for x in rows}
    along = {t: tl.end(c) for t in tl.synced(s) - set(old)}
    for x in rows:
        (move_head if edge == 'in' else move_tail)(s, x, by)
    grown = -by if edge == 'in' else by
    after = {**along, **old}
    tl.displace(s, lambda x: grown if x['track'] in after and x['start'] >= after[x['track']] - NEAR else 0, [x['id'] for x in rows])
    return [c['id']], moved(wanted, by)


def ripple_to(s, p, ctx, make_id):
    """clip_id, edge, at (the playhead when left out): ripple that edge to a moment inside the clip."""
    c = clip_of(s, p['clip_id'])
    at = tl.number(p.get('at', ctx.get('tNow', 0)), 'at')
    if not c['start'] < at < tl.end(c):
        raise ValueError('Move the playhead over the clip')
    edge = p.get('edge', 'out')
    return ripple(s, dict(clip_id=c['id'], edge=edge, fps=p.get('fps'), alone=p.get('alone'), delta=at - (c['start'] if edge == 'in' else tl.end(c))), ctx, make_id)


def roll(s, p, ctx, make_id):
    """clip_id (the clip before the cut), delta: the cut moves, the video keeps its length."""
    a = plain(clip_of(s, p['clip_id']))
    b = neighbours(s, a)[1]
    if b is None:
        raise ValueError('No clip starts where this one ends')
    wanted, least = amount(p, ctx), shortest(p, ctx)
    cut = tl.end(a)
    ending = {x['id']: plain(x) for x in mates(s, a, p) if abs(tl.end(x) - cut) <= NEAR}
    starting = {y['id']: plain(y) for y in mates(s, b, p) if abs(y['start'] - cut) <= NEAR}
    # What touches one of them on another track is on the same cut.
    starting.update({y['id']: plain(y) for x in list(ending.values()) for y in [neighbours(s, x)[1]] if y})
    ending.update({x['id']: plain(x) for y in list(starting.values()) for x in [neighbours(s, y)[0]] if x})
    tl.unlocked(s, [*ending, *starting])
    rooms = [tail_room(s, x, least) for x in ending.values()] + [head_room(s, y, least) for y in starting.values()]
    # A sound without a neighbour can only run on until the next clip of its track.
    rooms += [(-ENDLESS, min([ENDLESS] + [y['start'] for y in s['clips'] if y['track'] == x['track'] and y['start'] > cut + NEAR]) - cut)
              for x in ending.values() if not neighbours(s, x)[1]]
    rooms += [(max([0] + [tl.end(x) for x in s['clips'] if x['track'] == y['track'] and tl.end(x) < cut - NEAR]) - cut, ENDLESS)
              for y in starting.values() if not neighbours(s, y)[0]]
    by = limited(wanted, *allowed(rooms), p, ctx)
    for x in ending.values():
        move_tail(s, x, by)
    for y in starting.values():
        move_head(s, y, by)
        y['start'] += by
    return [a['id'], b['id']], dict(moved(wanted, by), cut=b['start'])


def slip(s, p, ctx, make_id):
    """clip_id, delta: the clip stays where it is and shows later (or, below zero, earlier) footage."""
    c = plain(clip_of(s, p['clip_id']))
    if bounded(s, c) is None:
        raise ValueError('A picture or text has no other footage to show')
    wanted = amount(p, ctx)
    rows = [plain(x) for x in mates(s, c, p) if x.get('mediaId') == c.get('mediaId')]
    by = limited(wanted, *allowed([(-x['in'] / x['speed'], (bounded(s, x)['duration'] - x['out']) / x['speed']) for x in rows]), p, ctx)
    for x in rows:
        span = x['out'] - x['in']
        x['in'] = min(max(0, x['in'] + by * x['speed']), bounded(s, x)['duration'] - span)
        x['out'] = x['in'] + span
    return [c['id']], dict(moved(wanted, by), **{'in': c['in'], 'out': c['out']})


def slide(s, p, ctx, make_id):
    """clip_id, delta: the clip moves; the clips around it get longer and shorter so nothing else does."""
    c, least, wanted = clip_of(s, p['clip_id']), shortest(p, ctx), amount(p, ctx)
    rows, rooms = [], []
    for x in mates(s, c, p):
        left, right = neighbours(s, x)
        same = [y for y in s['clips'] if y['track'] == x['track'] and y['id'] != x['id']]
        rows.append((left, x, right))
        rooms.append(tail_room(s, plain(left), least) if left else
                     (max([0] + [tl.end(y) for y in same if tl.end(y) <= x['start']]) - x['start'], ENDLESS))
        rooms.append(head_room(s, plain(right), least) if right else
                     (-ENDLESS, min([ENDLESS] + [y['start'] for y in same if y['start'] >= tl.end(x)]) - tl.end(x)))
    by = limited(wanted, *allowed(rooms), p, ctx)
    for left, x, right in rows:
        if left:
            move_tail(s, left, by)
        if right:
            move_head(s, right, by)
            right['start'] += by
        x['start'] = max(0, x['start'] + by)
    return [c['id']], moved(wanted, by)


OPS = dict(ripple=ripple, ripple_to=ripple_to, roll=roll, slip=slip, slide=slide)
