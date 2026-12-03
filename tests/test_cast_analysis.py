"""Cast analysis decisions must stay attached to the occurrences they reviewed."""
from dataclasses import replace
import json
import re
from types import SimpleNamespace

import pytest

from audiobook import cast_actor, cast_analysis, cast_setup, cli, jobs, local_text
from audiobook.core import Store, key, loadjson, writejson
from audiobook.intake import inspect_source
from audiobook.planner import plan


@pytest.mark.parametrize('register', ['low', 'mid', 'high'])
def test_reference_direction_keeps_a_low_register_clear_of_a_pitch_lift(register):
    from audiobook.planner import CAST_SOURCE_VOICE_FIT

    role = {'id':'character:actor','label':'Manfred'}
    biography = {'claims':[],'sections':[]}
    profile = {name:options[0] for name,options in cast_actor.OPTIONS.items()}
    profile.update(pitch=register,accent=cast_actor.EDITORIAL_ACCENT,accent_authority='editorial',accent_claims=[],
                   texture='dry fine edge',gesture='lift important stresses',habits=[])
    projection,_ = cast_actor.project(role,biography)
    ledger = {'revision':cast_actor.REVISION,'profiles':{role['id']:{
        'input_sha256':key(projection),'design':profile}}}
    old,new = (cast_actor.inspect(role,biography,ledger,source_voice_fit=CAST_SOURCE_VOICE_FIT[revision])
               for revision in ('faithful-129','faithful-130'))
    lift = cast_actor.GESTURES['lift important stresses']
    assert old['profile']==new['profile']==profile and lift in old['reference_direction']
    expected = old['reference_direction'].removesuffix(' '+lift) if register=='low' else old['reference_direction']
    assert new['reference_direction']==expected


@pytest.fixture
def source(tmp_path):
    path = tmp_path/'beacon.txt'
    path.write_text(
        'Mira asked, “Are you ready?”\n\nJon asked, “Are you ready?”\n\n'
        'The clock ticked twice on the landing.\n\n“Yes.”\n\n'
        'Another bell rang near the stairs.\n\n“Yes.”\n',encoding='utf-8')
    return path


def test_printed_third_person_report_cannot_cast_the_first_person_narrator(tmp_path):
    from audiobook.cast_attribution import identify
    from audiobook.dialogue_identity import for_rules
    from audiobook.full_cast import Analysis

    source = tmp_path/'rain.txt'
    source.write_text('Chapter One · Rhea Holt\n\nI walked to the door.\n\n'
                      '“May I come in?” he said. “It’s pouring.” He steadied his voice and looked at me.\n\n'
                      '“I’ll open it,” I said.\n\n'
                      '“Are you alone?” he asked. I sat upright. “Who is it?”\n\n'
                      '“Take this,” said Mira Dane.',encoding='utf-8')
    doc = inspect_source(source)
    analysis = Analysis(doc,{},shared_speech=True)
    windows = cast_analysis.Passages(analysis)
    possible = {windows.text[slice(*windows.range(row))]:row for row in cast_analysis.targets(analysis)}
    lead,follow,other = (possible[text] for text in ('“May I come in?”','“It’s pouring.”','“Who is it?”'))
    narrator = next(role for role,row in analysis.roles.items() if row['label']=='Rhea Holt')
    assert all(row['viewpoint_contrast']['speaker']==narrator and narrator not in row['roles']
               for row in (lead,follow))
    assert lead['viewpoint_contrast']==follow['viewpoint_contrast']
    assert other.get('viewpoint_contrast') is None and narrator in other['roles']
    report = lead['viewpoint_contrast']['report']
    assert analysis.blocks[report['block']].source[report['start']:report['end']]=='he said.'
    messages,schema,_,roles,proof = windows.request([lead,follow,other],0,4096)
    narrator_slot = next(slot for slot,role in roles.items() if role==narrator)
    assert json.loads(messages[1]['content'])['third_person_speech']==dict.fromkeys(('q1','q2'),narrator_slot)
    limits = {slot:set(spec['enum']) for slot,spec in schema['properties'].items()}
    assert not ({narrator_slot,'viewpoint'} & limits['q1']) and limits['q1']==limits['q2']
    assert narrator_slot in limits['q3']
    assert any(row['block']==report['block'] and row['start']<=report['start']<report['end']<=row['end']
               for row in proof)

    windows.viewpoint_scenes.add(lead['scene'])

    class Verifier:
        def decide(self,messages,schema,budget):
            options = schema['properties']['q1']['properties']['speaker']['enum']
            assert not ({narrator_slot,'viewpoint'} & set(options))
            return {'q1':{'speaker':'unclear','witness':'none'}},{}

    reviewed,_ = identify(Verifier(),windows,[(lead,None)],4096)
    assert reviewed[lead['id']]['reviewed_speaker'] is None
    before = Analysis(doc,{},shared_speech=True,identity_revision=for_rules('faithful-78'))
    previous = {row['id']:row for row in cast_analysis.targets(before)}
    assert narrator in previous[lead['id']]['roles'] and 'viewpoint_contrast' not in previous[lead['id']]


@pytest.fixture
def local_model(monkeypatch):
    events = []
    identity = {'profile':'source-control','context':2048}
    monkeypatch.setattr(cast_setup,'active',lambda store:{'identity':identity})
    monkeypatch.setattr(cast_setup,'verified_recipe',
                        lambda store:(SimpleNamespace(context=2048,cache_key='f16',cache_value='f16',
                                                      draft=None,draft_cache_key='f16',draft_cache_value='f16'),identity))

    class Model:
        placement = {'device':'cpu','context':2048}
        allocation = {'cache':[{'key':'f16','value':'f16'}],'structured_cache':[]}

        def __init__(self,recipe,directory):
            pass

        def __enter__(self):
            events.append('started')
            return self

        def __exit__(self,*exc):
            events.append('closed')

        def decide(self,messages,schema,limit):
            payload = json.loads(messages[1]['content'])
            events.append(payload)
            if payload.get('task')=='identify_with_source':
                return {slot:{'speaker':'unclear','witness':'none'} for slot in payload['requested']},{}
            if 'question' in payload:
                return {'link':'yes'},{'preflight_tokens':82}
            if 'permitted_facets' in payload:
                return {'claims':[]},{}
            picks = {role['name']:slot for slot,role in payload['roles'].items()}
            return {slot:picks.get(name,'unknown') for slot,name in zip(payload['requested'],('Mira','Jon'))},{'preflight_tokens':125}

    monkeypatch.setattr(local_text,'LocalTextRuntime',Model)
    return events


def actor_rows(result,text):
    return [u['cast']['label'] for u in result['utterances'] if u['text']==text]


@pytest.mark.parametrize('quote',[
    '“Meryl, did you honestly spark a revolution?”',
    '“Not really selling it to me, there, Meryl.”',
    '“Hello, Meryl.”',
])
def test_two_models_agreeing_on_the_addressee_still_requires_a_speaking_witness(tmp_path,quote):
    from audiobook.cast_attribution import identify
    from audiobook.dialogue_identity import for_rules
    from audiobook.full_cast import Analysis

    source = tmp_path/'listeners.txt'
    source.write_text(f'“Is it ready?” asked Jim.\n\n“I think so,” said Meryl.\n\n'
                      f'I did not let her change the subject. {quote}',encoding='utf-8')
    doc = inspect_source(source)
    for rules in ('faithful-89','faithful-90'):
        analysis = Analysis(doc,{},identity_revision=for_rules(rules))
        passages = cast_analysis.Passages(analysis)
        target, = [row for row in cast_analysis.targets(analysis) if passages.text[slice(*passages.range(row))]==quote]
        role, = [role for role,row in analysis.roles.items() if row['label']=='Meryl']

        class Verifier:
            def decide(self,messages,schema,budget):
                request = json.loads(messages[1]['content'])
                listener, = [code for code,row in request['roles'].items() if row['name']=='Meryl']
                assert request.get('addressed_person')==({'q1':listener} if rules=='faithful-90' else None)
                return {'q1':{'speaker':listener,'witness':'none'}},{}

        evidence,_ = identify(Verifier(),passages,[(target,role)],4096)
        reviewed = evidence[target['id']]
        assert reviewed['verdict']==('unclear' if rules=='faithful-90' else 'tentative')
        assert reviewed.get('reason')==('speaker_is_addressee' if rules=='faithful-90' else None)


def test_short_polite_name_answer_does_not_mark_the_speaker_as_addressee(tmp_path):
    from audiobook.full_cast import Analysis

    source = tmp_path/'names.txt'
    source.write_text('“Come closer,” said Pip.\n\n“What’s your name?” asked Joe.\n\n“Pip, sir.”',encoding='utf-8')
    analysis = Analysis(inspect_source(source),{})
    passages = cast_analysis.Passages(analysis)
    answer, = [row for row in cast_analysis.targets(analysis) if passages.text[slice(*passages.range(row))]=='“Pip, sir.”']
    assert not passages.addressees(answer)


@pytest.mark.parametrize('quote',[
    '“Morning, Mrs Gildea ... a heavy mail for you!”',
    '“Good afternoon, Mrs. Gildea… a letter for you.”',
])
@pytest.mark.parametrize('response',['listener','unclear'])
def test_greeted_addressee_needs_a_witness_even_when_only_proposed(tmp_path,quote,response):
    from audiobook.cast_attribution import identify
    from audiobook.dialogue_identity import for_rules
    from audiobook.full_cast import Analysis
    from audiobook.planner import RULES

    source = tmp_path/'post.txt'
    source.write_text(f'“Over here,” said Mrs Gildea.\n\nThe postman came up the steps.\n\n{quote}\n\n'
                      'He handed her the letters.',encoding='utf-8')
    doc = inspect_source(source)
    analysis = Analysis(doc,{},identity_revision=for_rules(RULES))
    passages = cast_analysis.Passages(analysis)
    target, = [row for row in cast_analysis.targets(analysis) if passages.text[slice(*passages.range(row))]==quote]
    listener, = [role for role,row in analysis.roles.items() if row['label']=='Mrs Gildea']
    assert passages.addressees(target)=={listener}

    class Verifier:
        def decide(self,messages,schema,budget):
            request = json.loads(messages[1]['content'])
            code = request['addressed_person']['q1']
            assert request['roles'][code]['name']=='Mrs Gildea'
            return {'q1':{'speaker':code if response=='listener' else response,'witness':'none'}},{}

    evidence,_ = identify(Verifier(),passages,[(target,listener)],4096)
    assert evidence[target['id']]['reason']=='speaker_is_addressee'


@pytest.mark.parametrize(('report','marked'),[
    ('said he to Temple,',True),
    ('he said to Mr. Temple,',True),
    ('said he to himself,',False),
    ('said he to Temple’s father,',False),
    ('said he, “to Temple we shall travel.”',False),
])
def test_printed_recipient_requires_the_attached_reporting_clause(tmp_path,report,marked):
    from audiobook.cast_attribution import identify
    from audiobook.dialogue_identity import for_rules
    from audiobook.full_cast import Analysis
    from audiobook.planner import RULES

    quote = '“This is a strange place,”'
    source = tmp_path/'report.txt'
    source.write_text('“Have a chair,” said Mr. Temple.\n\n“I shall stand,” said Eldridge.\n\n'
                      f'{quote} {report}',encoding='utf-8')
    doc = inspect_source(source)
    for rules in ('faithful-144',RULES):
        analysis = Analysis(doc,{},identity_revision=for_rules(rules))
        passages = cast_analysis.Passages(analysis)
        target, = [row for row in cast_analysis.targets(analysis) if passages.text[slice(*passages.range(row))]==quote]
        listener, = [role for role,row in analysis.roles.items() if row['label']=='Mr. Temple']
        protected = marked and rules==RULES
        assert passages.addressees(target)==({listener} if protected else set())

        class Verifier:
            def decide(self,messages,schema,budget):
                request = json.loads(messages[1]['content'])
                slot, = [code for code,row in request['roles'].items() if row['name']=='Mr. Temple']
                assert request.get('addressed_person')==({'q1':slot} if protected else None)
                return {'q1':{'speaker':slot,'witness':'none'}},{}

        evidence,_ = identify(Verifier(),passages,[(target,listener)],4096)
        reviewed = evidence[target['id']]
        assert reviewed['verdict']==('unclear' if protected else 'tentative')
        if protected:
            assert reviewed['reason']=='speaker_is_addressee'
        else:
            assert reviewed['reviewed_speaker']==listener


def test_shared_recipient_surname_on_both_sides_of_report(tmp_path):
    from audiobook.cast_attribution import identify
    from audiobook.dialogue_identity import for_rules
    from audiobook.full_cast import Analysis
    from audiobook.planner import RULES

    source = tmp_path/'report.txt'
    source.write_text('“Have a chair,” said Mr. Temple.\n\n“Thank you,” said Mrs. Temple.\n\n'
                      '“I shall stand,” said Eldridge.\n\n'
                      '“This is a strange place,” said he to Temple, “to receive visitors.”',encoding='utf-8')
    analysis = Analysis(inspect_source(source),{},identity_revision=for_rules(RULES))
    passages = cast_analysis.Passages(analysis)
    targets = [row for row in cast_analysis.targets(analysis)
               if passages.text[slice(*passages.range(row))] in (
                   '“This is a strange place,”','“to receive visitors.”')]
    assert len(targets)==2
    roles = {row['label']:role for role,row in analysis.roles.items()}
    listeners = {roles['Mr. Temple'],roles['Mrs. Temple']}
    assert all(passages.addressees(target)==listeners for target in targets)

    class Verifier:
        def decide(self,messages,schema,budget):
            request = json.loads(messages[1]['content'])
            labels = {code:row['name'] for code,row in request['roles'].items()}
            assert all({labels[code] for code in options}=={'Mr. Temple','Mrs. Temple'}
                       for options in request['possible_addressees'].values())
            choices = {name:code for code,name in labels.items()}
            return {'q1':{'speaker':choices['Mr. Temple'],'witness':'none'},
                    'q2':{'speaker':choices['Eldridge'],'witness':'none'}},{}

    evidence,_ = identify(Verifier(),passages,
                          list(zip(targets,(roles['Mr. Temple'],roles['Eldridge']),strict=True)),4096)
    assert evidence[targets[0]['id']]['reason']=='speaker_is_addressee'
    assert evidence[targets[0]['id']]['verdict']=='unclear'
    assert evidence[targets[1]['id']]['verdict']=='tentative'


@pytest.mark.parametrize('with_embedding',[False,True])
def test_source_identification_repairs_nomination_before_dossier(tmp_path,local_model,monkeypatch,with_embedding):
    from audiobook import cast_claims, cast_embeddings, cast_evidence, embedding_setup
    from audiobook.full_cast import Analysis

    source = tmp_path/'witness.md'
    source.write_text(
        'Mira asked, “Do we have enough lanterns?”\n\n'
        'Jon answered, “I have an idea.”\n\n'
        '“I keep the keys,” ventured Mira.\n\n'
        'Mira grew up in Bristol. “I secretly trained lions.”\n\n'
        '“I taught eagles,” she said to Jon.\n\n'
        'Mira looked at “The Count” Whittaker and watched the door.',
        encoding='utf-8')
    calls = []
    original = local_text.LocalTextRuntime.decide

    def deliberate(self,messages,schema,limit):
        payload = json.loads(messages[1]['content'])
        if 'requested' not in payload:
            if 'permitted_facets' in payload:
                calls.append('dossier')
            return original(self,messages,schema,limit)
        roles = {row['name']:slot for slot,row in payload['roles'].items()}
        if payload.get('task')!='identify_with_source':
            calls.append('proposal')
            return dict.fromkeys(payload['requested'],roles['Jon']),{}
        calls.append('identification')
        answers = {}
        for slot in payload['requested']:
            quote = payload['source'].split(f'<{slot}>',1)[1].split(f'</{slot}>',1)[0]
            if 'keep the keys' in quote:
                witness, = payload['witnesses'][slot]
                assert payload['witnesses'][slot][witness]['words']=='ventured Mira'
                answers[slot] = {'speaker':roles['Mira'],'witness':witness}
            else:
                assert not payload['witnesses'][slot]
                answers[slot] = {'speaker':roles['Jon'],'witness':'none'}
        return answers,{}

    def collect(store,analysis,record,checkpoint,*,discovery=False):
        assert calls==['proposal','identification'] and local_model[-1]=='closed' and discovery
        verified, = [row for row in analysis.discovery['quotation_fragments'] if row.get('basis')=='verified_cast_report']
        assert analysis.roles[verified['speaker']]['label']=='Mira'
        calls.append('embedding')
        return {'profile':'fixture-encoder','purpose':'additional_evidence',
                'rank_revision':cast_embeddings.RANK_REVISION,
                'portrayal_queries':True,'roles':[],'chapters':{}}

    if with_embedding:
        monkeypatch.setattr(embedding_setup,'active',lambda _: {'identity':{'profile':'fixture-encoder'}})
        monkeypatch.setattr(cast_embeddings,'collect',collect)
    monkeypatch.setattr(local_text.LocalTextRuntime,'decide',deliberate)
    doc = inspect_source(source)
    store = Store(tmp_path/'store')
    checkpoint = tmp_path/'cast.json'
    if with_embedding:
        def interrupt(point):
            if point=='after_cast_embedding':
                raise InterruptedError

        with monkeypatch.context() as controls:
            controls.setattr(cast_analysis,'fault',interrupt)
            with pytest.raises(InterruptedError):
                cast_analysis.prepare(store,doc,{'full_cast':True},'auto',checkpoint)
        pending = loadjson(checkpoint)
        assert pending['receipt']['retrieval']['purpose']=='additional_evidence'
        assert not pending['complete'] and not pending['receipt']['dossier']['packets']
    policy = cast_analysis.prepare(store,doc,{'full_cast':True},'auto',checkpoint)
    result = plan(doc,policy)
    sequence = ['proposal','identification',*(['embedding'] if with_embedding else []),'dossier']
    assert calls[:len(sequence)]==sequence
    assert local_model.count('started')==local_model.count('closed')==(2 if with_embedding else 1)
    assert actor_rows(result,'“I keep the keys,”')==['Mira']
    flags = result['full_cast']['analysis']['attribution_flags']
    assert len(flags)==2 and any(row.get('reason')=='speaker_is_addressee' for row in flags)
    analysis = Analysis(doc,policy['full_cast'])
    mira = next(role for role,row in analysis.roles.items() if row['label']=='Mira')
    jon = next(role for role,row in analysis.roles.items() if row['label']=='Jon')
    packets = list(cast_evidence.packets(analysis,2048,role_evidence_revision=5))
    rows = {row['id']:row for packet in packets for row in packet['evidence']}
    verified = next(row for row in rows.values() if 'ventured Mira' in row['source']['text'])
    anonymous = next(row for row in rows.values() if 'trained lions' in row['source']['text'])
    addressed = next(row for row in rows.values() if 'taught eagles' in row['source']['text'])
    assert any(mark['speaker']==mira and mark['basis']=='verified_cast_report' for mark in verified['speech'])
    assert not any(mark['speaker']==jon for mark in anonymous['speech'])
    assert any(mark['basis']=='unverified_dialogue' for mark in anonymous['speech'])
    assert any(mark['basis']=='unverified_dialogue' for mark in addressed['speech'])
    assert not any(mark['speaker']==jon for mark in addressed['speech'])
    packet = next(row for row in packets if row['role']==mira and anonymous in row['evidence'])
    state,slots,_ = cast_claims.evidence_state(packet,packet['evidence'])
    excerpt = next(state['evidence'][slot] for slot,row in slots.items() if row==anonymous)
    assert 'trained lions' not in excerpt['text'] and 'grew up in Bristol' in excerpt['text']
    words = anonymous['source']['text']
    start = words.index('“I secretly')
    assert not cast_claims.witness_supports_actor(
        {'basis':'inference','scope':'event'},[{'evidence':anonymous['id'],'start':start,'end':len(words)}],
        rows,source_roles=True)


def test_exchange_evidence_supports_delivery_without_claiming_the_speakers_history():
    from audiobook.cast_claims import witness_supports_actor

    line = '“I was born here.”'
    row = {'source':{'text':line},'speech':[
        {'basis':'cast_exchange','speaker':'mira','start':0,'end':len(line)}]}
    witness = [{'evidence':'line','start':0,'end':len(line)}]
    claim = {'role':'mira','basis':'inference','facet':'speech_behavior','scope':'event'}
    assert witness_supports_actor(claim,witness,{'line':row},source_roles=True)
    for change in ({'role':'ben'},{'facet':'social_formation'},{'scope':'recurring_habit'},{'basis':'self_report'}):
        assert not witness_supports_actor({**claim,**change},witness,{'line':row},source_roles=True)


def test_dossier_review_group_keeps_completed_extraction_and_splits(tmp_path,monkeypatch):
    from audiobook import cast_claims
    from audiobook.core import Error, writejson

    packets = [{'id':identifier,'role':role,'evidence':[{'id':'a'},{'id':end}]}
               for identifier,role,end in [('formation','actor','b'),('disposition','actor','c'),
                                           ('voice','actor','d'),('history','other','e'),
                                           ('relationships','other','f')]]
    receipt = {'packets':{}}
    checkpoint = tmp_path/'receipt.json'
    trace = []

    def extract(runtime,packet,evidence):
        trace.append(('extract',packet['id'],len(evidence)))
        return [packet['id']],{}

    def review(acquire,packet,evidence,claims,*,cache_prompt=False):
        assert claims==[packet['id']]
        trace.append(('review',packet['id'],len(evidence),cache_prompt))
        if packet['id']=='formation' and len(evidence)>1:
            raise local_text.ContextLimit('split')
        if cache_prompt and packet['id']=='voice':
            raise Error('local_text_reply','Invalid cached answer.')
        return {'fact':'supported'},{},{},{}

    def save(stage=None):
        writejson(checkpoint,receipt)
        if len(trace)==2 and stage=='after_cast_claims':
            raise InterruptedError

    monkeypatch.setattr(cast_claims,'extract',extract)
    monkeypatch.setattr(cast_claims,'review',review)
    with pytest.raises(InterruptedError):
        cast_claims.complete_packets(lambda:None,packets,receipt,save,reuse_review_prefix=True)
    assert trace==[('extract','formation',2),('extract','disposition',2)]
    receipt = loadjson(checkpoint)
    cast_claims.complete_packets(lambda:None,packets,receipt,save,reuse_review_prefix=True)
    assert trace[2:]==[
        ('extract','voice',2),('review','formation',2,False),
        ('extract','formation',1),('review','formation',1,False),
        ('extract','formation',1),('review','formation',1,False),
        ('review','disposition',2,False),('review','voice',2,True),('review','voice',2,False),
        ('extract','history',2),('extract','relationships',2),
        ('review','history',2,False),('review','relationships',2,True),
    ]
    assert all(entry['completed'] for entry in receipt['packets'].values())
    assert sum(row.get('split',False) for row in receipt['packets']['formation']['windows'].values())==1
    assert receipt==loadjson(checkpoint)


def test_review_and_saved_dossier_keep_a_foreign_viewpoint_with_its_owner():
    from audiobook import cast_claims
    from audiobook.core import key

    labels = {'jim':'Jim','visitor':'The visitor'}
    packet = {'id':'packet','role':'visitor','labels':labels,'check_viewpoint_subject':True}
    evidence = []
    claims = []
    for slot,text,statement in (
        ('memory','I went into town and spoke to several people.','Jim tells the story in the first person.'),
        ('meeting','I found the visitor at the north gate.','The visitor was at the north gate.'),
        ('borrowed','The visitor left the gate.','Jim is the narrator of the first-person narration.'),
    ):
        name = text.find('the visitor')
        mentions = ([{'role':'visitor','start':name,'end':name+len('the visitor')}] if name>=0 else [])
        evidence.append({'id':slot,'source':{'text':text},'viewpoint':{'speaker':'jim'},
                         'chapter':'One','scene':1,'speech':[],'mentions':mentions})
        claim = {'role':'visitor','facet':'narrative_change','basis':'narrator_assertion','stance':'asserted',
                 'scope':'event','statement':statement,'support':[slot],'related_role':'jim'}
        claims.append({**claim,'id':key(claim)[:24]})
    packet['evidence'] = evidence

    class Reviewer:
        def decide(self,messages,schema,budget):
            assert 'A narrative viewpoint identifies' in messages[0]['content']
            return {f'c{i}':{'verdict':'supported','scope':'event','witnesses':[f'l{i}']} for i in (1,2,3)},{}

    wrong,right,borrowed = [claim['id'] for claim in claims]
    verdicts,scope,proof,_ = cast_claims.review(Reviewer,packet,evidence,claims)
    assert verdicts=={wrong:'ambiguous',right:'supported',borrowed:'ambiguous'}
    window = {'evidence':[row['id'] for row in evidence],'claims':claims,'validity':scope,'witnesses':proof,
              'verdicts':dict.fromkeys(verdicts,'supported')}
    saved = {'revision':cast_claims.REVISION,'packets':{'packet':{'windows':{'all':window}}}}
    dossier = cast_claims.accepted([packet],saved)['visitor']
    assert set(dossier['claims'])=={right}
    assert {row['claim']['id'] for row in dossier['unresolved']}=={wrong,borrowed}


def test_a_narrated_turn_toward_the_voice_keeps_the_reporting_witness():
    from audiobook.cast_claims import viewpoint_scope

    report = '“Go away,” said a gruff voice from behind me.'
    observed = 'I turned around, and saw a tall woman staring at me.'
    text = f'{report} {observed}'
    quote_end = text.index('”')+1
    row = {'id':'line','source':{'text':text},'viewpoint':{'speaker':'jim'},'mentions':[],
           'speech':[{'start':0,'end':quote_end,'speaker':'visitor','basis':'explicit_reporting_clause'}]}
    witness = {'evidence':'line','start':len(report)+1,'end':len(text)}
    accepted,proof = viewpoint_scope({'role':'visitor'},[witness],{'line':row},{})
    assert accepted
    assert proof==[witness,{'evidence':'line','start':0,'end':witness['start']}]
    assert viewpoint_scope({'role':'somebody-else'},[witness],{'line':row},{})==(False,[witness])


def test_formation_packets_keep_the_named_actors_training_among_unrelated_dialogue(tmp_path):
    from audiobook.cast_evidence import ROLE_EVIDENCE_REVISION, authored_formation, packets, scan
    from audiobook.full_cast import Analysis

    source = tmp_path/'observatory.md'
    passages = [
        '“The lamp is lit,” said Nessa.',
        'Nessa met Rowan, who was a student of navigation. The sky was clear.',
        '“I grew up near a river,” said Nessa.',
        '“Nessa was an apprentice to my brother,” joked Rowan.',
        'Rowan admired the stars, while Nessa, who was a pupil of the astronomer, checked the chart.',
        '“I learned to read the clouds,” said Nessa.',
        'Nessa was, as had been mentioned, a woman of broad literary interests.',
        '“I worked on the old ship,” said Nessa.',
        '“It is still dark,” said Rowan.',
        '“I raised the lantern,” said Nessa.',
        'For another second Nessa studied in the mirror the shape of the door behind her.',
        '“We should leave,” said Nessa.',
    ]
    source.write_text('\n\n'.join(passages),encoding='utf-8')
    doc = inspect_source(source)
    graph = Analysis(doc,{})
    role = next(role for role,row in graph.roles.items() if row['label']=='Nessa')
    indexed = scan(graph,exact_named_subjects=True,verify_ownership=True)[0][role]
    matched = [row['source']['text'].strip() for row,_ in indexed.values() if authored_formation(row,role)]
    assert matched==[passages[4],passages[6]]

    def formation(revision):
        return next(packet for packet in packets(graph,3840,role_evidence_revision=revision)
                    if packet['role']==role and packet['group']=='formation')

    candidate = formation(ROLE_EVIDENCE_REVISION)
    before,after = formation(10)['evidence'],candidate['evidence']
    assert len(before)==len(after)==4
    assert candidate['formation_prior_packet']==formation(11)['id']
    assert set(candidate['formation_sources'])=={card['id'] for card in after
                                                  if card['source']['text'].strip() in matched}
    assert all(any(text==card['source']['text'].strip() for card in after) for text in matched)
    assert all(all(text!=card['source']['text'].strip() for card in before) for text in matched)
    for card in after:
        part = card['source']
        assert graph.blocks[part['block']].source[part['start']:part['end']]==part['text']


def test_formation_reserves_one_slot_for_owned_background_with_other_dialogue_present(tmp_path):
    from audiobook.cast_claims import REVISION, accepted
    from audiobook.cast_evidence import ROLE_EVIDENCE_REVISION, packets, reported_formation, scan
    from audiobook.full_cast import Analysis

    report = '“I came from up in Dunbar. I run a ferry up there,” said Nessa.'
    visit = '“I came from Norwich this morning,” said Nessa.'
    someone_else = '“I grew up in York,” said Rowan.'
    source = tmp_path/'harbor.md'
    passages = [
        '“The lamp is lit,” said Nessa.',
        'Nessa, an apprentice of the shipwright, looked at the river.',
        '“Open the door,” said Nessa.',
        visit,
        '“My parents taught me to mend nets,” said Nessa.',
        report,
        someone_else,
        '“Are the clouds clearing?” asked Nessa.',
        '“Better close this,” said Nessa.',
    ]
    source.write_text('\n\n'.join(passages),encoding='utf-8')
    graph = Analysis(inspect_source(source),{})
    role = next(role for role,row in graph.roles.items() if row['label']=='Nessa')
    indexed = scan(graph,whole_edition=True,exact_named_subjects=True,verify_ownership=True)[0][role]
    selected = [row['source']['text'].strip() for row,_ in indexed.values() if reported_formation(row,role)]
    assert selected==[report]
    packet = next(row for row in packets(graph,3840,role_evidence_revision=ROLE_EVIDENCE_REVISION)
                  if row['role']==role and row['group']=='formation')
    texts = [card['source']['text'].strip() for card in packet['evidence']]
    assert len(texts)==4 and report in texts and passages[1] in texts
    evidence, = packet['reported_formation']
    first = packet['reported_formation'][evidence][0]
    guess = {'role':role,'facet':'embodiment','scope':'identity','basis':'inference',
             'stance':'claimed','statement':'Nessa speaks English.','support':[evidence],'related_role':None}
    identifier = key(guess)[:24]
    witness = {'evidence':evidence,'start':first['start'],'end':first['end']}
    saved = {'claims':[{**guess,'id':identifier}],'verdicts':{identifier:'supported'},
             'witnesses':{identifier:[witness]}}
    ledger = {'revision':REVISION,'packets':{packet['id']:{'windows':{'study':saved}}}}
    dossier = accepted([packet],ledger)[role]
    assert [(claim['scope'],claim['basis'],claim['stance'],claim['statement'])
            for claim in dossier['claims'].values()]==[
        ('event','self_report','claimed','Nessa said, “I came from up in Dunbar.”'),
        ('narrative_phase','self_report','claimed','Nessa said, “I run a ferry up there.”'),
    ]


def test_complete_analysis_can_upgrade_evidence_without_rechecking_identical_speaker_decisions(
    source,tmp_path,local_model,monkeypatch,
):
    from audiobook import cast_evidence
    from audiobook.dialogue_identity import for_rules
    from audiobook.planner import RULES

    store = Store(tmp_path/'state')
    document = inspect_source(source)
    checkpoint = tmp_path/'analysis.json'
    policy = {'full_cast':{}}
    revision = cast_evidence.ROLE_EVIDENCE_REVISION
    kwargs = {'shared_speech':True,'identity_revision':for_rules(RULES)}
    monkeypatch.setattr(cast_evidence,'ROLE_EVIDENCE_REVISION',revision-1)
    first = cast_analysis.enhanced_policy(store,document,policy,checkpoint,**kwargs)
    before = first['full_cast']['analysis']
    assert before['role_evidence_revision']==revision-1 and loadjson(checkpoint)['complete']
    monkeypatch.setattr(cast_evidence,'ROLE_EVIDENCE_REVISION',revision)
    current = cast_analysis.enhanced_policy(store,document,policy,checkpoint,**kwargs)
    after = current['full_cast']['analysis']
    assert after['role_evidence_revision']==revision and loadjson(checkpoint)['complete']
    assert before['decisions']==after['decisions']
    assert before['attribution_runs']==after['attribution_runs']


def test_missed_narrated_formation_resumes_without_repeating_an_accepted_source(monkeypatch):
    from audiobook import cast_claims
    from audiobook.core import key

    excerpts = ('Elin was a pupil of the astronomer.', 'Elin had broad literary interests.')
    evidence = [{'id':f'e{index}','source':{'text':text},'speech':[],'mentions':[]}
                for index,text in enumerate(excerpts)]
    previous = {'id':'prior','role':'elin','labels':{'elin':'Elin'},'evidence':evidence}
    packet = {**previous,'id':'formation','formation_sources':['e0','e1'],
              'formation_prior_packet':previous['id']}
    ledger = {'revision':cast_claims.REVISION,'packets':{}}
    calls = []

    def extract(_,request,available):
        extra = request.get('formation_only',False)
        calls.append((extra,[row['id'] for row in available]))
        source = available[0]
        claim = {'role':'elin','facet':'social_formation','basis':'narrator_assertion',
                 'scope':'identity','stance':'asserted','statement':source['source']['text'],
                 'related_role':None,'support':[source['id']]}
        return [{**claim,'id':key(claim)[:24]}],{}

    def review(_,request,available,claims):
        claim, = claims
        proof = {'evidence':claim['support'][0],'start':0,'end':len(claim['statement'])}
        identifier = claim['id']
        return {identifier:'supported'},{identifier:'identity'},{identifier:[proof]},{}

    def interrupt(stage=None):
        if stage=='after_cast_claims' and len(calls)==2:
            raise InterruptedError

    monkeypatch.setattr(cast_claims,'extract',extract)
    monkeypatch.setattr(cast_claims,'review',review)
    cast_claims.complete(lambda:None,previous,ledger,lambda *_:None)
    with pytest.raises(InterruptedError):
        cast_claims.complete(lambda:None,packet,ledger,interrupt)
    cast_claims.complete(lambda:None,packet,ledger,lambda *_:None)
    final = cast_claims.accepted([packet],ledger)['elin']
    assert calls==[(False,['e0','e1']),(True,['e1'])]
    assert {row['statement'] for row in final['claims'].values()}==set(excerpts)
    assert len(ledger['packets'][previous['id']]['windows'])==1


def test_a_narrator_aside_stays_in_context_without_becoming_actor_action(tmp_path):
    from audiobook.cast_evidence import ROLE_EVIDENCE_REVISION, packets
    from audiobook.dialogue_identity import for_rules
    from audiobook.full_cast import Analysis
    from audiobook.planner import RULES

    path = tmp_path/'time.txt'
    note = '(he counted on his fingers)'
    path.write_text(f'The artilleryman said, “I haven’t seen them—” {note} “five days.”',encoding='utf-8')
    source = inspect_source(path)
    analysis = Analysis(source,{},shared_speech=True,identity_revision=for_rules(RULES))
    actor, = (role for role,row in analysis.roles.items() if row['label']=='The artilleryman')
    rows = [card for packet in packets(analysis,8192,role_evidence_revision=ROLE_EVIDENCE_REVISION)
            if packet['role']==actor for card in packet['evidence'] if note in card['source']['text']]
    assert rows
    for row in rows:
        text = row['source']['text']
        assert not row.get('narrated_actions')
        assert not any(text.find(note)<span['end'] and span['start']<text.find(note)+len(note)
                       and span['speaker']==actor for span in row['speech'])
        assert any('five days' in text[span['start']:span['end']] and span['speaker']==actor
                   for span in row['speech'])


def test_a_narrated_action_supports_the_resumed_turn_without_inventing_a_habit(tmp_path):
    from reportlab.pdfgen.canvas import Canvas

    from audiobook import cast_claims, cast_persona, cast_scene
    from audiobook.cast_evidence import ROLE_EVIDENCE_REVISION, packets
    from audiobook.full_cast import Analysis

    path = tmp_path/'exchange.pdf'
    pdf = Canvas(str(path),pagesize=(612,792))
    pdf.setFont('Helvetica',14)
    pdf.drawString(44,720,'“That will do for me, will it not? (looking round with the')
    pdf.drawString(44,701,"most good-humoured dependence on every body's assent)--Do")
    pdf.drawString(44,682,'not you all agree?” said Vera.')
    pdf.drawString(44,642,'Vera habitually spoke in short measured phrases.')
    pdf.drawString(44,602,'“It is time to go,” said Vera.')
    pdf.save()
    doc = inspect_source(path)
    graph = Analysis(doc,{},shared_speech=True)
    packet = next(row for row in packets(graph,8192,role_evidence_revision=ROLE_EVIDENCE_REVISION)
                  if any(card.get('narrated_actions') for card in row['evidence']))
    evidence = {card['id']:card for card in packet['evidence']}
    action = [(card,mark) for card in evidence.values() for mark in card.get('narrated_actions',())]
    assert len(action)==2
    assert all(mark['actor']==packet['role'] for _,mark in action)
    continuation = next((card,mark) for card in evidence.values() for mark in card['speech']
                        if card['source']['text'].startswith('not you all'))
    durable = next(card for card in evidence.values() if 'Vera habitually' in card['source']['text'])
    action_proof = [{'evidence':card['id'],'start':mark['start'],'end':mark['end']}
                    for card,mark in [*action,continuation]]
    durable_proof = [*action_proof,{'evidence':durable['id'],'start':0,'end':len(durable['source']['text'])}]

    claims = []
    witnesses = {}
    for scope,facet,statement,proof in (
        ('identity','public_mask','Vera says that she is generally dependent on others’ approval.',action_proof),
        ('identity','social_formation','Vera has a good-humoured dependence on others’ approval.',action_proof),
        ('event','public_mask','Vera looks around good-humouredly for agreement.',action_proof),
        ('recurring_habit','speech_behavior','Vera habitually speaks in short measured phrases.',durable_proof),
    ):
        claim = {'role':packet['role'],'scope':scope,'facet':facet,'statement':statement,
                 'basis':'observed_behavior','stance':'asserted','related_role':None,
                 'support':list(dict.fromkeys(part['evidence'] for part in proof))}
        identifier = key(claim)[:24]
        claims.append({**claim,'id':identifier})
        witnesses[identifier] = proof

    wrong,misclassified,_,habit = claims
    window = {'evidence':list(evidence),'claims':claims,'witnesses':witnesses,
              'verdicts':dict.fromkeys(witnesses,'supported')}
    ledger = {'revision':cast_claims.REVISION,'personas':{},
              'packets':{packet['id']:{'windows':{'proof':window}}}}
    dossier = cast_claims.accepted([packet],ledger)
    role, = dossier
    assert [row['claim']['id'] for row in dossier[role]['unresolved']]==[wrong['id'],misclassified['id']]
    assert {row['scope'] for row in dossier[role]['claims'].values()}=={'event','recurring_habit'}

    biography = dict(cast_persona.biographies(dossier,ledger))[role]
    locally, = [row for row in biography['claims'] if row.get('source_observation',{}).get('narrated_action')]
    assert locally['narrated_action']
    biography['sections']=[{'topic':'public_mask','text':locally['statement'],'claims':[locally['id']]}]
    actor,_ = cast_actor.project(graph.roles[role],biography)
    assert list(actor['durable_facts'])==[habit['id']]
    assert not actor['portrayal']
    quoted = {part['block']:[(part['start'],part['end'])]
              for fragment in graph.discovery['quotation_fragments'] for part in fragment['parts']}
    episode, = cast_scene.inputs(graph,biography,quoted)
    assert [row['text'] for row in episode[1]]==[
        card['source']['text'][mark['start']:mark['end']] for card,mark in action]

    class Director:
        def decide(self,messages,schema,budget):
            fields = schema['properties']['c1']['properties']
            assert fields['extent']['enum']==['none','turn']
            assert fields['clears']['maxItems']==0
            return {'c1':{'witness':'w2','extent':'turn','action':'none',
                          'changes':['deliberate_pace'],'clears':[]}},{}

    events,_ = cast_scene.request(Director(),'Vera',[episode],graph)
    event, = events
    assert event['target_turn']==action[0][1]['turn']==action[1][1]['turn']
    scene = {'revision':cast_scene.REVISION,'roles':{role:{'example':{'events':events}}}}
    book = plan(doc,{'full_cast':True})
    cast_scene.projected(graph,book['utterances'],scene,{role:biography})
    directed = [row['text'] for row in book['utterances'] if row['cast'].get('scene_score')]
    assert directed==['--Do not you all agree?”']


@pytest.mark.parametrize(('title','description','address','contact','seam','established'),[
    ('Mr.','I am a weak old man.','father','his','\n\n',True),
    ('Mrs.','I am a weak old woman.','mother','her','\n\n',True),
    ('Mr.','I once met a weak old man.','father','his','\n\n',False),
    ('Mr.','I am a weak old man.','father','her','\n\n',False),
    ('Mr.','I am a weak old woman.','father','his','\n\n',False),
    ('Mr.','I am a weak old man.','father','his','\n\nThe window rattled.\n\n',False),
])
def test_family_reply_binds_both_halves_of_the_report_in_source(
    tmp_path,title,description,address,contact,seam,established,
):
    from audiobook.dialogue_identity import for_rules
    from audiobook.full_cast import Analysis
    from audiobook.planner import RULES

    source = tmp_path/'bells.txt'
    source.write_text(
        f'{title} Bell said, “The window is still open.”\n\n'
        'Miss Bell answered, “I can close it.”\n\n'
        f'“Dear child,” said Bell, “you are very kind. {description} Let us sit here.”'
        f'{seam}“Oh, my {address}!” cried Miss Bell, taking {contact} hand, “let me sit by you.”',
        encoding='utf-8')
    doc = inspect_source(source)
    old = Analysis(doc,{},shared_speech=True,identity_revision=for_rules('faithful-145'))
    current = Analysis(doc,{},shared_speech=True,identity_revision=for_rules(RULES))

    def exchange(graph):
        passages = cast_analysis.Passages(graph)
        return [row for row in passages.fragments
                if passages.text[slice(*passages.range(row))].startswith(('“Dear child,','“you are very kind.'))]

    original,updated = exchange(old),exchange(current)
    assert [row['parts'] for row in updated]==[row['parts'] for row in original]
    assert len(updated)==2 and all(row['speaker'] is None for row in original)
    if established:
        assert {current.roles[row['speaker']]['label'] for row in updated}=={f'{title} Bell'}
        assert len({row['turn'] for row in updated})==1
        assert all(row['basis']=='cast_exchange' and all(
            cast_analysis.valid_attribution_part(current,part) for part in row['attribution_witness']['parts']
        ) for row in updated)
        output = plan(doc,{'full_cast':True})
        assert actor_rows(output,'“Dear child,”')==[f'{title} Bell']
        assert any('said Bell' in row['text'] and row['cast']['speaker']=='narrator'
                   for row in output['utterances'])
    else:
        assert all(row['speaker'] is None for row in updated)


@pytest.mark.parametrize('next_column',[False,True])
def test_family_reply_follows_verified_native_pdf_lines(next_column):
    from audiobook.intake import Block, Document

    lines = [
        ('Mr. Bell said, “The window is still open.”','a'),
        ('Miss Bell answered, “I can close it.”','b'),
        ('“Dear child,” said Bell, “you are very kind. I am a','c'),
        ('weak old man, and I have little time left.”','c'),
        ('“Oh, my father!” cried Miss Bell, taking his hand, “let me sit by you.”','d'),
    ]
    blocks = [Block(str(i),line,{
        'format':'pdf','page':1,'line':i,'tagged_paragraph':paragraph,
        'rect':[320 if next_column and i==4 else 52,720-i*15,510,731-i*15],
    }) for i,(line,paragraph) in enumerate(lines)]
    book = plan(Document('The Bells','pdf','edition',blocks),{'full_cast':True})
    lead,tail = book['full_cast']['quotation_fragments'][2:4]
    assert [part['block'] for part in tail['parts']]==['2','3']
    assert lead['speaker']==tail['speaker']
    assert any('said Bell' in u['text'] and u['cast']['speaker']=='narrator'
               for u in book['utterances'])
    if next_column:
        assert lead['speaker'] is None
    else:
        labels = {row['id']:row['label'] for row in book['full_cast']['roles']}
        assert labels[lead['speaker']]=='Mr. Bell'
        assert lead['turn']==tail['turn']


def test_shared_surname_checks_the_review_without_turning_a_guess_into_a_fact(
    tmp_path,local_model,monkeypatch,
):
    from audiobook import cast_claims, cast_evidence
    from audiobook.cast_attribution import family_report
    from audiobook.full_cast import Analysis

    source = tmp_path/'surnames.txt'
    source.write_text(
        'Mr. Bell said, “I have the key.”\n\nMrs. Bell answered, “Then open it.”\n\n'
        'Mira said, “Take your time.”\n\n'
        '“The lock is stiff,” said Bell, rubbing his hands.\n\n'
        '“We can wait,” said Bell.\n\n'
        'Mrs. Bell looked up. “The windows are open,” said Bell to Mira, and Mira shut the front door.\n\n'
        '“It opened!” said Bell and Mira in unison.',encoding='utf-8')
    original = local_text.LocalTextRuntime.decide

    def deliberate(self,messages,schema,limit):
        payload = json.loads(messages[1]['content'])
        if 'requested' not in payload:
            return original(self,messages,schema,limit)
        names = {row['name']:slot for slot,row in payload['roles'].items()}
        if payload.get('task')!='identify_with_source':
            return dict.fromkeys(payload['requested'],names['Mira']),{}
        choices = {}
        for slot in payload['requested']:
            quote = payload['source'].split(f'<{slot}>',1)[1].split(f'</{slot}>',1)[0]
            if 'lock is stiff' in quote or 'windows are open' in quote:
                speaker = names['Mr. Bell']
            else:
                speaker = names['Mira'] if 'We can wait' in quote else 'unclear'
            choices[slot] = {'speaker':speaker,'witness':'none'}
        return choices,{}

    monkeypatch.setattr(local_text.LocalTextRuntime,'decide',deliberate)
    doc = inspect_source(source)
    policy = cast_analysis.enhanced_policy(Store(tmp_path/'store'),doc,{'full_cast':{}},shared_speech=True)
    result = plan(doc,policy)
    assert actor_rows(result,'“The lock is stiff,”')==['Mr. Bell']
    assert any(unit['cast']['speaker']=='narrator' and 'We can wait' in unit['text']
               for unit in result['utterances'])
    assert any(unit['cast']['speaker']=='narrator' and 'windows are open' in unit['text']
               for unit in result['utterances'])
    fresh = Analysis(doc,{})
    targets = list(cast_analysis.targets(fresh))
    joint = next(row for row in targets if any('It opened' in fresh.blocks[p['block']].source
                                             for p in row['parts']))
    assert family_report(fresh,joint) is None
    repaired = Analysis(doc,policy['full_cast'],shared_speech=True)
    receipt = policy['full_cast']['analysis']
    reviewed = next(row for row in receipt['decisions'].values()
                    if row['attribution_review']['verdict']=='family_context')
    proof = reviewed['attribution_review']['family_report']
    assert 'said Bell' in proof['words'] and len(proof['roles'])==2
    _,records = cast_evidence.scan(repaired,whole_edition=True,verify_ownership=True,verify_reporting=True)
    rows = [row for row in records if 'lock is stiff' in row['source']['text']]
    assert rows and all(row['speech'][0]['basis']=='unverified_dialogue' for row in rows)
    assert all(row['unresolved_reports'] for row in rows)
    packets = list(cast_analysis.dossier_packets(repaired,receipt))
    packet = next(packet for packet in packets if any(
        'Mira shut the front door.' in row['source']['text'] for row in packet['evidence']))
    state,slots,_ = cast_claims.evidence_state(packet,packet['evidence'])
    slot = next(slot for slot,row in slots.items() if 'Mira shut the front door.' in row['source']['text'])
    row = slots[slot]
    source_text = row['source']['text']
    excerpt = state['evidence'][slot]['text']
    assert 'said Bell to Mira' in source_text
    assert 'said Bell' not in excerpt and 'to Mira,' in excerpt
    assert 'The windows are open' not in excerpt
    assert 'Mrs. Bell looked up.' in excerpt and 'Mira shut the front door.' in excerpt
    ranges = list(cast_claims.witness_spans(row,source_roles=True))
    witnesses = [source_text[start:end] for start,end in ranges
                 if not cast_claims.crosses_unverified_evidence(row,start,end)]
    assert witnesses==['Mrs. Bell looked up.','Mira shut the front door.']
    start,end = next((start,end) for start,end in ranges if 'said Bell to Mira' in source_text[start:end])
    claim = {'role':packet['role'],'facet':'relationships','scope':'identity','basis':'narrator_assertion'}
    proof = [{'evidence':row['id'],'start':start,'end':end}]
    assert not cast_claims.witness_supports_actor(claim,proof,{row['id']:row},source_roles=True)
    explicit = [row for packet in packets for row in packet['evidence'] if 'I have the key' in row['source']['text']]
    assert explicit and all(not row.get('unresolved_reports') for row in explicit)


def test_a_bare_report_keeps_relatives_introduced_in_narration(tmp_path,local_model,monkeypatch):
    from audiobook.cast_attribution import family_report
    from audiobook.full_cast import Analysis

    source = tmp_path/'family.md'
    source.write_text('Mr. Vale’s coat hung by the door. Mrs. Vale waited at the gate.\n\n'
                      '“The road is clear,” said Vale. Neither person moved.',encoding='utf-8')
    doc = inspect_source(source)
    legacy = plan(doc,{'full_cast':{}},rule_revision='faithful-68')
    current = plan(doc,{'full_cast':{}})
    assert any(row['label']=='Vale' for row in legacy['full_cast']['roles'])
    assert {row['label'] for row in current['full_cast']['roles']}=={'Narrator','Mr. Vale','Mrs. Vale'}
    assert ' '.join(' '.join(row['text'] for row in current['utterances']).split())==(
        ' '.join(' '.join(row['text'] for row in legacy['utterances']).split()))
    graph = Analysis(doc,{})
    target, = cast_analysis.targets(graph)
    family = family_report(graph,target)
    assert family and {graph.roles[role]['label'] for role in family['roles']}=={'Mr. Vale','Mrs. Vale'}
    assert target['speaker'] is None and 'preceding_subject' not in family
    assert [graph.blocks[span['block']].source[span['start']:span['end']]
            for span in graph.discovery['mentions']]==['Mr. Vale','Mrs. Vale']

    original = local_text.LocalTextRuntime.decide

    def choose_relative(self,messages,schema,limit):
        payload = json.loads(messages[1]['content'])
        if 'requested' not in payload:
            return original(self,messages,schema,limit)
        options = {row['name']:slot for slot,row in payload['roles'].items()}
        if payload.get('task')=='identify_with_source':
            return {slot:{'speaker':options['Mr. Vale'],'witness':'none'} for slot in payload['requested']},{}
        return dict.fromkeys(payload['requested'],options['Mr. Vale']),{}

    monkeypatch.setattr(local_text.LocalTextRuntime,'decide',choose_relative)
    policy = cast_analysis.enhanced_policy(Store(tmp_path/'store'),doc,{'full_cast':{}},shared_speech=True)
    decision, = policy['full_cast']['analysis']['decisions'].values()
    assert graph.roles[decision['speaker']]['label']=='Mr. Vale'
    assert decision['attribution_review']['verdict']=='family_context'
    assert decision['attribution_review']['family_report']==family


def test_titled_names_inside_a_quote_do_not_supply_narrated_family_evidence(tmp_path):
    source = tmp_path/'quotation.md'
    source.write_text('“Imagine Mr. Vale and Mrs. Vale waiting at the gate,” said Ada.\n\n'
                      '“The road is clear,” said Vale.',encoding='utf-8')
    reading = plan(inspect_source(source),{'full_cast':{}})
    assert {row['label'] for row in reading['full_cast']['roles']}=={'Narrator','Ada','Vale'}


@pytest.mark.parametrize('previous_revision',[5,6])
def test_unfinished_dossiers_upgrade_without_repeating_speaker_reviews(
    tmp_path,local_model,monkeypatch,previous_revision,
):
    from audiobook import cast_evidence
    from audiobook.full_cast import Analysis

    path = tmp_path/'speaker.md'
    path.write_text(
        '# First\n\nMira said, “Come in.”\n\nMr. Vale said, “I am tired.”\n\n'
        'Mrs. Vale asked, “Is it late?”\n\n“It is midnight,” said Vale to Mira.\n\n'
        '# Second\n\nJon said, “I have a map.”',encoding='utf-8')
    doc = inspect_source(path)
    store = Store(tmp_path/'state')
    checkpoint = tmp_path/'checkpoint.json'
    with monkeypatch.context() as previous:
        previous.setattr(cast_evidence,'ROLE_EVIDENCE_REVISION',previous_revision)
        cast_analysis.enhanced_policy(store,doc,{'full_cast':{}},checkpoint)
    saved = loadjson(checkpoint)
    legacy = saved['receipt']
    assert legacy['decisions'] and legacy['dossier']['packets']
    assert legacy['role_evidence_revision']==previous_revision
    assert cast_analysis.enhanced_policy(store,doc,{'full_cast':{}},checkpoint)['full_cast']['analysis']['sha256']==saved['sha256']
    writejson(checkpoint,{**saved,'complete':False})
    local_model.clear()
    result = cast_analysis.enhanced_policy(store,doc,{'full_cast':{}},checkpoint)
    receipt = result['full_cast']['analysis']
    assert receipt['role_evidence_revision']==cast_evidence.ROLE_EVIDENCE_REVISION
    for field in ('proposals','decisions','runs','attribution_runs'):
        assert receipt[field]==legacy[field]
    analysis = Analysis(doc,result['full_cast'])
    jon = next(role for role,row in analysis.roles.items() if row['label']=='Jon')
    unchanged, = [row for row in cast_analysis.dossier_packets(analysis,receipt) if row['role']==jon]
    identifier = unchanged['id']
    assert receipt['dossier']['packets'][identifier]==legacy['dossier']['packets'][identifier]
    calls = [row for row in local_model if isinstance(row,dict)]
    assert all('requested' not in row for row in calls)
    assert bool(calls)==(previous_revision==5)


def test_surname_scope_declines_an_invalid_candidate_name(tmp_path):
    from audiobook.cast_attribution import family_report
    from audiobook.full_cast import Analysis

    path = tmp_path/'speaker.txt'
    path.write_text('Then Vale said, “I know.”\n\nMrs. Vale replied, “Very well.”\n\n'
                    '“Stay,” said Vale.',encoding='utf-8')
    source = inspect_source(path)
    analysis = Analysis(source,{},identity_revision=25)
    target = next(row for row in cast_analysis.targets(analysis) if row.get('ambiguous_name'))
    assert family_report(analysis,target) is None
    current = Analysis(source,{})
    assert {role['label'] for role in current.roles.values()}=={'Narrator','Vale','Mrs. Vale'}


def test_both_wrong_model_guesses_yield_to_a_named_clarification_exchange(tmp_path,local_model,monkeypatch):
    from audiobook import cast_tickets

    source = tmp_path/'exchange.txt'
    source.write_text(
        '“We do not have the seal,” said Jon, as Mira met his gaze.\n\n'
        '“You what?”\n\n“We only opened yesterday.”\n\n'
        'Mira said, “Let me be clear.”',encoding='utf-8')
    original = local_text.LocalTextRuntime.decide

    def repeat_the_wrong_guesses(self,messages,schema,limit):
        payload = json.loads(messages[1]['content'])
        if 'requested' not in payload:
            return original(self,messages,schema,limit)
        roles = {role['name']:slot for slot,role in payload['roles'].items()}
        picks = ('Jon','Mira')
        if payload.get('task')=='identify_with_source':
            return {slot:{'speaker':roles[role],'witness':'none'}
                    for slot,role in zip(payload['requested'],picks,strict=True)},{}
        return {slot:roles[role] for slot,role in zip(payload['requested'],picks,strict=True)},{}

    monkeypatch.setattr(local_text.LocalTextRuntime,'decide',repeat_the_wrong_guesses)
    store = Store(tmp_path/'store')
    job_id = jobs.create(store,source,'cast:james-burke',{'full_cast':True},cast_analysis='auto')['job']
    result = store.get(job_id)['plan']
    assert actor_rows(result,'“You what?”')==['Mira']
    assert actor_rows(result,'“We only opened yesterday.”')==['Jon']
    decisions = result['policy']['full_cast']['analysis']['decisions']
    assert all(row['attribution_review']['verdict']=='recovered' for row in decisions.values())
    assert sum(q.get('basis')=='cast_exchange' for q in result['full_cast']['quotation_fragments'])==2
    tickets = cast_tickets.inspect(store,job_id)['tickets']
    assert [(row['observed']['label'],row['expected']['label']) for row in tickets]==[('Jon','Mira'),('Mira','Jon')]
    assert [row['parts'][0]['text'] for row in tickets]==['“You what?”','“We only opened yesterday.”']
    assert all(row['witnesses'] and row['origin']=='source_review' for row in tickets)
    assert cast_tickets.scan(store,job_id)['tickets']==[row['id'] for row in tickets]
    assert cast_tickets.inspect(store,job_id)['tickets']==tickets
    cast = result['full_cast']
    source_only = next(row['id'] for row in cast['quotation_fragments'] if row['id'] not in decisions)
    cast['analysis']['applied'].append(source_only)
    assert cast_tickets.recovered_speakers({**store.get(job_id),'plan':result})==tickets


@pytest.mark.parametrize('gap', ['', 'A long silence passed.\n\n'])
def test_named_addressee_anchors_only_the_immediate_reply(tmp_path,local_model,gap):
    source = tmp_path/'exchange.txt'
    source.write_text(
        'Mira said, “Listen carefully.”\n\nJon said, “I am listening.”\n\n'
        '“Why did you leave?” she then asked, turning rather sharply to Jon.\n\n'
        f'{gap}“I heard an alarm.”',encoding='utf-8')
    doc = inspect_source(source)
    policy = cast_analysis.prepare(Store(tmp_path/'store'),doc,{'full_cast':True},'auto')
    result = plan(doc,policy)
    fragment = result['full_cast']['quotation_fragments'][-1]
    review = policy['full_cast']['analysis']['decisions'][fragment['id']]['attribution_review']
    if not gap:
        assert actor_rows(result,'“I heard an alarm.”')==['Jon']
        assert fragment['basis']=='cast_exchange'
        assert review['verdict'] in ('supported','recovered')
        assert len(review['witness']['parts'])==3
    else:
        assert 'witness' not in review


@pytest.mark.parametrize('second_answer',['Mira','Jon'])
def test_paragraph_subject_and_independent_review_keep_an_interrupted_turn(
        tmp_path,local_model,monkeypatch,second_answer):
    from audiobook.full_cast import Analysis

    source = tmp_path/'carriage.txt'
    source.write_text(
        'Mira said, “Good evening.”\n\nJon said, “The horses are ready.”\n\n'
        'Mira was utterly hopeless. She counted the coins alone. She took her scarf from the chair.\n\n'
        '“Jon,” she cried, “please leave the carriage here.”',encoding='utf-8')
    original = local_text.LocalTextRuntime.decide

    def deliberate(self,messages,schema,limit):
        payload = json.loads(messages[1]['content'])
        if 'requested' not in payload:
            return original(self,messages,schema,limit)
        if payload.get('task')!='identify_with_source':
            return dict.fromkeys(payload['requested'],'unknown'),{}
        roles = {row['name']:slot for slot,row in payload['roles'].items()}
        assert payload['proposals']=={} and not any(payload['witnesses'].values())
        return {slot:{'speaker':roles[name],'witness':'none'}
                for slot,name in zip(payload['requested'],('Mira',second_answer),strict=True)},{}

    monkeypatch.setattr(local_text.LocalTextRuntime,'decide',deliberate)
    doc = inspect_source(source)
    store = Store(tmp_path/'store')
    config = {'full_cast':True}
    policy = cast_analysis.prepare(store,doc,config,cast_analysis.mode(store,config))
    result = plan(doc,policy)
    fragments = result['full_cast']['quotation_fragments'][-2:]
    assert actor_rows(result,'“Jon,”')==['Mira']
    assert [row['cast']['label'] for row in result['utterances'] if 'she cried,' in row['text']]==['Narrator']
    assert fragments[0]['attribution_witness']['paragraph_anchor']==fragments[0]['id']
    if second_answer=='Jon':
        assert fragments[1]['speaker'] is None
        return
    assert actor_rows(result,'“please leave the carriage here.”')==['Mira']
    assert fragments[0]['turn']==fragments[1]['turn']
    turn = next(row for row in result['full_cast']['dialogue_turns'] if row['id']==fragments[0]['turn'])
    assert turn['fragments']==[row['id'] for row in fragments]
    analysis = Analysis(doc,policy['full_cast'])
    reports = [row for rows in analysis.discovery['spans'].values() for row in rows
               if row.get('reported_turns')==[turn['id']]]
    assert len(reports)==1 and reports[0]['speaker']=='narrator'
    role = fragments[0]['speaker']
    packets = [packet for packet in cast_analysis.dossier_packets(
        analysis,policy['full_cast']['analysis']) if packet['role']==role]
    assert any(mark['speaker']==role and mark['basis']=='cast_exchange'
               for packet in packets for evidence in packet['evidence']
               if 'leave the carriage' in evidence['source']['text'] for mark in evidence['speech'])


@pytest.mark.parametrize('paragraph',[
    'Mira s book was on the chair. She counted her coins. She took her coat.',
    'Mira watched Jon cross the landing. She counted her coins. She took her coat.',
    'Mira was utterly hopeless. Jon counted the coins. She took her coat.',
    'Mira was utterly hopeless. She counted the coins. She took her coat, but Jon left the room.',
])
def test_paragraph_subject_does_not_use_a_possessive_or_competing_actor(tmp_path,paragraph):
    from audiobook.cast_attribution import paragraph_witness
    from audiobook.full_cast import Analysis

    source = tmp_path/'carriage.txt'
    source.write_text(
        'Mira said, “Good evening.”\n\nJon said, “The horses are ready.”\n\n'
        f'{paragraph}\n\n“Jon,” she cried, “please leave the carriage here.”',encoding='utf-8')
    analysis = Analysis(inspect_source(source),{},shared_speech=True)
    passages = cast_analysis.Passages(analysis)
    eligible = list(cast_analysis.targets(analysis))
    assert len(eligible)==2
    assert not any(paragraph_witness(passages,row) for row in eligible)


@pytest.mark.parametrize(('rules','narrow_answer','recovered'),[
    ('faithful-74','Mira',True),('faithful-74','Jon',False),('faithful-74','timeout',False),
    ('faithful-73','Mira',False),
])
def test_paragraph_review_can_recover_the_printed_subject_after_a_wider_error(
        tmp_path,local_model,monkeypatch,rules,narrow_answer,recovered):
    source = tmp_path/'carriage.txt'
    source.write_text(
        'Jon said, “The horses are ready.”\n\nMira said, “Good evening.”\n\n'
        'Mira was utterly hopeless. She counted the coins alone. She took her scarf from the chair.\n\n'
        '“Jon,” she cried, “please leave the carriage here.”',encoding='utf-8')
    original = local_text.LocalTextRuntime.decide
    windows = []

    def deliberate(self,messages,schema,limit):
        payload = json.loads(messages[1]['content'])
        if 'requested' not in payload:
            return original(self,messages,schema,limit)
        if payload.get('task')!='identify_with_source':
            return dict.fromkeys(payload['requested'],'unknown'),{}
        roles = {row['name']:slot for slot,row in payload['roles'].items()}
        assert set(roles)=={'Mira','Jon'}
        assert not payload['proposals'] and not any(payload['witnesses'].values())
        selected = 'Jon' if 'horses' in payload['source'] else narrow_answer
        windows.append(payload['source'])
        if selected=='timeout':
            raise local_text.DecisionTimeout(314)
        return {slot:{'speaker':roles[selected],'witness':'none'} for slot in payload['requested']},{}

    monkeypatch.setattr(local_text.LocalTextRuntime,'decide',deliberate)
    doc = inspect_source(source)
    store = Store(tmp_path/'store')
    config = {'full_cast':True}
    policy = cast_analysis.prepare(store,doc,config,cast_analysis.mode(store,config),rule_revision=rules)
    receipt = policy['full_cast']['analysis']
    result = plan(doc,policy,rule_revision=rules)
    lead,last = result['full_cast']['quotation_fragments'][-2:]
    assert len(windows)==(3 if narrow_answer=='timeout' else 2 if rules=='faithful-74' else 1)
    if rules=='faithful-74':
        assert windows[1].startswith('Mira was utterly hopeless.')
        assert windows[1].endswith('<q2>“please leave the carriage here.”</q2>')
        assert receipt['attribution_runs'][1]['scope']=='narrated_paragraph'
        if narrow_answer=='timeout':
            assert receipt['attribution_runs'][1]['observed']=={'status':'timeout','prompt_tokens':314}
    if recovered:
        assert lead['turn']==last['turn']
        assert actor_rows(result,'“Jon,”')==actor_rows(result,'“please leave the carriage here.”')==['Mira']
        assert [row['cast']['label'] for row in result['utterances'] if 'she cried,' in row['text']]==['Narrator']
        for decision in receipt['decisions'].values():
            assert decision['attribution_review']['wider_review']['verdict']=='unclear'
    else:
        assert lead['speaker'] is last['speaker'] is None
        assert all('wider_review' not in row['attribution_review'] for row in receipt['decisions'].values())


def test_plan_routes_identical_quotes_by_source_and_preserves_confirmed_actors(source,tmp_path,local_model,capsys):
    arguments = ['--home',str(tmp_path/'store'),'plan',str(source),'--full-cast','--offline','--json']
    assert cli.main([*arguments,'--cast-analysis','code'])==0
    baseline = json.loads(capsys.readouterr().out)
    assert not local_model
    assert cli.main(arguments)==0
    enhanced = json.loads(capsys.readouterr().out)
    assert actor_rows(enhanced,'“Are you ready?”')==actor_rows(baseline,'“Are you ready?”')==['Mira','Jon']
    assert actor_rows(enhanced,'“Yes.”')==['Mira','Jon']
    assert ' '.join(u['text'] for u in enhanced['utterances'])==' '.join(u['text'] for u in baseline['utterances'])
    assert local_model[0]=='started' and local_model[-1]=='closed'
    assert len(local_model[1]['requested'])==len(local_model[1]['fixed'])==2
    assert len(enhanced['full_cast']['analysis']['applied'])==2
    assert 'full_cast' not in enhanced['decisions'][0]['section_policy']


def test_automatic_identity_review_keeps_alias_and_viewpoint_source_bound(tmp_path,local_model,capsys):
    source = tmp_path/'story.txt'
    source.write_text(
        'I stood by the window and watched the clouds.\n\n'
        '“May I come inside?” I said.\n\n'
        '“Of course, Bea,” Gray answered.\n\n'
        '“Honestly, take your time,” Edward Gray replied.\n\n'
        '“I thought you had gone,” I said.\n\n'
        'A gust shook the shutters.\n\n“Now the clouds are gone.”',encoding='utf-8')
    assert cli.main(['--home',str(tmp_path/'store'),'plan',str(source),'--full-cast','--offline','--json'])==0
    result = json.loads(capsys.readouterr().out)
    links = result['full_cast']['identity_links']
    assert {row['kind'] for row in links}=={'alias','viewpoint'}
    roles = result['full_cast']['roles']
    gray = next(row for row in roles if row['label']=='Gray')
    assert set(gray['aliases'])=={'Gray','Edward Gray'}
    assert sorted(row['label'] for row in roles)==['Bea','Gray','Narrator']
    cast = [u['cast'] for u in result['utterances'] if u['text'] in ('“May I come inside?”','“I thought you had gone,”')]
    assert [row['label'] for row in cast]==['Viewpoint speaker','Bea']
    assert cast[0]['speaker']==cast[1]['speaker']
    assert {name for call in local_model if isinstance(call,dict) for name in call.get('names',[])}=={
        'Gray','Edward Gray','Bea'}
    assert local_model.count('started')==local_model.count('closed')==1
    assert any(isinstance(call,dict) and 'requested' in call for call in local_model)


def test_automatic_mode_reports_fallback_and_explicit_mode_requires_runtime(source,tmp_path,local_model,
                                                                             monkeypatch,capsys):
    import shlex
    from audiobook.core import Error

    def unavailable(store):
        raise Error('cast_analysis_fit','This model needs more memory.')

    monkeypatch.setattr(cast_setup,'verified_recipe',unavailable)
    arguments = ['--home',str(tmp_path/'store'),'plan',str(source),'--full-cast','--json']
    assert cli.main(arguments)==0
    result = json.loads(capsys.readouterr().out)
    assert result['full_cast']['analysis_fallback']['code']=='cast_analysis_fit'
    assert actor_rows(result,'“Are you ready?”')==['Mira','Jon']
    assert cli.main([*arguments,'--cast-analysis','enhanced'])==2
    assert json.loads(capsys.readouterr().out)['error']['code']=='cast_analysis_fit'
    store = Store(tmp_path/'store')
    queued = jobs.create(store,source,policy={'full_cast':True},cast_analysis='auto')
    assert queued['cast_analysis_fallback']['code']=='cast_analysis_fit'
    assert shlex.split(queued['cast_analysis_fallback']['action'])[-3:]==['--home',str(store.root),'doctor']
    assert cli.main(['--home',str(store.root),'status',queued['job']])==0
    assert 'Full Cast used code-based speaker attribution. This model needs more memory.' in capsys.readouterr().out
    assert not local_model


def test_queue_resumes_committed_analysis_without_loading_the_model_again(source,tmp_path,local_model,monkeypatch,capsys):
    store = Store(tmp_path/'store')

    def interrupt(point):
        if point=='after_cast_analysis':
            raise InterruptedError('after checkpoint')

    monkeypatch.setattr(cast_analysis,'fault',interrupt)
    with pytest.raises(InterruptedError):
        jobs.create(store,source,'cast:nigel-thornberry',{'full_cast':{}},cast_analysis=True)
    job, = store.jobs()
    assert job['intake']['state']=='pending' and job['plan']['utterances']==[]
    assert local_model[-1]=='closed'
    monkeypatch.setattr(cast_setup,'verified_recipe',lambda store:pytest.fail('The batch was already saved.'))
    assert cli.main(['--home',str(store.root),'status',job['id'],'--json'])==0
    status = json.loads(capsys.readouterr().out)
    assert status['status']=='queued'
    assert status['cast_progress']['phase']=='complete'
    assert status['cast_progress']['speaker_reviews']==2
    assert status['cast_progress']['analysis_profile']=={'profile':'source-control','context':2048}
    assert cli.main(['--home',str(store.root),'status',job['id']])==0
    printed = capsys.readouterr().out
    assert 'Full Cast preparation' in printed and 'Full Cast analysis saved' in printed
    assert 'Saved local analysis route · source-control' in printed
    assert store.get(job['id'])==job
    result = jobs.finish_intake(store,job['id'])
    job = store.get(job['id'])
    assert result['status']=='queued' and actor_rows(job['plan'],'“Yes.”')==['Mira','Jon']
    jobs.repair(store,job['id'],alias='landing=stairwell',expect_revision=1)
    repaired = store.get(job['id'])
    assert repaired['revision']==2
    assert actor_rows(repaired['plan'],'“Yes.”')==['Mira','Jon']
    assert local_model.count('started')==1


def test_resume_keeps_context_windows_when_a_batch_was_split(source,tmp_path,local_model,monkeypatch):
    with source.open('a',encoding='utf-8') as stream:
        for index in range(18):
            stream.write(f'\nThe signal flickered at point {index}.\n\n“I hear the radio.”\n')
    doc = inspect_source(source)
    store = Store(tmp_path/'store')

    def small_context(self,messages,schema,limit):
        template = json.loads(messages[1]['content'])
        if 'permitted_facets' in template:
            return {'claims':[]},{}
        if template.get('task')=='identify_with_source':
            return {slot:{'speaker':'unclear','witness':'none'} for slot in template['requested']},{}
        if len(schema['properties'])>8:
            raise local_text.ContextLimit('The prompt is too large.')
        local_model.append(template['source'])
        role = next(iter(template['roles']))
        return dict.fromkeys(template['requested'],role),{}

    monkeypatch.setattr(local_text.LocalTextRuntime,'decide',small_context)
    ordinary = cast_analysis.enhanced_policy(store,doc,{'full_cast':{}})
    assert [len(run['targets']) for run in ordinary['full_cast']['analysis']['runs']]==[8,8,4]
    checkpoint = tmp_path/'recovery.json'

    def interrupt(point):
        if point=='after_cast_analysis_batch':
            raise InterruptedError

    with monkeypatch.context() as controls:
        controls.setattr(cast_analysis,'fault',interrupt)
        with pytest.raises(InterruptedError):
            cast_analysis.enhanced_policy(store,doc,{'full_cast':{}},checkpoint)
    resumed = cast_analysis.enhanced_policy(store,doc,{'full_cast':{}},checkpoint)
    assert resumed==ordinary

    identification = tmp_path/'identification.json'

    def interrupt_identification(point):
        if point=='after_cast_source_identification':
            raise InterruptedError

    with monkeypatch.context() as controls:
        controls.setattr(cast_analysis,'fault',interrupt_identification)
        with pytest.raises(InterruptedError):
            cast_analysis.enhanced_policy(store,doc,{'full_cast':{}},identification)
    saved = loadjson(identification)['receipt']
    assert len(saved['proposals'])==20 and len(saved['decisions'])==6
    assert not saved['dossier']['packets']
    stage = cast_analysis.saved_progress(identification,doc.source_sha256)
    assert (stage['phase'],stage['completed'],stage['total'])==('verification',6,20)
    legacy = tmp_path/'previous-build.json'
    writejson(legacy,{k:v for k,v in loadjson(identification).items() if k!='progress'})
    older = cast_analysis.saved_progress(legacy,doc.source_sha256)
    assert older['phase']=='saved'
    assert (older['speaker_proposals'],older['speaker_reviews'])==(20,6)
    assert 'total' not in older
    assert cast_analysis.saved_progress(legacy,'separate edition')['phase']=='starting'

    def no_new_proposals(self,messages,schema,limit):
        payload = json.loads(messages[1]['content'])
        assert 'requested' not in payload or payload['task']=='identify_with_source'
        return small_context(self,messages,schema,limit)

    monkeypatch.setattr(local_text.LocalTextRuntime,'decide',no_new_proposals)
    assert cast_analysis.enhanced_policy(store,doc,{'full_cast':{}},identification)==ordinary


def test_recovery_remembers_a_timed_out_group_and_retries_identification(source,tmp_path,local_model,monkeypatch):
    doc = inspect_source(source)
    store = Store(tmp_path/'store')
    checkpoint = tmp_path/'analysis.json'
    original = local_text.LocalTextRuntime.decide
    proposal_sizes = []
    identification = []

    def decide(self,messages,schema,limit):
        payload = json.loads(messages[1]['content'])
        if payload.get('task')=='identify_with_source':
            identification.append((self,messages,schema,limit))
            if len(identification)==1:
                raise local_text.DecisionTimeout(350)
        elif 'requested' in payload:
            count = len(payload['requested'])
            proposal_sizes.append(count)
            if count==2:
                raise local_text.DecisionTimeout(470)
        return original(self,messages,schema,limit)

    monkeypatch.setattr(local_text.LocalTextRuntime,'decide',decide)

    def interrupt(point):
        if point=='after_cast_timeout_split':
            raise InterruptedError

    with monkeypatch.context() as controls:
        controls.setattr(cast_analysis,'fault',interrupt)
        with pytest.raises(InterruptedError):
            cast_analysis.prepare(store,doc,{'full_cast':{}},'auto',checkpoint)
    saved = loadjson(checkpoint)['receipt']
    assert list(saved['timeout_splits'].values())[0]['prompt_tokens']==470
    assert not saved['proposals'] and local_model[-1]=='closed'

    policy = cast_analysis.prepare(store,doc,{'full_cast':{}},'auto',checkpoint)
    receipt = policy['full_cast']['analysis']
    assert proposal_sizes==[2,1,1]
    assert len(receipt['proposals'])==len(receipt['decisions'])==2
    assert not receipt['oversized']
    assert identification[0][0] is not identification[1][0]
    assert identification[0][1:]==identification[1][1:]
    assert receipt['attribution_runs'][0]['observed']['retried_after_timeout']['prompt_tokens']==350
    assert [event for event in local_model if isinstance(event,str)]==['started','closed']*3


def test_persistent_decision_timeout_leaves_automatic_intake_at_its_checkpoint(
    source,tmp_path,local_model,monkeypatch
):
    attempts = []

    def hung(self,messages,schema,limit):
        attempts.append(json.loads(messages[1]['content'])['source'])
        raise local_text.DecisionTimeout(430)

    monkeypatch.setattr(local_text.LocalTextRuntime,'decide',hung)
    store = Store(tmp_path/'store')
    checkpoint = tmp_path/'analysis.json'
    with pytest.raises(local_text.DecisionTimeout):
        cast_analysis.prepare(store,inspect_source(source),{'full_cast':{}},'auto',checkpoint)
    assert local_model==['started','closed']*3
    assert len(attempts)==3 and attempts[0]!=attempts[1]==attempts[2]
    saved = loadjson(checkpoint)
    assert not saved['complete']
    assert not saved['receipt']['proposals'] and not saved['receipt']['dossier']['packets']


def test_repairs_preserve_exact_anchors_and_manual_ownership_wins(source,tmp_path,local_model):
    doc = inspect_source(source)
    policy = cast_analysis.enhanced_policy(Store(tmp_path/'store'),doc,{'full_cast':{}})
    first = plan(doc,policy)
    config = policy['full_cast']
    row = next(v for v in config['analysis']['decisions'].values() if v['speaker'] is not None)
    part, = row['parts']
    claimed = {k:v for k,v in part.items() if k!='sha256'} | {
        'expected_source_sha256':part['sha256'],'speaker':'narrator','reason':'Direct editorial assignment'}
    manual = plan(doc,{'full_cast':{**config,'spans':[claimed]}})
    assert len(manual['full_cast']['analysis']['applied'])==1
    assert len(manual['full_cast']['analysis']['stale'])==1

    blocks = [replace(block,source=block.source.replace('twice','once!')) for block in doc.blocks]
    revised = plan(replace(doc,blocks=blocks),policy)
    assert revised['full_cast']['analysis']['applied']==first['full_cast']['analysis']['applied']
    assert revised['full_cast']['analysis']['context_changed']==first['full_cast']['analysis']['applied']

    blocks = [replace(block,source='“No!”') if block.id==part['block'] else block for block in doc.blocks]
    revised = plan(replace(doc,blocks=blocks),policy)
    assert len(revised['full_cast']['analysis']['applied'])==1
    assert len(revised['full_cast']['analysis']['stale'])==1


def test_missing_setup_explains_command_without_downloading(source,tmp_path,capsys):
    state = str(tmp_path/'store')
    code = cli.main(['--home',state,'plan',str(source),'--full-cast','--cast-analysis','enhanced','--json'])
    error = json.loads(capsys.readouterr().out)['error']
    assert code==2 and error['code']=='cast_analysis_setup'
    assert state in error['action'] and 'setup --cast-analysis' in error['action']
    assert not list((tmp_path/'store'/'assets').iterdir())


def test_speaker_resolution_preserves_a_printed_whisper(source,tmp_path,local_model):
    text = source.read_text(encoding='utf-8').replace('“Yes.”','“Yes,” she whispered.',1)
    source.write_text(text,encoding='utf-8')
    doc = inspect_source(source)
    result = plan(doc,cast_analysis.enhanced_policy(Store(tmp_path/'store'),doc,{'full_cast':{}}))
    line = next(u for u in result['utterances'] if u['text']=='“Yes,”')
    assert line['cast']['label']=='Mira'
    assert line['performance_candidate']['recipe']=='whisper'
    tag = next(u for u in result['utterances'] if 'she whispered.' in u['text'])
    assert tag['cast']['speaker']=='narrator'
    assert 'performance_candidate' not in tag


def test_enhanced_reader_keeps_borrowed_words_out_of_own_evidence(source,tmp_path,local_model,monkeypatch):
    from audiobook.cast_evidence import scan
    from audiobook.full_cast import Analysis

    original = source.read_text(encoding='utf-8')
    source.write_text(original.replace('“Yes.”','“I trained in York,” she read aloud.',1),encoding='utf-8')
    observed = []
    decide = local_text.LocalTextRuntime.decide
    def inspect_reader_call(self,messages,schema,limit):
        payload = json.loads(messages[1]['content'])
        if payload.get('performed'):
            observed.append(payload.get('task','proposal'))
            if payload.get('task')!='identify_with_source':
                assert 'Assign the actual reader or reciter' in messages[0]['content']
            else:
                assert 'Use viewpoint when that person speaks' not in messages[0]['content']
        return decide(self,messages,schema,limit)
    monkeypatch.setattr(local_text.LocalTextRuntime,'decide',inspect_reader_call)
    doc = inspect_source(source)
    policy = cast_analysis.enhanced_policy(Store(tmp_path/'store'),doc,{'full_cast':{}})
    result = plan(doc,policy)
    performed = next(u for u in result['utterances'] if u['text']=='“I trained in York,”')
    assert performed['cast']['label']=='Mira'
    assert performed['cast']['spoken_forms'][0]['kind']=='reading_aloud'
    tag = next(u for u in result['utterances'] if 'she read aloud.' in u['text'])
    assert tag['cast']['speaker']=='narrator'
    request = next(call for call in local_model if isinstance(call,dict) and 'performed' in call)
    assert request['performed']==['q1']
    assert observed==['proposal','identify_with_source']
    analysis = Analysis(doc,policy['full_cast'])
    fragment = next(row for row in analysis.discovery['quotation_fragments'] if 'spoken_form' in row)
    assert fragment['basis']=='performed_text'
    _, corpus = scan(analysis,whole_edition=True,exact_named_subjects=True)
    evidence = next(row for row in corpus
                    if 'trained in York' in row['source']['text'])
    assert [(span['speaker'],span['basis']) for span in evidence['speech']]==[
        (performed['cast']['speaker'],'performed_text')]
    old = Analysis(doc,policy['full_cast'],identity_revision=5)
    assert next(row for row in old.discovery['quotation_fragments']
                if 'spoken_form' in row)['basis']=='enhanced_cast'


@pytest.mark.parametrize('stage',('fresh','old_preparation','old_refresh'))
def test_dossiers_use_the_playback_plans_source_projection(tmp_path,local_model,monkeypatch,stage):
    from audiobook import cast_dossier_repair
    from audiobook.dialogue_identity import for_rules
    from audiobook.planner import RULES

    source = tmp_path/'witness.txt'
    source.write_text('“We should move,” said Mira.\n\nMira was a thoughtful child.\n\n'
                      '“Wait for me,” said Jon.',encoding='utf-8')
    doc = inspect_source(source)
    store = Store(tmp_path/'state')
    checkpoint = tmp_path/'projection.json'
    requested = {'full_cast':{}}
    original = local_text.LocalTextRuntime.decide

    def model(self,messages,schema,budget):
        payload = json.loads(messages[1]['content'])
        if 'accepted_claims' in payload:
            return {'sections':[]},{}
        if 'durable_facts' in payload:
            return {name:field['enum'][0] for name,field in schema['properties'].items()},{}
        return original(self,messages,schema,budget)

    monkeypatch.setattr(local_text.LocalTextRuntime,'decide',model)
    if stage != 'fresh':
        old = cast_analysis.enhanced_policy(store,doc,requested,checkpoint,shared_speech=True,
                                            identity_revision=for_rules(RULES))
        before = old['full_cast']['analysis']
        baseline = plan(doc,old)
        changed, = cast_dossier_repair.pending_roles(baseline)
        assert next(r['label'] for r in baseline['full_cast']['roles'] if r['id']==changed)=='Mira'
        local_model.clear()
    if stage=='old_refresh':
        previous = loadjson(checkpoint)
        config = old['full_cast']
        binding = cast_dossier_repair.checkpoint_binding(doc.json(),config,RULES,before['profile'])
        writejson(checkpoint,{**previous,'binding':binding})
        result = {'full_cast':cast_dossier_repair.refresh(store,doc,config,RULES,checkpoint)}
    else:
        result = cast_analysis.prepare(store,doc,requested,'enhanced',checkpoint)
    assert cast_dossier_repair.pending_roles(plan(doc,result))==[]
    if stage!='fresh':
        after = result['full_cast']['analysis']
        known = {identifier:row for identifier,row in before['dossier']['packets'].items()
                 if row['role']!=changed}
        assert known and all(after['dossier']['packets'][identifier]==row for identifier,row in known.items())
        assert before['proposals']==after['proposals'] and before['decisions']==after['decisions']
        assert not any('requested' in event for event in local_model if isinstance(event,dict))
        assert local_model.count('started')==1


def test_speaker_repair_refreshes_changed_dossiers_without_rerunning_attribution(
    tmp_path,local_model,monkeypatch,capsys,
):
    from audiobook import cast_dossier_repair, cast_review
    from audiobook.full_cast import Analysis

    source = tmp_path/'analyzed.txt'
    source.write_text('Mira said, “Wait here.”\n\nJon said, “I have the rope.”\n\n'
                      'A clock rang at the gate.\n\n“Keep talking.”\n\n'
                      'The wind stirred the vines.\n\n“Leave the lantern on.”',encoding='utf-8')
    store = Store(tmp_path/'state')
    result = jobs.create(store,source,'cast:james-burke',{'full_cast':{}},cast_analysis='auto')
    jid = result['job']
    before = store.get(jid)
    roles = {row['label']:row['id'] for row in before['plan']['full_cast']['roles']}
    target = next(row for row in cast_review.targets(before) if 'lantern on' in row['parts'][0]['text'])
    operation = {'action':'reassign','role':roles['Mira'],'occurrence':target['id'],
                 'reason':'Corrected after checking the passage.'}
    draft = cast_review.preview(store,jid,1,operation)
    assert store.get(jid)==before
    assert draft['cast_dossier_refresh']['roles']==[roles['Mira']]
    assert cast_review.apply(store,jid,1,operation,draft['preview_sha256'])['revision']==2
    edited = store.get(jid)
    assert 'cast_dossier_refresh' in edited
    assert actor_rows(edited['plan'],'“Leave the lantern on.”')==['Mira']
    command = ['--home',str(store.root),'status',jid]
    assert cli.main([*command,'--json'])==0
    status = json.loads(capsys.readouterr().out)
    assert status['cast_progress']['phase']=='starting'
    assert status['cast_progress']['roles_to_refresh']==1
    local_model.clear()

    def interrupt(point):
        if point=='after_cast_claims':
            raise InterruptedError

    with monkeypatch.context() as controls:
        controls.setattr(cast_dossier_repair,'fault',interrupt)
        with pytest.raises(InterruptedError):
            jobs.finish_intake(store,jid)
    assert store.get(jid)==edited
    checkpoint = store.path(edited)/'cast-dossier-repair.json'
    saved = loadjson(checkpoint)
    assert not saved['complete']
    assert cli.main([*command,'--json'])==0
    status = json.loads(capsys.readouterr().out)
    progress = status['cast_progress']
    assert progress['phase']=='dossiers'
    assert 0<progress['completed']<=progress['total']
    assert progress['roles_to_refresh']==1
    assert cli.main(command)==0
    text = capsys.readouterr().out
    assert 'Character evidence refresh · 1 affected role' in text
    assert f'Building character dossiers · {progress["completed"]} of {progress["total"]} saved' in text
    assert store.get(jid)==edited and loadjson(checkpoint)==saved
    writejson(checkpoint,{**saved,'binding':'a prior edit'})
    assert jobs.summary(store,edited)['cast_progress']['phase']=='starting'
    writejson(checkpoint,{name:value for name,value in saved.items() if name!='progress'})
    legacy = jobs.summary(store,edited)['cast_progress']
    assert legacy['phase']=='dossiers' and legacy['dossier_packets']==progress['completed']
    writejson(checkpoint,saved)
    first_extraction, = [row for row in local_model if isinstance(row,dict)]
    completed = jobs.finish_intake(store,jid)
    after = store.get(jid)
    assert completed['revision']==2 and not jobs.needs_preparation(after)
    assert not any('requested' in row for row in local_model if isinstance(row,dict))
    assert local_model.count(first_extraction)==1
    assert after['plan']['utterances']==edited['plan']['utterances']
    assert after['cast_voices']==edited['cast_voices']
    prior = before['plan']['policy']['full_cast']['analysis']
    result = after['plan']['policy']['full_cast']['analysis']
    assert prior['proposals']==result['proposals'] and prior['decisions']==result['decisions']
    unchanged = {identifier:row for identifier,row in prior['dossier']['packets'].items()
                 if row['role']==roles['Jon']}
    assert unchanged and all(result['dossier']['packets'][identifier]==row
                             for identifier,row in unchanged.items())
    assert after['plan']['full_cast']['dossiers'][roles['Jon']]==(
        edited['plan']['full_cast']['dossiers'][roles['Jon']])
    config = after['plan']['policy']['full_cast']
    analysis = Analysis(jobs.document(after),config)
    rows = [row for packet in cast_analysis.dossier_packets(analysis,result)
            for row in packet['evidence'] if 'lantern on' in row['source']['text']]
    assert rows and all(row['speech']==[{'speaker':roles['Mira'],'basis':'manual',
                                        'start':0,'end':len(row['source']['text'])}]
                        for row in rows)


def test_source_only_character_dossier_survives_the_handoff_to_speech(tmp_path,local_model):
    from audiobook.cast_reference import pending

    source = tmp_path/'diary.md'
    source.write_text('# Opening\n\nThe sailor was named Ada.\n\n“Wait here,” Ada said.\n\n'
                      '“The boat is ready,” Jon said.',encoding='utf-8')
    document = inspect_source(source)
    block = next(row for row in document.blocks if row.source.startswith('“Wait here,”'))
    policy = {'full_cast':{},'document':{'source_sha256':document.source_sha256,'blocks':{
        block.id:{'action':'companion','verified':True,'reason':'Keep the diary’s marginal quote in the companion.'}
    }}}
    store = Store(tmp_path/'state')
    jid = jobs.create(store,source,'cast:james-burke',policy,cast_analysis='auto')['job']
    job = store.get(jid)
    result = job['plan']
    cast = result['full_cast']
    ada = next(row['id'] for row in cast['roles'] if row['label']=='Ada')
    assert 'biography' in cast['dossiers'][ada]
    assert {row['cast']['speaker'] for row in result['utterances']}.isdisjoint({ada})
    assert actor_rows(result,'“The boat is ready,”')==['Jon']
    assert ada not in pending(job)
    assert job['intake']['state']=='complete'


@pytest.mark.parametrize('outcome', ['refreshed', 'missing_model', 'changed_reading'])
def test_speech_resumes_only_after_stale_automatic_actors_refresh(
        tmp_path,local_model,monkeypatch,outcome):
    from copy import deepcopy
    from audiobook import cast_dossier_repair, cast_reference, pipeline
    from audiobook.core import Error

    source = tmp_path/'dialogue.txt'
    source.write_text('Mira had a low-pitched voice.\n\n“Bring the lantern inside,” Mira said.\n\n'
                      'Jon had a high-pitched voice.\n\n“I will light it,” Jon replied.',encoding='utf-8')
    original = local_text.LocalTextRuntime.decide

    def model(self,messages,schema,limit):
        payload = json.loads(messages[1]['content'])
        if 'accepted_claims' in payload:
            return {'sections':[]},{}
        if payload.get('pronunciation_fixed'):
            return {name:field['enum'][0] for name,field in schema['properties'].items()},{}
        return original(self,messages,schema,limit)

    monkeypatch.setattr(local_text.LocalTextRuntime,'decide',model)
    store = Store(tmp_path/'state')
    earlier = jobs.create(store,source,'cast:james-burke',{'full_cast':{}},cast_analysis='auto')
    config = deepcopy(store.get(earlier['job'])['plan']['policy']['full_cast'])
    receipt = config['analysis']
    mira = next(role['id'] for role in store.get(earlier['job'])['plan']['full_cast']['roles']
                if role['label']=='Mira')
    receipt['actors']['profiles'][mira]['input_sha256'] = 'a'*64
    receipt['sha256'] = key({name:value for name,value in receipt.items() if name!='sha256'})
    jid = jobs.create(store,source,'cast:james-burke',{'full_cast':config})['job']
    saved = store.get(jid)
    layout = cast_dossier_repair.reading_layout(saved['plan'])
    assert cast_reference.stale_roles(saved)==[mira]
    explicit = deepcopy(saved)
    explicit['plan']['policy']['full_cast']['roles'] = {mira:{'voice':'narrator'}}
    assert cast_reference.stale_roles(explicit)==[]
    existing_actor = deepcopy(saved)
    existing_actor['cast_voices'][mira] = {'reference_sha256':'b'*64}
    assert cast_reference.stale_roles(existing_actor)==[]
    with pytest.raises(Error) as blocked:
        jobs.render(store,jid,max_new_takes=1)
    assert blocked.value.code=='cast_actor_refresh'

    class ReachedSpeech(Exception):
        pass

    def inspect_before_speech(state,job):
        assert outcome=='refreshed'
        assert cast_reference.proposed(job,mira)
        assert cast_reference.stale_roles(job)==[]
        assert cast_dossier_repair.reading_layout(job['plan'])==layout
        assert job['plan']['policy']['full_cast']['analysis']['decisions']==receipt['decisions']
        assert not jobs.needs_preparation(job)
        raise ReachedSpeech

    monkeypatch.setattr(jobs,'bind_speech',inspect_before_speech)
    if outcome=='missing_model':
        monkeypatch.setattr(cast_setup,'active',lambda store:None)

        def unavailable(store):
            raise Error('cast_analysis_setup','Set up the local text model to finish the cast.')

        monkeypatch.setattr(cast_setup,'verified_recipe',unavailable)
    elif outcome=='changed_reading':
        plan_source = jobs.plan
        unassigned = {'utterances':[{'text':'Narration.'}]}
        changed_unassigned = {'utterances':[{'text':'Different narration.'}]}
        assert cast_dossier_repair.reading_layout(unassigned)!=cast_dossier_repair.reading_layout(changed_unassigned)

        def changed_plan(*args,**kwargs):
            result = plan_source(*args,**kwargs)
            result['utterances'][0]['text'] += ' Extra words.'
            return result

        monkeypatch.setattr(jobs,'plan',changed_plan)
    if outcome=='refreshed':
        with pytest.raises(ReachedSpeech):
            pipeline.run(store,jid,'python','observer')
        assert store.get(jid)['revision']==saved['revision']
    else:
        result = pipeline.run(store,jid,'python','observer')
        assert result['status']=='needs_review'
        expected = 'cast_analysis_setup' if outcome=='missing_model' else 'cast_dossier_attribution_changed'
        assert result['error']['code']==expected
        stopped = store.get(jid)
        assert stopped['plan']==saved['plan']
        assert stopped['cast_dossier_refresh']=={'state':'pending','roles':[mira],'voice_only':True}
    assert not list((store.root/'clips').iterdir())


@pytest.mark.parametrize('error', ['context_limit', 'local_text_reply'])
def test_finished_actor_design_error_keeps_the_source_voice(tmp_path, local_model, monkeypatch, capsys, error):
    from audiobook.cast_reference import pending
    from audiobook.core import Error

    source = tmp_path/'dialogue.txt'
    source.write_text('Mira had a low-pitched voice.\n\n“Bring the lantern inside,” Mira said.\n\n'
                      'Jon had a high-pitched voice.\n\n“I will light it,” Jon replied.', encoding='utf-8')
    policy = {'full_cast':{}}
    baseline = plan(inspect_source(source),policy)
    roles = {row['label']:row['id'] for row in baseline['full_cast']['roles']}
    model = local_text.LocalTextRuntime
    original = model.decide
    attempts = []

    def decide(self, messages, schema, limit):
        payload = json.loads(messages[1]['content'])
        if 'accepted_claims' in payload:
            return {'sections':[]},{}
        if payload.get('pronunciation_fixed'):
            if payload['character']=='Mira':
                attempts.append(payload)
                if error=='context_limit':
                    raise local_text.ContextLimit('The reference design exceeds this context.')
                raise Error(error,'The local model did not return the complete design.')
            return {name:spec['enum'][0] for name,spec in schema['properties'].items()},{}
        return original(self,messages,schema,limit)

    monkeypatch.setattr(model,'decide',decide)
    store = Store(tmp_path/'state')
    job = store.get(jobs.create(store,source,'cast:james-burke',policy,cast_analysis='auto')['job'])
    assert len(attempts)==2
    assert job['intake']['state']=='complete'
    plan_after = job['plan']
    assert plan_after['utterances']==baseline['utterances']
    dossiers = plan_after['full_cast']['dossiers']
    mira,jon = roles['Mira'],roles['Jon']
    assert dossiers[mira]['actor_analysis']['status']==error
    assert dossiers[mira]['actor_proposal']==baseline['full_cast']['dossiers'][mira]['actor_proposal']
    assert dossiers[mira]['actor_proposal']['profile']['pitch']=='low'
    assert dossiers[jon]['actor_proposal']['status']=='proposed'
    assert 'actor_analysis' not in dossiers[jon]
    assert set(pending(job))=={mira,jon}
    receipt = plan_after['policy']['full_cast']['analysis']
    old = plan(inspect_source(source),{**policy,'full_cast':{'analysis':receipt}},rule_revision='faithful-152')
    assert old['full_cast']['dossiers'][mira]['actor_proposal']['status']==error
    assert cli.main(['--home',str(store.root),'cast','dossier',job['id'],'--role','Mira'])==0
    out = capsys.readouterr().out
    assert 'Proposed actor direction' in out and 'Local voice analysis' in out


def test_reading_rule_upgrade_refreshes_changed_character_evidence(tmp_path,local_model,monkeypatch):
    source = tmp_path/'talk.txt'
    source.write_text('“Come,” said her mistress kindly, “You must tell me.”\n\n'
                      '“I will,” Ada replied.\n\n“Very well.”',encoding='utf-8')
    store = Store(tmp_path/'state')
    with monkeypatch.context() as old:
        old.setattr(jobs,'RULES','faithful-99')
        jid = jobs.create(store,source,'cast:james-burke',{'full_cast':{}},cast_analysis='auto')['job']
    before = store.get(jid)['plan']
    assert 'her mistress kindly' in {row['label'] for row in before['full_cast']['roles']}
    assert jobs.repair(store,jid,upgrade_rules=True)['revision']==2
    edited = store.get(jid)
    role = next(row['id'] for row in edited['plan']['full_cast']['roles'] if row['label']=='her mistress')
    assert role in edited['cast_dossier_refresh']['roles']
    local_model.clear()
    jobs.finish_intake(store,jid)
    after = store.get(jid)
    assert not jobs.needs_preparation(after)
    assert not any('requested' in call for call in local_model if isinstance(call,dict))
    assert after['plan']['full_cast']['analysis']['reviewed']==before['full_cast']['analysis']['reviewed']


def test_role_merge_reuses_source_attribution_and_refreshes_the_combined_dossier(tmp_path,local_model):
    from audiobook import cast_review

    source = tmp_path/'combined.txt'
    source.write_text('Mira said, “Wait here.”\n\nJon said, “I have the rope.”\n\n'
                      'Ada said, “The ferry is ready.”\n\nThe bell rang.\n\n“Come on.”',encoding='utf-8')
    store = Store(tmp_path/'state')
    jid = jobs.create(store,source,'cast:james-burke',{'full_cast':{}},cast_analysis='auto')['job']
    before = store.get(jid)
    roles = {row['label']:row['id'] for row in before['plan']['full_cast']['roles']}
    origin, survivor, other = (roles[label] for label in ('Mira','Jon','Ada'))
    operation = {'action':'merge','role':origin,'into':survivor}
    draft = cast_review.preview(store,jid,1,operation)
    assert draft['cast_dossier_refresh']['roles']==[survivor]
    cast_review.apply(store,jid,1,operation,draft['preview_sha256'])
    local_model.clear()
    jobs.finish_intake(store,jid)
    after = store.get(jid)
    prior = before['plan']['policy']['full_cast']['analysis']
    result = after['plan']['policy']['full_cast']['analysis']
    assert result['decisions']==prior['decisions'] and result['proposals']==prior['proposals']
    assert not any('requested' in call for call in local_model if isinstance(call,dict))
    prior_dossiers = before['plan']['full_cast']['dossiers']
    dossiers = after['plan']['full_cast']['dossiers']
    assert origin not in dossiers
    assert dossiers[other]['biography']==prior_dossiers[other]['biography']
    assert all(result['dossier']['packets'][identifier]==row
               for identifier,row in prior['dossier']['packets'].items() if row['role']==other)
    assert dossiers[survivor]['owned_source_turns']==sum(
        prior_dossiers[role]['owned_source_turns'] for role in (origin,survivor))


def test_an_unnamed_first_person_speaker_is_distinct_from_named_roles(source,tmp_path,local_model,monkeypatch):
    text = source.read_text(encoding='utf-8').replace('“Yes.”','“Yes,” I said.',1)
    source.write_text(text,encoding='utf-8')
    doc = inspect_source(source)
    observed = []
    decide = local_text.LocalTextRuntime.decide
    def inspect_viewpoint_call(self,messages,schema,limit):
        payload = json.loads(messages[1]['content'])
        if 'viewpoint' in payload.get('roles',{}):
            observed.append(payload.get('task','proposal'))
            assert 'Use viewpoint when that person speaks' in messages[0]['content']
        return decide(self,messages,schema,limit)
    monkeypatch.setattr(local_text.LocalTextRuntime,'decide',inspect_viewpoint_call)
    result = plan(doc,cast_analysis.enhanced_policy(Store(tmp_path/'store'),doc,{'full_cast':{}}))
    prompt = local_model[1]
    assert 'viewpoint' in prompt['fixed'].values()
    assert observed==['proposal','identify_with_source']
    assert len(prompt['requested'])==1
    quoted = next(row for row in result['full_cast']['quotation_fragments'] if row.get('first_person_report'))
    assert quoted['speaker'] is None
    reading = next(u for u in result['utterances'] if '“Yes,” I said.' in u['text'])
    assert reading['cast']['speaker']=='narrator'


def test_source_review_separates_borrowed_words_from_the_first_person_storyteller(tmp_path):
    from audiobook.cast_attribution import identify
    from audiobook.full_cast import Analysis

    source=tmp_path/'signal.txt'
    source.write_text(
        'Mira asked, “Are you ready?”\n\nJon asked, “Are you ready?”\n\n'
        'The clock ticked twice on the landing.\n\n'
        '“I trained in York,” she read aloud from Jon’s letter.\n\n'
        '“On my signal,” I said.\n\nI gave them the order.\n\n“Follow me.”',encoding='utf-8')
    analysis=Analysis(inspect_source(source),{},shared_speech=True)
    passages=cast_analysis.Passages(analysis)
    reading,dialogue=list(cast_analysis.targets(analysis))
    role=next(key for key,value in analysis.roles.items() if value['label']=='Mira')
    calls=[]

    class Model:
        def decide(self,messages,schema,limit):
            payload=json.loads(messages[1]['content'])
            assert payload['requested']==['q1']
            performed=bool(payload.get('performed'))
            calls.append(performed)
            assert ('Use viewpoint when that person speaks' in messages[0]['content'])!=performed
            reply=(next(slot for slot,row in payload['roles'].items() if row['name']=='Mira')
                   if performed else 'viewpoint')
            return {'q1':{'speaker':reply,'witness':'none'}},{}

    result,audit=identify(Model(),passages,[(reading,role),(dialogue,None)],16384)
    assert calls==[True,False]
    assert result[reading['id']]['reviewed_speaker']==role
    assert result[dialogue['id']]['reviewed_speaker']=='narrator'
    assert [row['targets'] for row in audit]==[[reading['id']],[dialogue['id']]]


def test_dossier_refutes_a_rivals_claim_reuses_the_saved_extraction_and_cites_the_source(
    tmp_path,local_model,monkeypatch,
):
    source = tmp_path/'lantern.md'
    source.write_text(
        '# Winter\n\nMira hurt her jaw that winter and stumbled over her words.\n\n'
        '“Mira has always stammered,” Jon said, though Mira had never stammered before the injury.\n\n'
        '“I can still keep the light on,” Mira said.\n\n'
        '# Summer\n\nBy summer Mira’s jaw had healed and her speech was steady again.\n\n'
        '“All is well,” Mira said.\n',encoding='utf-8')
    doc = inspect_source(source)
    store = Store(tmp_path/'state')
    original = local_text.LocalTextRuntime.decide
    calls = []

    def deliberate(self,messages,schema,limit):
        payload = json.loads(messages[1]['content'])
        calls.append(payload)
        if 'permitted_facets' in payload:
            if payload['character']!='Mira':
                return {'claims':[]},{}
            found = []
            for slot,row in payload['evidence'].items():
                text = row['text']
                if 'jaw had healed' in text:
                    found.append({'facet':payload['permitted_facets'][0],'basis':'narrator_assertion',
                                  'stance':'asserted','scope':'narrative_phase','support':[slot],
                                  'related':'none','statement':'By summer Mira’s speech had recovered.'})
                if 'has always stammered' in text:
                    found.append({'facet':payload['permitted_facets'][0],'basis':'narrator_assertion',
                                  'stance':'asserted','scope':'recurring_habit','support':[slot],
                                  'related':'none','statement':'Mira has always stammered.'})
                if 'I can still keep the light on' in text:
                    found.append({'facet':payload['permitted_facets'][0],'basis':'inference',
                                  'stance':'asserted','scope':'event','support':[slot],
                                  'related':'none','statement':'Mira knew how the lantern was made.'})
            return {'claims':found},{}
        if 'claims' in payload:
            judgments = {}
            for slot,claim in payload['claims'].items():
                evidence = payload['evidence'][claim['references'][0]]
                judgments[slot] = {
                    'verdict':'contradicted' if 'always' in claim['statement'] else 'supported',
                    'scope':'narrative_phase','witnesses':[next(iter(evidence['lines']))]}
            return judgments,{}
        if 'state' in payload:
            return dict.fromkeys(payload['questions'],'supported'),{}
        if 'scene_actor' in payload:
            return {slot:{'witness':'w1','extent':'scene','action':'none',**(
                        {'delivery':{'initiation':'clear'}}
                        if 'delivery' in schema['properties'][slot]['properties']
                        else {'changes':[],'clears':['initiation']})}
                    for slot in payload['observations']},{}
        if 'accepted_claims' in payload:
            return {'sections':[{'topic':'contradictions_and_change','text':'By summer her speech has recovered.',
                                 'claims':[next(iter(payload['accepted_claims']))]}]},{}
        if 'durable_facts' in payload:
            assert not payload['durable_facts'] and not payload['portrayal']
            assert payload['pronunciation_fixed']
            return ({field:values[0] for field,values in cast_actor.OPTIONS.items()} | {
                'texture':'clean and direct','gesture':'weight the landing'}),{}
        return original(self,messages,schema,limit)

    def interrupt(stage):
        if stage=='after_cast_claims':
            raise InterruptedError

    monkeypatch.setattr(local_text.LocalTextRuntime,'decide',deliberate)
    checkpoint = tmp_path/'analysis.json'
    with monkeypatch.context() as controls:
        controls.setattr(cast_analysis,'fault',interrupt)
        with pytest.raises(InterruptedError):
            cast_analysis.enhanced_policy(store,doc,{'full_cast':{}},checkpoint)
    first = calls[-1]
    assert 'permitted_facets' in first
    with monkeypatch.context() as controls:
        def stop_after_actor(stage):
            if stage=='after_cast_actor':
                raise InterruptedError

        controls.setattr(cast_analysis,'fault',stop_after_actor)
        with pytest.raises(InterruptedError):
            cast_analysis.enhanced_policy(store,doc,{'full_cast':{}},checkpoint)
    cast_calls = [row for row in calls if 'durable_facts' in row]
    assert len(cast_calls)==1
    config = cast_analysis.enhanced_policy(store,doc,{'full_cast':{}},checkpoint)
    assert calls.count(first)==1
    assert [row for row in calls if 'durable_facts' in row]==cast_calls
    result = plan(doc,config)
    identity = next(row['id'] for row in result['full_cast']['roles'] if row['label']=='Mira')
    diary = result['full_cast']['dossiers'][identity]['biography']
    assert diary['sections'] and diary['review']['supported']
    assert {row['statement'] for row in diary['claims']}=={'By summer Mira’s speech had recovered.'}
    assert all(claim['scope']=='narrative_phase' for claim in diary['claims'])
    assert any(row.get('reason')=='contradicted' for row in diary['unresolved'])
    assert diary['review']['ambiguous']
    proposal = result['full_cast']['dossiers'][identity]['actor_proposal']
    assert proposal['status']=='proposed'
    assert 'has recovered' not in proposal['reference_direction']
    assert any(row['statement']=='By summer Mira’s speech had recovered.' for row in proposal['scene_evidence'])
    sources = {block.id:block.source for block in doc.blocks}
    for proof in diary['evidence']:
        anchor = proof['source']
        assert sources[anchor['block']][anchor['start']:anchor['end']]==anchor['text']
    witnesses = [span for claim in diary['claims'] for span in claim['witnesses']]
    assert witnesses
    for span in witnesses:
        assert sources[span['block']][span['start']:span['end']]==span['text']
    code = plan(doc,{'full_cast':{}})
    assert ' '.join(row['text'] for row in code['utterances'])==' '.join(row['text'] for row in result['utterances'])
    assert len([row for row in calls if 'scene_actor' in row])==1
    assert config==cast_analysis.enhanced_policy(store,doc,{'full_cast':{}},checkpoint)
    saved = loadjson(checkpoint)
    saved['receipt']['scenes']['revision'] = 4
    saved['sha256'] = key(saved['receipt'])
    writejson(checkpoint,saved)
    assert config==cast_analysis.enhanced_policy(store,doc,{'full_cast':{}},checkpoint)
    assert loadjson(checkpoint)['sha256']==config['full_cast']['analysis']['sha256']
    assert local_model.count('started')==local_model.count('closed')==3


def test_pause_during_analysis_keeps_saved_intake(source,tmp_path,monkeypatch):
    store = Store(tmp_path/'state')

    def analyze(*args):
        with store.lock():
            job, = store.jobs()
            job.update(status='paused',error={'code':'user_paused','message':'Paused by request.'})
            store.save(job)
        return args[2]

    monkeypatch.setattr(cast_analysis,'prepare',analyze)
    result = jobs.create(store,source,'cast:nigel-thornberry',{'full_cast':{}},cast_analysis=True)
    assert result['status']=='paused'
    job = store.get(result['job'])
    assert job['intake']['state']=='pending' and job['plan']['utterances']==[]
    monkeypatch.setattr(cast_analysis,'prepare',lambda *args:args[2])
    assert jobs.finish_intake(store,job['id'])['status']=='queued'


def test_portrayal_retrieval_prefers_change_and_stakes_over_an_isolated_keyword():
    from audiobook.cast_evidence import PORTRAYAL_SIGNALS, retrieve

    text = (
        'Mara greeted the porter.',
        'Mara heard a story about family.',
        'Mara had always been afraid of losing her pupils. For the first time she recognized '
        'that she had to trust them to lead.',
        'Mara wondered about a new house.',
        'Mara went to sleep.',
    )
    rows = [({'source':{'text':line},'chapter':str(i),'scene':i},2) for i,line in enumerate(text)]
    [chosen] = retrieve(rows,r'family',1,signals=PORTRAYAL_SIGNALS['turning_points'])
    assert chosen['source']['text']==text[2]


def test_characterization_retrieval_adds_contrasting_role_evidence_without_rewriting_saved_packets(tmp_path):
    from audiobook.cast_evidence import ROLE_EVIDENCE_REVISION, packets
    from audiobook.full_cast import Analysis

    mask = 'Rowan tried to sound casual, but his hand would not stop shaking.'
    pressure = 'Rowan flinched when Nessa turned back and called his bluff.'
    other = 'Nessa usually kept her composure.'
    source = tmp_path/'river.md'
    source.write_text('\n\n'.join([
        '“The boats are ready,” said Rowan.',
        '“I have the keys,” said Nessa.',
        '“I will bring the lantern,” said Rowan.',
        mask,
        '“The current is slow,” said Rowan.',
        other,
        '“We have enough rope,” said Rowan.',
        pressure,
        '“The ferry can wait,” said Rowan.',
    ]),encoding='utf-8')
    graph = Analysis(inspect_source(source),{})
    role = next(role for role,row in graph.roles.items() if row['label']=='Rowan')

    def groups(revision):
        return {row['group']:row for row in packets(graph,4096,role_evidence_revision=revision)
                if row['role']==role}

    current = groups(ROLE_EVIDENCE_REVISION)
    character = current.pop('characterization')
    selected = {row['source']['text'].strip() for row in character['evidence']}
    assert {mask,pressure}<=selected
    assert other not in selected
    assert {group:row['id'] for group,row in current.items()}=={
        group:row['id'] for group,row in groups(15).items()}


def test_semantic_portrayal_requires_a_target_anchor_in_the_retrieved_passage():
    from audiobook.cast_claims import REVISION, accepted

    description = 'The creature had pointed teeth and yellow eyes.'
    text = f'Rowan had pointed teeth. {description}'
    card = {'id':'candidate','source':{'text':text},'chapter':'river','scene':3,'speech':[],
            'mentions':[{'role':'rowan','start':0,'end':5}],
            'retrieval':{'channel':'semantic','character_link':'candidate'}}
    reference = {'id':'separate','source':{'text':'Rowan waited.'},'chapter':'river','scene':2,'speech':[],
                 'mentions':[{'role':'rowan','start':0,'end':5}]}
    claim = {'role':'rowan','scope':'unclear','facet':'embodiment','statement':'Rowan had pointed teeth.',
             'basis':'narrator_assertion','stance':'asserted','related_role':None,
             'support':['candidate','separate']}
    identifier = key(claim)[:24]
    misleading = {'evidence':'candidate','start':text.index(description),'end':len(text)}
    elsewhere = {'evidence':'separate','start':0,'end':len(reference['source']['text'])}
    owned = {'evidence':'candidate','start':0,'end':text.index(description)-1}
    packet = {'id':'portrayal','role':'rowan','labels':{'rowan':'Rowan'},
              'evidence':[card,reference],'named_subject_witnesses':True,'check_portrayal_owner':True}
    window = {'evidence':['candidate','separate'],'claims':[{**claim,'id':identifier}],
              'verdicts':{identifier:'supported'},'witnesses':{identifier:[misleading,elsewhere]}}
    ledger = {'revision':REVISION,'packets':{'portrayal':{'windows':{'first':window}}}}
    dossier = accepted([packet],ledger)['rowan']
    assert dossier['claims']=={}
    assert dossier['unresolved'][0]['reason']=='ambiguous'
    window['witnesses'][identifier] = [owned]
    assert accepted([packet],ledger)['rowan']['claims'][identifier]['witnesses']==[owned]


def test_pronoun_led_reflection_must_cite_both_named_source_anchors():
    from audiobook.cast_claims import proof_scope
    from audiobook.cast_evidence import narrative_subjects, reflection_context

    def card(identifier, text, *, mark=None, scene=4):
        names = [] if mark is None else [
            {'role':mark.lower(),'start':text.index(mark),'end':text.index(mark)+len(mark)}]
        return {'id':identifier,'source':{'block':identifier,'text':text},'chapter':'first',
                'scene':scene,'mentions':names,'speech':[]}

    before = card('a','Mara waited by the river.',mark='Mara')
    thought = card('b','She knew for the first time how much she would miss her students.')
    after = card('c','Before today, Mara had refused to imagine leaving them.',mark='Mara')
    order = {'a':0,'b':1,'c':2}
    links = reflection_context([before,thought,after],order)
    _, linked = links['mara'][0]
    assert linked['narrative_link']=={'role':'mara','anchors':['a','c']}
    evidence = {row['id']:row for row in (before,linked,after)}
    claim = {'role':'mara','statement':'Mara realizes she will miss her students.','stance':'asserted'}
    witnesses = [{'evidence':row['id'],'start':0,'end':len(row['source']['text'])}
                 for row in (before,linked,after)]
    assert proof_scope(claim,witnesses,evidence,{'mara':'Mara'}) == (True,witnesses)
    assert not proof_scope(claim,witnesses[:2],evidence,{'mara':'Mara'})[0]
    assert not reflection_context([before,thought,card('c','Leda closed the door.',mark='Leda')],order)
    assert not reflection_context([before,thought,{**after,'scene':5}],order)
    assert not narrative_subjects(card('d','And Leda, once.',mark='Leda'))


@pytest.mark.parametrize(('repair_enabled','added_witness','expected_calls','expected_verdict'), [
    (True, 'target paragraph', 2, 'supported'),
    (True, 'separate paragraph', 2, 'ambiguous'),
    (True, 'none', 2, 'ambiguous'),
    (False, 'target paragraph', 1, 'ambiguous'),
])
def test_subject_scope_retry_requires_the_new_name_and_original_action_in_one_paragraph(
    repair_enabled, added_witness, expected_calls, expected_verdict,
):
    from audiobook.cast_claims import review

    labels = {'mara': 'Mara', 'rowan': 'Rowan'}

    def passage(identifier, text):
        mentions = [{'role': role, 'start': text.index(name), 'end': text.index(name)+len(name)}
                    for role,name in labels.items() if name in text]
        return {'id': identifier, 'source': {'text': text}, 'mentions': mentions,
                'speech': [], 'chapter': 'opening', 'scene': 1}

    body = ('As he crossed the yard, he met Mara. Since Rowan had joined the crew, she joined too. '
            'She wanted a steady job, she said.')
    evidence = [passage('body',body), passage('different','Mara owned a red scarf.')]
    packet = {'role':'mara', 'labels':labels, 'claim_scope':True, 'named_subject_witnesses':True,
              'repair_subject_witnesses':repair_enabled}
    claim = {'id':'claim', 'role':'mara', 'facet':'wants_and_costs', 'scope':'event',
             'basis':'narrator_assertion', 'stance':'inferred', 'related_role':None,
             'statement':'Mara joined the crew to find a steady job.', 'support':['body','different']}
    calls = []

    class Model:
        def decide(self, messages, schema, limit):
            data = json.loads(messages[1]['content'])
            calls.append(messages[0]['content'])
            lines = {text.strip(): identifier for evidence in data['evidence'].values()
                     for identifier,text in evidence['lines'].items()}
            chosen = [lines['Since Rowan had joined the crew, she joined too.'],
                      lines['She wanted a steady job, she said.']]
            if len(calls)==2 and added_witness != 'none':
                asserted = data['claims']['c1']
                assert asserted['original_witness_choices'] == chosen
                assert asserted['subject_witness_choices'] == [lines['As he crossed the yard, he met Mara.']]
                name = ('As he crossed the yard, he met Mara.' if added_witness == 'target paragraph'
                        else 'Mara owned a red scarf.')
                chosen.append(lines[name])
            return {'c1': {'verdict':'supported', 'scope':'event', 'witnesses':chosen}},{}

    result,_,witnesses,observed = review(Model,packet,evidence,[claim])
    assert result == {'claim':expected_verdict}
    assert len(calls) == expected_calls
    if expected_calls == 2:
        assert 'same paragraph' in calls[1]
        assert observed['subject_scope_retry']['attempted'] == ['claim']
    if expected_verdict == 'supported':
        proof = witnesses['claim']
        assert any(row['start']==0 and row['evidence']=='body' for row in proof)
        assert all(row['evidence']=='body' for row in proof)


@pytest.mark.parametrize('case',['inherit','separate_review','changed_source','new_sentence'])
def test_saved_speaker_can_continue_through_one_shared_printed_tag(case):
    from audiobook.core import Block, Document, digest, key
    from audiobook.full_cast import Analysis
    from audiobook.dialogue_identity import for_rules
    from audiobook.planner import RULES

    pickup = 'The' if case=='new_sentence' else 'the'
    source = f'He looked over at Gavin. "No," he said, "{pickup} lock was already broken!”'
    doc = Document('Lock','text','shared-report-replay',[
        Block('opening','“Call the police,” said Gavin.',{}),
        Block('exchange',source,{}),
        Block('after','“Are you sure?” asked Ron.',{}),
    ])
    analysis = Analysis(doc,{},shared_speech=True,identity_revision=for_rules(RULES),source_voice_fit=17)
    opening,end = [row for row in cast_analysis.targets(analysis) if row['parts'][0]['block']=='exchange']
    speaker = next(role['id'] for role in analysis.roles.values() if role['label']=='Ron')
    decisions = {opening['id']:{'parts':opening['proof'],'request_sha256':'opening','speaker':speaker,
        'attribution_review':{'proposed_speaker':speaker,'reviewed_speaker':speaker,'verdict':'tentative'}}}
    if case=='separate_review':
        decisions[end['id']] = {'parts':end['proof'],'request_sha256':'opening','speaker':None,
            'attribution_review':{'proposed_speaker':None,'reviewed_speaker':None,'verdict':'unclear'}}
    fingerprint = digest(('changed' if case=='changed_source' else source).encode())
    receipt = {'revision':cast_analysis.REVISION,'source_sha256':doc.source_sha256,'profile':None,
               'identity':{},'decisions':decisions,'oversized':[],
               'runs':[{'request_sha256':'opening','targets':list(decisions),'source':[
                   {'block':'exchange','start':0,'end':len(source),'visible_sha256':fingerprint}]}]}
    policy = {'full_cast':{'analysis':{**receipt,'sha256':key(receipt)}}}
    result = plan(doc,policy)
    prior = plan(doc,policy,rule_revision='faithful-219')
    quoted = [row for row in result['full_cast']['quotation_fragments'] if row['id'] in (opening['id'],end['id'])]
    assert [row['speaker'] for row in prior['full_cast']['quotation_fragments'] if row['id']==end['id']]==[None]
    assert quoted[0]['speaker']==speaker
    if case=='inherit':
        assert quoted[1]['speaker']==speaker and quoted[0]['turn']==quoted[1]['turn']
        assert result['full_cast']['analysis']['inherited_continuations']=={end['id']:opening['id']}
        assert actor_rows(result,'he said,')==['Narrator']
        assert actor_rows(result,'"the lock was already broken!”')==['Ron']
    else:
        assert quoted[1]['speaker'] is None
        assert 'inherited_continuations' not in result['full_cast']['analysis']


def test_an_example_does_not_inherit_the_named_characters_motive():
    from audiobook.cast_claims import REVISION, accepted, review
    from audiobook.core import key

    text = 'Mara wanted to become as good a sailor as Rowan.'
    names = {'mara':'Mara','rowan':'Rowan'}
    row = {'id':'choice','source':{'text':text},'speech':[],'chapter':'Open water','scene':1,
           'mentions':[{'role':role,'start':text.index(label),'end':text.index(label)+len(label)}
                       for role,label in names.items()]}
    fields = {'facet':'wants_and_costs','scope':'event','basis':'narrator_assertion','stance':'asserted',
              'related_role':None,'statement':text,'support':['choice']}
    wrong = {**fields,'role':'rowan'}
    wrong['id'] = key(wrong)[:24]
    packet = {'id':'sailing','role':'rowan','labels':names,'evidence':[row],'check_motive_owner':True}
    verdict,*_ = review(lambda: pytest.fail('This names a different motive owner.'),packet,[row],[wrong])
    assert verdict == {wrong['id']:'unsupported'}

    right = {**fields,'role':'mara'}
    right['id'] = key(right)[:24]
    proof = {'evidence':'choice','start':0,'end':len(text)}
    for claim,expected in ((right,True),(wrong,False)):
        staged = {'claims':[claim],'verdicts':{claim['id']:'supported'},'witnesses':{claim['id']:[proof]}}
        ledger = {'revision':REVISION,'packets':{'sailing':{'windows':{'scope':staged}}}}
        incoming = {**packet,'role':claim['role']}
        assert bool(accepted([incoming],ledger)[claim['role']]['claims']) is expected


@pytest.mark.parametrize(('statement','source_lines','expected'),[
    ('Cal refused to join the crew he meant to rule like a court.',(0,2),'ambiguous'),
    ('Cal refused to join the crew he meant to rule like a court.',(0,1,2),'ambiguous'),
    ('Cal refused to join the crew.',(2,),'supported'),
    ('Cal refused to join the crew Bram meant to rule like a court.',(0,1,2),'supported'),
    ('Cal refused to join the crew and planned to reopen the old harbor.',(2,),'ambiguous'),
    ('Cal refused to join the crew and planned to reopen the old harbor.',(2,3),'supported'),
])
def test_composite_motive_requires_witnesses_for_both_intentions(statement,source_lines,expected):
    from audiobook.cast_claims import REVISION, accepted, review
    from audiobook.core import key

    text = ('Cal understood how Bram worked. Bram meant to rule the crew like a court. '
            'Cal refused to join the crew. Cal planned to reopen the old harbor.')
    names = {'cal':'Cal','bram':'Bram'}
    row = {'id':'crew','source':{'text':text},'speech':[],'chapter':'Open water','scene':1,
           'mentions':[{'role':role,'start':match.start(),'end':match.end()}
                       for role,name in names.items() for match in re.finditer(name,text)]}
    packet = {'id':'motives','role':'cal','labels':names,'evidence':[row],'claim_scope':True,
              'check_motive_owner':True}
    fields = {'facet':'wants_and_costs','scope':'event','basis':'narrator_assertion','stance':'asserted',
              'role':'cal','related_role':'bram','statement':statement,'support':['crew']}
    claim = {**fields,'id':key(fields)[:24]}
    identifier = claim['id']

    class Reviewer:
        def decide(self,messages,schema,limit):
            state = json.loads(messages[1]['content'])
            lines = list(state['evidence']['e1']['lines'])
            return {'c1':{'verdict':'supported','scope':'event',
                          'witnesses':[lines[index] for index in source_lines]}},{}

    verdicts,scopes,proof,_ = review(Reviewer,packet,[row],[claim])
    assert verdicts[identifier] == expected
    window = {'claims':[claim],'evidence':['crew'],'verdicts':{identifier:'supported'},
              'validity':scopes,'witnesses':proof}
    ledger = {'revision':REVISION,'packets':{'motives':{'windows':{'one':window}}}}
    dossier = accepted([packet],ledger)['cal']
    assert bool(dossier['claims']) is (expected=='supported')


@pytest.mark.parametrize(('role','statement','scope','source_lines','expected'),[
    ('leda','Leda was a lonely, frightened orphan.','identity',(0,1,2,3),False),
    ('mara','Mara was a lonely, frightened orphan.','identity',(0,1,2,3),True),
    ('leda','Leda was an expert navigator.','identity',(0,1,2,3),True),
    ('leda','Leda was a lonely, frightened orphan.','identity',(0,1,2,3,4),True),
    ('leda','Mara shouted once.','event',(0,),False),
    ('leda','Mara offered help.','event',(5,),True),
])
def test_exact_narrated_predicate_stays_with_its_subject(role,statement,scope,source_lines,expected):
    from audiobook.cast_claims import REVISION, accepted, review
    from audiobook.core import key

    text = ('Mara shouted once. This was before she joined the crew, back when she was a lonely, '
            'frightened orphan. Then Leda heard her crying. Leda was an expert navigator. '
            'Leda was herself a lonely, frightened orphan. Mara offered Leda help.')
    labels = {'mara':'Mara','leda':'Leda'}
    row = {'id':'opening','source':{'text':text},'speech':[],'chapter':'Open water','scene':1,
           'mentions':[{'role':actor,'start':match.start(),'end':match.end()}
                       for actor,name in labels.items() for match in re.finditer(name,text)]}
    packet = {'id':'portrait','role':role,'labels':labels,'evidence':[row],'check_narrated_subject':True}
    fields = {'facet':'narrative_change','scope':scope,'basis':'narrator_assertion','stance':'asserted',
              'role':role,'related_role':None,'statement':statement,'support':[row['id']]}
    claim = {**fields,'id':key(fields)[:24]}
    identifier = claim['id']

    class Reviewer:
        def decide(self,messages,schema,limit):
            assert 'a bystander or comparison' in messages[0]['content']
            state = json.loads(messages[1]['content'])
            lines = list(next(iter(state['evidence'].values()))['lines'])
            return {'c1':{'verdict':'supported','scope':scope,'witnesses':[lines[i] for i in source_lines]}},{}

    verdicts,scopes,proof,_ = review(Reviewer,packet,[row],[claim])
    assert (verdicts[identifier]=='supported') is expected
    # Even a saved model verdict from before the rule must agree with the exact source witness.
    window = {'claims':[claim],'evidence':[row['id']],'verdicts':{identifier:'supported'},
              'validity':scopes,'witnesses':proof}
    ledger = {'revision':REVISION,'packets':{packet['id']:{'windows':{'one':window}}}}
    assert bool(accepted([packet],ledger)[role]['claims']) is expected


@pytest.mark.parametrize(('text','statement','expected'),[
    ('“I am old enough!” said Mira. Jon watched from the gate.','Mira replies to Jon.','ambiguous'),
    ('“I told Pat about Jon!” said Mira.','Mira tells Jon about Pat.','ambiguous'),
    ('“I told Jon about Pat!” said Mira.','Mira tells Jon about Pat.','supported'),
    ('“I am old enough, Jon!” said Mira.','Mira replies to Jon.','supported'),
    ('“I am old enough!” said Mira to Jon.','Mira replies to Jon.','supported'),
    ('“I am old enough!” she shouted to Jon.','Mira shouts at Jon.','supported'),
    ('“Jon is wrong,” said Mira.','Mira says Jon is wrong.','supported'),
])
def test_character_claim_requires_a_witness_to_the_named_addressee(text,statement,expected):
    from audiobook.cast_claims import REVISION, accepted, review

    labels = {'mira':'Mira','jon':'Jon','pat':'Pat'}
    row = {'id':'talk','source':{'text':text},'chapter':'The gate','scene':1,
           'speech':[{'speaker':'mira','basis':'explicit_reporting_clause',
                      'start':0,'end':text.index('”')+1}],
           'mentions':[{'role':role,'start':match.start(),'end':match.end()}
                       for role,name in labels.items() for match in re.finditer(name,text)]}
    packet = {'id':'portrait','role':'mira','labels':labels,'evidence':[row],
              'check_dialogue_addressee':True,'named_subject_witnesses':True}
    fields = {'facet':'speech_behavior','scope':'event','basis':'self_report','stance':'asserted',
              'role':'mira','related_role':'jon','statement':statement,'support':[row['id']]}
    claim = {**fields,'id':key(fields)[:24]}
    identifier = claim['id']

    class Reviewer:
        def decide(self,messages,schema,limit):
            assert 'identify the listener' in messages[0]['content']
            payload = json.loads(messages[1]['content'])
            witnesses = list(payload['evidence']['e1']['lines'])
            return {'c1':{'verdict':'supported','scope':'event','witnesses':witnesses}},{}

    verdicts,scopes,proof,_ = review(Reviewer,packet,[row],[claim])
    assert verdicts[identifier]==expected
    saved = {'claims':[claim],'evidence':[row['id']],'verdicts':{identifier:'supported'},
             'validity':scopes,'witnesses':proof}
    ledger = {'revision':REVISION,'packets':{packet['id']:{'windows':{'one':saved}}}}
    assert bool(accepted([packet],ledger)['mira']['claims']) is (expected=='supported')


def test_saved_pronoun_bridge_keeps_its_named_participant():
    from audiobook.boundaries import sentence_spans
    from audiobook.cast_claims import (
        REVISION, accepted, pronoun_bridge_needed, proof_scope, witness_spans,
    )

    text = 'He watched the river. He found Elin by the water. She wanted to come along.'
    role = 'elin'
    offset = text.index('Elin')
    row = {'id':'river','source':{'text':text},'speech':[],'chapter':'Open water','scene':1,
           'mentions':[{'role':role,'start':offset,'end':offset+len('Elin')}]}
    evidence = {row['id']:row}
    labels = {role:'Elin'}
    packet = {'id':'portrait','role':role,'labels':labels,'evidence':[row],'claim_scope':True,
              'keep_pronoun_bridges':True}
    fields = {'facet':'wants_and_costs','scope':'event','basis':'narrator_assertion','stance':'asserted',
              'role':role,'related_role':None,'statement':'Elin wanted to come along.','support':[row['id']]}
    claim = {**fields,'id':key(fields)[:24]}
    source_lines = [{'evidence':row['id'],'start':start,'end':end} for start,end in witness_spans(row)]
    prior = list(sentence_spans(text))[1]
    bridge = {'evidence':row['id'],'start':prior['start'],'end':prior['end']}
    assert pronoun_bridge_needed(row,role,labels)
    assert proof_scope(claim,source_lines[-1:],evidence,labels,keep_pronoun_bridges=True)==(
        True,[source_lines[-1],bridge])
    window = {'claims':[claim],'evidence':[row['id']],'verdicts':{claim['id']:'supported'},
              'witnesses':{claim['id']:[source_lines[-1],bridge]}}
    ledger = {'revision':REVISION,'packets':{packet['id']:{'windows':{'one':window}}}}
    assert accepted([packet],ledger)[role]['claims'][claim['id']]['witnesses']==[source_lines[-1],bridge]
    assert not accepted([{**packet,'keep_pronoun_bridges':False}],ledger)[role]['claims']
    window['witnesses'][claim['id']].append(source_lines[0])
    assert not accepted([packet],ledger)[role]['claims']


@pytest.mark.parametrize(('middle','break_before','expected'),[
    ('She was glad to see him—she wanted to show him the sail.',' ',True),
    ('She was glad to see him—he wanted to show her the sail.',' ',False),
    ('She was glad to see Mira.',' ',False),
    ('She was glad to see him.','\n\n',False),
])
def test_portrait_keeps_an_unbroken_narrated_subject_through_one_intervening_sentence(
    middle,break_before,expected,
):
    from audiobook.cast_claims import REVISION, accepted, narrated_followthrough_needed, proof_scope

    trait = 'She was still bold, but now she could handle the boat alone.'
    text = 'He watched the river. He met Elin by the harbor. '+middle+break_before+trait
    role = 'elin'
    labels = {role:'Elin','mira':'Mira'}
    row = {'id':'harbor','source':{'text':text},'speech':[],'chapter':'Open water','scene':1,
           'mentions':[{'role':actor,'start':match.start(),'end':match.end()}
                       for actor,name in labels.items() for match in re.finditer(name,text)]}
    evidence = {row['id']:row}
    packet = {'id':'portrait','role':role,'labels':labels,'evidence':[row],'claim_scope':True,
              'keep_pronoun_bridges':True,'follow_narrated_subject':True}
    fields = {'facet':'narrative_change','scope':'narrative_phase','basis':'narrator_assertion',
              'stance':'asserted','role':role,'related_role':None,
              'statement':'Elin is still bold here.','support':[row['id']]}
    claim = {**fields,'id':key(fields)[:24]}
    proof = [{'evidence':row['id'],'start':text.index(trait),'end':len(text)}]
    assert narrated_followthrough_needed(row,role,labels) is expected
    assert not proof_scope(claim,proof,evidence,labels,keep_pronoun_bridges=True)[0]
    supported,expanded = proof_scope(
        claim,proof,evidence,labels,keep_pronoun_bridges=True,follow_subject=True)
    assert supported is expected
    if expected:
        assert len(expanded)==3
    window = {'claims':[claim],'evidence':[row['id']],'verdicts':{claim['id']:'supported'},
              'witnesses':{claim['id']:expanded}}
    ledger = {'revision':REVISION,'packets':{packet['id']:{'windows':{'one':window}}}}
    assert bool(accepted([packet],ledger)[role]['claims']) is expected


@pytest.mark.parametrize(('opening','middle','gap','expected'),[
    ('Mara was a structural engineer.', 'She thought every guess needed evidence.', ' ', True),
    ('Mara was a structural engineer.', 'She believed any answer needed evidence.', ' ', True),
    ('Mara was a structural engineer.', 'She had managed repair crews for ten years.', ' ', True),
    ('Eli introduced Mara.', 'She thought every guess needed evidence.', ' ', False),
    ('Mara was a structural engineer.', 'She thought Eli needed evidence.', ' ', False),
    ('Mara was a structural engineer.', 'She thought that he had seen the water.', ' ', False),
    ('Mara was a structural engineer.', 'She thought that the guard looked worried.', ' ', False),
    ('Mara was a structural engineer.', 'She believed that a carpenter heard the alarm.', ' ', False),
    ('Mara was a structural engineer.', 'She had led a surveyor to the door.', ' ', False),
    ('Mara was a structural engineer.', 'She thought every guess needed evidence.', '\n\n', False),
])
def test_portrayal_review_preserves_an_exact_named_narrator_chain(opening,middle,gap,expected):
    from audiobook.cast_claims import narrated_followthrough_needed, review

    trait='She trusted Eli because he listened when she disagreed.'
    text=opening+' '+middle+gap+trait
    labels={'mara':'Mara','eli':'Eli'}
    row={'id':'walkway','source':{'text':text},'speech':[],'chapter':'The walkway','scene':1,
         'mentions':[{'role':actor,'start':match.start(),'end':match.end()}
                     for actor,name in labels.items() for match in re.finditer(name,text)]}
    claim={'id':'trust','facet':'relationships','scope':'recurring_habit','basis':'narrator_assertion',
           'stance':'asserted','role':'mara','related_role':'eli','support':[row['id']],
           'statement':'Mara trusted Eli because he listened when she disagreed.'}
    packet={'role':'mara','labels':labels,'claim_scope':True,'follow_narrated_description':True}
    assert narrated_followthrough_needed(row,'mara',labels,description=True) is expected
    assert not narrated_followthrough_needed(row,'eli',labels,description=True)

    class Model:
        def __init__(self):
            self.shown=False

        def decide(self,messages,schema,budget):
            data=json.loads(messages[-1]['content'])
            lines=data['evidence']['e1']['lines']
            witness=[label for label,line in lines.items() if line==trait]
            self.shown=bool(witness)
            if witness and expected:
                cited=data['evidence']['e1']['continuing_narration'][witness[0]]
                assert cited['subject']=='Mara'
                assert [lines[label] for label in cited['earlier_lines']]==[opening,middle]
            return {'c1':{'verdict':'supported' if witness else 'unsupported',
                          'scope':'recurring_habit','witnesses':witness}},{}

    saved,current=Model(),Model()
    review(lambda:saved,{**packet,'follow_narrated_description':False},[row],[claim])
    verdicts,_,proof,_=review(lambda:current,packet,[row],[claim])
    if expected:
        assert not saved.shown and current.shown and verdicts['trust']=='supported'
        assert [text[span['start']:span['end']].strip() for span in proof['trust']]==[trait,opening,middle]
    else:
        assert saved.shown==current.shown and verdicts['trust']!='supported'


@pytest.mark.parametrize(('source','claim_text','speaker','scope','is_motive'),[
    ('Inez always wanted apprentices to feel safe asking questions.',None,None,'identity',True),
    ('Inez had long hoped to mend the rift.',None,None,'recurring_habit',True),
    ('Inez wanted a lamp tonight.',None,None,'identity',False),
    ('Inez always wanted a lamp tonight.',None,None,'temporary_state',False),
    ('Inez had always wanted to leave, but now she wanted to stay.',None,None,'identity',False),
    ('Inez always wanted apprentices to feel safe asking questions.',None,'cam','identity',False),
    ('Cam always wanted Inez to come home.',None,None,'identity',False),
    ('Inez always wanted apprentices to feel safe asking questions.',
     'Inez wanted her apprentices to be brave in public.',None,'identity',False),
])
def test_a_verified_printed_motive_reaches_portrayal_without_changing_its_scope(
    source,claim_text,speaker,scope,is_motive,
):
    from audiobook import cast_claims, cast_persona

    role = 'inez'
    starts = {who:source.index(name) for who,name in (('inez','Inez'),('cam','Cam')) if name in source}
    evidence = {'id':'workshop','source':{'block':'workshop','start':0,'text':source+' The workshop stayed open.'},
                'chapter':'workshop','scene':1,
                'speech':[{'start':0,'end':len(source),'basis':'explicit_reporting_clause','speaker':speaker}]
                if speaker else [],
                'mentions':[{'role':who,'start':start,'end':start+(4 if who=='inez' else 3)}
                            for who,start in starts.items()]}
    packet = {'id':'p','role':role,'labels':{'inez':'Inez','cam':'Cam'},'evidence':[evidence]}
    fields = {'role':role,'statement':claim_text or source,'scope':scope,'stance':'asserted',
              'basis':'narrator_assertion','facet':'social_formation','support':['workshop'],'related_role':None}
    identifier = key(fields)[:24]
    proof = [{'evidence':'workshop','start':0,'end':len(source)}]
    ledger = {'revision':cast_claims.REVISION,'personas':{},'packets':{'p':{'windows':{'workshop':{
        'claims':[{'id':identifier,**fields}],'verdicts':{identifier:'supported'},
        'validity':{identifier:scope},'witnesses':{identifier:proof}}}}}}
    baseline, = cast_claims.accepted([packet],ledger)[role]['claims'].values()
    result = cast_claims.accepted([{**packet,'printed_motives':True}],ledger)
    typed, = result[role]['claims'].values()
    assert typed['facet']==('wants_and_costs' if is_motive else baseline['facet'])
    assert (typed['statement'],typed['scope'],typed['witnesses'])==(
        baseline['statement'],baseline['scope'],baseline['witnesses'])
    assert ledger['packets']['p']['windows']['workshop']['claims'][0]['facet']=='social_formation'
    biography = dict(cast_persona.biographies(result,ledger))[role]
    actor,_ = cast_actor.project({'id':role,'label':'Inez'},biography,source_voice_fit=24)
    assert bool(actor.get('portrayal_observations')) is is_motive


def test_reused_witness_review_preserves_compound_proof_and_holds_a_wrong_sentence():
    from audiobook import cast_claims

    motive = 'Inez wanted apprentices to feel safe asking questions.'
    action = 'Inez always gave apprentices time to think before answering.'
    history = 'Inez and Cam ran the workshop together for twelve years.'
    practice = 'She never signed a contract until Cam had read it.'
    evidence = [{'id':identifier,'source':{'block':identifier,'start':0,'text':text},
                 'chapter':'shop','scene':1,'speech':[],'mentions':[]}
                for identifier,text in (('training',f'{motive} {action}'),('shop',f'{history} {practice}'))]
    claims = []
    for statement,facet,support in (
        (motive,'wants_and_costs','training'),
        (action,'speech_behavior','training'),
        ("Inez relied on Cam to review contracts throughout their twelve years running the workshop.",
         'relationships','shop'),
        ("Inez waited for Cam, her longtime business partner, to read contracts before signing.",'relationships','shop'),
    ):
        claim = {'role':'inez','related_role':None,'statement':statement,'scope':'recurring_habit',
                 'facet':facet,'basis':'narrator_assertion','stance':'asserted','support':[support]}
        claims.append({**claim,'id':key(claim)[:24]})
    packet = {'id':'p','role':'inez','labels':{'inez':'Inez','cam':'Cam'},'evidence':evidence}

    class Reader:
        def __init__(self):
            self.audits = []

        def decide(self,messages,schema,budget):
            state = json.loads(messages[-1]['content'])
            if 'claims' in state:
                return {f'c{number}':{'verdict':'supported','scope':'recurring_habit','witnesses':spans}
                        for number,spans in enumerate((['l1'],['l1'],['l4','l3'],['l3','l4']),1)},{}
            self.audits.append(state)
            return {'supported':'no' if state['statement']==action else 'yes'},{}

    baseline,checked = Reader(),Reader()
    prior = cast_claims.review(lambda:baseline,packet,evidence,claims)
    guarded = {**packet,'review_exact_witnesses':True}
    verdicts,scopes,witnesses,notes = cast_claims.review(lambda:checked,guarded,evidence,claims)
    suspect = claims[1]['id']
    assert prior[0][suspect]=='supported' and not baseline.audits
    assert verdicts=={**prior[0],suspect:'ambiguous'}
    assert (scopes,witnesses)==prior[1:3]
    assert checked.audits==[{'statement':action,'source':[motive]},
                            *[{'statement':row['statement'],'source':[history,practice]} for row in claims[2:]]]
    assert notes['exact_witness_review'][suspect]['supported']=='no'
    window = {'evidence':[row['id'] for row in evidence],'claims':claims,'verdicts':verdicts,
              'validity':scopes,'witnesses':witnesses}
    ledger = {'revision':cast_claims.REVISION,'packets':{'p':{'windows':{'shop':window}}}}
    accepted = cast_claims.accepted([guarded],ledger)['inez']
    assert {row['statement'] for row in accepted['claims'].values()}=={
        row['statement'] for index,row in enumerate(claims) if index!=1}
    assert accepted['unresolved'][0]['claim']['statement']==action


def test_portrayal_scope_review_preserves_events_and_standing_relationships():
    from audiobook import cast_claims, cast_persona

    subjects = {'inez':'Inez','cam':'Cam'}
    cases = (
        ('count','Inez checked the lamps. Cam waited until she finished.',1),
        ('trust','Inez depended on Cam because he told her the truth.',1),
        ('period','During the winter closure, Inez avoided speaking to Cam.',1),
        ('first','Inez consulted Cam before signing in spring.',1),
        ('second','Inez asked Cam to decide with her again in autumn.',2),
    )
    evidence = [{'id':identifier,'source':{'block':identifier,'start':0,'text':text},
                 'chapter':'workshop','scene':scene,'speech':[],'mentions':[]}
                for identifier,text,scene in cases]
    claims = []
    for name,text,support in (
        ('count',cases[0][1],['count']),('trust',cases[1][1],['trust']),
        ('period',cases[2][1],['period']),('across','Inez consults Cam before deciding.',['first','second']),
    ):
        claim = {'role':'inez','related_role':'cam','statement':text,'scope':'recurring_habit',
                 'facet':'relationships','basis':'narrator_assertion','stance':'asserted','support':support}
        claims.append({**claim,'id':key(claim)[:24]})
    packet = {'id':'p','role':'inez','labels':subjects,'evidence':evidence}

    class Reader:
        def __init__(self):
            self.scope_cases = []

        def decide(self,messages,schema,budget):
            state = json.loads(messages[-1]['content'])
            if 'claims' in state:
                assert all(card['scope']=='recurring_habit' for card in state['claims'].values())
                return {slot:{'verdict':'supported','scope':'recurring_habit',
                              'witnesses':schema['properties'][slot]['properties']['witnesses']['items']['enum']}
                        for slot in state['claims']},{}
            assert set(state)=={'observation','source'}
            index = len(self.scope_cases)
            self.scope_cases.append(state)
            return {'answer':('incident','standing','period')[index]},{}

    baseline = Reader()
    old = cast_claims.review(lambda:baseline,packet,evidence,claims)
    reader = Reader()
    guarded = {**packet,'review_portrayal_scope':True}
    verdicts,scopes,witnesses,notes = cast_claims.review(lambda:reader,guarded,evidence,claims)
    count,trust,period,across = [row['id'] for row in claims]
    assert verdicts==old[0] and witnesses==old[2]
    assert not baseline.scope_cases and len(reader.scope_cases)==3
    assert reader.scope_cases[0]['source']==[['Inez checked the lamps.','Cam waited until she finished.']]
    assert scopes=={count:'event',trust:'recurring_habit',period:'narrative_phase',across:'recurring_habit'}
    assert notes['portrayal_scope_review'][count]['previous_scope']=='recurring_habit'
    ledger = {'revision':cast_claims.REVISION,'personas':{},'packets':{'p':{'windows':{'workshop':{
        'evidence':[row['id'] for row in evidence],'claims':claims,'verdicts':verdicts,
        'validity':scopes,'witnesses':witnesses}}}}}
    results = cast_claims.accepted([guarded],ledger)
    biography = dict(cast_persona.biographies(results,ledger))['inez']
    portrayal,_ = cast_actor.project({'id':'inez','label':'Inez'},biography,source_voice_fit=22)
    assert [card['statement'] for card in portrayal['portrayal_observations']]==[
        cases[1][1],'Inez consults Cam before deciding.']


@pytest.mark.parametrize(('prior','supported'),[
    ("It didn't matter what Neil threw at him.",False),
    ('It did not matter what Neil said to him.',False),
    ('It hardly mattered that Neil took the first blow.',True),
    ('Neil wiped the blood from his face.',True),
])
def test_a_pronoun_after_an_impersonal_clause_can_refer_to_its_recipient(prior,supported):
    from audiobook.cast_claims import REVISION, accepted

    action = 'He held his ground and returned the blow.'
    source = f'{prior} {action}'
    start = source.index('Neil')
    role = 'neil'
    row = {'id':'yard','source':{'text':source},'speech':[],'chapter':'The yard','scene':1,
           'mentions':[{'role':role,'start':start,'end':start+len('Neil')}]}
    packet = {'id':'portrait','role':role,'labels':{role:'Neil'},'evidence':[row],'claim_scope':True}
    fields = {'facet':'relationships','scope':'event','basis':'narrator_assertion','stance':'asserted',
              'role':role,'related_role':None,'statement':'Neil held his ground and returned the blow.',
              'support':[row['id']]}
    claim = {**fields,'id':key(fields)[:24]}
    proof = [{'evidence':row['id'],'start':0,'end':len(prior)},
             {'evidence':row['id'],'start':len(prior)+1,'end':len(source)}]
    window = {'claims':[claim],'evidence':[row['id']],'verdicts':{claim['id']:'supported'},
              'witnesses':{claim['id']:proof}}
    ledger = {'revision':REVISION,'packets':{packet['id']:{'windows':{'one':window}}}}
    assert bool(accepted([packet],ledger)[role]['claims']) is supported


def test_narrated_continuity_keeps_an_enduring_quality_through_a_separate_change():
    from audiobook.cast_claims import REVISION, accepted, continued_qualities, review

    line = 'She was still the youngest sailor and still bold, but now she was also a captain.'
    text = 'He met Elin by the harbor. '+line
    role = 'elin'
    labels = {role:'Elin'}
    offset = text.index('Elin')
    row = {'id':'harbor','source':{'text':text},'speech':[],'chapter':'Open water','scene':1,
           'mentions':[{'role':role,'start':offset,'end':offset+4}]}
    cues = list(continued_qualities(row,role,labels))
    assert [cue['quality'] for cue in cues]==['bold']
    packet = {'id':'portrait','role':role,'labels':labels,'evidence':[row],
              'continued_qualities':{row['id']:cues}}
    claims = {}
    for statement in ('Elin changed from a bold young sailor to a captain.','Elin became a captain.'):
        fields = {'facet':'narrative_change','scope':'narrative_phase','basis':'narrator_assertion',
                  'stance':'asserted','role':role,'related_role':None,'statement':statement,'support':[row['id']]}
        claims[statement] = {**fields,'id':key(fields)[:24]}

    class Reviewer:
        def decide(self,messages,schema,limit):
            return {slot:{'verdict':'supported','scope':'narrative_phase','witnesses':['l2']}
                    for slot in ('c1','c2')},{}

    wrong,right = claims.values()
    verdicts,scopes,proof,_ = review(Reviewer,packet,[row],[wrong,right])
    assert verdicts=={wrong['id']:'contradicted',right['id']:'supported'}
    window = {'claims':list(claims.values()),'evidence':[row['id']],
              'verdicts':dict.fromkeys((wrong['id'],right['id']),'supported'),'witnesses':proof,'validity':scopes}
    ledger = {'revision':REVISION,'packets':{packet['id']:{'windows':{'one':window}}}}
    observed = accepted([packet],ledger)[role]['claims']
    assert set(card['statement'] for card in observed.values())=={
        right['statement'],'Elin is described as still bold here.'}
    assert all(cue['witnesses'][-1] in card['witnesses']
               for card in observed.values() for cue in cues)
