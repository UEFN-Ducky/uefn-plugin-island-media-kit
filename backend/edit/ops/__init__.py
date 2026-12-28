"""The precise edits beside the basic timeline actions. ``timeline.reduce`` runs them, so they share its
undo, revisions and checks; ``imk_edit_ops`` is the one call for people and agents."""
from __future__ import annotations

from copy import deepcopy
import inspect

from .. import timeline as tl
from . import align, assemble, structure, trim
from .common import affected
from .resolve import resolved

OPS = {**trim.OPS, **assemble.OPS, **structure.OPS}


def catalog():
    return {name: inspect.getdoc(fn) for name, fn in OPS.items()}


def run(state, action, payload, context, make_id=tl.uid):
    """Change ``state`` in place. Returns (selection, what happened): ranges that changed, the video's
    length before and after, and what the operation adds (applied, limited, speed…)."""
    before = deepcopy(dict(clips=state['clips'], lanes=state['lanes']))
    try:
        selection, info = OPS[action](state, payload, context, make_id)
    except KeyError as exc:
        raise ValueError('Give ' + str(exc.args[0]) + '. ' + inspect.getdoc(OPS[action])) from exc
    state['clips'] = tl.resolve(state['clips'])
    locked = {l['id'] for l in before['lanes'] if l.get('lock')}
    if locked:
        def held(rows):
            return {c['id']: c for c in rows if c['track'] in locked}
        if held(before['clips']) != held(state['clips']):
            raise ValueError('Track is locked')
    return selection, dict(info, ranges=affected(before, state), length_before=tl.duration(before), length_after=tl.duration(state))


def build(api, core, actions):
    from .. import migrate

    def imk_edit_ops(project_id: str = '', sequence_id: str = '', action: str = '', payload: dict = None,
                     context: dict = None, expected_revision: int = None, origin_id: str = '', dry_run: bool = False):
        """Precise edits: ripple, ripple_to, roll, slip, slide, insert, overwrite, append, replace, fit, lift,
        extract, paste_attributes, freeze, group, ungroup, link, unlink, detach_sound, resync, nest, adjustment,
        add_take, take, multicam. Linked picture and sound change together unless alone is true. Without an action it lists what each one takes. Amounts are seconds
        (delta) or whole frames with fps. Returns the changed ranges, the length before and after, and limited
        when the footage ended first. dry_run shows that without saving. Undo with imk_timeline_undo."""
        if not action:
            return dict(ok=True, actions=catalog())
        if action not in OPS:
            return dict(ok=False, code='invalid_edit', error='Unknown edit. Available: ' + ', '.join(OPS) + '.')
        if not dry_run:
            result = actions['imk_timeline_apply'](project_id=project_id, sequence_id=sequence_id, action=action, payload=payload,
                                                   context=context, expected_revision=expected_revision, origin_id=origin_id)
            if result.get('ok'):
                result.update(result.get('uiEffects') or {})
            return result
        try:
            found = actions['imk_timeline_get'](project_id=project_id, sequence_id=sequence_id)
            if not found.get('ok'):
                return found
            if expected_revision is not None and int(expected_revision) != found['revision']:
                return dict(ok=False, code='revision_conflict', error='The project changed. Reload before editing.', revision=found['revision'])
            result = tl.reduce(found['item'], action, payload, context)
            return dict(ok=True, dry_run=True, revision=found['revision'], selection=result['selection'], **result['uiEffects'])
        except (ValueError, KeyError, TypeError, ZeroDivisionError) as exc:
            return dict(ok=False, code='invalid_edit', error=str(exc))

    def imk_edit_resolved(project_id: str = '', sequence_id: str = ''):
        """A video as the export draws it: nested videos opened, adjustment clips as effects of what is below,
        detached sound on hidden tracks."""
        try:
            project = core.get_project(core.safe_id(project_id))
            if project is None:
                return dict(ok=False, code='not_found', error='Project not found.')
            seq = resolved(project['video'], sequence_id or project['video'].get('seqCur'))
            if seq is None:
                return dict(ok=False, code='not_found', error='Video not found.')
            return dict(ok=True, item=seq, revision=project['revision'], duration=tl.duration(seq))
        except ValueError as exc:
            return dict(ok=False, code='invalid_edit', error=str(exc))
    imk_edit_resolved.panel_only = True

    return dict(imk_edit_ops=imk_edit_ops, imk_edit_resolved=imk_edit_resolved, **align.build(api, core), **migrate.build(api, core, actions))
