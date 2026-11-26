"""Bind independently owned vocal reactions to preserved source narration."""
from collections import defaultdict
import re

from .boundaries import sentence_spans
from .core import RATE, digest, key
from .dialogue_analysis import visible_source


REVISION = 1
LAUGH_DIRECTIONS = {
    'dry':'Give one brief, dry, understated laugh. It is a small reaction to a dry joke. No spoken words.',
    'quiet':'Give one brief, quiet laugh. Keep it soft and natural. No spoken words.',
    'soft':'Give one brief, quiet laugh. Keep it soft and natural. No spoken words.',
    'nervous':'Give one brief, nervous laugh. Keep it natural. No spoken words.',
}
LAUGH = 'Give one brief, natural laugh in the same voice. No spoken words.'
RETROSPECTIVE = re.compile(r'\b(?:yesterday|years? ago|days? before|in (?:her|his|their|a) dream)\b',re.I)
SILENT = re.compile(
    r'^[\s,]*(?:but only )?(?:silently|soundlessly|without (?:making )?a sound|'
    r'(?:only )?in (?:her|his|their) (?:mind|head|thoughts))\b',re.I)
MANNER = re.compile(r'^\s*(?P<manner>dry|quiet|soft|nervous)(?:ly)\b',re.I)
VOCALIZATION = re.compile(
    r'(?:\[(?:laugh(?:s|ter|ing)?|chuckles?)\]|mm[- ]hmm|'
    r'(?:heh|hah|ha)(?:[ ,.-]+(?:heh|hah|ha)){0,7})[.!?]*',re.I)


def collect(analysis, policy, document_policy):
    from .full_cast import NARRATOR
    from .performance import performance_preferences

    if policy.get('performance')=='off':
        return {}
    disabled, preference = performance_preferences(document_policy,set(analysis.blocks))
    if preference=='off':
        return {}
    names = defaultdict(set)
    for role, actor in analysis.roles.items():
        if role!=NARRATOR:
            for label in (actor['label'],*actor.get('aliases',())):
                if label.casefold() not in ('i','he','she','they','you','we','it'):
                    names[label.casefold()].add(role)
    subjects = {name:next(iter(roles)) for name,roles in names.items() if len(roles)==1}
    if not subjects:
        return {}
    labels = '|'.join(re.escape(name) for name in sorted(subjects,key=len,reverse=True))
    cue = re.compile(
        rf'^\s*(?P<actor>{labels})\s+(?:laughed|chuckled|'
        r'gave (?:him |her |them |us |me |you )?a (?:(?P<manner>dry|quiet|soft|nervous|brief) )?'
        r'(?:laugh|chuckle))\b',re.I)
    quoted = defaultdict(list)
    for turn in analysis.discovery['quotation_fragments']:
        for part in turn['parts']:
            quoted[part['block']].append((part['start'],part['end']))
    approved = {}
    for block in analysis.document.blocks:
        if block.role!='body' or block.issue or block.id in disabled or block.id in document_policy.get('blocks',{}):
            continue
        text = visible_source(block)
        for sentence in sentence_spans(text):
            first, stop = sentence['start'], sentence['end']
            candidate = text[first:stop].rstrip()
            if not candidate.endswith(('.', '!')) or RETROSPECTIVE.search(candidate):
                continue
            if not (found:=cue.match(candidate)):
                continue
            tail = candidate[found.end():]
            if SILENT.match(tail):
                continue
            adverb = MANNER.match(tail)
            start = first+found.start('actor')
            end = first+found.end()+(adverb.end() if adverb else 0)
            if any(start<b and a<end for a,b in quoted.get(block.id,())):
                continue
            if text[start:end]!=block.source[start:end]:
                continue
            manner = (found['manner'] or (adverb['manner'] if adverb else 'ordinary')).casefold()
            source = {'block':block.id,'start':start,'end':end,
                      'sha256':digest(block.source[start:end].encode())}
            approved.setdefault(block.id,[]).append({
                'kind':'laugh','manner':manner,'speaker':subjects[found['actor'].casefold()],
                'source':source,'sentence_end':first+len(candidate),
                'instruction':LAUGH_DIRECTIONS.get(manner,LAUGH),'revision':REVISION,
            })
    return approved


def bind(plan, backend, voices):
    from .performance import supports_prose_direction

    units = plan['utterances']
    if not any(unit.get('reactions_after') for unit in units):
        return
    capable = supports_prose_direction(backend)
    next_id = max(int(unit['id'][1:]) for unit in units)+1
    labels = {role['id']:role['label'] for role in plan['full_cast']['roles']}
    expanded = []
    for unit in units:
        expanded.append(unit)
        if not capable:
            continue
        for planned in unit.get('reactions_after',()):
            actor = planned['speaker']
            if not voices.get(actor) or unit.get('performance',{}).get('event',{}).get('kind')==planned['kind']:
                continue
            reaction = {**planned,'after':unit['id']}
            anchor = planned['source']
            actor_cast = {'speaker':actor,'label':labels[actor],'kind':'vocal_reaction','evidence':[anchor],
                          'reading_parts':planned['reading_parts'],'source_turns':[],
                          'occurrence':key([plan['source_sha256'],planned['source'],actor])[:24]}
            take = {**{field:expanded[-1][field] for field in ('chapter','chapter_id','language','cadence',
                                                             'pause_samples','authored_pause_samples')
                       if field in expanded[-1]},
                    'id':f'u{next_id:05d}','text':'','cast':actor_cast,
                    'sources':[anchor['block']],'reaction':reaction}
            previous = expanded[-1]
            previous.pop('authored_pause_samples',None)
            previous['pause_samples'] = RATE//20
            previous['cadence'] = {'kind':'spoken_to_vocal_reaction','target_samples':RATE//8,
                                   'source_blocks':[anchor['block']]}
            expanded.append(take)
            next_id += 1
    plan['utterances'] = expanded
    plan['performance']['cast_reactions'] = {
        'planned':sum(len(unit.get('reactions_after',())) for unit in units),
        'active':len(expanded)-len(units),
    }


def lexical_observation(observed):
    return '' if VOCALIZATION.fullmatch(observed.strip()) else observed
