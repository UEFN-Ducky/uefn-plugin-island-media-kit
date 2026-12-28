---
description: "Island Media Kit transcripts: write down every word said in a video with its time, on this PC, find where something is said, correct words, name speakers, teach names"
metadata:
  order: 18
  label: "Transcripts"
  default_enabled: false
  load_condition: "What is said in a recording, transcript, transcribe, find a sentence, speakers, correct misheard names, captions from speech"
---

# Transcripts

1. `imk_speech_engines()`: the recognizers that can run now. Local ones keep the sound on this PC.
2. `imk_speech_words(project_id, words=["Knightrider"], replace={"night rider": "Knightrider"})`:
   island names first. Each list replaces the old one and also fixes transcripts already made.
3. `imk_transcribe(project_id, media_id, language="en", speakers=2)`: answers within `wait` seconds.
   While `state` is `running`, poll `imk_transcribe_status(project_id, media_id)`;
   `imk_transcribe_stop` ends it. A finished one is kept unless `again=true`.
   `needs_confirm` means a paid service would hear the sound: ask the person, then `approve=true`.
4. `imk_transcript_get(project_id, media_id, start, end)`: words with `start`, `end` (seconds of the
   source, not of the video), `confidence` in percent and `speaker`. Page with `next_offset`.
5. `imk_transcript_search(project_id, query="jump now")`: every place it is said, in all transcripts.

- `imk_transcript_correct(project_id, media_id, index, text, count=1)` changes the spelling only; no
  time moves and no footage is cut. `restore=true` brings back what was heard.
- `imk_transcript_speaker(project_id, media_id, speaker=1, name="Tasho")` names one; with `index`
  and `count` it moves words to a speaker. Speakers are guessed from the voice: check them.
- Low confidence and names are what to check against the recording. Never invent a missing word.
- From source to video time: `clip.start + (word.start - clip.in) / clip.speed`.
