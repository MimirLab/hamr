"""Fixed publication APIs. Only public bibliographic keys cross this boundary."""
from collections import OrderedDict
import json
import re
import time
from urllib.parse import quote, urljoin, urlsplit

import httpx

from . import __version__
from .studio_publication import DOI, MAX_IMAGE, clean, fields, isbn, normal, now

OPEN_LIBRARY = 'Open Library'
WIKI = 'Wikidata & Commons'
FAN = 'Fan artwork'
PROVIDERS = (OPEN_LIBRARY,'OpenAlex','Crossref',WIKI,FAN)
OL = 'https://openlibrary.org'
COMMONS = 'https://commons.wikimedia.org/w/api.php'
HOSTS = {'openlibrary.org','covers.openlibrary.org','archive.org','api.openalex.org','api.crossref.org',
         'query.wikidata.org','commons.wikimedia.org','upload.wikimedia.org','static.wikia.nocookie.net'}
BAD_ART = re.compile(r'\b(group|poster|logo|cast|film|movie|actor|statue|figurine|cosplay|adaptation|television|tv|cover|icon|flag|symbol|screenshot)\b',re.I)


def allowed(url):
    part = urlsplit(url)
    return (part.scheme=='https' and part.netloc==part.hostname and
            (part.hostname in HOSTS or re.fullmatch(r'[a-z0-9-]+\.fandom\.com|(?:ia|dn)\d+\.us\.archive\.org',part.hostname or '')))


class Network:
    """One serial worker per Studio, with a bounded per-session response cache."""
    def __init__(self, stop):
        self.stop = stop
        self.cache = OrderedDict()
        self.next = {}
        self.enabled = lambda: True
        self.client = httpx.Client(headers={'User-Agent':f'HAMR-Studio/{__version__} (https://github.com/MimirLab/hamr)'},
                                   trust_env=False,timeout=httpx.Timeout(8,connect=4))

    def get(self, url, params=None, *, binary=False, token=None):
        url = str(httpx.URL(url,params=params)) if params else url
        cache_key = (url,binary)
        if cache_key in self.cache:
            expiry, result = self.cache[cache_key]
            if expiry>time.monotonic():
                return result
        for _ in range(4):
            if not allowed(url):
                raise ValueError
            host = urlsplit(url).hostname
            delay = max(0,self.next.get(host,0)-time.monotonic())
            if delay>3 or self.stop.wait(delay) or not self.enabled():
                raise ValueError
            self.next[host] = time.monotonic()+(1 if host in ('openlibrary.org','query.wikidata.org') else .35)
            headers = {'Authorization':'Bearer '+token} if token and host=='api.openalex.org' else {}
            with self.client.stream('GET',url,headers=headers) as response:
                if response.is_redirect:
                    url = urljoin(url,response.headers['location'])
                    continue
                if response.status_code in (429,503):
                    retry = response.headers.get('Retry-After','')
                    self.next[host] = time.monotonic()+(int(retry) if retry.isdecimal() else 60)
                if response.status_code==404:
                    return b'' if binary else {}
                response.raise_for_status()
                raw = bytearray()
                for chunk in response.iter_bytes(65536):
                    if len(raw)+len(chunk)>(MAX_IMAGE if binary else 2_000_000) or self.stop.is_set():
                        raise ValueError
                    raw.extend(chunk)
            if binary:
                return bytes(raw)
            result = json.loads(raw)
            if not isinstance(result,dict):
                raise ValueError
            self.cache[cache_key] = (time.monotonic()+1800,result)
            if len(self.cache)>48:
                self.cache.popitem(last=False)
            return result
        raise ValueError


def first(seq):
    return seq[0] if seq else ''


def card(provider, identifier, url, values, kind='book', **extra):
    return {'provider':provider,'id':identifier,'url':url,'at':now(),'kind':kind,
            'fields':fields({k:v for k,v in values.items() if v}), **extra}


def books(net, query):
    args = {'isbn':query['isbn']} if query.get('isbn') else {'title':query['title'],'author':first(query.get('authors'))}
    names = ('key,title,author_name,author_key,cover_i,subject,first_publish_year,editions,editions.key,'
             'editions.title,editions.cover_i,editions.isbn,editions.publisher,editions.publish_date,editions.language')
    result = net.get(OL+'/search.json',{**args,'limit':5,'fields':names})
    for work in result.get('docs',[])[:5]:
        wid = work['key'].split('/')[-1]
        if not re.fullmatch(r'OL\d+W',wid):
            continue
        ed = first(work.get('editions',{}).get('docs')) or {}
        eid = ed.get('key','').split('/')[-1]
        codes = [isbn(x) for x in ed.get('isbn',[]) if isbn(x)]
        exact = query.get('isbn') in codes
        code = query['isbn'] if exact else first(codes)
        code_id = eid if re.fullmatch(r'OL\d+M',eid) else wid
        yield card(OPEN_LIBRARY,code_id,OL+('/works/' if code_id==wid else '/books/')+code_id,
                   {'title':ed.get('title') or work['title'],'authors':work.get('author_name'),
                    'isbn':code, 'date':first(ed.get('publish_date')), 'publisher':first(ed.get('publisher')),
                    'topics':[s for s in work.get('subject',[]) if len(s)<42 and '(' not in s][:5]},
                   work=wid, cover=ed.get('cover_i') or (None if exact else work.get('cover_i')),
                   author=first(work.get('author_key')), language=first(ed.get('language')))


def description(value):
    """Render a short, plain-text catalogue description in Studio only."""
    from bs4 import BeautifulSoup

    if isinstance(value,dict):
        value=value.get('value')
    if not isinstance(value,str):
        return ''
    text = BeautifulSoup(value[:6000],'html.parser').get_text(' ',strip=True) if '<' in value else value[:6000]
    text = re.sub(r'\[([^\]\n]+)\]\([^)\n]*\)',r'\1',text)
    text = re.sub(r'(?im)^\s*(?:#+\s*)?(?:abstract|summary)\s*[:.—-]?\s+', '', text)
    text = clean(text.replace('**',''),6000)
    if len(text)<35 or re.match(r'https?://',text):
        return ''
    if len(text)>800:
        ends = list(re.finditer(r'[.!?。！？](?=\s|$)',text[:800]))
        if ends and ends[-1].end()>=300:
            return text[:ends[-1].end()]
        return (text[:790].rsplit(' ',1)[0] or text[:790]).rstrip(',:;')+'…'
    return text


def abstract(index):
    # OpenAlex encodes words with their offsets. Never allocate by a remote offset.
    if not isinstance(index,dict):
        return ''
    words={}
    for word,positions in index.items():
        if not isinstance(positions,list):
            return ''
        for position in positions:
            if type(position) is not int or position<0 or position in words:
                return ''
            if position<1000:
                words[position]=word
    if words.keys()!=set(range(len(words))):
        return ''
    return description(' '.join(words[i] for i in range(len(words))))


def papers(net, query, provider, token):
    doi = quote(query.get('doi',''),safe='/')
    if provider=='OpenAlex':
        base = 'https://api.openalex.org/works'
        args = None if doi else {'search.title':query['title'],'per_page':5}
        data = net.get(base+('/doi:'+doi if doi else ''),args,token=token)
        for row in ([data] if doi and data else data.get('results',[]))[:5]:
            code = (row.get('doi') or '').split('doi.org/')[-1].lower()
            ident = row['id'].split('/')[-1]
            if not re.fullmatch(r'W\d+',ident):
                continue
            journal = ((row.get('primary_location') or {}).get('source') or {})
            yield card(provider,ident,'https://openalex.org/'+ident,
                       {'title':row['title'],'authors':[a['author']['display_name'] for a in row.get('authorships',[])],
                        'doi':code,'date':row.get('publication_date'),'journal':journal.get('display_name'),
                        'synopsis':abstract(row.get('abstract_inverted_index')),
                        'topics':[t['display_name'] for t in row.get('topics',[])[:5]]},'paper',
                       status='Retracted' if row.get('is_retracted') else clean(row.get('type')))
    else:
        base = 'https://api.crossref.org/works'
        args = None if doi else {'query.title':query['title'],'query.author':first(query.get('authors')),'rows':5}
        data = net.get(base+('/'+doi if doi else ''),args).get('message',{})
        for row in ([data] if doi and data else data.get('items',[]))[:5]:
            code = row['DOI'].lower()
            if not DOI.fullmatch(code):
                continue
            date = first(row.get('published',{}).get('date-parts'))
            yield card(provider,'doi:'+code,'https://doi.org/'+code,
                       {'title':first(row.get('title')), 'doi':code,'publisher':row.get('publisher'),
                        'synopsis':description(row.get('abstract')),
                        'date':'-'.join(str(n) for n in date),'journal':first(row.get('container-title')),
                        'authors':[a.get('name') or clean(a.get('given','')+' '+a.get('family',''))
                                   for a in row.get('author',[])]},'paper',status=clean(row.get('type')))


def confident(query, rows):
    matches = []
    for row in rows:
        info = row['fields']
        if query.get('title') and normal(query['title'])!=normal(info.get('title','')):
            continue
        if query.get('authors') and info.get('authors'):
            exact = {normal(n) for n in query['authors']} & {normal(n) for n in info['authors']}
            if not exact:
                # DOI records frequently use expanded given names.
                initials = lambda a: {(parts[0][0],parts[-1]) for n in a if len(parts:=normal(n).split())>1}
                if not query.get('doi') or not initials(query['authors']) & initials(info['authors']):
                    continue
        if query.get('doi') or query.get('isbn'):
            if not any(query.get(k) and query[k]==info.get(k) for k in ('doi','isbn')):
                continue
        elif (not query.get('authors') or not info.get('authors')
              or row.get('language') not in (None,'','eng')):
            continue
        matches.append(row)
    return first(matches) if len(matches)==1 else None


def cover_url(code):
    if type(code) is int and code>0:
        return f'https://covers.openlibrary.org/b/id/{code}-L.jpg?default=false'


def wiki_rows(net, ident):
    if not re.fullmatch(r'OL\d+W',ident):
        raise ValueError
    # Look up public character labels for the *work*. No local role name or text is sent.
    query = ('SELECT DISTINCT ?work ?who ?name ?image ?fan WHERE { ?work wdt:P648 "'+ident+'". '
             '{ ?work wdt:P674 ?who } UNION { ?who wdt:P1441 ?work } '
             '?who rdfs:label ?name FILTER(lang(?name)="en") '
             'OPTIONAL { ?who wdt:P18 ?image } OPTIONAL { ?who wdt:P6262 ?fan } } LIMIT 160')
    data = net.get('https://query.wikidata.org/sparql',{'format':'json','query':query})
    return [{k:v['value'] for k,v in row.items()} for row in data['results']['bindings']]


def portraits(rows, roles):
    """Ambiguous names, conflicting editions and reused role labels stay blank."""
    labels = {}
    for role in roles:
        if role['id']!='narrator':
            for name in [role['label'],*role.get('aliases',[])]:
                labels.setdefault(normal(name),set()).add(role['id'])
    for role in roles:
        names = {n for n,ids in labels.items() if ids=={role['id']} and len(n)>2}
        matches = [r for r in rows if normal(r['name']) in names]
        if len({r['who'] for r in matches})==1:
            yield role['id'], matches


def wiki_image(net, row, fan=False):
    from urllib.parse import unquote
    from bs4 import BeautifulSoup

    api, provider = COMMONS, WIKI
    if fan:
        match = re.fullmatch(r'([a-z0-9-]+):([^?#]{1,160})',row.get('fan',''))
        if not match or normal(match[2].replace('_',' '))!=normal(row['name']):
            return
        api = 'https://'+match[1]+'.fandom.com/api.php'
        pages = net.get(api,{'format':'json','action':'query','prop':'pageimages',
                             'piprop':'name','titles':match[2]})['query']['pages']
        name = next(iter(pages.values())).get('pageimage','')
        provider = FAN
    else:
        name = unquote(row.get('image','').split('/')[-1])
    text = normal(name)
    if (not name or BAD_ART.search(text) or not re.search(r'\.(jpe?g|png|webp)$',name,re.I)
            or not any(n in text.split() for n in normal(row['name']).split() if len(n)>2)):
        return
    pages = net.get(api,{'format':'json','action':'query','prop':'imageinfo','titles':'File:'+name,
                         'iiprop':'url|extmetadata|size','iiurlwidth':480})['query']['pages']
    info = first(next(iter(pages.values())).get('imageinfo'))
    if not info or info['width']>info['height']*1.15:
        return
    def label(k):
        value = info.get('extmetadata',{}).get(k,{}).get('value','')
        return clean(BeautifulSoup(value,'html.parser').get_text(' ',strip=True))
    description = normal(label('ImageDescription'))
    if BAD_ART.search(description):
        return
    url = info.get('thumburl') or info['url']
    if allowed(url):
        return url, {'provider':provider,'url':info.get('descriptionurl',''),
                     'illustration':bool(re.search(r'\b(illustration|drawing|engraving|painting)\b',description)),
                     'creator':label('Artist'),'license':label('LicenseShortName')}
