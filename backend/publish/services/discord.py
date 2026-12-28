"""Discord: one message with the file into the channel of a webhook. The key is the webhook's address."""
from __future__ import annotations

import json
import re

from ..model import Lost, Refused, scrub
from .base import Connector, multipart, parse, words

HOOK = re.compile(r"^https://(?:\w+\.)?discord(?:app)?\.com/api/(?:v\d+/)?webhooks/(\d+)/([\w-]+)/?$")
MB = 1024 * 1024


class Discord(Connector):
    name = "discord"
    base = "https://discord.com/api/v10"
    limit = 2000
    scopes = ("one channel's webhook",)
    docs = "https://docs.discord.com/developers/resources/webhook"
    checked = "Compared with Discord's documentation. Tested against a local stand-in only."
    agent = "DiscordBot (https://discord.com, 1.0)"

    def _hook(self):
        saved = self.saved()
        if not saved:
            raise Refused("Save the channel's webhook address in Settings → Island Media Kit first.", "no_key")
        got = HOOK.match(saved)
        if not got:
            raise Refused("The Discord key must be a webhook address of a channel.", "bad_key")
        return f"{self.base}/webhooks/{got.group(1)}/{got.group(2)}"

    def secrets(self):
        got = HOOK.match(self.saved())
        return [self.saved()] + ([got.group(2)] if got else [])

    def _get(self, path=""):
        status, _, raw = self.http("GET", self._hook() + path, {"User-Agent": self.agent})
        return status, parse(raw), raw

    def refuse(self, status, raw):
        if status in (401, 404):
            return Refused("The Discord webhook no longer exists. Save a new one.", "auth_expired")
        if status == 413:
            return Refused("The file is too big for this Discord server.", "too_big")
        return Refused("Discord turned it down: " + scrub(parse(raw).get("message") or f"error {status}", self.secrets()), str(status))

    def inspect_account(self):
        status, got, raw = self._get()
        if status != 200:
            raise self.refuse(status, raw)
        return dict(id=f"{got.get('id')}:{got.get('channel_id')}", name=str(got.get("name") or "Webhook"), guild=str(got.get("guild_id") or ""))

    def more_checks(self, row, text, options):
        if row["file"]["bytes"] > 20 * MB:
            return [dict(level="review", field="file", text="The file is over 20 MB. Only servers with boosts take it.")]
        return []

    def send(self, row, job):
        guild = self.inspect_account()["guild"]
        with open(row["file"]["path"], "rb") as fh:
            kind, body = multipart(dict(payload_json=json.dumps(dict(content=words(row), allowed_mentions=dict(parse=[])))),
                                   "files[0]", row["file"]["name"], row["file"]["mime"], fh.read())
        job.progress(0)
        job.asking()
        status, _, raw = self.http("POST", self._hook() + "?wait=true", {"User-Agent": self.agent, "Content-Type": kind}, body, posts=True)
        if status != 200:
            raise self.refuse(status, raw)
        got = parse(raw)
        if not got.get("id"):
            raise Lost("Discord gave no message id.")
        return dict(remote_id=str(got["id"]), url=f"https://discord.com/channels/{guild or '@me'}/{got.get('channel_id')}/{got['id']}",
                    visibility="public", remote_state="posted")

    def reconcile(self, row, job):
        return dict(found=None, note="A webhook can't read the channel. Look there before you post it again.")

    def get_status(self, row):
        status, _, raw = self._get("/messages/" + row["receipt"]["remote_id"])
        if status == 404:
            return "missing", {}, "The message is no longer in the channel."
        if status != 200:
            raise self.refuse(status, raw)
        return "published", {}, ""
