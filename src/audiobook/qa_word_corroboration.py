"""Resolve isolated speech-recognition differences with exact local evidence."""
from difflib import SequenceMatcher
from pathlib import Path

from .core import Error, key
from .speech_compare import comparison_tokens, notation_observation, residual_edits


def isolated_word_sites(reference, alignment, protected, observed_protected):
    sites = []
    for action, start, end, first, last in alignment:
        if action == 'equal':
            continue
        if (start == 0 or end == len(reference) or max(end-start, last-first) != 1
                or protected.intersection(range(start, end))
                or observed_protected.intersection(range(first, last))
                or (start==end and start-1 in protected and start in protected)):
            return None
        # The two immediate source neighbors must survive in the decoder
        # reporting the error as well as the one witnessing the reading.
        if not (any(kind == 'equal' and right == start for kind, _, right, _, _ in alignment)
                and any(kind == 'equal' and left == end for kind, left, _, _, _ in alignment)):
            return None
        sites.append((start, end))
    return sites


def spans(tokens, phrase):
    return [index for index in range(len(tokens)-len(phrase)+1)
            if tokens[index:index+len(phrase)] == phrase]


def named_indexes(tokens, phrases):
    return {index for phrase in phrases for start in spans(tokens, phrase)
            for index in range(start, start+len(phrase))}


def local_word_evidence(reference, primary, secondary, named_phrases=()):
    """Require a source match around each disagreement in the other observation."""
    protected = named_indexes(reference, named_phrases)
    observations = (primary, secondary)
    alignments = [SequenceMatcher(None, reference, observed, autojunk=False).get_opcodes()
                  for observed in observations]
    sites = [isolated_word_sites(reference, alignment, protected, named_indexes(observed, named_phrases))
             for observed, alignment in zip(observations, alignments)]
    if not sites[0] or sites[1] is None:
        return None
    for disputed, opposite, observed in ((sites[0], alignments[1], secondary),
                                         (sites[1], alignments[0], primary)):
        for start, end in disputed:
            phrase = reference[start-1:end+1]
            if (spans(reference, phrase) != [start-1] or len(spans(observed, phrase)) != 1
                    or not any(action == 'equal' and left < start and end < right
                               for action, left, right, _, _ in opposite)):
                return None
    return {'primary_source_ranges': sites[0], 'secondary_source_ranges': sites[1]}


def check_notation_confirmations(store,job,targets,roles,primary,python,model,*,saved=None,recheck=False):
    from .qa_cache import model_fingerprint, observe_subset, reading

    identity, observed = observe_subset(
        store,job,targets,python,model,{model_fingerprint(primary)},
        label='Speech QA notation checks',saved=saved,recheck=recheck,stage='roman_ranks')
    for unit,row in targets:
        brief = bool(row.get('brief_negation_observation'))
        field = 'brief_negation_readback' if brief else 'roman_rank_readback'
        if raw:=observed.get(unit['id']):
            ranks = row.get('roman_rank_observation',{}).get('printed_title_ranks',())
            secondary = reading(unit,row,raw,roles,identity,printed_title_ranks=ranks)
            row[field] = {**secondary,'observation':raw}
            if secondary['matches_reading']:
                continue
        flag = ('The shortened negation matches the planned phrase. Check the complete reading with an independent observer.'
                if brief else 'Roman-rank notation matches the printed value. Verify the complete reading with an independent observer.')
        row['flags'].append(flag)
    return identity


def check_meaning(store,job,passages,roles,primary,python,secondary,*,saved=(),recheck=False,advisory=False):
    """Escalate only surviving alerts. Meaning changes need two exact readbacks."""
    from . import qa, qa_cache
    from .checks_setup import configured
    from .full_cast import effective_voice
    from .pipeline import critical

    eligible = qa.MEANING_REVIEWS | {qa.WORD_ERROR_REVIEW,qa.RESIDUAL_WORD_REVIEW}
    required = qa.retaken_boundary_checks(job)
    if advisory:
        eligible |= {qa.OPENING_REVIEW,qa.TAIL_REVIEW,qa.CLAUSE_REVIEW}
    targets = [(unit,row) for unit,row in passages
               if row['flags'] and set(row['flags']) <= eligible
               and (advisory or set(row['flags']) & qa.MEANING_REVIEWS)
               and not (row['observation_warnings'] or row.get('expected_intentional_event')
                        or row.get('listening_findings') or row.get('cast_name_dispute')
                        or row.get('roman_rank_observation') or qa.boundary_confirmation(job,unit,required))]
    if not targets:
        return []
    if recheck:
        recipes = [(None,None,identity) for identity in saved if isinstance(identity,dict)]
    else:
        config = configured(store) or {}
        recipes = []
        worker = Path(__file__).with_name('qa_worker.py')
        for executable,model in ((python,secondary),(config.get('python'),config.get('model'))):
            if executable and model:
                try:
                    recipes.append((executable,model,qa_cache.observer_identity(executable,model,worker)))
                except (Error,OSError,ValueError):
                    continue
    primary_fingerprint = qa_cache.model_fingerprint(primary)
    independent = {}
    if primary_fingerprint:
        for recipe in recipes:
            fingerprint = qa_cache.model_fingerprint(recipe[2])
            if fingerprint and fingerprint!=primary_fingerprint:
                independent.setdefault(fingerprint,recipe)
    # Reuse any exact readback produced by automatic repair for structural
    # disagreements. Only meaning checks can request new recognition.
    def needed(row):
        if set(row['flags']) & qa.MEANING_REVIEWS or row.get('speech_risk')=='meaning':
            return 2
        return 1

    targets = [(unit,row) for unit,row in targets if needed(row)<=len(independent)]
    if not targets:
        return []
    for executable,model,identity in independent.values():
        if not targets:
            break
        _, observed = qa_cache.observe_subset(
            store,job,targets,executable,model,{primary_fingerprint},
            label='Speech QA alert readbacks',saved=identity,recheck=recheck,stage='meaning_readbacks',
            cache_only={unit['id'] for unit,row in targets if needed(row)==1})
        remaining = []
        for unit,row in targets:
            if (raw := observed.get(unit['id'])) is None:
                continue
            witness = qa_cache.reading(unit,row,raw,roles,identity)
            # Persist only the verifier output, never an enclosing review row.
            observation = {k:raw[k] for k in ('text','segments','seconds','timing_kind') if k in raw}
            witnesses = row.setdefault('alert_readbacks',[])
            witnesses.append({**witness,'observation':observation})
            if not witness['matches_reading'] or critical(
                    unit['text'],witness['text'],unit.get('protected_counts'),
                    (effective_voice(job,unit) or {}).get('transcript')):
                continue
            if len(witnesses)<needed(row):
                remaining.append((unit,row))
            elif advisory:
                row['diagnostic_reasons'] = row['flags']
                row['flags'] = []
            else:
                row['meaning_readback_resolution'] = {
                    'original_flags':row['flags'],'original_comparison_text':row['comparison_text'],
                    'readbacks':row.pop('alert_readbacks'),
                }
        targets = remaining
    return [identity for _,_,identity in independent.values()]


def check_internal_gaps(store, job, passages, roles, primary, python, model, *, saved=None, recheck=False):
    """Recheck the missing phrase and its source anchors on the same recording."""
    from . import qa
    from .full_cast import effective_voice
    from .pipeline import critical
    from .qa_cache import model_fingerprint, observe_subset, reading

    targets, ranges = [], {}
    for unit, row in passages:
        if (row['flags']!=[qa.GAP_REVIEW] or row['observation_warnings']
                or row.get('expected_intentional_event') or row.get('roman_rank_observation')):
            continue
        gaps = [gap['expected_token_range'] for gap in qa.content_gaps(unit['text'], row['comparison_text'])]
        if gaps and gaps==[edit['expected_token_range'] for edit in row.get('residual_word_edits',())]:
            targets.append((unit, row))
            ranges[unit['id']] = gaps
    identity, observations = observe_subset(
        store, job, targets, python, model, {model_fingerprint(primary)},
        label='Speech QA internal-phrase checks', saved=saved, recheck=recheck, stage='internal_gaps')
    for unit, row in targets:
        if (raw := observations.get(unit['id'])) is None:
            continue
        witness = reading(unit, row, raw, roles, identity)
        expected = unit['text']
        compared = notation_observation(expected, witness['text'], name_roles=roles)
        reference, heard = map(comparison_tokens, (expected, compared))
        if (not witness['timing_valid']
                or critical(expected, compared, unit.get('protected_counts'),
                            (effective_voice(job, unit) or {}).get('transcript'))
                or [word for word in reference if word in ('checked', 'unchecked')]
                != [word for word in heard if word in ('checked', 'unchecked')]):
            continue
        alignment = SequenceMatcher(None, reference, heard, autojunk=False).get_opcodes()
        matches = [step[1:3] for step in alignment if step[0]=='equal']
        gaps = ranges[unit['id']]
        for start, end in gaps:
            # A bracketed label can start after just two words. At a clip
            # boundary require the entire available context, never a negative slice.
            left, right = max(0,start-qa.INTERNAL_GAP_ANCHOR), min(len(reference),end+qa.INTERNAL_GAP_ANCHOR)
            phrase = reference[left:right]
            if (spans(reference, phrase)!=[left] or len(spans(heard, phrase))!=1
                    or not any(first<=left and right<=last for first,last in matches)):
                break
        else:
            row['internal_gap_resolution'] = {
                **witness, 'recovered_source_ranges':gaps, 'observation':raw,
                'original_comparison_text':row['comparison_text'],
                'original_word_errors':row['word_errors'], 'original_word_edits':row['residual_word_edits'],
            }
            errors = qa.distance(reference, heard)
            wer = errors/max(1, len(reference))
            row.update(comparison_text=compared, word_errors=errors, wer=wer, flags=[])
            row.pop('residual_word_edits')
            if errors:
                row['residual_word_edits'] = residual_edits(reference, heard)
                row['flags'].append(qa.WORD_ERROR_REVIEW if wer>.2 else qa.RESIDUAL_WORD_REVIEW)
    return identity


def check_words(store, job, disputes, roles, primary, python, model, *, saved=None, recheck=False):
    from . import performance, qa
    from .full_cast import effective_voice
    from .pipeline import critical
    from .qa_cache import model_fingerprint, observe_subset, reading

    targets = []
    required = qa.retaken_boundary_checks(job)
    names = [phrase for name in roles if (phrase := comparison_tokens(name))]
    for unit, row in disputes:
        if (row['flags'] not in ([qa.RESIDUAL_WORD_REVIEW], [qa.WORD_ERROR_REVIEW])
                or row['observation_warnings'] or 'cast_name_dispute' in row
                or unit.get('performance') or unit.get('reaction') or unit.get('fragment_echo')
                or qa.boundary_confirmation(job, unit, required)):
            continue
        reference = comparison_tokens(unit['text'])
        first = comparison_tokens(row['comparison_text'])
        # Avoid starting another observer for a disagreement this rule cannot resolve.
        if local_word_evidence(reference, first, reference, names):
            targets.append((unit, row))
    identity, observations = observe_subset(
        store, job, targets, python, model, {model_fingerprint(primary)},
        label='Speech QA word-site checks', saved=saved, recheck=recheck, stage='word_sites')
    for unit, row in targets:
        if (raw := observations.get(unit['id'])) is None:
            continue
        witness = reading(unit, row, raw, roles, identity)
        expected = unit['text']
        observed = notation_observation(expected, performance.lexical_observation(unit, witness['text']),
                                        name_roles=roles)
        reference = comparison_tokens(expected)
        other = comparison_tokens(observed)
        if (not witness['timing_valid']
                or critical(expected, observed, unit.get('protected_counts'),
                            (effective_voice(job, unit) or {}).get('transcript'))
                or [word for word in reference if word in ('checked', 'unchecked')]
                != [word for word in other if word in ('checked', 'unchecked')]):
            continue
        if evidence := local_word_evidence(reference, comparison_tokens(row['comparison_text']), other, names):
            if not row['segments'] and not raw['segments']:
                row['untimed_word_conflict'] = {**evidence, 'observer_sha256':key(identity), 'observation':raw}
                continue
            row['word_site_resolution'] = {**evidence, 'observer_sha256': key(identity),
                                           'observation': raw}
            row['flags'] = []
    return identity
