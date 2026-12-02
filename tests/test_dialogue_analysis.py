from audiobook.dialogue_analysis import quotations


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


def test_a_closed_curly_single_quote_is_preserved_by_malformed_quote_recovery():
    source = 'Mira said, "He wrote ‘em’ in the margin. “That was the whole message,” he said."'
    before = quotations(source,recover_orphan_apostrophes=True)
    assert not before.unresolved and [row.depth for row in before.quotations] == [0,1,1]
    assert quotations(source,recover_orphan_apostrophes=True,inline_mixed_closer=True) == before


def test_matching_outer_delimiter_can_close_a_nested_mixed_single_quote():
    source = "\"Did you say ‘Try the latch?'\" asked Ada."
    prior = quotations(source)
    current = quotations(source,mixed_nested_single=True)
    outer,inner = current.quotations
    assert prior.unresolved and not current.unresolved
    assert source[outer.start:outer.end] == "\"Did you say ‘Try the latch?'\""
    assert source[inner.start:inner.end] == "‘Try the latch?'"
    assert inner.parent_start==outer.start and inner.mixed_delimiters
    assert not outer.mixed_delimiters


def test_an_elided_because_does_not_nest_the_following_exchange():
    from audiobook.core import Block, Document
    from audiobook.planner import plan

    lines = ["I went early 'cause it was getting dark.",'“Did you see the lamp?” asked Mira.',
             '"I did,” said Ari.']
    document = Document('The lamp','text','edition',[Block(str(i),line,{}) for i,line in enumerate(lines)])
    old = plan(document,{'full_cast':True},rule_revision='faithful-201')['full_cast']
    current = plan(document,{'full_cast':True})['full_cast']
    voices = {row['id']:row['label'] for row in current['roles']}
    assert not old['quotation_fragments']
    assert [voices[row['speaker']] for row in current['quotation_fragments']] == ['Mira','Ari']
    closed = "Ari said, 'Cause and effect are related.'"
    assert quotations(closed,recover_orphan_apostrophes=True,orphan_cause_elision=True) == quotations(closed)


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
                              repeated_word_reports=True)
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


def test_printed_thought_reports_preserve_words_without_creating_actor_dialogue(tmp_path):
    from audiobook import cast_analysis, cast_evidence, full_cast
    from audiobook.core import digest
    from audiobook.dialogue_identity import for_rules
    from audiobook.intake import inspect_source
    from audiobook.planner import plan
    from audiobook.pronunciation import words

    text = ('“She shouldn’t say that,” thought Mrs. Lake. “I must try to help her.”\n\n'
            '“Perhaps when we are both old …” she would think wistfully.\n\n'
            'Mira thought to herself, “I will go now.”\n\n'
            '“Good morning,” thought Mira. “Hello,” Mira said to herself.\n\n'
            'Mira thought aloud, “That is strange.”\n\n'
            '“Stay here,” said Oliver. He thought.\n\n'
            '“You know what I mean?” Mira asked.\n\n'
            'Mira said what she thought, “We should leave.”\n\n'
            '“Enough.” He thought.')
    path = tmp_path/'thought-and-speech.txt'
    path.write_text(text,encoding='utf-8')
    document = inspect_source(path)
    current = plan(document,{'full_cast':{}})
    earlier = plan(document,{'full_cast':{}},rule_revision='faithful-185')
    fragments = current['full_cast']['quotation_fragments']
    assert [row['parts'] for row in fragments]==[row['parts'] for row in earlier['full_cast']['quotation_fragments']]
    assert [row.get('narrative_use',{}).get('kind') for row in fragments]==['private_thought']*5+[None]*6
    analysis = full_cast.Analysis(document,{},identity_revision=for_rules(current['rule_revision']),shared_speech=True)
    assert not {row['id'] for row in fragments[:5]} & {row['id'] for row in cast_analysis.targets(analysis)}
    for row in fragments[:5]:
        clause = row['narrative_use']
        part = clause['source']
        report = analysis.blocks[part['block']].source[part['start']:part['end']]
        assert 'think' in report or 'thought' in report
        assert clause['visible_sha256']==digest(report.encode())
        assert row['speaker'] is None
    for row in (fragments[5],fragments[7],fragments[8]):
        assert row['speaker'] and row['kind']=='dialogue'
    _,evidence = cast_evidence.scan(analysis,True,verify_ownership=True)
    thought = next(row for row in evidence if row['source']['text'].startswith('“She shouldn’t'))
    assert thought['speech']==[]
    assert [word for u in current['utterances'] for word in words(u['text'])]==[
        word for u in earlier['utterances'] for word in words(u['text'])]


def test_thought_report_crosses_a_native_line_wrap_within_its_paragraph():
    from audiobook.core import Block, Document, digest
    from audiobook.planner import plan

    lines = ('“I should know better,”','thought Mira.','“Please wait for me,” said Mira.')
    for shift in (0,20):
        blocks = [Block(f'b{i}',line,{'format':'pdf','page':1,'line':i+1,
                  'rect':[54+(shift if i==1 else 0),720-i*14,410,731-i*14]})
                  for i,line in enumerate(lines)]
        reading = plan(Document('Thought and speech','pdf','a'*64,blocks),{'full_cast':{}})
        thought,speech = reading['full_cast']['quotation_fragments']
        assert speech['speaker'] and speech['kind']=='dialogue'
        if shift:
            assert 'narrative_use' not in thought
        else:
            use = thought['narrative_use']
            assert use['kind']=='private_thought' and thought['speaker'] is None
            assert [part['block'] for part in use['parts']]==['b0','b1']
            assert use['visible_sha256']==digest('\n\n'.join(lines[:2]).encode())
