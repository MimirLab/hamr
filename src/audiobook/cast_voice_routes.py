"""Turn explicit casting cues into concise instructions for the actor reference."""
from dataclasses import dataclass
import re


@dataclass(frozen=True)
class PronunciationRoute:
    aliases: tuple[str, ...]
    instruction: str


# Each route describes a selected interpretation. Archive recordings informed the
# cues and are not conditioning assets. See the Literary Voice Atlas in docs/CAST.md.
PRONUNCIATION = {
    'pacific-northwest': PronunciationRoute(('pacific northwest', 'washington state', 'seattle'),
        'Speak Pacific Northwest American English. Pronounce the r clearly in words such as door and chair.'),
    'boston': PronunciationRoute(('boston', 'eastern new england'),
        'Speak Boston-area New England English. Use a broad vowel in guard and lightly release the r in door and chair.'),
    'dublin': PronunciationRoute(('dublin',),
        'Speak Dublin Irish English with gently pronounced r sounds and dental t and d for selected th sounds.'),
    'galway': PronunciationRoute(('galway', 'western irish english'),
        'Speak western Irish English with clearly sounded r and a connected, lilting rhythm.'),
    'edinburgh': PronunciationRoute(('edinburgh',),
        'Speak Edinburgh Scottish English. Give selected r sounds a light tap and keep lexical stresses clear.'),
    'hyderabad': PronunciationRoute(('hyderabad',),
        'Speak native Hyderabad English with clearly separated syllables and deliberate consonants.'),
}


def pronunciation_route(text):
    matches = [identifier for identifier,route in PRONUNCIATION.items() if any(
        re.search(r'(?<!\w)'+re.escape(alias)+r'(?!\w)',text,re.I) for alias in route.aliases)]
    return matches[0] if len(matches)==1 else None


BODY_DIRECTIONS = {
    'giant-demon': 'Give the vowels a cavernous, unsettling ring and a solid voiced core. Keep consonants clear.',
    'orc': 'Carry a large, dense vocal weight in the vowels. Let the edges sound rough and keep each word clear.',
}

CHILD_DIRECTION = 'Use the lighter vocal weight of a child. Let vowels stay clear and pitch move freely with thought.'

WARRIOR_DIRECTION = ('Keep the voice down in a deep speaking register even under emphasis. '
                     'Give stressed vowels a dark solid core with controlled grain. '
                     'Use compact phrases, distinct consonants and firm downward endings.')
DEEP_WARRIOR = re.compile(r'\b(?:deep(?:-voiced)? warrior|warrior with a deep (?:speaking )?voice)\b',re.I)
