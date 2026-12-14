"""Cast analysis decisions must stay attached to the occurrences they reviewed."""
from dataclasses import replace
import json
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


@pytest.mark.parametrize('case,owner', [
    ('unwitnessed_conflict', 'nora'),
    ('unwitnessed_disagreement', 'nora'),
    ('witnessed_conflict', None),
    ('prose', None),
    ('changed_window', None),
    ('partially_reviewed', None),
    ('ambiguous_name', None),
])
def test_abstention_without_a_witness_keeps_the_local_speaker_and_review_flag(case, owner):
    from audiobook.core import Block, Document, digest
    from audiobook.dialogue_identity import for_rules
    from audiobook.full_cast import Analysis

    name = 'Nora Black' if case == 'ambiguous_name' else 'Nora'
    text = f'{name} smiled. “I have time for another round.”'
    doc = Document('The bank', 'text', 'unwitnessed-speaker-abstention', [
        Block('known', '“Ready,” said Nora.', {}),
        Block('other', '“We can start,” said Mina.', {}),
        Block('line', text, {}),
    ])
    config = {'roles': {'nora': {'label': 'Nora'}, 'mina': {'label': 'Mina'}}}
    candidate = 'nora_black' if case == 'ambiguous_name' else 'nora'
    if case == 'ambiguous_name':
        config['roles'][candidate] = {'label': name}
    analysis = Analysis(doc, config, shared_speech=True, identity_revision=for_rules('faithful-434'))
    target, = [q for q in cast_analysis.targets(analysis) if q['parts'][0]['block'] == 'line']
    assert target['basis'] == 'contextual_speaker' and target['speaker'] == candidate
    part = {'block': 'line', 'start': 0, 'end': len(text), 'visible_sha256': digest(text.encode())}
    review = {'verdict': 'conflict', 'proposed_speaker': candidate, 'reviewed_speaker': 'mina'}
    if case == 'unwitnessed_disagreement':
        review.update(verdict='tentative', reason='disagrees_with_source_candidate')
    elif case == 'witnessed_conflict':
        review['witness'] = {'kind': 'exchange', 'parts': [part]}
    elif case == 'prose':
        review['verdict'] = 'prose'
    window = {**part, 'visible_sha256': digest(b'older wording')} if case == 'changed_window' else part
    choice = {'parts': target['proof'], 'speaker': None, 'request_sha256': 'line', 'attribution_review': review}
    receipt = {'revision': cast_analysis.REVISION, 'profile': None, 'source_sha256': doc.source_sha256,
               'runs': [{'request_sha256': 'line', 'targets': [target['id']], 'source': [window]}],
               'decisions': {target['id']: choice}, 'oversized': []}
    if case == 'partially_reviewed':
        start = text.index('another')
        config.update(source_sha256=doc.source_sha256, spans=[{
            'block': 'line', 'start': start, 'end': len(text), 'speaker': 'mina', 'reviewed': True,
            'expected_source_sha256': digest(text[start:].encode()), 'reason': 'Saved listener assignment',
        }])
    policy = {'full_cast': {**config, 'analysis': {**receipt, 'sha256': key(receipt)}}}
    before, after = [plan(doc, policy, rule_revision=rev) for rev in ('faithful-433', 'faithful-434')]
    old, new = [next(q for q in row['full_cast']['quotation_fragments'] if q['id'] == target['id'])
                for row in (before, after)]
    assert old['speaker'] is None and new['speaker'] == owner
    assert old['parts'] == new['parts']
    assert any(flag['fragment'] == target['id'] and flag['verdict'] == review['verdict']
               for flag in after['full_cast']['analysis']['attribution_flags'])
    assert any(u['text'].startswith(f'{name} smiled.') and u['cast']['speaker'] == 'narrator'
               for u in after['utterances'])
    if case == 'partially_reviewed':
        assert after['utterances'] == before['utterances']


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
            fields=set(schema['properties'])
            if fields=={'archetype','essence','defining_qualities'}:
                return {'archetype':'An observant traveler',
                        'essence':'A curious traveler meets each new encounter with patient interest and a quiet readiness to help.',
                        'defining_qualities':['curious','observant','patient']},{}
            if fields=={'portrait'}:
                return {'portrait':'An observant traveler notices the small details other people hurry past. Each encounter is an invitation to learn something new, and a companion feels welcome in that patient attention. Curiosity gives ordinary conversation a quiet energy, with room for both surprise and kindness.'},{}
            if 'coherence' in fields and 'dominant_impression' in fields:
                return {**({'conflicts':[]} if 'conflicts' in fields else {}),
                        'coherence':'coherent','dominant_impression':'A patient and observant traveler.'},{}
            if set(schema['properties'])=={'culture','basis','cue'}:
                return {'culture':'General American','basis':'setting','cue':'Synthetic test setting.'},{}
            if set(schema['properties'])=={'placement','cue'}:
                return {'placement':'feminine','cue':'Synthetic actor fixture.'},{}
            if fields=={'gesture'}:
                return {'gesture':schema['properties']['gesture']['enum'][0]},{}
            if payload.get('pronunciation_fixed'):
                return {name:spec['enum'][0] for name,spec in schema['properties'].items()},{}
            if set(schema['properties'])=={'choice'} and 'shared_categories' in payload:
                return {'choice':'keep'},{}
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


@pytest.mark.parametrize(('quote','historical','current'),[
    ('“Hold the rope, Ada! It’s slipping.”',None,'Ada'),
    ('“Take the parcel, Ben! Watch the steps.”',None,'Ben'),
    ('“We invited Elsie, Ada! We invited the twins too.”',None,None),
    ('“Hold the rope, Ada! Take the parcel, Ben!”','Ben',None),
])
def test_command_vocative_precedes_another_sentence(tmp_path,quote,historical,current):
    from audiobook.cast_attribution import identify
    from audiobook.dialogue_identity import for_rules
    from audiobook.full_cast import Analysis
    from audiobook.planner import RULES

    source = tmp_path/'commands.txt'
    source.write_text('“My hands are full,” said Ada.\n\n“Mine too,” said Ben.\n\n'
                      f'“I’ll take the bags,” said Elsie.\n\n{quote}',encoding='utf-8')
    doc = inspect_source(source)
    for rules in ('faithful-575',RULES):
        analysis = Analysis(doc,{},identity_revision=for_rules(rules))
        passages = cast_analysis.Passages(analysis)
        target, = [row for row in cast_analysis.targets(analysis)
                   if passages.text[slice(*passages.range(row))]==quote]
        expected = current if rules==RULES else historical
        label = expected or 'Ada'
        owner = next(role for role,row in analysis.roles.items() if row['label']==label)
        assert passages.addressees(target)==({owner} if expected else set())

        class UnwitnessedAnswer:
            def decide(self,messages,schema,budget):
                request = json.loads(messages[1]['content'])
                slot, = [slot for slot,row in request['roles'].items() if row['name']==label]
                assert request.get('addressed_person')==({'q1':slot} if expected else None)
                return {'q1':{'speaker':slot,'witness':'none'}},{}

        review,_ = identify(UnwitnessedAnswer(),passages,[(target,owner)],4096)
        assert (review[target['id']].get('reason')=='speaker_is_addressee')==bool(expected)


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
                'rank_revision':cast_embeddings.RANK_REVISION,'roles':[],'chapters':{}}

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


@pytest.mark.parametrize('interruption', [None,'other_subject','scene_break','different_speaker',
                                         'speaker_named','full_vocative','no_reason'])
def test_checked_character_evidence_can_follow_a_named_explanation(tmp_path, interruption):
    from audiobook import cast_evidence, cast_scene
    from audiobook.full_cast import Analysis

    source = tmp_path/'keys.txt'
    action = 'He touched his temple.' if interruption=='other_subject' else 'She touched her temple.'
    addressee = 'Mara Venn' if interruption=='speaker_named' else 'Talia Voss'
    listener = 'Talia' if interruption=='full_vocative' else 'Talia Voss'
    account = ('“I always leave a spare.”' if interruption=='no_reason'
               else '“I always leave a spare in case a key breaks.”')
    separator = '\n\n***\n\n' if interruption=='scene_break' else '\n\n'
    source.write_text(
        f'“We can start,” said {listener}.\n\n'
        f'“One precaution!” said Mara Venn, smiling. {account} '
        'She rubbed her chin. “That’s the thing about people like us.”'
        f'{separator}{action} “You understand, {addressee}. I have done this before.”',encoding='utf-8')
    analysis = Analysis(inspect_source(source),{})
    unrelated,anchor,*continuations = analysis.discovery['quotation_fragments']
    assert anchor['basis']=='explicit_reporting_clause' and len(continuations)==3
    unrelated.pop('basis')
    speaker = anchor['speaker']
    for index,quote in enumerate(continuations):
        assigned = next(role for role,item in analysis.roles.items() if item['label']=='Talia Voss') \
            if interruption=='different_speaker' and index==1 else speaker
        quote.update(basis='enhanced_cast',speaker=assigned,turn=quote['id'])
        part, = quote['parts']
        spans = analysis.discovery['spans'].setdefault(part['block'],[])
        spans[:] = [span for span in spans if span.get('fragment')!=quote['id']]
        spans.append({**part,'basis':'enhanced_cast','speaker':assigned,'fragment':quote['id']})

    def ownership(revision):
        packets = cast_evidence.packets(analysis,4096,role_evidence_revision=revision)
        rows = {item['id']:item for packet in packets if packet['role']==speaker for item in packet['evidence']}
        return {row['source']['text'][mark['start']:mark['end']]:mark['basis']
                for row in rows.values() for mark in row['speech'] if mark['speaker']==speaker}

    legacy,checked = ownership(34),ownership(35)
    assert cast_evidence.EXPLANATION_SPEECH not in legacy.values()
    if interruption in (None,'full_vocative','no_reason'):
        assert {line for line,basis in checked.items() if basis==cast_evidence.EXPLANATION_SPEECH}=={
            account,'“That’s the thing about people like us.”',
            '“You understand, Talia Voss. I have done this before.”'}
    else:
        assert checked==legacy
    assert {quote['basis'] for quote in continuations}=={'enhanced_cast'}
    passages = [{'cast':{'speaker':quote['speaker'],'source_turns':[quote['turn']],
                         'occurrence':quote['id'],'evidence':quote['parts']}} for quote in continuations]
    ledger = {'revision':cast_scene.REVISION}
    assert cast_scene.projected(analysis,passages,ledger,{})['scored_passages']==0
    result = cast_scene.projected(analysis,passages,ledger,{},source_explanations=True)
    if interruption in (None,'full_vocative'):
        assert result['scored_passages']==1
        cue = passages[0]['cast']['scene_score']
        assert cue['action']=='explain' and cue['turn']==[continuations[0]['id']]
        assert cue['source_explanation']['block']==continuations[0]['parts'][0]['block']
    else:
        assert result['scored_passages']==0
    assert all('scene_score' not in passage['cast'] for passage in passages[1:])


@pytest.mark.parametrize('switch', [None,'pronoun','second_actor','same_reply','other_assignment',
                                    'wrong_reply_assignment','scene_break','modified_report'])
def test_character_evidence_requires_a_named_reaction_and_distinct_reply(tmp_path,switch):
    from audiobook import cast_evidence
    from audiobook.full_cast import Analysis

    source = tmp_path/'visit.txt'
    last_beat = {'pronoun':'He folded his coat.','second_actor':'Tomas folded his coat.'}.get(
        switch,'She folded her coat.')
    respondent = 'Mara' if switch=='same_reply' else 'Tomas'
    report = f'breathed {respondent}, grinning' if switch=='modified_report' else f'said {respondent}'
    separator = '\n\n***\n\n' if switch=='scene_break' else '\n\n'
    source.write_text('“You came back,” said Mara.\n\n“Only to visit,” said Tomas.\n\n'
                      f'Mara laughed. She’d finished rinsing out the cups. {last_beat} '
                      f'“You really want to stay? Who invited you?”{separator}'
                      f'“What makes you ask?” {report}.',encoding='utf-8')
    analysis = Analysis(inspect_source(source),{})
    first,second,turn,reply = analysis.discovery['quotation_fragments']
    if switch in ('wrong_reply_assignment','modified_report'):
        reply.update(basis='enhanced_cast',speaker=(first if switch=='wrong_reply_assignment' else second)['speaker'])
    speaker = second['speaker'] if switch=='other_assignment' else first['speaker']
    turn.update(basis='enhanced_cast',speaker=speaker,turn=turn['id'])
    part, = turn['parts']
    spans = analysis.discovery['spans'].setdefault(part['block'],[])
    spans[:] = [span for span in spans if span.get('fragment')!=turn['id']]
    spans.append({**part,'basis':'enhanced_cast','speaker':speaker,'fragment':turn['id']})

    def speech(verify_reactions):
        _,corpus = cast_evidence.scan(analysis,whole_edition=True,verify_ownership=True,
                                      verify_reactions=verify_reactions)
        return next(row['speech'] for row in corpus if row['source']['block']==part['block'])

    legacy, = speech(False)
    assert legacy['speaker'] is None and legacy['basis']=='unverified_dialogue'
    expected = ({**legacy,'speaker':speaker,'basis':cast_evidence.REACTION_SPEECH}
                if switch in (None,'modified_report') else legacy)
    assert speech(True)==[expected]
    assert turn['basis']=='enhanced_cast'
    assert reply['basis']==('enhanced_cast' if switch in ('wrong_reply_assignment','modified_report') else
                            'explicit_reporting_clause')


@pytest.mark.parametrize(('scenario','expected'), [
    ('stated_motto',1),('framed_advice',2),('ordinary_orders',0),
    ('different_speaker',0),('interrupting_turn',0),('residence',0),
])
def test_outlook_retrieval_uses_owned_speech_and_an_uninterrupted_frame(tmp_path, scenario, expected):
    from audiobook import cast_evidence
    from audiobook.full_cast import Analysis

    source = tmp_path/'observatory.txt'
    if scenario=='stated_motto':
        text = '“My rule in life is to leave the door open behind me,” said Nessa.'
    elif scenario=='residence':
        text = '“I live by the old canal,” said Nessa.'
    else:
        frame = 'We are almost there' if scenario=='ordinary_orders' else 'That’s the thing about sailors like us'
        reply = '“You have to keep watch! You’ve gotta stay curious,” said '
        interrupt = '“It will rain,” said Jon.\n\n' if scenario=='interrupting_turn' else ''
        addressee = 'Jon' if scenario=='different_speaker' else 'Nessa'
        text = f'“{frame},” said Nessa.\n\n{interrupt}{reply}{addressee}.'
    source.write_text(text,encoding='utf-8')
    graph = Analysis(inspect_source(source),{})
    role = next(role for role,row in graph.roles.items() if row['label']=='Nessa')

    def outlook(revision):
        return [packet for packet in cast_evidence.packets(graph,4096,role_evidence_revision=revision)
                if packet['role']==role and packet['group']=='outlook']

    assert outlook(35)==[]
    packets = outlook(36)
    if expected:
        packet, = packets
        assert len(packet['evidence'])==expected
        assert packet['outlook_bases']=={item['id']:['self_report'] for item in packet['evidence']}
    else:
        assert packets==[]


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


@pytest.mark.parametrize(('statement','text','speaker','basis','scope','supported'),[
    ('Mira speaks about her origin planet being D-ranked.',
     '“I was trapped by a local hegemon! Of a D-ranked Planet, no less!”',
     'mira','explicit_reporting_clause','narrative_phase',False),
    ('Mira is from a D-ranked planet.','“My home planet is D-ranked.”',
     'mira','explicit_reporting_clause','identity',True),
    ('Mira is from Seattle.','“I’m an Aries, I’m twenty, and I’m from Seattle.”',
     'mira','self_introduction','identity',True),
    ('Mira is from Cork.','“I grew up in Cork.”','lyra','explicit_reporting_clause','identity',False),
    ('Mira is from Cork.','“Mira is from Cork.”','lyra','explicit_reporting_clause','identity',True),
    ('Mira is from Lisbon.','“I grew up in Lisbon.”','mira','performed_text','identity',False),
    ('Mira is from Boston.','Mira arrived in Boston just as the lamps came on.',None,None,'identity',False),
    ('Mira was born in Toronto.','Mira grew up in Toronto.',None,None,'identity',False),
    ('Mira was born in Boston and raised in Seattle.','“I was born in Boston and grew up in Seattle.”',
     'mira','explicit_reporting_clause','identity',True),
    ('Mira came from San Antonio.','“We didn’t come all the way from San Antonio today to turn back.”',
     'mira','explicit_reporting_clause','event',True),
    ('Mira speaks with a faint Spanish accent.','Mira spoke with a faint Spanish accent.',
     None,None,'identity',True),
    ('Mira grew up in Prague.','Mira sat down. She grew up in Prague.',None,None,'identity',True),
])
def test_dossier_origins_require_the_right_person_and_place(statement,text,speaker,basis,scope,supported):
    import re

    from audiobook import cast_claims

    labels = {'mira':'Mira','lyra':'Lyra'}
    mentions = [{'role':role,'start':match.start(),'end':match.end()} for role,name in labels.items()
                for match in re.finditer(re.escape(name),text)]
    speech = [{'speaker':speaker,'basis':basis,'start':0,'end':len(text)}] if speaker else []
    row = {'id':'line','source':{'text':text},'mentions':mentions,'speech':speech}
    claim = {'role':'mira','facet':'social_formation','basis':'self_report' if speaker else 'narrator_assertion',
             'stance':'asserted','scope':scope,'statement':statement,'support':['line'],'related_role':None}
    claim['id'] = key(claim)[:24]
    window = {'evidence':['line'],'claims':[claim],'verdicts':{claim['id']:'supported'},
              'witnesses':{claim['id']:[{'evidence':'line','start':0,'end':len(text)}]}}
    packet = {'id':'packet','role':'mira','labels':labels,'evidence':[row]}
    ledger = {'revision':cast_claims.REVISION,'packets':{'packet':{'windows':{'all':window}}}}
    legacy = cast_claims.accepted([packet],{**ledger,'persona_revision':20})['mira']
    current = cast_claims.accepted([packet],{**ledger,'persona_revision':21})['mira']
    assert set(legacy['claims'])=={claim['id']}
    assert bool(current['claims'])==supported
    assert legacy['evidence']==current['evidence']=={'line':row}
    if not supported:
        assert current['unresolved'][0]['reason']=='unwitnessed_origin'


@pytest.mark.parametrize(('statement','wrong_owner'),[
    ('Mira’s presence is a primary reason Aron refuses to flee.',True),
    ('The narrator states that Mira’s presence was one reason why Aron chose to stay.',True),
    ('Aron’s presence was one reason why Mira chose to stay.',False),
    ('Mira refuses to leave because Aron wants to stay.',False),
    ('Mira chose to remain and is the reason Aron refuses to flee.',False),
])
def test_dossier_keeps_a_motive_with_the_actor_named_in_a_reason_clause(statement,wrong_owner):
    from audiobook import cast_claims, cast_persona

    claim = {'role':'mira','facet':'wants_and_costs','basis':'narrator_assertion',
             'stance':'asserted','scope':'event','statement':statement,'support':['line'],
             'related_role':'aron'}
    claim['id'] = key(claim)[:24]
    row = {'id':'line','source':{'text':statement},'speech':[],'mentions':[]}
    packet = {'id':'packet','role':'mira','labels':{'mira':'Mira','aron':'Aron'},
              'evidence':[row],'check_motive_owner':True}
    window = {'claims':[claim],'verdicts':{claim['id']:'supported'},
              'witnesses':{claim['id']:[{'evidence':'line','start':0,'end':len(statement)}]}}
    ledger = {'revision':cast_claims.REVISION,'packets':{'packet':{'windows':{'all':window}}}}

    assert cast_claims.another_characters_motive(claim,packet)==wrong_owner
    historical = cast_claims.accepted([packet],{**ledger,'persona_revision':26})['mira']
    current = cast_claims.accepted([packet],{**ledger,'persona_revision':cast_persona.REVISION})['mira']
    assert set(historical['claims'])=={claim['id']}
    assert bool(current['claims']) is not wrong_owner


@pytest.mark.parametrize('facet',['wants_and_costs','narrative_change'])
@pytest.mark.parametrize(('text','semantic','speaker','supported'),[
    ('What he lived for was to fight and grow stronger.',True,None,False),
    ('Aron lived to fight and grow stronger.',True,None,False),
    ('Mira lived to fight and grow stronger.',True,None,True),
    ('“I live to fight and grow stronger.”',True,'mira',True),
    ('What she lived for was to fight and grow stronger.',False,None,True),
])
def test_retrieved_or_reflective_portrayal_needs_the_actors_witness(facet,text,semantic,speaker,supported):
    from audiobook import cast_claims

    labels = {'mira':'Mira','aron':'Aron'}
    mentions = [{'role':role,'start':0,'end':len(label)} for role,label in labels.items()
                if text.startswith(label)]
    speech = ([{'speaker':speaker,'basis':'explicit_reporting_clause','start':0,'end':len(text)}]
              if speaker else [])
    row = {'id':'line','source':{'text':text},'mentions':mentions,'speech':speech}
    if semantic:
        if facet=='wants_and_costs':
            row['retrieval'] = {'channel':'semantic','character_link':'candidate'}
        else:
            row['narrative_link'] = {'role':'mira','anchors':['before','after']}
    claim = {'role':'mira','facet':facet,'basis':'self_report' if speaker else 'narrator_assertion',
             'stance':'asserted','scope':'recurring_habit','statement':'Mira lives to fight and grow stronger.',
             'support':['line'],'related_role':None}
    claim['id'] = key(claim)[:24]
    window = {'evidence':['line'],'claims':[claim],'verdicts':{claim['id']:'supported'},
              'witnesses':{claim['id']:[{'evidence':'line','start':0,'end':len(text)}]}}
    packet = {'id':'packet','role':'mira','labels':labels,'evidence':[row],
              'named_subject_witnesses':True,'check_portrayal_owner':semantic}
    ledger = {'revision':cast_claims.REVISION,'packets':{'packet':{'windows':{'all':window}}}}
    prior = cast_claims.accepted([packet],{**ledger,'persona_revision':21})['mira']
    intermediate = cast_claims.accepted([packet],{**ledger,'persona_revision':22})['mira']
    current = cast_claims.accepted([packet],{**ledger,'persona_revision':23})['mira']
    assert set(prior['claims'])=={claim['id']}
    assert bool(intermediate['claims'])==(supported or facet=='narrative_change')
    assert bool(current['claims'])==supported
    assert prior['evidence']==current['evidence']=={'line':row}
    if not supported:
        reason = 'unanchored_retrieved_motive' if facet=='wants_and_costs' else 'unanchored_reflection'
        assert current['unresolved'][0]['reason']==reason


@pytest.mark.parametrize(('experience','linked'),[
    ('A thought hit Zane so hard he jerked.',False),
    ('An idea occurred to Zane.',False),
    ('A memory came to Javier.',True),
])
def test_reflection_retrieval_recognizes_the_named_experiencer(experience,linked):
    from audiobook.cast_evidence import reflection_context

    paragraphs = ['Javier smiled.', 'That was what his whole life was about.', experience, 'Javier waited.']
    corpus = []
    for index,text in enumerate(paragraphs):
        mentions = [{'role':name.lower(),'start':text.index(name),'end':text.index(name)+len(name)}
                    for name in ('Javier','Zane') if name in text]
        corpus.append({'id':str(index),'source':{'text':text,'block':str(index)},'mentions':mentions,
                       'speech':[],'scene':1,'chapter':'chapter'})
    positions = {row['id']:index for index,row in enumerate(corpus)}
    prior = reflection_context(corpus,positions)
    result = reflection_context(corpus,positions,experiences=True)
    assert prior['javier'][0][1]['narrative_link']['anchors']==['0','3']
    if linked:
        assert result['javier'][0][1]['narrative_link']['anchors']==['0','2']
    else:
        assert not result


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

    from audiobook import cast_claims, cast_persona, cast_scene, cast_narrated_property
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
    class PropertyReader:
        def decide(self,messages,schema,budget):
            fields=set(schema['properties'])
            if fields=={'kind'}:
                return {'kind':'property'},{}
            if fields=={'stated'}:
                source=json.loads(messages[1]['content'])
                assert source['exact_narration']
                return {'stated':'yes'},{}
            assert fields=={'people'}
            return {'people':['Vera']},{}

    audits={}
    for claim in claims[2:]:
        prepared=cast_narrated_property.request(claim,witnesses[claim['id']],evidence,packet['labels'])
        assert prepared is not None
        audits[claim['id']]=cast_narrated_property.review(lambda:PropertyReader(),prepared)
    window = {'evidence':list(evidence),'claims':claims,'witnesses':witnesses,
              'verdicts':dict.fromkeys(witnesses,'supported'),
              'judgment':{'narrated_property_reviews':audits}}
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
def test_historical_dossiers_upgrade_without_repeating_speaker_reviews(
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
    # This fixture covers the original 5/6→7 upgrade, where Jon's packet
    # stays identical. Later source-review revisions intentionally rebind it.
    monkeypatch.setattr(cast_evidence,'ROLE_EVIDENCE_REVISION',7)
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
    dossier_calls = [row for row in calls if 'permitted_facets' in row or 'accepted_claims' in row]
    assert bool(dossier_calls)==(previous_revision==5)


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


@pytest.mark.parametrize("separator", [" ", "\n", "\r\n"])
def test_verified_window_survives_text_layout_and_checkpoint(tmp_path,local_model,separator):
    source = tmp_path/'watch.txt'
    question = '“Can we really trust him after all these years?”'
    source.write_bytes(('“I see,” said Jon.\n\n“Lights!” said Mira.\n\n'+question+
                        '\n\nJon finished speaking.\n\nThe boat was still'+separator+
                        'moving in the mist.\n\n“No,” said Mira.').encode())
    doc = inspect_source(source)
    store = Store(tmp_path/'store')
    checkpoint = tmp_path/'analysis.json'
    def prepare():
        return cast_analysis.prepare(store,doc,{'full_cast':True},'enhanced',checkpoint)
    policy = prepare()
    calls = list(local_model)
    assert prepare()==policy and local_model==calls
    result = plan(doc,policy)
    assert result['full_cast']['analysis']['context_changed']==[]
    assert actor_rows(result,question)==['Jon']
    assert actor_rows(result,'Jon finished speaking.')==['Narrator']
    assert not result['full_cast']['analysis']['stale']
    if separator=='\n':
        archived = plan(doc,policy,rule_revision='faithful-592')
        assert archived['full_cast']['analysis']['context_changed']
        assert actor_rows(archived,question)==['Mira']
    # An actual edit inside the window still disqualifies the inferred correction.
    changed = replace(doc,blocks=[replace(b,source=b.source.replace('mist','rain')) for b in doc.blocks])
    edited = plan(changed,policy)
    assert edited['full_cast']['analysis']['context_changed']
    assert actor_rows(edited,question)==['Mira']


@pytest.mark.parametrize("join", [" ", "\n"])
def test_both_wrong_model_guesses_yield_to_a_named_clarification_exchange(tmp_path,local_model,monkeypatch,join):
    from audiobook import cast_tickets

    source = tmp_path/'exchange.txt'
    source.write_text(
        f'“We do not{join}have the seal,” said Jon, as Mira met his gaze.\n\n'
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
    if join=='\n':
        from audiobook.core import digest
        proof = result['policy']['full_cast']['analysis']['decisions']
        first = next(iter(proof.values()))['attribution_review']['witness']['parts'][0]
        assert first['visible_sha256']==digest('“We do not\nhave the seal,”'.encode())
    decisions = result['policy']['full_cast']['analysis']['decisions'].values()
    assert all(row['attribution_review']['verdict']=='recovered' for row in decisions)
    assert sum(q.get('basis')=='cast_exchange' for q in result['full_cast']['quotation_fragments'])==2
    tickets = cast_tickets.inspect(store,job_id)['tickets']
    assert [(row['observed']['label'],row['expected']['label']) for row in tickets]==[('Jon','Mira'),('Mira','Jon')]
    assert [row['parts'][0]['text'] for row in tickets]==['“You what?”','“We only opened yesterday.”']
    assert all(row['witnesses'] and row['origin']=='source_review' for row in tickets)
    assert cast_tickets.scan(store,job_id)['tickets']==[row['id'] for row in tickets]
    assert cast_tickets.inspect(store,job_id)['tickets']==tickets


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

    original = local_text.LocalTextRuntime.decide

    def small_context(self,messages,schema,limit):
        template = json.loads(messages[1]['content'])
        if 'requested' not in template:
            return original(self,messages,schema,limit)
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


def test_cast_repair_uses_updated_retrieval_before_reviewing_dossiers(tmp_path, monkeypatch):
    from audiobook import cast_dossier_repair, cast_embeddings, embedding_setup

    store = Store(tmp_path/'state')
    doc = SimpleNamespace(json=lambda:{'source_sha256':'edition'})
    previous = {'purpose':'additional_evidence','ranking_sha256':'previous owners'}
    ranked = {**previous,'ranking_sha256':'reviewed owners'}
    saved = {'retrieval':previous,'dossier':{'packets':{},'personas':{}},'actors':{},'scenes':{}}
    config = {'analysis':{**saved,'sha256':key(saved)}}
    checkpoint = tmp_path/'cast-dossier-repair.json'
    calls = []
    monkeypatch.setattr(cast_dossier_repair,'Analysis',lambda *args,**kwargs:SimpleNamespace(enhanced={}))
    monkeypatch.setattr(embedding_setup,'active',lambda _: {'identity':{'profile':'control'}})
    def collect(state,analysis,recipe,path,*,discovery,previous):
        assert path==checkpoint and state is store and discovery and previous==saved['retrieval']
        assert loadjson(checkpoint)['progress']['phase']=='source_retrieval'
        calls.append('rank')
        return ranked

    def packets(analysis,receipt):
        return [{'id':receipt['retrieval']['ranking_sha256'],'role':'ada'}]

    def complete(acquire,analysis,packets,receipt,save,**options):
        assert receipt['retrieval']==ranked
        assert [packet['id'] for packet in packets]==[ranked['ranking_sha256']]
        receipt['dossier']['packets'][packets[0]['id']] = {'completed':True}
        calls.append('dossier')

    monkeypatch.setattr(cast_embeddings,'collect',collect)
    monkeypatch.setattr(cast_analysis,'dossier_packets',packets)
    monkeypatch.setattr(cast_analysis,'complete_dossiers',complete)
    result = cast_dossier_repair.refresh(store,doc,config,'faithful-397',checkpoint)
    assert calls==['rank','dossier']
    assert result['analysis']['retrieval']==ranked
    assert cast_dossier_repair.refresh(store,doc,config,'faithful-397',checkpoint)==result
    assert calls==['rank','dossier']


@pytest.mark.parametrize('entry',('intake','reading_repair','resume'))
def test_book_preparation_refreshes_stale_dossiers_before_speech(tmp_path,local_model,monkeypatch,entry):
    from audiobook.cast_dossier_repair import pending_roles, reading_layout
    from audiobook.dialogue_identity import for_rules
    from audiobook.planner import RULES

    source = tmp_path/'witness.txt'
    source.write_text('“We should move,” said Mira.\n\nMira was a thoughtful child.\n\n'
                      '“Wait for me,” said Jon.',encoding='utf-8')
    store = Store(tmp_path/'state')
    decide = local_text.LocalTextRuntime.decide

    def model(self,messages,schema,budget):
        payload = json.loads(messages[1]['content'])
        if 'accepted_claims' in payload:
            return {'sections':[]},{}
        if 'durable_facts' in payload:
            return {name:field['enum'][0] for name,field in schema['properties'].items()},{}
        return decide(self,messages,schema,budget)

    monkeypatch.setattr(local_text.LocalTextRuntime,'decide',model)
    prior_policy = cast_analysis.enhanced_policy(store,inspect_source(source),{'full_cast':{}},
                                                shared_speech=True,identity_revision=for_rules(RULES))
    local_model.clear()
    job_id = jobs.create(store,source,'cast:james-burke',prior_policy)['job']
    original = store.get(job_id)
    role, = pending_roles(original['plan'])
    assert original['plan']['full_cast']['dossiers'][role]['biography']['unresolved']
    assert next(row['label'] for row in original['plan']['full_cast']['roles'] if row['id']==role)=='Mira'
    required = {'state':'pending','roles':[role]}
    if entry=='intake':
        assert original['cast_dossier_refresh']==required
    else:
        # Older jobs could save this same stale plan without pending work.
        original.pop('cast_dossier_refresh',None)
        store.save(original)
        if entry=='reading_repair':
            jobs.repair(store,job_id,alias='absent=unused')
            assert store.get(job_id)['cast_dossier_refresh']==required
    assert 'started' not in local_model

    current = store.get(job_id)
    assert jobs.prepare_for_speech(store,current,refresh_actors=False) is None
    finished = store.get(job_id)
    assert 'cast_dossier_refresh' not in finished and not pending_roles(finished['plan'])
    assert reading_layout(finished['plan'])==reading_layout(current['plan'])
    assert local_model.count('started')==1
    assert not any('requested' in event for event in local_model if isinstance(event,dict))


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
    from copy import deepcopy

    # A corrected neighbor can change the reported exchange count, without
    # changing this actor, its biography or the reference-generation request.
    unchanged_before = deepcopy(edited['plan']['full_cast']['dossiers'][roles['Jon']])
    unchanged_after = deepcopy(after['plan']['full_cast']['dossiers'][roles['Jon']])
    for dossier in (unchanged_before,unchanged_after):
        dossier['actor_proposal'].get('scene_contrast',{}).pop('exchanges',None)
    assert unchanged_after==unchanged_before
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


@pytest.mark.parametrize('outcome', ['refreshed', 'legacy_refresh', 'missing_model', 'changed_reading'])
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
    if outcome=='legacy_refresh':
        receipt['actors']['revision'] = 8
        for role,row in receipt['actors']['profiles'].items():
            if role!=mira:
                row['projection_revision'] = cast_actor.REVISION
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
        assert outcome in ('refreshed','legacy_refresh')
        assert cast_reference.proposed(job,mira)
        assert cast_reference.stale_roles(job)==[]
        assert cast_dossier_repair.reading_layout(job['plan'])==layout
        assert job['plan']['policy']['full_cast']['analysis']['decisions']==receipt['decisions']
        if outcome=='legacy_refresh':
            actors = job['plan']['policy']['full_cast']['analysis']['actors']
            assert actors['revision']==8 and actors['profiles'][mira]['projection_revision']==cast_actor.REVISION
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
    if outcome in ('refreshed','legacy_refresh'):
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
def test_finished_actor_design_error_holds_the_role_and_keeps_source_evidence(tmp_path, local_model, monkeypatch, capsys, error):
    from audiobook.cast_reference import pending, stale_roles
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
    assert set(pending(job))=={jon}
    assert stale_roles(job)==[mira]
    receipt = plan_after['policy']['full_cast']['analysis']
    old = plan(inspect_source(source),{**policy,'full_cast':{'analysis':receipt}},rule_revision='faithful-152')
    assert old['full_cast']['dossiers'][mira]['actor_proposal']['status']=='needs_refresh'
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
        if set(schema['properties'])=={'dimension'}:
            return {'dimension':'knowledge' if 'knew how' in payload['statement'] else 'embodiment'},{}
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
            return {slot:{'witness':'w1','extent':'scene','action':'none','changes':[],
                          'clears':['initiation']} for slot in payload['observations']},{}
        if 'accepted_claims' in payload:
            return {'sections':[{'topic':'contradictions_and_change','text':'By summer her speech has recovered.',
                                 'claims':[next(iter(payload['accepted_claims']))]}]},{}
        if payload.get('pronunciation_fixed'):
            assert not payload['durable_facts']
            assert payload['portrayal'] and all(p['topic']=='archetype' for p in payload['portrayal'])
            assert all('speech has recovered' not in p['text'] for p in payload['portrayal'])
            assert payload['creative_casting_persona']['persona']['portrait']
            assert payload['pronunciation_fixed']
            return {field:values['enum'][0] for field,values in schema['properties'].items()},{}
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
    cast_calls = [row for row in calls if row.get('pronunciation_fixed')]
    assert len(cast_calls)==1
    config = cast_analysis.enhanced_policy(store,doc,{'full_cast':{}},checkpoint)
    assert calls.count(first)==1
    resumed_calls = [row for row in calls if row.get('pronunciation_fixed')]
    assert resumed_calls.count(cast_calls[0])==1
    # Sparse Jon now needs his own original actor too; interruption can happen
    # after that role, before Mira. Neither completed role is designed twice.
    assert [row['character'] for row in resumed_calls]==['Jon','Mira']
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


def test_rule_upgrade_reviews_missing_attribution_and_resumes_from_saved_proposal(tmp_path,local_model,monkeypatch):
    from copy import deepcopy

    from audiobook import cast_dossier_repair
    from audiobook.core import key

    source = tmp_path/'upgraded-cast.txt'
    source.write_text('“Take this,” said Mira.\n\n“Thank you,” said Jon.\n\n'
                      'The bell rang.\n\n“The delivery is for me.”\n\n'
                      'The room fell silent.\n\n“I can wait.”',encoding='utf-8')
    store = Store(tmp_path/'state')
    with monkeypatch.context() as old:
        old.setattr(jobs,'RULES','faithful-221')
        jid = jobs.create(store,source,'cast:james-burke',{'full_cast':{}},cast_analysis='auto')['job']
    current = store.get(jid)
    config = deepcopy(current['plan']['policy']['full_cast'])
    receipt = config['analysis']
    quotes = current['plan']['full_cast']['quotation_fragments']
    target, = [row['id'] for row in quotes if row['parts'][0]['block'] ==
               next(b['id'] for b in current['document']['blocks'] if b['source']=='“I can wait.”')]
    removed = receipt['decisions'].pop(target)
    receipt['proposals'].pop(target)
    for section in ('runs','attribution_runs'):
        for run in receipt[section]:
            run['targets'] = [identifier for identifier in run['targets'] if identifier!=target]
        receipt[section] = [run for run in receipt[section] if run['targets']]
    receipt['sha256'] = key({name:value for name,value in receipt.items() if name!='sha256'})
    approved = deepcopy(receipt['decisions'])
    assert approved
    jobs.repair(store,jid,cast_policy=config)
    jobs.repair(store,jid,upgrade_rules=True)
    draft = store.get(jid)
    assert draft['cast_dossier_refresh']['attributions']==[target]
    assert draft['plan']['full_cast']['analysis']['pending_attributions']==[target]
    assert jobs.needs_preparation(draft)

    original = local_text.LocalTextRuntime.decide
    requests = []

    def trace(self,messages,schema,max_tokens,**options):
        payload = json.loads(messages[1]['content'])
        if 'requested' in payload:
            assert payload['requested']==['q1'] and '<q1>“I can wait.”</q1>' in payload['source']
            verify = payload.get('task')=='identify_with_source'
            requests.append('verification' if verify else 'proposal')
            slot = next(slot for slot,value in payload['roles'].items() if value['name']=='Mira')
            reply = {'speaker':slot,'witness':'none'} if verify else slot
            return {'q1':reply},{}
        return original(self,messages,schema,max_tokens,**options)

    monkeypatch.setattr(local_text.LocalTextRuntime,'decide',trace)

    def interrupt(point):
        if point=='after_cast_repair_proposal':
            raise InterruptedError

    with monkeypatch.context() as broken:
        broken.setattr(cast_dossier_repair,'fault',interrupt)
        with pytest.raises(InterruptedError):
            jobs.finish_intake(store,jid)
    assert store.get(jid)==draft and requests==['proposal']

    jobs.finish_intake(store,jid)
    finished = store.get(jid)
    assert finished['revision']==draft['revision'] and not jobs.needs_preparation(finished)
    assert 'pending_attributions' not in finished['plan']['full_cast']['analysis']
    assert requests==['proposal','verification']
    after = finished['plan']['policy']['full_cast']['analysis']
    assert {identifier:row for identifier,row in after['decisions'].items() if identifier!=target}==approved
    assert after['decisions'][target]['parts']==removed['parts']
    assert actor_rows(finished['plan'],'“I can wait.”')==['Mira']


@pytest.mark.parametrize('source,owner_index', [
    ('He rubbed his eyes. "Honestly," he said, "I found the key.”',0),
    ('He rubbed his eyes. "But I realized," he continued, "the lock was broken.”',1),
])
def test_saved_speaker_identifies_either_half_of_a_shared_tag(source,owner_index):
    from audiobook.core import Block, Document, digest, key
    from audiobook.dialogue_identity import for_rules
    from audiobook.full_cast import Analysis
    from audiobook.planner import RULES

    doc = Document('Key','text','two-halves-of-one-report',[
        Block('a','“Check the room,” said Ron.',{}),
        Block('speech',source,{}),
        Block('b','“Did anything move?” asked Gavin.',{}),
    ])
    analysis = Analysis(doc,{},shared_speech=True,source_voice_fit=17,identity_revision=for_rules(RULES))
    pair = [row for row in cast_analysis.targets(analysis) if row['parts'][0]['block']=='speech']
    owner,target = pair[owner_index],pair[1-owner_index]
    speaker = next(role['id'] for role in analysis.roles.values() if role['label']=='Ron')
    choice = {'parts':owner['proof'],'request_sha256':'owner','speaker':speaker}
    receipt = {'revision':cast_analysis.REVISION,'source_sha256':doc.source_sha256,'profile':None,
        'identity':{},'decisions':{owner['id']:choice},'oversized':[],
        'runs':[{'request_sha256':'owner','targets':[owner['id']],
                 'source':[{'block':'speech','start':0,'end':len(source),'visible_sha256':digest(source.encode())}]}]}
    policy = {'full_cast':{'analysis':{**receipt,'sha256':key(receipt)}}}
    result = plan(doc,policy)
    previous = plan(doc,policy,rule_revision='faithful-222')
    assert previous['full_cast']['analysis']['pending_attributions']==[target['id']]
    assert result['full_cast']['analysis']['inherited_continuations']=={target['id']:owner['id']}
    assert 'pending_attributions' not in result['full_cast']['analysis']
    fragments = [row for row in result['full_cast']['quotation_fragments'] if row['parts'][0]['block']=='speech']
    assert [row['speaker'] for row in fragments]==[speaker,speaker]
    assert fragments[0]['turn']==fragments[1]['turn']
    assert all(unit['cast']['speaker']=='narrator' for unit in result['utterances']
               if 'he said,' in unit['text'] or 'he continued,' in unit['text'])


@pytest.mark.parametrize('case,source,expected',[
    ('agrees','"Take this," she told them. "It will help." She nodded. "Also, I can bring another.”',True),
    ('agrees','"Come here," he warned us. "The road is flooded." He paused. "And I can guide you."',True),
    ('different_people','"Take this," she told them. "It will help." She nodded. "Also, I can bring another.”',False),
    ('one_owner','"Take this," she told them. "It will help." She nodded. "Also, I can bring another.”',False),
    ('changed_source','"Take this," she told them. "It will help." She nodded. "Also, I can bring another.”',False),
    ('other_gesture','"Take this," she told them. "It will help." He nodded. "Also, I can bring another.”',False),
    ('other_turn','"Take this," she told them. "It will help." She nodded. "Can you bring another?"',False),
    ('separate_review','"Take this," she told them. "It will help." She nodded. "Also, I can bring another.”',False),
])
def test_two_saved_speaker_choices_support_an_additive_turn(case,source,expected):
    from audiobook.core import Block, Document, digest, key
    from audiobook.dialogue_identity import for_rules
    from audiobook.full_cast import Analysis
    from audiobook.planner import RULES

    doc = Document('Key','text','additive-speech-after-a-gesture',[
        Block('a','“Check the room,” said Mira.',{}),
        Block('speech',source,{}),
        Block('b','“Did anything move?” asked Gavin.',{}),
    ])
    analysis = Analysis(doc,{},shared_speech=True,source_voice_fit=17,identity_revision=for_rules(RULES))
    first,middle,tail = [row for row in cast_analysis.targets(analysis) if row['parts'][0]['block']=='speech']
    roles = {row['label']:row['id'] for row in analysis.roles.values()}
    actor = roles['Gavin'] if 'he warned' in source else roles['Mira']
    chosen = [(first,actor)]
    if case!='one_owner':
        middle_speaker = roles['Gavin'] if case=='different_people' else actor
        chosen.append((middle,middle_speaker))
    if case=='separate_review':
        chosen.append((tail,None))
    decisions = {target['id']:{'parts':target['proof'],'request_sha256':'whole paragraph','speaker':speaker,
                 'attribution_review':{'proposed_speaker':speaker,'reviewed_speaker':speaker,
                                       'verdict':'tentative' if speaker else 'unclear'}}
                 for target,speaker in chosen}
    fingerprint = digest(('changed' if case=='changed_source' else source).encode())
    receipt = {'revision':cast_analysis.REVISION,'source_sha256':doc.source_sha256,'profile':None,
               'identity':{},'decisions':decisions,'oversized':[],
               'runs':[{'request_sha256':'whole paragraph','targets':list(decisions),'source':[
                   {'block':'speech','start':0,'end':len(source),'visible_sha256':fingerprint}]}]}
    policy = {'full_cast':{'analysis':{**receipt,'sha256':key(receipt)}}}
    before = plan(doc,policy,rule_revision='faithful-234')
    result = plan(doc,policy)
    original, = [row for row in before['full_cast']['quotation_fragments'] if row['id']==tail['id']]
    assert original['speaker'] is None
    resolved, = [row for row in result['full_cast']['quotation_fragments'] if row['id']==tail['id']]
    audit = result['full_cast']['analysis']
    if expected:
        assert resolved['speaker']==actor and resolved['basis']=='cast_exchange'
        proof, = resolved['attribution_witness']['parts']
        assert proof=={'block':'speech','start':0,'end':len(source),'visible_sha256':digest(source.encode())}
        assert audit['inherited_continuations']=={tail['id']:middle['id']}
        assert tail['id'] not in audit.get('pending_attributions',[])
        assert all(row['cast']['speaker']=='narrator' for row in result['utterances']
                   if any(phrase in row['text'] for phrase in ('told them.', 'warned us.', 'She nodded.', 'He paused.')))
    else:
        assert resolved['speaker'] is None
        assert tail['id'] not in audit.get('inherited_continuations',{})


@pytest.mark.parametrize('case',[
    'unwitnessed_conflict','reverse_pronouns','unreviewed','same_pronoun','no_refusal',
    'changed_context','witnessed_conflict','different_contender',
])
def test_tagged_answer_can_resolve_a_refusal_followup(case):
    from audiobook.core import Block, Document, digest, key
    from audiobook.dialogue_identity import for_rules
    from audiobook.full_cast import Analysis
    from audiobook.planner import RULES

    reverse = case=='reverse_pronouns'
    pronoun = 'she' if reverse else 'he'
    listener = 'he' if reverse or case=='same_pronoun' else 'she'
    denial = 'But I cannot stay.' if case!='no_refusal' else 'The weather has cleared.'
    sources = {
        'opening':'“Drive carefully,” said Jonah. “Thanks,” replied Mina.',
        'refusal':f'"I appreciate it," {pronoun} said. "{denial}"',
        'question':f'"Why not?" {listener.capitalize()} looked puzzled.',
        'reply':f'To be honest, {pronoun} said, “I have to collect the keys.”',
        'closing':'“Remember the gate,” said Leena.',
    }
    doc = Document('Key','text','refusal-followup',[
        Block(identifier,source,{}) for identifier,source in sources.items()
    ])
    analysis = Analysis(doc,{},shared_speech=True,source_voice_fit=17,identity_revision=for_rules(RULES))
    roles = {role['label']:role['id'] for role in analysis.roles.values()}
    speaker,questioner = (roles['Mina'],roles['Jonah']) if reverse else (roles['Jonah'],roles['Mina'])
    first,refusal,question,reply = [row for row in cast_analysis.targets(analysis)
                                  if row['parts'][0]['block'] in ('refusal','question','reply')]
    conflict = {'proposed_speaker':speaker,'reviewed_speaker':questioner,'verdict':'conflict'}
    source = [{'block':identifier,'start':0,'end':len(sources[identifier]),
               'visible_sha256':digest(sources[identifier].encode())}
              for identifier in ('refusal','question','reply')]
    decisions = {row['id']:{'parts':row['proof'],'request_sha256':'opening','speaker':actor}
                 for row,actor in ((first,speaker),(refusal,speaker),(question,questioner))}
    runs = [{'request_sha256':'opening','targets':list(decisions),'source':source[:2]}]
    if case!='unreviewed':
        if case=='witnessed_conflict':
            conflict['witness'] = source[1]
        if case=='different_contender':
            conflict['reviewed_speaker'] = roles['Leena']
        decisions[reply['id']] = {'parts':reply['proof'],'request_sha256':'answer','speaker':None,
                                  'attribution_review':conflict}
        answer_source = source[-1]
        if case=='changed_context':
            answer_source = {**answer_source,'visible_sha256':digest(b'changed')}
        runs.append({'request_sha256':'answer','targets':[reply['id']],'source':[answer_source]})
    receipt = {'revision':cast_analysis.REVISION,'source_sha256':doc.source_sha256,'profile':None,
               'identity':{},'decisions':decisions,'oversized':[],'runs':runs}
    policy = {'full_cast':{'analysis':{**receipt,'sha256':key(receipt)}}}
    before = plan(doc,policy,rule_revision='faithful-235')
    after = plan(doc,policy)
    prior,current = (next(row for row in result['full_cast']['quotation_fragments'] if row['id']==reply['id'])
                     for result in (before,after))
    assert prior['speaker'] is None
    audit = after['full_cast']['analysis']
    if case in ('unwitnessed_conflict','reverse_pronouns','unreviewed'):
        assert current['speaker']==speaker and current['basis']=='cast_exchange'
        assert audit['inherited_continuations']=={reply['id']:refusal['id']}
        assert not any(row['fragment']==reply['id'] for row in audit.get('attribution_flags',[]))
        assert [part['block'] for part in current['attribution_witness']['parts']]==[
            'refusal','question','reply']
        assert all(cast_analysis.valid_attribution_part(analysis,part)
                   for part in current['attribution_witness']['parts'])
        assert actor_rows(after,'“I have to collect the keys.”')==['Mina' if reverse else 'Jonah']
        assert actor_rows(after,f'To be honest, {pronoun} said,')==['Narrator']
    else:
        assert current['speaker'] is None
        assert reply['id'] not in audit.get('inherited_continuations',{})


@pytest.mark.parametrize('case',['unreviewed','unwitnessed_conflict','separate_sentence','witnessed_choice'])
def test_vocal_report_links_a_complete_followup_across_mixed_quote_marks(case):
    from audiobook.core import Block, Document, digest, key
    from audiobook.dialogue_identity import for_rules
    from audiobook.full_cast import Analysis
    from audiobook.planner import RULES

    delimiter = '.' if case=='separate_sentence' else ','
    quote = '“Here is the key."'
    text = f'"Wait,” he rasped{delimiter} {quote}'
    doc = Document('Keys','text','shared-vocal-report',[
        Block('speech',text,{}),
    ])
    config = {'roles':{'nora':{'label':'Nora'},'finn':{'label':'Finn'}}}
    analysis = Analysis(doc,config,shared_speech=True,source_voice_fit=17,identity_revision=for_rules(RULES))
    lead,tail = [r for r in cast_analysis.targets(analysis) if r['parts'][0]['block']=='speech']
    roles = {role['label']:role['id'] for role in analysis.roles.values()}
    speaker = roles['Finn']
    decisions = {lead['id']:{'parts':lead['proof'],'speaker':speaker,'request_sha256':'speech'}}
    source = {'block':'speech','start':0,'end':len(text),'visible_sha256':digest(text.encode())}
    if case in ('unwitnessed_conflict','witnessed_choice'):
        witnessed = case=='witnessed_choice'
        review = {'proposed_speaker':roles['Nora'],'reviewed_speaker':roles['Nora'] if witnessed else speaker,
                  'verdict':'supported' if witnessed else 'conflict'}
        if witnessed:
            review['witness'] = source
        decisions[tail['id']] = {'parts':tail['proof'],'speaker':roles['Nora'] if witnessed else None,
                                 'request_sha256':'speech','attribution_review':review}
    receipt = {'revision':cast_analysis.REVISION,'profile':None,'source_sha256':doc.source_sha256,
               'decisions':decisions,'oversized':[],'runs':[
                   {'request_sha256':'speech','targets':list(decisions),'source':[source]}]}
    after = plan(doc,{'full_cast':{**config,'analysis':{**receipt,'sha256':key(receipt)}}})
    first,second = [r for r in after['full_cast']['quotation_fragments'] if r['parts'][0]['block']=='speech']
    audit = after['full_cast']['analysis']
    if case in ('unreviewed','unwitnessed_conflict'):
        assert first['speaker']==second['speaker']==speaker and first['turn']==second['turn']
        assert second['attribution_witness']['parts']==[source]
        assert audit['inherited_continuations']=={tail['id']:lead['id']}
        assert actor_rows(after,quote)==['Finn']
        assert actor_rows(after,'he rasped,')==['Narrator']
    else:
        assert tail['id'] not in audit.get('inherited_continuations',{})
        assert second['speaker']==(roles['Nora'] if case=='witnessed_choice' else None)


@pytest.mark.parametrize('case',[
    'unreviewed','unwitnessed_conflict','other_reply','same_speaker','witnessed_conflict',
])
def test_named_reply_can_link_an_accepted_instruction_to_its_opening(case):
    from audiobook.core import Block, Document, digest, key
    from audiobook.dialogue_identity import for_rules
    from audiobook.full_cast import Analysis
    from audiobook.planner import RULES

    opening = '"Wait,"'
    continuation = '"I can see the path. Stay where you are. All clear?"'
    text = f'{opening} she said. {continuation}'
    response = '"Not yet," said Mina.' if case=='other_reply' else (
        '"All clear," said Nora.' if case=='same_speaker' else '"All clear," said Mina.')
    doc = Document('Path','text','confirmed-instruction',[
        Block('speech',text,{}),Block('answer',response,{})])
    config = {'roles':{'nora':{'label':'Nora'},'mina':{'label':'Mina'}}}
    analysis = Analysis(doc,config,shared_speech=True,source_voice_fit=17,identity_revision=for_rules(RULES))
    lead,tail = [row for row in cast_analysis.targets(analysis) if row['parts'][0]['block']=='speech']
    assert lead.get('reporting_parts') and not tail.get('reporting_parts')
    source = {'block':'speech','start':0,'end':len(text),'visible_sha256':digest(text.encode())}
    choices = {tail['id']:{'parts':tail['proof'],'speaker':'nora','request_sha256':'source'}}
    if case!='unreviewed':
        review = {'proposed_speaker':'nora','reviewed_speaker':'mina','verdict':'conflict'}
        if case=='witnessed_conflict':
            review['witness'] = source
        choices[lead['id']] = {'parts':lead['proof'],'speaker':None,'request_sha256':'source',
                              'attribution_review':review}
    receipt = {'revision':cast_analysis.REVISION,'profile':None,'source_sha256':doc.source_sha256,
               'decisions':choices,'oversized':[],'runs':[
                   {'request_sha256':'source','targets':list(choices),'source':[source]}]}
    policy = {'full_cast':{**config,'analysis':{**receipt,'sha256':key(receipt)}}}
    before = plan(doc,policy,rule_revision='faithful-240')
    assert before['full_cast']['quotation_fragments'][0]['speaker'] is None
    after = plan(doc,policy)
    first,last = [row for row in after['full_cast']['quotation_fragments'] if row['parts'][0]['block']=='speech']
    assert last['speaker']=='nora'
    audit = after['full_cast']['analysis']
    if case in ('unreviewed','unwitnessed_conflict'):
        assert first['speaker']=='nora' and first['turn']==last['turn']
        assert first['attribution_witness']['parts']==[source,{'block':'answer','start':0,
            'end':len(response),'visible_sha256':digest(response.encode())}]
        assert audit['inherited_continuations']=={lead['id']:tail['id']}
        assert actor_rows(after,opening)==['Nora']
        assert actor_rows(after,'she said.')==['Narrator']
    else:
        assert first['speaker'] is None
        assert lead['id'] not in audit.get('inherited_continuations',{})


@pytest.mark.parametrize('case',[
    'mixed_closer','matching_marks','other_actor','different_person','intervening_block',
    'changed_context','separate_speaker',
])
def test_plan_can_continue_after_the_same_speakers_pronoun_gesture(case):
    from audiobook.core import Block, Document, digest, key
    from audiobook.dialogue_identity import for_rules
    from audiobook.full_cast import Analysis
    from audiobook.planner import RULES

    closer = '"' if case=='matching_marks' else '”'
    first = f'"Wait," she said. "We’ll walk along the embankment.{closer}'
    gesture = 'He pointed.' if case=='other_actor' else 'She pointed.'
    instruction = '"I’ll take the stairs."' if case=='different_person' else '"We’ll have to take the stairs."'
    second = f'{gesture} {instruction}'
    blocks = [Block('opening',first,{})]
    if case=='intervening_block':
        blocks.append(Block('between','The wind rose.',{}))
    blocks.append(Block('follow',second,{}))
    doc = Document('Embankment','text','plan-same-subject-gesture',blocks)
    config = {'roles':{'nora':{'label':'Nora'},'mina':{'label':'Mina'}}}
    analysis = Analysis(doc,config,shared_speech=True,source_voice_fit=17,identity_revision=for_rules(RULES))
    opening,planned,follow = cast_analysis.targets(analysis)
    source = [{'block':name,'start':0,'end':len(text),'visible_sha256':digest(text.encode())}
              for name,text in (('opening',first),('follow',second))]
    fingerprint = digest(b'older source') if case=='changed_context' else source[0]['visible_sha256']
    choices = {opening['id']:{'parts':opening['proof'],'speaker':'nora','request_sha256':'opening'}}
    runs = [{'request_sha256':'opening','targets':[opening['id']],
             'source':[{**source[0],'visible_sha256':fingerprint}]}]
    if case=='separate_speaker':
        choices[follow['id']] = {'parts':follow['proof'],'speaker':'mina','request_sha256':'follow'}
        runs.append({'request_sha256':'follow','targets':[follow['id']],'source':[source[1]]})
    receipt = {'revision':cast_analysis.REVISION,'profile':None,'source_sha256':doc.source_sha256,
               'decisions':choices,'oversized':[],'runs':runs}
    policy = {'full_cast':{**config,'analysis':{**receipt,'sha256':key(receipt)}}}
    before = plan(doc,policy,rule_revision='faithful-241')
    assert before['full_cast']['quotation_fragments'][1]['speaker'] is None
    after = plan(doc,policy)
    lead,middle,last = after['full_cast']['quotation_fragments']
    assert lead['speaker']=='nora'
    audit = after['full_cast']['analysis']
    if case in ('mixed_closer','matching_marks'):
        assert middle['speaker']==last['speaker']=='nora'
        assert lead['turn']==middle['turn']!=last['turn']
        assert audit['inherited_continuations']=={planned['id']:opening['id'],follow['id']:opening['id']}
        assert middle['attribution_witness']['parts']==last['attribution_witness']['parts']==source
        assert actor_rows(after,'she said.')==['Narrator']
        assert actor_rows(after,gesture)==['Narrator']
        assert actor_rows(after,instruction)==['Nora']
    else:
        assert middle['speaker'] is None
        assert last['speaker']==('mina' if case=='separate_speaker' else None)


@pytest.mark.parametrize('case',['same_subject','different_subject','accepted_other_speaker'])
def test_gesture_between_ellipses_can_carry_an_accepted_speaker(case):
    from audiobook.core import Block, Document, digest, key
    from audiobook.dialogue_identity import for_rules
    from audiobook.full_cast import Analysis
    from audiobook.planner import RULES

    action = 'he pointed at him,' if case=='different_subject' else 'she pointed at him,'
    text = f'She asked, “Did you find it..." {action} “…before dawn?”'
    doc = Document('The gate','text','interrupted-question',[Block('line',text,{})])
    config = {'roles':{'nora':{'label':'Nora'},'mina':{'label':'Mina'}}}
    analysis = Analysis(doc,config,shared_speech=True,source_voice_fit=17,identity_revision=for_rules(RULES))
    first,last = cast_analysis.targets(analysis)
    proof = {'block':'line','start':0,'end':len(text),'visible_sha256':digest(text.encode())}
    choices = {first['id']:{'parts':first['proof'],'speaker':'nora','request_sha256':'line'}}
    if case=='accepted_other_speaker':
        choices[last['id']] = {'parts':last['proof'],'speaker':'mina','request_sha256':'line'}
    receipt = {'revision':cast_analysis.REVISION,'profile':None,'source_sha256':doc.source_sha256,
               'decisions':choices,'oversized':[],'runs':[
                   {'request_sha256':'line','targets':list(choices),'source':[proof]}]}
    result = plan(doc,{'full_cast':{**config,'analysis':{**receipt,'sha256':key(receipt)}}})
    lead,tail = result['full_cast']['quotation_fragments']
    assert lead['speaker']=='nora'
    assert [u['cast']['speaker'] for u in result['utterances'] if action in u['text']]==['narrator']
    if case=='same_subject':
        assert tail['speaker']=='nora' and tail['turn']==lead['turn']
        assert result['full_cast']['analysis']['inherited_continuations']=={last['id']:first['id']}
        assert all(cast_analysis.valid_attribution_part(analysis,part)
                   for part in tail['attribution_witness']['parts'])
    else:
        assert tail['speaker']==('mina' if case=='accepted_other_speaker' else None)
        assert last['id'] not in result['full_cast']['analysis'].get('inherited_continuations',{})


@pytest.mark.parametrize('case',['agreed','pending','different_speaker','changed_context','accepted_other_speaker'])
def test_the_accepted_continuation_can_recover_a_brief_mixed_quote_reply(case):
    from audiobook.core import Block, Document, digest, key
    from audiobook.dialogue_identity import for_rules
    from audiobook.full_cast import Analysis
    from audiobook.planner import RULES

    text = '"Yes," she said, “The safer path is behind the wall."'
    doc = Document('The path','text','brief-mixed-reply',[Block('line',text,{})])
    config = {'roles':{'nora':{'label':'Nora'},'mina':{'label':'Mina'}}}
    analysis = Analysis(doc,config,shared_speech=True,source_voice_fit=17,identity_revision=for_rules(RULES))
    first,last = cast_analysis.targets(analysis)
    proof = {'block':'line','start':0,'end':len(text),'visible_sha256':digest(text.encode())}
    choices = {last['id']:{'parts':last['proof'],'speaker':'nora','request_sha256':'continuation'}}
    runs = [{'request_sha256':'continuation','targets':[last['id']],'source':[proof]}]
    if case!='pending':
        selected = 'mina' if case=='different_speaker' else 'nora'
        opening = {'parts':first['proof'],'speaker':None,'request_sha256':'opening',
                   'attribution_review':{'proposed_speaker':selected,'reviewed_speaker':selected,
                                         'verdict':'tentative','reason':'disagrees_with_source_candidate'}}
        if case=='accepted_other_speaker':
            opening['speaker'] = 'mina'
            opening.pop('attribution_review')
        choices[first['id']] = opening
        fingerprint = digest(b'changed wording') if case=='changed_context' else proof['visible_sha256']
        runs.append({'request_sha256':'opening','targets':[first['id']],
                     'source':[{**proof,'visible_sha256':fingerprint}]})
    receipt = {'revision':cast_analysis.REVISION,'profile':None,'source_sha256':doc.source_sha256,
               'decisions':choices,'oversized':[],'runs':runs}
    result = plan(doc,{'full_cast':{**config,'analysis':{**receipt,'sha256':key(receipt)}}})
    lead,tail = result['full_cast']['quotation_fragments']
    assert tail['speaker']=='nora'
    assert [u['cast']['speaker'] for u in result['utterances'] if 'she said,' in u['text']]==['narrator']
    inherited = result['full_cast']['analysis'].get('inherited_continuations',{})
    if case in ('agreed','pending'):
        assert lead['speaker']=='nora' and lead['turn']==tail['turn']
        assert inherited=={first['id']:last['id']}
        assert lead['attribution_witness']['parts']==[proof]
    else:
        assert lead['speaker']==('mina' if case=='accepted_other_speaker' else None)
        assert first['id'] not in inherited


@pytest.mark.parametrize('case',['matched','possessive_mismatch','same_pronoun','stale_first','pending_reply','accepted_reply'])
def test_a_reported_acknowledgment_follows_the_verified_pronoun_turns(case):
    from audiobook.core import Block, Document, digest, key
    from audiobook.dialogue_identity import for_rules
    from audiobook.full_cast import Analysis
    from audiobook.planner import RULES

    pronoun = 'she' if case=='same_pronoun' else 'he'
    possessive = 'his' if case=='possessive_mismatch' else 'her'
    paragraphs = (
        ('first','“I will keep watch,” she said quietly.'),
        ('intervening',f'“Keep the key nearby,” {pronoun} said.'),
        ('reply',f'“Okay,” she said, folding {possessive} arms.'),
    )
    doc = Document('The gate','text','pronoun-acknowledgment',
                   [Block(block,text,{}) for block,text in paragraphs])
    config = {'roles':{'nora':{'label':'Nora'},'ivo':{'label':'Ivo'}}}
    analysis = Analysis(doc,config,shared_speech=True,source_voice_fit=17,identity_revision=for_rules(RULES))
    first,middle,reply = cast_analysis.targets(analysis)
    proof = [{'block':block,'start':0,'end':len(text),'visible_sha256':digest(text.encode())}
             for block,text in paragraphs]
    choices = {q['id']:{'parts':q['proof'],'speaker':speaker,'request_sha256':q['parts'][0]['block']}
               for q,speaker in ((first,'nora'),(middle,'ivo'),(reply,None))}
    choices[reply['id']]['attribution_review'] = {
        'proposed_speaker':'nora','reviewed_speaker':'ivo','verdict':'conflict'}
    if case=='accepted_reply':
        choices[reply['id']]['speaker'] = 'ivo'
        choices[reply['id']].pop('attribution_review')
    runs = [{'request_sha256':part['block'],'targets':[q['id']],'source':[
        {**part,'visible_sha256':digest(b'stale') if case=='stale_first' and q is first else part['visible_sha256']}
    ]} for q,part in zip((first,middle,reply),proof,strict=True)]
    if case=='pending_reply':
        del choices[reply['id']]
        runs.pop()
    receipt = {'revision':cast_analysis.REVISION,'profile':None,'source_sha256':doc.source_sha256,
               'decisions':choices,'oversized':[],'runs':runs}
    result = plan(doc,{'full_cast':{**config,'analysis':{**receipt,'sha256':key(receipt)}}})
    closing = result['full_cast']['quotation_fragments'][-1]
    assert [u['cast']['speaker'] for u in result['utterances'] if 'folding' in u['text']]==['narrator']
    if case=='matched':
        assert closing['speaker']=='nora' and closing['basis']=='cast_exchange'
        assert closing['attribution_witness']['parts']==proof
    else:
        assert closing['speaker']==('ivo' if case=='accepted_reply' else None)


@pytest.mark.parametrize('case',['matched','wrong_listener','no_resumption_cue','stale_context','accepted_remark'])
def test_a_named_nod_confirms_the_speaker_of_a_remark_between_turns(case):
    from audiobook.core import Block, Document, digest, key
    from audiobook.dialogue_identity import for_rules
    from audiobook.full_cast import Analysis
    from audiobook.planner import RULES

    listener = 'Anton' if case=='wrong_listener' else 'Mira'
    action = 'stood still' if case=='no_resumption_cue' else 'chuckled'
    paragraphs = (
        ('opening','“You made it through the pass!”'),
        ('answer','“I did,” said Mira.'),
        ('remark','“And you found the way by yourself?”'),
        ('nod',f'{listener} nodded.'),
        ('resumed',f'Then Anton {action}. “You’ll have to show me the path.”'),
    )
    doc = Document('The pass','text','named-nod-return',
                   [Block(block,text,{}) for block,text in paragraphs])
    config = {'roles':{'anton':{'label':'Anton'},'mira':{'label':'Mira'}}}
    analysis = Analysis(doc,config,shared_speech=True,source_voice_fit=17,identity_revision=for_rules(RULES))
    targets = {q['parts'][0]['block']:q for q in cast_analysis.targets(analysis)}
    choices = {q['id']:{'parts':q['proof'],'speaker':'anton' if block!='remark' else None,
                        'request_sha256':block} for block,q in targets.items()}
    remark = targets['remark']
    choices[remark['id']]['attribution_review'] = {
        'proposed_speaker':'anton','reviewed_speaker':'mira','verdict':'conflict'}
    if case=='accepted_remark':
        choices[remark['id']]['speaker'] = 'mira'
        choices[remark['id']].pop('attribution_review')
    proof = [{'block':block,'start':0,'end':len(text),'visible_sha256':digest(text.encode())}
             for block,text in paragraphs]
    runs = [{'request_sha256':p['block'],'targets':[targets[p['block']]['id']],'source':[
        {**p,'visible_sha256':digest(b'stale') if case=='stale_context' and p['block']=='resumed'
         else p['visible_sha256']}
    ]} for p in proof if p['block'] in targets]
    receipt = {'revision':cast_analysis.REVISION,'profile':None,'source_sha256':doc.source_sha256,
               'decisions':choices,'oversized':[],'runs':runs}
    result = plan(doc,{'full_cast':{**config,'analysis':{**receipt,'sha256':key(receipt)}}})
    restored = next(q for q in result['full_cast']['quotation_fragments'] if q['id']==remark['id'])
    assert [u['cast']['speaker'] for u in result['utterances'] if 'nodded.' in u['text']]==['narrator']
    if case=='matched':
        assert restored['speaker']=='anton' and restored['basis']=='cast_exchange'
        assert restored['attribution_witness']['parts']==proof
    else:
        assert restored['speaker']==('mira' if case=='accepted_remark' else None)


@pytest.mark.parametrize('case',[
    'matched','different_reviewer','different_repeated_words','different_actor','missing_context','fresh_review',
])
def test_repeated_cutoff_and_named_laughter_can_support_the_text_review(case):
    from audiobook import cast_attribution
    from audiobook.core import Block, Document, digest
    from audiobook.dialogue_identity import for_rules
    from audiobook.full_cast import Analysis
    from audiobook.planner import RULES

    cutoff = 'You were' if case=='different_repeated_words' else 'You clever'
    actor = 'Nora' if case=='different_actor' else 'Anton'
    words = f'The water reached his face. “You clever rat!” He chuckled. “{cutoff}—”'
    following = f"Then he couldn't speak anymore. From the platform, someone thought {actor} was laughing."
    doc = Document('The bridge','text','interrupted-laughter-review',[
        Block('1',words,{}),Block('2',following,{}),
    ])
    config = {'roles':{'nora':{'label':'Nora'},'anton':{'label':'Anton'}}}
    analysis = Analysis(doc,config,shared_speech=True,source_voice_fit=17,identity_revision=for_rules(RULES))
    lead,tail = cast_analysis.targets(analysis)
    if case=='fresh_review':
        def decide(prompt,schema,budget):
            payload = json.loads(prompt[1]['content'])
            votes = {}
            for slot,options in payload['witnesses'].items():
                witness, = options.values()
                assert 'He chuckled.' in witness['words'] and 'Anton was laughing' in witness['words']
                votes[slot] = {'speaker':witness['speaker'],'witness':'w1'}
            return votes,{}
        runtime = SimpleNamespace(decide=decide)
        verdicts,_ = cast_attribution.identify(runtime,cast_analysis.Passages(analysis),
                                               [(lead,'nora'),(tail,'nora')],2048)
        assert set(verdicts)=={lead['id'],tail['id']}
        assert all(review['verdict']=='recovered' and review['reviewed_speaker']=='anton'
                   and len(review['witness']['parts'])==2 for review in verdicts.values())
        return

    source = [{'block':block.id,'start':0,'end':len(block.source),
               'visible_sha256':digest(block.source.encode())} for block in doc.blocks]
    if case=='missing_context':
        source.pop()
    choices = {q['id']:{'parts':q['proof'],'speaker':None,'request_sha256':'review',
        'attribution_review':{'proposed_speaker':'nora','reviewed_speaker':'anton','verdict':'conflict'}}
        for q in (lead,tail)}
    if case=='different_reviewer':
        choices[tail['id']]['attribution_review']['reviewed_speaker'] = 'nora'
    receipt = {'revision':cast_analysis.REVISION,'source_sha256':doc.source_sha256,'profile':None,
               'decisions':choices,'runs':[{'request_sha256':'review','source':source,'targets':list(choices)}],
               'oversized':[]}
    result = plan(doc,{'full_cast':{**config,'analysis':{**receipt,'sha256':key(receipt)}}})
    quotes = result['full_cast']['quotation_fragments']
    if case=='matched':
        assert [q['speaker'] for q in quotes]==['anton','anton']
        assert quotes[0]['attribution_witness']==quotes[1]['attribution_witness']
        assert [row['cast']['speaker'] for row in result['utterances'] if 'He chuckled.' in row['text']]==['narrator']
    else:
        assert [q['speaker'] for q in quotes]==[None,None]


@pytest.mark.parametrize('case',['matched','wrong_reaction','wrong_addressee','different_prior_speaker','stale_reply'])
def test_reaction_question_uses_the_observer_and_leaves_the_answer_with_the_listener(case):
    from audiobook.core import Block, Document, digest
    from audiobook.dialogue_identity import for_rules
    from audiobook.full_cast import Analysis
    from audiobook.planner import RULES

    possessive = 'his' if case=='wrong_reaction' else 'her'
    addressee = 'Ada' if case=='wrong_addressee' else 'Mira'
    paragraphs = {
        'prior':'“We can take the path.”',
        'reaction':f'A flicker of worry passed over {possessive} face.',
        'question':'“What is it?”',
        'answer':'“Nothing,” she said quietly. “That trail is narrow.”',
        'follow':f'“I have walked it before,” he said. “I’ll stay close, {addressee}.”',
    }
    doc = Document('The trail','text','reaction-question-witness',
                   [Block(block,text,{}) for block,text in paragraphs.items()])
    config = {'roles':{'mira':{'label':'Mira'},'eli':{'label':'Eli'},'ada':{'label':'Ada'}}}
    analysis = Analysis(doc,config,shared_speech=True,source_voice_fit=17,identity_revision=for_rules(RULES))
    owners = {'prior':'mira' if case=='different_prior_speaker' else 'eli',
              'question':'mira','answer':'mira','follow':'eli'}
    choices = {}
    runs = []
    for q in cast_analysis.targets(analysis):
        block = q['parts'][0]['block']
        role = owners[block]
        identifier = q['id']
        source = {'block':block,'start':0,'end':len(paragraphs[block]),
                  'visible_sha256':digest(paragraphs[block].encode())}
        if case=='stale_reply' and block=='answer':
            source['visible_sha256'] = digest(b'stale context')
        runs.append({'request_sha256':identifier,'source':[source],'targets':[identifier]})
        choices[identifier] = {'parts':q['proof'],'speaker':role,'request_sha256':identifier,
                              'attribution_review':{'proposed_speaker':role,'reviewed_speaker':role,
                                                    'verdict':'tentative'}}
    receipt = {'revision':cast_analysis.REVISION,'source_sha256':doc.source_sha256,'profile':None,
               'decisions':choices,'runs':runs,'oversized':[]}
    result = plan(doc,{'full_cast':{**config,'analysis':{**receipt,'sha256':key(receipt)}}})
    fragments = result['full_cast']['quotation_fragments']
    question, = [q for q in fragments if q['parts'][0]['block']=='question']
    assert question['speaker']==('eli' if case=='matched' else 'mira')
    if case=='matched':
        assert question['basis']=='cast_exchange'
        assert [p['block'] for p in question['attribution_witness']['parts']]==list(paragraphs)
        assert [q['speaker'] for q in fragments if q['parts'][0]['block']=='answer']==['mira','mira']
        assert [u['cast']['speaker'] for u in result['utterances'] if 'flicker' in u['text']]==['narrator']
    else:
        assert not question.get('attribution_witness')


@pytest.mark.parametrize('case',['matched','different_speakers','stale_sibling','other_speaker_enters'])
def test_reviewed_turns_ground_the_definite_description_in_a_continuation(case):
    from audiobook.cast_tickets import recovered_speakers
    from audiobook.core import Block, Document, digest
    from audiobook.dialogue_identity import for_rules
    from audiobook.full_cast import Analysis
    from audiobook.planner import RULES

    beat = 'Elin nodded. A stranger entered.' if case=='other_speaker_enters' else 'Elin nodded. It seemed possible.'
    paragraphs = {
        'lead':'“The new trail reaches the river.”',
        'beat':beat,
        'continuation':'“We could cross before night,” the man continued. There was a short pause. “And the road is clear.”',
    }
    doc = Document('The trail','text','continued-description-with-reviewed-neighbors',
                   [Block(block,text,{}) for block,text in paragraphs.items()])
    config = {'roles':{'ivo':{'label':'Ivo'},'elin':{'label':'Elin'}}}
    analysis = Analysis(doc,config,shared_speech=True,source_voice_fit=17,identity_revision=for_rules(RULES))
    previous,tail = cast_analysis.targets(analysis)
    choices = {}
    runs = []
    owners = 'ivo','elin' if case=='different_speakers' else 'ivo'
    for q,role in zip((previous,tail),owners,strict=True):
        block = q['parts'][0]['block']
        identifier = q['id']
        wording = paragraphs[block]
        visible_sha = digest(b'stale') if case=='stale_sibling' and q is tail else digest(wording.encode())
        source = {'block':block,'start':0,'end':len(wording),'visible_sha256':visible_sha}
        runs.append({'request_sha256':identifier,'source':[source],'targets':[identifier]})
        choices[identifier] = {'parts':q['proof'],'speaker':role,'request_sha256':identifier,
                              'attribution_review':{'proposed_speaker':role,'reviewed_speaker':role,'verdict':'tentative'}}
    receipt = {'revision':cast_analysis.REVISION,'source_sha256':doc.source_sha256,'profile':None,
               'decisions':choices,'runs':runs,'oversized':[]}
    result = plan(doc,{'full_cast':{**config,'analysis':{**receipt,'sha256':key(receipt)}}})
    cast = result['full_cast']
    roles = {r['id']:r['label'] for r in cast['roles']}
    _,quote,tail = cast['quotation_fragments']
    assert tail['speaker']==owners[-1]
    assert roles[quote['speaker']]==('Ivo' if case=='matched' else 'the man')
    if case=='matched':
        assert quote['basis']=='cast_exchange'
        assert [part['block'] for part in quote['attribution_witness']['parts']]==list(paragraphs)
        assert [u['cast']['speaker'] for u in result['utterances'] if 'the man continued.' in u['text']]==['narrator']
        assert quote['id'] in cast['analysis']['applied'] and quote['id'] not in choices
        job = {'id':'fixture','revision':1,'document':doc.json(),'plan':result}
        assert recovered_speakers(job)==[]


@pytest.mark.parametrize('case',['confirmed','different_reaction','review_window_ends_early'])
def test_permission_exchange_can_ground_both_conflicted_speaker_choices(case):
    from audiobook.core import Block, Document, digest
    from audiobook.dialogue_identity import for_rules
    from audiobook.full_cast import Analysis
    from audiobook.planner import RULES

    pronoun = 'He' if case=='different_reaction' else 'She'
    paragraphs = {
        'offer':'“I’m offering my help.”',
        'consideration':'“…” He wondered whether she could carry the load—',
        'appeal':'She rolled her eyes. “Are you going to carry it all yourself—"',
        'permission':'"Okay, you can come along," said Ivo hastily.',
        'relief':f'{pronoun} beamed. "Great!"',
    }
    doc = Document('The camp','text','permission-after-frozen-decision',
                   [Block(block,text,{}) for block,text in paragraphs.items()])
    config = {'roles':{name.casefold():{'label':name} for name in ('Mira','Ivo','Nora')}}
    analysis = Analysis(doc,config,shared_speech=True,source_voice_fit=17,identity_revision=for_rules(RULES))
    choices = {}
    for q in cast_analysis.targets(analysis):
        block = q['parts'][0]['block']
        if block=='consideration':
            continue
        offered = block=='offer'
        choices[q['id']] = {'parts':q['proof'],'speaker':'mira' if offered else None,'request_sha256':'review',
            'attribution_review':{'proposed_speaker':'mira','reviewed_speaker':'mira' if offered else 'nora',
                                  'verdict':'tentative' if offered else 'conflict'}}
    assert len(choices)==3
    source = [{'block':b.id,'start':0,'end':len(b.source),'visible_sha256':digest(b.source.encode())}
              for b in doc.blocks]
    if case=='review_window_ends_early':
        source.pop()
    receipt = {'revision':cast_analysis.REVISION,'source_sha256':doc.source_sha256,'profile':None,
               'decisions':choices,'runs':[{'request_sha256':'review','source':source,'targets':list(choices)}],
               'oversized':[]}
    result = plan(doc,{'full_cast':{**config,'analysis':{**receipt,'sha256':key(receipt)}}})
    _,consideration,appeal,permission,relief = result['full_cast']['quotation_fragments']
    assert consideration['speaker'] is None and permission['speaker']=='ivo'
    if case=='confirmed':
        assert [q['speaker'] for q in (appeal,relief)]==['mira','mira']
        assert appeal['attribution_witness']==relief['attribution_witness']
        assert [p['block'] for p in appeal['attribution_witness']['parts']]==list(paragraphs)
    else:
        assert [q['speaker'] for q in (appeal,relief)]==[None,None]


@pytest.mark.parametrize('case',[
    'confirmed','same_pronoun','different_questioner','window_without_question','unreviewed','substantive_afterthought',
])
def test_named_questioner_and_shared_muttered_tag_can_resolve_a_colloquial_reply(case):
    from audiobook.core import Block, Document, digest
    from audiobook.dialogue_identity import for_rules
    from audiobook.full_cast import Analysis
    from audiobook.planner import RULES

    pronoun = 'He' if case=='same_pronoun' else 'She'
    interjection = 'I feel much better already.' if case=='substantive_afterthought' else 'Ah…'
    paragraphs = {
        'question':f'“Does the water feel warm?” said Mira, grinning. {pronoun} stepped closer. “{interjection}”',
        'response':'"Yeah," he muttered, “You can feel it right away."',
    }
    doc = Document('The pool','text','colloquial-reply-to-a-named-question',
                   [Block(block,text,{}) for block,text in paragraphs.items()])
    config = {'roles':{name.casefold():{'label':name} for name in ('Mira','Ivo','Nora')}}
    analysis = Analysis(doc,config,shared_speech=True,source_voice_fit=17,identity_revision=for_rules(RULES))
    first,last = [q for q in cast_analysis.targets(analysis) if q['parts'][0]['block']=='response']
    proof = {block:{'block':block,'start':0,'end':len(text),'visible_sha256':digest(text.encode())}
             for block,text in paragraphs.items()}
    choices = {last['id']:{'parts':last['proof'],'speaker':'ivo','request_sha256':'continuation'}}
    runs = [{'request_sha256':'continuation','targets':[last['id']],'source':list(proof.values())}]
    if case!='unreviewed':
        other = 'nora' if case=='different_questioner' else 'mira'
        choices[first['id']] = {'parts':first['proof'],'speaker':None,'request_sha256':'reply',
            'attribution_review':{'proposed_speaker':'ivo','reviewed_speaker':other,'verdict':'conflict'}}
        window = [proof['response']] if case=='window_without_question' else list(proof.values())
        runs.append({'request_sha256':'reply','targets':[first['id']],'source':window})
    receipt = {'revision':cast_analysis.REVISION,'profile':None,'source_sha256':doc.source_sha256,
               'decisions':choices,'runs':runs,'oversized':[]}
    result = plan(doc,{'full_cast':{**config,'analysis':{**receipt,'sha256':key(receipt)}}})
    *_,lead,tail = result['full_cast']['quotation_fragments']
    assert tail['speaker']=='ivo'
    tag, = [u for u in result['utterances'] if 'he muttered' in u['text']]
    assert tag['cast']['speaker']=='narrator'
    if case in ('confirmed','unreviewed'):
        assert lead['speaker']=='ivo' and lead['turn']==tail['turn']
        assert result['full_cast']['analysis']['inherited_continuations']=={first['id']:last['id']}
        parts = list(proof.values()) if case=='confirmed' else [proof['response']]
        assert lead['attribution_witness']['parts']==parts
    else:
        assert lead['speaker'] is None


@pytest.mark.parametrize('case',['same_actor','different_gesture','witnessed_competing_speaker'])
def test_verified_report_can_anchor_new_exact_quotes_around_a_demonstration(case):
    from audiobook.core import Block, Document, digest, key
    from audiobook.dialogue_identity import for_rules
    from audiobook.full_cast import Analysis
    from audiobook.planner import RULES

    gesture = 'he raised his fists.' if case=='different_gesture' else 'she raised her fists.'
    pickup = '"Grr! … that is the idea?"'
    text = f'"I can show you," she explained, “Like this…" {gesture} {pickup}'
    doc = Document('Story','text','reviewed-demonstration',[Block('speech',text,{})])
    config = {'roles':{'mira':{'label':'Mira'},'nora':{'label':'Nora'}}}
    raw = Analysis(doc,config,shared_speech=True,source_voice_fit=17,identity_revision=for_rules(RULES))
    lead,broken,tail = cast_analysis.targets(raw)
    source = {'block':'speech','start':0,'end':len(text),'visible_sha256':digest(text.encode())}
    decisions = {lead['id']:{'parts':lead['proof'],'speaker':'mira','request_sha256':'speech'}}
    if case=='witnessed_competing_speaker':
        decisions[tail['id']] = {'parts':tail['proof'],'speaker':'nora','request_sha256':'speech',
                                 'attribution_review':{'verdict':'supported','proposed_speaker':'nora',
                                                       'reviewed_speaker':'nora','witness':source}}
    receipt = {'revision':cast_analysis.REVISION,'profile':None,'source_sha256':doc.source_sha256,
               'decisions':decisions,'oversized':[],'runs':[
                   {'request_sha256':'speech','targets':list(decisions),'source':[source]}]}
    after = plan(doc,{'full_cast':{**config,'analysis':{**receipt,'sha256':key(receipt)}}})
    first,middle,last = after['full_cast']['quotation_fragments']
    assert first['speaker']=='mira'
    if case=='same_actor':
        for q,target in ((middle,broken),(last,tail)):
            assert q['speaker']=='mira' and q['attribution_witness']['parts']==[source]
            assert target['id'] not in after['full_cast']['analysis'].get('pending_attributions',())
        assert actor_rows(after,gesture)==['Narrator']
        assert actor_rows(after,pickup)==['Mira']
    else:
        assert middle['speaker'] is None
        assert last['speaker']==('nora' if case=='witnessed_competing_speaker' else None)


@pytest.mark.parametrize('case',['covered_conflict','missing_context','no_matching_contender'])
def test_saved_ability_question_recovers_the_named_respondent_when_the_window_supports_it(case):
    from audiobook.core import Block, Document, digest, key
    from audiobook.dialogue_identity import for_rules
    from audiobook.full_cast import Analysis
    from audiobook.planner import RULES

    lead = 'Mira was amused when he tried—“I already packed the other one.”'
    question = '“Could you open the latch?”'
    spoken = '“No, I tried. Picking locks is not my specialty. That is yours.”'
    reply = f'She hesitated. {spoken}'
    strings = (lead,question,reply)
    doc = Document('Story','text','reviewed-ability-contrast',[Block(str(i),row,{}) for i,row in enumerate(strings)])
    config = {'roles':{name.lower():{'label':name} for name in ('Mira','Finn','Nora')}}
    raw = Analysis(doc,config,shared_speech=True,source_voice_fit=17,identity_revision=for_rules(RULES))
    anchor,ask,target = cast_analysis.targets(raw)
    context = [{'block':str(i),'start':0,'end':len(row),'visible_sha256':digest(row.encode())}
               for i,row in enumerate(strings)]
    proposed = 'finn' if case=='no_matching_contender' else 'mira'
    decisions = {
        anchor['id']:{'parts':anchor['proof'],'speaker':'mira','request_sha256':'context'},
        ask['id']:{'parts':ask['proof'],'speaker':'finn','request_sha256':'context'},
        target['id']:{'parts':target['proof'],'speaker':None,'request_sha256':'target',
                      'attribution_review':{'verdict':'conflict','proposed_speaker':proposed,
                                            'reviewed_speaker':'nora'}},
    }
    receipt = {'revision':cast_analysis.REVISION,'profile':None,'source_sha256':doc.source_sha256,
               'decisions':decisions,'oversized':[],'runs':[
                   {'request_sha256':'context','targets':[anchor['id'],ask['id']],'source':context},
                   {'request_sha256':'target','targets':[target['id']],
                    'source':context[1:] if case=='missing_context' else context}]}
    result = plan(doc,{'full_cast':{**config,'analysis':{**receipt,'sha256':key(receipt)}}})
    *_,chosen = result['full_cast']['quotation_fragments']
    audit = result['full_cast']['analysis']
    if case=='covered_conflict':
        assert chosen['speaker']=='mira' and chosen['basis']=='cast_exchange'
        assert chosen['attribution_witness']['parts']==context
        assert actor_rows(result,spoken)==['Mira']
        assert actor_rows(result,'She hesitated.')==['Narrator']
        assert not any(row['fragment']==chosen['id'] for row in audit.get('attribution_flags',()))
    else:
        assert chosen['speaker'] is None
        assert any(row['fragment']==chosen['id'] for row in audit['attribution_flags'])


@pytest.mark.parametrize('case',['complete','third_voice','separate_topic','missing_witness'])
def test_explanation_uses_confirmed_partners_before_resolving_model_conflicts(case):
    from audiobook.core import Block, Document, digest, key
    from audiobook.dialogue_identity import for_rules
    from audiobook.full_cast import Analysis
    from audiobook.planner import RULES

    topic = 'My license' if case=='separate_topic' else 'My training'
    invitation = '“Watch,” she said, smiling. “Let me demonstrate with the short rope.”'
    strings = [
        '“Can you carry the rack?”',
        'She hesitated. “I can manage the smaller one.”',
        'The rope looked frayed, he thought. Come to think of it—“How did you tie that rope?”',
        '“I used my sailing knot. The figure eight keeps it closed.”',
        '“Figure eight?”',
        '“Exactly,” she replied.',
        '“Ah,” he said. “How did you learn it?”',
        '“I learned through my training. Practice was the important part, right?”',
        'He had been hoping for a shortcut. “…”',
        '“'+topic+' helped too. I needed it before I could work on the ferry.”',
        '“Is there a difference?”',
        '“The older method is much easier. I can—” She paused.',
        invitation,
        'He frowned. “Really?”',
    ]
    doc = Document('Workshop','text','two-voice-explanation',[
        Block(str(i),row,{}) for i,row in enumerate(strings)
    ])
    config = {'roles':{name.lower():{'label':name} for name in ('Mira','Finn','Nora')}}
    raw = Analysis(doc,config,shared_speech=True,source_voice_fit=17,identity_revision=for_rules(RULES))
    context = [{'block':str(i),'start':0,'end':len(line),'visible_sha256':digest(line.encode())}
               for i,line in enumerate(strings)]
    trusted = {0:'finn',1:'mira',10:'finn',13:'finn'}
    if case=='third_voice':
        trusted[5] = 'nora'
    roles = ('finn','mira','finn','mira','finn','mira','finn','mira',None,'mira',
             'finn','mira','mira','finn')
    decisions = {}
    for target in cast_analysis.targets(raw):
        i = int(target['parts'][0]['block'])
        who = trusted.get(i)
        choice = {'speaker':who,'parts':target['proof'],'request_sha256':'dialogue'}
        if i not in trusted and roles[i]:
            choice['attribution_review'] = {'verdict':'conflict','proposed_speaker':roles[i],
                                            'reviewed_speaker':'nora'}
        decisions[target['id']] = choice
    if case=='missing_witness':
        context = context[1:]
    receipt = {'revision':cast_analysis.REVISION,'profile':None,'source_sha256':doc.source_sha256,
               'decisions':decisions,'oversized':[],'runs':[
                   {'request_sha256':'dialogue','targets':list(decisions),'source':context}]}
    result = plan(doc,{'full_cast':{**config,'analysis':{**receipt,'sha256':key(receipt)}}})
    quotes = result['full_cast']['quotation_fragments']
    if case=='complete':
        assert all(q['speaker']==roles[int(q['parts'][0]['block'])] for q in quotes)
        assert actor_rows(result,'she replied.')==['Narrator']
        assert actor_rows(result,'he said.')==['Narrator']
        assert actor_rows(result,'She paused.')==['Narrator']
        assert actor_rows(result,'she said, smiling.')==['Narrator']
        assert actor_rows(result,'He had been hoping for a shortcut. “…”')==['Narrator']
    else:
        assert all(q['speaker']==trusted.get(int(q['parts'][0]['block'])) for q in quotes)


@pytest.mark.parametrize('case',['consistent','wrong_possessive','different_speaker'])
def test_conditions_remain_with_the_inviter_after_a_mixed_quote_repair(case):
    from audiobook.core import Block, Document, digest, key
    from audiobook.dialogue_identity import for_rules
    from audiobook.full_cast import Analysis
    from audiobook.planner import RULES

    wait,rule,warning = '"Hold on!”','"Use only one hand."','"If I stumble, you have to catch it."'
    glance = 'He watched his grip carefully.' if case=='wrong_possessive' else 'He watched her grip carefully.'
    strings = ('“Let me show you how to carry it,” he said.','She blinked. “Really?”',
               f'{wait} he added nervously. {rule} {glance} {warning}','“I’ll be careful,” she said.')
    doc = Document('Workshop','text','carrying-the-case',[
        Block(str(i),line,{}) for i,line in enumerate(strings)
    ])
    config = {'roles':{name.lower():{'label':name} for name in ('Finn','Mira','Nora')}}
    raw = Analysis(doc,config,shared_speech=True,source_voice_fit=17,identity_revision=for_rules(RULES))
    context = [{'block':str(i),'start':0,'end':len(line),'visible_sha256':digest(line.encode())}
               for i,line in enumerate(strings)]
    decisions = {}
    for target in cast_analysis.targets(raw):
        part, = target['parts']
        if part['block'] in ('0','1','3'):
            owner = 'finn' if part['block']=='0' else 'mira'
        elif case=='different_speaker' and part['start']==0:
            owner = 'nora'
        else:
            continue
        decisions[target['id']] = {'speaker':owner,'parts':target['proof'],'request_sha256':'conditions'}
    receipt = {'revision':cast_analysis.REVISION,'profile':None,'source_sha256':doc.source_sha256,
               'decisions':decisions,'oversized':[],'runs':[
                   {'request_sha256':'conditions','targets':list(decisions),'source':context}]}
    result = plan(doc,{'full_cast':{**config,'analysis':{**receipt,'sha256':key(receipt)}}})
    quotes = [q for q in result['full_cast']['quotation_fragments'] if q['parts'][0]['block']=='2']
    assert [strings[2][p['start']:p['end']] for q in quotes for p in q['parts']]==[wait,rule,warning]
    if case=='consistent':
        assert [q['speaker'] for q in quotes]==['finn']*3
        assert all(q['attribution_witness']['parts']==context for q in quotes)
        assert actor_rows(result,glance)==['Narrator']
        assert actor_rows(result,'he added nervously.')==['Narrator']
        assert not set(q['id'] for q in quotes)&set(result['full_cast']['analysis'].get('pending_attributions',()))
    else:
        assert [q['speaker'] for q in quotes]==['nora' if case=='different_speaker' else None,None,None]


@pytest.mark.parametrize('interruption',[False,True])
def test_reciprocal_instructions_and_outcry_require_a_continuous_pair(interruption):
    from audiobook.core import Block, Document, digest, key
    from audiobook.dialogue_identity import for_rules
    from audiobook.full_cast import Analysis
    from audiobook.planner import RULES

    outcry = '"Ouch!” she cried out, staggering back, holding her arm. She fell onto the seat.'
    strings = (
        '“I’ll go slowly,” he said.', '“Just tap me,” she said.',
        'A volunteer entered the room.' if interruption else 'She leaned toward him.',
        'He stopped his hand a finger from her shoulder. The rope went slack.',
        '“Where are you going?” He said. “Move.”',
        '“No, don’t stop,” she said. “Go on—”',
        'He pushed her with his other hand. The seat creaked.',outcry,'"…"',
    )
    doc = Document('Workshop','text','interrupted-instructions',[
        Block(str(i),line,{}) for i,line in enumerate(strings)
    ])
    config = {'roles':{name.lower():{'label':name} for name in ('Finn','Mira','Nora')}}
    raw = Analysis(doc,config,shared_speech=True,source_voice_fit=17,identity_revision=for_rules(RULES))
    context = [{'block':str(i),'start':0,'end':len(line),'visible_sha256':digest(line.encode())}
               for i,line in enumerate(strings)]
    decisions = {}
    for target in cast_analysis.targets(raw):
        part, = target['parts']
        i = int(part['block'])
        if i in (0,1):
            owner = 'finn' if i==0 else 'mira'
            decisions[target['id']] = {'speaker':owner,'parts':target['proof'],'request_sha256':'dialogue'}
        elif i in (4,5,7):
            owner = 'finn' if i==4 else 'mira'
            decisions[target['id']] = {'speaker':None,'parts':target['proof'],'request_sha256':'dialogue',
                                       'attribution_review':{'verdict':'conflict','proposed_speaker':owner,
                                                             'reviewed_speaker':'nora'}}
    receipt = {'revision':cast_analysis.REVISION,'profile':None,'source_sha256':doc.source_sha256,
               'decisions':decisions,'oversized':[],'runs':[
                   {'request_sha256':'dialogue','targets':list(decisions),'source':context}]}
    result = plan(doc,{'full_cast':{**config,'analysis':{**receipt,'sha256':key(receipt)}}})
    expected = {'4':['finn','finn'],'5':['mira','mira'],'7':['mira'],'8':[None]}
    for block,owners in expected.items():
        quotes = [q for q in result['full_cast']['quotation_fragments'] if q['parts'][0]['block']==block]
        assert [q['speaker'] for q in quotes]==([None]*len(owners) if interruption else owners)
    assert all(u['cast']['speaker']=='narrator' for u in result['utterances'] if 'staggering back' in u['text'])


@pytest.mark.parametrize('case',['confirmed','no_partner','third_party','unrelated_gesture'])
def test_same_speaker_reassurance_and_refusal_require_distinct_printed_witnesses(case):
    from audiobook.core import Block, Document, digest, key
    from audiobook.dialogue_identity import for_rules
    from audiobook.full_cast import Analysis
    from audiobook.planner import RULES

    gesture = ('She folded her arms and waited.' if case=='unrelated_gesture'
               else 'She flashed him a tentative smile as if to prove it.')
    setup = f'"Right,” she said, "I’m fine." {gesture} "Let’s try it once more—"'
    refusal = '"No,” he said, "we are finished."'
    retry = 'He turned away and reached for the ladder. She looked back at him. "Do it again!"'
    strings = (setup,refusal,'“Come on!”',retry,
               'Another engineer entered.' if case=='third_party' else 'He sighed.',
               '“Fine,” he said quietly.')
    doc = Document('Workshop','text','renewed-offer',[Block(str(i),line,{}) for i,line in enumerate(strings)])
    config = {'roles':{'finn':{'label':'Finn'},'mira':{'label':'Mira'}}}
    raw = Analysis(doc,config,shared_speech=True,source_voice_fit=17,identity_revision=for_rules(RULES))
    context = [{'block':str(i),'start':0,'end':len(line),'visible_sha256':digest(line.encode())}
               for i,line in enumerate(strings)]
    decisions = {}
    for target in cast_analysis.targets(raw):
        part, = target['parts']
        owner = None
        if part['block']=='0' and setup[part['start']:part['end']].startswith('"Let’s'):
            owner = 'mira'
        elif part['block']=='5' and case!='no_partner':
            owner = 'finn'
        if owner:
            decisions[target['id']] = {'speaker':owner,'parts':target['proof'],'request_sha256':'dialogue'}
    receipt = {'revision':cast_analysis.REVISION,'profile':None,'source_sha256':doc.source_sha256,
               'decisions':decisions,'oversized':[],'runs':[
                   {'request_sha256':'dialogue','targets':list(decisions),'source':context}]}
    result = plan(doc,{'full_cast':{**config,'analysis':{**receipt,'sha256':key(receipt)}}})
    restored = case=='confirmed'
    expected = {'0':[None,None,'mira'] if case=='unrelated_gesture' else ['mira']*3,
                '1':['finn','finn'] if restored else [None,None],
                '2':[None],'3':['mira'] if restored else [None]}
    for block,owners in expected.items():
        quotes = [q for q in result['full_cast']['quotation_fragments'] if q['parts'][0]['block']==block]
        assert [q['speaker'] for q in quotes]==owners
    assert [u['cast']['label'] for u in result['utterances'] if gesture in u['text']]==['Narrator']
    if restored:
        assert actor_rows(result,'he said,')==['Narrator']
        assert [u['cast']['label'] for u in result['utterances'] if 'She looked back at him.' in u['text']]==['Narrator']


@pytest.mark.parametrize('case',['matched','different_request','unverified_partner','new_participant'])
def test_rephrased_action_request_uses_both_confirmed_voices_and_the_printed_action(case):
    from audiobook.core import Block, Document, digest, key
    from audiobook.dialogue_identity import for_rules
    from audiobook.full_cast import Analysis
    from audiobook.planner import RULES

    action = 'Then pull faster.' if case=='different_request' else 'Then push faster.'
    setup = 'Nora entered the workshop.' if case=='new_participant' else 'The wheels were pointing another way.'
    urge = 'He had another go. “Keep going,” she said, grinning. “Is that as far as you can go?”'
    strings = (
        '“I can hold it,” she said.',setup,'“Good,” he said.',urge,
        'He tried to push her forward, but the trolley kept going another way.',
        '“Is that all? Push me!”',
        'He exhaled. “Please ask me to push faster if that is what you want. I can manage that.”',
        f'She gave him a look. “All right,” she said. “{action}”',
    )
    doc = Document('Workshop','text','rephrased-action-request',[
        Block(str(i),line,{}) for i,line in enumerate(strings)
    ])
    config = {'roles':{'finn':{'label':'Finn'},'mira':{'label':'Mira'},'nora':{'label':'Nora'}}}
    raw = Analysis(doc,config,shared_speech=True,source_voice_fit=17,identity_revision=for_rules(RULES))
    context = [{'block':str(i),'start':0,'end':len(line),'visible_sha256':digest(line.encode())}
               for i,line in enumerate(strings)]
    trusted = {'0':'mira'}
    if case!='unverified_partner':
        trusted['2'] = 'finn'
    decisions = {}
    for target in cast_analysis.targets(raw):
        part, = target['parts']
        if (owner:=trusted.get(part['block'])):
            decisions[target['id']] = {'speaker':owner,'parts':target['proof'],'request_sha256':'dialogue'}
    receipt = {'revision':cast_analysis.REVISION,'profile':None,'source_sha256':doc.source_sha256,
               'decisions':decisions,'oversized':[],'runs':[{'request_sha256':'dialogue',
                                                            'targets':list(decisions),'source':context}]}
    result = plan(doc,{'full_cast':{**config,'analysis':{**receipt,'sha256':key(receipt)}}})
    expected = {'3':['mira','mira'],'5':['mira'],'6':['finn'],'7':['mira','mira']}
    for block,owners in expected.items():
        selected = [q for q in result['full_cast']['quotation_fragments'] if q['parts'][0]['block']==block]
        assert [q['speaker'] for q in selected]==(owners if case=='matched' else [None]*len(owners))
        if case=='matched':
            assert all(q['attribution_witness']['parts']==context for q in selected)
    if case=='matched':
        assert actor_rows(result,'He exhaled.')==['Narrator']
        assert actor_rows(result,'she said, grinning.')==['Narrator']
        assert actor_rows(result,'She gave him a look.')==['Narrator']


@pytest.mark.parametrize('case',['repeated','changed_cue','new_participant','display','changed_actor','missing_actor'])
def test_repeated_guidance_and_questions_after_a_display_require_printed_source_links(case):
    from audiobook.core import Block, Document, digest, key
    from audiobook.dialogue_identity import for_rules
    from audiobook.full_cast import Analysis
    from audiobook.planner import RULES

    if case in ('repeated','changed_cue','new_participant'):
        last_cue = 'Slower' if case=='changed_cue' else 'Faster'
        bridge = 'Nora entered the workshop.' if case=='new_participant' else 'He steadied the cart.'
        strings = (
            '“Okay,” she said. “Then pull faster.”',
            'His next try lifted the cart clear. She was smiling at him. “Faster!”',
            bridge,'“Use the ramp if you want,” she said softly. So he did. The wheels turned.',
            'He watched the ropes.',f'“{last_cue},” she called.',
            'He groaned. “Why are you rushing it?”',
        )
        trusted = {'0':'mira','6':'finn'}
        expected = {'1':['mira'],'3':['mira'],'5':['mira']}
    else:
        display = ('He raised his hands as if to say, look at me. He looked pleased.' if case=='changed_actor'
                   else 'She raised her hands as if to say, look at me. She looked pleased.')
        strings = (
            '“Faster,” she insisted.','He blinked. “Why are you doing that?”',
            '“…Sorry,” she said, cringing. “Let me show you. See?”',display,
            '“Fair enough. What else can you show?”',
            'She considered it. “How much do you want to see?”',
        )
        trusted = {'1':'finn'} if case=='missing_actor' else {'0':'mira','1':'finn'}
        expected = {'2':['mira','mira'],'4':['finn'],'5':['mira']}
    doc = Document('Workshop','text','printed-guidance-and-display',[
        Block(str(i),line,{}) for i,line in enumerate(strings)
    ])
    config = {'roles':{'mira':{'label':'Mira'},'finn':{'label':'Finn'},'nora':{'label':'Nora'}}}
    raw = Analysis(doc,config,shared_speech=True,source_voice_fit=17,identity_revision=for_rules(RULES))
    context = [{'block':str(i),'start':0,'end':len(line),'visible_sha256':digest(line.encode())}
               for i,line in enumerate(strings)]
    decisions = {}
    for target in cast_analysis.targets(raw):
        part, = target['parts']
        if owner:=trusted.get(part['block']):
            decisions[target['id']] = {'speaker':owner,'parts':target['proof'],'request_sha256':'dialogue'}
    receipt = {'revision':cast_analysis.REVISION,'profile':None,'source_sha256':doc.source_sha256,
               'decisions':decisions,'oversized':[],'runs':[{'request_sha256':'dialogue',
                                                            'targets':list(decisions),'source':context}]}
    result = plan(doc,{'full_cast':{**config,'analysis':{**receipt,'sha256':key(receipt)}}})
    recovered = case in ('repeated','display')
    for block,owners in expected.items():
        quotes = [q for q in result['full_cast']['quotation_fragments'] if q['parts'][0]['block']==block]
        assert [q['speaker'] for q in quotes]==(owners if recovered else [None]*len(owners))
        if recovered:
            assert all(q['attribution_witness']['parts']==context for q in quotes)
    if case=='display':
        assert actor_rows(result,display)==['Narrator']
        assert actor_rows(result,'She considered it.')==['Narrator']


@pytest.mark.parametrize('case',['percentage','fraction','vague_amount','different_actor','unverified_listener'])
def test_display_amount_follows_the_confirmed_listener_and_the_demonstrators_action(case):
    from audiobook.cast_tickets import source_target
    from audiobook.core import Block, Document, digest, key
    from audiobook.dialogue_identity import for_rules
    from audiobook.full_cast import Analysis
    from audiobook.planner import RULES

    quantity = {'fraction':'“Show me half. For now.”','vague_amount':'“Do whatever looks best.”'}.get(
        case,'"Give me 25%. To start with.”')
    movement = ('He nodded at her. Then he raised his hand.' if case=='different_actor'
                else 'She nodded at him. Then she raised her hand.')
    strings = ('“Could you show me the routine?”','She considered it. “How much would you like to see?”',
               quantity,movement)
    doc = Document('Workshop','text','display-amount',[Block(str(i),line,{}) for i,line in enumerate(strings)])
    config = {'roles':{'mira':{'label':'Mira'},'finn':{'label':'Finn'}}}
    raw = Analysis(doc,config,shared_speech=True,source_voice_fit=17,identity_revision=for_rules(RULES))
    context = [{'block':str(i),'start':0,'end':len(line),'visible_sha256':digest(line.encode())}
               for i,line in enumerate(strings)]
    trusted = {'1':'mira'} if case=='unverified_listener' else {'0':'finn','1':'mira'}
    decisions = {}
    for target in cast_analysis.targets(raw):
        part, = target['parts']
        if owner:=trusted.get(part['block']):
            decisions[target['id']] = {'speaker':owner,'parts':target['proof'],'request_sha256':'dialogue'}
    receipt = {'revision':cast_analysis.REVISION,'profile':None,'source_sha256':doc.source_sha256,
               'decisions':decisions,'oversized':[],'runs':[{'request_sha256':'dialogue',
                                                            'targets':list(decisions),'source':context}]}
    result = plan(doc,{'full_cast':{**config,'analysis':{**receipt,'sha256':key(receipt)}}})
    *_,reply = result['full_cast']['quotation_fragments']
    owner = 'finn' if case in ('percentage','fraction') else None
    assert reply['speaker']==owner and reply['parts']==[{'block':'2','start':0,'end':len(quantity)}]
    if owner:
        assert reply['attribution_witness']['parts']==context
        match = source_target({'document':doc.json(),'plan':result},f'2:0:{len(quantity)}')
        assert match['speaker']=='finn' and match['parts'][0]['text']==quantity
    assert actor_rows(result,movement)==['Narrator']


@pytest.mark.parametrize('case',['continuous','different_exit_actor','different_onlooker','different_topic','unverified_assent'])
def test_exit_dialogue_requires_a_named_onlooker_and_a_verified_reply(case):
    from audiobook.core import Block, Document, digest, key
    from audiobook.dialogue_identity import for_rules
    from audiobook.full_cast import Analysis
    from audiobook.planner import RULES

    departure = 'He climbed out, coughing.' if case=='different_exit_actor' else 'She climbed out, coughing.'
    name = 'Nora' if case=='different_onlooker' else 'Finn'
    topic = 'That' if case=='different_topic' else 'It'
    facing = f'She faced {name} with his arms folded.'
    strings = (departure,f'{facing} “Didn’t expect that. You escaped fast.”',
               f'“It was a good lock,” she said. “{topic} felt solid. Was it supposed to scare me?”',
               '“More or less.”')
    doc = Document('Workshop','text','exit-and-onlooker',[Block(str(i),line,{}) for i,line in enumerate(strings)])
    config = {'roles':{label.lower():{'label':label} for label in ('Mira','Finn','Nora')}}
    raw = Analysis(doc,config,shared_speech=True,source_voice_fit=17,identity_revision=for_rules(RULES))
    context = [{'block':str(i),'start':0,'end':len(line),'visible_sha256':digest(line.encode())}
               for i,line in enumerate(strings)]
    decisions = {}
    for target in cast_analysis.targets(raw):
        part, = target['parts']
        owner = None
        if part['block']=='2' and part['start']>0:
            owner = 'mira'
        elif part['block']=='3' and case!='unverified_assent':
            owner = 'finn'
        if owner:
            decisions[target['id']] = {'speaker':owner,'parts':target['proof'],'request_sha256':'dialogue'}
    receipt = {'revision':cast_analysis.REVISION,'profile':None,'source_sha256':doc.source_sha256,
               'decisions':decisions,'oversized':[],'runs':[{'request_sha256':'dialogue',
                                                            'targets':list(decisions),'source':context}]}
    result = plan(doc,{'full_cast':{**config,'analysis':{**receipt,'sha256':key(receipt)}}})
    remark,lead,tail,assent = result['full_cast']['quotation_fragments']
    assert tail['speaker']=='mira'
    assert assent['speaker']==(None if case=='unverified_assent' else 'finn')
    if case=='continuous':
        assert (remark['speaker'],lead['speaker'])==('finn','mira')
        assert all(q['attribution_witness']['parts']==context for q in (remark,lead))
        assert actor_rows(result,'she said.')==['Narrator']
    else:
        assert remark['speaker'] is None and lead['speaker'] is None
    assert [u['cast']['speaker'] for u in result['utterances'] if facing in u['text']]==['narrator']


@pytest.mark.parametrize('case',['same_performer','independent_creature','no_return','unverified_observer'])
def test_altered_form_keeps_the_performers_role_only_through_a_witnessed_return(case):
    from audiobook.core import Block, Document, digest, key
    from audiobook.dialogue_identity import for_rules
    from audiobook.full_cast import Analysis
    from audiobook.planner import RULES

    change = ('She called a great owl to her.' if case=='independent_creature'
              else 'She snapped her fingers, and she began to change.')
    restore = ('She dismissed the owl and laughed.' if case=='no_return'
               else 'She changed back into her usual form.')
    words = '"Who wakes me!” it asked in a voice like grinding stone. "Are you listening?" The owl sounded curious.'
    strings = (
        '“Could it fool me?” he asked.',f'“Watch,” she said. {change}',
        'Her face elongated. Her eyes glowed and her mouth became a beak. '
        'A great owl stood before him. He knew it was an illusion.',
        words,'“I thought so,” he offered.','The owl looked pleased. “It usually works.”',
        f'{restore} “Glad that worked.”',
    )
    doc = Document('The illusion','text','performed-appearance',[
        Block(str(i),line,{}) for i,line in enumerate(strings)
    ])
    config = {'roles':{'mira':{'label':'Mira'},'finn':{'label':'Finn'}}}
    raw = Analysis(doc,config,shared_speech=True,source_voice_fit=17,identity_revision=for_rules(RULES))
    context = [{'block':str(i),'start':0,'end':len(line),'visible_sha256':digest(line.encode())}
               for i,line in enumerate(strings)]
    trusted = {'1':'mira','5':'mira','6':'mira'}
    if case!='unverified_observer':
        trusted['0'] = 'finn'
    decisions = {}
    for target in cast_analysis.targets(raw):
        part, = target['parts']
        if owner:=trusted.get(part['block']):
            decisions[target['id']] = {'speaker':owner,'parts':target['proof'],'request_sha256':'dialogue'}
    receipt = {'revision':cast_analysis.REVISION,'profile':None,'source_sha256':doc.source_sha256,
               'decisions':decisions,'oversized':[],'runs':[{'request_sha256':'dialogue',
                                                            'targets':list(decisions),'source':context}]}
    result = plan(doc,{'full_cast':{**config,'analysis':{**receipt,'sha256':key(receipt)}}})
    quotes = [q for q in result['full_cast']['quotation_fragments'] if q['parts'][0]['block'] in ('3','4')]
    assert [q['speaker'] for q in quotes]==(['mira','mira','finn'] if case=='same_performer' else [None]*3)
    if case=='same_performer':
        assert all(q['attribution_witness']['parts']==context for q in quotes)
        assert all(u['cast']['speaker']=='narrator' for u in result['utterances'] if 'like grinding stone' in u['text'])


@pytest.mark.parametrize('case',[
    'direct_source','model_context','different_person','different_outcome','different_speaker','uncovered_source',
])
def test_recalled_outcome_uses_the_named_comparison_and_the_repeated_perspective(case):
    from audiobook.core import Block, Document, digest, key
    from audiobook.dialogue_identity import for_rules
    from audiobook.full_cast import Analysis
    from audiobook.planner import RULES

    contest = 'Dean Porter' if case=='different_person' else 'the defending champion'
    opening = f'“You said you raced {contest}.”'
    if case=='direct_source':
        opening = f'“You said you raced {contest},” said Finn.'
    verb = 'defeat' if case=='different_outcome' else 'outpace'
    strings = (
        opening,'“Yes, Lucinda Moore, she outpaced me down the stretch. It hurt.”',
        '“How fast is she?” said Finn. “Compared to me.”',
        *(() if case=='direct_source' else ('Mira looked at him. “Honestly?”','“Go ahead.”')),
        f'“She could probably {verb} you on the last turn,” said Mira, smiling.',
    )
    doc = Document('A race','text','recalled-contest',[Block(str(i),line,{}) for i,line in enumerate(strings)])
    config = {'roles':{name.lower():{'label':name} for name in ('Mira','Finn','Nora')}}
    if case=='direct_source':
        result = plan(doc,{'full_cast':config})
    else:
        raw = Analysis(doc,config,shared_speech=True,source_voice_fit=17,identity_revision=for_rules(RULES))
        context = [{'block':str(i),'start':0,'end':len(line),'visible_sha256':digest(line.encode())}
                   for i,line in enumerate(strings)]
        trusted = {'0':'finn','3':'nora' if case=='different_speaker' else 'mira','4':'finn'}
        decisions = {}
        target_id = None
        for target in cast_analysis.targets(raw):
            part, = target['parts']
            if owner:=trusted.get(part['block']):
                decisions[target['id']] = {'speaker':owner,'parts':target['proof'],'request_sha256':'dialogue'}
            elif part['block']=='1':
                target_id = target['id']
                decisions[target_id] = {'speaker':None,'parts':target['proof'],'request_sha256':'reply',
                                        'attribution_review':{'verdict':'conflict','proposed_speaker':'mira',
                                                              'reviewed_speaker':'finn'}}
        receipt = {'revision':cast_analysis.REVISION,'profile':None,'source_sha256':doc.source_sha256,
                   'decisions':decisions,'oversized':[],'runs':[
                       {'request_sha256':'dialogue','targets':[q for q in decisions if q!=target_id],'source':context},
                       {'request_sha256':'reply','targets':[target_id],
                        'source':context[:-1] if case=='uncovered_source' else context}]}
        result = plan(doc,{'full_cast':{**config,'analysis':{**receipt,'sha256':key(receipt)}}})
    selected, = [q for q in result['full_cast']['quotation_fragments'] if q['parts'][0]['block']=='1']
    expected = 'mira' if case in ('direct_source','model_context') else None
    assert selected['speaker']==expected
    if expected:
        assert [part['block'] for part in selected['attribution_witness']['parts']]==list(map(str,range(len(strings))))
        assert selected['basis']==('verified_cast_report' if case=='direct_source' else 'cast_exchange')
        assert actor_rows(result,strings[1])==['Mira']


@pytest.mark.parametrize('case',[
    'realization','different_sense','different_gesture','different_inference','unrelated_discovery','different_searcher',
])
def test_search_realization_preserves_the_thinker_and_the_interrupted_listener(case):
    from audiobook.core import Block, Document, digest, key
    from audiobook.dialogue_identity import for_rules
    from audiobook.full_cast import Analysis
    from audiobook.planner import RULES

    sense = 'see' if case=='different_sense' else 'hear'
    gesture = 'He bit his lip.' if case=='different_gesture' else 'She bit her lower lip.'
    gaze = 'Nora followed his gaze, and…' if case=='different_searcher' else 'Mira followed his gaze, and…'
    thought = ('I should have brought lunch, but I can’t leave…' if case=='unrelated_discovery'
               else 'I should be able to hear the motor, but I can’t…')
    interruption = 'Wait. We can turn back.' if case=='different_inference' else 'Wait. You mean—'
    strings = (
        '“The pump?”','“The pump should be running. Why can’t we hear it?”',
        f'She shook her head. “I can usually {sense} it from the hall.”',
        f'{gesture} “We’re overlooking something. I’m overlooking something.”',
        'They walked through the shop.',gaze,f'“…Wait,” she said, “{thought}”',
        'She sighed, rubbing her forehead. “I should have noticed this sooner.”',
        f'He caught her point. “{interruption}”','“It’s under the stairs.” They exchanged a look.',
    )
    doc = Document('Workshop','text','search-realization',[Block(str(i),line,{}) for i,line in enumerate(strings)])
    config = {'roles':{'mira':{'label':'Mira'},'finn':{'label':'Finn'},'nora':{'label':'Nora'}}}
    raw = Analysis(doc,config,shared_speech=True,source_voice_fit=17,identity_revision=for_rules(RULES))
    context = [{'block':str(i),'start':0,'end':len(line),'visible_sha256':digest(line.encode())}
               for i,line in enumerate(strings)]
    decisions = {}
    for target in cast_analysis.targets(raw):
        part, = target['parts']
        if part['block'] in ('0','1'):
            decisions[target['id']] = {'speaker':'finn' if part['block']=='0' else 'mira',
                                       'parts':target['proof'],'request_sha256':'dialogue'}
    receipt = {'revision':cast_analysis.REVISION,'profile':None,'source_sha256':doc.source_sha256,
               'decisions':decisions,'oversized':[],'runs':[{'request_sha256':'dialogue',
                                                            'targets':list(decisions),'source':context}]}
    result = plan(doc,{'full_cast':{**config,'analysis':{**receipt,'sha256':key(receipt)}}})
    expected = {'2':['mira'],'3':['mira'],'6':['mira','mira'],'7':['mira'],'8':['finn'],'9':['mira']}
    for block,owners in expected.items():
        quotes = [q for q in result['full_cast']['quotation_fragments'] if q['parts'][0]['block']==block]
        recovered = case=='realization' or case in ('different_inference','unrelated_discovery') and block in ('2','3')
        assert [q['speaker'] for q in quotes]==(owners if recovered else [None]*len(owners))
        if recovered:
            assert all(q['attribution_witness']['parts']==context[:7 if block in ('2','3') else len(context)] for q in quotes)
    if case=='realization':
        assert actor_rows(result,'she said,')==['Narrator']
        assert actor_rows(result,'He caught her point.')==['Narrator']


@pytest.mark.parametrize('case',['proved','other_actor','ambiguous_name','unaccepted_decision'])
def test_self_introduced_full_name_reuses_an_approved_first_name_attribution(case):
    from audiobook.core import Block, Document, digest
    from audiobook.dialogue_identity import for_rules
    from audiobook.full_cast import Analysis

    gesture = 'Mara waved her lantern.' if case=='other_actor' else 'She waved her lantern.'
    strings = [
        '“Wait here,” said Lina Vale.',
        f'“Come closer!” cried Lina. {gesture} “The name’s Lina Vale. Remember it.”',
        '“I brought the map,” said Lina Moss.' if case=='ambiguous_name' else 'The door clicked shut.',
        '***',
        '“Have you brought it?”',
    ]
    doc = Document('The lantern','text','self-introduced-first-name',[Block(str(i),line,{}) for i,line in enumerate(strings)])
    prior = Analysis(doc,{},shared_speech=True,identity_revision=for_rules('faithful-288'))
    target, = [q for q in cast_analysis.targets(prior) if q['parts'][0]['block']=='4']
    short = next(role_id for role_id,role in prior.roles.items() if role['label']=='Lina')
    full = next(role_id for role_id,role in prior.roles.items() if role['label']=='Lina Vale')
    review = {'verdict':'tentative','proposed_speaker':short,'reviewed_speaker':short}
    selected = short
    if case=='unaccepted_decision':
        review.update(verdict='conflict',reviewed_speaker=full)
        selected = None
    choice = {'speaker':selected,'parts':target['proof'],'request_sha256':'context','attribution_review':review}
    receipt = {'revision':cast_analysis.REVISION,'source_sha256':doc.source_sha256,'identity':{},'profile':None,
               'decisions':{target['id']:choice},'oversized':[],
               'runs':[{'request_sha256':'context','targets':[target['id']],
                        'source':[{'block':'4','start':0,'end':len(strings[-1]),'visible_sha256':digest(strings[-1].encode())}]}]}
    result = plan(doc,{'full_cast':{'analysis':{**receipt,'sha256':key(receipt)}}})
    cast = result['full_cast']
    quoted = next(q for q in cast['quotation_fragments'] if q['id']==target['id'])
    links = [row for row in cast.get('identity_links',()) if row.get('basis')=='self_identified_full_name']
    if case in ('proved','unaccepted_decision'):
        link, = links
        assert link['role']==full and set(link['forms'])=={'Lina','Lina Vale'}
        assert short not in {role['id'] for role in cast['roles']}
        assert quoted['speaker']==(full if case=='proved' else None)
    else:
        assert not links and quoted['speaker']==short


@pytest.mark.parametrize('case',['same_source','changed_range','conflict'])
def test_guest_identified_host_keeps_saved_exact_attribution(case):
    from audiobook.core import Block, Document, digest
    from audiobook.dialogue_identity import for_rules
    from audiobook.full_cast import Analysis

    lines = [
        '“Today we have a special guest!” said Drew Lane.',
        'Behind him the small audience fell quiet.',
        '“Joining me is editor Toby Finn! Let’s start with you, Toby. What changed?”',
        '“Thanks, Drew—I’m glad to be here.” Toby smiled.',
        '“We’ll continue in a moment,” said Drew.',
        '***',
        '“The programme starts at nine.”',
    ]
    doc = Document('Local programme','epub','guest-identified-host',[
        Block(str(index),source,{}) for index,source in enumerate(lines)
    ])
    old = Analysis(doc,{},shared_speech=True,identity_revision=for_rules('faithful-437'))
    short, = [role['id'] for role in old.roles.values() if role['label']=='Drew']
    full, = [role['id'] for role in old.roles.values() if role['label']=='Drew Lane']
    target, = [item for item in cast_analysis.targets(old) if item['parts'][0]['block']=='6']
    review = {'verdict':'tentative','proposed_speaker':short,'reviewed_speaker':short}
    choice = {'speaker':short,'parts':target['proof'],'request_sha256':'context','attribution_review':review}
    if case=='changed_range':
        choice['parts'] = [{**part,'sha256':digest(b'Wrong text.')} for part in target['proof']]
    if case=='conflict':
        choice['speaker'] = None
        review.update(verdict='conflict',reviewed_speaker=full)
    receipt = {'revision':cast_analysis.REVISION,'source_sha256':doc.source_sha256,'identity':{},'profile':None,
               'decisions':{target['id']:choice},'oversized':[],'runs':[
                   {'request_sha256':'context','targets':[target['id']],
                    'source':[{'block':'6','start':0,'end':len(lines[-1]),
                               'visible_sha256':digest(lines[-1].encode())}]}
               ]}
    result = plan(doc,{'full_cast':{'analysis':{**receipt,'sha256':key(receipt)}}},rule_revision='faithful-438')
    fragment, = [row for row in result['full_cast']['quotation_fragments'] if row['id']==target['id']]
    assert fragment['speaker']==(full if case=='same_source' else None)


@pytest.mark.parametrize('case', ['valid', 'another_speaker', 'different_tag', 'short_review_window'])
def test_tagged_check_in_reply_uses_the_established_speaker_after_a_narrated_action(case):
    from audiobook.core import Block, Document, digest
    from audiobook.dialogue_identity import for_rules
    from audiobook.full_cast import Analysis
    from audiobook.planner import RULES

    introduction = 'A stranger entered. ' if case=='another_speaker' else ''
    pronoun = 'she' if case=='different_tag' else 'he'
    paragraphs = {
        'question':'“Are you okay?”',
        'response':'“Mostly,” he said.',
        'action':introduction+'As they walked, he brushed the dust off his coat.',
        'follow':f'A few sparks flew toward Mira, and she quickly stepped behind him. '
                 f'“Can you put them out?” {pronoun} asked, worried.',
    }
    document = Document('The trail','text','checked-reply-with-continuing-action',
                        [Block(block,wording,{}) for block,wording in paragraphs.items()])
    config = {'roles':{'mira':{'label':'Mira'},'ivo':{'label':'Ivo'}}}
    analysis = Analysis(document,config,shared_speech=True,identity_revision=for_rules(RULES))
    source = [{'block':block,'start':0,'end':len(wording),'visible_sha256':digest(wording.encode())}
              for block,wording in paragraphs.items()]
    choices = {}
    runs = []
    for target in cast_analysis.targets(analysis):
        block = target['parts'][0]['block']
        identifier = target['id']
        conflict = block=='response'
        speaker = 'mira' if block=='question' else 'ivo'
        window = source[1:2] if conflict and case=='short_review_window' else source
        runs.append({'request_sha256':identifier,'source':window,'targets':[identifier]})
        choices[identifier] = {'parts':target['proof'],'speaker':None if conflict else speaker,
                               'request_sha256':identifier,
                               'attribution_review':{'proposed_speaker':speaker,
                                                     'reviewed_speaker':'mira' if conflict else speaker,
                                                     'verdict':'conflict' if conflict else 'tentative'}}
    assert len(choices)==3
    receipt = {'revision':cast_analysis.REVISION,'source_sha256':document.source_sha256,'profile':None,
               'decisions':choices,'runs':runs,'oversized':[]}
    result = plan(document,{'full_cast':{**config,'analysis':{**receipt,'sha256':key(receipt)}}})
    quote, = [q for q in result['full_cast']['quotation_fragments'] if q['parts'][0]['block']=='response']
    assert quote['speaker']==('ivo' if case=='valid' else None)
    if case=='valid':
        assert quote['basis']=='cast_exchange'
        assert [part['block'] for part in quote['attribution_witness']['parts']]==list(paragraphs)
        assert [row['cast']['speaker'] for row in result['utterances'] if 'he said.' in row['text']]==['narrator']


@pytest.mark.parametrize('case', ['reassurance', 'correction', 'opposite_gesture', 'additional_person',
                                  'same_speaker', 'short_review_window'])
def test_directed_rejoinder_requires_an_established_pair_and_a_matching_gesture(case):
    from audiobook.core import Block, Document, digest
    from audiobook.dialogue_identity import for_rules
    from audiobook.full_cast import Analysis
    from audiobook.planner import RULES

    newcomer = 'Owen entered. ' if case=='additional_person' else ''
    correction = case=='correction'
    first_subject,first_object = ('she','her') if correction else ('he','him')
    other_subject,other_object = ('he','him') if correction else ('she','her')
    gesture_subject,gesture_object = ((first_subject,other_object) if case=='opposite_gesture'
                                      else (other_subject,first_object))
    rejoinder = '“No, you can leave the spare lantern here.”' if correction else '“Yes, you can light the stove.”'
    paragraphs = {
        'opening':f'{newcomer}The rain closed in around Morgan, and {other_subject} stepped beside {first_object}. '
                  f'“Do you want to go inside?” {first_subject} asked.',
        'response':'“I can wait until the rain eases.”',
        'objection':'“I’d rather warm up now.”',
        'rejoinder':f'{rejoinder} {gesture_subject.capitalize()} tapped {gesture_object} lightly on the shoulder.',
    }
    document = Document('The cottage','text','directed-rejoinder-with-attached-action',
                        [Block(block,line,{}) for block,line in paragraphs.items()])
    config = {'roles':{'sam':{'label':'Sam'},'morgan':{'label':'Morgan'},'owen':{'label':'Owen'}}}
    analysis = Analysis(document,config,shared_speech=True,identity_revision=for_rules(RULES))
    source = [{'block':block,'start':0,'end':len(line),'visible_sha256':digest(line.encode())}
              for block,line in paragraphs.items()]
    choices = {}
    runs = []
    for target in cast_analysis.targets(analysis):
        block = target['parts'][0]['block']
        identifier = target['id']
        conflict = block=='rejoinder'
        role = 'morgan' if block=='response' or (block=='objection' and case=='same_speaker') else 'sam'
        window = source[-1:] if conflict and case=='short_review_window' else source
        runs.append({'request_sha256':identifier,'source':window,'targets':[identifier]})
        choices[identifier] = {
            'parts':target['proof'],'speaker':None if conflict else role,'request_sha256':identifier,
            'attribution_review':{'proposed_speaker':role,'reviewed_speaker':'morgan' if conflict else role,
                                  'verdict':'conflict' if conflict else 'tentative'},
        }
    assert len(choices)==4
    receipt = {'revision':cast_analysis.REVISION,'source_sha256':document.source_sha256,'profile':None,
               'decisions':choices,'runs':runs,'oversized':[]}
    result = plan(document,{'full_cast':{**config,'analysis':{**receipt,'sha256':key(receipt)}}})
    quote, = [q for q in result['full_cast']['quotation_fragments'] if q['parts'][0]['block']=='rejoinder']
    resolved = case in ('reassurance','correction')
    assert quote['speaker']==('morgan' if resolved else None)
    if resolved:
        assert quote['basis']=='cast_exchange'
        assert [part['block'] for part in quote['attribution_witness']['parts']]==list(paragraphs)
    assert [row['cast']['speaker'] for row in result['utterances'] if 'tapped ' in row['text']]==['narrator']


@pytest.mark.parametrize('case', ['model_reply', 'named_reply', 'acknowledgment', 'short_review_window',
                                  'different_respondent', 'reported_follow_up', 'interruption',
                                  'unrelated_question', 'unassigned_reply'])
def test_elaboration_questions_require_an_independently_attributed_answer(case):
    from audiobook.core import Block, Document, digest
    from audiobook.dialogue_identity import for_rules
    from audiobook.full_cast import Analysis
    from audiobook.planner import RULES

    question = {
        'acknowledgment':'“Sure, then what?”',
        'reported_follow_up':'“How so?” asked Anton.',
        'unrelated_question':'“Is it raining?”',
    }.get(case,'“How so?”')
    reply = '“I can carry the smallest crate.”'
    if case=='named_reply':
        reply = '“I can carry the smallest crate,” explained Anton.'
    elif case=='different_respondent':
        reply = '“I can carry the smallest crate,” explained Mira.'
    paragraphs = {
        'start':'“How are we moving everything?” asked Mira.',
        'statement':'“We only need one cart,” said Anton.',
        'follow_up':question,
        'reply':reply,
    }
    if case=='interruption':
        paragraphs = {**dict(tuple(paragraphs.items())[:2]),'arrival':'A stranger walked in.',
                      **dict(tuple(paragraphs.items())[2:])}
    document = Document('Moving day','text','elaboration-question',
                        [Block(block,text,{}) for block,text in paragraphs.items()])
    config = {'roles':{'mira':{'label':'Mira'},'anton':{'label':'Anton'}}}
    analysis = Analysis(document,config,shared_speech=True,identity_revision=for_rules(RULES))
    source = [{'block':block,'start':0,'end':len(line),'visible_sha256':digest(line.encode())}
              for block,line in paragraphs.items()]
    decisions = {}
    runs = []
    for target in cast_analysis.targets(analysis):
        block = target['parts'][0]['block']
        identifier = target['id']
        if block not in ('follow_up','reply') or block=='reply' and case=='unassigned_reply':
            continue
        conflict = block=='follow_up'
        window = source[:-1] if conflict and case=='short_review_window' else source
        runs.append({'request_sha256':identifier,'source':window,'targets':[identifier]})
        decisions[identifier] = {
            'parts':target['proof'],'speaker':None if conflict else 'anton','request_sha256':identifier,
            'attribution_review':{'proposed_speaker':'anton','reviewed_speaker':'mira' if conflict else 'anton',
                                  'verdict':'conflict' if conflict else 'tentative'},
        }
    receipt = {'revision':cast_analysis.REVISION,'source_sha256':document.source_sha256,'profile':None,
               'decisions':decisions,'runs':runs,'oversized':[]}
    if case!='named_reply':
        config['analysis'] = {**receipt,'sha256':key(receipt)}
    result = plan(document,{'full_cast':config})
    found, = [row for row in result['full_cast']['quotation_fragments']
              if row['parts'][0]['block']=='follow_up']
    expected = {'model_reply':'mira','named_reply':'mira','acknowledgment':'mira','reported_follow_up':'anton'}
    assert found['speaker']==expected.get(case)
    if case in ('model_reply','named_reply','acknowledgment'):
        assert found['basis']==('verified_cast_report' if case=='named_reply' else 'cast_exchange')
        assert [part['block'] for part in found['attribution_witness']['parts']]==list(paragraphs)
    tags = [row['cast']['speaker'] for row in result['utterances'] if 'asked Mira' in row['text']]
    assert tags==['narrator']


@pytest.mark.parametrize('case', ['matched', 'named_anchors', 'wrong_addressee', 'ordinary_pause',
                                  'third_participant', 'short_window', 'mismatched_reaction', 'separate_paragraph',
                                  'conflicting_prior_assignment'])
def test_questions_after_addressed_interruption_use_the_established_pair(case):
    from audiobook.core import Block, Document, digest
    from audiobook.dialogue_identity import for_rules
    from audiobook.full_cast import Analysis
    from audiobook.planner import RULES

    addressed = 'Owen' if case=='wrong_addressee' else 'Rowan'
    interruption = f'“{addressed}, what are you—”'
    if case=='ordinary_pause':
        interruption = f'“{addressed}, what are you doing?”'
    paragraphs = {
        'prior':'“Can you hold the antenna while I test it?”',
        'interruption':interruption,
        'question':'“You repair old radios?”',
        'answer':'“Sometimes?”',
        'follow_up':'“Are you familiar with a variac?”',
        'reaction':'“Good grief.” She covered her face with her hands.',
    }
    if case=='named_anchors':
        paragraphs['prior'] += ' asked Rowan.'
        paragraphs['interruption'] = 'Mira asked, '+interruption
        paragraphs['reaction'] = '“Good grief!” said Mira.'
    elif case=='third_participant':
        paragraphs['question'] = '“You repair old radios, Owen?”'
    elif case=='mismatched_reaction':
        paragraphs['reaction'] = '“Good grief.” He covered her face with her hands.'
    elif case=='separate_paragraph':
        items = list(paragraphs.items())
        paragraphs = dict([*items[:2],('transition','The telephone rang.'),*items[2:]])
    document = Document('The radio','text','addressed-interruption',
                        [Block(block,text,{}) for block,text in paragraphs.items()])
    config = {'roles':{name.casefold():{'label':name} for name in ('Rowan','Mira','Owen')}}
    analysis = Analysis(document,config,shared_speech=True,identity_revision=for_rules(RULES))
    source = [{'block':block,'start':0,'end':len(text),'visible_sha256':digest(text.encode())}
              for block,text in paragraphs.items()]
    answers = {'question':'rowan','answer':'mira','follow_up':'rowan'}
    anchors = {'prior':'rowan','interruption':'mira','reaction':'mira'}
    decisions = {}
    runs = []
    for target in cast_analysis.targets(analysis):
        block = target['parts'][0]['block']
        if block not in anchors and block not in answers:
            continue
        conflict = block in answers and not (block=='question' and case=='conflicting_prior_assignment')
        role = anchors.get(block,'mira')
        rival = 'rowan' if block=='answer' else 'owen'
        identifier = target['id']
        window = source[1:] if block=='follow_up' and case=='short_window' else source
        runs.append({'request_sha256':identifier,'source':window,'targets':[identifier]})
        decisions[identifier] = {
            'parts':target['proof'],'speaker':None if conflict else role,'request_sha256':identifier,
            'attribution_review':{'proposed_speaker':role,'reviewed_speaker':rival if conflict else role,
                                  'verdict':'conflict' if conflict else 'tentative'},
        }
    if case!='named_anchors':
        receipt = {'revision':cast_analysis.REVISION,'source_sha256':document.source_sha256,'profile':None,
                   'decisions':decisions,'runs':runs,'oversized':[]}
        config['analysis'] = {**receipt,'sha256':key(receipt)}
    result = plan(document,{'full_cast':config})
    fragments = {row['parts'][0]['block']:row for row in result['full_cast']['quotation_fragments']}
    actual = {block:fragments[block]['speaker'] for block in answers}
    if case in ('matched','named_anchors'):
        assert actual==answers
        assert all(row['basis'] in ('verified_cast_report','cast_exchange') for row in
                   (fragments[block] for block in answers))
        for block in answers:
            assert [part['block'] for part in fragments[block]['attribution_witness']['parts']]==list(paragraphs)
    elif case=='conflicting_prior_assignment':
        assert actual=={'question':'mira','answer':None,'follow_up':None}
    else:
        assert actual==dict.fromkeys(answers)
    if case!='named_anchors':
        action = [row['cast']['speaker'] for row in result['utterances'] if ' covered ' in row['text']]
        assert action==['narrator']


@pytest.mark.parametrize('case', ['matched', 'third_person_in_quote', 'third_person_enters', 'third_present_in_account',
                                  'mismatched_pronoun', 'clipped_window', 'current_partner',
                                  'no_named_anchor', 'incomplete_account', 'opposite_pronouns'])
def test_pronoun_conversation_uses_a_named_pair_and_continuous_action(case):
    import re

    from audiobook.core import Block, Document, digest
    from audiobook.dialogue_identity import for_rules
    from audiobook.full_cast import Analysis
    from audiobook.planner import RULES

    paragraphs = {
        'presence':'They stepped under the arch. Nora sighed softly.',
        'request':'“Tell me about the station,” she said. “I want to know where I will work.”',
        'account':'He paused. “I work in the east wing.” He thought for a moment. He was unsure. “We have a depot.”',
        'summary':'He realized he was rambling. “You will see soon.”',
        'clarification':'“I meant, is there a desk?”',
        'confirmation':'“Yes. We have desks.”',
        'remark':'“Good, I thought you worked on the floor.” She grinned at him.',
        'offer':'He shrugged. “You can share a desk.”',
        'refusal':'“No, I’m not sharing. I’ll work in the store room.”',
        'walking':'They walked on through a long hall.',
        'reason':'“I need my own space,” she said, folding her arms. “I—wait.”',
        'alert':'She froze. “Something feels wrong.”',
    }
    if case=='third_person_in_quote':
        paragraphs['account'] = paragraphs['account'].replace('We have a depot.', 'We have a depot, and Clara owns it.')
    elif case=='third_person_enters':
        paragraphs['walking'] = 'They walked on through a long hall. Clara joined them.'
    elif case=='third_present_in_account':
        paragraphs['account'] = paragraphs['account'].replace('He was unsure.', 'Clara listened. He was unsure.')
    elif case=='mismatched_pronoun':
        paragraphs['alert'] = 'He froze. “Something feels wrong.”'
    elif case=='no_named_anchor':
        paragraphs['presence'] = 'They stepped under the arch. The corridor was cold.'
    elif case=='incomplete_account':
        paragraphs['summary'] = 'The wind rattled the windows. “You will see soon.”'
    elif case=='opposite_pronouns':
        pronouns = {'he':'she','she':'he','him':'her','her arms':'his arms'}

        def swap_pronoun(match):
            original = match[0]
            swapped = pronouns[original.casefold()]
            return swapped.capitalize() if original[0].isupper() else swapped

        paragraphs = {block:re.sub(r'\b(?:he|she|him|her arms)\b',swap_pronoun,text,flags=re.I)
                      for block,text in paragraphs.items()}
    document = Document('The station','text','bounded-pronoun-conversation',
                        [Block(block,text,{}) for block,text in paragraphs.items()])
    config = {'roles':{name.casefold():{'label':name} for name in ('Nora','Ivo','Clara')}}
    analysis = Analysis(document,config,shared_speech=True,identity_revision=for_rules(RULES))
    source = [{'block':block,'start':0,'end':len(text),'visible_sha256':digest(text.encode())}
              for block,text in paragraphs.items()]
    accepted = {'confirmation':'ivo','remark':'nora','offer':'ivo',
                'alert':'ivo' if case=='current_partner' else 'clara'}
    answers = {'request':'nora','account':'ivo','summary':'ivo','clarification':'nora',
               'refusal':'nora','reason':'nora','alert':'nora'}
    decisions = {}
    runs = []
    for target in cast_analysis.targets(analysis):
        identifier = target['id']
        block = target['parts'][0]['block']
        role = accepted.get(block)
        proposed = role or answers.get(block)
        if not proposed:
            continue
        window = source[1:] if block=='reason' and case=='clipped_window' else source
        runs.append({'request_sha256':identifier,'source':window,'targets':[identifier]})
        decisions[identifier] = {
            'parts':target['proof'],'speaker':role,'request_sha256':identifier,
            'attribution_review':{'proposed_speaker':proposed,'reviewed_speaker':role or 'clara',
                                  'verdict':'tentative' if role else 'conflict'},
        }
    receipt = {'revision':cast_analysis.REVISION,'source_sha256':document.source_sha256,'profile':None,
               'decisions':decisions,'runs':runs,'oversized':[]}
    result = plan(document,{'full_cast':{**config,'analysis':{**receipt,'sha256':key(receipt)}}})
    backward = case not in ('no_named_anchor','incomplete_account','third_present_in_account')
    forward = case in ('matched','third_person_in_quote','incomplete_account','opposite_pronouns')
    backward_blocks = {'request','account','summary','clarification'}
    for row in result['full_cast']['quotation_fragments']:
        block = row['parts'][0]['block']
        if block not in answers:
            continue
        grounded = backward if block in backward_blocks else forward
        expected = answers[block] if grounded else accepted.get(block)
        assert row['speaker']==expected,block
        if grounded:
            assert row['basis']=='cast_exchange'
            assert row['attribution_witness']['parts'][0]['block']=='presence'
    for substring in ('she said', 'He realized', 'She froze'):
        assert all(row['cast']['speaker']=='narrator'
                   for row in result['utterances'] if substring in row['text'])


@pytest.mark.parametrize('scenario', ['resolved_plan','clipped_plan','news_handoff','named_nod','waking','reassurance',
                                      'alarm','negotiation'])
def test_source_sequences_follow_printed_turns_instead_of_model_roster_order(scenario):
    from audiobook.core import Block, Document, digest
    from audiobook.dialogue_identity import for_rules
    from audiobook.full_cast import Analysis
    from audiobook.planner import RULES

    fixtures = {
        'resolved_plan': (
            {'ask':'“How will we cross?” asked Vera.',
             'plan':'“I’m going to lower the bridge,” he said.',
             'surprise':'“You’ll do what?”',
             'order':'He was already stepping onto the ledge. “Stay here.”'},
            {'surprise':'vera'}, {'plan':'kai','order':'kai'}),
        'news_handoff': (
            {'lead':'“Anyway,” said Kai. “Tell us what happened. Vera?”',
             'pause':'Vera looked up.',
             'question':'“Any word while I was on the train?”',
             'response':'It took Vera a moment to look up. “Oh,” she said. “What did you tell them? I got three calls.”',
             'aside':'“He called them back,” said Dana.',
             'resumes':'“Yes, well. They called us again this morning.”'},
            {'lead':'kai','response':'vera'}, {'question':'kai','resumes':'vera'}),
        'named_nod': (
            {'question':'“Can you manage that?” said Kai.',
             'gesture':'Vera nodded firmly.',
             'confirmation':'“Good,” he said. He sighed. The matter was settled.'},
            {}, {'confirmation':'kai'}),
        'waking': (
            {'wakes':'Kai sat by the desk when Vera awoke.',
             'moves':'He looked up. She rubbed her eyes against the light.',
             'question':'“How long was I out?” she whispered. “I feel dizzy.”',
             'reply':'“You are awake.” He sounded relieved.'},
            {'reply':'kai'}, {'question':'vera'}),
        'reassurance': (
            {'check':'“Are you hurt?” he asked.',
             'narration':'She brushed the dirt off her hands.',
             'doubt':'“We cannot reach the station,” said Vera.',
             'reply':'“We will.”',
             'clarifies':'“No, I mean we have missed the last train!”'},
            {'check':'kai','clarifies':'vera','reply':'vera'}, {'reply':'kai'}),
        'alarm': (
            {'warning':'“Something sounds wrong,” Vera said.',
             'hush_prompt':'“Wait—”',
             'hush':'“Quiet!”',
             'watch':'He stood in the hall, watching her expression.',
             'whisper':'“Oh,” she whispered. “Listen.”',
             'ask':'“What is it?”',
             'perception':'“I heard a click. Something moved near the gate.”',
             'pause':'The stones grated once more.',
             'report':'He turned toward the passage. “It was right here,” she said. Her voice trembled. “Come closer!”',
             'closes':'“I’m coming.”'},
            {'hush_prompt':'kai','hush':'dana','whisper':'dana','ask':'kai','closes':'kai'},
            {'hush':'vera','whisper':'vera','perception':'vera','report':'vera'}),
        'negotiation': (
            {'condition':'“I trust your work,” said Vera. “But I will need to see it for myself.”',
             'asks':'“What would you suggest?”',
             'terms':'“A trial run,” she said. “You convince the board, I will fund the work.”',
             'reply':'Kai considered it. “Would Tuesday work?”'},
            {'condition':'vera','terms':'vera','reply':'kai'}, {'asks':'kai'}),
    }
    paragraphs, settled, expected = fixtures['resolved_plan' if scenario=='clipped_plan' else scenario]
    document = Document('The station','text','source-sequence-fixture',
                        [Block(block,text,{}) for block,text in paragraphs.items()])
    config = {'roles':{name.casefold():{'label':name} for name in ('Vera','Kai','Dana')}}
    analysis = Analysis(document,config,shared_speech=True,identity_revision=for_rules(RULES))
    source = [{'block':block,'start':0,'end':len(text),'visible_sha256':digest(text.encode())}
              for block,text in paragraphs.items()]
    runs = []
    decisions = {}
    for target in cast_analysis.targets(analysis):
        block = target['parts'][0]['block']
        role = settled.get(block)
        if role is None and block not in expected:
            continue
        identifier = target['id']
        window = source[1:] if scenario=='clipped_plan' and block=='order' else source
        runs.append({'request_sha256':identifier,'source':window,'targets':[identifier]})
        if block=='confirmation':
            review = {'proposed_speaker':'kai','reviewed_speaker':'kai','verdict':'tentative',
                      'reason':'disagrees_with_source_candidate'}
        elif role:
            review = {'proposed_speaker':role,'reviewed_speaker':role,'verdict':'tentative'}
        else:
            rival = 'kai' if expected[block]=='vera' else 'vera'
            proposed = expected[block]
            if scenario=='news_handoff' and block=='question':
                proposed,rival = 'vera','dana'
            review = {'proposed_speaker':proposed,'reviewed_speaker':rival,'verdict':'conflict'}
        decisions[identifier] = {'parts':target['proof'],'speaker':role,'request_sha256':identifier,
                                 'attribution_review':review}
    receipt = {'revision':cast_analysis.REVISION,'source_sha256':document.source_sha256,'profile':None,
               'decisions':decisions,'runs':runs,'oversized':[]}
    result = plan(document,{'full_cast':{**config,'analysis':{**receipt,'sha256':key(receipt)}}})
    seen = set()
    for quote in result['full_cast']['quotation_fragments']:
        block = quote['parts'][0]['block']
        if block not in expected:
            continue
        seen.add(block)
        assert quote['speaker']==(None if scenario=='clipped_plan' else expected[block]),block
        if scenario!='clipped_plan':
            assert quote.get('basis')=='cast_exchange',block
            assert any(part['block']==block for part in quote['attribution_witness']['parts'])
    assert seen==set(expected)
    assert all(line['cast']['speaker']=='narrator' for line in result['utterances']
               if any(words in line['text'] for words in ('he said','she whispered','He turned','He sighed')))


@pytest.mark.parametrize('case',['conversation','third_visitor','clipped_receipt','changed_pronoun'])
def test_quiet_visit_keeps_the_established_pronoun_speakers(case):
    from audiobook.core import Block, Document, digest
    from audiobook.dialogue_identity import for_rules
    from audiobook.full_cast import Analysis
    from audiobook.planner import RULES

    paragraphs = {
        'visit':'Later, Vera came to visit.',
        'joins':'“Can I sit beside you?”',
        'sits':'He moved his coat. She sat down beside him.',
        'speech':'“You look tired.”',
        'pause':'He wasn’t ready to speak.',
        'opens':'“We need to talk,” he said. “I have to decide what to do next.”',
        'considers':'He looked down at the water.',
        'comfort':'“We can wait,” said Vera. “Are you sure?”',
        'leans':'She leaned her head against his shoulder.',
        'name':'“Vera—” he said hesitantly.',
        'understands':'“I understand,” she whispered.',
        'silence':'They sat quietly.',
        'recalls':'“Earlier today,” he said. “You stood beside me.”',
        'warns':'He felt awkward about bringing it up. “You can’t do that again, Vera.”',
        'question':'She was quiet. Then she said—“It worked, didn’t it?”',
        'qualified':'“It may not next time.”',
        'assurance':'She looked up at him. “Yes, it will,” she said gently, yet firmly, with resolve. “I know you’ll help.”',
    }
    if case=='third_visitor':
        paragraphs['silence'] = 'Owen arrived and sat down beside them.'
    elif case=='changed_pronoun':
        paragraphs['warns'] = 'She felt awkward about bringing it up. “You can’t do that again, Vera.”'
    document = Document('At the water','text','quiet-visit',
                        [Block(block,text,{}) for block,text in paragraphs.items()])
    config = {'roles':{name.casefold():{'label':name} for name in ('Kai','Vera','Owen')}}
    analysis = Analysis(document,config,shared_speech=True,identity_revision=for_rules(RULES))
    source = [{'block':block,'start':0,'end':len(text),'visible_sha256':digest(text.encode())}
              for block,text in paragraphs.items()]
    visitor = {'joins','speech','understands','question','assurance'}
    recovered = {'name','recalls','warns','qualified'}
    choices = {}
    runs = []
    for target in cast_analysis.targets(analysis):
        part = target['parts'][0]
        block = part['block']
        if block in visitor:
            speaker = proposed = reviewed = 'vera'
        elif block=='opens' and part['start']==0:
            speaker = proposed = reviewed = 'kai'
        elif block in recovered or block=='opens':
            speaker,proposed,reviewed = None,'kai','owen'
        else:
            continue
        identifier = target['id']
        window = source[1:] if block=='recalls' and case=='clipped_receipt' else source
        runs.append({'request_sha256':identifier,'source':window,'targets':[identifier]})
        choices[identifier] = {'parts':target['proof'],'speaker':speaker,'request_sha256':identifier,
                               'attribution_review':{'proposed_speaker':proposed,'reviewed_speaker':reviewed,
                                                     'verdict':'tentative' if speaker else 'conflict'}}
    receipt = {'revision':cast_analysis.REVISION,'source_sha256':document.source_sha256,'profile':None,
               'decisions':choices,'runs':runs,'oversized':[]}
    result = plan(document,{'full_cast':{**config,'analysis':{**receipt,'sha256':key(receipt)}}})
    groups = {}
    for quote in result['full_cast']['quotation_fragments']:
        groups.setdefault(quote['parts'][0]['block'],[]).append(quote)
    assert [quote['speaker'] for quote in groups['opens']]==['kai','kai']
    assert groups['name'][0]['speaker']=='kai'
    if case=='conversation':
        assert all(quote['speaker']=='kai' and quote.get('attribution_witness')
                   for block in ('recalls','warns','qualified') for quote in groups[block])
    else:
        assert all(quote['speaker'] is None for quote in groups['recalls'])
    assert all(line['cast']['speaker']=='narrator' for line in result['utterances']
               if 'he said' in line['text'] or 'she whispered' in line['text'])


@pytest.mark.parametrize('case', ['matched', 'known_offer', 'clipped_window', 'new_participant', 'competing_named_actor',
                                  'switched_pronoun', 'missing_anchor_from_review'])
def test_narrated_check_in_and_follow_up_keep_the_named_subject(case):
    from audiobook.core import Block, Document, digest
    from audiobook.dialogue_identity import for_rules
    from audiobook.full_cast import Analysis
    from audiobook.planner import RULES

    interruption = {
        'new_participant':'A stranger entered. ',
        'competing_named_actor':'Owen brought his own rope. ',
    }.get(case,'')
    offer_actor = 'She' if case=='switched_pronoun' else 'He'
    paragraphs = {
        'prior':'“Watch the steps!” said Mira.',
        'anchor':'The boards tilted. Dev was struggling with the hinge. He could barely feel his fingers.',
        'notice':'Reminder: Gate closing!',
        'movement':interruption+'His foothold gave way.',
        'aftermath':'He stepped back to catch his breath. Mira was winded too—her hands were shaking.',
        'check':'“You okay?” he asked.',
        'answer':'“I’m fine now.”',
        'offer':f'{offer_actor} looked toward the empty stairs. “Want to go on ahead?”',
        'end':'“No.” She took out her keys. “I need to rest. Mind if I wait here?” '
              'She put down her pack. He nodded, “Go ahead.”',
    }
    document = Document('The gate','text','narrated-check-in-and-choice',
                        [Block(block,line,{}) for block,line in paragraphs.items()])
    config = {'roles':{name.casefold():{'label':name} for name in ('Dev','Mira','Owen')}}
    analysis = Analysis(document,config,shared_speech=True,identity_revision=for_rules(RULES))
    source = [{'block':block,'start':0,'end':len(line),'visible_sha256':digest(line.encode())}
              for block,line in paragraphs.items()]
    anchor_start = paragraphs['anchor'].index('. Dev')
    source_clipped = [{**row,'start':anchor_start,
                       'visible_sha256':digest(paragraphs['anchor'][anchor_start:].encode())}
                      if row['block']=='anchor' else row for row in source]
    choices = {}
    runs = []
    for target in cast_analysis.targets(analysis):
        part = target['parts'][0]
        block,identifier = part['block'],target['id']
        known_offer = case=='known_offer' and block=='offer'
        conflict = (block=='check' or block=='offer' and not known_offer or
                    block=='end' and paragraphs['end'][part['start']:part['end']]=='“Go ahead.”')
        window = source_clipped if case=='clipped_window' else source
        if conflict and case=='missing_anchor_from_review':
            window = [row for row in window if row['block']!='anchor']
        runs.append({'request_sha256':identifier,'source':window,'targets':[identifier]})
        accepted = 'dev' if known_offer else 'mira'
        choices[identifier] = {
            'parts':target['proof'],'speaker':None if conflict else accepted,'request_sha256':identifier,
            'attribution_review':{'proposed_speaker':'dev' if conflict else accepted,
                                  'reviewed_speaker':'owen' if conflict else accepted,
                                  'verdict':'conflict' if conflict else 'tentative'},
        }
    affected = {identifier for identifier,choice in choices.items() if choice['speaker'] is None}
    assert len(affected)==(2 if case=='known_offer' else 3)
    payload = {'revision':cast_analysis.REVISION,'source_sha256':document.source_sha256,'profile':None,
               'decisions':choices,'runs':runs,'oversized':[]}
    result = plan(document,{'full_cast':{**config,'analysis':{**payload,'sha256':key(payload)}}})
    quotes = [row for row in result['full_cast']['quotation_fragments'] if row['id'] in affected]
    assert len(quotes)==len(affected)
    if case in ('matched','known_offer','clipped_window'):
        assert all(row['basis']=='cast_exchange' and row['speaker']=='dev' for row in quotes)
        assert all((row['attribution_witness']['parts'][0]['block'],
                    row['attribution_witness']['parts'][0]['start'])==('anchor',anchor_start) for row in quotes)
    else:
        assert all(row['speaker'] is None for row in quotes)
    assert all(row['cast']['speaker']=='narrator' for row in result['utterances']
               if any(wording in row['text'] for wording in ('he asked.', 'looked toward', 'He nodded,')))


@pytest.mark.parametrize(
    ('case','asker','respondent'),
    [('continuous','dev','mira'), ('interrupted',None,'mira'), ('unproved_lead',None,'mira'), ('changed_context',None,'mira'),
     ('spoken_pause','dev',None), ('different_retort_subject','dev',None), ('different_observer',None,None)],
)
def test_directed_reaction_links_established_speakers_across_narration_and_a_pause(case, asker, respondent):
    from audiobook.core import Block, Document, digest
    from audiobook.dialogue_identity import for_rules
    from audiobook.full_cast import Analysis
    from audiobook.planner import RULES

    interruption = 'Owen entered. ' if case=='interrupted' else ''
    observer = 'Owen' if case=='different_observer' else 'Mira'
    retort_subject = 'he' if case=='different_retort_subject' else 'she'
    paragraphs = {
        'prior':'“Put it on the workbench,” he said.',
        'activity':interruption+'He sorted the bottles by size and put the jar away.',
        'look':f'He lifted his sleeve. He noticed {observer} looking at him, wide-eyed.',
        'question':'“What is it?”',
        'answer':'She flinched. “Sorry.” she pointed at him. “Your sleeve.”',
        'pause':'“Oh.”' if case=='spoken_pause' else '“…”',
        'retort':f'“Really?” {retort_subject} said, blushing. “I knew you would notice.”',
    }
    doc = Document('The workshop','text','directed-reactions',
                   [Block(block,line,{}) for block,line in paragraphs.items()])
    config = {'roles':{name.casefold():{'label':name} for name in ('Dev','Mira','Owen')}}
    analysis = Analysis(doc,config,shared_speech=True,identity_revision=for_rules(RULES))
    source = [{'block':block,'start':0,'end':len(line),'visible_sha256':digest(line.encode())}
              for block,line in paragraphs.items()]
    choices = {}
    lead = None
    for target in cast_analysis.targets(analysis):
        block,identifier = target['parts'][0]['block'],target['id']
        if block=='pause':
            continue
        owner = 'dev' if block in ('prior','question') else 'mira'
        review = {'verdict':'tentative','proposed_speaker':owner,'reviewed_speaker':owner}
        if block=='prior':
            lead = identifier
            if case!='unproved_lead':
                review.update(verdict='supported',witness=source[0])
        elif block in ('question','retort'):
            review.update(verdict='conflict',reviewed_speaker='owen')
            owner = None
        choices[identifier] = {'parts':target['proof'],'speaker':owner,
                               'request_sha256':'lead' if block=='prior' else 'request','attribution_review':review}
    assert sum(choice['speaker'] is None for choice in choices.values())==3
    assert lead
    lead_source = [source[0],{**source[1],'visible_sha256':'0'*64}] if case=='changed_context' else source[:2]
    runs = [{'request_sha256':'lead','targets':[lead],'source':lead_source},
            {'request_sha256':'request','targets':[item for item in choices if item!=lead],'source':source}]
    receipt = {'revision':cast_analysis.REVISION,'source_sha256':doc.source_sha256,'profile':None,
               'decisions':choices,'runs':runs,'oversized':[]}
    result = plan(doc,{'full_cast':{**config,'analysis':{**receipt,'sha256':key(receipt)}}})
    for block,expected in [('question',asker),('retort',respondent)]:
        quotes = [row for row in result['full_cast']['quotation_fragments'] if row['parts'][0]['block']==block]
        assert [row['speaker'] for row in quotes]==[expected]*(1 if block=='question' else 2)
        if expected:
            assert all(row['basis']=='cast_exchange' for row in quotes)
    narration = [row['cast']['speaker'] for row in result['utterances'] if 'said, blushing' in row['text']]
    assert narration==['narrator']


@pytest.mark.parametrize(
    ('case','declines','inviter','listener'),
    [('both','dev','dev','mira'), ('new_arrival','dev','mira',None),
     ('different_addressee','dev','mira',None), ('reviewed_source','dev','mira',None),
     ('changed_turn','dev','mira',None), ('different_decliner','mira','mira',None)],
)
def test_source_backed_decline_and_invitation_can_replace_tentative_cast(case, declines, inviter, listener):
    from audiobook.core import Block, Document, digest
    from audiobook.dialogue_identity import for_rules
    from audiobook.full_cast import Analysis
    from audiobook.planner import RULES

    subject = 'She' if case=='different_decliner' else 'He'
    invitation_subject = 'She' if case=='changed_turn' else 'He'
    listener_name = 'Owen' if case=='different_addressee' else 'Mira'
    paragraphs = {
        'lead':'“Leave these here,” he said.',
        'offer':'“What a mess,” she said, sighing. “What if I stack your crates, and you move the bench?”',
        'decline':'“…I’d rather not.”',
        'action':f'{subject} shrugged and bent to pull on a pair of gloves.',
        'work':('Owen entered. ' if case=='new_arrival' else '')+'A few minutes passed.',
        'invitation':f'{invitation_subject} stood and beckoned to {listener_name}. '
                     f'“Give it a try,” {invitation_subject.casefold()} said. “The handle is padded.”',
        'confirmation':'“Are you sure?”',
        'explanation':'“It won’t scratch your coat. I checked it earlier.”',
        'reaction':'“Oh, good.”',
        'approach':'She stepped closer and examined it. “I see.”',
    }
    document = Document('The storeroom','text','invitation-after-a-witnessed-decline',
                        [Block(block,line,{}) for block,line in paragraphs.items()])
    config = {'roles':{name.casefold():{'label':name} for name in ('Dev','Mira','Owen')}}
    analysis = Analysis(document,config,shared_speech=True,identity_revision=for_rules(RULES))
    source = [{'block':block,'start':0,'end':len(line),'visible_sha256':digest(line.encode())}
              for block,line in paragraphs.items()]
    reviews = {'roots':source[:2], 'decline':source[:4], 'invitation':source[3:]}
    choices = {}
    batches = {request:[] for request in reviews}
    for target in cast_analysis.targets(analysis):
        block = target['parts'][0]['block']
        request = 'roots' if block in ('lead','offer') else 'decline' if block=='decline' else 'invitation'
        role = 'dev' if block=='lead' else 'mira'
        report = {'verdict':'tentative','proposed_speaker':role,'reviewed_speaker':role}
        if block in ('lead','offer') or case=='reviewed_source' and block=='explanation':
            report.update(verdict='supported',witness=next(x for x in source if x['block']==block))
        if block=='confirmation':
            report.update(verdict='conflict',reviewed_speaker='owen')
            role = None
        identifier = target['id']
        choices[identifier] = {'parts':target['proof'],'speaker':role,'request_sha256':request,
                               'attribution_review':report}
        batches[request].append(identifier)
    runs = [{'request_sha256':request,'targets':identifiers,'source':reviews[request]}
            for request,identifiers in batches.items()]
    receipt = {'revision':cast_analysis.REVISION,'source_sha256':document.source_sha256,'profile':None,
               'decisions':choices,'runs':runs,'oversized':[]}
    result = plan(document,{'full_cast':{**config,'analysis':{**receipt,'sha256':key(receipt)}}})
    expectations = {'decline':declines,'invitation':inviter,'confirmation':listener,'explanation':inviter}
    for block,expected in expectations.items():
        quotes = [row for row in result['full_cast']['quotation_fragments'] if row['parts'][0]['block']==block]
        assert [row['speaker'] for row in quotes]==[expected]*(2 if block=='invitation' else 1)
        if block=='invitation' and inviter=='dev':
            assert all(row['basis']=='cast_exchange' for row in quotes)
            assert any(part['block']=='lead' for part in quotes[0]['attribution_witness']['parts'])
    assert [row['cast']['speaker'] for row in result['utterances'] if 'beckoned' in row['text']]==['narrator']


@pytest.mark.parametrize(
    ('case','continues','withdraws','explains'),
    [('witnessed',True,True,True), ('no_pause',True,True,True),
     ('new_arrival',True,True,False), ('wrong_report',True,True,False),
     ('different_actor',True,False,False), ('wrong_recipient',False,False,False)],
)
def test_source_roles_follow_a_physical_reaction(case, continues, withdraws, explains):
    from audiobook.core import Block, Document, digest
    from audiobook.dialogue_identity import for_rules
    from audiobook.full_cast import Analysis
    from audiobook.planner import RULES

    receipt_role = 'him' if case=='wrong_recipient' else 'her'
    subject = 'He' if case=='different_actor' else 'She'
    reporter = 'he' if case=='wrong_report' else 'she'
    arrival = ' Owen entered.' if case=='new_arrival' else ''
    withdrawal = '“I’m done.”' if case=='no_pause' else '“I need to stop.”'
    paragraphs = {
        'first':'“Should we move it?” he asked.',
        'second':'“I could try,” she said.',
        'entry':'So she did. The moment she lifted the lid—“Ow!”',
        'reports':f'“Mind your fingers,” he warned {receipt_role}. '
                  '“Right,” she said through clenched teeth. “I know.”',
        'withdrawal':f'A moment later, {subject.lower()} stepped back. {withdrawal}',
        'fall':f'He was still talking when she collapsed onto the bench.{arrival}',
        'pause':'“…”',
        'account':'“I could barely breathe, you saw me.”',
        'question':'He frowned. “Do you want to stop?”',
        'explanation':f'“It is sharper on this side,” {reporter} said. “It’s too much for me. You can finish.”',
        'wait':'He merely nodded.',
        'closing':'“I’ll leave it here. Thanks.”',
        'departure':'He watched her leave. Then he picked up his tools.',
    }
    if case=='no_pause':
        del paragraphs['pause']
    document = Document('The workshop','text','reported-exertion-and-follow-through',
                        [Block(block,line,{}) for block,line in paragraphs.items()])
    config = {'roles':{name.casefold():{'label':name} for name in ('Dev','Mira','Owen')}}
    analysis = Analysis(document,config,shared_speech=True,identity_revision=for_rules(RULES))
    source = [{'block':block,'start':0,'end':len(line),'visible_sha256':digest(line.encode())}
              for block,line in paragraphs.items()]
    choices = {}
    conflicts = set()
    for target in cast_analysis.targets(analysis):
        part = target['parts'][0]
        block,identifier = part['block'],target['id']
        if block=='pause':
            continue
        wording = paragraphs[block][part['start']:part['end']]
        role = 'dev' if block in ('first','question') or wording=='“Mind your fingers,”' else 'mira'
        report = {'verdict':'tentative','proposed_speaker':role,'reviewed_speaker':role}
        if block in ('first','second'):
            report.update(verdict='supported',witness=next(x for x in source if x['block']==block))
        if block in ('withdrawal','account','explanation','closing') or wording=='“I know.”':
            report.update(verdict='conflict',reviewed_speaker='owen')
            role = None
            conflicts.add(identifier)
        choices[identifier] = {'parts':target['proof'],'speaker':role,'request_sha256':'request',
                               'attribution_review':report}
    assert len(conflicts)==6
    receipt = {'revision':cast_analysis.REVISION,'source_sha256':document.source_sha256,'profile':None,
               'decisions':choices,'runs':[{'request_sha256':'request','targets':list(choices),'source':source}],
               'oversized':[]}
    result = plan(document,{'full_cast':{**config,'analysis':{**receipt,'sha256':key(receipt)}}})
    expected = {'reports':continues,'withdrawal':withdraws,'account':explains,
                'explanation':explains,'closing':explains}
    quotes = [q for q in result['full_cast']['quotation_fragments'] if q['id'] in conflicts]
    assert len(quotes)==6
    for quote in quotes:
        if expected[quote['parts'][0]['block']]:
            assert quote['speaker']=='mira' and quote['basis']=='cast_exchange'
        else:
            assert quote['speaker'] is None
    assert [row['cast']['speaker'] for row in result['utterances']
            if 'said through clenched teeth' in row['text']]==['narrator']


@pytest.mark.parametrize('case', ['name_line', 'named_action', 'given_name', 'shared_given_name',
                                  'new_arrival', 'missing_name', 'different_pronoun', 'separate_scene',
                                  'clipped_window', 'supported_rival'])
def test_named_two_person_exchange_replaces_only_tentative_speaker_choices(case):
    from audiobook.core import Block, Document, digest
    from audiobook.dialogue_identity import for_rules
    from audiobook.full_cast import Analysis
    from audiobook.planner import RULES

    reference = {'named_action':'Dane Liu smoothed his cuffs.','missing_name':'Daily totals'}.get(case,'Dane Liu')
    interruption = {'new_arrival':'Owen entered.', 'separate_scene':'Chapter Two'}.get(case,'Twelve jobs completed.')
    pronoun = 'she' if case=='different_pronoun' else 'he'
    reporting = 'said.' if case=='named_action' else 'explained.'
    paragraphs = {
        'reference':reference,
        'context':interruption,
        'prior':'He took one last look at the scoreboard.',
        'observation':'Mara woke, rubbing her eyes. She stared at him. “You finished all twelve?”',
        'check':'“Did I do too much?”',
        'pause':'She kept staring.',
        'account':f'“I may have done the work in the wrong order,” {pronoun} {reporting} '
                  '“I should have saved the easiest job for last.”',
        'why':'“Why is that?”',
        'worry':'“What if the final task is too simple now?”',
        'reaction':'“You’re going to make me laugh.”',
    }
    document = Document('Daily totals','text','two-named-participants-around-an-explanation',
                        [Block(block,line,{}) for block,line in paragraphs.items()])
    label = 'Dane' if case in ('given_name','shared_given_name') else 'Dane Liu'
    config = {'roles':{'dane':{'label':label},'mara':{'label':'Mara'},'owen':{'label':'Owen'}}}
    if case=='shared_given_name':
        config['roles']['wells'] = {'label':'Dane Wells'}

    analysis = Analysis(document,config,shared_speech=True,identity_revision=for_rules(RULES))
    source = [{'block':block,'start':0,'end':len(line),'visible_sha256':digest(line.encode())}
              for block,line in paragraphs.items()]
    if case=='clipped_window':
        source = source[1:]
    expected = {'observation':'mara','check':'dane','why':'mara','worry':'dane','reaction':'mara'}
    choices = {}
    for target in cast_analysis.targets(analysis):
        part = target['parts'][0]
        block,identifier = part['block'],target['id']
        role = 'dane' if block=='account' else 'owen'
        review = {'verdict':'tentative','proposed_speaker':role,'reviewed_speaker':role}
        if case=='supported_rival' and block=='why':
            review.update(verdict='supported',witness=next(row for row in source if row['block']==block))
        choices[identifier] = {'parts':target['proof'],'speaker':role,'request_sha256':'request',
                               'attribution_review':review}
    assert len(choices)==7
    receipt = {'revision':cast_analysis.REVISION,'source_sha256':document.source_sha256,'profile':None,
               'decisions':choices,'runs':[{'request_sha256':'request','targets':list(choices),'source':source}],
               'oversized':[]}
    result = plan(document,{'full_cast':{**config,'analysis':{**receipt,'sha256':key(receipt)}}})
    qualifies = case in ('name_line','named_action','given_name')
    for block,role in expected.items():
        quote, = [q for q in result['full_cast']['quotation_fragments'] if q['parts'][0]['block']==block]
        assert quote['speaker']==(role if qualifies else 'owen')
        if qualifies:
            assert quote['basis']=='cast_exchange'
            assert quote['attribution_witness']['parts'][0]['block']=='reference'
    assert all(row['cast']['speaker']=='narrator' for row in result['utterances']
               if 'She stared at him' in row['text'] or 'explained.' in row['text'])


@pytest.mark.parametrize('case', ['linked', 'other_addressee', 'new_topic', 'other_chair'])
def test_commissioned_report_resumes_after_the_chairs_brief_approval(case):
    from audiobook.core import Block, Document

    addressee = 'Ellis' if case=='other_addressee' else 'Park'
    chair = 'Ellis' if case=='other_chair' else 'Morgan'
    addition = ('“And by now, the trains should be here.”' if case=='new_topic'
                else '“And by now, the filters should be ready for the second test.”')
    paragraphs = {
        'call':f'“Chief {addressee},” said Morgan. “Please begin your report.”',
        'beat':'Park straightened his notebook.',
        'report':'“The pumps are running,” said Park. “I checked the filters during the night.”',
        'approval':'“Very good.”',
        'addition':addition,
        'closing':f'“Excellent,” said {chair}.',
    }
    source = Document('The plant','text','commissioned-report-after-approval',
                      [Block(block,line,{}) for block,line in paragraphs.items()])
    config = {'roles':{name.lower():{'label':name} for name in ('Morgan','Park','Ellis')}}
    result = plan(source,{'full_cast':config})
    quote, = [q for q in result['full_cast']['quotation_fragments'] if q['parts'][0]['block']=='addition']
    if case=='linked':
        assert quote['speaker']=='park' and quote['basis']=='verified_cast_report'
        assert [part['block'] for part in quote['attribution_witness']['parts']]==list(paragraphs)
    else:
        assert quote.get('basis')!='verified_cast_report'


@pytest.mark.parametrize('case', ['linked', 'same_name_new_paragraph', 'different_pronoun', 'different_pause'])
def test_named_reporter_resumes_after_their_pause_without_model_choices(case):
    from audiobook.core import Block, Document
    from audiobook.dialogue_explanations import group_fragments, witnessed_named_report_after_pause
    from audiobook.full_cast import Analysis

    pronoun = 'she' if case=='different_pronoun' else 'he'
    pauses = 'Price' if case=='different_pause' else 'Hale'
    paragraphs = {
        'first':'Hale swallowed. “We reached the bridge,” he said quietly. “The rope won’t hold.”',
        'pause':f'{pauses} trailed off. Price waited.',
        'resumes':f'Hale started to sweat. But {pronoun} said quickly, “I’ll bring another rope.”',
    }
    if case=='same_name_new_paragraph':
        del paragraphs['pause']
    source = Document('The bridge','text','named-reporter-resumes-after-pausing',
                      [Block(block,line,{}) for block,line in paragraphs.items()])
    config = {'roles':{'hale':{'label':'Hale'},'price':{'label':'Price'}}}
    analysis = Analysis(source,config)
    fragments = analysis.discovery['quotation_fragments']
    # The opener has already been identified from the earlier exchange.
    for quote in fragments:
        if quote['parts'][0]['block']=='first':
            quote.update(speaker='hale',basis='explicit_reporting_clause')
    matches = list(witnessed_named_report_after_pause(
        group_fragments(fragments),analysis.roles,analysis.document.blocks,analysis.block_order,lambda quote:quote['speaker']))
    if case in ('linked','same_name_new_paragraph'):
        assignments,proof = matches[0]
        (quote,owner), = assignments
        assert len(matches)==1 and quote['parts'][0]['block']=='resumes' and owner=='hale'
        assert [part['block'] for part in proof]==list(paragraphs)
    else:
        assert not matches


@pytest.mark.parametrize('case',['matched','separate_support','different_subject','partial_origin_window','approved_playback'])
def test_playback_accepts_an_agreed_original_with_same_subject_source_evidence(case):
    from audiobook.core import Block, Document, digest
    from audiobook.dialogue_identity import for_rules
    from audiobook.full_cast import Analysis
    from audiobook.planner import RULES

    gesture = 'She rubbed her eyes.' if case=='different_subject' else 'He rubbed his eyes.'
    paragraphs = {
        'original':f'“Wait,” he said. {gesture} “I think we should head back before sunrise.”',
        'start':'They played back the tape.',
        'sound':'They heard his voice.',
        'playback':'The last thing the tape picked up—“I think we should head back before sunrise.”',
    }
    if case=='separate_support':
        paragraphs['support'] = 'Dev recognized his own voice.'
    document = Document('The recording','text','playback-after-agreed-original',
                        [Block(block,text,{}) for block,text in paragraphs.items()])
    config = {'roles':{'dev':{'label':'Dev'},'mira':{'label':'Mira'}}}
    analysis = Analysis(document,config,shared_speech=True,identity_revision=for_rules(RULES))
    evidence = [{'block':block,'start':0,'end':len(text),'visible_sha256':digest(text.encode())}
                for block,text in paragraphs.items()]
    ranges = {'origin':evidence[:1],'playback':evidence[1:]}
    if case=='separate_support':
        ranges['origin'].append(evidence[-1])
    if case=='partial_origin_window':
        text = paragraphs['original']
        cut = text.index('“I think')
        ranges['origin'] = [{**evidence[0],'start':cut,'visible_sha256':digest(text[cut:].encode())}]
    runs = {request:{'request_sha256':request,'source':source,'targets':[]} for request,source in ranges.items()}
    choices = {}
    for q in cast_analysis.targets(analysis):
        block,identifier = q['parts'][0]['block'],q['id']
        request = 'origin' if block=='original' else 'playback'
        role = 'dev' if request=='origin' else 'mira' if case=='approved_playback' else None
        review = ({'proposed_speaker':role,'reviewed_speaker':role,'verdict':'tentative'} if role else
                  {'proposed_speaker':None,'reviewed_speaker':'mira','verdict':'unclear'})
        if case=='separate_support' and block=='original' and q['parts'][0]['start']>0:
            review.update(verdict='supported',witness=evidence[-1])
        choices[identifier] = {'parts':q['proof'],'speaker':role,'request_sha256':request,
                               'attribution_review':review}
        runs[request]['targets'].append(identifier)
    assert len(choices)==3
    receipt = {'revision':cast_analysis.REVISION,'source_sha256':document.source_sha256,'profile':None,
               'decisions':choices,'runs':list(runs.values()),'oversized':[]}
    result = plan(document,{'full_cast':{**config,'analysis':{**receipt,'sha256':key(receipt)}}})
    replay, = [q for q in result['full_cast']['quotation_fragments'] if q['parts'][0]['block']=='playback']
    if case in ('matched','separate_support'):
        assert replay['speaker']=='dev' and replay['basis']=='cast_exchange'
        assert [p['block'] for p in replay['attribution_witness']['parts']]==list(paragraphs)
    elif case=='approved_playback':
        assert replay['speaker']=='mira'
    else:
        assert replay['speaker'] is None


@pytest.mark.parametrize('case',['parallel','different_question','different_respondent','clipped_window','unsettled_first_pair'])
def test_parallel_reported_questions_keep_the_established_questioner_and_respondent(case):
    from audiobook.core import Block, Document, digest
    from audiobook.dialogue_identity import for_rules
    from audiobook.full_cast import Analysis
    from audiobook.planner import RULES

    next_question = ('Will the other shift finish by August?' if case=='different_question' else
                     'How many homes can the crew insulate by August?')
    respondent = 'She' if case=='different_respondent' else 'He'
    source = ('When she asked him, “How many homes can the crew insulate by July?” He answered promptly, '
              f'“Fifteen.” And to the next question, “{next_question}” {respondent} replied, “Twenty.”')
    document = Document('The contractor','text','reported-interview',[Block('interview',source,{})])
    config = {'roles':{name.lower():{'label':name} for name in ('Inez','Hector','Polly')}}
    analysis = Analysis(document,config,shared_speech=True,identity_revision=for_rules(RULES))
    targets = list(cast_analysis.targets(analysis))
    assert len(targets)==4
    choices = {}
    for index,(target,speaker) in enumerate(zip(targets,('inez','hector','inez','hector'),strict=True)):
        conflict = index>1 or (case=='unsettled_first_pair' and index==0)
        choices[target['id']] = {
            'parts':target['proof'],'speaker':None if conflict else speaker,'request_sha256':'request',
            'attribution_review':{'verdict':'conflict' if conflict else 'tentative','proposed_speaker':speaker,
                                  'reviewed_speaker':'polly' if conflict else speaker},
        }
    start = source.index('“Fifteen') if case=='clipped_window' else 0
    window = [{'block':'interview','start':start,'end':len(source),'visible_sha256':digest(source[start:].encode())}]
    receipt = {'revision':cast_analysis.REVISION,'source_sha256':document.source_sha256,'profile':None,
               'decisions':choices,'runs':[{'request_sha256':'request','targets':list(choices),'source':window}],
               'oversized':[]}
    result = plan(document,{'full_cast':{**config,'analysis':{**receipt,'sha256':key(receipt)}}})
    first,reply,second,last = result['full_cast']['quotation_fragments']
    if case=='parallel':
        assert [q['speaker'] for q in (first,reply,second,last)]==['inez','hector','inez','hector']
        assert all(q['attribution_witness']['parts']==window for q in (second,last))
        assert all(u['cast']['speaker']=='narrator' for u in result['utterances']
                   if 'asked him,' in u['text'] or 'to the next question' in u['text'])
    else:
        assert [q['speaker'] for q in (second,last)]==[None,None]


def test_portrayal_choices_keep_independent_context_without_assigning_its_speaker(tmp_path):
    from audiobook.cast_evidence import packets
    from audiobook.full_cast import Analysis

    source = tmp_path/'observatory.md'
    pawn = 'She pawned her entire set of heirlooms to keep the observatory open.'
    rescue = 'She gave up her place on the boat so the last pupil could go.'
    unrelated = 'Rowan deliberately refused the clerk’s offer, to everyone’s surprise.'
    source.write_text('\n\n'.join((
        '# The council', '“I will hear them out,” said Nessa.', 'The question went round the table.',
        pawn, 'The pupils stared in surprise.',
        '# The river', 'Nessa waited on the bank.', 'The ferryman lowered the ramp.',
        rescue, 'The pupil grinned in relief.', '“I can wait,” said Nessa.',
        '# The lobby', 'Nessa waited by the steps.', unrelated, '“Send them in,” said Rowan.',
    )), encoding='utf-8')
    graph = Analysis(inspect_source(source), {})
    role = next(identifier for identifier,row in graph.roles.items() if row['label']=='Nessa')
    previous = list(packets(graph,4096,role_evidence_revision=27))
    candidate = list(packets(graph,4096,role_evidence_revision=28))
    assert previous == [packet for packet in candidate if packet['group']!='choices_and_responses']
    episodes = [packet for packet in candidate if packet['role']==role and packet['group']=='choices_and_responses']
    assert len(episodes)==2
    assert len({row['scene'] for packet in episodes for row in packet['evidence']})==2
    for passage in (pawn,rescue):
        row, = [row for packet in episodes for row in packet['evidence'] if row['source']['text']==passage]
        assert not row['speech'] and not row['mentions'] and 'narrative_link' not in row
        part = row['source']
        assert graph.blocks[part['block']].source[part['start']:part['end']]==passage
    assert all(row['source']['text']!=unrelated for packet in episodes for row in packet['evidence'])
    refined = list(packets(graph,4096,role_evidence_revision=29))
    assert previous == [packet for packet in refined if packet['group']!='choices_and_responses']
    for packet in refined:
        if packet['group']=='choices_and_responses':
            prior, = [item for item in candidate if item['id']==packet['extraction_packet']]
            assert packet['evidence']==prior['evidence']
            assert packet['check_episode_actor']


def test_choice_review_rejects_a_bystander_and_an_unrelated_owned_line():
    from audiobook import cast_claims

    def card(identifier, text, label, *, spoken=False):
        start = text.index(label)
        speech = [{'speaker':label.lower(),'basis':'explicit_reporting_clause','start':0,'end':8}] if spoken else []
        return {'id':identifier,'chapter':'A ferry','scene':1,'source':{'text':text},'speech':speech,
                'mentions':[{'role':label.lower(),'start':start,'end':start+len(label)}]}

    sight = card('sight','There they reached what might be the largest ferry Dev had ever seen.','Dev')
    line = card('line','“Look!” said Inez.','Inez',spoken=True)
    action = card('act','From that day on, Inez took the late ferry.','Inez')
    cards = [sight,line,action]
    packet = {'id':'ferry','role':'inez','check_episode_actor':True,'evidence':cards,
              'labels':{'inez':'Inez','dev':'Dev'}}
    invented = {'role':'inez','statement':'Inez identified the ferry as belonging to Dev.',
                'scope':'event','facet':'relationships','basis':'narrator_assertion','stance':'asserted',
                'support':['sight','line'],'related_role':'dev'}
    accurate = {**invented,'statement':'Inez took the late ferry from that day on.',
                'support':['act'],'related_role':None}
    claims = [{**claim,'id':key(claim)[:24]} for claim in (invented,accurate)]

    class Reviewer:
        def decide(self,messages,schema,budget):
            properties = schema['properties']
            answers = {slot:{'verdict':'supported','scope':'event',
                             'witnesses':fields['properties']['witnesses']['items']['enum']}
                       for slot,fields in properties.items()}
            return answers,{}

    verdicts,validity,proof,_ = cast_claims.review(Reviewer,packet,cards,claims)
    wrong,right = [claim['id'] for claim in claims]
    assert verdicts=={wrong:'ambiguous',right:'supported'}
    # A stored permissive model verdict still passes through the source gate on replay.
    window = {'evidence':[row['id'] for row in cards],'claims':claims,'validity':validity,
              'witnesses':proof,'verdicts':dict.fromkeys(verdicts,'supported')}
    ledger = {'revision':cast_claims.REVISION,'packets':{'ferry':{'windows':{'all':window}}}}
    result = cast_claims.accepted([packet],ledger)['inez']
    assert set(result['claims'])=={right}


def test_characterization_retrieves_a_printed_source_of_satisfaction(tmp_path):
    from audiobook import cast_claims
    from audiobook.cast_evidence import packets
    from audiobook.full_cast import Analysis

    source = tmp_path/'return.md'
    outlook = 'From that day on, Tomas resolved to teach any pupil who came. True happiness came from seeing them learn.'
    i_reply = '“True freedom means leaving before anyone can ask for an explanation,” said Inez to Tomas.'
    source.write_text('\n\n'.join((
        '“The lesson is over,” said Tomas.', 'The old classroom had stone walls.', '“Wait here,” said Tomas.',
        outlook, 'Tomas locked the door.', 'A dog lay under a tree.', '“Let us go,” said Tomas.', i_reply,
    )), encoding='utf-8')
    graph = Analysis(inspect_source(source), {})
    role = next(identifier for identifier,row in graph.roles.items() if row['label']=='Tomas')

    def characterizing(revision):
        return [row['source']['text'] for packet in packets(graph,4096,role_evidence_revision=revision)
                if packet['role']==role and packet['group']=='characterization' for row in packet['evidence']]

    assert outlook not in characterizing(29)
    assert outlook in characterizing(30)
    older = list(packets(graph,4096,role_evidence_revision=30))
    current = list(packets(graph,4096,role_evidence_revision=31))
    assert older == [packet for packet in current if packet['group']!='outlook']
    by_role = {graph.roles[packet['role']]['label']:[row['source']['text'] for row in packet['evidence']]
               for packet in current if packet['group']=='outlook'}
    assert by_role=={'Tomas':[outlook], 'Inez':[i_reply]}
    routed = list(packets(graph,4096,role_evidence_revision=32))
    assert older == [packet for packet in routed if packet['group']!='outlook']

    class Extractor:
        def __init__(self, expected, *, commitment=False):
            self.expected = expected
            self.commitment = commitment

        def decide(self,messages,schema,budget):
            claims = schema['properties']['claims']
            assert claims['maxItems']==1
            assert claims['items']['properties']['basis']['enum']==[self.expected]
            assert json.loads(messages[-1]['content'])['evidence']['e1']['outlook_forms']==[self.expected]
            if self.commitment:
                assert 'stance' not in claims['items']['properties']
                return {'claims':[{'facet':'wants_and_costs','basis':self.expected,'scope':'recurring_habit',
                                   'statement':'The character values personal freedom.',
                                   'support':['e1'],'related':'none'}]},{}
            return {'claims':[]},{}

    for packet in routed:
        if packet['group']=='outlook':
            expected = 'narrator_assertion' if packet['role']==role else 'self_report'
            assert cast_claims.extract(Extractor(expected),packet,packet['evidence'])==([], {})
    final = list(packets(graph,4096,role_evidence_revision=33))
    assert older == [packet for packet in final if packet['group']!='outlook']
    for packet in final:
        if packet['group']=='outlook':
            expected = 'narrator_assertion' if packet['role']==role else 'self_report'
            claims,_ = cast_claims.extract(Extractor(expected,commitment=True),packet,packet['evidence'])
            claim, = claims
            assert claim['stance']==('asserted' if expected=='narrator_assertion' else 'claimed')
            assert 'extraction_packet' not in packet
    reviewed = list(packets(graph,4096,role_evidence_revision=34))
    assert older == [packet for packet in reviewed if packet['group']!='outlook']
    previous = {packet['role']:packet['id'] for packet in final if packet['group']=='outlook'}
    assert {packet['role']:packet['extraction_packet'] for packet in reviewed
            if packet['group']=='outlook'}==previous


@pytest.mark.parametrize('later,standing',[
    ('She had known it all along.',True),
    ('He had known it all along.',False),
    ('Until today she had only cared about the salary.',False),
])
@pytest.mark.parametrize('numbered',[False,True])
def test_temporal_outlook_review_requires_a_recall_of_the_same_view(later,standing,numbered):
    from audiobook import cast_claims

    view = 'Helping the pupils, she thought, was the real reward.'
    story = f'Inez took the promotion. {view} {later}'
    card = {'id':'school','source':{'text':story},'chapter':'The promotion','scene':1,'speech':[],
            'mentions':[{'role':'inez','start':0,'end':4}]}
    packet = {'id':'outlook','group':'outlook','role':'inez','labels':{'inez':'Inez'},'evidence':[card],
              'check_episode_actor':True,'claim_scope':True,'review_outlook_time':True,
              'numbered_outlook_witness':numbered}
    claim = {'role':'inez','statement':'Inez considers helping the pupils the real reward.',
             'scope':'narrative_phase','facet':'wants_and_costs','basis':'narrator_assertion',
             'stance':'asserted','support':[card['id']],'related_role':None}
    claim_id = key(claim)[:24]
    claim['id'] = claim_id
    calls = []

    class Reader:
        def decide(self,messages,schema,budget):
            calls.append(json.loads(messages[-1]['content']))
            if 'witness' in schema['properties']:
                return {'witness':'e3' if numbered else 'prior_outlook'},{}
            return {'c1':{'verdict':'supported','scope':'narrative_phase','witnesses':['l1','l2']}},{}

    verdicts,validity,proof,receipt = cast_claims.review(Reader,packet,[card],[claim])
    assert verdicts=={claim_id:'supported'}
    assert validity=={claim_id:'recurring_habit' if standing else 'narrative_phase'}
    assert len(calls)==(2 if standing else 1)
    assert ('outlook_time_review' in receipt)==standing
    if standing:
        if numbered:
            assert calls[1]=={'character':'Inez','outlook':view,
                              'sentences':{'e1':'Inez took the promotion.','e2':view,'e3':later}}
        else:
            assert calls[1]['preceding_evidence']==['Inez took the promotion.',view]
            assert calls[1]['prior_outlook']==later
        assert story[proof[claim_id][1]['start']:proof[claim_id][1]['end']]==f'{view} {later}'
    window = {'evidence':['school'],'claims':[claim],'validity':validity,'witnesses':proof,'verdicts':verdicts}
    ledger = {'revision':cast_claims.REVISION,'packets':{'outlook':{'windows':{'all':window}}}}
    result = cast_claims.accepted([packet],ledger)['inez']
    resolved, = result['claims'].values()
    assert resolved['scope']==validity[claim_id]



@pytest.mark.parametrize(('continuation', 'supported'), [
    ('“It is worse than I expected.”', False),
    ('“I regularly struggle to find my singing voice.”', True),
])
def test_lasting_self_report_uses_the_characters_spoken_predicate(continuation, supported):
    from audiobook.cast_claims import witness_supports_actor

    opening = '“It’s—”'
    lead = 'Nora regularly struggles to find her singing voice.'
    text = ' '.join((opening, lead, continuation))
    begin = text.index(continuation)
    role = 'nora'
    line = {'source':{'text':text}, 'mentions':[],
            'speech':[{'speaker':role,'basis':'manual','start':0,'end':len(opening)},
                      {'speaker':role,'basis':'manual','start':begin,'end':len(text)}],
            'reporting':[{'start':len(opening)+1,'end':begin}]}
    claim = {'role':role,'facet':'speech_behavior','scope':'recurring_habit','basis':'self_report',
             'statement':'Nora regularly struggles to find her singing voice.'}
    proof = [{'evidence':'line','start':0,'end':len(text)}]
    assert witness_supports_actor(claim,proof,{'line':line},source_roles=True)
    assert witness_supports_actor(claim,proof,{'line':line},source_roles=True,check_spoken_claim_basis=True)==supported


@pytest.mark.parametrize(('anchor', 'supported'), [('Nora', True), ('She', False)])
def test_retrieved_narrative_turning_point_needs_a_character_witness(anchor, supported):
    from audiobook.cast_claims import witness_supports_actor

    line = f'{anchor} finally understood why the work had felt impossible before.'
    evidence = {'line': {'id':'line','source':{'text':line},'speech':[],
                         'mentions':[{'role':'nora','start':0,'end':len(anchor)}] if supported else [],
                         'retrieval':{'channel':'semantic','character_link':'candidate'}}}
    proof = [{'evidence':'line','start':0,'end':len(line)}]
    claim = {'role':'nora','facet':'narrative_change','scope':'narrative_phase','basis':'narrator_assertion',
             'statement':'Nora understood why the work had felt impossible before.'}
    assert witness_supports_actor(claim,proof,evidence,source_roles=True,portrayal_owner=True)
    assert witness_supports_actor(claim,proof,evidence,source_roles=True,portrayal_owner=True,
                                  check_turning_point_owner=True)==supported


def test_archetype_requires_durable_support_for_behavior_regardless_of_pressure():
    from audiobook.cast_persona import unsupported_independence, verify

    section = {'topic':'archetype',
               'text':'Rae encourages others and expresses excitement regardless of pressure.',
               'claims':['encouragement']}
    claim = {'statement':'Rae encourages others and expresses excitement in the arena.',
             'scope':'event','stance':'asserted','basis':'observed_behavior','facet':'speech_behavior'}
    verdicts, evidence = verify(lambda:None,[section],{'encouragement':claim},{})
    assert verdicts==['unsettled']
    assert evidence['unwitnessed_unconditional_behavior']==[0]
    explicit = {**claim,'scope':'recurring_habit','statement':section['text']}
    assert not unsupported_independence(section,[explicit])
    assert unsupported_independence(section,[{**explicit,'scope':'event'}])
    assert unsupported_independence(section,[{**explicit,'statement':section['text'].replace('pressure','weather')}])
    assert unsupported_independence(section,[{**explicit,'statement':section['text'].replace('pressure','pressing needs')}])
    assert not unsupported_independence({**section,'text':'Rae encourages others in the arena.'},[claim])


@pytest.mark.parametrize('text,second_scene,second_scope,withheld',[
    ('Rae urges Miko to perform well while asking about the match origins.',2,'event',True),
    ('While asking about the match origins, Rae urges Miko to perform well.',2,'event',True),
    ('Rae encourages Miko to perform well at the same time as asking about the match origins.',2,'event',True),
    ('Rae urges Miko to perform well while asking about the match origins.',1,'event',False),
    ('Rae urges Miko to perform well while asking about the match origins.',2,'recurring_habit',False),
    ('Rae urges Miko to perform well in one scene and asks about the match origins in another.',2,'event',False),
    ('Rae urges Miko to perform well, while Miko disputes the match origins.',2,'event',False),
])
def test_biography_concurrent_actions_need_a_shared_source_occasion(text,second_scene,second_scope,withheld):
    from audiobook.cast_persona import unsupported_simultaneity

    proof = {'facet':'speech_behavior','scope':'event','stance':'asserted','basis':'observed_behavior'}
    cards = [
        {**proof,'statement':'Rae encourages Miko to perform well.','witnesses':[{'evidence':'first'}]},
        {**proof,'statement':'Rae asks about the origin of a match.','scope':second_scope,
         'witnesses':[{'evidence':'second'}]},
    ]
    evidence = {'first':{'chapter':'a','scene':1},'second':{'chapter':'a','scene':second_scene}}
    section = {'topic':'archetype','text':text}
    assert unsupported_simultaneity(section,cards,evidence,character='Rae')==withheld
    assert not unsupported_simultaneity(section,cards,evidence,character='Rae',
                                        repeated_sites={'second':('a',1)})


def test_biography_replays_a_saved_false_concurrent_action_without_rewriting_the_evidence():
    from audiobook import cast_persona

    proof = {'facet':'speech_behavior','scope':'event','stance':'asserted','basis':'observed_behavior'}
    statements = {'first':'Rae encourages Miko to perform well.',
                  'second':'Rae asks about the origin of a match.'}
    evidence = {identifier:{'id':identifier,'chapter':'a','scene':index,
                            'source':{'block':identifier,'start':0,'text':statement}}
                for index,(identifier,statement) in enumerate(statements.items())}
    claims = {identifier:{**proof,'id':identifier,'statement':statement,'support':[identifier],
                          'witnesses':[{'evidence':identifier,'start':0,'end':len(statement)}]}
              for identifier,statement in statements.items()}
    section = {'topic':'archetype','text':'Rae urges Miko to perform well while asking about the match origins.',
               'claims':list(claims)}
    verdicts,receipt = cast_persona.verify(lambda:pytest.fail('The source witnesses disprove simultaneity.'),
                                           [section],claims,evidence,character='Rae')
    assert verdicts==['unsettled']
    assert receipt=={'unlinked_simultaneous_actions':[0]}
    saved = {'sections':[section],'verdicts':['supported'],'claims':list(claims),'character':'Rae'}
    results = {'rae':{'claims':claims,'evidence':evidence,'review':{},'unresolved':[]}}
    ledger = {'personas':{'rae':{'old':saved}}}
    old = dict(cast_persona.biographies(results,{**ledger,'persona_revision':28}))['rae']
    current = dict(cast_persona.biographies(results,{**ledger,'persona_revision':29}))['rae']
    assert old['sections']==[section]
    assert current['sections']==[]
    assert current['claims']==old['claims']
    assert saved['verdicts']==['supported']


@pytest.mark.parametrize('quote,after,witness,statement,stance,supported',[
    ('“If the gate is jammed, it hardly shows,”', '', None,
     'Nora observes that the gate is jammed.', 'asserted', False),
    ('“If the gate is jammed, it hardly shows,”', '', 'it hardly shows',
     'Nora observes that the gate is jammed.', 'asserted', False),
    ('“Unless the gate is jammed, it will open,”', '', None,
     'Nora observes that the gate is jammed.', 'asserted', False),
    ('“If the gate is jammed, it hardly shows,”', '', None,
     'Nora said that a jam would be hard to see.', 'asserted', True),
    ('“If the gate is jammed, it hardly shows,”', '', None,
     'Nora considers whether the gate might be jammed.', 'hypothetical', True),
    ('“If the gate is jammed, it hardly shows,”', ' Nora could see a rock in the hinge.', None,
     'Nora sees a rock in the hinge.', 'asserted', True),
    ('“If the gate is jammed, it hardly shows. I checked the hinge,”', '', None,
     'Nora observes the gate hinge.', 'asserted', True),
])
def test_conditional_dialogue_cannot_supply_an_asserted_narrator_claim(
        quote, after, witness, statement, stance, supported):
    from audiobook.cast_claims import witness_supports_actor

    reporting = ' said Nora.'
    text = quote + reporting + after
    begin = text.index(witness) if witness else 0
    end = begin+len(witness) if witness else len(text)
    claim = {'role':'nora','facet':'speech_behavior','scope':'event','basis':'narrator_assertion',
             'statement':statement,'stance':stance}
    proof = [{'evidence':'line','start':begin,'end':end}]
    card = {'source':{'text':text},'mentions':[],
            'speech':[{'speaker':'nora','basis':'explicit_reporting_clause','start':0,'end':len(quote)}],
            'reporting':[{'start':len(quote),'end':len(quote)+len(reporting)}]}
    assert witness_supports_actor(claim,proof,{'line':card},source_roles=True)
    assert witness_supports_actor(claim,proof,{'line':card},source_roles=True,
                                  check_conditional_claim_basis=True)==supported


@pytest.mark.parametrize('statement,scope,rejected',[
    ('Nora confirmed that it was not the case.', 'event', True),
    ('Nora denied it.', 'event', True),
    ('Nora agreed.', 'event', True),
    ('Nora agreed to lead the patrol.', 'event', False),
    ('Nora agreed reluctantly.', 'event', False),
    ('Nora confirmed that the bell was silent.', 'event', False),
    ('Nora agreed.', 'recurring_habit', False),
])
def test_unspecified_replies_are_not_used_as_character_observations(statement, scope, rejected):
    from audiobook.cast_claims import unspecified_reply

    claim = {'role':'nora','facet':'speech_behavior','scope':scope,'statement':statement}
    assert unspecified_reply(claim,{'nora':'Nora'}) == rejected


@pytest.mark.parametrize('statement,source,facet,speech,before,rejected',[
    ('Nora kept overshooting her movements.', 'She kept missing her footing.',
     'speech_behavior', False, '', True),
    ('Nora’s posture was imposing.', 'The onlookers stopped to look at her.',
     'speech_behavior', False, '“Come here,” she called. ', True),
    ('Nora maintained a strong presence.', 'The onlookers stepped back as Nora arrived.',
     'speech_behavior', False, '', True),
    ('Nora spoke with a clipped voice as she gestured.', 'She gestured once.',
     'speech_behavior', False, '', True),
    ('Nora’s strong presence changed during the address.', 'Her formerly gravelly voice softened.',
     'speech_behavior', False, '', False),
    ('Nora’s strong presence changed during the address.', '“Only this once. Think about that.”',
     'speech_behavior', True, '', False),
    ('Nora never whimpered after losing her footing.', 'She did not whimper.',
     'speech_behavior', False, '', False),
    ('Nora kept overshooting her movements.', 'She kept missing her footing.',
     'embodiment', False, '', False),
])
def test_physical_portrayal_needs_an_exact_speech_witness(statement, source, facet, speech, before, rejected):
    from audiobook.cast_claims import missing_speech_witness

    start,end = len(before),len(before)+len(source)
    marks = [{'speaker':'nora','basis':'explicit_reporting_clause','start':0,'end':start}] if before else []
    if speech:
        marks.append({'speaker':'nora','basis':'explicit_reporting_clause','start':start,'end':end})
    evidence = {'witness':{'source':{'text':before+source},'speech':marks}}
    claim = {'role':'nora','facet':facet,'statement':statement}
    assert missing_speech_witness(claim,[{'evidence':'witness','start':start,'end':end}],evidence) == rejected


@pytest.mark.parametrize('source,viewpoint,only_last,quoted,rejected',[
    ('Across from him stood Nora. She looked tired. Probably as tired as Milo looked.',None,False,False,True),
    ('Milo saw Nora looking tired.',None,False,False,True),
    ('Nora saw the door open, and Milo looked exhausted.',None,False,False,True),
    ('Nora saw Milo looking tired.',None,False,False,False),
    ('Nora saw Milo shout “Stop!”',None,False,True,False),
    ('At last, Nora could see Milo swaying.',None,False,False,False),
    ('Nora stopped. She noticed Milo swaying.',None,False,False,False),
    ('Nora stopped. She noticed Milo swaying.',None,True,False,True),
    ('Milo called to Nora. She noticed Milo swaying.',None,False,False,True),
    ('I saw Milo swaying.', 'nora',False,False,False),
    ('I saw Milo swaying.', 'ruth',False,False,True),
    ('“Nora saw Milo looking tired,” said Ruth.',None,False,True,True),
])
def test_narrated_visual_observation_requires_the_named_observer(source, viewpoint, only_last, quoted, rejected):
    import re

    from audiobook.boundaries import sentence_spans
    from audiobook.cast_claims import missing_observer_witness

    labels = {'nora':'Nora','milo':'Milo','ruth':'Ruth'}
    names = [{'role':role,'start':m.start(),'end':m.end()}
             for role,label in labels.items() for m in re.finditer(r'\b'+label+r'\b',source)]
    speech = ([{'speaker':'ruth','basis':'explicit_reporting_clause',
                'start':source.index('“'),'end':source.index('”')+1}] if quoted else [])
    row = {'id':'p','source':{'text':source},'mentions':names,'speech':speech}
    if viewpoint:
        row['viewpoint'] = {'speaker':viewpoint}
    sentences = list(sentence_spans(source))
    if only_last:
        sentences = sentences[-1:]
    proof = [{'evidence':'p','start':s['start'],'end':s['end']} for s in sentences]
    claim = {'role':'nora','related_role':'milo','facet':'relationships','basis':'narrator_assertion',
             'stance':'asserted','statement':'Nora observes Milo looking tired.'}
    assert missing_observer_witness(claim,proof,{'p':row},labels) == rejected
    for statement,basis in (('Nora views Milo as a rival.','narrator_assertion'),
                            ('Nora observes Milo looking tired.','self_report')):
        assert not missing_observer_witness({**claim,'statement':statement,'basis':basis},proof,{'p':row},labels)


def test_review_and_saved_dossier_require_a_witnessed_observer():
    import re

    from audiobook import cast_claims

    labels = {'nora':'Nora','milo':'Milo'}
    evidence = []
    claims = []
    for identifier,text in (
        ('looking','Nora appeared exhausted. Probably as tired as Milo looked.'),
        ('seeing','Nora saw Milo looking exhausted.'),
    ):
        names = [{'role':role,'start':match.start(),'end':match.end()} for role,label in labels.items()
                 for match in re.finditer(r'\b'+label+r'\b',text)]
        evidence.append({'id':identifier,'source':{'text':text},'chapter':'One','scene':1,
                         'mentions':names,'speech':[]})
        claim = {'role':'nora','related_role':'milo','facet':'relationships','scope':'event',
                 'basis':'narrator_assertion','stance':'asserted','support':[identifier],
                 'statement':'Nora saw Milo looking exhausted.'}
        claims.append({**claim,'id':key(claim)[:24]})
    packet = {'id':'observers','role':'nora','labels':labels,'evidence':evidence,'check_observer_witness':True}

    class Reviewer:
        def decide(self,messages,schema,budget):
            return {slot:{'verdict':'supported','scope':'event',
                          'witnesses':fields['properties']['witnesses']['items']['enum']}
                    for slot,fields in schema['properties'].items()},{}

    verdicts,validity,proof,_ = cast_claims.review(Reviewer,packet,evidence,claims)
    wrong,right = [claim['id'] for claim in claims]
    assert verdicts == {wrong:'ambiguous',right:'supported'}
    window = {'evidence':['looking','seeing'],'claims':claims,'validity':validity,'witnesses':proof,
              'verdicts':dict.fromkeys(verdicts,'supported')}
    ledger = {'revision':cast_claims.REVISION,'packets':{'observers':{'windows':{'all':window}}}}
    result = cast_claims.accepted([packet],ledger)['nora']
    assert set(result['claims']) == {right}
    assert {row['claim']['id'] for row in result['unresolved']} == {wrong}


@pytest.mark.parametrize('source,quote,rejected',[
    ("The reporters asked Milo to describe Vera. By the way he told it, Vera's strength was legendary.",False,True),
    ('The reporters asked Vera to describe Milo. Vera said little.',False,True),
    ('The reporters asked Milo to describe Vera. Her friend later described Milo as gentle.',False,True),
    ('The reporters asked Milo to describe Vera. Later the reporters described Milo as gentle.',False,False),
    ('The reporters asked Milo to describe Vera. Milo was described by the reporters as gentle.',False,False),
    ('The reporters asked Milo to describe Vera. “Milo looks gentle,” said the reporters.',True,False),
    ('The reporters asked Milo to describe Vera. “Milo looks gentle?” asked the reporters.',True,True),
    ('The reporters asked Milo to describe Vera. “Vera looks gentle,” said the reporters.',True,True),
    ('The reporters described Milo as gentle without comment.',False,False),
])
def test_a_description_request_does_not_establish_a_report(source,quote,rejected):
    import re

    from audiobook import cast_claims

    names = [{'role':match[0].lower(),'start':match.start(),'end':match.end()}
             for match in re.finditer(r'\b(?:Milo|Vera)\b',source)]
    labels = {'milo':'Milo','vera':'Vera','reporters':'The reporters'}
    speech = ([{'speaker':'reporters','basis':'explicit_reporting_clause',
                'start':source.index('“'),'end':source.index('”')+1}] if quote else [])
    row = {'id':'p','source':{'text':source},'chapter':'The interview','scene':1,'mentions':names,'speech':speech}
    claim = {'role':'milo','related_role':None,'facet':'relationships','scope':'event',
             'basis':'narrator_assertion','stance':'asserted','support':['p'],
             'statement':'The narrator states that Milo is described by the reporters as gentle.'}
    claim['id'] = key(claim)[:24]
    packet = {'id':'interview','role':'milo','labels':labels,'evidence':[row],'check_description_request':True}

    class Reviewer:
        def decide(self,messages,schema,budget):
            fields = schema['properties']['c1']['properties']
            return {'c1':{'verdict':'supported','scope':'event',
                          'witnesses':fields['witnesses']['items']['enum']}},{}

    verdicts,validity,proof,_ = cast_claims.review(Reviewer,packet,[row],[claim])
    assert verdicts == {claim['id']: 'ambiguous' if rejected else 'supported'}
    window = {'evidence':['p'],'claims':[claim],'validity':validity,'witnesses':proof,
              'verdicts':{claim['id']:'supported'}}
    ledger = {'revision':cast_claims.REVISION,'packets':{'interview':{'windows':{'all':window}}}}
    accepted = cast_claims.accepted([packet],ledger)['milo']
    assert set(accepted['claims']) == (set() if rejected else {claim['id']})


@pytest.mark.parametrize('source,quoted,scope',[
    ('At noon Mina flinched when the bell rang. Pavel saw the reaction.',False,'event'),
    ('Pavel worked at the station for ten years. Mina flinched when the bell rang.',False,'event'),
    ('Pavel worked at the station for ten years, but Mina flinched when the bell rang.',False,'event'),
    ('While Pavel worked at the station for ten years, Mina flinched when the bell rang.',False,'event'),
    ('Mina could start working at the station in the next few days.',False,'event'),
    ('Mina flinched and then said, “I worked for ten years.”',True,'event'),
    ('Mina filled in for Pavel throughout the winter.',False,'narrative_phase'),
    ('From the flood in November until repairs ended in spring, Mina filled in for Pavel.',False,'narrative_phase'),
    ('For six months Mina filled in for Pavel.',False,'narrative_phase'),
    ('For six months, Mina filled in for Pavel.',False,'narrative_phase'),
    ('Mina took care of Pavel throughout his childhood.',False,'narrative_phase'),
])
def test_single_scene_portrayal_phase_needs_printed_duration(source, quoted, scope):
    import re

    from audiobook import cast_claims

    mentions = [{'role':m[0].lower(),'start':m.start(),'end':m.end()}
                for m in re.finditer(r'\b(?:Mina|Pavel)\b',source)]
    speech = ([{'speaker':'mina','basis':'manual','start':source.index('“'),'end':source.index('”')+1}]
              if quoted else [])
    row = {'id':'e','source':{'text':source},'chapter':'One','scene':1,'mentions':mentions,'speech':speech}
    statement = ('Mina filled in for Pavel.' if 'filled' in source
                 else 'Mina reacts to Pavel or the events around him.')
    claim = {'role':'mina','related_role':'pavel','facet':'relationships','scope':'narrative_phase',
             'basis':'narrator_assertion','stance':'asserted','support':['e'],'statement':statement}
    claim['id'] = key(claim)[:24]
    packet = {'id':'p','role':'mina','labels':{'mina':'Mina','pavel':'Pavel'},'evidence':[row],
              'check_portrayal_phase':True}

    class Reviewer:
        def decide(self,messages,schema,budget):
            fields = schema['properties']['c1']['properties']
            return {'c1':{'verdict':'supported','scope':'narrative_phase',
                          'witnesses':fields['witnesses']['items']['enum']}},{}

    verdicts,validity,proof,_ = cast_claims.review(Reviewer,packet,[row],[claim])
    assert verdicts == {claim['id']:'supported'}
    assert validity == {claim['id']:scope}
    saved = {'evidence':['e'],'claims':[claim],'validity':{claim['id']:'narrative_phase'},
             'witnesses':proof,'verdicts':verdicts}
    ledger = {'revision':cast_claims.REVISION,'packets':{'p':{'windows':{'all':saved}}}}
    projected, = cast_claims.accepted([packet],ledger)['mina']['claims'].values()
    assert projected['scope'] == scope
    assert projected['witnesses'] == proof[claim['id']]


@pytest.mark.parametrize('basis,statement,source,spoken,rejected',[
    ('self_report','Mina is addressed as Captain by Vera.',
     '“Good morning,” Vera said. “Thank you, Captain,” Mina said.',
     (('vera','“Good morning,”'),('mina','“Thank you, Captain,”')),True),
    ('self_report','Mina is addressed as Captain by Vera.',
     '“Good morning, Captain,” Vera said. “Thank you,” Mina said.',
     (('vera','“Good morning, Captain,”'),('mina','“Thank you,”')),False),
    ('self_report','Mina is addressed as Captain by Vera.',
     '“Vera called me Captain,” Mina said.',(('mina','“Vera called me Captain,”'),),False),
    ('self_report','Mina is addressed as Captain by Vera.',
     '“Thank you, Captain,” Mina said. Earlier that morning Vera had called Mina Captain.',
     (('mina','“Thank you, Captain,”'),),False),
    ('self_report','Mina is addressed as Captain by Vera.',
     '“Thank you, Captain,” Mina said. Then Vera called Mina Captain.',
     (('mina','“Thank you, Captain,”'),),False),
    ('inference','Vera speculates that the gate will open.',
     '“It might open,” Vera said.',(('vera','“It might open,”'),),True),
    ('inference','Vera tells her that the gate will open.',
     '“It will open, Mina,” Vera said.',(('vera','“It will open, Mina,”'),),False),
    ('narrator_assertion','Mina compares the spectacle to a fair.',
     'It reminded him of a fair. The lights kept flaring.',(),True),
    ('narrator_assertion','Mina compares the spectacle to a fair.',
     'It reminded Mina of a fair. The lights kept flaring.',(),False),
    ('narrator_assertion','Mina compares the spectacle to a fair.',
     'It reminded him of a fair. “It looks like a fair to me,” Mina said.',
     (('mina','“It looks like a fair to me,”'),),False),
    ('narrator_assertion','Mina announces the result while observing the crowd.',
     'When he stepped outside, he saw the crowd. “It is over,” Mina announced.',
     (('mina','“It is over,”'),),True),
    ('narrator_assertion','Mina announces the result while observing the crowd.',
     'When the doors opened, Mina saw the crowd. “It is over,” she announced.',
     (('mina','“It is over,”'),),False),
])
def test_dossier_claim_keeps_the_named_speaker_listener_or_perceiver(basis,statement,source,spoken,rejected):
    import re

    from audiobook import cast_claims

    labels = {'mina':'Mina','vera':'Vera'}
    speech = [{'speaker':actor,'basis':'explicit_reporting_clause','start':source.index(line),
               'end':source.index(line)+len(line)} for actor,line in spoken]
    mentions = [{'role':m[0].lower(),'start':m.start(),'end':m.end()}
                for m in re.finditer(r'\b(?:Mina|Vera)\b',source)]
    row = {'id':'e','source':{'text':source},'chapter':'One','scene':1,'mentions':mentions,'speech':speech}
    claim = {'role':'mina','related_role':'vera','facet':'relationships','scope':'event',
             'basis':basis,'stance':'asserted','support':['e'],'statement':statement}
    claim['id'] = key(claim)[:24]
    packet = {'id':'p','role':'mina','labels':labels,'evidence':[row],'check_claim_participant':True}

    class Reviewer:
        def decide(self,messages,schema,budget):
            fields = schema['properties']['c1']['properties']
            return {'c1':{'verdict':'supported','scope':'event',
                          'witnesses':fields['witnesses']['items']['enum']}},{}

    verdicts,validity,proof,_ = cast_claims.review(Reviewer,packet,[row],[claim])
    assert verdicts == {claim['id']: 'ambiguous' if rejected else 'supported'}
    window = {'evidence':['e'],'claims':[claim],'validity':validity,'witnesses':proof,
              'verdicts':{claim['id']:'supported'}}
    ledger = {'revision':cast_claims.REVISION,'packets':{'p':{'windows':{'all':window}}}}
    result = cast_claims.accepted([packet],ledger)['mina']
    assert set(result['claims']) == (set() if rejected else {claim['id']})


@pytest.mark.parametrize('gap,include_tag,owner,expected',[
    (' ',True,'vera',True),
    (' ',False,'vera',False),
    (' ',True,'mina',False),
    (' Mina turned to the exit. ',True,'vera',False),
    ('\n\n',True,'vera',False),
])
def test_contextual_speech_requires_its_adjacent_source_report(gap,include_tag,owner,expected):
    from audiobook.cast_claims import witnessed_participant_speech

    opening,tag,line = '“First,”','said Vera.','“Second.”'
    source = opening+' '+tag+gap+line
    start,end = len(opening)+1,len(opening)+1+len(tag)
    speech = {'start':end+len(gap),'end':len(source),'speaker':owner,'basis':'contextual_speaker'}
    row = {'id':'e','source':{'text':source},'reporting':[{'start':start,'end':end}],
           'mentions':[{'role':'vera','start':source.index('Vera'),'end':source.index('Vera')+4}],
           'speech':[{'start':0,'end':len(opening),'speaker':'vera','basis':'explicit_reporting_clause'},speech]}
    proof = [{'evidence':'e','start':speech['start'],'end':speech['end']}]
    if include_tag:
        proof.append({'evidence':'e','start':start,'end':end})
    assert witnessed_participant_speech(row,speech,proof) == expected


def test_saved_voice_observation_reaches_an_upgraded_actor_without_repeating_attribution(
    tmp_path,local_model,monkeypatch,
):
    from audiobook import cast_evidence, dialogue_identity, planner
    from audiobook.cast_dossier_repair import reading_layout

    source=tmp_path/'greeting.txt'
    source.write_text('Mira said, “Come inside.”\n\nThe voice was high, almost musical.\n\n'
                      'Jon said, “Thank you.”',encoding='utf-8')
    doc=inspect_source(source)
    store=Store(tmp_path/'state')
    checkpoint=tmp_path/'checkpoint.json'
    def prepare(rule):
        return cast_analysis.enhanced_policy(store,doc,{'full_cast':{}},checkpoint,
            identity_revision=dialogue_identity.for_rules(rule),
            source_voice_fit=planner.CAST_SOURCE_VOICE_FIT[rule],shared_speech=True)

    with monkeypatch.context() as old:
        old.setattr(cast_evidence,'ROLE_EVIDENCE_REVISION',71)
        prior=prepare('faithful-590')
    original=plan(doc,prior,rule_revision='faithful-590')
    roles={r['label']:r['id'] for r in original['full_cast']['roles']}
    mira,jon=roles['Mira'],roles['Jon']
    def proposal(reading,role):
        return reading['full_cast']['dossiers'][role]['actor_proposal']

    assert proposal(original,mira)['profile']['pitch']!='high'
    upgraded=plan(doc,prior)
    assert proposal(upgraded,mira)['status']=='needs_refresh'
    assert proposal(upgraded,jon)['profile']==proposal(original,jon)['profile']
    local_model.clear()
    current=plan(doc,prepare(planner.RULES))
    assert proposal(current,mira)['profile']['pitch']=='high'
    assert proposal(current,jon)['profile']==proposal(original,jon)['profile']
    assert current['policy']['full_cast']['analysis']['actors']['profiles'][jon]==(
        prior['full_cast']['analysis']['actors']['profiles'][jon])
    assert reading_layout(original)==reading_layout(current)
    assert not any('requested' in event for event in local_model if isinstance(event,dict))
    assert plan(doc,prior,rule_revision='faithful-590')==original


def test_register_upgrade_preserves_the_neighbor_reference_seed(tmp_path,local_model,monkeypatch):
    from audiobook import cast_evidence,cast_reference

    source=tmp_path/'greeting.txt'
    source.write_text('Mira said, “Come inside.”\n\nThe voice was high, almost musical.\n\n'
                      'Jon said, “Thank you.”',encoding='utf-8')
    store=Store(tmp_path/'state')
    with monkeypatch.context() as old:
        old.setattr(cast_evidence,'ROLE_EVIDENCE_REVISION',71)
        old.setattr(jobs,'RULES','faithful-590')
        jid=jobs.create(store,source,'cast:james-burke',{'full_cast':{}},cast_analysis='auto')['job']
    before=store.get(jid)['plan']['full_cast']
    roles={r['label']:r['id'] for r in before['roles']}
    mira,jon=roles['Mira'],roles['Jon']
    initial=before['dossiers'][jon]['actor_proposal']
    assert initial.get('reference_seed_offset')
    jobs.repair(store,jid,upgrade_rules=True)
    pending=store.get(jid)
    assert cast_reference.stale_roles(pending)==[mira]
    assert pending['plan']['full_cast']['dossiers'][jon]['actor_proposal']==initial
    jobs.prepare_for_speech(store,pending)
    refreshed=store.get(jid)['plan']['full_cast']['dossiers']
    assert refreshed[mira]['actor_proposal']['profile']['pitch']=='high'
    # Their relative contrast can change. The actor and its recorded inputs cannot.
    neighbor=refreshed[jon]['actor_proposal']
    for field in ('profile','input_sha256','reference_seed_offset','reference_direction'):
        assert neighbor[field]==initial[field]
