# hamr

Finish and deliver complete books for the listener to review, and use those books and cast reviews to improve Hamr's general engine. Auditions can miss defects that emerge in full performances, reference conditioning, chapter assembly or mastering. Treat every review finding as both an actionable book repair and a requirement on the source-to-character-to-voice pipeline. Keep the loop active: render, listen, fix the shared mechanism, rerender affected performances, and verify the finished edition in context. Individual voice selections, exact-take repairs, transcript agreement and successful synthesis do not establish that automatic casting improved. Verify transfer to other characters, another book and held-out names or archetypes before a new bulk casting review. Preserve review history and accepted choices, and process later rejections of previously accepted actors.

Casting must extrapolate from every available cue. A character's name alone can establish a plausible cultural accent for casting unless explicit character history or a chosen direction overrides it. Do not require a printed nationality before making that artistic inference. Use behavior, setting, archetypes and fantasy anatomy to infer distinctive voices, while keeping casting inferences separate from statements of established biography. Counter Breeze's reported BBC/old-radio prior through the shared prompt compiler, with explicit accent and contemporary studio direction; qualify the effect in actual audio before claiming success.

The finished audiobook is the primary quality measure across Hamr. Use deterministic code for reliable source interpretation, exact spoken text, invariants and recovery. Use qualified local models as a standard stage where they improve the outcome. Compare the approaches on representative source material and actual rendered audio.

Fit the strongest useful recipe to the available hardware. Group compatible work for one model load, reuse verified assets and completed results, and release memory before moving to an incompatible stage. Preserve a practical lower-resource path and verify the ordinary unattended workflow.

Automatic Full Cast designs original voices from the book's character evidence. Use a named built-in clone only when the user selects it for the narrator or a specific role. The clone bank is a user selection catalogue. Respect this boundary on every hardware tier and during recovery.

Use the same managed inference harness for text generation and typed judgments. Share setup, hardware fit, asset identity, process ownership and recovery. Prefer a shared native runtime and resident weights when they give the best result. Integrate a specialized model through the same managed contract so it uses the existing installation and lifecycle.

For operating hamr on a user's behalf, read [the operator guide](src/audiobook/agent_guide.md) or use `hamr agent guide`. Discover the installed command contract with `hamr agent capabilities`.

For questions about available features, start with [the front-page feature guide](README.md#what-hamr-can-do) and [release notes](RELEASE.md). The [expressive narration guide](docs/USAGE.md#expressive-narration) covers automatic dialogue tone, pace, emphasis, authored sounds, and PDF support. Use `hamr agent inspect JOB --content` to see which directions ran in a saved job.

For release work, use the checked source tree. Keep private books, job state, research, source audio candidates and user reports out of the public repository and archives.

Track confirmed wrong speakers in the local development queue. Applied cast corrections and source-verified recoveries create tickets. For attribution defects found during qualification, use `hamr cast report` with the exact occurrence and source witness. Verify the underlying engine fix against the original occurrence and a regression case.

Treat a false assignment to a character or the Game Interface as a speaker defect. For thought and display changes, check nearby narrator prose, reporting clauses, character reactions and dialogue as negative controls. Preserve uncertain ownership. Check that every newly assigned range has printed evidence and that the rest of the reading keeps its prior ownership.

When multiple workers fix attribution for the same source, use the project's shared claims file and a unique owner ID. Run `hamr cast claim --verify` from the current build before changing the code. It records all replay verdicts and reserves tickets that reproduce. To publish a recheck without taking ownership, use `cast verify-ticket` with `--claim-store` and `--owner`. Record a verified fix with `cast complete-claim` or return unfinished work with `cast release-claim`. Use the same claims file from every private replay.

Put character auditions and casting decisions in the book's dedicated cast review when one exists. Register their audio packs with `tools/performance_review.py inbox DIRECTORY add PACK --destination cast`; the shared listening mailbox excludes those entries while retaining their audio and feedback for the cast page. Use the shared listening inbox for other listening experiments. Read saved picks before requesting another audition. Complete each entry after acting on its pick and recording the result. Keep the original audio, picks, and qualification evidence local.
