"""Exercise final readers with checked source windows and independent turn evidence."""
from types import SimpleNamespace

import pytest

from audiobook import cast_analysis, planner
from audiobook.core import Block, Document, digest, key
from audiobook.dialogue_identity import for_rules
from audiobook.full_cast import Analysis


def test_opening_a_parent_does_not_shuffle_later_batches():
    def part(i):
        return dict(block="a",start=i,end=i+1)
    source = SimpleNamespace(block_order={"a":0}, discovery={"recovered_parents":[(part(2), part(8))]})

    def batch(ids):
        targets = [{"parts":[part(i)]} for i in ids]
        return [[item["parts"][0]["start"] for item in batch]
                for batch in cast_analysis.attribution_batches(source, targets, 4)]

    # A group of seven newly visible turns takes the place of one old target.
    assert batch(range(15)) == [[0,1], [2,3,4,5], [6,7,8], [9], [10,11,12,13], [14]]
    # When the parent is a first-person reading, it needs no model call.
    assert batch([0,1,9,10,11,12,13,14]) == [[0,1], [9], [10,11,12,13], [14]]
    source.discovery.clear()
    assert batch(range(6)) == [[0,1,2,3], [4,5]]


def cast(text, *, reader=None, revision=planner.RULES, changed=False, reviewed=False,
         profile=None, rival='paul', narrow=False, lead=None, after=None):
    paragraphs = ['“I see,” said Alice.', '“Lights!” said Mara.', text,
                  '“Here?” said Mara.', '“A boat,” said Alice.', '“We have time,” said Paul.']
    if after:
        paragraphs[3] = after
    if lead:
        paragraphs[1] += ' ' + lead
        paragraphs[4] = '“Time to go,” I said.'
    doc = Document('The lighthouse', 'text', 'night-watch',
                   [Block(str(i),v,{}) for i,v in enumerate(paragraphs)])
    config = {'roles':{name.lower():{'label':name} for name in ('Alice','Mara','Paul')}}
    analysis = Analysis(doc,config, shared_speech=True,identity_revision=for_rules(revision))
    targets = [t for t in cast_analysis.targets(analysis) if t['parts'][0]['block']=='2']
    assert targets and all(t['speaker'] is None for t in targets)
    review = {'proposed_speaker':reader or 'alice', 'reviewed_speaker':reader or rival,
              'verdict':'tentative' if reader else 'conflict'}
    choices = {t['id']:dict(parts=t['proof'], speaker=reader,request_sha256='test',
                             attribution_review=review) for t in targets}
    end = targets[0]['parts'][0]['end'] if narrow else len(text)
    part = dict(block='2',start=0,end=end,
                visible_sha256=digest(('revised' if changed else text[:end]).encode()))
    data = dict(revision=cast_analysis.REVISION,profile=profile, source_sha256=doc.source_sha256,
                runs=[dict(request_sha256='test', targets=list(choices), source=[part])],
                decisions=choices, proposals={k:{'speaker':review['proposed_speaker']} for k in choices},
                oversized=[])
    if after and not narrow:
        data['runs'][0]['source'].append(dict(block='3',start=0,end=len(after),
                                              visible_sha256=digest(after.encode())))
    config.update(analysis={**data, 'sha256':key(data)},source_sha256=doc.source_sha256)
    if reviewed:
        p = targets[0]['parts'][0]
        config['spans'] = [dict(**p, speaker='mara',reviewed=True,reason='Approved reading',
                                expected_source_sha256=digest(text[p['start']:p['end']].encode()))]
    plan = planner.plan(doc,{'full_cast':config},rule_revision=revision)
    rows = [q for q in plan['full_cast']['quotation_fragments'] if q['id'] in choices]
    readings = [u['cast']['speaker'] for u in plan['utterances']
                if any(p['block']=='2' for p in u['cast']['reading_parts'])]
    return rows,readings


@pytest.mark.parametrize('text',['“Ready!” cried both sailors.', '“Now?” they both asked.'])
def test_collective_reply_cannot_be_claimed_by_one_tentative_reader(text):
    assert cast(text,reader='paul',revision='faithful-587')[1][0]=='paul'
    assert cast(text,reader='paul')[1]==['narrator']


def test_exact_reporting_subject_and_continuation():
    rows,readings = cast('“Go,” interjected Alice. “Now!”')
    assert readings==['alice','narrator','alice']
    assert [r['attribution_witness']['basis'] for r in rows]==['report_subject','continued_report']
    assert rows[0]['attribution_witness']['parts'][0]['visible_sha256']==digest(b'Alice')


def test_only_a_named_report_in_the_verified_window_can_supply_the_actor():
    text = '“Go,” interjected Alice.'
    for options in ({'changed':True},{'narrow':True}):
        assert cast(text,**options)[1]==['narrator']
    assert cast(text,reviewed=True)[1]==['mara','narrator']
    assert cast('“Go,” interjected Alice and Paul.')[1]==['narrator']


def test_action_requires_corroboration_and_cannot_overturn_an_existing_reader():
    text='Then Alice nodded. “Go.”'
    assert cast(text)[1]==['narrator','alice']
    assert cast(text,reader='paul')[1]==['narrator','paul']
    assert cast('Then Mara nodded. “Go.”')[1]==['narrator']


@pytest.mark.parametrize('profile',['bonsai-9b-vulkan','bonsai-27b-vulkan'])
def test_conflict_uses_independent_anchors_only_on_checked_profiles(profile,monkeypatch):
    text='“Ready?”'
    assert cast(text)[1]==['narrator']
    assert cast(text,profile={'profile':'other'})[1]==['narrator']
    # The tiny paragraph sample alone has insufficient support. Vary just the score.
    assert cast(text,profile={'profile':profile})[1]==['narrator']
    from audiobook import dialogue_conflicts
    monkeypatch.setattr(dialogue_conflicts, 'score', lambda row, weights: .99 if row['proposal'] else .01)
    rows,readings = cast(text,profile={'profile':profile})
    assert readings==['alice']
    assert rows[0]['attribution_witness']['basis']=='corroborated_conflict'
    assert cast(text,profile={'profile':profile},reviewed=True)[1]==['mara']


@pytest.mark.parametrize('lead, reader', [
    ('I called after him.', 'narrator'),
    ('I spoke to her.', 'narrator'),
    ('I talked to their retreating figures.', 'narrator'),
    ('She called after him.', 'paul'),
    ('I listened to her.', 'paul'),
    ('I never spoke to her.', 'paul'),
    ('I called after him. He stopped.', 'paul'),
])
def test_unwitnessed_proposal_after_first_person_address(lead,reader):
    _,readings = cast('“But we can help.”',reader='paul',lead=lead)
    assert readings==[reader]


@pytest.mark.parametrize('profile',['9B','27B'])
@pytest.mark.parametrize('full,reduced',[(.92,.88),(.89,.96)])
def test_neither_score_can_establish_a_reader_on_its_own(profile, full, reduced):
    from audiobook.dialogue_conflicts import Conflict, local_choice

    turn = SimpleNamespace(reader=None, blocked=False, choices=('a','b'))
    clue = Conflict('question',turn.choices,'earlier','a')
    scores = {'all':{'a':full},'noSupport':{'a':reduced}}
    row = (2,turn,clue,scores,None,(0,'a'),(4,'a'),None)
    assert local_choice(profile,{'a':'Jo','b':'Nico'},row) is None


def test_retrospective_speech_needs_an_immediate_verified_stop():
    text = '“There is a ship out there.”'
    stop = 'Mara had been talking in a whisper. Now she paused.'
    rows,readers = cast(text,reader='paul',after=stop)
    assert readers==['mara']
    witness, = rows[0]['attribution_witness']['parts']
    assert witness['block']=='3' and witness['visible_sha256']==digest(stop[:-1].encode())
    assert cast(text,reader='paul',after=stop,revision='faithful-590')[1]==['paul']
    assert cast(text,reader='paul',after=stop,narrow=True)[1]==['paul']
    assert cast(text,reader='paul',after=stop.replace('Mara','Alice'),reviewed=True)[1]==['mara']
    for other in ('Mara had been talking yesterday. Now she paused.', 'Mara paused.',
                  'Mara finished speaking to Alice.', 'Mara had been talking in a whisper. Paul paused.'):
        assert cast(text,reader='paul',after=other)[1]==['paul']


def test_wrap_in_one_prompt_does_not_disable_recovery_in_another(tmp_path):
    from audiobook.intake import inspect_source

    source = tmp_path/'voyage.txt'
    source.write_text('\n\n'.join(['“I see,” said Alice.', '“Here,” said Mara.',
        'The lamp was\nflickering.', '“How much longer?”', 'Mara finished speaking.',
        'The distant lighthouse shone brightly. '*3, 'The waves broke upon the rocks. '*4,
        '“The tide will turn at noon.”', 'Alice finished speaking.']),encoding='utf-8')
    doc = inspect_source(source)
    analysis = Analysis(doc,{},shared_speech=True,identity_revision=for_rules(planner.RULES))
    passages = cast_analysis.Passages(analysis)
    first,second = cast_analysis.targets(analysis)
    runs,choices = [],{}
    for target in (first,second):
        *_,evidence = passages.evidence([target],60,2048)
        request = key(evidence)
        runs.append(dict(targets=[target['id']],source=evidence,request_sha256=request))
        choices[target['id']] = dict(parts=target['proof'],speaker=None,request_sha256=request,
            attribution_review=dict(verdict='unclear',proposed_speaker=None,reviewed_speaker=None))
    assert doc.blocks[2].id in {p['block'] for p in runs[0]['source']}
    assert not {p['block'] for p in runs[0]['source']} & {p['block'] for p in runs[1]['source']}
    receipt = dict(revision=cast_analysis.REVISION,identity={},profile={},source_sha256=doc.source_sha256,
                   runs=runs,decisions=choices,oversized=[])

    def readers(rule):
        policy = dict(full_cast=dict(analysis={**receipt,'sha256':key(receipt)},source_sha256=doc.source_sha256))
        result = planner.plan(doc,policy,rule_revision=rule)
        return [u['cast']['label'] for u in result['utterances'] if u['text'].startswith('“')][-2:]

    assert readers('faithful-592')==['Narrator','Narrator']
    assert readers(planner.RULES)==['Mara','Alice']
    # A corrupt window is still a veto, even when both model answers abstained.
    runs[0]['source'][0]['visible_sha256'] = digest(b'wrong')
    assert readers(planner.RULES)==['Narrator','Narrator']
