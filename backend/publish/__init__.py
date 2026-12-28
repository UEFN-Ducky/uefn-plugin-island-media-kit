"""Posting finished videos: a queue with approval, receipts and no double posts (see queue.py).

Keys are only saved in Settings (``services.SECRET_IDS``), never through a tool or panel call.
"""
from __future__ import annotations

import threading

from . import model
from .queue import Busy, Queue

_LIVE = []


def shutdown() -> int:
    """Unload hook: no timer is left; a post on its way stops before the step that posts it."""
    count = len(_LIVE)
    while _LIVE:
        _LIVE.pop().stop()
    return count


def build(api, core, actions) -> dict:
    def get_key(name):
        from backend.agent.secrets import get_key_fresh
        return get_key_fresh(name)

    def set_key(name, value):
        from backend.agent.secrets import set_key as save
        save(name, value)

    shutdown()
    queue = Queue(core.data, get_key, set_key, emit=lambda rid, state: core.emit("imk_publish_changed", dict(post_id=rid, state=state)))
    _LIVE.append(queue)

    def guarded(fn):
        try:
            return dict(ok=True, **fn())
        except Busy as exc:
            return dict(ok=False, code="busy", error=str(exc))
        except model.Transient as exc:
            return dict(ok=False, code="try_later", error=str(exc))
        except model.Refused as exc:
            return dict(ok=False, code=exc.code, error=str(exc))
        except (ValueError, model.Unsupported) as exc:
            return dict(ok=False, code="invalid_arguments", error=str(exc))

    def imk_publish_targets() -> dict:
        """List where a finished video can be posted: directly (a key is saved) or by hand, what each allows and
        how far its connection was checked."""
        return guarded(lambda: dict(targets=queue.targets(), modes=model.MODES))

    def imk_publish_add(posts=None, project_id: str = "", job_id: str = "", file_path: str = "") -> dict:
        """Put posts in the queue as drafts, one per account; nothing is sent.

        The file is a finished export (job_id) or file_path. posts = [{service, account?, text: {title, description, tags},
        options: {made_for_kids, synthetic}, privacy: public|unlisted|private, mode: now|native|ducky|reminder, at?, zone?,
        route?: direct|by_hand}]. native = the service publishes at the time; ducky = this PC must be on; reminder = the
        person posts it. Each post comes back with its checks and the fingerprint an approval needs.
        """
        path = file_path
        if job_id:
            saved = actions["imk_export_save"](job_id=job_id)
            if not saved.get("ok"):
                return saved
            path = saved["path"]
        return guarded(lambda: queue.add(posts, project_id, path))

    def imk_publish_list(project_id: str = "", batch: str = "") -> dict:
        """List queued and sent posts with their state, checks, tries and receipt."""
        return guarded(lambda: dict(posts=[queue.show(r) for r in queue.rows(batch, project_id)]))

    def imk_publish_edit(post_id: str, fields=None) -> dict:
        """Change a post that is not out yet (account, file, text, options, privacy, mode, at, zone, route); it needs approval again."""
        return guarded(lambda: dict(post=queue.edit(post_id, fields)))

    def imk_publish_approve(post_id: str, fingerprint: str = "") -> dict:
        """Record the person's OK for exactly this account, file and text. Only call it after the person said yes to
        this post; fingerprint is the one shown with it. Changing the post takes the OK away."""
        return guarded(lambda: dict(post=queue.approve(post_id, fingerprint)))

    def imk_publish_send(post_ids=None, batch: str = "", wait: bool = False) -> dict:
        """Send the approved posts (post_ids or a whole batch); drafts and posts scheduled for later stay as they are.
        Returns at once unless wait; follow with imk_publish_list."""
        def go():
            ids = [str(i) for i in post_ids] if post_ids else [r["id"] for r in queue.rows(batch)] if batch else []
            rows = [queue.row(i) for i in ids]
            todo = [r["id"] for r in rows if r["state"] == "approved"]
            if not todo:
                raise ValueError("None of these posts is approved and ready to send.")

            def run():
                for rid in todo:
                    try:
                        queue.send(rid)
                    except (Busy, ValueError):
                        continue
                    except Exception as exc:
                        api.log("publish: " + type(exc).__name__)
            if wait:
                run()
            else:
                threading.Thread(target=run, name="imk-publish", daemon=True).start()
            return dict(sending=todo, posts=[queue.show(queue.row(i)) for i in ids])
        return guarded(go)

    def imk_publish_check(post_id: str) -> dict:
        """Ask the service what became of a post: still processing, posted, or whether a lost answer had posted it. Never sends."""
        return guarded(lambda: dict(post=queue.check(post_id)))

    def imk_publish_retry(post_id: str = "", batch: str = "") -> dict:
        """Send again what certainly did not go out: one post, or only the failed ones of a batch. A post that may be
        out is looked up instead of repeated."""
        def go():
            if post_id:
                return dict(posts=[queue.retry(post_id)])
            if not batch:
                raise ValueError("Give a post or a batch.")
            return dict(posts=queue.retry_all(batch))
        return guarded(go)

    def imk_publish_resolve(post_id: str, posted: bool, url: str = "") -> dict:
        """Settle a post the person looked up or posted by hand: posted (with its link) or not. Only call it with what the person said."""
        return guarded(lambda: dict(post=queue.resolve(post_id, bool(posted), url)))

    def imk_publish_cancel(post_id: str) -> dict:
        """Take a post out of the queue that is not out yet."""
        return guarded(lambda: dict(post=queue.cancel(post_id)))

    def imk_publish_repost(post_id: str) -> dict:
        """Make a new draft of something already posted, to post it once more on purpose; it needs its own approval."""
        return guarded(lambda: dict(post=queue.repost(post_id)))

    def imk_publish_metrics(post_id: str) -> dict:
        """Read views, likes and comments of a sent post; value null means the service does not give it, never zero."""
        return guarded(lambda: queue.metrics(post_id))

    try:
        queue.arm()  # posts that wait for their time from before the last start
    except Exception:
        pass
    return {fn.__name__: fn for fn in (
        imk_publish_targets, imk_publish_add, imk_publish_list, imk_publish_edit, imk_publish_approve, imk_publish_send,
        imk_publish_check, imk_publish_retry, imk_publish_resolve, imk_publish_cancel, imk_publish_repost, imk_publish_metrics)}
