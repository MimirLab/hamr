"""Only native source observations enter this module. No reference data."""

import bisect
import hashlib
import itertools
import math
import re
from collections import Counter, defaultdict
from dataclasses import dataclass

word = re.compile(r"[^\W\d_]+(?:[’'][^\W\d_]+)*", re.UNICODE)


def clean(s):
    return tuple(t.casefold() for t in word.findall(s))


def who(r):
    return None if r["read"] == "narrator" else r["read"]


def place(q):
    return q["parts"][0][0], q["parts"][-1][1]


def boundary(text):
    return "break" if not text.strip() and "\n" in text else "same" if "\n" not in text else "other"


def fsize(k):
    return round(math.log1p(k), 5)


@dataclass
class Turn:
    id: str
    begin: int
    end: int
    scene: int
    reader: str | None
    p: str | None
    r: str | None
    anchor: bool
    verdict: str
    blocked: bool
    choices: tuple
    kind: str
    clean: bool
    allow: bool
    left: str
    right: str = ""

    def matches(self, v):
        return bool(v and v in (self.reader, self.p, self.r))


def stream(raw, d, rec):
    if d["stale"]:
        raise ValueError("stale source")
    prior = None
    for k, q in sorted(d["rows"].items(), key=lambda row: place(row[1])):
        a, b = place(q)
        if a < 0 or b > len(raw) or a >= b:
            raise ValueError("bad span")
        dec = rec["decisions"].get(k, {})
        v = dec.get("attribution_review", {})
        p, r = v.get("proposed_speaker"), v.get("reviewed_speaker")
        verdict = v.get("verdict", "")
        owned = who(q)
        live = k in d["menus"]
        single = len(q["parts"]) == 1 and q["projection"] and len(q["actors"]) == 1 and not q["split"]
        hard = any(v.get(t) for t in ("witness", "family_report", "reason", "viewpoint_contrast")) or bool(
            dec.get("viewpoint_fallback")
        )
        clear = (
            single
            and not hard
            and live
            and bool(dec)
            and [dict(q["proof"][0], sha256=hashlib.sha256(raw[a:b].encode()).hexdigest())] == dec["parts"]
            and rec["proposals"].get(k, {}).get("speaker") == p
            and k in d["listeners"]
        )
        permitted = tuple(
            x
            for x in dict.fromkeys([p, r])
            if x
            and x in d["labels"]
            and x in d["menus"].get(k, ())
            and x not in d["listeners"].get(k, ())
            and x != "narrator"
        )
        allow = bool(
            clear
            and len(permitted) == 2
            and verdict == "conflict"
            and not dec.get("speaker")
            and not owned
            and not q["fragment"]
        )
        left = "other"
        if prior:
            if prior.scene == q["scene"] and prior.end <= a:
                left = boundary(raw[prior.end : a])
            prior.right = left
        t = Turn(
            k,
            a,
            b,
            q["scene"],
            owned,
            p,
            r,
            bool(single and not live and owned),
            verdict,
            hard,
            permitted,
            q["kind"],
            single,
            allow,
            left,
        )
        if prior:
            yield prior
        prior = t
    if prior:
        yield prior


def context(turns, i, reach=6):
    return {
        j: turns[i + j]
        for j in range(-reach, reach + 1)
        if j and 0 <= i + j < len(turns) and turns[i + j].scene == turns[i].scene
    }


def contiguous(turns, i, j):
    return 0 <= i + j < len(turns) and all(
        turns[k].left == "break" for k in range(min(i, i + j) + 1, max(i, i + j) + 1)
    )


def patterns(ts, i):
    x = ts[i]
    around = context(ts, i, 2)

    def get(j):
        return around[j].reader if j in around and contiguous(ts, i, j) else None

    a, b = get(-1), get(1)
    fixed = {get(j) for j in (-1, 1) if get(j) and around[j].anchor}
    out = {}
    if a and a == b:
        far = {get(-2), get(2)} - {a, None}
        if len(far) == 1:
            out["bridge"] = next(iter(far))
            if get(-2) == get(2):
                out["double"] = out["bridge"]
    candidates = set(x.choices)
    if len(fixed & candidates) == 1:
        out["opposite"] = next(iter(candidates - fixed))
    return out


def inventory(d):
    # A first name can be reused. Match longest known full forms before counting short forms.
    return {k: clean(v[0]) for k, v in d["labels"].items() if k != "narrator"}


def mentions(text, names, turns):
    # Disjoint, case-preserving names, only outside quotations. No reference alias expansion.
    trie = defaultdict(list)
    slots = defaultdict(list)
    for k, name in names.items():
        if name:
            trie[name[0]].append((k, name))
    for a in trie:
        trie[a].sort(key=lambda z: -len(z[1]))
    parts = []
    start = 0
    for t in turns:
        if start < t.begin:
            parts.append((start, t.begin))
        start = max(start, t.end)
    parts.append((start, len(text)))
    for a, b in parts:
        tokens = list(word.finditer(text, a, b))
        j = 0
        while j < len(tokens):
            w = tokens[j]
            n = 1
            if w[0][0].isupper():
                for k, label in trie.get(w[0].casefold(), ()):
                    if len(label) < n:
                        break
                    tail = tokens[j : j + len(label)]
                    if tuple(v[0].casefold() for v in tail) != label:
                        continue
                    if any(
                        not re.fullmatch(r"[. \t]+", text[u.end() : v.start()])
                        for u, v in itertools.pairwise(tail)
                    ):
                        continue
                    slots[k].append(w.start())
                    n = len(label)
            j += n
    return slots


def relation(a, b):
    if not a or not b:
        return "none"
    if a == b:
        return "same"
    if len(a) > len(b):
        a, b = b, a
    if len(a) == 1 and len(b) > 1:
        if a[0] == b[0]:
            return "first"
        if a[0] == b[-1]:
            return "last"
    return "partial" if set(a) & set(b) else "distinct"


def mutual(ts):
    pairs = Counter()
    opposed = Counter()
    usage = Counter()
    anchors = Counter()
    scene = Counter()
    for i, x in enumerate(ts):
        if x.reader:
            usage[x.reader] += 1
            scene[x.scene, x.reader] += 1
            if x.anchor:
                anchors[x.reader] += 1
            if i and x.left == "break" and (v := ts[i - 1].reader) and v != x.reader:
                opposed[frozenset((v, x.reader))] += 1
        if x.allow:
            pairs[frozenset(x.choices)] += 1
    return pairs, opposed, usage, anchors, scene


def features(raw, d, ts, names, loc, info):
    pairs, opposed, usage, anchors, scene = info
    scstarts = {}
    scends = {}
    calls = Counter()
    byscene = Counter()
    hyp = Counter()
    for t in ts:
        scstarts.setdefault(t.scene, t.begin)
        scends[t.scene] = t.end
        for v in {t.p, t.r} - {None}:
            hyp[v] += 1
            byscene[t.scene, v] += 1
        for v in d["listeners"].get(t.id, []):
            calls[t.scene, v] += 1

    def properties(i, v):
        q = ts[i]
        a, b = q.begin, q.end
        sc = q.scene
        data = loc.get(v, ())
        ix = bisect.bisect_left(data, a)
        before = a - data[ix - 1] if ix else 10**6
        after = data[ix] - b if ix < len(data) else 10**6
        near = min(before, after)
        lt = bisect.bisect_left(data, scstarts[sc])
        rt = bisect.bisect_right(data, scends[sc])
        text = raw[a:b]
        ws = clean(text)
        nm = names.get(v, ())
        named = bool(set(nm) & set(ws))
        mentioned = bool(nm and any(ws[j : j + len(nm)] == nm for j in range(len(ws))))
        local = scene[sc, v]
        allbook = usage[v]
        seen = bool(local)
        fixed = anchors[v]
        opts = {
            "assigned": fsize(allbook),
            "code": fsize(fixed),
            "code_present": bool(fixed),
            "unheard": not allbook,
            "other_scenes": bool(allbook - local),
            "local": fsize(local),
            "seen": seen,
            "prior": fsize(max(byscene[sc, v] - 1, 0)),
            "called": fsize(calls[sc, v]),
            "roster": fsize(hyp[v] - 1),
            "ratio": fsize(hyp[v]) - fsize(allbook),
        }
        for k, value in opts.items():
            yield "support_" + k, value
        for k, value in {
            "printed": fsize(len(data)),
            "absent": not data,
            "here": fsize(rt - lt),
            "present": rt > lt,
            "close": near < 135,
            "before": before < 80,
            "after": after < 80,
            "near": near < 700,
            "far": near >= 2500,
            "direct": near < 24,
            "exact": mentioned,
            "part": named,
            "length": len(nm),
            "forward": fsize(min(before, 5000)),
            "back": fsize(min(after, 5000)),
        }.items():
            yield "source_" + k, value
        near_turns = context(ts, i, 12)
        for side, sgn in (("L", -1), ("R", 1)):

            def turn(k, sgn=sgn):
                return near_turns.get(sgn * k)

            def isown(k):
                return bool(turn(k) and turn(k).reader == v)

            def truly(k):
                return bool(isown(k) and turn(k).anchor)

            def gap(k, sgn=sgn):
                return contiguous(ts, i, sgn * k)

            def nominated(k):
                return bool(turn(k) and turn(k).matches(v))

            one = turn(1)
            dist = (a - one.end if sgn < 0 else one.begin - b) if one else 10**6
            sep = q.left if sgn < 0 else q.right
            mx = next((k for k in range(1, 13) if isown(k)), 13)
            fx = next((k for k in range(1, 13) if truly(k)), 13)
            metrics = {
                "own": isown(1),
                "firm": truly(1),
                "same": sep == "same" and isown(1),
                "repeat": gap(1) and isown(1),
                "firm_repeat": gap(1) and truly(1),
                "close": dist <= 90 and isown(1),
                "respond": bool(one and v in d["listeners"].get(one.id, [])),
                "nom": nominated(1),
                "again": nominated(1) and gap(1),
                "two": isown(2),
                "twoNom": nominated(2),
                "alt": isown(2) and gap(2),
                "aba": isown(2) and gap(2) and bool(one.reader) and one.reader != v,
                "altfixed": truly(2) and gap(2),
                "three": isown(3),
                "four": isown(4),
                "returning": gap(4) and isown(4),
                "anchor": fsize(fx),
                "latest": fsize(mx),
                "lit": sum(truly(j) for j in range(1, 7)),
                "nearby": sum(isown(j) for j in range(1, 7)),
                "possible": sum(nominated(j) for j in range(1, 7)),
                "naming": sum(bool(turn(j) and v in d["listeners"].get(turn(j).id, [])) for j in range(1, 7)),
            }
            for k, value in metrics.items():
                yield "turn_" + side + k, value

    def pair(i, x):
        p, r = x.choices
        fs = patterns(ts, i)
        nx = names.get(p, ())
        nr = names.get(r, ())
        k = frozenset((p, r))
        paircount = pairs[k]
        tag = relation(nx, nr)
        same = tag in ("same", "first", "last")
        named = bool(same and len(nx) != len(nr))
        short, long = (nx, nr) if len(nx) < len(nr) else (nr, nx)
        unique = named and sum(relation(short, w) == tag for w in names.values()) == 1
        out = {
            "bias": 1,
            "source_size": fsize(x.end - x.begin),
            "source_question": "?" in raw[x.begin : x.end],
            "source_alone": x.left == "break" and x.right == "break",
            "source_single": x.left == "same" or x.right == "same",
            "support_pair": fsize(paircount),
            "support_opposed": fsize(opposed[k]),
            "support_repeated": paircount >= 3,
            "support_alias": same,
            "support_first": tag == "first",
            "support_last": tag == "last",
            "support_clause": tag == "partial",
            "support_unique": unique,
            "support_recurring": same and not opposed[k] and paircount >= 3,
            "support_reciprocal": not same and opposed[k] > 2,
        }
        fp, fr = (dict(properties(i, v)) for v in (p, r))
        for v, u, c, e in [(p, r, fp, fr), (r, p, fr, fp)]:
            row = dict(out, proposal=v == p, source_long=same and names.get(v) == long)
            for name, num in c.items():
                row[name] = num
                row[name + "_vs"] = float(num) - float(e[name])
            for name in ("bridge", "double", "opposite"):
                row["turn_" + name] = fs.get(name) == v
            row["turn_sandwich"] = bool(
                0 < i < len(ts) - 1
                and x.left == x.right == "break"
                and ts[i - 1].reader == ts[i + 1].reader == u
            )
            row["support_only"] = scene[x.scene, v] > 0 and not scene[x.scene, u]
            row["support_unilateral"] = usage[v] > 0 and not usage[u]
            row["support_alias_seen"] = same and scene[x.scene, v] > 0
            row["source_only"] = bool(c["source_present"] and not e["source_present"])
            row["source_local"] = bool(c["source_close"] and not e["source_near"])
            yield row

    for i, x in enumerate(ts):
        if x.allow:
            yield i, x, list(pair(i, x))
