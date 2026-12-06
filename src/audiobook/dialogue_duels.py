"""Use the participants' actions and the spectators' response to ground a duel."""

import re

from .cast_sequence import assignments
from .dialogue_actions import REPORT_NAME
from .dialogue_bargaining import participant
from .dialogue_explanations import _uninterrupted_proof
from .dialogue_identity import normalize_name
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


def reflects_after_survival(sequence, pos, scene, reflection):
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


def witnessed_duel_dialogue(sequence, *, recognizes_survival=False):
    for pos, fragments in sequence.turns.items():
        scene = fragments[0]['scene']
        if (row := sequence.row(pos, scene, 2)):
            if HESITATES.fullmatch(row.words(0)):
                yield from hears_an_account(sequence, pos, scene, row)
            elif ASKS_ABOUT_PEACE.fullmatch(row.words(0)):
                yield from asks_for_readiness(sequence, pos, scene, row)
            elif recognizes_survival and IMPRESSED_BY_SURVIVAL.fullmatch(row.words(0)):
                yield from reflects_after_survival(sequence, pos, scene, row)
        elif (row := sequence.row(pos, scene, 3)):
            if HESITATES.fullmatch(row.words(0)):
                yield from rejects_a_way_out(sequence, pos, scene, row)
            elif STARTS_DUEL.fullmatch(row.words(0)):
                yield from begins_the_duel(sequence, pos, scene, row)
