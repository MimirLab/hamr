"""Corroborate two-reader conflicts within a scene without propagating guesses."""

import bisect
import collections
import hashlib
import json
import math
import re
from dataclasses import dataclass
from functools import lru_cache
from pathlib import Path

from . import dialogue_features as features

WEIGHTS = Path(__file__).with_name("decision_weights.json")
WEIGHTS_SHA = "b7dd8b24a74a145e3c546c83dee89ebcca033be9108674d797ed761ff21446b1"
PROFILES = {"bonsai-9b-vulkan": "9B", "bonsai-27b-vulkan": "27B"}


@lru_cache(maxsize=1)
def coefficients():
    data = WEIGHTS.read_bytes()
    if hashlib.sha256(data).hexdigest() != WEIGHTS_SHA:
        from .core import Error
        raise Error("cast_analysis", "The speaker comparison weights have changed. Reinstall HAMR.")
    return json.loads(data)


def tokens(label):
    return {s.casefold() for s in re.findall(r"[^\W\d_]+(?:[’'][^\W\d_]+)*", label)}


def strands_tail(block, end):
    suffix = block[end:].strip()
    return bool(suffix) and not any(c.isalnum() for c in suffix)


def distance_vote(paragraphs):
    """Input offsets are relative paragraphs inside one scene, firm code witnesses only."""
    def fixed(offset):
        return set(paragraphs.get(offset, ()))

    possible = (fixed(-2) | fixed(2)) - (fixed(-1) | fixed(1))
    return next(iter(possible)) if len(possible) == 1 else None


@dataclass(frozen=True)
class Conflict:
    target: str
    pair: tuple[str, str]
    witness: str
    anchor: str

    def suggest(self, labels, scores, *, blocked, current, disjoint_names=False):
        """Fail closed. Do not relabel existing speech or merge overlapping names."""
        if blocked or current or self.anchor not in self.pair or len(set(self.pair)) != 2:
            return None
        if not self.target or not self.witness or self.target == self.witness:
            return None
        if any(not k or k == "narrator" or not labels.get(k) for k in self.pair):
            return None
        if disjoint_names and tokens(labels[self.pair[0]]) & tokens(labels[self.pair[1]]):
            return None
        score = scores.get(self.anchor)
        if type(score) not in (float, int) or not .90 <= score <= 1:
            return None
        return self.anchor


def corroborated(pair, index, before, after, method):
    if method == "bracket":
        return before[1] if before and after and before[1] == after[1] else None
    if method != "near":
        raise ValueError("Unknown continuity rule")
    possible = [hit for hit in (before, after) if hit and hit[1] in pair]
    if possible:
        return min(possible, key=lambda hit: (abs(hit[0] - index), hit[0]))[1]


def previous_choice(t, names, loc, counts, collisions, scores):
    """Reproduce the prior candidate choice, without propagating aliases into the cast."""
    pair = frozenset(t.choices)
    pairs, opposed, usage, anchors, _ = counts
    s, l = sorted(t.choices, key=lambda v: len(names[v]))
    first, full = names[s], names[l]
    if (
        pairs[pair] >= 2
        and not opposed[pair]
        and 0 < len(first) < len(full)
        and first == full[: len(first)]
        and len(loc.get(l, ())) >= 2
    ):
        if not anchors[l] or not anchors[s] or (len(first) == 1 and first[0] in collisions):
            return None
        return s if usage[s] > 2 * usage[l] and anchors[s] >= anchors[l] else l
    best = max(t.choices, key=scores.get)
    return best if scores[best] >= 0.97 else None


def score(row, weights):
    logit = math.fsum(row[k] * w for k, w in weights.items() if w)
    if not math.isfinite(logit):
        raise ValueError("Invalid conflict score")
    return round(1 / (1 + math.exp(min(50, -logit))), 7)


def evidence(text, ordinary, code, receipt, coefficients, blocks):
    """Compare independent, pre-existing witnesses. Nothing selected here feeds another target."""
    turns = list(features.stream(text, ordinary, receipt))
    names = features.inventory(ordinary)
    loc = features.mentions(text, names, turns)
    counts = features.mutual(turns)
    para = [0] + [m.end() for m in re.finditer(r"\n\s*\n", text)]

    def paragraph(offset):
        return bisect.bisect_right(para, offset) - 1

    anchors = collections.defaultdict(dict)
    history = collections.defaultdict(list)
    for i, t in enumerate(turns):
        if t.reader:
            history[t.scene, t.reader].append(i)
        if (
            t.anchor
            and code["rows"].get(t.id, {}).get("read") == t.reader
            and paragraph(t.begin) == paragraph(t.end - 1)
        ):
            anchors[t.scene, paragraph(t.begin)][t.reader] = t.id
    variants = collections.defaultdict(collections.Counter)
    for match in re.finditer(r"(?=(?<!\w)([^\W_\d][\w’'-]*)[ \t]+([^\W_\d][^\W_\d]*)(?!\w))", text):
        first, last = match.groups()
        if first[0].isupper() and last[0].isupper() and len(last) >= 2:
            variants[first.casefold()][last.casefold()] += 1
    collisions = {v for v, c in variants.items() if sum(n >= 2 for n in c.values()) > 1}
    anchored = {(t.scene, t.reader) for t in turns if t.anchor}
    for i, t, rows in features.features(text, ordinary, turns, names, loc, counts):
        scope = ordinary["rows"][t.id]["proof"][0]
        if strands_tail(blocks[scope["block"]], scope["end"]):
            continue
        scores = {
            lab: {actor: score(row, beta) for actor, row in zip(t.choices, rows, strict=True)}
            for lab, beta in coefficients.items()
        }
        # A blank after review can still hide a protected source fallback.
        original = code["rows"].get(t.id)
        if (
            not original
            or t.id not in code["menus"]
            or original["read"] != "narrator"
            or original["fragment"]
        ):
            continue
        combined = previous_choice(t, names, loc, counts, collisions, scores["noSupport"])
        pos = paragraph(t.begin)
        clue = None
        if paragraph(t.end - 1) == pos:
            witnesses = {k: anchors[t.scene, pos + k] for k in (-2, -1, 1, 2)}
            actor = distance_vote(witnesses)
            if actor in t.choices:
                clue = Conflict(t.id, t.choices, witnesses[-2].get(actor) or witnesses[2][actor], actor)
        left = []
        right = []
        for v in t.choices:
            positions = history[t.scene, v]
            j = bisect.bisect_left(positions, i)
            if j:
                left.append((positions[j - 1], v))
            if j < len(positions):
                right.append((positions[j], v))
        # On both sides the same role speaks, and the rival never speaks in this scene.
        # Require an independent fixed assignment somewhere in that same scene.
        lone = None
        if left and right and len(left) == len(right) == 1 and left[0][1] == right[0][1]:
            v = left[0][1]
            if (t.scene, v) in anchored and scores["all"][v] >= 0.97:
                lone = v
        yield i, t, clue, scores, combined, max(left, default=None), min(right, default=None), lone


def local_choice(profile, labels, row):
    """Require agreement with and without role frequency as a scoring feature."""
    i, t, clue, scores, prior, left, right, lone = row
    if (t.reader or t.blocked or profile not in ('9B','27B')
            or tokens(labels[t.choices[0]]) & tokens(labels[t.choices[1]])):
        return None
    fixed = clue and clue.suggest(labels,scores['noSupport'],blocked=t.blocked,current=t.reader)
    near = corroborated(t.choices,i,left,right,'near')
    bracket = corroborated(t.choices,i,left,right,'bracket')
    if profile=='9B':
        actor = fixed
    elif fixed:
        # A conflicting continuity vote is not corroboration.
        if prior and prior==near and prior!=fixed:
            return None
        actor = fixed
    elif lone:
        actor = lone
    elif prior and (prior==bracket or prior==near and any(
            hit and hit[1]==prior and abs(i-hit[0])<=2 for hit in (left,right))):
        actor = prior
    else:
        return None
    if actor and min(scores['all'][actor],scores['noSupport'][actor])>=.90:
        return actor
    return None


def corroborated_gaps(passages, receipt, eligible, verified, wanted, reviewed):
    """Project the current in-memory turns once. No new inference or second plan."""
    binding = receipt.get('profile')
    profile = PROFILES.get(binding.get('profile')) if isinstance(binding,dict) else None
    if not profile or not wanted or not receipt.get('proposals'):
        return
    source = passages.analysis
    labels = {k: [r['label']] for k,r in source.roles.items()}
    rows, listeners = {}, {}
    for q in passages.fragments:
        u = q['id']
        parts = q['parts']
        reader = verified[u][0] if u in verified else q.get('speaker')
        # A manual assignment can split a quote. It must never become a firm
        # automatic witness for somebody else's line.
        if any(span['start']<p['end'] and p['start']<span['end']
               for p in parts for span in reviewed.get(p['block'],())):
            reader = None
        reader = reader or 'narrator'
        if u in eligible:
            listeners[u] = passages.addressees(eligible[u])
        bounds = [(passages.starts[p['block']]+p['start'], passages.starts[p['block']]+p['end'])
                  for p in parts]
        rows[u] = dict(parts=bounds, proof=parts, scene=q['scene'], kind=q['kind'],
                       projection=len(parts)==1, actors={reader}, split=False, read=reader,
                       fragment=eligible[u]['speaker'] if u in eligible else q.get('speaker'))
    menus = {u:row['roles'] for u,row in eligible.items()}
    state = dict(rows=rows, menus=menus, labels=labels, listeners=listeners, stale=False)
    blocks = {k:b.source for k,b in source.blocks.items()}
    names = {u:v[0] for u,v in labels.items()}
    order = sorted(rows,key=lambda u:features.place(rows[u]))
    for entry in evidence(passages.text, state, state, receipt, coefficients(), blocks):
        i, turn, clue, _, _, left, right, _ = entry
        if turn.id not in wanted:
            continue
        actor = local_choice(profile,names,entry)
        if actor:
            witnesses = [order[hit[0]] for hit in (left,right) if hit and hit[1] == actor]
            if clue and clue.anchor == actor:
                witnesses.append(clue.witness)
            if witnesses:
                yield turn.id, actor, list(dict.fromkeys(witnesses))


# A name in the reporting clause can disambiguate a turn. A nearby named
# gesture alone cannot overturn an existing reader.
SAY = (r'(?:said|answered|asked|replied|returned|responded|continued|added|shouted|called|'
       r'interrupted|cried|muttered|inquired|protested|explained|told|repeated|observed|'
       r'commented|echoed|interjected|declared|warned|murmured|concluded)')
PLURAL = re.compile(r'\b(?:in unison|together|both|they (?:answered|cried|said)|we (?:answered|cried|said)|in chorus|as one)\b', re.I)
END = re.compile(r'(?:[ \t]+[a-z]+ly)?[.,;:—–-]*[ \t]*$')


def recover(passages, receipt, eligible, verified, unavailable, conflicts, windows):
    """Choose from the unchanged menu and retain the exact support for each decision."""
    from .performance import REPORT_NAME, partial_subject
    from .dialogue_analysis import visible_source
    from .core import digest

    tag = re.compile(rf'[ \t,—–-]*(?:{SAY} (?P<name>{REPORT_NAME})|(?P<subject>{REPORT_NAME}) {SAY})(?=[ ,.!?…—–-]|$)')
    lead = re.compile(rf'(?:(?:Again|Then|Finally|Now) )?(?P<name>{REPORT_NAME}) (?P<verb>{SAY}|nodded|shrugged|smiled|frowned|laughed|sighed)[.:,][ \t]*')
    stopped = re.compile(
        rf'(?P<subject>{REPORT_NAME}) (?:finished speaking[.!]|'
        r'had been (?:speaking|talking)(?: (?:as|with|in)(?: [a-z]+){1,16})?\. '
        r'Now (?:he|she|they) (?:stopped|paused|fell silent)\b)')
    analysis = passages.analysis
    roles = analysis.roles
    names = collections.defaultdict(set)
    for k, role in roles.items():
        if k != 'narrator' and role.get('scope_scene') is None and not role.get('scope_scenes'):
            for name in (role['label'],*role.get('aliases',())):
                if name and name[0].isupper():
                    names[name].add(k)
    mentions = collections.defaultdict(set)
    for m in analysis.discovery['mentions']:
        mentions[m['block'],m['start'],m['end']].add(m['entity'])

    rows = {q['id']:q for q in passages.fragments}
    reviewed = collections.defaultdict(list)
    for span in analysis.config.get('spans',()):
        reviewed[span['block']].append(span)
    options = {}
    decisions = receipt['decisions']
    for u, t in eligible.items():
        if u in unavailable or u not in decisions or len(t['parts']) != 1:
            continue
        if (t.get('speaker') or t.get('continued') or t.get('mixed_delimiters') or
                t.get('spoken_form') or t.get('viewpoint_contrast') or t.get('first_person_report')):
            continue
        d = decisions[u]
        review = d.get('attribution_review',{})
        if (review.get('verdict') not in ('unclear','tentative','conflict') or
                any(review.get(k) for k in ('witness','reason','family_report','viewpoint_contrast'))
                or d.get('viewpoint_fallback') or verified.get(u,(None,None)) != (d['speaker'],None)):
            continue
        part, = t['parts']
        block = analysis.blocks[part['block']]
        start,end = part['start'],part['end']
        text = visible_source(block)
        if (text != block.source or PLURAL.search(text[end:end+90]) or
                PLURAL.search(text[max(0,start-80):start]) or text[start+1:start+2]=='_' or
                strands_tail(text,end) or any(p['start']<end and start<p['end'] for p in
                                             reviewed[block.id])):
            continue
        options[u] = set(t['roles']) - passages.addressees(t) - {'narrator'}

    def proof(part):
        src = visible_source(analysis.blocks[part['block']])
        return {**part,'visible_sha256':digest(src[part['start']:part['end']].encode())}

    def in_window(u, block, a, z):
        window = windows[decisions[u]['request_sha256']].get(block)
        return window and window['start']<=a<z<=window['end']

    recovered = {}
    for i,q in enumerate(passages.fragments):
        u = q['id']
        if not options.get(u):
            continue
        part, = q['parts']
        k,start,end = part['block'],part['start'],part['end']
        text = analysis.blocks[k].source
        before = text[:start]
        left = before.rfind('\n')+1
        after = text[end:].split('\n',1)[0]
        # A separate paragraph can explicitly close the preceding speech.
        # Require the entire report inside the same verified scene and window.
        if analysis.discovery['identity_revision']>=460 and not before and end==len(text):
            index = analysis.block_order[k]+1
            if index<len(analysis.document.blocks):
                block = analysis.document.blocks[index]
                if (not block.issue and block.role=='body' and block.chapter==analysis.blocks[k].chapter
                        and not reviewed[block.id] and not block.locator.get('inline_semantics')
                        and analysis.discovery['block_scenes'].get(block.id)==q['scene']
                        and (stop:=stopped.match(visible_source(block,unified=True)))
                        and in_window(u,block.id,0,stop.end()) and len(names[stop['subject']])==1):
                    actor, = names[stop['subject']]
                    if (actor in options[u] and actor!=decisions[u]['speaker']
                            and not mentions[block.id,0,stop.end('subject')]-{actor}):
                        cue = proof(dict(block=block.id,start=0,end=stop.end()))
                        recovered[u] = actor,dict(kind='exchange',parts=[cue],basis='report_subject')
            continue
        m = tag.match(after)
        if m and re.match(r'[ ,—–-]*(?:and|or|but)\b',after[m.end():]):
            continue
        if not m and not after.strip() and len(before[left:].split())<=5:
            m = lead.fullmatch(before[left:])
        if not m:
            continue
        following = m.re is tag
        field = 'name' if m['name'] else 'subject'
        name = m[field]
        a,z = m.span(field)
        if len(names[name])!=1 or partial_subject(m.string,a,z):
            continue
        actor, = names[name]
        origin = end if following else left
        a,z = a+origin,z+origin
        existing = decisions[u]['speaker']
        linked = mentions.get((k,a,z))
        if actor not in options[u] or actor==existing or (linked and linked!={actor}):
            continue
        if existing and (not following or linked!={actor}):
            continue
        rv = decisions[u]['attribution_review']
        gesture = not following and not re.fullmatch(SAY,m['verb'])
        if gesture and actor not in (rv.get('proposed_speaker'),rv.get('reviewed_speaker')):
            continue
        if not in_window(u,k,a,z) or any(p['start']<z and a<p['end'] for p in reviewed[k]):
            continue
        subject = proof(dict(block=k,start=a,end=z))
        recovered[u] = actor, dict(kind='exchange',parts=[subject],basis='named_action' if gesture else 'report_subject')
        if following and i+1<len(passages.fragments):
            nxt = passages.fragments[i+1]
            v = nxt['id']
            np = nxt['parts'][0]
            if (actor in options.get(v,()) and not decisions[v]['speaker'] and np['block']==k
                    and end+m.end()<=np['start'] and END.fullmatch(text[end+m.end():np['start']])
                    and in_window(v,k,a,z) and not text[np['end']:].strip()):
                recovered[v] = actor,dict(kind='exchange',parts=[subject],basis='continued_report')

    gaps = (options.keys() & conflicts.keys()) - verified.keys() - recovered.keys()
    for u,actor,witnesses in corroborated_gaps(passages,receipt,eligible,verified,gaps,reviewed):
        if actor in options[u] and actor in conflicts[u]:
            support = [proof(p) for w in witnesses for p in rows[w]['parts']]
            recovered[u] = actor,dict(kind='exchange',parts=support,basis='corroborated_conflict')
    return recovered
