"""Find speakers in an offer, refusal, and agreement using the printed exchange."""

import re

from .cast_sequence import assignments, bare
from .dialogue_actions import REPORT_NAME
from .dialogue_context import addressed_owners, compatible
from .dialogue_explanations import _uninterrupted_proof
from .dialogue_reactions import gap


DEMAND = re.compile(r'I (?:want|need|must have) (?:two|three|four|five|\d+) [^.!?]{3,100}[,.!]',re.I)
DISBELIEF = re.compile(r'(?:you (?:want|need) what|how many)[.?!]+',re.I)
STARTLED_SELLER = re.compile(rf'(?P<name>{REPORT_NAME}) (?:gagged|gasped|choked|stared)\.[ \t]*')
ITEMS = re.compile(r'(?:one|a|an) ([\w-]+)(?:, (?:and )?(?:one|a|an) ([\w-]+)){1,3}[.!]',re.I)
ITEM = re.compile(r'\b(?:one|a|an) ([\w-]+)',re.I)
ECHO_ITEM = re.compile(r'([\w-]+)\?+!*')
BENEFICIARY = re.compile(rf'(?i:it[’\x27]s for) {REPORT_NAME}\.')
RECIPIENT_REACTION = re.compile(rf'(?P<name>{REPORT_NAME}) (?:goggled|stared|blinked|frowned) at (?:him|her)\.')

NO = re.compile(r'no[.!]',re.I)
EARLIER_REFUSAL = re.compile(r'(?:then )?(?:no deal|I won[’\x27]t agree)[.!]',re.I)
REFUSES_BY_NAME = re.compile(rf'(?P<name>{REPORT_NAME}) (?:shrugged|shook (?:his|her) head)\.[ \t]*')
COUNTEROFFER = re.compile(r'\b(?:how about|what if I (?:offer|give)|I can offer)\b',re.I)
CALLS_AFTER = re.compile(
    rf'(?P<actor>He|She) kept (?:walking|moving)[;.,][ \t]+(?P=actor) heard (?P<name>{REPORT_NAME}) '
    r'(?:wheeze|gasp|call|shout) behind (?:him|her)\.[ \t]*',re.I)
WAIT = re.compile(r'wait(?:,[ \t]+wait)?[!.,]',re.I)
NEGOTIATE = re.compile(r'\b(?:counteroffer|compromise|negotiate|meet (?:me|you) halfway)\b',re.I)
RELUCTANCE = re.compile(rf'(?P<name>{REPORT_NAME}) (?:winced|grimaced|sighed)\.')
STARTS_LEAVING = re.compile(rf'(?P<name>{REPORT_NAME}) (?:started|began) to (?:walk|move) away(?: again)?\.')
APPEAL = re.compile(r"(?:can[’\x27]t we|can we|could we) be (?:reasonable|civil)\b",re.I)
FOLLOWS_AGAIN = re.compile(
    rf'(?:There was (?:a )?silence\.[ \t]+)?Then (?:he|she) heard (?P<name>{REPORT_NAME}) '
    r'(?:running|hurrying) after (?:him|her)(?: again)?\.')

CONDITION = re.compile(r"if I (?:don[’\x27]t get|can[’\x27]t have|do not receive) [^.!?]{5,110}, no deal[.!]",re.I)
NUMERIC_OFFER = re.compile(r'\b(?:one|two|three|four|five|\d+) [^.!?]{1,70}\b(?:on the table|to offer|I can go)\b',re.I)
SERIOUS = re.compile(r'are you (?:serious|sure)\?',re.I)
STEADY_AFFIRMATION = re.compile(r'yes[.!]',re.I)
WEIGHS_OFFER = re.compile(
    rf'{REPORT_NAME} deserved [^.!?]{{4,80}}\.[ \t]+(?:He|She) deserved [^.!?]{{4,115}}, but '
    rf'(?P<name>{REPORT_NAME}) (?:doubted|wondered) [^.!?]{{4,80}}\.[ \t]+'
    r'So (?P=name) (?:settled|decided|held out) [^.!?]{3,50}\.')

DISMISSAL = re.compile(
    r"(?:please )?(?:get out of my way|let me pass)\.[ \t]+I (?:have|need)\b",re.I)
UNEXPECTED_REFUSAL = re.compile(r"that[’\x27]s (?:it|all)\?+!*[.]?",re.I)
GIVES_IN = re.compile(r"\b(?:have it your way|all right, I agree|you win)\b",re.I)
CONCESSION_BEAT = re.compile(
    rf'(?P<name>{REPORT_NAME}) (?:let out (?:a series of )?(?:choking noises|a sigh)|sighed)\.[ \t]*(?:Then[—–][ \t]*)?')
NAMED_RETORT = re.compile(rf'[ \t]+(?:snapped|retorted|protested) (?P<name>{REPORT_NAME})\.[ \t]*')

CONFIRM_DEAL = re.compile(r'(?:so )?(?:do )?we have (?:a deal|an agreement)\?',re.I)
CONFIRMS = re.compile(r'(?:we do|yes|agreed)[.!]',re.I)
THEN_COMMITS = re.compile(r"then I(?:[’\x27]ll| will) [^.!?]{4,120}\.",re.I)
ASK_BEAT = re.compile(rf'(?P<name>{REPORT_NAME}) (?:blinked|nodded|tilted (?:his|her) head)\.[ \t]*')
ANSWER_BEAT = re.compile(rf'(?P<name>{REPORT_NAME}) (?:looked|glared|smiled) at (?:him|her)\.[ \t]*')
DEAL_CLOSED = re.compile(r'\b(?:done|agreed|deal)[.!]$',re.I)
RELIEF = re.compile(
    rf'(?P<name>{REPORT_NAME}) (?:wiped (?:the )?sweat|exhaled|let out (?:a|an) (?:sigh|breath))\b')
ONE_MORE = re.compile(r"(?:wait[.!][ \t]*)?I (?:want|need) (?:one more|another) [^.!?]{3,70}[.!]",re.I)
FURTHER_THOUGHT = re.compile(rf'(?:Then )?(?P<name>{REPORT_NAME}) (?:had a thought|thought of something)\.[ \t]*')
PROTEST = re.compile(r'(?:oh,?[ \t]+)?come on[!?.]',re.I)
PROTEST_BEAT = re.compile(
    rf'[ \t]+(?P<name>{REPORT_NAME}) (?:let out|uttered) (?:a string of (?:colorful )?curses|a curse)\.')
ACKNOWLEDGES_WARNING = re.compile(r'I (?:know|understand)[.!]',re.I)
NODS = re.compile(rf'(?P<name>{REPORT_NAME}) nodded\.')
WARNING = re.compile(
    r"\bif you [^.!?;]{3,85},?[ \t]+you(?:[’\x27]ll| will| might| may) [^.!?;]{0,55}(?:recover|regret|lose)\b",re.I)
PERSPECTIVE = re.compile(rf"(?P<name>{REPORT_NAME}) (?:didn[’\x27]t care|understood|knew what that meant)\.")

SELLER_REACTION = re.compile(rf'(?P<name>{REPORT_NAME}) stared at (?:him|her)\b')
SELLER_TAG = re.compile(r'[ \t]*(?P<pronoun>he|she) said\.[ \t]*',re.I)
SELLER_CONTINUES = re.compile(
    r'(?P<pronoun>He|She) shook (?:his|her) head, (?:smiling|grinning) [a-z]+ly\.[ \t]*')
PARTING_BEAT = re.compile(
    rf'(?P<pronoun>He|She) patted (?P<name>{REPORT_NAME}) on the (?:back|shoulder) and left\.[ \t]*')
DELIVERS_TERMS = re.compile(
    r"\bI(?:[’\x27]ll| will) (?:give you|send you|draw up|write up) [^.!?]+",re.I)
SIGNING_WORDS = re.compile(r'\b(?:contract|agreement|paperwork)\b',re.I)
SIGNING_CONDITION = re.compile(
    r"\bI(?:[’\x27]ll| will) only sign (?:if|once|after)\b|\bbefore I sign\b",re.I)
FINAL_ACK = re.compile(r'(?:yes|yeah|all right|right)(?:, (?:yes|yeah|right))?,',re.I)
ACK_BEAT = re.compile(rf'[ \t]+(?P<name>{REPORT_NAME}) waved (?:a|his|her) hand\b')


def participant(sequence, scene, match):
    if match:
        owners = addressed_owners(match['name'],sequence.names(scene))
        if len(owners)==1:
            return next(iter(owners))


def opens_bargain(sequence,pos,scene,row):
    buyer = sequence.owner(row)
    if not buyer or row.quotes[0].get('basis')!='explicit_reporting_clause' or not DEMAND.fullmatch(row.words()):
        return
    shock,items,echo,why,counter = (sequence.row(pos+i,scene,1) for i in range(1,6))
    if not (shock and DISBELIEF.fullmatch(shock.words()) and bare(items) and bare(echo) and bare(why) and counter
            and ITEMS.fullmatch(items.words()) and (word:=ECHO_ITEM.fullmatch(echo.words()))
            and word[1].casefold() in {part.casefold() for part in ITEM.findall(items.words())}
            and BENEFICIARY.fullmatch(why.words())):
        return
    seller = participant(sequence,scene,STARTLED_SELLER.fullmatch(shock.before))
    if (seller and seller!=buyer and seller==participant(sequence,scene,RECIPIENT_REACTION.match(counter.before))
            and (proof:=sequence.proof(pos,pos+5,scene,{seller,buyer}))):
        yield [*assignments(seller,shock,echo),*assignments(buyer,items,why)],proof,()


def rejects_offer(sequence,pos,scene,row):
    prior = sequence.row(pos-1,scene,2)
    counter = sequence.row(pos+1,scene,1)
    declined = sequence.row(pos-2,scene,1)
    if (prior and WAIT.fullmatch(prior.words(0)) and COUNTEROFFER.search(prior.words())
            and counter and NEGOTIATE.search(counter.words())
            and declined and EARLIER_REFUSAL.fullmatch(declined.words())):
        buyer = participant(sequence,scene,REFUSES_BY_NAME.fullmatch(declined.before))
        seller = participant(sequence,scene,CALLS_AFTER.fullmatch(prior.before))
        if (buyer and seller and buyer!=seller and seller==participant(sequence,scene,RELUCTANCE.match(counter.before))
                and (proof:=sequence.proof(pos-2,pos+1,scene,{buyer,seller}))):
            yield assignments(buyer,row),proof,()
    asked = sequence.row(pos-1,scene,1)
    leaving = sequence.text(pos-2) or ''
    follows = sequence.text(pos+1) or ''
    if asked and asked.quotes[0].get('basis')=='explicit_reporting_clause' and APPEAL.match(asked.words()):
        buyer = participant(sequence,scene,STARTS_LEAVING.fullmatch(leaving))
        seller = sequence.owner(asked)
        if (buyer and seller and buyer!=seller and seller==participant(sequence,scene,FOLLOWS_AGAIN.fullmatch(follows))
                and (proof:=sequence.proof(pos-2,pos+1,scene,{buyer,seller}))):
            yield assignments(buyer,row),proof,()


def reasserts_terms(sequence,pos,scene,row):
    offer,question = (sequence.row(pos+i,scene,2) for i in (-1,1))
    response = sequence.row(pos+2,scene,1)
    if (not offer or not question or not response or response.before.strip()
            or not STEADY_AFFIRMATION.fullmatch(response.words()) or not SERIOUS.fullmatch(question.words(0))
            or not NUMERIC_OFFER.search(question.words())):
        return
    if any(r.quotes[0].get('basis')!='explicit_reporting_clause' for r in (offer,question)):
        return
    buyer = participant(sequence,scene,WEIGHS_OFFER.fullmatch(response.after.strip()))
    seller = offer.quotes[0]['speaker']
    if (buyer and seller and buyer!=seller and seller==question.quotes[0]['speaker']
            and (proof:=sequence.proof(pos-1,pos+1,scene,{seller,buyer}))):
        # The buyer's reflection can mention a third person as a beneficiary.
        if ending:=_uninterrupted_proof((response.block,),sequence.manual):
            yield assignments(buyer,row,response),proof+ending,()


def closes_deal(sequence,pos,scene,row):
    consent,commits,relief = (sequence.row(pos+i,scene,1) for i in range(1,4))
    if (not consent or consent.after.strip() or not CONFIRMS.fullmatch(consent.words())
            or not bare(commits) or not THEN_COMMITS.fullmatch(commits.words())
            or not relief or not DEAL_CLOSED.search(relief.words())):
        return
    buyer = participant(sequence,scene,ASK_BEAT.fullmatch(row.before))
    seller = participant(sequence,scene,ANSWER_BEAT.fullmatch(consent.before))
    if (buyer and seller and buyer!=seller and seller==participant(sequence,scene,RELIEF.match(relief.before))
            and (proof:=sequence.proof(pos,pos+3,scene,{buyer,seller}))):
        yield [*assignments(buyer,row,commits),*assignments(seller,consent)],proof,()


def asks_more(sequence,pos,scene,row):
    relief = sequence.row(pos-1,scene,1)
    protest = sequence.row(pos+1,scene,2)
    if (not relief or not DEAL_CLOSED.search(relief.words()) or not protest or not PROTEST.fullmatch(protest.words(0))):
        return
    buyer = participant(sequence,scene,FURTHER_THOUGHT.fullmatch(row.before))
    seller = participant(sequence,scene,RELIEF.match(relief.before))
    beat = PROTEST_BEAT.match(protest.text,protest.parts[0]['end'],protest.parts[1]['start'])
    if (buyer and seller and buyer!=seller and seller==participant(sequence,scene,beat)
            and (proof:=sequence.proof(pos-1,pos+1,scene,{buyer,seller}))):
        yield assignments(buyer,row),proof,()


def asks_for_space(sequence,pos,scene,row):
    prior = sequence.row(pos-3,scene,2)
    assent,echo = (sequence.row(pos+i,scene,1) for i in (-2,-1))
    surrender = sequence.row(pos+1,scene,2)
    if (not prior or not assent or not bare(echo) or not UNEXPECTED_REFUSAL.fullmatch(echo.words())
            or not surrender or not GIVES_IN.search(surrender.words(0))):
        return
    buyer = participant(sequence,scene,REFUSES_BY_NAME.fullmatch(assent.before))
    seller = participant(sequence,scene,CONCESSION_BEAT.fullmatch(surrender.before))
    tag = NAMED_RETORT.fullmatch(prior.text,prior.parts[0]['end'],prior.parts[1]['start'])
    if (buyer and seller and buyer!=seller and seller==participant(sequence,scene,tag)
            and (proof:=sequence.proof(pos-3,pos+1,scene,{buyer,seller}))):
        yield assignments(buyer,row),proof,()


def acknowledges_advice(sequence,pos,scene,row):
    advice = sequence.row(pos-1,scene,2)
    if (not advice or advice.quotes[0].get('basis')!='explicit_reporting_clause'
            or not WARNING.search(advice.words())):
        return
    buyer = participant(sequence,scene,NODS.fullmatch(sequence.text(pos-2) or ''))
    seller = advice.quotes[0]['speaker']
    if (buyer and seller and buyer!=seller
            and buyer==participant(sequence,scene,PERSPECTIVE.match(sequence.text(pos+1) or ''))
            and (proof:=sequence.proof(pos-2,pos+1,scene,{buyer,seller}))):
        yield assignments(buyer,row),proof,()


def draws_up_contract(sequence,pos,scene,row):
    first,continues = sequence.row(pos-2,scene,2),sequence.row(pos-1,scene,1)
    customer,ack = sequence.row(pos+1,scene,1),sequence.row(pos+2,scene,1)
    if (not first or not continues or not bare(customer) or not SIGNING_CONDITION.search(customer.words())
            or not ack or not FINAL_ACK.fullmatch(ack.words())):
        return
    parting = PARTING_BEAT.fullmatch(row.before)
    transition = SELLER_CONTINUES.fullmatch(continues.before)
    tag = SELLER_TAG.fullmatch(first.text,first.parts[0]['end'],first.parts[1]['start'])
    buyer = participant(sequence,scene,parting)
    seller = participant(sequence,scene,SELLER_REACTION.match(first.before))
    if (buyer and seller and buyer!=seller and seller==participant(sequence,scene,ACK_BEAT.match(ack.after))
            and tag and transition
            and tag['pronoun'].casefold()==transition['pronoun'].casefold()==parting['pronoun'].casefold()
            and compatible(sequence.roles[seller],tag['pronoun'].casefold())
            and (proof:=sequence.proof(pos-2,pos+2,scene,{buyer,seller}))):
        yield [*assignments(seller,row),*assignments(buyer,customer)],proof,()


def bargaining_turns(sequence):
    for pos,group in sequence.turns.items():
        if len(group)!=1:
            continue
        scene = group[0]['scene']
        row = sequence.row(pos,scene,1)
        if not row or (row.after.strip() and group[0].get('basis')!='explicit_reporting_clause'):
            continue
        words = row.words()
        if DEMAND.fullmatch(words):
            yield from opens_bargain(sequence,pos,scene,row)
        elif bare(row) and NO.fullmatch(words):
            yield from rejects_offer(sequence,pos,scene,row)
        elif bare(row) and CONDITION.fullmatch(words):
            yield from reasserts_terms(sequence,pos,scene,row)
        elif CONFIRM_DEAL.fullmatch(words):
            yield from closes_deal(sequence,pos,scene,row)
        elif ONE_MORE.fullmatch(words):
            yield from asks_more(sequence,pos,scene,row)
        elif bare(row) and DISMISSAL.match(words):
            yield from asks_for_space(sequence,pos,scene,row)
        elif bare(row) and ACKNOWLEDGES_WARNING.fullmatch(words):
            yield from acknowledges_advice(sequence,pos,scene,row)
        elif DELIVERS_TERMS.match(words) and SIGNING_WORDS.search(words):
            yield from draws_up_contract(sequence,pos,scene,row)


DECLINES_TO_LISTEN = re.compile(r"(?:I )?don[’\x27]t care[.!]", re.I)
WALKS_WITH_LISTENER = re.compile(rf'[ \t]*(?P<name>{REPORT_NAME}) (?:sidled up|walked up|fell into step) next to (?:him|her)\.[ \t]*')
LISTENER_KEEPS_WALKING = re.compile(rf"(?P<name>{REPORT_NAME}) (?:certainly )?wasn[’\x27]t slowing for (?:him|her)\.")
GETS_TO_THE_POINT = re.compile(r"\bI didn[’\x27]t just come to congratulate you[,.!]", re.I)
HAS_A_SITUATION = re.compile(r'\bI have (?:a bit of )?a[.… \t]+situation\?', re.I)
OFFERS_A_TREASURE = re.compile(r"I[’\x27]ll give you an? [A-Z]-rank (?:[A-Z][a-z]+ )?treasure[!.]")
STOPS_FOR_THE_OFFER = re.compile(rf'(?P<name>{REPORT_NAME}) stopped, looked at (?:him|her) sideways\.[ \t]*')
SETS_A_TIME_LIMIT = re.compile(r'you have (?:thirty|twenty|ten|five|\d+) seconds[.!]', re.I)
REPORTS_A_FEUD = re.compile(r"excellent[!.][ \t]+so\b.*\bI[’\x27]ve got this feud\b", re.I)
SELLER_SWALLOWS = re.compile(rf'[ \t]*(?P<name>{REPORT_NAME}) swallowed\.[ \t]*')
LICKS_LIPS_BEFORE_CLOSING = re.compile(r'(?:He|She) licked (?:his|her) lips\.[ \t]*')
RESUMES_OFFER = re.compile(r'long story short,\s+.*\bwhat do you say\?', re.I)
SELLER_WORRIES = re.compile(rf'But (?P<name>{REPORT_NAME}) was looking ready to tear (?:his|her) hair out\.')


def follows_witnessed_request_and_counteroffer(sequence, pos, scene, refusal):
    approaches, hints, offer, listens, feud, resumes = (sequence.row(pos + step, scene, count)
        for step, count in ((-2,2), (-1,2), (1,1), (2,1), (3,2), (4,1)))
    if (not bare(refusal) or not approaches or not hints or not offer or not listens or not feud or not resumes
            or not GETS_TO_THE_POINT.search(hints.words(0)) or not HAS_A_SITUATION.search(hints.words())
            or not OFFERS_A_TREASURE.match(offer.words()) or not SETS_A_TIME_LIMIT.fullmatch(listens.words())
            or not REPORTS_A_FEUD.match(feud.words(0)) or not RESUMES_OFFER.fullmatch(resumes.words())
            or not LICKS_LIPS_BEFORE_CLOSING.fullmatch(resumes.before) or resumes.after.strip()):
        return
    seller = participant(sequence, scene, WALKS_WITH_LISTENER.fullmatch(gap(approaches)))
    buyer = participant(sequence, scene, STOPS_FOR_THE_OFFER.fullmatch(listens.before))
    confirms = participant(sequence, scene, SELLER_WORRIES.match(sequence.text(pos + 7) or ''))
    if (seller and buyer and seller != buyer and seller == confirms
            and buyer == participant(sequence, scene, LISTENER_KEEPS_WALKING.search(hints.before))
            and seller == participant(sequence, scene, SELLER_SWALLOWS.fullmatch(gap(feud)))
            and (proof := sequence.proof(pos - 2, pos + 4, scene, {seller, buyer}, narrated_transitions=True))):
        confirmation = _uninterrupted_proof((sequence.blocks[pos + 7],), sequence.manual)
        if confirmation:
            yield [*assignments(buyer, refusal), *assignments(seller, resumes)], proof + confirmation, ()


def witnessed_refusals_and_counteroffers(sequence):
    for pos, group in sequence.turns.items():
        scene = group[0]['scene']
        if (row := sequence.row(pos, scene, 1)) and DECLINES_TO_LISTEN.fullmatch(row.words()):
            yield from follows_witnessed_request_and_counteroffer(sequence, pos, scene, row)
