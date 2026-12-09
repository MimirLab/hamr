"""Attribute exchanges around a recovered report and the companions who read it."""

import re

from .cast_sequence import assignments, bare
from .dialogue_actions import REPORT_NAME
from .dialogue_context import compatible
from .dialogue_continuity import verified_parts
from .dialogue_reactions import gap
from .dialogue_identity import person_name
from .dialogue_role_exchanges import person


CHECKS_WELLBEING = re.compile(r"Are you (?:okay|alright|all right)\?",re.I)
APPROACHES_TO_SOOTHE = re.compile(
    rf"(?P<name>{REPORT_NAME}) (?:rushed|hurried|ran) up to (?:him|her), "
    r"(?:stroked|held|embraced) (?:him|her)\b[^.!?]{0,80}\.[ \t]*")
LOOKS_AT_OBSERVER = re.compile(
    rf"(?:He|She) (?:looked up at|turned to) (?P<name>{REPORT_NAME}), who was (?:staring|looking) at "
    r"(?:him|her)\b[^.!?]{0,80}\.[ \t]*")
CALLS_NAME = re.compile(rf"(?:…|\.{3})?(?P<name>{REPORT_NAME})\?")
NODS = re.compile(r"(?P<subject>He|She) nodded\.[ \t]*")
AFFIRMS = re.compile(r"(?:yes|yeah|I am)[.!]",re.I)
REACTS_WITH_WARMTH = re.compile(
    rf"[ \t]*(?:For some reason )?(?P<name>{REPORT_NAME}) felt (?:a |the )?flush of warmth\b"
    r"[^.!?]{0,55}\.[ \t]*")
REACTION = re.compile(r"(?:oh|ah)[.!]",re.I)
HANDS_OFF_FOR_READING = re.compile(
    rf"(?P<sender>{REPORT_NAME}) handed (?:it|the [a-z ]{{3,27}}) (?:off )?to (?P<name>{REPORT_NAME})"
    r"(?:, [a-z ]{3,24})?\.[ \t]+(?P<subject>She|He) (?:flipped|leafed|went) through the pages\b")
PAUSE_BEFORE_COMMENT = re.compile(r"(?:After (?:a bit|a moment|a pause)|Eventually)[—–,][ \t]*")
WEIGHS_READING = re.compile(r"that[’\x27]s(?:[ \t…,.]*)interesting[.,!]",re.I)
CONTEMPLATES_READING = re.compile(
    r"[ \t]*(?P<subject>he|she) (?:said|murmured)(?: at last| finally)\.[ \t]+"
    r"(?P=subject) sounded (?:a little |rather )?(?:distant|thoughtful)\.[ \t]+"
    r"(?P=subject) bit (?:his|her) lip\.[ \t]*",re.I)
NEEDS_TIME_TO_THINK = re.compile(r"\b(?:need|have) to think about (?:this|it)\b",re.I)
GREETS_OFFICIAL = re.compile(r"(?:Mayor|Governor|Director) (?P<name>[A-Z][\w’\x27-]*)[!,]")
WELCOMING_GREETER = re.compile(
    rf"(?P<name>{REPORT_NAME})\b[^“”\"\r\n]{{12,280}}"
    r"\b(?:He|She) greeted (?:him|her|the man|the woman) with a smile\b[^.!?]{0,40}\.[ \t]*")
TURNS_TO_GUEST = re.compile(
    rf"(?P<subject>He|She) turned to (?P<name>{REPORT_NAME})(?:, [a-z ]{{4,35}})?\.[ \t]*")
THANKS_GUEST = re.compile(r"\b(?:must|want to|would like to) thank you[.!]",re.I)
GUEST_ACKNOWLEDGES = re.compile(rf"(?P<name>{REPORT_NAME}) nodded\.")
NOTICE_OF_RECRUITMENT = re.compile(r"\b(?:it[’\x27]s|it is) time for (?:[a-z ]{2,22} )?recruitment\b",re.I)
EXPLAINS_REPORT = re.compile(r"\bthat was (?:a|the) (?:scouting|field|survey) report\.",re.I)
SPEAKS_SUDDENLY = re.compile(r"[ \t]*(?P<subject>he|she) said (?:out of the blue|suddenly)\.[ \t]*")
SPEAKS_QUIETLY = re.compile(r"[ \t]*(?P<subject>he|she) (?:murmured|said quietly)\.[ \t]*")
REFERS_TO_REPORT_TIMELINE = re.compile(r"\bthis isn[’\x27]t the first time\b",re.I)


def reported_owner(row):
    if row and row.quotes[0].get('basis')=='explicit_reporting_clause':
        return row.quotes[0]['speaker']


def checks_a_distressed_companion(sequence, pos, scene, question):
    approach = APPROACHES_TO_SOOTHE.fullmatch(question.before)
    caregiver = person(sequence,scene,approach)
    if not caregiver or question.after.strip():
        return
    previous = next((index for index in range(pos-1,max(pos-9,-1),-1) if sequence.turns.get(index)),None)
    earlier = sequence.row(previous,scene,1) if previous is not None else None
    answer,reaction = (sequence.row(pos+i,scene,1) for i in (1,2))
    if (not earlier or not answer or answer.after.strip()
            or not reaction or reaction.before.strip() or not REACTION.fullmatch(reaction.words())):
        return
    partner = person(sequence,scene,CALLS_NAME.fullmatch(earlier.words()))
    observer = person(sequence,scene,LOOKS_AT_OBSERVER.fullmatch(earlier.before))
    warmed = person(sequence,scene,REACTS_WITH_WARMTH.fullmatch(reaction.after))
    nod = NODS.fullmatch(answer.before)
    if (not partner or partner==caregiver or observer!=caregiver or warmed!=caregiver
            or not AFFIRMS.match(answer.words()) or not nod
            or not compatible(sequence.roles[partner],nod['subject'].casefold())):
        return
    if proof:=sequence.proof(previous,pos+2,scene,{caregiver,partner}):
        yield assignments(caregiver,question,reaction)+assignments(partner,answer),proof,()


def considers_an_item_just_read(sequence, pos, scene, remarks):
    if (remarks.after.strip() or not PAUSE_BEFORE_COMMENT.fullmatch(remarks.before)
            or not WEIGHS_READING.fullmatch(remarks.words(0))
            or not NEEDS_TIME_TO_THINK.search(remarks.words())):
        return
    handoff = HANDS_OFF_FOR_READING.match(sequence.text(pos-1) or '')
    report = CONTEMPLATES_READING.fullmatch(gap(remarks))
    reader = person(sequence,scene,handoff)
    giver = person(sequence,scene,{'name':handoff['sender']}) if handoff else None
    if (not reader or not giver or reader==giver or not report
            or handoff['subject'].casefold()!=report['subject'].casefold()
            or not compatible(sequence.roles[reader],report['subject'].casefold())):
        return
    if proof:=sequence.proof(pos-1,pos,scene,{reader,giver}):
        yield assignments(reader,remarks),proof,()


def welcomes_an_official(sequence, pos, scene, greeting):
    greeter = person(sequence,scene,WELCOMING_GREETER.fullmatch(greeting.before))
    answer,thanks = (sequence.row(pos+i,scene,n) for i,n in ((1,2),(2,1)))
    official = reported_owner(answer)
    if (not greeter or not official or official==greeter or greeting.after.strip()
            or sequence.roles[official]['label'].casefold()!='the '+greeting.words().split()[0].casefold()):
        return
    if proof:=sequence.proof(pos,pos+1,scene,{greeter,official}):
        yield assignments(greeter,greeting),proof,()
    if not thanks or thanks.after.strip() or not THANKS_GUEST.search(thanks.words()):
        return
    turn = TURNS_TO_GUEST.fullmatch(thanks.before)
    guest = person(sequence,scene,turn)
    if (guest and guest not in (greeter,official)
            and compatible(sequence.roles[official],turn['subject'].casefold())
            and person(sequence,scene,GUEST_ACKNOWLEDGES.match(sequence.text(pos+3) or ''))==guest
            and (proof:=sequence.proof(pos+1,pos+3,scene,{official,guest}))):
        yield assignments(official,thanks),proof,()


def interprets_a_report(sequence, pos, scene, opening):
    if (not bare(opening) or not NOTICE_OF_RECRUITMENT.search(opening.words(0))
            or not EXPLAINS_REPORT.match(opening.words()) or not (starts:=SPEAKS_SUDDENLY.fullmatch(gap(opening)))):
        return
    explanation,ack,reflection,last = (sequence.row(pos+i,scene,n) for i,n in ((2,2),(3,1),(4,2),(5,1)))
    reader,listener = reported_owner(explanation),reported_owner(last)
    if (not reader or not listener or reader==listener or not ack or not AFFIRMS.fullmatch(ack.words())
            or person(sequence,scene,GUEST_ACKNOWLEDGES.match(ack.before))!=listener
            or not compatible(sequence.roles[reader],starts['subject'].casefold())):
        return
    if proof:=sequence.proof(pos,pos+3,scene,{reader,listener}):
        yield assignments(reader,opening),proof,()
    if (bare(reflection) and REFERS_TO_REPORT_TIMELINE.match(reflection.words())
            and (aside:=SPEAKS_QUIETLY.fullmatch(gap(reflection))) and aside['subject']==starts['subject']
            and (proof:=sequence.proof(pos+2,pos+5,scene,{reader,listener}))):
        yield assignments(reader,reflection),proof,()


def witnessed_report_readings(sequence):
    for pos,group in sequence.turns.items():
        scene = group[0]['scene']
        if row:=sequence.row(pos,scene,1):
            if CHECKS_WELLBEING.fullmatch(row.words()):
                yield from checks_a_distressed_companion(sequence,pos,scene,row)
            elif GREETS_OFFICIAL.match(row.words()):
                yield from welcomes_an_official(sequence,pos,scene,row)
        elif row:=sequence.row(pos,scene,2):
            yield from considers_an_item_just_read(sequence,pos,scene,row)
            yield from interprets_a_report(sequence,pos,scene,row)


SHOWS_CLAIM_PROMPT = re.compile(r'(?P<name>[A-Z][\w’\x27-]+) did\.[ \t]+A box popped up\.')
CLAIM_QUESTION = re.compile(r'would you like to claim this (?:safe zone|territory)\?', re.I)
URGES_CLAIM = re.compile(r"\bI think you should claim it\. It[’\x27]s only right[.!]", re.I)
CONCEDES_REPEATEDLY = re.compile(r'(?:sure, sure|all right, all right)[.!]', re.I)
AGREEMENT_SIGH = re.compile(r'(?P<subject>He|She) sighed\.[ \t]*')
LOOKS_TO_CLAIMANT = re.compile(rf'\bthey were all looking at (?P<name>{REPORT_NAME}) like\b')
ACCEPTS_CLAIM = re.compile(r'(?P<subject>He|She) willed (?:himself|herself) to accept\.')
CHOOSES_GROUP_NAME = re.compile(r'\bwe need a name\.[ \t]+For our faction\b', re.I)
FROWNS_AT_DISPLAY = re.compile(rf'(?P<name>{REPORT_NAME}) frowned at it\.[ \t]*')
CLAIM_CONFIRMED = re.compile(r'(?:safe zone|territory) claimed[.!]', re.I)
FACTION_DECLARATION = re.compile(r'Faction:[ \t]+[^.!?\r\n]{2,75}')
ROSTER = re.compile(r'Members:', re.I)
MENU_SHOWN = re.compile(r'A menu popped up before (?:him|her):', re.I)
MENU_TITLE = re.compile(r'Safe Zone [A-Z][+-]?[ \t]+tier', re.I)
MENU_LABELS = {'upgrade', 'shop', 'map'}
SCRATCHES_HEAD = re.compile(r'(?P<subject>He|She) scratched (?:his|her) head\.[ \t]*')
SAYS = re.compile(r'[ \t]*(?P<subject>he|she) said\.[ \t]*')
SPEAKS_ABOUT_MENU = re.compile(r"it(?:[’\x27]s| is) giving me a menu[,.!]", re.I)
TRIES_MENU_OPTION = re.compile(r'(?:He|She) tried [‘\x27]Upgrade(?:\.[’\x27]|[’\x27]\.)', re.I)
CHOSES_NEXT_OPTION = re.compile(r'(?P<subject>He|She) went to the next\.[ \t]*')
MUTTERS = re.compile(r'[ \t]*(?P<subject>he|she) muttered\.[ \t]*')
SHOP_DESCRIPTION = re.compile(r"there(?:[’\x27]s| is) a shop here[,.!]", re.I)
ASKS_IF_VISIBLE = re.compile(r'\bcan you all see this\?', re.I)
WATCHERS_SEE_IT = re.compile(r'They squinted at the (?:Beacon|display), then let out gasps of surprise\.', re.I)


def agrees_to_claim(sequence, pos, scene, assent):
    sigh = AGREEMENT_SIGH.fullmatch(assent.before)
    accepts = ACCEPTS_CLAIM.fullmatch(sequence.text(pos + 1) or '')
    suggestion = sequence.row(pos - 2, scene, 2)
    watchers = LOOKS_TO_CLAIMANT.search(sequence.text(pos - 1) or '')
    if (not sigh or not accepts or sigh['subject']!=accepts['subject']
            or not suggestion or not URGES_CLAIM.search(suggestion.words()) or not watchers):
        return
    displayed = sequence.text(pos - 6) or ''
    opens = SHOWS_CLAIM_PROMPT.fullmatch(sequence.text(pos - 7) or '')
    claimant = person(sequence,scene,opens)
    if (not claimant or not CLAIM_QUESTION.fullmatch(displayed) or claimant!=person(sequence,scene,watchers)
            or not compatible(sequence.roles[claimant],sigh['subject'].casefold())):
        return
    participants = {claimant}
    for index in range(pos - 7,pos + 2):
        participants.update(owner for _,_,owner in sequence.subjects(index,scene))
    if proof := sequence.proof(pos - 7,pos + 1,scene,participants):
        yield assignments(claimant,assent),proof,set()


def describes_claim_menu(sequence, pos, scene, opens):
    menu = pos - 6
    if menu<0 or not MENU_SHOWN.fullmatch(sequence.text(menu) or '') or not MENU_TITLE.fullmatch(sequence.text(menu + 1) or ''):
        return
    labels = {(sequence.text(index) or '').strip().casefold() for index in range(menu + 2,pos)}
    if not MENU_LABELS<=labels or not TRIES_MENU_OPTION.fullmatch(sequence.text(pos + 1) or ''):
        return
    fingers = SCRATCHES_HEAD.fullmatch(opens.before)
    says = SAYS.fullmatch(gap(opens))
    shop = sequence.row(pos + 4,scene,2)
    if (not fingers or not says or not shop or not SHOP_DESCRIPTION.fullmatch(shop.words(0))
            or not ASKS_IF_VISIBLE.search(shop.words()) or not WATCHERS_SEE_IT.match(sequence.text(pos + 5) or '')):
        return
    advances = CHOSES_NEXT_OPTION.fullmatch(shop.before)
    mutters = MUTTERS.fullmatch(gap(shop))
    if not advances or not mutters or len({match['subject'].casefold() for match in (fingers,says,advances,mutters)})!=1:
        return

    claimed = next((i for i in range(menu - 3,max(2,menu - 35),-1)
                    if CLAIM_CONFIRMED.fullmatch(sequence.text(i) or '')),None)
    if claimed is None or not FACTION_DECLARATION.fullmatch(sequence.text(claimed + 1) or ''):
        return
    if not ROSTER.fullmatch(sequence.text(claimed + 2) or ''):
        return
    nomination = sequence.row(claimed - 3,scene,1)
    focus = FROWNS_AT_DISPLAY.fullmatch(nomination.before) if nomination else None
    reader = person(sequence,scene,focus)
    first_member = person_name(sequence.text(claimed + 3) or '')
    if (not reader or not first_member or first_member.split()[0]!=focus['name']
            or not CHOOSES_GROUP_NAME.match(nomination.words())
            or not compatible(sequence.roles[reader],says['subject'].casefold())):
        return
    if any(not person_name(sequence.text(i) or '') or sequence.turns.get(i) for i in range(claimed + 3,menu)):
        return
    if any(sequence.text(i) is None or sequence.scenes[sequence.blocks[i].id]!=scene for i in range(claimed - 3,pos + 6)):
        return
    if proof := sequence.proof(menu,pos + 5,scene,{reader}):
        roster_and_setup = verified_parts(sequence.blocks[claimed - 3:menu])
        yield assignments(reader,opens,shop),[*roster_and_setup,*proof],set()


def witnessed_claim_menu_speech(sequence):
    for pos,group in sequence.turns.items():
        scene = group[0]['scene']
        if len(group)==1 and (row := sequence.row(pos,scene,1)) and CONCEDES_REPEATEDLY.fullmatch(row.words()):
            yield from agrees_to_claim(sequence,pos,scene,row)
        elif len(group)==2 and (row := sequence.row(pos,scene,2)) and SPEAKS_ABOUT_MENU.fullmatch(row.words(0)):
            yield from describes_claim_menu(sequence,pos,scene,row)
