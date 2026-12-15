"""Explicit voice selection for unresolved, independently witnessed game replies."""
from collections import defaultdict
import re

from .cast_display_model import BREAK, MECHANIC, OTHER_SOURCE, RESPONSE, SELECTION, partitions, unbox
from .cast_displays import ROLE, saved_assignments
from .core import Error, digest
from .boundaries import DAYS
from .dialogue_identity import PERSON_TOKEN, person_name


SPEECH = re.compile(r'\b(?:said|called|told|shouted|replied|asked|answered|yelled|whispered|spoke|cried)\b', re.I)
NAME = r"[A-Z][a-zA-Z’-]{2,28}"
HANDOFF = re.compile(r'\b(?:instead of me|for (?:him|her|them|someone)|took over|took turns|'
                     r'passed (?:it|the controls)|someone else|friend|companion|another player|'
                     r'changed hands|heard a voice|pretend|impersonat\w+|read aloud)\b', re.I)


NONVOCAL = re.compile(
    r"\b(?:silent(?:ly)?|mouthed|unspoken|soundless|(?:never|did not|didn['’]t) (?:speak|spoke|say|said)|"
    r"(?:in|using|by|with) (?:sign(?:ing)?|gestures?|writing|(?:(?:her|his|their) )?(?:hands|head|mind))|"
    r"without (?:speaking|a sound)|typed|scribbled|wrote|lied|impersonat\w+)\b", re.I)


def corroborated(name, text):
    """Require a direct report. A new subject cannot corroborate an earlier claim."""
    report, *rest = re.split(r'(?<=[.!?])\s+', text, maxsplit=1)
    if rest and re.fullmatch(rf"{re.escape(name)} (?:smiled|grinned|nodded)\.", report):
        report,*rest = re.split(r'(?<=[.!?])\s+',rest[0],maxsplit=1)
    if (rest and re.fullmatch(r"(?:His|Her|Their) [a-z -]{1,48}\.",report)
            and not (SPEECH.search(report) or NONVOCAL.search(report))
            and re.match(rf"{re.escape(name)}['’]s ",rest[0])):
        report,*rest = re.split(r'(?<=[.!?])\s+',rest[0],maxsplit=1)
    if not re.match(
            rf"{re.escape(name)}(?: (?:introduced (?:himself|herself|themselves)|"
            rf"announced (?:his|her|their) name|recited|said (?:it|the words))|"
            rf"['’]s (?:[\w-]+ ){{1,3}}(?:let|allowed|enabled) (?:him|her|them) (?:to )?recite)\b",
            report):
        return False
    return not NONVOCAL.search(report) and not any(
        NONVOCAL.search(line) and re.match(rf'(?:{re.escape(name)}|He|She|They)\b', line)
        for line in re.split(r'(?<=[.!?])\s+', rest[0] if rest else ''))


def _avatar_replies(texts, displays, quotes, chapters, i, name):
    """Link a confirmed, spoken avatar name to one continuous creation session."""
    if not re.search(rf'\bI (?:decided on|settled on|chose|picked) {re.escape(name)}[.!]', texts[i-1]):
        return
    if not re.search(rf'^Welcome\b[^.!?]{{0,60}}, {re.escape(name)}[.!]', texts[i+1], re.I):
        return
    for start in range(i-1, max(-1,i-96), -1):
        row = texts[start]
        if (chapters[start] != chapters[i] or HANDOFF.search(row) or BREAK.search(row)
                or OTHER_SOURCE.search(row) or NONVOCAL.search(row)):
            return
        if re.search(r'\bI\b', row) and re.search(
                r'\bcharacter (?:generation|creation|customization)\b', row, re.I):
            break
    else:
        return
    if not any(re.search(r'\b(?:my avatar|avatar had my|my character)\b', t, re.I)
               for t in texts[start:i]):
        return
    scene = quotes[i][0]['scene']
    responses = []
    for k in range(start+1,i):
        if k in displays:
            continue
        line = texts[k]
        if not RESPONSE.search(line):
            if SPEECH.search(line) and not re.fullmatch(
                    r'I (?:shouted|replied|said|yelled) (?:at|to) (?:the )?(?:game|interface|screen|system)[.,!]',line,re.I):
                return
            continue
        # Inline terms in the account of choosing a name are not replies.
        if k == i-1 and not RESPONSE.fullmatch(line):
            continue
        if not RESPONSE.fullmatch(line):
            # An unavailable opening turn can share its block with the
            # machine explanation. It supplies no voice or identity evidence.
            if (not responses and k not in quotes and RESPONSE.match(line)
                    and re.search(r"\b(?:choose|select) (?:your |a )?(?:character|race|class)[.!?]$",texts[k-1],re.I)
                    and re.search(r"\b(?:players?|characters?|avatars?)\b",line,re.I)
                    and not SPEECH.search(line) and k+1 in quotes):
                continue
            return
        if len(quotes.get(k,()))!=1 or quotes[k][0]['scene']!=scene:
            return
        spoken = RESPONSE.fullmatch(line)[1]
        if k+1 < i and re.match(r'^I (?:shouted|said|replied|yelled) (?:at|to) ',texts[k+1]):
            if k+2 < i and k+2 in quotes and k+3 in displays:
                responses.extend([k,k+2])
                continue
        if k in responses:
            continue
        confirm = re.fullmatch(r'(?:yes|no|confirm|accept)[.!]?',spoken,re.I)
        if not confirm and not SELECTION.match(unbox(texts[k-1])):
            return
        # Missing an adjacent display affects this reply, not the identity
        # established by the other choices and explicit confirmation.
        if k-1 in displays and k+1 in displays:
            responses.append(k)
    if responses:
        yield name, sorted([*responses, i]), 'Spoken and confirmed avatar name in one first-person creation session.'


LOCATED = re.compile(
    rf"(?P<actor>{PERSON_TOKEN}) (?:called(?: out)? to|groaned behind) "
    r"(?:me|us|them|him|her)(?:[.!?]|, [a-z -]+ing(?: [^.!?]{1,72})?[.!?])$")


def activation(texts, displays, chapters, i, spoken):
    """Link a spoken skill to its stated user, away from ambiguous commands."""
    if (i+2 not in displays or chapters[i+2]!=chapters[i] or not re.match(
            r'^\[(?:Class|Level|HP|Race|Rank|Species|Title|MP): ',texts[i+2],re.I)):
        return
    if not (
            re.match(r'^\[Name: ',texts[i+1],re.I) and re.fullmatch(r'[A-Z][\w-]{2,24}[.!]?',spoken)):
        return
    sentence = re.split(r'(?<=[.!?])\s+',texts[i-1])[-1]
    actor = re.match(rf'^({PERSON_TOKEN}) ',sentence)
    if (not actor or actor[1] in DAYS or not person_name(actor[1]) or NONVOCAL.search(sentence)
            or re.search(r"\b(?:not|never|if|would|could|but|instead|she|he|they|asked|told|hoped|wanted|heard|watched|saw|while|voice|stranger|someone)\b|n['’]t",sentence,re.I)):
        return
    skill = re.escape(spoken.rstrip('.!'))
    if re.fullmatch(rf"{re.escape(actor[1])} (?:decided|resolved|prepared|(?:read|studied|checked|reviewed|examined) [a-z -]{{1,90}} before deciding) to "
                    rf"(?:(?:try|use|activate|cast) {skill}|give {skill} a try)(?: on [a-z -]+)?[.]",sentence):
        return actor[1]


def proposals(texts, displays, quotes, chapters):
    """The evidence must identify the *speaker*, apart from a menu selection."""
    for i, parts in quotes.items():
        if not i or i+1 >= len(texts) or len(parts) != 1:
            continue
        if chapters[i-1] != chapters[i] or chapters[i+1] != chapters[i]:
            continue
        speech = RESPONSE.fullmatch(texts[i])
        if not speech or i-1 not in displays and i+1 not in displays:
            continue
        if any(p.search(t) for p in (OTHER_SOURCE, HANDOFF, BREAK) for t in texts[i-1:i+2]):
            continue
        if i+1 in displays and (actor:=activation(texts,displays,chapters,i,speech[1])):
            yield actor, [i], 'Named user chose this exact spoken skill before the identification result.'
            continue
        # A named reporting clause can identify a reply even when the
        # addressee or location kept the ordinary tag parser from using it.
        if (i-1 in displays and (tag := LOCATED.fullmatch(texts[i+1]))
                and person_name(tag['actor']) and tag['actor'] not in DAYS
                and not NONVOCAL.search(texts[i+1]) and speech[1].endswith((',', '!', '?'))):
            targets = [i]
            # Continue only a comma-interrupted sentence in the same turn.
            if (speech[1].endswith(',') and i+2 in quotes and i+3 in displays
                    and len(quotes[i+2])==1 and quotes[i+2][0].get('scene')==parts[0].get('scene')
                    and chapters[i]==chapters[i+3] and RESPONSE.fullmatch(texts[i+2])
                    and quotes[i+2][0]['parts'][0]['block']==parts[0]['parts'][0]['block']):
                targets.append(i+2)
            yield tag['actor'], targets, 'Named vocal report attached to this reply.'
            continue
        # A named assertion alone can be a quotation, impersonation or lie.
        # Require corroboration by the narrator describing that vocal action.
        claim = re.match(rf"(?:I am|I'm|I’m|My name is) ({NAME})[,!.]", speech[1])
        witness = texts[i+1]
        if (i+2 < len(texts) and chapters[i+2]==chapters[i] and i+2 not in displays
                and not RESPONSE.search(texts[i+2])):
            witness += ' ' + texts[i+2]
        if (claim and person_name(claim[1]) and i-1 in displays and MECHANIC.search(texts[i-1])
                and not RESPONSE.search(texts[i+1]) and corroborated(claim[1], witness)):
            yield claim[1], [i], 'Self-identification corroborated by a named vocal action.'
        if i+1 not in displays or not re.fullmatch(NAME+r'[.!]?', speech[1]):
            continue
        yield from _avatar_replies(texts, displays, quotes, chapters, i, speech[1].rstrip('!.'))


def eligible(job, recipe):
    """Add exact review spans only. Never redirect an existing role or split a turn."""
    blocks = job['document']['blocks']
    texts = [b['source'] for b in blocks]
    positions = {b['id']:i for i,b in enumerate(blocks)}
    plan = job['plan']
    cast = plan['full_cast']
    held = {positions[p['block']] for p in saved_assignments(plan)}
    held.update(positions[p['block']] for u in plan['utterances']
                if u.get('cast',{}).get('speaker') != 'narrator' for p in u['cast']['reading_parts'])
    rows = recipe['roles'][ROLE]
    if not isinstance(rows, dict):
        return
    # Reconstruct the logical turns from proven display spans. Several turns
    # may share a paragraph, but every reply keeps the original quote offsets.
    boundaries = defaultdict(list)
    for s in rows.get('displayed_spans',()):
        boundaries[positions[s['block']]].append((s['start'],s['end']))
    quotations = defaultdict(dict)
    for q in cast['quotation_fragments']:
        for p in q['parts']:
            i = positions[p['block']]
            if (q['speaker'] or q['kind'] != 'quotation' or len(q['parts']) != 1
                    or q['continued'] or q['mixed_delimiters']):
                held.add(i)
            else:
                a,b = p['start'],p['end']
                # Keep terms embedded in explanatory prose with that prose.
                if (not texts[i][:a].strip() or texts[i][:a].rstrip()[-1] in '.!?]”"'
                        or any(hi<=a and not texts[i][hi:a].strip() for _,hi in boundaries[i])):
                    quotations[i][a,b] = q
    units, parents, chapters, displays = [], [], [], set()
    parts = {}
    for i, text in enumerate(texts):
        for a,b in partitions(text, [*boundaries[i], *quotations[i]]):
            j = len(units)
            if (a,b) in boundaries[i]:
                displays.add(j)
            elif (a,b) in quotations[i]:
                parts[j] = [quotations[i][a,b]]
            units.append(text[a:b])
            parents.append(i)
            chapters.append(blocks[i].get('chapter'))
    found = list(proposals(units, displays, parts, chapters))
    names = [name.casefold() for name,_,_ in found]
    taken = {n.casefold() for r in cast['roles'] for n in (r['label'], *r.get('aliases', ()))}
    for name, targets, why in found:
        if name.casefold() in taken or names.count(name.casefold()) != 1:
            continue
        spans = []
        for j in targets:
            i = parents[j]
            block = blocks[i]
            if (i in held or block.get('role') != 'body' or block.get('issue')
                    or block['locator'].get('inline_semantics') or block['locator'].get('speech_owner')):
                break
            for q in parts[j]:
                p = q['parts'][0]
                raw = texts[i][p['start']:p['end']]
                if not RESPONSE.fullmatch(raw):
                    break
                spans.append(dict(**p, reviewed=True, reason=why, expected_source_sha256=digest(raw.encode())))
            else:
                continue
            break
        else:
            if spans:
                yield name, spans


def include(job, recipe, voice):
    """A bare voice is unambiguous only for a single eligible respondent."""
    choices = dict(eligible(job, recipe))
    if not choices:
        if any('=' in item for item in ([voice] if isinstance(voice,str) else voice)):
            raise Error('cast_reply_voice','No named respondent is eligible in this review.')
        return recipe
    assigned = {}
    occupied = {v.get('voice') if isinstance(v,dict) else v for v in recipe['roles'].values()}
    occupied.add('narrator')
    for spec in ([voice] if isinstance(voice, str) else voice):
        name, sep, value = spec.partition('=')
        if not sep:
            if len(choices) != 1:
                raise Error('cast_reply_voice', 'Choose a voice by name with NAME=VOICE for ' + ', '.join(choices))
            name, value = next(iter(choices)), spec
        if name not in choices or name in assigned or not value.strip() or value!=value.strip() or value in occupied:
            raise Error('cast_reply_voice', 'Use a distinct voice for each eligible respondent.')
        assigned[name] = value
        occupied.add(value)
    roles = dict(recipe['roles'])
    spans = list(recipe.get('spans', ()))
    for name, selection in assigned.items():
        role = 'player:' + digest((recipe['source_sha256']+name).encode())[:24]
        if role in roles:
            raise Error('cast_reply_voice','Retain the existing role for this respondent.')
        roles[role] = dict(label=name, voice=selection)
        spans.extend(dict(**p, speaker=role) for p in choices[name])
    return {**recipe, 'roles': roles, 'spans': spans}
