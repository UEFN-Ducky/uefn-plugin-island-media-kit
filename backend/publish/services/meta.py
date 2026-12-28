"""Instagram and Facebook Page Reels over Meta's Graph API, with the file sent from this PC.

Both hand out an id before anything is public, so a lost answer can be looked up by that id.
"""
from __future__ import annotations

from ..model import Lost, Refused, Transient, seconds
from .base import Connector, parse, words


class _Meta(Connector):
    base = "https://graph.facebook.com/v27.0"
    hosts = ("facebook.com",)
    checked = "Compared with Meta's sample code, not with its documentation pages. Tested against a local stand-in only."

    def refuse(self, status, raw):
        code = (parse(raw).get("error") or {}).get("code") if isinstance(parse(raw).get("error"), dict) else None
        if code == 190:
            return self.expired()
        if code in (4, 17, 32, 613):
            return Transient(f"{self.label} asked to wait.")
        return super().refuse(status, raw)

    def upload(self, url, row, token):
        size = row["file"]["bytes"]
        with open(row["file"]["path"], "rb") as fh:
            status, _, raw = self.http("POST", self.trusted(url), {
                "Authorization": "OAuth " + token, "offset": "0", "file_size": str(size), "Content-Length": str(size),
                "Content-Type": "application/octet-stream"}, fh if size else b"")
        if not 200 <= status < 300 or parse(raw).get("success") is False:
            raise self.refuse(status, raw)


class Instagram(_Meta):
    name = "instagram"
    options = ("cover",)
    scopes = ("instagram_basic", "instagram_content_publish", "pages_show_list", "pages_read_engagement")
    docs = "https://developers.facebook.com/docs/instagram-platform/content-publishing"
    metrics, limit = True, 2200

    def inspect_account(self):
        """The professional account of the key; {"account_id": ...} in the key picks one of several."""
        wanted = str(self.key().get("account_id") or "")
        pages = self.call("GET", "/me/accounts", params=dict(fields="instagram_business_account{id,username}"))[0].get("data") or []
        found = [p["instagram_business_account"] for p in pages if p.get("instagram_business_account")]
        found = [a for a in found if not wanted or str(a.get("id")) == wanted]
        if not found:
            raise Refused("This key reaches no professional Instagram account.", "no_account")
        if len(found) > 1:
            raise Refused("This key reaches several Instagram accounts. Put the account_id of one into the key.", "many_accounts")
        return dict(id=str(found[0]["id"]), name="@" + str(found[0].get("username") or ""))

    def _container(self, cid):
        got = self.call("GET", "/" + cid, params=dict(fields="status_code,status"))[0]
        return str(got.get("status_code") or ""), str(got.get("status") or "")

    def send(self, row, job):
        user = row["account"]["id"]
        cover = (row.get("options") or {}).get("cover")
        got = self.call("POST", f"/{user}/media", dict(media_type="REELS", upload_type="resumable", caption=words(row),
                                                      **(dict(thumb_offset=int(float(cover) * 1000)) if cover is not None else {})))[0]
        cid = job.note("container", str(got.get("id") or ""))
        if not cid:
            raise Refused("Instagram gave no place for the video.", "no_container")
        job.progress(0)
        self.upload(got.get("uri"), row, self.token())
        job.progress(.8)

        def look():
            code, said = self._container(cid)
            if code in ("ERROR", "EXPIRED"):
                raise Refused("Instagram could not use the video: " + (said or code.lower()), "bad_video")
            return code if code == "FINISHED" else None
        self.wait_for(job, look)
        job.asking()
        media = str(self.call("POST", f"/{user}/media_publish", dict(creation_id=cid), posts=True)[0].get("id") or "")
        if not media:
            raise Lost("Instagram gave no post id.")
        return self._receipt(media)

    def _receipt(self, media, url=""):
        if not url:
            try:
                url = self.call("GET", "/" + media, params=dict(fields="permalink"))[0].get("permalink") or ""
            except Exception:
                url = ""  # the post is out; only its link is missing
        return dict(remote_id=media, url=url, visibility="public", remote_state="published")

    def reconcile(self, row, job):
        code, _ = self._container(job.note("container"))
        if code == "PUBLISHED":
            posts = self.call("GET", f"/{row['account']['id']}/media", params=dict(fields="id,permalink,caption,timestamp", limit="10"))[0].get("data") or []
            mine = [p for p in posts if str(p.get("caption") or "").strip() == words(row) and seconds(_colon(p.get("timestamp"))) >= job.since()]
            if len(mine) == 1:
                return dict(found=self._receipt(str(mine[0]["id"]), mine[0].get("permalink") or ""), note="Instagram says it is posted.")
            return dict(found=dict(visibility="public"), note="Instagram says it is posted. Its link was not found.")
        if code in ("ERROR", "EXPIRED"):
            return dict(found=False, note="Instagram dropped the video before it was posted.")
        if code == "FINISHED" and job.settled():
            return dict(found=False, note="Instagram has the video and has not posted it.")
        return dict(found=None, note="Instagram has not said yet. Look again in a few minutes.")

    def get_status(self, row):
        got = self.call("GET", "/" + row["receipt"]["remote_id"], params=dict(fields="permalink"))[0]
        return "published", dict(visibility="public", url=got.get("permalink") or row["receipt"]["url"]), ""

    def get_metrics(self, row):
        got = self.call("GET", "/" + row["receipt"]["remote_id"], params=dict(fields="like_count,comments_count,view_count"))[0]
        return [dict(name=label, value=got.get(source), source="instagram." + source, meaning=label + " as Instagram counts them")
                for label, source in (("Views", "view_count"), ("Likes", "like_count"), ("Comments", "comments_count"))]


def _colon(stamp) -> str:
    """Meta writes +0000; older Pythons read only +00:00."""
    text = str(stamp or "1970-01-01T00:00:00+0000")
    return text[:-2] + ":" + text[-2:] if text[-5:-4] in "+-" else text


class Facebook(_Meta):
    """A Page, never a personal profile. The key is the Page's own access token."""

    name = "facebook"
    fields = ("title", "description")
    scopes = ("pages_show_list", "pages_read_engagement", "pages_manage_posts")
    docs = "https://developers.facebook.com/docs/video-api/guides/reels-publishing"
    native_schedule = True

    def inspect_account(self):
        got = self.call("GET", "/me", params=dict(fields="id,name"))[0]
        return dict(id=str(got.get("id") or ""), name=str(got.get("name") or ""))

    def send(self, row, job):
        page, text = row["account"]["id"], row.get("text") or {}
        got = self.call("POST", f"/{page}/video_reels", dict(upload_phase="start"))[0]
        vid = job.note("video", str(got.get("video_id") or ""))
        if not vid:
            raise Refused("Facebook gave no place for the video.", "no_video")
        job.progress(0)
        self.upload(got.get("upload_url") or f"https://rupload.facebook.com/video-upload/v27.0/{vid}", row, self.token())
        job.progress(.8)
        body = dict(upload_phase="finish", video_id=vid, title=text.get("title") or "", description=text.get("description") or "",
                    video_state="PUBLISHED")
        if row["mode"] == "native":
            body.update(video_state="SCHEDULED", scheduled_publish_time=int(seconds(row["at"])))
        job.asking()
        if self.call("POST", f"/{page}/video_reels", body, posts=True)[0].get("success") is False:
            raise Refused("Facebook did not post the video.", "refused")
        return self._receipt(row, vid)

    def _receipt(self, row, vid):
        return dict(remote_id=vid, url="https://www.facebook.com/reel/" + vid, visibility="public", remote_state="publishing",
                    publish_at=row["at"] if row["mode"] == "native" else "")

    def _phase(self, vid):
        got = self.call("GET", "/" + vid, params=dict(fields="status,permalink_url"))[0]
        status = got.get("status") or {}
        phase = status.get("publishing_phase") or {}
        return str(status.get("video_status") or ""), str(phase.get("status") or ""), str(phase.get("publish_status") or ""), str(got.get("permalink_url") or "")

    def reconcile(self, row, job):
        vid = job.note("video")
        video, phase, publish, _ = self._phase(vid)
        if phase in ("complete", "in_progress") or publish in ("published", "scheduled"):
            return dict(found=self._receipt(row, vid), note="Facebook has the post.")
        if video == "error" or phase == "error":
            return dict(found=False, note="Facebook could not use the video.")
        if phase == "not_started" and job.settled():
            return dict(found=False, note="Facebook has the video and has not posted it.")
        return dict(found=None, note="Facebook has not said yet. Look again in a few minutes.")

    def get_status(self, row):
        video, phase, publish, link = self._phase(row["receipt"]["remote_id"])
        changes = dict(remote_state=publish or phase)
        if link:
            changes["url"] = link if link.startswith("http") else "https://www.facebook.com" + link
        if video == "error" or phase == "error":
            return "failed", changes, "Facebook could not use the video."
        if publish == "scheduled":
            return "scheduled", changes, ""
        return ("published" if phase == "complete" else "processing"), changes, ""
