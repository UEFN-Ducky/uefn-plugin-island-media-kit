"""Island Media Kit timeline registry. Root registers returned tools/RPCs/nodes.
No registration side effects. History is scoped to plugin data scope, project and UI
session origin; source resets on project/sequence switching. Host changesets remain
core-owned and independent from editor undo. Root alone runs integration checks.
"""
from copy import deepcopy
from threading import RLock
import time
from . import timeline as tl
from . import trailer as trailer_module
from .ops import OPS
from .presets import SK, presets

ACTIONS = ('clip_patch','trim_left','trim_right','move','split','delete','duplicate','close_gap',
           'marker_add','marker_remove','range_in','range_out','range_clear','track_toggle',
           'place_media','place_text','remove_media','effect','transition','filter','aspect','target','mode','attest')
SEQUENCE_ACTIONS = ('new','switch','delete','rename','tag')

def build(api, core):
    histories = {}
    mutex = RLock()

    def failure(exc):
        return dict(ok=False,error=str(exc),code='invalid_edit')

    def scope_key(project_id, origin_id):
        scope = api.data.scope()
        if scope.get('readOnly'):
            raise PermissionError('Plugin data scope is read-only')
        return (scope.get('kind'), (scope.get("spaceId") or scope.get("teamId")), project_id, origin_id or 'default')

    def get_history(key, sequence_id):
        h = histories.get(key)
        if h is None or h['sequence_id'] != sequence_id:
            h = dict(sequence_id=sequence_id,hist=[],fut=[],burst_until=0)
            histories[key] = h
        return h

    def select_video(doc, sequence_id):
        v = deepcopy(doc.get('video') or {})
        if not v.get('seqs'):
            v = tl.normalize_video(v)
        if sequence_id and sequence_id != v.get('seqCur'):
            # Explicit sequence tools target that sequence without changing current UI selection.
            sequences = tl.sequence_list(v)
            q = next((x for x in sequences if x['id'] == sequence_id), None)
            if q is None:
                raise ValueError('Unknown sequence')
            active = deepcopy(v)
            target = tl.load_sequence(v,sequences,q)
            return target,active
        return v,None

    def merge_video(doc, target, active=None):
        target['seqs'] = tl.sequence_list(target)
        if active is not None:
            active['seqs'] = target['seqs']
            active['media'] = deepcopy(target.get('media',[]))
            active['exports'] = deepcopy(target.get('exports',{}))
            active['clips'] = [c for c in active['clips'] if not c.get('mediaId') or tl.media(active,c['mediaId'])]
            target = active
        doc['video'] = target
        return doc

    def invalidate(v, previous_mode=None):
        # Approved repair: source stored readiness after edits with no invalidation.
        exports = dict(v.get('exports') or {})
        exports.pop(v.get('vMode','trailer'),None)
        if previous_mode:
            exports.pop(previous_mode,None)
        v['exports'] = exports

    def imk_edit_presets():
        """Read all exact source timeline, text, effect, transition and filter presets."""
        return dict(ok=True,item=presets())

    def imk_timeline_get(project_id='', sequence_id='', origin_id=''):
        """Read a hydrated sequence and its transient undo/redo availability."""
        try:
            project_id=core.safe_id(project_id)
            with mutex:
                doc=core.get_project(project_id)
                if doc is None:
                    return dict(ok=False,error='Project unavailable',code='not_found')
                v,_=select_video(doc,sequence_id)
                # Read-only scope may be read; do not create or mutate stored records.
                scope=api.data.scope()
                key=(scope.get('kind'),(scope.get("spaceId") or scope.get("teamId")),project_id,origin_id or 'default')
                h=histories.get(key) or {}
                if h.get('sequence_id')!=v.get('seqCur'):
                    h={}
                return dict(ok=True,item=v,revision=doc.get('revision'),duration=tl.duration(v),
                            undo_count=len(h.get('hist',[])),redo_count=len(h.get('fut',[])))
        except (ValueError,KeyError,TypeError,PermissionError) as exc:
            return failure(exc)

    def imk_timeline_apply(project_id='', sequence_id='', action='', payload=None, context=None,
                           expected_revision=0, origin_id=''):
        """Apply one exact source edit transaction. context carries selection/tNow/snap/pps/ripple.
        Gesture previews stay in the panel; submit one delta relative to the original baseline.
        Inspector calls within 600ms share one undo entry. Locked tracks refuse edits.
        """
        if action not in ACTIONS and action not in OPS:
            return dict(ok=False,error='Unknown timeline action',code='invalid_edit')
        try:
            project_id=core.safe_id(project_id)
            if not isinstance(payload or {},dict) or not isinstance(context or {},dict):
                raise ValueError('payload and context must be objects')
            with mutex:
                key=scope_key(project_id,origin_id)
                capture={}
                def mutate(doc):
                    v,active=select_video(doc,sequence_id)
                    h=get_history(key,v.get('seqCur'))
                    old=tl.snapshot(v)
                    result=tl.reduce(v,action,payload,context)
                    new=result['state']
                    if new == v:
                        capture.update(result=result,history=deepcopy(h),changed=False)
                        return doc
                    invalidate(new,v.get('vMode') if action=='mode' else None)
                    proposed=deepcopy(h)
                    effect=result['historyEffect']
                    now=time.monotonic()
                    if effect!='none':
                        if effect!='burst' or now >= proposed['burst_until']:
                            proposed['hist'].append(old)
                            if effect=='edit' and len(proposed['hist'])>150:
                                proposed['hist'].pop(0)
                            proposed['fut']=[]
                        proposed['burst_until']=now+.6 if effect=='burst' else 0
                    capture.update(result=result,history=proposed,changed=True)
                    return merge_video(doc,new,active)
                response=core.mutate(project_id,expected_revision,'imk_timeline_'+action,mutate,origin_id=origin_id)
                if response.get('ok') and capture:
                    histories[key]=capture['history']
                    response.update(selection=capture['result']['selection'],
                                    uiEffects=capture['result']['uiEffects'],
                                    historyEffect=capture['result']['historyEffect'],
                                    undo_count=len(capture['history']['hist']),
                                    redo_count=len(capture['history']['fut']))
                return response
        except (ValueError,KeyError,TypeError,PermissionError,ZeroDivisionError) as exc:
            return failure(exc)

    def history_action(direction, project_id='', sequence_id='', expected_revision=0, origin_id=''):
        try:
            project_id=core.safe_id(project_id)
            with mutex:
                key=scope_key(project_id,origin_id)
                capture={}
                def mutate(doc):
                    v,active=select_video(doc,sequence_id)
                    h=deepcopy(get_history(key,v.get('seqCur')))
                    take='hist' if direction=='undo' else 'fut'
                    give='fut' if direction=='undo' else 'hist'
                    if not h[take]:
                        raise ValueError('Nothing to '+direction)
                    target=h[take].pop()
                    # Lock repair: disallow changing currently locked tracks via old snapshot.
                    locked={l['id'] for l in v['lanes'] if l.get('lock')}
                    for track in locked:
                        before=[c for c in v['clips'] if c['track']==track]
                        after=[c for c in target['clips'] if c['track']==track]
                        if before!=after:
                            raise ValueError('Track is locked')
                    h[give].append(tl.snapshot(v))
                    h['burst_until']=0
                    v.update(deepcopy(target))
                    tl.validate(v)
                    invalidate(v)
                    capture.update(history=h)
                    return merge_video(doc,v,active)
                result=core.mutate(project_id,expected_revision,'imk_timeline_'+direction,mutate,origin_id=origin_id)
                if result.get('ok'):
                    histories[key]=capture['history']
                    result.update(selection=[],undo_count=len(capture['history']['hist']),
                                  redo_count=len(capture['history']['fut']))
                return result
        except (ValueError,KeyError,TypeError,PermissionError) as exc:
            return failure(exc)

    def imk_timeline_undo(project_id='',sequence_id='',expected_revision=0,origin_id=''):
        """Undo a source editor transaction, including media needed by restored clips."""
        return history_action('undo',project_id,sequence_id,expected_revision,origin_id)

    def imk_timeline_redo(project_id='',sequence_id='',expected_revision=0,origin_id=''):
        """Redo a source editor transaction."""
        return history_action('redo',project_id,sequence_id,expected_revision,origin_id)

    def imk_timeline_history_clear(project_id='',origin_id=''):
        """Clear transient source history when a project is opened or its UI session ends."""
        try:
            project_id=core.safe_id(project_id)
            with mutex:
                key=scope_key(project_id,origin_id)
                histories.pop(key,None)
            return dict(ok=True)
        except (ValueError,PermissionError) as exc:
            return failure(exc)

    def imk_sequence_apply(project_id='',action='',payload=None,expected_revision=0,origin_id=''):
        """Create/switch/delete/rename/tag a source sequence. Delete confirmation belongs to caller.
        Source gameplay/trailer defaults, names, migration and current-sequence flushing are preserved.
        """
        if action not in SEQUENCE_ACTIONS:
            return dict(ok=False,error='Unknown sequence action',code='invalid_edit')
        try:
            project_id=core.safe_id(project_id)
            if not isinstance(payload or {},dict):
                raise ValueError('payload must be an object')
            with mutex:
                key=scope_key(project_id,origin_id)
                capture={}
                def mutate(doc):
                    v=deepcopy(doc.get('video') or {})
                    if not v.get('seqs'):
                        v=tl.normalize_video(v)
                    result=tl.sequence_action(v,action,payload)
                    if action in ('delete','tag'):
                        exports=dict(result['state'].get('exports') or {})
                        old=next((q for q in tl.sequence_list(v) if q['id']==(payload or {}).get('sequence_id',v.get('seqCur'))),{})
                        exports.pop(old.get('vMode'),None)
                        if action=='tag':
                            exports.pop((payload or {}).get('mode'),None)
                        result['state']['exports']=exports
                    capture.update(result)
                    doc['video']=result['state']
                    return doc
                response=core.mutate(project_id,expected_revision,'imk_sequence_'+action,mutate,origin_id=origin_id)
                if response.get('ok') and capture:
                    if capture.get('resetHistory'):
                        histories.pop(key,None)
                    response.update(uiEffects=dict(pause=True,seek=0,selection=[],zoomFit=True)
                                    if capture.get('resetHistory') else {})
                return response
        except (ValueError,KeyError,TypeError,PermissionError) as exc:
            return failure(exc)

    def imk_timeline_preview(state=None,action='',payload=None,context=None):
        """Run a pure edit for gesture preview or diagnostics without persisting project state."""
        try:
            if not isinstance(state,dict):
                raise ValueError('Timeline state required')
            return dict(ok=True,**tl.reduce(state,action,payload,context))
        except (ValueError,KeyError,TypeError,ZeroDivisionError) as exc:
            return failure(exc)

    def imk_timeline_selection(project_id='',sequence_id='',action='replace',payload=None,current=None):
        """Select/toggle/add/all/clear clips, including locked clips as in the source."""
        try:
            doc=core.get_project(core.safe_id(project_id))
            if doc is None:
                return dict(ok=False,error='Project unavailable',code='not_found')
            v,_=select_video(doc,sequence_id)
            return dict(ok=True,selection=tl.select_clips(v,action,payload,current or []))
        except (ValueError,KeyError,TypeError,PermissionError) as exc:
            return failure(exc)

    def imk_timeline_navigation(project_id='',sequence_id='',action='seek',time=0,context=None):
        """Query exact source seek/snap/edit/frame navigation without persisting transient playback."""
        try:
            doc=core.get_project(core.safe_id(project_id))
            if doc is None:
                return dict(ok=False,error='Project unavailable',code='not_found')
            v,_=select_video(doc,sequence_id)
            if (context or {}).get('pps',40)<=0:
                raise ValueError('pps must be positive')
            return dict(ok=True,time=tl.navigation(v,action,time,context),edit_points=tl.edit_points(v))
        except (ValueError,KeyError,TypeError,PermissionError,ZeroDivisionError) as exc:
            return failure(exc)

    def voiceover_place(project_id='', sequence_id='', media_id='', at=None, origin_id=''):
        """Put a voice-over line on a sequence's voice-over track (created under the main track when
        missing) at ``at`` seconds, or after the last line. One undoable timeline step; the voice-over
        tools call it when they are given a sequence or a time."""
        try:
            project_id=core.safe_id(project_id)
            with mutex:
                key=scope_key(project_id,origin_id)
                capture={}
                def mutate(doc):
                    v,active=select_video(doc,sequence_id)
                    h=get_history(key,v.get('seqCur'))
                    old=tl.snapshot(v)
                    new,clip_id=tl.place_voiceover(v,media_id,at)
                    invalidate(new)
                    proposed=deepcopy(h)
                    proposed['hist'].append(old)
                    if len(proposed['hist'])>150:
                        proposed['hist'].pop(0)
                    proposed['fut']=[]
                    proposed['burst_until']=0
                    clip=next(c for c in new['clips'] if c['id']==clip_id)
                    capture.update(history=proposed,clip_id=clip_id,start=clip['start'],track=clip['track'],sequence_id=v.get('seqCur'))
                    return merge_video(doc,new,active)
                response=dict(ok=False,code='not_found',error='Project unavailable')
                for _attempt in range(3):
                    doc=core.get_project(project_id)
                    if doc is None:
                        break
                    response=core.mutate(project_id,doc.get('revision'),'imk_voiceover_place',mutate,origin_id=origin_id)
                    if response.get('code')!='revision_conflict':
                        break
                if response.get('ok') and capture:
                    histories[key]=capture['history']
                    response.update(clip_id=capture['clip_id'],start=capture['start'],track=capture['track'],sequence_id=capture['sequence_id'],
                                    undo_count=len(capture['history']['hist']),redo_count=len(capture['history']['fut']))
                return response
        except (ValueError,KeyError,TypeError,PermissionError) as exc:
            return failure(exc)
    # The voice-over tools (media module) place lines through this, so placement shares the timeline's history.
    core.voiceover_place=voiceover_place

    def speak_plan_lines(project_id, stored):
        """Give every voice-over line of a plan its audio: a line whose words and voice were already
        spoken in this project reuses that media row, the others are spoken now. Returns
        (plan, number spoken); raises ValueError with the voice's own message when one fails."""
        lines=[dict(l) for l in (stored.get('voiceover') or []) if isinstance(l,dict) and str(l.get('text') or '').strip()]
        if not lines:
            return stored,0
        doc=core.get_project(project_id) or {}
        rows=[m for m in (doc.get('video') or {}).get('media',[]) if m.get('kind')=='audio' and isinstance(m.get('vo'),dict)]
        brief=stored.get('brief') or {}
        speak=getattr(core,'voiceover_line',None)
        spoken=0
        for line in lines:
            voice=str(line.get('voice') or brief.get('voice') or '')
            text=str(line['text']).strip()
            row=next((m for m in rows if m['id']==line.get('media_id') and m['vo'].get('text')==text),None) or \
                next((m for m in rows if m['vo'].get('text')==text and m['vo'].get('voice')==voice and m['vo'].get('source')=='tts'),None)
            if row is None:
                if speak is None:
                    raise ValueError('Voice-overs are unavailable: the media module is not loaded')
                made=speak(project_id,text,voice)
                if not made.get('ok'):
                    raise ValueError('Voice-over line "'+text[:40]+'": '+str(made.get('error') or 'could not be spoken'))
                row=made['item']
                rows.append(row)
                spoken+=1
            line['media_id']=row['id']
            line['voice']=voice
        return dict(stored,voiceover=lines),spoken

    def trailer_key(project_id, sequence_id):
        return 'trailer.'+project_id+'.'+(sequence_id or 'current')

    def imk_trailer_plan(project_id='', sequence_id='', brief=None, target=24, seed=0, media_ids=None, draft=None, origin_id=''):
        """Plan an Auto Trailer from a sequence's analysed footage: sections (hook, features, action
        montage, end card) with length, cut cadence, energy, transition, text and the picked shots.
        brief = {title, idea, island_code, style:{type,mood,look}, logo_media_id, music_media_id}.
        Pass ``draft`` (your own or an LLM's plan) to have it validated and completed; a new seed
        re-picks the shots. The stored plan is returned; nothing is placed until imk_trailer_build.
        """
        try:
            project_id=core.safe_id(project_id)
            if not isinstance(brief or {},dict) or not isinstance(draft or {},dict) or not isinstance(media_ids or [],list):
                raise ValueError('brief and draft must be objects, media_ids a list')
            with mutex:
                doc=core.get_project(project_id)
                if doc is None:
                    return dict(ok=False,error='Project unavailable',code='not_found')
                v,_=select_video(doc,sequence_id)
                result=trailer_module.plan(v,brief,target,seed,media_ids,draft)
                result['sequence_id']=v.get('seqCur')
                if not api.data.scope().get('readOnly'):
                    api.data.put(trailer_key(project_id,v.get('seqCur')),result)
                return dict(ok=True,item=result,revision=doc.get('revision'))
        except (ValueError,KeyError,TypeError,PermissionError,ZeroDivisionError) as exc:
            return failure(exc)

    def imk_trailer_get(project_id='', sequence_id=''):
        """Read the Auto Trailer plan last stored for a sequence (null when none was planned)."""
        try:
            project_id=core.safe_id(project_id)
            with mutex:
                doc=core.get_project(project_id)
                if doc is None:
                    return dict(ok=False,error='Project unavailable',code='not_found')
                v,_=select_video(doc,sequence_id)
                return dict(ok=True,item=api.data.get(trailer_key(project_id,v.get('seqCur'))),revision=doc.get('revision'))
        except (ValueError,KeyError,TypeError,PermissionError,ZeroDivisionError) as exc:
            return failure(exc)

    def imk_trailer_build(project_id='', sequence_id='', plan=None, expected_revision=0, origin_id='', new_sequence=False, name=''):
        """Lay an Auto Trailer plan on a sequence: shots on the main track with the look, effects and
        transitions, section text on an overlay lane, the end card (title, island code, logo) and the
        music bed. Replaces the sequence's clips in one undoable step. ``plan`` defaults to the stored plan.
        A plan with voice-over lines (brief.ai_voiceover) has each line spoken first, with its own voice
        or brief.voice, stored as a voice-over line and placed at its time on the voice-over track;
        the music ducks under it.
        """
        try:
            project_id=core.safe_id(project_id)
            if plan is not None and not isinstance(plan,dict):
                raise ValueError('plan must be an object')
            spoken=0
            doc=core.get_project(project_id)
            if doc is None:
                return dict(ok=False,error='Project unavailable',code='not_found')
            v0,_=select_video(doc,'' if new_sequence else sequence_id)
            source=plan if isinstance(plan,dict) else (None if new_sequence else api.data.get(trailer_key(project_id,v0.get('seqCur'))))
            if isinstance(source,dict) and source.get('sections') and source.get('voiceover'):
                checked=trailer_module.plan(v0,source.get('brief'),source.get('target',24),source.get('seed',0),None,source)
                if checked.get('voiceover'):
                    # Speaking is slow and stores audio, so a stale revision is refused before it starts.
                    if expected_revision is None or int(expected_revision)!=int(doc.get('revision',0)):
                        return dict(ok=False,code='revision_conflict',error='The project changed. Reload before editing.',revision=doc.get('revision'))
                    plan,spoken=speak_plan_lines(project_id,checked)
                    if spoken:
                        expected_revision=(core.get_project(project_id) or {}).get('revision')
            with mutex:
                key=scope_key(project_id,origin_id)
                capture={}
                def mutate(doc):
                    if new_sequence:
                        # The video is created only now, when the person presses Create: never earlier.
                        mode='gameplay' if ((plan or {}).get('kind')=='gameplay_video' or ((plan or {}).get('brief') or {}).get('video_type')=='gameplay_video') else 'trailer'
                        base=deepcopy(doc.get('video') or {})
                        if not base.get('seqs'):
                            base=tl.normalize_video(base)
                        created=tl.sequence_action(base,'new',dict(mode=mode))['state']
                        if name:
                            for q in created.get('seqs',[]):
                                if q.get('id')==created.get('seqCur'):
                                    q['name']=str(name)[:60]
                        doc['video']=created
                        v,active=select_video(doc,created.get('seqCur'))
                    else:
                        v,active=select_video(doc,sequence_id)
                    stored=plan if isinstance(plan,dict) else api.data.get(trailer_key(project_id,v.get('seqCur')))
                    if not isinstance(stored,dict) or not stored.get('sections'):
                        raise ValueError('No trailer plan for this sequence: call imk_trailer_plan first')
                    # Re-validated against the media rows as they are now, then laid out.
                    checked=trailer_module.plan(v,stored.get('brief'),stored.get('target',24),stored.get('seed',0),None,stored)
                    checked['sequence_id']=v.get('seqCur')
                    h=get_history(key,v.get('seqCur'))
                    old=tl.snapshot(v)
                    new=trailer_module.apply(v,checked,tl.uid)
                    tl.validate(new)
                    invalidate(new)
                    proposed=deepcopy(h)
                    proposed['hist'].append(old)
                    if len(proposed['hist'])>150:
                        proposed['hist'].pop(0)
                    proposed['fut']=[]
                    proposed['burst_until']=0
                    capture.update(history=proposed,plan=checked,clips=len(new['clips']),duration=tl.duration(new),sequence_id=v.get('seqCur'))
                    api.data.put(trailer_key(project_id,v.get('seqCur')),checked)
                    return merge_video(doc,new,active)
                response=core.mutate(project_id,expected_revision,'imk_trailer_build',mutate,origin_id=origin_id)
                if response.get('ok') and capture:
                    histories[key]=capture['history']
                    response.update(plan=capture['plan'],clips=capture['clips'],duration=capture['duration'],sequence_id=capture['sequence_id'],
                                    undo_count=len(capture['history']['hist']),redo_count=len(capture['history']['fut']),
                                    voiceover_lines=len(capture['plan'].get('voiceover') or []),voiceover_spoken=spoken)
                return response
        except (ValueError,KeyError,TypeError,PermissionError,ZeroDivisionError) as exc:
            return failure(exc)

    registry = {
        'imk_trailer_plan':imk_trailer_plan,'imk_trailer_get':imk_trailer_get,'imk_trailer_build':imk_trailer_build,
        'imk_timeline_selection':imk_timeline_selection,'imk_timeline_navigation':imk_timeline_navigation,
        'imk_edit_presets':imk_edit_presets,'imk_timeline_get':imk_timeline_get,
        'imk_timeline_apply':imk_timeline_apply,'imk_timeline_preview':imk_timeline_preview,
        'imk_timeline_undo':imk_timeline_undo,'imk_timeline_redo':imk_timeline_redo,
        'imk_timeline_history_clear':imk_timeline_history_clear,'imk_sequence_apply':imk_sequence_apply}
    def action_wrapper(action):
        def call(project_id='',sequence_id='',payload=None,context=None,expected_revision=0,origin_id=''):
            return imk_timeline_apply(project_id,sequence_id,action,payload,context,expected_revision,origin_id)
        call.__name__='imk_timeline_'+action
        call.__doc__='Apply source timeline '+action+'; uses common payload/context transaction contract.'
        return call
    def sequence_wrapper(action):
        def call(project_id='',payload=None,expected_revision=0,origin_id=''):
            return imk_sequence_apply(project_id,action,payload,expected_revision,origin_id)
        call.__name__='imk_sequence_'+action
        call.__doc__='Apply source sequence '+action+' through the shared project coordinator.'
        return call
    for action in ACTIONS:
        registry['imk_timeline_'+action]=action_wrapper(action)
    for action in SEQUENCE_ACTIONS:
        registry['imk_sequence_'+action]=sequence_wrapper(action)
    return registry
