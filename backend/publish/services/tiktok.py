"""TikTok: the video goes to the creator's inbox and they finish the post in the TikTok app.

Posting straight away needs TikTok's own review of the app and its required screens, so it is
not offered here. Privacy, text and disclosures are chosen in TikTok.
"""
from __future__ import annotations

from ..model import Lost, Refused, Transient, scrub
from .base import Connector

MB = 1024 * 1024
PIECE = 32 * MB  # 5 to 64 MB; the last piece takes the rest


def pieces(size) -> list:
    """(first, last) byte of every piece: small files go whole, the last piece is the longest."""
    if size <= 2 * PIECE:
        return [(0, size - 1)] if size <= 64 * MB else [(0, PIECE - 1), (PIECE, size - 1)]
    count = size // PIECE
    return [(i * PIECE, size - 1 if i == count - 1 else (i + 1) * PIECE - 1) for i in range(count)]


class TikTok(Connector):
    name = "tiktok"
    base = "https://open.tiktokapis.com"
    hosts = ("tiktokapis.com", "tiktok.com")
    fields, privacy = (), ()
    scopes = ("user.info.basic", "video.upload")
    docs = "https://developers.tiktok.com/doc/content-posting-api-reference-upload-video"
    checked = "Not compared with TikTok's documentation yet. Tested against a local stand-in only."

    def ask(self, method, path, body=None, params=None):
        got = self.call(method, path, body, params)[0]
        error = got.get("error") or {}
        if error.get("code") not in (None, "", "ok"):
            raise self._error(error)
        return got.get("data") or {}

    def _error(self, error):
        code = str(error.get("code") or "")
        if code in ("access_token_invalid", "scope_not_authorized"):
            return self.expired()
        if code == "rate_limit_exceeded":
            return Transient("TikTok asked to wait.")
        if code == "spam_risk_too_many_pending_share":
            return Refused("Your TikTok inbox holds too many unfinished videos. Finish or delete some first.", code)
        return Refused("TikTok turned it down: " + scrub(error.get("message") or code, self.secrets()), code)

    def inspect_account(self):
        user = self.ask("GET", "/v2/user/info/", params=dict(fields="open_id,display_name")).get("user") or {}
        return dict(id=str(user.get("open_id") or ""), name=str(user.get("display_name") or ""))

    def more_checks(self, row, text, options):
        return [dict(level="review", field="privacy", text="You choose who can see it, and finish the post, in the TikTok app.")]

    def handoff(self, row):
        return {**super().handoff(row), "note": "Open the TikTok app, finish the video from your inbox, then press “I posted it”."}

    def send(self, row, job):
        size = row["file"]["bytes"]
        parts = pieces(size)
        got = self.ask("POST", "/v2/post/publish/inbox/video/init/", dict(source_info=dict(
            source="FILE_UPLOAD", video_size=size, chunk_size=size if len(parts) == 1 else PIECE, total_chunk_count=len(parts))))
        pid = job.note("publish_id", str(got.get("publish_id") or ""))
        url = self.trusted(got.get("upload_url"))
        with open(row["file"]["path"], "rb") as fh:
            for first, end in parts:
                job.progress(first / size)
                fh.seek(first)
                last = end == size - 1
                if last:
                    job.asking()
                status, _, raw = self.http("PUT", url, {"Content-Type": row["file"]["mime"], "Content-Length": str(end - first + 1),
                                                        "Content-Range": f"bytes {first}-{end}/{size}"}, fh.read(end - first + 1), posts=last)
                if status not in (200, 201, 206):
                    raise self.refuse(status, raw)
        if not pid:
            raise Lost("TikTok gave no id for the video.")
        return dict(remote_id=pid, remote_state="PROCESSING_UPLOAD")

    def _look(self, pid):
        return self.ask("POST", "/v2/post/publish/status/fetch/", dict(publish_id=pid))

    def reconcile(self, row, job):
        pid = job.note("publish_id")
        got = self._look(pid)
        status = got.get("status")
        if status in ("SEND_TO_USER_INBOX", "PUBLISH_COMPLETE"):
            return dict(found=dict(remote_id=pid, remote_state=status), note="TikTok has the video.")
        if status == "FAILED":
            return dict(found=False, note="TikTok could not use the video.")
        if status == "PROCESSING_UPLOAD" and job.settled() and int(got.get("uploaded_bytes") or 0) < row["file"]["bytes"]:
            return dict(found=False, note="TikTok did not get the whole file.")
        return dict(found=None, note="TikTok has not said yet. Look again in a few minutes.")

    def get_status(self, row):
        got = self._look(row["receipt"]["remote_id"])
        status = str(got.get("status") or "")
        changes = dict(remote_state=status)
        if status == "FAILED":
            return "failed", changes, f"TikTok could not use the video ({got.get('fail_reason') or 'no reason given'})."
        if status == "SEND_TO_USER_INBOX":
            return "inbox", changes, "The video is in your TikTok inbox. Finish the post in the TikTok app."
        if status == "PUBLISH_COMPLETE":
            return "published", changes, ""
        return "processing", changes, ""
