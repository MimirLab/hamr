"""Source-scoped pronunciation hints and observed name spellings."""
from functools import lru_cache
from pathlib import Path
import re
from lxml import etree
from .core import digest, loadjson
from .source_math import MATH_SPANS

PROTECTED_SPANS = MATH_SPANS | {'note_reference','ruby','hidden'}
SOURCE_WORD = re.compile(r"[A-Za-z]+(?:['’][A-Za-z]+)?|\d+")
WORD = re.compile(r"[a-z]+(?:'[a-z]+)?|\d+")
NAME_SPELLINGS = Path(__file__).with_name('timing_name_spellings.json')
# The exact spoken letter and alternate transcript spellings, checked in
# the original literary context. The first form is the synthesis spelling.
MASKED_LETTER_READINGS = {'L': ('ell','el','elle')}
MASKED_LETTER = re.compile(r'(?i:\b(?:at|from|in|to))[ \t]+(?P<letter>['
                           + ''.join(MASKED_LETTER_READINGS) + r'])(?:—|–|--)(?![\w—–-])')


def words(text):
    return WORD.findall(text.lower().replace('’', "'"))


def masked_letter_spellings(text):
    """Alternate spellings at the exact word site of a printed place initial."""
    sites = {match.start('letter'):match['letter'] for match in MASKED_LETTER.finditer(text)}
    return [[index,spelling,letter.lower()] for index,token in enumerate(SOURCE_WORD.finditer(text))
            if (letter:=sites.get(token.start())) for spelling in MASKED_LETTER_READINGS[letter]]


@lru_cache(maxsize=1)
def name_spelling_groups():
    # The timing lexicon uses matching CMUdict pronunciations. Cambridge
    # also gives the same pronunciations for these two additional pairs.
    groups = [*loadjson(NAME_SPELLINGS)['groups'], ('davies','davis'), ('griffon','gryphon')]
    # CMUdict 74790861 records S AY1 M for both surname spellings.
    groups.append(('sime','syme'))
    # These have the same single CMUdict reading. Philips has two readings.
    groups.append(('phillipps','phillips','philipps'))
    # CMUdict 74790861 records K EY1 L for both words.
    groups.append(('cale','kale'))
    return {name:group for group in groups for name in group}


def pronunciation_roles(role_names):
    """Index printed aliases and the bare surnames of titled cast roles."""
    from .dialogue_identity import TITLES

    index = {}
    for label, actors in role_names.items():
        name = label.casefold().replace('’', "'")
        index.setdefault(name,set()).update(actors)
        name = name.removeprefix('the ')
        index.setdefault(name,set()).update(actors)
        parts = name.split()
        if len(parts)>1 and parts[-2].rstrip('.') in TITLES:
            index.setdefault(parts[-1],set()).update(actors)
    return index


def name_observation_spellings(text):
    """Match verified name spellings at their original word positions."""
    tokens = list(SOURCE_WORD.finditer(text))
    observed_words = [match[0].lower().replace('’',"'") for match in tokens]
    if observed_words!=words(text):
        return []
    names = {}
    groups = name_spelling_groups()
    for index,match in enumerate(tokens):
        start,end = match.span()
        if ((start and (text[start-1].isalnum() or text[start-1]=='_'))
                or (end<len(text) and (text[end].isalnum() or text[end]=='_'))):
            continue
        surface = match[0].replace('’',"'")
        stem = surface.removesuffix("'s")
        name = stem.lower()
        if stem.istitle() and name in groups:
            names[index] = name,surface[len(stem):]
    # Distinct source names stay distinct even when a pronunciation is shared.
    written = {name for name,_ in names.values()}
    return [[index,other+suffix,name+suffix] for index,(name,suffix) in names.items()
            if written.intersection(groups[name])=={name}
            for other in groups[name] if other!=name]


def attribute(node,name,inherit=False):
    for n in ([node,*node.parents] if inherit else [node]):
        if not hasattr(n,'attrs'):continue
        for k,v in n.attrs.items():
            if getattr(k,'namespace',None)=='http://www.w3.org/2001/10/synthesis' and getattr(k,'name',None)==name:return v
        if n.get('ssml:'+name):return n.get('ssml:'+name)
    return None


def linked(document,load):
    entries=[];problems=[]
    for link in document.find_all('link',href=True):
        if 'pronunciation' not in str(link.get('rel','')).split() or link.get('type')!='application/pls+xml':continue
        try:
            raw,path=load(link['href']);root=etree.fromstring(raw,etree.XMLParser(resolve_entities=False,no_network=True))
            if len(raw)>1024*1024 or etree.QName(root).namespace!='http://www.w3.org/2005/01/pronunciation-lexicon' or etree.QName(root).localname!='lexicon' or root.get('version')!='1.0':raise ValueError('Unsupported or oversized lexicon')
            lang=root.get('{http://www.w3.org/XML/1998/namespace}lang')
            if not lang or link.get('hreflang') and link['hreflang'].lower()!=lang.lower():raise ValueError('Lexicon language is missing or conflicts with hreflang')
            for lexeme in root.xpath('./*[local-name()="lexeme"]'):
                aliases=lexeme.xpath('./*[local-name()="alias"]/text()');phones=lexeme.xpath('./*[local-name()="phoneme"]/text()')
                for word in lexeme.xpath('./*[local-name()="grapheme"]/text()'):
                    if not str(word).strip() or len(str(word))>256 or any(len(str(v))>256 for v in aliases+phones) or len(entries)>=10000:raise ValueError('Lexicon entry exceeds qualified bounds')
                    entries.append({'word':str(word),'language':lang,'reading':str(aliases[0]) if len(aliases)==1 and not phones else None,'phonemes':[str(p) for p in phones],'alphabet':root.get('alphabet'),'origin':path,'source_sha256':digest(raw)})
        except Exception:problems.append('A linked pronunciation lexicon could not be resolved unambiguously; verify its source reading.')
    return entries,problems


def annotate(source,spans,entries,default_language):
    result=[]
    for entry in entries:
        for match in re.finditer(r'(?<!\w)'+re.escape(entry['word'])+r'(?!\w)',source):
            a,b=match.span();lang=default_language
            languages=[s for s in spans if s['kind']=='language' and s['source_start']<=a and s['source_end']>=b]
            if languages:lang=min(languages,key=lambda s:s['source_end']-s['source_start'])['language']
            if not lang or not (lang.lower()==entry['language'].lower() or lang.lower().startswith(entry['language'].lower()+'-')):continue
            shadowed=any(s['kind']=='pronunciation_hint' and s['source_start']<b and s['source_end']>a for s in spans)
            protected=any(s['kind'] in PROTECTED_SPANS
                          and s['source_start']<b and s['source_end']>a for s in spans)
            result.append({'source_start':a,'source_end':b,'source':match[0],'kind':'lexicon_hint',**entry,'shadowed_by_inline':shadowed,'protected_overlap':protected})
    return result


def unresolved(block):
    spans=block.locator.get('inline_semantics',[]);messages=[]
    hidden=[s for s in spans if s['kind']=='hidden']
    for span in spans:
        if any(s['source_start']<=span['source_start'] and s['source_end']>=span['source_end'] for s in hidden):continue
        if span['kind']=='pronunciation_hint':messages.append('Publisher phoneme hint needs an auditioned source-bound reading; the pinned HTTP adapter has no qualified phoneme input.')
        if span['kind']=='lexicon_hint' and not span.get('shadowed_by_inline'):
            peers=[s for s in spans if s['kind']=='lexicon_hint' and s['source_start']==span['source_start'] and s['source_end']==span['source_end'] and not s.get('shadowed_by_inline')]
            if not span.get('reading') or span.get('protected_overlap') or len({s.get('reading') for s in peers})>1:messages.append('Publisher lexicon pronunciation is ambiguous or unsupported; provide a verified occurrence reading.')
    return list(dict.fromkeys(messages))
