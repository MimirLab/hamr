"""Preserve explicit XHTML roles before plain-text concatenation loses them."""
import re
import unicodedata
from bs4 import Comment, Declaration, Doctype, NavigableString, ProcessingInstruction
from .source_math import MATH_SPANS, mathml, speak as speak_math

EMBEDDED = ('audio', 'canvas', 'embed', 'iframe', 'object', 'video')
NON_TEXT = (Comment, Declaration, Doctype, ProcessingInstruction)
HEADING_TAGS=('h1','h2','h3','h4','h5','h6')
IMAGE_PLACEHOLDERS = {'image','images','picture','pictures','photo','photos','photograph','photographs',
                      'figure','figures','ornament','decoration','decorative image','divider','separator',
                      'page break','section break','scene break','chapter break','line break','spacer','blank'}
IMAGE_BREAKS = {'page break','section break','scene break','chapter break','line break',
                'ornament','divider','separator'}
HEADING_ORDINAL='heading_ordinal'
LETTER_SIGNOFF='letter_signoff'
AUDIT_SPANS={'hyperlink','title_style','emphasis','display_case','font_style','math_script','math_vector',
             'abbreviation_label',HEADING_ORDINAL,LETTER_SIGNOFF}
SIGNED=re.compile(r'''["“‘']?(\(signed\),?)(?=\s)''',re.I)
COUNTED_BEAT = r'(?:0|[1-9][0-9]?)(?:…|\.{3})'
COUNTED_BEATS = re.compile(rf'{COUNTED_BEAT}(?:[ \t]+{COUNTED_BEAT})+')
HAN_NAMES=('CJK UNIFIED IDEOGRAPH','CJK COMPATIBILITY IDEOGRAPH')
KANA_NAMES=('HIRAGANA LETTER','KATAKANA LETTER')
KANA_MARKS={'KATAKANA-HIRAGANA PROLONGED SOUND MARK','HIRAGANA ITERATION MARK','HIRAGANA VOICED ITERATION MARK',
            'KATAKANA ITERATION MARK','KATAKANA VOICED ITERATION MARK'}

def heading_groups(body, ranks):
    """Relate direct title paragraphs to their authored heading."""
    result = {}
    for group in body.find_all('hgroup'):
        headings = group.find_all(HEADING_TAGS,recursive=False)
        if len(headings)!=1:
            continue
        heading, = headings
        rank = ranks[id(group)]
        result[id(heading)] = {'rank':rank,'part':'heading'}
        for paragraph in group.find_all('p',recursive=False):
            result[id(paragraph)] = {'rank':rank,'part':'subtitle'}
    return result


def heading_ordinal(node, start, value):
    """Bind a numeral to the publisher's explicit ordinal markup."""
    from .spoken_forms import roman
    from .typed_readings import decimal

    tags = set(node.get('epub:type','').split())
    if 'z3998:roman' not in tags or not tags.intersection(('ordinal','z3998:ordinal')):
        return None
    numeral = value.strip()
    number = roman(numeral)
    if number is None:
        return None
    start += len(value)-len(value.lstrip())
    return {'kind':HEADING_ORDINAL,'source_start':start,'source_end':start+len(numeral),
            'reading':decimal(str(number)),'value':number,'origin':'Explicit EPUB Roman heading ordinal'}


def qualify_heading_ordinals(node, source, spans):
    section = node.find_parent(('section','article'))
    chapter = section is not None and 'chapter' in section.get('epub:type','').split()
    authored_label = any(s['kind']=='generated_label' for s in spans)
    blockers = [s for s in spans if s['kind'] in ('hidden','literal','note_reference','pronunciation_hint')]
    retained = []
    for span in spans:
        if span['kind']==HEADING_ORDINAL:
            start,end = span['source_start'],span['source_end']
            if any(s['source_start']<end and start<s['source_end'] for s in blockers):
                continue
            name = 'Chapter ' if chapter and span['source']==source and not authored_label else ''
            span['reading'] = name+span['reading']
        retained.append(span)
    return retained


def signoff_roles(node):
    if node.name!='p':
        return ()
    footer = node.find_parent(('footer','blockquote'))
    if footer is None or footer.name!='footer':
        return ()
    quotation = footer.find_parent('blockquote')
    if quotation is None:
        return ()
    if 'z3998:letter' in quotation.get('epub:type','').split():
        return ('z3998:sender','z3998:signature')
    return ('z3998:signature',)


def signoff_label(source, spans, signers, origin):
    """Bind a printed signature label to the immediately following marked name."""
    if not (label:=SIGNED.match(source)):
        return None
    blockers = [(s['source_start'],s['source_end']) for s in spans
                if s['kind'] in ('hidden','literal','note_reference','pronunciation_hint')]
    start,end = label.span(1)
    if any(a<end and b>start for a,b in blockers):
        return None
    for first,last in signers:
        first = max(end,first)
        if source[end:first].strip() or any(a<=first and b>=last for a,b in blockers):
            continue
        if any(c.isalnum() and not any(a<=i<b for a,b in blockers)
               for i,c in enumerate(source[first:last],first)):
            return {'kind':LETTER_SIGNOFF,'source_start':start,'source_end':end,'source':label[1],'origin':origin}
    return None


def signoff_reading(block):
    """Change pause punctuation for speech while retaining the printed sign-off."""
    for span in block.locator.get('inline_semantics',()):
        if span['kind']!=LETTER_SIGNOFF:
            continue
        source = block.source
        match = SIGNED.match(source)
        if match is None or (span['source_start'],span['source_end'],span['source'])!=(*match.span(1),match[1]):
            continue
        edits = [{**span,'kind':'typed_reading','reading':'Signed,'}]
        end = len(source.rstrip('”’"\'»)]'))
        if source[end-1:end] not in ('.','!','?','…',':',';',',','—'):
            edits.append({'kind':'typed_reading','source_start':end,'source_end':end,'source':'','reading':'.',
                          'origin':span['origin']})
        return edits
    return ()


def counted_beat_readings(block, occupied):
    """Speak an explicitly styled sequential count while preserving its pauses."""
    from .typed_readings import decimal

    spans = block.locator.get('inline_semantics',())
    blocked = [*occupied,*(span for span in spans if span['kind'] in MATH_SPANS or span['kind'] in (
        'hidden','literal','note_reference','pronunciation_hint','ruby','layout_reading','typed_reading'))]
    italics = sorted((span for span in spans if span['kind']=='font_style' and span.get('style')=='italic'),
                     key=lambda span:(span['source_start'],-span['source_end']))
    readings = []
    for span in italics:
        start,end,text = span['source_start'],span['source_end'],span['source']
        if (block.source[start:end]!=text or not COUNTED_BEATS.fullmatch(text)
                or any(other['source_start']<end and start<other['source_end'] for other in blocked)):
            continue
        values = [int(value) for value in re.findall(r'[0-9]+',text)]
        steps = {right-left for left,right in zip(values,values[1:])}
        if steps not in ({1},{-1}):
            continue
        reading = re.sub(r'[0-9]+',lambda match:decimal(match[0]),text)
        if not (prefix:=block.source[:start].rstrip()) or prefix[-1] in '.!?':
            reading = reading.capitalize()
        edit = {'kind':'typed_reading','source_start':start,'source_end':end,'source':text,
                'reading':reading,'values':values,'origin':'Printed italic count with ellipses'}
        readings.append(edit)
        blocked.append(edit)
    return readings


def noteref(node):
    return getattr(node,'attrs',None) is not None and ('noteref' in str(node.get('epub:type','')) or node.get('role')=='doc-noteref')

def note_container(node):
    if not hasattr(node,'get'):
        return False
    if any(value in str(node.get('epub:type','')).split() for value in ('footnote','endnote')) or node.get('role') in ('doc-footnote','doc-endnote'):
        return True
    if node.parent is None or (node.name!='li' and node.get('role')!='listitem'):
        return False
    if node.parent.name not in ('ol','ul') and node.parent.get('role')!='list':
        return False
    for ancestor in node.parent.parents:
        if ancestor.get('role')=='doc-endnotes':
            return True
        if ancestor.name=='li' or ancestor.get('role')=='listitem':
            break
    return False


def language(node):
    for n in [node,*node.parents]:
        if hasattr(n,'get') and (value:=n.get('xml:lang') or n.get('lang')):return value
    return None


def hidden(node):
    if not hasattr(node,'get'):return False
    style=re.sub(r'\s+','',node.get('style','').lower())
    from .epub_styles import properties
    css=properties(node)
    display=css.get('display',{}).get('value');visibility=css.get('visibility',{}).get('value')
    return node.has_attr('hidden') or node.get('aria-hidden')=='true' or css.get('speak',{}).get('value')=='none' or (display=='none' if display is not None else 'display:none' in style) or (visibility=='hidden' if visibility is not None else 'visibility:hidden' in style)


def accessible_label(node):
    if node.get('aria-label'):return node['aria-label'].strip()
    root=node
    while root.parent is not None:root=root.parent
    if node.get('aria-labelledby'):
        labels=[root.find(id=identifier) for identifier in node['aria-labelledby'].split()]
        if all(n is not None for n in labels):return ' '.join(n.get_text(' ',strip=True) for n in labels)
    if node.get('alt'):
        if (node.name in ('img','image') and image_placeholder(node['alt']) in IMAGE_PLACEHOLDERS
                and node.get('title')):return node['title'].strip()
        return node['alt'].strip()
    if node.name=='svg':
        title=node.find('title',recursive=False)
        if title:return title.get_text(' ',strip=True)
    return ''


def image_placeholder(label):
    return re.sub(r'[\s_-]+',' ',label.casefold()).strip(' .:')


def decorative_image(node):
    """Discard null and publisher-placeholder alternatives, not descriptions."""
    alt = node.get('alt')
    if node.name not in ('img','image') or alt is None or (alt.strip() and image_placeholder(alt) not in IMAGE_PLACEHOLDERS):
        return False
    if alt.strip():
        return image_placeholder(accessible_label(node)) in IMAGE_PLACEHOLDERS
    if node.get('role') not in (None,'','none','presentation'):
        return False
    if any(node.get(attr) for attr in ('title','aria-label','aria-labelledby','aria-describedby','aria-details','longdesc')):
        return False
    link=node.find_parent(['a','button'])
    return link is None or bool(link.get_text(' ',strip=True) or accessible_label(link))


def image_descriptions(block):
    descriptions = [span for span in block.locator.get('inline_semantics',())
                    if span['kind']=='object_label' and isinstance(span.get('image_resource'),str)]
    resource = block.locator.get('image_resource')
    if isinstance(resource,str) and not any(s['image_resource']==resource for s in descriptions):
        descriptions.append({'image_resource':resource,'reading':block.source,
                             'decorative':block.role in ('hidden','cover','scene_break')})
    return descriptions


def repeated_image_dividers(blocks):
    """Use repeated standalone unnamed assets between prose, never repeated maps."""
    from collections import defaultdict

    candidates = defaultdict(list)
    for index,block in enumerate(blocks[1:-1],1):
        if block.role not in ('figure','hidden','body','scene_break') or block.locator.get('image_hidden'):
            continue
        images = image_descriptions(block)
        resources = {image['image_resource'] for image in images}
        if len(resources)!=1 or (block.role=='body' and block.source.strip()):
            continue
        if any(label and image_placeholder(label) not in IMAGE_PLACEHOLDERS
               for image in images if (label:=image.get('reading','')).strip()):
            continue
        if not all(neighbor.role=='body' and neighbor.source.strip()
                   for neighbor in (blocks[index-1],blocks[index+1])):
            continue
        candidates[next(iter(resources))].append(block)
    for resource,occurrences in candidates.items():
        if len(occurrences)<3:
            continue
        for block in occurrences:
            block.role='scene_break';block.issue=None
            block.locator['repeated_image_divider']=resource
            for span in block.locator.get('inline_semantics',()):
                if span['kind']=='object_label' and span.get('image_resource')==resource:
                    span.update(decorative=True,issue=None)
            block.evidence.append('Repeated unnamed image resource between prose paragraphs')


def silenced_image_resources(document, policy):
    from .core import Error

    resources=policy.get('silenced_images',[])
    known={image['image_resource'] for block in document.blocks for image in image_descriptions(block)}
    if (not isinstance(resources,list) or any(not isinstance(value,str) for value in resources)
            or len(resources)!=len(set(resources)) or set(resources)-known):
        raise Error('document_policy_images','Silenced images must name distinct image resources from this source.')
    return set(resources)


def with_silenced_images(block, resources):
    from dataclasses import replace

    if not resources or not any(image['image_resource'] in resources for image in image_descriptions(block)):
        return block
    spans=[{**span,'decorative':True,'issue':None}
           if span['kind']=='object_label' and span.get('image_resource') in resources else span
           for span in block.locator.get('inline_semantics',())]
    issue=block.issue
    if issue in ('Image has no authored description; verify whether it carries essential content.',
                 'Image or SVG has no authored accessible description; verify its essential content.'):
        issue=uncertainty(spans)
    role='hidden' if block.role=='figure' and block.locator.get('image_resource') in resources else block.role
    return replace(block,role=role,issue=issue,locator={**block.locator,'inline_semantics':spans})


def table_headers(rows, identifiers):
    """Bind simple column labels and explicit same-table header references."""
    cell_ids={f'{row}:{column}':element['id'] for row,cells in enumerate(rows)
              for column,element in enumerate(cells) if element.get('id') and identifiers[element['id']]==1}
    headers=[cell_ids.get(f'0:{column}') if cell.name=='th' and cell.get('scope') in (None,'col') else None
             for column,cell in enumerate(rows[0])]
    columns={identifier:column for column,identifier in enumerate(headers) if identifier}
    row_headers={}
    overrides={}
    issue=None
    for row,cells in enumerate(rows[1:],1):
        scoped=[column for column,cell in enumerate(cells) if cell.name=='th' and cell.get('scope')=='row']
        row_headers[row]=scoped
        local={cell_ids.get(f'{row}:{column}'):column for column in scoped}
        for column,cell in enumerate(cells):
            if not cell.has_attr('headers'):
                continue
            value=cell['headers']
            refs=set(value.split() if isinstance(value,str) else value)
            matched=refs & columns.keys()
            if len(matched)!=1 or any(ident not in columns and not 0<=local.get(ident,-1)<column for ident in refs):
                issue='Authored table header references need a verified column and row association.'
                continue
            header_column=columns[next(iter(matched))]
            overrides[f'{row}:{column}']=header_column
    locator={'header_ids':headers,'cell_ids':cell_ids,'row_header_columns':row_headers}
    if overrides:locator['header_columns']=overrides
    return locator,issue


def ruby_pronunciation(node):
    """Recognize an unambiguous authored kana reading for each base group."""
    if node.find(['ruby','rtc','br']) or any(parent.name in ('ruby','code','kbd','samp') for parent in node.parents):
        return None
    if any(child.name in ('code','kbd','samp') or hidden(child) or noteref(child) for child in node.find_all(True)):
        return None
    base=[]; readings=[]
    for child in node.children:
        if isinstance(child,NON_TEXT):continue
        if child.name=='rp':continue
        if child.name!='rt':
            base.append(str(child) if isinstance(child,NavigableString) else child.get_text())
            continue
        if child.get('role')=='definition':
            return None
        names=[unicodedata.name(c,'') for c in unicodedata.normalize('NFC',''.join(base).strip())]
        if not any(name.startswith(HAN_NAMES) for name in names) or not all(
                name.startswith(HAN_NAMES+KANA_NAMES) or name in KANA_MARKS or name=='IDEOGRAPHIC ITERATION MARK' for name in names):
            return None
        reading=child.get_text().strip()
        names=[unicodedata.name(c,'') for c in unicodedata.normalize('NFC',reading)]
        if not any(name.startswith(KANA_NAMES) for name in names) or not all(
                name.startswith(KANA_NAMES) or name in KANA_MARKS for name in names):
            return None
        readings.append(reading)
        base.clear()
    return ''.join(readings) if readings and not ''.join(base).strip() else None


def ruby_base(node):
    if node.name in ('rt','rp','rtc','script','style') or hidden(node):
        return ''
    return ''.join(str(child) if isinstance(child,NavigableString) else ruby_base(child)
                   for child in node.children if not isinstance(child,NON_TEXT))


def describe(node,resolve_asset=None,cover_assets=(), *, projected=None, note_markup=None, note_body=False,
             children=None, signoff_origin=None):
    from .epub_citations import entry_element, marked

    pieces=[];spans=[];position=0
    root_children=children
    signoff = signoff_roles(node) if children is None else ()
    signers = []
    def note_target(tag):
        if note_markup:
            if id(tag) in note_markup.wrappers:
                return note_markup.wrappers[id(tag)]
            if id(tag) in note_markup.anchors:
                return None
        return (tag.get('href') or '') if noteref(tag) else None

    def mark_boundary(at):
        spans.append({'kind':'note_boundary','source_start':at,'source_end':at})

    def visit(n):
        nonlocal position
        if isinstance(n,NavigableString):
            if not isinstance(n,NON_TEXT):
                pieces.append(str(n));position+=len(str(n))
            return
        if n.name in ('script','style'):return
        start=position;first_piece=len(pieces)
        paragraph = note_body and n is not node and n.name in ('p','li','dt','dd','pre','blockquote')
        if paragraph:mark_boundary(start)
        if projected and (semantic:=projected.get(id(n))) and semantic['kind'] not in ('speech_owner','tei_quotation'):
            raw=semantic['source']
            pieces.append(raw);position+=len(raw)
            spans.append({**semantic,'source_start':start,'source_end':position})
            if hidden(n):
                spans.append({'kind':'hidden','source_start':start,'source_end':position,
                              'disposition':'companion','evidence':'Explicit hidden declaration'})
            return
        if n.name=='br':
            pieces.append('\n');position+=1
            spans.append({'source_start':start,'source_end':position,'kind':'line_break','origin':'Authored XHTML br element'})
        else:
            for child in (root_children if n is node and root_children is not None else n.children):visit(child)
        end=position
        if end<=start:return
        if paragraph:mark_boundary(end)
        data={'source_start':start,'source_end':end}
        if citation_kind:=marked(n) or ('entry' if entry_element(n) else None):
            spans.append({**data,'kind':'citation','citation_kind':citation_kind})
        if (n is node and signoff_origin or
                signoff and any(tag in n.get('epub:type','').split() for tag in signoff)):
            signers.append((start,end))
        if projected and (semantic:=projected.get(id(n))) and semantic['kind'] in ('speech_owner','tei_quotation'):
            spans.append({**semantic,**data})
        if n.get('id'):spans.append({**data,'kind':'anchor','id':n['id']})
        if node.name in HEADING_TAGS and n.get('epub:type'):
            if ordinal:=heading_ordinal(n,start,''.join(pieces[first_piece:])):
                spans.append(ordinal)
        if hidden(n):spans.append({**data,'kind':'hidden','disposition':'companion','evidence':'Explicit hidden attribute or inline visibility declaration'})
        if (note_body and n.get('role')=='doc-backlink') or (note_markup and id(n) in note_markup.backlinks):
            spans.append({**data,'kind':'hidden','disposition':'companion','evidence':'Authored return link to note reference'})
        if (href:=note_target(n)) is not None:spans.append({**data,'kind':'note_reference','href':href})
        elif n.get('role')=='doc-pagebreak' or 'pagebreak' in str(n.get('epub:type','')).split():
            spans.append({**data,'kind':'pagebreak','label':n.get('aria-label') or n.get('title') or n.get_text(),'disposition':'source page lookup'})
        elif n.name=='math' and not n.find_parent('math'):
            try:reading=speak_math(mathml(n));issue=None
            except ValueError as exc:reading=None;issue=str(exc)
            spans.append({**data,'kind':'mathml','reading':reading,'issue':issue})
        elif n.name in ('sup','sub') and not any(note_target(a) is not None or a.name=='math' for a in n.parents):
            children = n.find_all(True,recursive=False) if n.name=='sup' else []
            if len(children)!=1 or note_target(children[0]) is None or n.get_text(strip=True)!=children[0].get_text(strip=True):
                spans.append({**data,'kind':'superscript' if n.name=='sup' else 'subscript'})
        elif n.name in ('code','kbd','samp'):
            spans.append({**data,'kind':'literal'})
        elif n.name=='ruby':
            base=ruby_base(n)
            annotation=' '.join(t.get_text(' ',strip=True) for t in n.find_all('rt'))
            glosses=' '.join(t.get_text(' ',strip=True) for t in n.find_all('rt',role='definition') if not hidden(t))
            spans.append({**data,'kind':'ruby','base':base,'reading':base+(', meaning '+glosses if glosses else ''),
                          'annotation':annotation,'origin':'Authored ruby base and annotation'})
            if pronunciation:=ruby_pronunciation(n):spans[-1]['pronunciation']=pronunciation
        else:
            from .epub_styles import properties
            alignment=properties(n).get('vertical-align',{}).get('value')
            if alignment in ('super','sub'):spans.append({**data,'kind':'superscript' if alignment=='super' else 'subscript','origin':'Authored CSS vertical alignment'})
        if n.name=='a' and n.get('href') and note_target(n) is None and not (note_markup and id(n) in note_markup.anchors):
            spans.append({**data,'kind':'hyperlink','href':n['href']})
        if n.name=='abbr' and n.get('title'):
            spans.append({**data,'kind':'abbreviation_label','expansion':n['title']})
        if n.name in ('em','strong','cite'):
            spans.append({**data,'kind':'title_style' if n.name=='cite' else 'emphasis','element':n.name})
        from .epub_styles import font_style, properties
        transform=properties(n).get('text-transform',{})
        if transform.get('value') in ('uppercase','lowercase','capitalize'):
            spans.append({**data,'kind':'display_case','transform':transform['value'],'origin':transform['origin']})
        font=font_style(n)
        if font or n.name=='i':
            style=font['value'].casefold() if font else 'italic'
            if style.split()[:1] in (['italic'],['oblique'],['normal']):
                spans.append({**data,'kind':'font_style','style':style,
                              'origin':font['origin'] if font else 'Authored XHTML i element'})
        if n.name in ('msup','msub') and n.find_parent('math'):
            children=[child for child in n.children if getattr(child,'name',None)]
            if len(children)==2 and children[1].name in ('mn','mi'):
                symbol=children[1].get_text()
                if symbol and symbol==symbol.strip() and not children[1].find(True) and ''.join(pieces[first_piece:]).endswith(symbol):
                    spans.append({'source_start':end-len(symbol),'source_end':end,'kind':'math_script',
                                  'relation':'power' if n.name=='msup' else 'index','base':children[0].get_text(),
                                  'value':speak_math(mathml(children[1]))})
        if n.name=='mi' and n.find_parent('math') and n.get('intent') in ('vector',':vector'):
            spans.append({**data,'kind':'math_vector','intent':n['intent']})
        from .pronunciation import attribute
        if attribute(n,'ph'):
            spans.append({**data,'kind':'pronunciation_hint','phoneme':attribute(n,'ph'),'alphabet':attribute(n,'alphabet',inherit=True),'language':language(n),'origin':'inline ssml:ph','applied':False})
        if n.get('lang') or n.get('xml:lang'):
            spans.append({**data,'kind':'language','language':language(n)})
    # Zero-width objects are meaningful too; retain their actual insertion point.
    # Handle them in a wrapper so visit's empty-text early return cannot erase it.
    original_visit=visit
    def visit(n):
        start=position
        original_visit(n)
        if not isinstance(n,NavigableString):
            from .epub_styles import properties
            for side,at in [('before',start),('after',position)]:
                declaration=properties(n).get(side)
                if declaration and declaration['value']:spans.append({'source_start':at,'source_end':at,'kind':'generated_label','reading':declaration['value'],'origin':declaration['origin'],'selector':declaration['selector']})
        if not isinstance(n,NavigableString) and position==start and (href:=note_target(n)) is not None:
            spans.append({'source_start':start,'source_end':start,'kind':'note_reference','href':href})
        if not isinstance(n,NavigableString) and (n.get('role')=='checkbox' or n.name=='input' and n.get('type')=='checkbox'):
            status=n.get('aria-checked')
            if status is None and n.name=='input':status='true' if n.has_attr('checked') else 'false'
            spans.append({'source_start':start,'source_end':start,'kind':'task_status','checked':True if status=='true' else False if status=='false' else None,'origin':'Explicit XHTML checkbox state'})
        if not isinstance(n,NavigableString) and position==start and n.get('id'):
            spans.append({'source_start':start,'source_end':start,'kind':'anchor','id':n['id']})
        if isinstance(n,NavigableString) or n.name not in ('img','image','svg'):return
        if any(hidden(a) for a in [n,*n.parents]):return
        if any(a.name=='svg' and accessible_label(a) for a in n.parents):return
        label=accessible_label(n);href=n.get('src') or n.get('xlink:href') or n.get('href')
        asset=resolve_asset(href) if href and resolve_asset else None
        cover=asset in cover_assets if asset else False
        decorative=decorative_image(n)
        # A wrapper around an image delegates to that image if no label exists.
        if n.name=='svg' and not label and n.find(['img','image']):return
        spans.append({'source_start':start,'source_end':position,'kind':'object_label','source':'',
                      'reading':label,'image_resource':asset,'cover':cover,'decorative':decorative,
                      'inside_note':any(note_target(a) is not None for a in n.parents),
                      'issue':None if label or cover or decorative else 'Image or SVG has no authored accessible description; verify its essential content.'})
    visit(node);raw=''.join(pieces);left=len(raw)-len(raw.lstrip());source=raw.strip()
    for span in spans:
        span['source_start']=max(0,span['source_start']-left)
        span['source_end']=max(0,min(len(source),span['source_end']-left))
        span['source']=source[span['source_start']:span['source_end']]
    if any(span['kind']==HEADING_ORDINAL for span in spans):
        spans = qualify_heading_ordinals(node,source,spans)
    if signers:
        ranges = [(max(0,a-left),min(len(source),b-left)) for a,b in signers]
        origin = signoff_origin or 'Printed label in a quotation footer with an explicit sender or signature'
        if label:=signoff_label(source,spans,ranges,origin):
            spans.append(label)
    from .source_scripts import prepare

    return source,prepare(source,spans)


def reading(block,note_policy='after_paragraph', *, with_spans=False, extra_spans=(), projection_audit=None, omit_citations=False):
    """Project bound roles without guessing at ambiguous presentation."""
    source=block.source;edits=[];spans=[*block.locator.get('inline_semantics',()),*extra_spans]
    layout_edits=set()
    references=[s for s in spans if s['kind']=='note_reference' and not any(h['kind']=='hidden' and h['source_start']<=s['source_start'] and h['source_end']>=s['source_end'] for h in spans)]
    hidden_ranges=[(s['source_start'],s['source_end']) for s in spans if s['kind']=='hidden']

    def note_reading(note):
        if not note or note.get('reference_only'):
            return ''
        text = note.get('reading',note['text'])
        if omit_citations:
            if 'reading_without_citations' in note:
                return note['reading_without_citations']
            from .epub_citations import bibliography_entry, spans as citation_spans
            if bibliography_entry(note['text']) and bibliography_entry(text):
                return ''
            for citation in reversed(citation_spans(text)):
                a,b = citation['source_start'],citation['source_end']
                text = text[:a]+text[b:]
        return text.strip()

    for span in spans:
        a,b=span['source_start'],span['source_end'];kind=span['kind']
        if source[a:b]!=span['source']:continue
        if kind!='hidden' and any(start<=a and b<=end for start,end in hidden_ranges):continue
        if kind in ('note_reference','hidden'):
            note=next((link for link in block.links if link.get('kind')=='note' and link.get('source_start')==a and
                       link.get('reference_href',span.get('href'))==span.get('href')),None)
            value=''
            if kind=='note_reference' and note_policy=='inline' and (note_text:=note_reading(note)):
                value=' Note. '+note_text+' End note. '
            if kind=='note_reference' and not value and (punctuation:=re.match(r'[ \t]*[.!?,;:]',source[b:])):
                a=len(source[:a].rstrip(' \t'))
                b+=len(punctuation[0])-1
            edits.append((a,b,value))
        elif kind=='pagebreak':edits.append((a,b,' '))
        elif kind=='object_label':
            if span.get('inside_note',any(s['source_start']<=a and s['source_end']>=b for s in references)):continue
            edits.append((a,b,'' if span.get('cover') or span.get('decorative') else ' '+span.get('reading','')+' '))
        elif kind=='ruby':edits.append((a,b,span.get('pronunciation',span['reading'])))
        elif kind=='generated_label':
            if not any(s['source_start']<=a and s['source_end']>=b for s in references):edits.append((a,a,' '+span['reading']+' '))
        elif kind=='task_status' and span.get('checked') is not None:edits.append((a,a,'Checked. ' if span['checked'] else 'Unchecked. '))
        elif kind=='lexicon_hint' and span.get('reading') and not span.get('shadowed_by_inline') and not span.get('protected_overlap'):
            edits.append((a,b,span['reading']))
        elif kind in MATH_SPANS or kind in ('typed_reading','layout_reading',HEADING_ORDINAL):
            if span.get('reading'):
                edit = (a,b,span['reading'])
                edits.append(edit)
                if kind=='layout_reading':layout_edits.add(edit)
        elif kind=='subscript':edits.append((a,b,' subscript '+span['source']+' '))
    # Outermost explicit math/note roles win over their nested presentation.
    selected=[]
    for a,b,value in sorted(edits,key=lambda x:(x[0],x[1]!=x[0],-x[1])):
        if selected and a<selected[-1][1]:continue
        selected.append((a,b,value))
    protected=[]
    if with_spans:
        shift=0
        for a,b,value in selected:
            if value and (a,b,value) not in layout_edits:protected.append((a+shift,a+shift+len(value)))
            shift+=len(value)-(b-a)
        for span in spans:
            if span['kind']!='literal':continue
            a,b=span['source_start'],span['source_end']
            if any(x<b and a<y for x,y,_ in selected):continue
            before=sum(len(value)-(y-x) for x,y,value in selected if y<=a)
            after=sum(len(value)-(y-x) for x,y,value in selected if y<=b)
            protected.append((a+before,b+after))
    if projection_audit is not None:
        narration=[]
        shift=0
        for a,b,value in selected:
            if value and any(span['kind'] in ('note_reference','generated_label','object_label')
                             and a<=span['source_start'] and span['source_end']<=b for span in spans):
                narration.append((a+shift,a+shift+len(value)))
            shift+=len(value)-(b-a)
        projection_audit.update(edits=list(selected),narration=narration)
    for a,b,value in reversed(selected):source=source[:a]+value+source[b:]
    before_notes=source
    notes={link['href']:link for link in block.links if link.get('kind')=='note' and any(s['source_start']==link.get('source_start') for s in references)}
    if note_policy=='after_paragraph':
        for note in notes.values():
            if note_text:=note_reading(note):
                source+=' Note. '+note_text+' End note.'
    elif note_policy=='companion' and notes and (not omit_citations or any(note_reading(note) for note in notes.values())):
        source+=' A note is available in the companion.'
    if projection_audit is not None and source!=before_notes:
        suffix=source[len(before_notes):]
        projection_audit['edits'].append((len(block.source),len(block.source),suffix))
        projection_audit['narration'].append((len(before_notes),len(source)))
    return (source,protected) if with_spans else source


def note_issues(block,note_policy):
    if note_policy=='companion':return []
    from .source_notes import references

    def problems(spans,links):
        visible = {}
        for ref in references(spans):
            visible.setdefault(ref['source_start'],set()).add(ref.get('href'))
        return [link['issue'] for link in links if link.get('kind')=='note' and link.get('issue')
                and link.get('source_start') in visible
                and ('reference_href' not in link or link['reference_href'] in visible[link['source_start']])]

    issues = problems(block.locator.get('inline_semantics',()),block.links)
    excluded = {tuple(pair) for pair in block.locator.get('table_hidden_cells',())}
    for cell in block.locator.get('table_cell_semantics',()):
        if (cell['row'],cell['column']) not in excluded:
            issues.extend(problems(cell['spans'],cell['notes']))
    if caption:=block.locator.get('table_caption'):
        issues.extend(problems(caption['spans'],caption['notes']))
    if grid:=block.locator.get('table_grid'):
        from .table_grid import passages

        for part in passages(grid):
            issues.extend(problems(part['spans'],part['notes']))
    return list(dict.fromkeys(issues))


def uncertainty(spans):
    hidden_ranges=[s for s in spans if s['kind']=='hidden']
    for span in spans:
        if span['kind']!='hidden' and any(s['source_start']<=span['source_start'] and s['source_end']>=span['source_end'] for s in hidden_ranges):continue
        if span['kind']=='object_label' and span.get('issue'):return span['issue']
        if span['kind']=='task_status' and span.get('checked') is None:return 'Checkbox has an unresolved or mixed authored state; verify the intended reading.'
        if span['kind']=='superscript' and re.fullmatch(r'[+−-]?\d+',span['source']):
            return 'Styled superscript has no explicit mathematical or linked-note role; verify its meaning before speech.'
        if span['kind'] in MATH_SPANS and span.get('issue'):
            label = 'Explicit MathML' if span['kind']=='mathml' else span.get('origin','Authored equation')
            return label+' needs a verified reading: '+span['issue']
    return None
