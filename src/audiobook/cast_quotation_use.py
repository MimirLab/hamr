"""Recognize quoted material that belongs to the surrounding prose."""
import re

from .dialogue_identity import PERSON_TOKEN, person_name


MENTION = re.compile(
    r'\b(?:the|a|an|his|her|their|its)\s+'
    r'(?:word|term|phrase|name|nickname|title|label|caption|expression|initials|inscription)\s*$',
    re.I,
)
VOCAL = re.compile(
    r'\b(?:say|says|said|speak|spoke|read|repeat\w*|pronounc\w*|'
    r'utter\w*|recit\w*|call\w*|whisper\w*|shout\w*|murmur\w*)\b',
    re.I,
)
COMPARISON = re.compile(
    r'\b(?:as if|as though|in the way)\s+(?:[^.!?;,:“”"\n]{1,76}?)\s+'
    r'(?:would|might|could)\s+(?:say|ask|reply|whisper)\s*$', re.I,
)
NOUN_LEAD = re.compile(
    r'\b(?:that|with|of|to|at|from|beside|near|named|known as|saw|met|called|heard from|because|although)\s+$',
    re.I,
)
FIRST_NAME = re.compile(r"(?<![\w’'])([A-Z][\w’'-]*)\s+$")
LAST_NAME = re.compile(r"^\s+([A-Z][\w’'-]*)(?=\s|[’',.;!?:]|$)")
REPORT_WORD = r"[^\W\d_]+(?:[.’'-][^\W\d_]+)*\.?"
UNCERTAIN_REPORT = (
    rf'\bwhether\s+(?:{REPORT_WORD}\s+){{1,8}}?'
    r'(?:said|say|says|asked|ask|answered|answer|replied|reply|whispered|whisper|'
    r'murmured|murmur|cried|cry|shouted|shout|exclaimed|exclaim)'
    r'(?:\s+[a-z]+ly)?\s*[:,]?\s*'
)
QUESTIONED_SPEECH = re.compile(UNCERTAIN_REPORT+r'$',re.I)
QUOTED_ALTERNATIVE = re.compile(r'\s*[,;]?\s+or\s+(?:(?:only|just|simply)\s+|'+UNCERTAIN_REPORT+r')?',re.I)
INDIRECT_REPORT = re.compile(
    rf'\b{PERSON_TOKEN}(?: {PERSON_TOKEN}){{0,2}}[ \t]+(?:said|wrote|explained|remarked)[ \t]+'
    r'(?:that[ \t]+)?(?:he|she|they)[ \t]*$')
REFLECTIVE_LEAD = re.compile(
    r'(?:^|(?<=[.!?])[ \t]+)(?P<subject>He|She|They)[ \t]+'
    r'(?:(?:had[ \t]+)?(?:thought|knew|remembered|wondered|felt|doubted|realized|realised|believed)'
    r'|(?:was|were|had been)[ \t]+(?:(?:[a-z]+ly|never|not|always)[ \t]+){0,3}'
    r'(?:concerned|worried|sure|afraid|certain|convinced|curious|uncertain|bothered|resigned))'
    r'\b[^.!?;:“”"\r\n]{0,110}\.[ \t]*$')
CITED_AFTERTHOUGHT = re.compile(
    r'[ \t]*,?[ \t]+(?:and (?:all that|so on|the like)|as the (?:saying|proverb|adage) (?:goes|went))\.'
    r'[ \t]+(?P<subject>He|She|They)[ \t]+'
    r'(?:(?:just|still|only|always|never|[a-z]+ly)[ \t]+){0,3}'
    r'(?:wanted|thought|knew|remembered|wondered|felt|hoped|decided|doubted|believed|wished)\b')


GESTURE_AS_SPEECH = re.compile(
    r'\b(?:shrugged|nodded|winked|gestured|shook (?:his|her|their) head)'
    r'(?:[ \t]+[a-z]+ly)?[ \t]+as (?:if|though)[ \t]+saying[ \t]*[:,]?[ \t]*$',re.I)
ABOUT_TO_SPEAK = re.compile(
    r'\b(?P<actor>I|he|she|they|we)[ \t]+(?:was|were)[ \t]+about to '
    r'(?:say|ask|reply|answer|whisper)[ \t]*[:,]?[ \t]*$',re.I)
WITHHELD_SPEECH = re.compile(
    r'[ \t]*,?[ \t]+but[ \t]+(?P<actor>I|he|she|they|we)[ \t]+'
    r'(?:(?:didn[’\x27]t|did not)[ \t]+(?:need to|say it)|kept quiet|thought better of it)'
    r'[ \t]*(?=[.!?]|$)',re.I)
LABEL_INTRODUCTION = re.compile(
    rf'\b(?:what[ \t]+(?:he|she|they|{PERSON_TOKEN}(?: {PERSON_TOKEN}){{0,2}})[ \t]+called'
    r'|(?:decided|chose|preferred)[ \t]+to[ \t]+call[ \t]+(?:it|this|that)'
    r'|meant)[ \t]+$')
LABEL_PREDICATE = re.compile(
    r'[ \t]+(?:now[ \t]+(?:was|were)|(?:was|were)[ \t]+now)[ \t]+'
    r'(?:little more than|no more than|nothing but|just|only)\b',re.I)
LABEL_CONTENT = re.compile(r"[^\W_]+(?:[-’'][^\W_]+)*(?:[ \t]+[^\W_]+(?:[-’'][^\W_]+)*){0,7}[.]?")
READS_OR_RECEIVES_MESSAGE = re.compile(
    r'\b(?:got|received|opened|checked|read|looked at) (?:a|an|the|his|her|their|my) '
    r'(?:(?:new|written|text) )?(?P<medium>message|letter|note|text|email|e-mail)\b',re.I)
WRITTEN_SIGN_OFF = re.compile(
    rf'[ \t]*That was (?:(?:actually|exactly|precisely|literally) )?how '
    rf'(?:he|she|they|{PERSON_TOKEN}(?:[ \t]+{PERSON_TOKEN}){{0,2}}) '
    r'(?:closed|ended|finished|signed off) (?:his|her|their|the) '
    r'(?P<medium>message|letter|note|text|email|e-mail)[.!]')
AUDIBLE_DELIVERY = re.compile(
    r'\b(?:voicemail|voice message|audio message|audio recording|'
    r'(?:read|repeated|recited|said)\b[^.!?\n]{0,65}\b(?:aloud|out loud)|'
    r'(?:came|received|heard|played)\b[^.!?\n]{0,50}\b(?:over|through|on) the (?:radio|speaker|phone))\b',re.I)


def embedded_prose(text, start, end):
    '''Return a same-paragraph witness that the quote describes wording or withheld speech.'''
    left = text[max(0,start-140):start].rsplit('\n\n',1)[-1]
    right = text[end:end+120].split('\n\n',1)[0]
    if gesture:=GESTURE_AS_SPEECH.search(left):
        return 'unspoken',start-len(left)+gesture.start(),end
    if ((intro:=ABOUT_TO_SPEAK.search(left)) and (denial:=WITHHELD_SPEECH.match(right))
            and intro['actor'].casefold()==denial['actor'].casefold()):
        return 'unspoken',start-len(left)+intro.start(),end+denial.end()
    if not LABEL_CONTENT.fullmatch(text[start+1:end-1]):
        return None
    if label:=LABEL_INTRODUCTION.search(left):
        return 'quoted_label',start-len(left)+label.start(),end
    if (text[start] in ("'",'‘') and (description:=LABEL_PREDICATE.match(right))):
        return 'quoted_label',start,end+description.end()
    return None


def written_message_closing(text, start, end):
    """Recognize a quotation that the next paragraph expressly calls the written sign-off."""
    paragraph_end = text.find('\n\n',end)
    if paragraph_end<0 or text[end:paragraph_end].strip():
        return None
    if not (sign_off:=WRITTEN_SIGN_OFF.match(text,paragraph_end+2)):
        return None
    separator = text.rfind('\n\n',0,start)
    paragraph_start = separator+2 if separator>=0 else 0
    left = text[paragraph_start:start]
    receipt = next((match for match in READS_OR_RECEIVES_MESSAGE.finditer(left)
                    if match['medium'].casefold()==sign_off['medium'].casefold()),None)
    if receipt and not AUDIBLE_DELIVERY.search(left):
        return 'written_message',paragraph_start+receipt.start(),sign_off.end()


def witness(text, start, end, *, reported_phrases=False, recalled_sayings=False, written_message_closings=False):
    """Return the printed context that identifies a quotation as part of the prose."""
    left = text[max(0,start-120):start].rsplit('\n\n',1)[-1]
    right = text[end:min(len(text),end+65)].split('\n\n',1)[0]
    words = text[start+1:end-1]
    if not words.strip():
        return None
    if written_message_closings and (closing:=written_message_closing(text,start,end)):
        return closing
    if comparison := COMPARISON.search(left):
        return 'comparison', start-len(left)+comparison.start(), end
    if (recalled_sayings and (text[start],text[end-1]) in (("'", "'"),('‘','’'))
            and words.lstrip()[:1].isupper() and len(words.split())>=4
            and (frame:=REFLECTIVE_LEAD.search(left)) and (aside:=CITED_AFTERTHOUGHT.match(right))
            and frame['subject']==aside['subject'] and not VOCAL.search(frame[0])):
        return 'recalled_saying',start-len(left)+frame.start('subject'),end+aside.end()
    if (reported_phrases and (indirect:=INDIRECT_REPORT.search(left)) and words[0].islower()
            and not re.search(r'[.!?:;…]',words) and re.match(r'[ \t]*[.,;!?]',right)):
        return 'reported_phrase',start-len(left)+indirect.start(),end
    if mention := MENTION.search(left):
        clause = left[:mention.start()].rsplit('.',1)[-1]
        if not VOCAL.search(clause):
            return 'mention', start-len(left)+mention.start(), end
    surname = LAST_NAME.match(right)
    if surname and person_name(surname[1]) and not words.endswith('.') and person_name(words.removeprefix('The ')):
        lead = NOUN_LEAD.search(left) or FIRST_NAME.search(left)
        if lead and not VOCAL.search(left[max(0,lead.start()-28):]):
            return 'quoted_name', start-len(left)+lead.start(), end+surname.end()
    return None


def questioned_speech(text, quotations, native_wraps):
    """Anchor quoted possibilities to the actual interrogative or alternative in print."""
    previous_end = 0
    previous_start = None
    for quote in quotations:
        if quote.depth:
            continue
        lower = start = max(previous_end,quote.start-180)
        for boundary in re.finditer('\n\n',text[lower:quote.start]):
            # An exact native PDF line wrap may continue the same clause.
            if lower+boundary.start() not in native_wraps:
                start = lower+boundary.end()
        gap = text[start:quote.start]
        witness_start = None
        if not quote.mixed_delimiters and not quote.continued_at:
            if previous_start is not None and start==previous_end and QUOTED_ALTERNATIVE.fullmatch(gap):
                witness_start = previous_start
            elif match:=QUESTIONED_SPEECH.search(gap):
                witness_start = start+match.start()
        if witness_start is not None:
            yield (quote.start,quote.end),(witness_start,quote.end)
        previous_start,previous_end = witness_start,quote.end


WRITTEN_SURFACE = (r'(?:display|screen|sign|banner|placard|plaque|poster|label|inscription|'
                   r'lettering|caption|notice|marquee|card|sticker|engraving)')
WRITTEN_REPORT = re.compile(
    rf'\b(?:the|a|an|his|her|its|their) (?:[a-z-]+ ){{0,3}}{WRITTEN_SURFACE}'
    r'(?: (?:above|below|over|on|under|at|beside|behind|in) [^.;:!?“”"\n]{1,45}?)?'
    r' (?:read|reads|said|says|showed|shows|displayed|displays)\s*[:,]?\s*$',re.I)
WRITTEN_PRONOUN = re.compile(
    rf'\b(?:there was (?:a|an)|(?:it|this|that) had (?:a|an|the)) {WRITTEN_SURFACE}'
    r'\.[ \t]+It (?:read|reads|said|says|showed|shows)\s*[:,]?\s*$',re.I)
LETTERED_WORDS = re.compile(
    r'\b(?:spelled out|written|printed|painted|engraved) (?:on|across|along|above|into) '
    r'[^.;:!?“”"\n]{1,52}? (?:was|were|read|reads)\s*[:,]?\s*$',re.I)
INSCRIPTION_LABEL = re.compile(
    r"\b(?:paint|letters|writing) (?:off|on|from) the (?:wall|door|sign|plaque)[—–]"
    r"(?P<label>‘[A-Z][A-Z0-9 ,.!?—–]{8,160}[.!?]')(?=[ \t]+[A-Z])")
AUDIBLE_INSCRIPTION_LEAD = re.compile(
    r'\b(?:read|reading|spelled|spelling) (?:aloud|out loud)\b[^.!?\n]{0,100}$',re.I)
AUDIBLE_TAG_AFTER_TEXT = re.compile(
    rf'[ \t]*(?:(?:said|read aloud|read out loud|called|shouted|asked) [\w’\x27-]+|'
    rf'(?:he|she|they|{PERSON_TOKEN}) (?:said|read aloud|read out loud|called|shouted|asked)\b)')
EXPRESSION_LABEL = re.compile(r'\b(?:grinning|smiling|wearing|giving|with) (?:a|an)\s+$',re.I)
EXPRESSION_NOUN = re.compile(r'[ \t]+(?:grin|smile|look|expression|face)\b',re.I)
QUOTED_DEGREE = re.compile(r'(?:a little|a bit|somewhat|rather|quite) [a-z]+',re.I)
DEGREE_RESULT = re.compile(r'[ \t]+(?:still |even )?(?:had|left|kept|made) (?:him|her|them|me|us)\b',re.I)
OBJECT_TITLE = re.compile(
    r'\b(?:a|an|the|his|her|their|its) (?:[\w-]+ ){0,6}'
    r'(?:ship|boat|weapon|armor|armour|breastplate|blade|sword|book|magazine|painting|sculpture|song|dungeon)'
    r' (?:called|named) (?:the )?$',re.I)
NAME_EXPLANATION = re.compile(r'\b(?:it|[a-z ]{1,32}) (?:got|earned|acquired) (?:its|his|her|their) name\.[ \t]*$',re.I)
RANKED_ABILITY = re.compile(
    r'\b(?:used|wielded|unlocked|activated|cast) (?:a |the |his |her |its )?(?:rank|tier|level) #?\d+[ \t]+$',re.I)
NAMED_ABILITY = re.compile(
    r'\b(?:his|her|their|its) (?:[\w-]+ ){0,4}(?:spell|skill|ability)(?:[—–][^.!?;:\n]{4,70})?\.[ \t]*$',re.I)
ABILITY_PREDICATE = re.compile(r'[ \t]+(?:could|can) (?:heal|mend|restore|shield|summon|absorb|repel|create)\b',re.I)
STRATEGY_INTRODUCTION = re.compile(
    r'\b(?:his|her|their|its|my|our) (?:new|chosen|usual|next) (?:[\w-]+ ){0,4}(?:strategy|tactic|plan)\.[ \t]*$',re.I)
PRINT_EDITION = re.compile(r'[^.!?\n]{3,70}, [A-Z][a-z]+ \d{1,2}, \d{4} edition\.?')
EDITION_INTRODUCTION = re.compile(r'\b(?:copy|issue|issue number|edition|volume)\b[^\n]{0,145}\bIt was [ \t]*$',re.I)
ENUMERATED_GROUPS = re.compile(
    r'\b(?:saw|listed|recognized|recognised|noticed|identified) (?:[a-z]+ ){0,5}'
    r'(?:factions|clubs|teams|groups|organizations|organisations|companies|families)\s*[—–:]\s*'
    r"(?:(?:'[^'\n]+'|‘[^’\n]+’)\s*,?\s*)*$",re.I)
SCHEDULE_LEAD = re.compile(r"(?:^|[.!?][ \t]+)(?:'[^'\n]+'|‘[^’\n]+’),?[ \t]+(?:taught|presented|led|hosted) by[ \t]*$")
SCHEDULE_PERSON = re.compile(rf'(?:[A-Z][a-z]+ )?Rank #?\d+ {PERSON_TOKEN}(?: {PERSON_TOKEN}){{0,3}}')
SCHEDULE_TIME = re.compile(r'[ \t]+at (?:noon|midnight|\d{1,2}(?::\d{2})?(?:[ \t]*(?:a\.?m\.?|p\.?m\.?))?)\b',re.I)


def inscription_label(text,start,end):
    for match in INSCRIPTION_LABEL.finditer(text,max(0,start-40),end+8):
        if match.span('label')==(start,end):
            return match
    return None


def printed_quotation(text, start, end, *, mixed_inscriptions=False):
    """Recognize quoted print or cited wording from its grammatical source cue."""
    left = text[max(0,start-220):start].rsplit('\n\n',1)[-1]
    right = text[end:end+85].split('\n\n',1)[0]
    offset = start-len(left)
    if AUDIBLE_TAG_AFTER_TEXT.match(right):
        return None
    if mixed_inscriptions and text[start]=='‘' and text[end-1]=="'":
        if (label:=inscription_label(text,start,end)) and not AUDIBLE_INSCRIPTION_LEAD.search(left):
            return 'quoted_label',label.start(),end
    for cue in (WRITTEN_REPORT, WRITTEN_PRONOUN, LETTERED_WORDS):
        if match:=cue.search(left):
            return 'quoted_label',offset+match.start(),end
    if (text[start],text[end-1]) not in (("'","'"),('‘','’')):
        return None
    words = text[start+1:end-1].strip()
    if (match:=EXPRESSION_LABEL.search(left)) and (noun:=EXPRESSION_NOUN.match(right)):
        return 'quoted_label',offset+match.start(),end+noun.end()
    if QUOTED_DEGREE.fullmatch(words) and (result:=DEGREE_RESULT.match(right)):
        return 'quoted_label',start,end+result.end()
    if PRINT_EDITION.fullmatch(words) and (match:=EDITION_INTRODUCTION.search(left)):
        return 'quoted_label',offset+match.start(),end
    if (match:=ENUMERATED_GROUPS.search(left)) and LABEL_CONTENT.fullmatch(words.rstrip(',')):
        return 'quoted_label',offset+match.start(),end
    if words[:1].isupper() and LABEL_CONTENT.fullmatch(words):
        for cue in (OBJECT_TITLE, NAME_EXPLANATION, RANKED_ABILITY, STRATEGY_INTRODUCTION):
            if match:=cue.search(left):
                return 'quoted_label',offset+match.start(),end
        if (match:=NAMED_ABILITY.search(left)) and (action:=ABILITY_PREDICATE.match(right)):
            return 'quoted_label',offset+match.start(),end+action.end()
    if SCHEDULE_PERSON.fullmatch(words) and (time:=SCHEDULE_TIME.match(right)):
        if match:=SCHEDULE_LEAD.search(left):
            return 'quoted_label',offset+match.start(),end+time.end()
        if not left.strip() and offset>=2:
            prior = text[max(0,offset-200):offset-2].rsplit('\n\n',1)[-1]
            if match:=SCHEDULE_LEAD.search(prior):
                return 'quoted_label',offset-2-len(prior)+match.start(),end+time.end()
    return None
