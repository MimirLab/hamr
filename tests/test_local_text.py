from pathlib import Path
from types import SimpleNamespace
from threading import Event
from time import sleep

import pytest

from audiobook.core import Error
from audiobook.deadlines import wall_budget
from audiobook.backend import runtime_tree
from audiobook.local_text import (
    CompletionLimit, DecisionTimeout, LocalTextRecipe, LocalTextRuntime, NativeStartupProgress, NativeTokenProgress,
    buffer_report, placement, verify_model_buffers,
)


@pytest.mark.parametrize('ready',[True,False])
def test_native_relative_writes_do_not_modify_verified_runtime_assets(monkeypatch,tmp_path,ready):
    from audiobook import local_text

    assets = tmp_path/'assets'
    assets.mkdir()
    executable = assets/'server'
    executable.write_bytes(b'pinned executable')
    model = assets/'model'
    model.write_bytes(b'pinned model')
    before = runtime_tree(assets)
    state = tmp_path/'state'
    state.mkdir()
    process = SimpleNamespace(pid=123,poll=lambda:None if ready else 1)
    stopped = []
    working = []

    def spawn(argv,**options):
        directory = Path(options['cwd'])
        working.append(directory)
        # A runtime diagnostic or crash artifact must not dirty pinned assets.
        (directory/'native-diagnostic').write_bytes(b'worker artifact')
        assert argv[0]==str(executable.resolve())
        assert argv[argv.index('-m')+1]==str(model.resolve())
        return process,None

    def get(path,headers=None,**options):
        ok = headers is None or headers.get('Authorization')!=''
        return SimpleNamespace(is_success=ok,status_code=200 if ok else 401,
                               json=lambda:{'status':'ok'})

    client = SimpleNamespace(get=get,close=lambda:None)
    monkeypatch.setattr(local_text,'spawn_owned',spawn)
    monkeypatch.setattr(local_text,'stop_owned',lambda worker,job:stopped.append(worker))
    monkeypatch.setattr(local_text.httpx,'Client',lambda **options:client)
    monkeypatch.setattr(local_text,'placement',lambda recipe,log:{'device':'CPU'})
    runtime = LocalTextRuntime(LocalTextRecipe(executable,model,256),state)
    if ready:
        with runtime:
            assert (working[0]/'native-diagnostic').is_file()
            assert working[0].is_relative_to(state)
            assert runtime_tree(assets)==before
    else:
        with pytest.raises(Error,match='exited or failed to become ready'):
            with runtime:
                pytest.fail('An exited worker cannot become ready.')
    assert stopped==[process]
    assert not working[0].exists()
    assert runtime_tree(assets)==before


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


def test_loading_worker_progress_counts_weight_reads_and_ignores_small_reads(tmp_path):
    progress = NativeStartupProgress(123)
    progress.io = tmp_path/'io'
    assert not progress()
    progress.io.write_text('rchar: 468\nread_bytes: 16384\n')
    assert not progress()
    progress.io.write_text(f'rchar: 600\nread_bytes: {progress.MIN_BYTES}\n')
    assert progress()
    assert not progress()
    progress.io.write_text(f'rchar: {600+progress.MIN_BYTES}\nread_bytes: {progress.MIN_BYTES}\n')
    assert progress()


def test_progress_budget_still_ends_at_absolute_startup_limit():
    stopped = Event()
    with pytest.raises(Error,match='Startup limit reached'):
        with wall_budget(.04,stopped.set,'local_text_timeout','Startup limit reached',
                         progress=lambda:True,max_seconds=.14):
            assert not stopped.wait(.08)
            assert stopped.wait(2)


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
    with pytest.raises(CompletionLimit if finish=='length' else Error) as error:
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


@pytest.mark.parametrize('native_log',[False,True])
def test_request_deadline_aborts_the_worker_and_reports_the_tokenized_input(monkeypatch,tmp_path,native_log):
    runtime = LocalTextRuntime(LocalTextRecipe(Path('server'),Path('model'),256),tmp_path)
    stopped = Event()
    if native_log:
        runtime._native_log = tmp_path/'native.log'
        runtime._native_log.touch()

    def post(path,payload,**options):
        if path=='/apply-template':
            return {'prompt':'formatted'}
        if path=='/tokenize':
            return {'tokens':[1,2]}
        if native_log:
            assert options['timeout'].read is None
            runtime._native_log.write_text('200 OK, worker ready, received another response byte\n')
        assert stopped.wait(2)
        raise ValueError('The owned worker closed.')

    monkeypatch.setattr(runtime,'REQUEST_SECONDS',.05)
    monkeypatch.setattr(runtime,'_post',post)
    monkeypatch.setattr(runtime,'_stop',stopped.set)
    with pytest.raises(DecisionTimeout) as error:
        runtime.decide([],{},24)
    assert error.value.code=='local_text_timeout'
    assert error.value.prompt_tokens==2 and stopped.is_set()


def test_native_progress_only_advances_the_current_bounded_task(tmp_path):
    path = tmp_path/'native.log'
    line = '0.20.338.482 I slot print_timing: id  0 | task {} | {}'
    path.write_text(line.format(12,'n_gen = 15, tg = 2.3 t/s')+'\n')
    progress = NativeTokenProgress(path,128,24)
    assert not progress()
    with path.open('a') as log:
        log.write(line.format(12,'n_gen = 18, tg = 2.3 t/s')+'\n')
        log.write('0.20.338.482 I slot   operator(): id  0 | task 12 | '
                  'new prompt, n_ctx_slot = 256, n_keep = 0, task.n_tokens = 127\n')
        log.write(line.format(12,'n_gen = 19, tg = 2.3 t/s')+'\n')
        log.flush()
        assert not progress()
        log.write('0.20.338.482 I slot   operator(): id  0 | task 13 | '
                  'new prompt, n_ctx_slot = 256, n_keep = 0, task.n_tokens = 128\n')
        log.write(line.format(13,'prompt processing, n_tokens = 42, progress = 0.33'))
        log.flush()
        assert not progress()
        log.write('\n')
        log.flush()
        assert progress() and progress.tokens==42
        log.write(line.format(13,'prompt processing, n_tokens = 42, progress = 0.33')+'\n')
        log.write(line.format(14,'n_gen = 22, tg = 2.3 t/s')+'\n')
        log.write(line.format(13,'n_gen = 25, tg = 2.3 t/s')+'\n')
        log.write('health check finished\n')
        log.flush()
        assert not progress()
        log.write(line.format(13,'n_gen = 3, tg = 2.3 t/s')+'\n')
        log.flush()
        assert progress() and progress.tokens==131


def test_advancing_inference_can_finish_after_the_idle_budget(monkeypatch,tmp_path):
    runtime = LocalTextRuntime(LocalTextRecipe(Path('server'),Path('model'),256),tmp_path)
    runtime._native_log = tmp_path/'native.log'
    runtime._native_log.touch()
    stopped = Event()

    def post(path,payload,**options):
        if path=='/apply-template':
            return {'prompt':'formatted'}
        if path=='/tokenize':
            return {'tokens':list(range(32))}
        assert options['timeout'].read is None and payload['stream'] is False
        with runtime._native_log.open('a',buffering=1) as stream:
            stream.write('0.25.236.410 I slot   operator(): id  0 | task 0 | '
                         'new prompt, n_ctx_slot = 256, n_keep = 0, task.n_tokens = 32\n')
            for number in (8,16,24,32):
                sleep(.09)
                assert not stopped.is_set()
                stream.write('0.25.236.410 I slot print_timing: id  0 | task 0 | '
                             f'prompt processing, n_tokens = {number}, progress = 0.01\n')
        return {'choices':[{'finish_reason':'stop','message':{'content':'{"q1":"r1"}'}}],
                'usage':{'prompt_tokens':32,'total_tokens':42}}

    monkeypatch.setattr(runtime,'REQUEST_SECONDS',.30)
    monkeypatch.setattr(runtime,'_post',post)
    monkeypatch.setattr(runtime,'_stop',stopped.set)
    result,observation = runtime.decide([],{},24)
    assert result=={'q1':'r1'} and observation['preflight_tokens']==32 and not stopped.is_set()
