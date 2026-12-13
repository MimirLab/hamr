"""Check exact speaker tickets against today's planner without editing a job."""

from collections import defaultdict
from copy import deepcopy

from . import cast_tickets, jobs, planner
from .core import Error, digest
from .dialogue_identity import in_scene,normalize_name,scene_scope
from .source_projection import decision_projection


def _ranges(tickets):
    ranges = defaultdict(list)
    for ticket in tickets:
        for part in ticket['parts']:
            ranges[part['block']].append((part['start'],part['end']))
    return ranges


def _replan(job,tickets,source_only):
    policy = deepcopy(job['plan']['policy'])
    policy.pop('context_implementation',None)
    policy.pop('chapters',None)
    cast = policy.get('full_cast')
    if not isinstance(cast,dict):
        cast = policy['full_cast'] = {}
    ranges = _ranges(tickets)
    cast['spans'] = [span for span in cast.get('spans',())
                     if not any(span['start']<right and left<span['end']
                                for left,right in ranges.get(span['block'],()))]
    if source_only:
        cast.pop('analysis',None)
    return planner.plan(jobs.document(job),policy,job['plan'].get('aliases')), 'saved_analysis' if cast.get('analysis') else 'source_only'


def reading_index(plan):
    readings = defaultdict(list)
    for unit in plan['utterances']:
        cast = unit.get('cast',{})
        for part in cast.get('reading_parts',()):
            readings[part['block']].append((part['start'],part['end'],cast['speaker']))
    return readings


def _checked_speakers(ticket,blocks,decisions,readings):
    actors = set()
    for part in ticket['parts']:
        block,start,end = (part[k] for k in ('block','start','end'))
        source = blocks.get(block,{}).get('source','')
        decision = decisions.get(block,{})
        spoken = decision.get('spoken') or ''
        if not (0<=start<end<=len(source) and digest(source[start:end].encode())==part['sha256'] and spoken):
            return None
        span = decision_projection(source,decision).span(start,end)
        if span is None:
            return None
        left,right = span
        if not 0 <= left < right <= len(spoken) or any(
                0 < edge < len(spoken) and spoken[edge-1].isalnum() and spoken[edge].isalnum()
                for edge in (left,right)):
            return None
        prefix = len(decision.get('spoken_prefix',''))
        needed = {pos+prefix for pos in range(left,right) if spoken[pos].isalnum()}
        if not needed:
            return None
        covered = set()
        speakers = set()
        for low,high,speaker in readings.get(block,()):
            used = needed.intersection(range(max(left+prefix,low),min(right+prefix,high)))
            if used:
                speakers.add(speaker)
                covered.update(used)
        if covered!=needed:
            return None
        actors.update(speakers)
    return actors


def _ticket_scene(ticket,fragments):
    """Derive the expected local scope from source positions, never the chosen actor."""
    scenes = set()
    for part in ticket['parts']:
        found = {row['scene'] for row in fragments if any(
            p['block']==part['block'] and p['start']<part['end'] and part['start']<p['end']
            for p in row['parts'])}
        if len(found)!=1:
            return None
        scenes.update(found)
    return next(iter(scenes)) if len(scenes)==1 else None


def _speaker_result(ticket,roles,blocks,decisions,readings,identity_links=(),*,scene=None):
    actors = _checked_speakers(ticket,blocks,decisions,readings)
    if not actors:
        return {'status':'inconclusive','reason':'The exact reading range could not be verified.'}
    result = {'actual':[{'id':actor,'label':roles.get(actor,{}).get('label',actor)} for actor in sorted(actors)]}
    target = ticket['expected']
    identifier = target.get('id')
    if identifier in roles:
        expected = {identifier}
    else:
        linked = {link['role'] for link in identity_links
                  if identifier and link.get('kind') == 'alias' and link.get('from_role') == identifier
                  and link.get('role') in roles}
        expected = linked or {
            actor for actor,role in roles.items()
            if normalize_name(target['label']) in {normalize_name(form) for form in (role['label'],*role.get('aliases',()))}}
    if 'scope' in target:
        if target['scope']!='occurrence_scene' or scene is None:
            return {**result,'status':'inconclusive','reason':'The expected local role needs one verified quotation scene.'}
        expected = {role for role in expected if in_scene(scene_scope(roles[role]),scene)}
        result['expected_scene'] = scene
    if len(expected)>1:
        return {**result,'status':'inconclusive','reason':'The expected speaker matches more than one role.'}
    return {**result,'status':'already_correct' if actors==expected else 'still_wrong'}


def verify(store,ids,*,source_only=False):
    available = {row['id']:row for row in cast_tickets.inspect(store)['tickets']}
    groups = defaultdict(list)
    for identifier in dict.fromkeys(ids):
        if identifier not in available:
            raise Error('cast_ticket',f'Speaker ticket not found: {identifier}.')
        ticket = available[identifier]
        groups[ticket['job']].append(ticket)
    checks = []
    for job_id,tickets in groups.items():
        job = store.get(job_id)
        if not job.get('plan',{}).get('full_cast') or any(
                ticket['source_sha256']!=job['document']['source_sha256'] for ticket in tickets):
            checks.extend({'ticket':row['id'],'status':'inconclusive','reason':'The saved Full Cast source does not match.'}
                          for row in tickets)
            continue
        plan,mode = _replan(job,tickets,source_only)
        roles = {row['id']:row for row in plan['full_cast']['roles']}
        blocks = {row['id']:row for row in job['document']['blocks']}
        decisions = {row['block']:row for row in plan['decisions']}
        readings = reading_index(plan)
        checks.extend({'ticket':row['id'],'expected':row['expected'],'rule_revision':plan['rule_revision'],
                       'plan_sha256':plan['plan_sha256'],'mode':mode,
                       **_speaker_result(row,roles,blocks,decisions,readings,
                                         plan['full_cast'].get('identity_links',()),
                                         scene=_ticket_scene(row,plan['full_cast'].get('quotation_fragments',()))
                                         if row['expected'].get('scope')=='occurrence_scene' else None)} for row in tickets)
    return {'schema_version':1,'checks':checks}
