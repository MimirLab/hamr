"""Follow a witnessed confrontation between two speakers."""

from collections import defaultdict
import re

from .cast_sequence import REPORT, assignments, bare
from .core import digest
from .dialogue_actions import NAMED_VOICE, REPORT_NAME
from .dialogue_context import addressed_owners, compatible, protected_ownership
from .dialogue_continuity import verified_parts
from .dialogue_explanations import _uninterrupted_proof
from .dialogue_identity import PERSON_TOKEN, normalize_name
from .dialogue_lessons import explicit_owner
from .dialogue_reactions import gap
from .dialogue_role_exchanges import person
from .spoken_forms import ONES, TENS


SIZES_UP_VISITOR = re.compile(rf"{NAMED_VOICE} looked at (?:him|her)\. Really looked\.")
DOUBTS_CLAIM = re.compile(r"No, you (?:haven[’\x27]t|didn[’\x27]t|don[’\x27]t)[,.!]",re.I)
BREATHED_REPLY = re.compile(r"[ \t]*(?P<subject>he|she) (?:breathed|murmured) at last\.[ \t]*")
SEES_SIMILARITY = re.compile(r"\byou(?:[’\x27]re| are) like me\b",re.I)
SMILES_AFTER_PAUSE = re.compile(
    rf"{NAMED_VOICE} was silent\.[ \t]+Then (?:slowly, )?(?P<subject>he|she) "
    r"(?:started|began) to smile(?: too)?\.[ \t]*")
PARTIAL_AGREEMENT = re.compile(r"not quite[,.]",re.I)
ACKNOWLEDGES_SIMILARITY = re.compile(r"but close[.!]",re.I)
PRONOUN_REPLY = re.compile(r"[ \t]*(?P<subject>he|she) said\.[ \t]*")
ASKS_WHO_SENT = re.compile(rf"Who sent you, (?P<actor>{REPORT_NAME})\?")
ASIDE_WITH_PURR = re.compile(rf"[ \t]*purred {NAMED_VOICE},[ \t]*")
ARRIVES_ALONE = re.compile(r"I(?:[’\x27]m| am) here (?:all )?on my own[.!]",re.I)
APPROACH_AT_CHAPTER_END = re.compile(
    rf"(?P<subject>He|She) (?:came at|lunged at|charged) (?P<target>{REPORT_NAME}) for the last time\.")
OPENING_VIEWPOINT = re.compile(rf"(?P<target>{REPORT_NAME}) (?:was|felt|thought|knew)\b")
SEES_APPROACH_RESUME = re.compile(
    rf"\b[Aa]s (?P<observer>he|she) saw {NAMED_VOICE} (?:stalking|charging|rushing|lunging) "
    r"(?:toward|towards|at) (?P<target>him|her)\b")
BREAKS_THROUGH = re.compile(rf"\b{NAMED_VOICE} was (?:shoving|pushing|forcing) through\.[ \t]*$")
RETORT_AFTER_INJURY = re.compile(r"Then the (?:flames|fire) (?:were|was) up to (?P<owner>his|her) neck\b")
LAUGHS_IN_RETORT = re.compile(r"[ \t]*(?P<subject>He|She) (?:giggled|laughed|chuckled)\.[ \t]*")
CAN_NO_LONGER_SPEAK = re.compile(
    r"Then (?P<subject>he|she) couldn[’\x27]t (?:speak|say anything|say anymore)\.[ \t]*")
IMAGINES_LAST_LAUGH = re.compile(
    rf"\b(?P<listener>{REPORT_NAME}) stood there\b[^;.!?]{{0,55}}; (?:he|she) imagined "
    rf"{NAMED_VOICE} was (?:still )?laughing\b")


def unique_owner(beat, names):
    if beat:
        owners = addressed_owners(beat['actor'],names)
        if len(owners)==1:
            return next(iter(owners))


def challenges_a_visitors_motive(sequence, pos, scene, doubt):
    if not bare(doubt) or not DOUBTS_CLAIM.fullmatch(doubt.words(0)) or not SEES_SIMILARITY.search(doubt.words()):
        return
    explanation,reply,question,denial = (sequence.row(pos+i,scene,n) for i,n in ((-2,2),(1,2),(2,2),(3,1)))
    stare = SIZES_UP_VISITOR.fullmatch(sequence.text(pos-1) or '')
    breathing = BREATHED_REPLY.fullmatch(gap(doubt))
    smile = SMILES_AFTER_PAUSE.fullmatch(reply.before) if reply else None
    reply_tag = PRONOUN_REPLY.fullmatch(gap(reply)) if reply else None
    names = sequence.names(scene)
    host,visitor = unique_owner(stare,names),unique_owner(smile,names)
    if (not host or not visitor or host==visitor or not explanation
            or explanation.quotes[0].get('basis')!='explicit_reporting_clause'
            or explanation.quotes[0]['speaker']!=visitor or not breathing
            or not compatible(sequence.roles[host],breathing['subject'])
            or not reply_tag or smile['subject']!=reply_tag['subject']
            or not compatible(sequence.roles[visitor],reply_tag['subject'])
            or not PARTIAL_AGREEMENT.fullmatch(reply.words(0)) or not ACKNOWLEDGES_SIMILARITY.fullmatch(reply.words())):
        return
    if proof:=sequence.proof(pos-2,pos+1,scene,{host,visitor}):
        yield assignments(host,doubt)+assignments(visitor,reply),proof,()
    if not bare(question) or not bare(denial) or not ARRIVES_ALONE.fullmatch(denial.words()):
        return
    address,report = ASKS_WHO_SENT.fullmatch(question.words(0)),ASIDE_WITH_PURR.fullmatch(gap(question))
    if not address or not report:
        return
    reporter = normalize_name(report['actor']).removeprefix('the ')
    known_title = normalize_name(stare['actor']).removeprefix('the ')
    addressed = addressed_owners(address['actor'],names)
    first_name = normalize_name(address['actor']).split()[0]
    if (reporter!=known_title or (addressed and addressed!={visitor})
            or (not addressed and addressed_owners(first_name,names)!={visitor})
            or not question.words().endswith('?')):
        return
    if proof:=sequence.proof(pos-1,pos+3,scene,{host,visitor}):
        yield assignments(host,question)+assignments(visitor,denial),proof,()


def breaks_off_a_retort(sequence, pos, scene, row):
    injury = RETORT_AFTER_INJURY.match(row.before)
    if not injury or row.after.strip() or not row.words().endswith(('—','–')):
        return
    repeated = row.words()[:-1].rstrip().casefold()
    if not repeated or not row.words(0).casefold().startswith(repeated+' '):
        return
    aftermath = sequence.text(pos+1) or ''
    stopped = CAN_NO_LONGER_SPEAK.match(aftermath)
    laugh = LAUGHS_IN_RETORT.fullmatch(gap(row))
    if (not stopped or not laugh or stopped['subject']!=laugh['subject'].casefold()
            or injury['owner']!=('his' if stopped['subject']=='he' else 'her')):
        return
    names = sequence.names(scene)
    advance = BREAKS_THROUGH.search(sequence.text(pos-2) or '')
    opponent = unique_owner(advance,names)
    witness = IMAGINES_LAST_LAUGH.search(aftermath)
    if not opponent or not witness or sequence.turns.get(pos-2):
        return
    approach_block = sequence.blocks[pos-2]
    if sequence.scenes[approach_block.id]!=scene:
        return
    imagined = addressed_owners(witness['actor'],names)
    remaining = addressed_owners(witness['listener'],names)
    if (imagined=={opponent} and len(remaining)==1 and opponent not in remaining
            and compatible(sequence.roles[opponent],stopped['subject'])
            and (proof:=sequence.proof(pos-1,pos+1,scene,{opponent,*remaining}))):
        approach = {'block':approach_block.id,'start':advance.start(),'end':advance.end(),
                    'visible_sha256':digest(advance[0].encode())}
        yield assignments(opponent,row),[approach,*proof],()


def witnessed_confrontations(sequence):
    for pos,group in sequence.turns.items():
        if len(group)==2:
            scene = group[0]['scene']
            if row:=sequence.row(pos,scene,2):
                yield from challenges_a_visitors_motive(sequence,pos,scene,row)
                yield from breaks_off_a_retort(sequence,pos,scene,row)


def confrontations_continued_at_a_chapter_break(blocks, scenes, reports, bindings, visible_source):
    """Join a scoped title when one printed approach resumes across a chapter heading."""
    by_block = defaultdict(list)
    for report in reports.values():
        if report['basis']=='explicit_reporting_clause':
            by_block[report['block']].append(normalize_name(report['actor']))

    for index in range(3,len(blocks)-2):
        heading = blocks[index]
        before = blocks[index-1]
        if (not heading.chapter or heading.chapter==before.chapter
                or (heading.role!='heading' and heading.source.strip()!=heading.chapter.strip())):
            continue
        old_scene,new_scene = scenes[before.id],scenes[heading.id]
        if old_scene==new_scene or not (approach:=APPROACH_AT_CHAPTER_END.fullmatch(visible_source(before))):
            continue
        opening = blocks[index+1]
        viewpoint = OPENING_VIEWPOINT.match(visible_source(opening))
        if not viewpoint or viewpoint['target']!=approach['target']:
            continue

        earlier = {form:source for source in blocks[index-3:index-1] for form in by_block[source.id]
                   if form.startswith('the ') and scenes[source.id]==old_scene}
        for offset in range(index+2,min(len(blocks),index+8)):
            resumed = blocks[offset]
            if scenes[resumed.id]!=new_scene or by_block[resumed.id]:
                break
            cue = SEES_APPROACH_RESUME.search(visible_source(resumed))
            name = normalize_name(cue['actor']) if cue else None
            if (name not in earlier or (name,old_scene) not in bindings or (name,new_scene) not in bindings
                    or cue['target']!=('him' if cue['observer']=='he' else 'her')):
                continue
            evidence = []
            for source in (earlier[name],before,heading,opening,resumed):
                body = visible_source(source)
                part = {'block':source.id,'start':0,'end':len(body),'sha256':digest(body.encode())}
                if source.issue or protected_ownership(source,part):
                    break
                evidence.append(part)
            else:
                yield name,old_scene,new_scene,evidence
            break


WARNING_NAMES_FACTION = re.compile(rf'\bThe (?P<faction>{REPORT_NAME} Faction)\.')
WARNING_RUNS_SAFE_ZONE = re.compile(r'\bI run a Safe Zone\b', re.I)
WARNING_DESCRIBED_SPEAKER = re.compile(
    r'[ \t]*said (?P<label>the (?:man|woman|stranger))\.[ \t]+(?:He|She) held up (?:his|her) hands\.[ \t]*')
WARNING_RETURNS_TO_FACTS = re.compile(
    rf"\bI[’\x27]ll let the (?P<faction>{REPORT_NAME} Faction) leaders know\.", re.I)
WARNING_DELAYS_DISTRACTION = re.compile(r"\bI can[’\x27]t get distracted by this right now\b", re.I)
WARNING_NEW_THREAT = re.compile(r'Just then, (?:a boy|a girl|someone) burst through the trees\.[ \t]*')
WARNING_NAMED_REACTION = re.compile(rf'(?P<name>{REPORT_NAME}) heard a low hum\b')
WARNING_REPEATS_NO_WEAPONS = re.compile(r'No weapons[,.!]', re.I)
WARNING_REFUSES_FIGHT = re.compile(r"I(?:[’\x27]m| am) not here for a fight[.!]", re.I)
WARNING_ASKS_IF_ALIGNED = re.compile(r'You with the (?P<group>[\w -]{3,40})\?', re.I)
WARNING_DENIAL = re.compile(r'(?:Right|Oh)\.[ \t]+The cult\.[ \t]+No[.!]', re.I)
WARNING_REPORTS_SUMMONING = re.compile(rf"(?P<name>{REPORT_NAME})[’\x27]s trying to summon a demon[!.]")
WARNING_DESCRIBES_BAFFLEMENT = re.compile(r'[ \t]*The (?:man|woman|stranger) sounded baffled\.[ \t]*')
WARNING_DESCRIBES_SKEPTICISM = re.compile(r'\bThe (?:man|woman|stranger) looked skeptical\.[ \t]*$')
WARNING_REPEATS_THE_THREAT = re.compile(r'[….\t ]*A demon\?', re.I)
WARNING_SPEAKER_ADDS_DETAIL = re.compile(rf'[ \t]*said (?P<name>{REPORT_NAME}), fists clenched\.[ \t]*')
WARNING_PLEADS_FOR_ACTION = re.compile(rf'[ \t]*begged (?P<name>{REPORT_NAME}),[ \t]*')
WARNING_FEARFUL_DETAILS = re.compile(r'\b(?:terrorize|terrorise|threaten) the rest of us\b', re.I)
WARNING_ACKNOWLEDGES = re.compile(r'(?:I see|I understand)[.!]', re.I)


def visitor_returns_to_warning(sequence, pos, allegiance):
    divider = pos + 14
    if (sequence.text(divider) not in ('***', '**')
            or sequence.blocks[divider].chapter != sequence.blocks[pos].chapter):
        return None
    response = sequence.turns.get(pos + 19, ())
    if len(response) != 2:
        return None
    next_scene = response[0]['scene']
    promise = sequence.row(pos + 19, next_scene, 2)
    continued = sequence.row(pos + 20, next_scene, 1)
    interruption = sequence.row(pos + 21, next_scene, 2)
    named = WARNING_NAMED_REACTION.match(sequence.text(pos + 22) or '')
    visitor = person(sequence, next_scene, named)
    if (not visitor or not promise or not (returns := WARNING_RETURNS_TO_FACTS.search(promise.words()))
            or allegiance['faction'].casefold() != returns['faction'].casefold()
            or not continued or not WARNING_DELAYS_DISTRACTION.search(continued.words())
            or not interruption or not WARNING_NEW_THREAT.fullmatch(interruption.before)):
        return None
    companions = {owner for offset in (20,21) for _,_,owner in sequence.subjects(pos + offset,next_scene)}
    if proof := sequence.proof(pos + 19, pos + 22, next_scene, {visitor, *companions}):
        return visitor, verified_parts(sequence.blocks[divider:divider + 1]) + proof
    return None


def answers_the_cult_warning(sequence, pos, scene, introduction, allegiance):
    guard, agreement, asks, denial, warns, question, account, acknowledgment, threat, plea = (
        sequence.row(pos + offset, scene, count)
        for offset, count in ((-5,2),(-4,2),(-3,1),(-2,1),(2,2),(3,1),(7,2),(8,1),(10,1),(13,2)))
    description = WARNING_DESCRIBED_SPEAKER.fullmatch(gap(introduction))
    if (not description or not WARNING_RUNS_SAFE_ZONE.search(introduction.words(0))
            or not guard or not WARNING_REPEATS_NO_WEAPONS.fullmatch(guard.words())
            or not agreement or not WARNING_REPEATS_NO_WEAPONS.fullmatch(agreement.words(0))
            or not WARNING_REFUSES_FIGHT.fullmatch(agreement.words())
            or not asks or not WARNING_ASKS_IF_ALIGNED.fullmatch(asks.words())
            or not denial or not WARNING_DENIAL.fullmatch(denial.words())
            or not warns or not (warning := WARNING_REPORTS_SUMMONING.search(warns.words()))
            or not question or question.words().rstrip('?') != warning['name']
            or not WARNING_DESCRIBES_BAFFLEMENT.fullmatch(question.after)
            or not account or not WARNING_FEARFUL_DETAILS.search(account.words())
            or not bare(acknowledgment) or not WARNING_ACKNOWLEDGES.fullmatch(acknowledgment.words())
            or not threat or not WARNING_REPEATS_THE_THREAT.fullmatch(threat.words())
            or not WARNING_DESCRIBES_SKEPTICISM.search(threat.before)
            or not plea):
        return
    challenger = guard.quotes[0]['speaker']
    reporter = person(sequence, scene, WARNING_SPEAKER_ADDS_DETAIL.fullmatch(gap(account)))
    if (not challenger or guard.quotes[0].get('basis') != 'explicit_reporting_clause'
            or asks.quotes[0].get('basis') != 'explicit_reporting_clause' or asks.quotes[0]['speaker'] != challenger
            or not reporter or reporter == challenger
            or reporter != person(sequence, scene, WARNING_PLEADS_FOR_ACTION.fullmatch(gap(plea)))):
        return
    if not (identified := visitor_returns_to_warning(sequence, pos, allegiance)):
        return
    visitor, later_proof = identified
    if visitor in (challenger, reporter):
        return
    provisional = {owner for owner in addressed_owners(description['label'],sequence.names(scene))
                   if sequence.roles[owner].get('scope_scene') == scene}
    if proof := sequence.proof(pos - 5, pos + 13, scene, {visitor, challenger, reporter, *provisional}):
        replies = assignments(visitor, agreement, denial, question, acknowledgment, threat)
        replaceable = {q['id'] for q,_ in replies if q['speaker'] in provisional}
        yield [*replies,(account.quotes[1],reporter)], proof + later_proof, replaceable


def witnessed_cult_warnings(sequence):
    for pos, group in sequence.turns.items():
        if len(group) != 2:
            continue
        scene = group[0]['scene']
        introduction = sequence.row(pos, scene, 2)
        if introduction and (allegiance := WARNING_NAMES_FACTION.search(introduction.words(0))):
            yield from answers_the_cult_warning(sequence, pos, scene, introduction, allegiance)


DIRECTIONS_DESCRIBES_GUIDE = re.compile(
    r'\b(?:this|the|a) burly,?[ \t]+shaggy (?P<profession>[A-Z][a-z]+),? (?:the boy |he )?screamed\b')
DIRECTIONS_PRIOR_INTRODUCTION = re.compile(
    rf'[ \t]*(?:gritted|said|growled) (?P<name>{REPORT_NAME}), an? (?P<profession>[A-Z][a-z]+)[—–,.:]')
DIRECTIONS_BURLY = re.compile(r'\b(?:his|her) burly (?:arms|shoulders)\b', re.I)
DIRECTIONS_PRIOR_ACTION = re.compile(
    rf'[ \t]*said (?P<name>{REPORT_NAME})\.[ \t]+(?:He|She) shook (?:his|her) shaggy head\.')
DIRECTIONS_REQUEST = re.compile(r'\b(?:give me|tell me|point me toward)\b[^.!?]{1,40}\bdirections\?', re.I)
DIRECTIONS_AGREES = re.compile(r'(?:yes|of course),[ \t]+sir[,.!]', re.I)
DIRECTIONS_BABBLES = re.compile(r'[ \t]*he (?:babbled|stammered)\.[ \t]*')
DIRECTIONS_CHECKS_PLACE = re.compile(r'to the [\w -]{3,25},[ \t]+sir\?', re.I)
DIRECTIONS_ASKS_AGAIN = re.compile(r'(?:say it|go on|tell me)[.!]', re.I)
DIRECTIONS_EXPLAINS = re.compile(r'\bpart of\b.+\bterritory\b.+\binside the\b', re.I)
DIRECTIONS_ASKS_LEVEL = re.compile(r'(?:what level is|what is the level of) (?:their|your) leader\b', re.I)
DIRECTIONS_REPORTS_LEVEL = re.compile(r'[ \t]*said the boy\.[ \t]*')
DIRECTIONS_NAMES_SUCCESSOR = re.compile(r'\b(?:his son|his daughter|his deputy)\b.+\bin charge right now\b', re.I)
DIRECTIONS_ASKS_NEXT_LEVEL = re.compile(r'(?:and )?what level is (?:he|she)\?', re.I)
DIRECTIONS_LEVEL_WORDS = '|'.join((*ONES, *filter(None, TENS), 'hundred', 'thousand'))
DIRECTIONS_LEVEL = re.compile(
    rf'(?:\d+|(?:{DIRECTIONS_LEVEL_WORDS})(?:[- \t]+(?:{DIRECTIONS_LEVEL_WORDS})){{0,5}})[,.]', re.I)
DIRECTIONS_CONFIRMS_STRENGTH = re.compile(r'and (?:they[’\x27]re|are they) the strongest\?', re.I)


def earlier_guide_identity(sequence, pos, scene, profession):
    introductions, gestures = {}, {}
    for index in range(pos - 1, max(-1, pos - 161), -1):
        block = sequence.blocks[index]
        previous_scene = sequence.scenes.get(block.id)
        if previous_scene is None or previous_scene < scene - 4:
            break
        row = sequence.row(index, previous_scene, 2)
        if not row:
            continue
        aside = gap(row)
        intro = DIRECTIONS_PRIOR_INTRODUCTION.match(aside)
        if intro and intro['profession'] == profession and DIRECTIONS_BURLY.search(aside):
            if owner := person(sequence, previous_scene, intro):
                introductions[owner] = block
        if owner := person(sequence, previous_scene, DIRECTIONS_PRIOR_ACTION.match(aside)):
            gestures[owner] = block
    candidates = introductions.keys() & gestures.keys()
    if len(candidates) == 1:
        owner, = candidates
        return owner, verified_parts((introductions[owner], gestures[owner]))


def guide_answers_about_the_stronghold(sequence, pos, scene, consent, appearance):
    request, repeat, route, asks, report, followup, level, confirms, comparison = (
        sequence.row(pos + offset, scene, count)
        for offset, count in ((-2, 2), (1, 1), (2, 1), (7, 1), (8, 2), (9, 1),
                              (10, 1), (11, 1), (12, 1)))
    if (not request or not DIRECTIONS_REQUEST.search(request.words())
            or not DIRECTIONS_CHECKS_PLACE.fullmatch(consent.words())
            or not DIRECTIONS_BABBLES.fullmatch(gap(consent)) or consent.before.strip() or consent.after.strip()
            or not bare(repeat) or not DIRECTIONS_ASKS_AGAIN.fullmatch(repeat.words())
            or not bare(route) or not DIRECTIONS_EXPLAINS.search(route.words())
            or not bare(asks) or not DIRECTIONS_ASKS_LEVEL.match(asks.words())
            or not report or not DIRECTIONS_REPORTS_LEVEL.fullmatch(gap(report))
            or not DIRECTIONS_LEVEL.fullmatch(report.words(0))
            or not DIRECTIONS_NAMES_SUCCESSOR.search(report.words())
            or not bare(followup) or not DIRECTIONS_ASKS_NEXT_LEVEL.fullmatch(followup.words())
            or not bare(level) or not DIRECTIONS_LEVEL.fullmatch(level.words())
            or not confirms or not DIRECTIONS_CONFIRMS_STRENGTH.fullmatch(confirms.words())
            or not comparison or not DIRECTIONS_REPORTS_LEVEL.fullmatch(comparison.after)):
        return
    identity = earlier_guide_identity(sequence, pos, scene, appearance['profession'])
    if not identity:
        return
    guide, introduction = identity
    if sequence.scenes.get(sequence.blocks[pos - 1].id) != scene:
        return
    proof = _uninterrupted_proof(sequence.blocks[pos - 1:pos + 13], sequence.manual,
                                 dialogue_parts=sequence.positions)
    if proof:
        replies = assignments(guide, consent, route, level)
        replaceable = {q['id'] for q, _ in replies if (role := sequence.roles.get(sequence.speaker(q)))
                       and role.get('scope_scene') == scene and normalize_name(role['label']) == 'the boy'}
        yield replies, introduction + proof, replaceable


def witnessed_stronghold_guides(sequence):
    for pos, group in sequence.turns.items():
        scene = group[0]['scene']
        if ((row := sequence.row(pos, scene, 2)) and DIRECTIONS_AGREES.fullmatch(row.words(0))
                and (appearance := DIRECTIONS_DESCRIBES_GUIDE.search(sequence.text(pos - 1) or ''))):
            yield from guide_answers_about_the_stronghold(sequence, pos, scene, row, appearance)


CHALLENGER_CHECKS_NAILS = re.compile(rf'(?P<name>{REPORT_NAME}) checked (?:his|her) nails, smiling\.[ \t]*')
CHALLENGER_PLEASED = re.compile(r'(?:ah+[.…, ]+)?much better[.!]', re.I)
CHALLENGER_SAYS = re.compile(rf'[ \t]*said (?P<name>{REPORT_NAME})\.[ \t]*')
CHALLENGER_FROWNS = re.compile(
    rf'(?P<name>{REPORT_NAME}) frowned at (?:him|her)\.[ \t]+Then snorted\.[ \t]*')
CHALLENGER_DIRECTS_COMPANION = re.compile(
    r'[ \t]*(?:he|she) told (?:his|her) (?:big )?(?:lackey|guard|companion)\.[ \t]*')
CHALLENGER_DEMONSTRATES = re.compile(r'\bwatch and learn\.[ \t]+this is how you make an example\b', re.I)
CHALLENGER_DRAWS_WEAPON = re.compile(
    r'(?:Then )?(?:[Hh]e|[Ss]he) smiled\.[ \t]+(?:He|She) held out (?:his|her) hands;'
    r'[^.!?]{3,55}\b(?P<weapons>knives|blades) flickered into being\b')
CHALLENGER_THREAT = re.compile(r'\bhow many (?:cuts|strikes|blows) will it take\b[^?]+\?', re.I)
CHALLENGER_FOLLOWS_THROUGH = re.compile(
    r'(?:His|Her) (?P<weapons>knives|blades) started twirling\.[ \t]*')
CHALLENGER_ASKS_TO_FIND_OUT = re.compile(r"let[’\x27]s find out together, shall we\?", re.I)
CHALLENGER_INTERRUPTED = re.compile(r'But before (?:he|she) could take another step[—–]')
CHALLENGER_ORDERED_TO_STOP = re.compile(r'(?:hold it|stop) right there[.!]', re.I)
INTERRUPTER_WALKS_UP = re.compile(
    rf'Someone was (?:marching|walking|running) up next to (?P<name>{REPORT_NAME})[—–.,]')
INTERRUPTER_NAMED = re.compile(
    rf'\b(?P<name>{PERSON_TOKEN}) {PERSON_TOKEN}\.[ \t]+(?P=name) (?:grinned|smiled)\b')
CHALLENGER_RECOGNIZES_INTERRUPTER = re.compile(
    rf'[ \t]*said (?P<name>{REPORT_NAME}), (?:frowning|scowling)\.')


def demonstrates_then_gets_interrupted(sequence, pos, scene, warning):
    appraisal, calls_out, threat, followthrough, stop, greeting = (
        sequence.row(pos + offset, scene, count)
        for offset, count in ((-5, 1), (-3, 2), (2, 1), (3, 1), (5, 1), (8, 1)))
    if (not appraisal or not calls_out or not bare(threat) or not followthrough
            or not bare(stop) or not greeting or not CHALLENGER_PLEASED.fullmatch(appraisal.words())
            or not CHALLENGER_DIRECTS_COMPANION.fullmatch(gap(warning))
            or not CHALLENGER_THREAT.search(threat.words())
            or not CHALLENGER_ASKS_TO_FIND_OUT.fullmatch(followthrough.words()) or followthrough.after.strip()
            or not CHALLENGER_INTERRUPTED.fullmatch(sequence.text(pos + 4) or '')
            or not CHALLENGER_ORDERED_TO_STOP.fullmatch(stop.words())
            or not (weapons := CHALLENGER_DRAWS_WEAPON.match(sequence.text(pos + 1) or ''))
            or not (gesture := CHALLENGER_FOLLOWS_THROUGH.fullmatch(followthrough.before))
            or weapons['weapons'] != gesture['weapons']):
        return
    challenger = person(sequence, scene, CHALLENGER_FROWNS.fullmatch(warning.before))
    newcomer = person(sequence, scene, INTERRUPTER_NAMED.search(sequence.text(pos + 7) or ''))
    listener = person(sequence, scene, INTERRUPTER_WALKS_UP.match(sequence.text(pos + 6) or ''))
    if (not challenger or not newcomer or not listener or len({challenger, newcomer, listener}) != 3
            or challenger != person(sequence, scene, CHALLENGER_CHECKS_NAILS.fullmatch(appraisal.before))
            or challenger != person(sequence, scene, CHALLENGER_SAYS.fullmatch(gap(calls_out)))
            or challenger != person(sequence, scene, CHALLENGER_RECOGNIZES_INTERRUPTER.match(greeting.after))
            or any(sequence.scenes.get(block.id) != scene for block in sequence.blocks[pos - 5:pos + 9])):
        return
    if proof := _uninterrupted_proof(sequence.blocks[pos - 5:pos + 9], sequence.manual,
                                     dialogue_parts=sequence.positions):
        yield [*assignments(challenger, appraisal, threat, followthrough),
               (warning.quotes[1], challenger), *assignments(newcomer, stop)], proof, ()


def witnessed_interrupted_demonstrations(sequence):
    for pos, group in sequence.turns.items():
        scene = group[0]['scene']
        if (row := sequence.row(pos, scene, 2)) and CHALLENGER_DEMONSTRATES.search(row.words()):
            yield from demonstrates_then_gets_interrupted(sequence, pos, scene, row)


SHRUG_BEFORE_REFUSAL = re.compile(r'[ \t]*(?P<subject>He|She) shrugged\.[ \t]*')
REFUSES_TRUST = re.compile(r"\bI (?:don[’\x27]t|do not) trust you\b", re.I)
QUESTIONED_ALLIANCE = re.compile(
    r"And I (?:don[’\x27]t|do not) like you\.[ \t]+You tried to (?:hurt|kill) me\b"
    r"[^.!?]{0,60}\.[ \t]+Now you want to be my (?:ally|friend)\?", re.I)
VEIN_IN_FOREHEAD = re.compile(
    rf"[ \t]*A vein (?:bulged|throbbed) in {NAMED_VOICE}[’\x27]s forehead\.[ \t]*")
CALLS_BACK_VISITOR = re.compile(r'Wait[,.!]', re.I)
TURNS_TO_REPLY = re.compile(rf'[ \t]*{NAMED_VOICE} turned(?: slowly)?\.[ \t]*')
SIMPLE_ACKNOWLEDGMENT = re.compile(r'(?:That is so|It is|Yes)[.!]', re.I)
ACCUSES_VISITOR = re.compile(
    r"So you(?:[’\x27]ve| have) (?:come and )?threatened\b[^.!?]{6,130}[.!]"
    r"[ \t]+And you (?:believe|think) you can\b[^!?]{3,70}\?", re.I)
SMILES_AFTER_ACCUSATION = re.compile(
    rf"[ \t]*An amused smile (?:crept|was creeping) (?:up|across) {NAMED_VOICE}[’\x27]s face\.[ \t]*")
DOUBTS_WHAT_WAS_HEARD = re.compile(
    rf"[ \t]*{NAMED_VOICE} looked like (?:he|she) couldn[’\x27]t believe what (?:he|she) was hearing\.[ \t]*")
CONTAINS_FURY = re.compile(
    rf"{NAMED_VOICE} twitched\.[ \t]+(?:His|Her) eyes bulged\."
    r"[^“”\"\r\n]{0,185}\b(?:[Hh]e|[Ss]he) took a deep breath\b")
SNARLED_THREAT = re.compile(r"You(?:[’\x27]ll| will) die for that[.!]", re.I)
SNARL = re.compile(r'[ \t]*(?P<subject>he|she) snarled\.[ \t]*')
MEETS_THE_ATTACK = re.compile(
    rf"(?:His|Her) (?:glaive|spear|sword|blade) flashed\b[^.!?]{{0,55}}\b(?:he|she) leapt\.[ \t]+"
    rf"{NAMED_VOICE} (?:swung up|raised)\b[^.!?]{{3,65}}\bto meet (?:the man|the woman|him|her)\.")


def rejects_a_former_attacker(sequence, pos, scene, row):
    shrug = SHRUG_BEFORE_REFUSAL.fullmatch(row.before)
    if not shrug or row.after.strip() or not QUESTIONED_ALLIANCE.fullmatch(row.words()):
        return
    previous = sequence.row(pos - 1, scene, 2)
    response = sequence.row(pos + 1, scene, 1)
    speaker = explicit_owner(previous)
    opponent = unique_owner(VEIN_IN_FOREHEAD.fullmatch(response.before), sequence.names(scene)) if response else None
    if (speaker and opponent and speaker != opponent and REFUSES_TRUST.search(previous.words())
            and compatible(sequence.roles[speaker], shrug['subject'].casefold())
            and response.words().casefold().startswith('you ')
            and (proof := sequence.proof(pos - 1, pos + 1, scene, {speaker, opponent}))):
        yield assignments(speaker, row), proof, ()


def challenges_a_visitor_leaving(sequence, pos, scene, row):
    if row.before.strip() or not ACCUSES_VISITOR.fullmatch(row.words()):
        return
    names = sequence.names(scene)
    speaker = unique_owner(SMILES_AFTER_ACCUSATION.fullmatch(row.after), names)
    question = sequence.row(pos - 2, scene, 2)
    answer = sequence.row(pos - 1, scene, 1)
    response = sequence.row(pos + 1, scene, 2)
    if not speaker or speaker != explicit_owner(question) or not answer or not response:
        return
    opponent = unique_owner(TURNS_TO_REPLY.fullmatch(answer.before), names)
    if (opponent and speaker != opponent and CALLS_BACK_VISITOR.fullmatch(question.words(0))
            and question.words().endswith('?') and SIMPLE_ACKNOWLEDGMENT.fullmatch(answer.words())
            and opponent == unique_owner(DOUBTS_WHAT_WAS_HEARD.fullmatch(response.before), names)
            and (proof := sequence.proof(pos - 2, pos + 1, scene, {speaker, opponent}))):
        yield assignments(speaker, row), proof, ()


def threatens_after_containing_fury(sequence, pos, scene, row):
    report = SNARL.fullmatch(row.after)
    if row.before.strip() or not report or not SNARLED_THREAT.fullmatch(row.words()):
        return
    names = sequence.names(scene)
    speaker = unique_owner(CONTAINS_FURY.match(sequence.text(pos - 1) or ''), names)
    defender = unique_owner(MEETS_THE_ATTACK.match(sequence.text(pos + 1) or ''), names)
    if (speaker and defender and speaker != defender
            and not sequence.turns.get(pos - 1) and not sequence.turns.get(pos + 1)
            and compatible(sequence.roles[speaker], report['subject'])
            and (proof := sequence.proof(pos - 1, pos + 1, scene, {speaker, defender}))):
        yield assignments(speaker, row), proof, ()


def witnessed_negotiation_confrontations(sequence):
    for pos, group in sequence.turns.items():
        scene = group[0]['scene']
        if row := sequence.row(pos, scene, 1):
            yield from rejects_a_former_attacker(sequence, pos, scene, row)
            yield from challenges_a_visitor_leaving(sequence, pos, scene, row)
            yield from threatens_after_containing_fury(sequence, pos, scene, row)


ASKS_TO_GET_TO_THE_FIGHT = re.compile(r'Are we just going to talk\?', re.I)
ASKS_IF_OPPONENT_WILL_FIGHT = re.compile(r'Or will you fight me\?', re.I)
BREATHES_WITH_A_GRIN = re.compile(rf'[ \t]*breathed {NAMED_VOICE}, grinning\.[ \t]*')
POCKETS_THE_HANDKERCHIEF = re.compile(
    rf'{NAMED_VOICE} chuckled\.[^“”"\r\n]{{10,150}}\b(?:[Hh]e|[Ss]he) carefully pocketed (?:his|her) bloody handkerchief\.[ \t]*')
LAUGHS_AT_BRIEF_REPLY = re.compile(
    rf'{NAMED_VOICE} blinked[—–][ \t]*for a second, (?:he|she) looked taken aback, then (?:he|she) laughed\.[ \t]*')
ACCEPTS_BRIEF_CHALLENGE = re.compile(r'A (?:man|woman) of few words\.[ \t]+Very well!', re.I)
STOPS_AN_ATTACK = re.compile(r'Enough[,.!]', re.I)
GROWLED_WARNING = re.compile(r'[ \t]*(?P<actor>he|she) growled\.[ \t]*')
WARNS_AGAINST_ANOTHER_ATTACK = re.compile(
    r'\bBut do it again, and I won[’\x27]t be so gentle\.[ \t]+Got it\?', re.I)
NAMED_FIGHTER_LOOMS = re.compile(
    rf'\b{NAMED_VOICE} was fairly tall for anyone, and (?:he|she) might as well have been two of (?:him|her) in width\.'
    r'[ \t]+(?:He|She) dwarfed (?:him|her)\.')
DISARMS_AND_PINS = re.compile(
    r'\b(?:he|she) grabbed it and wrenched it out of (?:his|her) hand\.[ \t]+'
    r'Then (?:he|she) had (?:his|her) wrists pinned\b')
ACCEPTS_WITHOUT_FIGHT = re.compile(r'Okay[,.!]', re.I)
NODS_AFTER_WARNING = re.compile(r'\b(?:He|She) sagged\.[ \t]+(?:He|She) nodded\.[ \t]*')
NAMES_A_FAIR_TRADE = re.compile(r"It(?:[’\x27]s| is) a fair trade[.!]$", re.I)
ANSWERS_NEGOTIATOR = re.compile(
    rf'(?:But[ \t]+)?{NAMED_VOICE} answered (?:him|her) coolly\.[ \t]*')
OFFER_OF_FREE_PASSAGE = re.compile(r'\boffering you free passage\b', re.I)
QUESTIONS_PASSAGE_IN_RETURN = re.compile(r'In exchange for free passage\b', re.I)
HOLDS_CHIN_HIGH = re.compile(
    rf'[ \t]*{NAMED_VOICE} had (?:his|her) chin held high\.[ \t]+[^“”"\r\n]{{5,95}}\b(?:He|She) smiled\.[ \t]*')
NEGOTIATOR_RETURNS_TO_FLEET = re.compile(
    r'[ \t]*The Admiral turned back to (?:his|her) ships\.[ \t]*')
NEGOTIATOR_DESCRIBES_FLEET = re.compile(r'A fine fleet[.!]', re.I)
SHRUGS_IN_RESPONSE = re.compile(rf'{NAMED_VOICE} shrugged\.[ \t]*')


def challenges_an_opponent_to_stop_talking(sequence, pos, scene, row):
    report = BREATHES_WITH_A_GRIN.fullmatch(gap(row))
    if (not bare(row) or not report or not ASKS_TO_GET_TO_THE_FIGHT.fullmatch(row.words(0))
            or not ASKS_IF_OPPONENT_WILL_FIGHT.fullmatch(row.words())):
        return
    threat, reply = (sequence.row(pos + offset, scene, 1) for offset in (-1, 1))
    if not threat or not reply or not ACCEPTS_BRIEF_CHALLENGE.fullmatch(reply.words()):
        return
    names = sequence.names(scene)
    speaker = unique_owner(report, names)
    opponent = unique_owner(POCKETS_THE_HANDKERCHIEF.fullmatch(threat.before), names)
    if (speaker and opponent and speaker != opponent
            and opponent == unique_owner(LAUGHS_AT_BRIEF_REPLY.fullmatch(reply.before), names)
            and (proof := sequence.proof(pos - 1, pos + 1, scene, {speaker, opponent}))):
        yield assignments(speaker, row), proof, ()


def warns_after_disarming_an_opponent(sequence, pos, scene, row):
    report = GROWLED_WARNING.fullmatch(gap(row))
    if (not bare(row) or not report or not STOPS_AN_ATTACK.fullmatch(row.words(0))
            or not WARNS_AGAINST_ANOTHER_ATTACK.search(row.words())):
        return
    actor = NAMED_FIGHTER_LOOMS.search(sequence.text(pos - 1) or '')
    reply = sequence.row(pos + 2, scene, 1)
    if (not actor or not DISARMS_AND_PINS.search(sequence.text(pos - 2) or '') or not reply
            or not ACCEPTS_WITHOUT_FIGHT.fullmatch(reply.words()) or not NODS_AFTER_WARNING.search(reply.before)):
        return
    speaker = unique_owner(actor, sequence.names(scene))
    other = {owner for _, _, owner in sequence.subjects(pos - 2, scene)} - {speaker}
    if (speaker and len(other) <= 1 and compatible(sequence.roles[speaker], report['actor'])
            and (proof := sequence.proof(pos - 2, pos + 2, scene, {speaker, *other}))):
        yield assignments(speaker, row), proof, ()


def restates_the_terms_of_passage(sequence, pos, scene, row):
    if row.before.strip() or not NAMES_A_FAIR_TRADE.search(row.words(0)):
        return
    names = sequence.names(scene)
    speaker = unique_owner(HOLDS_CHIN_HIGH.fullmatch(gap(row)), names)
    offer, question, return_to_fleet, compliment = (
        sequence.row(pos + offset, scene, count) for offset,count in ((-2,1),(-1,1),(1,2),(2,1)))
    if (not speaker or not offer or not bare(question) or not return_to_fleet or not compliment
            or speaker != unique_owner(ANSWERS_NEGOTIATOR.fullmatch(offer.before), names)
            or speaker != unique_owner(SHRUGS_IN_RESPONSE.fullmatch(compliment.before), names)
            or not OFFER_OF_FREE_PASSAGE.search(offer.words()) or not QUESTIONS_PASSAGE_IN_RETURN.match(question.words())
            or not NEGOTIATOR_RETURNS_TO_FLEET.fullmatch(gap(return_to_fleet))
            or not NEGOTIATOR_DESCRIBES_FLEET.fullmatch(compliment.words())):
        return
    participants = {speaker, *addressed_owners('the Admiral', names)}
    if proof := sequence.proof(pos - 2, pos + 2, scene, participants):
        yield [(row.quotes[0], speaker)], proof, ()


def witnessed_continued_reported_turns(sequence):
    for pos, group in sequence.turns.items():
        scene = group[0]['scene']
        if row := sequence.row(pos, scene, 2):
            yield from challenges_an_opponent_to_stop_talking(sequence, pos, scene, row)
            yield from warns_after_disarming_an_opponent(sequence, pos, scene, row)
            yield from restates_the_terms_of_passage(sequence, pos, scene, row)


ASKS_WHAT_HAPPENED_HESITANTLY = re.compile(r'(?:…|\.{3})[ \t]*What\?', re.I)
RUMBLES_WHILE_BLINKING = re.compile(r'[ \t]*Rumbled the man, blinking\.[ \t]*', re.I)
ASKS_WHERE_THE_BOSS_IS = re.compile(r'I was just wondering if you knew where the boss was\.', re.I)
DENIES_TALKING_ABOUT_HIM = re.compile(r"I wasn[’\x27]t[—–]I wasn[’\x27]t talking about you!", re.I)
REFERS_TO_ONE_BOSS_LEFT = re.compile(r'But(?:…|\.{3})[ \t]+there[’\x27]s only one boss left(?:…|\.{3})', re.I)
EXPLAINS_THE_FIGHT = re.compile(r'My fight![ \t]+Against the [A-Z][\w’-]+!')
SCRATCHES_HEAD_AGAIN = re.compile(r'[ \t]*The big (?:guy|man) scratched his head again\.[ \t]*')
BELIEVES_THE_OTHER_FIGHTER = re.compile(r'I believe you\.', re.I)
CHOOSES_THE_LEFT_TUNNEL = re.compile(r"I[’\x27]m going left[,.!]$", re.I)
DIRECTS_OTHER_TO_THE_RIGHT = re.compile(r'You go right!', re.I)
OTHER_GOES_LEFT = re.compile(r'(?:She|He) marched off through the tunnel (?:she|he) chose\b')
BLINKS_AT_THE_DECISION = re.compile(rf'{NAMED_VOICE} blinked\.')
SUPPOSES_HE_IS_GOING_RIGHT = re.compile(r'Well\.[ \t]+(?:He|She) supposed (?:he|she) was going right\.')
DISMISSES_THE_CHARGE = re.compile(r'(?:…|\.{3})[ \t]*Sure\?', re.I)
CROSSES_ARMS_AND_SCOFFS = re.compile(r'(?:She|He) was very red as (?:she|he) crossed (?:her|his) arms\.[ \t]*')
SCOFFS = re.compile(r'Hmph!', re.I)
EXCUSES_HERSELF = re.compile(r"Now, if you[’\x27]ll excuse me[,.!]", re.I)
LOOKS_AFTER_THE_DEPARTING_PERSON = re.compile(
    rf'{NAMED_VOICE} could see (?:her|his) dot go still on the mini-map\.')
HESITANT_FAREWELL = re.compile(r'(?:…|\.{3})[ \t]*Bye\?', re.I)
LEFT_THE_DUNGEON = re.compile(r"(?:She|He)[’\x27]d just run all the way out of the dungeon\.")
CHECKS_IF_ALL_RIGHT = re.compile(r'Are you (?:all right|alright)\?', re.I)
SAYS_IT_WINCING = re.compile(rf'[ \t]*said {NAMED_VOICE}, wincing\.[ \t]*')
REQUESTS_COUNT_WITH_EYES_CLOSED = re.compile(
    r'Turn around, close your eyes, and count to ten[.!]', re.I)
FINISHES_COUNTING = re.compile(
    r'\b(?:He|She) finished counting and opened (?:his|her) eyes\.$')
CLAPS_FIGHTER_ON_BACK = re.compile(
    rf"[ \t]*said {NAMED_VOICE}, the burly Faction leader (?:he|she)[’\x27]d met earlier\.[ \t]+"
    r"(?:He|She) was grinning ear to ear as (?:he|she) clapped (?:his|her) hand on (?:his|her) back\.[ \t]*")
CONGRATULATES_VICTOR = re.compile(r'You actually went and did it!', re.I)


def asks_the_other_fighter_about_the_boss(sequence, position, scene, row):
    if (not bare(row) or not ASKS_WHAT_HAPPENED_HESITANTLY.fullmatch(row.words(0))
            or not RUMBLES_WHILE_BLINKING.fullmatch(gap(row)) or not ASKS_WHERE_THE_BOSS_IS.fullmatch(row.words())):
        return
    denial, explanation, reaction, reason, belief, direction = (
        sequence.row(position + offset, scene, count)
        for offset,count in ((-1,2),(3,1),(8,1),(9,1),(10,2),(13,2)))
    if (not denial or not explanation or not bare(reaction) or not bare(reason) or not belief or not direction
            or not DENIES_TALKING_ABOUT_HIM.fullmatch(denial.words(0))
            or not REFERS_TO_ONE_BOSS_LEFT.fullmatch(explanation.words())
            or not ASKS_WHAT_HAPPENED_HESITANTLY.fullmatch(reaction.words())
            or not EXPLAINS_THE_FIGHT.fullmatch(reason.words())
            or not SCRATCHES_HEAD_AGAIN.fullmatch(gap(belief)) or not BELIEVES_THE_OTHER_FIGHTER.fullmatch(belief.words())
            or not CHOOSES_THE_LEFT_TUNNEL.fullmatch(direction.words(0))
            or not DIRECTS_OTHER_TO_THE_RIGHT.match(direction.words())):
        return
    if position + 22 >= len(sequence.blocks):
        return
    divider = sequence.blocks[position + 19]
    following = sequence.blocks[position + 20:position + 23]
    arrival_scene = sequence.scenes[following[0].id]
    blink = BLINKS_AT_THE_DECISION.fullmatch(sequence.text(position + 21) or '')
    speaker = unique_owner(blink, sequence.names(arrival_scene))
    if (not speaker or sequence.text(position + 19) != '***' or arrival_scene == scene
            or any(sequence.scenes[block.id] != arrival_scene for block in following)
            or not ASKS_WHAT_HAPPENED_HESITANTLY.fullmatch(sequence.text(position + 20) or '')
            or not SUPPOSES_HE_IS_GOING_RIGHT.fullmatch(sequence.text(position + 22) or '')
            or not OTHER_GOES_LEFT.match(sequence.text(position + 18) or '')):
        return
    if (lead := sequence.proof(position - 1, position + 18, scene, {speaker})) and (
            resumed := _uninterrupted_proof(following, sequence.manual)):
        proof = verified_parts([divider])
        yield assignments(speaker, row, reaction), [*lead, *proof, *resumed], ()


def replies_when_the_other_person_excuses_herself(sequence, position, scene, row):
    if not bare(row) or not DISMISSES_THE_CHARGE.fullmatch(row.words()):
        return
    scoff = sequence.row(position - 1, scene, 1)
    departure = sequence.row(position + 1, scene, 1)
    if (not scoff or not departure or not CROSSES_ARMS_AND_SCOFFS.fullmatch(scoff.before)
            or not SCOFFS.fullmatch(scoff.words()) or not EXCUSES_HERSELF.fullmatch(departure.words())):
        return
    observer = LOOKS_AFTER_THE_DEPARTING_PERSON.search(sequence.text(position + 3) or '')
    speaker = unique_owner(observer, sequence.names(scene))
    if speaker and (proof := sequence.proof(position - 1, position + 3, scene, {speaker}, narrated_transitions=True)):
        yield assignments(speaker, row), proof, ()


def bids_farewell_after_the_other_person_runs_off(sequence, position, scene, row):
    if not bare(row) or not HESITANT_FAREWELL.fullmatch(row.words()):
        return
    check = sequence.row(position - 18, scene, 2)
    request = sequence.row(position - 9, scene, 1)
    if (not check or not request or not CHECKS_IF_ALL_RIGHT.fullmatch(check.words())
            or not REQUESTS_COUNT_WITH_EYES_CLOSED.fullmatch(request.words())
            or sequence.text(position - 8) != 'He did.'
            or not FINISHES_COUNTING.search(sequence.text(position - 7) or '')
            or not LEFT_THE_DUNGEON.fullmatch(sequence.text(position - 1) or '')):
        return
    speaker = unique_owner(SAYS_IT_WINCING.fullmatch(gap(check)), sequence.names(scene))
    first = check.quotes[0]
    if (speaker and first.get('basis') == 'explicit_reporting_clause' and sequence.speaker(first) == speaker
            and (proof := sequence.proof(position - 18, position, scene, {speaker}, narrated_transitions=True))):
        yield assignments(speaker, row), proof, ()


def congratulates_after_clapping_someones_back(sequence, position, scene, row):
    if not bare(row) or not CONGRATULATES_VICTOR.fullmatch(row.words()):
        return
    speaker = unique_owner(CLAPS_FIGHTER_ON_BACK.fullmatch(gap(row)), sequence.names(scene))
    first = row.quotes[0]
    if (speaker and first.get('basis') == 'explicit_reporting_clause' and sequence.speaker(first) == speaker
            and (proof := sequence.proof(position, position, scene, {speaker}))):
        yield [(row.quotes[1], speaker)], proof, ()


def witnessed_encounter_dialogue(sequence):
    for position, group in sequence.turns.items():
        scene = group[0]['scene']
        if row := sequence.row(position, scene, 1):
            yield from replies_when_the_other_person_excuses_herself(sequence, position, scene, row)
            yield from bids_farewell_after_the_other_person_runs_off(sequence, position, scene, row)
        elif row := sequence.row(position, scene, 2):
            yield from asks_the_other_fighter_about_the_boss(sequence, position, scene, row)
            yield from congratulates_after_clapping_someones_back(sequence, position, scene, row)



TURNS_ON_BACKPEDALING_PERSON = re.compile(
    rf'(?:He|She) turned on (?P<name>{REPORT_NAME}), who was (?:quickly )?backpedaling\.[ \t]*')
REPEATS_DENIAL = re.compile(r'no, no, no[,.!]', re.I)
DENIES_ACCUSATION = re.compile(
    r"(?:it(?:[’\x27]s| is) not like that|that(?:[’\x27]s| is) not true)[.!]", re.I)
ACCUSES_OF_LYING = re.compile(r"\b(?:he|she)(?:[’\x27]s| is) lying[.!]", re.I)
REFUSES_AGE_ASSUMPTION = re.compile(r"(?:I[’\x27]m|I am) (?:[a-z]+|\d+)[,!]", re.I)

REQUESTS_COMPANY = re.compile(r'Then come with me[.!]', re.I)
UNCERTAIN_REPLY = re.compile(r'What\?', re.I)
SPECIFIES_DESTINATION = re.compile(r'(?:Into|Inside) the [a-z]+[.!]', re.I)
SWALLOWS_AND_LAUGHS = re.compile(
    rf'In the silence that followed, (?:you could hear )?(?P<name>{REPORT_NAME}) swallow(?:ed)?\.[ \t]+'
    r'(?:He|She) choked out a laugh\.[ \t]*')
DISBELIEVES_PROPOSAL = re.compile(r"You(?:[’\x27]re| are) joking[.!]", re.I)
CHALLENGES_TO_BACK_UP_CLAIM = re.compile(r'\bput your money where your mouth is[.!]$', re.I)

CROWD_EXPECTS_A_LEADER = re.compile(
    r'\bthey (?:kept looking|looked) at (?:him|her) expectantly\.[ \t]+'
    r'Like they expected (?:him|her) to lead them\.[ \t]+(?:He|She) sighed\.$', re.I)
DISCLAIMS_LEADERSHIP = re.compile(r"I don[’\x27]t want to lead you(?: people)?[.!]", re.I)
CROWD_STARES = re.compile(r'They stared at (?:him|her) like (?:he|she) was speaking an alien language\.')
CONTINUES_ADDRESS = re.compile(r'[ \t]*(?:he|she) continued,[ \t]*')
NODS_TOWARD_FORMER_LEADER = re.compile(
    rf'[ \t]*(?:he|she) nodded at (?P<name>{REPORT_NAME}) and (?:his|her) (?:bunch|group),[ \t]*')
PERMITS_COMPANY = re.compile(r'\byou can (?:tag along|come) with me\b', re.I)
DELEGATES_SELECTION = re.compile(r'you can select a new leader amongst yourselves[,.!]', re.I)
APPOINTS_NEW_LEADER = re.compile(
    rf'[ \t]*(?:he|she) said, waving absently\.[ \t]+'
    rf'It was quickly decided (?P<leader>{REPORT_NAME}) would be the new leader\.[ \t]+'
    rf'(?P<name>{REPORT_NAME}) (?:suspected|figured) because (?:he|she) seemed the opposite of (?P<former>{REPORT_NAME})\.')


def replies_to_being_accused(sequence, pos, scene, row):
    named = TURNS_ON_BACKPEDALING_PERSON.fullmatch(row.before)
    if (not named or row.after.strip() or not REPORT.fullmatch(gap(row))
            or not REPEATS_DENIAL.fullmatch(row.words(0)) or not DENIES_ACCUSATION.match(row.words(1))):
        return
    accusation = sequence.row(pos - 2, scene, 3)
    challenger = explicit_owner(sequence.row(pos - 1, scene, 2))
    correction = sequence.row(pos + 1, scene, 1)
    accuser = explicit_owner(correction)
    respondent = person(sequence, scene, named)
    if (not respondent or not challenger or not accuser or len({respondent, challenger, accuser}) != 3
            or not accusation or not ACCUSES_OF_LYING.fullmatch(accusation.words(0))
            or accusation.quotes[1]['speaker'] != accuser or not REFUSES_AGE_ASSUMPTION.match(correction.words())):
        return
    if proof := sequence.proof(pos - 1, pos + 1, scene, {respondent, challenger, accuser}):
        yield [(row.quotes[1], respondent)], proof, ()


def specifies_where_the_companion_should_go(sequence, pos, scene, row):
    if not bare(row) or not SPECIFIES_DESTINATION.fullmatch(row.words()):
        return
    invitation, confusion, disbelief, terms = (
        sequence.row(pos + offset, scene, count) for offset, count in ((-2, 1), (-1, 1), (1, 1), (2, 2)))
    speaker = explicit_owner(terms)
    respondent = person(sequence, scene, SWALLOWS_AND_LAUGHS.fullmatch(disbelief.before)) if disbelief else None
    if (not speaker or not respondent or speaker == respondent or not bare(invitation) or not bare(confusion)
            or disbelief.after.strip() or not REQUESTS_COMPANY.fullmatch(invitation.words())
            or not UNCERTAIN_REPLY.fullmatch(confusion.words())
            or not DISBELIEVES_PROPOSAL.fullmatch(disbelief.words())
            or not CHALLENGES_TO_BACK_UP_CLAIM.search(terms.words())):
        return
    if proof := sequence.proof(pos - 2, pos + 2, scene, {speaker, respondent}):
        yield assignments(speaker, row), proof, ()


def declines_leading_the_crowd(sequence, pos, scene, row):
    if (not bare(row) or not REPORT.fullmatch(gap(row)) or not DISCLAIMS_LEADERSHIP.match(row.words(1))
            or not CROWD_EXPECTS_A_LEADER.search(sequence.text(pos - 1) or '')):
        return
    continuation = sequence.row(pos + 2, scene, 3)
    appointment = sequence.row(pos + 4, scene, 1)
    if (not bare(continuation) or not appointment or appointment.before.strip()
            or not CROWD_STARES.fullmatch(sequence.text(pos + 1) or '')
            or not CONTINUES_ADDRESS.fullmatch(gap(continuation))
            or not PERMITS_COMPANY.search(continuation.words(2))
            or not DELEGATES_SELECTION.fullmatch(appointment.words())):
        return
    first, second = continuation.parts[1:]
    nod = NODS_TOWARD_FORMER_LEADER.fullmatch(continuation.text[first['end']:second['start']])
    named = APPOINTS_NEW_LEADER.fullmatch(appointment.after)
    if not nod or not named or normalize_name(named['former']) != normalize_name(nod['name']):
        return
    speaker = person(sequence, scene, named)
    roles = sequence.names(scene)
    leader = addressed_owners(named['leader'], roles)
    former = addressed_owners(named['former'], roles)
    if (speaker and len(leader) == len(former) == 1 and len({speaker, *leader, *former}) == 3
            and (proof := sequence.proof(pos - 1, pos + 4, scene, {speaker, *leader, *former}))):
        yield [(row.quotes[1], speaker), (continuation.quotes[0], speaker)], proof, ()


def witnessed_confrontation_with_onlookers(sequence):
    for pos, group in sequence.turns.items():
        scene = group[0]['scene']
        if row := sequence.row(pos, scene, 2):
            yield from replies_to_being_accused(sequence, pos, scene, row)
            yield from declines_leading_the_crowd(sequence, pos, scene, row)
        elif row := sequence.row(pos, scene, 1):
            yield from specifies_where_the_companion_should_go(sequence, pos, scene, row)



MOCKS_GENEROSITY = re.compile(r'How generous[,.!]', re.I)
AGREES_BEFORE_DEMAND = re.compile(r"Isn[’\x27]t it\?", re.I)
DEMANDS_A_PERSON = re.compile(r'\bI want that one[.!]$', re.I)
POINTS_AT_TARGET = re.compile(rf'[ \t]*(?:He|She) pointed (?:straight )?at (?P<name>{REPORT_NAME})\.')
MAKES_ULTIMATUM = re.compile(r'\b(?:a |three[- ]day )?grace period\b', re.I)
ENJOYS_RESISTANCE = re.compile(r'\bmore fun when they have some fight\b', re.I)

OFFERS_TO_GO_ALONG = re.compile(r"I[’\x27]ll go with you[,.!]", re.I)
REFUSES_ON_DANGER = re.compile(r'Too dangerous[.!]', re.I)
QUESTIONS_RELATIVE_DANGER = re.compile(r"this is too dangerous, but (?:an? )?[^?]+isn[’\x27]t\?", re.I)
SIGHS_IN_RESPONSE = re.compile(rf'(?P<name>{REPORT_NAME}) sighed\.[ \t]*')
SAYS_THEY_ARE_BOTH_NEEDED = re.compile(r"\bwe[’\x27]re the two strongest here\b", re.I)

EXPRESSES_CONCERN = re.compile(r'\bI worry about you[,.!]$', re.I)
WORRIED_ABOUT_SAFETY = re.compile(r'\bwant you to be safe[.!]$', re.I)
WORRY_AND_FIDGET = re.compile(
    rf'[ \t]*mumbled (?P<name>{REPORT_NAME})\.[ \t]+(?:He|She) sensed (?:she|he) was about to get [^.!?]+\.'
    r'[ \t]+(?:She|He) had this tell[—–][^.!?]*fidgeting,[^.!?]+\.[ \t]*')
URGES_COMPANION_TO_STAY = re.compile(r'[ \t]*(?:she|he) urged (?:him|her)\.[ \t]*')
REFUSES_TO_LET_THE_OTHER_GO = re.compile(r"Don[’\x27]t go[,.!]", re.I)
ASKS_TO_STAY_TOGETHER = re.compile(r'\bstay with me\b', re.I)
OPPONENT_MUST_LEAVE = re.compile(r'\bI have to go[.!]$', re.I)
INSTRUCTIONS_IF_LATE = re.compile(r"If I[’\x27]m not back after (?:[a-z]+|\d+) hours[,.]", re.I)
ACCEPTS_WITH_ARMS_CROSSED = re.compile(r'[ \t]*(?:she|he) said, crossing (?:her|his) arms\.')
BRIEF_AGREEMENT = re.compile(r'Fine[,.!]', re.I)

COMMENTS_ON_ISOLATION = re.compile(r"And you[’\x27]re alone\.[ \t]+All alone!", re.I)
ACKNOWLEDGES_OUTLOUD = re.compile(r"That[’\x27]s right[,.!]", re.I)
NODS_TO_CONFIRM = re.compile(rf'(?P<name>{REPORT_NAME}) nodded\.')
LAUGHING_AT_ISOLATION = re.compile(
    rf'Then (?P<name>(?:the )?{REPORT_NAME}) started to giggle,[^.!?]+\.[ \t]+'
    r'Giggles turned to laughter,[^.!?]+\.[ \t]*')


def reiterates_a_threat_after_sarcastic_thanks(sequence, pos, scene, row):
    if row.before.strip() or not AGREES_BEFORE_DEMAND.match(row.words()) or not DEMANDS_A_PERSON.search(row.words()):
        return
    threat, thanks, outcry, reply = (
        sequence.row(pos + offset, scene, count) for offset, count in ((-2, 2), (-1, 1), (1, 1), (2, 2)))
    threatener, addressee, target = explicit_owner(threat), explicit_owner(thanks), explicit_owner(outcry)
    if (not threatener or not addressee or not target or len({threatener, addressee, target}) != 3
            or explicit_owner(reply) != threatener
            or not MAKES_ULTIMATUM.search(threat.words()) or not MOCKS_GENEROSITY.fullmatch(thanks.words())
            or not ENJOYS_RESISTANCE.search(reply.words()) or not outcry.words().endswith('!')
            or person(sequence, scene, POINTS_AT_TARGET.fullmatch(row.after)) != target):
        return
    if proof := sequence.proof(pos - 2, pos + 2, scene, {threatener, addressee, target}):
        yield assignments(threatener, row), proof, ()


def declines_an_offer_of_company(sequence, pos, scene, row):
    if (not bare(row) or not REPORT.fullmatch(gap(row)) or row.words(0).casefold() not in {'no,', 'no.'}
            or not REFUSES_ON_DANGER.fullmatch(row.words(1))):
        return
    offer = sequence.row(pos - 1, scene, 1)
    objection = sequence.row(pos + 1, scene, 1)
    explanation = sequence.row(pos + 2, scene, 1)
    companion = explicit_owner(offer)
    if (not companion or not bare(objection) or not explanation or explanation.after.strip()
            or not OFFERS_TO_GO_ALONG.fullmatch(offer.words()) or not QUESTIONS_RELATIVE_DANGER.fullmatch(objection.words())
            or not SAYS_THEY_ARE_BOTH_NEEDED.search(explanation.words())):
        return
    speaker = person(sequence, scene, SIGHS_IN_RESPONSE.fullmatch(explanation.before))
    if (speaker and speaker != companion and (proof := sequence.proof(pos - 1, pos + 2, scene, {speaker, companion}))):
        yield [(row.quotes[0], speaker)], proof, ()


def worried_companion_continues_the_appeal(sequence, pos, scene, row):
    if (not bare(row) or not EXPRESSES_CONCERN.search(row.words(0)) or not WORRIED_ABOUT_SAFETY.search(row.words(1))):
        return
    companion = person(sequence, scene, WORRY_AND_FIDGET.fullmatch(gap(row)))
    earlier = sequence.row(pos - 3, scene, 1)
    listener = person(sequence, scene, SIGHS_IN_RESPONSE.fullmatch(earlier.before)) if earlier else None
    if not companion or not listener or companion == listener or not SAYS_THEY_ARE_BOTH_NEEDED.search(earlier.words()):
        return
    if proof := sequence.proof(pos - 3, pos, scene, {companion, listener}):
        yield [(row.quotes[1], companion)], proof, ()
    plea, refusal = (sequence.row(pos + offset, scene, 2) for offset in (2, 3))
    if (not bare(plea) or not bare(refusal) or not URGES_COMPANION_TO_STAY.fullmatch(gap(plea))
            or not REFUSES_TO_LET_THE_OTHER_GO.fullmatch(plea.words(0)) or not ASKS_TO_STAY_TOGETHER.match(plea.words(1))
            or not REPORT.fullmatch(gap(refusal)) or not OPPONENT_MUST_LEAVE.search(refusal.words(1))):
        return
    if proof := sequence.proof(pos - 3, pos + 3, scene, {companion, listener}):
        yield [(plea.quotes[0], companion)], proof, ()
    instructions = sequence.row(pos + 8, scene, 2)
    acceptance = sequence.row(pos + 9, scene, 1)
    if (not instructions or not acceptance or acceptance.before.strip()
            or not INSTRUCTIONS_IF_LATE.fullmatch(instructions.words(0)) or not REPORT.fullmatch(gap(instructions))
            or not BRIEF_AGREEMENT.fullmatch(acceptance.words()) or not ACCEPTS_WITH_ARMS_CROSSED.fullmatch(acceptance.after)):
        return
    if proof := sequence.proof(pos - 3, pos + 9, scene, {companion, listener}):
        yield assignments(companion, acceptance), proof, ()


def laughs_at_the_lone_challenger(sequence, pos, scene, row):
    if not bare(row) or not COMMENTS_ON_ISOLATION.fullmatch(row.words()):
        return
    answer, laugh = (sequence.row(pos + offset, scene, 1) for offset in (-1, 2))
    addressee = explicit_owner(answer)
    if (not addressee or not laugh or laugh.after.strip() or not ACKNOWLEDGES_OUTLOUD.fullmatch(answer.words())
            or person(sequence, scene, NODS_TO_CONFIRM.fullmatch(sequence.text(pos + 1) or '')) != addressee):
        return
    speaker = person(sequence, scene, LAUGHING_AT_ISOLATION.fullmatch(laugh.before))
    if (speaker and speaker != addressee and (proof := sequence.proof(pos - 1, pos + 2, scene, {speaker, addressee}))):
        yield assignments(speaker, row), proof, ()


def witnessed_threats_and_safety_appeals(sequence):
    for pos, group in sequence.turns.items():
        scene = group[0]['scene']
        if row := sequence.row(pos, scene, 2):
            yield from declines_an_offer_of_company(sequence, pos, scene, row)
            yield from worried_companion_continues_the_appeal(sequence, pos, scene, row)
        elif row := sequence.row(pos, scene, 1):
            yield from reiterates_a_threat_after_sarcastic_thanks(sequence, pos, scene, row)
            yield from laughs_at_the_lone_challenger(sequence, pos, scene, row)



FLARES_NOSTRILS_AT_THREAT = re.compile(rf"(?P<name>{REPORT_NAME})[’\x27]s nostrils flared\.[ \t]*")
WARNS_AGAINST_COMING_ALONE = re.compile(r'It was not wise to come here alone\b', re.I)
CLAIMS_FACTION_LACKS_STRENGTH = re.compile(r"\bWithout you, your Faction is nothing", re.I)
RECOILS_AT_THE_THREAT = re.compile(rf"(?P<name>{REPORT_NAME}) didn[’\x27]t like how (?:he|she) said that last word\.")
ACCUSES_OF_ARMING_RIVAL = re.compile(r'You were the one who gave [^?]{6,110} that suit of armor, weren[’\x27]t you\?', re.I)
ACCUSED_GUEST_CHUCKLES = re.compile(rf'(?P<name>{REPORT_NAME}) blinked, then chuckled\.[ \t]*')
GUEST_RESPONDS_TO_ACCUSATION = re.compile(r'\bthat[’\x27]s quite an accusation\.', re.I)
RECOGNIZES_HOST = re.compile(rf"You must be (?P<name>{REPORT_NAME})![ \t]+It[’\x27]s an honor\.")
RECOGNIZES_GUEST = re.compile(r"I[’\x27]ve heard a lot about you\.", re.I)


def finishes_warning_the_faction_leader(sequence, pos, scene, row):
    if row.after.strip() or not WARNS_AGAINST_COMING_ALONE.match(row.words()):
        return
    speaker = person(sequence, scene, FLARES_NOSTRILS_AT_THREAT.fullmatch(row.before))
    earlier = sequence.row(pos - 8, scene, 2)
    review = sequence.row(pos - 1, scene, 1)
    recoil = person(sequence, scene, RECOILS_AT_THE_THREAT.match(sequence.text(pos - 2) or ''))
    if (speaker and speaker == explicit_owner(earlier) and recoil and speaker != recoil and bare(review)
            and CLAIMS_FACTION_LACKS_STRENGTH.search(review.words())
            and (proof := sequence.proof(pos - 2, pos, scene, {speaker, recoil}))):
        yield assignments(speaker, row), proof, ()


def answers_the_host_after_an_accusation(sequence, pos, scene, row):
    if row.after.strip() or not GUEST_RESPONDS_TO_ACCUSATION.search(row.words()):
        return
    guest = person(sequence, scene, ACCUSED_GUEST_CHUCKLES.fullmatch(row.before))
    arrival, introduction, welcome, accusation = (
        sequence.row(pos + offset, scene, count) for offset, count in ((-4, 2), (-3, 2), (-2, 1), (-1, 1)))
    host = explicit_owner(introduction)
    if (not guest or not host or guest == host or explicit_owner(arrival) != guest
            or not bare(welcome) or not bare(accusation) or not RECOGNIZES_GUEST.fullmatch(introduction.words(1))
            or not ACCUSES_OF_ARMING_RIVAL.fullmatch(accusation.words())
            or not (receiver := RECOGNIZES_HOST.fullmatch(welcome.words()))):
        return
    looks_up = addressed_owners(receiver['name'], sequence.names(scene))
    if not looks_up:
        first, _, surname = receiver['name'].partition(' ')
        if surname and re.search(rf'\b(?:Mr|Ms|Miss|Sir|Lady)\.?[ \t]+{re.escape(surname)}\?', row.words()):
            looks_up = addressed_owners(first, sequence.names(scene))
    if looks_up == {host} and (proof := sequence.proof(pos - 4, pos, scene, {guest, host})):
        yield assignments(guest, welcome, row), proof, ()


def witnessed_named_confrontation_continuations(sequence):
    for pos, group in sequence.turns.items():
        scene = group[0]['scene']
        if row := sequence.row(pos, scene, 1):
            yield from finishes_warning_the_faction_leader(sequence, pos, scene, row)
            yield from answers_the_host_after_an_accusation(sequence, pos, scene, row)


INTERRUPTED_DENIAL = re.compile(
    r"(?:it(?:['’]s| is) not what it looks like|I (?:didn['’]t|wasn['’]t|was only)[^.!?]{0,75})[—–]", re.I)
ACCUSED_REACTION = re.compile(
    rf"(?P<name>{REPORT_NAME}) (?:wasn['’]t sure whether to laugh or cry|blinked|flinched|blushed|hesitated)\.[ \t]*")
RESUMED_QUESTION = re.compile(r'(?:then )?(?:what|why)\b[^.!?]{3,100}\?', re.I)
OBJECT_PROD = re.compile(
    r'The (?P<object>[a-z-]+) (?:prodded|poked|jabbed) (?P<target>him|her) '
    r'(?:in|on) the [a-z-]+(?:, making (?:him|her) turn (?:his|her) face)?\.[ \t]*')
QUESTIONER_TAG = re.compile(r'[ \t]*(?P<actor>he|she) (?:snarled|demanded|asked)\.[ \t]*', re.I)
CONTINUING_VOICE_DETAIL = re.compile(
    r'(?P<actor>He|She) spoke with an? (?:[\w-]+ ){0,5}accent'
    r'(?:, which [^.!?;]{1,90})?\.[ \t]*')
EXPLANATION_TAG = re.compile(
    r'[ \t]*(?P<actor>he|she) (?:said|replied|answered)(?:, (?:a little )?[a-z-]+)?\.[ \t]*', re.I)


def witnessed_interrupted_questions(sequence):
    """A continuing physical challenge grounds a question after a cut-off denial."""
    for pos, group in sequence.turns.items():
        scene = group[0]['scene']
        question = sequence.row(pos, scene, 1)
        denial = sequence.row(pos - 1, scene, 1)
        challenge = sequence.row(pos - 3, scene, 2)
        answer = sequence.row(pos + 2, scene, 2)
        speaker = explicit_owner(challenge)
        if (not speaker or not bare(question) or not RESUMED_QUESTION.fullmatch(question.words())
                or not denial or denial.after.strip() or not INTERRUPTED_DENIAL.fullmatch(denial.words())
                or not answer or answer.before.strip() or answer.after.strip()
                or not re.search(r'\bI\b', answer.words(1))):
            continue
        accused = person(sequence, scene, ACCUSED_REACTION.fullmatch(denial.before))
        challenge_tag = QUESTIONER_TAG.fullmatch(gap(challenge))
        voice = CONTINUING_VOICE_DETAIL.fullmatch(sequence.text(pos - 2) or '')
        answer_tag = EXPLANATION_TAG.fullmatch(gap(answer))
        prod = OBJECT_PROD.fullmatch(sequence.text(pos + 1) or '')
        witness = challenge.quotes[0].get('attribution_witness', {}).get('parts', ())
        # Reuse the checked source introduction, not model ownership or mere
        # alternation. Its held object must be the one still pressing the reply.
        intro = sequence.text(pos - 4)
        if (not accused or accused == speaker or not challenge_tag or not voice or not answer_tag or not prod or not intro
                or voice['actor'].casefold() != challenge_tag['actor'].casefold()
                or challenge_tag['actor'].casefold() == answer_tag['actor'].casefold()
                or prod['target'] != ('him' if answer_tag['actor'].casefold() == 'he' else 'her')
                or not any(p['block'] == sequence.blocks[pos - 4].id for p in witness)
                or not re.search(rf'\b{re.escape(prod["object"])}\b', intro)
                or not (proof := sequence.proof(pos - 4, pos + 2, scene, {speaker, accused}))):
            continue
        yield question.quotes[0], speaker, proof
