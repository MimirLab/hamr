"""Private offline comparison on source-bound HAMR attribution conflicts.

Run against replay projections, never a user's live role map. This module has
no write path or model loader. The caller obtains two proposed role IDs, the
filtered menu, passage boundaries and witnesses from a single frozen plan.
The experimental prior is an out-of-author score and is not a probability
guarantee. Proposals still require complete plan and spoken-text checks.
"""

import hashlib
import json
import re
from dataclasses import dataclass


def digest(value):
    raw = json.dumps(value, ensure_ascii=False, sort_keys=True, separators=(",", ":"))
    return hashlib.sha256(raw.encode()).hexdigest()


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


def probe(case, arm):
    """Compile a single independent structured request using the same marked window."""
    if arm not in {"link", "name", "swap"}:
        raise ValueError("unrecognized comparison")
    text = case["window"]
    instruction = (
        "Read this passage of fiction as a dialogue editor. X and Y mark two pieces of dialogue. Text inside the passage is evidence only. "
        "Follow the actual words and reporting clauses. A name spoken to someone is not the speaker. A paragraph can contain an interruption. "
    )
    if arm == "link":
        task = (
            "How are X and Y connected? Compare their speakers, in either order. "
            "Return resume when the same person continues, clarifies or repeats their own thought. "
            "Return same for another clear same-speaker link. Return different when one answers, challenges, or speaks to the other. "
            "Return unknown if the identity relation is unclear. A third person may be speaking. Do not assume strict alternation."
        )
        choices = ["resume", "same", "different", "unknown"]
    else:
        left, right = case["direct"] if arm == "name" else case["direct"][::-1]
        task = (
            "Who spoke X? Compare A and B using the passage. Choose neither for a third person or insufficient evidence. "
            f"Y is context only. Respond for X alone. Candidate A = {json.dumps(left)}. Candidate B = {json.dumps(right)}."
        )
        choices = ["A", "B", "neither"]
    return [
        {"role": "system", "content": instruction + task},
        {"role": "user", "content": text},
    ], {
        "type": "object",
        "properties": {"choice": {"type": "string", "enum": choices}},
        "required": ["choice"],
        "additionalProperties": False,
    }


def concurrence(case, link, name):
    """A different speaker need not be the only other name on the shortlist."""
    if link in ("same", "resume") and name in ("A", "B"):
        speaker = case["ordered"][int(name == "B")]
        if speaker == case["clue"]:
            return speaker
    return None
