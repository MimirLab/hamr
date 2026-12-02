"""Refresh source-bound character dossiers after an ownership edit."""
from contextlib import contextmanager, ExitStack
from copy import deepcopy
from itertools import groupby

from . import cast_analysis
from .core import Error, fault, key, loadjson, writejson
from .dialogue_identity import for_rules
from .full_cast import Analysis
from .local_text import ContextLimit, DecisionSession, DecisionTimeout
from .planner import CAST_SOURCE_VOICE_FIT, SHARED_SPEECH_RULES


def pending_roles(plan):
    roles = plan.get('full_cast',{}).get('dossiers',{})
    return sorted(role for role,row in roles.items() if any(
        issue['reason']=='evidence_changed' for issue in row.get('biography',{}).get('unresolved',())))


def pending_attributions(previous, plan):
    """Newly recognized dialogue has no exact speaker decision to replay."""
    config = plan['policy'].get('full_cast')
    if not isinstance(config,dict) or not config.get('analysis'):
        return []
    seen = {row['id'] for row in previous.get('quotation_fragments', ())}
    return sorted(row['id'] for row in plan['full_cast']['quotation_fragments']
                  if row['id'] not in seen and row['speaker'] is None and not row.get('narrative_use'))


def checkpoint_binding(doc, config, rules, profile, attributions=()):
    return key([doc,rules,config,profile,*([attributions] if attributions else [])])


def saved_progress(store, job):
    from .cast_setup import active

    plan = job['plan']
    profile = (active(store) or {}).get('identity')
    refresh = job['cast_dossier_refresh']
    attributions = refresh.get('attributions', ())
    binding = checkpoint_binding(job['document'],plan['policy']['full_cast'],plan['rule_revision'],profile,attributions)
    progress = cast_analysis.saved_progress(store.path(job)/'cast-dossier-repair.json',
                                            job['document']['source_sha256'],binding=binding)
    progress['roles_to_refresh'] = len(refresh['roles'])
    if attributions:
        progress['speaker_ranges_to_check'] = len(attributions)
    return progress


def review_new_speakers(runtime, analysis, wanted, receipt, context, progress):
    candidates = [row for row in cast_analysis.targets(analysis) if row['id'] in wanted]
    targets = {row['id'] for row in candidates}
    passages = cast_analysis.Passages(analysis)
    proposals = receipt.setdefault('proposals', {})
    receipt.setdefault('attribution_runs', [])

    def update(phase, finished):
        completed = len(targets & (set(finished) | set(receipt['oversized'])))
        progress(phase, len(targets), completed=completed)

    def review(batch, padding):
        proposed = [row for row in batch if row['id'] not in proposals]
        if proposed:
            update('proposals', proposals)
            try:
                run, values = cast_analysis.propose_speakers(runtime, passages, proposed, padding, context)
            except (ContextLimit, DecisionTimeout) as exc:
                if isinstance(exc, DecisionTimeout) and (len(batch) == 1 or runtime.exhausted):
                    raise
                if len(batch) > 1:
                    middle = len(batch) // 2
                    review(batch[:middle], padding)
                    review(batch[middle:], padding)
                elif padding:
                    review(batch, 0)
                else:
                    receipt['oversized'].append(batch[0]['id'])
                    update('proposals', proposals)
                return
            receipt['runs'].append(run)
            proposals.update(values)
        update('verification', receipt['decisions'])
        cast_analysis.verify_speakers(runtime, passages,
                                      [(row, proposals[row['id']]['speaker']) for row in batch], context, receipt)
        update('verification', receipt['decisions'])

    done = set(receipt['decisions']) | set(receipt['oversized'])
    remaining = (row for row in candidates if row['id'] not in done)
    for _, scene in groupby(remaining, key=lambda row: row['scene']):
        rows = list(scene)
        for start in range(0, len(rows), 6):
            review(rows[start:start+6], 1800)


def refresh(store, doc, config, rules, checkpoint, *, attributions=()):
    """Reuse exact approved attribution and all unchanged evidence packets."""
    from .cast_claims import REVISION as DOSSIER_REVISION
    from .cast_setup import active, verified_recipe, verify_cache
    from .local_text import LocalTextRuntime

    original = config['analysis']
    seed = {name:value for name,value in original.items() if name!='sha256'}
    seed.setdefault('dossier', {'revision':DOSSIER_REVISION,'packets':{},'personas':{}})

    def analyze(signed):
        return Analysis(doc,{**config,'analysis':signed},identity_revision=for_rules(rules),
                        shared_speech=rules in SHARED_SPEECH_RULES,
                        source_voice_fit=CAST_SOURCE_VOICE_FIT.get(rules,0))

    analysis = analyze(original)
    packets = list(cast_analysis.dossier_packets(analysis,seed))
    changed = cast_analysis.missing_dossier_roles(packets,seed)
    if not changed and not attributions:
        return config
    profile = (active(store) or {}).get('identity')
    binding = checkpoint_binding(doc.json(),config,rules,profile,attributions)
    if checkpoint.is_symlink() or checkpoint.is_junction():
        raise Error('unsafe_path','Cast repair needs an owned checkpoint.')
    try:
        saved = loadjson(checkpoint)
    except (FileNotFoundError,ValueError):
        saved = {}
    if (isinstance(saved,dict) and saved.get('binding')==binding
            and isinstance(saved.get('receipt'),dict) and saved.get('sha256')==key(saved['receipt'])):
        receipt = saved['receipt']
        if attributions:
            analysis = analyze({**receipt,'sha256':saved['sha256']})
            packets = list(cast_analysis.dossier_packets(analysis,receipt))
        changed = cast_analysis.missing_dossier_roles(packets,receipt)
        if saved.get('complete') and not changed:
            return {**config,'analysis':{**receipt,'sha256':saved['sha256']}}
    else:
        receipt = deepcopy(seed)
    progress_state = {}

    def save(stage=None, *, complete=False):
        writejson(checkpoint,{'binding':binding,'complete':complete,'receipt':receipt,
                              'sha256':key(receipt),'progress':progress_state})
        if stage:
            fault(stage)

    def progress(phase,total=None,**fields):
        progress_state.clear()
        progress_state.update(phase=phase,total=total,**fields)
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

        if remaining := set(attributions) - receipt['decisions'].keys() - set(receipt['oversized']):
            review_new_speakers(runtime,analysis,remaining,receipt,(profile or {}).get('context',2048),progress)
            analysis = analyze({**receipt,'sha256':key(receipt)})
            packets = list(cast_analysis.dossier_packets(analysis,receipt))
            changed = cast_analysis.missing_dossier_roles(packets,receipt)
        cast_analysis.refresh_dossier_work(packets,receipt,changed)
        prior = receipt.get('last_dossier_repair',{}).get('roles',())
        receipt['last_dossier_repair'] = {'roles':sorted(changed|set(prior)),'profile':profile}
        cast_analysis.complete_dossiers(acquire,analysis,packets,receipt,save,profile=profile,progress=progress)
    save(complete=True)
    fault('after_cast_dossier_repair')
    return {**config,'analysis':{**receipt,'sha256':key(receipt)}}
