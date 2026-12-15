"""Presentation never supplies speaker evidence, text or an implicit edition update."""
from contextlib import closing
import io
import json
import time
from urllib.error import HTTPError
from urllib.parse import quote

from mutagen.mp4 import MP4
from PIL import Image
import pytest

from audiobook import jobs, media, studio_enrichment as enrich, studio_providers as api, studio_publication as pub
from audiobook.core import Store, filehash, writejson
from test_media import prepared
from test_studio import fetch, studio, upload


def save(url, body, **options):
    preview = upload(url,body,**options)
    return upload(url,body,'queue',sha=preview['sha'],**options)['id']


def call(url, jid, action, image=None, **changes):
    route = 'book/'+jid
    info = fetch(url,route)
    value = {'revision':info['revision'],'stamp':info['details']['stamp'],'action':action,**changes}
    if image is None:
        return fetch(url,route+'/details',value)
    return fetch(url,route+'/art',image,**{'Content-Type':'application/octet-stream',
                                           'X-Hamr-Art':quote(json.dumps(value))})


def photo(color='blue'):
    out = io.BytesIO()
    Image.new('RGB',(90,120),color).save(out,'PNG')
    return out.getvalue()


def wait_idle(url):
    deadline = time.monotonic()+12
    while fetch(url,'enrichment')['pending']:
        assert time.monotonic()<deadline
        time.sleep(.05)


def test_identifier_evidence_and_matching():
    assert pub.isbn('0-14-143951-3')=='9780141439518'
    assert pub.isbn('9780141439517')==''
    doc = {'format':'pdf','title':'PDF document','blocks':[
        {'source':line,'role':'body','locator':{'page':1}} for line in
        ('A Study of Stars','By Vera West','DOI: 10.1234/stars','References','doi:10.2345/unrelated')]}
    data,article,_=pub.local_details(doc)
    assert article and data=={'title':'A Study of Stars','authors':['Vera West'],'doi':'10.1234/stars'}
    assert pub.public_query({'local':data,'article':True},doc)['doi']==data['doi']
    assert not pub.public_query({'local':data},doc,'my_draft2.pdf')
    assert not pub.public_query({'local':dict(data,title='Confidential report')},doc)
    doc['blocks'][2]['source']='References'
    assert not pub.local_details(doc)[1]
    for fmt in ('text','markdown','docx'):
        assert not pub.public_query({'local':data,'article':True},{**doc,'format':fmt})
    row=api.card('Test','one','',data)
    assert api.confident(data,[row])==row
    assert not api.confident(data,[row,row])
    assert not api.confident({**data,'authors':['Somebody else']},[row])
    assert not api.confident({**data,'doi':'10.1234/other'},[row])
    assert not api.confident({'title':data['title']},[row])
    assert not api.confident({'title':data['title'],'authors':data['authors']},[dict(row,language='rus')])


@pytest.mark.parametrize('url',['http://openlibrary.org','https://openlibrary.org@127.0.0.1/',
                                'https://localhost','https://wiki.fandom.com.example.org',
                                'file:///etc/hosts','https://openlibrary.org:444'])
def test_provider_boundary(url):
    assert not api.allowed(url)


def test_damaged_settings_cannot_enable_online_matching(tmp_path):
    for content in ('{', '{"online":"false"}', '{"online":true,"disabled":[[]]}'):
        (tmp_path/'studio-settings.json').write_text(content)
        assert enrich.settings(tmp_path)['online'] is None


def test_private_missing_and_unconfirmed_imports(tmp_path,monkeypatch):
    calls = []
    def provider(self,*args,**kwargs):
        calls.append(args)
        raise OSError
    monkeypatch.setattr(api.Network,'get',provider)
    store=Store(tmp_path/'state')
    with closing(store.db),studio(store) as url:
        paper=b'<article><front><article-meta><article-id>10.1234/abc</article-id><title-group><article-title>Sand</article-title></title-group></article-meta></front><body><p>Confined to this device.</p></body></article>'
        jid=save(url,paper,name='test.jats',title=None,mode='solo',private=True)
        assert fetch(url,'catalog')['enrichment']['online'] is None
        assert fetch(url,'book/'+jid)['details']['doi']=='10.1234/abc'
        fetch(url,'enrichment/settings',{'online':True,'token':'secret-key'})
        assert 'secret-key' not in json.dumps(fetch(url,'catalog'))
        save(url,b'Private manuscript.\n\nDOI: 10.9999/example')
        fetch(url,'enrichment/refresh',{})
        wait_idle(url)
        assert not calls
        call(url,jid,'private',private=False)
        call(url,jid,'refresh')
        wait_idle(url)
        assert len(calls)==2 and 'Confined' not in str(calls)
        assert 'unavailable' in fetch(url,'book/'+jid)['details']['message'] or 'reached' in fetch(url,'book/'+jid)['details']['message']
        assert store.get(jid)['status']=='queued'


def test_public_apis_and_artwork_cannot_change_cast_or_manuscript(tmp_path,monkeypatch):
    calls = []
    def provider(self,url,params=None,**kwargs):
        calls.append((url,params))
        if url.endswith('search.json'):
            return {'docs':[{'key':'/works/OL1W','title':'River Glass','author_name':['Ava Scott'],
                             'editions':{'docs':[{'key':'/books/OL2M','title':'River Glass','isbn':['9780141439518'],
                                                  'cover_i':301,'publisher':['Bell Press']}]}}]}
        if url.endswith('/works/OL1W.json'):
            return {'key':'/works/OL1W','description':{'value':
                    '<p>A lost telescope on the far shore inspires a journey downriver.</p>'}}
        if url.endswith('/sparql'):
            return {'results':{'bindings':[{k:{'value':v} for k,v in
                         dict(name='Ada',who='Q123',image='https://commons.wikimedia.org/wiki/File:Ada.jpg').items()}]}}
        if url==api.COMMONS:
            return {'query':{'pages':{'123':{'imageinfo':[{'width':120,'height':150,
                'url':'https://upload.wikimedia.org/art.jpg','descriptionurl':'https://commons.wikimedia.org/file',
                'extmetadata':{'Artist':{'value':'<b>Example artist</b>'}}}]}}}}
        if kwargs.get('binary'):
            return photo('red' if 'wikimedia' in url else 'green')
        return {}
    monkeypatch.setattr(api.Network,'get',provider)
    store=Store(tmp_path/'state')
    with closing(store.db),studio(store) as url:
        jid=save(url,'“A playful secret,” Ada whispered.\n\n“Really?” Ben replied.'.encode(),name='river.md',title=None)
        job=store.get(jid)
        fetch(url,'enrichment/settings',{'online':True})
        call(url,jid,'search',identifier='9780141439518')
        wait_idle(url)
        book=fetch(url,'book/'+jid)
        data=book['details']
        assert data['synopsis'].startswith('A lost telescope')
        assert data['synopsisSource']=={'name':'Open Library','url':'https://openlibrary.org/works/OL1W'}
        assert 'synopsis' not in fetch(url,'books')[0]
        ada=next(r for r in book['roles'] if r['name']=='Ada')
        aid=data['portraits'][ada['id']]
        assert data['artwork'][aid]['creator']=='Example artist'
        assert not any('playful secret' in str(c) or 'Ben' in str(c) for c in calls)
        assert data['publisher']=='Bell Press' and fetch(url,'books')[0]['art']==data['art']
        assert fetch(url,'book/'+jid+'/art/'+aid).startswith(b'\xff\xd8')
        call(url,jid,'art',role=ada['id'],id=None)
        call(url,jid,'edit',fields={'publisher':'Hand picked','topics':['Local shelf'],'synopsis':'My synopsis'})
        call(url,jid,'search',identifier='9780141439518')
        wait_idle(url)
        data=fetch(url,'book/'+jid)['details']
        assert data['synopsis']=='My synopsis' and not data['synopsisSource']
        assert data['portraits'][ada['id']] is None and data['publisher']=='Hand picked'
        call(url,jid,'dismiss',id=data['match'])
        call(url,jid,'search',identifier='9780141439518')
        wait_idle(url)
        assert not fetch(url,'book/'+jid)['details']['match']
        assert store.get(jid)==job


def test_edition_requires_fresh_review_and_verified_cover(tmp_path):
    source=tmp_path/'book.txt'
    source.write_text('A copper ship left the bay. Its captain stood at the wheel.')
    store,job=prepared(tmp_path,source)
    jid=job['id']
    jobs.render(store,jid,allow_synthesis=False)
    current=store.get(jid)
    first=jobs.final_path(current)/'book.m4b'
    original=filehash(first)
    with closing(store.db),studio(store) as url:
        with pytest.raises(HTTPError):
            call(url,jid,'art',b'<svg onload="alert()"/>')
        call(url,jid,'art',photo())
        review=call(url,jid,'review')
        art=review['after']['cover']
        call(url,jid,'edit',fields={'title':'Copper Ship','authors':['A. B. Hill'],'series':'Sail','series_part':'3'})
        with pytest.raises(HTTPError):
            call(url,jid,'apply',fields=['cover'],rights=True,token=review['token'])
        review=call(url,jid,'review')
        selected=['title','authors','cover']
        with pytest.raises(HTTPError):
            call(url,jid,'apply',fields=selected,token=review['token'])
        path=store.path(job)/(art+'.jpg')
        raw=path.read_bytes()
        path.write_bytes(raw[:-1]+b'x')
        with pytest.raises(HTTPError):
            call(url,jid,'apply',fields=selected,token=review['token'],rights=True)
        assert store.get(jid)==current
        path.write_bytes(raw)
        call(url,jid,'apply',fields=selected,token=review['token'],rights=True)
        result=store.get(jid)
        assert result['status']=='ready' and result['revision']==2
        second=jobs.final_path(result)/'book.m4b'
        tags=MP4(second)
        assert tags['\xa9nam']==['Copper Ship'] and tags['\xa9ART']==['A. B. Hill']
        assert '----:com.apple.iTunes:SERIES' not in tags and bytes(tags['covr'][0])==raw
        assert filehash(first)==original and media.packet_hash(first)==media.packet_hash(second)
        assert jobs.verify_publication(second.parent,result)
        assert all(result[k]==current[k] for k in ('document','plan','voice','clips','repairs'))
        assert not json.loads((second.parent/'companion.json').read_text())['source_metadata'].get('cover')
        assert json.loads((second.parent/'report.json').read_text())['publication_metadata']['cover_credit']['id']==art
        assert fetch(url,'book/'+jid+'/2/cover')==raw


@pytest.mark.parametrize('fallback',[False,True])
def test_article_abstract_is_plain_text_and_studio_only(tmp_path,monkeypatch,fallback):
    summary='A team studies the motion of the stars above the bay.'
    index={}
    for i,w in enumerate(summary.split()):
        index.setdefault(w,[]).append(i)
    assert api.abstract({'stray':[10**9]})==''
    assert api.abstract({'one':[0],'two':[0]})==''
    assert api.description('<jats:p>Abstract: '+summary+'</jats:p>')==summary
    def paper(self,url,*args,**kwargs):
        if fallback and 'crossref' in url:
            return {'message':{'title':['Observations'],'DOI':'10.1234/stars','abstract':'<p>'+summary+'</p>'}}
        assert 'openalex' in url
        return {'id':'https://openalex.org/W123','title':'Observations','doi':'10.1234/stars',
                'abstract_inverted_index':None if fallback else index}
    monkeypatch.setattr(api.Network,'get',paper)
    store=Store(tmp_path/'state')
    doc=b'<article><front><article-meta><article-id>10.1234/stars</article-id><title-group><article-title>Observations</article-title></title-group></article-meta></front><body><p>Beginning of a manuscript.</p></body></article>'
    with closing(store.db),studio(store) as url:
        fetch(url,'enrichment/settings',{'online':True})
        jid=save(url,doc,name='stars.jats',title=None,mode='solo')
        wait_idle(url)
        info=fetch(url,'book/'+jid)['details']
        assert info['synopsis']==summary and info['synopsisSource']['name']==('Crossref' if fallback else 'OpenAlex')
        assert summary not in json.dumps(store.get(jid))
        call(url,jid,'dismiss',id=info['match'])
        assert not fetch(url,'book/'+jid)['details'].get('synopsis')


def test_activity_uses_current_checkpoints_and_quiets_stale_work(tmp_path,monkeypatch):
    from audiobook import studio_server
    store=Store(tmp_path/'state')
    with closing(store.db),studio(store) as url:
        jid=save(url,b'A hush fell on the beach.\n\nThe wind was still.')
        job=store.get(jid)
        assert fetch(url,'activity')['recording'] is None
        job.update(status='rendering',progress={'completed_utterances':0,'total_utterances':2})
        store.save(job)
        path=store.path(job)/jobs.RENDER_PROGRESS_FILE
        current={'plan_sha256':job['plan']['plan_sha256'],'job_updated':job['updated'],
                 'progress':{'completed_utterances':1,'total_utterances':2}}
        writejson(path,dict(current,plan_sha256='previous'))
        assert fetch(url,'activity')['recording']['done']==0
        writejson(path,current)
        result=fetch(url,'activity')['recording']
        assert result['done']==1 and result['checkpoint'] and not result['stale']
        assert 'beach' not in json.dumps(result)
        # Simulate long silence without sleeping through the stale threshold.
        with monkeypatch.context() as clock:
            epoch=time.time()
            clock.setattr(studio_server.time,'time',lambda:epoch+180)
            assert fetch(url,'activity')['recording']['stale']
        assert store.get(jid)==job
        job.update(status='assembling')
        store.save(job)
        assert fetch(url,'activity')['recording']['status']=='assembling'
        job.update(status='paused')
        store.save(job)
        assert fetch(url,'activity')['recording'] is None
        calls=[]
        monkeypatch.setattr(studio_server.StudioRequest,'run_cli',lambda self,*a:calls.append(a) or {'status':'paused'})
        fetch(url,'book/'+jid+'/resume',{'revision':job['revision']})
        assert calls==[('resume',jid)]


def test_edition_byline_requires_the_matching_printed_title_and_author():
    doc = {'format':'pdf','title':'PDF document',
           'metadata':{'publication':{'title':'Songs, by Moonlight, by Ana West'},'authors':['Scanner']},
           'blocks':[{'role':'body','locator':{},'source':line} for line in [
               'Project Gutenberg’s Songs, by Moonlight, by Ana West',
               'Title: Songs, by Moonlight','Author: Ana West','SONGS, BY','MOONLIGHT','By Ana West']]}
    assert pub.local_details(doc)[0]=={'authors':['Ana West'],'title':'Songs, by Moonlight'}
    assert doc['metadata']['authors']==['Scanner']
    doc['blocks'][-1]['source']='Translated by Ana West'
    assert pub.local_details(doc)[0]=={'authors':['Scanner'],'title':'Songs, by Moonlight, by Ana West'}
