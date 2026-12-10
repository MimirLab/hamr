"""Explicitly replace one actor through the saved book's normal repair pipeline."""
from copy import deepcopy

from . import cast_actor
from .core import Error,key


def edit(job,recipe,operation, *, feedback=()):
    role = operation.get('role')
    reason = operation.get('reason')
    speaking = {unit['cast']['speaker'] for unit in job['plan']['utterances'] if 'cast' in unit}
    if (operation.keys()-{'action','role','reason','brief','feedback_history'} or not isinstance(role,str)
            or role=='narrator' or role not in speaking or role not in recipe['roles']
            or 'displayed_spans' in recipe['roles'][role]
            or not isinstance(reason,str) or not 1<=len(reason.strip())<=1800
            or 'brief' in operation and not isinstance(operation['brief'],str)):
        raise Error('cast_operation','Choose a speaking character and give a reason for recasting it; '
                    'optionally include a replacement brief.')
    receipt = recipe.get('analysis',{})
    actors = receipt.get('actors',{})
    if actors.get('revision') not in cast_actor.READABLE_REVISIONS:
        raise Error('cast_analysis_setup','Creative recasting needs saved enhanced character analysis.',
                    'Prepare this book with --cast-analysis enhanced before recasting an original actor.')
    # Exported recipes share the saved analysis object. A preview must never edit it.
    recipe = deepcopy(recipe)
    receipt = recipe['analysis'];actors = receipt['actors']
    scopes = cast_actor.creative_roles(actors)
    previous = scopes.get(role,{})
    from .cast_feedback import review_history

    prior_request = ([{'id':'recast:'+previous['request_sha256'],'role':role,'area':'voice',
                       'comment':previous['feedback'],'origin':'previous_recast_request'}]
                     if previous.get('feedback') else [])
    history = review_history(role,previous.get('feedback_history',()),prior_request,feedback,
                             operation.get('feedback_history',()))
    from .cast_reference import SEEDS

    used = set(SEEDS)
    proposals = [job['plan']['full_cast'].get('dossiers',{}).get(role,{}).get('actor_proposal',{})]
    records = [job.get('actor_references',{}).get(role,{})]
    for row in job.get('cast_recast_history',()):
        if row['role']==role:
            proposals.append(row.get('proposal',{}))
            records.append(row.get('actor_reference',{}))
    used.update(seed+proposal.get('reference_seed_offset',0) for proposal in proposals for seed in SEEDS)
    used.update(seed+previous.get('reference_seed_offset',0) for seed in SEEDS)
    used.update(seed for record in records if type(seed:=(record.get('take') or {}).get('seed')) is int)
    actors['creative_casting_roles'] = {**scopes,role:{
        'generation':previous.get('generation',0)+1,'reference_seed_offset':max(used)-min(SEEDS)+1,
        'request_sha256':key({'operation':operation,'feedback_history':history}) if history else key(operation),
        'feedback':reason,'feedback_decision':'rejected',
        **({'feedback_history':history} if history else {})}}
    actors['complete'] = False
    cast_actor.refresh_contrasts(actors,{role})
    receipt['sha256'] = key({name:value for name,value in receipt.items() if name!='sha256'})
    recipe['roles'][role].pop('voice',None)
    if 'brief' in operation:
        if operation['brief'].strip():
            recipe['roles'][role]['brief'] = operation['brief']
        else:
            recipe['roles'][role].pop('brief',None)
    return recipe


def release(job,prior_cast,prior_recipe,operation):
    """Archive the rejected actor and detach only its active reference bindings."""
    role = operation['role']
    actors = prior_recipe.get('analysis',{}).get('actors',{})
    request = job['plan']['policy']['full_cast']['analysis']['actors']['creative_casting_roles'][role]
    history = {'role':role,'revision':job['revision'],'generation':request['generation'],
               'reason':operation['reason'],
               'role_settings':deepcopy(prior_recipe.get('roles',{}).get(role,{})),
               'clips':{unit['id']:job['clips'][unit['id']] for unit in job['plan']['utterances']
                        if unit['cast']['speaker']==role and unit['id'] in job.get('clips',{})}}
    for field,source in (
        ('profile',actors.get('profiles',{})),('persona',actors.get('creative_personas',{})),
        ('proposal',prior_cast.get('dossiers',{})),('actor_reference',job.get('actor_references',{})),
        ('voice',job.get('cast_voices',{})),('selection',job.get('cast_voice_selections',{}))):
        if role in source:
            history[field] = deepcopy(source[role].get('actor_proposal',{}) if field=='proposal' else source[role])
    job.setdefault('cast_recast_history',[]).append(history)
    for unit in history['clips']:
        job['clips'].pop(unit,None)
    for field in ('actor_references','cast_voices','cast_voice_selections'):
        job.get(field,{}).pop(role,None)
    return {role}
