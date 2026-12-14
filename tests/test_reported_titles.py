import pytest
from audiobook.dialogue_declared_names import titled_readers


def links(c):
    offsets = list(c['blocks'].values())
    text = {k:c['src'][v:end].rstrip('\n') for (k,v),end in zip(c['blocks'].items(),offsets[1:]+[len(c['src'])])}
    roles = {r['id']:r for r in c['roles']}
    out = {}
    for u,v,link in titled_readers(roles,c['qs'],c['scenes'],text,set()):
        spans = [(c['blocks'][p['block']]+p['start'],c['blocks'][p['block']]+p['end'])
                 for p in link['evidence']]
        out[u] = dict(reader=v,forms=spans[:2],local=spans[2:])
    return out


def story(extra=''):
    blocks = ['Captain Tim Greer disembarked.', 'Later, Captain Greer returned.',
              'Greer inspected the crew.', 'Greer took the wheel.', '“Time,” the captain called.', extra]
    src = '\n'.join(blocks)
    return dict(src=src, blocks={str(i):len('\n'.join(blocks[:i]))+bool(i) for i in range(len(blocks))},
                scenes={str(i):int(i>=2) for i in range(len(blocks))},
                roles=[dict(id='g', label='Greer'), dict(id='known', label='the captain', scope_scene=1),
                       dict(id='distant',label='the captain',scope_scene=2)],
                qs=[dict(scene=1, speaker='known', parts=[dict(block='4',start=0,end=7)])])


def test_repeated_title_and_local_surname():
    c = story()
    link = links(c)
    assert set(link)=={'known'}
    assert link['known']['reader']=='g'
    assert [c['src'][i:j] for i,j in link['known']['forms']]==['Captain Tim Greer','Captain Greer']
    assert [c['src'][i:j] for i,j in link['known']['local']]==['Greer','Greer']


@pytest.mark.parametrize('extra',['Captain Saul arrived.', 'A new captain', 'Both captains', 'another captain'])
def test_competing_title(extra):
    assert not links(story(extra))


@pytest.mark.parametrize('change',['one_observation','quoted','wrong_scene','user','homonym','reader_alias','scoped'])
def test_reject_ambiguous_or_protected(change):
    c = story()
    if change=='one_observation':
        c['src']=c['src'].replace('Captain Tim','Mister  Tim')
    if change=='quoted':
        c['qs'].append(dict(speaker=None, parts=[dict(block='2',start=0,end=25)]))
    if change=='wrong_scene':
        c['scenes']['3']=2
    if change=='user':
        c['qs'][0]['basis']='manual'
    if change=='homonym':
        c['roles'].append(dict(id='g2',label='Greer'))
    if change=='reader_alias':
        c['roles'][1]['aliases']=['another name']
    if change=='scoped':
        c['roles'][0]['scope_scene']=1
    assert not links(c)


@pytest.mark.parametrize('extra',[
    'Greer turned to the captain.', 'The captain addressed Greer.',
    'Greer retired. His successor took charge.', 'Martin Greer took command.',
    '“Come here,” said the captain to Greer.',
])
def test_title_does_not_collapse_distinct_holders(extra):
    assert not links(story(extra))


@pytest.mark.parametrize('words, separate',[
    ('Stop, Greer!', True), ('Wait, Greer, you have my keys!', True),
    ('I, Greer, take responsibility.', False), ('The officer, Greer, signed it.', False),
    ('She shouted ‘Go, Greer!’ loudly.', False), ('Greer, sir.', False),
])
def test_distinguish_a_listener_from_a_mentioned_name(words, separate):
    c = story('Yet Greer continued.')
    c['src'] = c['src'].replace('Time,',words)
    c['qs'][0]['parts'][0]['end'] = len(words)+2
    c['blocks']['5'] += len(words)-5
    assert bool(links(c)) is not separate
