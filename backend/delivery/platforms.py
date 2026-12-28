"""What each place accepts: data only, one source link per rule.

A rule is ``{id, field, op, value, level, note, source, checked, confirmed}``.

* ``level``: ``required`` (the place refuses or limits it), ``recommended`` (its advice),
  ``review`` (a person has to look; there is no number to compare).
* ``checked``: the day the value was read at the official source. Empty means the value was
  noted on LISTED from a second-hand summary of that source, so ``confirmed`` is False and
  every finding says so. Fill in the date only after opening the page.
"""
from __future__ import annotations

from copy import deepcopy

LISTED = "2026-12-28"
LEVELS = ("required", "recommended", "review")
OPS = ("max", "min", "in", "is", "ratio", "look")
MB = 1000 * 1000
GB = 1000 * MB

_EPIC_MEDIA = "https://dev.epicgames.com/documentation/fortnite/making-thumbnails-and-videos-in-fortnite-creative?lang=en-US"
_EPIC_RULES = "https://legal.epicgames.com/fortnite/developer-rules?lang=en_US"
EPIC_LINE = "This is not sponsored, endorsed, or administered by Epic Games, Inc."

LABELS = dict(aspect="Aspect ratio", width="Width", height="Height", area="Pixels per frame", duration="Length",
    bytes="File size", fps="Frame rate", container="File type", video_codec="Video codec", audio_codec="Audio codec",
    audio_rate="Audio sample rate", audio_bitrate="Audio bitrate", channels="Audio channels",
    video_bitrate="Video bitrate", rate_control="Rate control", keyframe_s="Keyframe interval",
    post_text="Post text", alt_text="Description for blind viewers", caption_bytes="Caption file size",
    caption_format="Caption format", overlays="Words, logos or cards over the picture", hud="Gameplay UI",
    single_take="One continuous take", speed="Playback speed", generated="Generated frames",
    extra_audio="Added sound", epic_line="Epic's legal line", final="Marked as final")
UNITS = dict(width=" px", height=" px", area=" px", duration=" s", bytes=" bytes", fps=" fps", audio_rate=" Hz",
    audio_bitrate=" bits/s", video_bitrate=" bits/s", keyframe_s=" s", post_text=" characters",
    alt_text=" characters", caption_bytes=" bytes", speed="x")


def _rule(field, op, value, level, source, note="", checked=""):
    return dict(id=field + "_" + op, field=field, op=op, value=value, level=level, note=note,
                source=source, checked=checked, confirmed=bool(checked))


def _look(ident, note, source, checked=""):
    return dict(_rule("", "look", None, "review", source, note, checked), id=ident)


def _need(source, checked=""):
    return lambda field, op, value, note="": _rule(field, op, value, "required", source, note, checked)


def _advice(source, checked=""):
    return lambda field, op, value, note="": _rule(field, op, value, "recommended", source, note, checked)


def _places():
    out = {}

    def place(ident, label, group, presets, rules):
        out[ident] = dict(id=ident, label=label, group=group, presets=list(presets), rules=rules)

    src = "https://support.google.com/youtube/answer/1722171?hl=en"
    rec = _advice(src)
    place("youtube", "YouTube", "social", ("landscape_1080", "landscape_4k"), [
        rec("container", "in", ["mp4"]), rec("video_codec", "in", ["h264"]), rec("audio_rate", "in", [48000]),
        _look("bitrate", "SDR H.264 advice: 8 Mbps at 1080p (12 at 48 fps and up), 35 to 45 Mbps at 4K (53 to 68).", src),
        _look("details", "Set chapters, thumbnail, language, audience and disclosures.", src)])

    src = "https://support.google.com/youtube/answer/15424877?hl=en"
    need = _need(src)
    place("youtube_shorts", "YouTube Shorts", "social", ("vertical", "square"), [
        need("duration", "max", 180, "Longer videos are not classed as Shorts."),
        need("aspect", "max", 1, "Shorts are square or vertical."),
        _look("claims", "Over one minute, an active Content ID claim can block the Short everywhere.", src)])

    src = "https://developers.tiktok.com/docs/en/content-posting-api-media-requirements"
    need, rec = _need(src), _advice(src)
    place("tiktok", "TikTok", "social", ("vertical",), [
        rec("container", "in", ["mp4"]), rec("video_codec", "in", ["h264"]),
        need("fps", "min", 23), need("fps", "max", 60),
        need("width", "min", 360), need("width", "max", 4096), need("height", "min", 360), need("height", "max", 4096),
        need("bytes", "max", 4 * GB), need("duration", "max", 600, "The account's own limit can be lower."),
        _look("consent", "Choose privacy, interactions, commercial and AI labels yourself; nothing is preselected.",
              "https://developers.tiktok.com/docs/en/content-sharing-guidelines")])

    src = "https://www.postman.com/meta/instagram/documentation/6yqw8pt/instagram-api?entity=request-23987686-894be833-d0b6-4877-859e-c61ae6474d64"
    need, rec = _need(src), _advice(src)
    place("instagram_reels", "Instagram Reels", "social", ("vertical",), [
        rec("aspect", "ratio", "9:16"), need("container", "in", ["mov", "mp4"]),
        need("video_codec", "in", ["h264", "hevc"]), need("audio_codec", "in", ["aac"]),
        need("fps", "min", 23), need("fps", "max", 60), need("width", "max", 1920),
        need("audio_rate", "max", 48000), rec("audio_bitrate", "max", 128000),
        need("video_bitrate", "max", 25 * MB), need("duration", "min", 3), need("duration", "max", 900),
        need("bytes", "max", GB), _look("cover", "Check the cover and the feed crop.", src)])

    src = "https://www.postman.com/meta/instagram/documentation/6yqw8pt/instagram-api?entity=request-23987686-6fa9ed1d-3310-4844-ad25-f0001ab66f11"
    place("instagram_feed", "Instagram feed", "social", ("feed_portrait", "square"), [
        _look("cover", "Check the portrait or square crop and the cover.", src)])
    place("instagram_stories", "Instagram Stories", "social", ("vertical",), [
        _look("segments", "Split into story parts; stickers and some music need the Instagram app.", src)])

    place("facebook_reels", "Facebook Page Reels", "social", ("vertical",), [
        _look("page", "Pages only, not personal profiles. Set title, description and cover per Page.",
              "https://www.postman.com/meta/facebook/request/rgkn91u/1-create-reel")])
    place("facebook_video", "Facebook Page video", "social", ("landscape_1080", "feed_portrait", "square"), [
        _look("page", "Pages only, not personal profiles. Set title, description and cover per Page.",
              "https://developers.facebook.com/docs/graph-api/reference/page/videos")])
    place("threads", "Threads", "social", ("vertical", "feed_portrait"), [
        _look("copy", "Short, text-led version. Add captions.",
              "https://www.postman.com/meta/threads/request/34203612-a51eb091-5c5e-436a-b4bb-c3d53c8aa901")])
    place("x", "X", "social", ("landscape_1080", "square"), [
        _look("account", "Length and size depend on the account. Add a poster and short text.",
              "https://docs.x.com/xdks/typescript/reference/clients/media")])
    place("linkedin", "LinkedIn", "social", ("landscape_1080", "feed_portrait"), [
        _look("silent", "The opening has to work without sound. Add captions and a thumbnail.",
              "https://learn.microsoft.com/en-us/linkedin/marketing/community-management/shares/videos-api")])
    place("pinterest", "Pinterest", "social", ("tall_pin",), [
        _look("pin", "Choose board, cover, link and description. Check that a 2:3 video fits the placement.",
              "https://developers.pinterest.com/docs/work-with-organic-content-and-users/create-boards-and-pins/")])
    src = "https://developers.snap.com/marketing-api/Public-Profile-API/ProfileAssetManagement"
    place("snapchat_spotlight", "Snapchat Spotlight", "social", ("vertical",), [
        _advice(src)("aspect", "ratio", "9:16"), _look("profile", "Needs a Public Profile; otherwise upload by hand.", src)])
    place("snapchat_stories", "Snapchat Stories", "social", ("vertical",), [
        _advice(src)("aspect", "ratio", "9:16"), _look("profile", "Needs a Public Profile; otherwise upload by hand.", src)])

    src = "https://github.com/bluesky-social/bsky/blob/HEAD/lexicons/app/bsky/embed/video.json"
    need = _need(src, "2026-12-28")
    place("bluesky", "Bluesky", "social", ("landscape_1080", "vertical", "square"), [
        need("container", "in", ["mp4"]), need("bytes", "max", 300 * MB),
        need("caption_format", "in", ["vtt"]), need("caption_bytes", "max", 20000, "Per caption file."),
        _need("https://github.com/bluesky-social/bsky/blob/HEAD/lexicons/app/bsky/feed/post.json")("post_text", "max", 300)])

    src = "https://github.com/mastodon/documentation/blob/HEAD/content/en/user/posting.md"
    rec = _advice(src, "2026-12-28")
    place("mastodon", "Mastodon", "social", ("landscape_1080", "vertical", "square"), [
        rec("container", "in", ["mp4", "m4v", "mov", "webm"], "The usual server setting."),
        rec("bytes", "max", 99 * MB, "The usual server setting."), rec("fps", "max", 120),
        rec("post_text", "max", 500, "The usual server setting."),
        _look("server", "Each server sets its own limits. Read them on the server you use.",
              "https://docs.joinmastodon.org/entities/Instance/")])

    place("reddit", "Reddit", "social", ("landscape_1080", "vertical"), [
        _look("community", "Read the community's rules on post types, flair, spoilers and promotion. Post by hand.",
              "https://support.reddithelp.com/hc/en-us/articles/360060422572-How-do-I-post-and-comment-on-Reddit")])
    place("discord", "Discord", "social", ("message",), [
        _need("https://docs.discord.com/developers/reference")("bytes", "max", 20 * 1024 * 1024, "Higher with Nitro or server boosts."),
        _need("https://docs.discord.com/developers/resources/webhook")("post_text", "max", 2000)])
    place("telegram", "Telegram", "social", ("message",), [
        _look("channel", "Check the channel's rights and the size limit for bots.", "https://core.telegram.org/bots/api")])
    place("vimeo", "Vimeo", "social", ("landscape_1080", "landscape_4k", "edit_master"), [
        _look("privacy", "Set poster, captions, privacy and embed options.",
              "https://help.vimeo.com/hc/en-us/articles/12427702539665-How-to-upload-videos-from-a-server")])

    src = "https://partner.steamgames.com/doc/store/trailer?language=english"
    place("steam", "Steam store trailer", "store", ("landscape_1080",), [
        _look("gameplay_first", "Lead with real gameplay.", src),
        _look("microtrailer", "Steam cuts a six-second microtrailer from six moments of the first visible trailer. Look at those moments.", src)])
    src = "https://developer.apple.com/help/app-store-connect/reference/app-information/app-preview-specifications/"
    need = _need(src)
    place("app_store", "Apple App Store preview", "store", (), [
        need("duration", "min", 15), need("duration", "max", 30), need("fps", "max", 30),
        _look("device_size", "The frame size depends on the device. Pick it from Apple's list.", src)])
    place("google_play", "Google Play", "store", ("landscape_1080",), [
        _look("youtube_link", "Google Play takes a YouTube link, not a file.",
              "https://support.google.com/googleplay/android-developer/answer/9866151?hl=en")])

    place("twitch_live", "Twitch live", "live", (), [
        _advice("https://help.twitch.tv/s/article/broadcasting-guidelines?language=en_US")(
            "video_bitrate", "max", 6000 * 1000, "For 1080p60."),
        _look("simulcast", "Check Twitch's rules before you stream to other places at the same time.",
              "https://help.twitch.tv/s/article/simulcasting-guidelines?language=en_US")])
    need = _need("https://help.kick.com/en/articles/14994318-obs-or-streamlabs-not-connecting-to-kick")
    place("kick_live", "Kick live", "live", (), [
        need("video_codec", "in", ["h264"]), need("rate_control", "in", ["cbr"]), need("video_bitrate", "max", 8000 * 1000)])
    src = "https://support.google.com/youtube/answer/2853702?hl=en"
    place("youtube_live", "YouTube Live", "live", (), [
        _advice(src)("keyframe_s", "max", 2),
        _look("bitrate", "The bitrate depends on codec, size and frame rate. Read YouTube's table.", src)])

    # Epic: four outputs that never share rules. A file made for one is not valid for another.
    need, rec = _need(_EPIC_MEDIA), _advice(_EPIC_MEDIA)

    def epic_file():
        return [need("aspect", "ratio", "16:9"), need("duration", "min", 15), need("duration", "max", 30),
                need("container", "in", ["mov"]), need("video_codec", "in", ["prores"]),
                need("audio_codec", "in", ["pcm_s16le", "pcm_s24le"]), need("channels", "is", 2)]
    place("epic_discover", "Fortnite Discover trailer", "epic", ("epic_discover",), epic_file() + [
        need("overlays", "is", False, "No words, logos, disclaimers, title cards or island codes."),
        rec("hud", "is", False, "Gameplay UI only in the mobile case Epic describes."),
        _look("audience", "Look for blood, visible injury, gunfire hits on characters, sexualization, intense threat and realistic distress.", _EPIC_MEDIA)])
    place("epic_gameplay", "Fortnite gameplay video", "epic", ("epic_gameplay",), epic_file() + [
        need("single_take", "is", True, "One uncut stretch of one recording."), need("speed", "is", 1),
        need("overlays", "is", False, "No titles, branding, intro or outro."), need("hud", "is", True),
        need("generated", "is", False), need("extra_audio", "is", False),
        _look("baked_edits", "Check that the recording itself has no cuts, licensed music or voice chat.", _EPIC_MEDIA)])
    place("epic_social", "Fortnite social promotion", "epic", ("landscape_1080", "vertical", "feed_portrait", "square"), [
        _need(_EPIC_RULES)("epic_line", "is", True, EPIC_LINE),
        _look("promotion", "Check island rating, outfits, logos, photos, age targeting and paid ads.", _EPIC_RULES)])
    place("epic_review", "Internal review copy", "epic", ("review",), [
        _rule("final", "is", False, "required", _EPIC_MEDIA, "A review copy can never be handed in.")])
    return out


PLACES = _places()

# The same asset cannot satisfy both: shown whenever one of these files is reused.
CONFLICTS = [dict(id="epic_line", places=["epic_discover", "epic_social"],
    note="The Discover trailer has to be clean, while promotion outside Fortnite needs Epic's legal line. Make two files.",
    sources=[_EPIC_MEDIA, _EPIC_RULES])]

ARTWORK = [
    dict(id="landscape", width=1920, height=1080, formats=["png", "jpg"], versions=["logo", "art"], source=_EPIC_MEDIA, checked="", confirmed=False),
    dict(id="portrait", width=1440, height=1920, formats=["png", "jpg"], versions=["logo", "art"], source=_EPIC_MEDIA, checked="", confirmed=False),
    dict(id="logo", width=1440, height=608, formats=["png"], versions=["transparent"], source=_EPIC_MEDIA, checked="", confirmed=False)]


def get(place_id):
    if place_id not in PLACES:
        raise ValueError("Unknown place. Choose one of: " + ", ".join(PLACES) + ".")
    return deepcopy(PLACES[place_id])


def _passes(rule, value):
    op, want = rule["op"], rule["value"]
    if op == "max":
        return value <= want + 1e-6
    if op == "min":
        return value >= want - 1e-6
    if op == "in":
        return (value.lower() if isinstance(value, str) else value) in want
    if op == "ratio":
        w, h = want.split(":")
        return abs(value / (int(w) / int(h)) - 1) < .01
    return value == want


def _wanted(rule):
    value, unit = rule["value"], UNITS.get(rule["field"], "")
    if rule["op"] == "in":
        return "use " + " or ".join(str(v) for v in value) + unit
    if rule["op"] == "is":
        return "must be " + ({True: "yes", False: "no"}[value] if isinstance(value, bool) else str(value) + unit)
    return {"max": "at most ", "min": "at least ", "ratio": ""}[rule["op"]] + str(value) + unit


def check(place_id, facts):
    """Compare measured ``facts`` (field -> value) with a place. Nothing unknown passes silently.

    Severity: ``block`` (a required rule is broken), ``suggestion`` (advice not followed),
    ``review`` (no number to compare, or the fact was not measured).
    """
    place, facts = get(place_id), dict(facts or {})
    if "aspect" not in facts and facts.get("width") and facts.get("height"):
        facts["aspect"] = facts["width"] / facts["height"]
    findings = []
    for rule in place["rules"]:
        label = LABELS.get(rule["field"], "")
        base = dict(rule=rule["id"], field=rule["field"], value=rule["value"], source=rule["source"], checked=rule["checked"],
                    confirmed=rule["confirmed"])
        if rule["op"] == "look":
            findings.append(dict(base, severity="review", message=rule["note"]))
        elif facts.get(rule["field"]) is None:
            findings.append(dict(base, severity="review", message=label + " was not measured: " + _wanted(rule) + "."))
        elif not _passes(rule, facts[rule["field"]]):
            findings.append(dict(base, severity="block" if rule["level"] == "required" else "suggestion",
                message=label + ": " + _wanted(rule) + "." + (" " + rule["note"] if rule["note"] else "")))
    blocked = any(f["severity"] == "block" for f in findings)
    return dict(ok=True, place=place_id, passed=not blocked, findings=findings)
