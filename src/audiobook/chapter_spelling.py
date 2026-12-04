"""Use EPUB title evidence to resolve speech QA spelling differences."""
from collections import defaultdict
import re

from .dialogue_identity import NON_NAMES
from .epub_navigation import chapter_title_occurrences
from .jobs import document
from .speech_compare import comparison_tokens, residual_edits


WORD = re.compile(r"(?<![\w'’])[^\W\d_]+(?:['’][^\W\d_]+)?(?![\w'’])")
WORD_DIVIDER = re.compile(r'\s+|\s*[-‐‑]\s*')


def named_neighbors(text, words, start, end):
    """Find adjacent capitalized words within the same printed phrase."""
    def name(index, gap):
        word = words[index][0]
        folded = word.casefold()
        return folded if gap.isspace() and word[0].isupper() and folded not in NON_NAMES else ''

    before = name(start-1,text[words[start-1].end():words[start].start()]) if start else ''
    after = name(end,text[words[end-1].end():words[end].start()]) if end<len(words) else ''
    return before,after


def title_spellings(job):
    if job['document']['format']!='epub':
        return {}, {}
    source = document(job)
    occurrences = chapter_title_occurrences(source)
    if not occurrences:
        return {}, {}
    blocks = {block.id: block for block in source.blocks if block.id in occurrences}
    titles = {}
    for identifier,target in occurrences.items():
        text = blocks[target].source
        words = list(WORD.finditer(text))
        names = defaultdict(list)
        for index,match in enumerate(words):
            word = match[0]
            if len(word)>=4 and word.isalpha() and word[0].isupper() and not word.isupper():
                names[word.casefold()].append((word,named_neighbors(text,words,index,index+1)))
        if names:
            titles[identifier] = (target, names)

    joined = {word for _,words in titles.values() for word in words}
    alternates = defaultdict(set)
    for block in source.blocks:
        words = list(WORD.finditer(block.source))
        for index,(left,right) in enumerate(zip(words,words[1:])):
            pair = left[0].casefold(),right[0].casefold()
            if ''.join(pair) in joined and WORD_DIVIDER.fullmatch(block.source[left.end():right.start()]):
                alternates[pair].add(named_neighbors(block.source,words,index,index+2))
    return titles, alternates


def ambiguous_spelling(expected, authored, alternatives):
    for alternate in alternatives:
        # Treat a divided spelling as a different phrase only when a printed
        # neighboring name distinguishes it at the same side of the split.
        names = [(nearby, rival) for nearby,title,rival in zip(expected,authored,alternate)
                 if title and nearby==title and rival]
        if not names or any(nearby==rival for nearby,rival in names):
            return True
    return False


def compound_observation(unit, observed, spellings):
    """Rejoin an exact split when every other comparison token already agrees."""
    titles,alternates = spellings
    blocks = unit['sources']
    if len(blocks)!=1 or blocks[0] not in titles:
        return observed, None
    target,words = titles[blocks[0]]
    expected = comparison_tokens(unit['text'])
    heard = comparison_tokens(observed)
    if len(expected)<2 or len(heard)!=len(expected)+1:
        return observed, None
    differences = residual_edits(expected,heard)
    if len(differences)!=1:
        return observed, None
    site = differences[0]
    start,end = site['observed_token_range']
    pair = tuple(heard[start:end])
    joined = ''.join(pair)
    if (len(pair)!=2 or any(len(word)<2 or not word.isalpha() for word in pair)
            or site['expected']!=[joined] or len(words.get(joined,()))!=1):
        return observed, None
    (printed,neighbors), = words[joined]
    first,last = site['expected_token_range']
    context = expected[first-1] if first else '', expected[last] if last<len(expected) else ''
    if ambiguous_spelling(context,neighbors,alternates.get(pair,())):
        return observed, None
    literal = r"(?<![\w'’])"+re.escape(pair[0])+r'\s+'+re.escape(pair[1])+r"(?![\w'’])"
    for match in re.finditer(literal,observed,re.IGNORECASE):
        if comparison_tokens(observed[:match.start()])!=heard[:start]:
            continue
        normalized = observed[:match.start()]+printed+observed[match.end():]
        if comparison_tokens(normalized)==expected:
            return normalized, {'printed':printed, 'observed':match[0], 'source_block':blocks[0],
                                'chapter_title_block':target, 'original_comparison_text':observed}
    return observed, None
