"""Local source witnesses recover dialogue without moving its narrator reports."""
import pytest
from audiobook.core import Block,Document
from audiobook.planner import plan


def reading(*paragraphs,revision=None):
    doc=Document('Local conversation','text','named-turn-source',
                 [Block(str(i),text,{}) for i,text in enumerate(paragraphs)])
    policy={'full_cast':{'roles':{n.casefold():{'label':n} for n in ('Mira','Dane','Lina','Jon')}}}
    return plan(doc,policy,**({'rule_revision':revision} if revision else {}))


def speaker(book,words):
    return {u['cast']['speaker'] for u in book['utterances'] if words in u['text']}


@pytest.mark.parametrize(('name','manner'),[('Mira','softly'),('Dane','quietly'),('Lina','gently')])
def test_named_parting_report_keeps_the_next_quoted_clause(name,manner):
    source=f'“Stay safe,” said {name} {manner}, turning away. “We are relying on you.” He looked puzzled.'
    old=reading(source,revision='faithful-566');new=reading(source)
    assert speaker(old,'We are relying on you.')=={'narrator'}
    assert speaker(new,'We are relying on you.')=={name.casefold()}
    assert speaker(new,'He looked puzzled.')=={'narrator'}
    assert [(d['block'],d['spoken']) for d in old['decisions']]==[(d['block'],d['spoken']) for d in new['decisions']]


@pytest.mark.parametrize(('name','pronoun','reflexive'),[('Mira','She','herself'),('Dane','He','himself')])
def test_interrupted_self_correction_keeps_the_named_turn(name,pronoun,reflexive):
    new=reading(f'“No, friend!” {name} snapped. “This is my—” {pronoun} caught {reflexive}. “This is our home!”')
    assert speaker(new,'This is our home!')=={name.casefold()}
    assert speaker(new,f'{pronoun} caught {reflexive}.')=={'narrator'}


def approaching(bridge=None,confirmation='Mira'):
    bridge=bridge or ('came a cry. He glanced over his shoulder and saw Mira running over. '
                     'He was about to ask her what she wanted when she latched onto his arm. ')
    return [f'“Wait!” {bridge}“I need help,” she whispered. “Please take me along!”',
            '“Please let go of me,” said Dane.',f'“No,” said {confirmation}. “I need your help.”']


def test_named_approach_has_an_independent_named_confirmation():
    new=reading(*approaching())
    for words in ('Wait!','I need help,','Please take me along!'):
        assert speaker(new,words)=={'mira'}
    assert speaker(new,'He glanced over his shoulder')=={'narrator'}


@pytest.mark.parametrize('bridge',[
 'came a cry. He glanced over his shoulder and saw Mira running over. He asked Jon to catch her arm. ',
 'came a cry. He glanced over his shoulder and saw Mira and Lina running over. He was about to ask her what she wanted when she latched onto his arm. ',
 'came a cry. He glanced over her shoulder and saw Mira running over. He was about to ask her what she wanted when she latched onto her arm. ',
])
def test_competing_or_conflicting_approach_does_not_claim_the_crier(bridge):
    assert speaker(reading(*approaching(bridge)), 'I need help,')=={'narrator'}


def test_conflicting_named_confirmation_does_not_borrow_the_nearby_name():
    assert speaker(reading(*approaching(confirmation='Lina')),'I need help,')=={'narrator'}


def child_account(name='Mira',named_after='Mira'):
    return [f'“I was alone,” said {name}.',
            f'{name} shook her head quickly; she started crying again. “Shhh,” he said.',
            '"They—“ the little girl finally got out. She gestured at the empty field. “They— they—”',
            f'The story came out slowly. {named_after} got separated from her mom.',
            '“You were brave,” said Dane. “Let’s go find your mom, okay?”','“Okay…”']


def test_named_child_account_and_reply_preserve_malformed_printed_delimiters():
    source=child_account();old=reading(*source,revision='faithful-566');new=reading(*source)
    for words in ('They—','They— they—','Okay…'):
        assert speaker(new,words)=={'mira'}
    assert speaker(new,'the little girl finally got out.')=={'narrator'}
    assert [(d['block'],d['spoken']) for d in old['decisions']]==[(d['block'],d['spoken']) for d in new['decisions']]


def test_competing_named_child_identity_is_left_unresolved():
    assert speaker(reading(*child_account(named_after='Lina')),'They— they—')=={'narrator'}


def test_child_description_must_agree_with_the_named_antecedents_pronouns():
    source=child_account()
    source[2]=source[2].replace('the little girl','the little boy').replace('She gestured','He gestured')
    assert speaker(reading(*source),'They— they—')=={'narrator'}


def test_named_approach_confirmation_cannot_cross_a_scene_boundary():
    source=approaching()
    doc=Document('An encounter','text','scene-approach',[
        Block('opening',source[0],{}),Block('reply',source[1],{}),
        Block('break','***',{},role='scene_break'),Block('other',source[2],{})])
    book=plan(doc,{'full_cast':{'roles':{'mira':{'label':'Mira'},'dane':{'label':'Dane'}}}})
    assert speaker(book,'I need help,')=={'narrator'}


def test_self_referential_reply_matches_named_response_and_previous_statement():
    new=reading('“You never know,” Mira continued. “That is very strong.”',
                '“Yes,” said Dane, “you told me that already.”',
                '“Oh, did I?” Mira tried to play it off casually—had she overdone it?')
    assert speaker(new,'Oh, did I?')=={'mira'}


def test_another_named_reaction_cannot_override_the_prior_speaker():
    new=reading('“You never know,” Mira continued. “That is very strong.”',
                '“Yes,” said Dane, “you told me that already.”',
                '“Oh, did I?” Lina tried to play it off casually—had she overdone it?')
    assert speaker(new,'Oh, did I?')=={'narrator'}


def test_warning_is_grounded_by_the_named_objection_and_departing_reply():
    new=reading('“What?” said Mira, but he was already turning.',
                '“Dude, don’t be stupid! You can’t make it on your own.”',
                'Dane didn’t turn; he just kept walking. “I’ll take my chances.”')
    assert speaker(new,'You can’t make it on your own.')=={'mira'}


@pytest.mark.parametrize('beat',['She caught him.','Jon caught himself.','He caught herself.'])
def test_self_correction_cannot_follow_a_competing_or_conflicting_actor(beat):
    new=reading(f'“No, friend!” Mira snapped. “This is my—” {beat} “This is our home!”')
    assert speaker(new,'This is our home!')=={'narrator'}
