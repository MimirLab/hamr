"""Bind spoken numbers in italicized titles to the exact printed occurrence."""
import re

from .dialogue_identity import NON_NAMES
from .speech_compare import OBSERVED_PART, PART_NUMBERS
from .spoken_forms import roman


TITLED_NUMBER = re.compile(
    r"[ \t]*(?P<title>(?:[^\W\d_]+(?:[-’'][^\W\d_]+)*[ \t]+){2,7})(?P<label>[IVX]{1,6})"
    r'(?:(?:,[ \t]+(?P<tag>eh|huh|right)\?)|[.!]?)[ \t]*\Z')
PRONOUN_CONTEXT = (NON_NAMES - {'a','an','the'}) | {'and','or','but'}


def title_numbers(document, utterances):
    sites, source_text = {}, {}
    for block in document.get('blocks', ()):
        for span in block.get('locator', {}).get('inline_semantics', ()):
            if span.get('kind') != 'font_style' or span.get('style') != 'italic':
                continue
            start, end = span.get('source_start'), span.get('source_end')
            if type(start) is not int or type(end) is not int or not 0 <= start < end <= len(block['source']):
                continue
            printed = block['source'][start:end]
            if printed != span.get('source') or not (match := TITLED_NUMBER.fullmatch(printed)):
                continue
            label, tag = match['label'], match['tag']
            value = roman(label)
            title = match['title'].rstrip()
            words = title.split()
            if (not all(word[0].isupper() for word in words) or value not in range(1, 21)
                    or (label == 'I' and (not tag or any(word.casefold() in PRONOUN_CONTEXT for word in words)))):
                continue
            site = {'block': block['id'], 'start': start, 'end': end, 'printed': printed,
                    'title': title, 'label': label, 'tag': tag, 'value': value}
            sites.setdefault(block['id'], []).append(site)
            source_text[block['id']] = block['source']

    by_utterance = {}
    for unit in utterances:
        if not any(block in sites for block in unit['sources']):
            continue
        parts = (unit.get('cast') or {}).get('reading_parts', ())
        owned = []
        for block in unit['sources']:
            for site in sites.get(block, ()):
                covers_site = any(part.get('block') == block and part['start'] <= site['start']
                                  and site['end'] <= part['end'] for part in parts)
                whole_block = not parts and unit['sources'] == [block] and unit['text'] == source_text[block]
                if (covers_site or whole_block) and unit['text'].count(site['printed']) == 1:
                    owned.append(site)
        if owned:
            by_utterance[unit['id']] = owned
    return by_utterance


def title_number_observation(observed, sites):
    """Use the full title and its printed boundary to identify the number."""
    resolved = []
    for site in sites:
        title = r'[ \t]+'.join(map(re.escape, site['title'].split()))
        after = (rf'(?:[ \t]*,[ \t]*|[ \t]+){re.escape(site["tag"])}\b'
                 if site['tag'] else r'(?=[ \t]*(?:[.!?]|\Z))')
        pattern = rf"(?<![\w'’]){title}[ \t]+(?P<value>{OBSERVED_PART.pattern}){after}"
        matches = list(re.finditer(pattern, observed, re.I))
        if len(matches) == 1 and PART_NUMBERS[matches[0]['value'].casefold()] == site['value']:
            start, end = matches[0].span('value')
            observed = observed[:start] + site['label'] + observed[end:]
            resolved.append(site)
    return observed, resolved
