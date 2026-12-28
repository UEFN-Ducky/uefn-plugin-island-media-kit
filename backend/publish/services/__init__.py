"""The services Ducky can post to directly. Each is off until the person saves a key for it;
without one, and for every other service, the person posts by hand."""
from __future__ import annotations

from .base import SERVICES, Connector, HandOff, Http
from .bluesky import Bluesky
from .discord import Discord
from .linkedin import LinkedIn
from .meta import Facebook, Instagram
from .tiktok import TikTok
from .x import X
from .youtube import YouTube

CONNECTORS = (YouTube, Instagram, Facebook, TikTok, X, LinkedIn, Bluesky, Discord)
SECRET_IDS = {c.name: "imk_publish_key_" + c.name for c in CONNECTORS}


def build_adapters(get_key) -> dict:
    return {c.name: c(get_key) for c in CONNECTORS}


def account_name(value) -> dict:
    """The account the person names for a post they make by hand."""
    name = str((value or {}).get("name") if isinstance(value, dict) else value or "").strip()[:80]
    return dict(id="named:" + name.lower() if name else "", name=name)


def left_out(checks) -> list:
    """What the person wrote and this service does not get."""
    return [c["field"] for c in checks if c.get("left_out")]
