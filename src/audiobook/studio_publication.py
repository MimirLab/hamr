"""Studio's display layer. Never feed an edition suggestion back into a Document."""
from datetime import datetime, timezone
from io import BytesIO
import re
import unicodedata

from PIL import Image, ImageOps

from . import jobs, media
from .core import Error, atomic, digest, key, loadjson, writejson

FIELDS = ('title', 'authors', 'series', 'series_part', 'publisher', 'journal', 'date',
          'isbn', 'doi', 'topics', 'synopsis')
EXPORT = ('title', 'authors', 'series', 'series_part', 'cover')
GENERIC = {'book', 'document', 'pdf document', 'text document', 'untitled', 'my story'}
DOI = re.compile(r'10\.\d{4,9}/[-._;()/:A-Z0-9]+', re.I)
ISBN = re.compile(r'(?:97[89][\s-]*)?(?:\d[\s-]*){9}[\dX](?!\d)', re.I)
MAX_IMAGE = 12*1024*1024


def now():
    return datetime.now(timezone.utc).isoformat(timespec='seconds')


def clean(value, limit=240):
    return ' '.join(str(value or '').replace('\0','').split())[:limit]


def normal(value):
    return ' '.join(re.findall(r'[^\W_]+', unicodedata.normalize('NFKC', value).casefold()))


def isbn(value):
    digits = re.sub(r'[\s-]', '', value.upper())
    if len(digits)==10 and digits[:9].isdigit() and (digits[-1].isdigit() or digits[-1]=='X'):
        if sum((10-i)*(10 if d=='X' else int(d)) for i,d in enumerate(digits)) % 11:
            return ''
        digits = '978'+digits[:9]
        return digits+str(-sum(int(d)*(1+2*(i%2)) for i,d in enumerate(digits)) % 10)
    if (len(digits)==13 and digits.isdigit() and digits[:3] in ('978','979')
            and not sum(int(d)*(1+2*(i%2)) for i,d in enumerate(digits))%10):
        return digits
    return ''


def fields(data):
    """Bound provider and user strings before persisting or displaying them."""
    result = {}
    for name in FIELDS:
        if name not in data:
            continue
        value = data[name]
        if name in ('authors','topics'):
            if not isinstance(value,list) or any(not isinstance(x,str) for x in value):
                raise ValueError
            result[name] = list(dict.fromkeys(clean(x,120) for x in value if clean(x)))[:50]
        elif isinstance(value,str):
            result[name] = clean(value, 1200 if name=='synopsis' else 240)
        else:
            raise ValueError
    return result


def edition_byline(front, title):
    """Prefer a printed title/byline pair corroborated by the edition header."""
    from .text_source import PUBLISHER_OPENING

    if not front or not re.match(PUBLISHER_OPENING,front[0],re.I):
        return
    labels = [line.partition(':')[2].strip() for line in front if line.lower().startswith('title:')]
    authors = [line.partition(':')[2].strip() for line in front if line.lower().startswith('author:')]
    if len(labels)!=1 or len(authors)!=1 or not labels[0] or not authors[0]:
        return
    name,author = labels[0],authors[0]
    if normal(title)!=normal(f'{name}, by {author}'):
        return
    for i,line in enumerate(front):
        if normal(line)==normal(f'By {author}') and any(
                normal(' '.join(front[i-n:i]))==normal(name) for n in range(1,min(i,3)+1)):
            return name,author


def local_details(doc):
    meta = doc.get('metadata',{})
    data = fields({**meta.get('publication',{}),
                   **{k:meta[k] for k in ('authors','series','series_part') if meta.get(k)}})
    if data.get('synopsis') and '<' in data['synopsis']:
        from bs4 import BeautifulSoup
        data['synopsis']=clean(BeautifulSoup(data['synopsis'],'html.parser').get_text(' ',strip=True),1200)
    if data.get('title','').casefold() in GENERIC | {'(anonymous)', 'untitled document'}:
        data.pop('title')
    if data.get('authors') in (['anonymous'], ['(anonymous)']):
        data.pop('authors')
    blocks = doc['blocks'][:60]
    front = []
    for b in blocks:
        if (b['role']=='reference' or b['locator'].get('page',1) not in (1,2)
                or re.match(r'^(references|bibliography|works cited)\s*$', b['source'], re.I)):
            break
        if b['role'] not in ('hidden','footer','header','note'):
            front.extend(clean(line,400) for line in b['source'].splitlines()[:22] if line.strip())
    front = front[:22]
    title = clean(doc.get('title'))
    if not title or title.casefold() in GENERIC:
        title = data.get('title') or next((re.sub(r'^title:\s*','',line,flags=re.I)
            for line in front[:4] if 3<=len(line)<=150 and not line.endswith(('.','!','?','”','"'))
            and not re.match(r'^(doi|isbn|by |author|copyright|https?:|abstract\b|\d+$)',line,re.I)), '')
    if len(data.get('authors',[]))<=1 and (printed:=edition_byline(front,title)):
        title,author = printed
        data['authors']=[author]
    if title:
        data['title'] = title
    if not data.get('title') and doc['format'] in ('text','markdown'):
        opening = next((line for line in front if len(line.split())>=4), '')
        if opening:
            data['title'] = ' '.join(opening.split()[:6]).rstrip('.,;:!?')+'…'
    for line in front[:10]:
        if m:=re.fullmatch(r'(?:by\s+|authors?:\s*)(.{2,120})', line,re.I):
            data.setdefault('authors',[m[1]])
    identifiers = [clean(x) for x in meta.get('source_identifiers',())]
    for line in front:
        if re.match(r'^(?:doi\s*:?|https?://(?:dx\.)?doi\.org/|10\.\d{4,9}/|isbn)',line,re.I):
            identifiers.append(line)
    codes, dois = set(), set()
    for item in identifiers:
        if m:=re.fullmatch(r'(?:urn:)?(?:isbn(?:-1[03])?[:\s]*)?('+ISBN.pattern+r')',item,re.I):
            if code:=isbn(m[1]):
                codes.add(code)
        if m:=re.fullmatch(r'(?:doi\s*:?\s*|https?://(?:dx\.)?doi\.org/)?('+DOI.pattern+r')',item,re.I):
            dois.add(m[1].rstrip('.;').lower())
    if len(codes)==1:
        data['isbn']=codes.pop()
    if len(dois)==1:
        data['doi']=dois.pop()
    article = bool(data.get('journal') or meta.get('publication',{}).get('kind')=='article' or data.get('doi') and not data.get('isbn'))
    excerpt = next((clean(b['source'],240) for b in blocks if b['role']=='body'
                    and len(b['source'])>=48 and not re.match(r'^(copyright|isbn|https?://)',b['source'],re.I)), '')
    if not data.get('synopsis'):
        for i,block in enumerate(blocks[:15]):
            if not re.fullmatch(r'(?:abstract|summary|executive summary|synopsis)\s*[:.]?',block['source'].strip(),re.I):
                continue
            if i+1<len(blocks) and blocks[i+1]['role']=='body':
                data['synopsis']=clean(blocks[i+1]['source'],1200)
                break
    return data, article, excerpt


def state(directory, sha):
    path = directory/'presentation.json'
    try:
        if directory.is_symlink() or directory.is_junction() or path.is_symlink():
            raise ValueError
        saved = loadjson(path)
        if isinstance(saved,dict) and saved.get('source')==sha and saved.get('version')==1:
            return saved
    except FileNotFoundError:
        return {'version':1,'source':sha}
    except (ValueError,OSError):
        pass
    # A damaged record may have been explicitly marked private.
    return {'version':1,'source':sha, 'private':True}


def save(directory, data):
    if directory.is_symlink() or directory.is_junction() or not directory.is_dir():
        raise Error('artwork','The job folder is unavailable.')
    writejson(directory/'presentation.json', data, compact=True)


def record(store, job):
    data = state(store.path(job),job['document']['source_sha256'])
    if 'local' not in data:
        local, article, excerpt = local_details(job['document'])
        data.update(local=local, article=article, excerpt=excerpt)
    return data


def public_query(data, doc, filename=''):
    """Only published identifiers, or a bylined publication with a publisher."""
    local = data['local']
    jats = doc.get('metadata',{}).get('publication',{}).get('kind')=='article'
    if data.get('private') or (doc['format'] not in ('epub','pdf','fb2') and not jats):
        return {}
    labels = [filename, local.get('title',''), doc.get('title',''), *[b['source'] for b in doc['blocks'][:12]]]
    if any(re.search(r'\b(?:unpublished|confidential|private|draft\d*|do not distribute)\b',normal(label))
           for label in labels):
        return {}
    if local.get('isbn') or local.get('doi'):
        return {k:local[k] for k in ('isbn','doi','title','authors') if local.get(k)}
    if (local.get('title') and doc.get('metadata',{}).get('authors') and local.get('authors')
            and (local.get('publisher') or local.get('journal'))
            and (doc['format']=='epub' or jats)):
        return {'title':local['title'], 'authors':local['authors'], 'article':data['article']}
    return {}


def publication(job):
    meta = job['document'].get('metadata',{})
    overrides = job.get('metadata_overrides',{})
    tags = {'title':job['document']['title'], 'authors':meta.get('authors',[]),
            'series':meta.get('series'), 'series_part':meta.get('series_part'),
            'cover':'source' if meta.get('cover') else None}
    tags.update({k:v for k,v in overrides.items() if k in EXPORT})
    if 'series' in overrides and not tags['series'] and 'series_part' not in overrides:
        tags['series_part'] = None
    return tags


def display(data, job):
    tags = publication(job)
    match = data.get('match',{})
    chosen = match.get('fields',{})
    local = data.get('local',{})
    values = {**({} if match else data.get('generated',{})), **chosen, **local}
    if data.get('identified'):
        values.update(chosen)
    if local.get('synopsis'):
        values['synopsis']=local['synopsis']
    overrides = job.get('metadata_overrides',{})
    for k in EXPORT[:-1]:
        if k in overrides or (k not in values and tags[k]):
            values[k] = tags[k]
    values.update(data.get('edits',{}))
    values['title'] = values.get('title') or job['document']['title']
    cover = tags['cover']
    if not cover and 'cover' not in overrides:
        cover = match.get('art')
    values['art'] = data.get('picked',{}).get('cover',cover)
    values.update(article=data.get('article',False), seed=data['source'][:8])
    return values


def role_keys(job):
    return {r['id']:key([r['id'],r['label']]) for r in (job['plan'].get('full_cast') or {}).get('roles',[])
            if r['id']!='narrator'}


def detail(data, job):
    shown = display(data,job)
    portraits = {role:data.get('picked',{}).get(slot, data.get('portraits',{}).get(slot))
                 for role,slot in role_keys(job).items()}
    cards = data.get('candidates',[])
    match = data.get('match',{})
    source=None
    if shown.get('synopsis') and 'synopsis' not in data.get('edits',{}):
        if data['local'].get('synopsis'):
            source={'name':'Document'}
        elif match.get('fields',{}).get('synopsis'):
            url=match['url']
            if match.get('work'):
                url='https://openlibrary.org/works/'+match['work']
            source=match.get('synopsisSource') or {'name':match['provider'],'url':url}
        else:
            source={'name':'Local AI'}
    return {**shown, 'synopsisSource':source, 'stamp':key(data), 'edition':publication(job), 'portraits':portraits,'slots':role_keys(job),
            'hasSource':bool(job['document'].get('metadata',{}).get('cover')),
            'authorArt':data.get('authorArt'), 'status':match.get('status'),
            'sourceName':match.get('provider'), 'sourceUrl':match.get('url'),
            'candidates':cards, 'match':match.get('id'), 'artwork':data.get('artwork',{}),
            'private':data.get('private',False),'message':data.get('message',''),
            'generated':[] if match else [k for k in data.get('generated',{})
                           if k not in data.get('edits',{}) and k not in data['local']],
            'excerpt':data.get('excerpt',''), 'edits':list(data.get('edits',{}))}


def image_asset(directory, raw, credit, crop=None):
    if not 0<len(raw)<=MAX_IMAGE or directory.is_symlink() or directory.is_junction() or not directory.is_dir():
        raise ValueError
    try:
        with Image.open(BytesIO(raw),formats=['PNG','JPEG','WEBP']) as src:
            if src.width*src.height>20_000_000 or getattr(src,'is_animated',False):
                raise ValueError
            img = ImageOps.exif_transpose(src).convert('RGB')
            if crop:
                x,y,z = (float(crop[k]) for k in ('x','y','zoom'))
                if not (0<=x<=1 and 0<=y<=1 and 1<=z<=4):
                    raise ValueError
                side = max(1,int(min(img.size)/z))
                left,top = round((img.width-side)*x), round((img.height-side)*y)
                img = img.crop((left,top,left+side,top+side))
            img.thumbnail((1200,1800),Image.Resampling.LANCZOS)
            out = BytesIO()
            img.save(out,'JPEG',quality=90)
    except (OSError,Image.DecompressionBombError, SyntaxError) as exc:
        raise ValueError from exc
    body = out.getvalue()
    identifier = 'art-'+digest(body)
    atomic(directory/(identifier+'.jpg'),body)
    return {**credit, 'id':identifier, 'at':now()}


def update(data, job, directory, value, upload=None):
    action = value['action']
    if action=='edit':
        changes = fields(value['fields'])
        if 'title' in changes and not changes['title']:
            raise Error('title','Give the book a title.')
        data.setdefault('edits',{}).update(changes)
    elif action=='reset':
        data.pop('edits',None)
    elif action in ('select','dismiss'):
        card = next(row for row in data['candidates'] if row['id']==value['id'])
        if action=='dismiss':
            data.setdefault('dismissed',[]).append(card['id'])
            data['candidates'].remove(card)
        if action=='select' or card['id']==data.get('match',{}).get('id'):
            data.pop('portraits',None)
            data.pop('authorArt',None)
            data.pop('match',None)
            data['article']=local_details(job['document'])[1]
            data.pop('identified',None)
        if action=='select':
            data.update(match=card, identified=True, article=card['kind']=='paper')
        data.pop('message',None)
    elif action=='private':
        if type(value['private']) is not bool:
            raise ValueError
        data['private']=value['private']
    elif action=='art':
        role = value.get('role')
        slot = role_keys(job)[role] if role else 'cover'
        picked = data.setdefault('picked',{})
        art = data.setdefault('artwork',{})
        selected = value.get('id')
        if upload is not None or value.get('crop'):
            if upload is None:
                if slot not in art[selected].get('slots',[art[selected]['slot']]):
                    raise ValueError
                upload = media.artwork(directory,selected)
                credit = art[selected]
            else:
                credit = {'slot':slot,'provider':'Your upload'}
            entry = image_asset(directory,upload,credit,value.get('crop') if role else None)
            selected = entry['id']
            if selected in art:
                entry['slots']=list(dict.fromkeys([*art[selected].get('slots',[art[selected]['slot']]),slot]))
            art[selected]=entry
        if selected=='reset':
            picked.pop(slot,None)
        elif selected=='source' and not role and job['document'].get('metadata',{}).get('cover'):
            picked[slot]=selected
        elif selected is None or slot in art[selected].get('slots',[art[selected]['slot']]):
            picked[slot]=selected
        else:
            raise ValueError
    else:
        raise ValueError


def review(data, job):
    shown = display(data,job)
    tags = publication(job)
    updates = {}
    if not shown.get('series') and tags.get('series'):
        shown['series_part']=None
    for k in EXPORT:
        proposed = shown.get('art' if k=='cover' else k) or None
        if (tags[k] or None)!=proposed:
            updates[k] = proposed
    return {'before':tags, 'after':updates, 'token':key([key(data),job['revision'],job['status'],tags,updates])}


def apply(store, data, job, value):
    proposal = review(data,job)
    if value['token']!=proposal['token']:
        raise Error('stale_details','The displayed details changed. Review them again.')
    changes = {k:proposal['after'][k] for k in value['fields']}
    if not changes:
        raise Error('empty_update','Select one or more changes to apply.')
    if 'series_part' in changes and changes['series_part'] and not changes.get('series',proposal['before']['series']):
        raise Error('series','Select a series for this volume first.')
    if 'series' in changes and not changes['series'] and proposal['before'].get('series_part'):
        if 'series_part' not in changes:
            raise Error('series','Select the volume change when clearing the series.')
    credit = data.get('artwork',{}).get(changes.get('cover'))
    if (changes.get('cover') or '').startswith('art-') and (not credit or 'cover' not in credit.get('slots',[credit['slot']])):
        raise Error('artwork','Select a cover with a known source.')
    if credit and value.get('rights') is not True:
        raise Error('cover_rights','Confirm you may use this artwork in the audiobook.')
    if credit:
        credit = {k:credit[k] for k in ('id','at','url','provider','license','creator') if k in credit}
    return jobs.apply_publication(store,job['id'],job['revision'],changes,credit,expected_status=job['status'])
