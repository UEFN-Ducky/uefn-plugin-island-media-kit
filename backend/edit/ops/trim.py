"""Trims. Amounts are timeline seconds (``delta``) or whole ``frames``; an edit stops where the footage or
the neighbour ends and says so with ``limited``."""
from __future__ import annotations

from .. import timeline as tl
from .common import (ENDLESS, amount, clip_of, bounded, fps_of, head_room, limited, move_head, move_tail, moved,
                     neighbours, plain, tail_room)


def shortest(p, ctx):
    return float(1 / fps_of(p, ctx))


def ripple(s, p, ctx, make_id):
    """clip_id, edge "in" or "out", delta: the clip gets shorter or longer and what follows moves along."""
    c = plain(clip_of(s, p['clip_id']))
    edge, wanted = p.get('edge', 'out'), amount(p, ctx)
    if edge not in ('in', 'out'):
        raise ValueError('edge must be in or out')
    low, high = (head_room if edge == 'in' else tail_room)(s, c, shortest(p, ctx))
    by = limited(wanted, low, high, p, ctx)
    old = tl.end(c)
    (move_head if edge == 'in' else move_tail)(s, c, by)
    grown = tl.end(c) - old
    tl.shift(dict(clips=[x for x in s['clips'] if x['id'] != c['id']]), {c['track']} | tl.synced(s), old, grown)
    return [c['id']], moved(wanted, by)


def ripple_to(s, p, ctx, make_id):
    """clip_id, edge, at (the playhead when left out): ripple that edge to a moment inside the clip."""
    c = clip_of(s, p['clip_id'])
    at = tl.number(p.get('at', ctx.get('tNow', 0)), 'at')
    if not c['start'] < at < tl.end(c):
        raise ValueError('Move the playhead over the clip')
    edge = p.get('edge', 'out')
    return ripple(s, dict(clip_id=c['id'], edge=edge, fps=p.get('fps'), delta=at - (c['start'] if edge == 'in' else tl.end(c))), ctx, make_id)


def roll(s, p, ctx, make_id):
    """clip_id (the clip before the cut), delta: the cut moves, the video keeps its length."""
    a = plain(clip_of(s, p['clip_id']))
    b = neighbours(s, a)[1]
    if b is None:
        raise ValueError('No clip starts where this one ends')
    plain(b)
    wanted, least = amount(p, ctx), shortest(p, ctx)
    (a_low, a_high), (b_low, b_high) = tail_room(s, a, least), head_room(s, b, least)
    by = limited(wanted, max(a_low, b_low), min(a_high, b_high), p, ctx)
    move_tail(s, a, by)
    move_head(s, b, by)
    b['start'] += by
    return [a['id'], b['id']], dict(moved(wanted, by), cut=b['start'])


def slip(s, p, ctx, make_id):
    """clip_id, delta: the clip stays where it is and shows later (or, below zero, earlier) footage."""
    c = plain(clip_of(s, p['clip_id']))
    m = bounded(s, c)
    if m is None:
        raise ValueError('A picture or text has no other footage to show')
    wanted = amount(p, ctx)
    by = limited(wanted, -c['in'] / c['speed'], (m['duration'] - c['out']) / c['speed'], p, ctx)
    span = c['out'] - c['in']
    c['in'] = min(max(0, c['in'] + by * c['speed']), m['duration'] - span)
    c['out'] = c['in'] + span
    return [c['id']], dict(moved(wanted, by), **{'in': c['in'], 'out': c['out']})


def slide(s, p, ctx, make_id):
    """clip_id, delta: the clip moves; the clips around it get longer and shorter so nothing else does."""
    c = clip_of(s, p['clip_id'])
    left, right = neighbours(s, c)
    least = shortest(p, ctx)
    same = [x for x in s['clips'] if x['track'] == c['track'] and x['id'] != c['id']]
    if left:
        low, high = tail_room(s, plain(left), least)
    else:
        low, high = max([0] + [tl.end(x) for x in same if tl.end(x) <= c['start']]) - c['start'], ENDLESS
    if right:
        r_low, r_high = head_room(s, plain(right), least)
    else:
        r_low, r_high = -ENDLESS, min([ENDLESS] + [x['start'] for x in same if x['start'] >= tl.end(c)]) - tl.end(c)
    wanted = amount(p, ctx)
    by = limited(wanted, max(low, r_low), min(high, r_high), p, ctx)
    if left:
        move_tail(s, left, by)
    if right:
        move_head(s, right, by)
        right['start'] += by
    c['start'] = max(0, c['start'] + by)
    return [c['id']], moved(wanted, by)


OPS = dict(ripple=ripple, ripple_to=ripple_to, roll=roll, slip=slip, slide=slide)
