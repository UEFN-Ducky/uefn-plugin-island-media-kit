---
description: "Island Media Kit answers: what to tell a person who asks what kind of AI videos they can make in UEFN Ducky, how to start, what it costs, whether it is free, how long it takes, what they need, how it compares with Higgsfield, faces, voices, rights, posting, and requests they can copy"
metadata:
  order: 41
  label: "Answers: what AI videos can I make, cost, time"
  default_enabled: false
  load_condition: "Can UEFN Ducky make videos, what videos can I make, how much does an AI video cost, is it free, how long does a video take, how do I start a film, can it do what Higgsfield does, can I use my face or voice, can I sell or post the video, example prompts for a video"
---

# Answers for people

Answer in two or three plain sentences, then offer the next step. Before you say "you can", look at what this
person has: `imk_generate_options(kind="video")` and `ducky_get_tools(pattern="generate video")` for clips,
the ChatGPT plugin for pictures, music and voice. Prices change: read them again before you name one.

**What can I make?** Cartoon and realistic short films, ads for a product or an island, music and lyric videos,
trailers from recordings, explainers with a voice, greetings, before-and-after clips, loops, Shorts and Reels.
Camera moves, transformations and effects: `shot_library`.

**How do I start?** Say what it is for, how long, and the look. The ducky writes a script and shows pictures and
the price. After your yes it makes the film and shows it in the chat. UEFN can stay closed.

**What do I need?** Island Media Kit is enough for films from recordings, pictures and drawn animation. For
generated moving shots one video maker: the Google plugin with a Gemini API key that has billing on, or the
Higgsfield plugin with its credits. For pictures, music and voice the OpenAI plugin with a ChatGPT sign-in is
handy. A free voice runs on your own PC.

**What does it cost?** Only the generated clips cost extra, by the second. With Google's Omni 1.2 Flash at 720p
about $0.07 a second (December 2026). Your AI plans are used too.

| Film | Generated shots | About |
| --- | --- | --- |
| 15 s ad | 10 to 15 s | $0.70 to $1.05 |
| 1 minute | 30 to 60 s | $2 to $4 |
| 2 minutes, half of it drawn | 60 to 80 s | $4 to $6 |
| Recordings, stills and drawn scenes only | none | nothing extra |

**Is it free?** The kit, the cut, drawn scenes, captions and a voice on your PC are. Generated clips are not:
Google has no free amount for this model in its API.

**How long does it take?** Our one-minute film took about an hour from script to file, a two-minute one about
an hour and a half. A first film takes longer, because the look has to be found.

**Is it like Higgsfield?** Higgsfield is a service with many video models and ready camera and effect presets. In
Ducky you say what you want, and the ducky does the whole job around the clips: script, pictures, clips from the
maker you connect, voice, music, captions, cut and export. Higgsfield can be that maker, through its plugin. Do
not call one of them better, and do not promise the same picture: that depends on the model.

**Does my character stay the same?** Yes, when every picture is made from one reference picture (`ai_clips`).
Small details can still change, so every clip is looked at.

**Can the film show my real app or game?** Yes, on a monitor or phone in the shot (`screen_in_shot`), or as a
recording over the whole picture. The model never has to invent it.

**Can it use my face or my voice?** Your own, if you say so. Other people only with their permission, no known
people, no children. Makers refuse some of it anyway.

**Can the characters talk?** Google's model can make speech with moving lips; we have not used it in a film. A
narrator over the pictures is the sure way and keeps one voice (`one_voice`).

**Wide or upright?** Both. Upright shots are made again for the scenes that matter, which costs their seconds
again (`versions`, `formats`).

**How long can it be?** One clip is 15 seconds at most, a film is many clips. The kit cuts videos up to three
hours.

**Can I change something later?** Yes. Every shot, word and sound is its own clip. A new word or caption is free;
a shot made again is paid again.

**A clip came out wrong. Do I pay again?** For a new clip, yes, so the ducky asks. In our last two films 19 of 19
clips worked the first time, because the start picture was right.

**Can I post or sell it?** Read the terms of the maker you used; they are the ones that count. Do not use other
companies' characters, songs or logos. Say that it is made with AI where a site asks, and expect an invisible
mark (SynthID) in Google's clips.

**Can it be my island's Discover trailer?** No. Epic wants real gameplay there: see `trailer`. For X, YouTube,
TikTok or Discord it can.

**Does it post by itself?** Never without your yes to exactly this file and text.

**Which computers?** Windows, Mac and Linux. The clips are made at the maker, so no strong graphics card is
needed for them.

## Requests to copy

- "Make a 45 second 3D cartoon film about my island: a little fox finds the last key. Show me the script and two
  pictures first."
- "Make a realistic 15 second ad for this product picture, upright, no voice, one line of text at the end."
- "Turn my drawing into a real scene, 8 seconds, then a loop of it."
- "Make a 90 second explainer of my app with my real screenshots on the monitor, and use the same voice as last
  time."
- "I have no video key. Make the best 30 second film you can for nothing."
- "How much would a two-minute film cost me, and how long would it take?"
