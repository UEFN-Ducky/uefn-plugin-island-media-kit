"""Editing tools for agents: briefs, recipes, openings, the check of a cut, and many edits as one."""


def build(api, core, actions):
    # Imported here: the trailer planner reads this package's recipes while the edit package is still loading.
    from . import batch, story
    return dict(story.build(api, core), **batch.build(api, core, actions))
