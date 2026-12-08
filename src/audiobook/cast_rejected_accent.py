"""A bare rejected accent must not be accepted again under an equivalent label."""
import re


REVISION = 1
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


def rejects(feedback, culture):
    if (feedback.get('about'), feedback.get('decision')) != ('previous_actor', 'rejected'):
        return False
    comment = feedback.get('comment', '')
    if not isinstance(comment, str):
        return False
    comment = comment.strip().strip('.!')
    if not comment:
        return False
    explicit = [m['label'] for pattern in BANS for m in pattern.finditer(comment)]
    if explicit:
        return any(matches_region(unwanted,culture) for unwanted in explicit)
    if REQUEST.search(comment):
        return False
    comment = re.sub(r'^(?:sounds?|sounding|too)\s+', '', comment, flags=re.I)
    if len(comment.split()) > 3 or comment.casefold() in QUALITY_ONLY:
        return False
    return matches_region(comment,culture)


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
