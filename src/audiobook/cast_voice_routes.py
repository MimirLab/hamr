"""Turn explicit casting cues into concise instructions for the actor reference."""
from dataclasses import dataclass
from pathlib import Path
import re

from .core import loadjson


CREATURE_FRAMES = loadjson(Path(__file__).with_name('cast_creature_frames.json'))


def creature_key(text):
    return re.sub(r'[-\u2011\s]+','-',text.strip().casefold())


def creature_aliases(frames):
    names = {}
    for name,frame in frames.items():
        for label in (name,*frame.get('aliases',()),*frame.get('spellings',())):
            alias = creature_key(label)
            if names.setdefault(alias,name)!=name:
                raise ValueError(f'Creature form {label!r} points to more than one frame.')
    return names


CREATURE_ALIASES = creature_aliases(CREATURE_FRAMES)
CREATURE_SPELLINGS = {creature_key(spelling):name for name,frame in CREATURE_FRAMES.items()
                      for spelling in frame.get('spellings',())}


def creature_direction(frame, fixed):
    """Express the creature's acoustics through properties open to direction."""
    return ' '.join(cue for dimension,cue in CREATURE_FRAMES[frame]['cues'].items()
                    if dimension not in fixed)


@dataclass(frozen=True)
class PronunciationRoute:
    aliases: tuple[str, ...]
    instruction: str


# Each route describes a selected interpretation. Archive recordings informed the
# cues and are not conditioning assets. See the Literary Voice Atlas in docs/CAST.md.
PRONUNCIATION = {
    'general-american': PronunciationRoute(('general american', 'american english', 'american pronunciation',
                                           'american accent'),
        'Pronounce the r after vowels in words such as door, car, and first.'),
    'pacific-northwest': PronunciationRoute(('pacific northwest', 'washington state', 'seattle', 'inland northwest'),
        'Pronounce the r clearly in words such as door and chair.'),
    'boston': PronunciationRoute(('boston', 'eastern new england'),
        'Use a broad vowel in guard and lightly release the r in door and chair.'),
    'dublin': PronunciationRoute(('dublin',),
        'Use gently pronounced r sounds and dental t and d for selected th sounds.'),
    'galway': PronunciationRoute(('galway', 'western irish english'),
        'Use clearly sounded r and a connected, lilting rhythm.'),
    'edinburgh': PronunciationRoute(('edinburgh',),
        'Give selected r sounds a light tap and keep lexical stresses clear.'),
    'hyderabad': PronunciationRoute(('hyderabad',),
        'Use clearly separated syllables and deliberate consonants.'),
    'indian-english': PronunciationRoute(('indian english', 'indian accent', 'india'),
        'Keep each syllable clear and give selected t and d sounds a light tongue-tip curl.'),
    'mexican-english': PronunciationRoute(('mexican spanish', 'mexican english', 'mexican accent', 'mexico'),
        'Keep the vowels clear and steady, with a light single tap on selected r sounds.'),
    'nigerian-english': PronunciationRoute(('nigerian english', 'nigerian accent', 'nigeria'), ''),
}


def pronunciation_route(text):
    matches = {identifier for identifier,route in PRONUNCIATION.items() if any(
        re.search(r'(?<!\w)(?<!non-)'+re.escape(alias)+r'(?!\w)',text,re.I) for alias in route.aliases)}
    if matches & {'pacific-northwest','boston'}:
        matches.discard('general-american')
    if 'hyderabad' in matches:
        matches.discard('indian-english')
    return next(iter(matches)) if len(matches)==1 else None


BODY_DIRECTIONS = {
    'giant-demon': {'resonance':'Give the vowels a cavernous resonance and keep consonants clear.',
                   'texture':'Give the tone an unsettling ring over a solid voiced core.'},
    'minotaur': {'resonance':'Let the voice fill each vowel with solid weight.',
                 'articulation':'Give the vowels broad, deliberate shapes and leave the word endings clear.'},
    'lich': {'resonance':'Let the vowels ring in a hollow space around a clear voice.',
             'texture':'Keep a dry, spare edge through the whole phrase.',
             'articulation':'Place the consonants with quiet, exact precision.'},
    'orc': {'resonance':'Carry a large, dense vocal weight in the vowels.',
            'texture':'Let the edges sound rough and keep each word clear.'},
}

CHILD_DIRECTION = 'Use the lighter vocal weight of a child. Let vowels stay clear and pitch move freely with thought.'

WARRIOR_DIRECTION = ('Keep the voice down in a deep speaking register even under emphasis. '
                     'Give stressed vowels a dark solid core with controlled grain. '
                     'Use compact phrases, distinct consonants and firm downward endings.')
DEEP_WARRIOR = re.compile(r'\b(?:deep(?:-voiced)? warrior|warrior with a deep (?:speaking )?voice)\b',re.I)
STOIC_WARRIOR = re.compile(r'\bstoic (?:warrior|barbarian)\b',re.I)
STOIC_PRESENCE = ('Keep a solid, centered tone and quiet authority. Put weight on the few words that matter '
                  'and leave room for warmth and uncertainty.')
