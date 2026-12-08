"""Coverage of brief and expanded source speech in creative character input."""
from copy import deepcopy
from math import isqrt

from audiobook import cast_actor,cast_dialogue_context,cast_imagination
from audiobook.full_cast import Analysis
from audiobook.intake import inspect_source


def line(index, *, brief=False, context=0):
    words=f'Quick{index} reply.' if brief else f'At station{index} we examine mechanism{index} and explain its unusual operation in detail.'
    return {'words':words,'chapter':f'chapter{index}','scene':index,
            'surrounding_context':{'before':'x'*context},
            'source':{'block':str(index),'start':0,'end':len(words)}}


def assert_budget(rows,result):
    assert result['occurrences']==len(rows)
    assert len(result['samples'])<=min(10,2+isqrt(len(rows)))
    assert sum(len(r['words'])+sum(map(len,r.get('surrounding_context',{}).values()))
               for r in result['samples'])<=min(1800,400+160*isqrt(len(rows)))
    assert all(r in rows for r in result['samples'])


def test_brief_reactions_survive_among_long_explanations():
    rows=[line(i) for i in range(24)]+[line(i,brief=True) for i in range(24,32)]
    before=deepcopy(rows)
    result=cast_dialogue_context.select(rows)
    assert any(len(r['words'].split())<4 for r in result['samples'])
    assert any(len(r['words'].split())>=4 for r in result['samples'])
    assert len({r['scene'] for r in result['samples']})==len(result['samples'])
    assert rows==before
    assert_budget(rows,result)


def test_terse_character_is_not_represented_only_by_rare_monologues():
    rows=[line(i,brief=True) for i in range(60)]+[line(i) for i in range(60,70)]
    result=cast_dialogue_context.select(rows)
    short=sum(len(r['words'].split())<4 for r in result['samples'])
    assert short>len(result['samples'])-short>0
    assert_budget(rows,result)


def test_rare_brief_style_gets_a_slot_without_duplicating_it():
    rows=[line(i) for i in range(60)]+[line(60,brief=True)]
    result=cast_dialogue_context.select(rows)
    assert sum(len(r['words'].split())<4 for r in result['samples'])==1
    assert_budget(rows,result)


def test_many_brief_lines_in_one_scene_do_not_outweigh_the_rest_of_the_book():
    brief=[{**line(i,brief=True),'chapter':'one-event','scene':1} for i in range(60)]
    rows=brief+[line(i) for i in range(60,70)]
    result=cast_dialogue_context.select(rows)
    short=sum(len(r['words'].split())<4 for r in result['samples'])
    assert 1<=short<=2
    assert len({(r['chapter'],r['scene']) for r in result['samples']})>=8
    assert_budget(rows,result)


def test_repetition_does_not_turn_one_answer_into_most_of_the_context():
    repeated=line(1,brief=True)
    rows=[deepcopy(repeated) for _ in range(100)]+[line(i) for i in range(2,12)]
    result=cast_dialogue_context.select(rows)
    assert sum(r['words']==repeated['words'] for r in result['samples'])==1
    assert len({r['words'].casefold() for r in result['samples']})==len(result['samples'])
    assert_budget(rows,result)


def test_sparse_mixed_role_keeps_both_affordable_lines():
    rows=[line(0),line(1,brief=True)]
    result=cast_dialogue_context.select(rows)
    assert len(result['samples'])==2
    assert_budget(rows,result)


def test_context_cost_is_reserved_for_an_unrepresented_style():
    # Two longer lines would leave too little of the720-character budget.
    # A brief response plus either longer line fits; preserve both styles.
    rows=[line(i,context=185) for i in range(3)]+[line(3,brief=True,context=250)]
    result=cast_dialogue_context.select(rows)
    assert any(len(r['words'].split())<4 for r in result['samples'])
    assert any(len(r['words'].split())>=4 for r in result['samples'])
    assert_budget(rows,result)


def test_an_unaffordable_pair_never_forces_overflow_or_truncation():
    rows=[line(0,context=430),line(1,brief=True,context=80)]
    result=cast_dialogue_context.select(rows)
    assert len(result['samples'])==1
    assert_budget(rows,result)


def test_brief_owned_words_reach_creative_material_without_becoming_a_fact(tmp_path):
    path=tmp_path/'scene.txt'
    path.write_text('“Boo!” Ada said.\n\n'
                    '“I am explaining the elaborate workings of the instrument,” Ada said.',encoding='utf-8')
    graph=Analysis(inspect_source(path),{})
    rid=next(k for k,v in graph.roles.items() if v['label']=='Ada')
    ledger={'revision':cast_actor.REVISION,'creative_casting_revision':1,'profiles':{}}
    original={rid:{'claims':[],'sections':[]}}
    bio=cast_actor.voice_biographies(graph,deepcopy(original),actors=ledger)[rid]
    projection,_=cast_actor.project(graph.roles[rid],bio,casting_inference=True)
    prepared=cast_imagination.material(graph.roles[rid],bio,projection,dialogue=bio['casting_dialogue'])
    assert len(prepared['state']['character_dialogue'])==2
    assert any('Boo!' in r['words'] for r in prepared['state']['character_dialogue'])
    assert prepared['state']['character_material']=={}
    assert original=={rid:{'claims':[],'sections':[]}}
    legacy=cast_imagination.material(graph.roles[rid],original[rid],projection,
        dialogue={'occurrences':2,'samples':[r for r in bio['casting_dialogue']['samples']
                                        if len(r['words'].split())>=4]})
    assert legacy['input_sha256']!=prepared['input_sha256']

