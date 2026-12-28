"""Generation studio: storyboards, and shots made again by connected makers with their price, takes and rights."""
import functools

from . import jobs, story


def build(api, core, actions) -> dict:
    made = jobs.build(api, core, actions, rules=functools.partial(story.rules, api.data))
    made.update(story.build(api, core, dict(made)))
    return made
