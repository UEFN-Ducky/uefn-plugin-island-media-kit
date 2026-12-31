---
description: "Island Media Kit one voice: keep the same speaker in every line of a film and in every next film, for free on this PC (Kyutai Pocket TTS and a measured likeness), choose a model voice, say names and letters right, cut and level the lines, check words without ears"
metadata:
  order: 38
  label: "One voice for every line and every film"
  default_enabled: false
  load_condition: "Same voice in every video, consistent narrator, voice changes between lines, voice-over sounds like different people, free voice-over, text to speech on this PC, Pocket TTS, codex_sound speech, name pronounced wrong, letters read wrong"
---

# One voice

`codex_sound` with `speech` gives a slightly different person in every take: there is no voice number to
ask for. Two takes measured 0.49 to 0.78 alike; inside one take it is about 0.8, and 1 is the same
recording. A whole minute in one take came back garbled or with lines missing, twice out of two.

What works: **one short good take is the model, and a voice model on this PC speaks every line from it.**
Keep that file and the next film has the same narrator.

Quick ways that also stay the same: a Windows or plugin voice of `imk_voices()` with
`imk_voiceover_generate` always sounds alike, only less natural.

## 1. The model voice, once

1. `codex_sound(prompt="Warm, calm American man (or woman), thirties, close dry studio recording, no music",
   speech="<30 to 50 words, two or three sentences>", seconds=20, name="voice-model")`. Make three.
2. The person listens and picks one. You cannot hear it: never say how it sounds.
3. Keep it as `model-voice.wav` with the person's other brand files, and look for it first next time
   (`ducky_find("model voice")`).

Only a voice that is nobody's, or whose owner said yes to exactly this. Never a known person, an actor or
a voice from a video.

## 2. Speak every line

Everything runs in the chat's sandbox, on the processor, without a key. Once:
`sandbox_setup` for Python, then `pip install sherpa-onnx numpy`, and with `sandbox_fetch` from
`github.com/k2-fsa/sherpa-onnx/releases/download/`:
`tts-models/sherpa-onnx-pocket-tts-2026-01-26.tar.bz2` (unpack it) and
`speaker-recongition-models/wespeaker_en_voxceleb_resnet34_LM.onnx` (the tag is spelled that way).

Beside them `model-voice.wav` (16 bit) and `lines.json`: `{"a1": "First line.", "a2": "Second line."}`.
This script (tested December 31, 2026) says every line four times and measures how near it is to the model:

```python
import json, wave
from pathlib import Path
import numpy as np, sherpa_onnx as so

HERE = Path(__file__).resolve().parent
M = next(HERE.rglob("lm_flow*.onnx")).parent
f = lambda name: str(sorted(M.glob(name))[0])
tts = so.OfflineTts(so.OfflineTtsConfig(model=so.OfflineTtsModelConfig(num_threads=6, pocket=so.OfflineTtsPocketModelConfig(
    lm_flow=f("lm_flow*.onnx"), lm_main=f("lm_main*.onnx"), encoder=f("encoder*.onnx"), decoder=f("decoder*.onnx"),
    text_conditioner=f("text_conditioner*.onnx"), vocab_json=f("vocab.json"), token_scores_json=f("token_scores.json")))))
ears = so.SpeakerEmbeddingExtractor(so.SpeakerEmbeddingExtractorConfig(model=str(next(HERE.rglob("wespeaker*.onnx")))))


def who(x, rate):
    n = int(len(x) * 16000 / rate)
    s = ears.create_stream()
    s.accept_waveform(16000, np.interp(np.arange(n) * rate / 16000, np.arange(len(x)), x).astype(np.float32))
    s.input_finished()
    v = np.array(ears.compute(s))
    return v / np.linalg.norm(v)


with wave.open(str(HERE / "model-voice.wav")) as w:
    rate = w.getframerate()
    ref = np.frombuffer(w.readframes(w.getnframes()), np.int16).reshape(-1, w.getnchannels()).mean(1).astype(np.float32) / 32768
man, out = who(ref, rate), HERE / "voice"
out.mkdir(exist_ok=True)
for key, text in json.loads((HERE / "lines.json").read_text("utf-8")).items():
    for n in range(4):
        g = so.GenerationConfig()
        g.reference_audio, g.reference_sample_rate, g.num_steps = ref, rate, 8
        g.extra = {"seed": str(100 + n), "temperature": "0.7", "max_reference_audio_len": "20"}
        a = tts.generate(text, g)
        x = np.array(a.samples, np.float32)
        with wave.open(str(out / f"{key}-{n}.wav"), "wb") as w:
            w.setnchannels(1), w.setsampwidth(2), w.setframerate(a.sample_rate)
            w.writeframes((x.clip(-1, 1) * 32767).astype(np.int16).tobytes())
        print(key, n, "seconds", round(len(x) / a.sample_rate, 2), "likeness", round(float(who(x, a.sample_rate) @ man), 2), flush=True)
```

Start it with `sandbox_launch(program="<venv>/Scripts/python.exe", args=["voice.py"], memory_mb=5000)`
(`bin/python` on Mac and Linux): a normal sandbox terminal stops at 1 GB and says MemoryError. 76 tries
took about 40 seconds. The values of `g.extra` are text, also the numbers.

## 3. Pick, level, place

- **Words first.** Join the tries in one file with a second between them, link it, `imk_transcribe`, and
  keep only tries in which every word is right. A line where none is: other seeds, or other words.
- **Then the voice.** Of those the nearest one. A line of 2 to 3 s measures 0.55 to 0.7 against the model;
  under one second the number means nothing, so say "Thank you." together with its neighbour.
- **Even out:** the same loudness for every line, pace within 10 % (`atempo`), pitch within 3 %. More than
  that is heard.
- 0.35 to 0.7 s between sentences, 1 to 2 s before a new thought.
- One clip per sentence on the voice lane, on the dialogue bus (`mixer`).

Measured over whole films: 17 separate takes 0.67 alike, weakest spot 0.41; one model voice 0.75 and 0.65.

## 4. Say it right

- Letters: "U E F N" with spaces, inside a longer line. Before a name a comma: "U E F N, Ducky", else it
  becomes "UEF and Ducky".
- ChatGPT's voice reads "UEFN" as "U-T-F-N": "U, E, F, N" with commas in a longer line.
- Numbers as words: "twenty twenty-six".
- Believe the transcript. If it writes another letter or word, the line says something else. It may spell a
  name its own way (`imk_speech_words` teaches it), but a wrong sound is a wrong sound.
- Under 85 % confidence for a whole take means a bad take.

## 5. Say where it comes from

Pocket TTS by Kyutai is CC BY 4.0: put "Voice: Kyutai Pocket TTS (CC BY 4.0)" in the description of the
video. Where a site asks, say that the voice is made with AI.
