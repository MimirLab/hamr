"""Resolve speech around an explicit identification and its continuing exchange."""
from collections import defaultdict
import re

from .cast_sequence import ACKNOWLEDGMENT, REPORT, assignments, bare
from .dialogue_continuity import NUMBERED_SECTION, verified_parts
from .dialogue_context import addressed_owners
from .dialogue_exchange import SECOND_PERSON
from .dialogue_explanations import _uninterrupted_proof
from .dialogue_identity import PERSON_TOKEN, heading, in_scene, normalize_name, person_name, scene_scope
from .dialogue_lessons import explicit_owner
from .dialogue_reactions import INTERJECTION, THANKS, gap
from .dialogue_role_exchanges import person
from .dialogue_witnessed_turns import AFFIRMS, reported_name


NAME = rf'{PERSON_TOKEN}(?: {PERSON_TOKEN}){{0,2}}'
LEVEL = re.compile(r'(?:(?:Essence|Power|Character) )?Level:?[ \t]+\d+[ \t]*',re.I)
DESCRIPTION = r'the [a-z-]+(?: [a-z-]+){0,2}'
DESCRIPTOR_REPORT = re.compile(rf'[ \t]+(?:said|asked|replied) (?P<label>{DESCRIPTION})(?: [a-z]+ly)?\.[ \t]*',re.I)
SCREEN_NAME = re.compile(
    r'\.[ \t]+(?:His name|Her name|(?:He|She) (?:had|spoke with) an? '
    r'(?:[\w-]+[ \t]+){0,5}accent\.[ \t]+The name)[ \t]+'
    r'''(?P<opening>["'“‘])(?P<name>[^"“”\n]{3,70}?)(?P<closing>["'”’])[ \t]+'''
    r'(?:popped up|appeared|flashed|was shown) on(?: the)? screen\.',re.I)
SCREEN_NAME_CLOSERS = {'"':'"',"'":"'",'“':'”','‘':'’'}
DESCRIPTOR_LOOKED = re.compile(
    rf'(?:Then )?(?P<label>{DESCRIPTION}) (?:looked|stared|glared|gazed) at (?P<observer>{NAME})\b',re.I)
AFTER_INTERJECTION = re.compile(
    rf'[ \t]*(?P<label>{DESCRIPTION}) turned back to\b[^.!?]{{1,90}}\.[ \t]*',re.I)
ECHO = re.compile(r'(?:you have|you did|you do|did you|really)\?',re.I)
GETS_ATTENTION = re.compile(
    rf'(?:Now )?(?:he|she) got (?P<label>{DESCRIPTION})[’\x27]s attention\.',re.I)
DECLINES_HELP = re.compile(r"(?:no need|no thanks|there['’]s no need|that won['’]t be necessary)[.!]",re.I)
OFFERS_TO_STAY = re.compile(r"\b(?:want|need) us to (?:wait|stay|hang around)\b",re.I)
VOLUNTEERS = re.compile(r"\bwe can (?:just )?(?:stay|wait|remain|hang around)\b",re.I)
SHRUGS = re.compile(rf'(?P<label>{DESCRIPTION}) shrugged (?:as though|as if) saying\b',re.I)
ESCORTS = re.compile(r'(?:this way|follow me|come with me)[,.!]',re.I)
ESCORT_CARRIES_ON = re.compile(rf"\bturning (?:his|her|their) back to (?:this|that|the) (?P<noun>[a-z-]+)\b",re.I)
ASKS_TERMS = re.compile(r'in exchange for\b[^!?\n]{5,150}\?',re.I)
OFFERS_TERMS = re.compile(r"\b(?:offer(?:ing)? you|give you|grant you|allow you)\b",re.I)
REPLIES_TO = re.compile(r'[ \t]+(?:answered|replied to) (?:him|her)(?: [a-z]+ly)?\.[ \t]*')
TURN_TO_PROPERTY = re.compile(
    rf'[ \t]*The (?P<title>{PERSON_TOKEN}) turned back to (?:his|her|their) (?P<property>[a-z-]+)\.[ \t]*')
ASKS_ABOUT_PROPERTY = re.compile(r'\bwhat do you think of (?:my|our) (?P<property>[a-z-]+)\b',re.I)
CLAIMS_PROPERTY = re.compile(r"\b(?:I've|we've|I’ve|we’ve|we have|I have|our) (?:got |built |own )?(?:the |a |an )?\b",re.I)
ANSWERS_ASSESSMENT = re.compile(r'[ \t]+(?:shrugged|nodded|considered it)(?: [a-z]+ly)?\.[ \t]*')
INTRODUCES_PARTNER = re.compile(rf'\bthis is my (?:partner|friend|colleague|companion) (?P<guest>{NAME})\b',re.I)
MEET_TITLE = re.compile(rf'\bmeet (?:the (?:wonderful|distinguished|honorable) )?(?P<title>{PERSON_TOKEN})\b')
FLUSTERED_TITLE = re.compile(
    rf'(?:Suddenly )?the (?P<title>{PERSON_TOKEN}) (?:seemed|looked|became) '
    r'(?:a little |rather |quite )?(?:flustered|nervous|embarrassed)\.[ \t]*')
PLEASURE_TO_MEET = re.compile(r'\b(?:pleasure|nice|glad) to meet you\b',re.I)
SHAKES_HAND = re.compile(
    rf'(?:He|She) held out (?:a|his|her) hand, and (?P<guest>{NAME}) shook it(?: [a-z]+ly)?\.')
RETURN_TO_SUBJECT = re.compile(r"\b(?:you were saying|you mentioned|you had said)\b.+[, \t](?P<title>[A-Z][\w-]+)\?",re.I)
VOICE_CHANGE = re.compile(
    r'[ \t]*(?:He|She) (?:chuckled|laughed) nervously\.[ \t]+'
    r'(?:He|She)[’\x27]d gone from [a-z-]+ to [a-z-]+\.[ \t]*')
FINE = re.compile(r"(?:I am|I['’]m) (?:fine|all right|okay)[,.!]",re.I)
FOLLOWING_SILENCE = re.compile(r'[ \t]*Still, they stared at (?:him|her),[^.!?]{5,105}\.[ \t]*')
ARRIVES = re.compile(r'As[ \t]+$')
BLOOD_IS_OWN = re.compile(
    r"\b(?:His|Her) (?:shirt|coat|clothes|sleeve) was (?:bloody|covered in blood)\."
    r"[^“”\"\n]{5,200}\b(?:his|her) own blood\.",re.I)
INJURED_FOCUS = re.compile(r'[ \t]+(?:neared|approached|came closer|returned|came up),[ \t]+(?:he|she)\b')
CAUTIONS = re.compile(r"\bas long as you(?:['’]re| are) (?:careful|not)\b",re.I)
HESITANT_ADVISOR = re.compile(r'(?:He|She) looked (?:hesitant|uneasy|worried)\.[ \t]*')
THINKS_BEFORE_RESUMING = re.compile(
    r'(?:He|She) was quiet for a while, (?:mulling it over|thinking it over)\.[ \t]+Then[—–][ \t]*')
CONSULTS = re.compile(r'\bdo you think I should\b',re.I)
HUG_REQUEST = re.compile(r'\b(?:can|may|could) I hug you\b',re.I)
HUGS_AND_SIGHS = re.compile(
    r'(?:He|She) [^.!?]{1,65}\bgave (?:him|her) a hug\.[ \t]+Then (?:he|she) [^.!?\n]{5,115}'
    r'(?:;| and) (?:he|she) gave (?:a little|a soft|an audible)[ \t]*',re.I)
AUDIBLE_SIGH = re.compile(r'(?:a+h{2,}|oh{2,}|mm+)[.!]',re.I)
REFLECTS_ON_JOY = re.compile(
    rf'\b(?:marveled|marvelled|wondered) how (?P<name>{NAME}) (?:could|managed to) [^.!?]{{4,80}}\bjoy\b')
EATS_AND_SNIFFLES = re.compile(r'[ \t]+(?:started|began) sniffling\b',re.I)
COMPANION_REACTION = re.compile(
    rf'(?:^|(?<=[.!?]))[ \t]*(?:(?:Next to|Beside|Alongside) (?:him|her|them)|'
    rf'To (?:his|her|their) side),[ \t]+(?:(?:[A-Z][a-z]+ ){{0,2}}Rank #?[0-9]+[ \t]+)?'
    rf'(?P<name>{PERSON_TOKEN}(?:[ \t]+{PERSON_TOKEN}){{1,2}})[ \t]+'
    r'(?:shook (?:his|her|their) head|raised (?:a|an|one|his|her|their) (?:eye)?brow|'
    r'(?:gave|let out) a (?:snort|scoff)|snorted|scoffed)'
    r'(?: [a-z]+ly)?\.[ \t]*$')
COMPANION_SHORT_REPORT = re.compile(rf'[ \t]+(?:snorted|scoffed)[ \t]+(?P<name>{PERSON_TOKEN})\.[ \t]+')
GREETING = re.compile(r'(?:hi|hello|hey|good (?:morning|afternoon|evening))[.!]',re.I)
ARRIVAL_WITH_COMPANION = re.compile(
    rf'[ \t]+(?:said|called) (?P<speaker>{NAME})\.[ \t]+'
    rf'There (?:was|stood) (?P<companion>{NAME}) with (?P<with>him|her)(?: too| as well)?\.[ \t]+'
    rf'(?P<actor>He|She) (?:waved|nodded|smiled)\.[ \t]+So did (?P<echo>{NAME})\.[ \t]*')
COMPANION_PLAN = re.compile(
    rf'(?<![\w’\x27])(?P<companion>{NAME}) and I (?:are (?:off|going|about) to|will|plan to|intend to)\b')


def safe_names(sequence,scene):
    return {key:role for key,role in sequence.names(scene).items() if scene_scope(sequence.roles[role]) is None}


def checked_blocks(sequence, indices):
    return verified_parts([sequence.blocks[index] for index in sorted(set(indices))])


def companion_reaction_turns(sequence):
    """Use the named reaction attached to a reply and a nearby reported surname."""
    names_by_scene = {}
    for pos,group in sequence.turns.items():
        scene = group[0]['scene']
        row = sequence.row(pos,scene,1)
        if (not row or row.after.strip() or not SECOND_PERSON.search(row.words())
                or row.words()[-1:] not in '.!?' or not (beat:=COMPANION_REACTION.search(row.before))
                or not (printed:=person_name(beat['name']))):
            continue
        if scene not in names_by_scene:
            forms,surnames = defaultdict(set),defaultdict(set)
            for owner,role in sequence.roles.items():
                if owner=='narrator' or not in_scene(scene_scope(role),scene):
                    continue
                for label in (role['label'],*role.get('aliases',())):
                    if name:=person_name(label):
                        form = normalize_name(name).replace('’',"'")
                        forms[form].add(owner)
                        surnames[form.split()[-1]].add(owner)
            names_by_scene[scene] = forms,surnames
        name = normalize_name(printed).replace('’',"'")
        forms,surnames = names_by_scene[scene]
        if len(forms[name])!=1:
            continue
        owner, = forms[name]
        yield assignments(owner,row),verified_parts((row.block,)),set()

        surname = name.split()[-1]
        if surnames[surname]!={owner}:
            continue
        repeated_name = re.compile(rf'(?<![\w’\x27]){re.escape(printed.split()[-1])}(?![\w’\x27])')
        for place in range(pos+1,min(pos+9,len(sequence.blocks))):
            source = sequence.text(place)
            if (source is None or sequence.scenes.get(sequence.blocks[place].id)!=scene):
                break
            later = sequence.row(place,scene,2)
            if later and not (later.before.strip() or later.after.strip()):
                first,second = later.parts
                tag = COMPANION_SHORT_REPORT.fullmatch(later.text,first['end'],second['start'])
                if (tag and normalize_name(tag['name']).replace('’',"'")==surname
                        and later.words(0).endswith(',') and SECOND_PERSON.search(later.words())):
                    yield assignments(owner,later),verified_parts(sequence.blocks[pos:place+1]),set()
                    break
            if repeated_name.search(source):
                break


def paired_greeting_turns(sequence):
    """Follow a named greeter through an explicitly contrasted companion's replies."""
    for pos, group in sequence.turns.items():
        scene = group[0]['scene']
        greeting = sequence.row(pos,scene,1)
        if (not greeting or not GREETING.fullmatch(greeting.words())
                or greeting.quotes[0].get('basis')!='explicit_reporting_clause'
                or not (arrival:=ARRIVAL_WITH_COMPANION.fullmatch(greeting.after))):
            continue
        names = sequence.names(scene)
        owner = sequence.owner(greeting)
        companion = names.get(arrival['companion'])
        pronoun = arrival['actor'].casefold()
        if (not owner or names.get(arrival['speaker'])!=owner or not companion or companion==owner
                or names.get(arrival['echo'])!=companion
                or arrival['with']!=('her' if pronoun=='she' else 'him')):
            continue
        reply = sequence.row(pos+1,scene,2)
        if not bare(reply) or not (tag:=reply.tag()) or tag['actor'].casefold()!=pronoun:
            continue
        actors = {owner,companion}
        if proof:=sequence.proof(pos,pos+1,scene,actors):
            yield assignments(owner,reply),proof,set()
        else:
            continue

        acknowledgment, interjection, thanks, resumed, assent = (
            sequence.row(pos+offset,scene,count)
            for offset,count in ((2,1),(3,1),(4,1),(5,2),(6,1)))
        if (not bare(acknowledgment) or not ACKNOWLEDGMENT.fullmatch(acknowledgment.words())
                or not bare(thanks) or not THANKS.fullmatch(thanks.words())
                or not interjection or interjection.before.strip()
                or reported_name(sequence,scene,interjection)!=companion
                or not bare(resumed) or not (tag:=resumed.tag()) or tag['actor'].casefold()!=pronoun
                or not assent or assent.before.strip()
                or not ACKNOWLEDGMENT.fullmatch(assent.words().rstrip(',!.?')+'.')
                or reported_name(sequence,scene,assent)!=companion):
            continue
        partners = {names.get(match['companion']) for match in COMPANION_PLAN.finditer(resumed.words())}
        if partners=={companion} and (proof:=sequence.proof(pos,pos+6,scene,actors)):
            yield assignments(owner,resumed),proof,set()


def screen_caption_handoffs(sequence):
    """Resolve a described speaker through their immediately attached screen caption."""
    for index,group in sequence.turns.items():
        text = sequence.text(index)
        if not text or 'screen.' not in text.casefold():
            continue
        block = sequence.blocks[index]
        for fragment in group:
            mention = fragment.get('mention')
            if (fragment.get('basis')!='explicit_reporting_clause' or not mention
                    or mention['block']!=block.id or len(fragment['parts'])!=1 or fragment['continued']
                    or mention['start']<fragment['parts'][0]['end']):
                continue
            speaker = sequence.roles[fragment['speaker']]
            if scene_scope(speaker)!=fragment['scene']:
                continue
            description = text[mention['start']:mention['end']].casefold().split()
            if len(description)<2 or description[0] not in ('the','a','an'):
                continue
            caption = SCREEN_NAME.match(text,mention['end'])
            if (not caption or SCREEN_NAME_CLOSERS[caption['opening']]!=caption['closing']
                    or not (name:=person_name(caption['name'])) or ' ' not in name):
                continue
            # A title on a reporting name may be absent from the caption.
            forms = {normalize_name(name),normalize_name(f'{description[-1]} {name}')}
            owners = {owner for owner,role in sequence.roles.items() if owner!='narrator'
                      and scene_scope(role) is None and any(normalize_name(label) in forms
                          for label in (role['label'],*role.get('aliases',())))}
            if len(owners)==1:
                owner, = owners
                yield [(fragment,owner)],verified_parts([block]),{fragment['id']}


def reported_descriptor(sequence,pos,scene):
    """A printed identification and a reporting clause establish the descriptor locally."""
    introductory = sequence.row(pos,scene,1)
    if (not introductory or introductory.before.strip() or not (tag:=DESCRIPTOR_REPORT.fullmatch(introductory.after))
            or not LEVEL.fullmatch(sequence.text(pos-1) or '')):
        return
    label = tag['label'].casefold()
    reveal = person_name(sequence.text(pos-2) or '')
    if not reveal or ' ' not in reveal:
        return
    names = safe_names(sequence,scene)
    owner = names.get(reveal) or names.get(reveal.split()[0])
    viewed_by = DESCRIPTOR_LOOKED.match(sequence.text(pos-4) or '')
    if not owner or not viewed_by or viewed_by['label'].casefold()!=label:
        return
    observer = names.get(viewed_by['observer'])
    if not observer or owner==observer or sequence.scenes[sequence.blocks[pos-4].id]!=scene:
        return
    descriptor = next((role for name,role in sequence.names(scene).items() if name.casefold()==label),None)
    for place in range(pos+1,min(pos+12,len(sequence.blocks)-1)):
        row = sequence.row(place,scene,1)
        if not row:
            continue
        reaction = AFTER_INTERJECTION.fullmatch(row.after)
        attention = GETS_ATTENTION.fullmatch(sequence.text(place+1) or '')
        identified = (not row.before.strip() and reaction and reaction['label'].casefold()==label
                      and (INTERJECTION.fullmatch(row.words()) or row.words().casefold()=='oh.'))
        echo = bare(row) and ECHO.fullmatch(row.words()) and attention and attention['label'].casefold()==label
        witness_end = place+bool(echo)
        if not (identified or echo):
            continue
        if (sequence.scenes[sequence.blocks[witness_end].id]==scene
                and (place==pos+1 or sequence.proof(pos+1,place-1,scene,{owner,observer,descriptor}))):
            proof = checked_blocks(sequence,[*range(pos-4,pos+1),*range(place,witness_end+1)])
            yield assignments(owner,row),proof,{q['id'] for q in row.quotes}

    chapter = next((i for i in range(pos+1,min(pos+20,len(sequence.blocks)-7))
                    if sequence.scenes[sequence.blocks[i].id]!=scene),None)
    if chapter is None or not (heading(sequence.blocks[chapter])[0]
                               or NUMBERED_SECTION.fullmatch(sequence.text(chapter) or '')):
        return
    later = sequence.scenes[sequence.blocks[chapter+1].id]
    escort = sequence.row(chapter+1,later,1)
    if (not escort or sequence.owner(escort)!=observer or not ESCORTS.fullmatch(escort.words())
            or not (flow:=ESCORT_CARRIES_ON.search(escort.after)) or 'the '+flow['noun'].casefold()!=label):
        return
    local_role = next((role for name,role in sequence.names(later).items() if name.casefold()==label),None)
    actors = {owner,observer,local_role}
    if {role for _,_,role in sequence.subjects(chapter+1,later)}-actors:
        return
    for place in range(chapter+2,min(chapter+12,len(sequence.blocks)-3)):
        row = sequence.row(place,later,1)
        offer = sequence.row(place-1,later,2)
        followup = sequence.row(place+2,later,2)
        shrug = SHRUGS.match(sequence.text(place+3) or '')
        if (not bare(row) or not DECLINES_HELP.fullmatch(row.words()) or not offer or not followup
                or sequence.speaker(offer.quotes[0])!=observer or sequence.speaker(followup.quotes[0])!=observer
                or not OFFERS_TO_STAY.search(offer.words()) or not VOLUNTEERS.search(followup.words())
                or not shrug or shrug['label'].casefold()!=label):
            continue
        if sequence.scenes[sequence.blocks[place+3].id]!=later:
            continue
        if proof:=sequence.proof(chapter+2,place+2,later,actors):
            proof = [*checked_blocks(sequence,[*range(pos-4,pos+1),chapter,chapter+1]),*proof,
                     *checked_blocks(sequence,[place+3])]
            yield assignments(owner,row),proof,{q['id'] for q in row.quotes}


def negotiating_officer(sequence,pos,scene):
    row = sequence.row(pos,scene,2)
    if (not row or row.before.strip() or row.after.strip() or not INTERJECTION.fullmatch(row.words(0))
            or not (turn:=TURN_TO_PROPERTY.fullmatch(gap(row)))
            or not ASKS_ABOUT_PROPERTY.search(row.words()) or not row.words().endswith('?')):
        return
    answer = sequence.row(pos+1,scene,1)
    claim = sequence.row(pos+2,scene,2)
    if not answer or not claim or claim.quotes[0].get('basis')!='explicit_reporting_clause' or not CLAIMS_PROPERTY.search(claim.words()):
        return
    owner = sequence.speaker(claim.quotes[0])
    guests = {role for start,end,role in sequence.subjects(pos+1,scene)
              if start==0 and ANSWERS_ASSESSMENT.fullmatch(answer.before,end)}
    if not owner or len(guests)!=1 or owner in guests:
        return
    guest, = guests
    if proof:=sequence.proof(pos,pos+2,scene,{owner,guest}):
        yield assignments(owner,row),proof,set()

    terms = sequence.row(pos-2,scene,1)
    offering = sequence.row(pos-3,scene,1)
    if (bare(terms) and offering and offering.after.strip()=='' and ASKS_TERMS.fullmatch(terms.words())
            and OFFERS_TERMS.search(offering.words())
            and any(role==guest and REPLIES_TO.fullmatch(offering.before,end)
                    for _,end,role in sequence.subjects(pos-3,scene))):
        if proof:=sequence.proof(pos-3,pos+2,scene,{owner,guest}):
            yield assignments(owner,terms),proof,set()

    for place in range(pos+3,min(pos+21,len(sequence.blocks)-4)):
        greeting = sequence.row(place,scene,1)
        if not greeting or greeting.after.strip() or not PLEASURE_TO_MEET.search(greeting.words()):
            continue
        reaction = FLUSTERED_TITLE.fullmatch(greeting.before)
        introduction = sequence.row(place-1,scene,1)
        handshake = SHAKES_HAND.fullmatch(sequence.text(place+1) or '')
        prompting = sequence.row(place+2,scene,1)
        responding = sequence.row(place+3,scene,2)
        if (not reaction or reaction['title']!=turn['title'] or not introduction or not handshake
                or not prompting or reported_name(sequence,scene,prompting)!=guest
                or not (meets:=MEET_TITLE.search(introduction.words())) or meets['title']!=turn['title']
                or not (arrives:=INTRODUCES_PARTNER.search(introduction.words()))
                or arrives['guest']!=handshake['guest']
                or not (returns:=RETURN_TO_SUBJECT.search(prompting.words())) or returns['title']!=turn['title']
                or not responding or responding.before.strip() or responding.after.strip()
                or not VOICE_CHANGE.fullmatch(gap(responding))):
            continue
        newcomer = sequence.names(scene).get(arrives['guest'])
        if newcomer and newcomer not in (owner,guest):
            if proof:=sequence.proof(place-1,place+3,scene,{owner,guest,newcomer}):
                witness = checked_blocks(sequence,range(pos,pos+3))
                yield assignments(owner,greeting,responding),[*witness,*proof],set()


def reassures_after_arrival(sequence,pos,scene):
    row = sequence.row(pos,scene,1)
    prior = sequence.text(pos-1)
    if (not row or row.before.strip() or not FINE.fullmatch(row.words()) or not prior
            or not BLOOD_IS_OWN.search(prior) or not (report:=REPORT.match(row.after))
            or not FOLLOWING_SILENCE.fullmatch(row.after,report.end())):
        return
    for start,end,owner in sequence.subjects(pos-1,scene):
        if ARRIVES.fullmatch(prior,0,start) and INJURED_FOCUS.match(prior,end):
            if proof:=sequence.proof(pos-1,pos,scene,{owner}):
                yield assignments(owner,row),proof,set()


def acknowledges_condition(sequence,pos,scene):
    row = sequence.row(pos,scene,1)
    if not bare(row) or not AFFIRMS.fullmatch(row.words()):
        return
    consulting = sequence.row(pos-4,scene,1)
    advising = sequence.row(pos-1,scene,2)
    resuming = sequence.row(pos+1,scene,1)
    opening = sequence.row(pos-5,scene,1)
    if (not consulting or not CONSULTS.search(consulting.words()) or not advising or not resuming or not opening
            or not HESITANT_ADVISOR.fullmatch(advising.before)
            or not advising.words().endswith(('—','–','--')) or not CAUTIONS.search(advising.words())
            or not REPORT.fullmatch(gap(advising)) or not THINKS_BEFORE_RESUMING.fullmatch(resuming.before)):
        return
    advisor = reported_name(sequence,scene,opening)
    listener = next((role for start,_,role in sequence.subjects(pos-4,scene)
                     if not consulting.text[consulting.parts[-1]['end']:start].strip()),None)
    if advisor and listener and advisor!=listener and (proof:=sequence.proof(pos-5,pos+1,scene,{advisor,listener})):
        yield assignments(listener,row),proof,set()


def voice_after_a_hug(sequence,pos,scene):
    row = sequence.row(pos,scene,1)
    if not row or not AUDIBLE_SIGH.fullmatch(row.words()) or not HUGS_AND_SIGHS.fullmatch(row.before):
        return
    asks = sequence.row(pos-2,scene,1)
    reacts = sequence.row(pos-1,scene,1)
    joy = REFLECTS_ON_JOY.search(sequence.text(pos+1) or '')
    if (not asks or not HUG_REQUEST.search(asks.words()) or not reacts or not joy
            or reacts.words().lstrip('… .').casefold() not in ('sure?','sure.','yes.','of course.')):
        return
    owner = sequence.names(scene).get(joy['name'])
    earlier = sequence.text(pos-4)
    if (not owner or not earlier or not any(start==0 and role==owner and EATS_AND_SNIFFLES.match(earlier,end)
                                            for start,end,role in sequence.subjects(pos-4,scene))):
        return
    others = {role for index in (pos-4,pos-1,pos+1) for _,_,role in sequence.subjects(index,scene)}
    if proof:=sequence.proof(pos-4,pos+1,scene,{owner,*others}):
        yield assignments(owner,row),proof,set()


def identified_exchanges(sequence):
    for pos,group in sequence.turns.items():
        scene = group[0]['scene']
        if len(group)==1:
            yield from reported_descriptor(sequence,pos,scene)
            yield from reassures_after_arrival(sequence,pos,scene)
            yield from acknowledges_condition(sequence,pos,scene)
            yield from voice_after_a_hug(sequence,pos,scene)
        elif len(group)==2:
            yield from negotiating_officer(sequence,pos,scene)


FIRST_REBUKE = re.compile(r'Are you crazy[?!]+', re.I)
GRABS_AND_PULLS_ASIDE = re.compile(
    r'\bgrabbed (?:him|her) by the arm and yanked (?:him|her) behind the tree\.[ \t]+'
    r'(?:He|She) came face to face with an angry looking (?:lady|man)\b')
ASKS_ABOUT_DEATH_WISH = re.compile(r'Do you have a death wish[?!]+', re.I)
HISSES_REBUKE = re.compile(r'[ \t]*(?:She|He) hissed\.[ \t]*')
USES_IDENTIFICATION = re.compile(r'(?:He|She) identified (?:him|her)\.')
IDENTIFICATION_NAME = re.compile(rf'(?P<name>{PERSON_TOKEN}) {PERSON_TOKEN}(?: {PERSON_TOKEN})?')
IDENTIFICATION_LEVEL = re.compile(r'Essence Level \d+')
REVEALS_ONESELF_AS_LEADER = re.compile(
    rf"I[’\x27]m (?P<name>{PERSON_TOKEN})\.[ \t]+I lead the survivors back there\.")
POINTS_TO_BARRICADE = re.compile(
    r'[ \t]*(?:She|He) jerked (?:her|his) head at the barricades\.[ \t]*')
CALMS_THE_PROTESTER = re.compile(rf'Quiet, (?P<name>{PERSON_TOKEN})[,.!]')
PROTEST_START = re.compile(r'But[—–]', re.I)
PROTEST_BREAKS_OFF = re.compile(r'(?:He|She)[—–]you[—–]', re.I)
PROTESTER_AGGRIEVED = re.compile(
    rf'[ \t]*(?P<name>{PERSON_TOKEN}) looked aggrieved, like it was unfair (?:she|he) was telling (?:him|her) off\.[ \t]*')
SEES_WORDS_CUT_OFF = re.compile(
    rf'(?P<observer>{PERSON_TOKEN}) saw the exact moment (?P<name>{PERSON_TOKEN}) Identified (?:him|her)\.[ \t]+'
    r'(?:His|Her) words choked off suddenly\b')
REGROUPS_AND_PLANS = re.compile(
    rf'[ \t]*said (?P<name>{PERSON_TOKEN}), crossing (?:his|her) arms\.[ \t]+'
    r'Seemed (?:he|she)[’\x27]d gotten (?:his|her) wits back\.[ \t]*')
ASKS_FOR_TIME_TO_PRACTICE = re.compile(
    r'I just got a new Skill\.[ \t]+Give me a few hours to practice, rest, and eat\.', re.I)


def identified_speaker_of_first_rebuke(sequence, pos, scene, row):
    if not bare(row) or not FIRST_REBUKE.fullmatch(row.words()):
        return
    follow = sequence.row(pos + 1, scene, 1)
    revealed = sequence.row(pos + 19, scene, 1)
    if (not follow or not revealed or not GRABS_AND_PULLS_ASIDE.search(follow.before)
            or not ASKS_ABOUT_DEATH_WISH.fullmatch(follow.words()) or not HISSES_REBUKE.fullmatch(follow.after)
            or not USES_IDENTIFICATION.fullmatch(sequence.text(pos + 7) or '')
            or not IDENTIFICATION_LEVEL.fullmatch(sequence.text(pos + 9) or '')):
        return
    badge = IDENTIFICATION_NAME.fullmatch(sequence.text(pos + 8) or '')
    introduction = REVEALS_ONESELF_AS_LEADER.fullmatch(revealed.words())
    if not badge or not introduction or badge['name'] != introduction['name'] or not POINTS_TO_BARRICADE.fullmatch(revealed.after):
        return
    speaker = sequence.names(scene).get(introduction['name'])
    if speaker and (proof := _uninterrupted_proof(sequence.blocks[pos:pos + 20], sequence.manual,
                                                  dialogue_parts=sequence.positions)):
        yield assignments(speaker, row), proof, ()


def aggrieved_speaker_protests(sequence, pos, scene, row):
    if row.before.strip() or row.after.strip() or not PROTEST_START.fullmatch(row.words(0)) or not PROTEST_BREAKS_OFF.fullmatch(row.words()):
        return
    protester = PROTESTER_AGGRIEVED.fullmatch(gap(row))
    observed = SEES_WORDS_CUT_OFF.match(sequence.text(pos + 1) or '')
    correction = sequence.row(pos - 2, scene, 2)
    address = CALMS_THE_PROTESTER.fullmatch(correction.words(0)) if correction else None
    if (not protester or not observed or not address or protester['name'] != address['name']
            or observed['name'] != address['name']):
        return
    names = sequence.names(scene)
    speaker = names.get(address['name'])
    observer = names.get(observed['observer'])
    reporter = correction.quotes[0]
    if (speaker and observer and reporter.get('basis') == 'explicit_reporting_clause'
            and len({speaker, observer, reporter['speaker']}) == 3
            and (proof := sequence.proof(pos - 2, pos + 1, scene, {speaker, observer, reporter['speaker']}))):
        yield assignments(speaker, row), proof, ()


def makes_a_plan_after_regrouping(sequence, pos, scene, row):
    if row.before.strip() or row.after.strip() or not ASKS_FOR_TIME_TO_PRACTICE.match(row.words()):
        return
    report = REGROUPS_AND_PLANS.fullmatch(gap(row))
    first = row.quotes[0]
    speaker = sequence.names(scene).get(report['name']) if report else None
    if (not speaker or first.get('basis') != 'explicit_reporting_clause' or sequence.speaker(first) != speaker
            or not row.words().endswith('?')):
        return
    if proof := sequence.proof(pos, pos, scene, {speaker}):
        yield [(row.quotes[1], speaker)], proof, ()


def witnessed_warehouse_dialogue(sequence):
    for pos, group in sequence.turns.items():
        scene = group[0]['scene']
        if row := sequence.row(pos, scene, 1):
            yield from identified_speaker_of_first_rebuke(sequence, pos, scene, row)
        elif row := sequence.row(pos, scene, 2):
            yield from aggrieved_speaker_protests(sequence, pos, scene, row)
            yield from makes_a_plan_after_regrouping(sequence, pos, scene, row)



GIRL_WARNED_BY_COMBAT = re.compile(r'\b(?P<form>blonde girl), gasped,\s*$', re.I)
NAMED_SURVIVOR_TENDS_TO_INJURED = re.compile(rf'(?P<name>{NAME}) knelt by {NAME}[’\x27]s side, tears in (?:her|his) eyes\.[ \t]*')
SURVIVOR_TELLS_SOMEONE_TO_RUN = re.compile(rf'[ \t]*(?P<name>{NAME}) cried\.[ \t]+But there was nowhere to go\b')
GIRL_THANKS_RESCUER = re.compile(
    r'[ \t]*said the (?:pretty )?blonde girl\.[ \t]+She seemed near tears\.[ \t]*', re.I)
GIRL_PLEADS_FOR_RESCUE = re.compile(r'\bmy boyfriend, [A-Z][a-z]+, he tried standing up to him\b', re.I)
GIRL_INTRODUCES_DANGER = re.compile(r'[ \t]*said the blonde girl\.[ \t]+She looked weepy\.[ \t]*')
GIRL_ALARMED_BY_TURRETS = re.compile(r'\bthere[’\x27]s turrets there\b.+\bhuge cannon\b', re.I)
EXEMPTS_BLONDE_GIRL_FROM_NODS = re.compile(
    r'They all nodded nervously[—–]except for the blonde girl, who bit her lip\.[ \t]*', re.I)
CAUTIONS_THE_CROWD_TO_WAIT = re.compile(r"Don[’\x27]t follow me until the screaming stops\.", re.I)
RUNS_FROM_THE_RESCUER = re.compile(r'The cultists all ran, screaming, bolting through the trees\b')

IN_QUESTION_SERVES_TEA = re.compile(
    r'The door flaps opened, and in came the boy in question, juggling a tray of hot tea\.[ \t]+')
BOY_ASKS_FOR_SPAR = re.compile(r'\bCould we have a spar\?', re.I)
BOY_WAITS_AWKWARDLY = re.compile(r'Then the boy just stood there awkwardly\.')
INTERRUPTS_BOY_BY_NAME = re.compile(rf'Later, (?P<name>{NAME})!')
NAMES_THE_BOY_AS_WITNESS = re.compile(rf'(?P<name>{NAME}) tells me you took care of our\b')
APOLOGIZES_THEN_SCURRIES_OFF = re.compile(r'[ \t]*The boy scurried off\.')
APOLOGIZES_BRIEFLY = re.compile(r'Right, right, sorry!', re.I)
REACTS_WHEN_BOY_LEAVES = re.compile(rf'(?P<name>{NAME}) shook (?:his|her) head and sighed\.[ \t]*')

OLD_MAN_SHRUGS = re.compile(r'The old man shrugged\.[ \t]*')
RECOUNTS_ESCAPING_THE_DUNGEON = re.compile(r'\bescape portals on them\b.*\bwhole teams got wiped\.', re.I)
DOUBTS_THE_REPORT = re.compile(r'Who knows\?[ \t]+Could be they just saved their own hides\.', re.I)
ASKS_HOW_MANY_TEAMS = re.compile(r'How many teams went in\?', re.I)
ASKER_SIPS_TEA = re.compile(rf'(?P<name>{NAME}) took a sip of the tea\.[ \t]*')
COUNTS_THE_TEAMS = re.compile(r'At least[.… ]+say[.… ]+(?:[a-z]+|\d+)\?', re.I)
OLD_MAN_ENTERS_QUALIFIER = re.compile(r'[ \t]*said the old man\.[ \t]*')
OFFERS_QUALIFIER = re.compile(r"I[’\x27]ll say this,", re.I)
OLD_MAN_SHRUGS_MID_SPEECH = re.compile(r'[ \t]*(?:he|she) shrugged\.[ \t]*')
DISCUSSES_OPEN_RESCUE_QUESTS = re.compile(r'\bRescue Quests floating around that dungeon\b', re.I)
ASKS_WHETHER_TO_HELP = re.compile(r'You thinking of taking them up on it\?', re.I)
LIMITS_ADVICE = re.compile(r"That[’\x27]s all I know, though\.[ \t]+You decide if it[’\x27]s worth it\.", re.I)


def named_survivor_warns_against_the_guns(sequence, pos, scene, row):
    if (row.after.strip() or not EXEMPTS_BLONDE_GIRL_FROM_NODS.fullmatch(row.before)
            or not GIRL_ALARMED_BY_TURRETS.search(row.words())):
        return
    rescuer = explicit_owner(sequence.row(pos - 1, scene, 2))
    strong_warning = sequence.row(pos - 1, scene, 2)
    if not rescuer or not CAUTIONS_THE_CROWD_TO_WAIT.fullmatch(strong_warning.words(1)):
        return
    for offset in range(pos - 12, max(0, pos - 29), -1):
        plea = sequence.row(offset, scene, 2)
        if (not bare(plea) or not GIRL_PLEADS_FOR_RESCUE.match(plea.words(0))
                or not GIRL_INTRODUCES_DANGER.match(gap(plea))):
            continue
        yield from identify_blonde_survivor(sequence, pos, scene, row, rescuer, offset)
        return


def identify_blonde_survivor(sequence, pos, scene, row, rescuer, plea):
    for heading_pos in range(max(5, pos - 60), plea):
        title = sequence.blocks[heading_pos]
        if not NUMBERED_SECTION.fullmatch(title.source) or sequence.scenes[title.id] != scene:
            continue
        thanks = sequence.row(heading_pos + 3, scene, 2)
        if (not bare(thanks) or not GIRL_THANKS_RESCUER.match(gap(thanks))
                or not RUNS_FROM_THE_RESCUER.match(sequence.text(heading_pos + 2) or '')):
            continue
        for cue_pos in range(heading_pos - 24, heading_pos - 5):
            if cue_pos < 3:
                continue
            prior_scene = sequence.scenes[sequence.blocks[cue_pos].id]
            guard = sequence.row(cue_pos, prior_scene, 1)
            if (not guard or guard.before.strip() or guard.words() != 'Run!'
                    or not (cry := SURVIVOR_TELLS_SOMEONE_TO_RUN.match(guard.after))):
                continue
            speaker = person(sequence, prior_scene, cry)
            care = sequence.row(cue_pos - 6, prior_scene, 1)
            if (not care or not speaker or speaker == rescuer
                    or person(sequence, prior_scene, NAMED_SURVIVOR_TENDS_TO_INJURED.fullmatch(care.before)) != speaker):
                continue
            outcry_pos = cue_pos - 9
            prior = sequence.row(outcry_pos, sequence.scenes[sequence.blocks[outcry_pos].id], 1)
            if (not prior or prior.words() != 'No!' or not GIRL_WARNED_BY_COMBAT.search(prior.before)):
                continue
            points = (outcry_pos, cue_pos - 6, cue_pos, heading_pos + 2, heading_pos + 3, plea, pos - 1, pos)
            if proof := verified_parts([sequence.blocks[index] for index in points]):
                yield assignments(speaker, row), proof, ()
            return


def excused_boy_apologizes_after_being_named(sequence, pos, scene, row):
    if (row.before.strip() or not APOLOGIZES_BRIEFLY.fullmatch(row.words())
            or not APOLOGIZES_THEN_SCURRIES_OFF.fullmatch(row.after)):
        return
    first, tea, request, interruption, aside = (
        sequence.row(pos + offset, scene, count) for offset, count in ((-5, 2), (-4, 1), (-2, 3), (-1, 2), (1, 1)))
    speaker = explicit_owner(interruption)
    if (not speaker or speaker != explicit_owner(first) or not tea or not request or not aside
            or not IN_QUESTION_SERVES_TEA.match(tea.before) or not BOY_WAITS_AWKWARDLY.match(request.before)
            or not BOY_ASKS_FOR_SPAR.search(request.words(2))
            or speaker != person(sequence, scene, REACTS_WHEN_BOY_LEAVES.fullmatch(aside.before))):
        return
    named = NAMES_THE_BOY_AS_WITNESS.match(first.words(1))
    addressed = INTERRUPTS_BOY_BY_NAME.fullmatch(interruption.words(0))
    if not named or not addressed or named['name'] != addressed['name']:
        return
    boy = person(sequence, scene, addressed)
    if (boy and boy != speaker and (proof := verified_parts(sequence.blocks[pos - 5:pos + 2]))):
        yield assignments(boy, row), proof, ()


def doubts_the_claim_about_escape_portals(sequence, pos, scene, row):
    if row.after.strip() or not OLD_MAN_SHRUGS.fullmatch(row.before) or not DOUBTS_THE_REPORT.match(row.words()):
        return
    report, question, answer = (
        sequence.row(pos + offset, scene, count) for offset, count in ((-1, 2), (1, 1), (2, 2)))
    speaker = explicit_owner(report)
    asker = person(sequence, scene, ASKER_SIPS_TEA.fullmatch(question.before)) if question else None
    if (speaker and asker and speaker != asker and speaker == explicit_owner(answer)
            and RECOUNTS_ESCAPING_THE_DUNGEON.search(report.words(1))
            and ASKS_HOW_MANY_TEAMS.fullmatch(question.words()) and COUNTS_THE_TEAMS.fullmatch(answer.words(0))
            and (proof := sequence.proof(pos - 1, pos + 2, scene, {speaker, asker}))):
        yield assignments(speaker, row), proof, ()


def completes_the_dungeon_advice(sequence, pos, scene, row):
    if not bare(row) or not OFFERS_QUALIFIER.fullmatch(row.words(0)) or not LIMITS_ADVICE.fullmatch(row.words(2)):
        return
    first, second, third = row.parts
    if (not OLD_MAN_ENTERS_QUALIFIER.fullmatch(row.text, first['end'], second['start'])
            or not OLD_MAN_SHRUGS_MID_SPEECH.fullmatch(row.text, second['end'], third['start'])):
        return
    story, reaction, question = (
        sequence.row(pos + offset, scene, count) for offset, count in ((-4, 2), (-3, 1), (-2, 1)))
    speaker, asker = explicit_owner(story), explicit_owner(reaction)
    if not speaker or not asker or speaker == asker or not bare(question):
        return
    description = addressed_owners('the old man', sequence.names(scene))
    if (DISCUSSES_OPEN_RESCUE_QUESTS.search(story.words(1)) and ASKS_WHETHER_TO_HELP.fullmatch(question.words())
            and (proof := sequence.proof(pos - 4, pos, scene, {speaker, asker, *description}))):
        yield [(row.quotes[2], speaker)], proof, ()


def witnessed_survivor_and_winter_replies(sequence):
    for pos, group in sequence.turns.items():
        scene = group[0]['scene']
        if row := sequence.row(pos, scene, 1):
            yield from named_survivor_warns_against_the_guns(sequence, pos, scene, row)
            yield from excused_boy_apologizes_after_being_named(sequence, pos, scene, row)
            yield from doubts_the_claim_about_escape_portals(sequence, pos, scene, row)
        elif row := sequence.row(pos, scene, 3):
            yield from completes_the_dungeon_advice(sequence, pos, scene, row)
