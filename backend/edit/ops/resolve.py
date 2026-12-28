"""A video as plain clips: nested videos opened, adjustment clips handed to the pictures below them, sound-only
clips on a track without a picture. The export and the preview draw this; a video with none of these comes
back unchanged."""
from __future__ import annotations

from copy import deepcopy

from .. import timeline as tl
from .common import NEAR, later_keys, without_head

DEEPEST = 8
SPECIAL = ('seq', 'adjust', 'audio')


def _slower(clip, speed):
    """Everything that counts seconds of the clip, for a clip that plays inside a faster or slower one."""
    if speed == 1:
        return
    clip['speed'] = clip['speed'] * speed
    for key in ('fadeIn', 'fadeOut', 'transDur', 'transOutDur'):
        if clip.get(key):
            clip[key] = clip[key] / speed

    def keys(rows):
        return [dict(k, t=k['t'] / speed) for k in rows]
    if clip.get('anim'):
        clip['anim'] = keys(clip['anim'])
    if clip.get('fx'):
        clip['fx'] = [{**fx, **{k: fx[k] / speed for k in ('start', 'end') if fx.get(k)}, **({'anim': keys(fx['anim'])} if fx.get('anim') else {})} for fx in clip['fx']]


def _window(outer, inner):
    """The part of an inner clip that plays inside the nested clip, at its place on the outer timeline."""
    c, end = deepcopy(inner), tl.end(inner)
    low, high = max(inner['start'], outer['in']), min(end, outer['out'])
    if high - low <= NEAR:
        return None
    head, tail = low - inner['start'], end - high
    if tl.own_clock(c) and (head > NEAR or tail > NEAR or outer['speed'] != 1):
        raise ValueError('A clip with a speed ramp, reverse or freeze sits at the edge of a nested video or in one that is sped up. Show the whole nested video at normal speed.')
    if head > NEAR:
        c['in'] += head * c['speed']
        c['fadeIn'] = max(0, (c.get('fadeIn') or 0) - head)
        c['trans'] = 'none'
        without_head(c, head)
    if tail > NEAR:
        c['out'] -= tail * c['speed']
        c['fadeOut'] = max(0, (c.get('fadeOut') or 0) - tail)
        c['transOut'] = 'none'
    c['start'] = outer['start'] + (low - outer['in']) / outer['speed']
    _slower(c, outer['speed'])
    c['volume'] = c.get('volume', 1) * outer.get('volume', 1)
    c['muted'] = bool(c.get('muted') or outer.get('muted'))
    c['id'] = outer['id'] + '.' + inner['id']
    for key in ('group', 'link', 'takes', 'take'):
        c.pop(key, None)
    return c


def _open(state, videos, seq, trail):
    """The sequence with every nested video replaced by its clips."""
    if not any(c.get('kind') == 'seq' for c in seq.get('clips') or []):
        return seq
    if len(trail) > DEEPEST:
        raise ValueError('Videos are nested too deep')
    lanes, clips = [], [c for c in seq['clips'] if c.get('kind') != 'seq']
    for lane in seq['lanes']:
        above, below = [], []
        for outer in [c for c in seq['clips'] if c.get('kind') == 'seq' and c['track'] == lane['id']]:
            child = videos.get(outer.get('seqId'))
            if child is None:
                raise ValueError('A nested video is no longer in the project')
            if child['id'] in trail:
                raise ValueError('A video has itself inside')
            if (child.get('aspect') or '16:9') != (seq.get('aspect') or '16:9'):
                raise ValueError('The nested video "%s" has another shape (%s)' % (child.get('name', ''), child.get('aspect')))
            # Its own adjustment clips work on its own pictures only.
            child = _adjust(state, _open(state, videos, child, trail + (child['id'],)))
            rows = child.get('lanes') or []
            middle = next((i for i, l in enumerate(rows) if l.get('main')), len(rows) - 1)
            for index, inner in enumerate(rows):
                # Its main track plays on the nested clip's own track, so a transition after it still finds it.
                own = index != middle or inner.get('hide') or inner.get('mute')
                track = outer['id'] + '.' + inner['id'] if own else lane['id']
                if own:
                    made = dict(id=track, hide=bool(inner.get('hide') or lane.get('hide')), mute=bool(inner.get('mute') or lane.get('mute')), lock=False)
                    if lane.get('bus') or inner.get('bus'):
                        made['bus'] = lane.get('bus') or inner['bus']
                    (above if index <= middle else below).append(made)
                for c in child.get('clips') or []:
                    if c['track'] == inner['id']:
                        c = _window(outer, c)
                        if c:
                            clips.append(dict(c, track=track))
        lanes += above + [lane] + below
    return dict(seq, lanes=lanes, clips=clips)


def _adjust(state, seq):
    """Each adjustment clip becomes timed effects at the end of the stack of every picture below it."""
    adjusts = [c for c in seq.get('clips') or [] if c.get('kind') == 'adjust']
    if not adjusts:
        return seq
    layers = {l['id']: i for i, l in enumerate(seq['lanes'])}
    hidden = {l['id'] for l in seq['lanes'] if l.get('hide')}
    clips = [deepcopy(c) for c in seq['clips'] if c.get('kind') != 'adjust']
    # The lowest first: the one on top works on what the ones below it made.
    for a in sorted((a for a in adjusts if a['track'] not in hidden), key=lambda a: (-layers[a['track']], a['start'])):
        for c in clips:
            if layers[c['track']] <= layers[a['track']] or tl.kind(state, c) == 'audio':
                continue
            start, stop = max(a['start'], c['start']), min(tl.end(a), tl.end(c))
            if stop - start <= NEAR:
                continue
            part = deepcopy(a)
            if start > a['start']:
                without_head(part, start - a['start'])
            by, span = start - c['start'], stop - start
            for fx in part.get('fx') or []:
                fx['start'], fx['end'] = by + (fx.get('start') or 0), by + min(span, fx.get('end') or span)
                if fx['end'] <= fx['start']:
                    continue
                if not fx['start']:
                    fx.pop('start')
                if fx.get('anim'):
                    fx['anim'] = [dict(k, t=k['t'] + by) for k in fx['anim']]
                c['fx'] = (c.get('fx') or []) + [fx]
    return dict(seq, clips=clips)


def _sound_only(state, seq):
    """The detached sound of a video plays from a hidden twin of its track, so its picture is not drawn."""
    clips, twins = [], {}
    pictures = {m['id'] for m in state.get('media') or [] if m.get('kind') == 'video'}
    for c in seq['clips']:
        if c.get('kind') == 'audio' and c.get('mediaId') in pictures:
            twins[c['track']] = c['track'] + '.sound'
            c = {k: v for k, v in c.items() if k != 'kind'}
            c['track'] = twins[c['track']]
        clips.append(c)
    lanes = [row for l in seq['lanes'] for row in ([l, {**{k: v for k, v in l.items() if k != 'main'}, 'id': twins[l['id']], 'hide': True}] if l['id'] in twins else [l])]
    return dict(seq, lanes=lanes, clips=clips)


def resolved(video, sequence_id):
    """The sequence as the export needs it, or None when there is no such sequence."""
    videos = {q['id']: q for q in video.get('seqs') or [] if isinstance(q, dict) and q.get('id')}
    seq = videos.get(sequence_id)
    if seq is None:
        return None
    if video.get('seqCur') in videos:
        live = videos[video['seqCur']]
        videos[live['id']] = {**live, **{k: video[k] for k in tl.SK if k in video}}
        seq = videos[sequence_id]
    seq = deepcopy(seq)
    if any(c.get('kind') in SPECIAL for c in seq.get('clips') or [] if isinstance(c, dict)):
        seq = _open(video, videos, seq, (sequence_id,))
        seq = _sound_only(video, _adjust(video, seq))
        seq['clips'] = tl.resolve(seq['clips'])
    return seq
