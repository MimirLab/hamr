"""Bind independently owned vocal reactions to preserved source narration."""
from collections import defaultdict
from functools import cache
from itertools import groupby
import re

from .boundaries import sentence_spans
from .cast_mix import GROUP, groups
from .core import Error, RATE, digest, key, loadjson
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
SELF_ADDRESS = re.compile(r'^\s+at (?:himself|herself|themselves|myself)\b',re.I)
EVENT_VERBS = {
    'sob':r'sobbed', 'cry':r'wept', 'gasp':r'gasped', 'groan':r'groaned',
    'sigh':r'sighed', 'cough':r'coughed', 'sniffle':r'sniffled',
    'hiccup':r'hiccupped', 'sneeze':r'sneezed',
    'scream':r'screamed', 'shriek':r'shrieked', 'roar':r'roared', 'hiss':r'hissed',
    'giggle':r'giggled', 'cackle':r'cackled', 'whimper':r'whimpered',
    'pant':r'panted', 'moan':r'moaned', 'snort':r'snorted', 'gag':r'gagged',
    'retch':r'retched', 'hum':r'hummed', 'whistle':r'whistled',
    'bellow':r'bellowed', 'howl':r'howled', 'grunt':r'grunted',
    'growl':r'growled', 'screech':r'screeched',
    'choke':r'choked(?=\s*[.!?](?:\s|$))',
}
PHYSICAL_RESPONSE = re.compile(
    r'(?:jerked|flinched|recoiled|stumbled|stepped|reeled|ducked)'
    r'(?:\s+(?:back|away|aside))?\s+as\s+',re.I)
DESCRIBED_KINDS = 'sigh|groan|gasp|scream|roar|shriek|whimper|howl|grunt|growl|screech'
VOCAL_QUALITIES = 'brief|short|long|slow|deep|heavy|soft|quiet|low|drawn-out|choked|strangled|shuddering'
DESCRIBED_VOCAL = (
    rf'(?:a|another) (?P<qualities>(?:(?:{VOCAL_QUALITIES})(?:,?\s+)){{0,3}})'
    rf'(?P<described_kind>{DESCRIBED_KINDS})\b')
LET_OUT = re.compile(r'let out '+DESCRIBED_VOCAL,re.I)
NOMINAL_VOCAL = re.compile(r'(?:let out|gave) '+DESCRIBED_VOCAL,re.I)
EXPLICIT_AFFECTS = 'pain|agony|triumph|joy|pleasure|fear|alarm|terror|anger|rage|frustration|grief|relief|delight|despair'
DESCRIBED_AFFECT = re.compile(
    rf'\s*A (?P<kind>{DESCRIBED_KINDS}) of (?P<affect>(?:{EXPLICIT_AFFECTS})'
    rf'(?:(?:, | and | mixed with )(?:{EXPLICIT_AFFECTS})){{0,3}})'
    r'(?P<together> all at once)?[.!](?=\s|$)',re.I)


@cache
def event_registry():
    from .performance import RULES_FILE

    return loadjson(RULES_FILE)


def event_marker(kind):
    """Capture source acts even when execution has no registered marker yet."""
    registry = event_registry()
    if event := registry['events'].get(kind):
        return event['marker']
    if kind in registry['literal_markers'] and kind != 'pause':
        return f'({kind})'
    if kind!='pause' and re.fullmatch(r'[a-z][a-z0-9]*(?:_[a-z0-9]+)*',kind):
        return None
    raise Error('performance_policy', 'Use a registered vocal event or a lowercase semantic event name, such as creature_trill.')


def event_instruction(kind):
    return f'Give one brief, natural {kind.replace("_", " ")} in the same voice. No spoken words.'


def event_details(kind):
    marker = event_marker(kind)
    if not marker:
        return {'revision':2,'execution_state':'awaiting_mapping'}
    return {'revision':2,'marker':marker,
            **({'execution_state':'awaiting_qualification'} if kind!='laugh' else {})}


def synthesis_candidate(value, instruction):
    """Synthetic sounds are experimental input, never the printed reading."""
    from .backend import validate_request

    if (not isinstance(value,dict) or value.keys()-{'text','origin','qualification'}
            or value.get('origin')!='synthetic_nonlinguistic'
            or value.get('qualification','unqualified')!='unqualified'
            or not isinstance(value.get('text'),str) or not value['text'].strip()):
        raise Error('performance_policy','A vocal synthesis candidate needs text and origin=synthetic_nonlinguistic; it remains unqualified.')
    validate_request(value['text'],instruction=instruction)
    return {**value,'qualification':'unqualified'}


def request(reaction, *, candidate=False):
    """An explicit preview can carry an unqualified nonlinguistic hypothesis."""
    proposed = reaction.get('candidate_synthesis')
    if not candidate and proposed is None and (selected:=reaction.get('prompt_bank_selection')):
        from .prompt_banks import request_options

        return selected['synthesis'], request_options(selected)
    if candidate:
        if proposed is None:
            raise Error('performance_reaction_candidate','This vocal action has no synthetic candidate.')
        proposed = synthesis_candidate(proposed,reaction['instruction'])
        text = proposed['text']
    else:
        if proposed is not None:
            raise Error('performance_reaction_candidate','Synthetic vocalization candidates require an explicit candidate preview; execution is unqualified.')
        if reaction.get('revision',1)>=2 and not reaction.get('marker'):
            raise Error('performance_reaction_execution','This source vocal action still needs an execution mapping.')
        text = reaction.get('marker','(laugh)')
    return text, {'instruction':reaction['instruction'],'cfg_scale':1}


def reviewed_reactions(analysis, config, disabled, quoted):
    """Bind reviewed actions without guessing the referent of a pronoun."""
    entries = config.get('vocal_reactions', [])
    if not isinstance(entries, list):
        raise Error('performance_policy', 'vocal_reactions must be a list of source-bound actions.')
    checked = defaultdict(list)
    for entry in entries:
        if (not isinstance(entry, dict) or entry.keys()-{'source','speaker','kind','instruction','witnesses','candidate_synthesis','prompt_bank'}
                or not isinstance(entry.get('source'), dict)
                or entry['source'].keys()!={'block','start','end','sha256'}
                or not isinstance(entry['source']['block'],str)
                or not isinstance(entry.get('speaker'),str) or entry['speaker'] not in analysis.roles
                or not isinstance(entry.get('kind'),str)):
            raise Error('performance_policy', 'A vocal reaction needs an exact source span, known speaker and event kind.')
        source = entry['source']
        block = analysis.blocks.get(source['block'])
        start,end = source['start'],source['end']
        if (block is None or block.role!='body' or block.issue
                or type(start) is not int or type(end) is not int or not 0<=start<end<=len(block.source)
                or digest(block.source[start:end].encode())!=source['sha256']):
            raise Error('performance_policy', 'The vocal reaction no longer matches its source span.')
        sentence = next((row for row in sentence_spans(block.source)
                         if row['start']<=start<end<=row['end']), None)
        if sentence is None or any(start<b and a<end for a,b in quoted.get(block.id,())):
            raise Error('performance_policy', 'Select a narrated action within one source sentence for a vocal reaction.')
        kind = entry['kind']
        marker = event_marker(kind)
        witnesses = entry.get('witnesses', [source])
        if not isinstance(witnesses,list) or not witnesses:
            raise Error('performance_policy', 'Vocal reaction witnesses must be exact source spans.')
        for witness in witnesses:
            if (not isinstance(witness,dict) or witness.keys()!={'block','start','end','sha256'}
                    or not isinstance(witness['block'],str) or witness['block'] not in analysis.blocks
                    or type(witness['start']) is not int or type(witness['end']) is not int):
                raise Error('performance_policy', 'Vocal reaction witnesses must be exact source spans.')
            original = analysis.blocks[witness['block']].source
            if (not 0<=witness['start']<witness['end']<=len(original)
                    or digest(original[witness['start']:witness['end']].encode())!=witness['sha256']):
                raise Error('performance_policy', 'A vocal reaction witness no longer matches the source.')
        instruction = entry.get('instruction',event_instruction(kind))
        if not isinstance(instruction,str) or not instruction.strip():
            raise Error('performance_policy', 'A vocal reaction instruction must be nonempty text.')
        from .backend import validate_request

        validate_request(marker or kind, instruction=instruction)
        candidate = {}
        if 'prompt_bank' in entry:
            from .prompt_banks import intent

            intent(entry['prompt_bank'])
            if 'candidate_synthesis' in entry:
                raise Error('performance_prompt_bank','Choose a reviewed bank or an unqualified synthetic candidate for one vocal action.')
        if 'candidate_synthesis' in entry:
            if 'instruction' not in entry:
                raise Error('performance_policy','A synthetic vocalization candidate needs an explicit performance instruction.')
            candidate = {'candidate_synthesis':synthesis_candidate(entry['candidate_synthesis'],instruction),
                         'execution_state':'candidate_unqualified'}
        if block.id in disabled:
            continue
        action = {**entry,'source':dict(source),'instruction':instruction,**event_details(kind),
                  **candidate,
                  'manner':'reviewed','sentence_end':sentence['end'],
                  'witnesses':[dict(row) for row in witnesses],
                  'context':{'block':block.id,'start':sentence['start'],'end':sentence['end'],
                             'sha256':digest(block.source[sentence['start']:sentence['end']].encode())},
                  'source_policy':key(entry)}
        if any(row['source']==source and row['speaker']==entry['speaker'] for row in checked[block.id]):
            raise Error('performance_policy', 'More than one vocal reaction selects the same source action and speaker.')
        checked[block.id].append(action)
    return checked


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
            kind = (found.groupdict().get('described_kind') or
                    next((kind for kind in EVENT_VERBS if found.groupdict().get(kind)), 'laugh')).casefold()
            yield subject['actor'],subject.start('actor'),end,manner,kind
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


def reported_action_owner(analysis, block, start, end, pronoun, fragments):
    """Use a bounded reporting clause, never an arbitrary earlier speaker."""
    from .cast_attribution import REPORTING_WITNESS
    from .dialogue_context import compatible

    prior = [(part,fragment) for fragment in fragments for part in fragment['parts']
             if part['block']==block.id and part['end']<=start]
    if not prior:
        return None
    part,fragment = max(prior,key=lambda row:row[0]['end'])
    role = fragment.get('speaker')
    if (role not in analysis.roles or role=='narrator' or len(fragment['parts'])!=1
            or fragment.get('kind')!='dialogue' or fragment.get('narrative_use') or fragment.get('spoken_form')
            or fragment.get('basis') not in ('explicit_reporting_clause','direct_attribution','verified_cast_report')
            or not compatible(analysis.roles[role],pronoun.casefold())):
        return None
    text = block.source
    tail = text[part['end']:start]
    if len(tail)>140 or '\n\n' in tail:
        return None
    mention = fragment.get('mention')
    # The quoted speaker's own vocal reporting tag is delivery of those words,
    # not proof of a second sound. Require an earlier completed reporting clause.
    if not mention or mention['block']!=block.id or mention['end']>start:
        return None
    verified = fragment['basis']=='verified_cast_report'
    if verified and not any(p['block']==block.id and p['start']<=start<end<=p['end']
                            for p in fragment.get('attribution_witness',{}).get('parts',())):
        return None
    punctuation = r'[\s.!?]*'
    if mention and mention['block']==block.id:
        label = text[mention['start']:mention['end']]
        if label.casefold() in ('he','she'):
            if not verified or label.casefold()!=pronoun.casefold():
                return None
        else:
            forms = (analysis.roles[role]['label'],*analysis.roles[role].get('aliases',()))
            if label.casefold() not in {value.casefold() for value in forms}:
                return None
        name = re.escape(label)
        report = REPORTING_WITNESS.pattern
        if mention['end']<=part['start']:
            lead = text[mention['start']:part['start']]
            if (not re.fullmatch(rf'{name}\s+{report}\s*[,;:]?\s*',lead,re.I)
                    or not re.fullmatch(punctuation,tail)):
                return None
        else:
            # Retain only a same-person self-directed gesture. An addressee,
            # competing actor or a new sentence needs separate ownership proof.
            possessive = {'he':'his','she':'her'}[pronoun.casefold()]
            gesture = rf'(?:,\s*(?:wiping|rubbing|scratching) {possessive} (?:face|head|eyes|nose|hands))?'
            if not re.fullmatch(rf'\s*{report}\s+{name}{gesture}\s*[.!]\s*',tail,re.I):
                return None
    witness_start = min(part['start'],mention['start']) if mention and mention['block']==block.id else part['start']
    witnesses = [{'block':block.id,'start':witness_start,'end':start,
                  'sha256':digest(text[witness_start:start].encode())}]
    if verified:
        for p in fragment['attribution_witness']['parts']:
            raw = analysis.blocks[p['block']].source[p['start']:p['end']]
            witness = {**p,'sha256':digest(raw.encode())}
            if witness not in witnesses:
                witnesses.append(witness)
    return role,witnesses


def local_action_start(text, first, stop, owned, actor):
    """Respect an already owned thought seam and an explicit concurrent named act."""
    for part in owned:
        if (part['start']==first and first<part['end']<stop
                and not text[first:part['end']].lstrip().startswith(('"','“','«'))
                and text[first:part['end']].rstrip().endswith(('…','...'))):
            first=part['end']
            break
    # A completed physical response can introduce another named actor's act.
    # Do not search arbitrary embedded clauses, reports, memories or conditionals.
    if subject:=actor.match(text,first,stop):
        if response:=PHYSICAL_RESPONSE.match(text,subject.end(),stop):
            if actor.match(text,response.end(),stop):
                first=response.end()
    return first


def local_action_owner(analysis, block, label, start, owner):
    from .cast_evidence import INDEFINITE_REFERENCE
    from .dialogue_identity import in_scene, nominal_reference, scene_scope

    if not in_scene(scene_scope(analysis.roles[owner]),analysis.discovery['block_scenes'][block.id]):
        return False
    role=analysis.roles[owner]
    forms=(role['label'],*role.get('aliases',()))
    if any(form.casefold()==label.casefold() and nominal_reference(form)
           and INDEFINITE_REFERENCE.match(form) for form in forms):
        return any(row['entity']==owner and row['block']==block.id
                   and row['start']==start and row['end']==start+len(label)
                   for row in analysis.discovery['mentions'])
    return True


def collect(analysis, policy, document_policy, *, expanded, simultaneous=False, vocal_actions=False,
            described_actions=False, nominal_actions=False, retain_source_qualifiers=False, reported_actions=False,
            local_actions=False):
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
    labels = '|'.join(re.escape(name) for name in sorted(subjects,key=len,reverse=True))
    first_person = expanded and analysis.discovery['identity_revision']>=2
    subject = rf'\s*(?P<actor>{labels}{"|I" if first_person else ""})\s+'
    cue = re.compile(subject+LAUGH_VERB,re.I)
    actor = re.compile(subject,re.I)
    pronoun_actor = re.compile(r'\s*(?P<actor>He|She)\s+',re.I)
    verbs = '|'.join(f'(?P<{kind}>{verb})' for kind,verb in EVENT_VERBS.items()
                     if kind!='choke' or local_actions)
    choices = f'{LAUGH_VERB}|{verbs}\\b'
    described = NOMINAL_VOCAL if nominal_actions else LET_OUT
    if described_actions:
        choices = f'{LAUGH_VERB}|(?:{verbs})\\b|{described.pattern}'
    vocal = re.compile(f'(?:{choices})' if vocal_actions else LAUGH_VERB,re.I)
    joint = re.compile(rf'\s*(?P<actors>(?:{labels})(?:\s+and\s+(?:{labels}))+)'
                       r'\s+(?:both\s+)?'+LAUGH_VERB,re.I) if simultaneous else None
    beat_pattern = (
        rf'(?:shook (?:her|his|their) head|nodded|(?:turned|looked) (?:away|back|up|around|'
        rf'(?:to|toward|towards|at) (?:{labels})))')
    if described_actions:
        beat_pattern = rf'(?:{beat_pattern}|opened (?:her|his|their) mouth)'
    beat = re.compile(beat_pattern+JOIN.pattern,re.I)
    quoted = defaultdict(list)
    fragments = defaultdict(list)
    for turn in analysis.discovery['quotation_fragments']:
        for part in turn['parts']:
            quoted[part['block']].append((part['start'],part['end']))
            fragments[part['block']].append(turn)
    reviewed = reviewed_reactions(analysis,document_policy.get('performance',{}),disabled,quoted) if vocal_actions else {}
    approved = {}
    for block in analysis.document.blocks:
        if block.role!='body' or block.issue or block.id in disabled or block.id in document_policy.get('blocks',{}):
            continue
        text = visible_source(block)
        viewpoint = analysis.viewpoint_at(block.id) if first_person else None
        owned = ([part for fragment in fragments[block.id]
                  if not fragment.get('quoted',True) and len(fragment['parts'])==1
                  and fragment.get('speaker') in analysis.roles and fragment['speaker']!=NARRATOR
                  for part in fragment['parts']]
                 +[part for part in analysis.manual.get(block.id,()) if part['speaker']!=NARRATOR]) if local_actions else []
        for sentence in sentence_spans(text):
            first, stop = sentence['start'], sentence['end']
            if local_actions and vocal_actions:
                first=local_action_start(text,first,stop,owned,actor)
            candidate = text[first:stop].rstrip()
            if not candidate.endswith(('.', '!')):
                continue
            together = [(*row,'laugh') for row in joint_laugh(candidate,joint)] if joint else []
            matches = together or (named_laughs(candidate,actor,beat,vocal) if expanded else (
                (*row,'laugh') for row in original_laugh(candidate,cue)))
            reported = None
            if (reported_actions and vocal_actions and (subject:=pronoun_actor.match(candidate))
                    and text==block.source and not any(first<b and a<stop for a,b in quoted.get(block.id,()))):
                reported = reported_action_owner(analysis,block,first,stop,subject['actor'],fragments[block.id])
                if reported and (reaction:=next(named_laughs(candidate,pronoun_actor,beat,vocal),None)):
                    matches = (reaction,)
            actions = []
            for label,relative_start,relative_end,manner,kind in matches:
                owner = (reported[0] if reported and label.casefold() in ('he','she') else
                         (viewpoint['speaker'] if viewpoint else None) if label.casefold()=='i' else subjects.get(label.casefold()))
                if owner is None:
                    continue
                start,end = first+relative_start,first+relative_end
                if (local_actions and (kind=='choke' or first!=sentence['start'])
                        and not local_action_owner(analysis,block,label,start,owner)):
                    continue
                if kind=='scream' and SELF_ADDRESS.match(text[end:stop]):
                    continue
                if any(start<b and a<end for a,b in quoted.get(block.id,())):
                    continue
                if kind!='laugh' and any(first<b and a<stop for a,b in quoted.get(block.id,())):
                    continue
                if text[start:end]!=block.source[start:end]:
                    continue
                manner = manner.casefold()
                source = {'block':block.id,'start':start,'end':end,
                          'sha256':digest(block.source[start:end].encode())}
                presentation = analysis.presentation_label(viewpoint,block.id,start,owner)
                instruction = LAUGH_DIRECTIONS.get(manner,LAUGH) if kind=='laugh' else event_instruction(kind)
                context_end = first+len(candidate)
                qualifiers = []
                if described_actions and kind!='laugh' and (description:=described.search(text,start,end)):
                    quality = description['qualities'].strip()
                    if quality:
                        left = description.start('qualities')
                        right = left+len(description['qualities'].rstrip())
                        qualifiers.append({'kind':'physical_delivery','source':{
                            'block':block.id,'start':left,'end':right,
                            'sha256':digest(block.source[left:right].encode())}})
                        instruction = f'Give one {quality} {kind} in the same voice. No spoken words.'
                    continuation = DESCRIBED_AFFECT.match(text,stop)
                    if (continuation and continuation['kind'].casefold()==kind
                            and not any(stop<b and a<continuation.end() for a,b in quoted.get(block.id,()))
                            and text[stop:continuation.end()]==block.source[stop:continuation.end()]):
                        left,right = continuation.span('affect')
                        qualifiers.append({'kind':'expressive_intent','source':{
                            'block':block.id,'start':left,'end':right,
                            'sha256':digest(block.source[left:right].encode())},
                            'simultaneous':bool(continuation['together'])})
                        instruction += f' Let it express {continuation["affect"]}'
                        instruction += ' together.' if continuation['together'] else '.'
                        context_end = continuation.end()
                actions.append({
                    'kind':kind,'manner':manner,'speaker':owner,
                    'source':source,'sentence_end':first+len(candidate),
                    'instruction':instruction,
                    **({'witnesses':reported[1],'source_ownership':'bounded_prior_reporting'} if reported else {}),
                    **({'source_qualifiers':qualifiers} if qualifiers else {}),
                    **({**event_details(kind),'context':{
                        'block':block.id,'start':first,'end':context_end,
                        'sha256':digest(block.source[first:context_end].encode())}} if vocal_actions else {'revision':REVISION}),
                    **({'presentation_label':presentation} if presentation else {}),
                })
            if actions:
                if simultaneous:
                    tag_groups(actions, text)
                approved.setdefault(block.id,[]).extend(actions)
    for block_id,actions in reviewed.items():
        # Reviewed source actions replace overlapping inferred actions for that
        # performer, without changing the owner of any narrated word.
        inferred = approved.get(block_id,[])
        if retain_source_qualifiers:
            prior = {(row['speaker'],row['kind'],key(row['source'])):row for row in inferred}
            for action in actions:
                original = prior.get((action['speaker'],action['kind'],key(action['source'])),{})
                if qualifiers:=original.get('source_qualifiers'):
                    action['source_qualifiers'] = list(qualifiers)
        approved[block_id] = sorted([
            row for row in inferred if not any(row['speaker']==action['speaker']
                and row['source']['start']<action['source']['end']
                and action['source']['start']<row['source']['end'] for action in actions)
        ]+actions,key=lambda row:row['source']['start'])
    return approved


def verify_reviewed_scope(plan, collected):
    expected = {row['source_policy'] for rows in collected.values() for row in rows if 'source_policy' in row}
    found = [row['source_policy'] for unit in plan['utterances'] for row in unit.get('reactions_after',())
             if 'source_policy' in row]
    if set(found)!=expected or len(found)!=len(expected):
        raise Error('performance_reaction_scope', 'A reviewed vocal action did not map to one narrated source occurrence.')


def bind(plan, backend, voices):
    from .performance import supports_prose_direction
    from . import cuda_speech
    from .prompt_banks import definitions, matching

    units = plan['utterances']
    if not any(unit.get('reactions_after') for unit in units):
        return
    capable = supports_prose_direction(backend)
    bank_capable = capable or cuda_speech.matches_pinned_recipe(backend)
    banks = definitions(plan.get('policy',{}).get('document',{}).get('performance',{}))
    next_id = max(int(unit['id'][1:]) for unit in units)+1
    labels = {role['id']:role['label'] for role in plan['full_cast']['roles']}
    expanded = []
    for unit in units:
        expanded.append(unit)
        if not bank_capable:
            if any(action.get('prompt_bank') for action in unit.get('reactions_after',())):
                raise Error('performance_prompt_bank','This backend cannot bind the requested vocal prompt bank.')
            continue
        for planned in unit.get('reactions_after',()):
            if 'candidate_synthesis' in planned:
                continue
            actor = planned['speaker']
            bank = matching(banks,planned['prompt_bank'],backend,voices.get(actor),'vocal',planned['kind']) if (
                planned.get('prompt_bank')) else None
            if planned.get('prompt_bank') and bank is None:
                raise Error('performance_prompt_bank','No reviewed bank matches this voice, backend and vocal action.')
            if not capable and bank is None:
                continue
            # Preserve the existing laugh route. A catalogue spelling does not
            # qualify execution of newly captured semantic actions.
            if planned.get('revision',1)>=2 and planned['kind']!='laugh' and bank is None:
                continue
            if planned.get('revision',1)>=2 and not planned.get('marker') and bank is None:
                continue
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


def lexical_observation(observed, kind='laugh'):
    if kind=='laugh':
        return '' if VOCALIZATION.fullmatch(observed.strip()) else observed
    event = event_registry()['events'].get(kind,{})
    labels = '|'.join(map(re.escape,dict.fromkeys([kind.replace('_',' '),*event.get('asr_annotations',())])))
    annotation = rf'(?:\[(?:{labels})\]|\((?:{labels})\))[.!?]*'
    return '' if re.fullmatch(annotation,observed.strip(),re.I) else observed


def shared_speech(first, second, kind='laugh'):
    """Find corroborated speech inside a request with no expected words."""
    from .speech_compare import comparison_tokens

    left, right = (comparison_tokens(lexical_observation(text,kind)) for text in (first, second))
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
