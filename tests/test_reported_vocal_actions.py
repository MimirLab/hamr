"""A reported wordless act keeps its witnessed actor and its narrator report."""
import pytest
from audiobook import planner,performance
from audiobook.core import digest
from test_cast_reactions import book,OPENING,backend


@pytest.mark.parametrize('text,actor,kind',[
 ('“Watch out,” said Mira. She gasped. “I saw it.”','Mira','gasp'),
 ('“Fine,” whispered Jon. He giggled.','Jon','giggle'),
 ('Mira said, “That is enough.” She groaned.','Mira','groan'),
 ('“Jesus Christ,” said Ethan, wiping his face. He chuckled. “You were playing with me?”','Ethan','laugh'),
 ('“All right,” said Jon. He let out a long, slow sigh.','Jon','sigh'),
])
def test_standalone_vocal_act_follows_its_bounded_reporting_witness(tmp_path,text,actor,kind):
 _,doc=book(tmp_path,'txt',OPENING,text)
 before=planner.plan(doc,{'full_cast':{}},rule_revision='faithful-565')
 after=planner.plan(doc,{'full_cast':{}})
 action,=[a for u in after['utterances'] for a in u.get('reactions_after',())]
 role,=[r['id'] for r in after['full_cast']['roles'] if r['label']==actor]
 assert action['speaker']==role and action['kind']==kind
 assert action['source_ownership']=='bounded_prior_reporting' and action['witnesses']
 for witness in action['witnesses']:
  raw=next(b.source for b in doc.blocks if b.id==witness['block'])[witness['start']:witness['end']]
  assert digest(raw.encode())==witness['sha256']
 assert before['full_cast']['quotation_fragments']==after['full_cast']['quotation_fragments']
 assert before['full_cast']['roles']==after['full_cast']['roles']
 assert ''.join(''.join(u['text'].split()) for u in before['utterances'])==''.join(''.join(u['text'].split()) for u in after['utterances'])
 source=action['source']
 readers={u['cast']['speaker'] for u in after['utterances'] for p in u['cast']['reading_parts']
          if p['block']==source['block'] and p['start']<source['end'] and source['start']<p['end']}
 assert readers=={'narrator'}
 assert not any(u.get('reactions_after') for u in before['utterances'])
 if kind!='laugh':
  assert action['execution_state'] in ('awaiting_mapping','awaiting_qualification')
  voices={r['id']:{'reference_sha256':r['id'],'transcript':'The bridge is clear.'} for r in after['full_cast']['roles']}
  performance.bind(after,backend(),voices['narrator'],voices=voices)
  assert after['performance']['cast_reactions']['active']==0


@pytest.mark.parametrize('text',[
 '“Watch out!” She gasped.',
 '“Watch out,” said Mira to Jon. She gasped.',
 '“Watch out,” said Mira. Jon stepped back. She gasped.',
 '“Watch out,” said Mira, watching Jon. She gasped.',
 '“Watch out,” said Mira, wiping his face. She gasped.',
 '“Watch out,” said Mr. Vale. She gasped.',
 '“Watch out,” said Mrs. Vale. He gasped.',
 '“Watch out,” said Mira. She did not gasp.',
 '“Watch out,” said Mira. She almost gasped.',
 '“Watch out,” said Mira. She wanted to gasp.',
 '“Watch out,” said Mira. She gasped in her mind.',
 '“Watch out,” said Mira. She gasped soundlessly.',
 '“Watch out,” said Mira. She gasped yesterday.',
 '“Watch out,” said Mira. She gasped, “Do not move!”',
 '“Watch out,” said Mira. She screamed at herself.',
 '“Watch out,” said Mira. “Look behind you!” She gasped.',
 '“Get him!” he shrieked.',
 '“Get him!” He shrieked.',
 '“Help me!” He sobbed. “Please!”',
 '“I cannot stand it!” She screamed.',
 '“Yes!” He chuckled.',
])
def test_competing_unbound_negated_retrospective_or_spoken_reaction_is_not_invented(tmp_path,text):
 _,doc=book(tmp_path,'txt',OPENING,text)
 after=planner.plan(doc,{'full_cast':{}})
 assert not any(u.get('reactions_after') for u in after['utterances'])


def test_no_reporting_owner_crosses_a_paragraph_boundary(tmp_path):
 _,doc=book(tmp_path,'txt',OPENING,'“Watch out,” said Mira.','She gasped.')
 assert not any(u.get('reactions_after') for u in planner.plan(doc,{'full_cast':{}})['utterances'])


def test_existing_named_reactions_keep_their_wire_value(tmp_path):
 _,doc=book(tmp_path,'txt',OPENING,'Mira let out a long sigh. Jon chuckled.')
 new=planner.plan(doc,{'full_cast':{}})
 old=planner.plan(doc,{'full_cast':{}},rule_revision='faithful-565')
 actions=lambda p:[a for u in p['utterances'] for a in u.get('reactions_after',())]
 assert actions(new)==actions(old)

@pytest.mark.parametrize('text',[
 '“Get him!” he shrieked.',
 '“Help me!” He sobbed.',
 '“Yes!” He chuckled.',
 '“Go!” She screamed.',
])
def test_verified_speaker_identity_alone_does_not_make_a_tag_a_second_sound(tmp_path,text):
 from audiobook import cast_reactions,dialogue_identity
 from audiobook.full_cast import Analysis
 _,doc=book(tmp_path,'txt',OPENING,text)
 graph=Analysis(doc,{},identity_revision=dialogue_identity.for_rules(planner.RULES),
                source_voice_fit=planner.CAST_SOURCE_VOICE_FIT[planner.RULES])
 role,=[r for r,a in graph.roles.items() if a['label']=='Mira']
 block=doc.blocks[-1]
 fragment,=[f for f in graph.discovery['quotation_fragments'] if f['parts'][0]['block']==block.id]
 # The upstream identity stage may have proven this speaker from other source
 # lines. That proof is independent of whether the vocal tag is a second act.
 fragment.update(speaker=role,kind='dialogue',basis='verified_cast_report',mention=None,
                 attribution_witness={'parts':[{'block':block.id,'start':0,'end':len(block.source)}]})
 result=cast_reactions.collect(graph,{}, {},expanded=True,vocal_actions=True,
                              described_actions=True,nominal_actions=True,reported_actions=True)
 assert not result


