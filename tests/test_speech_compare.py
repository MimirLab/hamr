import pytest

from audiobook.speech_compare import comparison_tokens as c,negations,quantities
from audiobook.speech_compare import mathematical_markers as math


def test_place_initial_only_accepts_its_exact_spoken_letter():
    from audiobook.speech_compare import notation_observation

    expected = 'He has business at L—'
    for spelling in ('L','El','Ell','Elle'):
        assert c(notation_observation(expected,f'He has business at {spelling}'))==c(expected)
    for observed in ('He has business at least','He has business Adele','He has business at M',
                     'He has business at L today'):
        assert c(notation_observation(expected,observed))!=c(expected)
    assert notation_observation('He wrote L—','He wrote Elle')=='He wrote Elle'


def test_observed_year_pairs_need_the_same_value_and_surrounding_words():
    from audiobook.speech_compare import notation_observation

    expected = 'From the 1930s into the 1940s, and later in 1957, the figures changed.'
    observed = 'From the nineteen thirties into the nineteen forties, and later in nineteen fifty seven, the figures changed.'
    assert c(notation_observation(expected,observed))==c(expected)
    wrong_value = observed.replace('fifty seven','fifty eight')
    assert quantities(c(notation_observation(expected,wrong_value)))!=quantities(c(expected))
    assert notation_observation('in 1957 the total fell','in nineteen, fifty seven the total fell')=='in nineteen, fifty seven the total fell'
    assert notation_observation('in 1957 the total fell','she called nineteen fifty seven then')=='she called nineteen fifty seven then'


def test_rank_decades_retain_their_number_and_plural_scope():
    expected = 'A few level 30’s and a level 50 entered the hall.'
    assert c(expected) == c('A few level thirties and a level fifty entered the hall.')
    assert quantities(c(expected)) == ['30','50']
    assert c(expected) != c('A few level forties and a level fifty entered the hall.')
    assert c('They used levels 20s and level 90s.') == c('They used levels twenties and level nineties.')
    assert c('It took 30s to descend one level.') != c('It took thirties to descend one level.')


def test_spoken_plural_numbers_match_the_printed_value_with_local_scope():
    from audiobook.speech_compare import notation_observation as compare

    for source,observed in (
        ('She was in her early 20s when it started.', 'She was in her early twenties when it started.'),
        ('They were in the low- to mid- 40s.', 'They were in the low to mid forties.'),
        ('The team was mostly in the Level 30s and 40s.', 'The team was mostly in the level thirties and forties.'),
        ('There were a few 47s, 48s in there.', 'There were a few forty sevens, forty-eights in there.'),
        ("It felt like the 80's in that shop.", 'It felt like the eighties in that shop.'),
        ('They were already in their mid-20s.', 'They were already in their mid twenties.'),
    ):
        assert c(compare(source,observed))==c(source)
    for source,observed in (
        ('She was in her late 20s when it started.', 'She was in her late thirties when it started.'),
        ('There were a few 47s, 48s in there.', 'There were a few forty sevens, forty-sevens in there.'),
        ('There were a few 47s, 48s in there.', 'There were a few forty sevens in there.'),
        ('They were in the 80s at the time.', 'They were in the nineteen eighties at the time.'),
        ('It took 30s to descend.', 'It took thirties to descend.'),
        ('He enabled the 30s timeout.', 'He enabled the thirties timeout.'),
        ('She signed onto the XR-47s unit.', 'She signed onto the XR forty sevens unit.'),
        ('The 40S subunit is smaller.', 'The forties subunit is smaller.'),
        ('She wrote those in her 20s.', 'She bought those in her twenties.'),
    ):
        assert c(compare(source,observed))!=c(source)


def test_letter_grade_comparison_requires_the_exact_modifier():
    from audiobook.rank_modifiers import spoken_notation

    expected = 'C+-ranked dungeon Abyssal Crater has been cleared!'
    assert c(expected)==c('C plus ranked dungeon Abyssal Crater has been cleared.')
    assert c(expected)==c('c+ ranked dungeon abyssal crater has been cleared.')
    assert c(expected)!=c('C ranked dungeon Abyssal Crater has been cleared.')
    assert c(expected)!=c('C minus ranked dungeon Abyssal Crater has been cleared.')
    assert c(expected)!=c('B plus ranked dungeon Abyssal Crater has been cleared.')
    assert c(expected)!=c('C<unk> ranked dungeon Abyssal Crater has been cleared.')
    assert c('Rank: B-.')==c('Rank B minus.')
    assert c('The F- and E-rank dungeons opened.')==c('The F and E rank dungeons opened.')
    calculation = 'The recipe calls for 2 + 1 teaspoons.'
    assert spoken_notation(calculation)==calculation


def test_roman_part_transcriptions_keep_the_value_and_each_neighbor():
    from audiobook.speech_compare import notation_observation as compare

    cases = [
        ('Number twenty six, The River (II)','Number 26, The River two','Number 26, The River three'),
        ('Number twenty six, The River (II)','Number 26, The River the second.','Number 26, The River the third.'),
        ('Clear Water I [Epic] Damage doubles.', 'Clear Water 1 epic damage doubles.',
         'Clear Water 2 epic damage doubles.'),
        ('17. At the Gate (III) They waited.','17. At the Gate 3, they waited.','17. At the Gate 2, they waited.'),
        ('Keen Aim I (Active) [Common] Range improves.','Keen Aim 1 active common range improves.',
         'Keen Aim 01 active common range improves.'),
        ('It reached tier II—then changed.','It reached tier 2 then changed.','It reached tier 2 and changed.'),
        ('Stage I Powers: Hidden Light.','Stage one powers hidden light.','Stage two powers hidden light.'),
        ('Clear Water II (Common).','Clear Water 2 Common.','Clear Water 2 rare.'),
        ('Iron Shield II Tier: Rare The barrier lasts five seconds.',
         'Iron Shield 2 tier rare. The barrier lasts five seconds.',
         'Iron Shield 3 tier rare. The barrier lasts five seconds.'),
        ('Soul Weapon: Spirit Sword I (Common) Berserker [Common]: They waited.',
         'Soul weapon, Spirit Sword 1, common. Berserker, common. They waited.',
         'Soul weapon, Spirit Sword 2, common. Berserker, common. They waited.'),
    ]
    for expected,correct,wrong in cases:
        assert c(compare(expected,correct))==c(expected)
        assert c(compare(expected,wrong))!=c(expected)
    assert compare('In class I saw it.','In class one saw it.')=='In class one saw it.'
    assert compare('Iron Shield I, tier rare.', 'Iron Shield one, tier rare.') == (
        'Iron Shield one, tier rare.')
    assert c(compare('Iron Shield II Tier: Rare', 'Iron Shield two tier common'))!=(
        c('Iron Shield II Tier: Rare'))
    assert compare('The Room (II)','The Room the second')=='The Room the second'
    for heard in ('Number 26, The Stream the second.', 'Number 26, The River a second.',
                  'Number 26, The River the second time.'):
        assert compare('Number twenty six, The River (II)',heard)==heard
    assert compare('The Room (I) was empty.','The Room one was empty.')=='The Room one was empty.'
    assert compare('At this stage I promise to wait.','At this stage one promise to wait.') == (
        'At this stage one promise to wait.')
    assert compare('I (Common).','One common.') == 'One common.'
    assert compare('In Local Class I (Common) studied letters.',
                   'In local class one common studied letters.') == 'In local class one common studied letters.'


def test_an_explicit_rank_keeps_its_value_when_the_next_word_changes():
    from audiobook.pipeline import critical
    from audiobook.speech_compare import notation_observation as compare

    printed = 'North Flame, Tier II, held the door.'
    recognized = 'North Flame, Tier two, hold the door.'
    assert compare(printed,recognized)=='North Flame, Tier II, hold the door.'
    assert c(compare(printed,recognized))!=c(printed)
    assert 'quantity' not in critical(printed,recognized)
    assert 'quantity' in critical(printed,recognized.replace('two','three'))
    changed_anchor = recognized.replace('Flame','Rain')
    assert compare(printed,changed_anchor)==changed_anchor
    duplicate = recognized+' North Flame, Tier three.'
    assert compare(printed,duplicate)==duplicate
    expected_twice = printed+' Then North Flame, Tier III, was summoned.'
    assert compare(expected_twice,recognized)==recognized
    expected_one = 'North Flame, Tier I, held the door.'
    heard_one = recognized.replace('two','one')
    assert compare(expected_one,heard_one)==heard_one


def test_roman_level_and_world_rank_match_only_the_same_source_value():
    from audiobook.speech_compare import notation_observation as compare

    cases = (
        ('They had a Level IV Epic skill.', 'They had a level four epic skill.',
         'They had a level five epic skill.'),
        ('The instructions say Level V or above.', 'The instructions say level 5 or above.',
         'The instructions say level 5 or below.'),
        ('It had just reached Level III. They tested it.', 'It had just reached level three. They tested it.',
         'It had just reached level two. They tested it.'),
        ('Her World Rank 3 earned a prize.', 'Her world rank III earned a prize.',
         'Her world rank IV earned a prize.'),
    )
    for expected,correct,wrong in cases:
        assert c(compare(expected,correct))==c(expected)
        assert c(compare(expected,wrong))!=c(expected)
    for expected,observed in (
        ('At this level I can help.', 'At this level one can help.'),
        ('The marked switch is Level V.', 'The marked switch is level five.'),
        ('They had a Level IV Epic skill.', 'They had a Level 04 epic skill.'),
        ('They had a Level IV Epic skill.', 'They had a Level 4.5 epic skill.'),
        ('She took rank 3 to the shop.', 'She took rank III to the shop.'),
    ):
        assert c(compare(expected,observed))!=c(expected)


def test_saint_place_and_attested_compound_keep_surrounding_words():
    from audiobook.speech_compare import notation_observation as compare

    expected = 'The crystalback specimen crossed Lake Saint Claire.'
    assert c(compare(expected,'The crystal back specimen crossed Lake St. Claire.'))==c(expected)
    assert c(compare(expected,'The crystal specimen crossed Lake St. Claire.'))!=c(expected)
    assert c(compare(expected,'The crystal back specimen crossed Lake Street Claire.'))!=c(expected)
    assert compare('The Saint spoke.','The St. spoke.')=='The St. spoke.'


def test_resummoning_spelling_keeps_the_action_and_its_neighbors():
    from audiobook.speech_compare import notation_observation as compare

    for verb in ('summon','summoned','summoning','summons'):
        expected = f'They watched her re-{verb} the creature.'
        assert c(compare(expected,f'They watched her re{verb} the creature.'))==c(expected)
        assert c(compare(expected,f'They watched her {verb} the creature.'))!=c(expected)
        assert c(compare(expected,f'They watched him re{verb} the creature.'))!=c(expected)
    assert c(compare('She will re-sign the letter.','She will resign the letter.'))!=c('She will re-sign the letter.')


def test_isolated_hesitation_spelling_keeps_other_interjections_and_measurements_distinct():
    from audiobook.speech_compare import notation_observation

    for expected in ('“Hmm.”','"Hmm,"','“Hmm…”'):
        assert notation_observation(expected,'Mm.')==expected
        assert not math(notation_observation(expected,'Mm.'))
    for expected in ('“Mhm.”','“Hmph.”','“Argh!”','“Hmm, let me think.”'):
        assert notation_observation(expected,'Mm.')=='Mm.'
    assert notation_observation('“Hmm.”','Mm, yes.')=='Mm, yes.'
    assert notation_observation('“Hmm.”','2 mm.')=='2 mm.'
    assert math('The gap was 2 mm.')=={'unit:millimeter':1}


def test_standalone_vocalizations_do_not_create_millimeter_disagreements():
    from audiobook.pipeline import corroborated, critical
    from audiobook.speech_compare import mathematical_disagreement, notation_observation

    for expected, observed in (
        ('“Mhm,”', 'Mm.'),
        ('“Mm.”', 'Ooh.'),
        ('"ARGH!!!"', 'Mm'),
        ('Ooh.', 'Mm.'),
    ):
        assert not mathematical_disagreement(expected, observed)
        assert c(notation_observation(expected, observed)) != c(expected)
        assert 'math_or_unit' not in critical(expected, observed)
        assert 'math_or_unit' not in corroborated(expected, observed, observed)
    for expected, observed in (
        ('Ooh.', '5 mm.'),
        ('Distance, mm', 'Distance, m'),
        ('mm', 'Ooh.'),
        ('"mm."', 'Ooh.'),
        ('The gap was 5 mm.', 'The gap was 5 cm.'),
    ):
        assert mathematical_disagreement(expected, observed)
        assert 'math_or_unit' in critical(expected, observed)


def test_acknowledgment_spelling_preserves_the_sound_and_measurements():
    from audiobook.speech_compare import notation_observation as compare

    for expected,observed in [
        ('“Mhm!”','Mm-hmm.'),
        ('“Mhm. Put it by the gate.”','Mm-hm. Put it by the gate.'),
        ('She said mm-hmm and took the key.','She said mhm and took the key.'),
    ]:
        assert c(compare(expected,observed))==c(expected)
        assert math(compare(expected,observed))==math(expected)
    assert compare('Mhm.','Uh-uh.')=='Uh-uh.'
    assert compare('Mhm.','Hmm.')=='Hmm.'
    assert compare('Mhm.','Yes.')=='Yes.'
    assert compare('“Mhm.”','Mm-hmm, no.')=='Mm-hmm, no.'
    assert compare('Cut it to 8 mm.','Cut it to 8 mm-hmm.')=='Cut it to 8 mm-hmm.'
    assert math('Mhm. Keep it at 8 mm.')=={'unit:millimeter':1}
    assert math('Mm-hmm. Keep it at 8 mm.')=={'unit:millimeter':1}
    assert math('Mm-hmm. Keep it at 8 cm.')=={'unit:centimeter':1}


def test_labelled_codename_spacing_keeps_letters_digits_and_site():
    from audiobook.speech_compare import notation_observation as compare

    expected = 'Gate, codename: JX0042, is ready.'
    correct = 'Gate, codename jx 0042, is ready.'
    assert c(compare(expected,correct))==c(expected)
    assert c(compare(expected,correct.replace('codename','codenamed')))!=c(expected)
    for observed in (
        correct.replace('0042','42'), correct.replace('0042','0043'),
        correct.replace('jx','js'), correct.replace('is ready','was ready'),
        correct.replace('codename','serial'), correct.replace('0042','0042.5'),
    ):
        assert compare(expected,observed)==observed
    assert compare('The plane had JX0042 on its door.','The plane had JX 0042 on its door.')==(
        'The plane had JX 0042 on its door.')


def test_dictionary_name_spelling_keeps_distinct_cast_names():
    from audiobook.speech_compare import notation_observation as compare

    expected = 'Cale lowered his sword.'
    observed = 'Kale lowered his sword.'
    assert c(compare(expected,observed,name_roles={'Cale':{'cale-id'}}))==c(expected)
    assert c(compare(expected,observed,name_roles={'Cale':{'cale-id'},'Kale':{'kale-id'}}))!=c(expected)
    assert c(compare(expected,'Gail lowered his sword.'))!=c(expected)


def test_dictionary_name_spelling_survives_an_expanded_have_contraction():
    from audiobook.speech_compare import notation_observation as compare

    printed = 'But Neal would’ve felt it. No, he was sure.'
    heard = 'But Neil would have felt it. No, he was sure.'
    assert c(compare(printed,heard,name_roles={'Neal':{'neal'}}))==c(printed)
    assert c(compare(printed,heard,name_roles={'Neal':{'neal'},'Neil':{'neil'}}))!=c(printed)
    assert c(compare(printed,heard.replace('No','Now')))!=c(printed)
    assert c(compare(printed,heard.replace('would have','would')))!=c(printed)
    assert c(compare('We would have told Neal before dark.', 'We would’ve told Neil before dark.'))==(
        c('We would have told Neal before dark.'))


def test_lexical_homophones_require_an_unambiguous_printed_word_site():
    from audiobook.speech_compare import notation_observation as compare

    pairs = (
        ('He threw the orb at the Roc.', 'He through the orb at the rock.'),
        ('The hoard held steel.', 'The horde held steal.'),
        ('Her soul warmed the room.', 'Her sole warmed the room.'),
        ('A boar came from the woods.', 'A bore came from the woods.'),
        ('I do not know the World Ranker.', 'I do not know the world rancor.'),
        ('The fire will raze this shed.', 'The fire will raise this shed.'),
        ('They were meting out punishment.', 'They were meeting out punishment.'),
        ('A bite leaves a mark. It bites hard.', 'A bight leaves a mark. It bights hard.'),
    )
    for expected,observed in pairs:
        assert c(compare(expected,observed))==c(expected)
    expected = 'The Roc lowered its wings.'
    alternate = 'The Rock lowered its wings.'
    roles = {'Thunder Roc':{'creature'},'Red Rock':{'guide'}}
    assert compare(expected,alternate, name_roles=roles)==alternate
    alternate = 'The world rancor walked in.'
    assert compare('The world ranker walked in.',alternate,name_roles={'Rancor':{'guard'}})==alternate
    for source,observed in (
        ('He stood on the bough.','He stood on the bow.'),
        ('Reina stepped back.','Raina stepped back.'),
        ('He threw the red orb.','He through the blue orb.'),
        ('He threw the red orb.','He through a red orb.'),
        ('He threw the red orb.','He through not the red orb.'),
        ('He inspected five steel bars.','He inspected four steal bars.'),
        ('Open the rock_store file.','Open the roc_store file.'),
        ('Roc.','Rock.'),
        ('I do not know the World Ranker.', 'I do know the world rancor.'),
        ('I do not know the World Ranker.', 'I do not know the world rank.'),
        ('The fire will raze this shed.', 'The fire will raise the shed.'),
        ('They were meting out punishment.', 'They were meeting their punishment.'),
        ('It bites down hard.', 'It bits down hard.'),
    ):
        assert c(compare(source,observed))!=c(source)



def test_written_out_one_matches_won_at_the_same_printed_word_site():
    from audiobook.speech_compare import notation_observation as compare

    for source, observed in (
        ('Our team won. The crowd cheered.', 'Our team one. The crowd cheered.'),
        ('Their side won nine times.', 'Their side one nine times.'),
    ):
        assert c(compare(source,observed))==c(source)
    for source, observed in (
        ('Our team won.', 'Our team 1.'),
        ('The team won six games.', 'The team one seven games.'),
        ('She won nine times.', 'She one times.'),
        ('She saw one boat.', 'She saw won boat.'),
        ('He paid five won.', 'He paid five one.'),
        ('He paid ten thousand won.', 'He paid ten thousand one.'),
        ('The Korean won rose.', 'The Korean one rose.'),
        ('The won rose.', 'The one rose.'),
        ('She saw Won yesterday.', 'She saw one yesterday.'),
    ):
        assert compare(source,observed)==observed
    observed = 'She saw one yesterday.'
    assert compare('She saw won yesterday.',observed,name_roles={'Won':{'person'}})==observed


def test_letter_rank_homophones_keep_grade_words_modifiers_and_names():
    from audiobook.speech_compare import notation_observation as compare

    for source,observed in (
        ('She opened the C-grade chest.', 'She opened the sea grade chest.'),
        ('It reached tier C after dark.', 'It reached tier see after dark.'),
        ('The C plus ranked dungeon sealed.', 'The sea plus ranked dungeon sealed.'),
        ('She entered a D-ranked dungeon.', 'She entered a de-ranked dungeon.'),
        ('The D plus ranked tower sealed.', 'The dee plus ranked tower sealed.'),
    ):
        assert c(compare(source,observed))==c(source)
    for source,observed in (
        ('Her name was C and she carried a satchel.','Her name was Sea and she carried a satchel.'),
        ('Scale the C-grade tower at dawn.','Scale the sea gate tower at dawn.'),
        ('The C plus ranked dungeon sealed.','The sea ranked dungeon sealed.'),
        ('They used C++ grade software.','They used sea grade software.'),
        ('Her grade was C.','Her grade was D.'),
        ('The kayak crossed a sea by night.','The kayak crossed a C by night.'),
        ('She entered a D-ranked dungeon.', 'She entered a de-ranked tower.'),
        ('She entered a D-ranked dungeon.', 'She entered a de ranked dungeon.'),
        ('She entered a D plus ranked dungeon.', 'She entered a de-ranked dungeon.'),
        ('She entered a D-graded dungeon.', 'She entered a de-graded dungeon.'),
        ('The clerk de-ranked the dungeon.', 'The clerk D-ranked the dungeon.'),
    ):
        assert c(compare(source,observed))!=c(source)


def test_marked_opening_hesitation_retains_the_sound_and_neighboring_words():
    from audiobook.speech_compare import notation_observation as compare

    for source,observed in (
        ('“…Uhh—wait—hold the door.”','Uh, wait, hold the door.'),
        ("‘Err… it's stuck again,’ she said.","Er, it's stuck again, she said."),
    ):
        assert c(compare(source,observed))==c(source)
    for source,observed in (
        ('“Uhh—wait here.”','Um, wait here.'),
        ('“Uhh—wait here.”','Wait here.'),
        ('“Uhh—wait here.”','Uh, wait there.'),
        ("‘Err… it's stuck again,’ she said.","Or it's stuck again, she said."),
        ('Err… if you dare.','Er, if you dare.'),
        ('They err when they rush.','They er when they rush.'),
        ('“Uhh...!”','Uh!'),
    ):
        assert c(compare(source,observed))!=c(source)


def test_quoted_sentence_hesitation_retains_words_without_treating_duration_as_asr():
    from audiobook.speech_compare import notation_observation as compare

    # A real request shape: the pause starts a later sentence in the same quote.
    source = '"…Right. Uhh, pretty good, actually. Pretty good,"'
    observed = 'Right. Uh, pretty good actually. Pretty good.'
    assert c(compare(source,observed))==c(source)
    assert c(compare('“Really? Uhhh, let me check.”','Really? Uh, let me check.'))==c('“Really? Uhhh, let me check.”')
    for expected,heard in (
        (source,'Right. Um, pretty good actually. Pretty good.'),
        (source,'Right. Pretty good actually. Pretty good.'),
        (source,'Right. Uh, pretty bad actually. Pretty good.'),
        ('Right. Uhh, pretty good.','Right. Uh, pretty good.'),
        ('“Right, Uhh, pretty good.”','Right, Uh, pretty good.'),
        ('“Right. Uhh, Pretty arrived.”','Right. Uh, Pretty arrived.'),
        ('“Uhh—”','Uh'),
        ('“Take me with you. I—ahh!”','Take me with you. I ah'),
    ):
        assert c(compare(expected,heard))!=c(expected)
    assert compare(source,observed,name_roles={'Uhh':{'a-person'}})==observed


def test_bare_volt_needs_measurement_context():
    from audiobook.speech_compare import mathematical_markers

    for text in ('She used Volt Step.', 'He tried a Volt Step.', 'Three. Volt Step was next.',
                 'Skills: Iron Wall one. Volt Surge two.', 'Skills: Iron Wall 1, Volt Surge 2.'):
        assert 'unit:volt' not in mathematical_markers(text)
    for text in ('The signal dropped by one volt.', 'It fell by a volt.',
                 'The volt is the unit of electrical potential.', 'Use one volt per meter.',
                 'The device outputs a volt at full load.', 'The meter showed five volts.'):
        assert mathematical_markers(text)['unit:volt']==1
    assert c('She used Volt Step.')!=c('She used Vault Step.')


def test_first_person_dunno_retains_the_subject_and_negation():
    from audiobook.pipeline import critical

    printed = '“I dunno… I guess it just felt right?”'
    assert c(printed)==c('I don’t know. I guess it just felt right.')
    assert c(printed)==c('I do not know. I guess it just felt right.')
    assert negations(c(printed))==1
    assert 'negation' in critical(printed,'I know. I guess it just felt right.')
    assert c('I dunno yet.')!=c('You do not know yet.')
    assert c('I, Dunno, object.')!=c('I do not know. Object.')
    assert c('I Dunno.')!=c('I do not know.')
    assert c('I dunno.md')!=c('I do not know.md')


def test_brief_subjectless_negation_retains_the_other_words():
    from audiobook.speech_compare import notation_observation

    source = '“Don’t know,” she whispered.'
    evidence = {}
    normalized = notation_observation(source,'Dunno, she answered.',brief_negation_evidence=evidence)
    assert c(normalized)==c('Don’t know, she answered.')
    assert c(normalized)!=c(source)
    assert evidence['reductions'][0]['observed']=='Dunno'
    for heard in ('I dunno, she whispered.', 'Dunno why, she whispered.', 'Know, she whispered.'):
        assert c(notation_observation(source,heard))!=c(source)
    assert c(notation_observation('Don’t know.','Dunno.'))==c('Don’t know.')


def test_terminal_too_matches_the_same_spoken_site_without_erasing_quantities():
    from audiobook.pipeline import critical
    from audiobook.speech_compare import notation_observation

    source = 'He upgraded it to B-rank too—then they left.'
    for spoken in ('two','2'):
        heard = f'He upgraded it to B rank {spoken}. Then they left.'
        assert 'quantity' not in critical(source,heard)
    result = notation_observation('She noticed the red marks too. He closed the book.',
                                  'She noticed the marks two. He closed the book.')
    assert c(result)==c('She noticed the marks too. He closed the book.')
    assert c(result)!=c('She noticed the red marks too. He closed the book.')
    for heard in ('She noticed those 2.5 marks.', 'She noticed those 2,000.', 'She noticed those three.'):
        assert 'quantity' in critical('She noticed those too.',heard)
    assert 'quantity' in critical('She printed two copies.','She printed too copies.')
    repeated = 'She liked those two. He smiled. She liked those too. He smiled.'
    ambiguous = 'She liked those two. He smiled. She liked those two. He smiled.'
    assert notation_observation(repeated,ambiguous)==ambiguous


def test_footlong_compound_retains_other_words_and_units():
    from audiobook.pipeline import critical
    from audiobook.speech_compare import notation_observation

    source = 'He watched a footlong crack in the glass.'
    recognized = 'He saw a foot-long crack in the glass.'
    assert 'math_or_unit' not in critical(source,recognized)
    assert c(notation_observation(source,recognized))==c('He saw a footlong crack in the glass.')
    for changed in ('He watched a yard-long crack in the glass.',
                    'He watched a two-foot-long crack in the glass.'):
        assert critical(source,changed) & {'quantity','math_or_unit'}


def test_marked_colloquial_whooping_keeps_other_words_in_review():
    printed = 'Leave soon, or the guard will give you an ass whooping.'
    assert c(printed)==c('Leave soon, or the guard will give you an ass whoopin\'.')
    assert c(printed)==c('Leave soon, or the guard will give you an ass-whoopin’.')
    assert c(printed)!=c('Leave sooner. The guard will give you an ass whoopin’.')
    assert c(printed)!=c('Leave soon, or the guard will give you an ass whoop in.')
    assert c('A whoopin’ cough.')!=c('A whooping cough.')
    assert c('Open ass whoopin\'.md')!=c('Open ass whooping.md')


def test_dialogue_reductions_preserve_the_object_and_the_rest_of_the_line():
    assert c('“C’mon, they had one of ‘em.”')==c('“Come on, they had one of them.”')
    assert c("C'mon, They went with 'em.")==c('Come on, they went with them.')
    assert c('C’mon, take one of ’em.')!=c('Come on, take two of them.')
    assert c('C’mon, take one of ’em.')!=c('Come on, take one of him.')
    assert c("Stick with 'Em' and Jay.")!=c('Stick with them and Jay.')
    assert c("The report is in 'em.txt.")!=c('The report is in them.txt.')
    assert c("Open c'mon.txt.")!=c('Open come on.txt.')


def test_colloquial_short_forms_match_only_expected_reading():
    from audiobook.speech_compare import notation_observation

    assert c("Wait, y'know what I meant.")==c('Wait, you know what I meant.')
    assert c("Wait, y'know what I meant.")!=c('Wait, you know what you meant.')
    assert c("Open y'know.txt.")!=c('Open you know.txt.')
    pairs = [
        ('It kind of worked.', 'It kinda worked.'),
        ('I already knew that, kind of.', 'I already knew that, kinda.'),
        ('He was going to save it.', 'He was gonna save it.'),
        ("I'm not going to ask again.", "I'm not gonna ask again."),
        ("She's probably gonna meet him.", "She's probably going to meet him."),
    ]
    for source,heard in pairs:
        assert c(notation_observation(source,heard))==c(source)
    for source,heard in [
        ('It kind of worked.', 'It kinda failed.'),
        ('She is going to Paris.', 'She is gonna Paris.'),
        ('She is going to work.', 'She is gonna work.'),
        ('She is going to see him.', "She isn't gonna see him."),
        ('She is going to see him.', 'She is gonna see them.'),
        ('Open kind of.txt.', 'Open kinda.txt.'),
        ('It kind of worked, but it kind of worked.', 'It kinda worked, but it kinda worked.'),
    ]:
        assert c(notation_observation(source,heard))!=c(source)


def test_marked_object_pronoun_with_a_particle_keeps_object_and_direction():
    assert c("They were taking 'em out first.")==c('They were taking them out first.')
    assert c("They took ’em back.")==c('They took them back.')
    assert c("They took ’em off.")!=c('They took them out.')
    assert c("They took ’em off.")!=c('They took him off.')
    assert c("They took ‘Em’ out first.")!=c('They took them out first.')


def test_copula_reduction_only_applies_to_a_predicate():
    assert c("The captain’s sorry she arrived late.")==c('The captain is sorry she arrived late.')
    assert c("The captain's ready to leave.")==c('The captain is ready to leave.')
    assert c("The captain's not ready to leave.")==c('The captain is not ready to leave.')
    assert c("The captain's not ready to leave.")!=c('The captain is ready to leave.')
    assert c("The captain's ready room.")!=c('The captain is ready room.')
    assert c("The captain's sorry mistake.")!=c('The captain is sorry mistake.')
    assert c("The captain's finished the letter.")!=c('The captain is finished the letter.')
    assert c("The captain's sorry she arrived.")!=c('The captain was sorry she arrived.')


def test_parallel_terminal_predicate_can_confirm_the_copula():
    assert c("You're done. Your whole village’s done!") == c(
        "You're done. Your whole village is done!")
    assert c('"I am done. The workshop’s done."') == c(
        '"I am done. The workshop is done."')
    assert c("You're done. Your whole village's done!") != c(
        "You're done. Your whole village has done!")
    assert c("You're done. Your whole village's done!") != c(
        "You're done. Your whole village is not done!")
    assert c("You're done. The operator's done the inventory.") != c(
        "You're done. The operator is done the inventory.")
    assert c("You have done it. Your village's done.") != c(
        "You have done it. Your village is done.")
    assert c('"You are done." "Your village’s done."') != c(
        '"You are done." "Your village is done."')


def test_measurement_predicate_uses_the_contracted_copula():
    source = "The kitten’s the size of a wolf."
    assert c(source) == c('The kitten is the size of a wolf.')
    assert c(source) != c('The kitten is the size of a fox.')
    assert c(source) != c('The kitten is not the size of a wolf.')
    assert c("The gate's not the width of that doorway.") == c(
        'The gate is not the width of that doorway.')
    assert c("The gate's width surprised her.") != c('The gate is width surprised her.')
    assert c("The model's The Size of Life label peeled.") != c(
        'The model is The Size of Life label peeled.')


def test_obligation_reduction_needs_an_auxiliary_and_a_verbal_object():
    assert c("You've gotta give me time.")==c('You have got to give me time.')
    assert c("We have gotta tell her.")==c('We have got to tell her.')
    assert c("You've gotta give me time.")!=c('You have got to give us time.')
    assert c("You've gotta give me time.")!=c('You have got to give me no time.')
    assert c("You've gotta friend.")!=c('You have got to friend.')
    assert c("You've gotta idea.")!=c('You have got to idea.')
    assert c("You've gotta place to go.")!=c('You have got to place to go.')
    assert c('Gotta is written down.')!=c('Got to is written down.')



def test_book_identifier_formatting_preserves_each_digit_and_distinct_counts():
    assert c('ISBN: 9781122334455')==c('ISBN 978-1122-334455')
    assert quantities(c('ISBN: 9781122334455'))!=quantities(c('ISBN 978-1122-3344550'))
    assert quantities(c('ISBN: 9781122334455'))!=quantities(c('ISBN 978-1122-334456'))
    assert quantities(c('978 1122 334455'))==['978','1122','334455']


def test_hash_algorithm_spelling_preserves_variant_and_adjacent_quantities():
    from audiobook.speech_compare import notation_observation

    original = 'Compute two SHA-1 digests and compare the SHA-512/256 result.'
    asr = 'Compute 2 SHA1 digests and compare the SHA512/256 result.'
    assert c(original)==c(asr)
    assert quantities(c(original))==['2']
    assert c(notation_observation(original,asr.replace('SHA1','SHA one')))==c(original)
    assert c(notation_observation(original,asr.replace('SHA1','SHA two')))!=c(original)
    assert c(original)!=c(asr.replace('512/256','512/224'))
    assert c('Inspect the SHA-1s.')==c('Inspect the SHA1s.')
    assert c(notation_observation('Inspect the SHA-1s.','Inspect the SHA ones.'))==c('Inspect the SHA-1s.')
    assert c(notation_observation('Inspect the SHA-1s.','Inspect the SHA one.'))!=c('Inspect the SHA-1s.')
    assert notation_observation('Safer digest','Use SHA one.')=='Use SHA one.'


def test_percent_notation_preserves_rate_value_and_change_of_unit():
    assert c('A fifty percent chance')==c('A 50% chance')==c('A 50 per cent chance')
    assert c('A fifty percent chance')!=c('A 50 chance')
    assert c('50%')!=c('5%')
    assert c('50%')!=c('50 basis points')
    assert 'percent' not in c('5 % 2') and 'percent' not in c('printf 5%s')


def test_percentage_range_notation_requires_the_same_endpoints_and_site():
    from audiobook.pipeline import critical
    from audiobook.speech_compare import notation_observation

    spoken = 'A twenty to twenty five percent boost.'
    written = 'A 20-25% boost.'
    assert notation_observation(spoken,written) == 'A 20 to 25 percent boost.'
    assert not critical(spoken,written)
    assert not critical('A three point five to four point two five percent margin.','A 3.5–4.25% margin.')
    assert not critical('It rose by one million to two million percent.','It rose by 1000000-2000000%.')
    for unconfirmed in ('A 20-24% boost.','A 20-25% penalty.','A 20-25‰ boost.',
                        'A 20 minus 25 percent boost.','A 20-25% boost. A 20-25% boost.'):
        assert notation_observation(spoken,unconfirmed) == unconfirmed
        assert critical(spoken,unconfirmed)


def test_past_perfect_contractions_require_a_participle_that_excludes_would():
    assert c('She realized it’d helped.') == c('She realized it had helped.')
    assert c("He'd just taken six.") == c('He had just taken six.')
    assert c("They'd never seen it.") == c('They had never seen it.')
    assert c("They'd won.") == c('They had won.')
    assert c("They'd won.") != c('I had won.')
    assert c("They'd won.") != c('They had not won.')
    assert c("They'd win.") != c('They had won.')
    assert c("It'd helped.") != c('It helped.')
    assert c("It'd helped.") != c('It would have helped.')
    assert c("He'd read it.") != c('He had read it.')
    assert c("He'd help.") != c('He had help.')
    assert c("He'd helped.txt") != c('He had helped.txt')


def test_arrival_contraction_preserves_the_auxiliary_and_the_infinitive():
    assert c("The captain's come to help us.")==c("The captain has come to help us.")
    assert c("She’s just come to see you.")==c("She has just come to see you.")
    assert c("She's come to see you.")!=c("She is come to see you.")
    assert c("She's come to see you.")!=c("She has to come see you.")
    assert c("She's come to see you.")!=c("She has come to see them.")
    assert c("The captain's crew came to help.")!=c("The captain has crew came to help.")
    assert c("She's come to stay.txt")!=c("She has come to stay.txt")


def test_spoken_parenthesis_formatting_preserves_group_boundaries():
    expected = 'Open parenthesis, one plus two, close parenthesis.'
    assert c(expected)==c('Open parentheses, one plus two, close parentheses.')
    assert c(expected)!=c('Open parentheses, one plus two.')
    assert c(expected)!=c('Close parentheses, one plus two, open parentheses.')


def test_known_orthographic_compounds_do_not_permit_arbitrary_merges():
    assert c('Dust Bowl and MathML')==c('dustbowl and Math ML')
    assert c('The textbox and two textboxes')==c('The text box and two text boxes')
    assert c('Second textbox')!=c('Second box')
    assert c('Second para')!=c('Second parrot')
    assert c('Minimal DTBook')==c('Minimal DT book')
    assert c('Reflog Shortnames')==c('Ref Log Short Names')
    assert c('nowhere')!=c('now here')


def test_title_and_farewell_compounds_keep_their_neighbors_and_words():
    from audiobook.speech_compare import notation_observation as compare

    title = 'Without the Harbormasters, there would be no Luminous Faction.'
    assert c(compare(title,'Without the harbour masters there would be no Luminous Faction.'))==c(title)
    assert c(compare(title,'Without the harbor masters there would be no Luminous Faction.'))==c(title)
    assert c(compare(title,'Without the harbor master there would be no Luminous Faction.'))!=c(title)
    assert c(compare(title,'Without the harbour rangers there would be no Luminous Faction.'))!=c(title)
    assert c(compare(title,'Without any harbour masters there would be no Luminous Faction.'))!=c(title)
    assert compare('The harbour master waved.','The Harbormaster waved.')=='The harbour master waved.'

    farewell = 'Let me bid you good night.'
    assert c(compare(farewell,'Let me bid you goodnight.'))==c(farewell)
    assert c(compare(farewell,'Let me bid you goodnight when I return.'))!=c(farewell)
    assert c(compare(farewell,'Let me bid you good knight.'))!=c(farewell)

    reported = 'She was only feeling secondhand emotions.'
    for spelling in ('second hand', 'second-hand'):
        heard = reported.replace('secondhand', spelling)
        assert c(compare(reported,heard))==c(reported)
    assert c(compare(reported,'She was only feeling third hand emotions.'))!=c(reported)
    assert c(compare(reported,'She was only feeling second hand surprise.'))!=c(reported)


def test_on_ramp_spelling_keeps_the_exact_source_word_site():
    from audiobook.speech_compare import notation_observation

    source = 'They reached the on-ramp before dawn.'
    assert c(notation_observation(source, 'They reached the onramp before dawn.')) == c(source)
    assert c(notation_observation(source, 'They reached the onramp after dawn.')) != c(source)
    connected = 'A loading platform on ramp two was closed.'
    assert c(notation_observation(connected, 'A loading platform onramp two was closed.')) != c(connected)


def test_hyphenated_bigwig_matches_the_same_word_in_context():
    from audiobook.speech_compare import notation_observation

    source = 'His big-wig friends had already arrived.'
    heard = 'His bigwig friends had already arrived.'
    assert c(notation_observation(source,heard))==c(source)
    for expected,observed in ((source,'His bigwig colleagues had already arrived.'),
                              ('She adjusted the big wig before leaving.',
                               'She adjusted the bigwig before leaving.')):
        assert c(notation_observation(expected,observed))!=c(expected)


def test_treeline_spelling_keeps_the_surrounding_words():
    from audiobook.speech_compare import notation_observation

    source = 'They stopped below the treeline before dawn.'
    for spelling in ('tree line', 'tree-line'):
        heard = source.replace('treeline',spelling)
        assert c(notation_observation(source,heard))==c(source)
    for altered in ('They stopped above the tree line before dawn.',
                    'They stopped below the tree line after dawn.',
                    'They stopped below the tree lines before dawn.'):
        assert c(notation_observation(source,altered))!=c(source)


def test_spaced_everybody_keeps_recorded_insertions_and_omissions_visible():
    from audiobook.speech_compare import residual_edits

    expected = "(looking round with the most good-humoured dependence on every body's assent)"
    heard = 'Looking round with the most good-humoured dependence on everybody’s assent.'
    assert c('Every body was quiet.') == c('Everybody was quiet.')
    assert c(expected) == c(heard)
    edits = residual_edits(c(expected), c(heard + ' He.'))
    assert [(row['operation'],row['observed']) for row in edits] == [('insert',['he'])]
    assert c(expected) != c(heard.replace('everybody’s','every'))


def test_historical_compounds_compare_without_hiding_spoken_word_changes():
    from audiobook.speech_compare import residual_edits

    expected = 'I daresay we can go to the sand-pit to-morrow.'
    observed = 'I dare say we can go to the sandpit tomorrow.'
    assert c(expected) == c(observed)
    edits = residual_edits(c(expected), c(observed + ' Now.'))
    assert [(row['operation'], row['observed']) for row in edits] == [('insert', ['now'])]
    assert c(expected) != c(observed.replace('tomorrow', 'today'))
    assert c(expected) != c(observed.replace('sandpit', 'pit'))
    assert c('Good-bye to the gold-fish for ever.') == c('Goodbye to the goldfish forever.')
    assert c('Some day we can get on to the gate-house.') == c('Someday we can get onto the gatehouse.')


def test_pence_compounds_preserve_the_price_and_unit_for_both_observers():
    from audiobook.pipeline import corroborated, critical

    expected = 'The shop offered the crocodile-skin purse for nine-pence, without change.'
    first = expected.replace('nine-pence','ninepence')
    second = first.replace('crocodile-skin','crocodile skin').replace(', without',' without')
    assert c(expected)==c(first)==c(second)
    assert quantities(c(first))==['9']
    assert not critical(expected,first)
    assert not corroborated(expected,first,second)
    assert 'quantity' in critical(expected,first.replace('ninepence','sixpence'))
    assert 'math_or_unit' in critical(expected,first.replace('ninepence','nine shillings'))
    assert 'math_or_unit' in critical(expected,first.replace('ninepence','nine'))
    assert c('minus twopence')==c('minus two pence')
    assert c('Sixpence and twelve pence')==c('6 pence and twelvepence')


def test_printed_roman_amendment_labels_match_the_spoken_number():
    ref = 'Article the fifth [Amendment III]'
    assert c(ref)==c('Article the fifth, Amendment three.')
    assert quantities(c(ref))!=quantities(c('Article the fifth, Amendment four.'))
    assert c('Article the second [Amendment XXVII - Ratified 1992]')==c(
        'Article the second, Amendment twenty seven, ratified 1992.')
    assert c('The amendment I wrote')!=c('The amendment one wrote')
    assert c('[Amendment IIII]')!=c('[Amendment four]')


def test_domain_formatting_recovers_exact_digits_without_swallowing_quantities():
    from audiobook.speech_compare import notation_observation

    expected = 'The credit is www.example007.com. The count is six.'
    observed = 'The credit is WWW example 007.com. The count is six.'
    assert c(notation_observation(expected,observed))==c(expected)
    observed = 'The credit is WWW dot example 007 dot com. The count is six.'
    assert c(notation_observation(expected,observed))==c(expected)
    assert notation_observation(expected,observed.replace('007','07'))==observed.replace('007','07')
    assert notation_observation(expected,observed.replace('007','008'))==observed.replace('007','008')
    assert notation_observation(expected,observed.replace('example 007','example and 007'))==observed.replace('example 007','example and 007')

def test_cardinal_spellings_match_values_without_changing_critical_values():
    assert c('TWO')==c('2.')
    assert c('fifty-seven and four')==c('57 and 4')
    assert c('one hundred and twenty three')==c('123')
    assert c('0.08 mg')!=c('0.80 mg')
    assert c('-0.08 mg')!=c('0.08 mg')
    assert c('\u22120.08 mg')==c('-0.08 mg')
    assert c('\u22120.08 mg')!=c('0.08 mg')
    assert c('08')!=c('8')
    assert c('2.4.10')!=c('2.4.1')
    assert c('one or two')==['#1','or','#2']
    assert c('two three')==['#2','#3']


def test_spoken_padded_identifiers_allow_exact_asr_digits_without_masking_quantity_changes():
    from audiobook.speech_compare import notation_observation

    expected = 'Station zero one. Reading zero eight. The quantity was 0.08.'
    observed = 'Station 01. Reading 08. The quantity was 0.08.'
    assert c(notation_observation(expected,observed))==c(expected)
    assert quantities(c(notation_observation(expected,observed.replace('Reading 08','Reading 07'))))!=quantities(c(expected))
    assert c(notation_observation(expected,observed.replace('Station 01','Station 1'))) != c(expected)
    assert '01/08' in notation_observation(expected,'The date was 01/08.')

def test_negative_contractions_and_elongated_no_preserve_polarity():
    assert c("don't restart")==c('do not restart')
    assert c("can't restart")==c('cannot restart')
    assert c("won't restart")==c('will not restart')
    assert negations(c("He doesn't know"))==1
    assert negations(c('He does know'))==0
    assert negations(c('Nnnnno, not yet'))==2
    assert c('know')!=c('no')
    assert c('for')!=c('four')
    assert quantities(c('faculty, four'))==['4']


def test_have_contractions_preserve_subjects_and_modals():
    source = 'I’ve a very important message for Superintendent Falmouth.'
    assert c(source)==c('I have a very important message for Superintendent Falmouth.')
    assert c(source)!=c('Have a very important message for Superintendent Falmouth.')
    assert c("They've said he should've called.")==c('They have said he should have called.')
    assert c("They've said he should've called.")!=c('They have said he could have called.')
    assert c("I’d leave.")!=c('I had leave.')


def test_uncertainty_and_fraction_drops_are_not_hidden_by_matching_numbers():
    assert quantities(c('3.69 plus or minus 0.29'))==quantities(c('3.69 minus 0.29'))
    assert math('3.69 plus or minus 0.29')!=math('3.69 minus 0.29')
    assert c('3.69 ± 0.29')==c('3.69 plus or minus 0.29')
    assert quantities(c('one and one half pounds'))==quantities(c('one and one pounds'))
    assert math('one and one half pounds')!=math('one and one pounds')
    assert math('one quarter pounds')!=math('one half pounds')
    expected='one point two three four meters, with an uncertainty of five in the final digits'
    assert math(expected)==math('1.234 meters with uncertainty 5 in the last digits')
    assert math(expected)!=math('1.234 meters, five')
    assert math(expected)!=math('1.234 centimeters with uncertainty five in the final digits')


def test_unit_power_and_dimension_changes_remain_inspectable():
    assert math('6 square centimetres per gram')==math('6 cm² per gram')
    assert math('6 square centimeters per gram')!=math('6 centimeters per gram')
    assert math('6 square centimeters per gram')!=math('6 grams per square centimeter')
    assert math('45 degrees')==math('45°')
    assert math('one foot')==math('two feet')  # Values are checked separately.


def test_scientific_denominator_seconds_and_script_letters_are_distinct():
    assert quantities(c('per kilogram per square second'))==[]
    assert quantities(c('she came second'))==['ordinal:2']
    assert math('per square second')==math('per square seconds')
    assert math('m subscript p')!=math('m subscript e')
    assert math('alpha superscript minus one')!=math('alpha superscript one')


def test_calendar_ordinals_do_not_create_time_units():
    from audiobook.pipeline import critical

    expected = 'Her journey began March twenty second, with mission STS-76.'
    observed = 'Her journey began March 22nd, with mission STS-76.'
    assert not critical(expected,observed)
    assert 'quantity' in critical(expected,observed.replace('22nd','23rd'))
    assert math('The second runner waited one second.')=={'unit:second':1}
    assert math('First 8. Second 3.')=={}
    assert 'math_or_unit' in critical('Wait one second.','Wait one minute.')


def test_edition_clock_formatting_keeps_the_year_time_and_revision_exact():
    from audiobook.pipeline import corroborated, critical
    from audiobook.speech_compare import notation_observation

    expected = ('The ebook appeared on March seventeenth, twenty twenty five, '
                'eight oh nine P M and used revision 73ab021.')
    for clock in ('809 p.m.', '8.09pm', '8:09 P.M.'):
        heard = f'The e-book appeared on March 17, 2025, {clock} and used revision 73AB 021.'
        assert c(notation_observation(expected,heard)) == c(expected)
        assert not critical(expected,heard)
        for old,new in (('2025','2026'),('17','18'),('73AB 021','73AC021'),
                        ('73AB 021','73AB020'),('73AB 021','73AB021 7')):
            assert 'quantity' in critical(expected,heard.replace(old,new))
    assert 'math_or_unit' in critical(expected,heard.replace('P.M.','A.M.'))
    assert 'math_or_unit' in critical(expected,heard.replace(' P.M.',''))
    assert 'quantity' in corroborated(expected,heard.replace('8:09','8:10'),
                                      heard.replace('8:09','8:10').replace('e-book','ebook'))
    assert c('The report uses an E book.') != c('The report uses an ebook.')


def test_dotted_clock_needs_a_clock_cue_and_the_planned_reading():
    from audiobook.pipeline import critical
    from audiobook.speech_compare import notation_observation

    expected = 'At about twelve thirty o’clock the coach arrived.'
    heard = "At about 12.30 o'clock the coach arrived."
    assert c(notation_observation(expected,heard)) == c(expected)
    assert 'quantity' in critical(expected,heard.replace('12.30','12.31'))
    assert 'quantity' in critical(expected,heard.replace(" o'clock",''))
    assert 'quantity' in critical('At about twelve colon three zero o’clock the coach arrived.',heard)
    for literal in ('809', '8.09', '1,809 p.m.', '18.09 p.m.', '8.09.01 p.m.'):
        observed = f'The reading was {literal} then.'
        assert notation_observation('The reading was eight oh nine P M then.',observed) == observed
    assert c('The number was 73ab021.') != c('The number was 73AB 021.')


def test_clock_seconds_need_exact_fields_and_time_context():
    from audiobook.pipeline import critical

    expected = 'Atlantis touched down at 8:13:15 A M EDT.'
    observed = 'Atlantis touched down at 8 13 15 AM EDT.'
    assert not critical(expected,observed)
    assert 'quantity' in critical(expected,observed.replace('15','16'))
    assert 'quantity' in critical(expected,'Atlantis touched down at 8.1315 AM EDT.')
    assert c('Read codes 8 13 15 AM.')!=c('Read codes 8:13:15 AM.')
    assert 'math_or_unit' in critical(expected,'Atlantis touched down at 8 13 15 PM EDT.')


def test_explicit_spoken_seconds_can_follow_a_compact_observed_clock():
    from audiobook.pipeline import critical

    expected='It landed at eight thirteen and fifteen seconds A M EDT.'
    for observed in ('It landed at 813 and 15 seconds AM EDT.','It landed at 8 13 and 15 seconds AM EDT.'):
        assert not critical(expected,observed)
        assert 'quantity' in critical(expected,observed.replace('15','16'))
        assert 'math_or_unit' in critical(expected,observed.replace(' AM',' PM'))
    assert c('The countdown was 813 and 15 seconds AM.')!=c(expected)


def test_code_pair_observation_keeps_exact_letters_digits_and_sign_boundaries():
    from audiobook.pipeline import critical

    expected='Use zero seven A B, one one two three, and one one two four. Keep minus twelve degrees.'
    observed='Use 07AB-1123 and 1124. Keep -12 degrees.'
    assert not critical(expected,observed)
    for wrong in (observed.replace('1124','1125'),observed.replace('07AB','07AC'),
                  observed.replace('and 1124','and -1124'),observed.replace('-12','12')):
        assert 'quantity' in critical(expected,wrong)


def test_letter_and_spoken_digit_match_the_same_printed_alphanumeric_site():
    from audiobook.pipeline import critical
    from audiobook.speech_compare import notation_observation

    expected = 'Then came Elena, a former D2 pole vaulter, at level fifteen.'
    for heard in ('D two','D 2'):
        observed = expected.replace('D2',heard)
        assert c(notation_observation(expected,observed))==c(expected)
        assert not critical(expected,observed)
    for heard in ('D three','B two','D 2.5','D two-three'):
        assert 'quantity' in critical(expected,expected.replace('D2',heard))
    different_site = 'Then came Elena, a former D2 runner and a D two pole vaulter.'
    assert notation_observation(different_site.replace(' and a D two pole vaulter',''),
                                different_site)==different_site


def test_spoken_top_ranking_buckets_keep_their_values_when_adjacent_words_differ():
    from audiobook.pipeline import critical
    from audiobook.speech_compare import notation_observation

    expected = 'Logic said he’d cap out somewhere around the Top 40s, Top 30s. Gut feeling said much higher.'
    observed = expected.replace('Top 30s','top thirties').replace('Gut','Got')
    assert 'quantity' not in critical(expected,observed)
    assert c(notation_observation(expected,observed))!=c(expected)
    assert 'quantity' in critical(expected,observed.replace('thirties','fifties'))
    assert c('Only the top thirties advanced.')!=c('Only the top thirty advanced.')
    assert c('The top 30s delay ended.')!=c('The top thirty-second delay ended.')


def test_exact_decimal_repeats_and_formula_attachments():
    assert c('three point eight six one five nine two six seven double four')==c('3.8615926744')
    assert c('3.86159267 double 4')==c('3.8615926744')
    assert c('3.86159267 double four')!=c('3.861592674')
    assert c('double four')!=c('44')
    assert math('M subscript U')==math('M subscripts U')
    assert math('lambda bar subscript capital C')!=math('lambda subscript capital C')
    assert math('subscript capital C')!=math('subscript C')
    assert math('numerator one and denominator twelve')!=math('numerator twelve and denominator one')


def test_named_currency_symbol_keeps_exact_repeated_digits_in_literal_reading():
    expected='Type dollar sign, followed by three twos.'
    assert c(expected)==c('Type dollar sign followed by 3 2s.')
    assert quantities(c(expected))==['2','2','2']
    assert quantities(c(expected))!=quantities(c('Type dollar sign followed by three threes.'))
    assert quantities(c(expected))!=quantities(c('Type dollar sign followed by four twos.'))
    assert c(expected)!=c('Type $2.22.')
    assert c('I drew three twos.')!=c('I drew two two two.')


def test_dotted_currency_names_keep_the_same_currency_in_the_audio_check():
    assert c('Pay one hundred U S dollars.')==c('Pay one hundred U.S. dollars.')
    assert math('Pay one hundred U S dollars.')==math('Pay one hundred U.S. dollars.')
    assert math('Pay one hundred U.S. dollars.')!=math('Pay one hundred Canadian dollars.')
    assert math('Pay one hundred U.S. dollars.')!=math('Pay one hundred dollars.')


def test_audio_check_resolves_asr_currency_glyphs_without_changing_amount_or_currency():
    from audiobook.pipeline import critical

    expected='Lunch cost twelve pounds and fifty pence. The last ferry was seven hundred yen.'
    assert not critical(expected,'Lunch cost £12.50. The last ferry was ¥700.')
    assert not critical(expected,'Lunch cost £12.50. The last ferry was $700 yen.')
    assert 'quantity' in critical(expected,'Lunch cost £12.51. The last ferry was ¥700.')
    assert 'quantity' in critical(expected,'Lunch cost £12.50. The last ferry was $701 yen.')
    assert 'math_or_unit' in critical(expected,'Lunch cost €12.50. The last ferry was 700 yuan.')
    assert 'math_or_unit' in critical(expected,'Lunch cost £12.50. The last ferry was 700 dollars yen.')
    assert 'math_or_unit' in critical(expected,'Lunch cost twelve pounds and fifty cents. The last ferry was 700 yen.')


def test_recognizer_can_glue_a_printed_dollar_amount_to_the_previous_word():
    from audiobook.pipeline import critical
    from audiobook.speech_compare import notation_observation

    expected = 'Doctor Gray paid one hundred dollars for the repair. The key was on the shelf.'
    raw = 'Dr. Gray paid$100 for the repair. The key was on the shelf.'
    assert notation_observation(expected, raw) == raw.replace('paid$', 'paid $')
    assert not critical(expected, raw)
    assert 'quantity' in critical(expected, raw.replace('$100', '$101'))
    assert 'math_or_unit' in critical(expected, raw.replace('$100', '£100'))
    literal = 'Type echo dollar sign one zero zero.'
    assert notation_observation(literal, 'Type echo$100.') == 'Type echo$100.'


def test_unqualified_elapsed_pair_accepts_printed_fields_without_guessing_units():
    from audiobook.pipeline import critical

    expected='Elapsed time: three twenty.'
    assert not critical(expected,'Elapsed time, 3.20.')
    assert not critical(expected,'Elapse time, 03:20.')
    assert 'quantity' in critical(expected,'Elapsed time, 3.21.')
    assert 'quantity' in critical('Elapsed time: three minutes twenty seconds.','Elapsed time, 3.20.')
    assert 'quantity' in critical('Reference three twenty.','Reference 3.20.')
def test_regional_spelling_does_not_create_a_word_error():
    from audiobook.speech_compare import comparison_tokens

    assert comparison_tokens('The harbour guide.')==comparison_tokens('The Harbor Guide')
    assert comparison_tokens('The harbour guide.')!=comparison_tokens('The Harvard guide.')
    assert comparison_tokens('Four boats entered the harbour.')!=comparison_tokens('For boats entered the harbor.')


@pytest.mark.parametrize('script,heard,corrected,owner,rival',[
    ('screamed the Gryphon.','screamed the griffon.','screamed the Gryphon.','the gryphon','the griffon'),
    ('said Syme in a low voice,','said Sime in a low voice.','said Syme in a low voice.','syme','sime'),
    ('replied the smooth Mr. Davies,','replied the smooth Mr. Davis.',
     'replied the smooth Mr. Davies.','mr. davies','the elder mr. davis'),
    ('I read Syme’s note to the others.',"I read Sime's note to the others.",
     'I read Syme’s note to the others.','syme','mrs. sime'),
])
def test_spelling_repair_never_merges_two_distinct_people(script,heard,corrected,owner,rival):
    from audiobook.speech_compare import notation_observation

    roles = {owner:{'character:a'}}
    resolved = notation_observation(script,heard,name_roles=roles)
    assert resolved==corrected and c(resolved)==c(script)
    roles[rival] = {'character:b'}
    assert notation_observation(script,heard,name_roles=roles)==heard


@pytest.mark.parametrize('script,heard,corrected',[
    ('screamed the Gryphon.','screamed the Griffin.',None),
    ('the Gryphon did not scream.','the griffon did scream.','the Gryphon did scream.'),
    ('replied the smooth Mr. Davies,','replied the smooth Mr. David.',None),
    ('replied the smooth Mr. Davies,','replied the Mr. Davis.',None),
    ('said Syme in a low voice,','said Sime in a loud voice.','said Syme in a loud voice.'),
    ('Syme read three notes.','Sime read four notes.','Syme read four notes.'),
    *(('said Syme in a low voice,',f'said {name} in a low voice.',None) for name in ('Sign','Time','Sy')),
])
def test_spelling_repair_preserves_every_unrelated_difference(script,heard,corrected):
    from audiobook.speech_compare import notation_observation

    result = notation_observation(script,heard)
    assert result==(corrected or heard)
    assert c(result)!=c(script)


def test_jelly_fish_spelling_preserves_other_words():
    from audiobook.speech_compare import comparison_tokens, notation_observation

    line = "Then when you've cleared all the jelly-fish out of the way."
    transcript = "Then when you've cleared all the jellyfish out of the way."
    assert comparison_tokens(notation_observation(line,transcript))==comparison_tokens(line)
    omitted = transcript.replace(' all ',' ')
    assert comparison_tokens(notation_observation(line,omitted))!=comparison_tokens(line)


def test_historical_tonight_matches_only_the_same_spoken_word():
    from audiobook.speech_compare import notation_observation

    expected = 'I have taken three times as much as they have to-night, and you see I am perfectly steady.'
    matched = expected.replace('to-night','tonight')
    assert c(notation_observation(expected,matched))==c(expected)
    assert c(notation_observation(matched,expected))==c(matched)
    assert c(notation_observation(expected.replace('to-night','to‑night'),matched))==c(expected)
    wrong = (matched.replace('tonight','tomorrow'),matched.replace('three','four'),
             matched.replace(' as much',''),matched.replace('perfectly steady','perfectly'))
    assert all(c(notation_observation(expected,heard))!=c(expected) for heard in wrong)
    spoken = 'They worked from morning to night.'
    assert c(notation_observation(spoken,spoken.replace('to night','tonight')))!=c(spoken)


def test_recognise_spelling_preserves_the_spoken_tense():
    assert c('I recognised him at the same moment.')==c('I recognized him at the same moment.')
    assert c('She recognises the face.')==c('She recognizes the face.')
    assert c('I am recognising him now.')==c('I am recognizing him now.')
    assert c('I recognised him at the same moment.')!=c('I recognized her at the same moment.')
    assert c('She recognises the face.')!=c('She recognized the face.')


def test_scoped_name_spelling_preserves_other_words_and_name_positions():
    from audiobook.speech_compare import notation_observation

    expected = 'A simple SymPy example.'
    assert notation_observation(expected,'A simple, simpy example.')=='A simple, SymPy example.'
    assert notation_observation(expected,'A simple, simple example.')=='A simple, simple example.'
    assert notation_observation(expected,'A complex simpy example.')=='A complex simpy example.'
    assert notation_observation('A simple SimPy example.','A simple simpy example.')=='A simple simpy example.'


def test_audio_comparison_matches_apostrophe_s_at_the_same_word_site():
    from audiobook.speech_compare import notation_observation, shared_residual_sites

    expected = "Everything was the dinosaur’s: Cohen saw the world now."
    fluid = 'Everything was the dinosaurs, Cohen saw the world now.'
    whisper = 'Everything was the dinosaurs. Cohen saw the world now.'
    assert c(notation_observation(expected, fluid)) == c(expected)
    assert c(notation_observation(fluid, expected)) == c(fluid)
    assert shared_residual_sites(expected, fluid, whisper) == set()
    assert c(fluid) != c(expected)
    for wrong in (fluid.replace('dinosaurs', 'dinosaur'), fluid.replace('dinosaurs', 'monsters'),
                  fluid.replace('Cohen', 'Morgan'), fluid.replace('was', 'was not')):
        assert c(notation_observation(expected, wrong)) != c(expected)
    assert notation_observation("The dinosaur's eyes.", 'Dinosaur saw the dinosaurs.') == 'Dinosaur saw the dinosaurs.'
    assert notation_observation("We’re done.", 'Were done.') == 'Were done.'


def test_speech_observation_keeps_exact_keys_order_and_modifiers():
    from audiobook.speech_compare import notation_observation, shared_residual_sites

    expected = 'Press Control O, then D to toggle. Use Control Shift P to print. Try Alt F twelve again.'
    observed = 'Press Ctrl+O then D to toggle. Use Ctrl+Shift+P to print. Try Alt+F12 again.'
    assert c(notation_observation(expected, observed)) == c(expected)
    assert not shared_residual_sites(expected, observed, observed)
    assert c(notation_observation('Try Alt F twelve again.','Try Alt F12 again.')) == c('Try Alt F twelve again.')
    expected_hyphens = 'Press Control Shift P to open the command palette.'
    observed_hyphens = 'Press Ctrl-Shift-P to open the command palette.'
    assert c(notation_observation(expected_hyphens,observed_hyphens)) == c(expected_hyphens)
    for wrong in (observed.replace('then D', 'then T'), observed.replace('Ctrl+O', 'Ctrl+0'),
                  observed.replace('Ctrl+Shift+P', 'Shift+P'), observed.replace('F12', 'F13')):
        assert c(notation_observation(expected,wrong)) != c(expected)
    assert notation_observation('The control variable is P.','The ctrl variable is P.')=='The ctrl variable is P.'
    assert c('A coloured Word Star dialogue box. Heal the wound.') == c('A colored WordStar dialog box. Heal the wound.')
    assert c('A colored dialog box.') != c('A colorless dial box.')


def test_read_email_keeps_each_address_field_and_occurrence():
    from audiobook.speech_compare import notation_observation

    expected = 'Send it to editor.name@example.com tomorrow.'
    for observed in ('Send it to editor.name at example.com tomorrow.',
                     'Send it to editor dot name at example dot com tomorrow.'):
        assert notation_observation(expected,observed)==expected
    for wrong in ('Send it to editor.other at example.com tomorrow.',
                  'Send it to editor.name at examples.com tomorrow.',
                  'Send it to editor.name at example.com soon.'):
        assert c(notation_observation(expected,wrong)) != c(expected)


def test_common_english_spelling_variants_preserve_changed_words():
    assert c('She moralises about a marvellous story.') == c('She moralizes about a marvelous story.')
    assert c('She moralises about a marvellous story.') != c('She moralizes about a marvelous store.')
    assert c('The traveller favours mould and notices an odour.') == c(
        'The traveler favors mold and notices an odor.')
    assert c('Recognise the favourable behaviour and maximise the defences.') == c(
        'Recognize the favorable behavior and maximize the defenses.')
    assert c('Two travellers favour the new defences.') != c('Two travellers fear the new offences.')
    assert c('Descent from a common ancestor.') != c('Dissent from a common ancestor.')
    assert c('The fox caches food.') != c('The fox catches food.')
    assert c('A syphon, armour and a moustache.') == c('A siphon, armor and a mustache.')
    assert c('A syphon, armour and a moustache.') != c('A siphon, arm and a mustache.')
    assert c('The gipsy walked over to the gipsies.') == c('The gypsy walked over to the gypsies.')
    assert c('Bring two syphons to-day.') != c('Bring three siphons today.')
    assert c('Do not bring the syphon to-day.') != c('Do bring the siphon today.')
    assert c('I heard you, señor.') == c('I heard you, senor.')
    assert c('I heard you, señor.') != c('I heard you, senior.')
    assert c('El año de la guerra.') != c('El ano de la guerra.')


def test_equivalent_name_spellings_preserve_adjacent_words_and_changed_sounds():
    from audiobook.speech_compare import notation_observation

    assert c(notation_observation('Jon asked,','John asked.'))==c('Jon asked,')
    assert c(notation_observation('John asked,','Jon asked.'))==c('John asked,')
    assert c(notation_observation('Jon asked,','Joan asked.'))!=c('Jon asked,')
    assert c(notation_observation('Jon asked,','John.'))!=c('Jon asked,')
    assert c(notation_observation('Jon counted four birds.','John counted five birds.'))!=c('Jon counted four birds.')


def test_copyright_account_spelling_requires_the_exact_name_digits_and_clause():
    from audiobook.speech_compare import notation_observation

    expected = 'Copyright. Copyright 2024 LanternPress710'
    for recognized in ('Copyright! Copyright 2024, LanternPress 710.',
                       'Copyright. Copyright 2024 LanternPress seven one zero.'):
        assert c(notation_observation(expected,recognized))==c(expected)
    for different in ('Copyright 2024 LanternPress 710',
                      'Copyright. Copyright 2025 LanternPress 710.',
                      'Copyright. Copyright 2024 LanternPress 0710.',
                      'Copyright. Copyright 2024 LanternPress 711.',
                      'Copyright. Copyright 2024 LanternPress seven one one.',
                      'Copyright. Copyright 2024 LanternPres 710.',
                      'Copyright. Copyright 2024 LanternPress 710. All rights reserved.'):
        assert c(notation_observation(expected,different))!=c(expected)


def test_display_transition_notation_requires_the_exact_source_and_endpoints():
    from audiobook.cast_displays import ROLE
    from audiobook.core import digest
    from audiobook.display_speech_qa import transition_observation, transition_sources

    cases = [
        ('Iron Guard II -> III','Iron Guard two to three','Iron Guard, 2-3.','dash_between_ranks',
         ['Iron Guard, 2 3.', 'Iron Guard, 3-2.', 'Iron Guard, 2-4.', 'Iron Guard, 2-3-4.']),
        ('Iron Guard [Rare] -> Steel Guard [Legendary]','Iron Guard, Rare, to Steel Guard, Legendary',
         'Iron Guard, rare. 2 Steel Guard, Legendary.','numeral_at_connector',
         ['Iron Guard, rare. 3 Steel Guard, Legendary.', 'Iron Guard, rare. 2 Stone Guard, Legendary.',
          'Iron Guard, rare. 2 Steel Guard, Epic.', 'Iron Guard, rare. Steel Guard, Legendary.']),
        ('Iron Guard [ Common (E) XII -> Uncommon (E) VI ]',
         'Iron Guard, Common, E, twelve to Uncommon, E, six',
         'Iron Guard Common E twelve 2 Uncommon E six.','numeral_at_connector',
         ['Iron Guard Common E eleven 2 Uncommon E six.']),
    ]
    for source,planned,readback,form,incorrect in cases:
        printed = {'id':'upgrade','role':'body','source':source,'locator':{}}
        job = {'plan':{'full_cast':True},'document':{'blocks':[printed]}}
        sources = transition_sources(job)
        witness = {'block':'upgrade','start':0,'end':len(source),'sha256':digest(source.encode())}
        unit = {'text':planned,'cast':{'speaker':ROLE,'evidence':[witness]}}
        compared,evidence = transition_observation(unit,readback,sources)
        assert compared==planned and evidence['transcribed_form']==form
        for wrong in incorrect:
            assert transition_observation(unit,wrong,sources)==(wrong,None)
        assert transition_observation({**unit,'cast':{'speaker':'narrator','evidence':[witness]}},
                                      readback,sources)==(readback,None)
        changed = {**witness,'sha256':digest(b'unrelated')}
        assert transition_observation({**unit,'cast':{'speaker':ROLE,'evidence':[changed]}},
                                      readback,sources)==(readback,None)
        protected = {**printed,'locator':{'inline_semantics':[{'kind':'literal'}]}}
        assert transition_sources({**job,'document':{'blocks':[protected]}})=={}


def test_display_count_does_not_treat_a_contested_quantity_as_a_connector():
    from audiobook.cast_displays import ROLE
    from audiobook.core import digest
    from audiobook.display_speech_qa import transition_observation

    source = 'Treasure: 1 drop -> 2 drops'
    witness = {'block':'upgrade','start':0,'end':len(source),'sha256':digest(source.encode())}
    unit = {'text':'Treasure: one drop to two drops','cast':{'speaker':ROLE,'evidence':[witness]}}
    observed = 'Treasure, one drop, 2 two drops.'
    assert transition_observation(unit,observed,{'upgrade':source})==(observed,None)


def test_display_panel_spellings_preserve_exact_fields_and_values(monkeypatch):
    from audiobook import qa_cache
    from audiobook.cast_displays import ROLE
    from audiobook.core import digest
    from audiobook.display_speech_qa import check_statuses,display_sources,status_observation

    blocks = {'name':'Mara Reed','class':'Class: N/A','titles':'Titles: N/A',
              'level':'Essence Level 7','points':'Unused points: 0->2'}
    document = {'blocks':[{'id':id,'role':'body','source':source,'locator':{}}
                          for id,source in blocks.items()]}
    job = {'document':document,'plan':{'full_cast':True}}
    sources = display_sources(job)
    parts = [{'block':id,'start':0,'end':len(source)} for id,source in blocks.items()]
    evidence = [{**part,'sha256':digest(blocks[part['block']].encode())} for part in parts]
    expected = 'Mara Reed Class: N A. Titles: N/A Essence Level 7 Unused points: zero to two'
    unit = {'id':'panel','text':expected,'cast':{'speaker':ROLE,'reading_parts':parts,'evidence':evidence}}
    primary = 'Marareed, Class NA, titles NA. Essence level 7, unused points, 0 to 2.'
    clearer = 'Mara Reed. Class N.A. Titles N.A. Essence level 7. Unused points 0 to 2.'
    revised,edits = status_observation(unit,primary,sources)
    assert c(revised)==c(expected)
    assert [(edit['kind'],edit['block']) for edit in edits]==[
        ('panel_heading','name'),('empty_field','class'),('empty_field','titles')]
    assert c(status_observation(unit,clearer,sources)[0])==c(expected)
    for wrong in (primary.replace('7','8'),primary.replace('0 to 2','2 to 0'),
                  primary.replace('Class NA','Class NI'),primary.replace('Class NA','Class nah'),
                  primary.replace('titles NA','titles'),primary.replace('Marareed','Marawreed')):
        assert status_observation(unit,wrong,sources)==(wrong,None)
    changed = {**evidence[1],'sha256':digest(b'old field')}
    protected_unit = {**unit,'cast':{**unit['cast'],'evidence':[evidence[0],changed,*evidence[2:]]}}
    assert status_observation(protected_unit,primary,sources)==(primary,None)
    narrator = {**unit,'cast':{**unit['cast'],'speaker':'narrator'}}
    assert status_observation(narrator,primary,sources)==(primary,None)
    assert status_observation(unit,primary,{**sources,'class':'Class: Warrior'})==(primary,None)

    first = {'model_files':{'model.bin':'primary'}}
    second = {'model_files':{'model.bin':'independent'}}
    initial = {'comparison_text':primary,'observation_warnings':[],'audio_seconds':8,'pcm_sha256':'exact-take'}
    for transcription,confirmed in (
        (clearer,True), (clearer.replace('Mara Reed','Mara Read'),False),
        (clearer.replace('7','8'),False),(None,False),
    ):
        row = dict(initial)
        raw = {'text':transcription,'timing_kind':'unavailable','segments':[]} if transcription else None

        def observe(_store,_job,targets,_python,_model,excluded,**kwargs):
            assert targets==[(unit,row)] and excluded=={'primary'}
            return second,{'panel':raw} if raw else {}

        monkeypatch.setattr(qa_cache,'observe_subset',observe)
        check_statuses(None,job,[(unit,row)],sources,first,None,None)
        assert ('display_status_resolution' in row)==confirmed
        if confirmed:
            assert row['display_status_resolution']['independent_observation']==raw
        else:
            assert row['comparison_text']==primary


def test_joined_ranked_skill_is_resolved_only_inside_an_exact_status_panel(monkeypatch):
    from audiobook import qa_cache
    from audiobook.cast_displays import ROLE
    from audiobook.core import digest
    from audiobook.display_speech_qa import check_statuses, status_observation

    sources = {'name':'Mara Reed','level':'Essence Level 7','heading':'Skills:',
               'last':'Titan’s Fist II','skill':'Soul Bind I','next':'Arcane Blast II'}
    parts = [{'block':name,'start':0,'end':len(text)} for name,text in sources.items()]
    spans = [{**part,'sha256':digest(sources[part['block']].encode())} for part in parts]
    expected = 'Mara Reed Essence Level 7 Skills: Titan’s Fist two. Soul Bind one. Arcane Blast two.'
    cast = {'speaker':ROLE,'reading_parts':parts,'evidence':spans}
    unit = {'id':'panel','text':expected,'cast':cast}
    joined = expected.replace('Soul Bind','Soulbind')
    revised, edits = status_observation(unit,joined,sources)
    assert c(revised)==c(expected)
    assert edits==[{'kind':'panel_ranked_skill','block':'skill','source_sha256':spans[4]['sha256'],
                    'observed':'Soulbind'}]

    for wrong in (joined.replace('Soulbind one','Soulbind two'),joined.replace('Blast two','Blast'),
                  joined.replace('Soulbind','Soul Blinds'),joined.replace('Essence Level 7','Essence Level 8')):
        assert status_observation(unit,wrong,sources)==(wrong,None)
    assert status_observation(unit,joined,{**sources,'skill':'Soul Bind II'})==(joined,None)
    assert status_observation({**unit,'cast':{**cast,'speaker':'narrator'}},joined,sources)==(joined,None)
    mixed = {**unit,'text':expected.replace('Soul Bind one','Soul Bind one and Soul Bind one')}
    repeated = mixed['text'].replace('Soul Bind','Soulbind',1)
    assert status_observation(mixed,repeated,sources)==(repeated,None)

    first = {'model_files':{'model.bin':'primary'}}
    second = {'model_files':{'model.bin':'independent'}}
    for heard, confirmed in ((joined,True),(expected,True),(joined.replace('one','two'),False)):
        row = {'comparison_text':joined,'observation_warnings':[],'audio_seconds':8,'pcm_sha256':'exact-take'}
        raw = {'text':heard,'timing_kind':'unavailable','segments':[]}

        def observe(_store,_job,targets,_python,_model,excluded,**_kwargs):
            assert targets==[(unit,row)] and excluded=={'primary'}
            return second, {'panel':raw}

        monkeypatch.setattr(qa_cache,'observe_subset',observe)
        check_statuses(None,{},[(unit,row)],sources,first,None,None)
        assert ('display_status_resolution' in row)==confirmed


def test_joined_ranked_title_preserves_its_rarity_and_section():
    from audiobook.cast_displays import ROLE
    from audiobook.core import digest
    from audiobook.display_speech_qa import status_observation

    sources = {'name':'Mara Reed','level':'Essence Level 7','titles':'Titles:',
               'title':'Dragon Slayer I (Common)','signature':'Bold Heart (Signature)',
               'skills':'Skills:','skill':'Soul Bind II'}
    parts = [{'block':block,'start':0,'end':len(text)} for block,text in sources.items()]
    spans = [{**part,'sha256':digest(sources[part['block']].encode())} for part in parts]
    reading = 'Mara Reed Essence Level 7 Titles: Dragon Slayer one, Common. Bold Heart (Signature) Skills: Soul Bind two.'
    cast = {'speaker':ROLE,'reading_parts':parts,'evidence':spans}
    unit = {'id':'panel','text':reading,'cast':cast}
    joined = reading.replace('Dragon Slayer','Dragonslayer').replace('Soul Bind','Soulbind')
    revised, edits = status_observation(unit,joined,sources)
    assert c(revised)==c(reading)
    assert [(item['kind'],item['block']) for item in edits]==[
        ('panel_ranked_title','title'),('panel_ranked_skill','skill')]
    for wrong in (joined.replace('Common','Rare'),joined.replace('Dragonslayer one','Dragonslayer two'),
                  joined.replace('Bold Heart','Boldheart'),joined.replace('Soulbind two','Soulbind')):
        assert status_observation(unit,wrong,sources)==(wrong,None)
    no_printed_rarity = {**sources,'title':'Dragon Slayer I'}
    changed_spans = [{**span,'end':len(no_printed_rarity[span['block']]),
        'sha256':digest(no_printed_rarity[span['block']].encode())} for span in spans]
    changed_parts = [{**part,'end':len(no_printed_rarity[part['block']])} for part in parts]
    changed = {**unit,'cast':{**cast,'evidence':changed_spans,'reading_parts':changed_parts}}
    assert status_observation(changed,joined,no_printed_rarity)==(joined,None)


def test_asr_digit_format_retains_article_at_same_measurement():
    from audiobook.speech_compare import comparison_tokens, mathematical_markers, notation_observation

    for expected, heard in (
        ('Stay within a hundred-foot radius.', 'Stay within a 100-foot radius.'),
        ('We walked a thousand feet.', 'We walked a 1,000 feet.'),
        ('Stay within a 100-foot radius.', 'Stay within a hundred-foot radius.'),
    ):
        reading = notation_observation(expected,heard)
        assert comparison_tokens(reading)==comparison_tokens(expected)
        assert mathematical_markers(reading)==mathematical_markers(expected)

    expected = 'Stay within a hundred-foot radius.'
    for heard in ('Stay within a 10-foot radius.', 'Stay within a 100-yard radius.',
                  'Stay within a 1,00-foot radius.', 'Stay within the 100-foot radius.',
                  'Stay outside a 100-foot radius.'):
        assert notation_observation(expected,heard)==heard
    repeated = 'Stay within a 100-foot radius and a 100-foot radius.'
    assert comparison_tokens(notation_observation(expected,repeated)) != comparison_tokens(expected)
    printed_digits = 'Stay within a 100-foot radius.'
    missing_article = 'Stay within 100-foot radius.'
    assert comparison_tokens(notation_observation(printed_digits,missing_article)) != comparison_tokens(printed_digits)


@pytest.mark.parametrize(('source','heard'),[
    ('The keeper checked the basket before noon.','The keeper keeper checked the basket before noon.'),
    ('He was entitled to “all the cheese” before noon.','He was entitled to quote all the cheese before noon.'),
    ('They sold goat/sheep cheese before noon.','They sold goat slash sheep cheese before noon.'),
])
def test_corroborated_stutters_and_punctuation_labels_use_existing_word_retake_sites(source,heard):
    from audiobook.speech_compare import shared_residual_sites
    assert shared_residual_sites(source,heard,heard)
    assert not shared_residual_sites(source,heard,source)


@pytest.mark.parametrize(('source','heard'),[
    ('He was entitled to all the cheese before noon.','He was entitled to quote all the cheese before noon.'),
    ('They sold goat and sheep cheese before noon.','They sold goat slash and sheep cheese before noon.'),
    ('They sold fresh cheese before noon.','They sold wonderfully fresh cheese before noon.'),
])
def test_uncorroborated_or_unanchored_insertions_are_not_punctuation_retake_sites(source,heard):
    from audiobook.speech_compare import shared_residual_sites
    assert not shared_residual_sites(source,heard,heard)


def test_cache_is_bounded_and_callers_cannot_change_later_comparisons(monkeypatch):
    from audiobook import speech_compare as compare

    tokenize = compare._comparison_tokens
    seen = []
    def track(text):
        seen.append(text)
        return tokenize(text)
    monkeypatch.setattr(compare,'_comparison_tokens',track)
    with compare.comparison_session():
        c('one').clear()
        assert c('one')==['#1'] and seen==['one']
        for i in range(8):
            c(str(i))
        assert c('one')==['#1'] and seen.count('one')==2
    assert c('one')==['#1'] and seen.count('one')==3


@pytest.mark.parametrize('printed,spoken',[
    ('2 × 3 = 6','two times three equals six'),
    ('2 × 3 × 4 = 26','two times three times four equals twenty six'),
    ('2 × 3 cm','two by three centimeters'),
    ('2 × 3 × 4 cm','two by three by four centimeters'),
])
def test_multiplication_owns_the_complete_equality_and_preserves_dimensions(printed,spoken):
    from audiobook.core import Block, Document
    from audiobook.planner import plan

    doc = Document('Math','text','edition',[Block('line',printed,{})])
    unit, = plan(doc)['utterances']
    assert unit['text']==spoken
