"""Identity boundary regressions inherited from the saved Full Cast rules."""
import pytest

from audiobook import cast_analysis, dialogue_context
from audiobook.core import Block, Document
from audiobook.dialogue_identity import for_rules
from audiobook.full_cast import Analysis
from audiobook.planner import plan


@pytest.mark.parametrize('line,expected',[
    ('And I do envy him, Mira. In one respect he wins.', 'm'),
    ('I saw her, Jon. She left.', 'j'),
    ('I saw her, Mira. She left.', 'm'),
    ('I met Mira. I could see her.', None),
    ('My name is Mira. I could see him.', None),
    ('She said “I saw him, Mira. Then I left.”', None),
    ('I saw her, Lane. She left.', None),
])
def test_interior_listener_is_only_a_hint_for_a_unique_person(line,expected):
    names = {'Mira':'m','Jon':'j','Mr Lane':'x','Dr Lane':'y'}
    assert dialogue_context.addressed_role(line,names,interior_sentence=True)==expected
    assert dialogue_context.addressed_role(line,names) is None


def test_continuation_cannot_reintroduce_a_filtered_viewpoint():
    text = '“Go,” Ada said. “Go now.”'
    start = text.index('“',1)
    quotes = [{'start':a,'end':b,'bare':True,'fragment':{
        'id':str(i),'scene':1,'speaker':owner,'basis':'explicit_reporting_clause'}}
        for i,(a,b,owner) in enumerate([(0,5,'hidden'),(start,len(text),None)])]
    reports = {'0':{'actor':'Ada','verb':'said','reporting_start':6,'reporting_end':start-1,
                    'block':'b','mention_start':6,'mention_end':9}}
    def resolve(**roles):
        return dialogue_context.resolve_scene(text,quotes,[(Block('b',text,{}),0,len(text))],roles,reports)
    assert resolve(other={'label':'Mira'})=={}
    assert resolve(other={'label':'Mira'},hidden={'label':'Ada'})


def source_turns(lines,roles,revision=450):
    doc = Document('Arrival','text','scene',[Block(str(i),line,{}) for i,line in enumerate(lines)])
    analysis = Analysis(doc,{'roles':{k:{'label':v} for k,v in roles.items()}},
                        identity_revision=revision,defer_role_merges=True)
    return analysis.discovery['quotation_fragments'],{q['id'] for q in cast_analysis.targets(analysis)}


@pytest.mark.parametrize('actor,listener',[('Mrs. Lane','Jon'),('Jon','Mira'),('Lara','Jon')])
def test_named_turn_and_the_named_listeners_response_resolve_the_pronoun_before_inference(actor,listener):
    pronoun = 'he' if actor=='Jon' else 'she'
    lines = [f'The door opened; and {actor} turned to\n{listener}.',
             f'“Take the letter,” {pronoun} said; and {listener} stood up.']
    roles = {'a':actor,'b':listener}
    (old,),pending = source_turns(lines,roles,449)
    assert old['id'] in pending
    (current,),pending = source_turns(lines,roles)
    assert current['speaker']=='a' and current['basis']=='cast_exchange' and not pending
    parts = current['attribution_witness']['parts']
    assert {p['block'] for p in parts}=={'0','1'}
    assert any(listener+' stood up' in lines[int(p['block'])][p['start']:p['end']] for p in parts)


@pytest.mark.parametrize('prior,reply',[
    ('Mrs. Lane turned to Mira.','she said; and Jon nodded.'),
    ('Mrs. Lane turned to Jon.','he said; and Jon nodded.'),
    ('Mrs. Lane turned to Jon.','she said; and Jon laughed at Mira.'),
    ('Jon watched Mrs. Lane turn to him.','she said; and Jon nodded.'),
    ('Mrs. Lane turned to Jon. Mira arrived.','she said; and Jon nodded.')])
def test_motion_by_itself_is_not_a_reporting_witness(prior,reply):
    (fragment,),_ = source_turns([prior,'“Take the letter,” '+reply],{'a':'Mrs. Lane','b':'Jon','c':'Mira'})
    assert fragment.get('basis')!='cast_exchange'


@pytest.mark.parametrize('first,prompt,answer,expected',[
    ('I think he’ll take the silver key.','Say it to me.','I said you’d take the silver key.',True),
    ('We meet at the lighthouse.','What did you say?','I said we meet at the lighthouse.',True),
    ('We meet at the lighthouse.','Who is in charge?','I said we meet at the lighthouse.',False),
    ('We meet at the lighthouse.','Repeat that.','I said they meet at the lighthouse.',False),
    ('We meet at the lighthouse.','Repeat it.','I said we never meet at the lighthouse.',False),
    ('We meet at the lighthouse.','Say it again.','You said we meet at the lighthouse.',False)])
def test_only_a_witnessed_restatement_strengthens_alternation(first,prompt,answer,expected):
    for actor,listener in [('Lara','Jon'),('Jon','Lara')]:
        lines = [f'“Listen,” {actor} said. “{first}”',f'“{prompt}”',f'“{answer}”',f'“I see,” {listener} said.']
        roles = {'one':'Lara','two':'Jon'}
        old,prior = source_turns(lines,roles,449)
        current,pending = source_turns(lines,roles)
        assert old[3]['id'] in prior and current[3]['speaker']==old[0]['speaker']
        assert (current[3]['id'] not in pending)==expected
        assert current[2]['id'] in pending


@pytest.mark.parametrize('tag,clipped',[('said her aunt','said he'),('asked her mother','asked he'),
                                        ('replied here','replied he'),('said wearily','said we')])
def test_partial_pronoun_cannot_discard_a_resolved_turn(tag,clipped):
    text = f'“Will you come?” {tag}. “We can wait.”'
    doc = Document('Visit','text','scene',[Block('b',text,{})])
    for revision in (450,451):
        analysis = Analysis(doc,{'roles':{'a':{'label':'Mira'}}},identity_revision=revision,
                            defer_role_merges=True)
        first = analysis.discovery['quotation_fragments'][0]
        assert first['speaker'] is None
        reports = first.get('reporting_parts',[])
        assert [text[p['start']:p['end']] for p in reports]==([clipped] if revision==450 else [])
        # Exercise the ordinary projection with the independently resolved quote.
        spans = analysis.discovery['spans'].setdefault('b',[])
        spans.append({**first['parts'][0],'basis':'enhanced_cast','speaker':'a','turn':first['id']})
        spans.extend({**p,'speaker':'narrator','basis':'reporting_clause'} for p in reports)
        analysis.prepare(doc.blocks[0],text)
        assert bool(analysis.fallbacks)==(revision==450)
        if revision==451:
            assert analysis.projected['b'][0]['speaker']=='a'
            assert analysis.projected['b'][1]['speaker']=='narrator'


@pytest.mark.parametrize('tag',['said he','said he quietly','replied she','asked they','said we'])
def test_whole_reporting_pronouns_keep_the_narrator_tag(tag):
    line = f'“Try again,” {tag}.'
    (fragment,),_ = source_turns([line],{},for_rules('faithful-581'))
    part, = fragment['reporting_parts']
    assert line[part['start']:part['end']]==tag+'.'


@pytest.mark.parametrize('bare,title,first',[
    ('Haven','Mrs. Haven',True),('Fern','Mr. Fern',False),('River','Dr River',True)])
def test_separately_coordinated_names_prevent_a_false_family_link(bare,title,first):
    left,right = (bare,title) if first else (title,bare)
    blocks = [Block('a',f'{left} and {right} boarded the train.',{}),
              Block('b',f'“Wait,” said {bare}.',{}),Block('c',f'“What?” said {title}.',{})]
    def discover(revision,answers):
        return Analysis(Document('Boarding','text','source',blocks),{},identity=answers,
                        identity_revision=revision).discovery
    old = discover(451,{})
    question, = [q for q in old['identity_questions'] if q['kind']=='alias']
    answer = {question['id']:{'link':'yes'}}
    assert len({q['speaker'] for q in discover(451,answer)['quotation_fragments']})==1
    new = discover(452,answer)
    assert not new['identity_questions']
    assert len({q['speaker'] for q in new['quotation_fragments']})==2
    blocks[0] = Block('a',f'{title} sat down and {bare} left hours later.',{})
    assert discover(452,{})['identity_questions']


def test_repeated_title_or_surname_substring_cannot_veto_a_single_bearer():
    from audiobook.character_review import shared_surname

    assert not shared_surname('Dr. Sands and Dr. Sands', 'sands', 'Dr. Sands')
    assert not shared_surname('Mrs. Reed and Reedley', 'reed', 'Mrs. Reed')
    assert not shared_surname('Mia Reed and Reed', 'reed', 'Mia Reed')


@pytest.mark.parametrize('actor,listener,action',[
    ('Mira','Jon','laying aside her book'),('Jon','Mira','setting down his cup'),
    ('Lara','Jon','putting\naway her papers')])
def test_same_paragraph_action_and_distinct_vocative(actor,listener,action):
    line = f'“Take it,” murmured {actor}, {action}. “I have doubts, {listener}. Do you agree?”'
    roles = {'a':actor,'b':listener}
    (_,before),pending = source_turns([line],roles,452)
    assert before['id'] in pending
    (first,second),pending = source_turns([line],roles,453)
    assert first['speaker']==second['speaker']=='a' and not pending
    assert second['attribution_witness']['parts'][0]['block']=='0'


@pytest.mark.parametrize('beat,tail',[
    ('setting down her cup.', '“I have doubts, Mira. Do you agree?”'),
    ('handing Jon her cup.', '“I have doubts, Jon. Do you agree?”'),
    ('setting down her cup.', '“I have doubts, Jon. Do you agree?” asked Tomas.'),
    ('setting down her cup.', '“I have doubts, Jon. Do you agree?” said Jon.'),
    ('setting down her cup.', '“I have doubts, Tess. Do you agree?”'),
    ('setting down her cup.', '“I have doubts. Do you agree?”'),
    ('setting down her cup. Jon turned away.', '“I have doubts, Jon. Do you agree?”'),
    ('setting down her cup.', None)])
def test_physical_action_does_not_override_a_handoff_or_scene(beat,tail):
    lead = f'“Take it,” murmured Mira, {beat}'
    lines = [lead+' '+tail] if tail else [lead,'***','“I have doubts, Jon. Do you agree?”']
    roles = {'a':'Mira','b':'Jon','c':'Tomas'}
    old,_ = source_turns(lines,roles,452)
    new,_ = source_turns(lines,roles,453)
    assert [q['speaker'] for q in new]==[q['speaker'] for q in old]
    if tail and tail.endswith('asked Tomas.'):
        assert new[-1]['speaker']=='c'


@pytest.mark.parametrize('action',['folding it up','putting it away','setting it\ndown'])
def test_established_title_does_not_absorb_a_reporters_action(action):
    lines = ['“Over here,” said the Grey Knight.', f'“Done,” said the Grey Knight {action}.']
    doc = Document('Visit','text','edition',[Block(str(i),text,{}) for i,text in enumerate(lines)])
    def reading(version):
        return plan(doc,{'full_cast':True},rule_revision=version)['full_cast']['quotation_fragments']
    old = reading('faithful-583')
    current = plan(doc,{'full_cast':True})['full_cast']['quotation_fragments']
    assert old[0]['speaker']!=old[1]['speaker']
    assert current[0]['speaker']==current[1]['speaker'] and current[0]['speaker']
    part = current[1]['mention']
    assert lines[1][part['start']:part['end']]=='the Grey Knight'
    assert old[1]['parts']==current[1]['parts']


@pytest.mark.parametrize('lines',[
    ['“Yes,” said the Grey Knight folding it up.'],
    ['“Wait,” said the Grey Knight.', '“Yes,” said the Grey Knight carrying the shield.'],
    ['“Wait,” said the Grey Knight.', '“Yes,” said the Grey Knight carrying it proudly.'],
])
def test_title_collision_does_not_strip_unverified_descriptions(lines):
    doc = Document('Visit','text','edition',[Block(str(i),text,{}) for i,text in enumerate(lines)])
    previous = plan(doc,{'full_cast':True},rule_revision='faithful-583')
    assert plan(doc,{'full_cast':True})['full_cast']['quotation_fragments']==previous['full_cast']['quotation_fragments']


def report_plan(lines,version=None,roles=None):
    doc=Document('Visit','text','edition',[Block(str(i),text,{}) for i,text in enumerate(lines)])
    return plan(doc,{'full_cast':{'roles':roles} if roles else True},**({'rule_revision':version} if version else {}))


@pytest.mark.parametrize('actions',[
    ['folding it up']*2, ['folding it up','folding it down','folding it up'],
    ['folding it up','putting it away','folding it up'],['setting them aside']*3,
    ['folding it up','folding it\ndown'],
])
def test_consistent_action_reports_keep_the_established_owner(actions):
    title='the Grey Knight'
    lines=[f'“Here,” said {title}.',*(f'“Now,” said {title} {a}.' for a in actions)]
    old=report_plan(lines,'faithful-584')
    current=report_plan(lines)
    turns=current['full_cast']['quotation_fragments']
    assert len({x['speaker']for x in old['full_cast']['quotation_fragments']})>1
    assert len(turns)==len(lines) and {v['speaker']for v in turns}=={turns[0]['speaker']}
    for line,v in zip(lines,turns,strict=True):
        m=v['mention']
        assert line[m['start']:m['end']]==title
    assert [x['text'] for x in old['utterances']]==[x['text'] for x in current['utterances']]
    for u in current['utterances']:
        assert u['cast']['speaker']==('narrator' if 'said' in u['text'] else turns[0]['speaker'])


@pytest.mark.parametrize('conflict',[0,1,2])
def test_conflicting_manner_is_sticky_in_every_order(conflict):
    actions=['folding it up','folding it down']
    actions.insert(conflict,'folding it slowly')
    lines=['“Here,” said the Amber Knight.',*(f'“Now,” said the Amber Knight {a}.' for a in actions)]
    turns=report_plan(lines)['full_cast']['quotation_fragments']
    assert turns==report_plan(lines,'faithful-584')['full_cast']['quotation_fragments']
    assert all(t['speaker']!=turns[0]['speaker'] for t in turns[1:])


def test_repeated_actions_distinguish_two_titles_and_never_take_a_fixed_label():
    lines=[f'“Come,” said the {title} Knight.' for title in ('Grey','Gold')]
    lines.extend(f'“Wait,” said the {title} Knight folding it up.' for title in ['Gold','Grey']*2)
    a,b,c,d,e,f=report_plan(lines)['full_cast']['quotation_fragments']
    assert a['speaker']==d['speaker']==f['speaker']!=b['speaker']==c['speaker']==e['speaker']
    roles={'held':{'label':'the Grey Knight folding it'}}
    held = report_plan(lines,roles=roles)["full_cast"]["quotation_fragments"]
    prior = report_plan(lines,"faithful-584",roles)["full_cast"]["quotation_fragments"]
    assert [held[i] for i in (0,3,5)] == [prior[i] for i in (0,3,5)]
    assert held[1]["speaker"] == held[2]["speaker"] == held[4]["speaker"]


@pytest.mark.parametrize('boundary',['***','“Wait,” said the Red Knight.'])
def test_no_inherited_title_for_another_scene_or_different_subject(boundary):
    subject='Grey' if boundary=='***' else 'Blue'
    lines=['“Come,” said the Grey Knight.',boundary]+[f'“Now,” said the {subject} Knight folding it up.']*2
    q=report_plan(lines)['full_cast']['quotation_fragments']
    assert q[0]['speaker']!=q[-1]['speaker']
    assert q==report_plan(lines,'faithful-584')['full_cast']['quotation_fragments']


def test_title_recovery_keeps_a_manual_line_and_its_report_separate():
    from audiobook.core import digest

    lines = ['“Here,” said the Grey Knight.', '“Take it,” said the Grey Knight folding it up.',
             '“Go,” said the Grey Knight folding it up.']
    doc = Document('Visit','text','edition',[Block(str(i),text,{}) for i,text in enumerate(lines)])
    cfg = {'roles':{'other':{'label':'Alden'}},'source_sha256':'edition',
           'spans':[{'block':'1','start':0,'end':10,'speaker':'other','reason':'Editor decision',
                     'expected_source_sha256':digest(lines[1][:10].encode())}]}
    current = plan(doc,{'full_cast':cfg})
    owners = [u['cast']['speaker'] for u in current['utterances']]
    assert owners == [owners[0],'narrator','other','narrator',owners[0],'narrator']
    assert owners[0] not in ('other','narrator')


def test_competing_alias_blocks_repeated_title_recovery():
    from audiobook.dialogue_analysis import separate_reporting_manner

    subject = 'the Amber Knight'
    title = subject+' folding it'
    roles = {'a':{'label':subject,'scope_scene':1}, 'b':{'label':title,'scope_scene':1},
             'c':{'label':'Alden','aliases':[subject],'scope_scene':1}}
    blocks = {i:Block(i,label,{}) for i,label in enumerate((subject,title+' up.',title+' down.'))}
    turns = {i:{'scene':1,'speaker':'b' if i else 'a','basis':'explicit_reporting_clause',
                'mention':{'block':i,'start':0,'end':len(title if i else subject)}} for i in blocks}
    separate_reporting_manner(turns,roles,{},[],{(subject.casefold(),1):'a'},blocks,set(),'edition',
                              reported_actions=True,consistent_reports=True)
    assert [row['speaker'] for row in turns.values()]==['a','b','b']
