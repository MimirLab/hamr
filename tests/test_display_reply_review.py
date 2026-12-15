"""Semantic contrasts for explicit, optional game exchange review."""
import pytest

from audiobook import cast_display_model as model, cast_replies


def bridge(texts, *indices, chapters=None):
    full = {i: (0, len(texts[i]), model.unbox(texts[i])) for i in indices}
    return {i for i, _, _ in model.interrupted(texts, full, chapters)}


@pytest.mark.parametrize('reply', ['“Miri,” Bo replied.', 'Bo replied, “Miri.”'])
def test_selection_needs_evidence_on_both_sides(reply):
    t = ['Party: Guide 1/2', 'A notice appeared.', 'Choose your Guide.', reply, 'Miri has become your Guide!']
    assert bridge(t, 0, 2, 4) == {0, 2, 4}
    assert not bridge(t, 0, 2)
    assert not bridge(t, 0, 2, 4, chapters=[1, 1, 1, 2, 2])
    assert not bridge(['I read from the manual.']+t, 1, 3, 5)
    assert not bridge(t[:-1]+['Ava has become your Guide.'], 0, 2, 4)
    assert not bridge(t[:3]+['Bo told Miri.', t[-1]], 0, 2, 4)


@pytest.mark.parametrize('cue', ['The timer flashed on the screen.', 'My HUD began counting down.'])
def test_countdown_needs_real_timer_and_no_handoff(cue):
    t = ['My inventory vanished.', cue, '8', '“Stop!” Mei shouted.', '7', 'I ducked.', '6']
    assert bridge(t, 2, 4, 6) == {2, 4, 6}
    assert not bridge(t, 2, 6)
    for pos, line in [(1, f'“{cue}” he lied.'), (1, 'No timer flashed on my screen.'),
                      (3, 'The monitor switched off.'), (3, 'I began counting aloud.'),
                      (5, '* * *'), (6, '3')]:
        assert not bridge(t[:pos]+[line]+t[pos+1:], 2, 4, 6)


def test_single_respondent_requires_corresponding_state_change():
    t = ['Roster: Mage 1/5', '“Yes,” someone said.',
         'Kai has accepted your invitation to become a Mage!', 'Roster: Mage 2/5']
    assert bridge(t, 0, 2, 3) == {0, 2, 3}
    assert not bridge(t[:-1]+['Roster: Mage 5/5'], 0, 2, 3)
    assert not list(cast_replies.proposals(t, {0, 2, 3}, {1: [{'scene': 8}]}, [1]*4))


def setup(overrides=None):
    t = ['I started character creation.', 'Select your class.', '“Scout.”',
         'Scouts get a skill.', 'Select your race.', '“Elf.”', 'You have selected Elf.',
         'I inspected my avatar.', 'Choose a name.', 'I chose Rora.', '“Rora.”', 'Welcome aboard, Rora!']
    for i, value in (overrides or {}).items():
        t[i] = value
    q = {i: [{'scene': 4}] for i in [2, 5, 10]}
    return t, {1, 3, 4, 6, 8, 11}, q, [1]*len(t)


def test_player_continuity_must_be_supported_by_one_scene():
    t, d, q, ch = setup()
    assert [(name, rows) for name, rows, _ in cast_replies.proposals(t, d, q, ch)] == [('Rora', [2, 5, 10])]
    assert not list(cast_replies.proposals(t, d-{11}, q, ch))
    assert not list(cast_replies.proposals(t, d, q, [0]+ch[1:]))
    q[5][0]['scene'] = 7
    assert not list(cast_replies.proposals(t, d, q, ch))


@pytest.mark.parametrize('row', [{7: 'I inspected her avatar.'}, {7: 'My friend took over my avatar.'},
                                 {5: '“Elf,” Tomas said.'}, {9: 'I chose Rora for her.'},
                                 {9: 'Bo chose Rora.'}, {10: '“Mira.”'}, {11: 'Welcome aboard, Mira!'}])
def test_never_infer_player_from_just_a_choice_or_recipient(row):
    assert not list(cast_replies.proposals(*setup(row)))


def test_direct_claim_needs_voice_corroboration():
    t = ['Skill gained!', '“I am Lora.”', 'Lora introduced herself to the gatekeeper.']
    assert len(list(cast_replies.proposals(t, {0}, {1: [{}]}, [1]*3))) == 1
    for tail in ['Nell introduced herself.', 'Lora heard a voice.', 'Mika replied.', 'I lied.']:
        assert not list(cast_replies.proposals(t[:2]+[tail], {0}, {1: [{}]}, [1]*3))


def test_advice_belongs_to_the_selected_option_only():
    rows = ['Select your class.', '“Scribe.”', 'Scribes gain skill points as you train.',
            'At level 12 a Scribe gets a second skill. You will be asked to select a path. We recommend waiting.']
    offers = [(i, 0, len(rows[i])) for i in (0, 2, 3)]
    assert offers[-1] in model.supported(rows, offers)
    assert offers[-1] not in model.supported(rows, offers, protected={offers[-1]})
    assert offers[-1] not in model.supported(rows, offers, chapters=[1, 1, 1, 2])
    assert offers[-1] not in model.supported(rows, offers[1:])
    for extra in (' Mara asked me to wait.', ' He walked away.', ' “Stop,” she said.',
                  ' We were lost.', ' I read from a manual.', ' My screen flashed.'):
        rows2 = rows[:3]+[rows[3]+extra]
        assert 3 not in {i for i, _, _ in model.supported(rows2, offers[:2]+[(3,0,len(rows2[3]))])}
    rows[-1] = rows[-1].replace('Scribe', 'Ranger')
    assert 3 not in {i for i, _, _ in model.supported(rows, offers[:2]+[(3,0,len(rows[3]))])}


@pytest.mark.parametrize('tail', [
    'Imani said nothing.', 'Imani never said a word.', 'Imani heard Deon speaking.',
    'Imani was silent as an impostor introduced himself.',
    'Imani flinched as the stranger introduced himself.',
    'Imani listened as Sato said it again.', 'An impostor introduced Imani.',
    'Imani silently recited the inscription.', 'Imani introduced herself in her head.',
])
def test_vocal_witness_belongs_to_subject(tail):
    rows = ['Ability gained!', '“I am Imani.”', tail]
    assert not list(cast_replies.proposals(rows, {0}, {1: [{}]}, [1]*3))


@pytest.mark.parametrize('speech', ['“Runner.”', '“Runner,” he answered.'])
@pytest.mark.parametrize('left,right', [(' ', ' '), (' ', ''), ('', ' '), ('', '')])
def test_extracts_keep_exact_words_across_paragraphs(speech, left, right):
    start, end = 'Choose your class.', 'Runners gain skill points as you train.'
    texts = (start+(left or '\n')+speech+(right or '\n')+end).split('\n')
    first = (0,0,len(start))
    last = (len(texts)-1,len(texts[-1])-len(end),len(texts[-1]))
    assert set(model.supported(texts,[first,last])) == {first,last}
    assert last not in model.supported(texts,[first,last],protected={last})
    assert not model.supported(texts,[])


@pytest.mark.parametrize('lead', ['The guidebook gave an example.', 'I read from the manual.', 'I imagined the menu.'])
def test_unissued_exchange(lead):
    texts = [lead, 'Choose your class. “Runner.” Runners gain skill points.']
    assert not model.supported(texts,[(1,0,len(texts[1]))])


def test_silent_excerpt_and_unrelated_quest():
    texts = ['Yes / No', '“Terrible weather.”', 'Quest accepted!']
    assert not list(model.exchange_spans(texts,[(0,0,8),(2,0,15)],None))


def test_explicit_respondents_stay_separate():
    from audiobook.core import Error
    choices = [dict(choice=n, name=n, span=dict(block=n,start=1,end=4), possible_roles=[]) for n in ('Ada','Kai')]
    recipe = dict(roles={cast_replies.ROLE:dict(voice='system')}, source_sha256='bound')
    for bad in [['one'], ['Ada=one','Kai=one'], ['Kai=system'], ['Ada=one','Ada=two'], ['Eve=one']]:
        with pytest.raises(Error):
            cast_replies.include(recipe,choices,bad,[])
    output = cast_replies.include(recipe,choices,['Kai=one','Ada=two'],[])
    assert [output['roles'][row['speaker']]['voice'] for row in output['spans']] == ['one','two']
    assert len(recipe['roles']) == 1


def test_dialogue_with_nonhuman_issuer_needs_a_repeated_decision():
    rows = ['System requests your consent. Please accept.', '“I decline.”',
            'System asks you to confirm that you declined.']
    def review(lines):
        return set(model.exchange_spans(lines, [(i,0,len(lines[i])) for i in (0,2)],None))
    assert len(review(rows))==2
    assert not review([rows[0],'“I need more time.”',rows[2]])
    assert not review(['She said the system wanted consent.', *rows[1:]])
    assert not review([rows[0],rows[1],'The guard asked you to confirm that you declined.'])


def test_paper_ledger_is_not_an_interface():
    texts = ['Failure: 20 days', 'Success: 20 points', '“We accept.”', 'Balance: 20']
    assert not list(model.exchange_spans(texts,[(i,0,len(texts[i])) for i in (0,1,3)],None))


@pytest.mark.parametrize('report,eligible', [
    ('Miri introduced herself. The lighthouse was silent.', True),
    ('Miri smiled. Miri introduced herself.', True),
    ('Her power seemed endless. Miri’s new talent let her recite her titles.', True),
    ('Miri grinned.', False),
    ('Miri introduced herself by signing her name.', False),
    ('Miri introduced herself. She never spoke a word.', False),
    ('The stranger said. Miri introduced herself.', False),
    ('The ranger answered.', False),
])
@pytest.mark.parametrize('joined',[True,False])
def test_actor_evidence_belongs_to_the_actual_utterance(report,eligible,joined):
    from audiobook.cast_displays import ROLE
    from audiobook.core import digest
    notice,speech = 'Ability gained!', '“I am Miri.”'
    rows = [notice,speech,report]
    blocks = [dict(id=str(i),source=t,role='body',locator={},chapter=1)
              for i,t in enumerate([' '.join(rows)] if joined else rows)]
    start = len(notice)+1 if joined else 0
    part = dict(block='0' if joined else '1',start=start,end=start+len(speech))
    quote = dict(parts=[part],kind='quotation',speaker=None,scene=1,continued=False,mixed_delimiters=False)
    cast = dict(quotation_fragments=[quote],roles=[])
    plan = dict(full_cast=cast,policy=dict(full_cast=True),utterances=[])
    job = dict(plan=plan,document=dict(blocks=blocks))
    span = dict(block='0',start=0,end=len(notice))
    recipe = dict(roles={ROLE:dict(displayed_spans=[span])})
    choices = dict(cast_replies.eligible(job,recipe))
    assert bool(choices)==eligible
    if eligible:
        target, = choices['Miri']
        assert all(target[k]==v for k,v in part.items())
        assert target['expected_source_sha256']==digest(speech.encode())
        plan['policy']['full_cast']=dict(spans=[dict(**part,speaker='narrator')])
        assert not list(cast_replies.eligible(job,recipe))


@pytest.mark.parametrize('line,valid', [
    ('Lena called out to me, waving.',True), ('Lena called to them.',True),
    ('Lena groaned behind us.',True), ('Lena called out to rescue a dog.',False),
    ('Lena groaned behind me in silence.',False), ('A voice called out to him.',False),
    ('Lena called out to her that she was leaving.',False),
])
def test_attached_reports_require_named_witness_and_a_display(line,valid):
    rows = ['HP: 3/8','“Go!”',line]
    def check(d):
        return [name for name,_,_ in cast_replies.proposals(rows,d,{1:[{}]},[1]*3)]
    assert check({0})==(['Lena'] if valid else [])
    assert not check(set())


def test_named_machine_needs_matching_issuer_and_local_game_support():
    t = ['System: You have 5 skill points.', '“Really?”', 'Mina asked.', 'System: Correct.']
    def review(rows,chapters=None):
        return list(model.connected_messages(rows,[True,False,False,True],chapters))
    assert review(t)==[0,3]
    assert not review([*t[:3],'Interface: Correct.'])
    assert not review(['System: Hello.', *t[1:]])
    assert not review(t,[1,1,1,2])


def test_selection_chain_needs_observed_setup_explanation_and_reward():
    t = ['I began character creation.', 'Choose class.', '“Scout.”',
         'Scouts gain skill points as you train.', '“Confirm.”', 'You receive +2 skill points.']
    def found(t):
        return list(model.selection_chain(t,[False]*5+[True],[1]*6))
    assert found(t)==[1,3,5]
    assert not found(['I imagined character creation.',*t[1:]])
    assert not found([*t[:3],'Rangers get skill points as you train.',*t[4:]])
    assert not found([*t[:4],'“Wait!”',t[5]])
    assert not list(model.selection_chain(t,[False]*6,[1]*6))
    assert not list(model.selection_chain(t,[True]*6,[1]*5+[2]))


def test_skill_title_is_a_name_only_within_an_intact_numeric_breakdown():
    from audiobook.cast_displays import skill_title
    line = '20 points for the quest. Total 20 points, doubled by skill ‘Precision’, making it 40.'
    offset = 13
    a = line.index('‘')+offset
    q = dict(speaker=None,parts=[dict(start=a,end=a+len('‘Precision’'))])
    assert skill_title(line,offset,q)
    assert not skill_title(line.replace('Precision','Watch out'),offset,dict(parts=[dict(start=a,end=a+10)],speaker='Ada'))
    assert not skill_title(line.replace('Precision','Wait here'),offset,{**q,'basis':'manual'})
    assert not skill_title(line.replace('Precision','Wait now!'),offset,q)
    assert not skill_title(line+' She replied.',offset,q)
    assert not skill_title(line.replace('skill','says '),offset,q)
    assert not skill_title(line,offset+1,q)


@pytest.mark.parametrize('answer,consequence,expected', [
    ('Yes','accepted',True), ('Y','accepted',True), ('No','rejected',True),
    ('Yes','rejected',False), ('No','accepted',False), ('Maybe','accepted',False),
])
def test_binary_choice_survives_an_intervening_reaction(answer,consequence,expected):
    rows = ['Accept? Y/N','Ada hesitated.',f'“{answer},” she said.',f'[Quest {consequence}.]']
    def selected(rows):
        return list(model.decisions(rows,[True,False,False,True],[2]*4))
    assert bool(selected(rows))==expected
    for interruption in ['I read from the manual.', '“No.”', 'She imagined the game.', 'The screen switched off.']:
        assert not selected([rows[0],interruption,*rows[2:]])
    assert not list(model.decisions(rows,[True]*4,[2,2,2,3]))


def test_confirmation_within_a_mixed_paragraph_preserves_the_speaker():
    t = ['[Yes/No]. “Yes.” [You have selected skill Focus.] She smiled.']
    s=t[0]
    parts = [(0,0,8),(0,s.index('[You'),s.index(' She'))]
    assert set(model.exchange_spans(t,parts,None))==set(parts)
    assert not list(model.exchange_spans(t,parts[:1],None))


def test_lookup_requires_a_confirming_set_of_offered_status_fields():
    t = ['Ada decided to use Identify.', '“Identify!”',
         '[Name: Mara]', '[Species: Elf]', '[Class: Scribe]', '[Level: 8]']
    assert list(model.lookup(t,[True]*6,None))==[2,3,4,5]
    assert not list(model.lookup(t,[True]*5+[False],None))
    assert not list(model.lookup(t,[True]*6,[1,1,2,2,2,2]))
    assert not list(model.lookup(t[:3]+[t[5]]*3,[True]*6,None))


@pytest.mark.parametrize('lead,expected', [
    ('Ada decided to use Identify.',True),
    ('Ada examined the list before deciding to give Identify a try.',True),
    ('Ada decided to use Sense.',False),
    ('Ada never decided to use Identify.',False),
    ('Ada asked Ben to use Identify.',False),
    ('Ada watched Ben deciding to use Identify.',False),
    ('Ada quietly prepared to use Identify.',False),
    ('Ada prepared to use Identify on someone else.',False),
])
def test_command_is_independent_of_machine_voice(lead,expected):
    rows = [lead, '“Identify!”','[Name: Mara]', '[Class: Scribe]']
    assert bool(list(cast_replies.proposals(rows,{2,3},{1:[{}]},[1]*4)))==expected
    assert not list(cast_replies.proposals(rows,{2},{1:[{}]},[1]*4))


@pytest.mark.parametrize('answer,ok',[('I accept.',True),('I do not accept.',False),('I reject.',False)])
def test_direct_decision_agrees_with_following_consequence(answer,ok):
    rows = ['[Would you like to accept?]','[Yes] [No]',f'“{answer}”','[Quest accepted]']
    offers = [(i,0,len(line)) for i,line in enumerate(rows)]
    assert bool(list(model.exchange_spans(rows,offers,None)))==ok


def test_conflicting_names_and_aliases_require_explicit_identity():
    from audiobook.core import Error
    roles = [dict(id='cast:a',label='Ariana',voice='voice1',aliases=['Aria']),
             dict(id='cast:b',label='Aria',voice='voice2')]
    source = ['Skill gained!', '“I am Aria.”', 'Aria introduced herself.']
    blocks = [dict(id=str(i),source=t,role='body',locator={},chapter=1+i//3)
              for i,t in enumerate(source*2)]
    quotes = [dict(parts=[dict(block=i,start=0,end=len(source[1]))],kind='quotation',
                   speaker=None,scene=n,continued=False,mixed_delimiters=False)
              for n,i in enumerate(('1','4'))]
    job = dict(plan=dict(policy=dict(full_cast=True),utterances=[],
                         full_cast=dict(roles=roles,quotation_fragments=quotes)),document=dict(blocks=blocks))
    assigned = [dict(block=i,start=0,end=len(source[0]),speaker=cast_replies.ROLE) for i in ('0','3')]
    recipe = dict(roles={cast_replies.ROLE:'system'},spans=assigned,source_sha256='bound')
    a,b = choices = list(cast_replies.candidates(job,recipe,'a'))
    assert a['choice']!=b['choice']
    assert [r['id'] for r in a['possible_roles']]==['cast:a','cast:b']
    result = cast_replies.include(recipe,choices,[],[a['choice']+'=cast:b',b['choice']+'=cast:a'])
    assert [s['speaker'] for s in result['spans'][2:]]==['cast:b','cast:a']
    assert result['roles']==recipe['roles']
    with pytest.raises(Error):
        cast_replies.include(recipe,choices,[],[b['choice']+'=cast:c'])
    with pytest.raises(Error):
        cast_replies.include(recipe,choices,[a['choice']+'=voice3'],[a['choice']+'=cast:a'])
    # Repeating the name doesn't link the two occurrences.
    separate = cast_replies.include(recipe,choices,[a['choice']+'=new1',b['choice']+'=new2'],[])
    assert len({s['speaker'] for s in separate['spans'][2:]})==2
    together = cast_replies.include(recipe,choices,[a['choice']+','+b['choice']+'=new1'],[])
    assert len({s['speaker'] for s in together['spans'][2:]})==1


@pytest.mark.parametrize('change', ['none','different reaction','different selection','handoff','negative'])
def test_binary_reply_has_two_matching_witnesses(change):
    before = 'Tara consented. [Do you want to learn Fire Step?] [Y/N]'
    after = '[You learned skill Fire Step!] Tara smiled.'
    if change=='different reaction':
        after = after.replace('Tara','Bruce')
    if change=='different selection':
        after = after.replace('Fire','Ice')
    if change=='handoff':
        before += ' Bruce took over.'
    if change=='negative':
        before = before.replace('consented','never consented')
    assert bool(cast_replies.confirmed_actor(before,'Y!',after))==(change=='none')


def test_participant_response_needs_the_same_contract_reader_and_result():
    before = '[Quest Offered] Participant: Nina Vale. Nina studied the quest.'
    after = 'The Interface responded. [Quest Accepted] Participant: Nina Vale.'
    assert cast_replies.confirmed_actor(before,'I accept!',after)[0]=='Nina Vale'
    for altered in ['Mara studied the quest.', 'Nina handed it to another player.',
                    'Nina read the quest silently.', 'Nina thought about it.']:
        assert not cast_replies.confirmed_actor(before.replace('Nina studied the quest.',altered),'I accept!',after)
    for change in [' My turn.', ' Omar stepped forward.', ' She answered for him.']:
        assert not cast_replies.confirmed_actor(before+change,'I accept!',after)
    for altered in [after.replace('Vale','Jones'),after.replace('Interface','innkeeper'),
                    after.replace('Accepted','Declined')]:
        assert not cast_replies.confirmed_actor(before,'I accept!',altered)


def test_point_allocation_in_mixed_offer_stops_before_prose():
    t = 'Choose your class. You have 12 points. He stared at the screen.'
    found = model.supported([t],[(0,0,len(t))])
    assert ' '.join(t[a:b] for _,a,b in found)=='Choose your class. You have 12 points.'
    assert not model.supported([t],[])
    prefix = 'Congratulations! You receive +1 class bonus to Strength at each level. '
    joined = prefix+t.split(' He')[0]
    ranges = model.supported([joined],[(0,0,len(joined))])
    assert any(joined[a:b]=='Choose your class.' for _,a,b in ranges)
    assert any(joined[a:b]=='You have 12 points.' for _,a,b in ranges)
    assert not model.supported(['He read the manual aloud.',t],[(1,0,len(t))])


@pytest.mark.parametrize(('beat','speaker'), [
    ('', 'Lena Brooks'), ('Kim watched.', 'Lena Brooks'), ('Kim looked on quietly.', 'Lena Brooks'),
    ('Kim answered for Lena.', 'Kim'), ('Kim Wong replied instead.', 'Kim Wong'),
    ('Kim spoke on her behalf.', 'Kim'), ('Kim answered for Lena Brooks.', 'Kim'),
    ('Kim spoke for Jess.', None), ('Kim was asked to respond.', None),
    ('She answered instead.', None), ('I watched.', None), ('Kim stepped forward.', None),
    ('He thought the words.', None), ('Lena handed the controls to Kim.', None),
    ('Kim replied instead. Lena cut in.', None), ('Kim took her place.', None),
    ('Lena asked Kim to answer.', None), ('Kim silently answered for her.', None),
])
def test_quest_speaker_and_recipient_are_independent(beat,speaker):
    before = '[Quest Offered] Participant: Lena Brooks Objective: Run. Lena read the quest. '+beat
    after = 'The System answered. [Quest Accepted] Participant: Lena Brooks Time remaining: 1'
    found = cast_replies.confirmed_actor(before.strip(),'I accept.',after)
    assert (found and found[0])==speaker


def test_quest_role_selection_uses_full_name_even_with_another_short_alias():
    source = ['[Quest Offered] Participant: Lena Brooks. Lena read the quest.', '“I accept.”',
              'The System answered. [Quest Accepted] Participant: Lena Brooks.']
    blocks = [dict(id=str(i),source=t,role='body',locator={},chapter=1) for i,t in enumerate(source)]
    roles = [dict(id='cast:one',label='Lena Gray',aliases=['Lena'],voice='first'),
             dict(id='cast:two',label='Lena Brooks',voice='second')]
    quote = dict(parts=[dict(block='1',start=0,end=len(source[1]))],kind='quotation',
                 speaker=None,scene=1,continued=False,mixed_delimiters=False)
    job = dict(plan=dict(policy=dict(full_cast=True),utterances=[],
                         full_cast=dict(roles=roles,quotation_fragments=[quote])),document=dict(blocks=blocks))
    start = source[2].index('[')
    assigned = dict(block='2',start=start,end=start+len('[Quest Accepted]'),speaker=cast_replies.ROLE)
    recipe = dict(roles={cast_replies.ROLE:'system'},spans=[assigned],source_sha256='bound')
    choice, = cast_replies.candidates(job,recipe,'binding')
    assert [r['id'] for r in choice['possible_roles']]==['cast:two']
    assert choice['text']==source[1]
    quote.update(speaker='cast:one',basis='explicit_reporting_clause',surface_label='Lena')
    assert not list(cast_replies.candidates(job,recipe,'binding'))
    quote.update(speaker=None)
    job['plan']['policy']['full_cast'] = dict(spans=[dict(**quote['parts'][0],speaker='narrator')])
    assert not list(cast_replies.candidates(job,recipe,'binding'))


def test_notification_and_receipt_stop_before_narrative():
    t = ['[Game Notice]', 'Quest completed! A child laughed.']
    spans = [(i,0,len(row)) for i,row in enumerate(t)]
    got = model.supported(t,spans)
    assert [t[i][a:b] for i,a,b in got]==['[Game Notice]', 'Quest completed!']
    assert not model.supported(t,spans[:1])
    assert not model.supported(t,spans,chapters=[1,2])
    assert not model.supported(['From a book:']+t,[(i+1,a,b) for i,a,b in spans])


def test_skill_prize_and_receipt_do_not_license_a_human_or_a_report():
    rows = ['Rewards:', 'Woodworking skills.', '“I accept.”', 'She said with a grin.', 'Quest accepted.']
    flags = [True, True, False, False, True]
    assert list(model.decisions(rows,flags,None))==[0,1,4]
    for index,change in [(0,'Instructions:'),(1,'She lost skills.'),(2,'“I refuse.”'),
                         (3,'She imagined the result.'),(4,'Quest failed.')]:
        assert not list(model.decisions(rows[:index]+[change]+rows[index+1:],flags,None))
    assert not list(model.decisions(rows,flags,[1,1,1,1,2]))
    assert not list(model.decisions(rows,flags[:-1]+[False],None))


def test_inline_reference_stays_out_of_the_game_panel():
    t = ['From a reference: Attributes: 9', 'Health: 80', 'Mana: 12']
    assert not model.supported(t,[(i,0,len(s)) for i,s in enumerate(t)])


def test_inline_numeric_reward_stays_connected_to_percentage():
    rows = ['Objective: Run. Reward: +3 XP', 'Guild Share: 3% The road turned.']
    spans = [(0,0,len(rows[0]))]
    fields = []
    list(model.exchange_spans(rows,spans,None,fields=fields))
    assert (1,0,len('Guild Share: 3%')) in fields


def test_standalone_reward_works_across_grouping():
    rows = ['The menu appeared. Rewards:', 'Woodworking skills. “I accept.” She said. Quest accepted.']
    proposals = [(i,0,len(t)) for i,t in enumerate(rows)]
    got = sorted(model.exchange_spans(rows,proposals,None))
    assert [rows[i][a:b] for i,a,b in got]==['Rewards:', 'Woodworking skills.', 'Quest accepted.']
