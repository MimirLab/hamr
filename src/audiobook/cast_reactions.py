"""Bind independently owned vocal reactions to preserved source narration."""
from collections import defaultdict
from itertools import groupby
import re

from .boundaries import sentence_spans
from .cast_mix import GROUP, groups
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
LAUGH_VERB = (r"(?:laughed|chuckled|gave (?:him |her |them |us |me |you )?a "
              r"(?:(?P<manner>dry|quiet|soft|nervous|brief) )?(?:laugh|chuckle))\b")
JOIN = re.compile(r'\s*,?\s+and\s+(?:then\s+)?',re.I)
UNCERTAIN = re.compile(r'^[\s,]*(?:or|if|provided that|unless)\b',re.I)
INWARD = re.compile(r'^[\s,]*(?:but only )?(?:inwardly|on the inside)\b',re.I)
PRIOR_ACTION = re.compile(
    r'^[\s,]*(?:yesterday|last (?:night|week|month|year)|(?:\w+ )?(?:years?|days?) ago|'
    r'(?:the day|a day|days?) before|in (?:her|his|their|a) dream)\b',re.I)
ORDERED = re.compile(r'\b(?:then|afterwards?|in reply|in answer)\b',re.I)
LATER = re.compile(r'^\s*,?\s*(?:(?:a (?:beat|moment|second)|some time) later|'
                   r'one after the other|in (?:reply|answer)|afterwards?)\b',re.I)
VOCALIZATION = re.compile(
    r'(?:\[(?:laugh(?:s|ter|ing)?|chuckles?)\]|mm[- ]hmm|'
    r'(?:heh|hah|ha)(?:[ ,.-]*(?:heh|hah|ha)){0,7})[.!?]*',re.I)
WEAK_WORDS = frozenset('a an the and or of to uh um ah oh huh hm hmm ha hah heh'.split())
PAUSE_FIELDS = ('cadence', 'pause_samples', 'authored_pause_samples')


def original_laugh(text, cue):
    if not (found:=cue.match(text)) or RETROSPECTIVE.search(text):
        return
    tail = text[found.end():]
    if SILENT.match(tail):
        return
    adverb = MANNER.match(tail)
    manner = found['manner'] or (adverb['manner'] if adverb else 'ordinary')
    yield found['actor'],found.start('actor'),found.end()+(adverb.end() if adverb else 0),manner


def named_laughs(text, actor, preceding_beat, vocal):
    """Follow explicit subjects and a short coordinated action beat."""
    position = 0
    while subject:=actor.match(text,position):
        verb = subject.end()
        if beat:=preceding_beat.match(text,verb):
            verb = beat.end()
            if next_actor:=actor.match(text,verb):
                subject = next_actor
                verb = subject.end()
        if not (found:=vocal.match(text,verb)):
            return
        end = found.end()
        adverb = MANNER.match(text[end:])
        if adverb:
            end += adverb.end()
        tail = text[end:]
        if UNCERTAIN.match(tail):
            return
        quiet = SILENT.match(tail) or INWARD.match(tail)
        past = PRIOR_ACTION.match(tail)
        if not (quiet or past):
            manner = found['manner'] or (adverb['manner'] if adverb else 'ordinary')
            yield subject['actor'],subject.start('actor'),end,manner
        consumed = quiet or past
        follow = JOIN.match(text,end+(consumed.end() if consumed else 0))
        if not follow:
            return
        position = follow.end()


def joint_laugh(text, cue):
    if not (found := cue.match(text)):
        return
    tail = text[found.end():]
    if SILENT.match(tail) or INWARD.match(tail) or PRIOR_ACTION.match(tail) or UNCERTAIN.match(tail):
        return
    adverb = MANNER.match(tail)
    manner = found['manner'] or (adverb['manner'] if adverb else 'ordinary')
    end = found.end() + (adverb.end() if adverb else 0)
    for label in re.split(r'\s+and\s+', found['actors'], flags=re.I):
        yield label, found.start('actors'), end, manner


def tag_groups(actions, text):
    """Source-ordered actions share a beat unless the prose establishes sequence."""
    runs = []
    for action in actions:
        source = action['source']
        if not runs:
            runs.append([])
        run = runs[-1]
        if run and (any(row['speaker'] == action['speaker'] for row in run)
                    or ORDERED.search(text[run[-1]['source']['end']:source['start']])
                    or LATER.match(text[source['end']:action['sentence_end']])):
            run = []
            runs.append(run)
        run.append(action)
    for run in runs:
        if len(run) > 1:
            identity = key([run[0]['source'], run[0]['sentence_end']])[:24]
            for action in run:
                action[GROUP] = identity


def collect(analysis, policy, document_policy, *, expanded, simultaneous=False):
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
    first_person = expanded and analysis.discovery['identity_revision']>=2
    subject = rf'\s*(?P<actor>{labels}{"|I" if first_person else ""})\s+'
    cue = re.compile(subject+LAUGH_VERB,re.I)
    actor = re.compile(subject,re.I)
    vocal = re.compile(LAUGH_VERB,re.I)
    joint = re.compile(rf'\s*(?P<actors>(?:{labels})(?:\s+and\s+(?:{labels}))+)'
                       r'\s+(?:both\s+)?'+LAUGH_VERB,re.I) if simultaneous else None
    beat = re.compile(
        rf'(?:shook (?:her|his|their) head|nodded|(?:turned|looked) (?:away|back|up|around|'
        rf'(?:to|toward|towards|at) (?:{labels})))'+JOIN.pattern,re.I)
    quoted = defaultdict(list)
    for turn in analysis.discovery['quotation_fragments']:
        for part in turn['parts']:
            quoted[part['block']].append((part['start'],part['end']))
    approved = {}
    for block in analysis.document.blocks:
        if block.role!='body' or block.issue or block.id in disabled or block.id in document_policy.get('blocks',{}):
            continue
        text = visible_source(block)
        viewpoint = analysis.viewpoint_at(block.id) if first_person else None
        for sentence in sentence_spans(text):
            first, stop = sentence['start'], sentence['end']
            candidate = text[first:stop].rstrip()
            if not candidate.endswith(('.', '!')):
                continue
            together = list(joint_laugh(candidate,joint)) if joint else []
            matches = together or (named_laughs(candidate,actor,beat,vocal) if expanded else original_laugh(candidate,cue))
            actions = []
            for label,relative_start,relative_end,manner in matches:
                owner = (viewpoint['speaker'] if viewpoint else None) if label.casefold()=='i' else subjects.get(label.casefold())
                if owner is None:
                    continue
                start,end = first+relative_start,first+relative_end
                if any(start<b and a<end for a,b in quoted.get(block.id,())):
                    continue
                if text[start:end]!=block.source[start:end]:
                    continue
                manner = manner.casefold()
                source = {'block':block.id,'start':start,'end':end,
                          'sha256':digest(block.source[start:end].encode())}
                presentation = analysis.presentation_label(viewpoint,block.id,start,owner)
                actions.append({
                    'kind':'laugh','manner':manner,'speaker':owner,
                    'source':source,'sentence_end':first+len(candidate),
                    'instruction':LAUGH_DIRECTIONS.get(manner,LAUGH),'revision':REVISION,
                    **({'presentation_label':presentation} if presentation else {}),
                })
            if actions:
                if simultaneous:
                    tag_groups(actions, text)
                approved.setdefault(block.id,[]).extend(actions)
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
            actor_cast = {'speaker':actor,'label':planned.get('presentation_label',labels[actor]),
                          'kind':'vocal_reaction','evidence':[anchor],
                          'reading_parts':planned['reading_parts'],'source_turns':[],
                          'occurrence':key([plan['source_sha256'],planned['source'],actor])[:24]}
            take = {**{field:expanded[-1][field] for field in ('chapter','chapter_id','language','cadence',
                                                             'pause_samples','authored_pause_samples')
                       if field in expanded[-1]},
                    'id':f'u{next_id:05d}','text':'','cast':actor_cast,
                    'sources':[anchor['block']],'reaction':reaction}
            if GROUP in planned:
                take[GROUP] = planned[GROUP]
            previous = expanded[-1]
            previous.pop('authored_pause_samples',None)
            previous['pause_samples'] = RATE//20
            previous['cadence'] = {'kind':'spoken_to_vocal_reaction','target_samples':RATE//8,
                                   'source_blocks':[anchor['block']]}
            expanded.append(take)
            next_id += 1
    remove_single_groups(expanded)
    for group in groups(expanded):
        for member in group[:-1]:
            member['pause_samples'] = 0
            member.pop('cadence', None)
    plan['utterances'] = expanded
    plan['performance']['cast_reactions'] = {
        'planned':sum(len(unit.get('reactions_after',())) for unit in units),
        'active':len(expanded)-len(units),
    }


def lexical_observation(observed):
    return '' if VOCALIZATION.fullmatch(observed.strip()) else observed


def shared_speech(first, second):
    """Find corroborated speech inside a request with no expected words."""
    from .speech_compare import comparison_tokens

    left, right = (comparison_tokens(lexical_observation(text)) for text in (first, second))
    if left and left == right and any(word not in WEAK_WORDS for word in left):
        return left
    pairs = set(zip(right,right[1:]))
    return next((list(pair) for pair in zip(left,left[1:])
                 if pair in pairs and any(word not in WEAK_WORDS for word in pair)), [])


def remove_single_groups(units):
    sizes = defaultdict(int)
    for unit in units:
        if GROUP in unit:
            sizes[unit[GROUP]] += 1
    for unit in units:
        if GROUP in unit and sizes[unit[GROUP]] == 1:
            unit.pop(GROUP)


def omit(plan, records):
    """Remove failed wordless takes, giving their ending pause to the last survivor."""
    excluded = {row['utterance'] for row in records}

    def parent(unit):
        return unit['reaction']['after'] if 'reaction' in unit else unit['id']

    kept = []
    for _, group in groupby(plan['utterances'],key=parent):
        units = list(group)
        survivors = [unit for unit in units if unit['id'] not in excluded]
        if survivors[-1] is not units[-1]:
            for field in PAUSE_FIELDS:
                survivors[-1].pop(field,None)
                if field in units[-1]:
                    survivors[-1][field] = units[-1][field]
        kept.extend(survivors)
    remove_single_groups(kept)
    plan['utterances'] = kept
    plan['reaction_omissions'] = [*plan.get('reaction_omissions',()),*records]
    summary = plan['performance']['cast_reactions']
    summary['active'] = sum('reaction' in unit for unit in kept)
    summary['omitted'] = len(plan['reaction_omissions'])
    plan['plan_sha256'] = key({k:v for k,v in plan.items() if k!='plan_sha256'})
