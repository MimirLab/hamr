"""Prepare prose and reading relationships from the evidence supplied by intake."""

from dataclasses import dataclass, replace
from enum import IntEnum
import re


def chapter_label(title):
    encoded = title.encode('utf-8')
    # The QuickTime chapter track stores text length in an unsigned 16-bit field.
    if len(encoded) <= 65535:
        return title
    prefix = encoded[:252].decode('utf-8',errors='ignore').rstrip()
    return prefix+'…'


def prepare_navigation(document):
    from .core import key

    labels = {}
    for block in document.blocks:
        if block.role=='heading' and re.fullmatch(
                r'(?:chapter|part|section)\s+(?:one|two|three|four|five|six|seven|eight|nine|ten|'
                r'eleven|twelve|thirteen|fourteen|fifteen|sixteen|seventeen|eighteen|nineteen|twenty)[a-z](?:\s*:.*)?',
                block.source.strip(),re.I):
            warning=f'Possible single-character typo in heading {block.source!r}; the printed reading is unchanged.'
            if warning not in document.warnings: document.warnings.append(warning)
        if block.chapter not in labels:
            label = chapter_label(block.chapter)
            identity = 'heading:'+key(block.chapter)[:20] if label!=block.chapter else None
            labels[block.chapter] = label,identity
        label,identity = labels[block.chapter]
        if identity:
            # The authored heading remains in its original source block.
            block.chapter = label
            if not block.locator.get('chapter_id'):
                block.locator['chapter_id'] = identity


class Continuation(IntEnum):
    NONE = 0
    PAGE = 1
    ALIGNED_LINES = 2
    PARAGRAPH = 3


def has_authored_breaks(block):
    return block.locator.get('authored_line_breaks') or any(
        span['kind'] == 'line_break' for span in block.locator.get('inline_semantics', ()))


def lineated_verse(source, preceding):
    """Require verse evidence beyond indentation in a literal layout."""
    lines = [s.strip() for s in source.splitlines() if s.strip()]
    if len(lines)<2 or re.search(r'[\d{}=|<>\\/#@\t]|'
                                r'(?m:^\s*[-*+>$]|[^\s] {3,}\S)|\b(?:Dear|Yours|Sincerely|Regards)\b',source):
        return False
    words = [re.findall(r"[^\W\d_]+",line) for line in lines]
    if any(not row or len(row)>18 for row in words):
        return False
    # Short excerpts need a recital cue or a rhyming couplet. A shaped
    # poem may have only a few words per line, but still runs as prose.
    capital = sum(row[0][0].isupper() for row in words)
    if capital*3<len(lines)*2:
        return bool(len(lines)>=12 and sum(map(len,words))>=30 and
                    len(re.findall(r'[.,!?]',source))>=4 and
                    re.search(r'\b(?:tale|poem|verse|song)\b[^.!?]{0,80}:',preceding,re.I))
    if sum(map(len,words))<3*len(lines) or not re.search(r'[,!?.:]',source):
        return False
    if len(lines)<=3:
        return bool(re.search(r'\b(?:sing|sang|song|verse|words|in this way)\b[^.!?]{0,48}$',preceding,re.I)
                    or len(words[0][-1])>=2 and words[0][-1].lower()[-2:]==words[1][-1].lower()[-2:])
    return (sum(len(row)>=4 for row in words)*2>=len(lines)
            and any(re.search(r"[,;:]$|[a-z]$",line) for line in lines[:-1])
            and bool(re.search(r'\b(?:I|you|we|he|she|they|my|his|her|your|their|the|a)\b',source,re.I))
            and len(re.findall(r'[,!?.:]',source))>=2)


def project_verse(document):
    """Retain the physical block and offsets, using the authored-lines reader."""
    blocks = list(document.blocks)
    for i,b in enumerate(blocks):
        loc = b.locator
        if (b.role!='code' or b.issue
                or any(s['kind']!='font_style' for s in loc.get('inline_semantics',()))
                or not re.fullmatch(r'<pre(?: xml:space="preserve"| class="(?:content|verse)")?>[^<>]+</pre>',
                                    re.sub(r'</?(?:i|em|b|strong)>','',loc.get('exact','')),re.I)):
            continue
        directive = re.match(r'\[verse\]\r?\n',b.source)
        start = directive.end() if directive else 0
        if not lineated_verse(b.source[start:],blocks[i-1].source[-100:] if i else ''):
            continue
        loc = {**loc,'authored_line_breaks':True}
        if directive:
            loc['inline_semantics']=[*loc.get('inline_semantics',()),{'kind':'hidden','source_start':0,'source_end':start,
                                      'source':directive[0],'disposition':'companion',
                                      'evidence':'Printed verse layout directive.'}]
        blocks[i] = replace(b,role='body',locator=loc,
                            evidence=[*b.evidence,'Verse in preformatted layout. Retain the printed lines.'])
    return replace(document,blocks=blocks)


def authored_verse_links(blocks):
    """Follow an explicit running line only to its adjacent imported successor."""
    links = {}
    for left,right in zip(blocks,blocks[1:]):
        first,last = left.locator,right.locator
        target = first.get('tei_verse_line',{}).get('continues_to')
        if (target and 'tei_verse_line' in last and last.get('xml_path')==target
                and first.get('source_file')==last.get('source_file')):
            links[left.id] = right.id
    return links


def flatten_layout(text):
    return text.replace('\n', ' ').replace('\r', ' ')


def soft_wraps(block):
    return block.role == 'body' and not has_authored_breaks(block)


def compact_soft_wraps(block, start, visible):
    """Count a soft CRLF once for matching, retaining original offsets for evidence."""
    original = block.source[start:start+len(visible)]
    if '\r\n' in original and soft_wraps(block) and original.replace('\r\n','  ')==visible:
        return original.replace('\r\n',' ')
    return visible


def prose_text(block, *, unified, legacy_layout=True):
    """Expose layout wraps to language rules without moving source offsets."""
    soft = soft_wraps(block) if unified else legacy_layout and block.locator.get('format') == 'pdf'
    return flatten_layout(block.source) if soft else block.source


def visible_source(block, *, unified=False):
    """Exclude hidden spans from attribution while retaining native offsets."""
    if unified and soft_wraps(block) and '\n\n' in block.source:
        # A blank line is stronger evidence than an ordinary layout wrap.
        text = re.sub(r'(?<!\n)\n(?!\n)', ' ', block.source)
    else:
        text = prose_text(block,unified=unified,legacy_layout=False)
    for span in block.locator.get('inline_semantics',[]):
        if span['kind']=='hidden':
            start,end = span['source_start'],span['source_end']
            text = text[:start]+re.sub(r'[^\r\n]',' ',text[start:end])+text[end:]
    return text


def legacy_prose_scope(block):
    return block.locator.get('format') in ('epub', 'markdown', 'text')


def paginated(block):
    return type(block.locator.get('page')) is int


def prepared_paragraph(block, *, unified):
    from .pdf_layout import spoken_paragraph

    return spoken_paragraph(block, layout=paginated(block) if unified else None)


PROSE_WORD = r"[^\W\d_]+(?:[-’'][^\W\d_]+)*[.,;:!?]?"
PUBLISHER_WORD = r"[^\W_]+(?:(?:--?|[’'])[^\W_]+)*[.,;:!?]?"
EMPHASIS_START = r"(?<![\w\\/@=<`])_"
EMPHASIS_END = r"_(?![\w\\/@=>`]|\.[^\W_])"
PLAIN_EMPHASIS = re.compile(rf"{EMPHASIS_START}(?P<words>{PROSE_WORD}(?:[ \t\n]+{PROSE_WORD})*){EMPHASIS_END}")
PUBLISHER_EMPHASIS = re.compile(
    rf"{EMPHASIS_START}(?P<words>{PUBLISHER_WORD}(?:[ \t\r\n]+{PUBLISHER_WORD})*){EMPHASIS_END}")
CODE_SPAN = re.compile(r"`+[^`\n]*`+")
IDENTIFIER_CONTEXT = re.compile(
    r"\b(?:identifier|field|function|method|variable|parameter|option|filename|module|directory|attribute)"
    r"(?:\s+(?:named|called))?\s+$",re.I)


def plain_emphasis_delimiters(block, reading, *, publisher=False):
    """Read paired prose italics without sending its delimiters to the voice."""
    if block.locator.get('format')!='text' or not (block.role=='body' or publisher and block.role in ('caption','heading')):
        return []
    text = block.source
    pattern = PUBLISHER_EMPHASIS if publisher else PLAIN_EMPHASIS
    literals = [(match.start(),match.end()) for match in CODE_SPAN.finditer(text)]
    literals.extend((span['source_start'],span['source_end'])
                    for span in block.locator.get('inline_semantics',())
                    if span['kind'] in ('literal','hidden'))
    spans = [(a,b) for match in pattern.finditer(text)
             if any(char.isalpha() for char in match['words'])
             and not any(match.start()<last and first<match.end() for first,last in literals)
             and not IDENTIFIER_CONTEXT.search(text[max(0,match.start()-64):match.start()])
             for a,b in ((match.start(),match.start()+1),(match.end()-1,match.end()))]
    if not spans or reading==text:
        return spans
    from .source_projection import SpanProjection

    projection = SpanProjection(text,reading)
    return [pair for first,last in spans if (pair:=projection.span(first,last)) and reading[slice(*pair)]=='_']


class SourceReadings:
    def __init__(self, block):
        from . import pdf_reading_spans

        self.block = block
        self.paragraph_spans = tuple(pdf_reading_spans.paragraph(block))
        self.cell_spans = tuple(pdf_reading_spans.cells(block))

    def binding_issue(self):
        loc = self.block.locator
        equation = loc.get('pdf_equation')
        inline = loc.get('pdf_inline_formula')
        expected = (bool(equation)+len(inline['formulas']) if inline else bool(equation))
        if (len(self.paragraph_spans)!=expected or len(self.cell_spans)!=len(loc.get('pdf_cell_readings',()))
                or inline and not inline['formulas']):
            return 'An extracted reading no longer matches its source span or table cell. Verify the original.'
        return None

    def has_formula(self):
        from .source_math import MATH_SPANS

        return bool(self.paragraph_spans) or any(span['kind'] in MATH_SPANS
                                                for span in self.block.locator.get('inline_semantics',()))

    def paragraph(self, note_policy, *, modern, contextual, unified, projected, extra_spans=(), projection_audit=None, omit_citations=False):
        from .epub_semantics import reading

        block = self.block
        authored = block.locator.get('inline_semantics')
        if not projected:
            text = prepared_paragraph(block,unified=unified)
            if modern and (authored or omit_citations):
                return reading(block,note_policy,with_spans=True,projection_audit=projection_audit,
                               extra_spans=extra_spans if omit_citations else (),omit_citations=omit_citations)
            protected = [(0,len(text))] if contextual and block.locator.get('pdf_equation') else None
            return text,protected
        extras = [*(span for span,_ in self.paragraph_spans),*extra_spans]
        if paginated(block):
            from .pdf_layout import line_wrap_edits

            extras.extend({'kind':'layout_reading','source_start':a,'source_end':b,
                           'source':block.source[a:b],'reading':value}
                          for a,b,value in line_wrap_edits(block.source,block.locator.get('line_wrap_joins',())))
            if block.role=='heading' and block.locator.get('ruled_panel') and block.source[-1:] not in '.!?':
                end = len(block.source)
                extras.append({'kind':'layout_reading','source_start':end,'source_end':end,'source':'','reading':'.'})
        if authored or extras:
            return reading(block,note_policy,with_spans=True,extra_spans=extras,projection_audit=projection_audit,
                           omit_citations=omit_citations)
        return block.source,None

    def table(self, note_policy, column_headers, *, projected):
        from .table_readings import semantic_cells

        if projected:
            readings,protected,suffix,caption = semantic_cells(
                self.block,note_policy,projected=[cell for cell,_ in self.cell_spans])
            if not readings and column_headers is None:
                readings = self.block.locator.get('ruby_cells',())
            return readings,protected,suffix,caption
        if column_headers is not None:
            return semantic_cells(self.block,note_policy)
        # Reproduce table plans made before semantic cells owned all resolved readings.
        readings = [*self.block.locator.get('ruby_cells',()),*self.block.locator.get('pdf_cell_readings',())]
        protected = {(cell['row'],cell['column']):[(0,len(cell['reading']))]
                     for cell in self.block.locator.get('pdf_cell_readings',())}
        return readings,protected,'',''


def chapter_layout(document, policy, *, by_source, unified):
    from .pdf_layout import structure_policy

    return structure_policy(document,policy,by_source=by_source,
                            paginated_source=any(paginated(block) for block in document.blocks) if unified else None)


def chapter_at(block, position, chapters, *, by_source, unified):
    location = block.locator
    chapter, chapter_id = block.chapter, location.get('chapter_id')
    if not (paginated(block) if unified else location.get('format') in ('pdf','scan')):
        return chapter, chapter_id
    if by_source and not chapters and chapter_id is None:
        if unified or location.get('format') == 'pdf':
            return 'Opening','pdf:unclassified'
    if by_source and chapters:
        chapter, chapter_id = 'Opening','pdf:opening'
    for start,title in chapters.items():
        if start <= (position if by_source else location['page']):
            chapter = title
            if by_source:
                chapter_id = 'pdf-source:'+str(start)
    return chapter, chapter_id


def layout_disputes(document, overrides, *, expanded, margin_numbers, unified):
    from .pdf_flow import insertions

    if unified:
        pages = [row for row in document.inventory if isinstance(row,dict) and type(row.get('page')) is int
                 and isinstance(row.get('size'),(tuple,list)) and len(row['size'])==2]
    else:
        pages = document.inventory if document.format == 'pdf' else []
    if not pages:
        return {}
    blocked = {}
    page_label = 'printed pages' if unified else 'PDF pages'
    for finding in insertions(document.blocks,pages,expanded=expanded,margin_numbers=margin_numbers,
                              page_label=page_label):
        choice = overrides.get(finding['block'],{})
        if choice.get('action')=='companion' or choice.get('placement')=='caption_after_paragraph':
            continue
        for ident in finding['source_blocks']:
            blocked[ident] = finding['reason']
    return blocked


def split_printed_word(left, right, speech, *, unified):
    right_page = right.locator.get('page')
    if unified:
        left_page = left.locator.get('page')
        if not (paginated(left) and paginated(right) and left_page != right_page):
            return False
    elif right.locator.get('format') != 'pdf' or left.locator.get('page') == right_page:
        return False
    return re.search(r'[A-Za-z]{2,}-$',speech) is not None


@dataclass(frozen=True)
class ReadingEvidence:
    soft_wraps: bool
    logical_order: bool
    reliable_repetition: bool
    printed_layout: bool
    quoted_material: bool


def reading_evidence(block, *, unified):
    loc = block.locator
    native_line = 'line' in loc and not block.issue
    old_quote = loc.get('format') == 'markdown' and loc.get('exact','').lstrip().startswith('>')
    if unified:
        logical = loc.get('page') is None or loc.get('verified_transcription',False)
        return ReadingEvidence(soft_wraps(block),logical,
                               logical or native_line and loc.get('page') is not None,loc.get('page') is not None,
                               bool(loc.get('block_quote') or old_quote))
    logical = legacy_prose_scope(block)
    pdf = loc.get('format') == 'pdf'
    return ReadingEvidence(loc.get('format') == 'text',logical,logical or pdf and native_line,pdf,old_quote)


def adjacent_native_lines(left, right, *, same_paragraph=True):
    """Use geometry for reading flow between two native body lines."""
    a, b = left.locator, right.locator
    if (left.role != 'body' or right.role != 'body' or left.issue or right.issue
            or left.chapter != right.chapter or a.get('chapter_id') != b.get('chapter_id')
            or a.get('format') != 'pdf' or b.get('format') != 'pdf'
            or not a.get('page') or a['page'] != b.get('page')
            or 'line' not in a or b.get('line') != a['line'] + 1
            or not a.get('rect') or not b.get('rect')):
        return False
    ax, ay, _, atop = a['rect']
    bx, by, _, btop = b['rect']
    height = max(atop - ay, btop - by)
    advance = (atop + ay - btop - by) / 2
    a_tag, b_tag = a.get('tagged_paragraph'), b.get('tagged_paragraph')
    if same_paragraph and a_tag != b_tag:
        return False
    max_indent = 2 if a_tag is not None else .24
    return abs(ax - bx) <= max_indent * height and .85 * height <= advance <= 1.75 * height


class SourcePassages:
    """Shared source facts for a single immutable planning view."""

    def __init__(self, document, *, unified):
        self.unified = unified
        self.legacy_paginated_prose = document.format == 'pdf'
        self.blocks = document.blocks
        self.links = {}
        if unified or self.legacy_paginated_prose:
            self.links = {(left.id,right.id): self.continuation(left,right)
                          for left,right in zip(self.blocks,self.blocks[1:])
                          if left.locator.get('page') is not None}

    def continuation(self, left, right):
        a,b = left.locator,right.locator
        if (left.role != 'body' or right.role != 'body' or left.issue or right.issue
                or left.chapter != right.chapter or a.get('page') != b.get('page')):
            return Continuation.NONE
        if self.unified and (a.get('chapter_id') != b.get('chapter_id')
                            or a.get('member') != b.get('member')
                            or a.get('occurrence') != b.get('occurrence')
                            or has_authored_breaks(left) or has_authored_breaks(right)):
            return Continuation.NONE
        if adjacent_native_lines(left,right):
            return Continuation.PARAGRAPH if a.get('tagged_paragraph') is not None else Continuation.ALIGNED_LINES
        return Continuation.PAGE

    def allows_line_links(self):
        return self.unified or self.legacy_paginated_prose

    def between(self, left, right):
        return self.links.get((left.id,right.id),Continuation.NONE)

    def speaker_context(self, blocks, *, continues, mail_quotes=None):
        """Give the scanner and reviewer the same visible prose at native offsets.

        Only separators between blocks are synthetic. Keep an entry per original
        block so a report spanning a print wrap retains both source anchors.
        """
        chunks, locations = [], []
        position = 0
        for block in blocks:
            text = visible_source(block,unified=self.unified)
            if mail_quotes and block.id in mail_quotes:
                first,start,end = mail_quotes[block.id]
                text = text[:first]+' '+text[first+1:start]+' '*(end-start)+text[end:]
            if locations:
                left = locations[-1][0]
                link = self.between(left,block)
                separator = '\n\n'
                if self.unified and (link == Continuation.PARAGRAPH or
                                     link == Continuation.ALIGNED_LINES and continues(chunks[-1], text)):
                    separator = ' '
                chunks.append(separator)
                position += len(separator)
            locations.append((block,position,position+len(text)))
            chunks.append(text)
            position += len(text)
        return ''.join(chunks),locations

    def authored_paragraphs(self):
        run = []
        for left,right in zip(self.blocks,self.blocks[1:]):
            if self.between(left,right) == Continuation.PARAGRAPH:
                if not run:
                    run.append(left)
                run.append(right)
            elif run:
                yield run
                run = []
        if run:
            yield run

    def joined_prose(self, blocks):
        if len(blocks) < 2:
            return False
        if not self.unified:
            return all(block.locator.get('format') == 'pdf' for block in blocks)
        return all(self.between(left,right) for left,right in zip(blocks,blocks[1:]))

    def text(self, block, *, legacy_layout=True):
        return prose_text(block,unified=self.unified,legacy_layout=legacy_layout)
