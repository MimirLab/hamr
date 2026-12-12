"""Selective second readings on the ordinary resident. No authority to assign a speaker."""
import time

from .core import Error, key


def comparison_settings(value):
    if (not isinstance(value,dict) or value.get('selective') is not True
            or value.keys()-{'selective','targets','seconds','source_links','reverse'}
            or type(value.get('source_links',False)) is not bool
            or type(value.get('reverse',False)) is not bool
            or 'seconds' in value and (type(value['seconds']) is not int or value['seconds']<=0)
            or 'targets' in value and (not isinstance(value['targets'],list) or not value['targets']
            or not all(isinstance(i,str) and i for i in value['targets']))):
        raise Error('cast_comparison','Enable selective speaker review explicitly with optional targets, seconds, source_links and reverse.')
    # Retain the recorded menu and ordering for replay of existing selective receipts.
    return {'revision':6 if value.get('source_links') else 5,'menu':'adaptive','reverse':False,**value}


def comparison_binding(passages,pending,receipt,settings,rows):
    profile = receipt.get('profile') or {}
    binding = key([passages.analysis.document.source_sha256,passages.text,profile,settings,
                   passages.analysis.roles,passages.analysis.discovery.get('mentions'),
                   passages.analysis.discovery.get('identity_links'),passages.analysis.discovery['identity_revision'],
                   [(t,receipt['proposals'][t['id']],receipt['decisions'][t['id']]) for t in rows]])
    if settings.get('selective') or settings.get('exchange'):
        # Unselected neighbors can still supply context. Eligibility changes
        # (including a manual ownership edit) invalidate that exposure.
        binding = key([binding,pending])
    return binding


def compare(runtime,passages,pending,receipt,settings,save):
    """Checkpoint the challenger separately. Only ordinary decisions feed apply()."""
    from .cast_profiles import decision_route

    study = receipt['speaker_comparison']
    profile = receipt.get('profile') or {}
    wanted = set(settings.get('targets',()))
    rows = [row for row in pending if (not wanted or row['id'] in wanted) and row['id'] in receipt['proposals']]
    policy = decision_route(profile)
    binding = comparison_binding(passages,pending,receipt,settings,rows)
    if study.get('binding',binding)!=binding:
        study.clear()
    study['binding'] = binding
    study.update(settings=settings,profile=profile,route=policy,unavailable=sorted(wanted-{r['id'] for r in rows}))
    if study.get('complete') or study.get('stop'):
        return
    start = time.monotonic()
    elapsed = study.get('seconds',0)
    def checkpoint():
        study['seconds'] = elapsed+time.monotonic()-start
        save()
    def expired():
        return 'seconds' in settings and elapsed+time.monotonic()-start>=settings['seconds']
    from .cast_exchange import compare_exchanges
    compare_exchanges(runtime,passages,pending,rows,receipt,checkpoint,expired)
    if study.get('stop'):
        return
    study['complete'] = True
    checkpoint()


def review_suggestions(passages,eligible,receipt,altered):
    """Corroborate an unresolved conflict for the editor, without assigning a reader."""
    from .cast_analysis import valid_attribution_part

    study = receipt['speaker_comparison']
    if not study.get('complete'):
        return {}
    def reviews(arm):
        by_target = {}
        for run in arm.get('attribution_runs',()):
            stamp = (run['request_sha256'],run['reply_sha256'],run['source'])
            for identifier in run['targets']:
                by_target.setdefault(identifier,[]).append(stamp)
        return by_target

    baseline = reviews(receipt)
    suggestions = {}
    for name in study['route']['comparisons']:
        arm = study[name]
        checks = reviews(arm)
        scored = {run['request_sha256']:run for run in arm['runs']}
        for identifier,choice in arm['decisions'].items():
            target = eligible.get(identifier)
            original = receipt['decisions'].get(identifier)
            speaker = choice['speaker']
            if not (target and original and speaker in target['roles'] and original['speaker'] is None
                    and choice['parts']==original['parts']==target['proof']
                    and original['request_sha256'] not in altered):
                continue
            first = original['attribution_review']
            second = choice['attribution_review']
            if not (first['verdict']=='conflict' and second['verdict']=='tentative'
                    and first['reviewed_speaker']==speaker==second['reviewed_speaker']==second['proposed_speaker']
                    and not second.get('reason') and speaker not in passages.addressees(target)):
                continue
            # Compare the full audit, including any second look at the paragraph.
            # A reviewer shown a different proposal may echo that proposal.
            evidence = baseline.get(identifier)
            run = scored.get(choice['request_sha256'])
            if (evidence and evidence==checks.get(identifier) and run and run['targets']==[identifier]
                    and speaker in run['observed']['eligible_ids'] and run['source']
                    and all(parts and all(valid_attribution_part(passages.analysis,p) for p in parts)
                            for parts in [run['source'],*(stamp[2] for stamp in evidence)])):
                suggestions[identifier] = speaker
    return suggestions
