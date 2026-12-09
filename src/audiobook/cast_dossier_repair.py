"""Refresh source-bound dialogue attribution and character dossiers after a replan."""
from contextlib import contextmanager, ExitStack
from copy import deepcopy

from . import cast_actor, cast_analysis
from .core import Error, fault, key, loadjson, writejson
from .dialogue_identity import for_rules
from .full_cast import Analysis
from .local_text import DecisionSession
from .planner import CAST_SOURCE_VOICE_FIT, SHARED_SPEECH_RULES


def pending_roles(plan):
    roles = plan.get('full_cast',{}).get('dossiers',{})
    return sorted(role for role,row in roles.items() if any(
        issue['reason']=='evidence_changed' for issue in row.get('biography',{}).get('unresolved',())))


def pending_attributions(plan):
    return plan.get('full_cast',{}).get('analysis',{}).get('pending_attributions',[])


def pending_refresh(plan, *, voice_only_roles=None):
    roles = set(pending_roles(plan))
    if voice_only_roles is None:
        attributions = pending_attributions(plan)
    else:
        roles.update(voice_only_roles)
        attributions = []
    if roles or attributions:
        return {'state':'pending','roles':sorted(roles),
                **({'attributions':attributions} if attributions else {})}
    return None


def reading_layout(plan):
    """Capture the printed reading and source ownership across a voice-only repair."""
    units = []
    for unit in plan['utterances']:
        cast = unit.get('cast') or {}
        if cast.get('kind')!='vocal_reaction':
            units.append((unit['text'],cast.get('kind'),cast.get('speaker'),cast.get('reading_parts')))
    quotes = [(quote['id'],quote['parts'],quote['speaker'],quote['kind'])
              for quote in plan.get('full_cast',{}).get('quotation_fragments',())]
    return key([units,quotes])


def checkpoint_binding(doc, config, rules, profile):
    return key([doc,rules,config,profile])


def saved_progress(store, job):
    from .cast_setup import active

    plan = job['plan']
    profile = (active(store) or {}).get('identity')
    binding = checkpoint_binding(job['document'],plan['policy']['full_cast'],plan['rule_revision'],profile)
    repair = job['cast_dossier_refresh']
    if repair.get('voice_only'):
        binding = key([binding,repair['roles']])
    progress = cast_analysis.saved_progress(store.path(job)/'cast-dossier-repair.json',
                                            job['document']['source_sha256'],binding=binding)
    progress['roles_to_refresh'] = len(repair['roles'])
    if repair.get('attributions'):
        progress['attributions_to_refresh'] = len(repair['attributions'])
    return progress


def review_pending(runtime,analysis,pending,receipt,context,save,progress):
    """Review only the occurrences not covered by the saved analysis."""
    from .local_text import ContextLimit, DecisionTimeout

    pending = set(pending)
    targets = [row for row in cast_analysis.targets(analysis) if row['id'] in pending]
    if {row['id'] for row in targets}!=pending:
        raise Error('cast_analysis_receipt','The eligible speaker targets changed during cast repair.')
    cast_analysis.apply(analysis,{**receipt,'sha256':key(receipt)})
    passages = cast_analysis.Passages(analysis)
    proposals = receipt.setdefault('proposals',{})
    done = set(proposals)|set(receipt['oversized'])
    def propose(batch,padding=1800):
        try:
            run,choices = cast_analysis.propose_attributions(runtime,passages,batch,padding,context)
        except (ContextLimit,DecisionTimeout) as error:
            if isinstance(error,DecisionTimeout) and (len(batch)==1 or runtime.exhausted):
                raise
            if len(batch)>1:
                middle = len(batch)//2
                propose(batch[:middle],padding)
                propose(batch[middle:],padding)
            elif padding:
                propose(batch,0)
            else:
                receipt['oversized'].append(batch[0]['id'])
                save('after_cast_repair_proposal')
            return
        receipt['runs'].append(run)
        proposals.update(choices)
        save('after_cast_repair_proposal')

    missing = [row for row in targets if row['id'] not in done]
    if missing:
        progress('proposals',len(proposals)+len(receipt['oversized'])+len(missing))
        width = min(48,max(1,context//128))
        for start in range(0,len(missing),width):
            propose(missing[start:start+width])
    unchecked = [(row,proposals[row['id']]['speaker']) for row in targets
                 if row['id'] in proposals and row['id'] not in receipt['decisions']]
    if unchecked:
        progress('verification',len(receipt['decisions'])+len(unchecked))
        for start in range(0,len(unchecked),6):
            cast_analysis.verify_attributions(runtime,passages,unchecked[start:start+6],context,receipt)
            save('after_cast_repair_verification')


def refresh(store, doc, config, rules, checkpoint, *, actor_roles=()):
    """Reuse unchanged speaker decisions and character evidence packets."""
    from . import cast_embeddings, cast_listener, embedding_setup
    from .cast_setup import active, verified_recipe, verify_cache
    from .local_text import LocalTextRuntime

    original = config.get('analysis')
    if not original:
        raise Error('cast_analysis_setup','Original character voices need local casting analysis.',
                    'Run hamr setup --cast-analysis and open the source with --full-cast --cast-analysis enhanced, '
                    'or select an explicit voice for each character.')
    options = {'identity_revision':for_rules(rules),'shared_speech':rules in SHARED_SPEECH_RULES,
               'source_voice_fit':CAST_SOURCE_VOICE_FIT.get(rules,0)}
    analysis = Analysis(doc,config,**options)
    pending = [] if actor_roles else (analysis.enhanced or {}).get('pending_attributions',[])
    packets = list(cast_analysis.dossier_packets(analysis,original))
    changed = cast_analysis.missing_dossier_roles(packets,original)
    effects = original.get('listener_effects',{})
    effect_pending = cast_listener.enabled(effects) and not cast_listener.is_complete(effects,analysis)
    if not (changed or pending or actor_roles or effect_pending):
        return config
    profile = (active(store) or {}).get('identity')
    binding = checkpoint_binding(doc.json(),config,rules,profile)
    if actor_roles:
        binding = key([binding,list(actor_roles)])
    if checkpoint.is_symlink() or checkpoint.is_junction():
        raise Error('unsafe_path','Cast repair needs an owned checkpoint.')
    try:
        saved = loadjson(checkpoint)
    except (FileNotFoundError,ValueError):
        saved = {}
    if (isinstance(saved,dict) and saved.get('binding')==binding
            and isinstance(saved.get('receipt'),dict) and saved.get('sha256')==key(saved['receipt'])):
        receipt = saved['receipt']
        if saved.get('complete'):
            if pending:
                analysis = Analysis(doc,{**config,'analysis':{**receipt,'sha256':saved['sha256']}},**options)
            if pending or receipt.get('retrieval')!=original.get('retrieval'):
                packets = list(cast_analysis.dossier_packets(analysis,receipt))
            changed = cast_analysis.missing_dossier_roles(packets,receipt)
            if not changed and (actor_roles or not (analysis.enhanced or {}).get('pending_attributions')):
                return {**config,'analysis':{**receipt,'sha256':saved['sha256']}}
    else:
        receipt = deepcopy({name:value for name,value in original.items() if name!='sha256'})
        for identifier in pending:
            receipt['decisions'].pop(identifier,None)
            receipt.get('proposals',{}).pop(identifier,None)
        if actor_roles:
            from .cast_actor import refresh_contrasts

            receipt['last_actor_repair'] = {'roles':sorted(actor_roles),'profile':profile}
            actors = receipt['actors']
            # A contrast/phrasing repair inherits the edition's casting stages.
            # Do not turn one old-role repair into a whole-cast migration.
            if cast_actor.casting_inference_enabled(analysis):
                actors['casting_inference_revision'] = 1
            # Each saved design has its own exact input hash. Keep it available
            # for targeted phrasing/contrast repair; changed source refreshes below.
            refresh_contrasts(actors,set(actor_roles))
            actors['complete'] = False

    progress_state = {}

    def save(stage=None, *, complete=False):
        writejson(checkpoint,{'binding':binding,'complete':complete,'receipt':receipt,
                              'sha256':key(receipt),'progress':progress_state},compact=True)
        if stage:
            fault(stage)

    def progress(phase,total=None):
        progress_state.update(phase=phase,total=total)
        save()

    recipe = None

    @contextmanager
    def open_runtime():
        nonlocal recipe
        recipe,selected = verified_recipe(store)
        if selected!=profile:
            raise Error('cast_analysis_profile_changed','The local text profile changed during cast repair.')
        with LocalTextRuntime(recipe,store.root/'runtime') as runtime:
            verify_cache(runtime,recipe)
            yield runtime

    receipt.setdefault('actors',{})
    receipt.setdefault('scenes',{})
    with ExitStack() as stack:
        runtime = DecisionSession(stack,open_runtime)

        def acquire():
            runtime.start()
            return runtime

        if pending:
            if set(pending)-receipt['decisions'].keys()-set(receipt['oversized']):
                discovery = Analysis(doc,{k:v for k,v in config.items() if k!='analysis'},
                                     identity=original.get('identity'),defer_role_merges=True,**options)
                receipt['last_attribution_repair'] = {'targets':pending,'profile':profile}
                acquire()
                review_pending(runtime,discovery,pending,receipt,recipe.context,save,progress)
            analysis = Analysis(doc,{**config,'analysis':{**receipt,'sha256':key(receipt)}},**options)
        if (changed or pending) and (retrieval:=receipt.get('retrieval')) and (embedding:=embedding_setup.active(store)):
            runtime.release()
            progress('source_retrieval')
            try:
                receipt['retrieval'] = cast_embeddings.collect(
                    store,analysis,embedding,checkpoint,discovery=retrieval.get('purpose')=='additional_evidence',
                    previous=retrieval)
            except Error as error:
                if error.code!='embedding_fit':
                    raise
                receipt['last_retrieval_repair'] = {'state':'deferred','reason':error.code}
            else:
                receipt.pop('last_retrieval_repair',None)
            save('after_cast_repair_retrieval')
        if pending or receipt.get('retrieval')!=original.get('retrieval'):
            packets = list(cast_analysis.dossier_packets(analysis,receipt))
        changed = cast_analysis.missing_dossier_roles(packets,receipt)
        if changed:
            cast_analysis.refresh_dossier_work(packets,receipt,changed)
            prior = receipt.get('last_dossier_repair',{}).get('roles',())
            receipt['last_dossier_repair'] = {'roles':sorted(changed|set(prior)),'profile':profile}
        if (changed or not (receipt['actors'].get('complete') and receipt['scenes'].get('complete'))
                or effect_pending):
            cast_analysis.complete_dossiers(acquire,analysis,packets,receipt,save,profile=profile,progress=progress)
    save(complete=True)
    fault('after_cast_dossier_repair')
    return {**config,'analysis':{**receipt,'sha256':key(receipt)}}
