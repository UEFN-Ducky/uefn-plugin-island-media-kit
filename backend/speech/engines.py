"""Speech recognizers: two that stay on this PC, and OpenAI, which only runs when asked for by name.

Each local recognizer is a hidden child process that prints one JSON row per phrase:
``{"words": [[start, end, text, confidence], ...]}`` in seconds of the WAV it was given.
Nothing here downloads a model.

``whisper``  faster-whisper in a Python on this PC, with a model already on disk.
``windows``  the Windows Speech recognizer (Windows' own, one language per installed pack).
``openai``   Ducky's saved OpenAI key. It returns words without times, so each stretch of speech is
             sent on its own and its words are spread over it (times are marked as estimated).
"""
from __future__ import annotations
import base64
import io
import json
import os
import re
import shutil
import subprocess
import sys
import threading
import time
import wave
from pathlib import Path

from ..render.runtime import _helper, _NO_WINDOW

# Best first. ".en" models only know English.
MODELS = ("large-v3-turbo", "large-v3", "large-v2", "distil-large-v3", "medium", "medium.en", "small", "small.en",
          "base", "base.en", "tiny", "tiny.en")
SPAN = 20.  # longest stretch of speech sent to a provider at once, in seconds

_WHISPER = r"""
import json, sys
sys.stdin.reconfigure(encoding="utf-8")
sys.stdout.reconfigure(encoding="utf-8")
ask = json.loads(sys.stdin.read())
import ctranslate2
from faster_whisper import WhisperModel
sent = 0
def run(device, kind):
    global sent
    model = WhisperModel(ask["model"], device=device, compute_type=kind, local_files_only=True)
    rows, info = model.transcribe(ask["wav"], language=ask["language"] or None, word_timestamps=True, vad_filter=True,
                                  hotwords=", ".join(ask["words"]) or None, condition_on_previous_text=False)
    print(json.dumps({"language": info.language}), flush=True)
    for row in rows:
        words = [[w.start, w.end, w.word.strip(), w.probability] for w in row.words or []]
        print(json.dumps({"words": words}, ensure_ascii=False), flush=True)
        sent += 1
card = ctranslate2.get_cuda_device_count() > 0
try:
    run("cuda" if card else "cpu", "default" if card else "int8")
except Exception:
    if sent or not card:
        raise
    run("cpu", "int8")
"""

_WINDOWS = r"""
$ErrorActionPreference = 'Stop'
$ProgressPreference = 'SilentlyContinue'
$engine = $null
try {
  $utf8 = New-Object System.Text.UTF8Encoding $false
  [Console]::InputEncoding = $utf8
  [Console]::OutputEncoding = $utf8
  Add-Type -AssemblyName System.Speech
  $ask = [Console]::In.ReadToEnd() | ConvertFrom-Json
  $all = @([System.Speech.Recognition.SpeechRecognitionEngine]::InstalledRecognizers())
  if (-not $ask.wav) {
    @{ languages = @($all | ForEach-Object { $_.Culture.Name }) } | ConvertTo-Json -Compress
    exit 0
  }
  $pick = $all | Where-Object { -not $ask.language -or $_.Culture.Name -like ($ask.language + '*') } | Select-Object -First 1
  if (-not $pick) { throw 'No Windows recognizer for that language.' }
  $engine = New-Object System.Speech.Recognition.SpeechRecognitionEngine $pick
  @{ language = $pick.Culture.Name } | ConvertTo-Json -Compress
  $engine.LoadGrammar((New-Object System.Speech.Recognition.DictationGrammar))
  $engine.SetInputToWaveFile($ask.wav)
  # One continuous run: phrase by phrase, every phrase after the first says it starts at 0.
  Register-ObjectEvent $engine SpeechRecognized -SourceIdentifier said | Out-Null
  Register-ObjectEvent $engine RecognizeCompleted -SourceIdentifier done | Out-Null
  $engine.RecognizeAsync([System.Speech.Recognition.RecognizeMode]::Multiple)
  $going = $true
  while ($going) {
    foreach ($event_ in @(Wait-Event)) {
      Remove-Event -EventIdentifier $event_.EventIdentifier
      if ($event_.SourceIdentifier -eq 'done') {
        if ($event_.SourceEventArgs.Error) { throw $event_.SourceEventArgs.Error }
        $going = $false
        continue
      }
      $said = $event_.SourceEventArgs.Result
      $words = @()
      foreach ($word in $said.Words) {
        $piece = $said.GetAudioForWordRange($word, $word)
        $from = $said.Audio.AudioPosition.TotalSeconds + $piece.AudioPosition.TotalSeconds  # a word counts from its phrase
        $words += ,@($from, ($from + $piece.Duration.TotalSeconds), $word.Text, $word.Confidence)
      }
      @{ words = $words } | ConvertTo-Json -Compress -Depth 4
    }
  }
} catch {
  [Console]::Error.WriteLine($_.Exception.Message)
  exit 1
} finally { if ($engine) { $engine.Dispose() } }
"""


class Stopped(Exception):
    """The person stopped the transcription."""


def ffmpeg():
    try:
        pair = _helper()[0]()
    except Exception:
        pair = None
    if not pair:
        raise ValueError("Ducky's FFmpeg is not installed, so the sound can't be read.")
    return str(pair[0])


def child(argv, ask, on_row, stop, timeout, cwd=None):
    """Run a hidden process: ``ask`` goes in as JSON, every JSON line that comes out goes to ``on_row``."""
    env = {k: v for k, v in os.environ.items() if k not in ("PYTHONHOME", "PYTHONPATH")}
    proc = subprocess.Popen(argv, stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.PIPE,
                            creationflags=_NO_WINDOW, cwd=cwd, env=env)
    faults, errors = [], []

    def read():
        try:
            for line in proc.stdout:
                line = line.decode("utf-8", "replace").strip()
                if line.startswith("{"):
                    on_row(json.loads(line))
        except Exception as exc:
            faults.append(exc)
            proc.kill()

    def grumble():
        for line in proc.stderr:
            errors.append(line.decode("utf-8", "replace").strip())
            del errors[:-20]

    readers = [threading.Thread(target=fn, daemon=True) for fn in (read, grumble)]
    try:
        for reader in readers:
            reader.start()
        try:
            proc.stdin.write(json.dumps(ask, ensure_ascii=False).encode("utf-8"))
            proc.stdin.close()
        except OSError:
            pass  # it ended early; its exit code says why
        deadline = time.monotonic() + timeout
        while proc.poll() is None:
            if stop.is_set():
                raise Stopped()
            if time.monotonic() > deadline:
                raise ValueError("The recognizer took too long.")
            stop.wait(.05)
        for reader in readers:
            reader.join(10)
        if faults:
            raise faults[0]
        if proc.returncode:
            raise ValueError("The recognizer stopped: " + (next((e for e in reversed(errors) if e), "") or "no reason given")[:300])
    finally:
        if proc.poll() is None:
            proc.kill()
        proc.wait(5)
        for reader in readers:
            reader.join(3)
        for stream in (proc.stdout, proc.stderr):
            stream.close()


def _pythons():
    found = [sys.executable] if re.match(r"python", Path(sys.executable or "").name, re.I) else []
    for name in ("py", "python3", "python"):
        path = shutil.which(name)
        # The WindowsApps names are the Store's placeholders.
        if path and "windowsapps" not in path.lower():
            found.append(path)
    return list(dict.fromkeys(found))


_PYTHON = {}  # interpreter -> whether it has faster-whisper


def whisper_python():
    for path in _pythons():
        if path not in _PYTHON:
            try:
                out = subprocess.run([path, "-c", "import importlib.util as u;print(bool(u.find_spec('faster_whisper')))"],
                                     capture_output=True, text=True, timeout=20, creationflags=_NO_WINDOW, cwd=str(Path(path).parent),
                                     env={k: v for k, v in os.environ.items() if k not in ("PYTHONHOME", "PYTHONPATH")})
                _PYTHON[path] = out.stdout.strip() == "True"
            except (OSError, subprocess.TimeoutExpired):
                _PYTHON[path] = False
        if _PYTHON[path]:
            return path
    return ""


def whisper_models():
    """Models already on this PC: ``{name: folder}``, best first."""
    hub = os.environ.get("HF_HUB_CACHE") or os.environ.get("HUGGINGFACE_HUB_CACHE")
    hub = Path(hub) if hub else Path(os.environ.get("HF_HOME") or Path.home() / ".cache" / "huggingface") / "hub"
    found = {}
    try:
        for folder in hub.glob("models--*faster*whisper*"):
            name = re.split(r"faster-(?:whisper-)?", folder.name, maxsplit=1)[-1].replace("whisper-", "")
            ready = [p.parent for p in folder.glob("snapshots/*/model.bin")]
            if ready:
                found.setdefault(name, str(ready[-1]))
    except OSError:
        pass
    order = {name: i for i, name in enumerate(MODELS)}
    return dict(sorted(found.items(), key=lambda row: order.get(row[0], len(order))))


_WINDOWS_LANGUAGES = []


def windows_languages():
    if sys.platform != "win32":
        return []
    if not _WINDOWS_LANGUAGES:
        rows = []
        try:
            child(_powershell(), {}, rows.append, threading.Event(), 30)
        except Exception:
            return []
        said = (rows[0] if rows else {}).get("languages") or []
        _WINDOWS_LANGUAGES.extend([said] if isinstance(said, str) else said)
    return list(_WINDOWS_LANGUAGES)


def _powershell():
    code = base64.b64encode(_WINDOWS.encode("utf-16-le")).decode("ascii")
    return ["powershell.exe", "-NoLogo", "-NoProfile", "-NonInteractive", "-EncodedCommand", code]


def openai_ready():
    try:
        from backend.agent.providers import gateway_providers
        from backend.agent.secrets import get_key
        return "openai" in gateway_providers() and bool((get_key("openai") or "").strip())
    except Exception:
        return False


def listing():
    """Every recognizer that can run now, the local ones first."""
    rows = []
    models = whisper_models()
    if models and whisper_python():
        rows.append(dict(id="whisper", label="Whisper on this PC", local=True, times="measured", models=list(models), languages=[]))
    languages = windows_languages()
    if languages:
        rows.append(dict(id="windows", label="Windows Speech", local=True, times="measured", models=[], languages=languages))
    if openai_ready():
        rows.append(dict(id="openai", label="OpenAI", local=False, times="estimated", models=[], languages=[], needs_approval=True))
    return rows


def speech_spans(wav, seconds, stop):
    """Stretches with sound in them, ``[(start, end)]``, none longer than SPAN."""
    proc = subprocess.run([ffmpeg(), "-nostdin", "-hide_banner", "-i", wav, "-af", "silencedetect=n=-38dB:d=0.35", "-f", "null", "-"],
                          capture_output=True, text=True, errors="replace", timeout=600, creationflags=_NO_WINDOW)
    if stop.is_set():
        raise Stopped()
    spans, at = [], 0.
    for kind, value in re.findall(r"silence_(start|end): (-?[\d.]+)", proc.stderr or ""):
        value = min(seconds, max(0., float(value)))
        if kind == "start":
            if value - at > .1:
                spans.append((at, value))
            at = seconds
        else:
            at = value
    if seconds - at > .1:
        spans.append((at, seconds))
    out = []
    for start, end in spans:
        parts = max(1, int(-(-(end - start) // SPAN)))
        step = (end - start) / parts
        out += [(start + i * step, start + (i + 1) * step) for i in range(parts)]
    return out


def spread(text, start, end):
    """Give words without times a share of ``start..end`` by their length."""
    words = str(text or "").split()
    total = sum(len(w) + 1 for w in words)
    rows, at = [], start
    for word in words:
        until = at + (end - start) * (len(word) + 1) / total
        rows.append([at, until, word, None])
        at = until
    return rows


def _openai_call(raw):
    try:
        from backend.plugin_api import transcribe_audio
    except ImportError:
        from backend.voice.transcription import transcribe_audio
    return transcribe_audio(base64.b64encode(raw).decode("ascii"), "audio/wav")


def _openai(wav, spans, on_row, stop):
    with wave.open(wav) as sound:
        rate = sound.getframerate()
        for start, end in spans:
            if stop.is_set():
                raise Stopped()
            sound.setpos(min(sound.getnframes(), int(start * rate)))
            part = io.BytesIO()
            with wave.open(part, "wb") as out:
                out.setnchannels(1)
                out.setsampwidth(2)
                out.setframerate(rate)
                out.writeframes(sound.readframes(int((end - start) * rate)))
            made = _openai_call(part.getvalue())
            if made.get("ok"):
                on_row(dict(words=spread(made.get("text"), start, end)))
            elif "empty transcript" not in str(made.get("error") or "").lower():
                raise ValueError(str(made.get("error") or "OpenAI could not transcribe this.")[:300])


def recognize(engine, wav, seconds, on_row, stop, language="", words=(), model=""):
    """Run one recognizer over a 16 kHz mono WAV. ``on_row`` gets its rows as they come."""
    timeout = max(600., seconds * 8)
    if engine == "whisper":
        models = whisper_models()
        name = model or next((m for m in models if not (m.endswith(".en") and language and not language.lower().startswith("en"))), "")
        if name not in models:
            raise ValueError("That Whisper model is not on this PC. It has: " + (", ".join(models) or "none") + ".")
        ask = dict(wav=wav, model=models[name], language=language.split("-")[0].lower(), words=list(words)[:200])
        child([whisper_python(), "-c", _WHISPER], ask, on_row, stop, timeout, cwd=str(Path(wav).parent))
    elif engine == "windows":
        child(_powershell(), dict(wav=wav, language=language), on_row, stop, timeout)
    elif engine == "openai":
        _openai(wav, speech_spans(wav, seconds, stop), on_row, stop)
    else:
        raise ValueError("Unknown recognizer " + str(engine) + ".")
