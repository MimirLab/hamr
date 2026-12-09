"""Printed vocal identity must survive discovery and reach the actor."""
import pytest

from audiobook import cast_actor, cast_claims, cast_evidence, cast_persona, planner
from audiobook.core import Block, Document, key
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


def test_checked_accent_remains_character_background_when_model_review_abstains():
    graph=analyze(source())
    actor,=[rid for rid,r in graph.roles.items() if r['label']=='Nadia Morozova']
    before=key(graph.named_descriptions)
    legacy=list(cast_evidence.packets(graph,4096,role_evidence_revision=64))
    packets=list(cast_evidence.packets(graph,4096,role_evidence_revision=65))
    assert key(graph.named_descriptions)==before
    assert key(legacy)==key(list(cast_evidence.packets(graph,4096,role_evidence_revision=64)))
    # No model-approved claim is supplied. Exact narrator properties have the
    # same retention contract as existing checked register and texture cues.
    ledger={'revision':cast_claims.REVISION,'persona_revision':cast_persona.REVISION,
            'personas':{},'packets':{p['id']:{'windows':{},'completed':True} for p in packets}}
    accepted=cast_claims.accepted(packets,ledger)
    claim,=[c for c in accepted[actor]['claims'].values() if 'British accent' in c['statement']]
    assert claim['facet']=='speech_behavior' and claim['stance']=='asserted'
    assert claim['basis']=='narrator_assertion' and claim['scope']=='recurring_habit'
    biography=dict(cast_persona.biographies(accepted,ledger))[actor]
    assert claim['id'] in {c['id'] for c in biography['claims']}
    # The same fact can be cited by the existing series dossier independently
    # of whether a prose section was written.
    from audiobook.volume_dossier import cited_biography
    volume={'number':1,'id':'volume-one','source_sha256':graph.document.source_sha256}
    cited=cited_biography(volume,graph.blocks,biography)
    carried,=[c for c in cited['claims'] if c['id']==claim['id']]
    assert carried['observed_volume']==1
    assert all(w['volume']==1 and w['block']=='accent' for w in carried['witnesses'])
    assert not any('British accent' in c['statement'] for c in
                   cast_claims.accepted(legacy,{'packets':{}})[actor]['claims'].values())


def test_name_or_origin_inference_does_not_become_a_printed_accent_fact():
    document=Document('Origins','text','self-reported-origin',[
        Block('origin','“I grew up in Idaho,” said Nadia Morozova.',{}),
        Block('other','“Good evening,” said Keiko Hashimoto. She had a slight Spanish accent.',{}),
    ])
    graph=analyze(document)
    labels={rid:r['label'] for rid,r in graph.roles.items()}
    packets=list(cast_evidence.packets(graph,4096,role_evidence_revision=65))
    records=cast_claims.accepted(packets,{'packets':{}})
    for role,dossier in records.items():
        accents=[c for c in dossier['claims'].values() if c.get('source_observation',{}).get('accent')]
        if labels[role]=='Keiko Hashimoto':
            assert len(accents)==1 and 'slight Spanish accent' in accents[0]['statement']
        else:
            assert not accents


def interrogation(name='Nadia Morozova', object='crystal', *, change=None):
    document=source(f'The bright {object} was at the tip of a staff. '
                    f'A staff wielded by one {name}, eyes narrowed at him.')
    document.blocks.insert(0,Block('known','“Good morning,” said Felix.',{}))
    document.blocks.extend([
        Block('denial','Felix hesitated. “It is not what it looks like—”',{}),
        Block('question','“Then what were you doing?”',{}),
        Block('prod',f'The {object} prodded him in the cheek, making him turn his face.',{}),
        Block('answer','“You were hurt,” he said, a little miffed. “I helped you.”',{}),
    ])
    if change:
        block,value=change
        next(b for b in document.blocks if b.id==block).source=value
    return document


@pytest.mark.parametrize('name,object',[
    ('Nadia Morozova','crystal'),('Aiko Tanaka','blade'),('Amara Okafor','staff'),
])
def test_interrupted_question_follows_the_witnessed_challenger(name,object):
    document=interrogation(name,object)
    graph=analyze(document)
    actor,=[rid for rid,r in graph.roles.items() if r['label']==name]
    quote,=[q for q in graph.discovery['quotation_fragments'] if q['parts'][0]['block']=='question']
    assert quote['speaker']==actor and quote['basis']=='verified_cast_report'
    assert {p['block'] for p in quote['attribution_witness']['parts']}=={
        'intro','speech','accent','denial','question','prod','answer'}
    prior=analyze(document,'faithful-556')
    old,=[q for q in prior.discovery['quotation_fragments'] if q['parts'][0]['block']=='question']
    assert old['speaker']!=actor
    current=planner.plan(document,{'full_cast':True})
    assert all(u['cast']['speaker']=='narrator' for u in current['utterances']
               if any('prod'==p['block'] for p in u['cast'].get('reading_parts',())))


@pytest.mark.parametrize('change',[
    ('intro','The crystal was on a staff once wielded by Nadia Morozova, eyes narrowed at him.'),
    ('accent','Another woman stepped forward.'),
    ('accent','Mara took the staff from Nadia Morozova.'),
    ('denial','Felix hesitated. “I will tell you tomorrow—”'),
    ('prod','The blade prodded him in the cheek.'),
    ('prod','The crystal prodded her in the cheek.'),
    ('prod','The crystal might have prodded him in the cheek.'),
    ('answer','“You were hurt,” she said. “I helped you.”'),
    ('answer','“You were hurt.” “I helped you.”'),
    ('question','“Then what were you doing?” asked Mara.'),
])
def test_unwitnessed_or_conflicting_question_keeps_its_prior_owner(change):
    document=interrogation(change=change)
    def question(rule):
        return next(q for q in analyze(document,rule).discovery['quotation_fragments']
                    if q['parts'][0]['block']=='question')
    before,after=question('faithful-556'),question(planner.RULES)
    assert after['speaker']==before['speaker']
    assert after.get('attribution_witness')==before.get('attribution_witness')
