"""Generated music, sound effects and script-to-voice lines for Island Media Kit.

``build(api, core, actions)`` returns the tools ``imk_music_generate``, ``imk_sfx_generate``,
``imk_voice_script`` and ``imk_voices``; the plugin's backend registers them.
"""
from .tools import build

__all__ = ["build"]
