"""Read-only Full Cast trial. Takes a plain-text file and a stock, frozen attribution checkpoint."""

import argparse
import json
import time
from collections import defaultdict
from pathlib import Path

from audiobook import cast_analysis, dialogue_identity, planner
from audiobook.core import filehash, key
from audiobook.full_cast import Analysis
from audiobook.intake import inspect_source
from audiobook.source_projection import SpanProjection
from decision_mix import alternatives

WEIGHTS = Path(__file__).with_name("decision_weights.json")
WEIGHTS_SHA = "b7dd8b24a74a145e3c546c83dee89ebcca033be9108674d797ed761ff21446b1"
PROFILES = {"bonsai-9b-vulkan": "9B", "bonsai-27b-vulkan": "27B"}


def inputs(doc, receipt):
    # Match the decision menu before role merges. The emitted parts determine actual readers.
    a = Analysis(
        doc,
        {},
        identity=receipt["identity"] if receipt else {},
        shared_speech=planner.RULES in planner.SHARED_SPEECH_RULES,
        identity_revision=dialogue_identity.for_rules(planner.RULES),
        source_voice_fit=planner.CAST_SOURCE_VOICE_FIT.get(planner.RULES, 0),
        defer_role_merges=True,
    )
    passages = cast_analysis.Passages(a)
    items = list(cast_analysis.targets(a))
    menus = {x["id"]: x["roles"] for x in items}
    if receipt and (receipt.get("oversized") or set(menus) != set(receipt["decisions"])):
        raise ValueError("Incomplete attribution checkpoint")
    return menus, {x["id"]: sorted(passages.addressees(x)) for x in items}


def project(doc, result):
    """Map only complete source ranges to readers. Preserve missing or split readings as such."""
    cast = result["full_cast"]
    if cast.get("analysis", {}).get("stale"):
        raise ValueError("Stale attribution")
    blocks = {b.id: b for b in doc.blocks}
    spoken = {d["block"]: d["spoken"] for d in result["decisions"]}
    mapping = {}
    evidence = defaultdict(list)
    owners = {}
    for unit in result["utterances"]:
        reader = unit["cast"]["speaker"]
        for p in unit["cast"]["evidence"]:
            evidence[p["block"]].append((p["start"], p["end"], reader))
        for p in unit["cast"]["reading_parts"]:
            k = p["block"]
            if k not in owners:
                owners[k] = [None] * len(spoken[k])
            a, b = p["start"], p["end"]
            if not 0 <= a <= b <= len(spoken[k]) or any(s not in (None, reader) for s in owners[k][a:b]):
                raise ValueError("Overlapping readers")
            owners[k][a:b] = [reader] * (b - a)
    rows = {}
    for q in cast["quotation_fragments"]:
        actors = set()
        hits = set()
        parts = []
        spans = []
        valid = True
        for p in q["parts"]:
            k = p["block"]
            offset = blocks[k].locator["start"]
            a, b = p["start"], p["end"]
            parts.append((offset + a, offset + b))
            hits.update(w for l, r, w in evidence[k] if max(l, a) < min(r, b))
            if k not in mapping and spoken[k]:
                mapping[k] = SpanProjection(blocks[k].source, spoken[k])
            span = mapping[k].span(a, b) if k in mapping else None
            if not span or k not in owners:
                valid = False
                continue
            spans.append((k, *span))
            actors.update(owners[k][i] for i in range(*span) if spoken[k][i].isalnum())
        valid = valid and bool(actors) and None not in actors
        rows[q["id"]] = {
            "parts": parts,
            "proof": q["parts"],
            "scene": q["scene"],
            "kind": q.get("kind"),
            "fragment": q["speaker"],
            "projection": valid,
            "actors": actors,
            "split": len(hits) > 1,
            "read": next(iter(actors)) if valid and len(actors) == 1 else None,
            "spans": spans,
        }
    return {
        "rows": rows,
        "labels": {v["id"]: [v["label"]] for v in cast["roles"]},
        "stale": False,
        "owners": owners,
        "spoken": spoken,
    }


def verify(before, after, base, trial, proposals):
    """Stop on collateral changes. Render segmentation can change when a speaker changes."""
    for k in ("roles", "identity_links"):
        if before["full_cast"].get(k) != after["full_cast"].get(k):
            raise ValueError("Cast or identities changed")

    def emitted(result):
        return "".join("".join(u["text"].split()) for u in result["utterances"])

    if base["spoken"] != trial["spoken"] or emitted(before) != emitted(after):
        raise ValueError("Spoken words or punctuation changed")
    if base["rows"].keys() != trial["rows"].keys():
        raise ValueError("Quotation inventory changed")
    changes = {k: q["read"] for k, q in trial["rows"].items() if q["read"] != base["rows"][k]["read"]}
    if changes != proposals or any(base["rows"][k]["read"] != "narrator" for k in changes):
        raise ValueError("Proposal and final readers differ")
    allowed = defaultdict(list)
    for u, actor in changes.items():
        for k, a, b in base["rows"][u]["spans"]:
            allowed[k].append((a, b, actor))
    for k, raw in base["spoken"].items():
        for i, c in enumerate(raw):
            if not c.isalnum():
                continue
            old = base["owners"][k][i] if k in base["owners"] else None
            new = trial["owners"][k][i] if k in trial["owners"] else None
            if old != new and not (
                old == "narrator" and any(a <= i < b and v == new for a, b, v in allowed[k])
            ):
                raise ValueError("Reader changed outside a selected span")


def checked_checkpoint(source, checkpoint):
    r = checkpoint["receipt"]
    if not r.get("proposals") or key(r) != checkpoint["sha256"] or r["source_sha256"] != source:
        raise ValueError("Expected a matching attribution checkpoint")
    profile = PROFILES.get(r["profile"]["profile"])
    if not profile or filehash(WEIGHTS) != WEIGHTS_SHA:
        raise ValueError("Unrecognized research profile or weight asset")
    return dict(r, sha256=key(r)), profile


def replay(path, checkpoint, arms=None):
    start = time.monotonic()
    doc = inspect_source(path)
    receipt, profile = checked_checkpoint(doc.source_sha256, checkpoint)
    text = path.read_bytes().decode("utf-8")
    policy = {"full_cast": {"analysis": receipt, "source_sha256": doc.source_sha256}}

    def baseline(result, rec):
        state = project(doc, result)
        state["menus"], state["listeners"] = inputs(doc, rec)
        return state

    code = baseline(planner.plan(doc, {"full_cast": True}), None)
    before = planner.plan(doc, policy)
    ordinary = baseline(before, receipt)
    mid = time.monotonic()
    choices = alternatives(
        text,
        ordinary,
        code,
        receipt,
        json.loads(WEIGHTS.read_bytes()),
        {x.id: x.source for x in doc.blocks},
        profile,
    )
    end = time.monotonic()
    plans = {}
    results = {}
    for arm in arms or (
        ("cal010", "strict", "extended")
        if profile == "9B"
        else ("cal010", "simple", "bracket", "near", "extended", "local")
    ):
        selected = choices[arm]
        digest = key(selected)
        if digest not in plans:
            t = time.monotonic()
            after = (
                planner.plan(doc, policy, conflict_trial=(receipt["sha256"], selected))
                if selected
                else before
            )
            verify(before, after, ordinary, project(doc, after), selected)
            plans[digest] = {
                "seconds": time.monotonic() - t,
                "after": key(after),
                "actual": selected,
                "first": arm,
            }
        results[arm] = plans[digest]
    return {
        "profile": profile,
        "source": doc.source_sha256,
        "receipt": receipt["sha256"],
        "ordinary": key(before),
        "preparation": mid - start,
        "selection": end - mid,
        "comparisons": results,
    }


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("text", type=Path)
    parser.add_argument("checkpoint", type=Path)
    args = parser.parse_args()
    print(json.dumps(replay(args.text, json.loads(args.checkpoint.read_bytes())), sort_keys=True))
