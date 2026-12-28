"""The post queue: approve, send, reconcile, receipt. A post is never sent twice.

Posts are kept under ``export.publish.``, which belongs to this PC and never syncs, so another
PC cannot send them too. Before anything is sent the post is locked with a lock of the
operating system (the app and the agent bridge are separate processes) and its state is
written first: whoever finds a post that says "sending" without a lock knows its sender died.
"""
from __future__ import annotations

import copy
import os
import random
import tempfile
import threading
import time
import uuid
from contextlib import contextmanager
from pathlib import Path

from . import model as m
from . import services as ad

PREFIX = "export.publish."
TRIES = 4          # a passing failure is tried this often, then the person decides
LATE = 15 * 60     # a post this late is not sent by itself any more
TICK = 60
SETTLED = 180      # seconds after which "not there" is believed


class Busy(Exception):
    pass


def _os_lock(fh):
    if os.name == "nt":
        import msvcrt
        fh.seek(0)
        msvcrt.locking(fh.fileno(), msvcrt.LK_NBLCK, 1)
    else:
        import fcntl
        fcntl.flock(fh, fcntl.LOCK_EX | fcntl.LOCK_NB)


class Job:
    """What an adapter may tell the queue while it sends one post."""

    def __init__(self, queue, row):
        self.queue, self.row = queue, row

    def session(self, url=None):
        name = "imk_publish_session_" + self.row["id"]
        if url is None:
            return self.queue.get_key(name) or ""
        self.queue.set_key(name, url)
        return url

    def asking(self):
        """The next request can make the post: from here a lost answer is an unknown outcome."""
        stat = Path(self.row["file"]["path"]).stat()
        if (stat.st_size, stat.st_mtime_ns) != self.stat:
            raise m.Refused("The file changed while it was being sent. Nothing was posted.", "file_changed")
        self.alive()
        self.row["attempts"][-1].update(asked=True, asked_at=m.iso(self.now()))
        self.queue.save(self.row)

    def note(self, name, value=None):
        """Remember an id the service gave before the post was out; it is written down at once."""
        kept = self.row.setdefault("remote", {})
        if value is not None and kept.get(name) != value:
            kept[name] = value
            self.queue.save(self.row)
        return kept.get(name) or ""

    def now(self):
        return self.queue.now()

    def since(self):
        """Posts older than this are not this one."""
        return m.seconds(self.row["attempts"][0]["started"]) - 300

    def settled(self):
        """Long enough after the asking that a request still on its way can't change the answer."""
        asked = self.row["attempts"][-1].get("asked_at")
        return bool(asked) and self.now() - m.seconds(asked) >= SETTLED

    def alive(self):
        if self.queue.stopped.is_set():
            raise m.Transient("Ducky was closed while sending.")

    def progress(self, part):
        self.alive()
        self.row["progress"] = round(part, 3)
        self.queue.save(self.row)


class Queue:
    def __init__(self, data, get_key, set_key, adapters=None, emit=None, now=time.time, locks=None):
        self.data, self.get_key, self.set_key, self.now = data, get_key, set_key, now
        self.adapters = ad.build_adapters(get_key) if adapters is None else adapters
        self.emit = emit or (lambda *a: None)
        self.locks = Path(locks or Path(tempfile.gettempdir()) / "imk-publish")
        self.stopped = threading.Event()
        self.timer, self.guard = None, threading.Lock()

    # ── storage ────────────────────────────────────────────
    def rows(self, batch="", project="") -> list:
        rows = [r for r in self.data.items(PREFIX).values() if isinstance(r, dict) and r.get("id")]
        rows = [r for r in rows if (not batch or r["batch"] == batch) and (not project or r.get("project_id") == project)]
        return sorted(rows, key=lambda r: (r["created"], r.get("order", 0)))

    def row(self, row_id) -> dict:
        row = self.data.get(PREFIX + str(row_id))
        if not isinstance(row, dict):
            raise ValueError("That post is not in the queue.")
        return row

    def save(self, row):
        row["updated"] = m.iso(self.now())
        self.data.put(PREFIX + row["id"], copy.deepcopy(row))
        self.emit(row["id"], row["state"])
        return row

    @contextmanager
    def hold(self, row_id):
        """The post for this caller alone, read after the lock is held."""
        self.row(row_id)
        self.locks.mkdir(parents=True, exist_ok=True)
        with open(self.locks / (str(row_id) + ".lock"), "a+b") as fh:
            try:
                _os_lock(fh)
            except OSError:
                raise Busy("This post is being sent right now.") from None
            row = self.row(row_id)
            if row["state"] == "sending":
                self._orphan(row)
            yield row  # closing the file lets go of the lock

    def _orphan(self, row):
        """Its sender died. If it had asked the service to post, nobody knows what happened."""
        attempt = row["attempts"][-1]
        if attempt.get("asked"):
            self._end(row, "unknown", "Ducky was closed before the answer came.", "answer_lost")
        else:
            self._end(row, "failed", "Ducky was closed before it was posted.", "interrupted")

    def _end(self, row, state, message="", code="", **changes):
        if row["state"] == "sending" and row.get("attempts"):
            row["attempts"][-1].update(ended=m.iso(self.now()), outcome=state, message=message)
        row.update(state=state, problem=dict(code=code, text=message) if message else None, next_try=None, progress=None, **changes)
        return self.save(row)

    def adapter(self, row):
        return self.adapters[row["service"]] if row["route"] == "direct" else ad.HandOff(row["service"])

    def _scrub(self, row, text):
        found = self.adapters.get(row["service"])
        return m.scrub(text, found.secrets() if hasattr(found, "secrets") else ())

    # ── writing posts ──────────────────────────────────────
    def targets(self) -> list:
        out = []
        for service, (label, url) in ad.SERVICES.items():
            direct = self.adapters.get(service)
            out.append(dict(service=service, label=label, url=url, by_hand=True,
                            **(direct or ad.HandOff(service)).capabilities()))
        return out

    def add(self, posts, project_id="", file=None) -> dict:
        if not isinstance(posts, list) or not posts or len(posts) > 50:
            raise ValueError("Give 1 to 50 posts, each with a service.")
        batch, files, rows = uuid.uuid4().hex[:12], {}, []
        for i, post in enumerate(posts):
            if not isinstance(post, dict) or post.get("service") not in ad.SERVICES:
                raise ValueError("Service must be one of: " + ", ".join(ad.SERVICES) + ".")
            path = post.get("file_path") or file
            if path not in files:
                files[path] = m.file_record(path)
            direct = self.adapters.get(post["service"])
            row = dict(id=uuid.uuid4().hex[:16], batch=batch, order=i, project_id=str(project_id or ""), service=post["service"],
                       surface="", route="direct" if direct and direct.ready() else "by_hand", account=None, file=files[path],
                       text={}, options={}, privacy="", mode="now", at="", zone="", state="draft", problem=None, approval=None,
                       attempts=[], receipt=None, handoff=None, next_try=None, progress=None, repost_of=None,
                       created=m.iso(self.now()))
            self._apply(row, {k: v for k, v in post.items() if k not in ("service", "file_path")})
            rows.append(row)
        for row in rows:  # all or none
            self.save(row)
        return dict(batch=batch, posts=[self.show(r) for r in rows])

    def _apply(self, row, fields):
        unknown = set(fields) - set(m.EDITABLE)
        if unknown:
            raise ValueError("These fields do not exist: " + ", ".join(sorted(unknown)) + ".")
        for name in ("text", "options"):
            if name in fields:
                if not isinstance(fields[name], dict):
                    raise ValueError(name + " must be an object.")
                merged = {**row[name], **fields[name]}
                row[name] = {k: v for k, v in merged.items() if v not in (None, "", [])}
        for name in ("privacy", "mode", "route", "zone", "surface"):
            if name in fields:
                row[name] = str(fields[name] or "")
        if row["mode"] not in m.MODES:
            raise ValueError("Mode must be one of: " + ", ".join(m.MODES) + ".")
        if row["route"] not in ("direct", "by_hand"):
            raise ValueError("Route must be direct or by_hand.")
        if row["route"] == "direct" and row["service"] not in self.adapters:
            raise ValueError(ad.SERVICES[row["service"]][0] + " can only be posted by hand.")
        if "file" in fields:
            row["file"] = m.file_record(fields["file"])
        if "at" in fields:
            row["at"] = m.parse_when(fields["at"], row["zone"]) if fields["at"] else ""
        if row["mode"] == "now":
            row["at"] = ""
        if row["route"] == "by_hand":
            if "account" in fields or not str((row["account"] or {}).get("id") or "named:").startswith("named:"):
                row["account"] = ad.account_name(fields.get("account"))
        elif not (row["account"] or {}).get("id") or "route" in fields or "account" in fields or (row["problem"] or {}).get("code") == "account_changed":
            row["account"] = self._account(row)

    def _account(self, row):
        try:
            got = self.adapters[row["service"]].inspect_account()
        except (m.Refused, m.Transient) as exc:
            row["problem"] = dict(code=getattr(exc, "code", "offline"), text=self._scrub(row, exc))
            return None
        row["problem"] = None
        return dict(id=got["id"], name=got["name"])

    def edit(self, row_id, fields) -> dict:
        with self.hold(row_id) as row:
            self._not_out(row, "changed")
            if not isinstance(fields, dict) or not fields:
                raise ValueError("Give the fields to change.")
            if row["state"] != "draft":
                row["problem"] = None
            self._apply(row, fields)
            self._drop_session(row)
            row.update(state="draft", approval=None, handoff=None, next_try=None)
            return self.show(self.save(row))

    def _not_out(self, row, word):
        if row["state"] in ("published", "processing", "unknown") or (row["state"] in ("scheduled", "needs_user") and row.get("receipt")):
            raise ValueError(f"This post is already with the service and can't be {word} here."
                             if row["state"] != "unknown" else "First find out whether this post went out.")
        if row["state"] == "cancelled":
            raise ValueError("This post was cancelled. Make a new one.")

    def _drop_session(self, row):
        row["remote"] = {}
        if self.get_key("imk_publish_session_" + row["id"]):
            self.set_key("imk_publish_session_" + row["id"], "")

    def checks(self, row) -> list:
        found = []
        if not (row.get("account") or {}).get("id"):
            found.append(dict(level="block", field="account", text=(row.get("problem") or {}).get("text") or "Say which account this is for."))
        if row["mode"] != "now" and not row["at"]:
            found.append(dict(level="block", field="at", text="Choose a time."))
        elif row["mode"] != "now" and row["state"] == "draft" and m.seconds(row["at"]) <= self.now():
            found.append(dict(level="block", field="at", text="That time has passed. Choose a new one."))
        if row["mode"] == "ducky" and row["route"] == "by_hand":
            found.append(dict(level="block", field="mode", text="Ducky can't post here by itself. Pick a reminder instead."))
        if row["mode"] == "reminder" and row["route"] == "direct":
            found.append(dict(level="block", field="mode", text="A reminder is for posting by hand. Pick another way."))
        return found + self.adapter(row).validate(row)

    def show(self, row) -> dict:
        out = m.view(row)
        out["service_label"] = ad.SERVICES[row["service"]][0]
        out["checks"] = self.checks(row) if row["state"] in ("draft", "failed") else []
        return out

    # ── approving ──────────────────────────────────────────
    def approve(self, row_id, fingerprint) -> dict:
        with self.hold(row_id) as row:
            self._not_out(row, "approved again")
            if fingerprint != m.fingerprint(row):
                raise ValueError("The post changed since you saw it. Look at it again and approve that.")
            blocks = [c["text"] for c in self.checks({**row, "state": "draft"}) if c["level"] == "block"]
            if blocks:
                raise ValueError(" ".join(blocks))
            twin = self._twin(row)
            if twin:
                raise ValueError(f"The same post for this account is already in the queue ({m.STATES[twin['state']].lower()}). "
                                 "Use Post again if you really want it twice.")
            row.update(state="scheduled" if row["mode"] in ("ducky", "reminder") else "approved", problem=None,
                       approval=dict(fingerprint=fingerprint, at=m.iso(self.now())))
            out = self.show(self.save(row))
        self.arm()
        return out

    def _twin(self, row):
        key = m.content_key(row)
        rows = self.rows()
        parents, family, one = {r["id"]: r.get("repost_of") for r in rows}, set(), row["id"]
        while one and one not in family:  # what this is a deliberate repeat of
            family.add(one)
            one = parents.get(one)
        return next((r for r in rows if r["id"] not in family and (r["state"] in m.LIVE or r.get("receipt")) and m.content_key(r) == key), None)

    # ── sending ────────────────────────────────────────────
    def send(self, row_id, early=False) -> dict:
        """Send one approved post. Anything that is not approved and due is left as it is."""
        with self.hold(row_id) as row:
            due = row["state"] == "approved" or (row["state"] == "scheduled" and not row.get("receipt") and row["mode"] == "ducky"
                                                 and (early or m.seconds(row["at"]) <= self.now()))
            if due:
                self._send(row)
            out = self.show(row)
        self.arm()
        return out

    def _send(self, row):
        adapter, job = self.adapter(row), Job(self, row)
        try:
            stat = Path(row["file"]["path"]).stat()
            same = m.sha256_file(row["file"]["path"]) == row["file"]["sha256"]
        except OSError:
            return self._end(row, "failed", "The file is no longer on this PC.", "file_missing")
        if not same:
            return self._withdraw(row, "The file changed after you approved it. Look at it and approve it again.", "file_changed")
        if (row.get("approval") or {}).get("fingerprint") != m.fingerprint(row):
            return self._withdraw(row, "This post was not approved as it is now.", "not_approved")
        if row["route"] == "by_hand":
            return self._end(row, "needs_user", "Post it yourself, then say it is posted.", "by_hand", handoff=adapter.handoff(row))
        job.stat = (stat.st_size, stat.st_mtime_ns)
        row["attempts"].append(dict(n=len(row["attempts"]) + 1, started=m.iso(self.now()), asked=False))
        row.update(state="sending", problem=None, next_try=None, progress=0)
        self.save(row)
        attempt = row["attempts"][-1]
        try:
            account = adapter.inspect_account()
            if account["id"] != row["account"]["id"]:
                return self._withdraw(row, f"Approved for “{row['account']['name']}”, but the saved key belongs to “{account['name']}”.", "account_changed")
            receipt = adapter.send(row, job)
        except m.Transient as exc:
            tries = row["tries"] = row.get("tries", 0) + 1
            if tries >= TRIES:
                row["tries"] = 0
                return self._end(row, "failed", self._scrub(row, exc), "gave_up")
            wait = max(exc.retry_after or 0, min(3600, 30 * 4 ** (tries - 1)) * random.uniform(.8, 1.2))
            attempt.update(ended=m.iso(self.now()), outcome="again", message=self._scrub(row, exc))
            row.update(state="approved", progress=None, next_try=m.iso(self.now() + wait),
                       problem=dict(code="trying_again", text=self._scrub(row, exc) + " Ducky tries again by itself."))
            return self.save(row)
        except m.Refused as exc:
            return self._end(row, "needs_user" if exc.needs_user else "failed", self._scrub(row, exc), exc.code)
        except Exception as exc:  # Lost, or a bug: after the asking nobody may assume it failed
            words = self._scrub(row, exc) if isinstance(exc, m.Lost) else "Something went wrong while sending."
            if not attempt["asked"]:
                return self._end(row, "failed", words, "error")
            self._end(row, "unknown", words + " It may have been posted.", "answer_lost")
            return self._reconcile(row)
        return self._posted(row, receipt)

    def _withdraw(self, row, words, code):
        return self._end(row, "draft", words, code, approval=None)

    def _posted(self, row, receipt, source="service"):
        row["tries"] = 0
        kept = {k: receipt.get(k) or "" for k in ("remote_id", "url", "visibility", "publish_at", "remote_state")}
        kept.update(posted_at=m.iso(self.now()), source=source, account=(row.get("account") or {}).get("name") or "",
                    file=row["file"]["name"], sha256=row["file"]["sha256"],
                    left_out=ad.left_out(self.adapter(row).validate(row)))
        self._drop_session(row)
        known = source == "service" and kept["remote_id"]
        self._end(row, "processing" if known else "published", receipt=kept)
        return self._status(row) if known else row

    # ── finding out ────────────────────────────────────────
    def _reconcile(self, row):
        """Ask the service what became of a post nobody got an answer for. Never sends."""
        try:
            got = self.adapter(row).reconcile(row, Job(self, row))
        except Exception:
            got = dict(found=None, note="The service could not be asked just now.")
        if got["found"]:
            row["attempts"][-1].update(outcome="posted", message=got["note"])
            return self._posted(row, got["found"])
        if got["found"] is False:
            row["attempts"][-1].update(outcome="failed", message=got["note"])
            return self._end(row, "failed", "Not posted. " + got["note"], "not_posted")
        row["problem"] = dict(code="answer_lost", text="It may have been posted. " + got["note"], candidates=got.get("candidates") or [])
        return self.save(row)

    def _status(self, row):
        try:
            state, changes, words = self.adapter(row).get_status(row)
        except Exception:
            return row  # the receipt stands; the service is asked again later
        if state == "missing":  # a fresh video can be missing from the list for a moment
            row["problem"] = dict(code="missing", text=words)
            return self.save(row)
        row["receipt"].update(changes, checked_at=m.iso(self.now()))
        if state == "inbox":
            return self._end(row, "needs_user", words, "finish_there", handoff=self.adapter(row).handoff(row))
        if state == "failed":  # the service dropped it, so this receipt is for nothing
            row["receipt"] = None
        seen, wanted = changes.get("visibility"), row.get("privacy")
        if state == "published" and seen and wanted and seen != wanted:
            words = f"It is posted as {seen}, not {wanted}. Change it on the service."
        return self._end(row, state, words, "remote_failed" if state == "failed" else "visibility" if words else "")

    def check(self, row_id) -> dict:
        """What the service says now about a post that is out, or may be."""
        with self.hold(row_id) as row:
            if row["state"] == "unknown":
                self._reconcile(row)
            elif row["route"] == "direct" and (row.get("receipt") or {}).get("remote_id") and row["state"] in (
                    "processing", "scheduled", "published", "needs_user"):
                self._status(row)
            return self.show(row)

    def resolve(self, row_id, posted, url="") -> dict:
        """The person looked: it is posted, or it is not."""
        with self.hold(row_id) as row:
            if row["state"] not in ("unknown", "needs_user"):
                raise ValueError("Only a post that needs you or may have been posted can be settled by hand.")
            if url and not str(url).lower().startswith(("https://", "http://")):
                raise ValueError("The link must start with https://.")
            if posted:
                if row.get("attempts"):
                    row["attempts"][-1].update(outcome="posted", message="You said it is posted.")
                self._posted(row, dict(row.get("receipt") or {}, url=str(url or "")), source="person")
            else:
                self._drop_session(row)
                self._end(row, "failed", "You said it is not posted.", "not_posted", receipt=None, handoff=None)
            return self.show(row)

    def retry(self, row_id) -> dict:
        """Send a post again that certainly did not go out. One that may have is only looked up."""
        with self.hold(row_id) as row:
            if row["state"] == "unknown":
                self._reconcile(row)
            elif row["state"] == "failed" or (row["state"] == "needs_user" and row["route"] == "direct" and not row.get("receipt")):
                row["state"], row["tries"] = "approved", 0
                self._send(row)
            out = self.show(row)
        self.arm()
        return out

    def retry_all(self, batch) -> list:
        """Only the failed posts of a batch, and a look at the unknown ones."""
        for row in self.rows(batch):
            if row["state"] in ("failed", "unknown"):
                try:
                    self.retry(row["id"])
                except Busy:
                    pass
        return [self.show(r) for r in self.rows(batch)]

    def cancel(self, row_id) -> dict:
        with self.hold(row_id) as row:
            self._not_out(row, "cancelled")
            self._drop_session(row)
            return self.show(self._end(row, "cancelled", approval=None))

    def repost(self, row_id) -> dict:
        """The same post once more, on purpose: a new draft that needs its own approval."""
        old = self.row(row_id)
        if old["state"] != "published":
            raise ValueError("Only something that is posted can be posted again.")
        row = {**copy.deepcopy(old), "id": uuid.uuid4().hex[:16], "batch": uuid.uuid4().hex[:12], "repost_of": old["id"],
               "created": m.iso(self.now()), "state": "draft", "mode": "now", "at": "", "attempts": [], "receipt": None,
               "approval": None, "problem": None, "handoff": None, "tries": 0, "remote": {}}
        return self.show(self.save(row))

    def metrics(self, row_id) -> dict:
        row = self.row(row_id)
        if row["route"] != "direct" or not (row.get("receipt") or {}).get("remote_id"):
            raise ValueError("Ducky can only read numbers of posts it sent itself.")
        rows = self.adapter(row).get_metrics(row)
        return dict(service=row["service"], url=row["receipt"]["url"], collected_at=m.iso(self.now()), window="since posting",
                    paid_and_organic="together", metrics=rows)

    # ── time ───────────────────────────────────────────────
    def _due(self, row):
        if row["state"] == "sending":
            return self.now() + TICK  # looked at again in case its sender died
        if row["state"] == "approved" and row.get("next_try"):
            return m.seconds(row["next_try"])
        if row["state"] == "scheduled" and not row.get("receipt"):
            return m.seconds(row["at"])
        return None

    def tick(self):
        """Send what is due, remind, and settle posts whose sender died."""
        for row in self.rows():
            due = self._due(row)
            if self.stopped.is_set():
                return
            if due is None or (row["state"] != "sending" and due > self.now()):
                continue
            try:
                late = self.now() - due > LATE
                if row["state"] == "scheduled" and (row["mode"] == "reminder" or late):
                    with self.hold(row["id"]) as mine:
                        if mine["state"] != "scheduled" or mine.get("receipt") or mine["at"] != row["at"]:
                            continue
                        if mine["mode"] == "reminder":
                            self._end(mine, "needs_user", "It is time. Post it yourself, then say it is posted.", "by_hand",
                                      handoff=self.adapter(mine).handoff(mine))
                        else:
                            self._withdraw(mine, "This PC was off or Ducky was closed at the time, so it was not posted. "
                                                 "Choose a new time or send it now.", "missed")
                elif row["state"] == "sending":
                    with self.hold(row["id"]):
                        pass
                else:
                    self.send(row["id"])
            except (Busy, ValueError):
                continue

    def arm(self):
        """Wake up for the next due post; no thread while nothing is waiting."""
        dues = [d for d in map(self._due, self.rows()) if d is not None]
        with self.guard:
            if self.timer:
                self.timer.cancel()
                self.timer = None
            if not dues or self.stopped.is_set():
                return
            self.timer = threading.Timer(min(TICK, max(.2, min(dues) - self.now())), self._wake)
            self.timer.daemon = True
            self.timer.start()

    def _wake(self):
        try:
            self.tick()
        finally:
            self.arm()

    def stop(self):
        self.stopped.set()
        with self.guard:
            if self.timer:
                self.timer.cancel()
                self.timer = None
