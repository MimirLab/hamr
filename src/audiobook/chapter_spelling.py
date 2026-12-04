"""Use EPUB title evidence to resolve speech QA spelling differences."""
from collections import defaultdict
import re

from .dialogue_identity import NON_NAMES
from .epub_navigation import chapter_title_occurrences
from .jobs import document
from .speech_compare import comparison_tokens, residual_edits, word_context


WORD = re.compile(r"(?<![\w'’])[^\W\d_]+(?:['’][^\W\d_]+)?(?![\w'’])")
WORD_DIVIDER = re.compile(r'\s+|\s*[-‐‑]\s*')
ATTACHED_PREFIX = re.compile(r"(?<![\w'’])([^\W\d_]+)[-‐‑]\Z")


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


def only_split(expected, heard):
    if len(expected)<2 or len(heard)!=len(expected)+1:
        return None
    differences = residual_edits(expected,heard)
    if len(differences)!=1:
        return None
    site = differences[0]
    start,end = site['observed_token_range']
    pair = tuple(heard[start:end])
    if (len(pair)!=2 or any(len(word)<2 or not word.isalpha() for word in pair)
            or site['expected']!=[''.join(pair)]):
        return None
    return site,pair


def restore_split(observed, expected, heard, pair, start, printed):
    literal = r"(?<![\w'’])"+re.escape(pair[0])+r'\s+'+re.escape(pair[1])+r"(?![\w'’])"
    for match in re.finditer(literal,observed,re.IGNORECASE):
        if comparison_tokens(observed[:match.start()])!=heard[:start]:
            continue
        normalized = observed[:match.start()]+printed+observed[match.end():]
        if comparison_tokens(normalized)==expected:
            return normalized,match[0]
    return None


def compound_observation(unit, observed, spellings):
    """Rejoin a title spelling when every other comparison token already agrees."""
    titles,alternates = spellings
    blocks = unit['sources']
    if len(blocks)!=1 or blocks[0] not in titles:
        return observed, None
    target,words = titles[blocks[0]]
    expected = comparison_tokens(unit['text'])
    heard = comparison_tokens(observed)
    if not (split:=only_split(expected,heard)):
        return observed, None
    site,pair = split
    joined = ''.join(pair)
    if len(words.get(joined,()))!=1:
        return observed, None
    (printed,neighbors), = words[joined]
    first,last = site['expected_token_range']
    context = expected[first-1] if first else '', expected[last] if last<len(expected) else ''
    if ambiguous_spelling(context,neighbors,alternates.get(pair,())):
        return observed, None
    start = site['observed_token_range'][0]
    if restored:=restore_split(observed,expected,heard,pair,start,printed):
        normalized,raw = restored
        return normalized, {'printed':printed, 'observed':raw, 'source_block':blocks[0],
                            'chapter_title_block':target, 'original_comparison_text':observed}
    return observed, None


def body_spellings(job, spellings):
    """Index the book's named chapter words and printed rivals in surrounding text."""
    titles,alternates = spellings
    anchors = defaultdict(set)
    for target,words in titles.values():
        for word in words:
            anchors[word].add(target)
    blocks = {}
    rival_sites = defaultdict(set)
    if not anchors:
        return anchors,blocks,rival_sites
    for block in job['document']['blocks']:
        source = block['source']
        if block['role']=='body' and block['id'] not in titles:
            blocks[block['id']] = source
        if not alternates:
            continue
        words = list(WORD.finditer(source))
        for left,right in zip(words,words[1:]):
            pair = left[0].casefold(),right[0].casefold()
            if pair in alternates and WORD_DIVIDER.fullmatch(source[left.end():right.start()]):
                before,after = word_context(source,left.start(),right.end())
                rival_sites[pair].add((before,after,right[0][0].isupper()))
    return anchors,blocks,rival_sites


def attached_prefix(text, position):
    match = ATTACHED_PREFIX.search(text[:position])
    return match[1].casefold() if match else ''


def body_compound_observation(unit, observed, spellings, *, corroborated=False):
    """Resolve one letter-for-letter split at a unique, chapter-attested body occurrence."""
    anchors,blocks,rivals = spellings
    text = unit['text']
    sources = [block for block in unit['sources'] if block in blocks]
    candidates = [m for m in WORD.finditer(text) if m[0][0].isupper() and m[0].casefold() in anchors]
    if not sources or not candidates:
        return observed, None
    expected,heard = comparison_tokens(text),comparison_tokens(observed)
    if not (split:=only_split(expected,heard)):
        return observed, None
    site,pair = split
    joined = ''.join(pair)
    first,last = site['expected_token_range']
    start = site['observed_token_range'][0]
    for match in candidates:
        if (match[0].casefold()!=joined or comparison_tokens(text[:match.start()])!=expected[:first]
                or comparison_tokens(text[match.end():])!=expected[last:]):
            continue
        context = word_context(text,*match.span())
        if not any(context):
            continue
        prefix = attached_prefix(text,match.start())
        competing = rivals.get(pair,())
        needs_corroboration = competing and (not prefix or any(before==prefix for before,_,_ in competing))
        if needs_corroboration:
            if (not corroborated or not all(context)
                    or any(named or before==context[0] or after==context[1] for before,after,named in competing)):
                continue
        witnesses = []
        for block in sources:
            source = blocks[block]
            for original in WORD.finditer(source):
                if original[0]!=match[0] or word_context(source,*original.span())!=context:
                    continue
                if attached_prefix(source,original.start())!=prefix:
                    continue
                witnesses.append((block,original.span()))
        if len(witnesses)!=1:
            continue
        if restored:=restore_split(observed,expected,heard,pair,start,match[0]):
            normalized,raw = restored
            [(block,span)] = witnesses
            proof = {'printed':match[0], 'observed':raw, 'source_block':block,
                     'source_range':list(span), 'chapter_title_blocks':sorted(anchors[joined]),
                     'original_comparison_text':observed}
            if needs_corroboration:
                proof['source_neighbors'] = list(context)
                proof['rival_neighbors'] = sorted([before,after] for before,after,_ in competing)
            return normalized,proof
    return observed, None


def corroborated_reading(unit, split, exact, spellings):
    """Use an exact second reading to verify a divided spelling in the same take."""
    if (not split['timing_valid'] or not exact['timing_valid'] or not exact['matches_reading']
            or not (split['has_timing'] or exact['has_timing'])
            or split['observer_sha256']==exact['observer_sha256']
            or comparison_tokens(exact['text'])!=comparison_tokens(unit['text'])):
        return split['text'],None
    return body_compound_observation(unit,split['text'],spellings,corroborated=True)


def check_body_spellings(store,job,disputes,spellings,roles,primary,python,model,*,saved=None,recheck=False):
    from .qa import boundary_confirmation, retaken_boundary_checks
    from .qa_cache import model_fingerprint, observe_subset, reading

    targets = []
    primary_reads = {}
    boundaries = retaken_boundary_checks(job)
    for unit,row in disputes:
        if (row['observation_warnings'] or unit.get('performance')
                or unit.get('reaction') or unit.get('fragment_echo') or boundary_confirmation(job,unit,boundaries)):
            continue
        first = {**reading(unit,row,row,roles,primary),'has_timing':bool(row['segments'])}
        if first['timing_valid'] and body_compound_observation(
                unit,first['text'],spellings,corroborated=True)[1]:
            targets.append((unit,row))
            primary_reads[unit['id']] = first
    observer,observations = observe_subset(
        store,job,targets,python,model,{model_fingerprint(primary)},saved=saved,recheck=recheck,
        label='Speech QA chapter-attested compounds',stage='body_spelling')
    for unit,row in targets:
        raw = observations.get(unit['id'])
        if raw is None:
            continue
        first = primary_reads[unit['id']]
        second = {**reading(unit,row,raw,roles,observer),'has_timing':bool(raw['segments'])}
        normalized,proof = corroborated_reading(unit,first,second,spellings)
        if proof:
            row['comparison_text'] = normalized
            row['body_spelling_resolution'] = {**proof,'primary_has_timing':first['has_timing'],
                                               'independent_readback':{**second,'observation':raw}}
    return observer
