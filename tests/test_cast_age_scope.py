"""Presentation nouns may guide an actor without fixing a child's voice."""
import pytest

from audiobook import cast_actor, cast_claims, cast_evidence, planner
from audiobook.core import Block, Document
from audiobook.dialogue_identity import for_rules
from audiobook.full_cast import Analysis


def graph(description, *, postquote=False, rules=planner.RULES):
    text = (f'“Listen,” said Mara. “Come in!” It was Mara, {description} he had followed.' if postquote
            else f'Mara, {description} at the gate, stepped aside.\n“Come in,” said Mara.')
    document = Document('The gate','text','age-scope-'+description,[Block('intro',text,{})])
    analysis = Analysis(document,{},identity_revision=for_rules(rules),
                         source_voice_fit=planner.CAST_SOURCE_VOICE_FIT[rules])
    role, = [r for r in analysis.roles.values() if r['label']=='Mara']
    projection, _ = cast_actor.project(role,{'claims':[],'sections':[]},source_age=True,
        narration=analysis.source_presentations.get(role['id'],()),
        identity_witnesses=analysis.source_voice_introductions.get(role['id'],()))
    return analysis, role, projection


@pytest.mark.parametrize('description,placement', [
    ('the girl','feminine'),('the boy','masculine'),
    ('the young girl','feminine'),('the young boy','masculine')])
@pytest.mark.parametrize('postquote',[False,True])
def test_ambiguous_person_description_keeps_presentation_without_a_fixed_child_age(description,placement,postquote):
    analysis, role, projection = graph(description,postquote=postquote)
    fixed = cast_actor.fixed_properties(projection)
    assert fixed['placement']['value']==placement
    assert 'age' not in fixed
    packets = list(cast_evidence.packets(analysis,4096,role_evidence_revision=cast_evidence.ROLE_EVIDENCE_REVISION))
    claims = cast_claims.accepted(packets,{'packets':{}})[role['id']]['claims'].values()
    assert not any(c.get('source_observation',{}).get('age')=='child' for c in claims)
    old, old_role, old_projection = graph(description,postquote=postquote,rules='faithful-555')
    assert cast_actor.fixed_properties(old_projection)['age']['value']=='child'


@pytest.mark.parametrize('description,age', [
    ('the little girl','child'),('the little boy','child'),
    ('the teenage girl','teenage'),('the teenage boy','teenage'),
    ('the young-adult girl','young adult'),('the young-adult boy','young adult')])
def test_explicit_youth_and_adult_qualifiers_keep_their_age(description,age):
    analysis, role, projection = graph(description)
    assert cast_actor.fixed_properties(projection)['age']['value']==age
