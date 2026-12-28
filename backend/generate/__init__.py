"""Generation studio: shots made again by connected makers, with their price, takes and rights."""
from . import jobs


def build(api, core, actions) -> dict:
    return jobs.build(api, core, actions)
