"""Bind reported names to the portrayal in effect at that source location."""

from collections import Counter, defaultdict
import re

from .core import digest, key
from .dialogue_identity import PERSON_TOKEN, normalize_name, source_at
from .dialogue_titles import interaction
from .dialogue_visits import narrative


NAME = rf"(?P<name>(?i:the)\s+{PERSON_TOKEN})(?![\w’']|-(?!-))"
CHILD = 'the baby'
ORIGIN = re.compile(
    rf'(?<!\w){NAME}\.\s+(?P<subject>He|She) was {CHILD},\s+'
    r'and they called (?P<object>him|her) that\b')
GROWTH = re.compile(
    rf'(?<!\w){NAME}\s+(?:suddenly|instantly|abruptly)'
    r'(?:\s+and\s+[a-z]+ly)?\s+grew up(?=[.!])')
APPEARANCE = re.compile(rf'(?<!\w)(?:was|is)\s+{NAME}\s*(?:--|—|–)\s*grown up[.!]')
RESTORATION = re.compile(
    r'(?<!\w)(?i:the)\s+grown-up\s+(?P<name>'+PERSON_TOKEN+r')(?![\w’\x27-])'
    r'(?:\s*\([^.!?]{1,100}\))?\s+(?:was gone for (?:ever|good)|vanished for good)[.!]')
RETURN = re.compile(rf'(?<!\w){NAME}\s+(?:was|became)\s+(?:a|the)\s+baby again[.!]')
RETURN_AGE = re.compile(
    r'(?<!\w)(?i:the)\s+(?:[a-z-]+\s+){0,4}(?:one|two|three|[1-3])-year-old\s+'
    rf'(?P<name>{PERSON_TOKEN})(?![\w’\x27-])')


def witnesses(text, quotes, locations, limit, scene):
    """Retain narration assertions and their unchanged source intervals."""
    if not any(phrase in text for phrase in ('grew up', 'called ', 'grown up', 'grown-up')):
        return
    prose = narrative(text, quotes, 0, limit)
    offsets = [first for _,first,_ in locations]
    originals = {block.id:block.source for block,_,_ in locations}
    for kind,pattern in (('origin',ORIGIN),('begin',GROWTH),('adult',APPEARANCE),('end',RESTORATION),
                         ('return',RETURN),('return_age',RETURN_AGE)):
        for match in pattern.finditer(prose):
            if kind=='origin' and (match['subject'],match['object']) not in (('He','him'),('She','her')):
                continue
            if not (part:=source_at(locations,offsets,*match.span())):
                continue
            if originals[part['block']][part['start']:part['end']]!=match[0]:
                continue
            name = normalize_name(match['name'])
            if kind in ('end','return_age'):
                name = 'the '+name
            if kind=='origin' and interaction(prose,name,CHILD,{}):
                continue
            yield name,kind,{**part,'sha256':digest(match[0].encode()),'scene':scene}


def reconcile(observations, witnessed, blocks, initial_roles, source_sha, manner):
    """Route exact local tags through a positively established change and return."""
    found = defaultdict(lambda:defaultdict(list))
    for name,kind,proof in witnessed:
        found[name][kind].append(proof)
    origins = Counter(proof['scene'] for kinds in found.values() for proof in kinds['origin'])
    block_order = {block.id:index for index,block in enumerate(blocks)}
    originals = {block.id:block.source for block in blocks}

    def position(part, edge):
        return block_order[part['block']],part[edge]

    links = []
    for name,kinds in found.items():
        if any(len(kinds[kind])!=1 for kind in ('origin','begin','adult','end')):
            continue
        origin, begin, adult, end = (kinds[kind][0] for kind in ('origin','begin','adult','end'))
        if (origins[origin['scene']]!=1
                or not position(origin,'end')<position(begin,'start')<position(adult,'start')<position(end,'start')):
            continue
        child = CHILD
        grown = 'the grown-up '+name.removeprefix('the ')
        new = 'the new '+name.removeprefix('the ')
        forms = (name,child,grown,new)
        recovered = [proof for kind in ('return','return_age') for proof in kinds[kind]
                     if proof['block']==end['block'] and abs(proof['end']-end['start'])<=240]
        restored = max(position(end,'end'),position(recovered[0],'end')) if len(recovered)==1 else None
        target = defaultdict(list)
        explicit = False
        for report in observations:
            printed = report['actor']
            label = normalize_name(printed)
            stem = label if label in forms else manner.sub('',label)
            if stem not in forms:
                continue
            original = 'character:'+key([source_sha,label,report['scene']])[:24]
            if original in initial_roles or 'surface_actor' in report:
                explicit = True
                break
            if report['basis']!='explicit_reporting_clause' or report.get('voice_source'):
                continue
            left = position(report['parts'][0], 'start')
            right = position(report['parts'][-1], 'end')
            tag = block_order[report['block']],report['mention_start']
            after_origin = position(origin,'end') <= min(left,tag)
            grown_now = position(begin,'end') <= min(left,tag) and max(right,tag) < position(end,'start')
            child_now = after_origin and (max(right,tag)<position(begin,'start')
                                        or restored is not None and min(left,tag)>=restored)
            if grown_now and stem in (name,grown,new):
                target[grown].append((report,printed,stem))
            elif child_now and (stem==name or stem==child and report['scene']==origin['scene']):
                target[child].append((report,printed,stem))
        if explicit or not (target[child] and target[grown]):
            continue
        labels = {}
        scopes = {}
        for stage, rows in target.items():
            canonical = [(report,printed) for report,printed,stem in rows if stem==stage
                         and normalize_name(printed)==stage]
            scopes[stage] = canonical[0][0]['scene'] if canonical else rows[0][0]['scene']
            labels[stage] = min((label for report,label in canonical
                                if report['scene']==scopes[stage]),default=stage)
            for report,printed,stem in rows:
                if normalize_name(printed)!=stem:
                    start,stop = report['mention_start'],report['mention_end']
                    raw = originals[report['block']][start:stop]
                    if (tail:=manner.search(raw)) and normalize_name(raw[:tail.start()])==stem:
                        gap = len(raw)-tail.start()
                        report['mention_end'] -= gap
                        first,last = report['scene_mention']
                        report['scene_mention'] = first,last-gap
                        printed = ' '.join(raw[:tail.start()].split())
                report['surface_actor'] = printed
                report['actor'] = labels[stage]
                report['portrayal_scope'] = scopes[stage]
        links.append({'child':child,'adult':grown,'forms':list(dict.fromkeys(
                          [name,child,grown,*(stem for rows in target.values() for _,_,stem in rows)])),
                      'scopes':scopes,
                      'evidence':[origin,begin,adult,end,*recovered]})
    return links


def bind(links, bindings, roles, observations):
    """Keep one character relation and two independently scoped speaking roles."""
    for link in links:
        child,adult = (bindings.get((link[stage],link['scopes'][link[stage]]))
                       for stage in ('child','adult'))
        if not child or not adult or child==adult:
            continue
        for label,role in ((link['child'],child),(link['adult'],adult)):
            roles[role]['scope_scenes'] = sorted({row['scene'] for row in observations
                if 'portrayal_scope' in row and normalize_name(row['actor'])==label})
        roles[adult]['portrayal_of'] = child
        yield {'kind':'temporary_portrayal','role':adult,'of_role':child,
               'forms':link['forms'],'evidence':link['evidence']}
