"""Refresh source-bound character dossiers after an ownership edit."""
from contextlib import contextmanager, ExitStack
from copy import deepcopy

from . import cast_analysis
from .core import Error, fault, key, loadjson, writejson
from .dialogue_identity import for_rules
from .full_cast import Analysis
from .local_text import DecisionSession
from .planner import CAST_SOURCE_VOICE_FIT, SHARED_SPEECH_RULES


def pending_roles(plan):
    roles = plan.get('full_cast',{}).get('dossiers',{})
    return sorted(role for role,row in roles.items() if any(
        issue['reason']=='evidence_changed' for issue in row.get('biography',{}).get('unresolved',())))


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
    return progress


def refresh(store, doc, config, rules, checkpoint, *, actor_roles=()):
    """Reuse exact approved attribution and all unchanged evidence packets."""
    from .cast_setup import active, verified_recipe, verify_cache
    from .local_text import LocalTextRuntime

    original = config['analysis']
    analysis = Analysis(doc,config,identity_revision=for_rules(rules),
                        shared_speech=rules in SHARED_SPEECH_RULES,
                        source_voice_fit=CAST_SOURCE_VOICE_FIT.get(rules,0))
    packets = list(cast_analysis.dossier_packets(analysis,original))
    changed = cast_analysis.missing_dossier_roles(packets,original)
    if not (changed or actor_roles):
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
        changed = cast_analysis.missing_dossier_roles(packets,receipt)
        if saved.get('complete') and not changed:
            return {**config,'analysis':{**receipt,'sha256':saved['sha256']}}
    else:
        receipt = deepcopy({name:value for name,value in original.items() if name!='sha256'})
        if actor_roles:
            from .cast_actor import refresh_contrasts

            actors = receipt['actors']
            for role in actor_roles:
                actors['profiles'].pop(role,None)
            refresh_contrasts(actors,set(actor_roles))
            actors['complete'] = False
    cast_analysis.refresh_dossier_work(packets,receipt,changed)
    prior = receipt.get('last_dossier_repair',{}).get('roles',())
    receipt['last_dossier_repair'] = {'roles':sorted(changed|set(prior)),'profile':profile}

    progress_state = {}

    def save(stage=None, *, complete=False):
        writejson(checkpoint,{'binding':binding,'complete':complete,'receipt':receipt,
                              'sha256':key(receipt),'progress':progress_state})
        if stage:
            fault(stage)

    def progress(phase,total=None):
        progress_state.update(phase=phase,total=total)
        save()

    @contextmanager
    def open_runtime():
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

        cast_analysis.complete_dossiers(acquire,analysis,packets,receipt,save,profile=profile,progress=progress)
    save(complete=True)
    fault('after_cast_dossier_repair')
    return {**config,'analysis':{**receipt,'sha256':key(receipt)}}
