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


def test_changed_writer_revision_cannot_reuse_a_saved_creative_generation(monkeypatch):
    role,bio,projection=inputs();model=Model();entry={}
    first=cast_imagination.material(role,bio,projection)
    cast_imagination.complete(lambda:model,first,entry,lambda *_:None)
    previous=deepcopy(entry)
    monkeypatch.setattr(cast_imagination,'REVISION',cast_imagination.REVISION+1)
    second=cast_imagination.material(role,bio,projection)
    assert not cast_imagination.ready(entry,second)
    cast_imagination.complete(lambda:model,second,entry,lambda *_:None)
    assert len(model.calls)==6 and entry['previous_generations']==[previous]


def test_expansion_uses_the_concept_while_review_keeps_the_full_character_material():
    role,bio,projection=inputs()
    projection['edition_direction']='A shy adult minotaur with a clear Welsh accent.'
    bio['claims'][0]['witnesses']=[{'text':'Mira is a playful prankster who reassures shy friends.'}]
    prepared=cast_imagination.material(role,bio,projection)
    model=Model();entry={}
    cast_imagination.complete(lambda:model,prepared,entry,lambda *_:None)
    core,expanded,reviewed=[state for prompt,state in model.calls]
    assert expanded['casting_concept']==entry['concept']
    assert expanded['actor_constraints']==core['actor_constraints']==reviewed['actor_constraints']
    assert 'character_material' not in expanded and 'source_context' not in expanded
    assert reviewed['character_material']==core['character_material']
    assert reviewed['source_context']==core['source_context']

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
            if set(schema['properties'])=={'sentences'}:
                return {'sentences':[changes['portrait']]*3},{}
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


def test_a_boundary_clipped_portrait_is_rewritten_and_independently_reviewed():
    role,bio,projection=inputs();prepared=cast_imagination.material(role,bio,projection)
    clipped=(PERSONA['portrait']+' ')*4
    clipped=clipped[:899]+'x'
    assert len(clipped)==900 and not cast_imagination.complete_prose(clipped,900,24)
    class Corrected(Model):
        portraits=0
        def decide(self,messages,schema,tokens):
            if set(schema['properties']) in ({'portrait'},{'sentences'}):
                self.portraits+=1
                state=json.loads(messages[1]['content'])
                assert state['casting_concept']==CONCEPT
                if self.portraits==1:
                    assert 'format_repair' not in state
                    return {'portrait':clipped},{'attempt':1}
                assert state['format_repair']['previous_characters']==900
                assert clipped not in messages[1]['content']
                assert 'Compatible invention' in messages[0]['content']
                return {'sentences':[s if s.endswith('.') else s+'.' for s in PERSONA['portrait'].split('. ')]},{'attempt':2}
            return super().decide(messages,schema,tokens)
    model=Corrected();entry={};stages=[]
    cast_imagination.complete(lambda:model,prepared,entry,stages.append)
    assert entry['persona']==PERSONA and cast_imagination.ready(entry,prepared)
    assert entry['persona_expansion_attempts'][0]['reply']=={'portrait':clipped}
    assert entry['persona_expansion_attempts'][0]['observation']=={'attempt':1}
    assert entry['persona_recovery']['failed_attempts']==1
    assert model.portraits==2 and len(model.calls)==2  # concept and independent fidelity
    assert 'after_cast_persona_expansion_attempt' in stages
    saved=deepcopy(entry)
    cast_imagination.complete(lambda:pytest.fail('A completed portrait generated again.'),prepared,entry,lambda *_:None)
    assert entry==saved


def test_portrait_recovery_resumes_after_saving_the_invalid_draft():
    role,bio,projection=inputs();prepared=cast_imagination.material(role,bio,projection)
    class Corrected(Model):
        portraits=0
        def decide(self,messages,schema,tokens):
            if set(schema['properties']) in ({'portrait'},{'sentences'}):
                self.portraits+=1
                if self.portraits==1:return {'portrait':PERSONA['portrait'].rstrip('.')},{}
                assert 'format_repair' in json.loads(messages[1]['content'])
                return {'sentences':[s if s.endswith('.') else s+'.' for s in PERSONA['portrait'].split('. ')]},{}
            return super().decide(messages,schema,tokens)
    model=Corrected();entry={}
    def interrupted(stage):
        if stage=='after_cast_persona_expansion_attempt':raise InterruptedError
    with pytest.raises(InterruptedError):
        cast_imagination.complete(lambda:model,prepared,entry,interrupted)
    assert 'concept' in entry and 'persona' not in entry
    assert len(entry['persona_expansion_attempts'])==1
    cast_imagination.complete(lambda:model,prepared,entry,lambda *_:None)
    assert model.portraits==2 and cast_imagination.ready(entry,prepared)
    assert len(model.calls)==2


def test_exhausted_format_recovery_stays_held_without_repeated_requests():
    source=graph();_,bio,_=inputs()
    class StillClipped(Model):
        portraits=0
        def decide(self,messages,schema,tokens):
            if set(schema['properties']) in ({'portrait'},{'sentences'}):
                self.portraits+=1
                return {'portrait':PERSONA['portrait'].rstrip('.')},{}
            return super().decide(messages,schema,tokens)
    model=StillClipped();ledger={'revision':cast_actor.REVISION,'profiles':{}}
    cast_actor.complete(lambda:model,[('mira',bio)],source,ledger,lambda *_:None,creative_casting=True)
    entry=ledger['creative_personas']['mira']
    assert len(entry['persona_expansion_attempts'])==model.portraits==2
    assert 'persona' not in entry and ledger['profiles']['mira']['error']=='creative_casting_review'
    assert cast_actor.creative_current(ledger)
    cast_actor.complete(lambda:pytest.fail('Exhausted recovery started another request.'),[('mira',bio)],source,ledger,lambda *_:None)
    assert len(entry['persona_expansion_attempts'])==2


def test_only_older_incomplete_portraits_refresh_the_completed_creative_cache():
    ledger={'creative_casting_revision':1,'creative_casting_recipe':cast_imagination.recipe(),
            'creative_personas':{'mira':{'concept':CONCEPT,'error':'local_text_reply'}}}
    assert not cast_actor.creative_current(ledger)
    ledger['creative_personas']['mira']['persona']=PERSONA
    assert not cast_actor.creative_current(ledger)
    ledger['creative_personas']['mira']['review']={'fidelity':'drift','coherence':'coherent'}
    assert cast_actor.creative_current(ledger)
    del ledger['creative_personas']['mira']['review']
    del ledger['creative_personas']['mira']['persona']
    ledger['portrait_recovery_revision']=cast_imagination.PORTRAIT_RECOVERY_REVISION
    assert cast_actor.creative_current(ledger)
    del ledger['portrait_recovery_revision']
    del ledger['creative_personas']['mira']['concept']
    assert cast_actor.creative_current(ledger)  # unrelated malformed core is outside this repair


def test_a_new_recovery_recipe_reuses_the_last_failed_draft_and_keeps_history():
    role,bio,projection=inputs();prepared=cast_imagination.material(role,bio,projection)
    failed={'reply':{'portrait':PERSONA['portrait'].rstrip('.')},'observation':{},
            'problem':'Unfinished portrait.','recovery_revision':1}
    entry={'input_sha256':prepared['input_sha256'],'revision':cast_imagination.REVISION,
           'concept':deepcopy(CONCEPT),'persona_expansion_attempts':[deepcopy(failed),deepcopy(failed)],
           'error':'local_text_reply'}
    class Repaired(Model):
        corrections=0
        def decide(self,messages,schema,tokens):
            if set(schema['properties'])=={'sentences'}:
                self.corrections+=1
                return {'sentences':[s if s.endswith('.') else s+'.' for s in PERSONA['portrait'].split('. ')]},{}
            return super().decide(messages,schema,tokens)
    model=Repaired()
    cast_imagination.complete(lambda:model,prepared,entry,lambda *_:None)
    assert model.corrections==1 and len(model.calls)==1  # independent review only
    assert cast_imagination.ready(entry,prepared)
    assert entry['persona_expansion_history']==[[failed,failed]]
    assert entry['persona_expansion_attempts']==[failed]


def test_a_complete_last_sentence_cannot_hide_a_clipped_corrective_sentence():
    role,bio,projection=inputs();prepared=cast_imagination.material(role,bio,projection)
    class StillBroken(Model):
        def decide(self,messages,schema,tokens):
            if set(schema['properties'])=={'portrait'}:
                return {'portrait':PERSONA['portrait'].rstrip('.')},{}
            if set(schema['properties'])=={'sentences'}:
                sentences=[s if s.endswith('.') else s+'.' for s in PERSONA['portrait'].split('. ')]
                sentences[1]=sentences[1].rstrip('.')
                return {'sentences':sentences},{}
            return super().decide(messages,schema,tokens)
    entry={}
    with pytest.raises(Error,match='synthetic casting persona'):
        cast_imagination.complete(StillBroken,prepared,entry,lambda *_:None)
    assert 'persona' not in entry and len(entry['persona_expansion_attempts'])==2


@pytest.mark.parametrize('judgment',['compatible','contradiction','unclear'])
def test_repeated_conflict_ids_keep_one_independent_check_and_the_reported_flags(judgment):
    role,bio,projection=inputs()
    bio['claims'].append({'id':'habit','statement':'Mira is kind to anxious strangers.',
        'facet':'relationships','scope':'recurring_habit','basis':'narrator_assertion','stance':'asserted'})
    prepared=cast_imagination.material(role,bio,projection)
    anchor=next(iter(prepared['review_anchors']));checked=[]
    class Repeated:
        def decide(self,messages,schema,tokens):
            if 'coherence' in schema['properties']:
                return {'conflicts':[anchor,anchor],'coherence':'coherent',
                        'dominant_impression':'Playful and kind mischief.'},{}
            state=json.loads(messages[1]['content']);checked.append(state['anchors'])
            assert list(state['anchors'])==[anchor]
            return {anchor:judgment},{}
    review,_=cast_imagination.review(Repeated(),prepared,CONCEPT,PERSONA)
    assert len(checked)==1 and review['reported_conflicts']==[anchor,anchor]
    assert review['conflicts']==([] if judgment=='compatible' else [anchor])
    assert review['fidelity']==('fit' if judgment=='compatible' else 'drift')


def test_a_wrong_typed_portrait_can_reach_the_bounded_format_correction():
    role,bio,projection=inputs();prepared=cast_imagination.material(role,bio,projection)
    class WrongType(Model):
        def decide(self,messages,schema,tokens):
            if set(schema['properties'])=={'portrait'}:return {'portrait':None},{}
            if set(schema['properties'])=={'sentences'}:
                assert json.loads(messages[1]['content'])['format_repair']['previous_characters'] is None
                return {'sentences':[s if s.endswith('.') else s+'.' for s in PERSONA['portrait'].split('. ')]},{}
            return super().decide(messages,schema,tokens)
    entry={};cast_imagination.complete(WrongType,prepared,entry,lambda *_:None)
    assert cast_imagination.ready(entry,prepared)
    assert entry['persona_expansion_attempts'][0]['reply']=={'portrait':None}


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
    assert [part['text'] for part in state['source_context']]==[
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
    contexts=[part['text'] for part in prepared['state']['source_context']]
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
    contexts=prepared['state']['source_context']
    assert sum(len(part['text']) for part in contexts)==4000
    assert len(contexts)==8
    assert all(part['text'][0] in '0123' for part in contexts)


def test_opposite_stances_remain_distinct_creative_material():
    role,bio,projection=inputs();original=bio['claims'][0]
    bio['claims'].append({**original,'id':'denied','stance':'denied'})
    state=cast_imagination.material(role,bio,projection)['state']
    assert {row['stance'] for row in state['character_material'].values()}=={'asserted','denied'}
    assert [row['stance'] for row in state['direct_character_qualities']]==['asserted']


def test_repeated_identity_prose_does_not_become_a_second_character_constraint():
    role,bio,projection=inputs()
    summary='Mira is a playful prankster, a whirlwind of irreverent joy.'
    bio['sections']=[{'topic':'identity_and_formation','text':summary,'claims':['kind']}]
    projection['identity']=[summary]
    projection['edition_direction']='A warm, quiet adult woman with a refined English accent.'
    before=deepcopy((bio,projection))
    prepared=cast_imagination.material(role,bio,projection)
    assert prepared['state']['character_material']['c1']['statement']=='Mira is a playful prankster.'
    assert prepared['review_anchors']['c1']['statement']=='Mira is a playful prankster.'
    assert prepared['review_anchors']['constraint:edition_direction']==projection['edition_direction']
    assert 'identity' not in prepared['state']['actor_constraints']
    assert (bio,projection)==before
    entry={};model=Model()
    cast_imagination.complete(lambda:model,prepared,entry,lambda *_:None)
    assert len(model.calls)==3
    assert cast_imagination.attach(projection,entry,prepared)['identity']==[summary]


@pytest.mark.parametrize('citations',[[],['unrepresented'],['kind','unrepresented']])
def test_identity_background_is_retained_when_its_claims_are_not_all_present(citations):
    role,bio,projection=inputs()
    summary='Mira grew up speaking Welsh in a family of travelling musicians.'
    bio['sections']=[{'topic':'identity_and_formation','text':summary,'claims':citations}]
    projection['identity']=[summary]
    prepared=cast_imagination.material(role,bio,projection)
    assert prepared['state']['actor_constraints']['identity']==[summary]
    assert prepared['review_anchors']['constraint:identity']==[summary]


def test_sparse_or_independently_supplied_identity_survives_summary_consolidation():
    role,bio,projection=inputs();bio['claims']=[]
    bio['sections']=[{'topic':'identity_and_formation','text':'A generated sentence.','claims':[]}]
    projection['identity']=['A reviewed childhood in Naples.']
    prepared=cast_imagination.material(role,bio,projection)
    assert prepared['state']['actor_constraints']['identity']==projection['identity']


def test_cited_background_facts_reach_a_bounded_window_before_their_summary_is_omitted():
    role,bio,projection=inputs()
    for index in range(30):
        bio['claims'].append({'id':f'background-{index}',
            'statement':f'Mira studied instrument number {index}.','facet':'social_formation',
            'scope':'identity','basis':'narrator_assertion','stance':'asserted'})
    accent={**bio['claims'][-1],'id':'accent','statement':'Mira speaks with a refined English accent.'}
    bio['claims'].append(accent)
    summary='Mira has a refined English accent and a family history of musical training.'
    bio['sections']=[{'topic':'identity_and_formation','text':summary,'claims':['accent','background-29']}]
    projection['identity']=[summary]
    before=deepcopy((bio,projection))
    prepared=cast_imagination.material(role,bio,projection)
    statements=[row['statement'] for row in prepared['state']['character_material'].values()]
    assert len(statements)==22
    assert statements[0]=='Mira is a playful prankster.'
    assert accent['statement'] in statements and bio['claims'][-2]['statement'] in statements
    assert 'identity' not in prepared['state']['actor_constraints']
    assert accent['statement'] in [row.get('statement') for row in prepared['review_anchors'].values()]
    assert (bio,projection)==before


def test_complete_cited_paragraph_retains_a_development_that_the_claim_omits():
    role,bio,projection=inputs()
    words=('Mira used to avoid responsibility. Then her expedition changed her. '
           'She became determined to protect her companions, while keeping her mischievous humor.')
    source={'id':'development','source':{'block':'development','start':0,'end':len(words),'text':words},
            'chapter':'later','scene':2,'mentions':[{'role':'mira','start':0,'end':4}],'speech':[]}
    bio['claims'].append({'id':'change','role':'mira','statement':'An expedition changed Mira.',
        'facet':'narrative_change','scope':'event','basis':'narrator_assertion','stance':'asserted',
        'witnesses':[{'evidence':'development','start':words.index('Then her expedition'),
                      'end':words.index('Then her expedition')+len('Then her expedition changed her.'),
                      'text':'Then her expedition changed her.'}]})
    bio['evidence']=[source]
    original=deepcopy(bio)
    prepared=cast_imagination.material(role,bio,projection)
    assert any(part['text']==words for part in prepared['state']['source_context'])
    assert list(prepared['state']).index('source_context')<list(prepared['state']).index('character_material')
    assert bio==original
    changed=deepcopy(bio)
    changed['evidence'][0]['source']['text']=words.replace('determined','patient')
    assert cast_imagination.material(role,changed,projection)['input_sha256']!=prepared['input_sha256']


def test_full_context_keeps_speaker_metadata_and_redacts_unverified_words():
    role,bio,projection=inputs()
    text='Mira smiled. "You have wings," said Nola. "UNVERIFIED WORDS"'
    quoted=text.index('"');last=text.index('"',quoted+1)+1;unknown=text.index('"',last)
    source={'id':'line','source':{'block':'line','start':0,'end':len(text),'text':text},
            'chapter':'one','scene':1,'mentions':[{'role':'mira','start':0,'end':4},
                {'role':'nola','start':text.index('Nola'),'end':text.index('Nola')+4}],
            'speech':[{'speaker':'nola','basis':'direct_attribution','start':quoted,'end':last},
                      {'speaker':None,'basis':'unverified_dialogue','start':unknown,'end':len(text)}]}
    bio['claims']=[{'id':'smile','role':'mira','statement':'Mira smiled.','facet':'relationships',
        'scope':'event','basis':'narrator_assertion','stance':'asserted',
        'witnesses':[{'evidence':'line','start':0,'end':12,'text':'Mira smiled.'}]}]
    bio['evidence']=[source]
    prepared=cast_imagination.material(role,bio,projection)
    context,=prepared['state']['source_context']
    assert 'UNVERIFIED WORDS' not in context['text']
    assert context['speech'][0]['speaker']=='Nola'
    assert context['speech'][0]['ownership']=='direct'
    assert prepared['state']['character_material']['c1']['statement']=='Mira smiled.'


def test_uncited_source_cannot_enter_the_character_context():
    role,bio,projection=inputs()
    text='Mira was quietly playful.'
    used={'id':'used','source':{'block':'used','start':0,'end':len(text),'text':text},
          'chapter':'one','scene':1,'mentions':[{'role':'mira','start':0,'end':4}],'speech':[]}
    unused={**deepcopy(used),'id':'unused','source':{'block':'unused','start':0,'end':24,'text':'Nola was a solemn tyrant.'}}
    bio['claims'][0]['witnesses']=[{'evidence':'used','start':0,'end':len(text),'text':text}]
    bio['evidence']=[used,unused]
    result=cast_imagination.material(role,bio,projection)
    assert [part['source_id'] for part in result['state']['source_context']]==['used']
    assert 'solemn tyrant' not in json.dumps(result)


def test_flagged_anchor_comparison_receives_source_context_without_clearing_itself():
    role,bio,projection=inputs()
    bio['claims'][0]['witnesses']=[{'text':'Mira once hid her jokes, but she now enjoys playful company.'}]
    prepared=cast_imagination.material(role,bio,projection)
    class ContextModel(Model):
        def decide(self,messages,schema,tokens):
            fields=set(schema['properties'])
            if fields<=set(prepared['review_anchors']):
                state=json.loads(messages[1]['content'])
                assert state['source_context']==prepared['state']['source_context']
                return {name:'contradiction' for name in fields},{}
            return super().decide(messages,schema,tokens)
    entry={}
    cast_imagination.complete(lambda:ContextModel(fidelity='drift'),prepared,entry,lambda *_:None)
    assert entry['review']['fidelity']=='drift'
