"""Decode plain text without guessing legacy encodings or inventing structure."""
import codecs
from dataclasses import replace
import re

from .core import Document, Error, digest


PUBLISHER_OPENING = r"(?:(?:The )?Project Gutenberg eBook\b|Project Gutenberg(?:'|’)s (?=\S))"
PUBLISHER_MARKER = re.compile(
    r'^\*\*\* (START|END) OF (?:THIS|THE) PROJECT GUTENBERG EBOOK ([^\r\n]+?) \*\*\*[ \t\r]*$',re.I|re.M)
PUBLISHER_CLOSING = re.compile(r'End of (?:the )?Project Gutenberg eBook of [^\r\n]+',re.I)
CONTENTS_ROW = re.compile(r'\s*([IVXLCDM]+)\s+([^\r\n]+?)\s{2,}(\d+)\s*')
EDITORIAL_NOTE = re.compile(r'(?:Page\s+\d+\b|Varied\s+hyphenation\b)',re.I)
ILLUSTRATION = re.compile(r'\s*\[Illustration(?::[ \t]*(?P<caption>[^\[\]]+))?\]\s*',re.I)


def publisher_encoding(data):
    """Read a legacy Project Gutenberg declaration before the book body."""
    header = data[:8192].lstrip(b' \t\r\n')
    if not re.match(PUBLISHER_OPENING.encode(),header,re.I):
        return None
    start = re.search(rb'^\*\*\* START OF (?:THIS|THE) PROJECT GUTENBERG EBOOK\b',header,re.I|re.M)
    if start is None:
        return None
    declarations = re.findall(rb'^Character set encoding:[ \t]*([a-z0-9._-]+)[ \t\r]*$',
                              header[:start.start()],re.I|re.M)
    try:
        names = {codecs.lookup(item.decode('ascii')).name for item in declarations}
    except LookupError:
        return None
    if len(names)==1 and names <= {'iso8859-1','cp1252'}:
        return names.pop()
    return None


def physical_lines(text):
    """Yield lines with exact endings, counting only CR and LF as line breaks."""
    return re.finditer(r'[^\r\n]*(?:\r\n|\r|\n)|[^\r\n]+$', text)


def contents_chapters(body):
    """Use a printed chapter table only when every heading also appears in order."""
    candidates = [index for index in range(len(body)-1) if body[index].source.strip().casefold()=='contents'
                  and ' '.join(body[index+1].source.casefold().split())=='chapter page']
    if len(candidates)!=1:
        return None
    first, = candidates
    entries = []
    end = first+2
    while end<len(body) and (entry:=CONTENTS_ROW.fullmatch(body[end].source)):
        number,title,page = entry.groups()
        if entries and int(page)<=entries[-1][2]:
            return None
        entries.append((number,title.strip(),int(page)))
        end += 1
    if len(entries)<2 or len({entry[0] for entry in entries})!=len(entries):
        return None
    headings = []
    next_heading = end
    for entry,(number,title,_) in enumerate(entries):
        heading = ('chapter '+number).casefold()
        accepted = {heading}
        if entry==len(entries)-1:
            accepted.add(heading+' (and last)')
        expected_title = ' '.join(title.casefold().split())
        matches = [index for index in range(next_heading,len(body)-1)
                   if ' '.join(body[index].source.casefold().split()) in accepted
                   and ' '.join(body[index+1].source.casefold().split())==expected_title]
        if len(matches)!=1:
            return None
        index, = matches
        headings.append((index,number,title))
        next_heading = index+2
    return first,end,headings


def publisher_markers(text):
    if not re.match(PUBLISHER_OPENING,text.lstrip(' \t\r\n'),re.I):
        return None
    markers = list(PUBLISHER_MARKER.finditer(text))
    if (len(markers)!=2 or [item[1].casefold() for item in markers]!=['start','end']
            or markers[0][2].casefold()!=markers[1][2].casefold()):
        return None
    return markers


def publisher_layout(text,blocks,markers):
    """Keep the exact publisher apparatus while projecting the marked book body."""
    start,end = markers
    body_start = start.end()+1

    def companion(part, section, reason):
        part.role = 'furniture'
        part.locator['publisher_section'] = section
        part.evidence.append(reason)

    body = []
    for item in blocks:
        a,b = item.locator['start'],item.locator['end']
        if b<=body_start or a>=end.start():
            companion(item,'wrapper','The marked publisher wrapper is retained in the companion.')
        elif a>=body_start and b<=end.start():
            body.append(item)
    if body and PUBLISHER_CLOSING.fullmatch(body[-1].source.strip()):
        companion(body.pop(),'wrapper','The printed publisher closing line is retained in the companion.')
    if (body and body[0].source.startswith('Produced by ')
            and 'Distributed Proofreading Team' in ' '.join(body[0].source.split())):
        companion(body[0],'credit','The transcription credit is retained in the companion.')
    chapters = 0
    if layout:=contents_chapters(body):
        first,last,headings = layout
        for part in body[first:last]:
            companion(part,'contents','The printed contents are retained in the companion and used for chapter navigation.')
        illustrations = body[last:headings[0][0]]
        if (len(illustrations)>1 and illustrations[0].source.strip().casefold()=='illustrations'
                and all(re.search(r'(?:[ \t]{2,}\d+|_Frontispiece_)\s*$',part.source,re.I)
                        for part in illustrations[1:])):
            for part in illustrations:
                companion(part,'illustration_index','The printed illustration index is retained in the companion.')
        notes = [index for index in range(headings[-1][0]+2,len(body))
                 if re.fullmatch(r"Transcriber[’']s notes?:?",body[index].source.strip(),re.I)
                 and re.fullmatch(r'(?:\*\s*){3,}',body[index-1].source.strip())]
        if len(notes)==1:
            first_note = notes[0]
            note_end = first_note+1
            while note_end<len(body) and EDITORIAL_NOTE.match(body[note_end].source.lstrip()):
                note_end += 1
            if note_end>first_note+1:
                for part in body[first_note:note_end]:
                    companion(part,'transcription_notes','The marked transcription notes are retained in the companion.')
        chapter = 'Opening'
        chapter_id = None
        starts = {index:(number,title) for index,number,title in headings}
        heading_rows = {index+offset for index,_,_ in headings for offset in (0,1)}
        for index,part in enumerate(body):
            if index in starts:
                number,title = starts[index]
                chapter,chapter_id = f'Chapter {number} — {title}',f'text:chapter:{number}'
            part.chapter = chapter
            if chapter_id:
                part.locator['chapter_id'] = chapter_id
            if index in heading_rows:
                part.role = 'heading'
        chapters = len(headings)
    title = re.search(r'^Title:[ \t]*([^\r\n]+)',text[:start.start()],re.I|re.M)
    return (title[1].strip() if title else 'Text document'),{'kind':'publisher_layout','publisher':'Project Gutenberg',
               'chapter_count':chapters,'body_start':body_start,'body_end':end.start()}


def gutenberg_plain_text(document):
    return document.format=='text' and any(row.get('kind')=='publisher_layout' and
            row.get('publisher')=='Project Gutenberg' for row in document.inventory)


def imprint(line):
    """Title and byline common to a printed Gutenberg opening and sign-off."""
    normalized = ' '.join(line.split()).casefold()
    match = re.fullmatch(r"(?:the )?project gutenberg(?: ebook of|['’]s) (.+)",normalized)
    return match[1] if match else None


def native_publisher_body(document):
    """Recognize an intact, paired publisher envelope on native PDF lines."""
    blocks = document.blocks
    markers = [i for i,b in enumerate(blocks) if re.match(r'\*\*\* (?:START|END) OF\b',b.source,re.I)]
    if len(markers)!=2:
        return
    start,end = markers
    if (blocks[start].locator.get('page')!=1 or
            not any(b.source.strip()=='*** START: FULL LICENSE ***' for b in blocks[end+1:])):
        return

    def lines(first, stop):
        # Never join a marker across a page, column or intervening block.
        loc = blocks[first].locator
        if not isinstance(loc.get('line'),int):
            return
        for i in range(first,min(stop,first+3)):
            here = blocks[i].locator
            if (not here.get('rect') or here.get('page')!=loc.get('page')
                    or here.get('line')!=loc['line']+i-first
                    or abs(here['rect'][0]-loc['rect'][0])>4):
                break
            yield i+1, ' '.join(' '.join(b.source.split()) for b in blocks[first:i+1])

    def marker(first, kind):
        for stop,text in lines(first,len(blocks)):
            if (match:=PUBLISHER_MARKER.fullmatch(text)) and match[1].casefold()==kind:
                return stop,match[2].casefold()
        return None,None

    begin,title = marker(start,'start')
    _,last = marker(end,'end')
    if (not title or last!=title or end<=begin
            or not any(b.source.strip().casefold()=='title: '+title for b in blocks[:start])
            or not any(b.source.startswith('This eBook is for the use of ') for b in blocks[:start])):
        return
    for closing in range(max(begin+1,end-3),end):
        if not blocks[closing].source.startswith('End of '):
            continue
        for stop,line in lines(closing,end):
            if stop!=end or not (book:=imprint(line[7:])) or book.partition(', by ')[0]!=title:
                continue
            if not any(imprint(text)==book for _,text in lines(0,start)):
                continue
            wrapper = blocks[:begin]+blocks[closing:]
            native = {p['page'] for p in document.inventory if p.get('route')=='native' and not p.get('rotation')}
            if all(b.role=='body' and not b.issue and b.locator.get('page') in native for b in wrapper):
                return range(begin,closing)


def publisher_copy(document, indices):
    """Preserve the imported blocks for source display and previous readers."""
    return replace(document,blocks=[
        replace(b,role='furniture',locator={**b.locator,'publisher_section':'wrapper'},
                evidence=[*b.evidence,'Matching publisher boundaries identify apparatus retained in the companion.'])
        if i in indices else b for i,b in enumerate(document.blocks)])


def production_credit(blocks, i):
    """Check the first body credit against the verified edition's byline."""
    if (not i or i+2>=len(blocks) or blocks[i].role!='body' or blocks[i].issue
            or not re.fullmatch(r"Produced by [A-Z][\w .,'’&-]{2,140}",blocks[i].source.strip())):
        return False
    # Native pages can wrap the opening, marker and printed title.
    def lines(first,stop):
        return ' '.join(' '.join(b.source.split()) for b in blocks[first:stop])

    for n in range(1,min(3,i)+1):
        marker = PUBLISHER_MARKER.fullmatch(lines(i-n,i))
        if marker and marker[1].lower()=='start':
            title = marker[2].casefold()
            break
    else:
        return False
    if not any(lines(i+1,i+1+n).casefold()==title for n in (1,2,3)):
        return False
    return any(imprint(lines(0,n))==title+', '+b.source.strip().casefold()
               for b in blocks[i+2:i+5] if b.source.lower().startswith('by ') for n in (1,2,3))


def preformatted_edition(document):
    """Recognize a complete publisher envelope in two literal layout blocks."""
    first,*_,last = document.blocks
    if any(b.role!='code' or b.issue or not b.locator.get('exact','').startswith('<pre')
           for b in (first,last)):
        return document
    opening,closing = (b.source.replace('’',"'").strip() for b in (first,last))
    markers = publisher_markers(opening+'\n'+closing)
    if not markers or '*** START: FULL LICENSE ***' not in closing:
        return document
    start,end = markers
    if (not start.end()<=len(opening)<end.start() or not re.fullmatch(
            r"(?:Produced by [A-Z][\w .,'&-]{2,140})?",opening[start.end():].strip())
            or closing[:end.start()-len(opening)-1].strip().casefold()!='end of '+opening.splitlines()[0].casefold()):
        return document
    result = publisher_copy(document,{0,len(document.blocks)-1})
    for i,b in enumerate(result.blocks):
        if b.role!='code' or b.issue or not b.locator.get('exact','').startswith('<pre'):
            continue
        if re.fullmatch(r'(?:\*\s*){3,}',b.source):
            result.blocks[i] = replace(b,role='scene_break')
        elif b.source=='THE END' and not any(x.source.strip() for x in result.blocks[i+1:-1]):
            result.blocks[i] = replace(b,role='body')
    return result


def project_apparatus(document, *, layout=False):
    blocks = document.blocks
    if layout and any(b.role=='code' for b in blocks):
        from .source_passages import project_verse
        if len(blocks)>=3:
            document = preformatted_edition(document)
        document = project_verse(document)
        blocks = document.blocks
    if document.format=='pdf':
        from .pdf_headers import project_scan_headers

        if blocks and re.match(PUBLISHER_OPENING,blocks[0].source.lstrip(),re.I):
            if body:=native_publisher_body(document):
                first = body.start
                if layout and production_credit(blocks,first):
                    first += 1
                return publisher_copy(document,set(range(first)) | set(range(body.stop,len(blocks))))
        document = project_scan_headers(document)
        if layout:
            from .pdf_layout import project_scan_wraps
            document = project_scan_wraps(document)
        return document
    if blocks and gutenberg_plain_text(document):
        if layout:
            first = next((i for i,b in enumerate(blocks) if b.locator.get('publisher_section')!='wrapper'),0)
            if production_credit(blocks,first):
                document = publisher_copy(document,{first})
        # A hard wrap can divide a legacy closing line. Match the entire
        # byline, and only immediately inside the paired end marker.
        opening = imprint(blocks[0].source)
        for i,b in enumerate(blocks):
            if (i and opening and b.locator.get('publisher_section')=='wrapper'
                    and (marker:=PUBLISHER_MARKER.fullmatch(b.source.strip()))
                    and marker[1].casefold()=='end' and marker[2].casefold()==opening.partition(', by ')[0]
                    and blocks[i-1].role=='body'
                    and (closing:=re.fullmatch(r'End of (.+)', ' '.join(blocks[i-1].source.split()),re.I))
                    and imprint(closing[1])==opening):
                return publisher_copy(document,{i-1})
    return document


SECTION = re.compile(
    r'(?:(?P<kind>(?i:book|volume|part|chapter|story|adventure))\s+)?'
    r'(?P<number>[1-9]\d{0,3}|[IVXLCDM]+)(?P<dot>[.:]?)'
    r'(?:\s+(?:[—–-]\s*)?(?P<title>[^\n]+))?')


WORD_SECTION = re.compile(
    r'(?P<kind>book|volume|part|chapter|story|adventure)\s+'
    r'(?P<number>[a-z]+(?:[- ‑][a-z]+)?)[.:]?',re.I)
DISPLAY_LINE = re.compile(
    r'(?:THE END|\[(?:Quest|Mission|Achievement|Level|Skill)\b[^][]*\]'
    r'|(?:HP|MP|XP|Health|Mana|Progress):\s*\d+/\d+'
    r'|(?:Day|Night) [1-9]\d{0,3}|[A-Z][\w -]{1,40}, (?:1\d{3}|20\d\d))')


def section_numbers():
    from .spoken_forms import number

    return {number(n):n for n in range(1,100)}


WORD_NUMBERS=section_numbers()


def display_line(block):
    if block.role!='body' or block.locator.get('format') not in ('text','epub') or len(block.source)>90:
        return False
    label=block.source.strip()
    if DISPLAY_LINE.fullmatch(label):
        return True
    match=WORD_SECTION.fullmatch(label)
    return bool(match and word_ordinal(match))


def word_ordinal(match):
    return WORD_NUMBERS.get(re.sub('[-‑]',' ',match['number'].lower()))


def project_chapters(document, *, words=False):
    """Infer navigation on the reading copy. Leave physical text and inventory intact."""
    if document.format!='text' or any(
            b.role=='heading' or b.locator.get('chapter_id') or b.chapter!='Opening'
            for b in document.blocks):
        return document
    from .spoken_forms import roman

    candidates = []
    edges = []
    for i,block in enumerate(document.blocks):
        if (block.role!='body' or block.issue or block.locator.get('format')!='text'
                or len(block.source)>180 or block.source.count('\n')>2):
            continue
        label = ' '.join(block.source.split())
        if words and label.lower() in ('prologue','epilogue'):
            edges.append((i,label))
            continue
        match = SECTION.fullmatch(label)
        if match:
            number = match['number']
            ordinal = int(number) if number.isdigit() else roman(number)
            title = match['title']
        elif words and (match:=WORD_SECTION.fullmatch(label)):
            ordinal = word_ordinal(match)
            title = None
        else:
            continue
        kind = (match['kind'] or '').lower()
        if not ordinal or title and (title.endswith(('.',',',';')) or re.search(r'\s\d+$',title)):
            continue
        if not kind and (number.isdigit() or match['dot']!='.' or not title or not title.isupper()):
            continue
        level = 'part' if kind in ('book','part','volume') else 'chapter' if kind=='chapter' else 'story'
        candidates.append((i,level,ordinal,label))

    # Adjacent entries can be a contents list. A body sequence needs prose
    # between siblings. Numbering may restart inside each part.
    starts = {}
    previous = {}
    labels = {i for i,_,_,_ in candidates}
    if len(edges)==2:
        (first,opening),(last,closing)=edges
        if (first==0 and opening.lower()=='prologue' and closing.lower()=='epilogue'
                and not any(i>last for i in labels)
                and all(any(b.role=='body' and not b.issue and len(b.source.split())>=4
                            for i,b in enumerate(document.blocks[a:z],a) if i not in labels)
                        for a,z in ((1,last),(last+1,len(document.blocks))))):
            starts.update(edges)
    for i,level,number,label in candidates:
        if level=='part':
            previous.pop('chapter',None)
            previous.pop('story',None)
        if level in previous:
            j,prior,name = previous[level]
            if prior<number and any(k not in labels and b.role=='body' and not b.issue
                                   and len(b.source.split())>=4
                                   for k,b in enumerate(document.blocks[j+1:i],j+1)):
                starts[j] = name
                starts[i] = label
        previous[level] = (i,number,label)
    if not starts:
        return document
    blocks = []
    chapter_id = None
    for i,block in enumerate(document.blocks):
        if i in starts:
            chapter = starts[i]
            chapter_id = 'text:section:'+block.id
        if chapter_id and block.role!='furniture':
            locator = {**block.locator,'chapter_id':chapter_id}
            if i in starts and not locator.get('inline_semantics'):
                from .typed_readings import decimal

                # The ordinal is established by its siblings, including when
                # the story title continues on another physical line.
                match = SECTION.match(block.source.lstrip())
                if match and not match['number'].isdigit() and match['kind']:
                    start = len(block.source)-len(block.source.lstrip())+match.start('number')
                    locator['inline_semantics'] = [{
                        'kind':'layout_reading','source':match['number'],'source_start':start,
                        'source_end':start+len(match['number']),'reading':decimal(str(roman(match['number'])))}]
            block = replace(block,chapter=chapter,role='heading' if i in starts else block.role,locator=locator)
        blocks.append(block)
    return replace(document,blocks=blocks)


def project_illustrations(document):
    """Expose a Gutenberg caption's original words and keep its wrapper in source."""
    if not gutenberg_plain_text(document):
        return document
    blocks = []
    for block in document.blocks:
        match = ILLUSTRATION.fullmatch(block.source) if block.role=='body' and not block.issue else None
        if not match:
            blocks.append(block)
            continue
        if match['caption'] is None:
            blocks.append(replace(block,role='placeholder'))
            continue
        if not any(char.isalnum() for char in match['caption']):
            blocks.append(block)
            continue
        first,last = match.span('caption')
        last = first+len(match['caption'].rstrip())
        ending = ' ' if block.source[first:last].rstrip('’”"\'').endswith(('.', '!', '?')) else '.'
        spans = [{'kind':'layout_reading','source_start':start,'source_end':end,
                  'source':block.source[start:end],'reading':reading}
                 for start,end,reading in ((0,first,' '),(last,len(block.source),ending))]
        blocks.append(replace(block,role='caption',
            locator={**block.locator,'publisher_caption':True,
                     'inline_semantics':[*block.locator.get('inline_semantics',()),*spans]},
            evidence=[*block.evidence,'The whole block matches the publisher’s plain-text illustration caption convention.']))
    return replace(document,blocks=blocks)


def plain(data,encoding=None,*,fallback='utf-8'):
    from .importers import block

    automatic = encoding is None
    if encoding is None:
        encoding = fallback
        marks = ((codecs.BOM_UTF32_LE,'utf-32'),(codecs.BOM_UTF32_BE,'utf-32'),
                 (codecs.BOM_UTF16_LE,'utf-16'),(codecs.BOM_UTF16_BE,'utf-16'),(codecs.BOM_UTF8,'utf-8-sig'))
        for mark,codec in marks:
            if data.startswith(mark):
                encoding = codec
                break
    try:
        encoding = codecs.lookup(encoding).name
        ''.encode(encoding)
    except (LookupError, ValueError) as exc:
        raise Error('text_encoding',f'{encoding} does not name a recognized text encoding.',
                    'Choose the known source encoding, such as windows-1252, or export as UTF-8.') from exc
    def decode(selected):
        try:
            return data.decode(selected)
        except UnicodeDecodeError as exc:
            raise Error('text_encoding', f'Plain text cannot be decoded as {selected} at byte {exc.start}.',
                        'Use --encoding for a known legacy encoding or export as UTF-8.') from exc

    declared = None
    try:
        text = decode(encoding)
    except Error:
        if not (automatic and encoding=='utf-8' and (declared:=publisher_encoding(data))):
            raise
        encoding = declared
        text = decode(encoding)
    if '\0' in text:
        raise Error('text_encoding','The decoded file has embedded NUL bytes and may be binary.',
                    'Choose a readable text export or a correctly encoded Unicode copy.')
    out = []
    start = first = None
    lines = blank = 0
    markers = publisher_markers(text)
    layout_boundaries = {markers[0].end()+1,markers[1].start()} if markers else set()

    def finish(end, last):
        exact = text[start:end]
        loc = {'format': 'text', 'lines': [first, last], 'start': start, 'end': end, 'exact': exact}
        out.append(block(exact.rstrip('\r\n'), loc, evidence=['Exact decoded lines in source order']))

    for status in physical_lines(text):
        lines += 1
        if start is not None and status.start() in layout_boundaries:
            finish(status.start(),lines-1)
            start = None
        if not status[0].strip(' \t\r\n'):
            blank += 1
            if start is not None:
                finish(status.start(), lines - 1)
                start = None
        elif start is None:
            start, first = status.start(), lines
    if start is not None:
        finish(len(text), lines)
    inventory = [{'kind': 'decoded_lines', 'encoding': encoding, 'line_count': lines, 'blank_lines': blank,
                  **({'encoding_source':'publisher_header'} if declared else {}),
                  'represented_lines': lines - blank, 'coordinate_basis': 'Decoded Unicode code points, excluding any byte-order mark'}]
    title = 'Text document'
    if markers:
        title,layout = publisher_layout(text,out,markers)
        inventory.append(layout)
    return Document(title, 'text', digest(data), out, inventory=inventory)
