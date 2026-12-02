"""Find source characters whose spoken reading needs evidence."""
from collections import defaultdict
import re

from .abbreviations import EMAIL_LOCAL
from .core import digest


REVIEW_CHARS = re.compile(r'[\u0000-\u0008\u000b\u000c\u000e-\u001f\u007f-\u009f\ufffd\ue000-\uf8ff\U000f0000-\U000ffffd\U00100000-\U0010fffd]')
MAILBOX = rf'<(?P<address>{EMAIL_LOCAL}@[\w.-]+\.[A-Za-z]{{2,}})>'
MAIL_ADDRESS = re.compile(rf'[ \t\r\n]*{MAILBOX}[ \t\r\n]*')
MAIL_HEADER = re.compile(
    rf'[ \t]*(?P<field>from|to|cc|bcc):[ \t]+(?P<opening>["“])'
    rf'(?P<name>[^"“”\ufffd\r\n<>]{{1,120}})(?P<ending>["”]|\ufffd+)'
    rf'(?:[ \t\r\n]+{MAILBOX})?[ \t\r\n]*', re.I)
MAIL_CLOSING_QUOTE = {'"':'"', '“':'”'}


def suspect_characters(text):
    samples = []
    count = 0
    for match in REVIEW_CHARS.finditer(text):
        count += 1
        if len(samples) < 32:
            samples.append({'start': match.start(), 'end': match.end(), 'codepoint': f'U+{ord(match[0]):04X}'})
    return {'count': count, 'samples': samples} if count else None


def mail_headers(blocks, overrides=()):
    """Read the printed display name and its locally attached mailbox."""
    for index, block in enumerate(blocks):
        if block.role!='body' or block.issue or block.id in overrides:
            continue
        match = MAIL_HEADER.fullmatch(block.source)
        if not match or not match['name'].strip() or REVIEW_CHARS.search(match['name']):
            continue
        address_block = block
        address = match['address']
        if address is None:
            if index+1==len(blocks):
                continue
            address_block = blocks[index+1]
            if (address_block.role!='body' or address_block.issue or address_block.id in overrides
                    or address_block.chapter!=block.chapter
                    or any(address_block.locator.get(k)!=block.locator.get(k)
                           for k in ('format','path','occurrence','page','chapter_id'))):
                continue
            address_match = MAIL_ADDRESS.fullmatch(address_block.source)
            if not address_match:
                continue
            address = address_match['address']
        closing = MAIL_CLOSING_QUOTE[match['opening']]
        if match['ending']==closing or match['ending'].startswith('\ufffd'):
            yield block, match, address_block, address, closing


def repeated_mail_headers(blocks, overrides):
    """Restore only the closing punctuation of a corroborated mail field."""
    if not any('\ufffd' in block.source for block in blocks):
        return {}
    intact, damaged = defaultdict(dict), []
    for block, match, address_block, address, closing in mail_headers(blocks,overrides):
        key = match['field'].casefold(), address
        witness = {'block':block.id, 'sha256':digest(block.source.encode()),
                   'address_block':address_block.id, 'address_sha256':digest(address_block.source.encode())}
        if match['ending']==closing:
            intact[key].setdefault(match['name'], witness)
        else:
            damaged.append((key, match, witness, closing))
    repairs = {}
    for key, match, witness, closing in damaged:
        names = intact.get(key)
        if names and names.keys()=={match['name']}:
            start, end = match.span('ending')
            repairs[witness['block']] = {'kind':'repeated_mail_header', 'start':start, 'end':end,
                                         'replacement':closing, 'target':witness,
                                         'witness':names[match['name']]}
    return repairs
