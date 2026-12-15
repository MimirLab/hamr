from audiobook.dialogue_analysis import mixed_sibling_report, quotations, split_speech_report


def outer(text):
    return [text[quote.start:quote.end] for quote in quotations(text).quotations if quote.depth == 0]


def test_quote_ranges_are_unicode_code_points_and_keep_repeated_occurrences():
    source = '🌊 “Yes.” Ada stopped. “Yes.”'
    scan = quotations(source)
    assert not scan.unresolved
    assert [(quote.start,quote.end) for quote in scan.quotations] == [(2,8),(22,28)]
    assert outer(source)==['“Yes.”','“Yes.”']


def test_nested_reenactment_retains_the_outer_turn_and_its_parent_relationship():
    source = '“When Ben said ‘go,’ I went,” Anna said.'
    scan = quotations(source)
    parent,child = scan.quotations
    assert source[parent.start:parent.end]=='“When Ben said ‘go,’ I went,”'
    assert source[child.start:child.end]=='‘go,’'
    assert parent.depth==0 and child.depth==1 and child.parent_start==parent.start


def test_open_quote_inside_a_nested_single_does_not_close_its_parent():
    source = '''"Mira said 'I heard "go" twice,' then went home," Ben said.'''
    edges = quotations(source).quotations
    assert [q.depth for q in edges] == [0,1,2]
    assert outer(source) == [source.removesuffix(' Ben said.')]


def test_mixed_double_cutoff_needs_a_printed_report_and_preserves_prose():
    source = ('"Wait—“ the child finally got out. She pointed toward the hill. “They’re coming.”\n\n'
              'He took a moment to understand.\n\n“You did the right thing,” said Tomas.')
    scan = quotations(source,mixed_top_level=True)
    assert not scan.unresolved
    assert [source[q.start:q.end] for q in scan.quotations] == [
        '"Wait—“','“They’re coming.”','“You did the right thing,”']
    assert [q.mixed_delimiters for q in scan.quotations] == [True,False,False]

    genuine = '"I heard—“Wait,” she said twice. Then the door closed," said Tomas.'
    scan = quotations(genuine,mixed_top_level=True)
    assert [q.depth for q in scan.quotations] == [0,1]
    assert genuine[scan.quotations[1].start:scan.quotations[1].end] == '“Wait,”'


def test_straight_opener_and_curly_closer_end_at_their_printed_paragraph():
    source = '"Are there others here?”\n\nShe pointed toward the hill. "Look up there."'
    scan = quotations(source,mixed_top_level=True)
    assert not scan.unresolved
    assert [source[q.start:q.end] for q in scan.quotations] == [
        '"Are there others here?”','"Look up there."']


def test_mixed_single_closer_keeps_the_reporting_clause_and_later_turns_outside():
    first = "'Wait,”"
    sibling = "'I don't see the bridge.'"
    next_turn = '“Can we use the path?”'
    source = f'{first} she said. {sibling}\n\nA light flashed.\n\n{next_turn}'
    scan = quotations(source,mixed_single_siblings=True)
    assert not scan.unresolved
    assert [(source[q.start:q.end],q.depth,q.mixed_delimiters) for q in scan.quotations]==[
        (first,0,True),(sibling,0,False),(next_turn,0,False)]
    unsupported = source.replace('she said.','the crowd stared.')
    assert quotations(unsupported,mixed_single_siblings=True)==quotations(unsupported)


def test_mixed_cutoff_can_close_before_a_named_report_with_a_manner_adverb():
    first = '“Could you just—"'
    second = '"Fine, you can come along,"'
    last = '"Great!"'
    source = f'{first}\n\n{second} said Ivo hastily.\n\nShe beamed. {last}'
    flags = {'interrupted_quote_beats':True,'paragraph_cutoff_restarts':True,'adverbial_cutoff_restarts':True}
    scan = quotations(source,**flags)
    assert not scan.unresolved
    assert [(source[q.start:q.end],q.depth,q.mixed_delimiters) for q in scan.quotations]==[
        (first,0,True),(second,0,False),(last,0,False)]
    unsupported = source.replace('said Ivo hastily.','Ivo left hastily.')
    assert quotations(unsupported,**flags).unresolved


def test_malformed_cutoffs_preserve_printed_actions_and_the_following_quote():
    source = ('“I can reach—“\n\nBram visibly flinched.\n\n“—but I will wait,” said Alva.\n\n'
              '“This is my—" He caught himself. "We need to agree!"')
    scan = quotations(source,mixed_top_level=True,interrupted_quote_beats=True)
    assert not scan.unresolved
    assert [source[q.start:q.end] for q in scan.quotations] == [
        '“I can reach—“', '“—but I will wait,”', '“This is my—"', '"We need to agree!"']
    assert [q.mixed_delimiters for q in scan.quotations] == [True, False, True, False]
    ordinary = '“I heard—“Wait until dusk,” she said. “You know what to do.” Then the door closed,” said Alva.'
    assert quotations(ordinary,interrupted_quote_beats=True) == quotations(ordinary)


def test_repeated_opening_mark_can_close_a_cutoff_before_a_named_reaction():
    source = ('“Wait—“ Claire looked uneasy, as if she had forgotten the key. “We should leave.”\n\n'
              'The people by the window stayed still.\n\n“Go now,” said Marta.')
    options = {'interrupted_quote_beats':True,'named_cutoff_beats':True}
    scan = quotations(source,**options)
    assert not scan.unresolved
    assert [(source[q.start:q.end],q.depth,q.mixed_delimiters) for q in scan.quotations] == [
        ('“Wait—“',0,True),('“We should leave.”',0,False),('“Go now,”',0,False),
    ]
    nested = '“I heard—“Claire looked uneasy.” That was all he told us,” said Marta.'
    nested_with_same_mark = '“I heard—“ Claire looked uneasy. “Go now.” Then she turned.” That was his account.”'
    incomplete = '“Wait—“ Claire looked uneasy. “We should leave.'
    assert quotations(nested,**options)==quotations(nested,interrupted_quote_beats=True)
    assert quotations(nested_with_same_mark,**options)==quotations(nested_with_same_mark,interrupted_quote_beats=True)
    assert quotations(incomplete,**options)==quotations(incomplete,interrupted_quote_beats=True)


def test_inverted_speech_report_can_bound_a_mixed_quote():
    source = '"Who is there?” asked Ana. She shut the door. “Go now,” said Beatrice.'
    scan = quotations(source,mixed_top_level=True,postposed_mixed_reports=True)
    assert not scan.unresolved
    assert [source[q.start:q.end] for q in scan.quotations] == ['"Who is there?”', '“Go now,”']
    nested = '"She shouted “Go!” then ran," said Beatrice.'
    assert quotations(nested,mixed_top_level=True,postposed_mixed_reports=True) == quotations(nested)


def test_mixed_cutoff_closes_before_a_separately_bounded_paragraph():
    cutoff = '“We can still—"'
    reply = '"Go on," Nadia turned her gaze to Lena. "I am listening."'
    options = {'interrupted_quote_beats':True}
    scan = quotations(cutoff+'\n\n'+reply,**options,paragraph_cutoff_restarts=True)
    text = cutoff+'\n\n'+reply
    assert not scan.unresolved
    assert [(text[q.start:q.end],q.depth,q.mixed_delimiters) for q in scan.quotations]==[
        (cutoff,0,True),('"Go on,"',0,False),('"I am listening."',0,False)]
    reported = cutoff+'\n\n"Go on," said Nadia.'
    assert [reported[q.start:q.end] for q in quotations(
        reported,**options,paragraph_cutoff_restarts=True).quotations]==[cutoff,'"Go on,"']
    for source in (text.removesuffix('"'), text.replace('still—','still'),
                   cutoff+'\n\n“We can still make it,” Lena said.'):
        assert quotations(source,**options,paragraph_cutoff_restarts=True)==quotations(source,**options)


def test_mixed_quotes_close_at_possessive_group_and_named_speech_reports():
    text = ('"Will you wait?” asked another of Maya’s friends—a worried woman.\n\n'
            'The rain grew heavier.\n\n"Not for long,” Nora grumbled. The hall went quiet.\n\n'
            '"Please stay," said Maya.')
    options = {'mixed_top_level':True,'postposed_mixed_reports':True}
    scan = quotations(text,**options,supplemental_mixed_reports=True)
    assert not scan.unresolved
    assert [(text[q.start:q.end],q.depth,q.mixed_delimiters) for q in scan.quotations] == [
        ('"Will you wait?”',0,True),('"Not for long,”',0,True),('"Please stay,"',0,False),
    ]
    nested = '"Maya wrote “I can stay,” asked another one of Nora’s friends, but I never saw it," said Ivo.'
    assert quotations(nested,**options,supplemental_mixed_reports=True)==quotations(nested,**options)


def test_vocal_effort_tag_closes_a_mixed_quote_before_narration():
    text = ('"Wait,” he rasped, “I can still walk."\n\nThe door was open.\n\n'
            'Rain covered the floor.\n\n"Ready?" he said.')
    scan = quotations(text,mixed_top_level=True,vocal_effort_reports=True)
    assert not scan.unresolved
    assert [(text[q.start:q.end],q.depth,q.mixed_delimiters) for q in scan.quotations] == [
        ('"Wait,”',0,True),('“I can still walk."',0,True),('"Ready?"',0,False),
    ]
    nested = '"I heard “Wait!” he rasped twice, and that was all," said Mira.'
    assert quotations(nested,mixed_top_level=True,vocal_effort_reports=True)==quotations(nested,mixed_top_level=True)


def test_adverbial_mixed_quote_recovery_is_limited_to_the_paragraph_ending_tag():
    source = '"The key is here,” said Rowan quietly. “I can prove it."'
    prior = quotations(source,mixed_top_level=True,postposed_mixed_reports=True)
    scan = quotations(source,mixed_top_level=True,postposed_mixed_reports=True,adverbial_mixed_reports=True)
    assert scan == prior


def test_mixed_siblings_close_independently_at_a_named_report():
    text = ('"What did you hear?” asked Dara quietly. “I mean at the gate." The hall fell quiet.\n\n'
            '“I heard the bell," said Rowan. "It rang twice.” He pointed upstairs.\n\n'
            '“Tell us more,” said Dara.')
    options = {'mixed_top_level':True,'postposed_mixed_reports':True}
    sibling = mixed_sibling_report('said|asked')
    scan = quotations(text,**options,sibling_report=sibling)
    assert not scan.unresolved
    assert [(text[q.start:q.end],q.depth,q.mixed_delimiters) for q in scan.quotations] == [
        ('"What did you hear?”',0,True),('“I mean at the gate."',0,True),
        ('“I heard the bell,"',0,True),('"It rang twice.”',0,True),('“Tell us more,”',0,False),
    ]
    nested = '"She said “Wait!” and closed the door," said Rowan.'
    incomplete = '"Ready?” asked Dara quietly. “The door is open'
    regular_sibling = '“The bell rang," said Dara. “Let me check the clock.”'
    interrupted_sibling = '"Can we talk?” asked Dara softly. “The bell might—"'
    assert quotations(nested,**options,sibling_report=sibling)==quotations(nested,**options)
    assert quotations(incomplete,**options,sibling_report=sibling)==quotations(incomplete,**options)
    assert quotations(regular_sibling,**options,sibling_report=sibling)==quotations(regular_sibling,**options)
    assert quotations(interrupted_sibling,**options,sibling_report=sibling)==quotations(interrupted_sibling,**options)


def test_a_printed_gesture_can_separate_the_halves_of_a_mixed_quote():
    text = ('She asked, “Did you find it..." she pointed at him, “…before dawn?”\n\n'
            'Milo looked up. "I only just got here."')
    options = {'mixed_top_level':True,'postposed_mixed_reports':True}
    sibling = mixed_sibling_report('said|asked',interrupted_gestures=True)
    scan = quotations(text,**options,sibling_report=sibling)
    assert not scan.unresolved
    assert [(text[q.start:q.end],q.depth,q.mixed_delimiters) for q in scan.quotations] == [
        ('“Did you find it..."',0,True),('“…before dawn?”',0,False),('"I only just got here."',0,False),
    ]
    for other in (text.replace('it...', 'it.'),text.replace('“…before','“Before')):
        assert quotations(other,**options,sibling_report=sibling)==quotations(other,**options)


def test_reported_multi_paragraph_quote_has_a_mixed_terminal_closer():
    spoken = '"The offer has conditions.\n\n"Here is the second part.”'
    framed = '"Of course," said Mara, the tall witness. '+spoken+'\n\nThe clerk wrote it down.'
    scan = quotations(framed,mixed_top_level=True,postposed_mixed_reports=True)
    assert not scan.unresolved
    assert [framed[q.start:q.end] for q in scan.quotations] == ['"Of course,"',spoken]
    assert scan.quotations[1].continued_at and scan.quotations[1].mixed_delimiters
    assert quotations(spoken,mixed_top_level=True,postposed_mixed_reports=True).unresolved


def test_continuing_curly_paragraphs_share_one_source_turn():
    source = 'Anna said, “First, the road was empty.\n\n“Then the rain came.”\n\nBen shut the window.'
    scan = quotations(source)
    quote, = scan.quotations
    assert not scan.unresolved
    assert quote.continued_at==(source.index('“Then'),)
    assert source[quote.start:quote.end]=='“First, the road was empty.\n\n“Then the rain came.”'


def test_apostrophes_in_words_and_measurement_marks_do_not_open_dialogue():
    source = 'She couldn’t move the 12" pipe. O\'Brien said, "Don\'t touch it."'
    assert outer(source)==['"Don\'t touch it."']
    assert not quotations(source).unresolved


def test_dialect_apostrophes_do_not_swallow_later_double_quotes():
    source = '''"You 're early," Francis said.

"'Twas the rain," Ada replied.

"I got wet too."'''
    assert outer(source)==['"You \'re early,"', '"\'Twas the rain,"', '"I got wet too."']
    assert not quotations(source).unresolved


def test_a_curly_elision_does_not_hide_a_mixed_paragraph_closer():
    interrupted = '“Call ‘em back!"'
    later = '“Wait,” Ada said.'
    source = interrupted+'\n\nThe guard stayed still.\n\n'+later
    options = {'mixed_elision_closers':True}
    scan = quotations(source,**options)
    assert not scan.unresolved
    assert [(source[q.start:q.end],q.depth,q.mixed_delimiters) for q in scan.quotations]==[
        (interrupted,0,True),('“Wait,”',0,False)]
    for other in ('“The word was ‘em’, I believe!"', '“Call ‘Ada back!"', '“Call ‘em back"'):
        assert quotations(other,**options)==quotations(other)


def test_orphan_contraction_releases_later_dialogue_and_keeps_its_nested_quote():
    source = "'Tis you alone.\n\n"+'Ordinary prose without any opening marks.\n\n'*3000+(
        '“She said ‘wait,’ and I stayed,” Ada said.')
    previous = quotations(source)
    assert previous.unresolved[0]['start']==0
    assert [row.depth for row in previous.quotations]==[1,2]
    current = quotations(source,recover_orphan_apostrophes=True)
    outer_quote,inner_quote = current.quotations
    assert not current.unresolved
    assert [(row.start,row.end) for row in current.quotations]==[(row.start,row.end) for row in previous.quotations]
    assert source[outer_quote.start:outer_quote.end]=='“She said ‘wait,’ and I stayed,”'
    assert outer_quote.depth==0 and inner_quote.depth==1 and inner_quote.parent_start==outer_quote.start


def test_closed_straight_quotes_that_start_with_contractions_keep_their_printed_ranges():
    source = "'Tis cold,\n\n'but we can go,' said Ada.\n\n“Ben heard ‘Wait’ as he left,” Mira said."
    old = quotations(source)
    assert not old.unresolved and old.quotations[0].continued_at==(source.index("'but"),)
    assert quotations(source,recover_orphan_apostrophes=True)==old


def test_recovering_a_lexical_apostrophe_preserves_a_real_unclosed_quote():
    source = "'Twas the fog.\n\n“Bring a lantern,"
    scan = quotations(source,recover_orphan_apostrophes=True)
    assert not scan.quotations
    assert scan.unresolved==[{'start':source.index('“'),'end':len(source),'reason':'unclosed_quotation'}]


def test_orphan_elisions_use_the_printed_words_instead_of_case_or_all_lowercase_openers():
    for opening in ("Some of 'em.","They met on 'Change.","'A course they did.","'Twasn’t ready yet."):
        source = opening+'\n\n“Wait,” said Ada.'
        pair, = quotations(source,recover_orphan_apostrophes=True).quotations
        assert pair.depth==0 and source[pair.start:pair.end]=='“Wait,”'
    # An ordinary unclosed single quote still provides the nesting context.
    incomplete = "'a different answer was expected.\n\n“Wait,” said Ada."
    assert quotations(incomplete,recover_orphan_apostrophes=True)==quotations(incomplete)


def test_full_cast_assigns_quotes_after_orphan_contraction_without_rewriting_the_source():
    from audiobook.core import Block, Document
    from audiobook.planner import plan
    from audiobook.pronunciation import words

    lines = ("'Tis you alone can compose a mind so cruelly agitated.",
             '“Take the lantern,” said Ada.', '“I will,” replied Ben.')
    document = Document('The lantern','text','edition',[Block(f'b{i}',line,{}) for i,line in enumerate(lines)])
    prior = plan(document,{'full_cast':{}},rule_revision='faithful-175')
    current = plan(document,{'full_cast':{}})
    assert not prior['full_cast']['quotation_fragments']
    lead,reply = current['full_cast']['quotation_fragments']
    assert (lead['parts'],reply['parts'])==([{'block':'b1','start':0,'end':19}],
                                           [{'block':'b2','start':0,'end':9}])
    dialogue = [u for u in current['utterances'] if u['cast']['kind']=='dialogue']
    assert [u['cast']['label'] for u in dialogue]==['Ada','Ben']
    assert [u['text'] for u in dialogue]==['“Take the lantern,”','“I will,”']
    assert words(' '.join(lines))==[token for unit in current['utterances'] for token in words(unit['text'])]
    assert current['utterances'][0]['text'].startswith("'Tis")


def test_an_ambiguous_surname_uses_enclosing_reports_of_one_local_titled_speaker():
    from audiobook.core import Block, Document, digest
    from audiobook.planner import plan

    for variant in ('separate_scene','local_rival','missing_later_title','direct_address'):
        lines = ['“Shall I sing?” Miss Swartz asked.','“That tune,” said Maria.',
                 '“I can sing the song,” Swartz said.','“Lor!” cried Miss Swartz.',
                 '***','Mr. Swartz waited beside the fire.','“Sit near the door,” said Charles.']
        if variant=='local_rival':
            lines.insert(3,'Mr. Swartz waited beside the window.')
        if variant=='missing_later_title':
            lines.pop(3)
        if variant=='direct_address':
            lines[2] = '“Applaud, Miss Swartz,” Swartz said.'
        blocks = {f'b{i}':Block(f'b{i}',line,{}) for i,line in enumerate(lines)}
        doc = Document('A tune','text','edition',list(blocks.values()))
        old,new = (plan(doc,{'full_cast':{}},rule_revision=f'faithful-{rev}') for rev in (175,176))
        first,second = (next(q for q in p['full_cast']['quotation_fragments'] if q['parts'][0]['block']=='b2')
                        for p in (old,new))
        assert first['parts']==second['parts']
        if variant=='separate_scene':
            roster = {row['id']:row['label'] for row in new['full_cast']['roles']}
            assert roster[second['speaker']]=='Miss Swartz'
            witness = second['attribution_witness']['parts']
            for part in witness:
                assert part['visible_sha256']==digest(blocks[part['block']].source[part['start']:part['end']].encode())
            assert [row['block'] for row in witness]==['b0','b3','b2','b2']
        else:
            assert first['speaker']==second['speaker']


def test_a_physical_title_wrap_preserves_the_exact_named_report():
    from audiobook.core import Block, Document
    from audiobook.planner import plan

    for boundary in ('\n','\n\n'):
        text = f'''"Shall I sing 'Blue Eyed Mary'?" Miss{boundary}Swartz asked.'''
        doc = Document('The song','text','edition',[Block('b0',text,{})])
        before,new = [plan(doc,{'full_cast':{}},rule_revision=f'faithful-{rule}') for rule in (176,177)]
        old_quote, = before['full_cast']['quotation_fragments']
        new_quote, = new['full_cast']['quotation_fragments']
        assert old_quote['parts']==new_quote['parts']
        assert old_quote['speaker'] is None
        if boundary=='\n':
            mention = new_quote['mention']
            assert text[mention['start']:mention['end']]=='Miss\nSwartz'
            assert new_quote['surface_label']=='Miss Swartz'
            assert new_quote['basis']=='explicit_reporting_clause'
        else:
            assert new_quote['speaker'] is None


def test_elided_recipient_leaves_adjacent_dialogue_and_quoted_names_intact():
    source = '''"It worked!" he whispered to 'Becca. The tent was quiet.

"Do we go home?" asked Robert.

Bill spoke to 'Becca. "At once," said Cyril.

The letter was addressed to 'Becca.' The record said 'Wait...' at the end.
She addressed the parcel to 'Mr.
Hareton Earnshaw,' and tied the string.'''
    scan = quotations(source,elided_recipients=True)
    assert not scan.unresolved
    assert [source[q.start:q.end] for q in scan.quotations] == [
        '"It worked!"','"Do we go home?"','"At once,"',"'Becca.'","'Wait...'","'Mr.\nHareton Earnshaw,'"]


def test_escaped_literal_quotes_and_nested_straight_quotes():
    source = 'The string \\"literal\\" stays outside. “He said "Go!" today.”'
    assert outer(source)==['“He said "Go!" today.”']


def test_mixed_ocr_delimiters_record_the_original_spelling():
    source = 'Iona said: “The ﬀerry is late." The fog hid the pier.'
    quote, = quotations(source).quotations
    assert source[quote.start:quote.end]=='“The ﬀerry is late."'
    assert quote.mixed_delimiters


def test_repeated_nested_opener_stops_at_its_printed_parent_close():
    source = '‘Here is the song: “Hush, hush--“’\n\n‘Stay here,’ said Ada.'
    assert quotations(source).unresolved
    scan = quotations(source,repeated_nested_closer=True)
    assert not scan.unresolved
    parent,child,later = scan.quotations
    assert (parent.depth,child.depth,later.depth)==(0,1,0)
    assert child.parent_start==parent.start and child.mixed_delimiters
    assert source[child.start:child.end]=='“Hush, hush--“'
    assert source[later.start:later.end]=='‘Stay here,’'


def test_nested_closer_recovery_keeps_continuations_and_requires_the_parent_mark():
    continued = '‘Here is the song: “First verse.\n\n“Second verse.”’\n\n‘Stay here,’ said Ada.'
    pair = quotations(continued,repeated_nested_closer=True).quotations
    assert [q.depth for q in pair]==[0,1,0]
    assert pair[1].continued_at==(continued.index('“Second'),)
    unresolved = '‘Here is the song: “Hush! “Keep singing,” called Ada.'
    scan = quotations(unresolved,repeated_nested_closer=True)
    assert scan.unresolved and not any(q.mixed_delimiters for q in scan.quotations)
    literal = '“I quoted the example “Empty string: “””” said Ada.'
    assert quotations(literal,repeated_nested_closer=True)==quotations(literal)


def test_titles_and_terms_are_observations_awaiting_speech_evidence():
    source = 'The term “latent heat” appears in “An Introduction to Thermodynamics.”'
    assert outer(source)==['“latent heat”','“An Introduction to Thermodynamics.”']


def test_unclosed_text_is_reported_without_inventing_a_closing_boundary():
    source = 'Anna said, “Keep going.'
    scan = quotations(source)
    assert scan.quotations==[]
    assert scan.unresolved==[{'start':source.index('“'),'end':len(source),'reason':'unclosed_quotation'}]


def test_indirect_reply_does_not_own_the_preceding_question():
    from audiobook.dialogue_analysis import direct_evidence

    source = '“Did you see it?” Alice replied that she had. “Look again,” said Ben that morning.'
    observed = direct_evidence(source,quotations(source).quotations,'said|replied','Alice|Ben')
    assert [(source[r['quote'].start:r['quote'].end],r['actor']) for r in observed]==[
        ('“Look again,”','Ben')]


def test_relative_subject_reports_the_quote_after_its_intervening_action():
    from audiobook.dialogue_analysis import direct_evidence

    source = ('She was met by Lydia, who, flying to her, cried in a half whisper, “We are early.” '
              'Lydia, who reached for the curtains, waited for “the right moment.”')
    report, = direct_evidence(source,quotations(source).quotations,'said','Lydia')
    assert source[report['quote'].start:report['quote'].end]=='“We are early.”'
    assert source[report['mention_start']:report['mention_end']]=='Lydia'
    assert source[report['reporting_start']:report['reporting_end']]==(
        'Lydia, who, flying to her, cried in a half whisper, ')


def test_repeated_words_are_the_object_of_the_report():
    from audiobook.dialogue_analysis import direct_evidence

    source = '“We’re beat.” I stared. He repeated\nhis words, “We’re beat.”'
    report, = direct_evidence(source,quotations(source).quotations,'repeated','He|his words',
                              revision=109)
    assert report['quote'].start==source.rindex('“')
    assert source[report['mention_start']:report['mention_end']]=='He'
    assert source[report['reporting_start']:report['reporting_end']]=='He repeated\nhis words, '


def test_reported_possibilities_do_not_create_actor_turns_or_character_evidence(tmp_path):
    from audiobook import cast_analysis, cast_evidence, full_cast
    from audiobook.core import digest
    from audiobook.dialogue_identity import for_rules
    from audiobook.intake import inspect_source
    from audiobook.planner import plan
    from audiobook.pronunciation import words

    text = ('It seemed a mere toss-up whether she said, “I love you,” or whether she said, '
            '“I love the beech-trees,” or only “I love—I love.”\n\n'
            'Ralph shouted, “I have made up my mind!”')
    path = tmp_path/'possibilities.txt'
    path.write_text(text,encoding='utf-8')
    document = inspect_source(path)
    before = plan(document,{'full_cast':{}},rule_revision='faithful-173')
    current = plan(document,{'full_cast':{}})
    assert any('toss-up' in row['label'] for row in before['full_cast']['roles'])
    assert {row['label'] for row in current['full_cast']['roles']}=={'Narrator','Ralph'}
    quotations = current['full_cast']['quotation_fragments']
    assert [row['parts'] for row in quotations]==[row['parts'] for row in before['full_cast']['quotation_fragments']]
    possibilities = quotations[:3]
    assert all(row['speaker'] is None for row in possibilities)
    for row in possibilities:
        use = row['narrative_use']
        first = use['source']['start']
        stop = row['parts'][0]['end']
        assert use['kind']=='unconfirmed_report' and text[first:].startswith('whether ')
        assert use['visible_sha256']==digest(text[first:stop].encode())
    actual, = [u for u in current['utterances'] if u['cast']['kind']=='dialogue']
    assert actual['cast']['label']=='Ralph' and actual['cast']['delivery']=='forceful'
    assert 'narrative_use' not in quotations[-1]
    assert [word for u in current['utterances'] for word in words(u['text'])]==words(text)

    analysis = full_cast.Analysis(document,{},identity_revision=for_rules(current['rule_revision']),shared_speech=True)
    assert not {row['id'] for row in possibilities}&{row['id'] for row in cast_analysis.targets(analysis)}
    _,evidence = cast_evidence.scan(analysis,True,verify_ownership=True)
    first = next(row for row in evidence if row['source']['text'].startswith('It seemed'))
    assert [(row['speaker'],row['basis']) for row in first['speech']]==[(None,'unverified_dialogue')]*3
    confirmed = next(row for row in evidence if row['source']['text'].startswith('Ralph shouted'))
    assert [row['speaker'] for row in confirmed['speech']]==[actual['cast']['speaker']]


def test_questioned_reporting_continues_across_verified_pdf_line_wrap():
    from audiobook.core import Block, Document
    from audiobook.planner import plan

    lines = ('Nobody could be sure whether Clara whispered,','“Wait here,” or only “Go now.”',
             'Clara shouted, “I am staying!”')
    for indent in (0,15):
        blocks = [Block(f'b{i}',line,{'format':'pdf','page':1,'line':i+1,
                  'rect':[54+(indent if i==1 else 0),720-i*14,410,731-i*14]}) for i,line in enumerate(lines)]
        reading = plan(Document('Possibilities','pdf','a'*64,blocks),{'full_cast':{}})
        first,second,actual = reading['full_cast']['quotation_fragments']
        assert actual['speaker'] and 'narrative_use' not in actual
        if indent:
            assert 'narrative_use' not in first and 'narrative_use' not in second
        else:
            for quote in (first,second):
                use = quote['narrative_use']
                assert use['kind']=='unconfirmed_report' and quote['speaker'] is None
                assert [part['block'] for part in use['parts']]==['b0','b1']


def test_mixed_quote_ends_before_a_complete_demonstration_aside():
    speech = '“Like this…" she flexed her arms and made a face. "Grr! … something like that?"'
    options = {'mixed_top_level':True,'postposed_mixed_reports':True}
    before = mixed_sibling_report('said|asked',interrupted_gestures=True,balanced_siblings=True)
    after = mixed_sibling_report('said|asked',interrupted_gestures=True,balanced_siblings=True,
                                 demonstration_asides=True)
    scan = quotations(speech,**options,sibling_report=after)
    assert not scan.unresolved
    assert [(speech[q.start:q.end],q.depth,q.mixed_delimiters) for q in scan.quotations]==[
        ('“Like this…"',0,True),('"Grr! … something like that?"',0,False),
    ]
    for other in (speech.replace('this…','this'),speech.replace('face.','face,'),speech[:-1]):
        assert quotations(other,**options,sibling_report=after)==quotations(other,**options,sibling_report=before)


def test_mixed_pronoun_tag_recovers_three_quotes_around_a_directed_look():
    first,second,third = '"Hold on!”','"Use only one hand."','"If I stumble, you have to catch it."'
    text = f'{first} he added nervously. {second} He watched her grip carefully. {third}'
    options = {'mixed_top_level':True,'postposed_mixed_reports':True}
    before = mixed_sibling_report('said|added',interrupted_gestures=True,balanced_siblings=True)
    after = mixed_sibling_report('said|added',interrupted_gestures=True,balanced_siblings=True,
                                 adverbial_pronoun_asides=True)
    scan = quotations(text,**options,sibling_report=after)
    assert not scan.unresolved
    assert [(text[q.start:q.end],q.depth,q.mixed_delimiters) for q in scan.quotations]==[
        (first,0,True),(second,0,False),(third,0,False),
    ]
    for other in (text.replace('watched her grip carefully.','wondered what might happen.'),text[:-1]):
        assert quotations(other,**options,sibling_report=before)==quotations(other,**options,sibling_report=after)


def test_recoiling_outcry_closes_before_the_report_and_the_next_paragraph():
    words = '"Ouch!”'
    text = f'{words} she cried out, staggering back, holding her arm. She fell onto the seat.\n\n"…"'
    scan = quotations(text,mixed_top_level=True,postposed_mixed_reports=True,postposed_outcries=True)
    assert not scan.unresolved
    assert [(text[q.start:q.end],q.mixed_delimiters) for q in scan.quotations]==[(words,True),('"…"',False)]
    unclear = text.replace('staggering back, holding her arm','remembering something')
    assert quotations(unclear,mixed_top_level=True,postposed_outcries=True)==quotations(unclear,mixed_top_level=True)


def test_mixed_quote_closes_before_the_explicit_altered_voice_and_its_pickup():
    first,second = '"Who wakes me!”','"Are you listening?"'
    text = f'{first} it asked in a voice like grinding stone. {second} The owl sounded curious.'
    options = {'mixed_top_level':True,'postposed_mixed_reports':True}
    scan = quotations(text,**options,altered_voice_reports=True)
    assert not scan.unresolved
    assert [(text[q.start:q.end],q.mixed_delimiters) for q in scan.quotations]==[(first,True),(second,False)]
    no_report = text.replace('it asked in a voice like grinding stone.','the walls were made of stone.')
    assert quotations(no_report,**options,altered_voice_reports=True)==quotations(no_report,**options)


def test_named_voice_separates_two_complete_quotes_with_original_delimiters():
    first,second = '"Hold on.”','"We can fix this."'
    beat = 'Mara’s muffled voice came from the cellar.'
    source = f'{first} {beat} {second}\n\nThe latch was broken.'
    options = {'mixed_top_level':True,'postposed_mixed_reports':True}
    scanned = quotations(source,**options,possessive_voice_beats=True)
    assert [(source[q.start:q.end],q.depth,q.mixed_delimiters) for q in scanned.quotations]==[
        (first,0,True),(second,0,False)]
    assert not scanned.unresolved
    for uncertain in (source.replace(beat,'Mara moved toward the cellar.'),
                      source.replace(second,second[:-1]),
                      source.replace(second,second+' said Ivo.')):
        assert quotations(uncertain,**options,possessive_voice_beats=True)==quotations(uncertain,**options)


def test_orphaned_closing_mark_bounds_the_question_without_trimming_its_first_letter():
    lead = '"The pulley is bent."'
    question = 'How can you tell?"'
    reply = '"My inspection," he said. "I can see the pulley through the gap."'
    source = '\n\n'.join((lead,question,reply))
    found = quotations(source,orphaned_double_marks=True)
    assert not found.unresolved
    assert [source[q.start:q.end] for q in found.quotations]==[
        lead,question,'"My inspection,"','"I can see the pulley through the gap."']
    recovered = found.quotations[1]
    assert recovered.missing_opening and recovered.content_start==recovered.start
    unclear = source.replace('he said.','the chain shook.')
    assert quotations(unclear,orphaned_double_marks=True)==quotations(unclear)


def test_empty_opening_mark_after_a_prose_cutoff_does_not_enclose_the_next_paragraph():
    dialogue = '“Only at the bottom.”'
    source = f'The heat intensified. It was starting to—“\n\n{dialogue}'
    scanned = quotations(source,orphaned_double_marks=True)
    assert not scanned.unresolved
    quote, = scanned.quotations
    assert quote.depth==0 and source[quote.start:quote.end]==dialogue
    for unclear in (source.replace('starting to—','starting to.'),source[:-1]):
        assert quotations(unclear,orphaned_double_marks=True)==quotations(unclear)


def test_narrative_elided_until_releases_later_quotes_and_keeps_the_words():
    source = '\n\n'.join((
        "They held him 'till he could stand, repeating, \"Easy now.\"",
        "He remembered his sister saying 'I told you so.' He smiled.",
        '“I am all right,” said Leo.',
    ))
    scan = quotations(source,elided_until=True)
    assert not scan.unresolved
    assert [(source[q.start:q.end],q.depth) for q in scan.quotations]==[
        ('"Easy now."',0),("'I told you so.'",0),('“I am all right,”',0)]
    assert source.startswith("They held him 'till")


def test_elided_until_does_not_consume_real_single_quotation_boundaries():
    for source in (
        "He remembered 'till he forgot' as an unusual expression.",
        "She called 'till he comes home.\n\n'Then we can begin.'",
        "The song ended with 'till he had no more time.'",
        "'Till he returns,' said Leo, 'the door stays locked.'",
    ):
        assert quotations(source,elided_until=True)==quotations(source)


def test_directed_speech_tag_separates_two_source_anchored_mixed_quotations():
    first,tail = '"You did well,”','"The panel agrees.”'
    source = f'{first} he said to Nara. {tail}'
    original = split_speech_report('said|asked',addressed=True)
    extended = split_speech_report('said|asked',addressed=True,addressed_resumption=True)
    result = quotations(source,mixed_top_level=True,split_report=extended)
    assert [(source[q.start:q.end],q.depth) for q in result.quotations]==[(first,0),(tail,0)]
    for unconfirmed in (source.replace('he said to Nara.','he looked at Nara.'), source[:-1]):
        assert quotations(unconfirmed,mixed_top_level=True,split_report=extended)==quotations(
            unconfirmed,mixed_top_level=True,split_report=original)


def test_corroborated_double_delimiters_keep_reporting_and_action_in_narration():
    examples = (
        ('“The bridge is up,"', 'she said through gritted teeth.', '"I cannot lower it.”'),
        ('"Don’t move!”', 'he snarled.', ''),
        ('"Where did she go?”', 'he breathed.', ''),
        ('"Look there!”', 'called Mara,', '“Do you see it?"'),
        ('"Will you listen?”', 'she said, so quietly he barely heard her.', '“I won’t ask again.”'),
        ('"Stand back!”', 'It was Etta, running over.', '“The wire is live!”'),
        ('"All right.”', 'She grabbed her coat.', '"I can be ready in a minute."'),
        ('"Very well.”', 'The woman put up her fists. She smashed them together.', '"Come and try!"'),
    )
    for first, beat, second in examples:
        source = f'{first} {beat} {second}'.rstrip()+'\n\nThe window was open.\n\n"Close it!"'
        found = quotations(source,mixed_top_level=True,corroborated_double_closers=True)
        assert not found.unresolved
        assert [(source[q.start:q.end],q.depth) for q in found.quotations]==[
            (quote,0) for quote in (first,second,'"Close it!"') if quote]


def test_corroborated_double_delimiters_require_a_bounded_adjacent_witness():
    for source in (
        '"What?” she said it was safe, and then she left',
        '"Stand back!” It was Etta, running over. “The wire is live!',
        '"Very well.” I put up my fists. "Come and try!"',
        '“He yelled "Keep away!” from the end of the bridge,” she told me.',
    ):
        assert quotations(source,mixed_top_level=True,corroborated_double_closers=True)==quotations(
            source,mixed_top_level=True)


def test_mixed_closing_before_a_visible_gesture_or_reaction():
    for beat in ('He gestured at the gate.','She dabbed at her eyes.','They seemed confused.'):
        first,next_turn = '"All right.”','“Then we can go.”'
        source = f'{first} {beat} {next_turn}\n\nThe stair creaked.'
        scan = quotations(source,mixed_top_level=True,corroborated_double_closers=True,
                          reaction_double_closers=True)
        assert not scan.unresolved
        assert [source[q.start:q.end] for q in scan.quotations]==[first,next_turn]


def test_mixed_closing_does_not_take_an_unverified_pronoun_as_a_narrative_reaction():
    source = '"All right.” I gestured at the gate. "Then we can go."'
    flags = {'mixed_top_level':True,'corroborated_double_closers':True}
    assert quotations(source,**flags,reaction_double_closers=True)==quotations(source,**flags)


def test_nested_mixed_single_close_leaves_the_following_outer_and_next_turn_available():
    first = '''"Did he really ask ‘Could we take the stairs?'"'''
    next_turn = '"Let’s check," said Rhea.'
    source = f'{first}\n\n{next_turn}'
    found = quotations(source,structured_mixed_quotes=True)
    assert not found.unresolved
    enclosing,nested,following = found.quotations
    assert source[enclosing.start:enclosing.end]==first and enclosing.depth==0
    assert enclosing.parent_start is None and nested.parent_start==enclosing.start
    assert source[nested.start:nested.end]=="‘Could we take the stairs?'" and nested.mixed_delimiters
    assert source[following.start:following.end]=='"Let’s check,"' and following.parent_start is None


def test_bounded_narrative_between_two_mixed_quotations_does_not_join_them():
    first,second = '"Are you going?”','“Are you coming back tonight?"'
    bridges = ('She paused.','He licked his lips.','He’d never been sure about it.')
    flags = {'mixed_top_level':True,'corroborated_double_closers':True}
    for bridge in bridges:
        source = f'{first} {bridge} {second}'
        proposed = quotations(source,**flags,structured_mixed_quotes=True)
        assert not proposed.unresolved
        assert [(source[q.start:q.end],q.depth) for q in proposed.quotations]==[(first,0),(second,0)]
    for unsupported in (f'{first} I paused. {second}',f'{first} She paused. {second[:-1]}'):
        assert quotations(unsupported,**flags,structured_mixed_quotes=True)==quotations(unsupported,**flags)


def test_named_vocal_manner_can_confirm_a_paragraph_final_mixed_closer():
    first = '"Don’t move,”'
    following = '“Is something wrong?”'
    source = f'{first} Nia said in a strained voice.\n\n{following}'
    scanned = quotations(source,mixed_top_level=True,corroborated_double_closers=True,structured_mixed_quotes=True)
    assert not scanned.unresolved
    assert [(source[q.start:q.end],q.depth) for q in scanned.quotations]==[(first,0),(following,0)]


def test_a_mixed_closer_can_follow_a_lexical_elision_with_no_inner_quote():
    sources = (
        '"Go get ‘em.”',
        '“We can wait here ‘till he comes back."',
    )
    for first in sources:
        text = f'{first}\n\n"Let me look," said Mira.'
        found = quotations(text,mixed_top_level=True,interrupted_mixed_speech=True)
        assert not found.unresolved
        assert [text[q.start:q.end] for q in found.quotations]==[first,'"Let me look,"']
    nested = '“I heard him say ‘till we return’ twice.”'
    assert quotations(nested,interrupted_mixed_speech=True)==quotations(nested)


def test_mixed_interruption_keeps_the_bracketed_gesture_with_prose():
    first,tail = '“This—"', '"works better than the old one.”'
    text = f'{first} she waved the new card—{tail}'
    scan = quotations(text,mixed_top_level=True,interrupted_mixed_speech=True)
    assert not scan.unresolved
    assert [text[q.start:q.end] for q in scan.quotations]==[first,tail]
    uncertain = text.replace('she waved the new card','she called and asked about the new card')
    assert quotations(uncertain,mixed_top_level=True,interrupted_mixed_speech=True)==quotations(
        uncertain,mixed_top_level=True)


def test_nominal_vocal_reporting_excludes_its_description_from_the_quote():
    text = '"Stay here!” cried a tall woman in a blue coat. Her hand shook.\n\n“Why?”'
    options = {'mixed_top_level':True,'corroborated_double_closers':True}
    scan = quotations(text,**options,interrupted_mixed_speech=True)
    assert not scan.unresolved
    assert [text[q.start:q.end] for q in scan.quotations]==['"Stay here!”','“Why?”']
    for ending in ('he spat.','he spat on the floor.'):
        phrasing = f'"I had it,” {ending}\n\n"Here."'
        scoped = quotations(phrasing,**options,interrupted_mixed_speech=True)
        assert not scoped.unresolved if ending=='he spat.' else scoped==quotations(phrasing,**options)


def test_reversed_mark_at_a_cutoff_needs_a_new_narrated_scene_beat():
    first = '"I think the rope’s about to—“'
    tail = 'Ten feet away, a startled worker ducked.\n\nHe grabbed the rope. “Help!”'
    text = f'{first}\n\n{tail}'
    options = {'mixed_top_level':True,'corroborated_double_closers':True}
    scan = quotations(text,**options,interrupted_mixed_speech=True)
    assert not scan.unresolved
    assert [text[q.start:q.end] for q in scan.quotations]==[first,'“Help!”']
    unsupported = text.removesuffix(' “Help!”')
    assert quotations(unsupported,**options,interrupted_mixed_speech=True)==quotations(unsupported,**options)


def test_reversed_opener_after_a_reporting_clause_and_reaction_keeps_the_next_paragraph_outside():
    source = '"I can hear you," she said. Tomas flinched. ”Show yourself."\n\nHe got up and left.'
    scan = quotations(source,malformed_speech_boundaries=True)
    assert not scan.unresolved
    assert [source[q.start:q.end] for q in scan.quotations]==['"I can hear you,"','”Show yourself."']
    assert scan.quotations[1].mixed_delimiters


def test_independent_echo_and_answer_close_a_printed_quote_at_the_paragraph_end():
    source = '“The captain ordered a search of the tunnel.\n\n"Tunnel?"\n\n“Oh yes. It runs under the river.”'
    scan = quotations(source,malformed_speech_boundaries=True)
    assert not scan.unresolved
    assert [source[q.start:q.end] for q in scan.quotations]==[
        '“The captain ordered a search of the tunnel.','"Tunnel?"','“Oh yes. It runs under the river.”']
    mismatch = source.replace('"Tunnel?"','"Bridge?"')
    assert quotations(mismatch,malformed_speech_boundaries=True)==quotations(mismatch)


def test_vocal_report_resumption_keeps_two_distinct_quotes():
    source = ('"Wait,” she gasped, "stay near the door!" She reached for the latch.\n\n'
              'The visitors moved back.\n\n"May I enter?” mocked Mara. "I have my own key."')
    scan = quotations(source,mixed_top_level=True,postposed_mixed_reports=True,mixed_quote_bridges=True)
    assert not scan.unresolved
    assert [source[q.start:q.end] for q in scan.quotations] == [
        '"Wait,”', '"stay near the door!"', '"May I enter?”', '"I have my own key."']
    assert not any(q.depth or q.continued_at for q in scan.quotations)
    nested = '"She called “Wait!” then ran," said Mara.'
    assert quotations(nested,mixed_top_level=True,mixed_quote_bridges=True) == quotations(nested)


def test_mixed_interruption_requires_a_closed_resumption_before_reading_the_action_as_prose():
    source = '“When I took the—" He got too carried away; the room went quiet. “I meant the small one,”'
    scan = quotations(source,interrupted_quote_beats=True,mixed_quote_bridges=True)
    assert not scan.unresolved
    assert [source[q.start:q.end] for q in scan.quotations] == [
        '“When I took the—"', '“I meant the small one,”']
    incomplete = source.removesuffix('”')
    assert not any(q.mixed_delimiters for q in
                   quotations(incomplete,interrupted_quote_beats=True,mixed_quote_bridges=True).quotations)


def test_competing_single_marks_boundary():
    turns = '“Stay,” Ada said.\n\n“Now?” Ira asked.\n\n“Please,” Ada replied.'
    for word in ("G.P.'s", "J.'s", "Inc.'s", "Ph.D.'s", "'70s", "mid-'70s"):
        for tail in ("Done.", "The U.K.'s records.", "Ira said, 'Yes.'"):
            text = f"{word} records.\n\n{turns}\n\n{tail}"
            old = quotations(text, recover_orphan_apostrophes=True)
            scan = quotations(text, recover_orphan_apostrophes=True, resolve_lexical_scope=True)
            assert scan != old and not scan.unresolved
            expected = ['“Stay,”','“Now?”','“Please,”'] + (["'Yes.'"] if tail.endswith("'") else [])
            assert [text[q.start:q.end] for q in scan.quotations if q.depth == 0] == expected


def test_abbreviations_do_not_erase_reported_nesting_or_real_stops():
    turns = '“Stay,” Ada said.\n\n“Now?” Ira asked.\n\n“Please,” Ada replied.'
    for text in (f"Jo read, 'It began.\n\n{turns}\n\nIt ended.'",
                 f"She wrote, '90s music.\n\n{turns}\n\nThen quiet.'",
                 f"Jo said, 'Listen. The R.N.'s notes.\n\n{turns}\n\nOver.'",
                 "“Wait.\n\n“Stay,” said Ada.", "“Stay, please.", "She said. 's it true?"):
        assert quotations(text,recover_orphan_apostrophes=True,resolve_lexical_scope=True) == quotations(
            text,recover_orphan_apostrophes=True)


def test_recovered_parent_keeps_inner_offsets_and_unfinished_turn():
    text = "The U.N.'s notes.\n\n“Say ‘please,’ she told me,” said Lee.\n\n“Hold on,"
    prior = quotations(text, recover_orphan_apostrophes=True)
    scan = quotations(text, recover_orphan_apostrophes=True, resolve_lexical_scope=True)
    assert [q.depth for q in scan.quotations] == [0, 1]
    assert [(q.start, q.end) for q in scan.quotations] == [(q.start, q.end) for q in prior.quotations]
    assert [u['start'] for u in scan.unresolved] == [text.index('“Hold')]


def test_mismatched_adjacent_turn_does_not_swallow_later_speech():
    text = '"Go." ‘Did you hear me?"\n\nShe nodded. "Yes."\n\nThe birds’ song faded.'
    assert quotations(text).unresolved  # Old reading remains reproducible.
    scan = quotations(text,mixed_adjacent_turns=True)
    assert not scan.unresolved
    assert [(text[q.start:q.end],q.depth,q.mixed_delimiters) for q in scan.quotations]==[
        ('"Go."',0,False),('‘Did you hear me?"',0,True),('"Yes."',0,False)]


def test_mixed_turn_requires_independent_completed_neighbors():
    for text in ['"Go." ‘He said, "Wait."\n\nI joined them.’', '"Go." ‘Stay here.’',
                 'The wind blew. ‘Is it late?"', '"Go." She paused. ‘Is it late?"']:
        assert quotations(text,mixed_adjacent_turns=True)==quotations(text)
