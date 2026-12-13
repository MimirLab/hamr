"""Extract an explicit request or a missing accent from one rejected-actor comment."""
import re


WORD = r"[^\W\d_]+(?:['’-][^\W\d_]+)*"
ACCENT = rf'(?P<accent>{WORD}(?:\s+{WORD}){{0,6}}?\s+accent)\b'
MISSING_BEFORE = re.compile(r'\b(?:no|lacks?|lacking|missing|without)\s+' + ACCENT, re.I)
MISSING_AFTER = re.compile(ACCENT + r'\s+(?:(?:is|was|seems|remains)\s+)?(?:missing|absent|lacking)\b', re.I)
NOT_A_COMPLAINT = re.compile(
    r"\b(?:do not|does not|don[’']t|must not|should not|avoid|rather than|instead of|no longer|"
    r"want|need|use|prefer|please|should|must|replacement|next voice|if)\b", re.I)
LEADING = re.compile(r'^(?:(?:a|an|the|any|that|her|his|its|their|requested|expected)\s+)+', re.I)
GENERIC = frozenset(('slight subtle strong clear clearly faint audible regional foreign native national '
    'requested expected authentic natural different right correct good real stronger heavier more less '
    'of a an the accent bit hint some recognizable convincing noticeable').split())


REQUESTED = re.compile(r"(?:^|[.!?;\n,])\s*(?:please\s+)?(?:use|try|keep|give (?:him|her|them)|I (?:want|prefer))\s+" + ACCENT, re.I)


def requested_missing_accent(feedback):
    if (feedback.get('about'), feedback.get('decision')) != ('previous_actor', 'rejected'):
        return None
    comment = feedback.get('comment')
    if not isinstance(comment, str):
        return None
    candidates = []
    for pattern in (MISSING_BEFORE, MISSING_AFTER, REQUESTED):
        for match in pattern.finditer(comment):
            before = re.split(r'[.!?;\n]', comment[:match.start()])[-1][-70:]
            if pattern != REQUESTED and (NOT_A_COMPLAINT.search(before) or re.search(r'\bnot\s*$', before, re.I)):
                continue
            if re.match(r'\s*,?\s*please\b', comment[match.end():], re.I):
                continue
            phrase = LEADING.sub('', match['accent']).strip()
            words = re.findall(WORD, phrase.casefold())
            if not set(words) - GENERIC or {'without','not','no','avoid'} & set(words):
                continue
            article = 'an' if phrase[0].casefold() in 'aeiou' else 'a'
            candidates.append({'requested_accent': phrase,
                'direction': f'Use {article} {phrase} when speaking English.',
                'comment_span': {'start': match.start(), 'end': match.end(),
                                 'text': comment[match.start():match.end()]}})
    unique = {c['requested_accent'].casefold(): c for c in candidates}
    return next(iter(unique.values())) if len(unique) == 1 else None
