"""The recipe library: how each kind of video is put together, and what to check before it is done.

A section is (id, name, role, share of the length). A recipe with ``chapters`` has its one
"chapter" row repeated: once per chapter the brief names, else about one a minute.
``order`` says how footage is taken: "time" walks through the recordings from start to end,
"energy" takes the best matching moments from anywhere. ``cut`` is the usual shot length.
"""

RECIPES = {
    "island_trailer": dict(
        name="Island trailer", seconds=24, cut=2., order="energy", chapters=True,
        plan="Strongest real action, establish the space, reveal the mechanic, payoff.",
        sections=(("hook", "Strongest action", "hook", .08), ("chapter", "Chapter", "chapter", .62),
                  ("payoff", "Payoff", "montage", .22), ("end", "End card", "end", .08)),
        check=("Shows the actual experience in its current build.", "Keep a clean Discover version without text or logos.",
               "The social ending is a separate version.")),
    "gameplay_evidence": dict(
        name="Gameplay evidence", seconds=30, cut=0., order="time", chapters=False,
        plan="One contiguous take with the game UI and the original gameplay sound.",
        sections=(("take", "Gameplay take", "take", 1.),),
        check=("One unbroken source range.", "No inserted effects, text or slates.")),
    "montage": dict(
        name="Montage or sports highlight", seconds=60, cut=2., order="energy", chapters=False,
        plan="Mark events, choose lead-ins and reactions, vary scale, time selected cuts to beats.",
        sections=(("hook", "Opening play", "hook", .1), ("build", "Build-up", "feature", .25),
                  ("montage", "Highlights", "montage", .45), ("reaction", "Reactions", "feature", .14), ("end", "Closing", "end", .06)),
        check=("No clip is repeated as if it were another event.", "The direction of the action stays readable.")),
    "youtube": dict(
        name="Long-form YouTube", seconds=480, cut=6., order="time", chapters=True,
        plan="Cold open, promise, chapters, demonstrations, recap and ending.",
        sections=(("hook", "Cold open", "hook", .04), ("promise", "Promise", "feature", .05), ("chapter", "Chapter", "chapter", .81),
                  ("recap", "Recap", "feature", .06), ("end", "Ending", "end", .04)),
        check=("The intro promise is paid off.", "Chapter times match the finished video.", "Dialogue and sponsor timing are checked.")),
    "vertical_short": dict(
        name="Vertical short", seconds=30, cut=2., order="energy", chapters=False, aspect="9:16",
        plan="Cold open, context, turning point, payoff, optional natural loop.",
        sections=(("hook", "Cold open", "hook", .12), ("context", "Context", "feature", .26), ("turn", "Turning point", "feature", .26),
                  ("payoff", "Payoff", "montage", .36)),
        check=("Works without sound.", "Overlay text is readable on a phone.", "Makes sense on its own.")),
    "podcast": dict(
        name="Podcast or interview", seconds=600, cut=20., order="time", chapters=True, talk=True,
        plan="Transcript selects, camera switches, reaction shots, chapter marks and clips.",
        short="Podcast short (about 45 s): crop to the speaker, one reaction cutaway, two-line captions, voice on the dialogue bus, music "
              "ducked gently, an optional title above the captions. With overlapping speakers use a two-up frame.",
        sections=(("hook", "Best quote", "hook", .06), ("chapter", "Topic", "chapter", .88), ("end", "Closing", "end", .06)),
        check=("Every line belongs to the right speaker.", "No rearrangement changes what was meant.", "The voice level stays steady.")),
    "tutorial": dict(
        name="Tutorial or course", seconds=300, cut=10., order="time", chapters=True, talk=True,
        plan="Show the result, prerequisites, steps, mistakes, verification and recap.",
        sections=(("hook", "The result", "hook", .05), ("needs", "What you need", "feature", .08), ("chapter", "Step", "chapter", .63),
                  ("mistakes", "Common mistakes", "feature", .1), ("verify", "Check it works", "feature", .06),
                  ("recap", "Recap", "feature", .05), ("end", "Ending", "end", .03)),
        check=("Cursor, code and important menus stay readable after cropping.", "Never show a step that was not recorded.")),
    "product": dict(
        name="Product demo or ad", seconds=45, cut=3., order="time", chapters=False,
        plan="Problem, real demonstration, benefit, proof and call to action.",
        sections=(("hook", "Problem", "hook", .15), ("demo", "Demonstration", "feature", .4), ("benefit", "Benefit", "feature", .2),
                  ("proof", "Proof", "feature", .13), ("end", "Call to action", "end", .12)),
        check=("Every claim can be shown.", "It is the exact product.", "Paid placement rules are handled separately.")),
    "documentary": dict(
        name="Documentary", seconds=600, cut=9., order="time", chapters=True,
        plan="Organize sources, log interviews, build selects, narration, B-roll and credits.",
        sections=(("hook", "Opening scene", "hook", .05), ("chapter", "Chapter", "chapter", .83), ("closing", "Closing scene", "feature", .07),
                  ("end", "Credits", "end", .05)),
        check=("Quotes keep their context.", "The source log is complete.", "Archive and recreated material are told apart.")),
    "explainer": dict(
        name="Explainer or data story", seconds=180, cut=6., order="time", chapters=True,
        plan="Outline, narration, progressive diagrams, examples and recap.",
        sections=(("hook", "The question", "hook", .07), ("chapter", "Point", "chapter", .72), ("example", "Example", "feature", .1),
                  ("recap", "Recap", "feature", .07), ("end", "Ending", "end", .04)),
        check=("Numbers, units and axis scales are exact.", "Sources are named.")),
    "animated_short": dict(
        name="Original animated short", seconds=90, cut=4., order="time", chapters=False,
        plan="Script, storyboard, animatic, blocking, poses, camera, lighting and sound.",
        sections=(("hook", "Opening image", "hook", .1), ("setup", "Setup", "feature", .25), ("conflict", "Conflict", "feature", .3),
                  ("climax", "Climax", "montage", .2), ("resolution", "Resolution", "feature", .1), ("end", "Credits", "end", .05)),
        check=("Characters and props stay consistent.", "Timing, contact and shot direction are right.")),
    "recap": dict(
        name="Event, family or travel recap", seconds=120, cut=3.5, order="time", chapters=False,
        plan="Chronology, establishing views, people, detail shots, highlights and closing.",
        sections=(("hook", "Best moment", "hook", .07), ("arrive", "Establishing views", "feature", .18), ("people", "People", "feature", .25),
                  ("details", "Details", "feature", .15), ("highlights", "Highlights", "montage", .27), ("end", "Closing", "end", .08)),
        check=("Everyone shown agreed to it.", "No private address or location clue is visible.", "Bystanders are not in focus.")),
    "visualizer": dict(
        name="Music visualizer", seconds=180, cut=4., order="energy", chapters=False,
        plan="Authorized track, detected beat map, responsive graphics and section changes.",
        sections=(("hook", "Intro", "hook", .1), ("verse", "Verse", "feature", .3), ("chorus", "Chorus", "montage", .35),
                  ("bridge", "Bridge", "feature", .15), ("outro", "Outro", "feature", .1)),
        check=("The track may be used on every destination.", "Flashes are safe.", "Cuts do not drift off the beat.")),
    "live_vod": dict(
        name="Live to VOD", seconds=1200, cut=30., order="time", chapters=True, talk=True,
        plan="Record the clean feed and mix, mark moments, trim breaks, chapter, clip and caption.",
        sections=(("hook", "Best moment", "hook", .02), ("chapter", "Part", "chapter", .96), ("end", "Ending", "end", .02)),
        check=("No private operator screens.", "The audio is cleared for VOD.", "Uploading needs its own approval.")),
    "localization": dict(
        name="Localization set", seconds=60, cut=6., order="time", chapters=False, talk=True,
        plan="Translate the script, adapt the layout, record the dub, realign captions and review, once per language.",
        sections=(("hook", "Opening", "hook", .12), ("body", "Body", "feature", .78), ("end", "Ending", "end", .1)),
        check=("Timing, names, pronunciation and text direction are right.", "Disclosures are translated.", "Each language is its own output.")),
}

# These two are made by the planners that already existed when they are short enough.
SHORT_TRAILER = "island_trailer"
ONE_TAKE = "gameplay_evidence"


def describe(ident):
    row = RECIPES[ident]
    out = dict(id=ident, name=row["name"], seconds=row["seconds"], aspect=row.get("aspect", "16:9"), chapters=row["chapters"],
               plan=row["plan"], sections=[dict(id=i, name=n, role=r, share=s) for i, n, r, s in row["sections"]], check=list(row["check"]))
    if row.get("short"):
        out["short"] = row["short"]
    return out
