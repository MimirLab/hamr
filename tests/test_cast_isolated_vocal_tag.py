import pytest

from audiobook.core import Block, Document, digest
from audiobook.planner import plan


def book(source):
    return Document('The relay','text',digest(source.encode()),[Block('p',source,{})])


@pytest.mark.parametrize(('source','target','tag'), [
    ('“Please stop!” stammered Mira.','“Please stop!”','stammered Mira.'),
    ('“Nolan, stop!” stammered Mira.','“Nolan, stop!”','stammered Mira.'),
    ('“Out!” blustered Mira.','“Out!”','blustered Mira.'),
])
def test_unseeded_stammered_tag_discovers_only_the_printed_speaker(source,target,tag):
    doc=book(source)
    old=plan(doc,{'full_cast':True},rule_revision='faithful-571')
    new=plan(doc,{'full_cast':True},rule_revision='faithful-574')
    prior,=old['full_cast']['quotation_fragments']
    current,=new['full_cast']['quotation_fragments']
    assert prior['speaker'] is None and current['basis']=='explicit_reporting_clause'
    assert prior['id']==current['id'] and prior['parts']==current['parts']
    mention=current['mention']
    assert source[mention['start']:mention['end']]=='Mira'
    assert {r['label'] for r in new['full_cast']['roles']}=={'Mira','Narrator'}
    assert (target,'Mira') in [(u['text'],u['cast']['label']) for u in new['utterances']]
    assert (tag,'Narrator') in [(u['text'],u['cast']['label']) for u in new['utterances']]


@pytest.mark.parametrize('source',[
    '“Here!” The engine stammered twice.',
    '“Out!” The gale blustered.',
    '“Out!” Both blustered.',
    '“Out!” blustered the gale.',
    '“Out!” the wind blustered against the glass.',
    '“Here!” Perhaps Mira stammered.',
    '“Here!” Nobody stammered.',
    '“Mira!” Nolan heard her stammered replies.',
    '“Here!” Mira never stammered.',
    '“Here!” Mira stammered through her testimony an hour later.',
    'The sign read “Here!” Mira stammered.',
    '“Please stop!” she stammered.',
    '“Mira stammered, ‘Come back!’” said Nolan.',
    '“One?” “Two!” stammered Mira.',
    '“One!” stammered Mira. “Two!”',
    'The chapter title was “Stop!” stammered Mira.',
])
def test_legacy_ownership_and_source_evidence_survive_near_misses(source):
    doc=book(source)
    old,new=[plan(doc,{'full_cast':True},rule_revision=r) for r in ('faithful-571','faithful-574')]
    assert old['full_cast']['quotation_fragments']==new['full_cast']['quotation_fragments']
    assert old['full_cast']['roles']==new['full_cast']['roles']


def test_existing_scout_exchange_keeps_its_stronger_witness():
    lines=['“Here!” stammered Mira, holding out some empty vials at him.',
           'Nolan blinked. “Why do you have empty vials?”',
           '“I was a Boy Scout,” said Mira. “Always prepared!”']
    doc=Document('Supplies','text',digest('\n'.join(lines).encode()),[Block(str(i),s,{}) for i,s in enumerate(lines)])
    recipe={'full_cast':{'roles':{'mira':{'label':'Mira'},'nolan':{'label':'Nolan'}}}}
    old,new=[plan(doc,recipe,rule_revision=r) for r in ('faithful-571','faithful-574')]
    before,after=[p['full_cast']['quotation_fragments'][0] for p in (old,new)]
    assert before==after
    assert after['speaker']=='mira' and after['basis']=='verified_cast_report'
    assert [p['block'] for p in after['attribution_witness']['parts']]==['0','1','2']


@pytest.mark.parametrize('owner',['authored','manual'])
def test_explicit_owner_keeps_the_audio_even_with_a_named_vocal_tag(owner):
    quote='“Please stop!”'
    source=quote+' stammered Mira.'
    locator={}
    policy={'roles':{'stage':{'label':'Reviewed speaker'}}}
    if owner=='authored':
        locator['inline_semantics']=[{'kind':'speech_owner','source_start':0,'source_end':len(quote),
                                      'speaker':'stage','source':quote}]
    else:
        policy['spans']=[{'block':'p','start':0,'end':len(quote),'speaker':'stage',
                          'reason':'Reviewed ownership','expected_source_sha256':digest(quote.encode())}]
    doc=Document('The relay','text',digest(source.encode()),[Block('p',source,locator)])
    result=plan(doc,{'full_cast':policy},rule_revision='faithful-574')
    assert [(u['text'],u['cast']['speaker']) for u in result['utterances']]==[
        (quote,'stage'),('stammered Mira.','narrator')]


@pytest.mark.parametrize('seeded',[False,True])
def test_shared_given_name_keeps_source_mention_without_inventing_a_third_mira(seeded):
    lines=['“Here!” stammered Mira.']
    policy={}
    if seeded:
        policy['roles']={'east':{'label':'Mira East'},'west':{'label':'Mira West'}}
    else:
        lines+=['***','“Pass,” said Mira East.','“Go,” said Mira West.']
    doc=Document('The relay','text',digest('\n'.join(lines).encode()),
                 [Block(str(i),s,{}) for i,s in enumerate(lines)])
    result=plan(doc,{'full_cast':policy or True},rule_revision='faithful-574')
    first=result['full_cast']['quotation_fragments'][0]
    assert first['speaker'] is None and first['ambiguous_name']==['mira east','mira west']
    assert 'Mira' not in [r['label'] for r in result['full_cast']['roles']]


@pytest.mark.parametrize('seeded',[False,True])
def test_competing_long_roles_veto_exact_short_role_only_on_new_observation(seeded):
    lines=['“Here!” stammered Mira.']
    roles={'east':{'label':'Mira East'},'west':{'label':'Mira West'}}
    if seeded:
        roles['short']={'label':'Mira'}
    else:
        lines+=['***','“I have arrived,” said Mira.']
    doc=Document('The relay','text',digest('\n'.join(lines).encode()),
                 [Block(str(i),s,{}) for i,s in enumerate(lines)])
    result=plan(doc,{'full_cast':{'roles':roles}},rule_revision='faithful-574')
    short,=[r['id'] for r in result['full_cast']['roles'] if r['label']=='Mira']
    first=result['full_cast']['quotation_fragments'][0]
    assert first['speaker'] is None and first['ambiguous_name']==['mira','mira east','mira west']
    if not seeded:
        assert result['full_cast']['quotation_fragments'][1]['speaker']==short


@pytest.mark.parametrize(('source','target'),[
    ('“The lamp,” Mira stammered.','“The lamp,”'),
    ('Mira stammered, “Can you hear me?”','“Can you hear me?”'),
])
@pytest.mark.parametrize('support',['none','roster','separate_tag'])
def test_subject_first_needs_an_independent_full_name(source,target,support):
    lines=[source]
    policy={}
    if support=='roster':
        policy['roles']={'person':{'label':'Mira'}}
    if support=='separate_tag':
        lines+=['***','“I agree,” said Mira.']
    doc=Document('The relay','text',digest('\n'.join(lines).encode()),
                 [Block(str(i),s,{}) for i,s in enumerate(lines)])
    result=plan(doc,{'full_cast':policy or True},rule_revision='faithful-574')
    first=result['full_cast']['quotation_fragments'][0]
    if support=='none':
        assert first['speaker'] is None
    else:
        ident,=[r['id'] for r in result['full_cast']['roles'] if r['label']=='Mira']
        assert first['speaker']==ident and first['basis']=='explicit_reporting_clause'
        assert (target,'Mira') in [(u['text'],u['cast']['label']) for u in result['utterances']]


@pytest.mark.parametrize('word','Neither Both No-one Each One All Either None Few Several Mine This That These Those'.split())
def test_closed_class_words_never_create_a_speaker_in_either_word_order(word):
    for source in (f'“Stop!” {word} stammered.',f'“Stop!” stammered {word}.'):
        result=plan(book(source),{'full_cast':True},rule_revision='faithful-574')
        assert result['full_cast']['quotation_fragments'][0]['speaker'] is None
        assert [r['id'] for r in result['full_cast']['roles']]==['narrator']


def test_wrapped_bare_tag_through_native_txt_intake(tmp_path):
    from audiobook.intake import inspect_source

    # Synthetic control preserving the native line wrap in PDNC Anne of Green Gables Q816.
    target='"Do you have any garden rakes?"'
    source=target+' stammered\nMatthew.'
    path=tmp_path/'rakes.txt'
    path.write_text(source,encoding='utf-8')
    doc=inspect_source(path)
    old,new=[plan(doc,{'full_cast':True},rule_revision=r) for r in ('faithful-571','faithful-574')]
    assert old['full_cast']['quotation_fragments'][0]['speaker'] is None
    current=new['full_cast']['quotation_fragments'][0]
    mention=current['mention']
    assert source[mention['start']:mention['end']]=='Matthew'
    assert [(u['text'],u['cast']['label']) for u in new['utterances']]==[
        (target,'Matthew'), ('stammered Matthew.','Narrator')]


@pytest.mark.parametrize('competitors',[
    ['Bounderby','Josiah Bounderby','Mr. Bounderby'],
    ['Bounderby','Mr. Bounderby'],
    ['Bounderby','Josiah Bounderby'],
    ['Josiah Bounderby'],
    ['Bounderby','Bounderby'],
])
def test_bare_report_keeps_an_unresolved_surname_and_never_creates_an_extra_role(competitors):
    text='“Hold!” blustered Bounderby.'
    roles={f'person-{i}':{'label':name} for i,name in enumerate(competitors)}
    result=plan(book(text),{'full_cast':{'roles':roles}},rule_revision='faithful-574')
    fragment,=result['full_cast']['quotation_fragments']
    assert fragment['speaker'] is None
    mention=fragment['mention']
    assert text[mention['start']:mention['end']]=='Bounderby'
    assert {r['id'] for r in result['full_cast']['roles']}==set(roles)|{'narrator'}
    assert all(u['cast']['speaker']=='narrator' for u in result['utterances'])


def test_same_full_name_from_late_identity_discovery_vetoes_an_exact_short_role():
    source='“Stop!” stammered Mira.'
    later='“My name is Mira West,” said the guard.'
    doc=Document('The relay','text',digest((source+later).encode()),[Block('a',source,{}),Block('b',later,{})])
    result=plan(doc,{'full_cast':{'roles':{'mira':{'label':'Mira'}}}},rule_revision='faithful-574')
    first=result['full_cast']['quotation_fragments'][0]
    assert first['speaker'] is None and 'mira west' in first['ambiguous_name']


@pytest.mark.parametrize('label,short_name',[
    ('Mr. Josiah Bounderby','Josiah'),
    ('Mira Victoria de Ward','Ward'),
    ('Sir James Bartholomew Edward Smith','James'),
])
def test_long_and_titled_printed_names_preserve_competing_owner(label,short_name):
    text=f'“Stop!” stammered {short_name}.'
    roles={'short':{'label':short_name},'long':{'label':label}}
    result=plan(book(text),{'full_cast':{'roles':roles}},rule_revision='faithful-574')
    cast=result['full_cast']
    fragment,=cast['quotation_fragments']
    assert fragment['speaker'] is None and fragment['surface_label']==short_name
    assert any(row.get('candidate_roles')==['long','short'] for row in cast['unresolved'])


@pytest.mark.parametrize('group_label',['The London Ward','Mira and Ward','Mira & Ward'])
def test_group_label_does_not_turn_its_last_word_into_a_person(group_label):
    text='“Stop!” stammered Ward.'
    roles={'short':{'label':'Ward'},'whole_group':{'label':group_label}}
    fragment,=plan(book(text),{'full_cast':{'roles':roles}})['full_cast']['quotation_fragments']
    assert fragment['speaker']=='short'


def test_display_role_does_not_compete_with_source_speaker():
    text='“Stop!” blustered Ward.'
    roles={'short':{'label':'Ward'},'screen':{'label':'Mira Victoria de Ward','voice':'cast:hal-9000','displayed_spans':[]}}
    doc=book(text)
    fragment,=plan(doc,{'full_cast':{'source_sha256':doc.source_sha256,'roles':roles}})['full_cast']['quotation_fragments']
    assert fragment['speaker']=='short'


def test_default_named_vocal_reporting_preserves_the_narrator_tag():
    result = plan(book('“Wait!” stammered Matthew.'), {'full_cast': True})
    fragment, = result['full_cast']['quotation_fragments']
    assert fragment['speaker'] is not None
    assert [(u['text'], u['cast']['label']) for u in result['utterances']] == [('“Wait!”', 'Matthew'), ('stammered Matthew.', 'Narrator')]
