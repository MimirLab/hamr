"""Creative portraits can hear attributed lines independently of extracted facts."""
from copy import deepcopy
from types import SimpleNamespace

from audiobook import cast_actor,cast_dialogue_context,cast_imagination
from audiobook.core import digest
from audiobook.full_cast import Analysis
from audiobook.intake import inspect_source


def test_source_samples_follow_manual_ownership_and_exclude_reporting_prose(tmp_path):
    source=tmp_path/'scene.txt'
    source.write_text('“I brought the red kite for you,” Ada said.\n\n'
                      '“We can fly it after lunch,” Ben replied.',encoding='utf-8')
    doc=inspect_source(source);original=Analysis(doc,{})
    ada=next(role for role,row in original.roles.items() if row['label']=='Ada')
    ben=next(role for role,row in original.roles.items() if row['label']=='Ben')
    quote=next(row for row in original.discovery['quotation_fragments'] if row['speaker']==ada)
    part=quote['parts'][0];block=original.blocks[part['block']]
    graph=Analysis(doc,{'roles':{ada:{'label':'Ada'},ben:{'label':'Ben'}},
        'spans':[{**part,'speaker':ben,'reason':'The reviewed first line is Ben.',
        'expected_source_sha256':digest(block.source[part['start']:part['end']].encode())}]})
    rows=cast_dialogue_context.samples(graph,{ada,ben})
    assert rows[ada]=={'occurrences':0,'samples':[]}
    assert len(rows[ben]['samples'])==2
    assert all('Ada said' not in row['words'] and 'Ben replied' not in row['words']
               for row in rows[ben]['samples'])
    for row in rows[ben]['samples']:
        part=row['source'];text=graph.blocks[part['block']].source[part['start']:part['end']]
        assert text==row['words'] and digest(text.encode())==part['sha256']


def test_dialogue_budget_grows_with_presence_and_spreads_across_scenes():
    rows=[{'words':f'At station {n} we discuss '+word+' and decide how to proceed.',
           'chapter':f'chapter-{n//2}','scene':n,'source':{'block':str(n)}}
          for n,word in enumerate(('dragons','gardens','spaceships','laughter','bridges','dancing',
                                   'secrets','mountains','dinners','sisters','castles','mechanics')*10)]
    sparse=cast_dialogue_context.select(rows[:1]);frequent=cast_dialogue_context.select(rows)
    assert sparse['occurrences']==1 and len(sparse['samples'])==1
    assert frequent['occurrences']==120 and 1<len(frequent['samples'])<=10
    assert len({row['scene'] for row in frequent['samples']})==len(frequent['samples'])
    assert sum(len(row['words']) for row in frequent['samples'])<=1800


def test_hidden_and_shared_words_are_not_single_character_context():
    text='Hidden secret words. Both people answer together. Public clear words.'
    shared=text.index('Both');public=text.index('Public')
    block=SimpleNamespace(id='b',source=text,role='body',issue=None,chapter='scene',
        locator={'inline_semantics':[{'kind':'hidden','source_start':0,'source_end':shared}]})
    spans=[{'start':0,'end':shared,'speaker':'ada','basis':'manual'},
           {'start':shared,'end':public,'speaker':'ada','shared_dialogue':{'members':['ada','ben']}},
           {'start':public,'end':len(text),'speaker':'ada','basis':'manual'}]
    graph=SimpleNamespace(roles={'ada':{'label':'Ada'}},blocks={'b':block},source_spans=lambda _:spans,discovery={})
    result=cast_dialogue_context.samples(graph,{'ada'})['ada']
    assert result['occurrences']==1
    assert result['samples'][0]['words']==text[public:]


def test_unverified_model_assignment_does_not_feed_a_character_portrait():
    text='These guessed words must not become a personality cue.'
    block=SimpleNamespace(id='b',source=text,role='body',issue=None,chapter='scene',locator={})
    graph=SimpleNamespace(roles={'ada':{'label':'Ada'}},blocks={'b':block},discovery={},
        source_spans=lambda _:[{'start':0,'end':len(text),'speaker':'ada','basis':'enhanced_cast'}])
    assert cast_dialogue_context.samples(graph,{'ada'})['ada']=={'occurrences':0,'samples':[]}


def test_frequent_character_speech_reaches_portrait_without_becoming_a_fact(tmp_path):
    source=tmp_path/'scene.txt'
    source.write_text('“I am only teasing you, old friend,” Ada said.\n\n'
                      '“Try being kind for once,” Ben said.\n\n'
                      '“Give me that crown and watch me dance,” Ada said.',encoding='utf-8')
    graph=Analysis(inspect_source(source),{})
    rid=next(role for role,row in graph.roles.items() if row['label']=='Ada')
    actors={'revision':cast_actor.REVISION,'creative_casting_revision':1,'profiles':{}}
    bios={rid:{'claims':[],'sections':[]}}
    before=deepcopy(bios)
    assembled=cast_actor.voice_biographies(graph,bios.copy(),actors=actors)[rid]
    assert bios==before
    assert len(assembled['casting_dialogue']['samples'])==2
    projection,_=cast_actor.project(graph.roles[rid],assembled,casting_inference=True)
    prepared=cast_imagination.material(graph.roles[rid],assembled,projection,
                                       dialogue=assembled['casting_dialogue'])
    assert prepared['state']['character_material']=={}
    assert all('Ben' not in row['words'] for row in prepared['state']['character_dialogue'])
    assert any('crown' in row['words'] for row in prepared['state']['character_dialogue'])
    assert all(row['speaker']=='Ada' for row in prepared['state']['character_dialogue'])
    changed=cast_imagination.material(graph.roles[rid],assembled,projection,
                                     dialogue={'occurrences':0,'samples':[]})
    assert prepared['input_sha256']!=changed['input_sha256']


def test_long_excerpt_remains_exact_and_legacy_casts_do_not_opt_in(tmp_path):
    source=tmp_path/'scene.txt'
    source.write_text('“'+('carefully repeated words '*30)+'” Ada said.',encoding='utf-8')
    graph=Analysis(inspect_source(source),{})
    rid=next(role for role,row in graph.roles.items() if row['label']=='Ada')
    row,=cast_dialogue_context.samples(graph,{rid})[rid]['samples']
    assert len(row['words'])<=240
    part=row['source']
    assert graph.blocks[part['block']].source[part['start']:part['end']]==row['words']
    bio={rid:{'claims':[],'sections':[]}}
    legacy={'revision':cast_actor.REVISION,'profiles':{}}
    assert cast_actor.voice_biographies(graph,bio.copy(),inference=False,actors=legacy)==bio
