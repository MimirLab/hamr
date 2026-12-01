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
