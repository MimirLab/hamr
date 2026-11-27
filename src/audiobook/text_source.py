"""Decode plain text without guessing legacy encodings or inventing structure."""
import codecs
import re

from .core import Document, Error, digest


def publisher_encoding(data):
    """Read a legacy Project Gutenberg declaration before the book body."""
    header = data[:8192].lstrip(b' \t\r\n')
    if not re.match(rb'(?:The )?Project Gutenberg eBook\b',header,re.I):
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

    def finish(end, last):
        exact = text[start:end]
        loc = {'format': 'text', 'lines': [first, last], 'start': start, 'end': end, 'exact': exact}
        out.append(block(exact.rstrip('\r\n'), loc, evidence=['Exact decoded lines in source order']))

    for status in physical_lines(text):
        lines += 1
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
    return Document('Text document', 'text', digest(data), out, inventory=inventory)
