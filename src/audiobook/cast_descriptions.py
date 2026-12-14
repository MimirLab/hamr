"""Literal descriptions of a named character in narrated prose."""
from collections import defaultdict
from itertools import pairwise
import re

from .boundaries import sentence_spans
from .cast_age import AGE_BEFORE_NAME, AGE_ELSEWHERE, AGES, AMBIGUOUS_PERSON_AGE_REVISION, age_after_name, years_old
from .cast_age import DESCRIPTION as AGE_DESCRIPTION
from .cast_dossier import source_part
from .cast_embodiment import BODY, CREATURE_BODY, CREATURE_VOICE_FIT
from .core import digest
from .dialogue_analysis import visible_source
from .dialogue_identity import in_scene, person_name, scene_scope


PRESENTATION = {'woman':'feminine','girl':'feminine','lady':'feminine',
                'man':'masculine','boy':'masculine','gentleman':'masculine'}
AGED_PRESENTATION = {**PRESENTATION,'schoolboy':'masculine','schoolgirl':'feminine'}
DESCRIPTORS = ('enormous|small|tall|short|large|slight|stout|slim|slender|stocky|broad-shouldered|'
               'elderly|older|old|young|middle-aged|matronly|striking|graceful|frail|robust|burly|'
               'pale|ruddy|bald|bearded|well-dressed|dignified|quiet|unassuming')
PORTRAYAL = re.compile(
    rf'\s+(?:is|was)\s+(?P<description>an?\s+(?:(?:{DESCRIPTORS})(?:,\s*|\s+)){{0,4}}'
    rf'(?P<noun>{"|".join(PRESENTATION)}))\b',re.I)
REGISTER = {'deep':'low','low-pitched':'low','high-pitched':'high'}
REGISTER_DEGREE_REVISION = 280
VOICE = re.compile(
    rf'\s+(?:has|had|normally (?:speaks|spoke) in|usually (?:speaks|spoke) in)\s+'
    rf'(?P<description>an?\s+(?:(?P<degree>very)\s+)?(?P<pitch>{"|".join(REGISTER)})'
    r'(?:,?\s+(?:and\s+)?(?:rough|husky|breathy|clear|rounded|gravelly))?\s+voice)\b',re.I)
OWN_ACTION = re.compile(
    r'\s+(?:(?:shook|bowed|turned|nodded)\s+(?P<head>her|his)\s+head'
    r'|(?:closed|opened|rolled|blinked)\s+(?P<eyes>her|his)\s+eyes'
    r'|(?:clenched|set)\s+(?P<jaw>her|his)\s+jaw'
    r'|gritted\s+(?P<teeth>her|his)\s+teeth'
    r'|raised\s+(?P<brows>her|his)\s+eyebrows)\b',re.I)
LIMITED = re.compile(
    r'\s*,?\s*(?:for (?:the|that) (?:part|role|play)|(?:on|for the) stage|in (?:the|a|that) (?:play|'
    r'picture|portrait|photograph|dream|vision|flashback|disguise)|who (?:was|were) actually|'
    r'used to|until|back then|at the time|for (?:a (?:while|moment)|the moment|now)|'
    r'but (?:now|no longer)|as a child|'
    r'(?:that|this) (?:morning|evening|night|day)|when (?:she|he|they) (?:was|were) young|'
    r'at (?:the )?age of|(?:only )?pretend\w*|appeared? to be|or so|as (?:we|I) thought)\b',re.I)
RETRACTED = re.compile(r'\bor so (?:I|we) (?:thought|believed|were told)\b',re.I)
COORDINATED_CLAUSE = re.compile(r',\s*(?:and|but|yet)\s+',re.I)
GROUP_AGE = re.compile(r'\s+(?:are|were)\s+(?:all\s+)?(?:still\s+)?children(?=\s*[.!?]|\s*$)',re.I)
GROUP_REFERENCE = re.compile(r'\s*(?:but\s+|and\s+|however,\s+)?the children themselves\b',re.I)
GROUP_SUBJECT = re.compile(r'\s+(?:are|were|will|would|had|have|did|shall|should|could|can|must)\b',re.I)
GROUP_START = re.compile(r'\s*(?:(?:and|but)\s+)?',re.I)
NAMED_APPOSITION_REVISION = 436
APPOSITION = re.compile(
    r'\s*[,—–]\s+(?P<description>(?:a|an|the)\s+'
    r'(?P<modifiers>(?:[^\W\d_]+(?:-[^\W\d_]+)*(?:,?\s+)){0,5}?)'
    r'(?P<person>man|woman|boy|girl|gentleman|lady|person))\b(?![’\x27]s\b)',re.I)
APPOSITION_RELATION = frozenset(('a','an','the','and','or','of','for','from','to','with','without','like','as',
    'who','whose','that','in','beside','behind','near','not','never','no','former','formerly',
    'alleged','allegedly','supposed','supposedly','apparent','apparently','seemingly','pretend',
    'imaginary','possible','playing','portraying','imitating','impersonating','disguised'))
APPOSITION_CONDITIONAL = re.compile(r'\b(?:if|suppose|pretend|imagined?|wish|not|never)\b[^.!?;]*$',re.I)
APPOSITION_CONFLICT = re.compile(
    r'\s+(?:and|or)\s+(?:(?:a|an|the)\s+)?(?:(?:old|young|elderly|little)\s+)?'
    r'(?:man|woman|boy|girl|gentleman|lady|person)\b',re.I)


def appositive_descriptions(analysis, block, text, scene, names, by_name, occupied, unclosed):
    """Carry an unambiguously named, narrated personal description into casting."""
    pattern = re.compile(r'(?<![\w’\x27-])(?P<name>'+'|'.join(names)+r')(?![\w’\x27-])',re.I)
    for sentence in sentence_spans(text):
        start,end = sentence['start'],sentence['end']
        for subject in pattern.finditer(text,start,end):
            match = APPOSITION.match(text,subject.end(),end)
            if not match:
                continue
            modifiers = set(re.findall(r'[^\W\d_]+(?:-[^\W\d_]+)*',match['modifiers'].casefold()))
            lead = list(text[start:subject.start()])
            for part in occupied:
                first,last = max(start,part['start']),min(subject.start(),part['end'])
                if first<last:
                    lead[first-start:last-start] = ' '*(last-first)
            if (modifiers & APPOSITION_RELATION
                    or APPOSITION_CONDITIONAL.search(''.join(lead))
                    or LIMITED.match(text,match.end(),end) or RETRACTED.search(text,match.end(),end)
                    or APPOSITION_CONFLICT.match(text,match.end(),end)):
                continue
            name = ' '.join(subject['name'].casefold().split())
            roles = [role for role in by_name[name] if in_scene(scene_scope(analysis.roles[role]),scene)]
            if len(roles)!=1:
                continue
            first,last = subject.start(),match.end()
            if (text[first:last]!=block.source[first:last]
                    or any(first<part['end'] and part['start']<last for part in occupied)
                    or scene in unclosed and (analysis.block_order[block.id],last)>unclosed[scene]):
                continue
            person = match['person'].casefold()
            ages = ({'older'} if modifiers & {'old','older','elderly'} or
                    'aged' in modifiers and 'middle' not in modifiers else set())
            if 'middle-aged' in modifiers or {'middle','aged'}<=modifiers:
                ages.add('middle-aged')
            if modifiers & {'teenage','teenaged'}:
                ages.add('teenage')
            elif person in ('boy','girl') and ('little' in modifiers or
                    analysis.discovery.get('identity_revision',0)<AMBIGUOUS_PERSON_AGE_REVISION):
                ages.add('child')
            elif 'young-adult' in modifiers:
                ages.add('young adult')
            elif modifiers & {'young','youthful'} and (person not in ('boy','girl') or
                    analysis.discovery.get('identity_revision',0)<AMBIGUOUS_PERSON_AGE_REVISION):
                ages.add('young')
            if len(ages)>1:
                continue
            proof = source_part(analysis.blocks,{'block':block.id,'start':first,'end':last})
            common = {'description':match['description'],'source':proof,'basis':'named_apposition'}
            role, = roles
            if person in PRESENTATION:
                yield role,{'scope':'named_narration','dimension':'presentation',
                            'value':PRESENTATION[person],**common}
            if ages:
                yield role,{'scope':'portrayal_age','dimension':'age','value':next(iter(ages)),**common}


def speaking_form(body):
    return re.compile(rf'\s*(?:Then\s+)?the\s+(?P<body>{body})\s+'
                     r"(?:spoke|began to speak|opened (?:its|his|her|their) mouth)[.:]\s*",re.I)


SPEAKING_FORM = speaking_form(BODY)
SPEAKING_CREATURE = speaking_form(CREATURE_BODY)
EMERGING_VOICE = re.compile(r"\s*The voice that emerged\s+(?:was|is)\s+",re.I)
INTRODUCED_REGISTER = {**REGISTER,'low pitched':'low','high pitched':'high'}
INTRODUCED_TEXTURE = dict.fromkeys(('mangled','rough','rasping','gravelly'),'dense rough edge')
VOICE_WORDS = '|'.join(map(re.escape,(*INTRODUCED_REGISTER,*INTRODUCED_TEXTURE)))
VOICE_QUALITY = re.compile(rf'(?:(?P<degree>so|very)\s+)?(?P<quality>{VOICE_WORDS})\b',re.I)
VOICE_QUALITIES_JOIN = re.compile(r'\s*(?:,\s*(?:and\s+)?|and\s+)',re.I)
VOICE_QUALIFIER = re.compile(
    r'\b(?:for (?:a|the) (?:second|moment|first time)|this time|for now|just then|'
    r'imitat\w*|pretend\w*|as a joke|back to normal|returned to normal|'
    r'(?:with|from) (?:rage|anger|fear|pain))\b',re.I)


TEMPORARY_DELIVERY = re.compile(
    r'\b(?:whisper\w*|shout\w*|scream\w*|shriek\w*|squeak\w*|trembling|shaking|'
    r'frightened|panicked|disguis\w*|impersonat\w*)\b',re.I)
PLAIN_VOICE = re.compile(
    r"(?:(?P<has>\s+(?:has|had) a )|['’]s voice (?:was|is) )(?:(?P<degree>very) )?"
    r'(?P<pitch>high|low|deep)(?:[- ]pitched)?(?(has) voice)(?=[.!]?\s*$)',re.I)

# A standalone description can guide casting without asserting a permanent
# habit. Match the entire sentence so a cause, comparison or time limit
# cannot be silently dropped from the observation.
OBSERVED_PITCH = re.compile(
    r'\s*The voice (?:was|is|sounded) (?:(?:very|quite|rather) )?'
    r'(?P<pitch>high|low|deep)(?:[- ]pitched)?'
    r'(?:(?:,\s*(?:and )?| and )(?:almost |slightly )?'
    r'(?:melodic|musical|clear|bright|soft|smooth|rough|husky|gravelly|rasping|nasal|breathy))?'
    r'[.!]?\s*',re.I)


def observed_registers(analysis):
    """Reuse the verified turn and its narrator span without changing either."""
    result = defaultdict(list)
    for role,windows in analysis.voice_observations.items():
        for anchor,cue in windows:
            source = cue['source']
            match = OBSERVED_PITCH.fullmatch(source['text'])
            turn = anchor['source']['text'][:anchor['speech'][0]['start']]
            if (not match or VOICE_QUALIFIER.search(analysis.blocks[source['block']].source)
                    or VOICE_QUALIFIER.search(turn) or TEMPORARY_DELIVERY.search(turn)):
                continue
            result[role].append({'dimension':'register','scope':'observed_voice',
                                 'value':'high' if match['pitch'].casefold()=='high' else 'low',
                                 'source':source,'related_sources':[anchor['source']]})
    return result


def introduced_voice(analysis, block, witnesses):
    """Read a direct description of the voice just introduced by narration."""
    if visible_source(block)!=block.source:
        return
    first = next(iter(sentence_spans(block.source)),None)
    if not first or not (lead:=EMERGING_VOICE.match(first['text'])) or VOICE_QUALIFIER.search(block.source):
        return
    traits = {}
    start = lead.end()
    while match := VOICE_QUALITY.match(first['text'],start):
        trait = match['quality'].casefold()
        traits[trait] = traits.get(trait,False) or bool(match['degree'])
        if not (join:=VOICE_QUALITIES_JOIN.match(first['text'],match.end())):
            break
        start = join.end()
    if not traits:
        return
    source = source_part(analysis.blocks,{'block':block.id,'start':first['start'],'end':first['end']})
    for trait,marked in traits.items():
        dimension,value = (('register',INTRODUCED_REGISTER[trait]) if trait in INTRODUCED_REGISTER
                           else ('texture',INTRODUCED_TEXTURE[trait]))
        yield {'scope':'narrated_descriptor','dimension':dimension,'value':value,
               'description':f'a {trait} voice','source':source,'related_sources':witnesses,
               **({'degree':'very'} if marked and dimension=='register'
                  and analysis.discovery['identity_revision']>=REGISTER_DEGREE_REVISION else {})}


def reviewed_speaking_descriptions(analysis, *, voice_quality=False):
    """Carry a narrated introduction to the owner of a witnessed speaking turn."""
    from .cast_embodiment import body_name
    from .dialogue_live_speech import CREATURE_SPEECH_IDENTITY
    from .full_cast import authored_ownership

    turns = [(block_id,edits[0],None) for block_id,edits in analysis.manual.items() if len(edits)==1]
    for fragment in analysis.discovery['quotation_fragments']:
        witness = fragment.get('attribution_witness',{})
        if (witness.get('identity')!=CREATURE_SPEECH_IDENTITY or fragment.get('quoted') is not False
                or len(fragment['parts'])!=1):
            continue
        part, = fragment['parts']
        if part['block'] not in analysis.manual:
            turns.append((part['block'],{**part,'speaker':fragment['speaker']},witness['parts']))

    results = defaultdict(list)
    creature_frames = analysis.source_voice_fit>=CREATURE_VOICE_FIT
    pattern = SPEAKING_CREATURE if creature_frames else SPEAKING_FORM
    scenes = analysis.discovery['block_scenes']
    blocks = tuple(analysis.blocks.values())
    for block_id,edit,witness in turns:
        index = analysis.block_order[block_id]
        if not index:
            continue
        turn, introduction = blocks[index], blocks[index-1]
        if witness is not None and {
            'block':introduction.id,'start':0,'end':len(introduction.source),
            'visible_sha256':digest(introduction.source.encode()),
        } not in witness:
            continue
        role = edit['speaker']
        if (role=='narrator' or role not in analysis.roles
                or turn.role!='body' or turn.issue or introduction.role!='body' or introduction.issue
                or scenes.get(block_id) is None or scenes[block_id]!=scenes.get(introduction.id)
                or edit['start']!=len(turn.source)-len(turn.source.lstrip())
                or edit['end']!=len(turn.source.rstrip())
                or introduction.id in analysis.manual
                or any(authored_ownership(introduction.source,introduction.locator))
                or analysis.discovery['spans'].get(introduction.id)):
            continue
        if visible_source(introduction)!=introduction.source or visible_source(turn)!=turn.source:
            continue
        match = pattern.fullmatch(introduction.source)
        if not match or not (body:=body_name(match['body'],analysis.source_voice_fit,creature_frames=creature_frames)):
            continue
        source = source_part(analysis.blocks,{'block':introduction.id,
                             'start':len(introduction.source)-len(introduction.source.lstrip()),
                             'end':len(introduction.source.rstrip())})
        speech = source_part(analysis.blocks,{'block':block_id,'start':edit['start'],'end':edit['end']})
        article = 'an' if body[0] in 'aeiou' else 'a'
        results[role].append({'scope':'narrated_descriptor','dimension':'body','value':body,
                              'description':f'{article} {body}','source':source,'related_sources':[speech]})
        if voice_quality and index+1<len(blocks):
            detail = blocks[index+1]
            if (detail.role=='body' and not detail.issue and scenes.get(detail.id)==scenes[block_id]
                    and detail.id not in analysis.manual and not analysis.discovery['spans'].get(detail.id)
                    and not any(authored_ownership(detail.source,detail.locator))):
                results[role].extend(introduced_voice(analysis,detail,[source,speech]))
    return results


def linked_bodies(analysis):
    """Use the narrator's lasting descriptor only for the actor proven to own it."""
    from .cast_embodiment import body_name

    results = defaultdict(list)
    creature_frames = analysis.source_voice_fit>=CREATURE_VOICE_FIT
    for link in analysis.discovery['identity_links']:
        if not (descriptor:=link.get('narrated_descriptor')):
            continue
        role = analysis.role_redirects.get(link['role'],link['role'])
        body = body_name(descriptor['form'],analysis.source_voice_fit,creature_frames=creature_frames)
        if not body or role not in analysis.roles:
            continue
        parts = [part for group in descriptor['witnesses'] for part in group]
        if any(part['start']<row['end'] and row['start']<part['end']
               for part in parts for row in analysis.manual.get(part['block'],())):
            continue
        sources = [source_part(analysis.blocks,part) for part in parts]
        if not sources or None in sources:
            continue
        # The end of the gloss names the descriptor, including in a wrapped PDF.
        primary = sources.pop()
        article = 'an' if body[0] in 'aeiou' else 'a'
        results[role].append({'scope':'narrated_descriptor','dimension':'body','value':body,
                              'description':f'{article} {body}','source':primary,'related_sources':sources})
    return results


def named_descriptions(analysis, *, bodies=False, possessives=False, ages=False, numerical_ages=False,
                       series_forms=False, appositives=False):
    """Collect exact subject and description spans for uniquely named speakers."""
    from .cast_embodiment import (CREATURE_DESCRIPTION, CREATURE_FORM_WORD, CREATURE_SERIES_FORM,
                                  DESCRIPTION, FORM_WORD, LIMITED_BODY, SERIES_FORM, body_name)
    from .full_cast import authored_ownership

    creature_frames = analysis.source_voice_fit>=CREATURE_VOICE_FIT
    body_pattern = CREATURE_DESCRIPTION if creature_frames else DESCRIPTION
    form_pattern = CREATURE_SERIES_FORM if creature_frames else SERIES_FORM
    form_word = CREATURE_FORM_WORD if creature_frames else FORM_WORD
    by_name = defaultdict(set)
    for role,row in analysis.roles.items():
        if role!='narrator':
            for name in {row['label'],*row.get('aliases',())}:
                if printed := person_name(name):
                    by_name[printed.casefold()].add(role)
            label = ' '.join(row['label'].casefold().split())
            if (series_forms and label.startswith('the ')
                    and row.get('discovery') in ('explicit_reporting_clause','direct_attribution')
                    and scene_scope(row) is not None):
                by_name[label].add(role)
    if not by_name:
        return {}
    names = [r'\s+'.join(map(re.escape,name.split())) for name in sorted(by_name,key=lambda name:(-len(name),name))]
    boundary = (r"(?=['’]s voice |[^\w’'-]|$)" if analysis.source_voice_fit>=19
                else r"(?![\w’'-])")
    name_pattern = re.compile(r'\s*(?P<name>'+'|'.join(names)+r')'+boundary,re.I)
    excluded = defaultdict(list)
    for fragment in analysis.discovery['quotation_fragments']:
        for part in fragment['parts']:
            excluded[part['block']].append(part)
    scenes = analysis.discovery['block_scenes']
    unclosed = {}
    for part in analysis.discovery['unresolved']:
        if part['reason']=='unclosed_quotation':
            scene = scenes[part['block']]
            location = analysis.block_order[part['block']],part['start']
            unclosed[scene] = min(location,unclosed.get(scene,location))

    results = defaultdict(list)
    narrative = []
    groups_possible = ages and any(GROUP_AGE.search(block.source) or GROUP_REFERENCE.search(block.source)
                                   for block in analysis.document.blocks)
    for block in analysis.document.blocks:
        if block.role!='body' or block.issue:
            if groups_possible:
                narrative.append(None)
            continue
        if series_forms and not form_word.search(block.source):
            continue
        text = visible_source(block)
        scene = scenes[block.id]
        occupied = [*excluded[block.id],*authored_ownership(block.source,block.locator),
                    *analysis.manual.get(block.id,())]
        if appositives and not (bodies or series_forms):
            for role,observation in appositive_descriptions(
                    analysis,block,text,scene,names,by_name,occupied,unclosed):
                if ages or observation['dimension']=='presentation':
                    results[role].append(observation)
        sentences = list(sentence_spans(text))
        if groups_possible:
            for line in sentences:
                first,last = line['start'],line['end']
                if (text[first:last]==block.source[first:last]
                        and (scene not in unclosed or (analysis.block_order[block.id],last)<=unclosed[scene])
                        and not any(first<part['end'] and part['start']<last for part in occupied)):
                    narrative.append((block.id,scene,first,last,text[first:last]))
                else:
                    narrative.append(None)
        spans = ((start,line['end'],start==line['start']) for line in sentences
                 for start in (line['start'],*(match.end() for match in
                     (COORDINATED_CLAUSE.finditer(text,line['start'],line['end']) if ages else ()))))
        for start,end,initial in spans:
            prefix = AGE_BEFORE_NAME.match(text,start,end) if numerical_ages else None
            subject = name_pattern.match(text,prefix.end() if prefix else start,end)
            if not subject:
                continue
            name = ' '.join(subject['name'].casefold().split())
            eligible = [role for role in by_name[name] if in_scene(scene_scope(analysis.roles[role]),scene)]
            if len(eligible)!=1:
                continue
            scope = 'named_narration'
            numeric = (prefix or age_after_name(text,subject.end(),end)) if numerical_ages else None
            if numeric:
                match = numeric if not prefix else subject
                dimension,value = 'age_years',years_old(numeric)
                scope = 'numeric_narration'
            elif ages and (match:=AGE_DESCRIPTION.match(text,subject.end(),end)):
                dimension,value = 'age',AGES[match['noun'].casefold()]
            elif not initial:
                continue
            elif bodies or series_forms:
                pattern = form_pattern if series_forms else body_pattern
                match = pattern.match(text,subject.end(),end)
                if not match or LIMITED_BODY.search(text,match.end(),end):
                    continue
                value = ('human' if series_forms and match['human'] else
                         body_name(match['body'],analysis.source_voice_fit,creature_frames=creature_frames))
                if not value:
                    continue
                dimension = 'body'
            elif match := PORTRAYAL.match(text,subject.end(),end):
                dimension,value = 'presentation',PRESENTATION[match['noun'].casefold()]
            elif match := VOICE.match(text,subject.end(),end):
                dimension,value = 'register',REGISTER[match['pitch'].casefold()]
            elif (analysis.source_voice_fit>=19 and (match:=PLAIN_VOICE.match(text,subject.end(),end))
                  and not VOICE_QUALIFIER.search(text)):
                dimension,value = 'register','high' if match['pitch'].casefold()=='high' else 'low'
            elif possessives and (match := OWN_ACTION.match(text,subject.end(),end)):
                scope = 'possessive_action'
                possessive = next(item for item in match.groups() if item is not None)
                dimension,value = 'presentation','feminine' if possessive.casefold()=='her' else 'masculine'
            else:
                continue
            first,last = prefix.start('years') if prefix else subject.start('name'),match.end()
            if scene in unclosed and (analysis.block_order[block.id],last)>unclosed[scene]:
                continue
            if (text[first:last]!=block.source[first:last] or LIMITED.match(text,last,end)
                    or RETRACTED.search(text,last,end)
                    or any(first<part['end'] and part['start']<last for part in occupied)):
                continue
            proof = source_part(analysis.blocks,{'block':block.id,'start':first,'end':last})
            description = match.groupdict().get('description',match[0].strip())
            row = {'scope':scope,'dimension':dimension,'value':value,'description':description,'source':proof}
            if (dimension=='register' and match['degree']
                    and analysis.discovery['identity_revision']>=REGISTER_DEGREE_REVISION):
                row['degree'] = 'very'
            if numeric:
                row.update(description=' '.join(text[first:last].split()),
                           elsewhere=bool(AGE_ELSEWHERE.match(text,last,end)))
                noun = (numeric.groupdict().get('noun') or '').casefold()
                if not row['elsewhere'] and (presentation:=AGED_PRESENTATION.get(noun)):
                    if literal:=PORTRAYAL.match(text,subject.end(),end):
                        detail = source_part(analysis.blocks,{'block':block.id,'start':first,'end':literal.end()})
                        words = literal['description']
                    else:
                        detail = proof
                        words = f'a {noun}'
                    results[eligible[0]].append({'scope':'named_narration','dimension':'presentation',
                                                 'value':presentation,'description':words,'source':detail})
            results[eligible[0]].append(row)
    if narrative:
        for role,observation in described_groups(analysis,by_name,names,narrative,results):
            results[role].append(observation)
    return results


def described_groups(analysis, by_name, names, narrative, direct):
    """Link literal plural ages to a printed, coordinated set of people."""
    member = rf'(?:{"|".join(names)})(?![\w’\x27-])'
    coordination = re.compile(rf'(?<![\w’\x27-]){member}(?:,\s+{member})*,?\s+and\s+{member}',re.I)
    name = re.compile(member,re.I)
    ages = {role:{row['value']:row['source'] for row in rows if row['dimension']=='age'}
            for role,rows in direct.items()}
    for entry,following in pairwise([*narrative,None]):
        if not entry:
            continue
        block,scene,start,_,text = entry
        groups = [group for group in coordination.finditer(text) if GROUP_SUBJECT.match(text,group.end())]
        if len(groups)!=1:
            continue
        group, = groups
        candidates = [{role for role in by_name[' '.join(match[0].casefold().split())]
                       if in_scene(scene_scope(analysis.roles[role]),scene)}
                      for match in name.finditer(group[0])]
        if any(len(roles)!=1 for roles in candidates):
            continue
        members = {next(iter(roles)) for roles in candidates}
        if len(members)!=len(candidates):
            continue
        source = {'block':block,'start':start+group.start(),'end':start+group.end()}
        support = []
        if GROUP_START.fullmatch(text,0,group.start()) and (fact:=GROUP_AGE.match(text,group.end())):
            source['end'] = start+fact.end()
        elif (following and following[1]==scene
              and (fact:=GROUP_REFERENCE.match(following[-1]))
              and not any('adult' in ages.get(role,{}) for role in members)):
            # “The children” can also denote adult descendants. Require a
            # separate, literal age description of a named member.
            anchors = [span for role in sorted(members) for value,span in ages.get(role,{}).items()
                       if value!='adult']
            if not anchors:
                continue
            first = following[2]
            support = [source_part(analysis.blocks,{'block':following[0],'start':first,
                                                   'end':first+fact.end()}),anchors[0]]
        else:
            continue
        witness = source_part(analysis.blocks,source)
        for role in sorted(members):
            yield role,{'scope':'named_narration','dimension':'age','value':'child',
                        'description':'a child','source':witness,
                        **({'related_sources':support} if support else {})}
