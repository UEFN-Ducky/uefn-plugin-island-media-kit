"""LinkedIn: a member's own post with a video. The key may name another API month as "version"."""
from __future__ import annotations

from ..model import Lost, Refused
from .base import Connector, quote, words

VERSION = "202606"


class LinkedIn(Connector):
    name = "linkedin"
    base = "https://api.linkedin.com"
    hosts = ("linkedin.com",)
    fields = ("title", "description")
    limit = 3000
    scopes = ("openid", "profile", "w_member_social")
    docs = "https://learn.microsoft.com/en-us/linkedin/marketing/community-management/shares/videos-api"
    checked = "Not compared with LinkedIn's documentation yet. Tested against a local stand-in only."

    def headers(self):
        return {**super().headers(), "LinkedIn-Version": str(self.key().get("version") or VERSION), "X-Restli-Protocol-Version": "2.0.0"}

    def inspect_account(self):
        me = self.call("GET", "/v2/userinfo")[0]
        return dict(id="urn:li:person:" + str(me["sub"]) if me.get("sub") else "", name=str(me.get("name") or ""))

    def send(self, row, job):
        size, text = row["file"]["bytes"], row.get("text") or {}
        got = self.call("POST", "/rest/videos?action=initializeUpload", dict(initializeUploadRequest=dict(
            owner=row["account"]["id"], fileSizeBytes=size, uploadCaptions=False, uploadThumbnail=False)))[0].get("value") or {}
        video = job.note("video", str(got.get("video") or ""))
        steps = got.get("uploadInstructions") or []
        if not video or not steps:
            raise Refused("LinkedIn gave no place for the video.", "no_video")
        parts = []
        with open(row["file"]["path"], "rb") as fh:
            for step in steps:
                first, last = int(step["firstByte"]), int(step["lastByte"])
                job.progress(first / size)
                fh.seek(first)
                # The upload address carries its own permission; the key is not sent along.
                status, headers, raw = self.http("PUT", self.trusted(step.get("uploadUrl")), {
                    "Content-Type": "application/octet-stream", "Content-Length": str(last - first + 1)}, fh.read(last - first + 1))
                if not 200 <= status < 300:
                    raise self.refuse(status, raw)
                parts.append(str(headers.get("ETag") or "").strip('"'))
        self.call("POST", "/rest/videos?action=finalizeUpload", dict(finalizeUploadRequest=dict(
            video=video, uploadToken=got.get("uploadToken") or "", uploadedPartIds=parts)))

        def look():
            state = self.call("GET", "/rest/videos/" + quote(video))[0].get("status")
            if state == "PROCESSING_FAILED":
                raise Refused("LinkedIn could not use the video.", "bad_video")
            return state if state == "AVAILABLE" else None
        self.wait_for(job, look)
        media = dict(id=video, **(dict(title=text["title"]) if text.get("title") else {}))
        job.asking()
        _, headers = self.call("POST", "/rest/posts", dict(
            author=row["account"]["id"], commentary=words(row), visibility="PUBLIC",
            distribution=dict(feedDistribution="MAIN_FEED", targetEntities=[], thirdPartyDistributionChannels=[]),
            content=dict(media=media), lifecycleState="PUBLISHED", isReblogDisabledByAuthor=False), posts=True)
        post = str(headers.get("x-restli-id") or "")
        if not post:
            raise Lost("LinkedIn gave no post id.")
        return self._receipt(post)

    def _receipt(self, post):
        return dict(remote_id=post, url=f"https://www.linkedin.com/feed/update/{post}/", visibility="public", remote_state="published")

    def reconcile(self, row, job):
        """Only apps LinkedIn approved may list a member's posts; for the others only the person can look."""
        try:
            posts = self.call("GET", "/rest/posts", params=dict(q="author", author=row["account"]["id"], count="20"))[0].get("elements") or []
        except Refused:
            return dict(found=None, note="LinkedIn does not let Ducky look at your posts. Check your profile.")
        for post in posts:
            if ((post.get("content") or {}).get("media") or {}).get("id") == job.note("video"):
                return dict(found=self._receipt(str(post["id"])), note="Found on the profile: a post with this video.")
        return dict(found=None, note="Not among your newest posts. Check your profile before you post it again.")

    def get_status(self, row):
        return "published", {}, ""  # LinkedIn answered with the post's id; reading it back needs more access
