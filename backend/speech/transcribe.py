"""The transcript of a media row: every word with its time in the source file.

One document per media row (``transcript.<project>.<media>``), in columns so hours of speech fit:
``t`` start and ``d`` length in ms, ``w`` the word as heard, ``c`` confidence 0-100 (-1 unknown),
``s`` speaker number. What was heard never changes. A correction lives beside it in ``fix``
(``{first word: [how many words, text, by itself]}``), so correcting a spelling moves no time and
cuts no footage. Custom words are per project (``speechwords.<project>``).
"""
from __future__ import annotations
import difflib
import json
import math
import re
import subprocess
import tempfile
import threading
import time
import wave
from array import array
from pathlib import Path

from . import engines
from ..media.linked import resolve_linked_source
from ..render.runtime import _NO_WINDOW

RATE = 16000
MAX_SECONDS = 6 * 3600
MAX_DOC = 950_000
PHRASE_GAP = 600  # ms of quiet that ends a phrase
_ONE = threading.Lock()  # one recognizer at a time: they fill the graphics card or every core


def norm(text):
    return re.sub(r"[^\w]+", "", str(text or ""), flags=re.UNICODE).casefold()


def clock(ms):
    """12400 -> 0:12.4"""
    tenths = int(ms) // 100
    minutes, tenths = divmod(tenths, 600)
    hours, minutes = divmod(minutes, 60)
    tail = "%d.%d" % divmod(tenths, 10)
    return ("%d:%02d:%s" % (hours, minutes, tail.zfill(4))) if hours else "%d:%s" % (minutes, tail.zfill(4))


def columns(rows, seconds):
    """Recognizer rows ``[start, end, text, confidence]`` in seconds -> the stored columns."""
    limit = int(seconds * 1000)
    out = dict(t=[], d=[], w=[], c=[])
    last = 0
    for start, end, text, sure in rows:
        text = str(text or "").strip()
        if not norm(text):
            continue
        begin = min(limit, max(last, int(round(float(start) * 1000))))
        out["t"].append(begin)
        out["d"].append(max(0, min(limit, int(round(float(end) * 1000))) - begin))
        out["w"].append(text[:80])
        out["c"].append(-1 if sure is None else max(0, min(100, int(round(float(sure) * 100)))))
        last = begin
    return out


def rows_of(doc):
    """The words to show: corrections applied, one row per word (or per corrected run)."""
    fixes = doc.get("fix") or {}
    names = doc.get("names") or {}
    out, i, total = [], 0, len(doc["w"])
    while i < total:
        count, text, auto = fixes.get(str(i)) or (1, None, False)
        last = min(total, i + count) - 1
        known = [c for c in doc["c"][i:last + 1] if c >= 0]
        row = dict(index=i, count=last - i + 1, start=doc["t"][i] / 1000, end=(doc["t"][last] + doc["d"][last]) / 1000,
                   text=" ".join(doc["w"][i:last + 1]) if text is None else text,
                   confidence=round(sum(known) / len(known)) if known else None)
        if text is not None:
            row.update(heard=" ".join(doc["w"][i:last + 1]), corrected="custom word" if auto else "person")
        speaker = doc["s"][i] if doc.get("s") else 0
        if speaker:
            row["speaker"] = names.get(str(speaker)) or "Speaker " + str(speaker)
        out.append(row)
        i = last + 1
    return out


def put_fix(doc, index, count, text, auto=False):
    """Correct ``count`` words from ``index``; text None takes a correction away. Overlapped ones go."""
    fixes = doc.setdefault("fix", {})
    for key, (n, *_rest) in list(fixes.items()):
        if int(key) < index + count and index < int(key) + n:
            del fixes[key]
    if text is not None:
        fixes[str(index)] = [count, text, bool(auto)]


def custom_words(doc, words, replace):
    """Write names the way the person spells them. ``replace`` is what is heard -> what to write."""
    heard = [norm(w) for w in doc["w"]]
    taken = set()
    for key, (n, *_rest) in (doc.get("fix") or {}).items():
        taken.update(range(int(key), int(key) + n))
    exact = {"".join(norm(p) for p in k.split()): v for k, v in replace.items()}
    exact.update({norm(w): w for w in words if norm(w)})
    near = [(norm(w), w) for w in words if len(norm(w)) >= 5]
    found = 0

    def alike(said):
        return next((w for key, w in near if len(said) >= 5 and abs(len(key) - len(said)) <= 2
                     and difflib.SequenceMatcher(None, key, said).ratio() >= .86), None)
    for i in range(len(heard)):
        for count in (4, 3, 2, 1):
            run = range(i, i + count)
            if run.stop > len(heard) or taken.intersection(run):
                continue
            joined = "".join(heard[i:i + count])
            text = exact.get(joined)
            # Two words are one name only when neither is it alone: "to Knightrider" keeps its "to".
            if text is None and (count == 1 or count == 2 and not any(exact.get(w) or alike(w) for w in heard[i:i + 2])):
                text = alike(joined)
            if text is None:
                continue
            said = " ".join(doc["w"][i:i + count])
            text += re.search(r"[.,!?;:…]*$", said).group()
            if text != said:
                put_fix(doc, i, count, text, auto=True)
                found += 1
            taken.update(run)
            break
    return found


def keep_fixes(old, new):
    """A new run over the same source keeps the person's corrections where the same words were heard."""
    for key, (count, text, auto) in (old.get("fix") or {}).items():
        first = int(key)
        said = [norm(w) for w in old["w"][first:first + count]]
        if auto or not said:
            continue
        near = [i for i, t in enumerate(new["t"]) if abs(t - old["t"][first]) <= 500
                and [norm(w) for w in new["w"][i:i + count]] == said]
        if near:
            put_fix(new, min(near, key=lambda i: abs(new["t"][i] - old["t"][first])), count, text)


def phrases(doc):
    """``[(first, last)]`` word numbers of each phrase: words with no real pause between them."""
    out, first = [], 0
    for i in range(1, len(doc["t"]) + 1):
        if i == len(doc["t"]) or doc["t"][i] - doc["t"][i - 1] - doc["d"][i - 1] >= PHRASE_GAP or re.search(r"[.!?…]$", doc["w"][i - 1]):
            out.append((first, i - 1))
            first = i
    return out


def tighten(doc, wav):
    """Recognizers let the first and last word of a phrase run into the silence around it. Pull those
    edges in to where the sound starts and stops, so a cut lands on the voice."""
    step = RATE // 100
    with wave.open(wav) as sound:
        def levels(word):
            sound.setpos(min(sound.getnframes(), doc["t"][word] * RATE // 1000))
            raw = array("h", sound.readframes(min(doc["d"][word], 5000) * RATE // 1000))
            loud = [sum(abs(v) for v in raw[i:i + step]) / step for i in range(0, len(raw) - step + 1, step)]
            floor = max(30., max(loud, default=0) * .06)
            return [i for i, level in enumerate(loud) if level >= floor]
        for first, last in phrases(doc):
            heard = levels(first)
            if heard:
                cut = max(0, heard[0] * 10 - 20)
                doc["t"][first] += cut
                doc["d"][first] -= cut
            heard = levels(last) if doc["d"][last] <= 5000 else []
            if heard:
                doc["d"][last] = min(doc["d"][last], heard[-1] * 10 + 40)


def pitch(frame):
    """The voice's pitch in one 4 kHz frame, in Hz; None when it is not a voiced sound."""
    mean = sum(frame) / len(frame)
    frame = [v - mean for v in frame]
    if sum(v * v for v in frame) < len(frame) * 150 ** 2:
        return None
    scores = {}
    for lag in range(10, 58):
        a, b = frame[:-lag], frame[lag:]
        power = math.sqrt(sum(v * v for v in a) * sum(v * v for v in b))
        scores[lag] = sum(x * y for x, y in zip(a, b)) / power if power else 0.
    best = max(scores.values())
    if best < .55:
        return None
    # The first peak nearly as good as the best one: a later one is a whole number of periods.
    return 4000. / next(lag for lag, score in scores.items() if score >= .9 * best and score >= scores.get(lag + 1, -1))


def _split(values, count):
    """1-D k-means; returns the centres, low to high."""
    ordered = sorted(values)
    centres = [ordered[int((i + .5) * len(ordered) / count)] for i in range(count)]
    for _round in range(25):
        groups = [[] for _ in centres]
        for value in ordered:
            groups[min(range(count), key=lambda i: abs(value - centres[i]))].append(value)
        moved = [sum(g) / len(g) if g else c for g, c in zip(groups, centres)]
        if moved == centres:
            break
        centres = moved
    return sorted(centres)


def group_speakers(doc, wav, wanted=0):
    """Speaker numbers per word, from the pitch of each phrase. A guess the person can correct:
    ``wanted`` says how many people talk; 0 separates two only when their voices are clearly apart."""
    parts, heights = phrases(doc), []
    with wave.open(wav) as sound:
        for first, last in parts:
            start, end = doc["t"][first] / 1000, (doc["t"][last] + doc["d"][last]) / 1000
            tones = []
            for k in range(16):
                sound.setpos(min(sound.getnframes(), int((start + (end - start) * (k + .5) / 16) * RATE)))
                raw = array("h", sound.readframes(800))
                if len(raw) == 800:
                    tone = pitch([sum(raw[i:i + 4]) / 4 for i in range(0, 800, 4)])
                    if tone:
                        tones.append(tone)
            heights.append(12 * math.log2(sorted(tones)[len(tones) // 2]) if len(tones) >= 3 else None)
    known = [h for h in heights if h is not None]
    count = min(wanted, len(set(known))) if wanted else 1
    if not wanted and len(known) >= 2:
        low, high = _split(known, 2)
        apart = [min(abs(h - low), abs(h - high)) for h in known]
        if high - low >= 4 and high - low >= 4 * sum(apart) / len(apart):
            count = 2
    numbers = [1] * len(doc["w"])
    if count >= 2:
        centres, order, current = _split(known, count), {}, 1
        for (first, last), height in zip(parts, heights):
            if height is not None:
                nearest = min(range(count), key=lambda i: abs(height - centres[i]))
                current = order.setdefault(nearest, len(order) + 1)  # numbered as they first speak
            numbers[first:last + 1] = [current] * (last - first + 1)
    return numbers


def read_sound(path, wav, stop):
    """The first sound track as 16 kHz mono, padded so its time 0 is the source's time 0."""
    argv = [engines.ffmpeg(), "-nostdin", "-hide_banner", "-v", "error", "-y", "-i", str(path), "-map", "0:a:0", "-vn",
            "-af", "aresample=%d:async=1:first_pts=0" % RATE, "-ac", "1", "-c:a", "pcm_s16le", "-t", str(MAX_SECONDS + 1), str(wav)]
    with tempfile.TemporaryFile() as said:
        proc = subprocess.Popen(argv, stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=said, creationflags=_NO_WINDOW)
        try:
            while proc.poll() is None:
                if stop.is_set():
                    raise engines.Stopped()
                stop.wait(.05)
        finally:
            if proc.poll() is None:
                proc.kill()
            proc.wait(5)
        said.seek(0)
        error = said.read(4000).decode("utf-8", "replace")
    if "matches no streams" in error:
        raise ValueError("This file has no sound.")
    if proc.returncode:
        raise ValueError("The sound could not be read from this file.")
    with wave.open(str(wav)) as sound:
        seconds = sound.getnframes() / sound.getframerate()
    if seconds > MAX_SECONDS:
        raise ValueError("Transcripts go up to 6 hours per file.")
    if seconds <= 0:
        raise ValueError("This file has no sound.")
    return seconds


def build(api, core, actions) -> dict:
    jobs, guard = {}, threading.Lock()

    def scope():
        now = core.data.scope()
        return now.get("kind"), now.get("spaceId") or now.get("teamId")

    def media_of(project_id, media_id):
        pid, mid = core.safe_id(project_id), core.safe_id(media_id)
        project = core.get_project(pid)
        if not project:
            raise ValueError("Open a project first.")
        row = next((m for m in project["video"]["media"] if m.get("id") == mid), None)
        if row is None:
            raise ValueError("That file is not in this project.")
        return pid, mid, row

    def load(pid, mid):
        return core.data.get("transcript." + pid + "." + mid)

    def save(pid, mid, doc):
        if core.data.scope().get("readOnly"):
            raise PermissionError("This project can only be read here.")
        if len(json.dumps(doc, ensure_ascii=False).encode("utf-8")) > MAX_DOC:
            raise ValueError("This transcript is too long to keep. Split the file first.")
        core.data.put("transcript." + pid + "." + mid, doc)
        core.emit("imk_transcript_changed", dict(project_id=pid, media_id=mid))

    def need(pid, mid):
        doc = load(pid, mid)
        if not doc:
            raise ValueError("This file has no transcript yet. Run imk_transcribe first.")
        return doc

    def glossary(pid):
        kept = core.data.get("speechwords." + pid) or {}
        return dict(words=list(kept.get("words") or []), replace=dict(kept.get("replace") or {}))

    def safely(fn):
        try:
            return fn()
        except Exception as exc:
            return core._error(exc)

    def summary(doc, row):
        counts = {}
        for number in doc.get("s") or []:
            counts[number] = counts.get(number, 0) + 1
        known = [c for c in doc["c"] if c >= 0]
        return dict(words=len(doc["w"]), seconds=doc["seconds"], language=doc.get("language", ""), engine=doc["engine"], times=doc["times"],
                    confidence=round(sum(known) / len(known)) if known else None, corrections=len(doc.get("fix") or {}),
                    speakers=[dict(id=n, name=(doc.get("names") or {}).get(str(n)) or "Speaker " + str(n), words=c) for n, c in sorted(counts.items())],
                    stale=doc.get("asset_ref") != row.get("asset_ref"))

    def open_source(row, folder, stop):
        asset = core.data.get("asset." + str(row.get("asset_ref") or ""))
        if not isinstance(asset, dict):
            raise ValueError("The original file is missing.")
        if asset.get("storage") == "linked":
            return resolve_linked_source(core.data, asset, wait=True)
        path = Path(folder) / "source.bin"
        with path.open("wb") as out:
            for chunk in sorted(asset.get("chunks") or [], key=lambda c: c.get("index", 0)):
                if stop.is_set():
                    raise engines.Stopped()
                raw = core.data.get_file(chunk["path"])
                if not isinstance(raw, bytes) or len(raw) != chunk["size"]:
                    raise ValueError("The original file is not complete on this PC yet.")
                out.write(raw)
        return path

    def work(job, pid, mid, row, engine, language, model, speakers):
        stop, place = job["stop"], scope()
        try:
            while not _ONE.acquire(timeout=.2):
                if stop.is_set():
                    raise engines.Stopped()
            try:
                job["state"] = "running"
                with tempfile.TemporaryDirectory(prefix="imk-speech-", ignore_cleanup_errors=True) as folder:
                    wav = str(Path(folder) / "sound.wav")
                    seconds = read_sound(open_source(row, folder, stop), wav, stop)
                    said, info = [], dict(language=language)

                    def on_row(found):
                        if found.get("language"):
                            info["language"] = str(found["language"])
                        if found.get("words"):
                            said.extend(found["words"])
                            job["progress"] = min(95, int(95 * float(said[-1][1]) / seconds))

                    words = glossary(pid)
                    engines.recognize(engine, wav, seconds, on_row, stop, language=language, words=words["words"], model=model)
                    doc = dict(columns(said, seconds), version=1, asset_ref=row.get("asset_ref"), seconds=round(seconds, 3), engine=engine,
                               language=info["language"], times="estimated" if engine == "openai" else "measured", made=int(time.time() * 1000))
                    if engine != "openai":
                        tighten(doc, wav)
                    doc["s"] = group_speakers(doc, wav, speakers) if doc["w"] else []
                if stop.is_set():
                    raise engines.Stopped()
                with core._lock(pid):
                    if scope() != place:
                        raise ValueError("The project's storage changed while listening. Start again.")
                    media_of(pid, mid)  # still in the project
                    old = load(pid, mid)
                    if old and old.get("asset_ref") == doc["asset_ref"]:
                        keep_fixes(old, doc)
                    custom_words(doc, **glossary(pid))
                    save(pid, mid, doc)
                job.update(state="done", progress=100)
            finally:
                _ONE.release()
        except engines.Stopped:
            job["state"] = "stopped"
        except Exception as exc:
            job.update(state="failed", error=str(exc)[:300] or "The speech could not be read.")
        finally:
            job["ended"].set()

    def status(pid, mid, row):
        with guard:
            job = jobs.get((scope(), pid, mid))
        if job and job["state"] in ("waiting", "running"):
            return dict(ok=True, state=job["state"], progress=job["progress"], engine=job["engine"])
        if job and job["state"] == "failed":
            return dict(ok=False, code="transcribe_failed", state="failed", error=job["error"])
        doc = load(pid, mid)
        if job and job["state"] == "stopped" and not doc:
            return dict(ok=True, state="stopped")
        return dict(ok=True, state="done", item=summary(doc, row)) if doc else dict(ok=True, state="none")

    def imk_speech_engines():
        """The speech recognizers that can run now, local ones first. Local ones keep the sound on this
        PC. One with needs_approval sends sound to a paid service: only use it after the person agreed."""
        def run():
            rows = engines.listing()
            return dict(ok=True, engines=rows, default=next((r["id"] for r in rows if r["local"]), ""))
        return safely(run)

    def imk_transcribe(project_id="", media_id="", engine="", language="", speakers=0, model="", again=False, approve=False, wait=20.0):
        """Write down every word said in a video or sound of the project, with its time in the source file,
        how sure it is, and who says it. Runs on this PC; engine (id from imk_speech_engines) picks another
        recognizer, and a paid one answers needs_confirm until approve=true, which needs the person's yes.
        language like "en" or "bg" (empty: found by itself), speakers = how many people talk (0: guess).
        A file that has a transcript keeps it unless again=true. Answers after wait seconds at the latest;
        while state is "running", ask imk_transcribe_status. Read the words with imk_transcript_get."""
        def run():
            pid, mid, row = media_of(project_id, media_id)
            if row.get("kind") not in ("video", "audio"):
                raise ValueError("Only videos and sounds can be transcribed.")
            lang = str(language or "").strip()
            if lang and not re.fullmatch(r"[A-Za-z]{2,3}(-[A-Za-z0-9]{2,8})*", lang):
                raise ValueError("Give the language as a code like en or bg.")
            count = int(speakers or 0)
            if not 0 <= count <= 8:
                raise ValueError("speakers goes from 0 (guess) to 8.")
            if core.data.scope().get("readOnly"):
                raise PermissionError("This project can only be read here.")
            now, doc = status(pid, mid, row), load(pid, mid)
            busy = now.get("state") in ("waiting", "running")
            if not busy and doc and not again and doc.get("asset_ref") == row.get("asset_ref"):
                return dict(ok=True, state="done", item=summary(doc, row), kept=True)
            if not busy:
                rows = engines.listing()
                pick = next((r for r in rows if (r["id"] == engine if engine else r["local"])), None)
                if pick is None:
                    other = [r["label"] for r in rows if not r["local"]]
                    return dict(ok=False, code="engine_unavailable", engines=rows,
                                error=("That recognizer can't run on this PC." if engine else "No speech recognizer is ready on this PC.")
                                + (" " + ", ".join(other) + " can do it if the person agrees to send the sound." if other else
                                   " Add a speech language in Windows, or install faster-whisper with a model."))
                if not pick["local"] and approve is not True:
                    seconds = float(row.get("duration") or 0)
                    return dict(ok=False, needs_confirm=True, code="approval_required", engine=pick["id"], sends_seconds=round(seconds, 1),
                                error="This sends up to " + clock(seconds * 1000) + " of sound to " + pick["label"]
                                + " and is billed to the saved key. Ask the person, then call again with approve=true.")
                job = dict(state="waiting", progress=0, error="", engine=pick["id"], stop=threading.Event(), ended=threading.Event())
                with guard:
                    running = jobs.get((scope(), pid, mid))
                    if running and running["state"] in ("waiting", "running"):
                        job = None
                    else:
                        jobs[(scope(), pid, mid)] = job
                if job:
                    threading.Thread(target=work, name="imk-speech", daemon=True,
                                     args=(job, pid, mid, row, pick["id"], lang, str(model or ""), count)).start()
            with guard:
                job = jobs[(scope(), pid, mid)]
            job["ended"].wait(min(120., max(0., float(wait or 0))))
            return status(pid, mid, row)
        return safely(run)

    def imk_transcribe_status(project_id="", media_id=""):
        """How far the transcript of a file is: none, waiting, running (progress in percent), done,
        stopped or failed. Done also says how many words, which language and who speaks."""
        return safely(lambda: status(*media_of(project_id, media_id)))

    def imk_transcribe_stop(project_id="", media_id=""):
        """Stop writing down a file. A transcript it already had stays."""
        def run():
            pid, mid, _row = media_of(project_id, media_id)
            with guard:
                job = jobs.get((scope(), pid, mid))
            if not job or job["ended"].is_set():
                return dict(ok=True, stopped=False)
            job["stop"].set()
            job["ended"].wait(10)
            return dict(ok=True, stopped=job["state"] == "stopped")
        return safely(run)

    def imk_transcript_get(project_id="", media_id="", start=0.0, end=0.0, offset=0, limit=500):
        """The words of a file with start and end in seconds of the source, confidence in percent and
        speaker. A corrected word also has heard (what the recognizer wrote). start and end pick a part;
        offset and limit page through it (next_offset says where to go on)."""
        def run():
            pid, mid, row = media_of(project_id, media_id)
            doc = need(pid, mid)
            words = [w for w in rows_of(doc) if w["end"] >= float(start or 0) and (not end or w["start"] < float(end))]
            first, size = max(0, int(offset or 0)), min(5000, max(1, int(limit or 500)))
            page = words[first:first + size]
            return dict(ok=True, item=summary(doc, row), words=page, text=" ".join(w["text"] for w in page if w["text"]), total=len(words),
                        next_offset=first + size if first + size < len(words) else None)
        return safely(run)

    def imk_transcript_search(project_id="", query="", media_id="", limit=50):
        """Find where words are said, in one file or in every transcript of the project. Each match has the
        file, start and end in seconds of the source, a clock time to jump to, how sure it is and the
        words around it. Finds a word by its corrected spelling and by what was heard."""
        def run():
            ask = [norm(p) for p in str(query or "").split() if norm(p)]
            if not ask:
                raise ValueError("Write the words to look for.")
            pid = core.safe_id(project_id)
            project = core.get_project(pid)
            if not project:
                raise ValueError("Open a project first.")
            size, found = min(500, max(1, int(limit or 50))), []
            total = 0
            for row in project["video"]["media"]:
                doc = load(pid, row["id"]) if media_id in ("", row["id"]) else None
                if not doc:
                    continue
                words = rows_of(doc)
                hits = {}
                for field in ("text", "heard"):
                    parts = [(norm(p), i) for i, w in enumerate(words) for p in str(w.get(field, w["text"])).split() if norm(p)]
                    for k in range(len(parts) - len(ask) + 1):
                        if all(parts[k + j][0] == a for j, a in enumerate(ask[:-1])) and parts[k + len(ask) - 1][0].startswith(ask[-1]):
                            hits.setdefault(parts[k][1], parts[k + len(ask) - 1][1])
                for first, last in sorted(hits.items()):
                    total += 1
                    if len(found) >= size:
                        continue
                    run_ = words[first:last + 1]
                    known = [w["confidence"] for w in run_ if w["confidence"] is not None]
                    found.append(dict(media_id=row["id"], name=row.get("name", ""), index=run_[0]["index"], start=run_[0]["start"], end=run_[-1]["end"],
                                      at=clock(round(run_[0]["start"] * 1000)), confidence=round(sum(known) / len(known)) if known else None,
                                      speaker=run_[0].get("speaker", ""), text=" ".join(w["text"] for w in run_),
                                      around=" ".join(w["text"] for w in words[max(0, first - 5):last + 6]), stale=doc.get("asset_ref") != row.get("asset_ref")))
            return dict(ok=True, matches=found, total=total)
        return safely(run)

    def imk_transcript_correct(project_id="", media_id="", index=-1, text="", count=1, restore=False):
        """Correct how words are written: index is the word's number from imk_transcript_get, count how many
        words the new text stands for. What was heard and every time stay, so no footage is cut.
        restore=true brings back what was heard."""
        def run():
            pid, mid, row = media_of(project_id, media_id)
            first, many = int(index), int(count or 1)
            written = " ".join(str(text or "").split())
            if not restore and not written:
                raise ValueError("Write the corrected text, or use restore to bring back what was heard.")
            if len(written) > 200:
                raise ValueError("Keep a correction under 200 characters.")
            with core._lock(pid):
                doc = need(pid, mid)
                if first < 0 or not 1 <= many <= 50 or first + many > len(doc["w"]):
                    raise ValueError("That word is not in the transcript.")
                put_fix(doc, first, many, None if restore or written == " ".join(doc["w"][first:first + many]) else written)
                save(pid, mid, doc)
            return dict(ok=True, word=next(w for w in rows_of(doc) if w["index"] <= first < w["index"] + w["count"]), item=summary(doc, row))
        return safely(run)

    def imk_transcript_speaker(project_id="", media_id="", speaker=0, name="", index=-1, count=0):
        """Name a speaker (speaker number plus name), or say who speaks: with index and count those words
        go to speaker. Speakers are guessed from how high each voice is, so check them."""
        def run():
            pid, mid, row = media_of(project_id, media_id)
            number, label = int(speaker or 0), " ".join(str(name or "").split())[:60]
            first, many = int(index), int(count or 0)
            if not 1 <= number <= 99:
                raise ValueError("Give the speaker's number.")
            if not label and many < 1:
                raise ValueError("Give a name, or the words this speaker says.")
            with core._lock(pid):
                doc = need(pid, mid)
                if many > 0:
                    if first < 0 or first + many > len(doc["w"]):
                        raise ValueError("Those words are not in the transcript.")
                    doc["s"][first:first + many] = [number] * many
                elif number not in doc["s"]:
                    raise ValueError("That speaker is not in the transcript.")
                if label:
                    doc.setdefault("names", {})[str(number)] = label
                save(pid, mid, doc)
            return dict(ok=True, item=summary(doc, row))
        return safely(run)

    def imk_speech_words(project_id="", words=None, replace=None):
        """The project's own words: names and codes the recognizer should know (words, a list), and what to
        write for something it hears wrong (replace, like {"night rider": "Knightrider"}). A list given
        here takes the place of the old one and is used on every transcript, also the ones already made.
        Give neither to read them."""
        def run():
            pid = core.safe_id(project_id)
            project = core.get_project(pid)
            if not project:
                raise ValueError("Open a project first.")
            with core._lock(pid):
                kept = glossary(pid)
                if words is None and replace is None:
                    return dict(ok=True, item=kept, changed=0)
                if core.data.scope().get("readOnly"):
                    raise PermissionError("This project can only be read here.")
                if words is not None:
                    if not isinstance(words, list) or len(words) > 500 or any(not isinstance(w, str) or len(w) > 80 for w in words):
                        raise ValueError("words is a list of up to 500 short texts.")
                    kept["words"] = list(dict.fromkeys(" ".join(w.split()) for w in words if norm(w)))
                if replace is not None:
                    if not isinstance(replace, dict) or len(replace) > 500 or any(not isinstance(v, str) or len(k) > 80 or len(v) > 80 for k, v in replace.items()):
                        raise ValueError("replace maps what is heard to what to write, up to 500 of them.")
                    kept["replace"] = {k: " ".join(v.split()) for k, v in replace.items() if norm(k) and v.strip()}
                core.data.put("speechwords." + pid, kept)
                changed = 0
                for row in project["video"]["media"]:
                    doc = load(pid, row["id"])
                    if not doc:
                        continue
                    before = json.dumps(doc.get("fix") or {}, sort_keys=True)
                    doc["fix"] = {k: v for k, v in (doc.get("fix") or {}).items() if not v[2]}
                    custom_words(doc, **kept)
                    if json.dumps(doc["fix"], sort_keys=True) != before:
                        save(pid, row["id"], doc)
                        changed += 1
            return dict(ok=True, item=kept, changed=changed)
        return safely(run)

    return dict(imk_speech_engines=imk_speech_engines, imk_transcribe=imk_transcribe, imk_transcribe_status=imk_transcribe_status,
                imk_transcribe_stop=imk_transcribe_stop, imk_transcript_get=imk_transcript_get, imk_transcript_search=imk_transcript_search,
                imk_transcript_correct=imk_transcript_correct, imk_transcript_speaker=imk_transcript_speaker, imk_speech_words=imk_speech_words)
