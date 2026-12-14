"""Synthetic regressions. No private roles, datasets or inferred weights needed."""

import hashlib
import json
from copy import deepcopy

import pytest
from audiobook import planner
from audiobook.core import key
from decision_mix import alternatives, corroborated, score
from decision_replay import WEIGHTS, checked_checkpoint, verify


def sha(s):
    return hashlib.sha256(s.encode()).hexdigest()


def trial(profile="27B", *, tail="", fail=None, left=True, right=True, scale=10):
    snippets = ["“Wait.”", "“Why?”", "“Fire!”", "“Where?”", "“Above.”"]
    blocks = {str(i): v for i, v in enumerate(snippets)}
    blocks["2"] += tail
    raw = "\n\n".join(blocks.values())
    pos = 0
    rows = {}
    for i, s in enumerate(snippets):
        uid = str(i)
        role = ["x" if left else None, "z", None, "z", "x" if right else None][i]
        rows[uid] = {
            "parts": [[pos, pos + len(s)]],
            "proof": [{"block": uid, "start": 0, "end": len(s), "sha256": sha(s)}],
            "projection": True,
            "read": role or "narrator",
            "kind": "quote",
            "actors": [role or "narrator"],
            "fragment": role,
            "split": False,
            "scene": 1,
        }
        pos += len(blocks[uid]) + 2
    labels = {"x": ["Mara"], "z": ["Dale"], "y": ["Kia"]}
    base = {
        "rows": rows,
        "labels": labels,
        "menus": {"2": ["x", "y"]},
        "listeners": {"2": []},
        "stale": False,
    }
    code = deepcopy(base)
    dec = {
        "parts": deepcopy(rows["2"]["proof"]),
        "attribution_review": {"verdict": "conflict", "proposed_speaker": "x", "reviewed_speaker": "y"},
    }
    rec = {"source_sha256": sha(raw), "decisions": {"2": dec}, "proposals": {"2": {"speaker": "x"}}}
    if fail == "shared":
        labels["y"] = ["Mara Fields"]
    if fail == "spoken":
        rows["2"]["read"] = "x"
    if fail == "hard":
        dec["attribution_review"]["witness"] = "strong"
    if fail == "listener":
        base["listeners"]["2"] = ["x"]
    if fail == "proof":
        dec["parts"][0]["start"] += 1
    if fail == "split":
        rows["2"]["split"] = True
    if fail == "competitor":
        rows["1"]["read"] = "y"
    if fail == "menu":
        base["menus"]["2"].remove("y")
    if fail == "source":
        code["rows"]["2"]["read"] = "y"
    if fail == "protected":
        code["rows"]["2"]["fragment"] = "x"
    if fail == "absent":
        code["menus"].clear()
    if fail == "unconfirmed":
        rec["proposals"]["2"]["speaker"] = "y"
    if fail == "different-scene":
        rows["0"]["scene"] = 0
        rows["4"]["scene"] = 2
    return alternatives(
        raw, base, code, rec, {"all": {"proposal": scale}, "noSupport": {"proposal": scale}}, blocks, profile
    )


def test_role_agreement_projects_a_fill_on_both_profiles():
    for t in ["27B", "9B"]:
        r = trial(t)
        assert r["extended"] == r["strict"] == r["bracket"] == {"2": "x"}


@pytest.mark.parametrize(
    "fail",
    [
        "spoken",
        "hard",
        "listener",
        "proof",
        "split",
        "menu",
        "source",
        "protected",
        "absent",
        "unconfirmed",
        "different-scene",
    ],
)
def test_never_force_a_reader(fail):
    assert not any(trial(fail=fail).values())


@pytest.mark.parametrize("suffix", ["?", " — ?", "   …", "”"])
def test_detached_punctuation(suffix):
    assert not any(trial(tail=suffix).values())


def test_continuing_prose_keeps_punctuation_in_context():
    assert trial(tail="? she repeated.")["local"] == {"2": "x"}


def test_nearest_voting_cannot_replace_bracketing():
    assert not trial(left=False)["bracket_only"]
    assert trial(left=False)["near_only"]
    assert corroborated(["x", "y"], 5, (3, "x"), (7, "y"), "near") == "x"
    assert not corroborated(["x", "y"], 5, (3, "x"), (7, "y"), "bracket")
    assert not any(trial(scale=0).values())


def test_weight_asset_is_bound_to_profile_and_source():
    record = {"source_sha256": "a", "proposals": {"q": {}}, "profile": {"profile": "bonsai-9b-vulkan"}}
    ck = {"receipt": record, "sha256": key(record)}
    assert checked_checkpoint("a", ck)[1] == "9B"
    with pytest.raises(ValueError):
        checked_checkpoint("b", ck)
    record["profile"]["profile"] = "other"
    with pytest.raises(ValueError):
        checked_checkpoint("a", ck)
    with pytest.raises(ValueError):
        checked_checkpoint("a", dict(ck, sha256=key(record)))
    assert set(json.loads(WEIGHTS.read_bytes())) == {"all", "noSupport"}
    with pytest.raises(ValueError):
        score({"bias": 1}, {"bias": float("inf")})


def test_punctuation_and_neighbor_ownership_are_separate_guards():
    z = {"full_cast": {}, "utterances": [{"text": "Yes? No."}]}
    a = {
        "spoken": {"p": "Yes? No."},
        "rows": {"q": {"read": "narrator", "spans": [("p", 0, 4)]}},
        "owners": {"p": ["narrator"] * 8},
    }
    b = deepcopy(a)
    b["rows"]["q"]["read"] = "x"
    b["owners"]["p"][:4] = ["x"] * 4
    verify(z, z, a, b, {"q": "x"})
    with pytest.raises(ValueError, match="punctuation"):
        verify(z, dict(z, utterances=[{"text": "Yes No."}]), a, b, {"q": "x"})
    b["owners"]["p"][-2] = "x"
    with pytest.raises(ValueError, match="outside"):
        verify(z, z, a, b, {"q": "x"})


def test_trial_refuses_dynamic_context():
    with pytest.raises(ValueError):
        planner.plan(None, conflict_trial=("sha", {}), context_reviewer=object())


@pytest.mark.parametrize("bad", ["code", "ordinary"])
def test_stale_input_disallows_the_entire_trial(bad):
    opts = {"code": {"stale": bad == "code"}, "ordinary": {"stale": bad == "ordinary"}}
    with pytest.raises(ValueError, match="[Ss]tale"):
        alternatives(
            "", **opts, receipt={"source_sha256": sha("")}, coefficients={}, blocks={}, profile="27B"
        )


def test_equal_scores_do_not_bypass_the_eligibility_checks():
    with pytest.raises(ValueError, match="profile"):
        trial("unknown")


def test_near_requires_the_selected_reader_to_be_present_in_this_exchange():
    assert corroborated(("one", "two"), 10, (3, "one"), (9, "outsider"), "near") == "one"
    assert corroborated(("one", "two"), 10, None, None, "near") is None


def test_full_score_only_supplement_needs_the_single_anchored_reader(monkeypatch):
    from audiobook import dialogue_conflicts as decision_mix

    # Isolate the supplement. Neither base arm receives a high no-support score.
    monkeypatch.setattr(decision_mix.Conflict, "suggest", lambda *args, **kwargs: None)
    monkeypatch.setattr(decision_mix, "previous_choice", lambda *args: None)
    assert trial()["local"] == {"2": "x"}
    for args in [
        {"right": False},
        {"left": False},
        {"fail": "competitor"},
        {"scale": 2},
        {"profile": "9B"},
    ]:
        assert not trial(**args)["extended"]


def test_switch_avoidance_for_one_sided_long_range_votes(monkeypatch):
    from types import SimpleNamespace

    import decision_mix

    q = SimpleNamespace(id="q", choices=("x", "y"))

    def check(l, r):
        monkeypatch.setattr(decision_mix, "evidence", lambda *args: [(10, q, None, {}, "x", l, r, None)])
        return alternatives("", {}, {"stale": False}, {"source_sha256": sha("")}, {}, {}, "27B")

    assert check((5, "x"), None)["near"] == {"q": "x"}
    assert not check((5, "x"), None)["local"]
    assert check((8, "x"), None)["local"] == {"q": "x"}
    assert check((5, "x"), (15, "x"))["local"] == {"q": "x"}


def test_original_comparison_retains_shared_tokens_without_weakening_strict():
    out = trial("9B", fail="shared")
    assert out["cal010"] == {"2": "x"}
    assert not out["strict"] and not out["extended"]
