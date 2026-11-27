"""Refresh source-bound character dossiers after an ownership edit."""
from contextlib import contextmanager, ExitStack
from copy import deepcopy

from . import cast_analysis
from .core import Error, fault, key, loadjson, writejson
from .dialogue_identity import for_rules
from .full_cast import Analysis
from .local_text import DecisionSession
from .planner import SHARED_SPEECH_RULES


def pending_roles(plan):
    roles = plan.get('full_cast',{}).get('dossiers',{})
    return sorted(role for role,row in roles.items() if any(
        issue['reason']=='evidence_changed' for issue in row.get('biography',{}).get('unresolved',())))


def checkpoint_binding(doc, config, rules, profile):
    return key([doc,rules,config,profile])


def saved_progress(store, job):
    from .cast_setup import active

    plan = job['plan']
    profile = (active(store) or {}).get('identity')
    binding = checkpoint_binding(job['document'],plan['policy']['full_cast'],plan['rule_revision'],profile)
    progress = cast_analysis.saved_progress(store.path(job)/'cast-dossier-repair.json',
                                            job['document']['source_sha256'],binding=binding)
    progress['roles_to_refresh'] = len(job['cast_dossier_refresh']['roles'])
    return progress


def refresh(store, doc, config, rules, checkpoint):
    """Reuse exact approved attribution and all unchanged evidence packets."""
    from .cast_setup import active, verified_recipe, verify_cache
    from .local_text import LocalTextRuntime

    original = config['analysis']
    analysis = Analysis(doc,config,identity_revision=for_rules(rules),
                        shared_speech=rules in SHARED_SPEECH_RULES)
    packets = list(cast_analysis.dossier_packets(analysis,original))
    old_packets = original['dossier']['packets']
    changed = {packet['role'] for packet in packets
               if not old_packets.get(packet['id'],{}).get('completed')}
    if not changed:
        return config
    profile = (active(store) or {}).get('identity')
    binding = checkpoint_binding(doc.json(),config,rules,profile)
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
            return {**config,'analysis':{**receipt,'sha256':saved['sha256']}}
    else:
        receipt = deepcopy({name:value for name,value in original.items() if name!='sha256'})
        ledger = receipt['dossier']
        current_ids = {packet['id'] for packet in packets}
        ledger['packets'] = {identifier:row for identifier,row in ledger['packets'].items()
                             if identifier in current_ids}
        for role in changed:
            ledger['personas'].pop(role,None)
        ledger['complete'] = False
        if actors:=receipt.get('actors'):
            actors['complete'] = False
            contrasts = actors.get('contrasts',{})
            affected = changed | {role for role,row in contrasts.items() if row.get('nearby_role') in changed}
            for role in affected:
                contrasts.pop(role,None)
            actors['contrast_done'] = [role for role in actors.get('contrast_done',()) if role not in affected]
        if scenes:=receipt.get('scenes'):
            scenes['complete'] = False
        receipt['last_dossier_repair'] = {'roles':sorted(changed),'profile':profile}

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

        cast_analysis.complete_dossiers(acquire,analysis,packets,receipt,save,progress=progress)
    save(complete=True)
    fault('after_cast_dossier_repair')
    return {**config,'analysis':{**receipt,'sha256':key(receipt)}}
