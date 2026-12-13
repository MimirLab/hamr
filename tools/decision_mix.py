"""Offline two-reader conflict experiments. Only ordinary delivered IDs can corroborate a fill.

Input: exact frozen native quote projections from the ordinary and source-only plans,
plus the corresponding managed decisions. Output: proposals for an isolated replan.
The scorer consumes feature coefficients, never evaluation labels or book identities.
"""

import bisect
import collections
import hashlib
import math
import re

import decision_features as features
from decision_exchange import Conflict, distance_vote, strands_tail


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
    if hashlib.sha256(text.encode()).hexdigest() != receipt["source_sha256"] or code["stale"]:
        raise ValueError("Wrong or stale source")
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


def alternatives(text, ordinary, code, receipt, coefficients, blocks, profile):
    if profile not in ("9B", "27B"):
        raise ValueError("No qualified comparison for this profile")
    picks = {k: {} for k in ("cal010", "strict", "simple", "near", "bracket", "near_only", "bracket_only")}
    supplement = {}
    local = {}
    for i, t, clue, scores, prior, left, right, lone in evidence(
        text, ordinary, code, receipt, coefficients, blocks
    ):
        if clue:
            labels = {v: ordinary["labels"][v][0] for v in t.choices}
            for name, arm in [("all", "cal010"), ("all", "strict"), ("noSupport", "simple")]:
                actor = clue.suggest(
                    labels, scores[name], blocked=t.blocked, current=t.reader, disjoint_names=arm != "cal010"
                )
                if actor:
                    picks[arm][t.id] = actor
        if profile == "9B":
            supported = picks["simple"].get(t.id)
            if supported and supported == corroborated(t.choices, i, left, right, "bracket"):
                supplement[t.id] = supported
        elif lone:
            supplement[t.id] = lone
        for method in ("near", "bracket"):
            if prior and prior == corroborated(t.choices, i, left, right, method):
                picks[method + "_only"][t.id] = prior
                if method == "bracket" or any(
                    hit and hit[1] == prior and abs(i - hit[0]) <= 2 for hit in (left, right)
                ):
                    local[t.id] = prior
    base = picks["strict" if profile == "9B" else "simple"]
    for method in ("near", "bracket"):
        more = picks[method + "_only"]
        picks[method] = {
            i: v for i, v in (base | more).items() if i not in base or i not in more or base[i] == more[i]
        }
    start = picks["strict" if profile == "9B" else "near"]
    picks["extended"] = start | {i: v for i, v in supplement.items() if i not in start}
    # Avoid stitching together distant uses of two names when the book changes scenes.
    if profile == "27B":
        local.update(supplement)
        picks["local"] = {k: v for k, v in picks["extended"].items() if base.get(k) == v or local.get(k) == v}
    return picks
