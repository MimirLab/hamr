"""Use the participants' actions and the spectators' response to ground a duel."""

import re

from .cast_sequence import assignments, bare
from .dialogue_actions import REPORT_NAME
from .dialogue_bargaining import participant
from .dialogue_explanations import _uninterrupted_proof
from .dialogue_identity import VOCAL_TAG_VERBS_445, normalize_name
from .dialogue_reactions import gap


NAMED_REPORT = re.compile(rf'[ \t]*(?:said|continued|asked) (?P<name>{REPORT_NAME})(?=[,.])')
NAMED_CONTINUATION = re.compile(rf'[ \t]*(?P<name>{REPORT_NAME}) continued\.[ \t]*')
ASKS_FOR_ACCOUNT = re.compile(r'\bwhy did you kill (?:him|her|them)\?', re.I)
HESITATES = re.compile(r'(?:oh|uh|um)[,.!]', re.I)
CONSIDERS_ANSWER = re.compile(
    rf'[ \t]*(?P<name>{REPORT_NAME}) scratched (?:his|her) head\.[ \t]+[^.!?]{{3,90}}\.'
    r'[ \t]+(?:He|She) wondered\b[^.!?]{3,100}\.[ \t]*')
GIVES_ACCOUNT = re.compile(r'\bI saw (?:him|her|them) trying to (?:kill|hurt|attack) someone\b', re.I)
TAKES_IT_IN = re.compile(
    rf'It took (?:a|one) moment for that to sink in\.[ \t]+Then (?P<name>{REPORT_NAME}) closed '
    r'(?:his|her) eyes\b[^.!?]{6,90}\.[ \t]*')
SIGHS = re.compile(r'[ \t]*He sighed\.[ \t]*')
UNDERSTANDS = re.compile(r'that makes sense[.!]', re.I)
ACKNOWLEDGES_MOTIVE = re.compile(r'\b(?:his|her|their) hand was forced\b', re.I)
OFFERS_TO_STOP = re.compile(r"\bwe don[’\x27]t have to (?:fight|duel)\b", re.I)
OFFERS_TO_LEAVE = re.compile(r'\bwe can all (?:just )?go home\b', re.I)
SCRATCHES_HEAD = re.compile(r'[ \t]*he said, scratching his head\.[ \t]*')
SURPRISED_AT_HIMSELF = re.compile(r'[ \t]*Which were words he never thought he[’\x27]d say\.[ \t]*')
OFFERS_ESCAPE = re.compile(r'He felt he should give (?:the poor (?:guy|man)|him) a way out\.')
ANGER = re.compile(rf'But at that (?P<name>{REPORT_NAME})[’\x27]s anger spiked\.')
REFUSES = re.compile(r'no[.!][ \t]+this will end only one way[.!]', re.I)
SUPPORTERS = re.compile(r'[ \t]*His (?:men|friends|companions) nodded behind him\.[ \t]*')
BREAKS_UP = re.compile(r'[ \t]*he started choking up\b[^.!?]{0,55}\.')
ANNOUNCES_DUEL = re.compile(rf'\b(?:we must duel|we must fight) to the death, (?P<name>{REPORT_NAME})[.!]', re.I)
REFLECTS_ON_DUEL = re.compile(
    rf"This wasn[’\x27]t really how (?P<name>{REPORT_NAME}) thought things would go down\.")
READIES_WEAPON = re.compile(
    rf'(?P<name>{REPORT_NAME}) leveled (?:his|her) (?:sword|weapon|blade) at (?:him|her)\.[ \t]+'
    rf'(?P<opponent>{REPORT_NAME}) didn[’\x27]t need\b[^.!?]{{4,110}}\.')
ASKS_ABOUT_PEACE = re.compile(r'have you made peace\b[^?]{0,55}\?', re.I)
CALLS_OUT = re.compile(r'[ \t]*He called\.[ \t]+His aura began to rise\.[ \t]*')
ASKS_IF_READY = re.compile(r'are you ready\?', re.I)
NOTICES_DETAILS = re.compile(rf'A few things stood out to (?P<name>{REPORT_NAME})\.')
WAITS_FOR_INSPECTION = re.compile(
    rf'He (?:half-)?expected the (?:man|guy) to (?:jump|attack) him while he was inspecting\.[ \t]+'
    rf'But (?P<name>{REPORT_NAME}) just waited\b[^.!?]{{2,90}}\.')
CONFIRMS_READY = re.compile(r"(?:all[ \t]+right|alright)[.!][ \t]+I[’\x27]m good[.!]", re.I)
NODS = re.compile(rf'(?P<name>{REPORT_NAME}) nodded\.[ \t]*')
STARTS_DUEL = re.compile(r'then let us begin[.!]', re.I)
TURNS_TO_SKY = re.compile(r'[ \t]*He turned his head (?:skyward|toward the sky)\.[ \t]*')
WHISPERS = re.compile(r'[ \t]*he whispered\.[ \t]*')
DEDICATION = re.compile(rf'(?i:for) {REPORT_NAME}[,.!]')
CHORUS = re.compile(r'[ \t]*(?:roared|shouted|echoed) (?:the )?[A-Z][\w -]{2,45}\.[ \t]*')


def named_report(sequence, scene, row):
    if row:
        return participant(sequence, scene, NAMED_REPORT.match(gap(row)))


def hears_an_account(sequence, pos, scene, account):
    ask = sequence.row(pos - 1, scene, 2)
    answer = sequence.row(pos + 1, scene, 2)
    continuation = sequence.row(pos + 3, scene, 2)
    if (not all((ask, answer, continuation)) or not ASKS_FOR_ACCOUNT.search(ask.words())
            or not GIVES_ACCOUNT.search(account.words()) or not UNDERSTANDS.match(answer.words(0))
            or not SIGHS.fullmatch(gap(answer)) or not ACKNOWLEDGES_MOTIVE.search(answer.words())):
        return
    answering = participant(sequence, scene, CONSIDERS_ANSWER.fullmatch(gap(account)))
    questioning = named_report(sequence, scene, ask)
    if (answering and questioning and answering != questioning
            and questioning == participant(sequence, scene, TAKES_IT_IN.fullmatch(answer.before))
            and questioning == participant(sequence, scene, NAMED_CONTINUATION.fullmatch(gap(continuation)))
            and (proof := sequence.proof(pos - 1, pos + 3, scene, {answering, questioning}))):
        yield [*assignments(answering, account), *assignments(questioning, answer)], proof, ()


def rejects_a_way_out(sequence, pos, scene, offer):
    declaration = sequence.row(pos - 2, scene, 1)
    refused = sequence.row(pos + 3, scene, 3)
    if (not declaration or not refused or not OFFERS_TO_STOP.search(offer.words(1))
            or not OFFERS_TO_LEAVE.search(offer.words(2)) or not OFFERS_ESCAPE.fullmatch(sequence.text(pos + 1) or '')
            or not REFUSES.fullmatch(refused.words(0)) or not SUPPORTERS.fullmatch(gap(refused))
            or not BREAKS_UP.match(refused.text, refused.parts[1]['end'], refused.parts[2]['start'])):
        return
    address = ANNOUNCES_DUEL.search(declaration.words())
    viewpoint = REFLECTS_ON_DUEL.match(sequence.text(pos - 1) or '')
    speaker = participant(sequence, scene, viewpoint)
    challenger = participant(sequence, scene, ANGER.match(sequence.text(pos + 2) or ''))
    if (not speaker or not challenger or speaker == challenger
            or not address or normalize_name(viewpoint['name']) != normalize_name(address['name']).split()[0]
            or not SCRATCHES_HEAD.fullmatch(gap(offer))
            or not SURPRISED_AT_HIMSELF.fullmatch(offer.text, offer.parts[1]['end'], offer.parts[2]['start'])):
        return
    if proof := sequence.proof(pos - 2, pos + 3, scene, {speaker, challenger}):
        yield [*assignments(speaker, offer), *assignments(challenger, refused)], proof, ()


def asks_for_readiness(sequence, pos, scene, challenge):
    draws = READIES_WEAPON.match(sequence.text(pos - 1) or '')
    if not draws or not CALLS_OUT.fullmatch(gap(challenge)) or not ASKS_IF_READY.fullmatch(challenge.words()):
        return
    challenger = participant(sequence, scene, draws)
    opponent = sequence.names(scene).get(draws['opponent'])
    if (challenger and opponent and challenger != opponent
            and (proof := sequence.proof(pos - 1, pos, scene, {challenger, opponent}))):
        yield assignments(challenger, challenge), proof, ()


def begins_the_duel(sequence, pos, scene, opening):
    ready, chorus = (sequence.row(pos + i, scene, 1) for i in (-1, 1))
    if (not ready or not chorus or not CONFIRMS_READY.fullmatch(ready.words())
            or not TURNS_TO_SKY.fullmatch(gap(opening)) or not DEDICATION.fullmatch(opening.words(1))
            or not WHISPERS.fullmatch(opening.text, opening.parts[1]['end'], opening.parts[2]['start'])
            or opening.words(2).casefold() != chorus.words().casefold() or not CHORUS.fullmatch(chorus.after)):
        return
    challenger = participant(sequence, scene, NODS.fullmatch(opening.before))
    opponent = participant(sequence, scene, NOTICES_DETAILS.match(sequence.text(pos - 2) or ''))
    if (challenger and opponent and challenger != opponent
            and challenger == participant(sequence, scene, WAITS_FOR_INSPECTION.match(ready.before))
            and (proof := sequence.proof(pos - 2, pos, scene, {challenger, opponent}))
            and (echo := _uninterrupted_proof((chorus.block,), sequence.manual))):
        yield [(ready.quotes[0], opponent), *((row, challenger) for row in opening.quotes[1:])], proof + echo, ()


WEARIED_DUELIST = re.compile(
    rf'(?P<name>{REPORT_NAME}) stared\.[ \t]+Then shook (?:his|her) head\.[ \t]*')
MUTTERS_WHILE_STUDYING = re.compile(
    rf'[ \t]*(?:he|she) muttered\.[ \t]+(?:He|She) kept staring at (?P<name>{REPORT_NAME}),'
    r' studying (?:him|her)\.[ \t]*')
IMPRESSED_BY_SURVIVAL = re.compile(r'(?:extraordinary|incredible|remarkable)[,.!]', re.I)
COMMENTS_ON_SURVIVAL = re.compile(r'\bsomething strange about your (?:soul|body|defense|armor)\b', re.I)
SURVIVOR_GRUNTS = re.compile(rf'(?P<name>{REPORT_NAME}) (?:grunted|groaned)\.[ \t]*')
DUELISTS_PAUSE = re.compile(r'For a while, they just stood there\.')
GATHERS_FOR_LAST_DUEL = re.compile(r'(?:well then|very well)[.!]', re.I)
PROPOSES_LAST_DUEL = re.compile(r'(?:shall we have|are you ready for) one last (?:dance|round|bout)\?', re.I)
PURSES_LIPS_BEFORE_RENEWING = re.compile(rf'[ \t]*(?P<name>{REPORT_NAME}) pursed (?:his|her) lips\.[ \t]*')
TURNS_AND_WHISPERS = re.compile(
    rf"(?P<name>{REPORT_NAME}) (?:turned|looked up)\.[ \t]+(?:And )?blinked\.[ \t]+"
    r"(?:And (?:even )?)?(?P<speaker>he|she) (?:seemed|looked)\b[^.!?]{2,100}\.[ \t]+"
    rf"Then (?P=speaker) whispered something(?: in a language (?P<listener>{REPORT_NAME})"
    r" (?:did not|didn[’']t) understand)?\.")
WHISPERED_SURPRISE = re.compile(r"how[?!]+[ \t]+I (?:struck|hit|wounded) you[,.!]", re.I)
WHISPERED_TAG = re.compile(r"[ \t]*(?P<speaker>he|she) whispered\.[ \t]*")
EXPLAINS_THE_STRIKE = re.compile(r"with\b[^.!?]+[.!?]", re.I)


def reflects_after_survival(sequence, pos, scene, reflection, *, voices_surprise=False):
    survivor_reply = sequence.row(pos - 1, scene, 1)
    renews = sequence.row(pos + 3, scene, 2)
    if (not survivor_reply or not renews or not COMMENTS_ON_SURVIVAL.search(reflection.words())
            or reflection.after.strip() or not DUELISTS_PAUSE.fullmatch(sequence.text(pos + 1) or '')
            or sequence.turns.get(pos + 2) or renews.before.strip() or renews.after.strip()
            or not GATHERS_FOR_LAST_DUEL.fullmatch(renews.words(0))
            or not PROPOSES_LAST_DUEL.fullmatch(renews.words())):
        return
    duelist = participant(sequence, scene, WEARIED_DUELIST.fullmatch(reflection.before))
    survivor = participant(sequence, scene, SURVIVOR_GRUNTS.fullmatch(survivor_reply.before))
    if (not duelist or not survivor or duelist == survivor
            or survivor != participant(sequence, scene, MUTTERS_WHILE_STUDYING.fullmatch(gap(reflection)))
            or duelist != participant(sequence, scene, PURSES_LIPS_BEFORE_RENEWING.fullmatch(gap(renews)))):
        return
    if proof := sequence.proof(pos - 1, pos + 3, scene, {duelist, survivor}):
        yield [(reflection.quotes[1],duelist),(renews.quotes[0],duelist)], proof, ()
        if voices_surprise:
            yield [(reflection.quotes[0], duelist)], proof, ()
            yield from whispers_after_survival(sequence, pos, scene, duelist, survivor, proof)


def whispers_after_survival(sequence, pos, scene, duelist, survivor, proof):
    lead = TURNS_AND_WHISPERS.fullmatch(sequence.text(pos - 3) or '')
    whisper = sequence.row(pos - 2, scene, 2)
    if (not lead or not whisper or whisper.before.strip() or whisper.after.strip()
            or participant(sequence, scene, lead)!=duelist
            or lead['listener'] and sequence.names(scene).get(lead['listener'])!=survivor
            or not (tag:=WHISPERED_TAG.fullmatch(gap(whisper))) or tag['speaker']!=lead['speaker']
            or not WHISPERED_SURPRISE.fullmatch(whisper.words(0).lstrip('.… '))
            or not EXPLAINS_THE_STRIKE.match(whisper.words(1))):
        return
    if opening := sequence.proof(pos - 3, pos - 2, scene, {duelist, survivor}):
        yield assignments(duelist, whisper), opening + proof, ()


def witnessed_duel_dialogue(sequence, *, recognizes_survival=False, voices_surprise=False):
    for pos, fragments in sequence.turns.items():
        scene = fragments[0]['scene']
        if (row := sequence.row(pos, scene, 2)):
            if HESITATES.fullmatch(row.words(0)):
                yield from hears_an_account(sequence, pos, scene, row)
            elif ASKS_ABOUT_PEACE.fullmatch(row.words(0)):
                yield from asks_for_readiness(sequence, pos, scene, row)
            elif recognizes_survival and IMPRESSED_BY_SURVIVAL.fullmatch(row.words(0)):
                yield from reflects_after_survival(sequence, pos, scene, row, voices_surprise=voices_surprise)
        elif (row := sequence.row(pos, scene, 3)):
            if HESITATES.fullmatch(row.words(0)):
                yield from rejects_a_way_out(sequence, pos, scene, row)
            elif STARTS_DUEL.fullmatch(row.words(0)):
                yield from begins_the_duel(sequence, pos, scene, row)


DUEL_WITNESS_TEASES = re.compile(
    rf'To (?:his|her) side, (?P<name>{REPORT_NAME}) raised (?:an?|one) (?:eye)?brow\.[ \t]*')
DUEL_WITNESS_RECALLS_REMARK = re.compile(r"\bdidn[’\x27]t you say\b", re.I)
DUEL_WITNESS_LOOKS_ASIDE = re.compile(
    rf'[ \t]*(?P<name>{REPORT_NAME}) paused\.[ \t]+Then looked side-eyed at (?:him|her)\.[ \t]*')
DUEL_WITNESS_SARCASTIC = re.compile(r'(?:very|so) funny[.!]', re.I)
DUEL_WITNESS_SCREAMS = re.compile(rf'(?P<name>{REPORT_NAME}) screamed\.')
DUEL_WITNESS_RUSHES_WARDS = re.compile(
    r"Then (?:he|she) tried rushing the stage[—–](?:he|she) didn[’\x27]t manage making it past the wards\."
    r'[ \t]+(?:He|She) stood there pounding on it\.')
DUEL_WITNESS_CALLS_FRIEND = re.compile(rf'C[’\x27]mon, (?P<name>{REPORT_NAME})[!.]')
DUEL_WITNESS_REPORTS_CRY = re.compile(r'[ \t]*(?:he|she) cried tearfully\.[ \t]*')
DUEL_WITNESS_ENCOURAGES_FRIEND = re.compile(r'Get up![ \t]+You can do it\b', re.I)
DUEL_WITNESS_STAYS_DOWN = re.compile(rf'(?P<name>{REPORT_NAME}) did not get up\.')
DUELIST_FROWNS_AT_WARDS = re.compile(
    rf'(?P<name>{REPORT_NAME}) shook (?:his|her) head, turned away, and sighed\. Frowned at the wards\.')
DUELIST_TURNS_TO_OFFICIALS = re.compile(r'Then at the [^.!?]{0,38}officials manning the stage ringside\.')
DUELIST_QUESTIONS_WARDS = re.compile(r'Why are (?:they|the wards) still up\?', re.I)
DUELIST_RUMBLES = re.compile(r'[ \t]*(?:he|she) rumbled\.[ \t]*')
OFFICIAL_ADDRESSES_DUELIST = re.compile(rf'(?:Sir|Dame|Lord|Lady) (?P<name>{REPORT_NAME})[—–,:]')
OFFICIAL_REPORTS_CONTINUING_DUEL = re.compile(r"\breadings here say the fight isn[’\x27]t over\b", re.I)


def retorts_to_a_duel_witness(sequence, pos, scene, reply):
    tease = sequence.row(pos - 1, scene, 1)
    if (not tease or not DUEL_WITNESS_RECALLS_REMARK.search(tease.words())
            or reply.before.strip() or reply.after.strip()):
        return
    witness_text = DUEL_WITNESS_TEASES.fullmatch(tease.before)
    reply_text = DUEL_WITNESS_LOOKS_ASIDE.fullmatch(gap(reply))
    speaker = participant(sequence, scene, reply_text)
    if (not speaker or not witness_text
            or normalize_name(witness_text['name']).split()[0] == normalize_name(reply_text['name']).split()[0]):
        return
    witness = participant(sequence, scene, witness_text)
    participants = {speaker, witness} if witness else {speaker}
    if witness != speaker and (proof := sequence.proof(pos - 1, pos, scene, participants)):
        yield [(reply.quotes[1],speaker)], proof, ()


def encourages_a_downed_duelist(sequence, pos, scene, calls, address):
    witness = participant(sequence, scene, DUEL_WITNESS_SCREAMS.fullmatch(sequence.text(pos - 2) or ''))
    injured = participant(sequence, scene, DUEL_WITNESS_STAYS_DOWN.fullmatch(sequence.text(pos + 1) or ''))
    if (not witness or not injured or witness == injured or participant(sequence, scene, address) != injured
            or not DUEL_WITNESS_RUSHES_WARDS.fullmatch(sequence.text(pos - 1) or '')
            or calls.before.strip() or calls.after.strip() or not DUEL_WITNESS_REPORTS_CRY.fullmatch(gap(calls))
            or not DUEL_WITNESS_ENCOURAGES_FRIEND.match(calls.words())):
        return
    if proof := sequence.proof(pos - 2, pos + 1, scene, {witness, injured}):
        yield assignments(witness, calls), proof, ()


def asks_the_officials_to_lower_wards(sequence, pos, scene, question):
    duelist = participant(sequence, scene, DUELIST_FROWNS_AT_WARDS.fullmatch(sequence.text(pos - 2) or ''))
    answer = sequence.row(pos + 1, scene, 2)
    if (not duelist or not answer or question.before.strip() or not DUELIST_RUMBLES.fullmatch(question.after)
            or not DUELIST_TURNS_TO_OFFICIALS.fullmatch(sequence.text(pos - 1) or '')
            or participant(sequence, scene, OFFICIAL_ADDRESSES_DUELIST.fullmatch(answer.words(0))) != duelist
            or not OFFICIAL_REPORTS_CONTINUING_DUEL.search(answer.words())):
        return
    if (proof := sequence.proof(pos - 2, pos, scene, {duelist})) and (
            official := _uninterrupted_proof((answer.block,), sequence.manual)):
        yield assignments(duelist, question), proof + official, ()


def witnessed_arena_reactions(sequence):
    for pos, group in sequence.turns.items():
        scene = group[0]['scene']
        if len(group) == 2:
            row = sequence.row(pos, scene, 2)
            if row and DUEL_WITNESS_SARCASTIC.fullmatch(row.words()):
                yield from retorts_to_a_duel_witness(sequence, pos, scene, row)
            elif row and (address := DUEL_WITNESS_CALLS_FRIEND.fullmatch(row.words(0))):
                yield from encourages_a_downed_duelist(sequence, pos, scene, row, address)
        elif len(group) == 1:
            row = sequence.row(pos, scene, 1)
            if row and DUELIST_QUESTIONS_WARDS.fullmatch(row.words()):
                yield from asks_the_officials_to_lower_wards(sequence, pos, scene, row)


DUELIST_FACES_OPPONENT = re.compile(
    rf'(?P<name>{REPORT_NAME}) (?:smirked|grinned|glared) at (?:him|her) from across the ring\.[ \t]*')
DUELIST_SILENT = re.compile(rf'(?P<name>{REPORT_NAME}) (?:stayed|remained) silent\.')
SILENCE_PROMPTS_QUESTION = re.compile(r'why so quiet\?', re.I)
DUELIST_LAUGHS = re.compile(rf'[ \t]*laughed (?P<name>{REPORT_NAME})\.[ \t]*')
DUELIST_TAKES_STANCE = re.compile(
    rf'(?P<name>{REPORT_NAME}) shrugged, (?:got|settled) into a fighting stance\b[^.!?]{{0,30}}\.'
    r'(?:[ \t]+(?:His|Her) eyes narrowed\.)?[ \t]*')
DUELIST_ACCEPTS_SILENCE = re.compile(r'so be it[.!]', re.I)
DUELIST_CHOKES_OUT_SPEECH = re.compile(rf'[ \t]*croaked (?P<name>{REPORT_NAME})\.[ \t]*')
DUELIST_GATHERS_STRENGTH = re.compile(
    r'(?:His|Her) (?:skin|aura) (?:began|started)\b[^.!?]{3,80}\.[ \t]+(?:His|Her) eyes\b')
THREAT_INTERRUPTED = re.compile(r'\b(?:only|just) the beginning\.[ \t]+If you\b[^.!?]{2,65}[—–-]$', re.I)
DEMANDS_SILENCE = re.compile(r'shut up[,.!]', re.I)
DUELIST_ON_GROUND = re.compile(
    rf'(?P<name>{REPORT_NAME}) (?:sat|lay) there, propped up against the (?:wards|wall|barrier)\.')
DUELIST_GLEAM = re.compile(r'There was a (?:strange|faint) gleam in (?:his|her) eyes\.')
DUELIST_EFFORTFUL_TAG = re.compile(r'[ \t]*(?:he|she) (?:croaked|rasped)\.[ \t]*')
DUELIST_IMPRESSED = re.compile(r'(?:impressive|remarkable|incredible)[,.!]', re.I)
DUELIST_CONGRATULATES = re.compile(r'\bI[’\x27]m proud of you[.!]', re.I)
DUELIST_SILENT_DEPARTURE = re.compile(rf'(?P<name>{REPORT_NAME}) stood to (?:walk|go) away\b')
DUELIST_SIGH_AND_GRIN = re.compile(
    rf'(?P<name>{REPORT_NAME}) shook (?:his|her) head, sighed\.[ \t]+A wry grin\b[^.!?]{{3,70}}\.[ \t]*')
DUELIST_COMMENTS_ON_SILENCE = re.compile(r'\byou have nothing to say to me\?', re.I)


def exchanges_before_first_strike(sequence, pos, scene, opening):
    initiator = participant(sequence, scene, DUELIST_FACES_OPPONENT.fullmatch(opening.before))
    opponent = participant(sequence, scene, DUELIST_SILENT.match(sequence.text(pos + 1) or ''))
    question = sequence.row(pos + 2, scene, 2)
    response = sequence.row(pos + 4, scene, 1)
    stance = sequence.row(pos + 5, scene, 1)
    if (initiator and opponent and initiator != opponent and question and response and stance
            and not opening.after.strip() and SILENCE_PROMPTS_QUESTION.fullmatch(question.words(0))
            and initiator == participant(sequence, scene, DUELIST_LAUGHS.fullmatch(gap(question)))
            and opponent == participant(sequence, scene, NAMED_REPORT.match(response.after))
            and initiator == participant(sequence, scene, DUELIST_TAKES_STANCE.fullmatch(stance.before))
            and not stance.after.strip() and DUELIST_ACCEPTS_SILENCE.fullmatch(stance.words())
            and (proof := sequence.proof(pos, pos + 5, scene, {initiator, opponent}))):
        yield assignments(initiator, opening, stance), proof, ()


def breaks_off_duel_threat(sequence, pos, scene, threat):
    lead, interruption = sequence.row(pos - 2, scene, 2), sequence.row(pos + 1, scene, 1)
    if (not lead or not interruption or not bare(threat)
            or not DEMANDS_SILENCE.fullmatch(interruption.words())
            or not DUELIST_GATHERS_STRENGTH.match(sequence.text(pos - 1) or '')):
        return
    speaker = participant(sequence, scene, DUELIST_CHOKES_OUT_SPEECH.fullmatch(gap(lead)))
    opponent = participant(sequence, scene, NAMED_REPORT.match(interruption.after))
    if (speaker and opponent and speaker != opponent
            and (proof := sequence.proof(pos - 2, pos + 1, scene, {speaker, opponent}))):
        yield assignments(speaker, threat), proof, ()


def assesses_fight_from_the_ground(sequence, pos, scene, assessment):
    speaker = participant(sequence, scene, DUELIST_ON_GROUND.match(sequence.text(pos - 2) or ''))
    opponent = participant(sequence, scene, DUELIST_SILENT.match(sequence.text(pos + 1) or ''))
    followup = sequence.row(pos + 2, scene, 2)
    if (speaker and opponent and speaker != opponent and followup
            and not assessment.before.strip() and not assessment.after.strip()
            and DUELIST_GLEAM.fullmatch(sequence.text(pos - 1) or '')
            and speaker == named_report(sequence, scene, followup)
            and (proof := sequence.proof(pos - 2, pos + 2, scene, {speaker, opponent}))):
        yield assignments(speaker, assessment), proof, ()


def speaks_to_departing_duelist(sequence, pos, scene, farewell):
    lead, followup = sequence.row(pos - 2, scene, 2), sequence.row(pos + 2, scene, 2)
    if (not lead or not followup or not bare(farewell)
            or not DUELIST_EFFORTFUL_TAG.fullmatch(gap(lead))
            or not DUELIST_COMMENTS_ON_SILENCE.search(followup.words())):
        return
    speaker = participant(sequence, scene, DUELIST_SIGH_AND_GRIN.fullmatch(lead.before))
    listener = participant(sequence, scene, DUELIST_SILENT.match(sequence.text(pos - 1) or ''))
    if (speaker and listener and speaker != listener
            and listener == participant(sequence, scene, DUELIST_SILENT_DEPARTURE.match(sequence.text(pos + 1) or ''))
            and speaker == named_report(sequence, scene, followup)
            and (proof := sequence.proof(pos - 2, pos + 2, scene, {speaker, listener}))):
        yield assignments(speaker, farewell), proof, ()


def witnessed_duel_aftermath(sequence):
    for pos, fragments in sequence.turns.items():
        scene = fragments[0]['scene']
        if row := sequence.row(pos, scene, 1):
            words = row.words()
            if DUELIST_FACES_OPPONENT.fullmatch(row.before):
                yield from exchanges_before_first_strike(sequence, pos, scene, row)
            elif THREAT_INTERRUPTED.search(words):
                yield from breaks_off_duel_threat(sequence, pos, scene, row)
            elif DUELIST_CONGRATULATES.search(words):
                yield from speaks_to_departing_duelist(sequence, pos, scene, row)
        elif (row := sequence.row(pos, scene, 2)) and DUELIST_EFFORTFUL_TAG.fullmatch(gap(row)):
            if DUELIST_IMPRESSED.fullmatch(row.words(0)):
                yield from assesses_fight_from_the_ground(sequence, pos, scene, row)


DUELIST_MEETS_EYES = re.compile(
    rf"(?P<name>{REPORT_NAME}) nodded\.[ \t]+(?:He|She) met (?P<opponent>{REPORT_NAME})[’\x27]s eyes\b")
DUELIST_QUESTIONS_BOAST = re.compile(r'\byou said you could (?:beat|defeat)\b[^.!?]+\. Did you mean that\?', re.I)
FEELS_HOPE_FROM_DUELIST = re.compile(
    rf'[ \t]*(?:He|She) sounded (?:strangely |oddly )?hopeful\.[ \t]+'
    rf'(?P<name>{REPORT_NAME}) (?:even )?felt\b')
DUELIST_BLUFFS = re.compile(rf'[ \t]*(?P<name>{REPORT_NAME}) {VOCAL_TAG_VERBS_445}\.[ \t]*')
EXTENDS_HAND_BEFORE_DUEL = re.compile(r'(?:He|She) held out a hand\.[ \t]*')
SUGGESTS_STARTING_DUEL = re.compile(r'(?:shall we|should we) (?:begin|start)\?', re.I)
DUELISTS_SHAKE_HANDS = re.compile(
    rf'[ \t]*They shook\.[ \t]+(?:And )?(?P<name>{REPORT_NAME}) gave a [a-z ,]{{3,45}} smile\.[ \t]*')
WISHES_LUCK = re.compile(r'(?:best of|good) luck[!.]', re.I)
ECHOES_LUCK = re.compile(r'luck[,.!]', re.I)
DUELIST_RECONSTRUCTS_BOUT = re.compile(
    rf'[ \t]*(?:mused|murmured) (?P<name>{REPORT_NAME})[;,.][ \t]+(?:his|her) eyes\b')
STILL_SMILES = re.compile(r'(?:He|She) was still smiling as (?:he|she) cocked (?:his|her) head\.[ \t]*')
FIRST_BLOOD = re.compile(r'\bfirst blood goes to you\b', re.I)
WARNS_OPPONENT_OF_MISTAKE = re.compile(
    r"\byou(?:[’\x27]ve| have) made one (?:crucial|costly|serious) mistake[.!]", re.I)
RECOMMENDS_DUEL_WEAPON = re.compile(r"you(?: should[’\x27]ve| should have) used your\b", re.I)


def asks_whether_opponent_meant_the_boast(sequence, pos, scene, question):
    visual = DUELIST_MEETS_EYES.match(sequence.text(pos - 1) or '')
    witness = participant(sequence, scene, FEELS_HOPE_FROM_DUELIST.match(question.after))
    reply, boasts, begins, shake, luck = (sequence.row(pos + offset, scene, count)
        for offset, count in ((1,2), (3,3), (4,1), (5,2), (6,2)))
    if (not visual or not witness or not reply or not boasts or not begins or not shake or not luck
            or question.before.strip() or not EXTENDS_HAND_BEFORE_DUEL.fullmatch(begins.before)
            or not SUGGESTS_STARTING_DUEL.fullmatch(begins.words()) or begins.after.strip()
            or not WISHES_LUCK.fullmatch(shake.words()) or not ECHOES_LUCK.fullmatch(luck.words(0))):
        return
    challenger = participant(sequence, scene, visual)
    opponent = participant(sequence, scene, {'name': visual['opponent']})
    if (challenger and opponent and challenger != opponent
            and opponent == participant(sequence, scene, DUELIST_BLUFFS.fullmatch(gap(reply)))
            and opponent == participant(sequence, scene, DUELISTS_SHAKE_HANDS.fullmatch(gap(shake)))
            and challenger == named_report(sequence, scene, boasts) == named_report(sequence, scene, luck)
            and (proof := sequence.proof(pos - 1, pos + 6, scene, {challenger, opponent, witness}))):
        yield [*assignments(challenger, question), *assignments(opponent, shake)], proof, ()


def explains_opponents_mistake(sequence, pos, scene, explanation):
    first_blood, reconstruction = sequence.row(pos - 3, scene, 2), sequence.row(pos - 1, scene, 2)
    if (not first_blood or not reconstruction or not FIRST_BLOOD.search(first_blood.words(0))
            or explanation.after.strip() or not STILL_SMILES.fullmatch(explanation.before)
            or not WARNS_OPPONENT_OF_MISTAKE.search(reconstruction.words())):
        return
    speaker = named_report(sequence, scene, first_blood)
    reconstruction_cue = DUELIST_RECONSTRUCTS_BOUT.match(gap(reconstruction))
    if not speaker or speaker != participant(sequence, scene, reconstruction_cue):
        return
    participants = {speaker, *(owner for _, _, owner in sequence.subjects(pos - 2, scene))}
    if proof := sequence.proof(pos - 3, pos, scene, participants):
        yield assignments(speaker, explanation), proof, ()


def witnessed_duel_challenges(sequence):
    for pos, fragments in sequence.turns.items():
        scene = fragments[0]['scene']
        if not (row := sequence.row(pos, scene, 1)):
            continue
        if DUELIST_QUESTIONS_BOAST.search(row.words()):
            yield from asks_whether_opponent_meant_the_boast(sequence, pos, scene, row)
        elif RECOMMENDS_DUEL_WEAPON.match(row.words()):
            yield from explains_opponents_mistake(sequence, pos, scene, row)


ACCEPTS_DUEL_CHALLENGE = re.compile(r'I accept your challenge[.!]', re.I)
NAMES_DUEL_CHALLENGER = re.compile(
    rf'[ \t]*said (?P<name>{REPORT_NAME})(?: in a [a-z, ]{{4,55}} voice)?\.[ \t]*')
RECALLS_SPAR = re.compile(r'about a (?:spar|duel|fight)\?', re.I)
OPPONENT_LEFT_SPEECHLESS = re.compile(rf'(?P<name>{REPORT_NAME})[’\x27]s eyes bulged\.[ \t]+(?:His|Her) mouth dropped open\.')
OPPONENT_ONLY_MAKES_SOUND = re.compile(r'Then there was a [a-z-]+ sound\b')
OPPONENT_IS_HIT = re.compile(
    rf'Then [^.!?]{{3,55}} (?:sank|crashed|drove) (?:deep )?into (?P<name>{REPORT_NAME})[’\x27]s face\.')
REJOINS_DUEL_CHALLENGER = re.compile(
    rf'\b(?:he|she) saw (?P<observer>{REPORT_NAME})[’\x27]s face light up[^.!?]{{2,55}}\.'
    rf'[ \t]+(?:He|She) flung (?:himself|herself) at (?P<name>{REPORT_NAME})[;,.]')


def accepts_a_speechless_opponents_challenge(sequence):
    for pos, fragments in sequence.turns.items():
        scene = fragments[0]['scene']
        row = sequence.row(pos, scene, 1)
        if not bare(row) or not ACCEPTS_DUEL_CHALLENGE.fullmatch(row.words()):
            continue
        lead = sequence.row(pos - 4, scene, 2)
        if (not lead or not RECALLS_SPAR.fullmatch(lead.words())
                or sequence.text(pos - 2) != 'Nothing came out.'
                or not OPPONENT_ONLY_MAKES_SOUND.match(sequence.text(pos - 1) or '')):
            continue
        challenger = participant(sequence, scene, NAMES_DUEL_CHALLENGER.fullmatch(gap(lead)))
        opponent = participant(sequence, scene, OPPONENT_LEFT_SPEECHLESS.fullmatch(sequence.text(pos - 3) or ''))
        reunites = REJOINS_DUEL_CHALLENGER.search(sequence.text(pos + 3) or '')
        observer = participant(sequence, scene, {'name': reunites['observer']}) if reunites else None
        if (challenger and opponent and observer and len({challenger, opponent, observer})==3
                and opponent == participant(sequence, scene, OPPONENT_IS_HIT.match(sequence.text(pos + 1) or ''))
                and challenger == participant(sequence, scene, reunites)
                and (proof := sequence.proof(pos - 4, pos + 3, scene, {challenger, opponent, observer}))):
            yield assignments(challenger, row), proof, ()
