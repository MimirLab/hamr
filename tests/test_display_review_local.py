"""Optional local display review contracts. No model or synthesis required."""
from contextlib import nullcontext
import pytest

from audiobook import cast_display_model as model, cast_displays, cli
from audiobook.core import Error, Store
from audiobook.full_cast import effective_voice
from audiobook.jobs import create, repair
from audiobook.local_text import CompletionLimit, ContextLimit


def offers(*texts):
    return [(i, 0, len(line)) for i, line in enumerate(texts)]


@pytest.mark.parametrize('failure', [CompletionLimit(), ContextLimit('too large')])
def test_dense_reply_restarts_smaller_with_absolute_indices(failure):
    calls = []

    class Reader:
        def decide(self, messages, schema, budget):
            numbers = [int(line.split()[0]) for line in messages[-1]['content'].splitlines()]
            calls.append(numbers)
            if len(calls) == 1:
                raise failure
            return {'items': [dict(first=numbers[0], last=numbers[-1], extract='')]}, {}

    text = ['Luck: 7', 'Climbing: 1', 'HP: 6', 'MP: 14']
    assert list(model.proposals(text, Reader())) == offers(*text)
    assert calls == [[0, 1, 2, 3], [0, 1], [2, 3]]


def test_single_overflow_is_explicit():
    class Reader:
        def decide(self, *args):
            raise CompletionLimit()

    with pytest.raises(CompletionLimit):
        list(model.proposals(['Status: ready'], Reader()))


def test_model_cannot_forge_a_range_or_choose_a_repeated_fragment():
    class Reader:
        def decide(self, *args):
            return {'items': [dict(first=a, last=b, extract=e) for a,b,e in [
                (-1, 0, ''), (1, 0, ''), (1, 2, ''), (1, 1, 'MP: 3'),
                (1, 1, 'HP'), (0, 1, '3'), (0, 0, 'XP: 4')
            ]]}, {}

    assert list(model.proposals(['The game displayed XP: 4', 'HP plus HP'], Reader())) == [(0, 19, 24)]


def test_contiguous_fields_end_at_narration_and_player_input():
    lines = ['Stamina: 5', 'Rank: Uncommon', 'The panel faded.', 'Analyze!', 'I gained 4 HP.']
    assert model.supported(lines, offers(*lines)) == offers(*lines[:2])


@pytest.mark.parametrize('lead', [
    'Mara opened her notebook.', 'Someone read aloud.', 'From a reference work:',
    'He turned the page in the manual.', 'She imagined the message.'
])
def test_other_sources_do_not_inherit_game_status(lead):
    lines = [lead, 'Mana: 3', 'Agility: 5']
    assert not model.supported(lines, offers(*lines)[1:])


def test_partial_extract_needs_source_and_boundary():
    lines = ['The game displayed Mana: 3', 'He said Mana: 3', 'The game displayed Mana: 3 at noon']
    parts = [(i, t.index('Mana'), t.index('Mana') + 7) for i,t in enumerate(lines)]
    assert model.supported(lines, parts) == parts[:1]


def test_local_display_recipe_selects_voice_without_editing_job(tmp_path, monkeypatch):
    source = tmp_path / 'input.txt'
    source.write_text('A pale light glowed.\n\nChallenge initiated.\n\nThe light faded.\n\n'
                      '“Mana: 3,” said Tara.\n\nTara nodded.', encoding='utf8')
    store = Store(tmp_path / 'jobs')
    try:
        job = store.get(create(store, source, 'cast:brock-samson', {'full_cast': True})['job'])
        with pytest.raises(Error, match='EPUB'):
            cast_displays.inspect(job)
        monkeypatch.setattr(model, 'session', lambda store: nullcontext(None))
        monkeypatch.setattr(model, 'proposals', lambda texts, runtime, **kw: offers(*texts))
        recipe = cast_displays.inspect(job, voice='cast:hal-9000', local=store)
        assert store.get(job['id']) == job
        spans = recipe['roles'][cast_displays.ROLE]['displayed_spans']
        assert [s['block'] for s in spans] == [job['document']['blocks'][1]['id']]
        repair(store, job['id'], cast_policy=recipe, expect_revision=job['revision'])
        changed = store.get(job['id'])
        units = [u for u in changed['plan']['utterances'] if u['cast']['speaker'] == cast_displays.ROLE]
        assert len(units) == 1 and effective_voice(changed,units[0])['character'] == 'hal-9000'
        assert not cast_displays.inspect(changed, local=store)['styles']
        with pytest.raises(Error, match='separately'):
            cast_displays.inspect(job, styles=['label'], local=store)
    finally:
        store.db.close()


def test_displays_local_is_opt_in():
    assert not cli.parser().parse_args(['cast','displays','abc']).local
    assert cli.parser().parse_args(['cast','displays','abc','--local']).local


def test_do_not_enlist_lead_in_or_device_warning():
    lines = ['The spell took, its effects acquiring new values:', 'Spell level: 2',
             'Cost: 1 MP', 'Battery level under 5 percent.']
    assert model.supported(lines, offers(*lines)) == offers(*lines)[1:3]


def test_contiguous_awards_can_survive_a_missing_model_reply():
    lines = ['Imp defeated!', '+35 XP', 'Skill level increased to 4.']
    evidence = list(model.score_runs(lines))
    assert evidence == offers(*lines)
    assert model.supported(lines, evidence) == evidence
    assert not list(model.score_runs([lines[1], 'She took a step.', lines[2]]))
    # A character reading the same material aloud still owns the words.
    spoken = ['Cora read aloud.'] + lines
    assert not model.supported(spoken, model.score_runs(spoken))


def test_game_subject_is_not_a_field_of_the_menu():
    lines = ['The game displayed a new character sheet.', 'Keys held: six', 'Luck: 7']
    assert model.supported(lines,offers(*lines)) == offers(*lines)[1:]


@pytest.mark.parametrize('field', [['Resolve: 7'], ['Resolve:', '7'], ['Resolve', '7'],
                                    ['Passive traits:', 'Resistance: 7'], ['Traits', 'Passive:', 'Frost +7']])
def test_label_needs_its_right_hand_value(field):
    lines = ['The game displayed a character sheet.', 'Mana: 9', 'Vitality: 4', *field, 'HP: 8']
    assert model.supported(lines, offers(*lines)) == offers(*lines)[1:]


@pytest.mark.parametrize('turn', [['Gale:', 'I decline.'], ['Gale: I decline.'],
                                  ['Gale: Leave the hall.'], ['Gale:', '“Hurry!”'], ['Gale:']])
def test_name_and_response_do_not_extend_panel(turn):
    lines = ['The game displayed a character sheet.', 'Mana: 9', 'Vitality: 4',
             *turn, 'Tara: So do I.']
    assert model.supported(lines, offers(*lines)) == offers(*lines)[1:3]


def test_ineligible_or_missing_block_cannot_support_an_orphan_label():
    lines = ['Skill points: 2', 'Health: 8', 'Endurance:', '5', 'Strength: 8']
    parts = offers(*lines)
    assert model.supported(lines, parts[:3]+parts[4:]) == parts[:2]+parts[4:]
    assert model.supported(lines, parts[:3], anchors={3}) == parts[:3]
    assert not model.supported(['Prices:', '8'], offers('Prices:', '8'))


def test_local_rank_reward_stops_at_first_interruption_even_with_numbered_prose():
    lines = ['Ward skill level increased to 8.', 'Congratulations! You earned the rank: Adept',
             'You have unlocked two abilities:', '1. Ice: You can now skate.',
             '“Which one?”', '2. Fire: You can now fly.']
    assert model.supported(lines, model.score_runs(lines)) == offers(*lines)[:4]
    read = ['She recited the book aloud.'] + lines
    assert not model.supported(read, model.score_runs(read))


def test_combat_delta_requires_effect_count_and_signed_meter():
    lines = ['Burn (x3) drained the target (-8 HP)', 'Burn (x3) scratched the target.',
             'Bill (x2) said stop (-5 HP)', 'Burn (x2) cost (-2 dollars)']
    assert model.supported(lines, model.score_runs(lines)) == offers(*lines)[:1]


def test_reported_grant_cannot_seed_an_option_across_an_ineligible_turn():
    option = '1. Chill: You may freeze water.'
    assert not list(model.score_runs(['He said you have gained abilities:', option]))
    assert list(model.score_runs(['You have gained abilities:', '', option])) == offers('You have gained abilities:')


def test_grouped_extract_must_cover_every_source_word_in_order():
    lines = ['Skill points: 7', 'Agility: 8', 'Mana: 6']
    class Reader:
        def decide(self,*args):
            return {'items':[
                dict(first=0,last=1,extract='Skill points: 7\nAgility: 8'),
                dict(first=1,last=2,extract='Mana: 6 Agility: 8'),
                dict(first=1,last=2,extract='Agility: 8 Mana: 9'),
                dict(first=0,last=2,extract='Skill points: 7 Mana: 6')]}, {}
    links = set()
    assert list(model.proposals(lines,Reader(),links=links)) == offers(*lines[:2])
    assert links == {1}


@pytest.mark.parametrize('section', ['Skills:', 'Spells:', 'Traits:'])
def test_inventory_needs_related_evidence_and_ends_at_a_turn(section):
    lines = ['HP: 4', 'Skill points: 3', section, 'Firebrand: 21 (E)', 'Spark', 'Flare',
             '“Ice,” she said.', 'Night']
    full = offers(*lines)
    result = model.supported(lines,full,links=set(range(1,len(lines))))
    assert result == full[:6]
    assert full[4] not in model.supported(lines,full)
    assert full[4] not in model.supported(lines,full[:3]+full[4:],links={3,4,5})


@pytest.mark.parametrize('words', [
    ['You have learned two spells:', 'Ember.', 'Eclipse.', 'Dawn broke.'],
    ['You have learned two spells: Ember. Eclipse. Dawn broke.'],
    ['You have learned two spells: Ember.', 'Eclipse. Dawn broke.']])
def test_counted_grant_follows_items_until_the_count_is_satisfied(words):
    readings = model.supported(words,offers(*words))
    assert ' '.join(words[i][a:b] for i,a,b in readings) == 'You have learned two spells: Ember. Eclipse.'


@pytest.mark.parametrize('interruption', ['Wait!', 'I refuse.', 'Lea: That will be enough.',
                                          '“Frost,” Lea said.', 'Dawn broke.'])
def test_unfulfilled_grant_does_not_take_the_next_turn(interruption):
    lines = ['You have learned two spells:', 'Ember.', interruption, 'Fire.']
    assert all(i==0 for i,_,_ in model.supported(lines,offers(*lines),links={1,2,3}))


@pytest.mark.parametrize('lead', ['She read aloud what the game displayed: Mana: 3.',
                                  'He imagined the game displayed: Mana: 3.',
                                  'The printer displayed: Mana: 3.'])
def test_other_issuers_block_independent_message_detection(lead):
    assert not list(model.embedded([lead]))


def test_two_exact_system_messages_share_paragraph_with_actor(tmp_path, monkeypatch):
    text = 'The game displayed: Mana: 8. “Go now!” Vera said. The game displayed: Health: 5.'
    source = tmp_path/'input.txt'
    source.write_text('Vera entered.\n\n'+text+'\n')
    store = Store(tmp_path/'state')
    try:
        key = create(store,source,'cast:brock-samson',{'full_cast':True},output=tmp_path/'out',
                     source_options={'offline':True})['job']
        job = store.get(key)
        monkeypatch.setattr(model,'session',lambda store:nullcontext(None))
        monkeypatch.setattr(model,'proposals',lambda texts,runtime,**kw: offers(*texts)[1:])
        recipe = cast_displays.inspect(job,voice='cast:hal-9000',local=store)
        spans = recipe['roles'][cast_displays.ROLE]['displayed_spans']
        assert [text[s['start']:s['end']] for s in spans]==['Mana: 8.', 'Health: 5.']
        repair(store,key,cast_policy=recipe,expect_revision=job['revision'])
        changed = store.get(key)
        assert [x['spoken'] for x in changed['plan']['decisions']]==[x['spoken'] for x in job['plan']['decisions']]
        assert changed['plan']['full_cast']['quotation_fragments']==job['plan']['full_cast']['quotation_fragments']
        actors = [u['cast']['speaker'] for u in changed['plan']['utterances']]
        assert actors.count(cast_displays.ROLE)==2
        assert any(a.startswith('character:') for a in actors)
    finally:
        store.db.close()


@pytest.mark.parametrize('end,expected', [(20, ['Mana: 8.']), (21, [])])
def test_local_review_respects_exact_saved_interval(monkeypatch,end,expected):
    from types import SimpleNamespace
    text = 'The game displayed: Mana: 8.'
    assert text.index('Mana')==20
    block = SimpleNamespace(id='b',chapter=1,source=text,role='body',locator={},issue=None)
    monkeypatch.setattr('audiobook.jobs.document', lambda job: SimpleNamespace(blocks=[block]))
    monkeypatch.setattr(model,'session',lambda store:nullcontext(None))
    monkeypatch.setattr(model,'proposals',lambda *args,**kw:[])
    policy = {'full_cast':{'spans':[dict(block='b',start=0,end=end)]}}
    job = {'plan':dict(utterances=[],policy=policy,decisions=[dict(block='b',spoken=text)],
                       full_cast=dict(quotation_fragments=[]))}
    spans = []
    cast_displays.supplement(job,spans,None)
    assert [text[s['start']:s['end']] for s in spans]==expected


def test_read_aloud_scope_survives_protected_first_value():
    lines = ['Ria read the panel aloud.', 'Mana: 5', 'Strength: 4', 'Health: 7',
             'The game displayed a new result.', 'XP: 40']
    rows = offers(*lines)
    assert model.supported(lines,rows[1:4]+rows[5:],protected={rows[1]})==rows[5:]


def test_quoted_conversation_is_not_a_game_menu():
    lines = ['“Is there a limit on health and mana?” asked Vera.', 'Choose your destiny.']
    assert not model.supported(lines,offers(*lines)[1:])


def test_printed_example_does_not_launch_a_reward():
    lines = ['The worked example read:', 'You have unlocked two powers:', 'Flame.', 'Storm.']
    assert not model.supported(lines,offers(*lines)[1:],links={2,3})


def test_linked_empty_fields_need_equal_counts_and_game_context():
    values = ['HP: 3','Mana: 8','Spells','Traits','Badges','None','None','None','XP: 6']
    def result(lines):
        return model.supported(lines,offers(*lines),links=set(range(1,len(lines))))
    assert result(values)==offers(*values)
    assert offers(*values)[2] not in result(values[:7]+values[8:])
    assert offers(*values)[2] not in result(values[:4]+['Look!']+values[5:])


def test_ability_group_requires_a_named_game_attribute():
    values = ['Mana: 8','Strength: 12','Abilities:','Active:','Iron Hand (Strength)']
    assert model.supported(values,offers(*values),links={1,2,3,4})==offers(*values)
    for name in ['Ben', 'Iron Hand (Ben)', 'Wait!', '“Go,” Ben called.']:
        words = values[:-1]+[name]
        assert offers(*words)[-1] not in model.supported(words,offers(*words),links={1,2,3,4})


@pytest.mark.parametrize('rows',[['You have gained two skills:', 'Blaze.', 'Frost.'],
                                 ['You have gained two skills: Blaze.', 'Frost.'],
                                 ['You have gained two skills: Blaze. Frost.']])
def test_prior_automatic_grant_does_not_hide_its_items(tmp_path,monkeypatch,rows):
    src = tmp_path/'chapter.txt'
    src.write_text('\n\n'.join(['The game displayed a reward.', *rows, '“Wait!” Vera shouted.']))
    store = Store(tmp_path/'state')
    try:
        key = create(store,src,'cast:brock-samson',{'full_cast':True},output=tmp_path/'out',
                     source_options={'offline':True})['job']
        job = store.get(key)
        monkeypatch.setattr(model,'session',lambda store:nullcontext(None))
        monkeypatch.setattr(model,'proposals',lambda texts,runtime,**kw:offers(*texts)[1:-1])
        recipe = cast_displays.inspect(job,voice='cast:hal-9000',local=store)
        spans = recipe['roles'][cast_displays.ROLE]['displayed_spans']
        sources = {b['id']:b['source'] for b in job['document']['blocks']}
        assert [sources[r['block']][r['start']:r['end']] for r in spans]==rows
        repair(store,key,cast_policy=recipe,expect_revision=job['revision'])
        assert [d['spoken'] for d in store.get(key)['plan']['decisions']]==[d['spoken'] for d in job['plan']['decisions']]
    finally:
        store.db.close()


def test_timer_needs_witnessed_first_screen_and_same_chapter():
    first = 'Deadline for all rankers: 2 hours 55 minutes. Prepare for transport.'
    # A heading or a timestamp alone does not identify a broadcast.
    later = first.replace('55 minutes', '40 minutes 10 seconds')
    lines = ['A screen flashed before him.', first, 'The rain fell.', later]
    proposed = offers(*lines)[1::2]
    assert model.supported(lines, proposed, chapters=[1]*4) == proposed
    assert model.supported(lines, proposed, chapters=[1,1,2,2]) == proposed[:1]
    lines[0] = 'A phone screen flashed in the hall.'
    assert not model.supported(lines, proposed)


def test_menu_ends_at_conversational_aside_and_ordinary_devices_stay_out():
    lines = ['Choose your class.', '[Would you like to spend your skill points?]',
             'Let’s skip to the reward.', 'The printer beeped.', 'System detected 3 faults.']
    assert model.supported(lines, offers(*lines)) == offers(*lines[:2])


def test_quantity_and_grade_follow_an_inventory_grant():
    lines = ['A notification appeared.', 'Treasure received!', 'Sunstone x 3 (Refined metal [B+])']
    assert model.supported(lines, offers(*lines)[1:]) == offers(*lines)[1:]
    assert not model.supported(lines, offers(*lines)[2:])


@pytest.mark.parametrize('alert', ['[LEVEL UP!]', 'Skill unlocked!'])
def test_inline_notice_stops_before_its_narrated_report(alert):
    line = alert + ' a line of bright text flashed across the sky.'
    assert list(model.embedded([line])) == [(0, 0, len(alert))]
    assert not list(model.embedded(['The clerk read aloud.', line]))


def test_local_extension_keeps_reviewed_voice_and_original_spans():
    role = dict(voice='cast:peggy-hill', displayed_spans=[dict(block='a')])
    recipe = dict(roles={cast_displays.ROLE:role})
    job = dict(document=dict(source_sha256='abc',blocks=[dict(id='a'),dict(id='b')]),
               plan=dict(policy=dict(full_cast=recipe)))
    with pytest.raises(Error, match='Keep the voice'):
        cast_displays._recipe(job,[dict(block='b')],'cast:hal-9000',{'a'},keep_voice=True)
    extended = cast_displays._recipe(job,[dict(block='b')],role['voice'],{'a'},keep_voice=True)
    assert [s['block'] for s in extended['roles'][cast_displays.ROLE]['displayed_spans']] == ['a','b']
    assert role['displayed_spans'] == [dict(block='a')]


@pytest.mark.parametrize('amount', ['8.5', '-0.25%', '14.75/20', '8.25 / 10.5', '1,290.4%'])
def test_local_meter_cannot_split_a_value_or_take_the_next_sentence(amount):
    lead = 'The game displayed: '
    field = 'Health: ' + amount + '.'
    text = lead + field + ' 5 minutes later, Vera left.'
    expected = [(0, len(lead), len(lead + field))]
    bounds = set(model.embedded([text]))
    assert sorted(bounds) == expected
    # An earlier, shorter offer used to win the overlap tie.
    candidates = [(0, len(lead), text.index('.')+1), (0, len(lead), len(text)), *offers(text)]
    assert model.supported([text], candidates + expected, enclosed=bounds) == expected
    assert not model.supported([text], candidates + expected, enclosed=bounds, protected=bounds)


@pytest.mark.parametrize('lead', ['The game never displayed', 'If the game displayed',
                                  'The interface had not reported', 'Imagine the game displayed',
                                  'The system might have issued', 'The game did not display',
                                  'The game displayed no such notice'])
def test_local_negation_survives_full_partial_and_separate_offers(lead):
    lead += ':'
    value = 'Mana: 8.5.'
    line = lead + ' ' + value
    assert not list(model.embedded([line]))
    assert not model.supported([line], offers(line) + [(0, len(lead)+1, len(line))])
    assert not model.supported([lead, value], [(1, 0, len(value))])


def test_real_meter_after_negation_and_before_new_sentence():
    lead = 'It never happened again. The interface reported: '
    line = lead + 'Mana: 8. 5 hours passed.'
    assert list(model.embedded([line])) == [(0, len(lead), len(lead)+8)]
    assert not list(model.embedded(['The game displayed: Mana: 8.5 hours later.']))


def test_brackets_do_not_override_a_negated_issuer():
    raw = 'The interface never displayed: [HP: 5/10]'
    assert not list(model.embedded([raw]))
    assert not model.supported([raw], offers(raw) + [(0, raw.index('['), len(raw))])
    actual = 'The interface displayed: [HP: 5/10]'
    assert list(model.embedded([actual])) == [(0,actual.index('['),len(actual))]


@pytest.mark.parametrize('lead', [
    'With no warning, the game displayed',
    'Without warning, the game displayed',
    'She had no charges left when the system reported',
    'I did not look up when the interface flashed',
    'He never moved, but the game displayed',
])
def test_issuer_scope_keeps_asserted_meter(lead):
    field = 'Mana: 7.25/13.'
    raw = lead + ': ' + field
    exact = (0, raw.index(field), len(raw))
    inside = set(model.embedded([raw]))
    assert inside == {exact}
    assert list(model.supported([raw], [exact], enclosed=inside)) == [exact]
    assert not list(model.supported([raw], [exact], enclosed=inside, protected={exact}))


@pytest.mark.parametrize('lead', [
    'I wish the game had displayed', 'We doubted the system ever reported',
    'If the game had displayed', 'No game displayed', 'The game had never displayed',
    'The system did not report', 'The game could have displayed',
    'The interface should have reported', 'I imagined the game displayed',
    'Without the game displaying', 'I did not believe the game displayed',
    'I wish that when the game displayed', 'The game might have displayed',
    'The game was not reporting', 'I had hoped the game had displayed',
    'If I had no potions left when the game displayed',
    'I read aloud when the game displayed',
])
@pytest.mark.parametrize('field', ['HP: 8.5/10.', '[HP: 8.5/10]'])
def test_issuer_scope_rejects_counterfactuals_and_denials(lead, field):
    raw = lead + ': ' + field
    exact = (0, raw.index(field), len(raw))
    assert not list(model.embedded([raw]))
    assert not list(model.supported([raw], [exact]))


@pytest.mark.parametrize('lead', [
    'May blinked as the game displayed', 'After the last wish, the game displayed',
    'I lost all hope when the game displayed', 'I could barely stand when the game displayed',
    'She wondered where he was when the game displayed', 'I have no doubt the game displayed',
    'Hope gave up, but the game displayed', 'I failed to blink as the game displayed',
])
@pytest.mark.parametrize('field', ['HP: 8.5/10.', '[HP: 8.5/10]'])
def test_other_clause_does_not_cancel_report(lead, field):
    raw = lead + ': ' + field
    exact = 0, raw.index(field), len(raw)
    enclosed = set(model.embedded([raw]))
    assert enclosed == {exact}
    assert list(model.supported([raw], [exact], enclosed=enclosed)) == [exact]


@pytest.mark.parametrize('lead', [
    'The game failed to display', 'The system refused to show', 'The interface fails to report',
    'I doubt that the game displayed', 'I wish that as the game displayed',
    'I never saw the game display', 'I imagined the game was showing',
    'If he stumbled as the system reported', 'The game did not manage to show',
    'Without the game issuing a message', 'I hoped for a message but the game failed to display',
    'If the game had displayed', 'No one saw the game display',
])
def test_failed_action_does_not_issue_a_meter(lead):
    raw = lead + ': [Mana: 2/7]'
    assert not list(model.embedded([raw]))
    assert not list(model.supported([raw], [(0,raw.index('['),len(raw))]))


def test_separate_concession_preserves_report_unless_it_is_hypothetical():
    for lead, issued in [('He lost hope when', True), ('I wish when', False),
                         ('She had no way to know when', True), ('If we ran when', False)]:
        assert bool(list(model.embedded([lead+' the game displayed: HP: 8.']))) == issued


@pytest.mark.parametrize('lead', [
    'Hope frowned before the game displayed', 'Hope blinked and the game displayed',
    'We lost hope and the system reported', 'May paused after the interface flashed',
    'I could hardly stand before the game displayed', 'After we lost hope the system announced',
    'No one moved as the game displayed', 'I have no doubt that the interface reported',
    'She would not budge even after the game displayed',
])
@pytest.mark.parametrize('value', ['HP: 8.5/10.', '[HP: 8.5/10]'])
def test_unrelated_subject_never_changes_asserted_game_event(lead, value):
    raw = lead + ': ' + value
    exact = 0, raw.index(value), len(raw)
    assert list(model.embedded([raw])) == [exact]


@pytest.mark.parametrize('lead', [
    'I wish I had no doubt the game displayed', 'If I had no doubt the game displayed',
    'We hoped that the game displayed', 'I wonder whether the game displayed',
    'I never believed that the game displayed', 'If only the interface flashed',
    'The game declined to show', 'The game refused to show', 'Imagine the game displayed',
    'I could have sworn the game displayed', 'The game was supposed to show',
    'I do not know if the system reported', 'I wish she knew the game displayed',
])
def test_unasserted_report_cannot_be_revived_by_a_meter(lead):
    raw = lead + ': [Mana: 3/10]'
    assert not list(model.embedded([raw]))
    assert not list(model.supported([raw], [(0, raw.index('['), len(raw))]))


def test_exact_reply_selection_survives_saved_displays_and_repeat_review(tmp_path,monkeypatch):
    from copy import deepcopy
    source = tmp_path / 'input.txt'
    scene = 'Skill gained!\n\n“I am Mara.”\n\nMara introduced herself.'
    source.write_text('“Let’s go,” Mara said.\n\n'+scene+'\n\nTwo days passed.\n\n'+scene, encoding='utf8')
    store = Store(tmp_path / 'jobs')
    system = 'cast:hal-9000'
    try:
        jid = create(store,source,'cast:brock-samson',{'full_cast':True})['job']
        actor, = [r['id'] for r in store.get(jid)['plan']['full_cast']['roles'] if r['label']=='Mara']
        repair(store,jid,cast_policy={'roles':{actor:'cast:garak'}})
        job = store.get(jid)
        calls = []
        def proposals(texts,runtime,**kw):
            calls.append(1)
            return [(i,0,len(t)) for i,t in enumerate(texts) if t=='Skill gained!']
        monkeypatch.setattr(model,'session',lambda store:nullcontext(None))
        monkeypatch.setattr(model,'proposals',proposals)
        report = cast_displays.inspect(job,local=store)
        with pytest.raises(Error):
            repair(store,jid,cast_policy=report)
        a,b = report['reply_candidates']
        assert a['text']==b['text']=='“I am Mara.”'
        assert a['choice']!=b['choice'] and a['possible_roles'][0]['id']==actor
        spec = a['choice']+'='+actor
        invalid = deepcopy(report)
        invalid['reply_candidates'][0]['span']=b['span']
        with pytest.raises(Error,match='changed'):
            cast_displays.reviewed(store,job,invalid,system,[],[spec])
        monkeypatch.setattr(model,'proposals',lambda texts,runtime,**kw: proposals(texts,runtime)[1:])
        different = cast_displays.inspect(job,local=store)
        with pytest.raises(Error):
            cast_displays.reviewed(store,job,different,system,[],[spec])
        selected = cast_displays.reviewed(store,job,report,system,[],[spec])
        assert len(calls)==2 and store.get(jid)==job
        tampered = deepcopy(selected)
        tampered['spans'][0]['block']=b['span']['block']
        with pytest.raises(Error):
            repair(store,jid,cast_policy=tampered)
        assert store.get(jid)==job
        repair(store,jid,cast_policy=selected)
        current = store.get(jid)
        assert current['cast_voices'][actor]==job['cast_voices'][actor]
        with pytest.raises(Error):
            repair(store,jid,cast_policy=selected)
        with pytest.raises(Error):
            cast_displays.reviewed(store,current,report,system,[],[spec])
        monkeypatch.setattr(model,'proposals',lambda *a,**kw: [])
        second = cast_displays.inspect(current,local=store)
        remaining, = second['reply_candidates']
        assert not second['additions'] and remaining['span']==b['span']
        follow = cast_displays.reviewed(store,current,second,system,[],[remaining['choice']+'='+actor])
        assert follow['roles']==selected['roles']
        repair(store,jid,cast_policy=follow)
        end = store.get(jid)
        assert end['cast_voices']==current['cast_voices']
        assert not cast_displays.inspect(end,local=store)['reply_candidates']
        assert [s['speaker'] for s in end['plan']['policy']['full_cast']['spans']]==[actor,actor]
    finally:
        store.db.close()


@pytest.mark.parametrize("joined", ["separate", "prefix", "suffix"])
def test_confirmed_values_keep_the_explanations_outside_the_display(joined):
    rows = ["Wisdom: 8", "Dexterity: 10", "Luck: 3"]
    text = []
    for field in rows:
        if joined == "prefix":
            text.append(field + " I needed the boost.")
        elif joined == "suffix":
            text.append("My next pick: " + field)
        else:
            text.extend([field, "I needed the boost."])
    text.append("Confirm your attributes. Are you sure?")
    offer = offers(*text)[-1]
    result = model.supported(text, [offer])
    assert [text[i][a:b] for i,a,b in result if i != offer[0]] == rows


@pytest.mark.parametrize("barrier", ["I imagined the screen.", "I read the training manual.",
                                     "“Choose those values,” said Mo.", "She recited the figures."])
def test_an_example_or_speech_cannot_supply_an_allocation(barrier):
    text = ["Speed, 4", barrier, "Wisdom, 5", "Luck, 6", "Save stats?"]
    assert not [i for i,_,_ in model.supported(text,offers(*text)[-1:]) if i<4]


def test_stats_need_one_section_three_attributes_and_an_unreserved_confirmation():
    text = ["Wisdom, 2", "Luck, 3", "Charisma, 1", "Accept stats?"]
    end = offers(*text)[-1:]
    assert not model.supported(text, [])
    assert not model.supported(text, end, protected=end)
    for other,chapters in [(text,[0,1,1,1]), (["Page, 4", *text[1:]],None)]:
        assert not [i for i,_,_ in model.supported(other,end,chapters=chapters) if i<3]


@pytest.mark.parametrize("rows", [
    ["[Spring: Grants bonus agility.]", "[Glide: Reduces falling speed.]", "[Coil: Stores momentum.]"],
    ["Name: Unknown", "Level: 3, 25%", "Guild: Winter Winds", "Origin: North"],
])
def test_parallel_offered_properties_require_an_anchored_panel(rows):
    all_rows = offers(*rows)
    assert model.supported(rows,all_rows) == all_rows
    assert not model.supported(["I read the training manual.",*rows],
                               offers("I read the training manual.",*rows)[1:])
    parts = all_rows[:2]
    assert len(model.supported(rows,parts)) < len(parts)
    assert all_rows[-1] not in model.supported(rows,all_rows,protected={all_rows[-1]})
    assert all_rows[-1] not in model.supported(rows,all_rows,chapters=[0]*(len(rows)-1)+[1])


def test_addressed_reply_and_ordinary_fields_do_not_extend_a_panel():
    rows = ["Name: Noor", "Level: 3, 25%", "Guild: Dawn", "Sol: Wait!", "City: Alba"]
    assert model.supported(rows,offers(*rows)) == offers(*rows)[:3]
    records = ["Name: Noor", "Guild: Dawn", "City: Alba"]
    assert not model.supported(records,offers(*records))


def test_closed_warning_distinguishes_past_condition_from_reported_speech():
    line = "[Warning: Items cannot be restored as they were. Do you want to proceed? Yes / No]"
    assert model.supported([line],offers(line)) == offers(line)
    for text in (line[1:-1], line.replace("as they were", "as she said"),
                 line.replace("as they were", "as they were. He laughed"), line.replace("Yes / No", "")):
        assert not model.supported([text],offers(text))


def test_addressed_broadcast_is_a_whole_message_until_the_report():
    rows = ["System Broadcast: New players", "Welcome!", "You were among the finalists.",
            "Your next trial begins tomorrow.", "Good luck!", "Tal smiled at the message.",
            "You may leave."]
    linked = set(range(1,len(rows)))
    result = model.supported(rows,offers(*rows),links=linked)
    assert result==offers(*rows)[:5]
    assert not model.supported(rows,offers(*rows),links=linked,protected={offers(*rows)[0]})
    assert not model.supported(rows,offers(*rows),links=linked,chapters=[1]*2+[2]*5)[2:]
    assert not model.supported(rows,offers(*rows),links=set())[1:]


@pytest.mark.parametrize("lead", ["I read from the game manual.", "Nia quoted the example.",
                                  "Tara recited it aloud.", "I imagined the announcement."])
def test_quoted_and_hypothetical_announcements_do_not_gain_a_reader(lead):
    rows = [lead,"System Broadcast: New players", "Greetings!", "You were among the finalists."]
    assert not model.supported(rows,offers(*rows)[1:],links={2,3})


def test_generic_congratulations_and_a_machine_are_not_a_game_issuer():
    rows = ["Congratulations!", "Your operating system is ready.", "Your network adapter will be available."]
    assert not model.supported(rows,offers(*rows),links={1,2})


def test_profile_title_requires_its_own_measured_record():
    t = ["Dusky Bat [Flying]", "Level: 12", "HP: 40"]
    assert model.supported(t,offers(*t),links={1,2})==offers(*t)
    for links,chapters in [({2},None),({1,2},[0,1,1]),({1},None)]:
        assert offers(*t)[0] not in model.supported(t,offers(*t),links=links,chapters=chapters)
    assert offers(*t)[0] not in model.supported(t,offers(*t),links={1,2},protected=offers(*t)[:1])


def test_two_measured_profiles_can_confirm_each_other():
    t = ["Crimson Crow", "Level 1", "Silver Fox", "Level 3"]
    assert model.supported(t,offers(*t),links={1,2,3})==offers(*t)
    assert offers(*t)[0] not in model.supported(t[:2],offers(*t[:2]),links={1})


def test_separate_answer_after_stat_confirmation_stays_with_player():
    t = ["Strength: 2 I took a breath.", "Intellect: 6 I needed the boost.",
         "Speed: 3 I was done.", 'Confirm stats? “Yes.”']
    prompt = (3,0,len("Confirm stats?"))
    found = model.supported(t,[prompt])
    assert [t[i][a:b] for i,a,b in found]==["Strength: 2","Intellect: 6","Speed: 3"]
    t[3] = "Confirm stats? A page of examples."
    assert not model.supported(t,[prompt])


def test_thought_or_unspecified_quoted_turn_interrupts_stat_recovery():
    rows = ["Speed, 8", "Luck, 6", "I thought of a screen.", "Wisdom, 4", "Accept stats?"]
    assert not [i for i,_,_ in model.supported(rows,offers(*rows)[-1:]) if i<4]


@pytest.mark.parametrize("context", [
    "Ari rehearsed the message.", "The guide gave an example.",
    "In a dream, the system issued this notice.", "Ari pretended the game had spoken.",
    "The artist sketched the interface in her notebook.",
])
def test_outer_source_applies_across_independent_offers(context):
    rows = [context, "System broadcast: Players.", "Your new skill is ready.", "You gained 45 XP."]
    assert not model.supported(rows, offers(*rows)[1:])


def test_retraction_after_a_notice_is_evidence_only_in_its_chapter():
    lines = ["You gained 10 XP.", "You received a new skill.", "That was only a rehearsal."]
    spans = offers(*lines)[:2]
    assert not model.supported(lines, spans, links={1})
    assert model.supported(lines, spans, links={1}, chapters=[1,1,2]) == spans


def test_linked_update_separates_recipients_from_other_readers():
    rows = ["Quest update: Find the courier", "You have learned that she’s already gone.",
            "Complete the quest before dawn.", "Quest reward: 100 XP"]
    spans = offers(*rows)
    links = {1,2,3}
    assert model.supported(rows, spans, links=links) == spans
    for opts in [dict(links={2,3}), dict(links=links, chapters=[1,1,2,2]),
                 dict(links=links, protected={spans[1]})]:
        assert spans[1] not in model.supported(rows, spans, **opts)
    for line in ["Did you earn 50 XP?", "I wish you had gained 50 XP.", "Mira: Yes, you gained 50 XP.",
                 "He told you what she said.", "You should turn back!", "The valley fell silent."]:
        trial = [rows[0],line,*rows[2:]]
        assert not any(i==1 for i,_,_ in model.supported(trial,offers(*trial),links=links))


def test_title_and_invitation_end_at_a_player_thought():
    rows = ["Under the Sea", "You must find the hidden ship.", "Objective: Cross the reef.",
            "Reward: 9 XP.", "I can do it!"]
    assert model.supported(rows, offers(*rows), links={1,2,3,4}) == offers(*rows)[:4]
    assert offers(*rows)[0] not in model.supported(rows, offers(*rows))


def test_an_effect_can_be_identified_by_dismissal_but_not_merely_by_address():
    line = "No barrier can stop your magic. You can cast a shield whenever you need it."
    spans = offers(line)
    assert model.supported([line,"She dismissed the notification."], spans)==spans
    for beat in ["She could not dismiss the notification.", "She read the message aloud.",
                 "She waved.", "She talked about dismissing the notification."]:
        assert not model.supported([line,beat],spans)
    assert not model.supported([line,"She dismissed the notification."],spans,chapters=[0,1])


def test_menu_page_and_book_page_are_different_sources():
    page = "Near the bottom of the page, she selected the blue gem."
    field = "[Error! Your current level (7) is too low.]"
    rows = ["He checked the character sheet.",page,field]
    span = offers(*rows)[2:]
    assert model.supported(rows,span)==span
    assert not model.supported(["He opened his diary.",page,field],span)
    assert not model.supported([rows[0],"She read aloud from the page and selected the gem.",field],span)


def test_measured_extract_keeps_story_and_clipped_offers_out():
    start,field,end = "The dust settled. ","[Light has reached Level 9. Upgrade available.]"," A bell rang."
    full = start+field+end
    spans = [(0,len(start),len(start+field))]
    assert model.supported([full],spans)==spans
    assert not model.supported([full],spans,protected=set(spans))
    assert not model.supported([full],[(0,len(start)+1,len(start+field)-1)])
    assert not model.supported([full.replace("The dust settled.", "I read out loud. ")],spans)


def test_panel_start_keeps_the_choosing_action_with_the_player():
    intro = "Maya pressed the blue key. "
    rows = [intro+"Name: Mara Class: Scout STR 10", "Level: 2 HP: 61"]
    assert model.supported(rows, offers(*rows), links={1}) == [(0,len(intro),len(rows[0])),offers(*rows)[1]]


@pytest.mark.parametrize('lead',["Ren forgot the warning.", "The valley grew dark."])
def test_paired_chance_and_confirmation_need_both_halves(lead):
    lines = [lead, "Warning: Failure probability: 82%.", "Continue? (Yes/No)"]
    spans = offers(*lines)[1:]
    assert model.supported(lines,spans,links={2})==spans
    assert not model.supported(lines,spans,links={2},protected={spans[1]})
    assert not model.supported(lines,spans)


def test_descriptive_card_requires_an_actual_game_meter():
    title = "A summer lily. Chance of blooming: 15%. Habitat: marsh"
    rows = [title,"Stamina: 30/60"]
    spans = offers(*rows)
    assert model.supported(rows,spans)==spans
    assert not model.supported(rows,spans[:1])
    assert not model.supported(rows,spans,protected={spans[1]})
    assert spans[0] not in model.supported(rows,spans,chapters=[0,1])


def test_linked_award_keeps_accounting_details():
    rows = ["Congratulations! You have received a new skill.", "Total value: 400 gold.",
            "We remind you to pay the 2% guild fee.", "Reward: 20 XP."]
    spans = offers(*rows)
    assert model.supported(rows,spans,links={1,2,3})==spans
    assert spans[2] not in model.supported(rows,spans,links={1,3})


def test_a_pronoun_in_a_task_title_is_not_a_speaker_change():
    task = "Mission Complete! Where Are We Type: Exploration Description: You found the valley."
    assert model.supported([task], offers(task)) == offers(task)
    for text in (task.replace('Where Are We', 'He shouted'),task.replace('You found','I found')):
        assert not model.supported([text],offers(text))


def test_explicit_system_source_does_not_override_an_example_or_speaker():
    notice = "[System: Your trust with the guards increased by 7.]"
    assert model.supported([notice],offers(notice)) == offers(notice)
    for context in ("Mara read the message aloud.", "The poster illustrated this example."):
        assert not model.supported([context,notice],offers(context,notice)[1:])
    assert not model.supported([notice],offers(notice),protected=set(offers(notice)))


def test_joined_introduction_is_outside_the_fields():
    lead = "A game notification materialized. "
    rows = [lead+"Mission updated: Lake Objective: Fish", "Reward: 22 XP"]
    assert model.supported(rows,offers(*rows),links={1}) == [
        (0,len(lead),len(rows[0])),offers(*rows)[1]]


def test_closed_status_sequence_cannot_wrap_a_reply():
    rows = ["[Quest Complete: Lake]","[Processing]","[Rewards will be issued soon]","[Processing]"]
    spans = offers(*rows)
    assert model.supported(rows,spans,links={1,2,3})==spans
    assert spans[1] not in model.supported(rows,spans,links={1,2,3},protected={spans[2]})
    rows[2] = "[I think rewards will be issued soon]"
    assert not model.supported(rows,offers(*rows),links={1,2,3})[1:]


def test_joined_notice_keeps_its_imperative_before_the_first_field():
    rows = ["New quest alert! Find your way home. Quest type: general", "Reward: 500 XP"]
    assert model.supported(rows,offers(*rows),links={1})==offers(*rows)
