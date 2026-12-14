"""Compare additional offline variants against the production conflict rules."""

import hashlib

from audiobook.dialogue_conflicts import corroborated, evidence, score


def alternatives(text, ordinary, code, receipt, coefficients, blocks, profile):
    if hashlib.sha256(text.encode()).hexdigest() != receipt["source_sha256"] or code["stale"]:
        raise ValueError("Wrong or stale source")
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
