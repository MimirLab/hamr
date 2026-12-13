import json
from types import SimpleNamespace

import pytest

from audiobook import cast_actor, cast_persona, cast_voice_evidence
from audiobook.core import Block, Document, digest, key
from audiobook.full_cast import Analysis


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


class Model:
    def __init__(self, replies):
        self.replies = iter(replies)
        self.calls = []

    def decide(self,messages,schema,limit):
        self.calls.append(json.loads(messages[1]['content']))
        reply = next(self.replies)
        assert reply.keys()==schema['properties'].keys()
        return reply,{'preflight_tokens':100}


def test_refresh_uses_the_current_projection_for_a_stale_design_in_a_legacy_ledger():
    roles = {role:{'id':role,'label':role.title()} for role in ('mira','jon')}
    biographies = {role:{'sections':[],'claims':[{
        'id':role+'-voice','statement':role.title()+' has a low voice.',
        'scope':'identity','facet':'speech_behavior','basis':'narrator_assertion','stance':'asserted',
    }]} for role in roles}
    legacy_revision = 8
    stable_input,_ = cast_actor.project(roles['jon'],biographies['jon'],revision=legacy_revision)
    prior,_ = cast_actor.request(Model([acoustic_reply()]),stable_input,
                                 accent=cast_actor.editorial_pronunciation())
    stable = {'input_sha256':key(stable_input),'design':prior}
    stable_sha = key(stable)
    ledger = {'revision':legacy_revision,'profiles':{'mira':{'input_sha256':'stale','design':prior},'jon':stable}}
    graph = SimpleNamespace(roles=roles,source_presentations={},discovery={'dialogue_turns':[]})
    model = Model([acoustic_reply()])
    cast_actor.complete(lambda:model,biographies.items(),graph,ledger,lambda _:None)
    assert len(model.calls)==1 and ledger['revision']==legacy_revision
    assert key(ledger['profiles']['jon'])==stable_sha
    assert ledger['profiles']['mira']['projection_revision']==cast_actor.REVISION
    for role in roles:
        assert cast_actor.inspect(roles[role],biographies[role],ledger)['status']=='proposed'
    cast_actor.complete(lambda:pytest.fail('A bound design was refreshed'),biographies.items(),
                        graph,ledger,lambda _:None)


def test_printed_pronunciation_survives_an_empty_biography():
    role = {'id':'ivy','label':'Ivy'}
    text = '"So," said Ivy. "Are you ready?" She spoke with a faint Spanish accent.'
    name = text.index('Ivy')
    question = text.index('"Are')
    close = text.index('"',question+1)+1
    pronoun = text.index('She')
    fragments = [
        {'speaker':'ivy','kind':'dialogue','basis':'explicit_reporting_clause',
         'mention':{'block':'intro','start':name,'end':name+3},'parts':[{'block':'intro','start':0,'end':5}]},
        {'speaker':'ivy','kind':'dialogue','basis':'verified_cast_report',
         'mention':{'block':'intro','start':pronoun,'end':pronoun+3},
         'parts':[{'block':'intro','start':question,'end':close}]},
    ]
    analysis = SimpleNamespace(roles={'ivy':role},blocks={'intro':SimpleNamespace(id='intro',source=text,locator={})},
                               discovery={'quotation_fragments':fragments})
    witnesses = cast_voice_evidence.pronunciation(analysis)['ivy']
    biography = {'claims':[],'sections':[]}
    projection,_ = cast_actor.project(role,biography,pronunciation_witnesses=witnesses)
    accent,history = cast_actor.pronunciation(None,projection)
    profile = cast_actor.validate({**acoustic_reply(), **accent, 'habits':[]},projection)
    assert accent['accent_authority']=='explicit_voice'
    assert 'faint Spanish accent' in cast_actor.compile_direction(profile)
    assert history[0]['source_witness']['text'].strip()=='She spoke with a faint Spanish accent'
    legacy,_ = cast_actor.project(role,biography,revision=6,pronunciation_witnesses=witnesses)
    assert 'printed_pronunciation' not in legacy


def test_origin_witness_ignores_conditional_self_description():
    role = {'id':'ivy','label':'Ivy'}
    text = '"If I am from Seattle, explain this. I grew up in Idaho."'
    analysis = SimpleNamespace(roles={'ivy':role},blocks={'intro':SimpleNamespace(id='intro',source=text,locator={})},
                               discovery={'quotation_fragments':[
                                   {'speaker':'ivy','kind':'dialogue',
                                    'parts':[{'block':'intro','start':0,'end':len(text)}]}]})
    witness, = cast_voice_evidence.pronunciation(analysis)['ivy']
    assert witness['source']['text']=='I grew up in Idaho'
    assert 'Inland Northwest' in witness['direction']


@pytest.mark.parametrize(('quote','reply','departure','recall','expected'),[
    ('The defeat our Nigerian friend wrought upon me taught me a lesson.', '“All right,” said Mira.',
     '“Take care,” said Jonah. He waved and left.', 'Oh. Right. This was the guy who Kelechi beat up.', True),
    ('If our Nigerian friend beat me, I would leave.', '',
     '“Take care,” said Jonah. He waved and left.', 'This was the guy who Kelechi beat up.', False),
    ('Our Nigerian friend beat me.', '',
     '“Take care,” said Mira. She waved and left.', 'This was the guy who Kelechi beat up.', False),
    ('The defeat our Nigerian friend wrought upon me taught me a lesson.', '',
     '“Take care,” said Jonah. He waved and left.', 'This was the guy who Jonah beat up.', False),
    ('The defeat our Nigerian friend wrought upon me taught me a lesson.', '',
     '“Take care,” said Jonah. He waved and left.', 'This was the guy who Kelechi rescued.', False),
])
def test_recalled_opponent_origin_requires_the_same_reporter_and_witnessed_event(
        quote,reply,departure,recall,expected):
    from audiobook.dialogue_identity import for_rules
    from audiobook.planner import RULES

    doc = Document('The match','text','recalled-opponent-origin',[
        Block('rival','“Ready for the tournament?” said Kelechi.',{}),
        Block('speaker','“I learned something,” said Jonah.',{}),
        Block('report',f'He spread his hands. “{quote}”',{}),
        *([Block('reply',reply,{})] if reply else []),
        Block('departure',departure,{}),
        Block('pause','Wait.',{}),
        Block('recognition',recall,{}),
    ])
    roles = {'roles':{'fighter':{'label':'Kelechi'},'visitor':{'label':'Jonah'},'guest':{'label':'Mira'}}}
    analysis = Analysis(doc,roles,identity_revision=for_rules(RULES))
    evaluated = analysis.reviewed_source_pronunciation
    if not expected:
        assert not evaluated
        return
    witness, = evaluated['fighter']
    assert set(evaluated)=={'fighter'}
    exact = 'our Nigerian friend wrought upon me'
    start = f'He spread his hands. “{quote}”'.index(exact)
    assert witness['source']=={'block':'report','start':start,'end':start+len(exact),'text':exact}
    assert [row['block'] for row in witness['support']]==['speaker','departure','recognition']
    assert witness['basis']=='third_party_report'
    legacy = Analysis(doc,roles,identity_revision=for_rules('faithful-538'))
    assert not legacy.reviewed_source_pronunciation
    role = analysis.roles['fighter']
    biography = {'claims':[],'sections':[]}
    projection,_ = cast_actor.project(role,biography,pronunciation_witnesses=[witness])
    profile,observation = cast_actor.pronunciation(None,projection)
    assert profile=={'accent':'Use light Nigerian English pronunciation.','accent_authority':'cultural_default',
                     'accent_claims':[witness['id']]}
    assert observation[0]['source_witness']==witness['source']
    voice = cast_actor.validate({**acoustic_reply(),**profile,'habits':[]},projection)
    direction = cast_actor.compile_direction(voice)
    routed = cast_actor.reference_direction(voice,None,direction)
    assert routed['voice_routes']=={'pronunciation':'nigerian-english'}
    assert routed['reference_direction']==direction
    ledger = {'revision':cast_actor.REVISION,'profiles':{role['id']:{
        'input_sha256':key(projection),'design':voice,'pronunciation_observation':observation}}}
    proposal = cast_actor.inspect(role,biography,ledger,pronunciation_witnesses=[witness])
    assert proposal['pronunciation_evidence']['support']==witness['support']


def test_pronunciation_reads_the_description_after_an_exact_reporting_tag():
    role = {'id':'presenter','label':'the presenter'}
    text = '“Good evening,” said the presenter. He had a slight Spanish accent.'
    fragment = {'speaker':'presenter','kind':'dialogue','basis':'explicit_reporting_clause',
                'mention':{'block':'intro','start':text.index('the presenter'),'end':text.index('.')},
                'parts':[{'block':'intro','start':0,'end':text.index(' said')}]}
    report = SimpleNamespace(roles={'presenter':role},
        blocks={'intro':SimpleNamespace(id='intro',source=text,locator={})},
        discovery={'quotation_fragments':[fragment]})
    witness, = cast_voice_evidence.pronunciation(report)['presenter']
    assert witness['direction']=='Speak English with a slight Spanish accent.'
    assert witness['source']['text']=='He had a slight Spanish accent'


def test_pronunciation_follows_an_identity_established_by_an_attached_caption():
    from audiobook.dialogue_identity import for_rules
    from audiobook.planner import RULES

    doc = Document('The broadcast','text','screen-identity-pronunciation',[
        Block('broadcast','“Here is our update!” said a silver-haired reporter. She had a slight Portuguese accent. '
              'The name ‘Ines Duarte’ appeared on screen.',{}),
        Block('studio','“Back to the studio,” said Reporter Ines Duarte.',{}),
    ])
    old = Analysis(doc,{},identity_revision=for_rules('faithful-332'))
    current = Analysis(doc,{},identity_revision=for_rules(RULES))
    opening = current.discovery['quotation_fragments'][0]
    assert opening['speaker']==old.discovery['quotation_fragments'][0]['speaker']
    actor = opening['speaker']
    assert current.roles[actor]['label']=='Reporter Ines Duarte'
    assert opening['attribution_witness']['identity']=='screen_caption'
    assert actor not in old.reviewed_source_pronunciation
    witness, = current.source_pronunciation[actor]
    assert current.reviewed_source_pronunciation=={actor:[witness]}
    assert witness['direction']=='Speak English with a slight Portuguese accent.'
    assert witness['source']['text']=='She had a slight Portuguese accent'


@pytest.mark.parametrize(('gap','attached'),[
    ('said Javier,',True),
    ('said Javier.',False),
    ('said Javier. Then Mira spoke.',False),
])
def test_pronunciation_after_an_interrupted_quote_uses_the_attached_named_report(gap,attached):
    from audiobook.dialogue_identity import for_rules
    from audiobook.planner import RULES

    source = f'"So," {gap} "What is your name? Tell me." He spoke with a faint Spanish accent.'
    doc = Document('Signals','text','split-speech-accent',[Block('first',source,{})])
    roles = {'roles':{'javier':{'label':'Javier'}}}
    current = Analysis(doc,roles,identity_revision=for_rules(RULES))
    previous = Analysis(doc,roles,identity_revision=for_rules('faithful-332'))
    assert 'javier' not in previous.source_pronunciation
    if attached:
        witness, = current.source_pronunciation['javier']
        assert witness['source']['text'].strip()=='He spoke with a faint Spanish accent'
        assert witness['direction']=='Speak English with a faint Spanish accent.'
    else:
        assert 'javier' not in current.source_pronunciation


@pytest.mark.parametrize(('brief','second_accent','authority'),[
    ('',False,'explicit_voice'),
    ('Use Pacific Northwest American English.',False,'edition_direction'),
    ('',True,None),
])
def test_source_only_actor_proposal_preserves_unambiguous_pronunciation(brief,second_accent,authority):
    from audiobook.planner import plan

    blocks = [Block('first','“Can you see it?” said Ivy. She spoke with a faint Spanish accent.',{})]
    if second_accent:
        blocks.append(Block('second','“No luck,” said Ivy. She spoke with a slight Scottish accent.',{}))
    doc = Document('Signals','text','source-only-pronunciation',blocks)
    role = {'label':'Ivy',**({'brief':brief} if brief else {})}
    policy = {'full_cast':{'roles':{'ivy':role}}}
    old = plan(doc,policy,rule_revision='faithful-332')['full_cast']['dossiers']['ivy']['actor_proposal']
    dossier = plan(doc,policy)['full_cast']['dossiers']['ivy']
    assert dossier['actor_proposal']['status']=='needs_refresh'
    new = dossier['source_actor_proposal']
    assert 'accent' not in old['profile']
    assert new['profile'].get('accent_authority')==authority
    if authority=='explicit_voice':
        assert 'faint Spanish accent' in new['reference_direction']
        assert new['pronunciation_evidence']['witness']['text']=='She spoke with a faint Spanish accent'
    elif authority=='edition_direction':
        assert brief in new['reference_direction'] and 'Spanish' not in new['reference_direction']
        assert new['pronunciation_evidence']['edition_clause']==brief
    else:
        assert new==old


def test_pronunciation_follows_an_exact_manual_speaker_into_its_adjacent_description():
    role = {'id':'ivy','label':'Ivy'}
    texts = {'quote':'“You rang?”','accent':'She spoke with a polished British accent.'}
    fragment = {'speaker':None,'kind':'dialogue','basis':None,
                'parts':[{'block':'quote','start':0,'end':len(texts['quote'])}]}
    report = SimpleNamespace(roles={'ivy':role},
        blocks={name:SimpleNamespace(id=name,source=text,locator={}) for name,text in texts.items()},
        discovery={'quotation_fragments':[fragment],'block_scenes':dict.fromkeys(texts,1)},
        manual={'quote':[{'start':0,'end':len(texts['quote']),'speaker':'ivy'}]})
    witness, = cast_voice_evidence.pronunciation(report)['ivy']
    assert witness['source']['block']=='accent'
    report.discovery['block_scenes']['accent'] = 2
    assert cast_voice_evidence.pronunciation(report)=={}


@pytest.mark.parametrize('coverage,speaker,expected',[
    ('full','ivy',True),('partial','ivy',False),('full','narrator',False),
])
def test_reviewed_origin_requires_one_speaker_for_the_entire_statement(coverage,speaker,expected):
    text = '“If I am from Seattle, explain this. I grew up in Idaho,” Ivy said.'
    doc = Document('Origin','text','reviewed-origin',[Block('intro',text,{})])
    end = text.index('”')+1 if coverage=='full' else text.index('Idaho')
    span = {'block':'intro','start':0,'end':end,'speaker':speaker,'reason':'Source review',
            'expected_source_sha256':digest(text[:end].encode())}
    graph = Analysis(doc,{'roles':{'ivy':{'label':'Ivy'}},'spans':[span]})
    assert not graph.source_pronunciation
    witnesses = graph.reviewed_source_pronunciation
    if expected:
        witness, = witnesses['ivy']
        assert witness['source']['text']=='I grew up in Idaho'
    else:
        assert not witnesses


def test_reviewed_origin_reaches_the_actor_request_with_no_biography():
    text = '“I’m from Seattle.”'
    doc = Document('Origin','text','source-only-actor',[Block('intro',text,{})])
    role = {'id':'ivy','label':'Ivy'}
    end = text.index('”')+1
    span = {'block':'intro','start':0,'end':end,'speaker':'ivy','reason':'Source review',
            'expected_source_sha256':digest(text[:end].encode())}
    graph = Analysis(doc,{'roles':{'ivy':{'label':'Ivy'}},'spans':[span]})
    ledger = {'revision':cast_actor.REVISION,'profiles':{}}
    actor = Model([acoustic_reply()])
    cast_actor.complete(lambda:actor,[],graph,ledger,lambda _:None)
    pronunciation = cast_actor.source_pronunciation(graph,ledger)
    biography, = cast_actor.voice_biographies(graph,{},pronunciation=pronunciation).values()
    proposal = cast_actor.inspect(role,biography,ledger,pronunciation_witnesses=pronunciation['ivy'])
    assert proposal['profile']['accent_authority']=='cultural_default'
    assert cast_voice_evidence.NORTHWEST in proposal['reference_direction']
    assert proposal['pronunciation_evidence']['witness']['text']=='I’m from Seattle'
    assert len(actor.calls)==1
    assert not cast_actor.source_pronunciation(graph,{})


@pytest.mark.parametrize('whole_turn',[True,False])
def test_reviewed_speaker_owns_the_accent_in_the_turns_exact_reporting_tag(whole_turn):
    text = '“We are live!” said the reporter. He had a slight Spanish accent.'
    doc = Document('News','text','named-reporter',[Block('news',text,{})])
    end = text.index('”') + 1 if whole_turn else text.index('live')
    span = {'block':'news','start':0,'end':end,'speaker':'teo','reason':'The caption names Teo',
            'expected_source_sha256':digest(text[:end].encode())}
    graph = Analysis(doc,{'roles':{'teo':{'label':'Teo'}},'spans':[span]})
    assert 'teo' not in graph.source_pronunciation
    witnesses = graph.reviewed_source_pronunciation
    if whole_turn:
        assert set(witnesses)=={'teo'}
        witness, = witnesses['teo']
        assert witness['source']['text'].strip()=='He had a slight Spanish accent'
        assert witness['direction']=='Speak English with a slight Spanish accent.'
    else:
        assert not witnesses


@pytest.mark.parametrize(('place','route'),[
    ('Boston','boston'),('Galway','galway'),('Edinburgh','edinburgh'),('Hyderabad','hyderabad'),
    ('India','indian-english'),('Mexico','mexican-english'),
    ('Washington D.C.',None),('Washington Heights',None),
])
def test_unabridged_origin_uses_an_existing_regional_voice_route(place,route):
    role,biography = character()
    text = f'"I grew up in {place}."'
    analysis = SimpleNamespace(roles={'bea':role},blocks={'intro':SimpleNamespace(id='intro',source=text,locator={})},
                               discovery={'quotation_fragments':[
                                   {'speaker':'bea','kind':'dialogue',
                                    'parts':[{'block':'intro','start':0,'end':len(text)}]}]})
    witnesses = cast_voice_evidence.pronunciation(analysis).get('bea',[])
    if not route:
        assert witnesses==[]
        return
    projection,_ = cast_actor.project(role,{'claims':[],'sections':[]},pronunciation_witnesses=witnesses)
    accent,_ = cast_actor.pronunciation(None,projection)
    assert cast_actor.pronunciation_route(accent['accent'])==route
    projection,_ = cast_actor.project(role,biography,pronunciation_witnesses=witnesses)
    accent,_ = cast_actor.pronunciation(Model([{'source':'general','accent':'General'}]),projection)
    assert accent['accent_authority']=='speech_history'
    assert 'Polish' in accent['accent']


@pytest.mark.parametrize(('brief','route','audible_cue'),[
    ('Use natural General American English.','general-american','door, car, and first'),
    ('Use Indian English.','indian-english','tongue-tip curl'),
    ('Use Mexican Spanish-influenced English.','mexican-english','single tap'),
    ('Use Pacific Northwest American English.','pacific-northwest','door and chair'),
    ('Use Indian English from Hyderabad.','hyderabad','separated syllables'),
])
def test_explicit_pronunciation_uses_a_role_local_breeze_cue(brief,route,audible_cue):
    role, _ = character()
    projection, _ = cast_actor.project({**role,'brief':brief},{'claims':[],'sections':[]})
    accent, _ = cast_actor.pronunciation(None,projection)
    assert accent['accent_authority']=='edition_direction'
    result = cast_actor.reference_direction(accent,None,brief)
    assert result['voice_routes']=={'pronunciation':route}
    assert audible_cue in result['reference_direction']


def test_competing_and_negated_accents_do_not_select_a_locale():
    assert cast_actor.pronunciation_route('American English and Indian English') is None
    assert cast_actor.pronunciation_route('non-American English') is None


@pytest.mark.parametrize(('text','quoted','age_expected'),[
    ('He felt protective, especially of the high-schoolers—Sam, Taylor, Liana…',False,True),
    ('It was not the high-schoolers—Sam, Taylor, Liana…',False,False),
    ('“The high-schoolers—Sam, Taylor, Liana…” said Lina.',True,False),
])
def test_a_printed_school_roster_carries_age_to_the_local_named_speaker(text,quoted,age_expected):
    from audiobook.core import Block
    from audiobook.dialogue_identity import for_rules
    from audiobook.planner import RULES

    blocks = [Block('roster',text,{}),Block('taylor','“Hold on,” said Taylor.',{}),
              Block('chloe','“Stand back,” said Chloe Taylor.',{})]
    fragments = [{'speaker':'taylor','kind':'dialogue',
                  'parts':[{'block':'taylor','start':0,'end':10}]},
                 {'speaker':'chloe','kind':'dialogue',
                  'parts':[{'block':'chloe','start':0,'end':13}]}]
    if quoted:
        fragments.append({'speaker':None,'kind':'quotation',
                          'parts':[{'block':'roster','start':0,'end':text.index('”')+1}]})
    analysis = SimpleNamespace(roles={'taylor':{'id':'taylor','label':'Taylor'},
                                     'chloe':{'id':'chloe','label':'Chloe Taylor','aliases':['Taylor']}},
                               blocks={block.id:block for block in blocks},
                               discovery={'identity_revision':for_rules(RULES),
                                          'block_scenes':{'roster':'first','taylor':'first','chloe':'later'},
                                          'quotation_fragments':fragments})
    ages = cast_voice_evidence.introductions(analysis)
    assert set(ages)==({'taylor'} if age_expected else set())
    if age_expected:
        age, = ages['taylor']
        assert age['dimension']=='age' and age['value']=='young'
        assert age['source']['text']=='the high-schoolers—Sam, Taylor, Liana'
        projection, _ = cast_actor.project(analysis.roles['taylor'],{'claims':[],'sections':[]},
                                          source_age=True,identity_witnesses=ages['taylor'])
        assert cast_actor.fixed_properties(projection)['age']['value']=='young'
        assert 'placement' not in cast_actor.fixed_properties(projection)
        analysis.discovery['block_scenes']['chloe']='first'
        assert cast_voice_evidence.introductions(analysis)=={}
        analysis.discovery['block_scenes']['chloe']='later'
        analysis.discovery['identity_revision']=for_rules('faithful-349')
        assert cast_voice_evidence.introductions(analysis)=={}


def test_source_only_actors_keep_a_named_school_roster_age_without_a_biography():
    from audiobook.core import Block, Document
    from audiobook.planner import plan

    doc = Document('The crossing','text','school-roster',[
        Block('roster','He tried to reassure the high-schoolers—Sam, Taylor, Liana…',{}),
        Block('turn','“I can do this,” said Taylor.',{}),
    ])
    for rule, expected in (('faithful-349',None),('faithful-350','young')):
        cast = plan(doc,{'full_cast':True},rule_revision=rule)['full_cast']
        role = next(row['id'] for row in cast['roles'] if row['label']=='Taylor')
        dossier = cast['dossiers'][role]
        assert not dossier.get('biography')
        proposal = dossier['actor_proposal']
        assert proposal['profile'].get('age')==expected
        if expected:
            assert proposal['explicit_voice_properties']['age']['value']=='young'


@pytest.mark.parametrize(('lead','report','basis','expected'),[
    ('It was a short baby-faced teenage boy sitting by the tree.','the boy whispered',
     'verified_cast_report',True),
    ('It was a teenage girl standing by the shed.','the girl said','explicit_reporting_clause',True),
    ('It was a teenage boy standing next to another boy.','the boy whispered',
     'verified_cast_report',False),
    ('It was a teenage boy. Someone moved.','the boy whispered','verified_cast_report',False),
    ('It was a teenage girl standing by the shed.','the boy said','verified_cast_report',False),
    ('It was a teenage boy sitting by the tree.','the boy whispered','contextual_speaker',False),
])
def test_teenage_introduction_carries_age_to_the_verified_local_report(lead,report,basis,expected):
    from audiobook.core import Block
    from audiobook.dialogue_identity import for_rules

    quote = '“I can do this,”'
    block = Block('turn',f'{lead} {quote} {report}.',{})
    start = len(lead)+1
    end = start+len(quote)
    fragment = {'speaker':'speaker','kind':'dialogue','basis':basis,
                'parts':[{'block':'turn','start':start,'end':end}],
                'mention':{'block':'turn','start':end+1,'end':end+1+len(report.rsplit(' ',1)[0])}}
    role = {'id':'speaker','label':'Speaker'}
    analysis = SimpleNamespace(roles={'speaker':role},blocks={'turn':block},
                               discovery={'identity_revision':for_rules('faithful-355'),
                                          'block_scenes':{'turn':'scene'},'quotation_fragments':[fragment]})
    witnesses = cast_voice_evidence.introductions(analysis).get('speaker',[])
    assert bool(witnesses) is expected
    if expected:
        projection, _ = cast_actor.project(role,{'claims':[],'sections':[]},
                                           source_age=True,identity_witnesses=witnesses)
        assert cast_actor.fixed_properties(projection)['age']['value']=='teenage'
    analysis.discovery['identity_revision'] = for_rules('faithful-354')
    assert cast_voice_evidence.introductions(analysis)=={}


@pytest.mark.parametrize(('text','basis','sole','expected'),[
    ('“Help me!” He sobbed.','enhanced_cast',True,'masculine'),
    ('“Hold on,” she said quietly.','verified_cast_report',True,'feminine'),
    ('“What now?” He said nothing.','enhanced_cast',True,None),
    ('“What now?” He asked her to go.','enhanced_cast',True,None),
    ('“Help me!” He sobbed.','contextual_speaker',True,None),
    ('“Help me!” He sobbed.','enhanced_cast',False,None),
])
def test_exact_owned_reporting_pronoun_reaches_casting(text,basis,sole,expected):
    from audiobook.cast_dossier import voice_fit_evidence
    from audiobook.core import Block

    block = Block('body',text,{})
    quote = {'kind':'dialogue','basis':basis,'speaker':'lead','turn':'turn',
             'parts':[{'block':'body','start':0,'end':text.index('”')+1}]}
    owners = {'turn':{'lead'} if sole else {'lead','second'}}
    before = voice_fit_evidence({'body':block},[quote],owners,{})
    after = voice_fit_evidence({'body':block},[quote],owners,{},exact_portrayal=True)
    assert before=={}
    if expected:
        item, = after['lead']
        assert item['value']==expected
        assert item['source']['text'].lower() in ('he','she')
    else:
        assert after=={}


def test_a_source_described_reporter_gets_the_printed_presentation():
    from audiobook.core import Block, Document
    from audiobook.planner import plan

    text = '“This is ridiculous!” cried a nerdy-looking man in a white coat.'
    document = Document('The trial','text','described-speaker',[Block('body',text,{})])
    cast = plan(document,{'full_cast':True},rule_revision='faithful-356')['full_cast']
    role = next(row['id'] for row in cast['roles'] if row['label']=='a nerdy-looking man')
    evidence = cast['dossiers'][role]['voice_fit_evidence']
    assert [item['value'] for item in evidence if item['scope']=='reported_subject']==['masculine']


def test_conflicting_postquote_reports_leave_the_existing_cast_evidence_intact():
    from audiobook.cast_dossier import voice_fit_evidence
    from audiobook.core import Block

    first = Block('first','“Stop,” he answered.',{})
    second = Block('second','“Wait,” she said.',{})
    fragments = [{'kind':'dialogue','basis':'enhanced_cast','speaker':'lead','turn':block.id,
                  'parts':[{'block':block.id,'start':0,'end':block.source.index('”')+1}]}
                 for block in (first,second)]
    blocks = {block.id:block for block in (first,second)}
    owners = {block:{'lead'} for block in blocks}
    assert voice_fit_evidence(blocks,fragments,owners,{},exact_portrayal=True)=={}


@pytest.mark.parametrize(('brief','age'), [
    ('Use a teenage voice.','teenage'),
    ('Use a lightly masculine late-teen voice.','late-teen'),
    ('Use a college-age masculine voice.','college-age'),
    ('Use a warm masculine young-adult speaking voice.','young adult'),
    ('Use a masculine voice, not a teenage voice.',None),
    ('Use a teenage voice or an adult voice.',None),
    ('Her college-age sister is elsewhere. Use soft consonants.',None),
])
def test_specific_casting_brief_sets_only_the_requested_speaking_age(brief,age):
    role, biography = character()
    narration = [{
        'scope':'portrayal_age','value':'adult',
        'source':{'block':'portrayal','start':0,'end':17,'text':'Bea was an adult.'},
    }] if age else ()
    projection,_ = cast_actor.project({**role,'brief':brief},biography,narration=narration,
                                      source_age=True,specific_edition_ages=True)
    fixed = cast_actor.fixed_properties(projection)
    assert fixed.get('age')==({'value':age,'sources':['edition']} if age else None)
    if age:
        model = Model([{**acoustic_reply(),'age':age,
                        **{name:item['value'] for name,item in fixed.items()}}])
        profile,_ = cast_actor.request(model,projection,accent=cast_actor.editorial_pronunciation())
        assert cast_actor.compile_direction(profile).startswith(age.capitalize()+' ')


def test_source_only_cast_uses_specific_age_brief_on_new_plans():
    from audiobook.planner import plan

    doc = Document('The crossing','text','student-brief',[
        Block('turn','“I can do this,” said Liam.',{}),
    ])
    first = plan(doc,{'full_cast':True},rule_revision='faithful-350')
    role = next(row['id'] for row in first['full_cast']['roles'] if row['label']=='Liam')
    config = {'full_cast':{'roles':{role:{'label':'Liam','brief':'Use a college-age masculine voice.'}}}}
    old = plan(doc,config,rule_revision='faithful-350')
    fresh = plan(doc,config,rule_revision='faithful-351')
    old_dossier = old['full_cast']['dossiers'][role]
    proposal = fresh['full_cast']['dossiers'][role]['actor_proposal']
    assert 'age' not in old_dossier['actor_proposal']['profile']
    assert proposal['explicit_voice_properties']['age']=={'value':'college-age','sources':['edition']}
    assert proposal['reference_direction'].startswith('College-age masculine speaking voice')
    assert old['utterances']==fresh['utterances']


def test_narrated_introduction_controls_presentation_and_speaking_age():
    role = {'id':'teacher','label':'the Teacher'}
    texts = {'figure':'A single old man sat on a stone dais.',
             'action':'He opened his eyes.',
             'report':'Then he said, “Watch closely.”'}
    analysis = SimpleNamespace(roles={'teacher':role},
        blocks={name:SimpleNamespace(id=name,source=text,locator={}) for name,text in texts.items()},
        discovery={'block_scenes':dict.fromkeys(texts,1),'quotation_fragments':[
            {'speaker':'teacher','basis':'verified_cast_report',
             'mention':{'block':'report','start':5,'end':7}}]})
    witnesses = cast_voice_evidence.introductions(analysis)['teacher']
    projection,_ = cast_actor.project(role,{'claims':[],'sections':[]},source_age=True,
                                     identity_witnesses=witnesses)
    properties = cast_actor.fixed_properties(projection)
    assert properties['age']['value']=='older'
    assert properties['placement']['value']=='masculine'


def test_speaker_identified_as_a_child_after_the_quote_keeps_a_child_voice():
    role = {'id':'mira','label':'Mira'}
    text = '“You cannot go in!” It was Mira, the little girl he had saved.'
    report = SimpleNamespace(roles={'mira':role},
        blocks={'intro':SimpleNamespace(id='intro',source=text,locator={})},
        discovery={'block_scenes':{'intro':1},'quotation_fragments':[
            {'speaker':'mira','parts':[{'block':'intro','start':0,'end':text.index(' It was')}]}]})
    witnesses = cast_voice_evidence.introductions(report)['mira']
    projection,_ = cast_actor.project(role,{'claims':[],'sections':[]},source_age=True,
                                     identity_witnesses=witnesses)
    fixed = cast_actor.fixed_properties(projection)
    assert fixed['age']['value']=='child'
    assert fixed['placement']['value']=='feminine'
    assert witnesses[0]['source']['text']=='Mira, the little girl'


def test_archetype_phrase_reaches_reference_for_new_profiles():
    role,biography = character()
    biography.update(persona_revision=cast_persona.REVISION,
                     sections=[{'topic':'archetype','text':'Bea takes pleasure in provoking bullies.','claims':['mischief']}])
    biography['claims'].append({'id':'mischief','scope':'recurring_habit','basis':'narrator_assertion',
        'stance':'asserted','facet':'wants_and_costs','statement':'Bea enjoys making fun of bullies.'})
    projection,_ = cast_actor.project(role,biography)
    design = {**acoustic_reply(),'gesture':'playful turns'}
    model = Model([design])
    profile,_ = cast_actor.request(model,projection,accent=cast_actor.editorial_pronunciation())
    direction = cast_actor.compile_direction(profile)
    assert 'Lift lightly into an aside' in direction


@pytest.mark.parametrize(('portrait','eligible'),[
    ('Mira is playful without being cruel.',{'playful turns'}),
    ('Mira used to joke with friends but now speaks formally.',{'formal precision'}),
    ('Mira speaks formally rather than teasing people.',{'formal precision'}),
    ('Mira greets difficulties with open enthusiasm.',{'eager bounce'}),
    ('Mira typically speaks with restrained enthusiasm.',{'contained excitement'}),
    ('Mira speaks with quiet authority and shows others what to do.',{'quiet command'}),
    ('Mira is a swordsman who speaks with a slight Spanish accent.',set()),
])
def test_specific_phrasing_requires_evidence_for_the_gesture(portrait,eligible):
    projection = {'revision':cast_actor.REVISION,'edition_direction':'','durable_facts':{},
                  'portrayal':[{'topic':'archetype','text':portrait}]}
    options = cast_actor.phrasing_options(projection)
    assert set(options)==set(cast_actor.GESTURES)|eligible
    assert set(cast_actor.phrasing_options({**projection,'edition_direction':portrait,'portrayal':[]}))==set(options)
    assert set(cast_actor.phrasing_options({**projection,'revision':8}))==cast_actor.PHRASING.keys()


def test_actor_without_a_portrayal_can_retry_with_an_ordinary_gesture():
    role,biography = character()
    projection,_ = cast_actor.project(role,biography)
    model = Model([{**acoustic_reply(),'gesture':'playful turns'},acoustic_reply()])
    profile,_ = cast_actor.request(model,projection,accent=cast_actor.editorial_pronunciation())
    assert profile['gesture']=='connected sweep'
    assert len(model.calls)==2


def test_biography_receives_only_the_character_own_dialogue_from_each_scene():
    opening = 'I am joking to get you to relax.'
    response = 'That makes me more nervous.'
    evidence = {
        'exchange':{'chapter':'One','scene':1,'source':{'text':opening+' '+response},
                    'speech':[{'start':0,'end':len(opening),'speaker':'bea','basis':'explicit_reporting_clause'},
                              {'start':len(opening)+1,'end':len(opening)+len(response)+1,'speaker':'other',
                               'basis':'explicit_reporting_clause'}]},
        'departure':{'chapter':'Two','scene':2,'source':{'text':'You can take the slow way home.'},
                     'speech':[{'start':0,'end':31,'speaker':'bea','basis':'manual'}]},
        'reading':{'chapter':'Three','scene':3,'source':{'text':'I came here for revenge.'},
                   'speech':[{'start':0,'end':23,'speaker':'bea','basis':'performed_text'}]},
        'guessed':{'chapter':'Four','scene':4,'source':{'text':'We should close the door.'},
                   'speech':[{'start':0,'end':25,'speaker':'bea','basis':'contextual_speaker'}]},
    }
    claims = {'first':{'role':'bea','support':['exchange']},
              'second':{'role':'bea','support':['exchange','departure','reading','guessed']}}
    samples = cast_persona.owned_dialogue(claims,evidence)
    assert [sample['words'] for sample in samples]==[opening,'You can take the slow way home.']


def test_biography_public_mask_requires_a_sustained_social_presentation():
    injury = {'facet':'public_mask','scope':'event','support':['duel']}
    protection = {'facet':'public_mask','scope':'event','support':['siege']}
    evidence = {'duel':{'chapter':1,'scene':3},'siege':{'chapter':2,'scene':1}}
    assert not cast_persona.relevant_topic('public_mask',[injury,protection],evidence)
    recurring = {'facet':'public_mask','scope':'recurring_habit','support':['siege']}
    assert cast_persona.relevant_topic('public_mask',[injury,recurring],evidence)


def test_native_archetype_and_phrasing_are_independent_checked_decisions():
    role = {'id':'bea','label':'Bea'}
    words = 'Bea always made the newcomers laugh before she asked them to join.'
    evidence = {'arrival':{'id':'arrival','chapter':1,'scene':1,
                           'source':{'text':words,'block':'one','start':0}}}
    claim = {'id':'habit','role':'bea','facet':'public_mask','scope':'recurring_habit',
             'basis':'narrator_assertion','stance':'asserted','statement':words,
             'witnesses':[{'evidence':'arrival','start':0,'end':len(words)}]}
    accepted = {'bea':{'claims':{'habit':claim},'evidence':evidence,'review':{},'unresolved':[]}}
    persona = {'personas':{},'persona_revision':cast_persona.REVISION}
    sentence = 'A playful host who uses humor to help newcomers feel they belong.'
    model = Model([{'sentence':sentence,'claims':['c1']},{'s1':'supported'},{'sections':[]}])
    cast_persona.complete(lambda:model,accepted,{'bea':'Bea'},persona,lambda *stage:None)
    assert model.calls[0]['accepted_claims']['c1']['source'][0]['words']==words
    assert list(model.calls[1]['questions'])==['s1']
    assert model.calls[1]['state']['s1']['source'][0]['words']==words
    cast_persona.complete(lambda:pytest.fail('Completed portrait was recomputed'),accepted,{'bea':'Bea'},
                          persona,lambda *stage:None)
    biographies = list(cast_persona.biographies(accepted,persona))
    biography = dict(biographies)['bea']
    assert biography['sections']==[{'topic':'archetype','text':sentence,'claims':['habit']}]
    ledger = {'revision':cast_actor.REVISION,'profiles':{}}
    graph = SimpleNamespace(roles={'bea':role},source_presentations={},discovery={'dialogue_turns':[]})
    actor = Model([acoustic_reply(),{'gesture':'playful turns'}])
    cast_actor.complete(lambda:actor,biographies,graph,ledger,lambda *stage:None)
    assert actor.calls[1]['portrayal']==[{'topic':'archetype','text':sentence}]
    assert actor.calls[1]['available_gestures']['playful turns']==cast_actor.PHRASING['playful turns']
    proposal = cast_actor.inspect(role,biography,ledger)
    assert proposal['portrayal_gesture']['choice']=='playful turns'
    assert proposal['profile']['resonance']==acoustic_reply()['resonance']
    assert 'Lift lightly into an aside' in proposal['reference_direction']


@pytest.mark.parametrize('scene_only', [False, True])
def test_checked_speech_note_can_drive_phrasing_without_an_archetype(scene_only):
    role = {'id':'bea','label':'Bea'}
    note = 'Bea usually teases her companions to make them feel at ease.'
    claim = {'id':'speech','role':'bea','facet':'speech_behavior','scope':'recurring_habit',
             'basis':'narrator_assertion','stance':'asserted','statement':note}
    biography = {'persona_revision':cast_persona.REVISION,'claims':[claim],
                 'sections':[{'topic':'speech_behavior','text':note,'claims':['speech']}],
                 'scene_voice_claims':['speech'] if scene_only else []}
    ledger = {'revision':cast_actor.REVISION,'profiles':{}}
    graph = SimpleNamespace(roles={'bea':role},source_presentations={},discovery={'dialogue_turns':[]})
    base = acoustic_reply()
    replies = [base] if scene_only else [base,{'gesture':'playful turns'}]
    actor = Model(replies)
    cast_actor.complete(lambda:actor,[('bea',biography)],graph,ledger,lambda _:None)
    proposal = cast_actor.inspect(role,biography,ledger)
    if scene_only:
        assert len(actor.calls)==1
        assert 'portrayal_gesture' not in proposal
        assert proposal['profile']['gesture']==base['gesture']
    else:
        assert actor.calls[1]['portrayal']==[{'topic':'speech_behavior','text':note}]
        assert proposal['portrayal_gesture']['choice']=='playful turns'
        assert proposal['profile']['gesture']=='playful turns'
    assert {field:proposal['profile'][field] for field in base if field!='gesture'}=={
        field:base[field] for field in base if field!='gesture'}
    assert proposal['profile']['accent_authority']=='editorial'
    cast_actor.complete(lambda:pytest.fail('Saved design was recomputed'),[('bea',biography)],
                        graph,ledger,lambda _:None)
    assert cast_actor.inspect(role,biography,ledger)==proposal


def test_biography_writer_offers_only_sections_supported_by_its_claim_group():
    claim = {'id':'guiding','facet':'wants_and_costs','scope':'narrative_phase','stance':'asserted',
             'basis':'self_report','statement':'Rook says enthusiasm still needs careful judgment.','support':[]}
    text = 'Rook holds that enthusiasm works best with careful judgment.'

    class SparseWriter(Model):
        def decide(self,messages,schema,limit):
            sections = schema['properties']['sections']
            assert sections['maxItems']==1
            fields = sections['items']['properties']
            assert fields['topic']['enum']==['wants_and_costs']
            assert fields['claims']['maxItems']==1
            return super().decide(messages,schema,limit)

    model = SparseWriter([{'sections':[{'topic':'wants_and_costs','text':text,'claims':['c1']}]}])
    rows,_ = cast_persona.write(model,{'rook':'Rook'},'rook',{'guiding':claim},
                                topics=cast_persona.SUPPORTING_TOPICS)
    assert rows==[{'topic':'wants_and_costs','text':text,'claims':['guiding']}]
    rows,_ = cast_persona.write(Model([]),{'rook':'Rook'},'rook',{'guiding':claim},topics=('speech_behavior',))
    assert rows==[]


def test_biography_keeps_complementary_notes_sharing_a_topic():
    common={'basis':'narrator_assertion','stance':'asserted','support':[]}
    claims={
        'reserve':{**common,'facet':'disposition','scope':'recurring_habit',
                   'statement':'Mira remains shy around strangers.'},
        'growth':{**common,'facet':'narrative_change','scope':'narrative_phase',
                  'statement':'Since the storm, Mira volunteers to lead the rescue crew.'},
        'guests':{**common,'facet':'speech_behavior','scope':'recurring_habit',
                  'statement':'Mira speaks formally with guests.'},
        'friends':{**common,'facet':'speech_behavior','scope':'recurring_habit',
                   'statement':'Mira teases her close friends.'},
        'crew':{**common,'facet':'relationships','scope':'recurring_habit',
                'statement':'Mira trusts her rescue crew.'},
    }
    reply={'sections':[
        {'topic':'disposition','text':'Mira is reserved around strangers.','claims':['c1']},
        {'topic':'disposition','text':'Mira remains shy and now volunteers to lead the rescue crew.',
         'claims':['c1','c2']},
        {'topic':'speech_behavior','text':'Mira speaks formally with guests.','claims':['c3']},
        {'topic':'speech_behavior','text':'Mira teases her close friends.','claims':['c4']},
    ]}
    sections,_=cast_persona.write(Model([reply]),{'mira':'Mira'},'mira',claims,
                                  topics=cast_persona.SUPPORTING_TOPICS)
    assert len(sections)==4
    assert sections[1]['claims']==['reserve','growth']
    assert [s['text'] for s in sections]==[s['text'] for s in reply['sections']]


def test_biography_omits_repeated_prose_without_losing_a_distinct_note():
    claim={'facet':'disposition','scope':'recurring_habit','basis':'narrator_assertion',
           'stance':'asserted','statement':'Mira is quiet and patient.','support':[]}
    rows=[{'topic':'disposition','text':text,'claims':['c1']} for text in (
        'Mira is quiet.', '  Mira  is quiet. ', 'Mira gives people time to answer.')]
    claims={'quiet':claim,'voice':{**claim,'facet':'speech_behavior'},
            'bond':{**claim,'facet':'relationships'}}
    sections,_=cast_persona.write(Model([{'sections':rows}]),{'mira':'Mira'},'mira',claims,
                                  topics=cast_persona.SUPPORTING_TOPICS)
    assert [s['text'] for s in sections]==['Mira is quiet.','Mira gives people time to answer.']


def test_matching_biography_prose_keeps_independent_claim_links_for_review():
    common={'scope':'recurring_habit','basis':'narrator_assertion','stance':'asserted','support':[]}
    claims={'first':{**common,'facet':'disposition','statement':'Mira is quiet.'},
            'second':{**common,'facet':'disposition','statement':'Mira normally speaks little.'},
            'bond':{**common,'facet':'relationships','statement':'Mira trusts her friends.'}}
    rows=[{'topic':'disposition','text':'Mira is quiet.','claims':[slot]} for slot in ('c1','c2')]
    sections,_=cast_persona.write(Model([{'sections':rows}]),{'mira':'Mira'},'mira',claims,
                                  topics=cast_persona.SUPPORTING_TOPICS)
    assert [s['claims'] for s in sections]==[['first'],['second']]


def test_archetype_selection_keeps_independent_scenes_and_other_playable_facts():
    evidence = {'one':{'chapter':1,'scene':1},'two':{'chapter':2,'scene':2}}
    claims = {identifier:{'id':identifier,'facet':facet,'scope':scope,'support':[source],
                          'stance':'asserted','basis':'narrator_assertion'}
              for identifier,facet,scope,source in (
        ('rank','social_formation','identity','one'),
        ('dismissal','public_mask','event','one'),
        ('motive','wants_and_costs','event','one'),
        ('retreat','relationships','event','two'),
    )}
    result = cast_persona.archetype_claims(claims,evidence)
    assert list(result)==['dismissal','retreat','motive','rank']


@pytest.mark.parametrize('override',[False,True])
def test_repeated_memory_combines_portrayal_occasions_only_for_the_original_speaker(override):
    from audiobook import cast_evidence
    from audiobook.dialogue_identity import for_rules
    from audiobook.planner import RULES

    original = ('Mira leaned in. “Is this where the road ends?” said the man. '
                '“They picked the oldest road through the hills and left us waiting by the old stone bridge until dawn.”')
    replay = ('Mira leaned in again. “Is this where the road ends?” whispered the man. '
              '“They picked the oldest road through the hills and kept us waiting by the old stone bridge until dawn.”')
    blocks = [Block(str(i),text,{}) for i,text in enumerate(
        [original,'***','The same memory played out again.',replay])]
    document = Document('The crossing','text','memory-replay',blocks)
    policy = {'roles':{'mira':{'label':'Mira'}}}
    if override:
        start = replay.index('“')
        policy['spans'] = [{'block':'3','start':start,'end':len(replay),'speaker':'mira','reason':'Reader correction',
                            'expected_source_sha256':digest(replay[start:].encode())}]
    analysis = Analysis(document,policy,identity_revision=for_rules(RULES))
    link, = (row for row in analysis.discovery['identity_links'] if row.get('basis')=='repeated_memory')
    role = link['role']
    _,corpus = cast_evidence.scan(analysis,whole_edition=True)
    evidence = {row['id']:row for row in corpus}
    original_id,replay_id = (next(row['id'] for row in corpus if row['source']['block']==block)
                             for block in ('0','3'))

    def dossier(person,action):
        claims = {identifier:{'id':identifier,'role':person,'facet':'speech_behavior','scope':'event',
                              'basis':'narrator_assertion','stance':'asserted','statement':action,
                              'support':[identifier]} for identifier in (original_id,replay_id)}
        return {'claims':claims,'evidence':evidence,'unresolved':[],'review':{}}

    accepted = {role:dossier(role,'The man lamented waiting for dawn.'),
                'mira':dossier('mira','Mira leaned in to watch.')}
    cards = accepted[role]['claims']
    cast_persona.use_repeated_memories(analysis,accepted)
    repeated_sites = accepted[role].get('repeated_sites')
    assert 'repeated_sites' not in accepted['mira']
    assert cast_persona.relevant_topic('archetype',accepted['mira']['claims'].values(),evidence)
    assert cast_persona.relevant_topic('archetype',cards.values(),evidence,repeated_sites=repeated_sites)==override
    if override:
        assert not repeated_sites
        return
    assert repeated_sites=={replay_id:(evidence[original_id]['chapter'],evidence[original_id]['scene'])}
    assert len(cast_persona.owned_dialogue(cards,evidence))==2
    assert len(cast_persona.owned_dialogue(cards,evidence,repeated_sites=repeated_sites))==1
    assert cast_persona.relevant_topic('archetype',[
        {**cards[replay_id],'scope':'recurring_habit'}],evidence,repeated_sites=repeated_sites)
    section = {'topic':'archetype','text':'He greets setbacks with dismay and asks others what hope remains.',
               'claims':list(cards)}
    verdicts,receipt = cast_persona.verify(lambda:pytest.fail('One recalled performance reached portrait review'),
                                          [section],cards,evidence,repeated_sites=repeated_sites)
    assert verdicts==['unsettled'] and receipt['repeated_occasion']==[0]
    personas = {role:{'saved':{'sections':[section],'verdicts':['supported'],'claims':list(cards)}}}
    saved = lambda revision: dict(cast_persona.biographies(
        accepted,{'personas':personas,'persona_revision':revision}))[role]
    old,new = saved(17),saved(cast_persona.REVISION)
    assert old['sections']==[section] and new['sections']==[]
    assert old['claims']==new['claims'] and old['evidence']==new['evidence']
    model = Model([])
    ledger = {'personas':{},'persona_revision':cast_persona.REVISION}
    cast_persona.complete(lambda:model,{role:accepted[role]},{role:'the man'},ledger,lambda *stages:None)
    assert model.calls==[]


def test_repeated_memory_cannot_supply_a_second_underlying_action():
    from copy import deepcopy

    from audiobook import cast_evidence
    from audiobook.dialogue_identity import for_rules
    from audiobook.planner import RULES

    original = ('“Is this where the road ends?” said the man. '
                '“They picked the oldest road through the hills and left us waiting by the old stone bridge until dawn.”')
    replay = ('“Is this where the road ends?” whispered the man. '
              '“They picked the oldest road through the hills and kept us waiting by the old stone bridge until dawn.”')
    source = [original,'***','The same memory played out again.',
              'The man dashed into the cliffs again. The view was exactly as Mira remembered it.',
              'The man walked to the gate twice that morning.',replay,
              'After the vision ended, the man returned to the cave on another day.']
    document = Document('The crossing','text','repeated-action',
                        [Block(str(index),text,{}) for index,text in enumerate(source)])
    graph = Analysis(document,{'roles':{'mira':{'label':'Mira'}}},identity_revision=for_rules(RULES))
    link, = (row for row in graph.discovery['identity_links'] if row.get('basis')=='repeated_memory')
    role = link['role']
    _,corpus = cast_evidence.scan(graph,whole_edition=True)
    evidence = {row['id']:row for row in corpus}
    blocks = {row['source']['block']:row['id'] for row in corpus}

    def observation(person,identifier,statement,locations):
        ids = [blocks[block] for block in locations]
        return {'id':identifier,'role':person,'statement':statement,'facet':'social_formation',
                'stance':'asserted','basis':'narrator_assertion','scope':'identity','support':ids,
                'witnesses':[{'evidence':item,'start':0,'end':len(evidence[item]['source']['text'])} for item in ids]}

    samples = [
        ('repeat','The man repeats the same speech in two separate scenes.',('0','5')),
        ('visits','The man returned to the same cave multiple times.',('3',)),
        ('once','The man dashed into the cliffs.',('3',)),
        ('explicit','The man walked to the gate twice that morning.',('4',)),
        ('represented','The man is shown making the same speech twice.',('0','5')),
        ('outside','The man returned to the cave on more than one occasion.',('3','6')),
    ]
    claims = {identifier:observation(role,identifier,statement,locations)
              for identifier,statement,locations in samples}
    viewer = observation('mira','viewer','Mira saw the same memory twice.',('3',))
    dossiers = {
        role:{'claims':claims,'evidence':evidence,'unresolved':[],'review':{}},
        'mira':{'claims':{'viewer':viewer},'evidence':evidence,'unresolved':[],'review':{}},
    }
    legacy = deepcopy(dossiers)
    cast_persona.use_repeated_memories(graph,legacy,revision=19)
    assert legacy[role]['claims']==claims
    cast_persona.use_repeated_memories(graph,dossiers)
    assert set(dossiers[role]['claims'])=={'once','explicit','represented','outside'}
    assert dossiers[role]['evidence']==evidence
    assert dossiers['mira']==legacy['mira']
    assert {row['claim']['id']:row['reason'] for row in dossiers[role]['unresolved']}=={
        'repeat':'replayed_event_recurrence','visits':'replayed_event_recurrence'}


@pytest.mark.parametrize(('statement','legacy_admitted'),[
    ("Rook's body is destroyed by fire.",False),
    ('Rook was killed by the opponent, with no intact bones remaining.',True),
    ("Rook's body exploded after he was struck.",True),
])
def test_terminal_body_outcome_cannot_turn_one_battle_into_a_habitual_portrayal(statement,legacy_admitted):
    evidence = {'battle':{'id':'battle','chapter':1,'scene':8},
                'aftermath':{'id':'aftermath','chapter':2,'scene':1},
                'arrival':{'id':'arrival','chapter':3,'scene':1}}
    observed = {'scope':'event','stance':'asserted','basis':'narrator_assertion'}
    laugh = {**observed,'id':'laugh','facet':'speech_behavior','support':['battle'],
             'statement':'Rook laughs while defending himself.'}
    fate = {**observed,'id':'fate','facet':'wants_and_costs','support':['aftermath'],
            'statement':statement}
    fear = {**observed,'id':'fear','facet':'wants_and_costs','support':['arrival'],
            'statement':'Rook fears his body will be destroyed.'}
    claims = {'laugh':laugh,'fate':fate,'fear':fear}
    assert not cast_persona.relevant_topic('archetype',[laugh,fate],evidence)
    assert cast_persona.relevant_topic('archetype',[laugh,fear],evidence)
    assert not cast_persona.body_outcome({**fate,'statement':"Rook's body exploded with power."})
    assert set(cast_persona.archetype_claims(claims,evidence))=={'laugh','fear'}

    section = {'topic':'archetype','text':'Rook meets threats with a playful laugh.',
               'claims':['laugh','fate']}
    verdicts,receipt = cast_persona.verify(lambda:pytest.fail('Event-only proof reached the model'),
                                          [section],claims,evidence)
    assert verdicts==['unsettled'] and receipt['episode_body_outcomes']==[0]

    accepted = {'rook':{'claims':claims,'evidence':evidence,'review':{},'unresolved':[]}}
    personas = {'rook':{'saved':{'sections':[section],'verdicts':['supported'],
                                'claims':['laugh','fate']}}}
    legacy = dict(cast_persona.biographies(accepted,{'personas':personas,'persona_revision':15}))['rook']
    assert bool(legacy['sections'])==legacy_admitted
    bio = dict(cast_persona.biographies(accepted,{'personas':personas,'persona_revision':cast_persona.REVISION}))['rook']
    assert bio['sections']==[]
    assert {claim['id'] for claim in bio['claims']}==claims.keys()


@pytest.mark.parametrize(('statement','incoming'),[
    ("Mira delivered a right hook through Rook's midsection.",True),
    ('Mira punched Rook in the stomach.',True),
    ('Rook was struck in the stomach by Mira.',True),
    ('Mira struck Rook, who laughed in her face.',False),
    ('Rook grinned after Mira struck him.',False),
    ("Mira noticed Rook's hand shaking.",False),
    ('Rook punched Mira in the stomach.',False),
])
def test_archetype_distinguishes_an_incoming_blow_from_character_behavior(statement,incoming):
    observed = {'role':'rook','related_role':'mira','scope':'event','stance':'asserted',
                'basis':'narrator_assertion','facet':'relationships'}
    mentions = [{'role':name.lower(),'start':statement.index(name),'end':statement.index(name)+len(name)}
                for name in ('Rook','Mira')]
    row = {'id':'blow','chapter':2,'scene':2,'mentions':mentions,
           'source':{'text':statement,'block':'second','start':0}}
    evidence = {'blow':row,'taunt':{'id':'taunt','chapter':1,'scene':1}}
    claim = {**observed,'id':'contact','statement':statement,'support':['blow'],
             'witnesses':[{'evidence':'blow','start':0,'end':len(statement)}]}
    taunt = {**observed,'id':'taunt','statement':'Rook boasted in front of Mira.','support':['taunt']}
    claims = {'taunt':taunt,'contact':claim}
    assert cast_persona.body_outcome(claim,evidence)==incoming
    assert cast_persona.relevant_topic('archetype',claims.values(),evidence)==(not incoming)
    assert ('contact' in cast_persona.archetype_claims(claims,evidence))==(not incoming)
    if incoming:
        section = {'topic':'archetype','text':'Rook meets trouble with boasts to make his opponents hesitate.',
                   'claims':list(claims)}
        verdicts,_ = cast_persona.verify(lambda:pytest.fail('A bare blow reached the portrait reviewer'),
                                         [section],claims,evidence)
        assert verdicts==['unsettled']
        accepted = {'rook':{'claims':claims,'evidence':evidence,'review':{},'unresolved':[]}}
        personas = {'rook':{'saved':{'sections':[section],'verdicts':['supported'],'claims':list(claims)}}}
        legacy = dict(cast_persona.biographies(accepted,{'personas':personas,'persona_revision':16}))['rook']
        assert legacy['sections']==[section]
        biography = dict(cast_persona.biographies(accepted,{
            'personas':personas,'persona_revision':cast_persona.REVISION}))['rook']
        assert biography['sections']==[]
        assert {card['id'] for card in biography['claims']}==claims.keys()


@pytest.mark.parametrize(('text','statement','local'),[
    ('“I will wait,” Mira whispered.','Mira has a hushed voice.',True),
    ('“W-wait,” Mira stuttered.','Mira stutters.',True),
    ('“What accent is that?” Mira whispered.','Mira has a hushed voice.',True),
    ('“I will wait,” Mira said. Her voice was suddenly low-pitched.','Mira has a low-pitched voice.',True),
    ('“I will wait,” Mira said in her usual low-pitched voice.','Mira has a low-pitched voice.',False),
    ('“I will wait,” Mira said. Her voice was naturally low-pitched.','Mira has a low-pitched voice.',False),
    ('“I will wait,” Mira said with a faint Spanish accent.','Mira speaks with a faint Spanish accent.',False),
    ('“I usually speak quietly,” Mira said.','Mira has a quiet voice.',False),
    ('“I am nine,” Mira shouted.','Mira states that she is nine years old.',False),
])
def test_one_spoken_moment_cannot_supply_a_baseline_without_source_support(text,statement,local):
    quote_end = text.index('”')+1
    report_end = text.index('.',quote_end)+1
    evidence = {'moment':{'id':'moment','chapter':1,'scene':1,'source':{'text':text,'block':'one','start':0},
                          'speech':[{'start':0,'end':quote_end,'speaker':'mira','basis':'explicit_reporting_clause'}],
                          'reporting':[{'start':quote_end,'end':report_end}]}}
    claim = {'id':'delivery','role':'mira','facet':'speech_behavior','stance':'asserted',
             'basis':'narrator_assertion','scope':'recurring_habit','statement':statement,
             'support':['moment'],'witnesses':[{'evidence':'moment','start':0,'end':len(text)}]}
    section = {'topic':'speech_behavior','text':text,'claims':['delivery']}
    dossier = {'claims':{'delivery':claim},'evidence':evidence,'review':{},'unresolved':[]}
    personas = {'mira':{'saved':{'sections':[section],'verdicts':['supported'],'claims':['delivery']}}}
    def cast(revision):
        biography = dict(cast_persona.biographies({'mira':dossier},{
            'personas':personas,'persona_revision':revision}))['mira']
        projection,_ = cast_actor.project({'id':'mira','label':'Mira'},biography)
        return biography,projection

    previous,previous_projection = cast(18)
    current,projection = cast(cast_persona.REVISION)
    assert 'delivery' in previous_projection['durable_facts']
    assert ('delivery' in projection['durable_facts'])==(not local)
    assert current['claims']==previous['claims'] and current['evidence']==previous['evidence']
    assert current['sections']==([] if local else [section])
    if statement=='Mira has a low-pitched voice.':
        assert cast_actor.fixed_properties(previous_projection)['pitch']['value']=='low'
        assert cast_actor.fixed_properties(projection).get('pitch',{}).get('value')==(None if local else 'low')
    if local:
        assert current['scene_voice_claims']==['delivery']


def test_a_pitch_only_edition_brief_keeps_printed_pronunciation():
    role = {'id':'bea','label':'Bea','brief':'Use a low-pitched speaking voice.'}
    witnesses = [{'id':'reported','authority':'explicit_voice',
                  'direction':'Speak English with a faint Spanish accent.',
                  'source':{'text':'She spoke with a faint Spanish accent'}}]
    projection,_ = cast_actor.project(role,{'claims':[],'sections':[]},source_voice_fit=18,
                                     pronunciation_witnesses=witnesses)
    assert cast_actor.fixed_properties(projection)['pitch']['value']=='low'
    accent,_ = cast_actor.pronunciation(None,projection)
    assert accent['accent_authority']=='explicit_voice' and accent['accent_claims']==['reported']


def test_checked_series_portrait_can_supply_the_missing_local_archetype():
    from audiobook.core import Error

    role = {'id':'bea','label':'Bea'}
    observation = {'link':'a'*64,'observation':'b'*64,'facet':'public_mask','scope':'recurring_habit',
                   'statement':'Bea irreverently jokes to put her companions at ease.'}
    series = {'bea':[observation]}
    ledger = {'personas':{},'persona_revision':cast_persona.REVISION}
    sentence = 'A playful contrarian who teases carefully to make her anxious companions feel safe.'
    model = Model([{'sentence':sentence,'claims':[],'linked_observations':['l1']},{'s1':'supported'}])
    cast_persona.complete(lambda:model,{}, {'bea':'Bea'},ledger,lambda *stage:None,series=series)
    assert model.calls[1]['state']['s1']['confirmed_for_this_edition'][0]['statement']==observation['statement']
    bios = list(cast_persona.biographies({},ledger,series=series))
    assert bios[0][1]['sections']==[{'topic':'archetype','text':sentence,'claims':[],
                                     'series_observations':[observation['observation']]}]
    empty = {'bea':{'claims':{},'evidence':{},'unresolved':[],'review':{}}}
    with pytest.raises(Error,match='lacks its selected series observation'):
        list(cast_persona.biographies(empty,ledger))
    graph = SimpleNamespace(roles={'bea':role},source_presentations={},series_portrayal=series,
                            discovery={'dialogue_turns':[]})
    actors = {'revision':cast_actor.REVISION,'profiles':{}}
    actor = Model([acoustic_reply(),{'gesture':'playful turns'}])
    cast_actor.complete(lambda:actor,bios,graph,actors,lambda *stage:None)
    assert len(actor.calls)==2
    assert actor.calls[-1]['confirmed_for_this_edition'][0]['statement']==observation['statement']
    proposal = cast_actor.inspect(role,bios[0][1],actors,series=series['bea'])
    assert proposal['series_portrayal']['method']=='checked_portrait'
    assert proposal['profile']['gesture']=='playful turns'


def test_verified_series_observation_can_enable_phrasing_when_the_local_portrait_is_empty():
    role = {'id':'bea','label':'Bea'}
    biography = {'claims':[],'sections':[]}
    cards = [{'link':'a'*64,'observation':'b'*64,'facet':'public_mask','scope':'recurring_habit',
              'statement':'Bea uses teasing to make other people comfortable.'}]
    graph = SimpleNamespace(roles={'bea':role},source_presentations={},series_portrayal={'bea':cards},
                            discovery={'dialogue_turns':[]})
    actors = {'revision':cast_actor.REVISION,'profiles':{}}
    actor = Model([acoustic_reply(),{'gesture':'playful turns'}])
    cast_actor.complete(lambda:actor,[('bea',biography)],graph,actors,lambda *stage:None)
    proposal = cast_actor.inspect(role,biography,actors,series=cards)
    assert proposal['series_portrayal']['baseline_gesture']=='connected sweep'
    assert proposal['profile']['gesture']=='playful turns'


@pytest.mark.parametrize('brief', ['', 'Cast a stoic warrior.'])
def test_series_portrayal_chooses_phrasing_independently_of_the_vocal_body(brief):
    role = {'id':'fira','label':'Fira','brief':brief}
    biography = {'claims':[],'sections':[]}
    body = {'form':'siren','observation':'c'*64}
    cards = [{'link':'a'*64,'observation':'b'*64,'facet':'relationships','scope':'recurring_habit',
              'statement':'Fira brings distracted companions back to the task with brisk corrections.'}]
    graph = SimpleNamespace(roles={'fira':role},source_presentations={},discovery={'dialogue_turns':[]},
                            series_portrayal={'fira':cards},series_embodiment={'fira':body})
    ledger = {'revision':cast_actor.REVISION,'profiles':{}}
    actor = Model([acoustic_reply() | {'texture':'bright ringing edge',
                                      'gesture':'measured emphasis' if brief else 'connected sweep'},
                   {'gesture':'compact turns'}])
    cast_actor.complete(lambda:actor,[('fira',biography)],graph,ledger,lambda _:None)

    proposal = cast_actor.inspect(role,biography,ledger,series=cards,series_body=body,source_portrayal=True)
    assert len(actor.calls)==2
    assert proposal['series_portrayal']['observations']==[cards[0]['observation']]
    assert proposal['profile']['gesture']=='compact turns'
    assert cast_actor.PHRASING['compact turns'] in proposal['reference_direction']
    assert 'enchanting' not in proposal['reference_direction']
    assert proposal['embodiment']['portrayal_properties']=={'texture':'bright ringing edge'}
    assert cast_actor.body_properties({'revision':9,'body':{'name':'siren'}}, {})['gesture']=='connected sweep'


@pytest.mark.parametrize('form',['lich','minotaur','giant-demon'])
def test_compiled_actor_names_the_reviewed_form_in_new_plans(form):
    role = {'id':'envoy','label':'The envoy','brief':'Use a high-pitched speaking voice.'}
    biography = {'claims':[],'sections':[]}
    body = {'form':form,'observation':'c'*64}
    graph = SimpleNamespace(roles={'envoy':role},source_presentations={},discovery={'dialogue_turns':[]},
                            series_embodiment={'envoy':body})
    projection,_ = cast_actor.project(role,biography,series_body=body)
    fixed = cast_actor.fixed_properties(projection)
    design = {**acoustic_reply(),**cast_actor.body_properties(projection,fixed),'pitch':'high'}
    actor = Model([design])
    ledger = {'revision':cast_actor.REVISION,'profiles':{}}
    cast_actor.complete(lambda:actor,[('envoy',biography)],graph,ledger,lambda _:None)

    old = cast_actor.inspect(role,biography,ledger,series_body=body,source_portrayal=True)
    new = cast_actor.inspect(role,biography,ledger,series_body=body,source_portrayal=True,
                             name_actor_forms=True)
    assert old['status']==new['status']=='proposed'
    assert old['profile']==new['profile'] and new['profile']['pitch']=='high'
    assert new['reference_direction']==old['reference_direction'].replace(
        ' speaking voice',f' {form.replace("-", " ")} speaking voice',1)


@pytest.mark.parametrize(('body','form','frame','cue'),[
    ('minotaur','minotaur','minotaur','bovine bellow'),
    ('demon','demon','demon','uncanny hollow ring'),
    ('harpie','harpy','harpy','avian edge'),
    ('naga','naga','serpentine','breath-led hiss'),
    ('snake','snake','serpentine','breath-led hiss'),
    ('serpentine','serpentine','serpentine','breath-led hiss'),
])
def test_creature_frame_routes_accepted_actor_evidence(body,form,frame,cue):
    from audiobook.cast_embodiment import CREATURE_VOICE_FIT

    role = {'id':'mara','label':'Mara','brief':'Use a high-pitched speaking voice.'}
    claim = {'id':'form','statement':f'Mara is a {body}.','scope':'identity','facet':'embodiment',
             'basis':'narrator_assertion','stance':'asserted'}
    biography = {'claims':[claim],'sections':[]}
    graph = SimpleNamespace(roles={'mara':role},source_presentations={},discovery={'dialogue_turns':[]},
                            source_voice_fit=CREATURE_VOICE_FIT)
    projection,_ = cast_actor.project(role,biography,creature_frames=True)
    assert projection['body']=={'name':form,'sources':['form']}
    fixed = cast_actor.fixed_properties(projection)
    model = Model([{**acoustic_reply(),**cast_actor.body_properties(projection,fixed),
                    'pitch':'high','gesture':'compact turns'}])
    ledger = {'revision':cast_actor.REVISION,'profiles':{}}
    cast_actor.complete(lambda:model,[('mara',biography)],graph,ledger,lambda *_:None)
    result = cast_actor.inspect(role,biography,ledger,name_actor_forms=True,source_portrayal=True,
                                creature_frames=True,source_voice_fit=CREATURE_VOICE_FIT)
    assert result['voice_routes']['creature_frame']==frame
    assert result['embodiment']['name']==form
    assert result['profile']['pitch']=='high' and result['profile']['gesture']=='compact turns'
    assert cue in result['reference_direction']


@pytest.mark.parametrize(('narration','applies'),[
    ('Mara was a naga.',True),
    ('Mara was a naga in the play.',False),
    ('Mara was human.',False),
])
def test_creature_frame_respects_the_source_and_saved_rules(narration,applies):
    from audiobook.planner import RULES, plan

    doc = Document('The east gate','text','creature-frame-source',[
        Block('description',narration,{}),
        Block('turn','“Wait at the gate,” Mara said.',{}),
    ])
    plans = [plan(doc,{'full_cast':True},rule_revision=rules) for rules in ('faithful-337',RULES)]
    prior,current = plans
    assert [(row['text'],row['cast']['speaker'],row['cast']['reading_parts']) for row in prior['utterances']]==[
        (row['text'],row['cast']['speaker'],row['cast']['reading_parts']) for row in current['utterances']]
    actor = next(row['id'] for row in current['full_cast']['roles'] if row['label']=='Mara')
    old = prior['full_cast']['dossiers'][actor]
    new = current['full_cast']['dossiers'][actor]
    assert 'creature_frame' not in old.get('actor_proposal',{}).get('voice_routes',{})
    assert (new.get('actor_proposal',{}).get('voice_routes',{}).get('creature_frame')=='serpentine')==applies
    if applies:
        assert new['form_evidence'][0]['value']=='naga'
        assert 'breath-led hiss' in new['actor_proposal']['reference_direction']


def test_creature_cue_yields_to_an_explicit_acoustic_property():
    neutral = 'Use a clear, front-focused resonance. Use a slight Spanish accent.'
    direction = cast_actor.reference_direction({},'demon',neutral,creature_frames=True,
                                               explicit_voice_properties={'resonance'})['reference_direction']
    assert direction.endswith(neutral)
    assert 'coarse undertone' in direction
    assert 'hollow ring' not in direction


def test_voice_contrast_keeps_durable_identity_and_revises_open_choices():
    role,biography = character()
    second = {'id':'lee','label':'Lee'}
    projections = {'bea':cast_actor.project(role,biography)[0],
                   'lee':cast_actor.project(second,{'claims':[],'sections':[]})[0]}
    base = acoustic_reply()
    accent = {'accent':'Use light Polish influence in English.',
              'accent_authority':'speech_history','accent_claims':['origin']}
    ledger = {'profiles':{'bea':{'design':{**base,**accent,'habits':[]}},
                          'lee':{'design':{**base,**cast_actor.editorial_pronunciation(),'habits':[]}}}}
    turns = [{'speaker':'bea','scene':1,'parts':[{'block':'a'}]},
             {'speaker':'lee','scene':1,'parts':[{'block':'b'}]}]
    analysis = SimpleNamespace(discovery={'dialogue_turns':turns},block_order={'a':0,'b':1})
    model = Model([{'choice':'texture:springy and light'},{'choice':'keep'}])
    cast_actor.separate(lambda:model,projections,analysis,ledger,lambda _:None)
    new = ledger['contrasts']['bea']['design']
    assert new['texture']=='springy and light' and new['gesture']==base['gesture']
    assert {key:new[key] for key in accent}==accent
    assert {name for name in new if new[name]!=ledger['profiles']['bea']['design'][name]}=={'texture'}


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


@pytest.mark.parametrize(('prompt','response','later','years'),[
    ('She’s like five!', 'I’m nine, sir!', '',9),
    ('How old are you?', 'I’m twelve.', '',12),
    ('You’re about twelve.', 'I am thirteen!', '',13),
    ('Tell me about yourself.', 'I am nine years old.', '',9),
    ('Which position are you?', 'I’m nine.', '',None),
    ('How old are you?', 'I’m nine points ahead.', '',None),
    ('How old are you?', 'I’m nine.', 'Five years later, she returned.',None),
    ('How old are you?', 'I’m nine.', '“I am fourteen years old,” said Mina.',None),
    ('How old are you?', 'I’m nine.', '“I am twenty years old,” said Mina.',None),
])
def test_casting_keeps_exact_age_from_owned_dialogue(prompt,response,later,years):
    from audiobook.core import Block, Document
    from audiobook.planner import plan

    blocks = [
        Block('ask',f'“{prompt}” said Luis.',{}),
        Block('answer',f'“{response}” said Mina.',{}),
    ]
    if later:
        blocks.extend((Block('time',later,{}),Block('after','“I remember,” said Mina.',{})))
    doc = Document('Growing up','text','edition',blocks)
    before = plan(doc,{'full_cast':{}},rule_revision='faithful-360')
    revised = plan(doc,{'full_cast':{}})
    cast = revised['full_cast']
    assert before['full_cast']['quotation_fragments']==cast['quotation_fragments']
    assert [(u['text'],u['cast']['speaker']) for u in before['utterances']]==[
        (u['text'],u['cast']['speaker']) for u in revised['utterances']]
    role, = (row['id'] for row in cast['roles'] if row['label']=='Mina')
    dossier = cast['dossiers'][role]
    proposal = dossier['actor_proposal']
    if years is None:
        assert 'reported_age' not in proposal
        return
    witness, = proposal['reported_age']['evidence']
    assert proposal['reported_age']['years']==years
    assert witness['basis']=='self_report' and witness['source']['block']=='answer'
    assert witness['source']['text']==f'“{response}”'
    if 'years old' not in response:
        assert witness['related_sources'][0]['text']==f'“{prompt}”'
    projection,_ = cast_actor.project({'id':role,'label':'Mina'},{'claims':[],'sections':[]},source_age=True,
                                      narration=dossier['voice_fit_evidence'])
    assert projection['reported_age_years']==years
    assert cast_actor.fixed_properties(projection)['age']['value']==('teenage' if years>=13 else 'child')
    expected = {'9':'nine','12':'twelve','13':'thirteen'}[str(years)]
    assert expected+'-year-old' in proposal['reference_direction']


def test_unsigned_age_estimate_can_supply_context_without_changing_its_speaker():
    from audiobook.core import Block, Document
    from audiobook.planner import plan

    doc = Document('Growing up','text','edition',[
        Block('guess','“She’s like five!”',{}),
        Block('answer','“I’m nine, sir!” shouted Mina.',{}),
    ])
    cast = plan(doc,{'full_cast':{}})['full_cast']
    estimate,answer = cast['quotation_fragments']
    assert estimate['speaker'] is None
    assert cast['dossiers'][answer['speaker']]['actor_proposal']['reported_age']['years']==9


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


@pytest.mark.parametrize('scope', ['event','temporary_state','narrative_phase','recurring_habit','identity'])
def test_saved_biographies_apply_current_topic_evidence_scope(scope):
    from audiobook import cast_persona

    character = {'id':'bea','label':'Bea'}
    claims = {
        'reaction':{'id':'reaction','role':'bea','statement':'Bea raised her voice once during the argument.',
                    'scope':scope,'basis':'narrator_assertion','stance':'asserted',
                    'facet':'public_mask','support':[]},
        'relationship':{'id':'relationship','role':'bea','statement':'Bea comforts Lia after the argument.',
                        'scope':'event','basis':'narrator_assertion','stance':'asserted',
                        'facet':'relationships','support':[]},
    }
    persona = {'claims':list(claims),'character':'Bea','verdicts':['supported','supported'],'sections':[
        {'topic':'public_mask','text':'Bea presents herself as forceful.','claims':['reaction']},
        {'topic':'relationships','text':'Bea comforts Lia after the argument.','claims':['relationship']},
    ]}
    evidence = {'bea':{'claims':claims,'evidence':{},'unresolved':[],'review':{}}}
    saved = {'persona_revision':23,'personas':{'bea':{'source':persona}}}

    legacy = dict(cast_persona.biographies(evidence,saved))['bea']
    current = dict(cast_persona.biographies(evidence,{**saved,'persona_revision':24}))['bea']
    assert legacy['sections']==persona['sections']
    assert {claim['id'] for claim in current['claims']}==claims.keys()
    projection,_ = cast_actor.project(character,current)
    if scope in ('event','temporary_state'):
        assert current['sections']==persona['sections'][1:]
        assert current['unresolved']==[{'reason':'biography_scope_changed','topic':'public_mask','claims':['reaction']}]
        assert 'public_mask' not in {section['topic'] for section in projection['portrayal']}
    else:
        assert current['sections']==persona['sections']
        assert not current['unresolved']


@pytest.mark.parametrize('linked_volume', [False,True])
def test_actor_keeps_its_reference_recipe_when_only_persona_replay_changes(linked_volume):
    from audiobook.cast_reference import reference_recipes

    role,biography = character()
    trait = {'id':'trait','statement':'Bea habitually reassures people before a difficult task.',
             'scope':'recurring_habit','basis':'narrator_assertion','stance':'asserted','facet':'relationships'}
    biography['claims'].append(trait)
    biography['sections'] = [{'topic':'archetype','text':trait['statement'],'claims':['trait']}]
    biography['persona_revision'] = cast_persona.REVISION-1
    cards = []
    if linked_volume:
        cards.append({'link':'a'*64,'observation':'b'*64,'facet':'relationships',
                      'scope':'recurring_habit','statement':trait['statement']})
        biography['sections'][0]['series_observations'] = [cards[0]['observation']]
    projection,_ = cast_actor.project(role,biography)
    design = {**acoustic_reply(),**cast_actor.editorial_pronunciation(),'habits':[]}
    entry = {'input_sha256':key(projection),'design':design}
    if linked_volume:
        entry['series_gesture'] = {'input_sha256':key([entry['input_sha256'],cards,design['gesture']]),
                                   'gesture':'lightly release endings'}
    ledger = {'revision':cast_actor.REVISION,'profiles':{'bea':entry}}
    analysis = SimpleNamespace(roles={'bea':role},source_presentations={},discovery={'dialogue_turns':[]},
                               series_portrayal={'bea':cards} if cards else {})
    before = cast_actor.inspect(role,biography,ledger,series=cards)
    current = {**biography,'persona_revision':cast_persona.REVISION}
    settings = {'settings':{'parallel':1}}

    def no_model():
        pytest.fail('A biography replay revision acquired a model for the same casting evidence.')

    cast_actor.complete(no_model,[('bea',current)],analysis,ledger,lambda _:None)
    after = cast_actor.inspect(role,current,ledger,series=cards)
    assert after==before
    if linked_volume:
        assert after['profile']['gesture']=='lightly release endings'
    assert ledger['profiles']['bea']['input_sha256']==entry['input_sha256']
    assert reference_recipes(settings,{'bea':before})==reference_recipes(settings,{'bea':after})

    corrected = {**current,'sections':[]}
    assert cast_actor.inspect(role,corrected,ledger)['status']=='needs_refresh'
    old_projection,_ = cast_actor.project(role,{**biography,'persona_revision':11})
    legacy = {**ledger,'profiles':{'bea':{**entry,'input_sha256':key(old_projection)}}}
    assert cast_actor.inspect(role,current,legacy)['status']=='needs_refresh'


@pytest.mark.parametrize('revision,reuse', [
    (cast_persona.WRITING_REVISION-1,False),(cast_persona.WRITING_REVISION,True)])
def test_dossier_upgrade_reuses_the_writer_only_for_replay_changes(revision,reuse,monkeypatch):
    from audiobook import cast_analysis, cast_claims

    # Exercise a replay-only upgrade even when the current release is itself a
    # writer change and has no older compatible replay revision.
    monkeypatch.setattr(cast_persona,'REVISION',cast_persona.WRITING_REVISION+1)

    reviewed = {'claims':[],'sections':[],'verdicts':[]}
    saved = {'bea':{'reviewed':reviewed,'incomplete':{'claims':[],'error':'local_text_reply'}}}
    ledger = {'revision':cast_claims.REVISION,'persona_revision':revision,'packets':{},
              'personas':saved,'complete':True}
    receipt = {'dossier':ledger,'actors':{'complete':True},'scenes':{'complete':True}}
    analysis = Analysis(Document('Quiet','text','quiet',[Block('body','A quiet room.',{})]),{})
    cast_analysis.complete_dossiers(lambda:pytest.fail('The empty cast needs no model.'),
                                    analysis,[],receipt,lambda *args:None)
    assert ledger['persona_revision']==cast_persona.REVISION
    assert ledger['personas']==({'bea':{'reviewed':reviewed}} if reuse else {})
    assert ledger['complete']
    assert not receipt['actors']['complete'] and not receipt['scenes']['complete']


def test_writer_upgrade_archives_old_paragraphs_and_is_idempotent():
    from copy import deepcopy
    from audiobook import cast_analysis,cast_claims

    saved={'mira':{'old':{'claims':['pride'],'character':'Mira',
                         'sections':[{'topic':'disposition','text':'Mira protects her pride.',
                                      'claims':['pride']}],'verdicts':['supported']}}}
    before=deepcopy(saved)
    ledger={'revision':cast_claims.REVISION,'persona_revision':cast_persona.WRITING_REVISION-1,
            'packets':{},'personas':saved,'complete':True}
    receipt={'dossier':ledger,'actors':{'complete':True},'scenes':{'complete':True}}
    graph=Analysis(Document('Quiet','text','quiet',[Block('body','A quiet room.',{})]),{})
    acquire=lambda:pytest.fail('An empty source must not acquire a model.')
    for _ in range(2):
        cast_analysis.complete_dossiers(acquire,graph,[],receipt,lambda *_:None)
    assert not ledger['personas'] and ledger['persona_revision']==cast_persona.REVISION
    assert ledger['persona_history']==[{'revision':cast_persona.WRITING_REVISION-1,'personas':before}]
    assert saved==before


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


def test_biography_splits_response_topics_when_the_reply_is_truncated():
    from audiobook.local_text import CompletionLimit

    common = {'scope':'identity','basis':'narrator_assertion','stance':'asserted'}
    claims = {
        'bond':{**common,'facet':'relationships','statement':'Bea treats her apprentice Lia with patience.'},
        'voice':{**common,'facet':'speech_behavior','statement':'Bea normally speaks softly.'},
    }
    first = {'topic':'relationships','text':claims['bond']['statement'],'claims':['c1']}
    second = {'topic':'speech_behavior','text':claims['voice']['statement'],'claims':['c2']}

    class Replies:
        def __init__(self):
            self.requests = []

        def decide(self,messages,schema,limit):
            topics = schema['properties']['sections']['items']['properties']['topic']['enum']
            self.requests.append((topics,json.loads(messages[1]['content'])))
            if len(topics)==2:
                raise CompletionLimit()
            return {'sections':[first if topics==['relationships'] else second]},{'topics':topics}

    runtime = Replies()
    sections,receipt = cast_persona.write(runtime,{'bea':'Bea'},'bea',claims,
                                          topics=('relationships','speech_behavior'))
    assert sections==[{**first,'claims':['bond']},{**second,'claims':['voice']}]
    assert [topics for topics,_ in runtime.requests]==[['relationships','speech_behavior'],['relationships'],['speech_behavior']]
    assert all(state==runtime.requests[0][1] for _,state in runtime.requests)
    assert receipt['completion_limit_retry']==[{'topics':['relationships']},{'topics':['speech_behavior']}]


def test_biography_keeps_claim_links_out_of_the_prose_used_for_casting():
    voice = {'id':'voice','scope':'identity','basis':'narrator_assertion','stance':'asserted',
             'facet':'speech_behavior','statement':'Bea normally speaks softly.','support':[]}
    habits = {**voice,'id':'habits','statement':'Bea makes up radio callsigns, such as Calm Two (c2).'}
    claims = {'voice':voice,'habits':habits}
    raw = 'Bea speaks softly and invents radio callsigns (c1, c2). One example is Calm Two (c2).'
    expected = 'Bea speaks softly and invents radio callsigns. One example is Calm Two (c2).'
    model = Model([{'sections':[{'topic':'speech_behavior','text':raw,'claims':['c1','c2']}]}])
    fresh,_ = cast_persona.write(model,{'bea':'Bea'},'bea',claims,topics=('speech_behavior',))
    assert fresh==[{'topic':'speech_behavior','text':expected,'claims':['voice','habits']}]

    saved = {'claims':list(claims),'sections':[{**fresh[0],'text':raw}],'verdicts':['supported']}
    ledger = {'persona_revision':cast_persona.REVISION,'personas':{'bea':{'saved':saved}}}
    evidence = {'bea':{'claims':claims,'evidence':{},'review':{},'unresolved':[]}}
    biography = dict(cast_persona.biographies(evidence,ledger))['bea']
    projection,_ = cast_actor.project({'id':'bea','label':'Bea'},biography)
    assert biography['sections']==projection['portrayal']==fresh
    assert saved['sections'][0]['text']==raw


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
                                  'portrayal_properties':{'texture':'weathered grain'}}
    assert result['profile']['gesture']=='compact turns'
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
    assert result['profile']=={'texture':'weathered grain'}
    assert result['embodiment']['name']=='sand-fairy'
    witness, = result['source_evidence'].values()
    assert witness['text']=='Sira was an ancient sand fairy'


@pytest.mark.parametrize(('introduction','start','supported'),[
    ('Then the minotaur opened its mouth.',0,True),
    ('Then the giant demon spoke:',0,True),
    ('Then the minotaur opened its mouth.',5,False),
    ('“Then the minotaur opened its mouth.”',0,False),
    ('Then the child imagined a minotaur.',0,False),
])
def test_reviewed_whole_turn_can_carry_a_narrated_fantasy_form(introduction,start,supported):
    from audiobook import cast_claims, cast_evidence, planner
    from audiobook.dialogue_identity import for_rules

    dialogue = 'THIS IS MY HOME.'
    doc = Document('The gate','text','edition',[
        Block('intro',introduction,{}), Block('turn',dialogue,{}),
    ])
    settings = {'source_sha256':doc.source_sha256,'roles':{'speaker':{'label':'Oren'}},'spans':[
        {'block':'turn','start':start,'end':len(dialogue),'speaker':'speaker',
         'expected_source_sha256':digest(dialogue[start:].encode()),'reason':'Reviewed speech'},
    ]}
    previous = planner.plan(doc,{'full_cast':settings},rule_revision='faithful-333')
    current = planner.plan(doc,{'full_cast':settings})
    project = lambda plan: [(row['text'],row['cast']['speaker'],row['cast']['reading_parts'])
                            for row in plan['utterances']]
    assert project(previous)==project(current)
    assert previous['full_cast']['quotation_fragments']==current['full_cast']['quotation_fragments']
    before = previous['full_cast']['dossiers']['speaker']['actor_proposal']
    dossier = current['full_cast']['dossiers']['speaker']
    assert dossier['actor_proposal']['status']=='needs_refresh'
    after = dossier['source_actor_proposal']
    assert 'embodiment' not in before
    if not supported:
        assert after==before
        return
    body = 'minotaur' if 'minotaur' in introduction else 'giant-demon'
    assert after['voice_routes']['embodiment']==body
    assert {row['block'] for row in after['source_evidence'].values()}=={'intro','turn'}
    graph = Analysis(doc,settings,identity_revision=for_rules(planner.RULES),
                     source_voice_fit=planner.CAST_SOURCE_VOICE_FIT[planner.RULES])
    packets = list(cast_evidence.packets(graph,4096,role_evidence_revision=cast_evidence.ROLE_EVIDENCE_REVISION))
    claims = cast_claims.accepted(packets,{'revision':cast_claims.REVISION,'packets':{}})['speaker']['claims']
    assert any(row.get('source_observation')=={'body':body} for row in claims.values())


@pytest.mark.parametrize(('tail','expected'),[
    ('The voice that emerged was mangled, so deep the room seemed to shake.',True),
    ('The voice that emerged was deep and gravelly.',True),
    ('The voice that emerged was deep and rough for a moment.',False),
    ('“The voice that emerged was deep and gravelly,” she said.',False),
])
def test_linked_description_of_the_voice_keeps_the_narrated_sound(tail,expected):
    from audiobook import cast_analysis, cast_claims, planner
    from audiobook.dialogue_identity import for_rules

    speech = 'THIS IS MY HOME.'
    doc = Document('The gate','text','edition',[
        Block('intro','Then the minotaur opened its mouth.',{}),
        Block('turn',speech,{}), Block('voice',tail,{}),
    ])
    role = 'speaker'
    config = {'source_sha256':doc.source_sha256,'roles':{role:{'label':'Oren'}},'spans':[
        {'block':'turn','start':0,'end':len(speech),'speaker':role,
         'expected_source_sha256':digest(speech.encode()),'reason':'Reviewed speech'},
    ]}
    before = planner.plan(doc,{'full_cast':config},rule_revision='faithful-334')
    after = planner.plan(doc,{'full_cast':config})
    assert before['utterances']==[{k:v for k,v in u.items() if k!='source_parts'} for u in after['utterances']]
    prior = before['full_cast']['dossiers'][role]['actor_proposal']
    dossier = after['full_cast']['dossiers'][role]
    assert dossier['actor_proposal']['status']=='needs_refresh'
    current = dossier['source_actor_proposal']
    assert current['embodiment']['name']==prior['embodiment']['name']=='minotaur'
    if not expected:
        directions = {'reference_direction','voice_routes'}
        assert {key:value for key,value in current.items() if key not in directions}=={
            key:value for key,value in prior.items() if key not in directions}
        assert current['voice_routes']=={**prior['voice_routes'],'creature_frame':'minotaur'}
        assert 'bovine bellow' in current['reference_direction']
        return
    assert current['profile']['pitch']=='low'
    assert current['profile']['texture']=='dense rough edge'
    assert 'controlled rough edge' in current['reference_direction']
    previous = planner.plan(doc,{'full_cast':config},rule_revision='faithful-396')
    previous_proposal = previous['full_cast']['dossiers'][role]['actor_proposal']
    assert 'reference_register' not in previous_proposal
    if 'so deep' in tail:
        register = current['reference_register']
        assert register['pitch']=='low' and register['degree']=='very'
        assert [source['block'] for source in register['sources']]==['voice']
        assert current['reference_direction'].startswith('Use a very low speaking register. ')
        assert 'Use low pitch.' not in current['reference_direction']
    else:
        assert current==previous_proposal
    graph = Analysis(doc,config,identity_revision=for_rules(planner.RULES),
                     source_voice_fit=planner.CAST_SOURCE_VOICE_FIT[planner.RULES])
    packets = list(cast_analysis.dossier_packets(graph,{'profile':None,'role_evidence_revision':37}))
    ledger = {'revision':cast_claims.REVISION,'persona_revision':cast_persona.REVISION,'packets':{},'personas':{}}
    dossier = cast_analysis.accepted_dossier_evidence(graph,packets,ledger)[role]
    biography = dict(cast_persona.biographies({role:dossier},ledger))[role]
    projection,_ = cast_actor.project(graph.roles[role],biography)
    fixed = cast_actor.fixed_properties(projection)
    assert fixed['pitch']['value']=='low' and fixed['texture']['value']=='dense rough edge'
    for field in ('pitch','texture'):
        claim, = fixed[field]['sources']
        assert {dossier['evidence'][part['evidence']]['source']['block']
                for part in dossier['claims'][claim]['witnesses']}=={'intro','turn','voice'}


@pytest.mark.parametrize('brief', ['', 'Use a low voice for this edition.'])
def test_named_register_degree_reaches_an_enhanced_actor_and_respects_edition_direction(brief):
    from audiobook import planner
    from audiobook.dialogue_identity import for_rules

    role = {'id':'bea','label':'Bea',**({'brief':brief} if brief else {})}
    biography = {'sections':[],'claims':[]}
    doc = Document('The station','text','edition',[
        Block('narration','Bea had a very high-pitched voice.',{}),
    ])
    config = {'roles':{'bea':{name:value for name,value in role.items() if name!='id'}},
              'source_sha256':doc.source_sha256}
    graph = Analysis(doc,config,identity_revision=for_rules(planner.RULES),
                     source_voice_fit=planner.CAST_SOURCE_VOICE_FIT[planner.RULES])
    projection,_ = cast_actor.project(role,biography)
    actor = Model([acoustic_reply() | {'pitch':'low'}])
    profile,_ = cast_actor.request(actor,projection,accent=cast_actor.editorial_pronunciation())
    ledger = {'revision':cast_actor.REVISION,'profiles':{'bea':{'input_sha256':key(projection),'design':profile}}}
    proposal = cast_actor.inspect(role,biography,ledger,register_descriptions=graph.named_descriptions['bea'])
    if brief:
        assert proposal['profile']['pitch']=='low'
        assert 'reference_register' not in proposal
    else:
        assert proposal['profile']['pitch']=='high'
        assert proposal['reference_direction'].startswith('Use a very high speaking register. ')
        assert proposal['reference_register']['sources'][0]['text']=='Bea had a very high-pitched voice'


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
    from audiobook.cast_analysis import actor_source_fit
    from audiobook.planner import CAST_SOURCE_VOICE_FIT, RULES

    role,biography = character()
    claim = biography['claims'][0]
    biography['claims'] = [{**claim,'statement':statement,'id':f'origin-{index}'}
                            for index,statement in enumerate(statements)]
    planner = SimpleNamespace(source_voice_fit=CAST_SOURCE_VOICE_FIT[RULES])
    fit = actor_source_fit(planner,{'role_evidence_revision':27})
    projection,_ = cast_actor.project(role,biography,source_voice_fit=fit)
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


@pytest.mark.parametrize(('detail','explicit_texture'),[
    ('The voice that emerged was deep and gravelly.',True),
    ('The voice that emerged was deep and gravelly for a moment.',False),
])
def test_native_creature_turn_supplies_its_narrated_form_and_voice(detail,explicit_texture):
    from audiobook import cast_claims, cast_evidence, planner
    from audiobook.dialogue_identity import for_rules

    doc = Document('The gate','epub','native-creature-form',[
        Block('identity','“It says, Oren the Minotaur—classification—Monster Knight!”',{}),
        Block('opening','Then the minotaur opened its mouth.',{}),
        Block('speech','I KNOW WHY YOU HAVE COME.',{}),
        Block('detail',detail,{}),
        Block('listener','“Wait,” said Mara.',{}),
    ])
    before,after = [planner.plan(doc,{'full_cast':True},rule_revision=revision)
                    for revision in ('faithful-424','faithful-425')]
    def reading(result):
        return [(u['text'],u['cast']['speaker'],u['cast']['reading_parts']) for u in result['utterances']]

    assert reading(before)==reading(after)
    role, = [r['id'] for r in after['full_cast']['roles'] if r['label']=='Oren']
    assert 'embodiment' not in before['full_cast']['dossiers'][role]['actor_proposal']
    proposal = after['full_cast']['dossiers'][role]['actor_proposal']
    assert proposal['embodiment']['name']=='minotaur'
    assert proposal['voice_routes']['creature_frame']=='minotaur'
    assert {'opening','speech'} <= {part['block'] for part in proposal['source_evidence'].values()}
    graph = Analysis(doc,{},identity_revision=for_rules('faithful-425'),
                     source_voice_fit=planner.CAST_SOURCE_VOICE_FIT['faithful-425'])
    packets = list(cast_evidence.packets(graph,4096,role_evidence_revision=cast_evidence.ROLE_EVIDENCE_REVISION))
    claims = cast_claims.accepted(packets,{'revision':cast_claims.REVISION,'packets':{}})[role]['claims']
    assert any(claim.get('source_observation')=={'body':'minotaur'} for claim in claims.values())
    if explicit_texture:
        assert proposal['profile']['pitch']=='low'
        assert proposal['profile']['texture']=='dense rough edge'
        assert 'controlled rough edge' in proposal['reference_direction']
    else:
        assert proposal['profile']['texture']=='warm fine grain'
        assert 'bovine bellow' in proposal['reference_direction']
