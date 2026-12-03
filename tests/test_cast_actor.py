import json
from types import SimpleNamespace

import pytest

from audiobook import cast_actor
from audiobook.core import key


def character():
    role = {'id':'bea','label':'Bea'}
    biography = {'claims':[{
        'id':'origin','statement':'Bea spoke Polish at home before learning English.',
        'scope':'identity','facet':'social_formation','basis':'narrator_assertion','stance':'asserted',
    }],'sections':[]}
    return role,biography


def acoustic_reply(revision=cast_actor.REVISION):
    fields = {field:values[0] for field,values in cast_actor.OPTIONS.items()}
    if revision>=4:
        return fields | {'texture':'clean and direct','gesture':'connected sweep'}
    return fields | {
        'character_sound':'Keep a settled vocal tone.',
        'signature':'Release the final consonant gently.',
    }


def test_enhanced_actor_keeps_printed_habitual_pitch_independent_of_biography(tmp_path):
    from audiobook.full_cast import Analysis
    from audiobook.intake import inspect_source

    source = tmp_path/'register.txt'
    source.write_text('“Take your time,” said Mara Vale in her usual low-pitched voice.\n\n'
                      '“Go now,” said Mara Vale in a high-pitched voice for a moment.\n\n'
                      '“Go now,” said Eli Rowan in his usual high-pitched voice.',encoding='utf-8')
    analysis = Analysis(inspect_source(source),{},source_voice_fit=24)
    role = next(row for row in analysis.roles.values() if row['label']=='Mara Vale')
    registers = analysis.source_registers[role['id']]
    witness, = registers
    assert registers[witness]=='low'

    projection,_ = cast_actor.project(role,{'claims':[],'sections':[]},registers=registers)
    assert cast_actor.fixed_properties(projection)['pitch']=={'value':'low','sources':[witness]}
    manual = {**projection,'edition_direction':'Use a high-pitched speaking voice.'}
    assert cast_actor.fixed_properties(manual)['pitch']=={'value':'high','sources':['edition']}


class Model:
    def __init__(self, replies):
        self.replies = iter(replies)
        self.calls = []

    def decide(self,messages,schema,limit):
        self.calls.append(json.loads(messages[1]['content']))
        reply = next(self.replies)
        assert reply.keys()==schema['properties'].keys()
        return reply,{'preflight_tokens':100}


def test_durable_pronunciation_survives_recovery_and_cannot_change_in_acoustic_pass():
    role,biography = character()
    analysis = SimpleNamespace(roles={'bea':role},discovery={'dialogue_turns':[]},source_presentations={})
    ledger = {'revision':cast_actor.REVISION,'profiles':{}}
    model = Model([
        {'source':'f1','accent':'Light Polish influence in English'},
        {'authority':'speech_history'},
        acoustic_reply(),
    ])
    def interrupt(point):
        if point=='after_cast_actor_pronunciation':
            raise InterruptedError

    with pytest.raises(InterruptedError):
        cast_actor.complete(lambda:model,[('bea',biography)],analysis,ledger,interrupt)
    assert len(model.calls)==2
    assert cast_actor.inspect(role,biography,ledger) is None
    cast_actor.complete(lambda:model,[('bea',biography)],analysis,ledger,lambda point:None)
    assert len(model.calls)==3 and model.calls[-1]['pronunciation_fixed']
    assert 'Light Polish influence in English' not in json.dumps(model.calls[-1])
    proposal = cast_actor.inspect(role,biography,ledger)
    assert proposal['profile']['accent_claims']==['origin']
    assert proposal['profile']['accent_authority']=='speech_history'
    assert 'Light Polish influence in English.' in proposal['reference_direction']
    assert proposal['pronunciation_evidence']=={'claim':'origin','witness':'Bea spoke Polish at home'}


def test_pronunciation_keeps_literal_edition_override_and_rejects_an_invented_blend():
    role,biography = character()
    role['brief'] = 'Use London English with clear articulation.'
    projection,_ = cast_actor.project(role,biography)
    output,history = cast_actor.pronunciation(Model([
        {'source':'edition','accent':'London English with a Polish trace'},
        {'source':'edition','accent':'London English'},
        {'authority':'edition_direction'},
    ]),projection)
    assert 'review' not in history[0]
    assert output=={'accent':'London English','accent_claims':[],'accent_authority':'edition_direction'}


def test_actor_refresh_removes_old_spurious_accent_and_reuses_other_designs():
    roles={'dara':{'id':'dara','label':'Dara','brief':'Cast a stoic warrior.'},
           'mina':{'id':'mina','label':'Mina'}}
    biographies=[(role,{'claims':[{'id':role,'facet':'speech_behavior','scope':'identity',
                                  'basis':'narrator_assertion','stance':'asserted',
                                  'statement':f'{row["label"]} speaks plainly.'}],'sections':[]})
                 for role,row in roles.items()]
    analysis=SimpleNamespace(roles=roles,source_voice_fit=18,source_presentations={},
                             discovery={'dialogue_turns':[]})
    ledger={'revision':cast_actor.REVISION,'profiles':{}}
    design=acoustic_reply() | {'age':'adult','gesture':'compact turns'}
    previous=Model([{'source':'edition','accent':'Cast a stoic warrior.'},
                    {'authority':'edition_direction'},design,acoustic_reply()])
    cast_actor.complete(lambda:previous,biographies,analysis,ledger,lambda _:None)
    mina=ledger['profiles']['mina']
    legacy=cast_actor.inspect(roles['dara'],biographies[0][1],ledger,source_voice_fit=18)
    assert legacy['profile']['accent']=='Cast a stoic warrior.'
    assert cast_actor.inspect(roles['dara'],biographies[0][1],ledger,source_voice_fit=19)['status']=='needs_refresh'

    analysis.source_voice_fit=19
    current=Model([design])
    cast_actor.complete(lambda:current,biographies,analysis,ledger,lambda _:None)
    proposal=cast_actor.inspect(roles['dara'],biographies[0][1],ledger,source_voice_fit=19)
    assert 'Cast a stoic warrior.' not in proposal['reference_direction']
    assert proposal['voice_routes']=={'archetype':'stoic-warrior'}
    assert len(current.calls)==1
    assert ledger['profiles']['mina']==mina


@pytest.mark.parametrize('brief',[
    'Cast a stoic warrior.',
    'Accent the first syllable. Speak   English clearly.',
    'Speak all the words in English. Give the voice an unearthly ring.',
])
def test_acoustic_directions_stay_out_of_edition_pronunciation(brief):
    from audiobook.cast_reference import reference_fields

    role={'id':'dara','label':'Dara','brief':brief}
    biography={'claims':[], 'sections':[]}
    old,_=cast_actor.project(role,biography,source_voice_fit=18)
    current,_=cast_actor.project(role,biography,source_voice_fit=19)
    assert 'edition_pronunciation' not in old
    assert current['edition_pronunciation']==[]
    assert key(current)!=key(old)
    assert cast_actor.pronunciation(None,current)==(cast_actor.editorial_pronunciation(),None)
    model=Model([acoustic_reply() | {'age':'adult','gesture':'compact turns'}])
    profile,_=cast_actor.request(model,current)
    assert model.calls[0]['edition_direction']==brief
    ledger={'revision':cast_actor.REVISION,'profiles':{'dara':{'input_sha256':key(current),'design':profile}}}
    proposal=cast_actor.inspect(role,biography,ledger,source_voice_fit=19)
    direction=reference_fields(proposal,42)['instruction']
    assert 'accent' not in direction.casefold()
    if brief=='Cast a stoic warrior.':
        assert 'quiet authority' in direction and ' pitch' not in direction
    assert cast_actor.inspect(role,biography,ledger,source_voice_fit=18)['status']=='needs_refresh'


def test_edition_selects_only_the_written_pronunciation_clause():
    role,biography=character()
    role['brief']='Cast a stoic warrior; Use London English with clear articulation.'
    projection,_=cast_actor.project(role,biography,source_voice_fit=19)
    model=Model([
        {'source':'edition','accent':'Cast a stoic warrior'},
        {'source':'edition','accent':'London English'},
        {'authority':'edition_direction'},
    ])
    profile,history=cast_actor.pronunciation(model,projection)
    assert model.calls[0]['edition_instruction']=='Use London English with clear articulation.'
    assert 'review' not in history[0]
    assert profile=={'accent':'London English','accent_claims':[],'accent_authority':'edition_direction'}
    design,_=cast_actor.request(Model([acoustic_reply() | {'gesture':'compact turns'}]),projection,accent=profile)
    ledger={'revision':cast_actor.REVISION,'profiles':{role['id']:{'input_sha256':key(projection),
            'design':design,'pronunciation_observation':history}}}
    proposal=cast_actor.inspect(role,biography,ledger,source_voice_fit=19)
    assert proposal['pronunciation_evidence']=={'edition_clause':'Use London English with clear articulation.'}


def test_an_edition_acoustic_brief_does_not_block_the_characters_regional_route():
    role,biography=character()
    role['brief']='Cast a stoic warrior with a clear voice.'
    biography['claims'][0]['statement']='Bea grew up in Boston.'
    projection,_=cast_actor.project(role,biography,source_voice_fit=19)
    profile,history=cast_actor.pronunciation(None,projection)
    assert history==[{'source_witness':'Bea grew up in Boston.','pronunciation_route':'boston'}]
    assert profile['accent_authority']=='cultural_default'


def test_negative_edition_pronunciation_context_cannot_be_selected_as_a_cue():
    role,biography=character()
    role['brief']='Do not use London English. Cast a stoic warrior.'
    projection,_=cast_actor.project(role,biography,source_voice_fit=19)
    model=Model([{'source':'general','accent':'general'}])
    profile,history=cast_actor.pronunciation(model,projection)
    assert model.calls[0]['edition_instruction']=='Do not use London English.'
    assert 'review' not in history[0]
    assert profile==cast_actor.editorial_pronunciation()


@pytest.mark.parametrize(('wording','pace'),[
    ('Use a conversational pace.','conversational'),
    ('Keep his ordinary pace conversational.','conversational'),
    ('Speak at an unhurried pace for ordinary speech.','unhurried'),
    ('Use a quick and alert speaking pace.','quick and alert'),
    ('Use a measured pace.','measured'),
])
def test_edition_pace_is_bound_in_the_actor_and_breeze_request(wording,pace):
    from audiobook.cast_reference import reference_fields

    role,biography=character()
    role['brief']='Use Pacific Northwest American English. '+wording
    old,_=cast_actor.project(role,biography,source_voice_fit=19)
    current,_=cast_actor.project(role,biography,source_voice_fit=20)
    assert 'pace' not in cast_actor.fixed_properties(old)
    assert cast_actor.fixed_properties(current)['pace']=={'value':pace,'sources':['edition']}
    assert key(old)!=key(current)
    other=next(value for value in cast_actor.OPTIONS['pace'] if value!=pace)
    model=Model([acoustic_reply() | {'pace':other},acoustic_reply() | {'pace':pace}])
    profile,_=cast_actor.request(model,current)
    assert model.calls[0]['explicit_voice_properties']['pace']==pace
    ledger={'revision':cast_actor.REVISION,'profiles':{role['id']:{
        'input_sha256':key(current),'design':profile}}}
    proposal=cast_actor.inspect(role,biography,ledger,source_voice_fit=20)
    direction=reference_fields(proposal,42)['instruction']
    assert f'Use a {pace} pace' in direction
    assert proposal['voice_routes']['pronunciation']=='pacific-northwest'
    assert 'Pronounce the r clearly' in direction


@pytest.mark.parametrize('wording',[
    'Use a conversational pace when the guard asks for proof.',
    'Do not use a conversational pace.',
    'Use a conversational pace. Use a measured pace.',
])
def test_edition_pace_requires_a_single_unconditional_value(wording):
    role,biography=character()
    role['brief']=wording
    projection,_=cast_actor.project(role,biography,source_voice_fit=20)
    assert 'pace' not in cast_actor.fixed_properties(projection)


def test_pronunciation_declines_adult_language_as_an_accent_and_clears_generic_citation():
    role,biography = character()
    biography['claims'][0]['statement'] = 'Bea studied Polish in adulthood for a trip.'
    projection,_ = cast_actor.project(role,biography)
    output,history = cast_actor.pronunciation(Model([
        {'source':'f1','accent':'Polish accented English'},
        {'authority':'unsupported'},
        {'source':'f1','accent':'General'},
    ]),projection)
    assert history[0]['review']['authority']=='unsupported'
    assert output==cast_actor.editorial_pronunciation()


def test_supported_age_survives_actor_design_and_respects_the_edition():
    role = {'id':'baby','label':'The Baby'}
    claim = {'id':'age','statement':'The Baby was a baby.','scope':'identity',
             'facet':'social_formation','basis':'narrator_assertion','stance':'asserted',
             'witnesses':[{'text':'He was the baby, and they called him that because'}]}
    biography = {'claims':[claim],'sections':[]}
    projection,_ = cast_actor.project(role,biography,source_age=True)
    locked = {'age':{'value':'very young child','sources':['age']}}
    assert cast_actor.fixed_properties(projection)==locked
    model = Model([{**acoustic_reply(),'age':'very young child'}])
    profile,_ = cast_actor.request(model,projection,accent=cast_actor.editorial_pronunciation())
    assert model.calls[0]['explicit_voice_properties']=={'age':'very young child'}
    assert cast_actor.compile_direction(profile).startswith('Very young child ')
    overridden,_ = cast_actor.project({**role,'brief':'Use an adult voice.'},biography,source_age=True)
    assert cast_actor.fixed_properties(overridden)=={'age':{'value':'adult','sources':['edition']}}
    earlier,_ = cast_actor.project(role,biography)
    assert 'age' not in cast_actor.fixed_properties(earlier)

    ledger = {'revision':cast_actor.REVISION,'profiles':{'baby':{
        'input_sha256':key(earlier),
        'pronunciation':cast_actor.editorial_pronunciation(),
        'design':{**acoustic_reply(),'age':'adult',**cast_actor.editorial_pronunciation(),'habits':[]}}},
        'contrasts':{'baby':{'nearby_role':'other'}},'contrast_done':['baby']}
    graph = SimpleNamespace(roles={'baby':role},source_presentations={},source_voice_fit=9,
                            discovery={'dialogue_turns':[]})
    retry = Model([{**acoustic_reply(),'age':'very young child'}])
    cast_actor.complete(lambda:retry,[('baby',biography)],graph,ledger,lambda point:None)
    rebuilt = cast_actor.inspect(role,biography,ledger,source_age=True)
    assert rebuilt['explicit_voice_properties']==locked
    assert rebuilt['profile']['age']=='very young child'
    assert len(retry.calls)==1
    assert not ledger['contrasts'] and not ledger['contrast_done']

    for invalid in ('His brother was the baby.', 'He owned a baby goat.','He was a child of old age.'):
        dubious = {'claims':[{**claim,'witnesses':[{'text':invalid}]}],'sections':[]}
        projected,_ = cast_actor.project(role,dubious,source_age=True)
        assert 'age' not in cast_actor.fixed_properties(projected)


@pytest.mark.parametrize(('narration','expected'), [
    ('Ada and Ruth were children.', {'Ada','Ruth'}),
    ('They asked whether Ada and Ruth were children.', set()),
    ('“Ada and Ruth were children,” he said.', set()),
    ('Ada and Ruth will find the key. But the children themselves had no idea.', set()),
    ('The boys despaired, but Ada was always a hopeful child.\n\n'
     'Ada and Ruth will find the key.\n\nBut the children themselves had no idea.', {'Ada','Ruth'}),
    ('Ada was a child. Ruth was an adult.\n\n'
     'Ada and Ruth will find the key.\n\nBut the children themselves had no idea.', {'Ada'}),
    ('Ada was a child. Ada is now an adult.', set()),
])
def test_default_plan_uses_literal_source_age_with_group_and_phase_controls(tmp_path,narration,expected):
    from audiobook.full_cast import Analysis
    from audiobook.intake import inspect_source
    from audiobook.planner import plan

    source=tmp_path/'keys.txt'
    source.write_text('“Bring the lantern,” Ada said.\n\n“Keep it high,” Ruth replied.\n\n'+narration)
    document=inspect_source(source)
    result=plan(document,{'full_cast':{}})['full_cast']
    roles = {row['id']:row['label'] for row in result['roles']}
    ages = {roles[role] for role,dossier in result['dossiers'].items()
            if dossier.get('actor_proposal',{}).get('profile',{}).get('age')=='child'}
    assert ages==expected
    prior=plan(document,{'full_cast':{}},rule_revision='faithful-104')['full_cast']
    assert all('age' not in row.get('actor_proposal',{}).get('profile',{})
               for row in prior['dossiers'].values())
    if 'had no idea' in narration and 'Ruth' in ages:
        from audiobook.cast_claims import named_portrayals
        from audiobook.cast_evidence import named_windows
        from audiobook.dialogue_identity import for_rules

        graph=Analysis(document,{},identity_revision=for_rules('faithful-105'),source_voice_fit=9)
        ruth=next(role for role,label in roles.items() if label=='Ruth')
        packet={'role':ruth,'labels':roles,
                'evidence':list(named_windows(graph,ruth,'formation',graph.named_descriptions[ruth]))}
        dossier={'claims':{},'evidence':{}}
        named_portrayals(packet,dossier)
        claim,=dossier['claims'].values()
        assert claim['source_observation']=={'age':'child'}
        assert {dossier['evidence'][key]['source']['text'] for key in claim['support']}=={
            'Ada and Ruth','But the children themselves','Ada was always a hopeful child'}


@pytest.mark.parametrize(('description','later','years','age'),[
    ('John Reed was a schoolboy of fourteen years old; four years older than I.', '',14,'teenage'),
    ('Fifteen-year-old John Reed watched the door.', '',15,'teenage'),
    ('John Reed was already twelve years old.', '',12,'child'),
    ('John Reed was a lively, soft-spoken boy of thirteen, with a steady voice.', '',13,'teenage'),
    ('John Reed, the eldest of the four, was sixteen, and tall.', '',16,'teenage'),
    ('John Reed was only 2 years old.', '',2,'very young child'),
    ('John Reed was seventy-two years old.', '',72,None),
    ('John Reed was 4 years old when his uncle first visited.', '',4,None),
    ('John Reed was five years old.', '* * *\n\n“Come in,” said John Reed.',5,None),
    ('John Reed was six years old.', 'Years later, he returned.\n\n“Come in,” said John Reed.',6,None),
    ('John Reed was eight years old.', 'John Reed was twenty years old.\n\n“Come in,” said John Reed.',8,None),
    ('I remembered when John Reed was ten years old.', '',None,None),
    ('“John Reed was nine years old,” said Mary.', '',None,None),
    ('John Reed was twelve.', '',None,None),
    ('John Reed was a man of thirteen talents.', '',None,None),
    ('John Reed was fourteen years older than Mary.', '',None,None),
])
def test_numeric_age_keeps_the_source_and_only_constrains_the_witnessed_portrayal(
    tmp_path,description,later,years,age,
):
    from audiobook import cast_claims, cast_evidence
    from audiobook.dialogue_identity import for_rules
    from audiobook.full_cast import Analysis
    from audiobook.intake import inspect_source
    from audiobook.planner import CAST_SOURCE_VOICE_FIT, plan, RULES

    source=tmp_path/'bookshelf.txt'
    source.write_text(f'{description}\n\n“Please pass the book,” said John Reed.\n\n{later}')
    doc=inspect_source(source)
    old,new=(plan(doc,{'full_cast':{}},rule_revision=rule) for rule in ('faithful-119',RULES))
    assert [(u['text'],u['cast'],u['sources']) for u in old['utterances']]==[
        (u['text'],u['cast'],u['sources']) for u in new['utterances']]
    role, = [r['id'] for r in new['full_cast']['roles'] if r['label']=='John Reed']
    dossier = new['full_cast']['dossiers'][role]
    profile = dossier.get('actor_proposal',{}).get('profile',{})
    assert profile.get('age')==age
    graph=Analysis(doc,{},identity_revision=for_rules(RULES),source_voice_fit=CAST_SOURCE_VOICE_FIT[RULES])
    packets = list(cast_evidence.packets(graph,2048,role_evidence_revision=9))
    recorded=cast_claims.accepted(packets,{'revision':cast_claims.REVISION,'packets':{}})[role]
    observations=[row for row in recorded['claims'].values() if 'age_years' in row.get('source_observation',{})]
    if years is None:
        assert not observations
    else:
        row=next(item for item in observations if item['source_observation']['age_years']==years)
        witness=recorded['evidence'][row['witnesses'][0]['evidence']]['source']
        assert row['scope']=='narrative_phase' and witness['text'] in description
    if age:
        witness, = [row['source']['text'] for row in graph.source_presentations[role]
                    if row['scope']=='portrayal_age']
        assert witness in description
        if 'schoolboy' in description or 'soft-spoken boy' in description:
            assert profile['placement']=='masculine'


def test_an_edited_speech_span_cannot_inherit_a_younger_actors_age():
    from audiobook.core import Block, Document, digest
    from audiobook.planner import plan

    later = 'Come inside now.'
    doc = Document('Book','text','edition',[
        Block('age','Rhea was fourteen years old.',{}),
        Block('first','“It is open,” said Rhea.',{}),
        Block('boundary','* * *',{},role='scene_break'),
        Block('second',later,{}),
    ])
    baseline = plan(doc,{'full_cast':{}})['full_cast']
    role, = [r['id'] for r in baseline['roles'] if r['label']=='Rhea']
    assert baseline['dossiers'][role]['actor_proposal']['profile']['age']=='teenage'
    edit = {'block':'second','start':0,'end':len(later),'speaker':role,
            'reason':'Printed script ownership confirmed.', 'expected_source_sha256':digest(later.encode())}
    result = plan(doc,{'full_cast':{'roles':{role:{'label':'Rhea'}},'spans':[edit]}})
    new = result['full_cast']['dossiers'][role]
    assert 'age' not in new.get('actor_proposal',{}).get('profile',{})
    assert any(unit['text']==later and unit['cast']['speaker']==role for unit in result['utterances'])


@pytest.mark.parametrize(('introduction','age'), [
    ('“I heard you!” It was Rhea, the little girl he had rescued.', 'child'),
    ('It was Rhea, the little girl he had rescued decades ago.', None),
    ('“It was Rhea, the little girl he had rescued,” said Martin.', None),
])
def test_named_child_introduction_locks_only_the_supported_speaking_age(tmp_path, introduction, age):
    from audiobook.intake import inspect_source
    from audiobook.planner import plan

    source = tmp_path/'chapter.txt'
    source.write_text(f'{introduction}\n\n“Please pass the book,” said Rhea.')
    document = inspect_source(source)
    old, new = (plan(document, {'full_cast': {}}, rule_revision=rule)
                for rule in ('faithful-211', 'faithful-300'))
    for result, expected in ((old, None), (new, age)):
        cast = result['full_cast']
        role, = [r['id'] for r in cast['roles'] if r['label'] == 'Rhea']
        dossier = cast['dossiers'][role]
        assert dossier.get('actor_proposal', {}).get('profile', {}).get('age') == expected
        if expected:
            witness, = [row['source']['text'] for row in dossier['voice_fit_evidence']
                        if row['dimension'] == 'age']
            assert witness == 'It was Rhea, the little girl'
    assert [(u['text'], u['cast']['speaker']) for u in old['utterances']] == [
        (u['text'], u['cast']['speaker']) for u in new['utterances']]


def test_source_age_retains_an_independently_supported_portrayal():
    age = {'scope':'named_narration','dimension':'age','value':'child','description':'a child',
           'source':{'block':'b1','start':0,'end':16,'text':'Omar was a child'}}
    presentation = {'scope':'possessive_action','dimension':'presentation','value':'masculine',
                    'source':{'block':'b2','start':0,'end':21,'text':'Omar shook his head'}}
    role = {'id':'omar','label':'Omar'}
    base = {'spoken_words':5,'nearby_roles':[],'voice_fit_evidence':[presentation]}
    ledger = {'omar':dict(base)}
    cast_actor.complete_source_portrayals(ledger,{'omar':role})
    prior = ledger['omar']['actor_proposal']['profile']
    candidate = {'omar':{**base,'actor_proposal':cast_actor.source_proposal(role,[age],[])}}
    cast_actor.complete_source_portrayals(candidate,{'omar':role})
    approved = candidate['omar']['actor_proposal']
    assert approved['profile']=={**prior,'age':'child'}
    assert approved['reference_direction'].startswith('Child masculine speaking voice')
    assert approved['explicit_voice_properties']['age']['value']=='child'


def test_editorial_baseline_does_not_invent_character_facts_or_replace_voice_pins():
    roles = {'a':{'label':'A'},'b':{'label':'B'},'pinned':{'label':'P','voice':'narrator'}}
    dossiers = {
        role:{'spoken_words':8,'nearby_roles':[]} for role in roles
    }
    dossiers['b']['nearby_roles'] = [{'role':'a','nearby_dialogue_count':1}]
    cast_actor.complete_source_portrayals(dossiers,roles,editorial_baseline=True)
    first,second = (dossiers[role]['actor_proposal'] for role in ('a','b'))
    assert first['profile']!=second['profile']
    for proposal in (first,second):
        assert proposal['method']=='editorial_baseline'
        assert set(proposal['profile'])=={'resonance','gesture'}
        assert set(proposal['editorial_acoustics'])==set(proposal['profile'])
        assert 'source_portrayal' not in proposal
    assert 'actor_proposal' not in dossiers['pinned']


def test_previous_actor_ledger_keeps_binding():
    role,biography = character()
    projection,_ = cast_actor.project(role,biography,revision=1)
    ledger = {'revision':1,'profiles':{'bea':{
        'input_sha256':key(projection),'design':acoustic_reply(1) | cast_actor.editorial_pronunciation(),
    }}}
    proposal = cast_actor.inspect(role,biography,ledger)
    assert proposal['status']=='proposed'
    assert proposal['profile']['accent_authority']=='editorial'
    assert 'accent' not in proposal['reference_direction'].casefold()


def test_stale_actor_status_survives_source_portrayal_assignment():
    role,biography = character()
    ledger = {'revision':cast_actor.REVISION,'profiles':{'bea':{'input_sha256':'previous-reading'}}}
    stale = cast_actor.inspect(role,biography,ledger)
    assert stale['status']=='needs_refresh'
    dossiers = {'bea':{'spoken_words':30,'actor_proposal':stale}}
    cast_actor.complete_source_portrayals(dossiers,{'bea':role})
    assert dossiers['bea']['actor_proposal']==stale


def test_verified_narrated_subject_constrains_the_model_and_respects_explicit_direction():
    role,biography = character()
    narrator = {'scope':'resolved_reporting_pronoun','value':'masculine',
                'source':{'block':'narration','start':12,'end':14,'text':'he'}}
    projection,_ = cast_actor.project(role,biography,narration=[narrator])

    class VerifiedModel(Model):
        def decide(self,messages,schema,limit):
            assert schema['properties']['placement']=={'type':'string','enum':['masculine']}
            return super().decide(messages,schema,limit)

    model = VerifiedModel([acoustic_reply() | {'placement':'masculine'}])
    profile,_ = cast_actor.request(model,projection,accent=cast_actor.editorial_pronunciation())
    assert 'masculine speaking voice' in cast_actor.compile_direction(profile)
    ledger = {'revision':cast_actor.REVISION,'profiles':{'bea':{'input_sha256':key(projection),'design':profile}}}
    assert cast_actor.inspect(role,biography,ledger,narration=[narrator])['narrator_presentation']==[narrator]

    conflicting = {**narrator,'value':'feminine','source':{**narrator['source'],'block':'later','text':'she'}}
    unbound,_ = cast_actor.project(role,biography,narration=[narrator,conflicting])
    assert 'placement' not in cast_actor.fixed_properties(unbound)
    explicit,_ = cast_actor.project({**role,'brief':'Use a feminine speaking voice.'},biography,narration=[narrator])
    assert cast_actor.fixed_properties(explicit)['placement']=={'value':'feminine','sources':['edition']}


@pytest.mark.parametrize('cue,authority,source,expected',[
    ('London','edition_direction','Use a natural London English accent.','London English'),
    ('Polish','speech_history','Bea spoke Polish at home before learning English.',
     'Speak English with Polish influence.'),
    ('Northern Irish','cultural_default','Bea grew up in Belfast.',
     'Use Northern Irish pronunciation in English.'),
    ('American','cultural_default','Bea had lived in Atlanta her whole life.',
     'Use American pronunciation in English.'),
    ('American','cultural_default','Bea said, “I’m from Seattle.”',
     'Use American pronunciation in English.'),
    ('Russian','cultural_default','Bea is Russian.','Use Russian pronunciation in English.'),
    ('Glasgow','explicit_voice','Bea speaks with a Glasgow accent.','Use Glasgow pronunciation in English.'),
    ('Fluent English with a light Polish influence','speech_history',
     'Bea spoke Polish at home before learning English.','Fluent English with a light Polish influence'),
])
def test_short_pronunciation_retains_its_source_and_reaches_breeze(cue,authority,source,expected):
    role,biography = character()
    brief = source if authority=='edition_direction' else ''
    role['brief'] = brief
    if not brief:
        biography['claims'][0]['statement'] = source
    projection,_ = cast_actor.project(role,biography)
    selected = 'edition' if brief else 'f1'
    profile,_ = cast_actor.request(Model([
        {'source':selected,'accent':cue},{'authority':authority},
        acoustic_reply(),
    ]),projection)
    assert profile['accent']==expected
    assert profile['accent_authority']==authority
    assert profile['accent_claims']==([] if brief else ['origin'])
    assert expected.rstrip('.') in cast_actor.compile_direction(profile)


@pytest.mark.parametrize(('origin','route','cue'),[
    ('Bea had lived in Seattle her whole life.','pacific-northwest','door and chair'),
    ('Bea grew up in Boston.','boston','broad vowel in guard'),
])
def test_established_regional_background_routes_before_the_model(origin,route,cue):
    from audiobook.cast_reference import reference_fields
    from audiobook.planner import CAST_SOURCE_VOICE_FIT, RULES

    role,biography = character()
    biography['claims'][0]['statement'] = origin
    projection,_ = cast_actor.project(role,biography)
    current,_ = cast_actor.project(role,biography,source_voice_fit=CAST_SOURCE_VOICE_FIT[RULES])
    assert key(current)==key(projection)
    accent,history = cast_actor.pronunciation(None,projection)
    assert history==[{'source_witness':origin,'pronunciation_route':route}]
    assert accent['accent_authority']=='cultural_default' and accent['accent_claims']==['origin']
    profile,_ = cast_actor.request(Model([acoustic_reply()]),projection,accent=accent)
    proposal = cast_actor.reference_direction(profile,None,cast_actor.compile_direction(profile))
    assert proposal['voice_routes']=={'pronunciation':route}
    assert cue in reference_fields(proposal,42)['instruction']


def test_an_explicit_regional_choice_overrides_a_different_speech_history():
    role,biography = character()
    role['brief'] = 'Cast a deep warrior. Use a Boston English accent.'
    projection,_ = cast_actor.project(role,biography)
    accent,history = cast_actor.pronunciation(None,projection)
    assert accent['accent_authority']=='edition_direction' and not accent['accent_claims']
    assert history==[{'source_witness':'Use a Boston English accent.','pronunciation_route':'boston'}]
    role['brief'] += ' Use French influence when speaking English.'
    projection,_ = cast_actor.project(role,biography)
    assert cast_actor.routed_pronunciation(projection) is None


@pytest.mark.parametrize(('statements','route','witness'),[
    (('Bea was born in Boston but grew up in Seattle.',),'pacific-northwest','grew up in Seattle.'),
    (('Bea was born in Seattle and was raised in Boston.',),'boston','was raised in Boston.'),
    (('Bea was born in Boston but grew up in Seattle and now works in Dublin.',),
     'pacific-northwest','grew up in Seattle'),
    (('Bea was born in Boston.','Bea had lived in Seattle her whole life.'),
     'pacific-northwest','Bea had lived in Seattle her whole life.'),
    (('Bea was born in Boston and her sister grew up in Seattle.',),'boston',
     'Bea was born in Boston and her sister grew up in Seattle.'),
    (('Bea grew up in Seattle and Boston.',),None,None),
    (('Bea grew up in Boston until she was nine, then grew up in Seattle.',),None,None),
    (('Bea was born in Boston and raised in an unnamed town.',),None,None),
    (('Bea was born in Boston.','Bea grew up in Seattle.','Bea was raised in Boston.'),None,None),
])
def test_regional_route_uses_own_upbringing_and_preserves_uncertainty(statements,route,witness):
    from audiobook.planner import CAST_SOURCE_VOICE_FIT, RULES

    role,biography = character()
    claim = biography['claims'][0]
    biography['claims'] = [{**claim,'statement':statement,'id':f'origin-{index}'}
                            for index,statement in enumerate(statements)]
    projection,_ = cast_actor.project(role,biography,source_voice_fit=CAST_SOURCE_VOICE_FIT[RULES])
    profile,history = cast_actor.pronunciation(None,projection)
    if route:
        assert history==[{'source_witness':witness,'pronunciation_route':route}]
        assert profile['accent_authority']=='cultural_default'
        assert profile['accent_claims']==[
            f'origin-{index}' for index,statement in enumerate(statements) if witness in statement]
        assert cast_actor.pronunciation_route(profile['accent'])==route
    else:
        assert profile==cast_actor.editorial_pronunciation()
        assert history==[{'source_resolution':'unsettled_formative_region'}]


@pytest.mark.parametrize('accent',('Bea speaks with a Dublin accent.','Bea has a Dublin accent.'))
def test_regional_birthplace_replay_preserves_prior_rules_and_direct_accent(accent):
    from audiobook.planner import CAST_SOURCE_VOICE_FIT, RULES

    role,biography = character()
    biography['claims'][0]['statement'] = 'Bea was born in Boston but grew up in Seattle.'
    before,_ = cast_actor.project(role,biography,source_voice_fit=CAST_SOURCE_VOICE_FIT['faithful-313'])
    assert cast_actor.pronunciation(None,before)[1][0]['pronunciation_route']=='boston'
    biography['claims'][0]['statement'] += ' ' + accent
    current,_ = cast_actor.project(role,biography,source_voice_fit=CAST_SOURCE_VOICE_FIT[RULES])
    assert cast_actor.routed_pronunciation(current) is None
    profile,_ = cast_actor.pronunciation(Model([{'source':'f1','accent':'Dublin'},
                                                 {'authority':'explicit_voice'}]),current)
    assert profile['accent_authority']=='explicit_voice' and 'Dublin' in profile['accent']


@pytest.mark.parametrize('statement',[
    'Bea visited Boston in the spring.',
    'Bea said, “I’m from Seattle.”',
    'Bea grew up in London and worked in Seattle.',
    'Bea grew up in Boston. Bea speaks with a Dublin accent.',
])
def test_regional_routing_defers_when_origin_is_weak_or_conflicts(statement):
    role,biography = character()
    biography['claims'][0]['statement'] = statement
    projection,_ = cast_actor.project(role,biography)
    assert cast_actor.routed_pronunciation(projection) is None


def test_age_embodiment_and_edition_archetype_are_independent_routes():
    role,biography = character()
    role['brief'] = 'Cast a deep warrior.'
    projection,_ = cast_actor.project(role,biography)
    fixed = cast_actor.fixed_properties(projection)
    assert fixed['pitch']=={'value':'low','sources':['edition']}
    model = Model([{**acoustic_reply(),'age':'adult','texture':'dry fine edge','gesture':'weight the landing'}])
    profile,_ = cast_actor.request(model,projection,accent=cast_actor.editorial_pronunciation())
    assert profile['pitch']=='low'
    neutral = 'Full, clear resonance.'
    adult = {'age':'adult','pitch':'low'}
    warrior = cast_actor.reference_direction(adult,None,neutral,brief=role['brief'])
    assert warrior['voice_routes']=={'archetype':'deep-warrior'}
    assert warrior['reference_guidance']==3
    child = cast_actor.reference_direction({'age':'child','pitch':'mid'},None,neutral,brief=role['brief'])
    assert child['voice_routes']=={'age':'child'}
    assert 'lighter vocal weight' in child['reference_direction']
    demon = cast_actor.reference_direction({**adult,**cast_actor.BODY_PROFILES['giant-demon']},
                                           'giant-demon',neutral,brief=role['brief'])
    orc = cast_actor.reference_direction({**adult,**cast_actor.BODY_PROFILES['orc']},
                                          'orc',neutral,brief=role['brief'])
    assert demon['voice_routes']=={'embodiment':'giant-demon'}
    assert orc['voice_routes']=={'embodiment':'orc'}
    assert 'cavernous' in demon['reference_direction'] and 'dense vocal weight' in orc['reference_direction']
    biography['claims'].append({**biography['claims'][0],'id':'form','facet':'embodiment',
                                'statement':'Bea is a giant demon.'})
    projection,_ = cast_actor.project(role,biography,source_voice_fit=14)
    assert projection['body']['name']=='giant-demon'


def test_stoic_warrior_keeps_pitch_open_and_preserves_the_regional_route():
    role,biography = character()
    role['brief'] = 'Cast a stoic barbarian. Use Pacific Northwest American English.'
    projection,_ = cast_actor.project(role,biography)
    assert 'pitch' not in cast_actor.fixed_properties(projection)
    accent,_ = cast_actor.pronunciation(None,projection)
    model = Model([{**acoustic_reply(),'age':'adult','pitch':'mid','gesture':'compact turns'}])
    profile,_ = cast_actor.request(model,projection,accent=accent)
    assert profile['pitch']=='mid'
    ledger = {'revision':cast_actor.REVISION,'profiles':{'bea':{'input_sha256':key(projection),'design':profile}}}
    candidate = cast_actor.inspect(role,biography,ledger)
    assert candidate['voice_routes']=={'archetype':'stoic-warrior','pronunciation':'pacific-northwest'}
    assert 'quiet authority' in candidate['reference_direction']
    assert candidate['reference_direction'].count('Pacific Northwest American English')==1
    assert 'pitch' not in candidate['reference_direction']
    assert candidate['reference_pitch_open']

    role['brief'] += ' Use a high speaking voice.'
    projection,_ = cast_actor.project(role,biography)
    profile['pitch'] = 'high'
    ledger['profiles']['bea']['input_sha256'] = key(projection)
    explicit = cast_actor.inspect(role,biography,ledger)
    assert 'high pitch' in explicit['reference_direction']
    assert not explicit.get('reference_pitch_open')


@pytest.mark.parametrize(('embodiment','expected','detail'),[
    ('minotaur','minotaur','broad, deliberate shapes'),
    ('gigantic demon','giant-demon','cavernous resonance'),
    ('lich','lich','quiet, exact precision'),
])
def test_fantasy_body_routes_require_source_ownership_and_compose_with_an_archetype(embodiment,expected,detail):
    role,biography = character()
    role['brief'] = 'Cast a stoic warrior.'
    claim = {**biography['claims'][0],'id':'body','facet':'embodiment','statement':f'Bea is a {embodiment}.'}
    biography['claims'].append(claim)
    projection,_ = cast_actor.project(role,biography)
    assert projection['body']=={'name':expected,'sources':['body']}
    defaults = cast_actor.body_properties(projection,{})
    profile = {**acoustic_reply(),**defaults,'age':'adult','pitch':'mid'}
    proposal = cast_actor.reference_direction(profile,expected,'The initial direction.',brief=role['brief'])
    assert proposal['voice_routes']=={'archetype':'stoic-warrior','embodiment':expected}
    assert detail in proposal['reference_direction']
    assert 'deep speaking register' not in proposal['reference_direction']
    for text in (f'Bea resembles a {embodiment}.',f'Bea fought a {embodiment}.',f'Bea is a {embodiment} in the play.'):
        claim['statement'] = text
        excluded,_ = cast_actor.project(role,biography)
        assert 'body' not in excluded


def test_an_explicit_resonance_overrides_the_creature_default():
    profile = {**cast_actor.BODY_PROFILES['giant-demon'],'resonance':'light and airy'}
    proposal = cast_actor.reference_direction(profile,'giant-demon','Use light and airy resonance.')
    assert 'cavernous resonance' not in proposal['reference_direction']
    assert 'unsettling ring' in proposal['reference_direction']


def test_a_stated_accent_keeps_its_authority_in_a_claim_about_upbringing():
    role,biography = character()
    biography['claims'][0]['statement'] = 'Bea grew up in Glasgow and speaks with a Glasgow accent.'
    projection,_ = cast_actor.project(role,biography)
    output,_ = cast_actor.pronunciation(Model([
        {'source':'f1','accent':'Glasgow English'},
        {'authority':'speech_history'},
    ]),projection)
    assert output['accent_authority']=='explicit_voice'
    assert output['accent_claims']==['origin']


def test_acoustic_writer_retries_if_it_repeats_the_accent():
    role,biography = character()
    projection,_ = cast_actor.project(role,biography,revision=3)
    accent = {'accent':'Polish-influenced English','accent_authority':'speech_history',
              'accent_claims':['origin']}
    model = Model([acoustic_reply(3) | {'character_sound':'Use a gentle Polish lilt.'},acoustic_reply(3)])
    profile,_ = cast_actor.request(model,projection,accent=accent)
    assert len(model.calls)==2
    assert profile['accent']==accent['accent']
    assert 'Polish' not in profile['character_sound']


def test_repeated_accent_echo_replaces_only_the_contradictory_field():
    role,biography = character()
    projection,_ = cast_actor.project(role,biography,revision=3)
    accent = {'accent':'Polish-influenced English','accent_authority':'speech_history',
              'accent_claims':['origin']}
    raw = acoustic_reply(3) | {'character_sound':'Use a gentle Polish lilt.'}
    profile,observation = cast_actor.request(Model([raw,raw]),projection,accent=accent)
    assert profile['accent']==accent['accent'] and profile['signature']==raw['signature']
    assert observation['acoustic_fallback_fields']==['character_sound']


def test_verified_range_reaches_actor_while_scene_events_cannot_enter_the_reference():
    role,biography = character()
    observation = {'facet':'speech_behavior','basis':'narrator_assertion','stance':'asserted',
                   'scope':'event','observed_at':[]}
    biography['claims'].extend([
        {**observation,'id':'excited','statement':'Her voice rose brightly when she greeted the visitors.'},
        {**observation,'id':'gasp','statement':'She gasped after hearing the news.'},
        {**observation,'id':'durable','scope':'recurring_habit','statement':'Bea usually speaks with a lisp.'},
        {**observation,'id':'quoted','basis':'inference','statement':'Another character says she never speaks above a whisper.'},
    ])
    projection,scene = cast_actor.project(role,biography)
    positive = acoustic_reply() | {'pitch':'high','texture':'bright ringing edge','gesture':'lift important stresses'}
    model = Model([positive | {'gesture':'A sudden breathy gasp at the end of every sentence.'},positive])
    profile,_ = cast_actor.request(model,projection,accent=cast_actor.editorial_pronunciation())
    assert len(model.calls)==2
    assert [row['claim'] for row in model.calls[-1]['observed_vocal_range']]==['excited','gasp']
    assert {row['claim'] for row in scene}=={'excited','gasp','quoted'}
    style = cast_actor.compile_direction(profile)
    assert 'high pitch' in style and 'Let selected stressed words lift' in style
    assert 'lisp' in style and 'gasp' not in style and 'whisper' not in style
    assert cast_actor.documented_habits({**projection,'edition_direction':'Use no lisp for this edition.'})==[]


def test_explicit_age_high_pitch_and_rough_voice_remain_independent():
    role = {'id':'command','label':'Orc commander'}
    base = {'scope':'identity','facet':'embodiment','basis':'narrator_assertion','stance':'asserted'}
    biography = {'sections':[],'claims':[
        {**base,'id':'embodiment','statement':'The orc commander is an older man with a high voice and heavy, rough resonance.'},
        {**base,'id':'neighbor','statement':'His father has a low voice.'},
        {**base,'id':'disguise','scope':'temporary_state','observed_at':[],
         'statement':'The orc commander speaks in a low voice while disguised.'},
    ]}
    projection,_ = cast_actor.project(role,biography)
    expected = {'age':'older','pitch':'high','texture':'dense rough edge'}
    assert {field:item['value'] for field,item in cast_actor.fixed_properties(projection).items()}==expected
    valid = acoustic_reply() | expected
    model = Model([valid | {'age':'adult'},valid])
    profile,_ = cast_actor.request(model,projection,accent=cast_actor.editorial_pronunciation())
    assert len(model.calls)==2 and model.calls[-1]['explicit_voice_properties']==expected
    assert 'Older' in cast_actor.compile_direction(profile)
    assert 'controlled rough edge' in cast_actor.compile_direction(profile)
    tailored,_ = cast_actor.project({**role,'brief':'Use a low voice for this edition.'},biography)
    assert cast_actor.fixed_properties(tailored)=={
        'pitch':{'value':'low','sources':['edition']},
        'age':{'value':'older','sources':['embodiment']},
        'texture':{'value':'dense rough edge','sources':['embodiment']},
    }


def test_casting_biography_keeps_exact_verified_cards_and_reviews_new_interpretation():
    from audiobook import cast_persona

    role,biography = character()
    description = biography['claims'][0]
    noted = {**description,'id':'rumor','stance':'claimed','basis':'third_party_report',
             'statement':'Everyone feared Bea.'}
    claims = {row['id']:row for row in (description,noted)}
    as_written = {'topic':'identity_and_formation','text':description['statement'],'claims':['origin']}
    rumor = {'topic':'relationships','text':noted['statement'],'claims':['rumor']}
    extrapolated = {**as_written,'text':'Bea has a strong Polish accent and cannot speak English fluently.'}
    model = Model([{'s2':'unsettled','s3':'unsettled'}])
    sections = [as_written,rumor,extrapolated]
    verdicts,observation = cast_persona.verify(lambda:model,sections,claims)
    assert verdicts==['supported','unsettled','unsettled']
    assert observation['exact_claim_restatements']==[0]
    assert set(model.calls[0]['state'])=={'s2','s3'}
    biography['sections'] = [section for section,verdict in zip(sections,verdicts,strict=True)
                             if verdict=='supported']
    projection,_ = cast_actor.project(role,biography)
    assert projection['identity']==[description['statement']]
    assert not projection['portrayal']


def test_biography_distinguishes_a_child_from_the_adults_she_encounters():
    from audiobook import cast_age, cast_persona

    age = {'id':'age','statement':'Bea stated she was nine years old.','scope':'identity',
           'basis':'self_report','stance':'asserted','facet':'social_formation','support':[]}
    victory = {**age,'id':'victory','basis':'narrator_assertion',
               'statement':'Bea was still a child, but she could defeat grown adults.'}
    future = {**victory,'id':'future','scope':'narrative_phase',
              'statement':'As an adult, Bea remained fearless.'}
    section = {'topic':'identity_and_formation','text':'Bea’s fearlessness persists into adulthood.',
               'claims':['age','victory']}
    claims = {card['id']:card for card in (age,victory)}

    def no_model():
        pytest.fail('An absent adult phase must be withheld without a second model opinion.')

    verdicts,review = cast_persona.verify(no_model,[section],claims,character='Bea')
    assert verdicts==['unsettled'] and review=={'unwitnessed_adulthood':[0]}
    assert not cast_age.biography_projects_adulthood(victory['statement'],'Bea',[age,victory])
    assert not cast_age.biography_projects_adulthood(section['text'],'Bea',[age,future])

    saved = {'sections':[section],'verdicts':['supported'],'character':'Bea','claims':list(claims)}
    accepted = {'bea':{'claims':claims,'evidence':{},'unresolved':[],'review':{}}}
    ledger = {'persona_revision':10,'personas':{'bea':{'example':saved}}}
    biography = dict(cast_persona.biographies(accepted,ledger))['bea']
    assert not biography['sections']
    assert {row['id'] for row in biography['claims']}==claims.keys()


def test_biography_selects_verified_card_text_without_asking_the_model_to_rewrite_it():
    from audiobook import cast_persona

    role,biography = character()
    origin = biography['claims'][0]
    reply = {'sections':[{'topic':'identity_and_formation','text':'','claims':['c1']}]}
    model = Model([reply,{'sections':[]}])
    arguments = ({role['id']:role['label']},role['id'],{'origin':origin})
    rows,_ = cast_persona.write(model,*arguments)
    assert rows==[{'topic':'identity_and_formation','text':origin['statement'],'claims':['origin']}]
    assert cast_persona.verify(lambda:pytest.fail('Exact claim needed no new model call'),rows,
                               arguments[-1])==(['supported'],{'exact_claim_restatements':[0]})
    assert cast_persona.write(model,*arguments)[0]==[]


def test_ordinary_anatomy_needs_a_portrayal_relevance_check_even_when_copied_exactly():
    from audiobook import cast_persona

    _, biography = character()
    ordinary = {**biography['claims'][0], 'id': 'arms', 'facet': 'embodiment',
                'statement': 'Bea has arms.'}
    section = {'topic': 'identity_and_formation', 'text': ordinary['statement'], 'claims': ['arms']}
    model = Model([{'s1': 'unsettled'}])
    verdicts, _ = cast_persona.verify(lambda: model, [section], {'arms': ordinary})
    assert verdicts == ['unsettled']
    assert model.calls[0]['state']['s1']['topic'] == 'identity_and_formation'
    assert 'relevant' in model.calls[0]['questions']['s1']['question']


def test_portrait_review_includes_uncited_motives_from_the_same_character():
    from audiobook import cast_persona

    base = {'basis': 'narrator_assertion', 'stance': 'asserted', 'scope': 'event'}
    claims = {
        'model': {**base, 'facet': 'relationships', 'statement': 'Iona admires her instructor.'},
        'goal': {**base, 'facet': 'wants_and_costs', 'statement': 'Iona trains so she can sail alone.'},
        'noise': {**base, 'facet': 'embodiment', 'statement': 'Iona wears a shirt.'},
    }
    section = {'topic': 'archetype', 'text': 'Iona gives up independence to please her teacher.',
               'claims': ['model']}
    model = Model([{'s1': 'unsettled'}])
    verdicts, _ = cast_persona.verify(lambda: model, [section], claims)
    assert verdicts == ['unsettled']
    evidence = model.calls[0]['state']['other_character_evidence']
    assert [card['statement'] for card in evidence] == [claims['goal']['statement']]


@pytest.mark.parametrize(('text','other_site','other_scope','expected'),[
    ("Ria stays eager to race despite her coach's dismay.",('later',2),'event','unsettled'),
    ("Despite her coach's dismay, Ria remains eager to race.",('later',2),'event','unsettled'),
    ("Ria stays eager to race despite her coach's dismay.",('later',1),'event','unsettled'),
    ("Ria stays eager to race despite her coach's dismay.",('opening',1),'event','supported'),
    ("Ria stays eager to race despite her coach's dismay.",('later',2),'recurring_habit','supported'),
    ("Ria stays eager to race. Her coach looks dismayed when she misses a shot.",
     ('later',2),'event','supported'),
])
def test_biography_keeps_opposing_events_with_their_source_scene(text,other_site,other_scope,expected):
    from audiobook import cast_persona

    base = {'basis':'narrator_assertion','stance':'asserted','facet':'relationships'}
    cards = {
        'race':{**base,'id':'race','scope':'event','statement':'Ria is eager to race again.',
                'support':['start','later'],'witnesses':[{'evidence':'start','start':0,'end':10}]},
        'coach':{**base,'id':'coach','scope':other_scope,
                 'statement':'Ria misses a shot and her coach looks dismayed.',
                 'support':['later']},
    }
    evidence = {
        'start':{'id':'start','chapter':'opening','scene':1,'source':{'block':'start','start':0,'text':'Race again.'}},
        'later':{'id':'later','chapter':other_site[0],'scene':other_site[1],
                 'source':{'block':'later','start':0,'text':'The coach is dismayed.'}},
    }
    section = {'topic':'archetype','text':text,'claims':['race','coach']}
    model = Model([{'s1':'supported'}])
    verdict,observation = cast_persona.verify(lambda:model,[section],cards,evidence)
    assert verdict==[expected]
    if expected=='unsettled':
        assert not model.calls
        assert observation=={'unlinked_opposition':[0]}
    results = {'ria':{'claims':cards,'evidence':evidence,'unresolved':[],'review':{}}}
    ledger = {'persona_revision':cast_persona.REVISION,'personas':{'ria':{'study':{
        'claims':list(cards),'sections':[section],'verdicts':['supported']}}}}
    biography = dict(cast_persona.biographies(results,ledger))['ria']
    assert bool(biography['sections']) is (expected=='supported')


@pytest.mark.parametrize(('text','extra','expected'),[
    ('Ria is a feisty five-year-old.',None,'unsettled'),
    ('Ria is 5 years old and already knows what she wants.',None,'unsettled'),
    ('Ria is five years old, according to Kit.',None,'supported'),
    ('Ria corrects Kit when he calls her five.',None,'supported'),
    ('Ria is a feisty five-year-old.',('narrator_assertion','Ria is five years old.'),'supported'),
    ('Ria is five years old.',('self_report','Ria says she is five years old.'),'supported'),
    ('Ria is five years old.',('self_report','Ria says she is around five years old.'),'unsettled'),
    ('Ria is a determined nine-year-old.',('self_report','Ria says she is nine years old.'),'supported'),
])
def test_biography_preserves_attribution_of_a_numeric_age_estimate(text,extra,expected):
    from audiobook import cast_persona

    estimate = {'id':'estimate','statement':'Ria objects when Kit says she’s like five.',
                'basis':'narrator_assertion','stance':'asserted','scope':'event','facet':'speech_behavior',
                'support':['exchange']}
    cards = {'estimate':estimate}
    if extra:
        basis,statement = extra
        cards['age'] = {**estimate,'id':'age','basis':basis,'scope':'identity','facet':'embodiment',
                        'statement':statement,'support':['age_line']}
    evidence = {
        'exchange':{'id':'exchange','chapter':'story','scene':1,'source':{'block':'exchange','start':0,'text':'Kit guessed.'}},
        'age_line':{'id':'age_line','chapter':'story','scene':1,'source':{'block':'age_line','start':0,'text':'Ria answered.'}},
    }
    section = {'topic':'archetype','text':text,'claims':list(cards)}
    model = Model([{'s1':'supported'}])
    verdict,observation = cast_persona.verify(lambda:model,[section],cards,evidence,character='Ria')
    assert verdict==[expected]
    if expected=='unsettled':
        assert not model.calls
        assert observation=={'attributed_age_estimates':[0]}
    results = {'ria':{'claims':cards,'evidence':evidence,'unresolved':[],'review':{}}}
    ledger = {'persona_revision':cast_persona.REVISION,'personas':{'ria':{'study':{
        'character':'Ria','claims':list(cards),'sections':[section],'verdicts':['supported']}}}}
    biography = dict(cast_persona.biographies(results,ledger))['ria']
    assert bool(biography['sections']) is (expected=='supported')


@pytest.mark.parametrize('authority',('explicit_voice','speech_history','cultural_default'))
def test_unnamed_english_teachers_do_not_establish_a_regional_accent(authority):
    role,biography = character()
    source = 'Bea learned English from sailors during two winters at the northern lighthouse.'
    biography['claims'][0]['statement'] = source
    projection,_ = cast_actor.project(role,biography)
    model = Model([
        {'source':'f1','accent':'American'},
        {'authority':authority},
        {'source':'general','accent':'general'},
    ])
    profile,evidence = cast_actor.pronunciation(model,projection)
    assert profile==cast_actor.editorial_pronunciation()
    assert evidence[0]['unsupported_witness']


def test_prevent_an_invented_pronunciation_blend_and_keep_supported_fallback():
    role,biography = character()
    projection,_ = cast_actor.project(role,biography)
    model = Model([
        {'source':'f1','accent':'Polish with a Scottish trace'},
        {'authority':'speech_history'},
        {'source':'f1','accent':'Polish'},
        {'authority':'speech_history'},
    ])
    profile,evidence = cast_actor.pronunciation(model,projection)
    assert profile['accent_authority']=='speech_history' and profile['accent_claims']==['origin']
    assert profile['accent']=='Speak English with Polish influence.'
    assert evidence[0]['unsupported_witness']
    assert evidence[1]['source_witness']=='Bea spoke Polish at home'


@pytest.mark.parametrize('statement,authority',[
    ('Bea learned English from American sailors as an adult for a short trip.','speech_history'),
    ('Bea observed that her brother spoke with a strong American accent.','explicit_voice'),
    ('Bea was born on Friday.','cultural_default'),
    ('Bea said she came from Washington and works in Seattle.','cultural_default'),
    ('Bea runs the American ferry.','cultural_default'),
    ('Bea came from American Samoa to deliver the letter.','speech_history'),
    ('Bea visited American relatives for a short stay.','cultural_default'),
])
def test_reject_accent_evidence_for_a_different_person_or_speech_event(statement,authority):
    role,biography = character()
    biography['claims'][0]['statement'] = statement
    projection,_ = cast_actor.project(role,biography)
    model = Model([
        {'source':'f1','accent':'American'},{'authority':authority},
        {'source':'general','accent':'General'},
    ])
    profile,evidence = cast_actor.pronunciation(model,projection)
    assert profile==cast_actor.editorial_pronunciation()
    assert evidence[0]['unsupported_witness']


def test_late_english_study_retains_a_formative_first_language():
    role,biography = character()
    biography['claims'][0]['statement'] = 'Bea spoke Polish at home before learning English as an adult.'
    projection,_ = cast_actor.project(role,biography)
    profile,evidence = cast_actor.pronunciation(Model([
        {'source':'f1','accent':'Polish'},{'authority':'speech_history'},
    ]),projection)
    assert profile['accent_authority']=='speech_history'
    assert profile['accent_claims']==['origin']
    assert evidence[0]['source_witness']=='Bea spoke Polish at home'


def test_body_casting_preserves_a_high_voice_and_independent_edition_direction():
    role,biography = character()
    role['brief'] = 'Use a natural London English accent.'
    behavior = {'facet':'speech_behavior','scope':'recurring_habit',
                'stance':'asserted','basis':'narrator_assertion'}
    biography['claims'] += [
        {**behavior,'id':'body','facet':'embodiment','scope':'identity','statement':'Bea was an orc.'},
        {**behavior,'id':'habit','statement':'Bea normally speaks in a high voice.'},
    ]
    projection,_ = cast_actor.project(role,biography)
    model = Model([
        {'source':'edition','accent':'London'},{'authority':'edition_direction'},
        {**acoustic_reply(),'pitch':'high','resonance':'chest-centered','texture':'dense rough edge'},
    ])
    profile,_ = cast_actor.request(model,projection)
    direction = cast_actor.compile_direction(profile)
    assert projection['body']=={'name':'orc','sources':['body']}
    assert 'high pitch' in direction and 'chest-centered resonance' in direction
    assert 'London English' in direction and 'dense vocal weight' in direction
    assert model.calls[-1]['explicit_voice_properties']['pitch']=='high'
    ledger = {'revision':cast_actor.REVISION,'profiles':{role['id']:{
        'input_sha256':key(projection),'design':profile,
    }}}
    assert cast_actor.inspect(role,biography,ledger)['reference_guidance']==3


def test_explicit_texture_overrides_its_body_default_and_effectively_keeps_other_axes():
    role,biography = character()
    role['brief'] = 'Give Bea an airy voice.'
    biography['claims'] += [{
        'facet':'embodiment','scope':'identity','stance':'asserted','basis':'narrator_assertion',
        'id':'body','statement':'Bea was an orc.',
    }]
    projection,_ = cast_actor.project(role,biography)
    fixed = cast_actor.fixed_properties(projection)
    assert fixed['texture']=={'value':'airy resonance','sources':['edition']}
    assert cast_actor.body_properties(projection,fixed)=={'resonance':'chest-centered'}
    old,_ = cast_actor.project(role,biography,revision=4)
    assert 'body' not in old and cast_actor.fixed_properties(old)=={}


def test_stable_body_conflict_and_a_known_actor_from_a_neighbor():
    role,biography = character()
    body = {'facet':'embodiment','scope':'identity','stance':'asserted','basis':'narrator_assertion'}
    biography['claims'] += [
        {**body,'id':'neighbor','statement':'Bea worked with an orc named Oren.'},
        {**body,'id':'costume','statement':'Bea was a siren in the play.'},
        {**body,'id':'past','statement':'Bea was an orc until she transformed.'},
    ]
    assert 'body' not in cast_actor.project(role,biography)[0]
    biography['claims'] += [
        {**body,'id':'form1','statement':'Bea was an orc.'},
        {**body,'id':'form2','statement':'Bea was a siren.'},
    ]
    assert 'body' not in cast_actor.project(role,biography)[0]
    biography['claims'][-1]['scope'] = 'narrative_phase'
    biography['claims'][-1]['observed_at'] = []
    projection,changes = cast_actor.project(role,biography)
    assert projection['body']=={'name':'orc','sources':['form1']}
    assert changes[0]['claim']=='form2'


@pytest.mark.parametrize('body',['sand-fairy','sand fairy','sand\u2011fairy'])
def test_sand_fairy_profile_keeps_voice_identity_and_qualified_phrasing(body):
    from audiobook.planner import CAST_SOURCE_VOICE_FIT, RULES

    role = {'id':'sand-spirit','label':'Sira'}
    evidence = {'scope':'identity','stance':'asserted','basis':'narrator_assertion'}
    biography = {'sections':[],'claims':[
        {**evidence,'id':'body','facet':'embodiment','statement':f'Sira is an ancient {body}.'},
        {**evidence,'id':'spoken','facet':'speech_behavior','statement':'Sira has a high voice.'},
    ]}
    fit = CAST_SOURCE_VOICE_FIT[RULES]
    design = {**acoustic_reply(),'pitch':'high','texture':'weathered grain','gesture':'compact turns'}
    model = Model([design])
    analysis = SimpleNamespace(roles={role['id']:role}, source_voice_fit=fit,
                               source_presentations={},discovery={'dialogue_turns':[]})
    ledger = {'revision':cast_actor.REVISION,'profiles':{}}
    cast_actor.complete(lambda:model,[(role['id'],biography)],analysis,ledger,lambda _:None)
    result = cast_actor.inspect(role,biography,ledger,source_voice_fit=fit)
    assert result['embodiment']=={'name':'sand-fairy','sources':['body'],
                                  'portrayal_properties':{'texture':'weathered grain','gesture':'compact turns'}}
    assert result['profile']['pitch']=='high'
    assert 'weathered grain' in result['reference_direction'] and 'short groups' in result['reference_direction']
    old,_ = cast_actor.project(role,biography,source_voice_fit=CAST_SOURCE_VOICE_FIT['faithful-124'])
    assert 'body' not in old
    biography['claims'][0].update(scope='event',observed_at=[])
    scoped,events = cast_actor.project(role,biography,source_voice_fit=fit)
    assert 'body' not in scoped and events[0]['claim']=='body'


def test_sand_fairy_in_named_narration_uses_the_current_rules_only():
    from audiobook.core import Block, Document
    from audiobook.planner import plan

    text = ['Sira was an ancient sand fairy.', '“Come back tomorrow,” said Sira.']
    doc = Document('The pit','text','edition',[Block(str(i),line,{}) for i,line in enumerate(text)])
    previous = plan(doc,{'full_cast':True},rule_revision='faithful-124')
    current = plan(doc,{'full_cast':True})
    before,after = [row['full_cast'] for row in (previous,current)]
    assert before['quotation_fragments']==after['quotation_fragments']
    assert [(row['text'],row['sources']) for row in previous['utterances']]==[
        (row['text'],row['sources']) for row in current['utterances']]
    role, = [row['id'] for row in after['roles'] if row['label']=='Sira']
    assert 'actor_proposal' not in before['dossiers'][role]
    result = after['dossiers'][role]['actor_proposal']
    assert result['profile']=={'texture':'weathered grain','gesture':'compact turns'}
    assert result['embodiment']['name']=='sand-fairy'
    witness, = result['source_evidence'].values()
    assert witness['text']=='Sira was an ancient sand fairy'


@pytest.mark.parametrize('statement,brief,expected',[
    ('Bea spoke Polish at home before learning English.','','speech_history'),
    ('Bea learned Polish from their grandmother before learning English.','Use clear articulation.','speech_history'),
    ('Bea heard that her sister spoke Polish before learning English.','','editorial'),
    ('Bea used American Sign Language before learning English.','','editorial'),
    ('Bea spoke Polish at home before learning English.','Use a London English accent.','editorial'),
])
def test_general_choice_keeps_literal_formative_language_on_its_own_axis(statement,brief,expected):
    role,biography = character()
    role['brief'] = brief
    biography['claims'][0]['statement'] = statement
    projection,_ = cast_actor.project(role,biography)
    profile,history = cast_actor.pronunciation(Model([{'source':'general','accent':'General'}]),projection)
    assert profile['accent_authority']==expected
    if expected=='speech_history':
        assert 'Polish' in profile['accent']
        assert profile['accent_claims']==['origin']
        assert history[-1]['source_resolution']=='formative_language'


def test_a_supported_character_concept_reaches_casting_with_a_small_context():
    from audiobook import cast_persona

    base = {'basis':'narrator_assertion','stance':'asserted','scope':'event','observed_at':[]}
    claims = {
        'declines':{**base,'id':'declines','facet':'wants_and_costs','support':['council'],
                    'statement':'Iona refuses the captaincy because she values her independence.'},
        'protects':{**base,'id':'protects','facet':'relationships','support':['flood'],
                    'statement':'Iona takes command when her students are trapped across the river.'},
        'routine':{**base,'id':'routine','facet':'speech_behavior','support':['council'],
                   'statement':'Iona coughs once during the meeting.'},
    }
    evidence = {'council':{'chapter':'first','scene':1},'flood':{'chapter':'third','scene':9}}
    concept = 'Iona is a reluctant guardian who prizes independence and takes command when her students need her.'
    model = Model([{'sections':[
        {'topic':'identity_and_formation','text':'','claims':['c3']},
        {'topic':'speech_behavior','text':'','claims':['c3']},
        {'topic':'archetype','text':'Iona is a gruff veteran.','claims':['c1']},
        {'topic':'archetype','text':concept,'claims':['c1','c2']},
    ]}])
    sections,_ = cast_persona.write(model,{'iona':'Iona'},'iona',claims,evidence)
    assert sections == [{'topic':'archetype','text':concept,'claims':['declines','protects']}]
    verdicts,_ = cast_persona.verify(lambda:Model([{'s1':'supported'}]),sections,claims)
    assert verdicts == ['supported']
    biography = {'claims':list(claims.values()),'sections':sections,'persona_revision':cast_persona.REVISION}
    projection,_ = cast_actor.project({'id':'iona','label':'Iona'},biography)
    assert not projection['durable_facts']
    assert projection['portrayal']==sections
    actor = Model([acoustic_reply()])
    cast_actor.request(actor,projection,compact=True)
    assert actor.calls[0]['portrayal']==[{'topic':'archetype','text':concept}]


def test_a_cited_concept_needs_independent_scenes_or_a_durable_claim():
    from audiobook import cast_persona

    first={'facet':'relationships','scope':'event','support':['first'],
           'basis':'narrator_assertion','stance':'asserted'}
    second={'facet':'public_mask','scope':'event','support':['second']}
    with_one_scene = dict.fromkeys(('first','second'),{'chapter':'bridge','scene':5})
    assert not cast_persona.relevant_topic('archetype',[first,second],with_one_scene)
    assert cast_persona.relevant_topic('archetype',[{**first,'scope':'recurring_habit'}],with_one_scene)
    assert not cast_persona.relevant_topic('archetype',[{**first,'scope':'recurring_habit',
                                                        'basis':'third_party_report'}],with_one_scene)
    separate_scenes = {**with_one_scene,'second':{'chapter':'field','scene':8}}
    formation = {**first,'facet':'social_formation','scope':'identity'}
    assert not cast_persona.relevant_topic('archetype',[formation],separate_scenes)
    assert cast_persona.relevant_topic('archetype',[formation,second],separate_scenes)


def test_an_unselected_passage_does_not_make_an_event_a_recurring_character_trait():
    from audiobook import cast_persona

    first = {'id':'dock','chapter':'first','scene':2,'source':{'block':'dock','start':0,'text':'She snapped.'}}
    later = {'id':'yard','chapter':'later','scene':4,'source':{'block':'yard','start':0,'text':'She waited.'}}
    evidence = {row['id']:row for row in (first,later)}
    claim = {'id':'claim','facet':'speech_behavior','scope':'event',
             'basis':'narrator_assertion','stance':'asserted','statement':'She snapped at the porter.',
             'support':['dock','yard'],'witnesses':[{'evidence':'dock','start':0,'end':12}]}
    archetype = {'topic':'archetype','text':'She is habitually impatient.','claims':['c1']}
    model = Model([{'sections':[archetype]}])
    assert cast_persona.write(model,{'role':'Mara'},'role',{'claim':claim},evidence)[0]==[]
    assert model.calls[0]['accepted_claims']['c1']['scenes']==[{'chapter':'first','scene':2}]
    results = {'role':{'claims':{'claim':claim},'evidence':evidence,'unresolved':[],'review':{}}}
    ledger = {'personas':{},'persona_revision':cast_persona.REVISION}
    biography = dict(cast_persona.biographies(results,ledger))['role']
    fact, = biography['claims']
    assert fact['observed_at']==[{'chapter':'first','scene':2,'evidence':'dock'}]
    assert fact['support']==['dock','yard']


def test_a_reported_speech_pattern_can_shape_casting_after_character_review():
    from audiobook import cast_persona

    statement = 'Bea habitually answers praise with a joke.'
    claim = {'id':'habit','facet':'speech_behavior','scope':'recurring_habit','basis':'narrator_assertion',
             'stance':'asserted','support':['first'],'statement':statement,'observed_at':[]}
    section = {'topic':'archetype','text':statement,'claims':['habit']}
    reviewer = Model([{'s1':'supported'}])
    assert cast_persona.verify(lambda:reviewer,[section],{'habit':claim})[0]==['supported']
    assert 'distinctive disposition' in reviewer.calls[0]['questions']['s1']['question']
    role = {'id':'bea','label':'Bea'}
    biography = {'claims':[claim],'sections':[section]}
    old,_ = cast_actor.project(role,{**biography,'persona_revision':5})
    new,_ = cast_actor.project(role,{**biography,'persona_revision':cast_persona.REVISION})
    assert old['portrayal']==[]
    assert new['portrayal']==[section]


@pytest.mark.parametrize('compact',[False,True])
def test_a_witnessed_relationship_reaches_the_actor_when_the_summary_abstains(compact):
    from audiobook.planner import CAST_SOURCE_VOICE_FIT

    role,biography = character()
    relationship = {
        'id':'trust','role':'bea','related_role':'eli','facet':'relationships','scope':'recurring_habit',
        'basis':'narrator_assertion','stance':'asserted',
        'statement':'Bea trusted Eli because he listened when she doubted him.',
        'witnesses':[{'block':'workshop','start':0,'end':15,'text':'Bea rang twice.'},
                     {'block':'workshop','start':15,'end':73,
                      'text':'She trusted Eli because he listened when she doubted him.'}],
    }
    briefly_angry = {**relationship,'id':'angry','facet':'speech_behavior','scope':'temporary_state',
                     'observed_at':[],
                     'witnesses':[{'block':'stairs','start':0,'end':13,'text':'Bea was angry.'}]}
    other = {**relationship,'id':'sister','related_role':'inez','statement':'Bea trusts her sister.',
             'witnesses':[{'block':'garden','start':0,'end':21,'text':'Bea trusts her sister.'}]}
    biography['claims'] += [
        {**relationship,'id':'foreign','role':'eli','facet':'public_mask'},
        {**relationship,'id':'reported','basis':'third_party_report','facet':'public_mask'},
        {**relationship,'id':'uncertain','stance':'hypothetical','facet':'public_mask'},
        {**relationship,'id':'missing','witnesses':[],'facet':'public_mask'},
        {**relationship,'id':'incident','scope':'event','facet':'public_mask'},
        {**relationship,'id':'overlap','facet':'public_mask','witnesses':briefly_angry['witnesses']},
        briefly_angry,
        other,
        {**other,'id':'duplicate','statement':'Bea  trusts her sister.'},
        relationship,
        {**other,'id':'neighbor','statement':'Bea relies on a neighbor.'},
    ]
    old,_ = cast_actor.project(role,biography,source_voice_fit=CAST_SOURCE_VOICE_FIT['faithful-307'])
    fit = CAST_SOURCE_VOICE_FIT['faithful-308']
    projection,_ = cast_actor.project(role,biography,source_voice_fit=fit)
    assert old['portrayal']==projection['portrayal']==[]
    trace = [{'claim':row['id'],**{name:row[name] for name in ('statement','facet','scope')}}
             for row in (other,relationship)]
    observed = [{name:value for name,value in card.items() if name!='claim'} for card in trace]
    assert projection=={**old,'portrayal_observations':trace}
    book_accent = cast_actor.editorial_pronunciation()
    model = Model([acoustic_reply()])
    profile,_ = cast_actor.request(model,projection,compact=compact,accent=book_accent)
    assert model.calls[0]['portrayal_observations']==observed
    assert all(profile[name]==value for name,value in book_accent.items())
    ledger = {'revision':cast_actor.REVISION,'profiles':{
        role['id']:{'input_sha256':key(projection),'design':profile}}}
    proposal = cast_actor.inspect(role,biography,ledger,source_voice_fit=fit)
    assert proposal['portrayal_observations']==trace
    assert relationship['statement'] not in proposal['reference_direction']

    earlier = {'input_sha256':key(old),'design':profile,'pronunciation':book_accent,
               'pronunciation_observation':{'previous':True}}
    ledger['profiles'][role['id']] = earlier
    model = Model([acoustic_reply()])
    analysis = SimpleNamespace(roles={role['id']:role},source_voice_fit=fit,source_presentations={},
                               discovery={'dialogue_turns':[]})
    cast_actor.complete(lambda:model,[(role['id'],biography)],analysis,ledger,lambda _:None)
    assert model.calls[0]['portrayal_observations']==observed
    assert ledger['profiles'][role['id']]['pronunciation_observation']==earlier['pronunciation_observation']

    biography['sections'] = [{'topic':'relationships','text':relationship['statement'],'claims':['trust']}]
    verified,_ = cast_actor.project(role,biography,source_voice_fit=fit)
    assert verified['portrayal']==biography['sections']
    assert 'portrayal_observations' not in verified
