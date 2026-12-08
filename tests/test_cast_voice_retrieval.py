"""Printed vocal identity must survive discovery and reach the actor."""
import pytest

from audiobook import cast_actor, cast_evidence, planner
from audiobook.core import Block, Document
from audiobook.dialogue_identity import for_rules
from audiobook.full_cast import Analysis


def source(introduction='A staff wielded by one Nadia Morozova, eyes narrowed at him.', *, gap=()):
    return Document('The gate', 'text', 'named-agent-voice', [
        Block('intro', introduction, {}),
        *(Block(f'gap-{i}', text, {}) for i, text in enumerate(gap)),
        Block('speech', '“Stop!” She snarled. “You will stay outside.”', {}),
        Block('accent', 'She spoke with a fancy British accent.', {}),
    ])


def analyze(document, rule=planner.RULES):
    return Analysis(document, {}, identity_revision=for_rules(rule),
                    source_voice_fit=planner.CAST_SOURCE_VOICE_FIT[rule])


@pytest.mark.parametrize('name,object,verb', [
    ('Nadia Morozova', 'staff', 'wielded'),
    ('Aiko Tanaka', 'silver blade', 'held'),
    ('Amara Okafor', 'microphone', 'held'),
])
def test_named_passive_agent_reaches_voice_evidence_without_biography(name,object,verb):
    document=source(f'A {object} {verb} by one {name}, eyes narrowed at him.')
    graph=analyze(document)
    actor,=[identifier for identifier,role in graph.roles.items() if role['label']==name]
    quotes=graph.discovery['quotation_fragments']
    assert len(quotes)==2 and all(q['speaker']==actor for q in quotes)
    witness,=graph.source_pronunciation[actor]
    assert witness['source']['block']=='accent'
    assert witness['source']['text']=='She spoke with a fancy British accent'
    projection,_=cast_actor.project(graph.roles[actor],{'claims':[],'sections':[]},
        pronunciation_witnesses=[witness],casting_inference=True)
    accent,_=cast_actor.pronunciation(None,projection)
    assert accent['accent_authority']=='explicit_voice'
    assert accent['accent']=='Speak English with a fancy British accent.'
    packets=list(cast_evidence.packets(graph,4096,role_evidence_revision=cast_evidence.ROLE_EVIDENCE_REVISION))
    assert any(packet['role']==actor
               and any(row['source']['block']=='accent' for row in packet['evidence']) for packet in packets)
    # Saved editions retain their earlier source interpretation.
    assert not any(r['label']==name for r in analyze(document,'faithful-554').roles.values())


@pytest.mark.parametrize('introduction,gap', [
    ('A staff owned by Nadia Morozova, eyes narrowed at him.', ()),
    ('A staff once wielded by Nadia Morozova, eyes narrowed at him.', ()),
    ('A staff that might be held by Nadia Morozova, eyes narrowed at him.', ()),
    ('A staff not held by Nadia Morozova, eyes narrowed at him.', ()),
    ('A staff held by Nadia Morozova, his eyes narrowed at him.', ()),
    ('A staff wielded by Nadia Morozova, her mother beside her.', ()),
    ('A staff wielded by Nadia Morozova, eyes narrowed at him.', ('Another woman stepped forward.',)),
    ('A staff wielded by Nadia Morozova, eyes narrowed at him.', ('Mara took her place.',)),
])
def test_object_ownership_and_intervening_person_do_not_establish_the_voice(introduction,gap):
    graph=analyze(source(introduction,gap=gap))
    assert not any(r['label']=='Nadia Morozova' for r in graph.roles.values())
    assert not graph.source_pronunciation


def test_accent_description_cannot_transfer_to_the_preceding_listener():
    document=source('Nadia Morozova looked at him. A staff wielded by one Keiko Hashimoto, eyes fixed on her.')
    graph=analyze(document)
    assert not any(r['label']=='Nadia Morozova' for r in graph.roles.values())
    actor,=[identifier for identifier,role in graph.roles.items() if role['label']=='Keiko Hashimoto']
    assert set(graph.source_pronunciation)=={actor}
