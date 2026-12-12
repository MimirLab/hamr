"""Software invariants for opt-in speaker comparison. Native outcomes belong to research."""
from contextlib import ExitStack, contextmanager
import json
import math

import pytest

from audiobook import cast_analysis, cast_decision, cast_profiles, cast_setup, dialogue_context
from audiobook.core import Block, Document, Error, Store, key
from audiobook.dialogue_identity import for_rules
from audiobook.full_cast import Analysis
from audiobook.local_judgment import option_bounds, option_prompt
from audiobook.local_text import ContextLimit, DecisionSession, DecisionTimeout, LocalTextRecipe, LocalTextRuntime

@pytest.mark.parametrize('line,expected',[
    ('And I do envy him, Mira. In one respect he wins.', 'm'),
    ('I saw her, Jon. She left.', 'j'),
    ('I saw her, Mira. She left.', 'm'),
    ('I met Mira. I could see her.', None),
    ('My name is Mira. I could see him.', None),
    ('She said “I saw him, Mira. Then I left.”', None),
    ('I saw her, Lane. She left.', None),
])
def test_interior_listener_is_only_a_hint_for_a_unique_person(line,expected):
    names = {'Mira':'m','Jon':'j','Mr Lane':'x','Dr Lane':'y'}
    assert dialogue_context.addressed_role(line,names,interior_sentence=True)==expected
    assert dialogue_context.addressed_role(line,names) is None


def scene(revision):
    doc = Document('Crossing','text','source',[
        Block('m','“Ready,” said Mira.',{}),Block('j','“Yes,” said Jon.',{}),
        Block('b','The shutters fell.',{}),Block('u','“And I do trust him, Mira. It is settled.”',{})])
    a = Analysis(doc,{'roles':{'m':{'label':'Mira'},'j':{'label':'Jon'}}},identity_revision=revision)
    ps = cast_analysis.Passages(a)
    target, = list(cast_analysis.targets(a))
    return ps,target


@pytest.mark.parametrize('case',['agreement','reply_drift','context_drift','listener','changed_parts',
                                 'ineligible','different_prompt','assigned','objection','incomplete'])
def test_corroboration_only_suggests_an_unassigned_occurrence_with_matching_reviews(case):
    from dataclasses import asdict
    from audiobook import cast_review
    ps,q = scene(for_rules('faithful-579'))
    i = q['id']
    source = ps.evidence([q],1800,8192)[-1]
    reviewer = 'm' if case=='listener' else 'j'
    proof = {'targets':[i],'request_sha256':'review','reply_sha256':'answer','source':source}
    run = {'targets':[i],'request_sha256':'scored','source':source,
           'observed':{'eligible_ids':[] if case=='ineligible' else q['roles']}}
    second = {'verdict':'tentative','reviewed_speaker':reviewer,'proposed_speaker':reviewer}
    if case=='objection':second['reason']='ambiguous'
    choice = {'speaker':reviewer,'request_sha256':'scored','parts':q['proof'],'attribution_review':second}
    other = {'runs':[run],'decisions':{i:choice},'attribution_runs':[dict(proof)]}
    if case=='changed_parts':choice['parts']=[]
    if case=='reply_drift':other['attribution_runs'][0]['reply_sha256']='other'
    if case=='different_prompt':other['attribution_runs'][0]['request_sha256']='different'
    if case=='context_drift':run['source']=[{**source[0],'visible_sha256':'different'}]
    conflict = {'verdict':'conflict','reviewed_speaker':reviewer,'proposed_speaker':'other'}
    receipt = {'source_sha256':ps.analysis.document.source_sha256,'revision':cast_analysis.REVISION,
               'oversized':[],'profile':{},'runs':[{'targets':[i],'request_sha256':'plain','source':source}],
               'decisions':{i:{'parts':q['proof'],'speaker':None,'attribution_review':conflict,
                               'request_sha256':'plain'}},'attribution_runs':[proof],
               'speaker_comparison':{'complete':case!='incomplete','route':{'comparisons':['adapted']},
                                     'adapted':other}}
    receipt['sha256']=key(receipt)
    audit = cast_analysis.apply(ps.analysis,receipt)
    assert audit['applied']==[] and not audit['stale']
    assert key({k:v for k,v in receipt.items() if k!='sha256'})==receipt['sha256']
    role = 'm' if case=='assigned' else None
    cast = {'roles':[{'id':'j'},{'id':'m'}],'analysis':audit,
            'quotation_fragments':[{**q,'speaker':role}]}
    job = {'document':asdict(ps.analysis.document),
           'plan':{'full_cast':cast,'utterances':[],'policy':{},'decisions':[]}}
    row, = cast_review.targets(job)
    assert row['speaker']==role
    assert row.get('suggested_speaker')==('j' if case=='agreement' else None)


def test_exchange_joint_and_single_share_window_and_preserve_escape():
    from audiobook.cast_exchange import request, neighbors
    lines = ['“Wait.”','“Then who?”','“I am still here.”']
    doc = Document('Walk','text','t',[Block(str(k),s,{}) for k,s in enumerate(lines)])
    roles = {s:{'label':s} for s in ('Jon','Sam','Mira','Luke','Rose')}
    a = Analysis(doc,{'roles':roles},identity_revision=452)
    ps = cast_analysis.Passages(a)
    pending = {q['id']:q for q in cast_analysis.targets(a)}
    center = ps.fragments[1]['id']
    batch = neighbors(ps,pending,pending[center])
    assert len(batch)==3
    def data(**options):
        messages,shape,*_ = request(ps,batch,4096,**options)
        payload=json.loads(messages[1]['content'])
        assert payload.pop('requested')==shape['required']
        assert len(payload['allowed']['q2'])==5
        return payload
    assert data()==data(only=center)
    assert data()['allowed']['q1']==list(reversed(data(reverse=True)['allowed']['q1']))
    pending.pop(ps.fragments[0]['id'])
    assert len(neighbors(ps,pending,pending[center]))==2


@pytest.mark.parametrize('bad',[1,'true',{},None])
def test_invalid_exchange_settings_do_not_invoke_a_worker(bad):
    with pytest.raises(Error):
        cast_decision.comparison_settings({'exchange':bad})


def test_exchange_checks_role_and_source_relation():
    from audiobook.cast_exchange import evaluate
    ps,_ = scene(452)
    q = {**ps.fragments[1],'speaker':None,'roles':['m','j']}
    class Worker:
        def decide(self,messages,schema,budget):
            return {'q1':{'speaker':self.slot,'link':'w1'}},{}
    worker=Worker()
    def call(slot):
        worker.slot = slot
        return evaluate(worker,ps,[q],4096)['results'][q['id']]
    assert call('r1')['support']['owner']=='j'
    assert not call('r2')['support']
    with pytest.raises(Error):
        call('r99')
    ps.text = ps.text.replace('said Jon','saw  Jon')
    with pytest.raises(Error):
        call('r1')


@pytest.mark.parametrize('incumbent,answers,expected',[
    (None,[],None), ('m',['m'],None), ('m',['unknown'],None),
    ('m',['absent'],None), ('m',['prose'],None), ('m',['j','m'],None),
    ('m',['j','j'],'j'), ('j',['m','m'],None)])
def test_selective_challenge_only_follows_issued_disagreements(incumbent,answers,expected):
    ps,q = scene(453)
    k = q['id']
    receipt = {'profile':{'context':8192}, 'proposals':{k:{'speaker':'j'}},
               'decisions':{k:{'speaker':incumbent}}, 'speaker_comparison':{}}
    calls = []
    class Worker:
        def decide(self,messages,schema,budget):
            payload = json.loads(messages[1]['content'])
            assert not set(payload).intersection(('fixed','proposals','scores','previous'))
            choice = answers[len(calls)]
            calls.append(payload)
            return {'q1':{'speaker':{'m':'r2','j':'r1'}.get(choice,choice),'link':'none'}},{}
        def score_options(self,*args,**kwargs):
            pytest.fail("the selective path must skip grouped passes")
    def run():
        cast_decision.compare(Worker(),ps,[q],receipt,cast_decision.comparison_settings({'selective':True}),lambda:None)
    run()
    run()
    study = receipt['speaker_comparison']
    assert len(calls)==len(answers)
    assert 'adapted' not in study and 'grouped' not in study
    assert study['exchange'][k].get('candidate')==expected
    assert receipt['decisions'][k]['speaker']==incumbent
    if len(calls)==2:
        assert calls[0]['source']==calls[1]['source']


@pytest.mark.parametrize('settings',[{'selective':1},{'selective':None},{'selective':True,'exchange':True},
                                     {'selective':True,'paired':True}])
def test_selective_is_a_distinct_schedule(settings):
    with pytest.raises(Error):
        cast_decision.comparison_settings(settings)


def action_scene():
    lines = ['“Yes,” said Marta.', '“No,” said the Young Guard.',
             '“Finished,” said the Young Guard putting it away. “Can we stop?”']
    doc = Document('Visit','text','edition',[Block(str(i),t,{}) for i,t in enumerate(lines)])
    a = Analysis(doc,{},identity_revision=454)
    q, = cast_analysis.targets(a)
    return cast_analysis.Passages(a),q


@pytest.mark.parametrize('select',[True,False])
def test_checked_title_continuation_can_only_challenge_in_review(select):
    from audiobook.cast_exchange import challenges
    ps,q = action_scene()
    i = q['id']
    observer,actor = [t['speaker'] for t in ps.fragments[:2]]
    settings = cast_decision.comparison_settings({'selective':True,'source_links':True})
    receipt = {'profile':{'context':8192},'proposals':{i:{'speaker':observer}},
               'decisions':{i:{'speaker':observer}},'speaker_comparison':{}}
    class Worker:
        def decide(self,messages,schema,budget):
            payload = json.loads(messages[1]['content'])
            proof = payload['links']['q1']['w1']
            assert proof['relation']=='continued_report'
            assert proof['words']==[' said the Young Guard putting it away. ']
            assert schema['properties']['q1']['properties']['link']['enum']==['none','w1']
            return {'q1':{'speaker':proof['speaker'],'link':'w1' if select else 'none'}},{}
    cast_decision.compare(Worker(),ps,[q],receipt,settings,lambda:None)
    lead, = challenges(ps,{i:q},receipt)
    assert lead['alternative']==actor and lead['incumbent']==observer
    assert bool(lead.get('witness'))==select
    assert receipt['decisions'][i]['speaker']==observer and not q['speaker']
    for obj,k,v in [(ps.analysis.roles[actor],'voice','new'),(receipt['profile'],'context',4096),
                    (ps,'text',ps.text.replace('said','told'))]:
        d = obj if isinstance(obj,dict) else vars(obj)
        old = d.get(k)
        d[k] = v
        assert not list(challenges(ps,{i:q},receipt))
        if old is None:
            del d[k]
        else:
            d[k] = old
    assert list(challenges(ps,{i:q},receipt))


@pytest.mark.parametrize('case',['missing','changed','ambiguous','role','scene','guessed','manual','absent','listener'])
def test_title_continuation_requires_matching_source_provenance(case):
    from audiobook.cast_exchange import continued_report
    ps,q = action_scene()
    lead = ps.fragments[-2]
    role = lead['speaker']
    other = ps.fragments[0]['speaker']
    assert continued_report(ps,q)[1]==role
    if case=='missing':
        ps.analysis.discovery['mentions'].clear()
    elif case=='changed':
        ps.text = ps.text.replace('putting it','telling Jo')
    elif case=='ambiguous':
        ps.analysis.roles[other]['aliases']=['the Young Guard']
    elif case=='role':
        lead['speaker'] = other
    elif case=='scene':
        lead['scene']+=1
    elif case=='guessed':
        lead['basis'] = 'contextual_speaker'
    elif case=='manual':
        ps.analysis.manual['2'] = [dict(lead['mention'],speaker=other)]
    elif case=='absent':
        q['roles'] = [other]
    else:
        ps.addressees = lambda q:{role}
    assert not continued_report(ps,q)


def test_addressed_title_and_nonverbal_change_do_not_certify_the_previous_reader():
    from audiobook.cast_exchange import continued_report
    for last in ('“Can we stop, Young Guard?”','“Young Guard, please wait!”'):
        doc = Document('Visit','text','edition',[
            Block('a','“Yes,” said Marta.',{}),Block('b','“No,” said the Young Guard.',{}),
            Block('c','“Finished,” said the Young Guard putting it away. '+last,{})])
        ps = cast_analysis.Passages(Analysis(doc,{},identity_revision=454))
        q, = cast_analysis.targets(ps.analysis)
        assert continued_report(ps,q) is None


@pytest.mark.parametrize('action,linked',[
    ('reaching for his coat and drawing it closer',True),
    ('listening to the other visitor',False),
    ('turning as Peter replied',False),
    ('moving closer while she interrupted',False)])
def test_interrupted_continuation_needs_a_single_subject(action,linked):
    from audiobook.cast_exchange import continued_report
    lines = ['“Come in,” said Marta.', '“Stay,” said the Young Guard.',
             f'“Please,” said the Young Guard, {action}, “take your seat.”']
    doc = Document('Visit','text','edition',[Block(str(i),t,{}) for i,t in enumerate(lines)])
    ps = cast_analysis.Passages(Analysis(doc,{},identity_revision=454))
    target = dict(ps.fragments[-1],roles=list(ps.analysis.roles))
    assert bool(continued_report(ps,target))==linked
