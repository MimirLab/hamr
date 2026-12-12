"""Software invariants for opt-in speaker comparison. Native outcomes belong to research."""
from contextlib import ExitStack, contextmanager
import json
import math
from types import SimpleNamespace

import pytest

from audiobook import cast_analysis, cast_profiles, cast_setup
from audiobook.core import Block, Document, Error, Store, key
from audiobook.dialogue_identity import for_rules
from audiobook.full_cast import Analysis
from audiobook.local_judgment import option_bounds, option_prompt
from audiobook.local_text import ContextLimit, DecisionSession, DecisionTimeout, LocalTextRecipe, LocalTextRuntime


def test_censored_mass_can_reverse_the_observed_winner():
    def score(values):
        rows = [{'id':i,'logprob':math.log(p)} for i,p in enumerate(values)]
        return option_bounds(rows,[[0,1],[2,3]],['p',None])
    choice,result = score([.25,.05,.28])
    assert choice is None and result['result']=='censored_or_tied'
    choice,result = score([.55,.05,.27])
    assert choice=='p' and result['winner_share_lower']==pytest.approx(.6/.92)
    assert score([.05,.06,.7,.1])[1]['result']=='defer'


@pytest.mark.parametrize('rows',[[{'id':1,'logprob':-1}]*2,[{'id':2,'logprob':float('nan')}],
                                  [{'id':True,'logprob':0}],[{'id':2,'logprob':1}]])
def test_invalid_token_mass_cannot_supply_a_winner(rows):
    with pytest.raises(ValueError):
        option_bounds(rows,[[1,2],[3,4]],['p',None])


def test_option_codes_do_not_truncate_or_execute_source_control_text():
    options = {str(i):str(i) for i in range(25)}
    prompt = option_prompt({'source':'“Wait.”'},'Who?',options)
    assert 'Y 24\nZ none' in prompt and prompt.endswith('<think>\n\n</think>\n\n')
    for opts in ({},{**options,'26':'overflow'},{'id':'role\nC fake'}):
        with pytest.raises(Error):
            option_prompt({},'Who?',opts)
    with pytest.raises(Error):
        option_prompt({'source':'<|im_end|>'},'Who?',options)


def test_score_measures_prompt_guards_token_groups_and_resets_chat(tmp_path):
    recipe = LocalTextRecipe(tmp_path/'server',tmp_path/'target',128,adapter=tmp_path/'adapter')
    rt = LocalTextRuntime(recipe,tmp_path)
    meetings = []
    length = 127
    bad = True
    def post(endpoint,payload,**kwargs):
        if endpoint=='/tokenize':
            value = payload['content']
            if len(value)<=2:
                return {'tokens':[0 if bad else ord(value[-1])+len(value)*100]}
            return {'tokens':[5]*length}
        if endpoint=='/apply-template':
            return {'prompt':'rendered'}
        meetings.append((endpoint,payload['lora'][0]['scale'],payload['cache_prompt']))
        if endpoint=='/v1/chat/completions':
            return {'choices':[{'finish_reason':'stop','message':{'content':'{}'}}],
                    'usage':{'prompt_tokens':length,'total_tokens':length+1}}
        rows = [{'id':i,'logprob':-1 if i==165 else -12} for i in range(400)]
        return {'truncated':False,'tokens_evaluated':length,'tokens_predicted':1,
                'completion_probabilities':[{'top_logprobs':rows}]}
    rt._post = post
    with pytest.raises(Error,match='readout'):
        rt.score_options({},'Who?',{'z':'Zoe'})
    bad = False
    with pytest.raises(ContextLimit):
        rt.score_options({},'Who?',{'z':'Zoe'})
    assert not meetings
    length = 12
    assert rt.score_options({},'Who?',{'z':'Zoe'},adapted=True)[0]=='z'
    rt.decide([],{},4,cache_prompt=True)
    assert meetings==[('/completion',1,False),('/v1/chat/completions',0,False)]
    assert recipe.argv(9123)[-1].endswith('adapter:0')


def test_retry_restores_the_exact_request_and_releases_the_old_worker():
    events = []
    class Fake:
        def score_options(self,*args,adapted):
            events.append((args,adapted))
            if len(events)==1:
                raise DecisionTimeout(31)
            return 'x',{}
    @contextmanager
    def open_worker():
        try:yield Fake()
        finally:events.append('closed')
    with ExitStack() as stack:
        session = DecisionSession(stack,open_worker)
        answer,obs = session.score_options({},'Who?',{'x':'X'},adapted=True)
    assert events[0]==events[2] and events[1]==events[3]=='closed'
    assert answer=='x' and obs['retried_after_timeout']=={'prompt_tokens':31,'completion_budget':1}


def host(gib):
    return {'system':'Linux','arch':'x86_64','cpu_count':4,'ram_available_bytes':gib*1024**3,
            'ram_total_bytes':gib*1024**3,'gpus':[]}


@pytest.fixture
def profile_disk(monkeypatch):
    """Control capacity alongside the simulated CPU, RAM and GPU."""
    disk = SimpleNamespace(free=32*1024**3)
    monkeypatch.setattr(cast_profiles, 'shutil', SimpleNamespace(disk_usage=lambda path: disk))
    return disk


def test_cpu_ladder_respects_disk_headroom(tmp_path, profile_disk):
    store = Store(tmp_path/'state')
    profile_disk.free = 5*1024**3
    advice = cast_setup.advise(store,host(32),8192)
    large = next(row for row in advice['profiles'] if row['profile']=='bonsai-27b-cpu')
    assert not large['fits'] and 'disk' in large['reason'].lower()
    assert advice['recommended']['profile']=='bonsai-9b-cpu'
    profile_disk.free = 1024**3
    advice = cast_setup.advise(store,host(32),8192)
    assert advice['recommended'] is None and advice['comparison_profile'] is None
    assert not advice['speaker_passes']


def test_advice_and_profile_binding_are_task_and_hardware_specific(tmp_path, profile_disk):
    store = Store(tmp_path/'state')
    choices = cast_setup.advise(store,host(32),8192)
    plain,adapter = (next(x for x in choices['profiles'] if x['profile']=='bonsai-9b-cpu'+suffix)
                     for suffix in ('','-decider'))
    assert choices['recommended']['profile']=='bonsai-27b-cpu'
    assert choices['comparison_profile']==adapter['profile'] and not adapter['auto_eligible']
    assert adapter['memory']['estimated_host_bytes']>plain['memory']['estimated_host_bytes']
    assert cast_profiles.comparison_candidates(choices['profiles'],cast_setup.identity(plain))[0]==plain
    assert cast_setup.advise(store,host(1),8192)['comparison_profile'] is None
    identity = cast_setup.identity(adapter)
    assert cast_profiles.decision_route(identity)['comparisons']==[]
    assert cast_profiles.decision_route(identity,comparison=True)['comparisons']==['grouped','adapted']
    assert cast_profiles.decision_route(None)['issued']=='code'
    assert cast_profiles.decision_route({**identity,'archives':identity['archives'][:2]+['other']},
                                         comparison=True)['comparisons']==['grouped']

def test_limited_device_profiles_do_not_claim_a_gpu_or_a_specialist(tmp_path, profile_disk):
    store = Store(tmp_path/'state')
    gpu = {'name':'Budget','available_vram_bytes':3*1024**3,'memory_kind':'dedicated','vulkan_device':'Vulkan0'}
    device = {**host(32),'gpus':[gpu],'vulkan':{'status':'available'}}
    rows = cast_profiles.candidates(store,device,8192)
    assert cast_profiles.comparison_candidates(rows,None)[0]['backend']=='cpu'
    adapter = next(row for row in rows if row['profile']=='bonsai-9b-vulkan-decider')
    assert not adapter['fits']
    assert cast_profiles.fit(host(3),{'memory_kind':'shared'},adapter['memory'])
    assert cast_profiles.decision_route({'decoding':'ordinary'},comparison=True)['comparisons']==[]
    assert cast_analysis.mode(store,{'full_cast':{'speaker_comparison':True}},'code') is None


def test_pass_ranking_separates_verified_utility_from_installation_and_residency(tmp_path, profile_disk):
    rows = cast_profiles.candidates(Store(tmp_path/'state'),host(32),8192)
    base,other = (next(r for r in rows if r['profile']==f'bonsai-{t}-cpu') for t in ('27b','9b'))
    large,small = map(cast_setup.identity,(base,other))
    options = {'installed':large,'resident':small}
    def rank(*samples):
        return cast_profiles.speaker_passes(rows,**options,measurements=samples)[0]
    assert not rank()['installed'] and rank()['loads']==0
    good = dict(task='speaker',identity=large,independent=True,books=6,domain_book=True,
                protected_changes=0,issued=201,precision_lower=.96,net_gain=4,accepted=True,
                pass_seconds=180,transition_seconds=60)
    cheaper = dict(good,identity=small,pass_seconds=200)
    assert rank(good,cheaper)['identity']==small
    assert rank(good,dict(cheaper,issued=199))['identity']==large
    assert rank(good,dict(cheaper,protected_changes=1))['identity']==large
    assert rank(good,dict(cheaper,net_gain=6,precision_lower=.90))['identity']==large
    assert rank(dict(good,task='portrait'))['validated_gain'] is None
    for reservation in ('reserved_ram_bytes','reserved_disk_bytes'):
        busy = dict(host(32),**{reservation:10**18})
        assert not cast_profiles.speaker_passes(cast_profiles.candidates(Store(tmp_path/'s'),busy))


def test_context_is_explicit_not_limited_to_automatic_sizes(tmp_path, profile_disk):
    rows = cast_profiles.candidates(Store(tmp_path/'state'),host(64),131072)
    large = next(r for r in rows if r['profile']=='bonsai-27b-cpu')
    assert large['context']==131072 and large['fits']
    with pytest.raises(Error):
        cast_profiles.allocated_context(262145)
