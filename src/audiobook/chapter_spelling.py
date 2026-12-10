"""Use EPUB title evidence to resolve speech QA spelling differences."""
from collections import defaultdict
import re

from .dialogue_identity import NON_NAMES
from .core import digest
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


def split_sites(expected, heard):
    if len(expected)<2 or len(heard)<=len(expected):
        return []
    sites = []
    for site in residual_edits(expected,heard):
        pair = tuple(site['observed'])
        if (len(pair)!=2 or any(len(word)<2 or not word.isalpha() for word in pair)
                or site['expected']!=[''.join(pair)]):
            return []
        sites.append((site,pair))
    return sites


def only_split(expected, heard):
    if len(heard)==len(expected)+1 and len(sites:=split_sites(expected,heard))==1:
        return sites[0]


def restore_split(observed, expected, heard, pair, start, printed):
    literal = r"(?<![\w'’])"+re.escape(pair[0])+r'\s+'+re.escape(pair[1])+r"(?![\w'’])"
    return restore_spelling(observed,expected,heard,literal,start,printed)


def restore_spelling(observed, expected, heard, literal, start, printed):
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


def joined_title_spellings(job, spellings):
    """Index printed title pairs and their checked spoken forms at the source occurrence."""
    titles,_ = spellings
    if not titles:
        return {}
    targets = {target for target,_ in titles.values()}
    printed = {block['id']:block['source'] for block in job['document']['blocks'] if block['id'] in targets}
    spoken = {row['block']:row['spoken'] for row in job['plan'].get('decisions',())
              if row['block'] in titles and row.get('spoken')}
    result = {}
    for source,(target,_) in titles.items():
        text = printed[target]
        forms = {tuple(comparison_tokens(value)) for value in (text,spoken.get(source,'')) if value}
        for form in tuple(forms):
            if form and form[0].removeprefix('#').isdecimal():
                forms.add(('chapter',*form))
        parts = defaultdict(list)
        words = list(WORD.finditer(text))
        for left,right in zip(words,words[1:]):
            if (any(not word[0].isalpha() or len(word[0])<2 or not word[0][0].isupper() or word[0].isupper()
                    for word in (left,right)) or not WORD_DIVIDER.fullmatch(text[left.end():right.start()])):
                continue
            pair = left[0].casefold(),right[0].casefold()
            span = left.start(),right.end()
            parts[pair].append((text[span[0]:span[1]],span))
        if parts:
            result[source] = target,forms,parts
    return result


def joined_title_observation(unit, observed, spellings):
    """Restore a printed title pair only at its own position in the complete recording."""
    blocks = unit['sources']
    if not blocks or blocks[0] not in spellings:
        return observed,None
    target,forms,parts = spellings[blocks[0]]
    expected,heard = comparison_tokens(unit['text']),comparison_tokens(observed)
    if not (joined:=only_split(heard,expected)):
        return observed,None
    site,pair = joined
    first,last = site['observed_token_range']
    if (len(parts.get(pair,()))!=1
            or not any(tuple(expected[:len(form)])==form and tuple(form[first:last])==pair for form in forms)):
        return observed,None
    (printed,span), = parts[pair]
    literal = r"(?<![\w'’])"+re.escape(''.join(pair))+r"(?![\w'’])"
    if restored:=restore_spelling(observed,expected,heard,literal,site['expected_token_range'][0],printed):
        normalized,raw = restored
        return normalized,{'printed':printed,'observed':raw,'source_block':blocks[0],
                           'chapter_title_block':target,'source_range':list(span),
                           'original_comparison_text':observed}
    return observed,None


def joined_marked_name_observation(unit, observed, blocks):
    """Reuse title joining with a source-bound name and an unchanged context word."""
    cast = unit.get('cast') or {}
    parts = cast.get('reading_parts', [])
    if (cast.get('kind')!='dialogue' or not cast.get('speaker','').startswith('character:')
            or len(parts)!=1 or parts[0].get('block') not in unit.get('sources',[])):
        return observed,None
    part = parts[0]
    block = blocks.get(part['block'])
    if not block or block.get('role')!='body':
        return observed,None
    source = block['source']
    for mark in block.get('locator',{}).get('inline_semantics',[]):
        if mark.get('kind')!='font_style' or mark.get('style')!='italic':
            continue
        start,end = mark['source_start'],mark['source_end']
        if not 0<=start<end<=len(source):
            continue
        raw = source[start:end]
        start += len(raw)-len(raw.lstrip())
        end -= len(raw)-len(raw.rstrip())
        text = source[start:end]
        words = list(WORD.finditer(text))
        if (part['start']!=start or part['end']!=end or not 3<=len(words)<=5
                or any(not m[0].istitle() or m[0].casefold() in NON_NAMES for m in words)
                or comparison_tokens(unit['text'])!=comparison_tokens(text)):
            continue
        sha = digest(text.encode())
        if not any(e.get('block')==part['block'] and e.get('start')==start and e.get('end')==end
                   and e.get('sha256')==sha for e in cast.get('evidence',[])):
            continue
        pairs = defaultdict(list)
        for left,right in zip(words,words[1:]):
            if text[left.end():right.start()].isspace():
                pair = left[0].casefold(),right[0].casefold()
                pairs[pair].append((text[left.start():right.end()],(start+left.start(),start+right.end())))
        spelling = {part['block']:(part['block'],{tuple(comparison_tokens(text))},pairs)}
        # sources may include neighboring context; reading_parts owns the words.
        compared,proof = joined_title_observation({**unit,'sources':[part['block']]},observed,spelling)
        if proof:
            proof.pop('chapter_title_block')
            return compared,{**proof,'marked_source_range':[start,end],'marked_source_sha256':sha,
                             'speaker':cast['speaker'],'source_kind':'italic_named_utterance'}
    return observed,None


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


def printed_body_compound(text, match, sources, competing, *, corroborated, multiple):
    context = word_context(text,*match.span())
    if not any(context):
        return None
    prefix = attached_prefix(text,match.start())
    # Several changes need standalone source words. A prefixed form can also
    # change how the reader associates the adjoining words.
    if prefix and multiple:
        return None
    needs_corroboration = competing and (not prefix or any(before==prefix for before,_,_ in competing))
    if needs_corroboration and (not corroborated or not all(context)
            or any(named or before==context[0] or after==context[1] for before,after,named in competing)):
        return None
    witnesses = [(block,original.span()) for block,source in sources for original in WORD.finditer(source)
                 if original[0]==match[0] and word_context(source,*original.span())==context
                 and attached_prefix(source,original.start())==prefix]
    if len(witnesses)!=1:
        return None
    [(block,span)] = witnesses
    proof = {'printed':match[0],'source_block':block,'source_range':list(span)}
    if needs_corroboration:
        proof['source_neighbors'] = list(context)
        proof['rival_neighbors'] = sorted([before,after] for before,after,_ in competing)
    return proof


def body_compound_observation(unit, observed, spellings, *, corroborated=False):
    """Resolve letter-for-letter splits at unique, chapter-attested body occurrences."""
    anchors,blocks,rivals = spellings
    text = unit['text']
    sources = [(block,blocks[block]) for block in unit['sources'] if block in blocks]
    candidates = [m for m in WORD.finditer(text) if m[0][0].isupper() and m[0].casefold() in anchors]
    if not sources or not candidates:
        return observed,None
    expected,heard = comparison_tokens(text),comparison_tokens(observed)
    if not (splits:=split_sites(expected,heard)):
        return observed,None
    compared = observed
    proofs = []
    # Resolving from the end preserves the token positions of earlier splits.
    for site,pair in reversed(splits):
        joined = ''.join(pair)
        first,last = site['expected_token_range']
        start,end = site['observed_token_range']
        match = next((m for m in candidates if m[0].casefold()==joined
                      and comparison_tokens(text[:m.start()])==expected[:first]
                      and comparison_tokens(text[m.end():])==expected[last:]),None)
        proof = match and printed_body_compound(text,match,sources,rivals.get(pair,()),
                                                corroborated=corroborated,multiple=len(splits)>1)
        if not proof:
            return observed,None
        next_tokens = [*heard[:start],joined,*heard[end:]]
        if not (restored:=restore_split(compared,next_tokens,heard,pair,start,match[0])):
            return observed,None
        compared,raw = restored
        heard = next_tokens
        proofs.append({**proof,'observed':raw,'chapter_title_blocks':sorted(anchors[joined])})
    if heard!=expected:
        return observed,None
    proof = proofs[0] if len(proofs)==1 else {'sites':list(reversed(proofs))}
    return compared,{**proof,'original_comparison_text':observed}


def exact_corroboration(unit, first, second):
    return (first['timing_valid'] and second['timing_valid'] and second['matches_reading']
            and (first['has_timing'] or second['has_timing'])
            and first['observer_sha256']!=second['observer_sha256']
            and comparison_tokens(second['text'])==comparison_tokens(unit['text']))


def corroborated_reading(unit, split, exact, spellings):
    """Use an exact second reading to verify a divided spelling in the same take."""
    if not exact_corroboration(unit,split,exact):
        return split['text'],None
    return body_compound_observation(unit,split['text'],spellings,corroborated=True)


def check_spelling_variants(store,job,disputes,spellings,title_joins,roles,primary,python,model,*,saved=None,recheck=False):
    from .qa import boundary_confirmation, retaken_boundary_checks
    from .qa_cache import model_fingerprint, observe_subset, reading

    targets = []
    primary_reads = {}
    joins = {}
    marked_joins = set()
    blocks = {b['id']:b for b in job['document']['blocks']}
    boundaries = retaken_boundary_checks(job)
    for unit,row in disputes:
        if (row['observation_warnings'] or unit.get('performance')
                or unit.get('reaction') or unit.get('fragment_echo') or boundary_confirmation(job,unit,boundaries)):
            continue
        first = {**reading(unit,row,row,roles,primary),'has_timing':bool(row['segments'])}
        if not first['timing_valid']:
            continue
        joined = joined_title_observation(unit,first['text'],title_joins)
        if not joined[1]:
            joined = joined_marked_name_observation(unit,first['text'],blocks)
            if joined[1]:
                marked_joins.add(unit['id'])
        if joined[1]:
            joins[unit['id']] = joined
        if joined[1] or body_compound_observation(unit,first['text'],spellings,corroborated=True)[1]:
            targets.append((unit,row))
            primary_reads[unit['id']] = first
    observer,observations = observe_subset(
        store,job,targets,python,model,{model_fingerprint(primary)},saved=saved,recheck=recheck,
        label='Speech QA source-attested compounds',stage='body_spelling')
    for unit,row in targets:
        raw = observations.get(unit['id'])
        if raw is None:
            continue
        first = primary_reads[unit['id']]
        second = {**reading(unit,row,raw,roles,observer),'has_timing':bool(raw['segments'])}
        if joined:=joins.get(unit['id']):
            if not exact_corroboration(unit,first,second):
                continue
            normalized,proof = joined
            field = ('joined_marked_name_spelling_resolution' if unit['id'] in marked_joins
                     else 'joined_title_spelling_resolution')
        else:
            normalized,proof = corroborated_reading(unit,first,second,spellings)
            field = 'body_spelling_resolution'
        if proof:
            row['comparison_text'] = normalized
            row[field] = {**proof,'primary_has_timing':first['has_timing'],
                          'independent_readback':{**second,'observation':raw}}
    return observer
