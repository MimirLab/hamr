"""Use exact source occurrences and guarded repairs through the local editor."""
from contextlib import closing
import json
from threading import Thread
from urllib.error import HTTPError
from urllib.request import Request, urlopen

import pytest

from audiobook import cast_review
from audiobook.cli import main
from audiobook.core import Error, Store, writejson
from audiobook.intake import inspect_source
from audiobook.jobs import clip_key, create
from audiobook.planner import plan


@pytest.fixture
def saved_cast(tmp_path):
    source = tmp_path/'scene.txt'
    source.write_text('“Yes,” Ada said.\n\n“Yes,” Ben replied.\n\n“Wait,” Ada whispered.\n\n'
                      '* * *\n\n“Can anyone hear me?”',encoding='utf-8')
    store = Store(tmp_path/'state')
    voices={'Ada':'cast:peggy-hill','Ben':'cast:hal-9000'}
    roles={role['id']:voices[role['label']]
           for role in plan(inspect_source(source),{'full_cast':{}})['full_cast']['roles']
           if role['label'] in voices}
    with closing(store.db):
        queued = create(store,source,voice='cast:james-burke',policy={'full_cast':{'roles':roles}})
        yield store,store.get(queued['job'])


def test_reassignment_preserves_distinct_identical_lines_and_requires_exact_preview(saved_cast):
    store,job = saved_cast
    roles = {r['label']:r['id'] for r in job['plan']['full_cast']['roles']}
    rows = list(cast_review.targets(job))
    matches = [row for row in rows if row['parts'][0]['text']=='“Yes,”']
    assert len(matches)==2 and matches[0]['id']!=matches[1]['id']
    assert matches[0]['speaker']==roles['Ada'] and matches[1]['speaker']==roles['Ben']
    assert next(row for row in rows if 'anyone' in row['parts'][0]['text'])['utterances']
    operation = {'action':'reassign','role':roles['Ben'],'occurrence':matches[0]['id'],
                 'reason':'The first reply belongs to Ben.'}
    before = {unit['id']:clip_key(unit,job) for unit in job['plan']['utterances']}
    draft = cast_review.preview(store,job['id'],1,operation)
    assert store.get(job['id'])==job
    assert len(draft['affected'])==1
    witness, = draft['affected']
    assert witness['before']['speaker']==roles['Ada'] and witness['after']['speaker']==roles['Ben']
    assert draft['same_requests']==len(before)-1
    with pytest.raises(Error,match='changed after this preview'):
        cast_review.apply(store,job['id'],1,{**operation,'reason':'A different edit.'},draft['preview_sha256'])
    assert store.get(job['id'])==job
    assert cast_review.apply(store,job['id'],1,operation,draft['preview_sha256'])['revision']==2
    after = store.get(job['id'])
    assert len(after['plan']['policy']['full_cast']['spans'])==1
    assert [r['speaker'] for r in cast_review.targets(after) if r['parts'][0]['text']=='“Yes,”']==[roles['Ben']]*2
    assert [u['id'] for u in after['plan']['utterances'] if clip_key(u,after)!=before[u['id']]]==[matches[0]['utterances'][0]]
    with pytest.raises(Error):
        cast_review.apply(store,job['id'],1,operation,draft['preview_sha256'])


def test_cli_split_preview_exports_exact_cast_recipe(saved_cast,tmp_path,capsys):
    store,job = saved_cast
    target = next(row for row in cast_review.targets(job) if row['parts'][0]['text']=='“Wait,”')
    file = tmp_path/'operation.json'
    writejson(file,{'revision':1,'operation':{'action':'split','occurrence':target['id'],
        'label':'Disguised caller','voice':'cast:hal-9000','reason':'Independent voice in this line.'}})
    prefix = ['--home',str(store.root)]
    assert main([*prefix,'cast','review',job['id'],'--edit',str(file),'--json'])==0
    result = json.loads(capsys.readouterr().out)
    witness, = result['affected']
    assert witness['after']['label']=='Disguised caller'
    recipe = tmp_path/'recipe.json'
    writejson(recipe,result['cast_file'])
    assert main([*prefix,'repair',job['id'],'--cast-file',str(recipe),'--expect-revision','1','--json'])==0
    capsys.readouterr()
    current = store.get(job['id'])
    split = next(u for u in current['plan']['utterances'] if u['cast']['label']=='Disguised caller')
    assert split['text']=='“Wait,”' and split['cast']['delivery']=='whisper'


def test_authored_line_outside_render_selection_can_be_edited(tmp_path):
    source = tmp_path/'scene.tei'
    source.write_text("""<TEI xmlns="http://www.tei-c.org/ns/1.0">
      <teiHeader><fileDesc><titleStmt><title>Two scenes</title></titleStmt></fileDesc>
      <profileDesc><particDesc><listPerson>
        <person xml:id="ada"><persName>Ada</persName></person>
        <person xml:id="ben"><persName>Ben</persName></person>
      </listPerson></particDesc></profileDesc></teiHeader>
      <text><body>
        <div type="chapter"><head>First</head><sp who="#ada"><p>Yes.</p></sp></div>
        <div type="chapter"><head>Second</head><sp who="#ben"><p>Yes.</p></sp></div>
      </body></text>
    </TEI>""",encoding='utf-8')
    store = Store(tmp_path/'state')
    with closing(store.db):
        queued = create(store,source,voice='cast:james-burke',policy={'full_cast':{},'chapters':[2]})
        jid = queued['job']
        job = store.get(jid)
        by_chapter = {row['parts'][0]['chapter']:row for row in cast_review.targets(job)}
        assert len(by_chapter)==2
        first, second = by_chapter['First'], by_chapter['Second']
        assert not first['utterances'] and second['utterances'] and first['speaker']!=second['speaker']
        operation = {'action':'reassign','occurrence':first['id'],'role':second['speaker'],
                     'reason':'Correct the source owner in chapter one.'}
        draft = cast_review.preview(store,jid,1,operation)
        assert draft['affected']==[] and draft['same_requests']==draft['total_requests']
        cast_review.apply(store,jid,1,operation,draft['preview_sha256'])
        assert next(row['speaker'] for row in cast_review.targets(store.get(jid))
                    if row['id']==first['id'])==second['speaker']


def test_browser_preview_apply_and_stale_audio_are_bound_to_the_job(saved_cast):
    from audiobook.cast_review_server import server

    store,job = saved_cast
    httpd,url = server(store,job['id'])
    thread = Thread(target=httpd.serve_forever,daemon=True)
    thread.start()
    try:
        with urlopen(url,timeout=5) as response:
            assert b'<title>Cast review' in response.read()
            assert 'frame-ancestors' in response.headers['Content-Security-Policy']
        with urlopen(url+'cast.js',timeout=5) as response:
            assert b'textContent' in response.read()
        with urlopen(url+'data',timeout=5) as response:
            data = json.load(response)
        ada = next(row for row in data['roles'] if row['label']=='Ada')
        edit = {'revision':data['revision'],'operation':{'action':'role','role':ada['id'],'brief':'A short brief.'}}
        origin = url[:url.index('/',7)]

        def post(path, payload, *, site=origin):
            request = Request(url+path,json.dumps(payload).encode(),method='POST',
                              headers={'Origin':site,'Content-Type':'application/json'})
            with urlopen(request,timeout=5) as response:
                return json.load(response)

        with pytest.raises(HTTPError):
            post('preview',edit,site='http://localhost')
        draft = post('preview',edit)
        assert draft['affected']==[] and draft['same_requests']==draft['total_requests']
        assert store.get(job['id'])==job
        assert post('apply',{**edit,'preview_sha256':draft['preview_sha256']})['revision']==2
        with pytest.raises(HTTPError):
            urlopen(url+data['passages'][0]['audio'],timeout=5)
        with pytest.raises(HTTPError):
            post('apply',{**edit,'preview_sha256':draft['preview_sha256']})
    finally:
        httpd.shutdown()
        httpd.server_close()
        thread.join(timeout=5)
