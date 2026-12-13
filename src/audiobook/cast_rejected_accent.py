"""A bare rejected accent must not be accepted again under an equivalent label."""
import re


REVISION = 2
ACCENT_LABELS = (
    (('uk', 'british', 'britain', 'united kingdom'),
     ('uk', 'british', 'britain', 'united kingdom', 'england', 'english', 'rp',
      'received pronunciation', 'london', 'cockney', 'scottish', 'scotland', 'edinburgh',
      'welsh', 'wales', 'northern irish')),
    (('english', 'england'), ('english', 'england', 'british', 'rp', 'received pronunciation', 'london', 'cockney')),
    (('scottish', 'scotland'), ('scottish', 'scotland', 'edinburgh', 'glasgow')),
    (('welsh', 'wales'), ('welsh', 'wales')),
    (('rp', 'received pronunciation'), ('rp', 'received pronunciation')),
    (('us', 'usa', 'american', 'united states'), ('us', 'usa', 'american', 'united states')),
)
QUALITY_ONLY = {'old', 'flat', 'quiet', 'loud', 'echo', 'echoey', 'boring', 'dull', 'robotic', 'deep',
                'young', 'older', 'too old', 'recording', 'old recording'}
REQUEST = re.compile(r'\b(?:use|make|want|need|give|please|try|without|avoid|not|no|missing|lacks?|instead)\b', re.I)
BOILERPLATE = re.compile(r'\b(?:speak|speaking|use|a|an|the|with|when|standard|general|accent|clearly|audible|slight|pronunciation)\b', re.I)
REGION = r"[^\W\d_]+(?:[ '-][^\W\d_]+){0,5}?"
BANS = (
    re.compile(r"\b(?:do not|don[’']t|must not|should not)\s+(?:use|give|keep|choose)\s+(?:an?\s+)?(?P<label>"+REGION+r')\s+accent\b',re.I),
    re.compile(r'\bavoid\s+(?:an?\s+)?(?P<label>'+REGION+r')\s+accent\b',re.I),
    re.compile(r'^no\s+(?:an?\s+)?(?P<label>'+REGION+r')\s+accent\s*,?\s*please[.!]*$',re.I),
)


def label(text):
    words = BOILERPLATE.sub(' ', ' '.join(re.findall(r"[^\W\d_]+", text.casefold()))).split()
    # English is a language word when another regional label accompanies it.
    if len(words) > 1:
        words = [w for w in words if w != 'english']
    return ' '.join(words)


def resolve(feedback):
    """Replay only accent directions. A later unrelated review leaves them intact."""
    from .cast_missing_accent import requested_missing_accent

    desired, excluded = None, []
    if (feedback.get('about'), feedback.get('decision')) != ('previous_actor', 'rejected'):
        return desired, excluded
    for row in (*feedback.get('history', ()), feedback):
        comment = row.get('comment')
        if not isinstance(comment, str) or not comment.strip():
            continue
        events = [(m.start(), m['label']) for pattern in BANS for m in pattern.finditer(comment)]
        direction = requested_missing_accent({**feedback, 'comment':comment})
        if direction:
            events.append((direction['comment_span']['start'], None))
        elif not events and not REQUEST.search(comment) and (row is feedback or row.get('choice')=='reject'):
            name = re.sub(r'^(?:sounds?|sounding|too)\s+', '', comment.strip().strip('.!'), flags=re.I)
            if len(name.split()) <= 3 and name.casefold() not in QUALITY_ONLY:
                events.append((0,name))
        for _, ban in sorted(events, key=lambda event:event[0]):
            if ban is None:
                desired = direction
                if row is not feedback:
                    desired = {**desired, 'review_id':row['id']}
                excluded = [old for old in excluded if not matches_region(old, desired['direction'])]
            else:
                excluded.append(ban)
                if desired and matches_region(ban, desired['direction']):
                    desired = None
    return desired, excluded


def rejects(feedback, culture):
    return any(matches_region(ban,culture) for ban in resolve(feedback)[1])


def matches_region(unwanted, culture):
    unwanted, proposed = label(unwanted), label(culture)
    if not unwanted or not proposed:
        return False
    for names, covered in ACCENT_LABELS:
        names = {label(x) for x in names}
        covered = {label(x) for x in covered}
        if unwanted in names:
            if label('us') in names and re.match(r'^(?:north|south|central|latin) american\b', proposed):
                return False
            return any(re.search(r'(?<!\w)' + re.escape(x) + r'(?!\w)', proposed) for x in covered if x)
    return bool(re.search(r'(?<!\w)' + re.escape(unwanted) + r'(?!\w)', proposed))
