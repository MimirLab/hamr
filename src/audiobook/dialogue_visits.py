"""Link a visiting role to a named arrival using a repeated source description."""
from bisect import bisect_right
import re

from .core import digest
from .dialogue_identity import source_at


GUEST = re.compile(r'(?:our|the) (?:visitor|guest|caller)')
ENTRY = re.compile(r"(?m)(?:^|(?<=[.!?])[ \t]+)[ \t]*(?P<actor>"
                   r"(?:(?:Mr|Mrs|Ms|Dr|Prof)\.[ \t]+)?[^\d\W][\w ’'\-]{0,70}?)\s+"
                   r'(?i:entered|arrived|came in|stepped inside|was shown in)\b')
GUEST_CHANGE = re.compile(r'\b(?:another|second|next|other|new) (?:visitor|guest|caller)\b',re.I)
EXIT_ACTION = r'(?:left (?:the room|the house)|(?:walked|hurried|went|stepped) (?:away|out)|departed)'
EXIT = re.compile(r'[,;]\s*(?:and[\s,]+)?(?:with\b[^.?!;]{1,100}?,\s*)?'
                  r'(?P<subject>he|she|they)\s+'
                  r'(?:[a-z]+ (?:his|her|their) [^.!?;,:]{1,115}?\band\s+)?'+EXIT_ACTION+r'\b',re.I)
FOLLOW = re.compile(r'\b(?:I|we) (?:watched|saw|followed) (him|her|them)\b',re.I)
OBJECT = {'he':'him','she':'her','they':'them'}
CLAIM = re.compile(r"\bI(?: have come| came|['’]ve come) (?:here )?to you\b",re.I)
REPLY_CLAIM = re.compile(r"(?:^|[.!?]\s+)(?:That(?: is|['’]s) why )?"+CLAIM.pattern,re.I)
DIRECT_QUESTION = re.compile(r"(?:^|[.!?]\s+)[^.!?]*\b(?:you|your)\b[^.!?]*\?\s*$",re.I)
GARMENT = r'(?:cap|cloak|coat|dress|feather|gloves|gown|hat|jacket|scarf|shawl|turban|veil|waistcoat)'
ITEM = re.compile(r'\b'+GARMENT+r'\b',re.I)
MOTIF = re.compile(r'\b(?:black|blue|brown|crimson|gold|green|gr[ae]y|purple|red|silk|silver|'
                   r'spotted|striped|white|yellow)\s+'+GARMENT+r'\b',re.I)
LOOKBACK = 12_000


def narrative(text, quotes, start, end):
    """Mask speech with same-length blanks so witnesses retain source offsets."""
    start_at = start
    parts = []
    for quote in quotes:
        first,last = max(start,quote['start']),min(end,quote['end'])
        if first<last:
            parts.extend((text[start_at:first],' '*(last-first)))
            start_at = last
    return ''.join((*parts,text[start_at:end]))


def motifs(portrait, departure):
    """A marked item plus a separate repeated item distinguish a portrait."""
    printed = {' '.join(match[0].casefold().split()) for match in MOTIF.finditer(portrait)}
    common = {item[0].casefold() for item in ITEM.finditer(portrait)} & {
              item[0].casefold() for item in ITEM.finditer(departure)}
    return sorted({phrase for match in MOTIF.finditer(departure)
                   if (phrase:=' '.join(match[0].casefold().split())) in printed
                   and common-{phrase.split()[-1]}})


def weak_owner(fragment, kinds):
    if fragment['speaker'] is None:
        return True
    evidence = next((row['evidence'] for row in fragment.get('candidates',())
                     if row['speaker']==fragment['speaker']),None)
    return (fragment.get('basis')=='contextual_speaker' and evidence
            and all(row['kind'] in kinds for row in evidence))


def reconcile(scenes, reports, bindings, roles, fixed, redirected):
    links,visits = [],[]
    for _,text,quotes,locations in scenes:
        offsets = [start for _,start,_ in locations]
        scene = quotes[0]['fragment']['scene']
        visitors = {}
        for quote in quotes:
            report = reports.get(quote['fragment']['id'])
            if report and 'spoken_form' not in report and GUEST.fullmatch(label:=report['actor'].casefold()):
                visitors.setdefault(label,[]).append(report)
        for label,spoken in visitors.items():
            old = bindings.get((label,scene))
            if old is None or old in fixed:
                continue
            last = spoken[-1]
            start,end = last['scene_mention']
            _,_,limit = locations[bisect_right(offsets,start)-1]
            departure = narrative(text,quotes,end,limit)
            if not (exit_match:=EXIT.match(departure)):
                continue
            subject = exit_match['subject'].casefold()
            follow = FOLLOW.search(departure,exit_match.end())
            if not follow or follow[1].casefold()!=OBJECT[subject]:
                continue
            lower = max(0,start-LOOKBACK)
            presence = narrative(text,quotes,lower,start)
            entries = list(ENTRY.finditer(presence))
            if len(entries)!=1 or GUEST_CHANGE.search(presence):
                continue
            entry, = entries
            name = ' '.join(entry['actor'].casefold().split())
            role = bindings.get((name,None))
            if role is None or role==old or spoken[0]['quote'].start<lower+entry.start():
                continue
            arrival = lower+entry.start('actor')
            _,_,portrait_end = locations[bisect_right(offsets,arrival)-1]
            portrait = narrative(text,quotes,arrival,portrait_end)
            if not (markers:=motifs(portrait,departure[follow.end():])):
                continue
            # Exact source endpoints establish the extent of this guest's visit.
            parts = (source_at(locations,offsets,arrival,portrait_end),
                     source_at(locations,offsets,start,limit))
            if any(part is None for part in parts):
                continue
            evidence = [{**part,'sha256':digest(text[first:stop].encode())}
                        for part,(first,stop) in zip(parts,((arrival,portrait_end),(start,limit)),strict=True)]
            bindings[label,scene] = role
            former = roles.pop(old)
            redirected[old] = role,former['label']
            links.append({'kind':'scoped_descriptor','role':role,'scene':scene,
                          'forms':[former['label'],roles[role]['label']],
                          'evidence':evidence,'repeated_details':markers})
            visits.append((text,quotes,locations,portrait_end,last['quote'].start,role,subject,evidence))
    return links,visits


def exchanges(visits, reports):
    """Keep a repeated first-person reason for visiting with the witnessed guest."""
    for text,quotes,locations,arrival,departure,role,pronoun,source in visits:
        local = [quote for quote in quotes if arrival<=quote['start']<departure]
        if not local:
            continue
        first,*rest = local
        fragment = first['fragment']
        report = reports.get(fragment['id'])
        if (text[arrival:first['start']].strip() or not report
                or report['actor'].casefold()!=pronoun.casefold()
                or 'spoken_form' in report or not CLAIM.match(text[first['start']+1:first['end']-1])
                or fragment['speaker']!=role and not weak_owner(fragment,{'nearby_name','local_reported_turn'})):
            continue
        offsets = [start for _,start,_ in locations]

        def witness(start,end):
            span = source_at(locations,offsets,start,end)
            return {**span,'visible_sha256':digest(text[start:end].encode())} if span else None

        first_proof = witness(first['start'],report['reporting_end'])
        if first_proof is None:
            continue
        proof = [{k:v for k,v in part.items() if k!='sha256'}|{'visible_sha256':part['sha256']}
                 for part in source]
        proof.append(first_proof)
        yield fragment,role,report,proof
        previous = first
        for quote in rest:
            reply = quote['fragment']
            question = previous['fragment']
            if (weak_owner(reply,{'alternating_turn'}) and quote['bare'] and reply['id'] not in reports
                    and not reply.get('narrative_use') and question['speaker'] not in (None,role)
                    and not question.get('spoken_form') and not text[previous['end']:quote['start']].strip()
                    and DIRECT_QUESTION.search(text[previous['start']+1:previous['end']-1])
                    and REPLY_CLAIM.search(text[quote['start']+1:quote['end']-1])
                    and (question_proof:=witness(previous['start'],previous['end']))
                    and (reply_proof:=witness(quote['start'],quote['end']))):
                yield reply,role,None,[*proof,question_proof,reply_proof]
            previous = quote
