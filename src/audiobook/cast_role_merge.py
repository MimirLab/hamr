"""Apply source-bound reader decisions to the resolved cast graph."""

from collections import defaultdict

from .core import Error
from .dialogue_identity import scene_scope


def resolve(config, roles, source_sha):
    merges = config.get('role_merges',{})
    if not isinstance(merges,dict) or any(
        not isinstance(target,str) or source==target or source=='narrator' or target=='narrator'
        or source not in roles or target not in roles for source,target in merges.items()
    ):
        raise Error('cast_role_merge','Each merge needs two distinct speaking roles in this edition.')
    if merges and config.get('source_sha256')!=source_sha:
        raise Error('cast_role_merge','Role merges must be linked to this edition’s exact source.')
    redirects = {}
    for source in merges:
        visited = {source}
        target = merges[source]
        while target in merges:
            if target in visited:
                raise Error('cast_role_merge','A role cannot merge back into itself.')
            visited.add(target)
            target = merges[target]
        redirects[source] = target
    return redirects


def shared_group(group, redirects, *, overridden=False):
    members = {}
    for row in group['members']:
        speaker = redirects.get(row['speaker'],row['speaker'])
        members.setdefault(speaker,{**row,'speaker':speaker})
    if not overridden and len(members)!=len(group['members']):
        raise Error('cast_role_merge_shared','These roles perform a shared line as separate speakers.',
                    'Edit the source occurrence first if the shared assignment is incorrect.')
    return {**group,'members':list(members.values())}


def apply(analysis, redirects, *, identity_links=None):
    roles = analysis.roles
    graph = analysis.discovery
    overridden = {row['shared_dialogue']['id'] for block,spans in graph['spans'].items()
                  for row in spans if 'shared_dialogue' in row and any(
                      span['start']<row['end'] and row['start']<span['end']
                      for span in analysis.manual.get(block,()))}
    unions = defaultdict(list)
    for source,target in redirects.items():
        unions[target].append(roles[source])
    for target,retired in unions.items():
        canonical = roles[target]
        scopes = [scene_scope(role) for role in (canonical,*retired)]
        if None in scopes:
            canonical.pop('scope_scenes',None)
            canonical['scope_scene'] = None
        else:
            canonical['scope_scenes'] = sorted({scene for scope in scopes
                for scene in (scope if isinstance(scope,list) else [scope])})
        forms = [form for role in retired if None not in scopes or scene_scope(role) is None
                 for form in (role['label'],*role.get('aliases',()))]
        if forms:
            canonical['aliases'] = list(dict.fromkeys([*canonical.get('aliases',()),*forms]))
        for role in retired:
            graph['identity_links'].append(identity_links[role['id']] if identity_links is not None else
                                          {'kind':'reader_merge','role':target,'from_role':role['id'],
                                           'forms':[role['label'],canonical['label']]})

    def rewrite(row):
        speaker = row.get('speaker')
        if speaker in redirects:
            row['speaker'] = redirects[speaker]
            if 'start' in row and row.get('basis')!='manual':
                row.setdefault('presentation_label',roles[speaker]['label'])
        if 'speakers' in row:
            row['speakers'] = list(dict.fromkeys(redirects.get(speaker,speaker) for speaker in row['speakers']))
        if group:=row.get('shared_dialogue'):
            row['shared_dialogue'] = shared_group(group,redirects,overridden=group['id'] in overridden)
        if 'candidates' in row:
            candidates = {}
            for entry in row['candidates']:
                target = redirects.get(entry['speaker'],entry['speaker'])
                candidates.setdefault(target,{**entry,'speaker':target})
            row['candidates'] = list(candidates.values())

    for rows in (graph['quotation_fragments'],graph['dialogue_turns'],graph['viewpoints'].values(),
                 *graph['spans'].values(),*analysis.manual.values()):
        for row in rows:
            rewrite(row)
    for mention in graph['mentions']:
        mention['entity'] = redirects.get(mention['entity'],mention['entity'])
    for observation in graph.get('naming_observations',()):
        for field in ('owner','claimant','subject'):
            observation[field] = redirects.get(observation[field],observation[field])
        observation['alias_roles'] = sorted({redirects.get(role,role) for role in observation['alias_roles']})
        for statement in observation['independent_statements']:
            statement['owners'] = sorted({redirects.get(role,role) for role in statement['owners']})
    for turn,speaker in graph['narrated_subjects'].items():
        graph['narrated_subjects'][turn] = redirects.get(speaker,speaker)
    for source in redirects:
        del roles[source]
