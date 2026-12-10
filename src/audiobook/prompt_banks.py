"""Seeded selection among reviewed delivery prompts in the existing performance path."""
import re

from .core import Error, key
from .full_cast import voice_identity

LABEL = re.compile(r'[a-z][a-z0-9_-]{0,63}')
SHA = re.compile(r'[0-9a-f]{64}')


def backend_recipe_sha256(backend):
    """Identify the pinned CUDA recipe independently of installation paths.

    This does not qualify assets: normal backend admission still verifies them.
    Unknown execution fields retain the legacy exact-identity requirement.
    """
    from . import cuda_speech

    required = {'adapter','profile','runtime_revision','binary','binary_sha256',
                'model','model_sha256','settings','cuda'}
    annotations = {'runtime_platform','adapter_capabilities','qualification','sample_rate'}
    cuda = backend.get('cuda')
    if (required-backend.keys() or backend.keys()-required-annotations
            or not cuda_speech.matches_pinned_recipe(backend) or not isinstance(cuda,dict)
            or set(cuda)!={'source','source_sha256','worker_sha256','environment_sha256','cache'}
            or backend.get('runtime_platform') not in (None,'linux','linux_x86_64')
            or backend.get('qualification') not in (None,'experimental')
            or backend.get('sample_rate',24000)!=24000
            or backend.get('adapter_capabilities') not in (None,{
                'languages':['en'],'voice_modes':['design','clone'],'direction':'instruction'})):
        return None
    hashes = {name:backend[name] for name in ('binary_sha256','model_sha256')}
    hashes.update({name:cuda[name] for name in ('source_sha256','worker_sha256','environment_sha256')})
    if not all(isinstance(value,str) and SHA.fullmatch(value) for value in hashes.values()):
        return None
    return key({'schema_version':1,'adapter':backend['adapter'],'profile':backend['profile'],
                'runtime_revision':backend['runtime_revision'],'settings':backend['settings'],**hashes})


def intent(value):
    if not isinstance(value,str) or not LABEL.fullmatch(value):
        raise Error('performance_prompt_bank','Use a lowercase performance intent for prompt_bank.')
    return value


def definitions(config):
    from .backend import validate_request
    from .performance import validate_guidance

    entries = config.get('prompt_banks',[])
    if not isinstance(entries,list):
        raise Error('performance_prompt_bank','prompt_banks must be a list of reviewed prompt banks.')
    result = []
    scopes = set()
    for entry in entries:
        required = {'id','revision','intent','mode','backend_sha256','reference_identity','variants'}
        if (not isinstance(entry,dict) or required-entry.keys() or entry.keys()-required-{'event_kind','backend_recipe_sha256'}
                or type(entry['revision']) is not int or entry['revision']<1
                or entry['mode'] not in ('speech','vocal')
                or not all(isinstance(entry[k],str) and SHA.fullmatch(entry[k])
                           for k in ('backend_sha256','reference_identity'))
                or not isinstance(entry['variants'],list) or not entry['variants']):
            raise Error('performance_prompt_bank','A bank needs its intent, mode, revision, exact backend/reference identities and reviewed variants.')
        if 'backend_recipe_sha256' in entry and not (
                isinstance(entry['backend_recipe_sha256'],str) and SHA.fullmatch(entry['backend_recipe_sha256'])):
            raise Error('performance_prompt_bank','A portable bank needs a verified backend recipe SHA256.')
        intent(entry['id'])
        intent(entry['intent'])
        if entry['mode']=='vocal':
            intent(entry.get('event_kind'))
        elif 'event_kind' in entry:
            raise Error('performance_prompt_bank','Only a separate vocal-action bank has an event_kind.')
        backend_scope = ('recipe',entry['backend_recipe_sha256']) if 'backend_recipe_sha256' in entry else ('backend',entry['backend_sha256'])
        scope = (*[entry.get(k) for k in ('intent','mode','event_kind','reference_identity')],backend_scope)
        if scope in scopes:
            raise Error('performance_prompt_bank','More than one bank matches the same voice, backend and intended performance.')
        scopes.add(scope)
        names = set()
        variants = []
        for variant in entry['variants']:
            required = {'id','instruction','approval'} | ({'synthesis'} if entry['mode']=='vocal' else set())
            if (not isinstance(variant,dict) or required-variant.keys()
                    or variant.keys()-required-{'cfg_scale','active','seed'}
                    or not all(isinstance(variant[k],str) and variant[k].strip() for k in required)
                    or type(variant.get('active',True)) is not bool):
                raise Error('performance_prompt_bank','A variant needs an ID, acting instruction and review approval; only vocal actions supply synthetic text.')
            intent(variant['id'])
            if variant['id'] in names:
                raise Error('performance_prompt_bank','Prompt variant IDs must be unique within a bank.')
            names.add(variant['id'])
            validate_request(variant.get('synthesis','A spoken passage.'),instruction=variant['instruction'])
            validate_guidance(variant.get('cfg_scale',1))
            if 'seed' in variant and (type(variant['seed']) is not int or not 0<=variant['seed']<2**32):
                raise Error('performance_prompt_bank','A reviewed variant seed must be an integer from 0 through 4294967295.')
            variants.append({**variant,'cfg_scale':variant.get('cfg_scale',1),'active':variant.get('active',True)})
        result.append({**entry,'variants':variants})
    return result


def matching(banks, requested, backend, voice, mode, event_kind=None):
    intent(requested)
    reference = voice_identity(voice) if voice else None
    if reference is None:
        return None
    exact = key(backend)
    recipe = backend_recipe_sha256(backend)
    matches = [bank for bank in banks if bank['intent']==requested and bank['mode']==mode
                 and bank.get('event_kind')==event_kind
                 and (bank['backend_recipe_sha256']==recipe if 'backend_recipe_sha256' in bank
                      else bank['backend_sha256']==exact)
                 and bank['reference_identity']==key(reference)
                 and any(v['active'] for v in bank['variants'])]
    if len(matches)>1:
        raise Error('performance_prompt_bank','More than one reviewed bank matches this voice, backend and intended performance.')
    return matches[0] if matches else None


def bind(plan, backend, narrator, voices):
    """Freeze the choice and native seed; a resumed job never rolls again."""
    banks = definitions(plan.get('policy',{}).get('document',{}).get('performance',{}))
    previous = {}
    requested = selected = 0
    for unit in plan['utterances']:
        reaction = unit.get('reaction')
        active = reaction if reaction is not None else unit.get('performance')
        if not active and unit.get('performance_candidate',{}).get('prompt_bank'):
            raise Error('performance_prompt_bank','This backend cannot bind the requested spoken prompt bank.')
        if not active or not (selector:=active.get('prompt_bank')):
            continue
        requested += 1
        target = selector['intent'] if isinstance(selector,dict) else selector
        speaker = unit.get('cast',{}).get('speaker','narrator')
        voice = narrator if speaker=='narrator' else voices.get(speaker)
        mode = 'vocal' if reaction is not None else 'speech'
        bank = matching(banks,target,backend,voice,mode,reaction['kind'] if reaction else None)
        if bank is None:
            raise Error('performance_prompt_bank','No reviewed bank matches this exact voice, backend and intended performance.')
        if mode=='speech' and (active['synthesis']!=unit['text'] or any(
                name in active for name in ('frame_guidance','narration_instruction','tuning','control_labels'))):
            raise Error('performance_prompt_bank','A spoken prompt bank needs the unchanged words and one plain direction request.')
        bank_key = key(bank)
        # Recorded selections are immutable when old candidates are retained.
        # Preserve them even if newly inserted passages would alter adjacency.
        if (saved:=active.get('prompt_bank_selection')) and saved.get('bank_sha256')==bank_key:
            if saved.get('variant') not in {v['id'] for v in bank['variants'] if v['active']}:
                raise Error('performance_prompt_bank','A recorded prompt choice is outside its reviewed bank.')
            previous[bank_key] = saved['variant']
            if mode=='vocal':
                active['execution_state'] = 'reviewed_prompt_bank'
            selected += 1
            continue
        occurrence = unit.get('cast',{}).get('occurrence') or unit['id']
        selection_seed = unit.get('seed',42)
        draw = key([selection_seed,plan.get('source_sha256'),occurrence,bank_key])
        alternatives = [v for v in bank['variants'] if v['active']]
        varied = [v for v in alternatives if v['id']!=previous.get(bank_key)]
        variant = (varied or alternatives)[int(draw[:16],16)%len(varied or alternatives)]
        choice = {'bank':bank['id'],'revision':bank['revision'],'bank_sha256':bank_key,
                  'intent':target,'mode':mode,'variant':variant['id'],'approval':variant['approval'],
                  'backend_sha256':bank['backend_sha256'],'reference_identity':bank['reference_identity'],
                  'instruction':variant['instruction'],'cfg_scale':variant['cfg_scale'],
                  'selection_seed':selection_seed}
        if 'backend_recipe_sha256' in bank:
            choice.update(backend_recipe_sha256=bank['backend_recipe_sha256'],backend_scope='verified_recipe')
        if 'seed' in variant:
            choice['reviewed_seed'] = variant['seed']
        if mode=='vocal':
            choice['synthesis'] = variant['synthesis']
            active['execution_state'] = 'reviewed_prompt_bank'
        active['prompt_bank_selection'] = choice
        # Route among methods using the occurrence seed. A seed-qualified
        # method starts at its reviewed native seed rather than a fresh draw.
        # Explicit retakes may still resample it; retain both facts in identity.
        unit['seed'] = variant.get('seed',int(draw[16:24],16))
        previous[bank_key] = variant['id']
        selected += 1
    if requested:
        plan['performance']['prompt_banks'] = {'requested':requested,'selected':selected,'pending':requested-selected}


def request_options(selection):
    return {field:selection[field] for field in ('instruction','cfg_scale')}


def selection_identity(unit, selection):
    result = {'prompt_bank_selection':selection}
    if 'reviewed_seed' in selection:
        seed = unit.get('seed',42)
        result['prompt_bank_sampling'] = {'reviewed_seed':selection['reviewed_seed'],
            'requested_seed':seed,'reviewed_seed_retained':seed==selection['reviewed_seed']}
    return result
