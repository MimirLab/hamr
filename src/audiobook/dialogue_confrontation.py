"""Follow a witnessed confrontation between two speakers."""

from collections import defaultdict
import re

from .cast_sequence import assignments, bare
from .core import digest
from .dialogue_actions import NAMED_VOICE, REPORT_NAME
from .dialogue_context import addressed_owners, compatible, protected_ownership
from .dialogue_identity import normalize_name
from .dialogue_reactions import gap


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
