"""Own one authenticated local runtime during a text planning stage."""
from dataclasses import dataclass
import json
import math
import os
from pathlib import Path
import re
import secrets
import socket
import subprocess
import tempfile
import threading
import time

import httpx

from .core import Error, digest
from .deadlines import wall_budget
from .platform_support import spawn_owned, stop_owned


class ContextLimit(Error):
    def __init__(self,message):
        super().__init__('local_text_context',message)


class CompletionLimit(Error):
    def __init__(self):
        super().__init__('local_text_reply','The local text decision reached its reply token limit.')


class DecisionTimeout(Error):
    def __init__(self, prompt_tokens, message='Local text analysis exceeded its request time.'):
        self.prompt_tokens = prompt_tokens
        super().__init__('local_text_timeout',message,
                         'Resume the saved job to continue from its completed decisions.')


DECISION_START = re.compile(
    rb'^[0-9.:]+ I slot\s+operator\(\): id\s+0 \| task\s+(\d{1,20}) \| '
    rb'new prompt, n_ctx_slot = \d+, n_keep = -?\d+, task\.n_tokens = (\d{1,10})$')
TOKEN_PROGRESS = re.compile(
    rb'^[0-9.:]+ I slot print_timing: id\s+0 \| task\s+(\d{1,20}) \| '
    rb'(?:(?:prompt processing, n_tokens\s*=\s*(\d{1,10}))|(?:n_gen\s*=\s*(\d{1,10}))),')


class NativeTokenProgress:
    """Trust only monotonic token counts from the owned, pinned single-slot worker."""
    READ_BYTES = 64*1024

    def __init__(self,path,prompt_tokens,completion_budget):
        self.path = path
        try:
            self.position = path.stat().st_size
        except OSError:
            self.position = None
        self.prompt_tokens = prompt_tokens
        self.completion_budget = completion_budget
        self.task = None
        self.tokens = 0

    def __call__(self):
        if self.position is None:
            return False
        try:
            with self.path.open('rb') as log:
                end = log.seek(0,2)
                if end<=self.position:
                    return False
                start = max(self.position,end-self.READ_BYTES)
                log.seek(start)
                data = log.read(end-start)
        except OSError:
            return False
        complete,newline,_ = data.rpartition(b'\n')
        if not newline:
            return False
        self.position = start+len(complete)+1
        past = self.tokens
        for line in complete.splitlines():
            if self.task is None:
                started = DECISION_START.match(line)
                if started and int(started[2])==self.prompt_tokens:
                    self.task = started[1]
                continue
            match = TOKEN_PROGRESS.match(line)
            if match is None:
                continue
            task,prompt,generated = match.groups()
            if task!=self.task:
                continue
            if prompt is not None and 0<int(prompt)<=self.prompt_tokens:
                tokens = int(prompt)
            elif generated is not None and 0<int(generated)<=self.completion_budget:
                tokens = self.prompt_tokens+int(generated)
            else:
                continue
            self.tokens = max(self.tokens,tokens)
        return self.tokens>past


class NativeStartupProgress:
    """Observe weight I/O from the owned child while its health endpoint waits."""
    MIN_BYTES = 8*1024**2

    def __init__(self, pid):
        self.io = Path('/proc')/str(pid)/'io'
        self.previous = 0,0

    def __call__(self):
        try:
            counts = dict(line.split(':',1) for line in self.io.read_text().splitlines())
            current = int(counts['read_bytes']),int(counts['rchar'])
        except (OSError,ValueError,KeyError):
            return False
        # mmap page-ins and explicit reads are different counters and may
        # overlap. Health probes alone cannot advance either this far.
        if max(now-before for now,before in zip(current,self.previous,strict=True))<self.MIN_BYTES:
            return False
        self.previous = current
        return True


class DecisionSession:
    """Keep one worker resident and release a timed-out worker before retrying."""
    def __init__(self, stack, open_runtime):
        self.stack = stack
        self.open_runtime = open_runtime
        self.runtime = None
        self.consecutive_timeouts = 0

    def start(self):
        if self.runtime is None:
            self.runtime = self.stack.enter_context(self.open_runtime())

    def release(self):
        self.stack.close()
        self.runtime = None

    @property
    def exhausted(self):
        return self.consecutive_timeouts >= 3

    def decide(self, messages, schema, max_tokens, *, retry_timeout=True, cache_prompt=False):
        options = {'cache_prompt':True} if cache_prompt else {}
        return self._request(lambda rt:rt.decide(messages,schema,max_tokens,**options),max_tokens,retry_timeout)

    def score_options(self,state,question,options,*,adapted=False):
        return self._request(lambda rt:rt.score_options(state,question,options,adapted=adapted),1,True)

    def _request(self,send,max_tokens,retry_timeout):
        previous = None
        while True:
            self.start()
            try:
                value, observed = send(self.runtime)
            except DecisionTimeout as error:
                self.release()
                self.consecutive_timeouts += 1
                if self.exhausted or previous is not None or not retry_timeout:
                    raise
                previous = {'prompt_tokens':error.prompt_tokens,'completion_budget':max_tokens}
            else:
                self.consecutive_timeouts = 0
                if previous is not None:
                    observed = {**observed,'retried_after_timeout':previous}
                return value, observed


@dataclass(frozen=True)
class LocalTextRecipe:
    executable: Path
    model: Path
    context: int
    cache_key: str = 'f16'
    cache_value: str = 'f16'
    threads: int = 4
    device: str | None = None
    pci_bus: str | None = None
    draft: Path | None = None
    draft_cache_key: str = 'f16'
    draft_cache_value: str = 'f16'
    microbatch: int | None = None
    pooling: str | None = None
    embedding_dimensions: int | None = None
    embedding_normalize: int = 2
    embedding_bidirectional: bool = False
    adapter: Path | None = None

    def argv(self, port):
        args = [str(self.executable.resolve()),'-m',str(self.model.resolve()),
                '--host','127.0.0.1','--port',str(port),'-c',str(self.context),'-np','1',
                '-t',str(self.threads),'-tb',str(self.threads),'--fit','off','--no-webui',
                '--no-warmup','--no-context-shift','--reasoning','off','--log-verbosity','4',
                '--cache-type-k',self.cache_key,'--cache-type-v',self.cache_value,
                '-ngl','999' if self.device else '0']
        if self.device:
            args.extend(('--device',self.device))
        if self.microbatch is not None:
            args.extend(('--ubatch-size',str(self.microbatch)))
        if self.pooling is not None:
            batch = (min(512,self.context) if self.pooling=='last' and not self.embedding_bidirectional
                     else self.context)
            args.extend(('--embedding','--pooling',self.pooling,'--embd-normalize',str(self.embedding_normalize),
                         '--batch-size',str(batch),'--flash-attn','off'))
            if self.device is None:
                args.extend(('--device','none','--no-op-offload'))
        else:
            # Reuse, when requested, stays in the single resident slot.
            args.extend(('--cache-ram','0'))
        if self.draft is None:
            args.extend(('--spec-type','none'))
        else:
            if self.device is None:
                raise Error('local_text_draft','The managed draft requires a qualified GPU profile.')
            args.extend(('-md',str(self.draft.resolve()),'-ngld','999','--spec-draft-device',self.device,
                         '--spec-type','draft-dflash','--spec-draft-n-max','8','--spec-draft-n-min','1',
                         '-ctkd',self.draft_cache_key,'-ctvd',self.draft_cache_value))
        if self.adapter is not None:
            if self.draft or self.pooling:
                raise Error('local_text_adapter','Decision adapters require ordinary text decoding.')
            args.extend(('--lora-scaled',str(self.adapter.resolve())+':0'))
        return args


def placement(recipe, log):
    # The pinned native adapter reports one load for each independent model.
    copies = 2 if recipe.draft else 1
    layers = [(int(loaded),int(total)) for loaded,total in re.findall(r'offloaded (\d+)/(\d+) layers to GPU',log)]
    fail = Error('local_text_placement','The local runtime did not verify the selected device and layer placement.',
                 'Check the native runtime profile and free device memory.')
    if len(layers)!=copies or any(total<1 for _,total in layers):
        raise fail
    lines = re.findall(r'llama_prepare_model_devices: using device (\S+) (.*)',log)
    if recipe.device is not None:
        if len(lines)!=copies or any(
            name!=recipe.device or recipe.pci_bus is not None and f'({recipe.pci_bus})'.lower() not in detail.lower()
            for name,detail in lines
        ) or any(loaded!=total for loaded,total in layers):
            raise fail
    elif lines or any(loaded!=0 for loaded,_ in layers):
        raise fail
    contexts = re.findall(r'\bn_ctx_slot = (\d+)',log)
    if len(contexts)!=1 or int(contexts[0])!=recipe.context:
        raise Error('local_text_context','The native runtime loaded a different context size than requested.')
    return {'device':recipe.device or 'cpu','pci_bus':recipe.pci_bus,'context':recipe.context,
            'target_layers':layers[0],'draft_layers':layers[1] if recipe.draft else None}


def unique_object(items):
    value = dict(items)
    if len(value)!=len(items):
        raise ValueError('Duplicate JSON field.')
    return value


def native_environment(executable):
    env = {k:v for k,v in os.environ.items() if not k.startswith(('LLAMA_','GGML_'))}
    if os.name!='nt':
        directory = executable.resolve().parent
        env['LD_LIBRARY_PATH'] = os.pathsep.join((str(directory),str(directory/'lib')))
    return env


def buffer_report(log):
    caches = re.findall(r'K \(([^)]+)\):\s*([\d.]+) MiB, V \(([^)]+)\):\s*([\d.]+) MiB',log)
    buffers = re.findall(r':\s+(\S+) (model|KV|RS|compute|output) buffer size\s*=\s*([\d.]+) MiB',log)
    kvarn = re.findall(r'llama_kv_cache_kvarn: type = kvarn_k(\d+)v(\d+)_g(\d+), layers = (\d+), '
                       r'groups/stream = \d+, streams = \d+, KVarN = ([\d.]+) MiB, equivalent F16 = ([\d.]+) MiB',log)
    return {'cache':[{'key':k,'key_mib':float(kb),'value':v,'value_mib':float(vb)} for k,kb,v,vb in caches],
            'buffers':[{'device':device,'kind':kind,'mib':float(mem)} for device,kind,mem in buffers],
            'structured_cache':[{'key':'kvarn'+k,'value':'kvarn'+v,'group':int(group),'layers':int(layers),
                                 'storage_mib':float(size),'equivalent_f16_mib':float(reference)}
                                for k,v,group,layers,size,reference in kvarn]}


def verify_model_buffers(device, allocation):
    if device is None:
        return
    models = [row for row in allocation['buffers'] if row['kind']=='model']
    resident = sum(row['mib'] for row in models if row['device']==device)
    elsewhere = sum(row['mib'] for row in models if row['device']!=device)
    # llama.cpp can count layers as offloaded while retaining the tensors of
    # an unsupported weight format on mapped CPU buffers.
    if resident<=elsewhere:
        raise Error('local_text_placement',
                    f'{device} reported GPU layer offload but placed only {resident:.2f} MiB of model buffers '
                    f'on that device and {elsewhere:.2f} MiB elsewhere.',
                    'Run hamr doctor and select an analysis profile with verified device placement.')


class LocalTextRuntime:
    START_SECONDS = 120
    START_MAX_SECONDS = 480
    REQUEST_SECONDS = 300
    RESPONSE_BYTES = 1_048_576

    def __init__(self,recipe,state_runtime):
        self.recipe = recipe
        self.state_runtime = Path(state_runtime)
        self.process = self._windows_job = self._directory = self._native_log = self.client = None
        self._lock = threading.Lock()
        self._slot = threading.Lock()
        self._forms = []

    def __enter__(self):
        with socket.socket() as port:
            port.bind(('127.0.0.1',0))
            address = port.getsockname()[1]
        token = secrets.token_urlsafe(32)
        argv = self.recipe.argv(address)
        env = native_environment(self.recipe.executable)
        env['LLAMA_API_KEY'] = token
        try:
            self._directory = tempfile.TemporaryDirectory(prefix='local-text-',dir=self.state_runtime)
            log = Path(self._directory.name)/'native.log'
            with log.open('wb') as stream:
                self.process,self._windows_job = spawn_owned(
                    argv,parent_death=True,stdin=subprocess.DEVNULL,stdout=stream,stderr=stream,env=env,
                    cwd=self._directory.name)
            self.client = httpx.Client(base_url=f'http://127.0.0.1:{address}',trust_env=False,
                                       follow_redirects=False,timeout=httpx.Timeout(self.REQUEST_SECONDS,connect=2),
                                       headers={'Accept-Encoding':'identity','Authorization':'Bearer '+token})
            with wall_budget(self.START_SECONDS,self._stop,'local_text_timeout',
                             'The local model stopped loading or reached its startup limit.',
                             progress=NativeStartupProgress(self.process.pid),max_seconds=self.START_MAX_SECONDS):
                while self.process.poll() is None:
                    try:
                        ready = self.client.get('/health',timeout=1)
                        if ready.is_success and ready.json().get('status')=='ok':
                            rejected = self.client.get('/v1/models',headers={'Authorization':''},timeout=2)
                            authorized = self.client.get('/v1/models',timeout=2)
                            if rejected.status_code!=401 or not authorized.is_success:
                                raise Error('local_text_auth','The owned local runtime did not enforce its launch key.')
                            details = log.read_text(encoding='utf-8',errors='replace')
                            self.placement = placement(self.recipe,details)
                            self.allocation = buffer_report(details)
                            verify_model_buffers(self.recipe.device,self.allocation)
                            self._native_log = log
                            return self
                    except httpx.TransportError:
                        pass
                    time.sleep(.15)
            raise Error('local_text_start','The local text runtime exited or failed to become ready.')
        except BaseException:
            self.__exit__(None,None,None)
            raise

    def _stop(self):
        with self._lock:
            job,self._windows_job = self._windows_job,None
            stop_owned(self.process,job)

    def __exit__(self,*_):
        try:
            self._stop()
        finally:
            if self.client:
                self.client.close()
            if self._directory:
                self._directory.cleanup()

    def _post(self,path,payload,*,timeout=None):
        limit = self.RESPONSE_BYTES
        if path in ('/apply-template','/tokenize'):
            # Long prompts need room for the rendered template and the JSON
            # token array. Ordinary response limits still apply to decisions.
            bytes_per_token = 32 if path=='/apply-template' else 12
            limit = max(limit,self.recipe.context*bytes_per_token+4096)
        elif path=='/v1/embeddings':
            limit = max(limit,len(payload['input'])*self.recipe.embedding_dimensions*32+4096)
        data = bytearray()
        options = {'timeout':timeout} if timeout is not None else {}
        with self.client.stream('POST',path,json=payload,**options) as response:
            response.raise_for_status()
            if response.headers.get('content-encoding','identity')!='identity':
                raise ValueError('Unexpected response encoding.')
            for chunk in response.iter_raw():
                if len(data)+len(chunk)>limit:
                    raise ValueError('Response exceeded its byte budget.')
                data.extend(chunk)
        return json.loads(data,object_pairs_hook=unique_object)

    def embed(self, texts):
        """Return vectors in input order, checking the complete native tokenization."""
        dimensions = self.recipe.embedding_dimensions
        if not self.recipe.pooling or not dimensions:
            raise Error('local_text_mode','The owned local model is configured for text decisions.')
        if not 1<=len(texts)<=16 or any(not isinstance(text,str) or not text.strip() for text in texts):
            raise Error('embedding_input','Supply one to sixteen nonempty embedding inputs.')
        try:
            with wall_budget(self.REQUEST_SECONDS,self._stop,'local_text_timeout',
                             'Local embedding inference exceeded its request time.'):
                tokenized = [self._post('/tokenize',{'content':text,'add_special':True})['tokens']
                             for text in texts]
                if any(not isinstance(tokens,list) or not tokens
                       or any(type(token) is not int for token in tokens) for tokens in tokenized):
                    raise ValueError('Invalid embedding tokenization.')
                limit = (self.recipe.context if self.recipe.pooling=='last' and not self.recipe.embedding_bidirectional
                         else min(self.recipe.context,self.recipe.microbatch or self.recipe.context))
                required = max(map(len,tokenized))+1
                if required>limit:
                    raise ContextLimit(f'Embedding needs {required:,} context tokens and this profile provides {limit:,}.')
                reply = self._post('/v1/embeddings',{'input':tokenized,'encoding_format':'float'})
            tokens_used = sum(map(len,tokenized))
            if reply['usage']!={'prompt_tokens':tokens_used,'total_tokens':tokens_used}:
                raise ValueError('The embedding runtime did not evaluate the complete tokenized inputs.')
            rows = reply['data']
            if (not isinstance(rows,list) or len(rows)!=len(texts)
                    or any(type(row['index']) is not int for row in rows)):
                raise ValueError('Invalid embedding rows.')
            rows.sort(key=lambda row:row['index'])
            if [row['index'] for row in rows]!=list(range(len(texts))):
                raise ValueError('Invalid embedding indices.')
            vectors = [row['embedding'] for row in rows]
            for vector in vectors:
                if (not isinstance(vector,list) or len(vector)!=dimensions
                        or any(type(value) not in (int,float) or not math.isfinite(value) for value in vector)
                        or self.recipe.embedding_normalize==2 and abs(math.sqrt(sum(v*v for v in vector))-1)>1e-4):
                    raise ValueError('Invalid embedding vector.')
            return vectors,{'input_tokens':list(map(len,tokenized)),'dimensions':dimensions}
        except (httpx.HTTPError,KeyError,IndexError,TypeError,ValueError,RecursionError) as error:
            raise Error('embedding_reply','The local runtime did not return complete compatible embeddings.') from error

    def score_options(self,state,question,options,*,adapted=False):
        """One authenticated first-token readout on the existing owned worker."""
        from .local_judgment import option_bounds, option_prompt

        if type(adapted) is not bool or adapted and self.recipe.adapter is None:
            raise Error('local_text_adapter','The matched adapter is unavailable.')
        prompt = option_prompt(state,question,options)
        ids = [*options,None]
        count = None
        try:
            with self._slot, wall_budget(self.REQUEST_SECONDS,self._stop,'local_text_timeout',
                                         'Local option scoring timed out.'):
                while len(self._forms)<len(ids):
                    letter = chr(65+len(self._forms))
                    pair = []
                    for form in (letter,' '+letter):
                        tokens = self._post('/tokenize',{'content':form,'add_special':False,'parse_special':False})['tokens']
                        if (not isinstance(tokens,list) or len(tokens)!=1 or type(tokens[0]) is not int
                                or tokens[0]<0 or tokens[0] in pair or any(tokens[0] in g for g in self._forms)):
                            raise ValueError('Invalid or colliding label token.')
                        pair.append(tokens[0])
                    self._forms.append(pair)
                groups = self._forms[:len(ids)]
                tokens = self._post('/tokenize',{'content':prompt,'add_special':True,'parse_special':True})['tokens']
                if not isinstance(tokens,list) or not tokens or any(type(t) is not int or t<0 for t in tokens):
                    raise ValueError('Invalid tokenization.')
                count = len(tokens)
                if count+2>self.recipe.context:
                    raise ContextLimit('The full decision prompt and label do not fit.')
                payload = {'prompt':prompt,'n_predict':1,'n_probs':400,'temperature':0,'seed':42,'cache_prompt':False}
                if self.recipe.adapter:
                    payload['lora'] = [{'id':0,'scale':float(adapted)}]
                reply = self._post('/completion',payload)
                if (reply['truncated'] is not False or reply['tokens_evaluated']!=count
                        or reply['tokens_predicted']!=1 or len(reply['completion_probabilities'])!=1):
                    raise ValueError('Incomplete option readout.')
                rows = reply['completion_probabilities'][0]['top_logprobs']
                if len(rows)!=payload['n_probs']:
                    raise ValueError('Incomplete distribution.')
                choice,result = option_bounds(rows,groups,ids)
                return choice,{**result,'option_ids':ids,'label_tokens':groups,'adapted':adapted,
                               'prompt_sha256':digest(prompt.encode()),'preflight_tokens':count,
                               'usage':{'prompt_tokens':count,'total_tokens':count+1},
                               'timings':reply.get('timings',{}),'completion_budget':1}
        except Error as error:
            if error.code!='local_text_timeout':
                raise
            raise DecisionTimeout(count,error.message) from error
        except httpx.ReadTimeout as error:
            self._stop()
            raise DecisionTimeout(count) from error
        except (httpx.HTTPError,KeyError,IndexError,TypeError,ValueError,OverflowError,RecursionError) as error:
            raise Error('local_text_reply','Invalid local option readout.') from error

    def decide(self,messages,schema,max_tokens,*,cache_prompt=False):
        with self._slot:
            return self._chat(messages,schema,max_tokens,cache_prompt=cache_prompt)

    def _chat(self,messages,schema,max_tokens,*,cache_prompt):
        if type(max_tokens) is not int or not 0<max_tokens<self.recipe.context:
            raise ContextLimit('The requested decision cannot fit in the selected context.')
        template = {'messages':messages,'chat_template_kwargs':{'enable_thinking':False}}
        payload = {**template,'stream':False,'temperature':0,'seed':42,
                   'cache_prompt':cache_prompt,'max_tokens':max_tokens,
                   'response_format':{'type':'json_schema','json_schema':{
                       'name':'source_decision','strict':True,'schema':schema}}}
        if self.recipe.adapter:
            payload.update(lora=[{'id':0,'scale':0.0}],cache_prompt=False)
        prompt_tokens = None
        try:
            with wall_budget(self.REQUEST_SECONDS,self._stop,'local_text_timeout',
                             'Local text analysis exceeded its request time.'):
                prompt = self._post('/apply-template',template)['prompt']
                tokens = self._post('/tokenize',{'content':prompt,'add_special':True})['tokens']
                if not isinstance(tokens,list) or any(type(token) is not int for token in tokens):
                    raise ValueError('Invalid local tokenization.')
                prompt_tokens = len(tokens)
                required_context = prompt_tokens+max_tokens+1
                if required_context>self.recipe.context:
                    raise ContextLimit(f'This decision needs {required_context:,} context tokens '
                                       f'and the selected window provides {self.recipe.context:,}.')
            progress = None
            options = {}
            if self._native_log is not None:
                progress = NativeTokenProgress(self._native_log,prompt_tokens,max_tokens)
                # Nonstreaming chat still returns the same complete typed reply.
                # A separate watchdog closes the owned worker when tokens stop advancing.
                options['timeout'] = httpx.Timeout(self.REQUEST_SECONDS,connect=2,read=None)
            with wall_budget(self.REQUEST_SECONDS,self._stop,'local_text_timeout',
                             'Local text analysis stopped making progress.',progress=progress):
                reply = self._post('/v1/chat/completions',payload,**options)
            choices = reply['choices']
            if len(choices)==1 and choices[0]['finish_reason']=='length':
                raise CompletionLimit()
            if len(choices)!=1 or choices[0]['finish_reason']!='stop':
                raise ValueError('The source decision did not finish.')
            value = json.loads(choices[0]['message']['content'],object_pairs_hook=unique_object)
            if not isinstance(value,dict):
                raise ValueError('A source decision must be an object.')
            usage = reply['usage']
            if (type(usage['prompt_tokens']) is not int or usage['prompt_tokens']!=len(tokens)
                    or type(usage['total_tokens']) is not int
                    or not len(tokens)<usage['total_tokens']<self.recipe.context):
                raise Error('local_text_context','The runtime did not verify the complete decision context.')
            return value,{'usage':usage,'timings':reply.get('timings',{}),'preflight_tokens':len(tokens),
                          'completion_budget':max_tokens,'required_context':required_context}
        except Error as error:
            if error.code!='local_text_timeout':
                raise
            raise DecisionTimeout(prompt_tokens,error.message) from error
        except httpx.ReadTimeout as error:
            self._stop()
            raise DecisionTimeout(prompt_tokens) from error
        except (httpx.HTTPError,KeyError,IndexError,TypeError,ValueError,RecursionError) as error:
            raise Error('local_text_reply','Local text analysis did not return a complete structured decision.') from error
