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
