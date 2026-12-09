"""Negated traits must not unlock a performance route, or suppress unrelated traits."""
import pytest

from audiobook import cast_actor


def projection(statement,*,current=True):
    biography={'claims':[],'sections':[],'reviewed_series_portrayal':[{
        'link':'a'*64,'observation':'b'*64,'facet':'public_mask','scope':'identity','statement':statement}]}
    result,_=cast_actor.project({'id':'mira','label':'Mira'},biography,casting_inference=True)
    if not current:
        result.pop('casting_cue_scope_revision')
    return result


@pytest.mark.parametrize('statement',[
    'Mira speaks formally and avoids playfulness.',
    'Mira avoided being playful.',
    'Mira is avoiding her usual playful banter.',
    'Mira avoids sounding overly eager.',
    'Mira avoids a jokey tone.',
    'Mira avoids using whimsical language.',
    'Mira avoids speaking with a playful tone.',
    'Mira avoided playful teasing.',
    'Mira is no longer whimsical; she speaks formally now.',
])
def test_avoided_trait_does_not_supply_the_corresponding_gesture(statement):
    options=cast_actor.phrasing_options(projection(statement))
    assert 'playful turns' not in options
    assert 'eager bounce' not in options


@pytest.mark.parametrize('statement',[
    'Mira is playful without being cruel.',
    'Mira avoids boring people by being playful.',
    'Mira avoids dullness with whimsical stories.',
    'Mira avoids formality but enjoys playful banter.',
    'Mira avoids mocking strangers and loves teasing her friends.',
])
def test_avoiding_a_different_quality_keeps_playfulness_available(statement):
    assert 'playful turns' in cast_actor.phrasing_options(projection(statement))


def test_current_cue_scope_is_bound_without_changing_historical_projection():
    old=projection('Mira speaks formally and avoids playfulness.',current=False)
    assert 'playful turns' in cast_actor.phrasing_options(old)
    role={'id':'mira','label':'Mira'}
    base,_=cast_actor.project(role,{'claims':[],'sections':[]})
    assert 'casting_cue_scope_revision' not in base
