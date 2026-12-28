"""Instagram and Facebook Page Reels over Meta's Graph API, with the file sent from this PC.

The key is the access token of the Facebook account that runs the Page. Both hand out an id
before anything is public, so a lost answer can be looked up.
"""
from __future__ import annotations

from ..model import Lost, Refused, Transient, seconds
from .base import SERVICES, Connector, parse, words


class _Meta(Connector):
    base = "https://graph.facebook.com/v27.0"
    hosts = ("facebook.com",)
    checked = "Compared on 2026-12-28 with Meta's Reels publishing samples and its Python SDK (v27.0)."

    def pick(self, found):
        """The one account the key reaches, or the one the key names as account_id."""
        wanted = str(self.key().get("account_id") or "")
        found = [a for a in found if not wanted or str(a.get("id")) == wanted]
        name = SERVICES[self.service][0]
        if not found:
            raise Refused(f"This key reaches no {name} account you can post to.", "no_account")
        if len(found) > 1:
            raise Refused(f"This key reaches several {name} accounts. Save it as {{\"access_token\": \"…\", \"account_id\": \"…\"}} with one of: "
                          + ", ".join(f"{a.get('username') or a.get('name')} ({a.get('id')})" for a in found) + ".", "many_accounts")
        return found[0]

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
        pages = self.call("GET", "/me/accounts", params=dict(fields="instagram_business_account{name,username}"))[0].get("data") or []
        one = self.pick([p["instagram_business_account"] for p in pages if p.get("instagram_business_account")])
        return dict(id=str(one["id"]), name="@" + str(one.get("username") or ""))

    def _container(self, cid):
        got = self.call("GET", "/" + cid, params=dict(fields="status_code,status"))[0]
        return str(got.get("status_code") or ""), str(got.get("status") or "")

    def send(self, row, job):
        user = row["account"]["id"]
        cover = (row.get("options") or {}).get("cover")
        got = self.call("POST", f"/{user}/media", params=dict(media_type="REELS", upload_type="resumable", caption=words(row),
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
        media = str(self.call("POST", f"/{user}/media_publish", params=dict(creation_id=cid), posts=True)[0].get("id") or "")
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
        posts = self.call("GET", f"/{row['account']['id']}/media", params=dict(fields="permalink,caption,timestamp", limit="10"))[0].get("data") or []
        new = [p for p in posts if seconds(_colon(p.get("timestamp"))) >= job.since()]
        mine = [p for p in new if str(p.get("caption") or "").strip() == words(row)]
        if len(mine) == 1:
            return dict(found=self._receipt(str(mine[0]["id"]), mine[0].get("permalink") or ""), note="Found on the account: a new post with this text.")
        if new:
            return dict(found=None, note="The account has new posts. Check whether this is one of them.", candidates=[p.get("permalink") or "" for p in new])
        code, _ = self._container(job.note("container"))
        if code in ("ERROR", "EXPIRED"):
            return dict(found=False, note="Instagram dropped the video before it was posted.")
        if code == "FINISHED" and job.settled():
            return dict(found=False, note="Instagram still has the video ready, and the account has no new post.")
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
    """A Page, never a personal profile."""

    name = "facebook"
    fields = ("title", "description")
    scopes = ("pages_show_list", "pages_read_engagement", "pages_manage_posts")
    docs = "https://developers.facebook.com/docs/video-api/guides/reels-publishing"
    native_schedule = True
    uploads = "https://rupload.facebook.com/video-upload/v27.0"
    _page = None  # (saved key, the Page's own token)

    def inspect_account(self):
        self._page = None  # the list of Pages is asked with the account's own token
        pages = self.call("GET", "/me/accounts", params=dict(fields="name,access_token"))[0].get("data") or []
        one = self.pick([p for p in pages if p.get("access_token")])
        self._page = (self.saved(), one["access_token"])
        return dict(id=str(one["id"]), name=str(one.get("name") or ""))

    def token(self):
        """Everything on a Page is done with the Page's token."""
        return self._page[1] if self._page and self._page[0] == self.saved() else super().token()

    def secrets(self):
        return super().secrets() + ([self._page[1]] if self._page else [])

    def more_checks(self, row, text, options):
        return [dict(level="review", field="at", text="Facebook takes a time from 10 minutes ahead on.")] if row["mode"] == "native" else []

    def send(self, row, job):
        page, text = row["account"]["id"], row.get("text") or {}
        got = self.call("POST", f"/{page}/video_reels", params=dict(upload_phase="start"))[0]
        vid = job.note("video", str(got.get("video_id") or ""))
        if not vid:
            raise Refused("Facebook gave no place for the video.", "no_video")
        job.progress(0)
        self.upload(f"{self.uploads}/{vid}", row, self.token())
        job.progress(.8)
        body = dict(upload_phase="finish", video_id=vid, title=text.get("title") or "", description=text.get("description") or "",
                    video_state="PUBLISHED")
        if row["mode"] == "native":
            body.update(video_state="SCHEDULED", scheduled_publish_time=int(seconds(row["at"])))
        job.asking()
        if not self.call("POST", f"/{page}/video_reels", params=body, posts=True)[0].get("success"):
            raise Lost("Facebook did not say whether it took the post.")
        return self._receipt(row, vid)

    def _receipt(self, row, vid):
        return dict(remote_id=vid, visibility="public", remote_state="publishing",
                    publish_at=row["at"] if row["mode"] == "native" else "")

    def _look(self, vid):
        """('published' | 'failed' | 'processing', link) of a video."""
        if not self._page or self._page[0] != self.saved():
            self.inspect_account()
        got = self.call("GET", "/" + vid, params=dict(fields="status,permalink_url"))[0]
        status, link = got.get("status") or {}, str(got.get("permalink_url") or "")
        if link and not link.startswith("http"):
            link = "https://www.facebook.com" + link
        if status.get("video_status") == "error":
            return "failed", link
        return ("published" if (status.get("publishing_phase") or {}).get("status") == "complete" else "processing"), link

    def reconcile(self, row, job):
        vid = job.note("video")
        state, _ = self._look(vid)
        if state == "published":
            return dict(found=self._receipt(row, vid), note="Facebook has the post.")
        if state == "failed":
            return dict(found=False, note="Facebook could not use the video.")
        return dict(found=None, note="Facebook has not posted it so far. Look again in a few minutes, or check the Page.")

    def get_status(self, row):
        state, link = self._look(row["receipt"]["remote_id"])
        return state, dict(remote_state=state, **(dict(url=link) if link else {})), "Facebook could not use the video." if state == "failed" else ""
