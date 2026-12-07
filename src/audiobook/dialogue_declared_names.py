"""Join source names through a speaker's directly witnessed self-identification."""

from bisect import bisect_right
from collections import defaultdict
import re

from .core import digest
from .dialogue_identity import PERSON_TOKEN, normalize_name, person_name, source_role_id


SELF_NAME = re.compile(
    rf"(?:I am|My name is|The name(?: is|[’']s)) "
    rf"(?P<name>{PERSON_TOKEN}(?:[ \t]+{PERSON_TOKEN}){{0,2}})(?=[.,!])")
OCCUPATION = re.compile(
    r', (?:a|an) (?P<occupation>[A-Za-z]+(?: [A-Za-z]+){0,2}) of (?:the )?')
VOCAL_LEAD = re.compile(
    rf'(?P<name>{PERSON_TOKEN}(?:[ \t]+{PERSON_TOKEN}){{0,2}}) '
    r'cleared (?:his|her|their) throat\.[ \t]+')


def aliases(scenes, reports, bindings):
    """Require an own-name statement and a separately named, local vocal lead."""
    from .character_review import witness
    from .dialogue_context import protected_ownership
    from .dialogue_titles import interaction

    full_forms = defaultdict(set)
    for form,scope in bindings:
        if scope is None and ' ' in form:
            full_forms[form.split()[0]].add(form)
    links = {}
    spoken_scenes = []
    for _,text,quotes,_ in scenes:
        by_label = defaultdict(list)
        for row in quotes:
            if report:=reports.get(row['fragment']['id']):
                by_label[normalize_name(report['actor'])].append(report)
        spoken_scenes.append((text,by_label))
    for _,text,quotes,locations in scenes:
        offsets = [start for _,start,_ in locations]
        blocks = {block.id:block for block,_,_ in locations}

        def exact(start,end):
            part = witness(locations,offsets,text,start,end)
            if (part and not protected_ownership(blocks[part['block']],part)
                    and digest(blocks[part['block']].source[part['start']:part['end']].encode())==part['sha256']):
                return part
            return None

        for index,row in enumerate(quotes):
            fragment = row['fragment']
            if (len(fragment['parts'])!=1 or fragment.get('continued')
                    or fragment.get('narrative_use') or fragment.get('spoken_form')):
                continue
            declaration = SELF_NAME.match(text,row['start']+1,row['end']-1)
            if not declaration or not person_name(declaration['name']):
                continue
            full = normalize_name(declaration['name'])
            short = full.split()[0]
            block_index = bisect_right(offsets,row['start'])-1
            _,start,_ = locations[block_index]
            lead = VOCAL_LEAD.fullmatch(text,start,row['start'])
            evidence = []
            if lead and normalize_name(lead['name'])==short:
                evidence.append(exact(*lead.span()))
            elif index:
                previous = quotes[index-1]
                previous_index = bisect_right(offsets,previous['start'])-1
                if previous_index!=block_index-1:
                    continue
                _,earlier,_ = locations[previous_index]
                lead = VOCAL_LEAD.fullmatch(text,earlier,previous['start'])
                after = re.match(rf'[ \t]+{re.escape(declaration["name"])} '
                                 r'(?:gave (?:a |an )?[^.!?;“”"\n]{1,45}|bowed|nodded|smiled)\.',
                                 text[row['end']:locations[block_index][2]])
                if not lead or normalize_name(lead['name'])!=short or not after:
                    continue
                evidence.extend((exact(*lead.span()),
                                 exact(row['end']+after.start(),row['end']+after.end())))
            else:
                continue
            if (short,None) not in bindings:
                continue
            if ' ' in full:
                if full_forms[short]!={full} or (full,None) not in bindings:
                    continue
                pair,basis = (short,full),'vocal_self_identified_name'
            else:
                occupation = OCCUPATION.match(text,declaration.end(),row['end']-1)
                if not occupation:
                    continue
                words = normalize_name(occupation['occupation']).split()
                # Use a title actually declared by this speaker, never a global
                # profession dictionary or a bare office from another scene.
                candidates = [f'{" ".join(words[n:])} {short}' for n in range(len(words))]
                candidates = [form for form in candidates if (form,None) in bindings]
                if len(candidates)!=1:
                    continue
                titled = candidates[0]
                replacement = re.compile(r'\b(?:another|new|former|next|acting|deputy|late)\s+'
                                         +re.escape(titled)+r'(?![\w’\x27-])',re.I)
                if any(replacement.search(scene_text) for scene_text,_ in spoken_scenes):
                    continue
                named = [report for report in reports.values()
                         if normalize_name(report['actor'])==titled
                         and report.get('scene')==fragment['scene']]
                if not named:
                    continue
                evidence.extend((exact(*occupation.span()),exact(*named[0]['scene_mention'])))
                pair,basis = (short,titled),'self_declared_occupation'
            if (bindings[pair[0],None]==bindings[pair[1],None]
                    or any(interaction(scene_text,*pair,by_label) for scene_text,by_label in spoken_scenes)):
                continue
            evidence.append(exact(*declaration.span()))
            if all(evidence):
                links.setdefault(pair,(evidence,basis))
    return links


def merge_exported(bindings,roles,fixed,preferred,alternate,evidence,source,*,basis,redirected,distinct=None):
    """A native exported roster may retain one compatible, explicitly chosen actor."""
    from .character_review import merge_alias

    pair = [bindings[form,None] for form in (preferred,alternate)]
    if pair[0]==pair[1] or any(role!=source_role_id(source,roles[role]['label'],None) for role in pair):
        return None
    fields = ('voice','brief')
    for field in fields:
        if len({roles[role][field] for role in pair if roles[role].get(field)})>1:
            return None
    keep = next((role for role in pair if roles[role].get('voice')),
                next((role for role in pair if roles[role].get('brief')),pair[0]))
    drop = next(role for role in pair if role!=keep)
    guarded = (set(fixed)-{drop})|{keep}
    retained = {field:roles[drop][field] for field in fields if roles[drop].get(field)}
    if link:=merge_alias(bindings,roles,guarded,preferred,alternate,evidence,basis=basis,
                         redirected=redirected,distinct=distinct):
        for field,value in retained.items():
            roles[keep].setdefault(field,value)
        return {**link,'from_role':drop}
    return None
