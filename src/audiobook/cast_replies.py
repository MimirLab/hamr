"""Explicit voice selection for unresolved, independently witnessed game replies."""
from collections import defaultdict
import re

from .cast_display_model import BREAK, MECHANIC, OTHER_SOURCE, RESPONSE, SELECTION, partitions, unbox
from .cast_displays import ROLE, character_ranges, saved_assignments
from .core import Error, digest, key
from .boundaries import DAYS
from .dialogue_identity import PERSON_TOKEN, bare_reporting_name, person_name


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


# A quest receipt identifies a beneficiary. It cannot identify a proxy.
PARTICIPANT = re.compile(
    rf"\bParticipant: ({PERSON_TOKEN}(?: (?![A-Z]\w*(?: [a-z]+){{0,2}}:)"
    rf"{PERSON_TOKEN}\b(?! (?:read|reviewed|studied) the quest)){{0,2}})\b")
PROXY = re.compile(
    rf"(?:^|(?<=[.!?]))\s*(?P<speaker>{PERSON_TOKEN}(?: {PERSON_TOKEN})?) "
    r"(?:answered|replied|spoke) (?:instead|on (?:her|his|their) behalf|(?:for|on behalf of) (?P<target>[^.!?:,]+))[:,.!]?$")
OBSERVER = re.compile(
    rf"(?:^|(?<=[.!?]))\s*{PERSON_TOKEN}(?: {PERSON_TOKEN})? "
    r"(?:watched|looked on|stood by|observed)(?: (?:quietly|from (?:afar|a distance)))?[.]")
TURN_CHANGE = re.compile(
    r"\b(?:on behalf|the other|another|switched|interrupted|butted in|instead|overrode|"
    r"took (?:her|his|their|my|the) (?:place|turn)|handed|delegated|nominated|"
    r"respond\w*|answer\w*|accept\w*|repl(?:y|ied)|speak\w*|voice|"
    r"i|we|me|my|our|thought|imagined|mentally|pov|perspective|viewpoint)\b",re.I)


def confirmed_actor(before, reply, after):
    """Identify a possible utterer separately from the recipient of a game event."""
    if any(pattern.search(t) for t in (before,after) for pattern in (OTHER_SOURCE,BREAK,NONVOCAL)):
        return
    if re.fullmatch(r'(?:yes|y|confirm)[.!]?',reply,re.I):
        if HANDOFF.search(before) or HANDOFF.search(after):
            return
        # A named decision, a repeated selection on the receipt and the
        # same person's reaction. A nearby name alone proves none of them.
        intent = re.search(
            rf"(?:^|[.!?”\"] )({PERSON_TOKEN}) (?:agreed|consented|confirmed|nodded in agreement)[.!] "
            r"\[(?:Would you like to|Do you want to) (?:choose|select|learn|unlock) ([^.?\[\]]{1,80})\?"
            r"[^\[\]]*\] \[(?:Yes/No|Y/N)\][.!]?$",before)
        if not intent:
            return
        actor, choice = intent.groups()
        if re.match(r"^\[You (?:have )?(?:selected|learned|unlocked) (?:the )?(?:skill|ability|class|item) "
                    + re.escape(choice) + r"[.!][^\[\]]*\] " + re.escape(actor)
                    + r" (?:waited|sat|watched|looked|checked|smiled|stared|grinned)\b",after):
            return actor,'The named decision and reaction surround a matching choice and receipt.'
    if not re.fullmatch(r'(?:(?:fine|okay|yes|well)[.,!] )?I accept(?: the quest)?[.!]?',reply,re.I):
        return
    # Retain the entire name through the role lookup. A first-name alias
    # can belong to a different character, even in the same conversation.
    result = re.match(r'^(?:The )?(?:System|Interface|Game) (?:answered|responded|replied)'
                      r'(?: before [^.!?“”"]{1,60})?[.!] \[Quest Accepted[.!]?\] ',after)
    registration = result and PARTICIPANT.match(after,result.end())
    if not registration or PARTICIPANT.findall(before)!=[registration[1]]:
        return
    full = registration[1]
    short = full.split()[0]
    reader = re.search(rf'\b(?:{re.escape(full)}|{re.escape(short)}) (?:read|reviewed|studied) the quest\b',before)
    if (not reader or not bare_reporting_name(full)
            or not re.search(r'\[Quest Offered[.!]?\]',before[:reader.start()],re.I)):
        return
    # Only a completed, immediately preceding vocal act can support a
    # substitute. Invitations and plans to speak are not performances.
    tail = before[reader.end():]
    proxy = PROXY.search(tail)
    if proxy:
        if (not bare_reporting_name(proxy['speaker'])
                or proxy['target'] not in (None,full,short,'her','him','them')):
            return
        tail = tail[:proxy.start()]
    if HANDOFF.search(before[:reader.end()]) or HANDOFF.search(tail) or HANDOFF.search(after):
        return
    beats = RESPONSE.sub(' ',tail)
    if SPEECH.search(beats) or TURN_CHANGE.search(beats):
        return
    beats = OBSERVER.sub(' ',beats)
    for subject in re.findall(r'\b('+PERSON_TOKEN+r') (?=[a-z]+(?:ed|ing)\b)',beats):
        if subject not in (short,'She','He','They') and person_name(subject):
            return
    if proxy:
        return proxy['speaker'],'Named vocal report before the acceptance. The receipt identifies the beneficiary.'
    return full,'The named participant read this quest and the system confirmed the same participant after the reply.'


def decision_witness(blocks, boundaries, i, part, quote):
    """Join prose across paragraph breaks but not across a change of chapter."""
    a,b = part['start'],part['end']
    text = blocks[i]['source']
    match = RESPONSE.fullmatch(text[a:b])
    if not match or not re.search(r'\b(?:accept|confirm|y|yes)\b',match[1],re.I):
        return
    # A system answering a human is a competing reading only when an
    # explicit transaction witness is present. Leave every other tag alone.
    if quote['speaker'] and (quote.get('basis')!='explicit_reporting_clause'
            or quote.get('surface_label') not in ('The System','The Game','The Interface')):
        return
    chapter = blocks[i].get('chapter')
    left = [text[:a]]
    for k in range(i-1,max(-1,i-33),-1):
        if blocks[k].get('chapter')!=chapter:
            break
        left.append(blocks[k]['source'])
    before = ' '.join(reversed(left)).strip()
    if 'accept' in match[1].casefold():
        before = before[before.rfind('[Quest Offered]'):] if '[Quest Offered]' in before else before
    else:
        before = before[-500:]
    right = []
    receipt_at = None
    for k in range(i,min(len(blocks),i+6)):
        if blocks[k].get('chapter')!=chapter:
            break
        start = b if k==i else 0
        for lo,hi in sorted(boundaries[k]):
            if lo>=start and receipt_at is None:
                receipt_at = sum(len(s)+1 for s in right) + lo-start
        right.append(blocks[k]['source'][start:])
    after = ' '.join(right)
    end = after.find(']')
    if end<0 or after.find('[')!=receipt_at:
        return
    after = after[:end+100].strip()
    return confirmed_actor(before,match[1],after)


def eligible(job, recipe):
    """Find witnessed occurrences. Identity and casting are separate review decisions."""
    blocks = job['document']['blocks']
    texts = [b['source'] for b in blocks]
    positions = {b['id']:i for i,b in enumerate(blocks)}
    plan = job['plan']
    cast = plan['full_cast']
    reserved = defaultdict(list)
    for p in saved_assignments(plan):
        reserved[p['block']].append((p['start'],p['end']))
    held = set()
    occupied = defaultdict(list)
    for block,bounds in character_ranges(plan,{b['id']:b['source'] for b in blocks}):
        if bounds:
            occupied[block].append(bounds)
        else:
            held.add(positions[block])
    # Reconstruct the logical turns from proven display spans. Several turns
    # may share a paragraph, but every reply keeps the original quote offsets.
    boundaries = defaultdict(list)
    role = recipe['roles'].get(ROLE)
    if isinstance(role,dict):
        for row in role.get('displayed_spans',()):
            boundaries[positions[row['block']]].append((row['start'],row['end']))
    for row in recipe.get('spans',()):
        if row['speaker']==ROLE:
            boundaries[positions[row['block']]].append((row['start'],row['end']))
    quotations = defaultdict(dict)
    # Manual and authored spans always win, including explicit narration.
    for q in cast['quotation_fragments']:
        for p in q['parts']:
            i = positions[p['block']]
            block = blocks[i]
            a,b = p['start'],p['end']
            if (len(q['parts'])!=1 or q['continued'] or q['mixed_delimiters']
                    or q['kind'] not in ('quotation','dialogue')):
                held.add(i)
                continue
            if (i not in held and block.get('role')=='body' and not block.get('issue')
                    and (q['speaker'] or not any(x<b and a<y for x,y in occupied[p['block']]))
                    and not block['locator'].get('inline_semantics') and not block['locator'].get('speech_owner')
                    and not any(x<b and a<y for x,y in reserved[p['block']])
                    and (witness:=decision_witness(blocks,boundaries,i,p,q))):
                actor,why = witness
                if person_name(actor) and actor not in DAYS:
                    yield actor,[dict(**p,reviewed=True,reason=why,expected_source_sha256=digest(texts[i][a:b].encode()))]
                    continue
            if not q['speaker'] and q['kind']=='quotation':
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
    for name, targets, why in proposals(units, displays, parts, chapters):
        spans = []
        for j in targets:
            i = parents[j]
            block = blocks[i]
            if (i in held or block.get('role') != 'body' or block.get('issue')
                    or block['locator'].get('inline_semantics') or block['locator'].get('speech_owner')):
                continue
            for q in parts[j]:
                p = q['parts'][0]
                raw = texts[i][p['start']:p['end']]
                ranges = reserved[p['block']] + occupied[p['block']]
                if RESPONSE.fullmatch(raw) and not any(a<p['end'] and p['start']<b for a,b in ranges):
                    spans.append(dict(**p, reviewed=True, reason=why, expected_source_sha256=digest(raw.encode())))
        if spans:
            yield name, spans


def candidates(job, recipe, binding):
    """A name locates possible cast entries. Only the reviewer can link identities."""
    roles = defaultdict(list)
    for role in job['plan']['full_cast']['roles']:
        if role['id'] in ('narrator',ROLE) or role.get('voice') in (None,'narrator'):
            continue
        for label in dict.fromkeys(n.casefold() for n in (role['label'],*role.get('aliases',()))):
            roles[label].append(dict(id=role['id'],label=role['label'],voice=role['voice']))
    rows = job['document']['blocks']
    positions = {b['id']:i for i,b in enumerate(rows)}
    owners = {(p['block'],p['start'],p['end']):q['speaker']
              for q in job['plan']['full_cast']['quotation_fragments'] for p in q['parts']}
    for name, spans in eligible(job,recipe):
        for span in spans:
            i = positions[span['block']]
            b = rows[i]
            a,z = span['start'],span['end']
            left = (rows[i-1]['source']+' ' if i else '')+b['source'][:a]
            right = b['source'][z:]+(' '+rows[i+1]['source'] if i+1<len(rows) else '')
            yield dict(choice=key([binding,name,span])[:16],name=name,span=span,
                       chapter=b.get('chapter'),text=b['source'][a:z],before=left[-180:],after=right[:180],
                       current_speaker=owners.get((b['id'],a,z)) or 'narrator',
                       possible_roles=roles[name.casefold()])


def include(recipe, choices, voices, existing):
    """Each choice names exact words. Grouping occurrences is an explicit decision."""
    available = {item['choice']:item for item in choices}
    roles = dict(recipe['roles'])
    occupied = {v.get('voice') if isinstance(v,dict) else v for v in roles.values()}
    occupied.update(r['voice'] for item in choices for r in item['possible_roles'])
    spans = list(recipe.get('spans',()))
    for reuse, specs in ((False, voices),(True, existing)):
        for spec in specs:
            ids, sep, value = spec.partition('=')
            selected = [available.pop(k,None) for k in ids.split(',')]
            if not sep or not value.strip() or value != value.strip() or not all(selected):
                raise Error('cast_reply_choice','Use each exact choice ID once from this saved review.')
            if reuse:
                if not all(any(r['id']==value for r in item['possible_roles']) for item in selected):
                    raise Error('cast_reply_role','Confirm a listed role ID for each selected reply.')
                role = value
            else:
                names = {item['name'] for item in selected}
                if len(names)!=1 or value in occupied or value=='narrator':
                    raise Error('cast_reply_voice','Choose a distinct voice for one named respondent.')
                locations = sorted((s['block'],s['start'],s['end']) for s in (r['span'] for r in selected))
                role = 'player:' + key([recipe['source_sha256'],selected[0]['name'],locations])[:24]
                if role in roles:
                    raise Error('cast_reply_role','This reply already has a role.')
                roles[role] = dict(label=names.pop(), voice=value)
                occupied.add(value)
            spans.extend(dict(**item['span'],speaker=role) for item in selected)
    return {**recipe,'roles':roles,'spans':spans}
