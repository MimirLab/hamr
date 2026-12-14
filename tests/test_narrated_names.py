"""Link reciprocal introductions only when both forms have one owner."""

import pytest

from audiobook.core import Block, Document
from audiobook.planner import plan


@pytest.mark.parametrize('case',['reciprocal','one_available','quoted','both_pinned','competing_thinker',
                                 'new_participant','uncertain_statement','reused_title','elapsed','separate'])
def test_reciprocal_given_names_follow_the_printed_participants(case):
    from audiobook.dialogue_identity import for_rules
    from audiobook.full_cast import Analysis
    from audiobook.planner import RULES

    lines = ['“Are you leaving?” said Flick.', '“It is late,” said Lady Evelyn.',
             '“I will miss her,” said Ada.', '“Come back early,” said Mrs. Tanner.',
             'It was late, Flick thought, but there was still time. By the end of the week, '
             'she and Mrs. Tanner had become Evelyn and Ada to each other, and were friends.']
    if case=='quoted':
        lines[-1] = '“'+lines[-1]+'”'
    elif case=='one_available':
        del lines[1]
    elif case=='competing_thinker':
        lines[-1] = lines[-1].replace('but there was still time.', 'but there was still time, Ada thought.')
    elif case=='new_participant':
        lines[-1] = lines[-1].replace('By the end of the week,','Ada entered the room. By the end of the week,')
    elif case=='reused_title':
        lines.append('A second Mrs. Tanner stepped into the hall.')
    elif case=='elapsed':
        lines.append('In a second Mrs. Tanner was gone.')
    elif case=='separate':
        lines.append('Ada spoke to Mrs. Tanner.')
    elif case=='uncertain_statement':
        lines[-1] = lines[-1].replace('By the end of the week,','Perhaps')
    document = Document('A friendly visit','text','edition',[Block(str(i),line,{}) for i,line in enumerate(lines)])
    prior = plan(document,{'full_cast':{}},rule_revision='faithful-596')['full_cast']
    config = {}
    if case=='both_pinned':
        config['roles'] = {row['id']:{'label':row['label']} for row in prior['roles']
                           if row['label'] in ('Flick','Lady Evelyn')}
    draft = Analysis(document,config,identity={},identity_revision=for_rules(RULES),shared_speech=True)
    pairs = [row['forms'] for row in draft.discovery['identity_links'] if row.get('basis')=='narrated_familiar_name']
    assert pairs==({'reciprocal':[['Lady Evelyn','Flick'],['Ada','Mrs. Tanner']],
                    'elapsed':[['Lady Evelyn','Flick'],['Ada','Mrs. Tanner']],
                    'reused_title':[['Lady Evelyn','Flick']],
                    'separate':[['Lady Evelyn','Flick']],
                    'one_available':[['Ada','Mrs. Tanner']],
                    'both_pinned':[['Ada','Mrs. Tanner']]}.get(case,[]))
