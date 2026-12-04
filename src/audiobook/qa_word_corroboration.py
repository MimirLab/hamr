"""Resolve isolated speech-recognition differences with exact local evidence."""
from difflib import SequenceMatcher

from .core import key
from .speech_compare import comparison_tokens, notation_observation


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


def check_roman_ranks(store,job,targets,roles,primary,python,model,*,saved=None,recheck=False):
    from .qa_cache import model_fingerprint, observe_subset, reading

    identity, observed = observe_subset(
        store,job,targets,python,model,{model_fingerprint(primary)},
        label='Speech QA Roman-rank checks',saved=saved,recheck=recheck,stage='roman_ranks')
    for unit,row in targets:
        if raw:=observed.get(unit['id']):
            secondary = reading(unit,row,raw,roles,identity)
            row['roman_rank_readback'] = {**secondary,'observation':raw}
            if secondary['matches_reading']:
                continue
        row['flags'].append('Roman-rank notation matches the printed value. Verify the complete reading with an independent observer.')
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
            row['word_site_resolution'] = {**evidence, 'observer_sha256': key(identity),
                                           'observation': raw}
            row['flags'] = []
    return identity
