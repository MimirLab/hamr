"""Exact delivery scopes keep their words and selected narrator/character."""
from copy import deepcopy

import pytest

from audiobook import performance
from audiobook.core import Block, Document, Error, digest
from audiobook.full_cast import effective_voice
from audiobook.planner import plan
from test_cast_reactions import backend


def fixture(text):
    return Document('Source performance','text','source-performance-fixture',[
        Block('intro','“Ready,” Mira said. “I am,” Jon said.',{}),
        Block('target',text,{}),
        Block('control','The lamps were lit.',{}),
    ])


def direction(doc, text, speaker='narrator', instruction='Keep the tension restrained.', occurrence=0):
    block = doc.blocks[1]
    start = -1
    for _ in range(occurrence+1):
        start = block.source.index(text,start+1)
    return {'source':{'start':start,'end':start+len(text),'sha256':digest(text.encode())},
            'speaker':speaker,'instruction':instruction}


def policy(doc, entries):
    return {'full_cast':{},'document':{'source_sha256':doc.source_sha256,
        'performance':{'passage_instructions':{'target':entries}}}}


def readings(result):
    return [(u['text'],u['cast']['speaker']) for u in result['utterances']]


def test_source_direction_splits_narration_without_spilling_into_the_quote_or_reporting():
    doc = fixture('The hinge rattled. “Stay back,” Mira said. The steps creaked.')
    baseline = plan(doc,{'full_cast':{}})
    mira, = [r['id'] for r in baseline['full_cast']['roles'] if r['label']=='Mira']
    entries = [direction(doc,'The hinge rattled.'),
               direction(doc,'“Stay back,”',mira,'Speak with restrained urgency.')]
    result = plan(doc,policy(doc,entries))
    selected = [u for u in result['utterances'] if 'source_instruction' in u]
    assert readings(result)==[
        ('“Ready,”',mira),('Mira said.','narrator'),
        ('“I am,”',next(r['id'] for r in result['full_cast']['roles'] if r['label']=='Jon')),
        ('Jon said.','narrator'),('The hinge rattled.','narrator'),('“Stay back,”',mira),
        ('Mira said. The steps creaked.','narrator'),('The lamps were lit.','narrator')]
    assert result['full_cast']['roles']==baseline['full_cast']['roles']
    assert result['decisions']==baseline['decisions']
    voices={r['id']:{'reference_sha256':digest(r['id'].encode()),'transcript':'The bridge is clear.'}
            for r in result['full_cast']['roles']}
    performance.bind(result,backend(),voices['narrator'],voices=voices)
    for unit, entry in zip(selected,entries):
        assert performance.request(unit)[0]==unit['text']
        assert performance.request(unit)[1]['instruction']==entry['instruction']
        assert unit['performance_candidate']['source']['span']==[entry['source']['start'],entry['source']['end']]
        assert effective_voice({'voice':voices['narrator'],'cast_voices':voices},unit) is voices[entry['speaker']]
    assert all('performance_candidate' not in u for u in result['utterances'] if 'source_instruction' not in u)
    # A later unrelated request retains its exact identity.
    performance.bind(baseline,backend(),voices['narrator'],voices=voices)
    assert performance.request_identity(result['utterances'][-1])==performance.request_identity(baseline['utterances'][-1])


def test_repeated_words_select_the_raw_occurrence_and_keep_off_mode_unchanged():
    doc=fixture('The hinge rattled. The hinge rattled. The steps creaked.')
    entry=direction(doc,'The hinge rattled.',occurrence=1)
    result=plan(doc,policy(doc,entry))
    chosen,=[u for u in result['utterances'] if 'source_instruction' in u]
    assert chosen['cast']['reading_parts']==[{'block':'target','start':19,'end':37}]
    changed=deepcopy(entry);changed['instruction']='Let the second sound land sharply.'
    alternate=plan(doc,policy(doc,changed))
    other,=[u for u in alternate['utterances'] if 'source_instruction' in u]
    assert chosen['performance_candidate']['id']!=other['performance_candidate']['id']
    off=plan(doc,{**policy(doc,entry),'performance':'off'})
    neutral=plan(doc,{'full_cast':{},'performance':'off'})
    assert readings(off)==readings(neutral)
    assert not any('source_instruction' in u or 'performance_candidate' in u for u in off['utterances'])


def test_source_direction_projects_pronunciation_changes_without_changing_the_reading():
    doc=fixture('She counted twelve lamps. The steps creaked.')
    aliases={'lamps':'lanterns'}
    baseline=plan(doc,{'full_cast':{}},aliases=aliases)
    result=plan(doc,policy(doc,direction(doc,'She counted twelve lamps.')),aliases=aliases)
    selected,=[u for u in result['utterances'] if 'source_instruction' in u]
    assert selected['text']=='She counted twelve lanterns.'
    assert selected['cast']['speaker']=='narrator'
    assert ''.join(u['text'].replace(' ','') for u in result['utterances'])==''.join(
        u['text'].replace(' ','') for u in baseline['utterances'])


@pytest.mark.parametrize('selected',['Stay back,','Stay back'])
def test_a_source_selection_inside_quotation_marks_keeps_every_printed_character(selected):
    doc=fixture('The hinge rattled. “Stay back,” Mira said. The steps creaked.')
    baseline=plan(doc,{'full_cast':{}})
    speaker=next(u['cast']['speaker'] for u in baseline['utterances'] if 'Stay' in u['text'])
    result=plan(doc,policy(doc,direction(doc,selected,speaker)))
    assert readings(result)==readings(baseline)
    chosen,=[u for u in result['utterances'] if 'source_instruction' in u]
    assert chosen['text']=='“Stay back,”'


def test_one_direction_can_cover_multiple_requests_of_the_same_reader():
    text=' '.join(f'The lantern marked the {number} stone in the corridor.' for number in range(30))
    doc=fixture(text)
    baseline=plan(doc,{'full_cast':{}})
    result=plan(doc,policy(doc,direction(doc,text)))
    selected=[u for u in result['utterances'] if 'source_instruction' in u]
    assert len(selected)>1
    assert readings(result)==readings(baseline)
    assert len({u['performance_candidate']['id'] for u in selected})==len(selected)
    assert all(u['cast']['speaker']=='narrator' for u in selected)


def test_adjacent_distinct_directions_and_a_legacy_conflict_are_not_silently_merged():
    doc=fixture('The hinge rattled. The steps creaked.')
    first=direction(doc,'The hinge rattled.')
    second=direction(doc,'The steps creaked.',instruction='Let the arrival feel reassuring.')
    result=plan(doc,policy(doc,[first,second]))
    assert [u['performance_candidate']['instruction'] for u in result['utterances']
            if 'source_instruction' in u]==[first['instruction'],second['instruction']]
    conflict={'text':'The hinge rattled.','instruction':'Read neutrally.'}
    with pytest.raises(Error,match='More than one passage instruction'):
        plan(doc,policy(doc,[first,conflict]))


@pytest.mark.parametrize('defect',['stale','wrong_owner','cross_owner','overlap','inside_word','missing','old_rules','no_cast'])
def test_source_direction_rejects_uncertain_or_conflicting_scope(defect):
    doc=fixture('The hinge rattled. “Stay back,” Mira said. The steps creaked.')
    entry=direction(doc,'The hinge rattled.')
    if defect=='stale':entry['source']['sha256']='0'*64
    if defect=='wrong_owner':entry['speaker']='missing-role'
    if defect=='cross_owner':entry=direction(doc,'The hinge rattled. “Stay back,”')
    if defect=='inside_word':entry=direction(doc,'hing')
    if defect=='missing':entry=direction(doc,' ')
    config=policy(doc,[entry,entry] if defect=='overlap' else entry)
    if defect=='no_cast':config.pop('full_cast')
    kwargs={'rule_revision':'faithful-561'} if defect=='old_rules' else {}
    with pytest.raises(Error,match='source|speaker|rendered passages|Full Cast|boundary|overlap'):
        plan(doc,config,**kwargs)
