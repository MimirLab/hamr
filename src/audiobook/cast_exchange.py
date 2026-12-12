"""Independent shadow readings of connected dialogue, on the existing resident."""
import json
import re
import time
from copy import copy

from .cast_attribution import (clarification_witness, covers_attribution_witness,
                               directed_reply, paragraph_witness, reporting_witnesses)
from .core import Error, digest, fault, key

GUIDE = """Read the exchange as fiction. Identify who actually utters each requested turn.
Follow interrupted speech, re-entry, newly arrived speakers and monologues. A new paragraph
need not mean a change. Consider the best rival and what distinguishes them. Someone addressed,
described, imitated or quoted need not be speaking. For a letter distinguish the reader from
the writer. Contrast lists are unordered local possibilities only. You can choose ANY allowed
role. Select absent for an unlisted person, unknown for ambiguity, prose for non-dialogue.
Choose a link only if its relation actually distinguishes this speaker here, else none."""


def neighbors(passages, eligible, target):
    """Include eligible neighbors even when only the center is being measured."""
    i = passages.fragment_indices[target['id']]
    start,end = passages.range(target)
    candidates = [target]
    for step in (-1,1):
        for j in (i+step,i+2*step):
            if not 0<=j<len(passages.fragments):
                break
            other = passages.fragments[j]
            if other['scene']!=target['scene'] or other.get('narrative_use'):
                break
            a,b = passages.range(other)
            if max(end,b)-min(start,a)>max(1800,end-start):
                break
            row = eligible.get(other['id'])
            if row and bool(row.get('spoken_form'))==bool(target.get('spoken_form')):
                candidates.append(row)
                break
    return sorted(candidates,key=passages.range)


def addressed_title(passages,target,owner):
    from .dialogue_context import vocative

    role = passages.analysis.roles[owner]
    names = {label.removeprefix('the '):owner for label in (role['label'],*role.get('aliases',()))}
    start,end = passages.range(target)
    return vocative(passages.text[start+1:end-1],names)==owner


def continued_report(passages, target):
    """A printed subject and its own intervening action, never a guessed turn."""
    from .dialogue_analysis import REPORTED_ACTION
    from .cast_attribution import REPORTING_WITNESS
    from .dialogue_context import HANDOFF, REPORTING_HANDOFF, SUBJECT_CHANGE

    i = passages.fragment_indices[target['id']]
    if not i or len(target['parts'])!=1 or target.get('reporting_parts'):
        return
    lead = passages.fragments[i-1]
    part = lead.get('mention')
    block = target['parts'][0]['block']
    if (not part or part['block']!=block or lead['scene']!=target['scene']
            or lead.get('basis')!='explicit_reporting_clause' or len(lead['parts'])!=1
            or lead['parts'][0]['block']!=block or lead.get('narrative_use')
            or passages.analysis.manual.get(block)):
        return
    origin = passages.starts[block]
    left = passages.range(lead)[1]-origin
    start,end = passages.range(target)
    text = passages.text[origin:origin+len(passages.analysis.blocks[block].source)]
    a,b = part['start'],part['end']
    aside = text[b:start-origin].rstrip()
    interrupted = (text[left-2:left-1]==',' and text[start-origin+1:start-origin+2].islower()
                   and re.fullmatch(r',\s+[a-z]+ing(?:\s+[a-z]+){0,20},',aside)
                   and not (HANDOFF.search(aside) or REPORTING_HANDOFF.search(aside) or SUBJECT_CHANGE.search(aside)))
    if (not left<a<b<start-origin or text[end-origin:].strip()
            or not REPORTING_WITNESS.fullmatch(text[left:a].strip())
            or not (interrupted or REPORTED_ACTION.fullmatch(aside))):
        return
    # Resolve the mention again. Its exact boundaries alone don't identify the actor.
    name = ' '.join(text[a:b].split()).casefold()
    owner = lead['speaker']
    mentions = [m for m in passages.analysis.discovery['mentions']
                if m['block']==block and a<m['end'] and m['start']<start-origin]
    matches = {k for k in target['roles'] if any(n.casefold()==name
               for r in [passages.analysis.roles[k]] for n in (r['label'],*r.get('aliases',())))}
    if (matches=={owner} and owner not in passages.addressees(target)
            and not addressed_title(passages,target,owner) and mentions
            and all((m['start'],m['end'],m['entity'])==(a,b,owner) for m in mentions)):
        return 'continued_report',owner,[{'block':block,'start':left,'end':start-origin,
            'visible_sha256':digest(text[left:start-origin].encode())}]


def links(passages, target, source, *, enriched=False):
    """Recompute the relation, actor, exact visible slices and possible contradictions."""
    from .cast_analysis import valid_attribution_part
    window = {p['block']:p for p in source}
    possible = [('report',role,[part]) for role,_,part in reporting_witnesses(passages,target)]
    if not target.get('spoken_form') and not target.get('narrative_use'):
        if enriched and (proof:=continued_report(passages,target)):
            possible.append(proof)
        for relation,find in [('clarification',clarification_witness),('reply',directed_reply),
                              ('paragraph',paragraph_witness)]:
            if hit:=find(passages,target):
                possible.append((relation,hit[0],hit[1]['parts']))
    return {f'w{i}':{'relation':relation,'owner':owner,'parts':parts}
            for i,(relation,owner,parts) in enumerate(possible,1)
            if owner in target['roles'] and covers_attribution_witness(window,{'parts':parts})
            and all(valid_attribution_part(passages.analysis,p) for p in parts)}


def request(passages,batch,context,only=None,reverse=False,*,enriched=False):
    visible = copy(passages)
    visible.fixed = []
    visible.fixed_edges = []
    _,data,base,rows,roles,source = visible.evidence(batch,850,context)
    payload = {k:v for k,v in data.items() if k in (
        'roles','source','performed','third_person_speech','addressed_person','possible_addressees')}
    if reverse:
        payload['roles'] = dict(reversed(payload['roles'].items()))
    slots = {owner:slot for slot,owner in roles.items()}
    fields = {}
    proofs = {}
    payload.update(allowed={},contrast={},links={})
    def enum(items):
        return {'type':'string','enum':items}
    for slot,row in rows.items():
        menu = base['properties'][slot]['enum'][1:]
        if reverse:
            menu.reverse()
        payload['allowed'][slot] = menu
        # Names outside this turn only. Never expose a previous decision or score.
        left,tail = data['source'].split('<'+slot+'>',1)
        right = tail.split('</'+slot+'>',1)[1]
        distances = {}
        for k in menu:
            actor = data['roles'][k]
            labels = [actor['name'],*actor['aliases']]
            pattern = r'(?<!\w)(?:'+'|'.join(re.escape(n) for n in labels if n)+r')(?!\w)'
            distance = min([len(left)-m.end() for m in re.finditer(pattern,left,re.I)]+
                           [m.start() for m in re.finditer(pattern,right,re.I)]+[float('inf')])
            if distance<float('inf'):
                distances[k] = distance
        near = sorted(distances,key=lambda k:(distances[k],k))[:3]
        payload['contrast'][slot] = [k for k in menu if k in near]
        proofs[slot] = links(passages,row,source,enriched=enriched)
        payload['links'][slot] = {name:{'speaker':slots[p['owner']],'relation':p['relation'],
            'words':[visible.text[visible.starts[x['block']]+x['start']:visible.starts[x['block']]+x['end']]
                     for x in p['parts']]} for name,p in proofs[slot].items()}
        if only is None or row['id']==only:
            fields[slot] = {'type':'object','properties':{
                'speaker':enum(['unknown','absent','prose',*menu]),
                'link':enum(['none',*proofs[slot]])},'required':['speaker','link'],'additionalProperties':False}
    payload['requested'] = list(fields)
    prompt = [{'role':'system','content':GUIDE},
              {'role':'user','content':json.dumps(payload,ensure_ascii=False)}]
    schema = {'type':'object','properties':fields,'required':list(fields),'additionalProperties':False}
    return prompt,schema,source,roles,rows,proofs


def evaluate(runtime,passages,batch,context,only=None,reverse=False,*,enriched=False):
    prompt,schema,source,roles,rows,proofs = request(passages,batch,context,only,reverse,enriched=enriched)
    fields = schema['properties']
    start = time.monotonic()
    reply,observed = runtime.decide(prompt,schema,28*len(fields)+16)
    if not isinstance(reply,dict) or reply.keys()!=fields.keys():
        raise Error('cast_analysis_reply','Incomplete exchange reply.')
    results = {}
    for slot,shape in fields.items():
        v = reply[slot]
        if (not isinstance(v,dict) or v.keys()!=shape['properties'].keys() or any(
                v[k] not in spec['enum'] for k,spec in shape['properties'].items())):
            raise Error('cast_analysis_reply','Invalid exchange role or relation.')
        target = rows[slot]
        speaker = roles.get(v['speaker'])
        proof = proofs[slot].get(v['link'])
        listeners = passages.addressees(target)
        verified = (speaker in target['roles'] and speaker not in listeners and proof
                    and proof['owner']==speaker and {p['owner'] for p in proofs[slot].values()}=={speaker}
                    and proof==links(passages,target,source,enriched=enriched).get(v['link']))
        results[target['id']] = {'raw':speaker,'choice':v['speaker'],'listeners':sorted(listeners),
                                 'link':v['link'],'support':proof if verified else None}
    return {'request_sha256':key([prompt,schema,source]),'reply_sha256':key(reply),
            'roster':roles,'source':source,'observed':observed,'results':results,
            'seconds':time.monotonic()-start}


def compare_exchanges(runtime,passages,pending,selected,receipt,checkpoint,expired):
    study = receipt['speaker_comparison']
    context = receipt['profile']['context']
    eligible = {t['id']:t for t in pending}
    results = study.setdefault('exchange',{})
    for target in selected:
        identifier = target['id']
        incumbent = receipt['decisions'][identifier]['speaker']
        row = results.setdefault(identifier,{'incumbent':incumbent,'parts':target['proof']})
        if not incumbent or incumbent not in target['roles']:
            row['skip'] = 'abstained' if not incumbent else 'outside_roster'
            continue
        batch = neighbors(passages,eligible,target)
        for phase in ('isolated','joint'):
            if phase=='joint':
                single = row['isolated'].get('results',{}).get(identifier,{})
                alternative = single.get('raw')
                if not alternative or alternative==incumbent:
                    break
            if phase in row:
                continue
            if expired():
                study['stop'] = 'time'
                checkpoint()
                return
            try:
                run = evaluate(runtime,passages,batch,context,
                               identifier if phase=='isolated' else None,study['settings']['reverse'],
                               enriched=study['settings'].get('source_links',False))
            except Error as error:
                if error.code=='local_text_timeout':
                    study['stop'] = error.code
                    checkpoint()
                    return
                if error.code not in ('local_text_context','local_text_reply','cast_analysis_reply'):
                    raise
                run = {'failure':error.code}
            row[phase] = run
            checkpoint()
            fault('after_cast_exchange_review')
        joint = row.get('joint',{}).get('results',{}).get(identifier,{})
        # Agreement is a review lead only. A matching display name is insufficient.
        if (joint and alternative==joint['raw'] and alternative in target['roles']
                and alternative not in passages.addressees(target)
                and not (study['settings'].get('source_links') and addressed_title(passages,target,alternative))
                and row['isolated']['source']==row['joint']['source']):
            row['candidate'] = alternative
        row['shadow'] = incumbent
        checkpoint()


def challenges(passages,eligible,receipt):
    """Check saved evidence against current owners before exposing any review lead."""
    from .cast_decision import comparison_binding

    study = receipt['speaker_comparison']
    settings = study.get('settings',{})
    if not settings.get('selective') or not study.get('complete'):
        return
    wanted = set(settings.get('targets',()))
    pending = list(eligible.values())
    rows = [t for t in pending if t['id'] in receipt['proposals'] and (not wanted or t['id'] in wanted)]
    if (study.get('profile')!=receipt['profile'] or any(t['id'] not in receipt['decisions'] for t in rows)
            or study.get('binding')!=comparison_binding(passages,pending,receipt,settings,rows)):
        return
    for target in rows:
        k = target['id']
        row = study['exchange'].get(k,{})
        person = row.get('candidate')
        if (not person or person not in target['roles'] or person in passages.addressees(target)
                or row.get('parts')!=target['proof'] or not (incumbent:=receipt['decisions'][k]['speaker'])
                or incumbent!=row['incumbent'] or person==incumbent):
            continue
        answers = [row[a]['results'][k] for a in ('isolated','joint')]
        if any(v['raw']!=person for v in answers) or row['isolated']['source']!=row['joint']['source']:
            continue
        flag = {'fragment':k,'parts':target['proof'],'incumbent':incumbent,'alternative':person}
        options = links(passages,target,row['joint']['source'],enriched=settings.get('source_links',False))
        proof = answers[0]['support']
        if proof and {v['owner'] for v in options.values()}=={person} and all(
                v['support']==proof==options.get(v['link']) for v in answers):
            flag['witness'] = proof
        yield flag
