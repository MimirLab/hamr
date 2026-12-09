"""Carry exact pronunciation witnesses into voice design independently of prose summaries."""
from collections import defaultdict
from itertools import pairwise
import re

from .cast_voice_routes import PRONUNCIATION
from .cast_age import AMBIGUOUS_PERSON_AGE_REVISION
from .core import key
from .dialogue_analysis import visible_source


NORTHWEST = 'Use everyday Pacific Northwest American English.'
PLACE_DIRECTIONS = {
    alias: f'Use {route.aliases[0].title()} pronunciation in English.'
    for route in PRONUNCIATION.values() for alias in route.aliases
}
PLACE_DIRECTIONS.update(dict.fromkeys(('seattle','washington','washington state','pacific northwest'),
                                     NORTHWEST))
PLACE_DIRECTIONS['idaho'] = 'Use light Inland Northwest American pronunciation with clearly sounded r.'
PLACES = '|'.join(map(re.escape,sorted(PLACE_DIRECTIONS,key=len,reverse=True)))
ORIGIN = re.compile(
    r"\bI(?:(?:['’]m| am| come| came) from|\s+grew up in|\s+was raised in|"
    r"\s+spent most of my time up till now up in)\s+"
    rf"(?:(?:up|down) in )?(?:the )?(?P<place>(?i:{PLACES}))"
    r"(?![\w-]|\s+[A-Z]|(?:,?\s+)(?i:D\.?C\.?)\b)")
CONDITIONAL = re.compile(r'\b(?:if|suppose|pretend|wish)\b[^.!?;…]*$', re.I)
REPORTED = re.compile(
    r"^\s*(?i:(?:He|She|They)\s+(?:spoke\s+(?:English\s+)?with|had|has)\s+(?:an?\s+)?)"
    r"(?P<accent>(?:(?:faint|slight|strong|polished|fancy|refined)\s+)?"
    r"(?P<place>[A-Z][^\W\d_]+(?:[ -][A-Z][^\W\d_]+){0,2})\s+accent)\b")
UNSPECIFIED = re.compile(r'\b(?:Asian|European|Foreign|Unknown|Unfamiliar)\b')
TAG_AFTER_QUOTE = re.compile(r'^\s*[”,".!?]*\s*(?:said|asked|called|replied)\s+$',re.I)
PERIOD_AFTER_TAG = re.compile(r'^\.\s+')
CONTINUATION_AFTER_TAG = re.compile(r'[ \t]*,[ \t]*')
QUOTE_END = re.compile(r'^[\s”".!?…]*$')
INTRODUCTION = re.compile(
    r'^\s*(?:A single|A lone|A|An|The)\s+(?:(?P<age>old|elderly|young|little)\s+)?'
    r'(?P<person>man|woman|girl|boy)\b', re.I)
TEENAGE_INTRODUCTION_REVISION = 252
TEENAGE_INTRODUCTION = re.compile(
    r'^\s*It (?:was|is) an? (?:(?:short|tall|small|slight|baby-faced|round-faced)\s+){0,3}'
    r'teenage\s+(?P<person>boy|girl)\b',re.I)
INTRODUCTION_END = re.compile(r'^[^.!?“”"]*[.!?]\s*$')
OTHER_PERSON = re.compile(
    r'\b(?:a|an|the|another)\s+(?:[\w-]+\s+){0,2}(?:boy|girl|man|woman|teenager|child|person)\b',re.I)
DEFINITE_REPORT = re.compile(r'^[ \t]+(?:said|whispered|asked|added|replied|murmured|shouted|cried)\b',re.I)
PRESENTATION = {'man':'masculine','boy':'masculine','woman':'feminine','girl':'feminine'}
POST_QUOTE_INTRO = re.compile(
    r'^\s*[”"]?\s*It (?:was|is) (?P<name>[^,.!?“”"]{1,48}),'
    r'\s+(?:a|an|the)\s+(?:(?P<age>old|elderly|young|little)\s+)?'
    r'(?P<person>man|woman|girl|boy)\b',re.I)
ROSTER_NAME = r"[A-Z][^\W\d_]*(?:[-'’][^\W\d_]+)*(?:[ \t]+[A-Z][^\W\d_]*(?:[-'’][^\W\d_]+)*){0,2}"
HIGH_SCHOOL_ROSTER = re.compile(
    rf'\b(?i:the high[- ]schoolers)[ \t]*[—–:][ \t]*'
    rf'(?P<names>{ROSTER_NAME}(?:(?:,[ \t]*(?:and[ \t]+)?|[ \t]+and[ \t]+){ROSTER_NAME})+)'
    r'(?=[ \t]*[.—–…;!?]|$)')
ROSTER_SEPARATOR = re.compile(r',[ \t]*(?:and[ \t]+)?|[ \t]+and[ \t]+')
ROSTER_UNCERTAIN = re.compile(r'\b(?:not|never|former|alleged|pretend|if|supposed)\b',re.I)
RECALLED_ORIGIN_REVISION = 422
ORIGIN_DEMONYMS = {'Indian':'indian-english','Mexican':'mexican-english','Nigerian':'nigerian-english'}
OPPONENT_ORIGIN = re.compile(
    r'\b(?i:our|the) (?P<origin>'+'|'.join(ORIGIN_DEMONYMS)+r') (?:friend|opponent)'
    r' (?P<action>wrought upon me|beat me(?: up)?|defeated me|destroyed me)\b')
DEFEAT_REFERENCE = re.compile(r'\b(?:defeat|destruction)\s*$',re.I)
OPPONENT_RECALL = re.compile(
    rf'^\s*(?:Oh\.\s*)?(?:Right\.\s*)?This was the (?:guy|man|woman|one) who (?P<name>{ROSTER_NAME})'
    r' (?:beat|defeated|destroyed) (?:him|her|them|up)\.\s*$')
DEPARTING_SPEAKER = re.compile(
    rf'^\s*[“"][^“”"]+[”"]\s*(?i:said|added|chuckled|replied) (?P<name>{ROSTER_NAME})\.\s+'
    r'(?i:he|she|they)\b[^.!?“”"]*?\b(?:and left|walked away|departed)\.\s*$')
RECALL_PAUSE = re.compile(r'^\s*(?:Wait|Oh|Right)[.!?]\s*$',re.I)
RECALL_REPLY = re.compile(rf'^\s*[“"][^“”"]{{1,48}}[”"]\s*(?i:said|asked|replied) {ROSTER_NAME}\.\s*$')


def recalled_opponent_origins(analysis, named, source_text):
    """Bind a reported origin to a named opponent through a witnessed recap."""
    blocks = list(analysis.blocks)
    positions = {block:index for index,block in enumerate(blocks)}
    scenes = analysis.discovery.get('block_scenes',{})
    names = defaultdict(set)
    for role,row in analysis.roles.items():
        if role!='narrator':
            for name in (row['label'],*row.get('aliases',())):
                names[name.casefold()].add(role)

    for fragment in analysis.discovery['quotation_fragments']:
        if (fragment['kind'] not in ('dialogue','quotation') or len(fragment['parts'])!=1
                or 'narrative_use' in fragment or 'spoken_form' in fragment):
            continue
        part, = fragment['parts']
        block,start,end = (part[name] for name in ('block','start','end'))
        passage = source_text(block)[start:end]
        if not (origin:=OPPONENT_ORIGIN.search(passage)):
            continue
        lead = passage[:origin.start()]
        if (CONDITIONAL.search(lead)
                or origin['action']=='wrought upon me' and not DEFEAT_REFERENCE.search(lead)):
            continue
        index = positions[block]
        if not index or index+3>=len(blocks):
            continue
        prior = blocks[index-1]
        anchor = named.get(prior,())
        if len(anchor)!=1:
            continue
        speaker, = anchor
        if fragment.get('speaker') not in (None,speaker):
            continue
        after = index+1
        if RECALL_REPLY.fullmatch(source_text(blocks[after])):
            after += 1
        departure = blocks[after]
        departed = DEPARTING_SPEAKER.fullmatch(source_text(departure))
        if not departed or names[departed['name'].casefold()]!={speaker}:
            continue
        after += 1
        if RECALL_PAUSE.fullmatch(source_text(blocks[after])):
            after += 1
        if after>=len(blocks) or scenes.get(block) is None:
            continue
        recall = blocks[after]
        if any(scenes.get(neighbor)!=scenes[block] for neighbor in blocks[index-1:after+1]):
            continue
        recalled = OPPONENT_RECALL.fullmatch(source_text(recall))
        if not recalled or len(owners:=names[recalled['name'].casefold()])!=1 or speaker in owners:
            continue
        owner, = owners
        support = []
        for witness in (prior,departure,recall):
            text = source_text(witness)
            if text!=analysis.blocks[witness].source:
                break
            support.append({'block':witness,'start':0,'end':len(text),'text':text})
        if len(support)==3:
            route = PRONUNCIATION[ORIGIN_DEMONYMS[origin['origin']]].aliases[0]
            yield owner,block,start,origin,f'Use light {route.title()} pronunciation.',support


def pronunciation(analysis, *, reviewed_pronunciation=False):
    blocks = analysis.blocks
    visible = {}
    evidence = defaultdict(dict)
    named = defaultdict(set)
    final_speakers = defaultdict(set)
    manual = getattr(analysis,'manual',{})

    def source_text(block):
        if block not in visible:
            visible[block] = visible_source(blocks[block])
        return visible[block]

    def reviewed_speaker(start, end, edits):
        return next((span['speaker'] for span in edits if span['start']<=start<end<=span['end']),None)

    def add(role, block, start, match, authority, direction, **details):
        first,last = (start+offset for offset in match.span())
        text = visible[block][first:last]
        if text!=blocks[block].source[first:last]:
            return
        proof = {'block':block,'start':first,'end':last,'text':text}
        identifier = key([role,proof])[:24]
        evidence[role][identifier] = {'id':identifier,'authority':authority,
                                         'direction':direction,'source':proof,**details}

    def reported(role, block, start):
        if (match:=REPORTED.match(source_text(block)[start:])) and not UNSPECIFIED.search(match['place']):
            add(role,block,start,match,'explicit_voice',f"Speak English with a {match['accent']}.")

    fragments = analysis.discovery['quotation_fragments']
    named_fragments = set()
    for fragment in fragments:
        caption_identity = (fragment.get('basis')=='verified_cast_report'
                            and fragment.get('attribution_witness',{}).get('identity')=='screen_caption')
        if (not caption_identity and fragment.get('basis') not in ('explicit_reporting_clause','direct_attribution')
                or not (mention:=fragment.get('mention')) or fragment.get('speaker') not in analysis.roles
                or any(part['start']<span['end'] and span['start']<part['end']
                       for part in fragment['parts'] for span in manual.get(part['block'],()))):
            continue
        block = blocks[mention['block']]
        name = block.source[mention['start']:mention['end']].casefold()
        role = analysis.roles[fragment['speaker']]
        if caption_identity or name in {value.casefold() for value in (role['label'],*role.get('aliases',()))}:
            named[block.id].add(fragment['speaker'])
            if (analysis.discovery.get('identity_revision',0)>=437
                    and fragment.get('attribution_witness',{}).get('kind')=='exchange'):
                # A checked introduction can name this turn in the prior
                # paragraph rather than in its pronoun reporting tag.
                for part in fragment['parts']:
                    named[part['block']].add(fragment['speaker'])
            if 'id' in fragment:
                named_fragments.add(fragment['id'])

    attached = set()
    if analysis.discovery.get('identity_revision',0)>=238:
        for first,continuation in pairwise(fragments):
            if (first['id'] not in named_fragments or continuation.get('basis')!='contextual_speaker'
                    or first['speaker']!=continuation['speaker']
                    or len(first['parts'])!=1 or len(continuation['parts'])!=1):
                continue
            initial,following = first['parts'][0],continuation['parts'][0]
            if (analysis.discovery.get('identity_revision',0)>=437
                    and first.get('turn') and first['turn']==continuation.get('turn')
                    and first.get('attribution_witness')==continuation.get('attribution_witness')
                    and first.get('attribution_witness',{}).get('kind')=='exchange'
                    and initial['block']==following['block']):
                attached.add(continuation['id'])
                continue
            mention = first['mention']
            block = mention['block']
            if initial['block']!=block or following['block']!=block:
                continue
            text = source_text(block)
            if (initial['end']<=mention['start']<mention['end']<=following['start']
                    and TAG_AFTER_QUOTE.fullmatch(text[initial['end']:mention['start']])
                    and CONTINUATION_AFTER_TAG.fullmatch(text[mention['end']:following['start']])):
                attached.add(continuation['id'])

    for fragment in fragments:
        role = fragment.get('speaker')
        known_speaker = role in analysis.roles and role!='narrator'
        dialogue = fragment['kind']=='dialogue'
        if not reviewed_pronunciation and not (dialogue and known_speaker):
            continue
        if not dialogue and ('narrative_use' in fragment or 'spoken_form' in fragment):
            continue
        for part in fragment['parts']:
            block = part['block']
            start,end = part['start'],part['end']
            edits = [span for span in manual.get(block,()) if start<span['end'] and span['start']<end]
            if ((edits and not reviewed_pronunciation) or not (known_speaker or edits)
                    or not dialogue and not reviewed_speaker(start,end,edits)):
                continue
            text = source_text(block)
            for match in ORIGIN.finditer(text[start:end]):
                if CONDITIONAL.search(text[start:start+match.start()]):
                    continue
                owner = role
                if edits:
                    # A correction can cover only part of a quotation. Require
                    # ownership of the entire first-person statement.
                    owner = reviewed_speaker(start+match.start(),start+match.end(),edits)
                if owner in analysis.roles and owner!='narrator':
                    add(owner,block,start,match,'cultural_default',PLACE_DIRECTIONS[match['place'].casefold()])
            if not dialogue or not known_speaker:
                continue
            if fragment.get('id') in attached and not edits and named[block]=={role}:
                if QUOTE_END.fullmatch(text[end:]):
                    final_speakers[block].add(role)
                reported(role,block,end)
                continue
            explicit_turn = fragment.get('basis') in ('explicit_reporting_clause','direct_attribution',
                                                       'verified_cast_report')
            if (not edits and QUOTE_END.fullmatch(text[end:])
                    and (fragment.get('basis')=='manual' or explicit_turn and named[block]=={role})):
                final_speakers[block].add(role)
            if (not explicit_turn or not edits and named[block]!={role}
                    or not (mention:=fragment.get('mention')) or mention['block']!=block):
                continue
            start = end
            if mention['start']>=end and TAG_AFTER_QUOTE.fullmatch(text[end:mention['start']]):
                if period:=PERIOD_AFTER_TAG.match(text[mention['end']:]):
                    start = mention['end']+period.end()
            # The exact reporting tag still describes the speaker of this turn
            # when source review changes the role to which the turn belongs.
            owner = reviewed_speaker(part['start'],end,edits) if edits and start!=end else None
            if edits and (owner not in analysis.roles or owner=='narrator'):
                continue
            reported(owner if edits else role,block,start)
    for block,spans in manual.items():
        text = source_text(block)
        for span in spans:
            end,role = span['end'],span['speaker']
            if QUOTE_END.fullmatch(text[end:]) and any(char in text[span['start']:] for char in ('”','"')):
                final_speakers[block] = {role} if role!='narrator' else set()
    scenes = analysis.discovery.get('block_scenes',{})
    for first,second in pairwise(blocks):
        roles = final_speakers.get(first,())
        if len(roles)!=1 or scenes.get(first) is None or scenes[first]!=scenes.get(second):
            continue
        role, = roles
        reported(role,second,0)
    if analysis.discovery.get('identity_revision',0)>=RECALLED_ORIGIN_REVISION:
        for role,block,start,origin,direction,support in recalled_opponent_origins(analysis,named,source_text):
            add(role,block,start,origin,'cultural_default',direction,
                basis='third_party_report',support=support)
    return {role:list(rows.values()) for role,rows in evidence.items()}


def school_roster_ages(analysis, scenes):
    """Keep a printed age group with its named speakers in the same scene."""
    speakers = defaultdict(set)
    quoted = defaultdict(list)
    for fragment in analysis.discovery['quotation_fragments']:
        role = fragment.get('speaker')
        for part in fragment['parts']:
            block = part['block']
            quoted[block].append((part['start'],part['end']))
            if role!='narrator' and role in analysis.roles and fragment['kind']=='dialogue':
                speakers[scenes.get(block)].add(role)
    names = {}
    for scene,roles in speakers.items():
        choices = defaultdict(set)
        for role in roles:
            row = analysis.roles[role]
            for form in (row['label'],*row.get('aliases',())):
                choices[form.casefold()].add(role)
        names[scene] = choices
    for block_id,block in analysis.blocks.items():
        scene = scenes.get(block_id)
        if scene is None or scene not in names or block.role!='body' or block.issue:
            continue
        text = visible_source(block)
        for match in HIGH_SCHOOL_ROSTER.finditer(text):
            start,end = match.span()
            if (block.source[start:end]!=match[0] or any(left<end and start<right for left,right in quoted[block_id])
                    or ROSTER_UNCERTAIN.search(re.split(r'[.!?;…]',text[:start])[-1])):
                continue
            source = {'block':block_id,'start':start,'end':end,'text':match[0]}
            for name in ROSTER_SEPARATOR.split(match['names']):
                owners = names[scene].get(name.casefold(),())
                if len(owners)==1:
                    role, = owners
                    yield role, {'dimension':'age','scope':'portrayal_age','basis':'school_roster',
                                 'value':'young','source':source}


def introductions(analysis):
    """Link a printed introduction to the exact actor and spoken scene."""
    blocks = list(analysis.blocks.values())
    positions = {block.id:index for index,block in enumerate(blocks)}
    scenes = analysis.discovery['block_scenes']
    evidence = defaultdict(dict)

    def add(role, block, first, last, person, qualifier, basis=None):
        source = {'block':block.id,'start':first,'end':last,'text':block.source[first:last]}
        input_id = key(source)[:24]
        evidence[role][input_id,'presentation'] = {
            'dimension':'presentation','scope':'narrated_introduction','value':PRESENTATION[person],'source':source}
        child = person in ('boy','girl') and (qualifier=='little' or
            analysis.discovery.get('identity_revision',0)<AMBIGUOUS_PERSON_AGE_REVISION)
        age = ('teenage' if qualifier=='teenage' else 'child' if child
               else 'older' if qualifier in ('old','elderly') else None)
        if age:
            evidence[role][input_id,'age'] = {
                'dimension':'age','scope':'portrayal_age','value':age,'source':source,
                **({'basis':basis} if basis else {})}

    for fragment in analysis.discovery['quotation_fragments']:
        role = fragment.get('speaker')
        if role not in analysis.roles or role=='narrator':
            continue
        row = analysis.roles[role]
        names = {name.casefold() for name in (row['label'],*row.get('aliases',()))}
        for part in fragment.get('parts',()):
            block = analysis.blocks[part['block']]
            text = visible_source(block)
            end = part['end']
            if not (text[:end].rstrip().endswith(('”','"')) or text[end:].lstrip().startswith(('”','"'))):
                continue
            match = POST_QUOTE_INTRO.match(text[end:])
            if (match and match['name'].casefold() in names
                    and text[end:end+match.end()]==block.source[end:end+match.end()]):
                add(role,block,end+match.start('name'),end+match.end(),match['person'].casefold(),
                    (match['age'] or '').casefold())
        mention = fragment.get('mention')
        if not mention or fragment.get('basis') not in ('explicit_reporting_clause','verified_cast_report'):
            continue
        index = positions[mention['block']]
        current = blocks[index]
        text = visible_source(current)
        subject = text[mention['start']:mention['end']].casefold()
        if (analysis.discovery.get('identity_revision',0)>=TEENAGE_INTRODUCTION_REVISION
                and subject in ('the boy','the girl') and fragment['kind']=='dialogue'
                and len(fragment['parts'])==1 and (part:=fragment['parts'][0])['block']==current.id
                and (match:=TEENAGE_INTRODUCTION.match(text[:part['start']]))
                and subject==f"the {match['person'].casefold()}"):
            lead = text[match.end():part['start']]
            if (INTRODUCTION_END.fullmatch(lead) and not OTHER_PERSON.search(lead)
                    and part['end']<=mention['start'] and re.fullmatch(r'[\s”",]*',text[part['end']:mention['start']])
                    and DEFINITE_REPORT.match(text[mention['end']:])
                    and text[:mention['end']]==current.source[:mention['end']]):
                add(role,current,match.start(),match.end(),match['person'].casefold(),'teenage',
                    'same_paragraph_teenage')
        pronoun = subject
        if pronoun not in ('he','she'):
            continue
        expected = 'masculine' if pronoun=='he' else 'feminine'
        for nearby in range(index-1,max(-1,index-3),-1):
            block = blocks[nearby]
            text = visible_source(block)
            if scenes.get(block.id)!=scenes.get(current.id) or re.search(r'[“”"]',text):
                break
            if not (match:=INTRODUCTION.match(text)):
                if not re.match(rf'^\s*{pronoun}\b',text,re.I):
                    break
                continue
            person = match['person'].casefold()
            if PRESENTATION[person]!=expected or block.source[match.start():match.end()]!=match[0]:
                break
            add(role,block,match.start(),match.end(),person,(match['age'] or '').casefold())
            break
    if analysis.discovery.get('identity_revision',0)>=248:
        for role,row in school_roster_ages(analysis,scenes):
            if not any(dimension=='age' for _,dimension in evidence[role]):
                evidence[role][key(row['source'])[:24],'age'] = row
    return {role:list(rows.values()) for role,rows in evidence.items()}
