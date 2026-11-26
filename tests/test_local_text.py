from pathlib import Path
from threading import Event

import pytest

from audiobook.core import Error
from audiobook.local_text import (
    DecisionTimeout, LocalTextRecipe, LocalTextRuntime, buffer_report, placement, verify_model_buffers,
)


def test_decision_launch_disables_auxiliary_host_prompt_cache():
    paths = Path('server'), Path('model')
    cpu = LocalTextRecipe(*paths,16384)
    draft = LocalTextRecipe(*paths,32768,device='Vulkan0',draft=Path('draft'))
    for recipe in (cpu,draft):
        args = recipe.argv(9876)
        assert args[args.index('--cache-ram')+1]=='0'
        assert args[args.index('-c')+1]==str(recipe.context)
    encoder = LocalTextRecipe(*paths,2048,pooling='last')
    assert '--cache-ram' not in encoder.argv(9876)


def test_placement_requires_target_draft_and_exact_context():
    recipe = LocalTextRecipe(Path('server'),Path('target'),8192,device='Vulkan0',
                             pci_bus='0000:0a:00.0',draft=Path('draft'))
    target = ('llama_prepare_model_devices: using device Vulkan0 (AMD Radeon) (0000:0a:00.0)\n'
              'load_tensors: offloaded 33/33 layers to GPU\n')
    draft = target.replace('33/33','7/7')
    log = target+draft+'srv load_model: n_ctx_slot = 8192\n'
    assert placement(recipe,log)['draft_layers']==(7,7)
    for changed in (log.replace('0a:00','0b:00'),log.replace('7/7','0/7'),
                    target+'srv load_model: n_ctx_slot = 8192\n'):
        with pytest.raises(Error) as error:
            placement(recipe,changed)
        assert error.value.code=='local_text_placement'
    with pytest.raises(Error) as error:
        placement(recipe,log.replace('8192','4096'))
    assert error.value.code=='local_text_context'


def test_reported_full_offload_requires_the_selected_device_to_hold_the_model():
    log = ('load_tensors: offloaded 65/65 layers to GPU\n'
           'load_tensors: CPU_Mapped model buffer size = 6807.02 MiB\n'
           'load_tensors: Vulkan0 model buffer size = 55.09 MiB\n'
           'llama_context: Vulkan0 compute buffer size = 7168.00 MiB\n')
    with pytest.raises(Error) as error:
        verify_model_buffers('Vulkan0',buffer_report(log))
    assert error.value.code=='local_text_placement'
    assert '55.09 MiB' in error.value.message
    verify_model_buffers('Vulkan0',buffer_report(log.replace('6807.02','322.07').replace('55.09','6539.67')))


def test_context_budget_stops_before_inference(monkeypatch,tmp_path):
    runtime = LocalTextRuntime(LocalTextRecipe(Path('server'),Path('model'),128),tmp_path)
    contacts = []

    def post(path,payload):
        contacts.append(path)
        return {'prompt':'formatted'} if path=='/apply-template' else {'tokens':list(range(120))}

    monkeypatch.setattr(runtime,'_post',post)
    with pytest.raises(Error) as error:
        runtime.decide([],{},12)
    assert error.value.code=='local_text_context'
    assert contacts==['/apply-template','/tokenize']


@pytest.mark.parametrize(('content','finish'),[
    ('{"q1":"alice","q1":"ben"}','stop'),
    ('{"q1":"alice"}','length'),
])
def test_incomplete_or_duplicate_answer_is_rejected(monkeypatch,tmp_path,content,finish):
    runtime = LocalTextRuntime(LocalTextRecipe(Path('server'),Path('model'),256),tmp_path)
    replies = {'/apply-template':{'prompt':'formatted'},'/tokenize':{'tokens':[1,2]},
               '/v1/chat/completions':{'choices':[{'finish_reason':finish,'message':{'content':content}}],
                                       'usage':{'total_tokens':10}}}
    monkeypatch.setattr(runtime,'_post',lambda path,payload: replies[path])
    with pytest.raises(Error) as error:
        runtime.decide([],{},24)
    assert error.value.code=='local_text_reply'


def test_runtime_cannot_silently_omit_prompt_tokens(monkeypatch,tmp_path):
    runtime = LocalTextRuntime(LocalTextRecipe(Path('server'),Path('model'),256),tmp_path)
    replies = {'/apply-template':{'prompt':'formatted'},'/tokenize':{'tokens':[1,2]},
               '/v1/chat/completions':{'choices':[{'finish_reason':'stop','message':{'content':'{}'}}],
                                       'usage':{'prompt_tokens':1,'total_tokens':9}}}
    monkeypatch.setattr(runtime,'_post',lambda path,payload: replies[path])
    with pytest.raises(Error) as error:
        runtime.decide([],{},24)
    assert error.value.code=='local_text_context'


def test_request_deadline_aborts_the_worker_and_reports_the_tokenized_input(monkeypatch,tmp_path):
    runtime = LocalTextRuntime(LocalTextRecipe(Path('server'),Path('model'),256),tmp_path)
    stopped = Event()

    def post(path,payload):
        if path=='/apply-template':
            return {'prompt':'formatted'}
        if path=='/tokenize':
            return {'tokens':[1,2]}
        assert stopped.wait(2)
        raise ValueError('The owned worker closed.')

    monkeypatch.setattr(runtime,'REQUEST_SECONDS',.05)
    monkeypatch.setattr(runtime,'_post',post)
    monkeypatch.setattr(runtime,'_stop',stopped.set)
    with pytest.raises(DecisionTimeout) as error:
        runtime.decide([],{},24)
    assert error.value.code=='local_text_timeout'
    assert error.value.prompt_tokens==2 and stopped.is_set()
