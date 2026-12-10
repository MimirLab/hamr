"""Local narrated acts use existing source owners and stay capture-only."""
import pytest

from audiobook import planner,performance
from audiobook.core import digest
from test_cast_reactions import OPENING,book,backend


def source_readers(plan,doc):
 blocks={b.id:b.source for b in doc.blocks}
 return {(part['block'],i):u['cast']['speaker'] for u in plan['utterances']
         for part in u['cast']['reading_parts'] for i in range(part['start'],part['end'])
         if blocks[part['block']][i].isalnum()}


@pytest.mark.parametrize('source,label,kind',[
 ('Mira choked.','Mira','choke'),
 ('Mira jerked back as Jon roared and threw again.','Jon','roar'),
 ('Jon flinched as Mira gasped.','Mira','gasp'),
])
def test_normal_planner_captures_explicit_local_act_without_reassigning_narration(tmp_path,source,label,kind):
 _,doc=book(tmp_path,'txt',OPENING,source)
 before=planner.plan(doc,{'full_cast':{}},rule_revision='faithful-568')
 after=planner.plan(doc,{'full_cast':{}})
 action,=[a for u in after['utterances'] for a in u.get('reactions_after',())]
 role,=[r['id'] for r in after['full_cast']['roles'] if r['label']==label]
 assert action['speaker']==role and action['kind']==kind
 assert not any(u.get('reactions_after') for u in before['utterances'])
 assert before['full_cast']['quotation_fragments']==after['full_cast']['quotation_fragments']
 assert before['full_cast']['roles']==after['full_cast']['roles']
 assert ''.join(''.join(u['text'].split()) for u in before['utterances'])==''.join(''.join(u['text'].split()) for u in after['utterances'])
 assert all(u['cast']['speaker']=='narrator' for u in after['utterances'] if doc.blocks[-1].id in u['sources'])
 part=action['source'];raw=doc.blocks[-1].source[part['start']:part['end']]
 assert digest(raw.encode())==part['sha256'] and label in raw
 assert action['execution_state'] in ('awaiting_mapping','awaiting_qualification')
 voices={r['id']:{'reference_sha256':r['id'],'transcript':'The bridge is clear.'} for r in after['full_cast']['roles']}
 performance.bind(after,backend(),voices['narrator'],voices=voices)
 assert after['performance']['cast_reactions']['active']==0


def test_owned_unquoted_thought_can_end_before_named_sigh(tmp_path):
 thought='I cannot believe it…'
 source=thought+' Mira sighed. The room was still.'
 _,doc=book(tmp_path,'txt',OPENING,source)
 prior=planner.plan(doc,{'full_cast':{}})
 mira,=[r['id'] for r in prior['full_cast']['roles'] if r['label']=='Mira']
 config={'source_sha256':doc.source_sha256,'spans':[{
  'block':doc.blocks[-1].id,'start':0,'end':len(thought),'speaker':mira,
  'reviewed':True,'reason':'The exact thought belongs to Mira.','expected_source_sha256':digest(thought.encode())}]}
 before=planner.plan(doc,{'full_cast':config},rule_revision='faithful-568')
 after=planner.plan(doc,{'full_cast':config})
 action,=[a for u in after['utterances'] for a in u.get('reactions_after',())]
 assert action['kind']=='sigh' and action['speaker']==mira
 assert not any(u.get('reactions_after') for u in before['utterances'])
 assert source_readers(before,doc)==source_readers(after,doc)
 assert ''.join(''.join(u['text'].split()) for u in before['utterances'])==''.join(''.join(u['text'].split()) for u in after['utterances'])
 assert after['full_cast']['quotation_fragments']==before['full_cast']['quotation_fragments']


@pytest.mark.parametrize('source',[
 'Mira choked Jon.',
 'Mira choked off a laugh.',
 'Mira did not choke.',
 'Mira almost choked.',
 'Mira choked silently.',
 'Mira choked yesterday.',
 '“Wait,” Mira choked.',
 '“Wait…” Mira sighed.',
 'Mira might have jerked back as Jon roared.',
 'If Mira jerked back as Jon roared, she would fall.',
 'Mira imagined Jon roared.',
 'Mira pretended to flinch as Jon roared.',
 'Mira jerked back as Jon roared silently.',
 'Mira jerked back as Jon roared in his mind.',
 'Mira jerked back as Jon did not roar.',
 'Mira jerked back as an unknown stranger roared.',
 '“Mira jerked back as Jon roared,” she read.',
 'Mira jerked back as Jon roared, “Stay away!”',
])
def test_local_capture_abstains_on_uncertain_quoted_silent_or_transitive_acts(tmp_path,source):
 _,doc=book(tmp_path,'txt',OPENING,source)
 assert not any(u.get('reactions_after') for u in planner.plan(doc,{'full_cast':{}})['utterances'])


def test_local_actions_respect_existing_performance_off(tmp_path):
 _,doc=book(tmp_path,'txt',OPENING,'Mira choked.')
 assert not any(u.get('reactions_after') for u in planner.plan(doc,{'full_cast':{},'performance':'off'})['utterances'])


@pytest.mark.parametrize('source',['One choked.','Mira jerked back as one roared.'])
def test_new_capture_cannot_borrow_an_unbound_configured_indefinite_actor(tmp_path,source):
 _,doc=book(tmp_path,'txt',OPENING,source)
 config={'source_sha256':doc.source_sha256,'roles':{'character:local-survivor':{'label':'one'}}}
 result=planner.plan(doc,{'full_cast':config})
 assert any(r['label'].casefold()=='one' for r in result['full_cast']['roles'])
 assert not any(u.get('reactions_after') for u in result['utterances'])
