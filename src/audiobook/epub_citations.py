"""Find citation passages and exact citation spans in EPUB prose."""
import re

NOTES = re.compile(r'^(?:chapter[ -]|end[ -]?)?notes(?: to\b.*)?$', re.I)
AUTHOR = r"[A-Z][^\W\d_]*(?:[-’'][A-Z]?[^\W\d_]+)*"
YEAR = r'(?:1[5-9]\d{2}|20\d{2})[a-z]?'
PAGES = r'\d{1,5}(?:\s*[-–—]\s*\d{1,5})?'
AUTHOR_YEAR = AUTHOR + r'(?: (?:and |& )' + AUTHOR + r'| et al\.)?,?[ \t]+' + YEAR
SHORT_CITATION = AUTHOR_YEAR + r'(?:,?[ \t]+(?:pp?\.?[ \t]+)?' + PAGES + r')?'
DATE_OR_PROSE = re.compile(
    r'\((?:January|February|March|April|May|June|July|August|September|October|November|December'
    r'|Spring|Summer|Autumn|Fall|Winter|In|Since|Until|From|During|About|Before|After)\s+\d', re.I)
PARENTHETICAL = re.compile(r'\((?:[Ss]ee[ \t]+)?' + SHORT_CITATION + r'(?:;[ \t]*' + SHORT_CITATION + r')*\)')
BYLINE = re.compile(r'^(?:\d+[.)][ \t]+)?' + AUTHOR + r',[ \t]+(?:[A-Z]\.[ \t]*){1,4}')
PUBLICATION_END = re.compile(
    rf'(?:\b\d{{1,4}}(?:[ \t]*\(\d{{1,4}}\))?[ \t]*:[ \t]*{PAGES}'
    rf'|\bpp?\.[ \t]+{PAGES}|\bdoi:[ \t]*10\.\d{{4,9}}/\S+'
    r'|\b(?:Press|Publishers|Publishing)(?:,[ \t]*' + YEAR + r')?)[.!]?[”"]?$'
)
BIBLIOGRAPHIC_NUMBER = re.compile(r'^(?:\d{1,5}:)?' + PAGES + r'$')
INLINE_LOCATOR = re.compile(r'(?:\b\d{1,4}:\d{1,5}|\bpp?\.[ \t]+\d|\bdoi:[ \t]*10\.)')


def marked(node):
    types, roles = node.get('epub:type','').split(),node.get('role','').split()
    if 'biblioentry' in types or 'doc-biblioentry' in roles:
        return 'entry'
    if 'biblioref' in types or 'doc-biblioref' in roles:
        return 'reference'
    return None


def entry_element(node):
    if marked(node)=='entry':
        return True
    if node.name!='li' and node.get('role')!='listitem':
        return False
    return any('bibliography' in parent.get('epub:type','').split()
               or 'doc-bibliography' in parent.get('role','').split() for parent in node.parents)


def bibliography_entry(text):
    """Require a citation-shaped byline and a publication locator or imprint."""
    text = ' '.join(text.split())
    return bool(BYLINE.match(text) and re.search(r'\b' + YEAR + r'\b', text)
                and PUBLICATION_END.search(text))


def reference_details(text):
    # A biblioref link can be a spoken part of the sentence, such as an
    # author's name used as its subject. Only suppress citation details.
    label = text.strip(' \t\r\n()[]')
    return bool(BIBLIOGRAPHIC_NUMBER.fullmatch(label) or re.fullmatch(SHORT_CITATION,label)
                or INLINE_LOCATOR.search(label))


def spans(text, authored=()):
    ranges = {(span['source_start'], span['source_end']) for span in authored
              if span['kind'] == 'citation'
              and (span.get('citation_kind')!='reference' or reference_details(span['source']))
              and text[span['source_start']:span['source_end']] == span['source']}
    protected = [(span['source_start'], span['source_end']) for span in authored
                 if span['kind'] in ('literal', 'note_reference', 'hidden')]
    ranges.update(match.span() for match in PARENTHETICAL.finditer(text)
                  if not DATE_OR_PROSE.match(match[0])
                  and not any(a < match.end() and match.start() < b for a, b in protected))
    expanded = []
    for start,end in ranges:
        left = len(text[:start].rstrip(' \t'))
        right = end+len(text[end:])-len(text[end:].lstrip(' \t'))
        while left and right<len(text) and (text[left-1],text[right]) in (('(',')'),('[',']')):
            start,end = left-1,right+1
            left = len(text[:start].rstrip(' \t'))
            right = end+len(text[end:])-len(text[end:].lstrip(' \t'))
        if right==len(text) or text[right] in '.,;:!?':
            start,end = left,right
        expanded.append((start,end))
    merged = []
    for start,end in sorted(expanded):
        if merged and start<=merged[-1][1]:
            merged[-1]=(merged[-1][0],max(end,merged[-1][1]))
        else:
            merged.append((start,end))
    return [{'kind': 'citation', 'source_start': a, 'source_end': b, 'source': text[a:b]}
            for a, b in merged if a < b]


def reference_content(block, chapter):
    """Use the saved extraction too, including EPUBs extracted before citation spans."""
    if block.locator.get('format') != 'epub' or block.role not in ('body', 'caption', 'note'):
        return False, []
    text = block.source
    if block.locator.get('bibliography_entry') or (NOTES.fullmatch((chapter or '').strip()) and bibliography_entry(text)):
        return True, []
    inline = spans(text, block.locator.get('inline_semantics', ()))
    # Citation-only parentheticals and explicit inline citation wrappers can be
    # the entire contents of an ordinary Notes paragraph.
    cursor = 0
    remainder = []
    for span in inline:
        a, b = span['source_start'], span['source_end']
        remainder.append(text[cursor:max(cursor, a)])
        cursor = max(cursor, b)
    remainder.append(text[cursor:])
    return bool(inline and not ''.join(remainder).strip(' \t\r\n.,;:()[]')), inline
