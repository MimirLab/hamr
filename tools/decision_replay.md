# Offline speaker attribution comparison

This experiment compares ways to fill a narrow kind of unresolved turn from the same evidence before automatic conflict resolution. It runs on the existing CPU planner after the managed pass. It loads no models and never writes a job, merges roles, assigns voices or renders audio.

## Run

Use the qualification environment for this checkout. Give the script a local UTF-8 novel in plain text and a matching checkpoint from normal enhanced preparation at the end of speaker review. The JSON wrapper needs the original `receipt` and its canonical `sha256`. The input should have ordinary settings, with every target reviewed and no oversized requests. Keep the checkpoint private.

```sh
PYTHONPATH=src python tools/decision_replay.py novel.txt checkpoint.json
PYTHONPATH=src:tools python -m pytest tools/test_decision_exchange.py tools/test_decision_mix.py
```

Output contains the baseline and trial plan hashes, changed fragment and role IDs, and elapsed seconds. When several rules produce identical inputs, `first` identifies the timed plan. Count that time once. The tool recognizes the frozen 9B and 27B Bonsai Vulkan profile names. Hardware selection and model scheduling remain the responsibility of the managed runtime.

The experiment computes a source-only plan and an enhanced baseline with a deliberately empty trial. This isolates the comparison from automatic turn recovery in revision 590. To see the current product result, plan normally without a trial argument. It projects delivered readers back onto the source, using the decision menu before role merges. A target must be a single, intact, unassigned quotation with an actual two-reader disagreement. Protected fallback, listener, hard witness, prior assignment, missing proof or a punctuation-only suffix disqualifies it. Proposed readers must already exist in the roster. The planner checks the receipt and target again. The comparison fails on changes to role records, identity links, the spoken text of any block, the emitted non-whitespace character sequence, or other alphanumeric reader assignments.

## Reading the comparisons

- Both profiles include **cal010** as the original full-score paragraph comparison before the shared-token veto. It uses the same protected-reader and punctuation gates as the new arms.
- On **9B**, `strict` needs a firm reader two paragraphs away who is absent from the adjacent paragraphs. The name labels must have no shared tokens and the candidate's full feature score must reach 0.90. `extended` adds the same kind of witness from the reduced scorer only when the same candidate speaks on both sides of this conflict.
- On **27B**, `simple` uses the reduced scorer with the same paragraph and name checks. `near` also checks a guarded name or high-score proposal against the closest ordinary reading by either candidate in the scene. Earlier evidence wins distance ties. `bracket` requires matching flanking readings for this additional route.
- The 27B `extended` variant adds full scores of at least 0.97 when the proposed reader is independently established, speaks on both sides and the competing role never speaks in this scene. **`local`** restricts one-sided support for the name or high-score proposal to two turns. This was the preferred continuity tradeoff on the comparison panel.
- The comparisons all use the same immutable ordinary evidence. No fill becomes evidence for a later fill. The choice between candidate IDs only applies to that turn.

The included weights were fitted to the earlier 27B conflict panel for transfer to new authors. The reduced fit omits role support features. These cutoffs are screening rules. They do not guarantee a probability of correctness. Historical evaluation used separate fits excluding each evaluated author and retained the missing and ambiguous parts. Reusing these transfer weights on the training panel would give an invalid evaluation.

The planner's keyword-only trial argument is an in-process research hook. No job policy or automatic route requests it. Treat a trial as disposable. Existing wrong readers remain outside its scope. Correct reference labels can still represent more than one role ID, and an ID match cannot establish casting or acting quality.
