"""Exercise Studio against temporary HAMR stores, the planner and actual local audio."""
from contextlib import closing, contextmanager
import json
from pathlib import Path
import threading
from urllib.error import HTTPError
from urllib.parse import quote, urlsplit
from urllib.request import Request, urlopen

import pytest

from audiobook import cast, jobs, studio_server
from audiobook.core import Store, writejson
from test_media import metadata_source, prepared


@contextmanager
def studio(store):
    httpd, url = studio_server.server(store)
    with httpd:
        worker = threading.Thread(target=httpd.serve_forever, daemon=True)
        worker.start()
        try:
            yield url
        finally:
            httpd.shutdown()
            worker.join()


def fetch(url, route, data=None, **headers):
    if data is not None:
        headers.setdefault('Origin', 'http://' + urlsplit(url).netloc)
        if isinstance(data, dict):
            data = json.dumps(data).encode()
            headers['Content-Type'] = 'application/json'
    with urlopen(Request(url+route, data, headers), timeout=30) as response:
        if response.headers.get_content_type()=='application/json':
            return json.load(response)
        return response.read()


def upload(url, body, route='plan', **options):
    settings = {'name':'story.txt', 'title':'At the ford', 'mode':'roles', 'performance':'auto',
                'voice':'cast:carl-sagan', **options}
    return fetch(url, route, body, **{'Content-Type':'application/octet-stream',
                                    'X-Hamr-Book':quote(json.dumps(settings))})


def test_studio_sample_and_loopback_boundary(tmp_path):
    store = Store(tmp_path/'state')
    with closing(store.db), studio(store) as url:
        assert b'studio.js' in fetch(url,'')
        assert b'The Lantern at the Ford' in fetch(url,'sample.js')
        assert fetch(url,'bookplates.png').startswith(b'\x89PNG')
        recording = fetch(url,'lantern-expressive.mp3')
        assert recording != fetch(url,'lantern-plain.mp3')
        assert fetch(url,'lantern-expressive.mp3',Range='bytes=40-64') == recording[40:65]
        catalog = fetch(url,'catalog')
        assert not catalog['hasBooks']
        voice = catalog['voices'][0]
        assert fetch(url,voice['audio']) == Path(cast.sample(voice['id'][5:])['sample']).read_bytes()
        assert fetch(url,'books') == []
        for route,headers in [('books',{'Host':'elsewhere.invalid'}), ('../state.sqlite',{})]:
            with pytest.raises(HTTPError):
                fetch(url, route, **headers)
        with pytest.raises(HTTPError):
            fetch(url,'plan',b'Unauthorised',Origin='https://elsewhere.invalid')
        with pytest.raises(HTTPError):
            upload(url,b'Outside the import area',name='../unsafe.txt')
        with pytest.raises(HTTPError):
            fetch(url,'setup',{'kind':'speech'},Origin='https://elsewhere.invalid')
        assert store.jobs()==[]


def test_story_preview_and_approved_cast_change(tmp_path):
    store = Store(tmp_path/'state')
    source = '“Wait,” Ada whispered.\n\n“Yes,” Ben replied.'.encode()
    with closing(store.db), studio(store) as url:
        preview = upload(url,source)
        assert 'Ada' in preview['roles'] and not store.jobs()
        with pytest.raises(HTTPError):
            upload(url,source+b' More.', 'queue', sha=preview['sha'])
        assert store.jobs()==[]
        jid = upload(url,source,'queue',sha=preview['sha'])['id']
        base = 'book/'+jid
        before = fetch(url,base)
        assert before['title']==preview['title']=='At the ford'
        assert fetch(url,'catalog')['hasBooks']
        assert fetch(url,'books')[0]['title']==before['title']
        assert Path(store.get(jid)['snapshot']).read_bytes()==source
        ada = next(r for r in before['roles'] if r['name']=='Ada')
        original = fetch(url,ada['reference'])
        assert original.startswith(b'RIFF')
        assert fetch(url,ada['reference'],Range='bytes=-16')==original[-16:]
        op = {'action':'role','role':ada['id'],'voice':'cast:peggy-hill',
              'brief':'A playful cartographer who keeps a joke in her pocket.'}
        value = {'revision':before['revision'],'operation':op}
        draft = fetch(url,base+'/preview',value)
        assert draft['affected'] and store.get(jid)['revision']==before['revision']
        with pytest.raises(HTTPError):
            fetch(url,base+'/apply',{**value,'preview_sha256':'0'*64})
        fetch(url,base+'/apply',{**value,'preview_sha256':draft['preview_sha256']})
        after = fetch(url,base)
        new = next(r for r in after['roles'] if r['id']==ada['id'])
        assert new['brief']==op['brief'] and fetch(url,new['reference'])!=original
        assert after['blocks']==before['blocks'] and after['title']==before['title']
        assert [r['role'] for r in after['lines']]==[r['role'] for r in before['lines']]
        with pytest.raises(HTTPError):
            fetch(url,ada['reference'])
        assert b'<html' in fetch(url,'review/cast/'+jid)
        assert b'<html' in fetch(url,'review/speech/'+jid)


def test_epub_import_keeps_book_metadata_and_source(tmp_path):
    source = tmp_path/'ford.epub'
    cover = metadata_source(source)
    store = Store(tmp_path/'state')
    options = {'name':source.name, 'mode':'solo', 'title':None}
    with closing(store.db), studio(store) as url:
        preview = upload(url, source.read_bytes(), **options)
        assert preview['title']=='Source title'
        jid = upload(url, source.read_bytes(), 'queue', sha=preview['sha'], **options)['id']
        assert store.get(jid)['document']['metadata']['authors']==['Source author']
        detail = fetch(url,'book/'+jid)
        assert not detail['full'] and detail['cover'] and fetch(url,'books')[0]['cover']
        art = f"book/{jid}/{detail['revision']}/cover"
        assert fetch(url,art)==cover
        with pytest.raises(HTTPError):
            fetch(url, f"book/{jid}/{detail['revision']+1}/cover")
        job = store.get(jid)
        job['metadata_overrides']={'cover':None}
        store.save(job)
        assert not fetch(url,'books')[0]['cover'] and not fetch(url,art)
        assert Path(store.get(jid)['snapshot']).read_bytes()==source.read_bytes()


def test_edition_stream_and_download_check_current_publication(tmp_path):
    # The existing tone fixture exercises actual FFmpeg packaging, not synthesis.
    source = tmp_path/'chapter.md'
    source.write_text('# Crossing\n\nThe boat stopped.')
    store, job = prepared(tmp_path,source)
    with closing(store.db), studio(store) as url:
        result = jobs.render(store,job['id'],allow_synthesis=False)
        path = Path(result['output'])/'book.m4b'
        audio = path.read_bytes()
        book = fetch(url,'book/'+job['id'])
        assert book['status']=='ready' and fetch(url,book['download'])==audio
        stream = book['download'].replace('/edition','/stream')
        assert fetch(url,stream,Range='bytes=3-22')==audio[3:23]
        assert fetch(url,stream,Range='bytes=-35')==audio[-35:]
        with pytest.raises(HTTPError) as invalid:
            fetch(url,stream,Range=f'bytes={len(audio)}-')
        assert invalid.value.code==416
        path.chmod(0o600)
        path.write_bytes(b'changed')
        with pytest.raises(HTTPError):
            fetch(url,book['download'])


def test_progress_only_shows_current_plan(tmp_path):
    store = Store(tmp_path/'state')
    source = tmp_path/'pond.txt'
    source.write_text('A ripple.\n\nA frog hopped.')
    with closing(store.db):
        job = store.get(jobs.create(store,source)['job'])
        job.update(status='rendering',progress={'completed_utterances':0,'total_utterances':2})
        store.save(job)
        checkpoint = store.path(job)/jobs.RENDER_PROGRESS_FILE
        for sha,expected in [('earlier plan',0),(job['plan']['plan_sha256'],1)]:
            writejson(checkpoint,{'job_updated':job['updated'],'plan_sha256':sha,
                                  'progress':{'completed_utterances':1,'total_utterances':2}})
            assert studio_server.shelf(store)[0]['completed']==expected
