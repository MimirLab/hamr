"""Project chapter navigation onto ordered source occurrences, never select prose.

Broken/auxiliary targets remain inspectable. Prefix content and repeated source
occurrences stay in the primary reading flow even if navigation omits them.
Landmarks additionally identify optional reference sections, not spine order.
"""
import copy
import re
from .core import Block,key,Error
from .epub_semantics import HEADING_ORDINAL
from .spoken_forms import roman
from .typed_readings import decimal


CHAPTER_PART = re.compile(r'[ \t]+\(([IVXLCDM]+)\)[ \t]*$')
CHAPTER_NUMBER = re.compile(r'([1-9][0-9]{0,2})\.(?=[^\S\n]+[^\W\d_])')
NARRATIVE_SECTIONS={'foreword','preface','introduction','prologue','epilogue','afterword'}
REFERENCE_SECTIONS={'copyright-page','copyright','toc','bibliography','index','colophon','imprint',
                    'credits','acknowledgments','acknowledgements','backmatter','loi','lot'}
REFERENCE_HEADINGS={
    'copyright':'copyright-page','copyright page':'copyright-page','copyright notice':'copyright-page',
    'contents':'toc','table of contents':'toc','bibliography':'bibliography','references':'bibliography',
    'works cited':'bibliography','sources':'bibliography','sources and further reading':'bibliography',
    'further reading':'bibliography','photo credits':'credits','photographic credits':'credits',
    'photography credits':'credits','picture credits':'credits','image credits':'credits','credits':'credits',
    'join our mailing list':'advertisement','sign up to our mailing list':'advertisement',
    'sign up for our newsletter':'advertisement','newsletter':'advertisement',
    'stay in touch':'advertisement','keep in touch':'advertisement',
}


def section_type(value):
    values={token.removeprefix('doc-').removeprefix('z3998:') for token in value.split()}
    for kind in (*sorted(NARRATIVE_SECTIONS),*sorted(REFERENCE_SECTIONS),'bodymatter'):
        if kind in values:return kind
    return None


def reference_regions(body,ranks,landmarks):
    """Bound explicit landmarks and conventional headings within this resource."""
    from .epub_semantics import HEADING_TAGS

    headings=body.find_all(HEADING_TAGS)
    last=max(ranks.values(),default=-1)+1
    regions=[]
    def boundary(node):
        start=ranks.get(id(node),-1)
        if node.name in HEADING_TAGS:
            end=next((ranks[id(h)] for h in headings if ranks[id(h)]>start and h.name<=node.name),last)
        elif node is not body and node.name in ('section','article','aside','nav','div'):
            end=max((ranks.get(id(n),start) for n in node.descendants),default=start)+1
        else:end=last
        return start,end
    for heading in headings:
        title=re.sub(r'[^a-z0-9]+',' ',heading.get_text(' ',strip=True).casefold().replace('&',' and ')).strip()
        kind=REFERENCE_HEADINGS.get(title)
        if not kind and (match:=re.match(r'^(foreword|preface|introduction|prologue|epilogue|afterword)\b',title)):
            kind=match[1]
        if kind:
            start,end=boundary(heading)
            regions.append({'start':start,'end':end,'section':kind,'basis':'Conventional EPUB section heading',
                            'ancestors':{id(n) for n in [heading,*heading.parents]}})
    for entry in landmarks:
        kind=section_type(entry['type'])
        target=body.find(id=entry['anchor']) if entry['anchor'] else body
        if not kind or target is None:continue
        start,end=boundary(target)
        regions.append({'start':start,'end':end,'section':kind,'basis':'Authored EPUB landmark or package guide',
                        'ancestors':{id(n) for n in [target,*target.parents]}})
    return regions


def reference_section(node,rank,regions):
    """Keep explicit narrative sections while classifying optional lookup matter."""
    typed=None
    for ancestor in [node,*node.parents]:
        if hasattr(ancestor,'get'):
            typed=section_type(str(ancestor.get('epub:type',''))+' '+str(ancestor.get('role','')))
            if typed:break
    if typed in NARRATIVE_SECTIONS:return None
    if typed and typed not in ('backmatter','bodymatter'):
        return {'kind':'epub_reference_section','section':typed,'basis':'Explicit EPUB structural section type'}
    candidates=[region for region in regions if region['start']<=rank<region['end']]
    if candidates:
        closest=min(candidates,key=lambda region:(region['end']-region['start'],-region['start']))
        if (typed=='backmatter' and closest['section'] in NARRATIVE_SECTIONS
                and id(ancestor) not in closest['ancestors']):
            return {'kind':'epub_reference_section','section':typed,'basis':'Explicit EPUB back-matter type'}
        if closest['section'] in NARRATIVE_SECTIONS or closest['section']=='bodymatter':return None
        return {'kind':'epub_reference_section','section':closest['section'],'basis':closest['basis']}
    if typed=='backmatter':
        return {'kind':'epub_reference_section','section':typed,'basis':'Explicit EPUB back-matter type'}
    return None


def chapter_title_occurrences(document, eligible=None):
    """Map printed titles and their linked copies to the navigation target block."""
    if document.format!='epub':
        return {}
    navigation = {(entry['path'], ' '.join(entry['label'].split()), entry['anchor'])
                  for record in document.inventory if record.get('kind')=='navigation'
                  for entry in record['entries'] if entry['status']=='resolved'}
    if not navigation:
        return {}
    candidates = {}
    titles = {}
    seen = set()
    for block in document.blocks:
        if (block.role not in ('heading','body') or block.issue or '\n' in block.source
                or (eligible is not None and block.id not in eligible)):
            continue
        loc = block.locator
        label = ' '.join(block.source.split())
        candidates[block.id] = (block,label)
        chapter = loc.get('chapter_id','')
        route = chapter.split(':',2)[-1] if chapter.startswith('epub:') else ''
        path,separator,anchor = route.partition('#')
        if (chapter not in seen and separator and path==loc.get('path') and label==' '.join(block.chapter.split())
                and (path,label,anchor) in navigation):
            titles[block.id] = label
            seen.add(chapter)
    occurrences = {block:block for block in titles}
    for identifier,(block,label) in candidates.items():
        if identifier in occurrences:
            continue
        for link in block.links:
            destination = link.get('destination','')
            if link.get('kind')!='hyperlink' or ' '.join(link.get('label','').split())!=label:
                continue
            if destination.startswith('source.html#') and (target:=destination.removeprefix('source.html#')) in titles:
                if titles[target]==label:
                    occurrences[identifier] = target
                    break
    return occurrences


def chapter_number_reading(block, occupied):
    """Read the leading decimal number of an EPUB navigation target."""
    match = CHAPTER_NUMBER.match(block.source)
    if not match:
        return ()
    end = match.end()
    authored = (span for span in block.locator.get('inline_semantics', ())
                if span['kind'] in (HEADING_ORDINAL,'hidden','literal','note_reference','pronunciation_hint',
                                    'ruby','layout_reading','typed_reading'))
    if any(span['source_start'] < end and span['source_end'] > 0 for span in (*authored, *occupied)):
        return ()
    return ({'kind':'layout_reading', 'source_start':0, 'source_end':end, 'source':match[0],
             'reading':f'Chapter {decimal(match[1])}.', 'origin':'Numbered EPUB chapter heading'},)


def chapter_part_readings(document):
    """Give a Roman suffix its spoken part number when EPUB navigation anchors it."""
    if document.format!='epub':
        return {}
    spans = {}
    for block in document.blocks:
        match = CHAPTER_PART.search(block.source)
        if not match or not block.source[:match.start()].strip() or not (value:=roman(match[1])):
            continue
        start,end = match.start(1)-1,match.end(1)+1
        if any(span['source_start']<end and start<span['source_end']
               for span in block.locator.get('inline_semantics',())
               if span['kind'] in (HEADING_ORDINAL,'hidden','literal','note_reference','pronunciation_hint',
                                    'ruby','layout_reading','typed_reading')):
            continue
        spans[block.id] = {'kind':'layout_reading','source_start':start,'source_end':end,
                           'source':block.source[start:end],'reading':', part '+decimal(str(value)),
                           'value':value,'origin':'EPUB chapter label with a Roman part'}
    readings = {}
    for identifier,target in chapter_title_occurrences(document,spans).items():
        span = spans[identifier]
        readings[identifier] = [span if identifier==target else {**span,'chapter_title_block':target}]
    return readings


def heading_group_passages(blocks, entries):
    """Keep title parts out of prose while retaining authored navigation."""
    groups = {}
    for block in blocks:
        loc = block.locator
        if (member:=loc.get('heading_group')) and block.role in ('body','heading'):
            groups.setdefault((loc['occurrence'],loc['path'],member['rank']),[]).append(block)
    targets = {(item['path'],item['rank']) for item in entries if item['status']=='resolved'}
    for group in groups.values():
        primary = next((part for part in group if part.locator['heading_group']['part']=='heading'),None)
        if primary is None:
            continue
        first = group.index(primary)
        for index,part in enumerate(group):
            part.role = 'heading'
            part.evidence.append('Authored EPUB heading group')
            loc = part.locator
            rank = loc.get('dom_rank',loc.get('text_node_rank',-1))
            if index<first and 'source_range' not in loc and (loc['path'],rank) not in targets:
                part.chapter = primary.chapter
                loc['chapter_id'] = primary.locator['chapter_id']


def route(blocks,entries,soup):
    records=[];warnings=[]
    for index,entry in enumerate(entries):
        item={**entry,'entry':index}
        try:
            document=soup(entry['path']);body=document.find('body') or document
            target=body.find(id=entry['anchor']) if entry['anchor'] else body
            if target is None:raise ValueError('missing anchor')
            ranks={id(n):i for i,n in enumerate(body.descendants)}
            item.update(status='resolved',rank=ranks.get(id(target),-1))
        except (Error,ValueError):
            item['status']='unresolved';warnings.append('EPUB navigation target could not be resolved: '+entry['path']+'#'+entry['anchor'])
        records.append(item)
    by_path={}
    for item in records:
        if item['status']=='resolved':by_path.setdefault(item['path'],[]).append(item)
    result=[];chapter=None;chapter_id=None;active=False;occurrence=None;pending=[]
    for block in blocks:
        loc=block.locator;current_occurrence=loc['occurrence']
        if occurrence!=current_occurrence:
            occurrence=current_occurrence
            pending=sorted(by_path.get(loc['path'],[]),key=lambda e:(e['rank'],e['entry']))
        base_length=loc.get('base_text_length',len(block.source))
        spans=loc.get('inline_semantics',[])
        starts={s['id']:s['source_start'] for s in spans if s['kind']=='anchor'}
        root_rank=loc.get('dom_rank',loc.get('text_node_rank',-1))
        cuts={0,base_length};boundary_ranks={0:root_rank}
        for entry in pending:
            offset=starts.get(entry['anchor'])
            if offset is None or not 0<offset<base_length:continue
            protected=any(s['kind'] in ('mathml','note_reference','pronunciation_hint','ruby',HEADING_ORDINAL) and s['source_start']<offset<s['source_end'] for s in spans)
            in_word=block.source[offset-1].isalnum() and block.source[offset].isalnum()
            if block.role not in ('body','heading','caption') or protected or in_word:
                boundary_ranks[0]=max(boundary_ranks[0],entry['rank'])
                warnings.append('Chapter anchor uses its enclosing source block to preserve a protected span: '+entry['path']+'#'+entry['anchor'])
            else:cuts.add(offset);boundary_ranks[offset]=entry['rank']
        cuts=sorted(cuts);intervals=list(zip(cuts,cuts[1:])) or [(0,0)]
        for start,end in intervals:
            rank=boundary_ranks.get(start,root_rank)
            reached=[e for e in pending if e['rank']<=rank]
            if reached:
                # Multiple labels at one boundary do not create empty chapters.
                latest=max(e['rank'] for e in reached)
                chosen=next(e for e in reached if e['rank']==latest)
                chapter=chosen['label'];chapter_id='epub:'+str(occurrence)+':'+chosen['path']+'#'+chosen['anchor']
                active=True;pending=[e for e in pending if e not in reached]
            elif not active and (chapter!=block.chapter or block.role=='heading'):
                chapter=block.chapter;chapter_id='epub-prefix:'+str(occurrence)+':'+block.id
            if len(intervals)==1:part=block
            else:
                part=copy.deepcopy(block);part.locator['source_range']=[start,end]
                part.id='b'+key({'origin':block.id,'source_range':[start,end]})[:16]
                part.links=[{**link,**({'source_start':link['source_start']-start} if 'source_start' in link else {})} for link in block.links if start<=link.get('source_start',base_length-1)<end]
                part.source=block.source[start:end]
                selected=[]
                for span in spans:
                    a,b=span['source_start'],span['source_end']
                    intersects=(a<b and a<end and b>start) or (a==b and start<=a<end) or (a==b==end==base_length)
                    if not intersects:continue
                    item={**span,'source_start':max(start,a)-start,'source_end':min(end,b)-start}
                    item['source']=part.source[item['source_start']:item['source_end']];selected.append(item)
                part.locator['inline_semantics']=selected
                part.evidence.append('Source interval bounded by authored chapter navigation; ordered text retained')
            part.chapter=chapter or block.chapter;part.locator['chapter_id']=chapter_id or 'epub:'+str(occurrence)+':'+block.id
            result.append(part)
    return result,records,warnings
