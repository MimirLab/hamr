"""Literal descriptions of a named character in narrated prose."""
from collections import defaultdict
import re

from .boundaries import sentence_spans
from .cast_dossier import source_part
from .dialogue_analysis import visible_source
from .dialogue_identity import in_scene, person_name, scene_scope


PRESENTATION = {'woman':'feminine','girl':'feminine','lady':'feminine',
                'man':'masculine','boy':'masculine','gentleman':'masculine'}
DESCRIPTORS = ('enormous|small|tall|short|large|slight|stout|slim|slender|stocky|broad-shouldered|'
               'elderly|older|old|young|middle-aged|matronly|striking|graceful|frail|robust|burly|'
               'pale|ruddy|bald|bearded|well-dressed|dignified|quiet|unassuming')
PORTRAYAL = re.compile(
    rf'\s+(?:is|was)\s+(?P<description>an?\s+(?:(?:{DESCRIPTORS})(?:,\s*|\s+)){{0,4}}'
    rf'(?P<noun>{"|".join(PRESENTATION)}))\b',re.I)
REGISTER = {'deep':'low','low-pitched':'low','high-pitched':'high'}
VOICE = re.compile(
    rf'\s+(?:has|had|normally (?:speaks|spoke) in|usually (?:speaks|spoke) in)\s+'
    rf'(?P<description>an?\s+(?:very\s+)?(?P<pitch>{"|".join(REGISTER)})'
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


def named_descriptions(analysis, *, bodies=False, possessives=False):
    """Collect exact subject and description spans for uniquely named speakers."""
    from .cast_embodiment import DESCRIPTION as BODY_DESCRIPTION, LIMITED_BODY
    from .full_cast import authored_ownership

    by_name = defaultdict(set)
    for role,row in analysis.roles.items():
        if role!='narrator':
            for name in {row['label'],*row.get('aliases',())}:
                if printed := person_name(name):
                    by_name[printed.casefold()].add(role)
    if not by_name:
        return {}
    names = [r'\s+'.join(map(re.escape,name.split())) for name in sorted(by_name,key=lambda name:(-len(name),name))]
    name_pattern = re.compile(r'\s*(?P<name>'+'|'.join(names)+r')(?![\w\u2019\x27-])',re.I)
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
    for block in analysis.document.blocks:
        if block.role!='body' or block.issue:
            continue
        text = visible_source(block)
        scene = scenes[block.id]
        occupied = [*excluded[block.id],*authored_ownership(block.source,block.locator),
                    *analysis.manual.get(block.id,())]
        for line in sentence_spans(text):
            start,end = line['start'],line['end']
            subject = name_pattern.match(text,start,end)
            if not subject:
                continue
            name = ' '.join(subject['name'].casefold().split())
            eligible = [role for role in by_name[name] if in_scene(scene_scope(analysis.roles[role]),scene)]
            if len(eligible)!=1:
                continue
            scope = 'named_narration'
            if bodies:
                match = BODY_DESCRIPTION.match(text,subject.end(),end)
                if not match or LIMITED_BODY.search(text,match.end(),end):
                    continue
                dimension,value = 'body',match['body'].casefold()
            elif match := PORTRAYAL.match(text,subject.end(),end):
                dimension,value = 'presentation',PRESENTATION[match['noun'].casefold()]
            elif match := VOICE.match(text,subject.end(),end):
                dimension,value = 'register',REGISTER[match['pitch'].casefold()]
            elif possessives and (match := OWN_ACTION.match(text,subject.end(),end)):
                scope = 'possessive_action'
                possessive = next(item for item in match.groups() if item is not None)
                dimension,value = 'presentation','feminine' if possessive.casefold()=='her' else 'masculine'
            else:
                continue
            first,last = subject.start('name'),match.end()
            if scene in unclosed and (analysis.block_order[block.id],last)>unclosed[scene]:
                continue
            if (text[first:last]!=block.source[first:last] or LIMITED.match(text,last,end)
                    or RETRACTED.search(text,last,end)
                    or any(first<part['end'] and part['start']<last for part in occupied)):
                continue
            proof = source_part(analysis.blocks,{'block':block.id,'start':first,'end':last})
            description = match.groupdict().get('description',match[0].strip())
            results[eligible[0]].append({'scope':scope,'dimension':dimension,'value':value,
                'description':description,'source':proof})
    return results
