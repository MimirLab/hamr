from copy import deepcopy
import json
from types import SimpleNamespace

import pytest
from audiobook import cast_actor,cast_feedback,cast_imagination
from audiobook.core import Error


CONCEPT={'archetype':'Mischief with a generous heart',
         'essence':'A gleeful trickster treats the world as a playground and makes room for the overlooked.',
         'defining_qualities':['playful','inventive','generous']}
PERSONA={'portrait':'She keeps an imaginary trophy cabinet of perfectly timed jokes. Every locked door is an invitation to a more entertaining entrance. She makes strangers feel briefly included in her private game, and lets a joke soften the moment before she says something unexpectedly kind.'}

def inputs():
    role={'id':'mira','label':'Mira'}
    biography={'claims':[{'id':'kind','statement':'Mira is a playful prankster.',
        'facet':'disposition','scope':'identity','basis':'narrator_assertion','stance':'asserted'}],
        'sections':[],'persona_revision':32}
    projection={'character':'Mira','edition_direction':'','identity':[],'portrayal':[
        {'topic':'archetype','text':'An older source portrait.','claims':['kind']}]}
    return role,biography,projection

class Model:
    def __init__(self, *, fidelity='fit'):
        self.calls=[];self.fidelity=fidelity
    def decide(self,messages,schema,tokens):
        state=json.loads(messages[1]['content']);self.calls.append((messages[0]['content'],state))
        fields=set(schema['properties'])
        if fields=={'archetype','essence','defining_qualities'}:
            return deepcopy(CONCEPT),{}
        if fields=={'portrait'}:
            assert state['casting_concept']==CONCEPT
            return deepcopy(PERSONA),{}
        if fields in ({'conflicts','coherence','dominant_impression'}, {'coherence','dominant_impression'}):
            assert state['proposed_casting']=={'concept':CONCEPT,'persona':PERSONA}
            assert 'casting_concept' not in state
            assert 'Invented details' in messages[0]['content']
            return {**({'conflicts':list(state['character_anchors'])[:1] if self.fidelity=='drift' else []}
                       if 'conflicts' in fields else {}),
                    'coherence':'coherent','dominant_impression':'Playful and generous mischief.'},{}
        if fields=={'culture','basis','cue'}:
            return {'culture':'General American','basis':'setting','cue':'Test actor setting.'},{}
        if fields=={'placement','cue'}:
            return {'placement':'feminine','cue':'Test actor presentation.'},{}
        return {name:spec['enum'][0] for name,spec in schema['properties'].items()},{}

def test_imagined_history_can_become_an_accepted_creative_persona():
    role,bio,projection=inputs();before=deepcopy((role,bio,projection))
    prepared=cast_imagination.material(role,bio,projection);entry={};model=Model();stages=[]
    cast_imagination.complete(lambda:model,prepared,entry,stages.append)
    assert cast_imagination.ready(entry,prepared)
    assert len(model.calls)==3
    assert stages==['after_cast_concept','after_cast_persona_imagination','after_cast_persona_fidelity']
    attached=cast_imagination.attach(projection,entry,prepared)
    assert attached['creative_casting']['persona']==PERSONA
    assert attached['portrayal'][0]['claims']==[]
    assert attached['portrayal'][0]['origin']=='creative_casting'
    assert 'imaginary trophy cabinet' in attached['portrayal'][0]['text']
    assert all(row['text']!='An older source portrait.' for row in attached['portrayal'])
    assert (role,bio,projection)==before
    attached['creative_casting']['persona']['portrait']='Changed outside the ledger.'
    assert entry['persona']==PERSONA


def test_rejected_actor_feedback_has_polarity_in_every_creative_stage_and_its_binding():
    role,bio,projection=inputs()
    legacy={**projection,'casting_feedback':{'about':'previous_actor','comment':'UK'}}
    current={**projection,'casting_feedback':cast_feedback.rejected_actor('UK')}
    prepared=cast_imagination.material(role,bio,current)
    assert prepared['input_sha256']!=cast_imagination.material(role,bio,legacy)['input_sha256']
    assert prepared['review_anchors']['constraint:casting_feedback']==current['casting_feedback']
    model=Model();entry={}
    cast_imagination.complete(lambda:model,prepared,entry,lambda *_:None)
    assert len(model.calls)==3
    assert all(cast_feedback.REJECTION in prompt and
               state['casting_feedback']==current['casting_feedback'] for prompt,state in model.calls)
    # The listener's voice complaint is never a new literal biography claim.
    assert all(card['statement']!='UK' for card in prepared['state']['character_material'].values())

@pytest.mark.parametrize('stage',['after_cast_concept','after_cast_persona_imagination'])
def test_interrupted_creative_stages_resume_without_generating_them_again(stage):
    role,bio,projection=inputs();prepared=cast_imagination.material(role,bio,projection)
    model=Model();entry={}
    def stop(current):
        if current==stage:raise InterruptedError
    with pytest.raises(InterruptedError):
        cast_imagination.complete(lambda:model,prepared,entry,stop)
    cast_imagination.complete(lambda:model,prepared,entry,lambda *_:None)
    assert len(model.calls)==3 and cast_imagination.ready(entry,prepared)
    cast_imagination.complete(lambda:pytest.fail('A current persona generated again.'),prepared,entry,lambda *_:None)

def test_a_changed_character_source_rebuilds_and_retains_the_earlier_generation():
    role,bio,projection=inputs();model=Model();entry={}
    first=cast_imagination.material(role,bio,projection)
    cast_imagination.complete(lambda:model,first,entry,lambda *_:None)
    previous=deepcopy(entry)
    bio['claims'].append({'id':'new','statement':'Mira is patient with children.',
        'facet':'relationships','scope':'recurring_habit','basis':'narrator_assertion','stance':'asserted'})
    second=cast_imagination.material(role,bio,projection)
    assert not cast_imagination.ready(entry,second)
    cast_imagination.complete(lambda:model,second,entry,lambda *_:None)
    assert len(model.calls)==6 and entry['previous_generations']==[previous]

@pytest.mark.parametrize('part',['concept','persona'])
def test_an_altered_creative_artifact_cannot_reuse_its_fidelity_review(part):
    role,bio,projection=inputs();prepared=cast_imagination.material(role,bio,projection)
    entry={};cast_imagination.complete(Model,prepared,entry,lambda *_:None)
    entry[part][next(iter(entry[part]))]='A different character.'
    assert not cast_imagination.ready(entry,prepared)
    assert cast_imagination.attach(projection,entry,prepared)['creative_casting']['status']=='needs_review'

def test_prompt_changes_invalidate_the_old_generation(monkeypatch):
    role,bio,projection=inputs()
    first=cast_imagination.material(role,bio,projection)
    monkeypatch.setattr(cast_imagination,'CORE',cast_imagination.CORE+' A revised creative direction.')
    assert cast_imagination.material(role,bio,projection)['input_sha256']!=first['input_sha256']

def test_name_only_material_gets_a_creative_persona():
    role,bio,projection=inputs();bio['claims']=[]
    prepared=cast_imagination.material(role,bio,projection)
    assert prepared['state']['character_material']=={}
    entry={};cast_imagination.complete(Model,prepared,entry,lambda *_:None)
    assert cast_imagination.ready(entry,prepared)


def test_name_only_review_has_no_expected_temperament_to_reject_an_invention_against():
    role,bio,projection=inputs();bio['claims']=[]
    projection.update(casting_names=['Mira'],casting_setting={'title':'A fantastic adventure'})
    prepared=cast_imagination.material(role,bio,projection)
    class SparseReviewer:
        def decide(self,messages,schema,tokens):
            state=json.loads(messages[1]['content'])
            assert state['character_anchors']=={}
            assert set(schema['properties'])=={'coherence','dominant_impression'}
            return {'coherence':'coherent','dominant_impression':'An inventive wandering tinkerer.'},{}
    verdict,_=cast_imagination.review(SparseReviewer(),prepared,CONCEPT,PERSONA)
    assert verdict['fidelity']=='fit' and verdict['conflicts']==[]


def test_sparse_creative_freedom_still_requires_a_coherent_persona():
    role,bio,projection=inputs();bio['claims']=[]
    prepared=cast_imagination.material(role,bio,projection)
    class Incoherent(Model):
        def decide(self,messages,schema,tokens):
            reply,observed=super().decide(messages,schema,tokens)
            if 'coherence' in reply:reply['coherence']='incoherent'
            return reply,observed
    entry={};cast_imagination.complete(Incoherent,prepared,entry,lambda *_:None)
    assert not cast_imagination.ready(entry,prepared)


@pytest.mark.parametrize('constraint,value',[
    ('edition_direction','A patient adult woman.'),
    ('body',{'name':'minotaur','sources':['printed']}),
    ('narrated_ages',{'older':['printed']}),
    ('printed_pronunciation',[{'accent':'Japanese English'}]),
])
def test_sparse_material_retains_explicit_actor_constraints(constraint,value):
    role,bio,projection=inputs();bio['claims']=[];projection[constraint]=value
    prepared=cast_imagination.material(role,bio,projection)
    class ContradictionReviewer:
        def decide(self,messages,schema,tokens):
            state=json.loads(messages[1]['content'])
            anchor='constraint:'+constraint
            if 'anchors' in state:
                assert state['anchors']=={anchor:value}
                return {anchor:'contradiction'},{}
            assert state['character_anchors']=={anchor:value}
            assert schema['properties']['conflicts']['items']['enum']==[anchor]
            return {'conflicts':[anchor],'coherence':'coherent',
                    'dominant_impression':'A coherent but incompatible character.'},{}
    verdict,_=cast_imagination.review(ContradictionReviewer(),prepared,CONCEPT,PERSONA)
    assert verdict['fidelity']=='drift'


def test_transient_hypothetical_and_unknown_traits_do_not_limit_persona_invention():
    role,bio,projection=inputs();quality=bio['claims'][0]
    bio['claims']=[{**quality,'id':'scene','statement':'Mira winced in pain.','scope':'episode'},
                   {**quality,'id':'possible','statement':'Mira could become angry.','stance':'hypothetical'},
                   {**quality,'id':'uncertain','statement':'Mira may be shy.','stance':'uncertain'},
                   {**quality,'id':'ability','statement':'Mira knows the magical Axioms.','facet':'knowledge'}]
    prepared=cast_imagination.material(role,bio,projection)
    assert not prepared['review_anchors']
    assert len(prepared['state']['character_material'])==4


def test_merged_categories_cannot_promote_a_temporary_trait_to_a_personality_rule():
    role,bio,projection=inputs();quality=bio['claims'][0]
    bio['claims']=[{**quality,'id':'temporary','scope':'episode'},
                   {**quality,'id':'reclassified','facet':'knowledge'}]
    prepared=cast_imagination.material(role,bio,projection)
    assert len(prepared['state']['character_material'])==1
    assert not prepared['review_anchors']


@pytest.mark.parametrize('conflicts',[['imaginary'],['c1','c1'],['c1','c1','c1','c1'],[{}],None])
def test_a_review_cannot_invent_or_duplicate_a_character_conflict(conflicts):
    role,bio,projection=inputs();prepared=cast_imagination.material(role,bio,projection)
    class InvalidReviewer:
        def decide(self,*_):
            return {'conflicts':conflicts,'coherence':'coherent',
                    'dominant_impression':'A playful traveler.'},{}
    with pytest.raises(Error,match='creative casting review'):
        cast_imagination.review(InvalidReviewer(),prepared,CONCEPT,PERSONA)

def graph(selected=False):
    role={'id':'mira','label':'Mira'}
    if selected:role['voice']='series:accepted'
    return SimpleNamespace(roles={'mira':role},source_presentations={},source_registers={},
        source_voice_fit=27,discovery={'identity_revision':435,'dialogue_turns':[],
            'quotation_fragments':[{'speaker':'mira','kind':'dialogue','parts':[]}]})


def test_native_actor_pipeline_and_inspector_use_the_same_creative_persona():
    source=graph();_,bio,_=inputs();model=Model()
    ledger={'revision':cast_actor.REVISION,'profiles':{}}
    cast_actor.complete(lambda:model,[('mira',bio)],source,ledger,lambda *_:None,creative_casting=True)
    assert ledger['profiles']['mira'].get('design')
    proposal=cast_actor.inspect(source.roles['mira'],bio,ledger,
        source_age=True,source_voice_fit=27,casting_inference=True)
    assert proposal['status']=='proposed' and proposal['creative_casting']['status']=='ready'
    actor_calls=[state for _,state in model.calls if state.get('pronunciation_fixed')]
    assert actor_calls and actor_calls[0]['creative_casting_persona']['persona']==PERSONA
    cast_actor.complete(lambda:pytest.fail('A completed actor generated again.'),
                        [('mira',bio)],source,ledger,lambda *_:None)


def test_reference_frame_is_explicit_and_reuses_the_existing_actor_without_model_calls():
    from audiobook import cast_reference

    source=graph();_,bio,_=inputs();model=Model()
    ledger={'revision':cast_actor.REVISION,'profiles':{}}
    cast_actor.complete(lambda:model,[('mira',bio)],source,ledger,lambda *_:None,creative_casting=True)
    before=deepcopy((ledger,bio));calls=len(model.calls)
    options={'source_age':True,'source_voice_fit':27,'casting_inference':True}
    plain=cast_actor.inspect(source.roles['mira'],bio,ledger,**options)
    framed=cast_actor.inspect(source.roles['mira'],bio,ledger,character_frame=True,**options)
    assert (ledger,bio)==before and len(model.calls)==calls
    assert framed['profile']==plain['profile']
    assert framed['reference_direction'].endswith(plain['reference_direction'])
    assert CONCEPT['archetype'] in framed['reference_direction']
    assert framed['input_sha256']!=plain['input_sha256']
    assert cast_reference.reference_fields(framed,42)['instruction']==framed['reference_direction']
    assert cast_actor.inspect(source.roles['mira'],bio,ledger,**options)==plain


@pytest.mark.parametrize('form',[
    'a crystalline mantis with glass wings and narrow mandibles',
    'a living cloud of moths inside a porcelain mask',
    'a clockwork salamander with brass lungs',
    'an ink-and-memory wraith with a translucent body',
])
def test_named_unlisted_physical_form_reaches_reference_without_erasing_personality(form):
    source=graph();_,bio,_=inputs();model=Model()
    statement='Mira is '+form+'.'
    bio['claims'].append({'id':'physical-form','role':'mira','statement':statement,
        'facet':'embodiment','scope':'identity','basis':'narrator_assertion','stance':'asserted'})
    ledger={'revision':cast_actor.REVISION,'profiles':{}}
    cast_actor.complete(lambda:model,[('mira',bio)],source,ledger,lambda *_:None,
                        source_registers=True,source_voice_fit=27,creative_casting=True)
    before=deepcopy((bio,ledger));calls=len(model.calls)
    options={'source_portrayal':True,'source_age':True,'source_voice_fit':27,
             'creature_frames':True,'specific_edition_ages':True,'casting_inference':True}
    plain=cast_actor.inspect(source.roles['mira'],bio,ledger,**options)
    framed=cast_actor.inspect(source.roles['mira'],bio,ledger,character_frame=True,**options)
    assert statement in framed['reference_direction']
    assert CONCEPT['archetype'] in framed['reference_direction']
    assert 'playful' in framed['reference_direction']
    assert framed['profile']==plain['profile']
    assert framed['reference_direction'].endswith(plain['reference_direction'])
    assert (bio,ledger)==before and len(model.calls)==calls


@pytest.mark.parametrize('reviewed', ['preserved', 'changed'])
def test_opted_in_actor_frame_preparation_reuses_design_and_persists_its_stage(monkeypatch, reviewed):
    from audiobook import cast_frame_distillation

    monkeypatch.setitem(CONCEPT, 'archetype', 'The warmly playful and generously mischievous trickster who invites everyone into a joyful game')
    monkeypatch.setitem(CONCEPT, 'defining_qualities', [
        'Whimsical, inventive and always ready to make an unexpected joke that invites others to relax',
        'Generous, irreverent and warmly playful toward people who have become far too serious'])
    source=graph();_,bio,_=inputs()
    for index, text in enumerate((
        'Mira is a living cloud of moths inside a porcelain mask, with delicate wings folded over each other and silver markings around the painted eyes of her hollow face.',
        'Her moths surround the porcelain mask in a shifting mantle, forming a moving silhouette inside the sleeves and long folds of a dark robe.')):
        bio['claims'].append({'id':f'body{index}','role':'mira','statement':text,'facet':'embodiment',
            'scope':'identity','basis':'inference','stance':'inferred'})
    class FrameModel(Model):
        def decide(self, messages, schema, tokens):
            fields=set(schema['properties'])
            if fields=={'character','physical','distinctive'}:
                self.calls.append((messages[0]['content'],json.loads(messages[1]['content'])))
                return {'character':'A warm and playful trickster.',
                        'physical':'A moth swarm behind a porcelain mask.','distinctive':True},{}
            if fields in ({'direction'}, {'character','physical','acoustics'}):
                self.calls.append((messages[0]['content'],json.loads(messages[1]['content'])))
                return ({'direction':'A warm, whimsical trickster: a moth swarm behind a porcelain mask.'}
                        if fields=={'direction'} else
                        {'character':reviewed,'physical':'preserved','acoustics':'preserved'}),{}
            return super().decide(messages,schema,tokens)
    ledger={'revision':cast_actor.REVISION,'profiles':{}};model=FrameModel();original=deepcopy(bio)
    cast_actor.complete(lambda:model,[('mira',bio)],source,ledger,lambda *_:None,
                        source_registers=True,source_voice_fit=27,creative_casting=True)
    options=dict(source_portrayal=True,source_age=True,source_voice_fit=27,creature_frames=True,
                 specific_edition_ages=True,casting_inference=True)
    plain=cast_actor.inspect(source.roles['mira'],bio,ledger,character_frame=False,**options)
    before=len(model.calls)
    cast_actor.complete(lambda:model,[('mira',bio)],source,ledger,lambda *_:None,
                        source_registers=True,source_voice_fit=27,character_frame=True)
    assert len(model.calls)==before+(3 if reviewed=='preserved' else 6)
    result=cast_actor.inspect(source.roles['mira'],bio,ledger,**options)
    assert result['status']==('proposed' if reviewed=='preserved' else 'needs_review')
    assert result['profile']==plain['profile'] and bio==original
    if reviewed=='preserved':
        assert result['reference_direction'].endswith(plain['reference_direction'])
        assert len(result['reference_direction'].encode())<=1024
        assert result['reference_character_frame']['distillation']['review']['character']=='preserved'
    assert cast_actor.inspect(source.roles['mira'],bio,ledger,character_frame=False,**options)==plain
    saved=deepcopy(ledger)
    cast_actor.complete(lambda:pytest.fail('Saved actor/frame stage generated again.'),[('mira',bio)],source,
                        ledger,lambda *_:None,source_registers=True,source_voice_fit=27)
    assert ledger==saved and cast_actor.creative_current(ledger)
    monkeypatch.setattr(cast_frame_distillation,'WRITE',cast_frame_distillation.WRITE+' A new recipe.')
    assert not cast_actor.creative_current(ledger)

def test_concept_drift_holds_the_actor_for_review():
    source=graph();_,bio,_=inputs();model=Model(fidelity='drift')
    ledger={'revision':cast_actor.REVISION,'profiles':{}}
    cast_actor.complete(lambda:model,[('mira',bio)],source,ledger,lambda *_:None,creative_casting=True)
    assert ledger['profiles']['mira']['error']=='creative_casting_review'
    assert 'design' not in ledger['profiles']['mira']
    assert len(model.calls)==4


@pytest.mark.parametrize('relation,expected',[
    ('compatible','fit'),('contradiction','drift'),('unclear','drift')])
def test_flagged_anchor_requires_a_separate_relation_check(relation,expected):
    role,bio,projection=inputs();prepared=cast_imagination.material(role,bio,projection)
    class Reader(Model):
        def decide(self,messages,schema,budget):
            state=json.loads(messages[1]['content'])
            if 'anchors' in state:
                assert state['anchors']=={'c1':prepared['review_anchors']['c1']}
                assert state['proposed_casting']=={'concept':CONCEPT,'persona':PERSONA}
                return {'c1':relation},{'comparison':'checked'}
            return super().decide(messages,schema,budget)
    verdict,observed=cast_imagination.review(Reader(fidelity='drift'),prepared,CONCEPT,PERSONA)
    assert verdict['flagged_conflicts']==['c1']
    assert verdict['anchor_checks']=={'c1':relation}
    assert verdict['conflicts']==([] if relation=='compatible' else ['c1'])
    assert verdict['fidelity']==expected
    assert observed['anchor_comparison']=={'comparison':'checked'}


def test_malformed_anchor_check_cannot_clear_a_conflict():
    role,bio,projection=inputs();prepared=cast_imagination.material(role,bio,projection)
    class Reader(Model):
        def decide(self,messages,schema,budget):
            if 'anchors' in json.loads(messages[1]['content']):
                return {'another character':'compatible'},{}
            return super().decide(messages,schema,budget)
    with pytest.raises(Error,match='anchor comparison is invalid'):
        cast_imagination.review(Reader(fidelity='drift'),prepared,CONCEPT,PERSONA)

def test_explicitly_selected_actor_stays_selected_without_new_model_calls():
    source=graph(selected=True);_,bio,_=inputs()
    previous={'input_sha256':'selected','design':{'reference':'the approved recording'}}
    ledger={'revision':cast_actor.REVISION,'profiles':{'mira':deepcopy(previous)}}
    cast_actor.complete(lambda:pytest.fail('A selected actor was recast.'),[('mira',bio)],source,ledger,
                        lambda *_:None,creative_casting=True)
    assert ledger['profiles']['mira']==previous
    assert 'creative_personas' not in ledger

def test_unselected_creative_stage_keeps_the_previous_projection():
    role,bio,projection=inputs();ledger={'profiles':{}}
    assert cast_actor.creative_projection(role,bio,projection,ledger)==projection
    assert ledger=={'profiles':{}}

def test_invalid_structured_reply_is_preserved_as_an_explicit_failure():
    role,bio,projection=inputs();prepared=cast_imagination.material(role,bio,projection)
    class Invalid:
        def decide(self,*_):return {'archetype':'Incomplete'},{}
    with pytest.raises(Error,match='creative casting concept'):
        cast_imagination.complete(Invalid,prepared,{},lambda *_:None)


@pytest.mark.parametrize('changes',[
    {'portrait':'Asterion'},
    {'portrait':PERSONA['portrait'].rstrip('.')},
])
def test_incomplete_persona_or_truncated_delivery_does_not_reach_an_actor(changes):
    source=graph();_,bio,_=inputs()
    class Incomplete(Model):
        def decide(self,messages,schema,tokens):
            if set(schema['properties'])=={'portrait'}:
                return {**PERSONA,**changes},{}
            return super().decide(messages,schema,tokens)
    ledger={'revision':cast_actor.REVISION,'profiles':{}}
    cast_actor.complete(Incomplete,[('mira',bio)],source,ledger,lambda *_:None,creative_casting=True)
    assert ledger['creative_personas']['mira']['error']=='local_text_reply'
    assert 'persona' not in ledger['creative_personas']['mira']
    assert ledger['profiles']['mira']['error']=='creative_casting_review'
    assert 'design' not in ledger['profiles']['mira']


def test_a_complete_portrait_can_end_with_a_quoted_image():
    role,bio,projection=inputs();prepared=cast_imagination.material(role,bio,projection)
    class Quoted(Model):
        def decide(self,messages,schema,tokens):
            if set(schema['properties'])=={'portrait'}:
                return {**PERSONA,'portrait':PERSONA['portrait']+' She calls that her “invisible crown.”'},{}
            return super().decide(messages,schema,tokens)
    persona,_=cast_imagination.expand(Quoted(),prepared,CONCEPT)
    assert persona['portrait'].endswith('crown.”')


def test_repeated_extraction_keeps_one_creative_card_and_all_facet_context():
    role,bio,projection=inputs();original=deepcopy(bio['claims'][0])
    bio['claims']=[original,{**original,'id':'duplicate','facet':'speech_behavior',
                            'scope':'recurring_habit','basis':'inference'}]
    before=deepcopy(bio)
    state=cast_imagination.material(role,bio,projection)['state']
    row,=state['character_material'].values()
    assert row['statement']=='Mira is a playful prankster.'
    assert row['facets']==['disposition','speech_behavior']
    assert row['scopes']==['identity','recurring_habit']
    assert row['bases']==['narrator_assertion','inference']
    assert len(state['direct_character_qualities'])==1
    assert bio==before


def test_repeated_quality_does_not_crowd_out_another_defining_quality():
    role,bio,projection=inputs();original=bio['claims'][0]
    bio['claims']=[{**original,'id':str(i)} for i in range(40)]
    bio['claims'].append({**original,'id':'generous','statement':'Mira is quietly generous.'})
    state=cast_imagination.material(role,bio,projection)['state']
    assert {row['statement'] for row in state['direct_character_qualities']}=={
        'Mira is a playful prankster.','Mira is quietly generous.'}
    assert len(state['character_material'])==2


def test_a_capability_keeps_literal_storyworld_context_without_repeated_votes():
    role,bio,projection=inputs()
    power={'id':'power','statement':'Mira has a strong sense of the Axioms.',
           'facet':'knowledge','scope':'identity','basis':'narrator_assertion','stance':'asserted',
           'witnesses':[{'text':'She sensed an Axiom governing the river currents.'},
                        {'text':'She bent the water around her without touching it.'}]}
    bio['claims']+=[power,{**power,'id':'power-again','scope':'narrative_phase'}]
    state=cast_imagination.material(role,bio,projection)['state']
    ability,=[row for row in state['character_material'].values() if 'knowledge' in row['facets']]
    assert ability['source_context']==[
        'She sensed an Axiom governing the river currents.',
        'She bent the water around her without touching it.']
    assert 'capabilities_context' not in state
    assert state['direct_character_qualities'][0]['statement']=='Mira is a playful prankster.'


def test_source_qualifiers_survive_a_plain_statement_without_repeating_the_witness():
    role,bio,projection=inputs()
    text='Mira, a warmly mischievous prankster, greeted the solemn inventor.'
    claim={**bio['claims'][0],'facet':'relationships','scope':'event','witnesses':[{'text':text}]}
    bio['claims']=[{**claim,'id':'greeting','statement':'Mira greeted the inventor.'},
                   {**claim,'id':'meeting','statement':'Mira met the inventor.'}]
    original=deepcopy(bio)
    prepared=cast_imagination.material(role,bio,projection,dialogue={'occurrences':0,'samples':[]})
    contexts=[part for card in prepared['state']['character_material'].values()
              for part in card.get('source_context',())]
    assert contexts==[text]
    assert bio==original and not prepared['review_anchors']


def test_extra_character_context_does_not_displace_domain_context_or_grow_its_budget():
    role,bio,projection=inputs();base=bio['claims'][0]
    biography=[]
    for index in range(4):
        biography.append({**base,'id':str(index),'facet':'knowledge',
            'statement':f'Mira understands power {index}.',
            'witnesses':[{'text':str(index)+letter*499} for letter in ('a','b')]})
    bio['claims']=[{**base,'id':'meeting','statement':'Mira greeted a friend.',
                   'witnesses':[{'text':'Mira greeted the friend with her usual playful grin.'}]},*biography]
    prepared=cast_imagination.material(role,bio,projection)
    cards=prepared['state']['character_material'].values()
    assert sum(len(part) for card in cards for part in card.get('source_context',()))==4000
    assert all(len(card['source_context'])==2 for card in cards if 'knowledge' in card['facets'])


def test_opposite_stances_remain_distinct_creative_material():
    role,bio,projection=inputs();original=bio['claims'][0]
    bio['claims'].append({**original,'id':'denied','stance':'denied'})
    state=cast_imagination.material(role,bio,projection)['state']
    assert {row['stance'] for row in state['character_material'].values()}=={'asserted','denied'}
    assert [row['stance'] for row in state['direct_character_qualities']]==['asserted']

