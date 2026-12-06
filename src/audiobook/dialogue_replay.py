"""Source evidence for a scene repeated in memory or through another viewpoint."""
from collections import defaultdict
from difflib import SequenceMatcher
from itertools import pairwise
import re

from .cast_sequence import assignments
from .core import digest
from .dialogue_actions import REPORT_NAME
from .dialogue_callbacks import attested_continuation, own_report, source_parts, spoken
from .dialogue_context import named_roles, narration_index, protected_ownership
from .dialogue_explanations import _uninterrupted_proof
from .dialogue_identity import normalize_name
from .dialogue_reactions import gap
from .dialogue_visits import narrative


MEMORY_AGAIN = re.compile(
    r'\b(?:the same (?:vision|memory|dream|scene|one)(?:,[ \t]+|[ \t]+)(?:repeated|again|'
    r'(?:played out|unfolded|returned) again)|(?:relived|revisited|saw) the same (?:vision|memory|dream|scene))\b',re.I)
WORD = re.compile(r"[^\W_]+(?:['’][^\W_]+)?")
START_SIGNAL = re.compile(r'(?:begin|start|go)[!]',re.I)
CHECK_READY = re.compile(
    r'(?:(?:everyone|fighters|contestants|competitors|runners|players)[, ]+|are (?:you|both of you) )?ready\?',re.I)
CALLED_OUT = re.compile(r'\b(?P<subject>he|she) (?:called out|called|shouted|announced)[ \t]*[—–:-][ \t]*$',re.I)
FOCAL_THOUGHT = re.compile(r'[ \t]+(?:thought|wondered|realized|felt|could tell)\b',re.I)
BEGINS_ACTION = re.compile(r'[ \t]+(?:activated|raised|charged|dashed|ran|lunged|moved|stepped|fired|struck)\b',re.I)


def _words(line):
    return tuple(WORD.findall(line.casefold().replace('’',"'")))


def repeated_memories(scenes, reports, bindings, roles, order):
    """Unify scoped descriptions when narration explicitly confirms a rerun."""
    from .character_review import descriptor_multiplicity

    originals = defaultdict(list)
    for _,text,quotes,locations in scenes:
        scene = quotes[0]['fragment']['scene']
        prose = narrative(text,quotes,0,len(text))
        for first,last in pairwise(quotes):
            report = own_report(first,reports)
            if not report or not attested_continuation(first,last,report,text,locations,order):
                continue
            form = normalize_name(report['actor'])
            role = bindings.get((form,scene))
            if not form.startswith('the ') or roles.get(role,{}).get('scope_scene')!=scene:
                continue
            if last['fragment'].get('speaker') not in (None,role):
                continue
            opening,continuation = (_words(spoken(text,row)) for row in (first,last))
            if len(opening)<5 or len(continuation)<16 or descriptor_multiplicity((form,)).search(prose):
                continue
            evidence = source_parts(text,locations,(first['start'],last['end']))
            blocks = {block.id:block for block,_,_ in locations}
            if any(protected_ownership(blocks[part['block']],part) for part in evidence):
                continue
            earlier = [item for item in originals[form,opening]
                       if 0<scene-item[0]<=3 and item[1][:5]==continuation[:5] and item[1][-5:]==continuation[-5:]
                       and SequenceMatcher(None,item[1],continuation,autojunk=False).ratio()>=0.8]
            if len(earlier)==1:
                old_scene,_,old_evidence,old_order = earlier[0]
                cue = list(MEMORY_AGAIN.finditer(prose,0,first['start']))
                if len(cue)==1:
                    introduction = source_parts(text,locations,cue[0].span())
                    if (len(introduction)==1 and first['start']-cue[0].end()<=1600
                            and order[introduction[0]['block']]>old_order
                            and not protected_ownership(blocks[introduction[0]['block']],introduction[0])):
                        yield form,old_scene,scene,[*old_evidence,*introduction,*evidence],(first['fragment'],last['fragment'])
            originals[form,opening].append((scene,continuation,evidence,order[evidence[-1]['block']]))


def retold_start_signals(fragments, blocks, order, scenes, roles):
    """Identify the caller when a change of viewpoint retells an event's start."""
    from .dialogue_analysis import visible_source
    from .dialogue_explanations import _body_source, _source_paragraph

    by_scene = defaultdict(list)
    for fragment in fragments:
        by_scene[fragment['scene']].append(fragment)

    for earlier,later in pairwise(sorted(by_scene)):
        before,after = by_scene[earlier],by_scene[later]
        if later!=earlier+1 or len(before)<2:
            continue
        readiness,origin = before[-2:]
        target = after[0]
        if any(len(row['parts'])!=1 or row.get('missing_opening') or row.get('mixed_delimiters')
               for row in (readiness,origin,target)):
            continue
        ready,start,repeated = (_source_paragraph((row,),row['scene'],blocks,order,None)
                                for row in (readiness,origin,target))
        if (not all((ready,start,repeated)) or not CHECK_READY.fullmatch(ready.words())
                or not START_SIGNAL.fullmatch(start.words()) or start.words().casefold()!=repeated.words().casefold()
                or any(row.before.strip() or row.after.strip() for row in (ready,start,repeated))):
            continue
        a,b,c = (order[row.block.id] for row in (ready,start,repeated))
        if b!=a+2 or not 4<=c-b<=18 or c+1>=len(blocks) or a==0:
            continue
        boundary = blocks[b+1]
        if scenes.get(boundary.id) in (earlier,later) and boundary.source.strip() not in ('***','* * *','§'):
            continue
        named = named_roles(roles,earlier)
        call,acknowledgment,viewpoint,action = (_body_source(blocks[index],None) for index in (a-1,a+1,b+2,c+1))
        if not all((call,acknowledgment,viewpoint,action)) or not (report:=CALLED_OUT.search(call)):
            continue
        callers = {owner for _,end,owner in narration_index(call,(),named) if end<report.start()}
        fighters = {owner for _,_,owner in narration_index(acknowledgment,(),named)}
        if len(callers)!=1 or len(fighters)!=2 or not callers.isdisjoint(fighters):
            continue
        caller, = callers
        if origin['speaker'] not in (None,caller) or readiness['speaker'] not in (None,caller):
            continue
        later_names = named_roles(roles,later)
        focal = {owner for _,end,owner in narration_index(viewpoint,(),later_names)
                 if owner in fighters and FOCAL_THOUGHT.match(viewpoint,end)}
        active = {owner for _,end,owner in narration_index(action,(),later_names) if BEGINS_ACTION.match(action,end)}
        if len(focal)!=1 or focal!=active:
            continue
        if any(re.search(r'\b(?:second (?:round|match|race)|next (?:round|match|race)|rematch|restarted)\b',
                         visible_source(block),re.I) for block in blocks[b+2:c]):
            continue
        evidence = []
        for index in (a-1,a,a+1,b,b+2,c,c+1):
            block = blocks[index]
            text = _body_source(block,None)
            if not text:
                break
            evidence.append({'block':block.id,'start':0,'end':len(text),'visible_sha256':digest(text.encode())})
        else:
            yield target,caller,evidence


VISION_IDENTIFIES_FIGHTER = re.compile(
    r'\bIn the (?:vision|memory|dream), (?P<label>the (?:man|woman|fighter)) sat\b')
VISION_FIGHTER_REPORT = re.compile(r'[ \t]*said (?P<label>the (?:man|woman|fighter))\.')
VISION_FIGHTER_NAMES_TITLE = re.compile(r'to think[.!][ \t]+the (?:sage|master|champion) of [\w -]{3,45},', re.I)
VISION_FIGHTER_CURSES = re.compile(r'(?P<label>The (?:man|woman|fighter)) cursed and kept running\.')
VISION_FIGHTER_CHALLENGES_HONOR = re.compile(r'has .+ no hono[u]?r\?', re.I)
VISION_FIGHTER_SCREAMS = re.compile(r'[ \t]*(?:he|she) screamed\.[ \t]*')
VISION_FIGHTER_DENOUNCES_AMBUSH = re.compile(r'to ambush a rival\b[^?]*\?', re.I)
VISION_FIGHTER_DRAWS_SLASH = re.compile(
    r'(?P<label>The (?:man|woman|fighter)) drew (?:his|her) last slash and shuddered\.')
VISION_OBSERVER_MISSES_TRANSITION = re.compile(rf'{REPORT_NAME} caught none of it\.')
VISION_FIGHTER_TREMBLES = re.compile(
    r'\b(?P<label>the (?:man|woman|fighter)) was on (?:his|her) knees, trembling\.')
VISION_FIGHTER_WHISPERS = re.compile(r'[ \t]*(?:he|she) whispered\.[ \t]*')
VISION_FIGHTER_REPEATS_YES = re.compile(r'(?:yes,[ \t]+)+yes[!.]', re.I)


def witnessed_vision_speakers(sequence):
    for pos, group in sequence.turns.items():
        scene = group[0]['scene']
        title = sequence.row(pos, scene, 2)
        if (not title or pos < 3 or group[0].get('basis') != 'explicit_reporting_clause'
                or not VISION_FIGHTER_NAMES_TITLE.match(title.words())):
            continue
        report = VISION_FIGHTER_REPORT.match(gap(title))
        frame = VISION_IDENTIFIES_FIGHTER.search(sequence.text(pos - 3) or '')
        fighter = sequence.speaker(group[0])
        role = sequence.roles.get(fighter, {})
        if (not report or not frame or report['label'] != frame['label']
                or normalize_name(role.get('label', '')) != report['label'] or role.get('scope_scene') != scene):
            continue
        challenged, breakthrough = [], []
        for offset in range(max(2, pos - 20), min(len(sequence.blocks), pos + 21)):
            row = sequence.row(offset, scene, 2)
            if not row or row.before.strip() or row.after.strip():
                continue
            if offset < pos:
                action = VISION_FIGHTER_CURSES.fullmatch(sequence.text(offset - 2) or '')
                if (action and normalize_name(action['label']) == report['label']
                        and VISION_FIGHTER_CHALLENGES_HONOR.fullmatch(row.words(0))
                        and VISION_FIGHTER_SCREAMS.fullmatch(gap(row))
                        and VISION_FIGHTER_DENOUNCES_AMBUSH.fullmatch(row.words())):
                    challenged.append((offset, row))
            elif offset > pos:
                trembles = VISION_FIGHTER_TREMBLES.search(sequence.text(offset - 1) or '')
                stroke = VISION_FIGHTER_DRAWS_SLASH.fullmatch(sequence.text(offset - 4) or '')
                if (trembles and stroke and trembles['label'] == report['label'] == normalize_name(stroke['label'])
                        and VISION_OBSERVER_MISSES_TRANSITION.fullmatch(sequence.text(offset - 2) or '')
                        and row.words(0).casefold() == 'yes,' and VISION_FIGHTER_WHISPERS.fullmatch(gap(row))
                        and VISION_FIGHTER_REPEATS_YES.fullmatch(row.words())):
                    breakthrough.append((offset, row))
        if len(challenged) != 1 or len(breakthrough) != 1:
            continue
        (first, question), = challenged
        (last, reply), = breakthrough
        if any(sequence.scenes.get(block.id) != scene for block in sequence.blocks[first - 2:last + 1]):
            continue
        blocks = [*sequence.blocks[first - 2:first + 1], *sequence.blocks[pos - 3:pos + 1],
                  *sequence.blocks[last - 4:last + 1]]
        if proof := _uninterrupted_proof(blocks, sequence.manual, dialogue_parts=sequence.positions):
            yield assignments(fighter, question, reply), proof, ()


WORKSHOP_CALLS_FOR_FIRE = re.compile(r'fire[.!]', re.I)
WORKSHOP_CALLS_BIRD = re.compile(rf'Here, (?P<name>{REPORT_NAME})[!.,]')
WORKSHOP_MAN_CALLS = re.compile(r'[ \t]*the man called\.[ \t]*')
WORKSHOP_POINTS_AT_TABLE = re.compile(r'The man pointed at the (?:table|workbench)[—–,.]')
WORKSHOP_PRONOUN_CALL = re.compile(r'[ \t]*(?:he|she) called\.[ \t]*')
WORKSHOP_BIRD_OPENS_MOUTH = re.compile(rf'(?P<name>{REPORT_NAME}) opened (?:his|her|its) mouth\.')
WORKSHOP_PRAISES_BIRD = re.compile(r'good bird[,.!]', re.I)
WORKSHOP_MAN_PRAISES = re.compile(r'[ \t]*said the man, and gave\b')
WORKSHOP_BREW_NEARLY_DONE = re.compile(r"the brew[’\x27]s almost done[.!]", re.I)
WORKSHOP_BOY_REPORT = re.compile(r'[ \t]*said the boy\.[ \t]*')
WORKSHOP_BOY_INSISTS = re.compile(r'[ \t]*the boy insisted\.[ \t]*')
WORKSHOP_BOY_REITERATES = re.compile(r'this time I mean it[,.!]', re.I)
WORKSHOP_BOY_GOES_TO_FURNACE = re.compile(r'(?:He|She) scrambled over to the furnace\.[ \t]*')
WORKSHOP_BIRD_SWOOPS = re.compile(r'[ \t]*(?:he|she) called\.[ \t]+And a phoenix swooped down\b')
WORKSHOP_ELDER_AGREES_TO_LOOK = re.compile(r"let[’\x27]s see it[.!]", re.I)
WORKSHOP_BOY_POINTS = re.compile(r'The boy pointed\.[ \t]*')
WORKSHOP_FIRE_HEATS_BREW = re.compile(
    r'(?:And )?[Tt]he phoenix gave (?:him|her) what (?:he|she) wanted\.[ \t]+The cauldron lit up[—–]')


def directs_bird_at_workbench(sequence, pos, scene, command):
    earlier, praise = sequence.row(pos - 2, scene, 2), sequence.row(pos + 2, scene, 1)
    if (not earlier or not praise or not WORKSHOP_PRONOUN_CALL.fullmatch(command.after)
            or not (call := WORKSHOP_CALLS_BIRD.fullmatch(earlier.words(0)))
            or not WORKSHOP_MAN_CALLS.fullmatch(gap(earlier))
            or not (bird := WORKSHOP_BIRD_OPENS_MOUTH.match(sequence.text(pos + 1) or ''))
            or normalize_name(call['name']) != normalize_name(bird['name'])
            or not WORKSHOP_PRAISES_BIRD.fullmatch(praise.words())
            or not WORKSHOP_MAN_PRAISES.match(praise.after)):
        return
    speaker = sequence.speaker(earlier.quotes[0])
    role = sequence.roles.get(speaker, {})
    if (role.get('scope_scene') == scene and normalize_name(role.get('label', '')) == 'the man'
            and earlier.quotes[0].get('basis') == praise.quotes[0].get('basis') == 'explicit_reporting_clause'
            and speaker == sequence.speaker(praise.quotes[0])
            and all(sequence.scenes.get(block.id) == scene for block in sequence.blocks[pos - 2:pos + 3])):
        if proof := _uninterrupted_proof(sequence.blocks[pos - 2:pos + 3], sequence.manual,
                                         dialogue_parts=sequence.positions):
            yield assignments(speaker, command), proof, ()


def demonstrates_brew_with_bird(sequence, pos, scene, command):
    announces, insists, summons, observes = (
        sequence.row(pos + offset, scene, count) for offset, count in ((-6, 1), (-4, 1), (-3, 1), (-1, 2)))
    if (command.after.strip() or not announces or not insists or not summons or not observes
            or not WORKSHOP_BREW_NEARLY_DONE.fullmatch(announces.words()) or not WORKSHOP_BOY_REPORT.fullmatch(announces.after)
            or not WORKSHOP_BOY_REITERATES.fullmatch(insists.words()) or not WORKSHOP_BOY_INSISTS.fullmatch(insists.after)
            or not WORKSHOP_BOY_GOES_TO_FURNACE.fullmatch(summons.before)
            or not WORKSHOP_CALLS_BIRD.fullmatch(summons.words()) or not WORKSHOP_BIRD_SWOOPS.match(summons.after)
            or not WORKSHOP_ELDER_AGREES_TO_LOOK.fullmatch(observes.words())
            or not WORKSHOP_FIRE_HEATS_BREW.match(sequence.text(pos + 1) or '')):
        return
    speaker = sequence.speaker(announces.quotes[0])
    role = sequence.roles.get(speaker, {})
    if (role.get('scope_scene') == scene and normalize_name(role.get('label', '')) == 'the boy'
            and announces.quotes[0].get('basis') == 'explicit_reporting_clause'
            and all(sequence.scenes.get(block.id) == scene for block in sequence.blocks[pos - 6:pos + 2])):
        if proof := _uninterrupted_proof(sequence.blocks[pos - 6:pos + 2], sequence.manual,
                                         dialogue_parts=sequence.positions):
            yield assignments(speaker, insists, summons, command), proof, ()


def witnessed_workshop_demonstrations(sequence):
    for pos, group in sequence.turns.items():
        scene = group[0]['scene']
        if not (row := sequence.row(pos, scene, 1)) or not WORKSHOP_CALLS_FOR_FIRE.fullmatch(row.words()):
            continue
        if WORKSHOP_POINTS_AT_TABLE.match(row.before):
            yield from directs_bird_at_workbench(sequence, pos, scene, row)
        elif WORKSHOP_BOY_POINTS.fullmatch(row.before):
            yield from demonstrates_brew_with_bird(sequence, pos, scene, row)
