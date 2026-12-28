"""Finds how far apart several recordings of one moment started, by their sound."""
from __future__ import annotations

from array import array
from itertools import accumulate
import math
from operator import mul
import subprocess
import sys

RATE = 200        # loudness values a second: 5 ms steps
COARSE = 20       # of them in one step of the first search: 10 a second
OVERLAP = 3.      # seconds two recordings must share
LONG = 120.       # from here on the clocks of two devices are checked for drift


def loudness(ffmpeg, path, hidden=0):
    """The loudness curve of a file, RATE values a second from its first moment."""
    done = subprocess.run([str(ffmpeg), '-nostdin', '-v', 'error', '-i', str(path), '-map', '0:a:0', '-af',
                           'aresample=8000:async=1:first_pts=0,aformat=sample_fmts=fltp:channel_layouts=mono,highpass=f=80,aeval=abs(val(0)):c=same,aresample=%d' % RATE,
                           '-f', 'f32le', '-'], capture_output=True, timeout=900, creationflags=hidden)
    if done.returncode or not done.stdout:
        raise ValueError('The sound of a recording could not be read')
    out = array('f', done.stdout[:len(done.stdout) // 4 * 4])
    if sys.byteorder == 'big':
        out.byteswap()
    return out


def _rises(curve):
    """Where it gets louder: beats, shots and voices, whatever the microphone's level."""
    logs = [math.log(max(v, 1e-5)) for v in curve]
    return [max(0., b - a) for a, b in zip(logs, logs[1:])] + [0.]


def _coarse(curve):
    return [sum(curve[i:i + COARSE]) / COARSE for i in range(0, len(curve) - COARSE + 1, COARSE)]


def _best(a, b, lags, least):
    """[(how alike a and b are when b starts ``lag`` steps into a, lag)], the best first. A short overlap
    counts less: a few steps are easily alike by chance."""
    sums = [[0., *accumulate(row)] for row in (a, b, map(mul, a, a), map(mul, b, b))]
    rows = []
    for lag in lags:
        start, stop = max(0, lag), min(len(a), lag + len(b))
        n = stop - start
        if n < least:
            continue
        (sa, sb, aa, bb) = (row[stop - by] - row[start - by] for row, by in zip(sums, (0, lag, 0, lag)))
        down = max(0., aa - sa * sa / n) * max(0., bb - sb * sb / n)
        if down > 1e-18:
            top = sum(map(mul, a[start:stop], b[start - lag:stop - lag])) - sa * sb / n
            rows.append((top / math.sqrt(down) * math.sqrt(min(1., n / (4 * least))), lag))
    return sorted(rows, reverse=True)


def _fine(a, b, near):
    """The exact step around ``near`` (both in RATE steps), from at most a minute of the shared part."""
    start, stop = max(0, near), min(len(a), near + len(b))
    middle, half = (start + stop) // 2, 30 * RATE
    start, stop = max(start, middle - half), min(stop, middle + half)
    pad = COARSE + 10
    x = a[max(0, start - pad):stop + pad]
    y = b[max(0, start - near):stop - near]
    base = max(0, start - pad) - max(0, start - near)
    rows = _best(x, y, range(near - base - pad, near - base + pad + 1), min(len(y), int(OVERLAP * RATE)) // 2)
    return (rows[0][1] + base, rows[0][0]) if rows else (near, 0.)


def offset(a, b, reach=600.):
    """When b starts on a's clock, from two loudness curves: dict(offset, confidence, drift). offset is None
    when they don't sound alike; drift is how many seconds b runs away from a over their shared part."""
    a, b = _rises(a), _rises(b)
    x, y, step = _coarse(a), _coarse(b), RATE // COARSE
    wide = int(reach * step)
    rows = _best(x, y, range(max(-wide, -len(y)), min(wide, len(x)) + 1), int(OVERLAP * step))
    if not rows:
        return dict(offset=None, confidence=0., drift=None)
    score, lag = rows[0]
    rival = next((s for s, g in rows if abs(g - lag) > step), 0.)
    at, close = _fine(a, b, lag * COARSE)
    # Sure when the best place is much better than any other and the fine search agrees.
    sure = max(0., min(1., (score - max(0., rival)) / .3)) * max(0., min(1., close / .3))
    if sure < .15:
        return dict(offset=None, confidence=round(sure, 2), drift=None)
    drift, start, stop = None, max(0, at), min(len(a), at + len(b))
    if stop - start > LONG * RATE:
        third = (stop - start) // 3
        ends = []
        for low in (start, stop - third):
            part = a[low:low + third]
            ends.append(_fine(part, b[low - at:low - at + third], 0)[0])
        drift = round((ends[1] - ends[0]) / RATE * 1.5, 3)
    return dict(offset=round(at / RATE, 3), confidence=round(sure, 2), drift=drift)


def build(api, core):
    def imk_multicam_align(project_id: str = '', media_ids: list = None):
        """Find when several recordings of one moment started, by their sound. Returns for each media id the
        offset in seconds on the first one's clock (for imk_edit_ops multicam), how sure it is from 0 to 1, and
        the drift on long takes. offset is null when it can't tell: set it by hand."""
        import tempfile
        from pathlib import Path
        try:
            project = core.get_project(core.safe_id(project_id))
            if project is None:
                return dict(ok=False, code='not_found', error='Project not found.')
            rows = {m['id']: m for m in project['video'].get('media') or []}
            ids = list(dict.fromkeys(media_ids or []))
            if not 2 <= len(ids) <= 9 or any(i not in rows or rows[i].get('kind') not in ('video', 'audio') for i in ids):
                raise ValueError('Give two to nine recordings of this project')
            from ...render.runtime import _NO_WINDOW, _helper
            pair = _helper()[0]()
            if not pair:
                raise ValueError("Ducky's FFmpeg is not installed, so the sound can't be read")
            curves = []
            for ident in ids:
                asset = api.data.get('asset.' + str(rows[ident].get('asset_ref') or ''))
                if not isinstance(asset, dict):
                    raise ValueError('The original file is missing')
                with tempfile.TemporaryDirectory(prefix='imk-align-') as folder:
                    if asset.get('storage') == 'linked':
                        from ...media.linked import resolve_linked_source
                        path = resolve_linked_source(api.data, asset)
                    else:
                        from ...media import read_chunk_bytes
                        path = Path(folder) / 'source.bin'
                        with path.open('wb') as out:
                            for chunk in sorted(asset.get('chunks') or [], key=lambda c: c['index']):
                                raw = read_chunk_bytes(api.data, chunk)
                                if not isinstance(raw, bytes):
                                    raise ValueError('The original file is not complete on this PC yet')
                                out.write(raw)
                    curves.append(loudness(pair[0], path, _NO_WINDOW))
            found = [dict(media_id=ids[0], offset=0., confidence=1., drift=None)]
            found += [dict(media_id=i, **offset(curves[0], c)) for i, c in zip(ids[1:], curves[1:])]
            return dict(ok=True, angles=found, unsure=[r['media_id'] for r in found if r['offset'] is None or r['confidence'] < .5])
        except subprocess.TimeoutExpired:
            return dict(ok=False, code='align_failed', error='Reading the sound took too long')
        except (ValueError, OSError) as exc:
            return dict(ok=False, code='align_failed', error=str(exc))
    return dict(imk_multicam_align=imk_multicam_align)
