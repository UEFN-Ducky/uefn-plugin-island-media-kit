"""Editing tools for agents: briefs, recipes, openings and the check of a cut."""


def build(api, core, actions):
    # Imported here: the trailer planner reads this package's recipes while the edit package is still loading.
    from . import story
    return dict(story.build(api, core))
