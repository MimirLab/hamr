"""A retained voice does not defeat an exact local source identity."""
from copy import deepcopy
import pytest
from audiobook.core import Block,Document,digest
from audiobook.planner import plan

def source(recognized='Glass Captain',shown='Mara',confirmation=True):
    paragraphs={
        'other':'“The tide is turning,” said the Captain.',
        'chapter':'Chapter Two',
        'recognition':f'“You’re the {recognized}!” said Tessa.',
        'exchange':'“Stay here,” said the Captain. Her voice sounded tired. “You brought your lantern.”',
        'pause':'She raised a brow.',
        'question':'“Should I show you mine?”',
        'next_chapter':'Chapter Three',
        'action':f'{shown} raised a hand.',
        'reply':f'“Please sit,” said {shown}.' if confirmation else 'The waves broke against the pier.',
    }
    doc=Document('The shore','text','retained-local-title-source',[
        Block(identifier,text,{}) for identifier,text in paragraphs.items()])
    doc.metadata['authored_speakers']=[
        {'id':'mara','label':'Mara','aliases':['Mara','the Glass Captain']},
        {'id':'rina','label':'Rina'}]
    return doc

def retained(doc):
    seed=plan(doc,{'full_cast':True},rule_revision='faithful-320')
    roles={r['id']:{'label':r['label'],'voice':'narrator'} for r in seed['full_cast']['roles']
           if r['id']!='narrator'}
    return {'full_cast':{'source_sha256':doc.source_sha256,'roles':roles}}

def turns(book,blocks=('exchange','question')):
    return [q for q in book['full_cast']['quotation_fragments'] if q['parts'][0]['block'] in blocks]

def test_existing_title_evidence_survives_a_retained_production_voice_roster():
    doc=source();policy=retained(doc)
    before=plan(doc,deepcopy(policy),rule_revision='faithful-567')
    after=plan(doc,deepcopy(policy))
    assert all(q['speaker']!='mara' for q in turns(before))
    assert [q['speaker'] for q in turns(after)]==['mara']*3
    assert turns(before,('other',))[0]['speaker']==turns(after,('other',))[0]['speaker']!='mara'
    assert [(d['block'],d['spoken']) for d in before['decisions']]==[(d['block'],d['spoken']) for d in after['decisions']]
    from audiobook.context_config import implementation
    for result in (before,after):
        assert result['policy']['context_implementation']==implementation(rule_revision=result['rule_revision'])
    assert before['policy']['context_implementation']!=after['policy']['context_implementation']
    assert {**before['policy'],'context_implementation':after['policy']['context_implementation']}==after['policy']
    assert all(u['cast']['speaker']=='narrator' for u in after['utterances']
               if 'voice sounded' in u['text'] or 'raised a brow' in u['text'])
    blocks={b.id:b.source for b in doc.blocks}
    for q in turns(after):
        assert q['basis']=='verified_cast_report'
        evidence=q['attribution_witness']['parts']
        assert evidence[0]['block']=='recognition' and evidence[-1]['block']=='reply'
        assert all(digest(blocks[p['block']][p['start']:p['end']].encode())==p['visible_sha256'] for p in evidence)

@pytest.mark.parametrize(('recognized','shown','confirmation'),[
    ('Harbor Captain','Mara',True),('Glass Captain','Rina',True),
    ('Glass Captain','Mara',False)])
def test_retained_role_needs_all_existing_source_identity_witnesses(recognized,shown,confirmation):
    doc=source(recognized,shown,confirmation);policy=retained(doc)
    for settings in policy['full_cast']['roles'].values():
        if settings['label']=='the Captain':
            settings['brief']='A playful sailor who calls herself Mara and the Glass Captain.'
    after=plan(doc,policy)
    assert all(q['speaker']!='mara' for q in turns(after))

def test_an_explicit_source_override_retains_its_deliberately_selected_actor():
    doc=source();policy=retained(doc)
    before=plan(doc,deepcopy(policy),rule_revision='faithful-567')
    quote=turns(before)[0];owner=quote['speaker'];part=quote['parts'][0]
    text=next(b.source for b in doc.blocks if b.id==part['block'])
    policy['full_cast']['spans']=[{**part,'speaker':owner,
        'expected_source_sha256':digest(text[part['start']:part['end']].encode()),
        'reason':'Retain the explicitly selected actor for this exact source occurrence.'}]
    after=plan(doc,policy)
    held={u['cast']['speaker'] for u in after['utterances'] if 'Stay here,' in u['text']}
    assert held=={owner}
