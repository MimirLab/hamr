# hamr 0.4.9.dev195 — Following the conversation

- **Dialogue boundaries.** A pair of possessive apostrophes can enclose pages of dialogue. Hamr checks the reports inside the apparent quotation before treating those apostrophes as punctuation. It also checks for a change of speaker after a letter or an interrupted line.
- **Speaker identity.** Repeated introductions and nearby mentions can connect a scene’s title to its named holder. Competing names and saved role choices prevent the link.
- **Enhanced Full Cast.** Hamr reuses the speaker proposal and review already available. It checks the reporting subject, protects first-person and collective replies, and can fill a disputed turn when the speakers around it provide strong support. This adds no extra model pass.
- **Dialogue across editions.** Hamr uses the visible prose to order speaker choices. A paragraph that wraps differently on the page can keep the same speaker. Hamr preserves intentional line breaks and excludes hidden text from speaker decisions.
- **Saved evidence.** A soft line wrap could make an unchanged paragraph look edited and prevent Hamr from recovering speakers elsewhere in the book. Hamr now [checks the passage the model saw](docs/ATTRIBUTION.md#replaying-attribution-evidence) and verifies quoted phrases at their original locations.
- **Studio.** Setup and Resume reach the requested command. A manual cast shows how many speaking roles still need a voice. Choose voices in the saved draft to clear a pending voice design.
- **Studio library.** Search the shelf by series, author, topic or narrator. [Choose a cover or cast portrait](docs/USAGE.md#artwork-and-publication-details), control optional online matching and apply selected cover or tag changes to a new edition using the saved audio. The [animated night sky](docs/USAGE.md#following-a-recording) supports reduced motion.
- **Game Interface.** On a Full Cast job, `hamr cast displays JOB --local` uses the configured local model to [suggest messages for review](docs/CAST.md#give-a-display-a-voice) across input formats. The review keeps decimal meters together and checks whether the story says the notice actually appeared. You decide which passages to assign.
- **Reading in context.** EPUB narration preserves ambiguous parenthetical names and numbers in prose and linked notes. Plain text can use spelled-out chapter numbers and paired opening and closing sections. Prices keep their scale and currency together, and the verifier compares equivalent spoken amounts.
- **Single quotes.** A possessive inside a line of dialogue can keep its speaker and delivery cue. Reported speech and initials also help distinguish ordinary names from royal titles.
- **Reading plain text.** Hamr recognizes more numbered stories and chapters, keeps dialogue after abbreviated years and checks who spoke when a report includes a gesture or a delivery direction.
- **Voice pitch.** A description just after a line can guide the speaker’s pitch when the speaker is clear. A temporary change such as “high with fear” stays in the scene. Explicit casting choices still take precedence.
- **Reading aloud.** Hamr follows more interrupted dialogue, distinguishes the questioner from a possible reply and reads more travel times and duration ranges naturally. Verified publisher wrappers and repeated scanned headers stay in the companion.
- **Full Cast.** Hamr can connect two familiar names when the narrator explicitly explains who uses them. It also follows short exchanges through a recognition or a repeated name, and can give a direct thought or an unquoted message read aloud to the named character.
- **Resuming mastering.** Hamr skips redundant progress saves when all the loudness measurements in a batch are already cached.
- **Reported speech.** Hamr checks for dialect apostrophes that enclose independent replies. Two forms of the same titled surname no longer establish alternating speakers on their own.
- **Reading older editions.** Hamr reads more diary times and shared titles aloud, preserves verse in preformatted passages and checks scanned word breaks against printed spellings elsewhere in the book. Studio checks the printed byline when a publisher header and file metadata disagree.
- **Saved books.** New plans use reading revision 598. Existing jobs keep their recorded revision until you opt in with `hamr repair JOB --upgrade-rules`. Add `--reimport` to apply importer fixes from the original snapshot. Review the revised plan with `hamr show JOB --content` before resuming.

## Previous update — Notes and saved recordings

- **EPUB listening** keeps identified bibliographic entries and inline citation details in the companion while reading explanatory notes. For a saved book, run `hamr repair JOB --references companion` and then `hamr resume JOB`.
- **Narration** reads diary timestamps and supported year ranges naturally in prose. New plans use reading revision 587. Use `hamr repair JOB --upgrade-rules` to adopt the new readings on a saved job.
- **Speech review** can reuse the previous verifier report when an individual transcript is missing and the saved audio matches. `hamr review JOB --instructions PASSAGE` retrieves playback, export and report commands.

## Previous update — Optional speech alerts

- **Export** can finish with open speech alerts once Hamr checks all current recordings. Listener reports remain attached to the reviewed audio. Export never records a listening decision.
- **Review** highlights likely missing or extra phrases, changes in meaning or value, and listener reports. Ordinary transcript differences remain in the verifier report. Real word substitutions can go unflagged.
- **Retakes** can recover a short, exact opening followed by a missing ending when two distinct verifiers agree. Spacing alone does not trigger a retry.

Run `hamr qa JOB --recheck` to update a saved review using existing transcripts and `hamr resume JOB` to finish the book. Run `hamr review JOB` for playback and report commands. See [review saved speech](docs/USAGE.md#review-saved-speech) for the expanded diagnostics.

## Previous update — Listening and repair

- **Studio** shows source covers, keeps a shortlist while you audition narrators and lets you compare the sample readings one sentence at a time.
- **Full Cast** recognizes more speaker names and recurring reporting cues. [Optional speaker review](docs/ATTRIBUTION.md#optional-speaker-review) presents possible alternatives one line at a time. The current reader stays in place until you choose a change.
- **Casting** keeps compatible feedback across recasts. A temporary stammer or pitch change can inform a scene without defining an actor for the rest of a series.
- **Review** follows the printed occurrence through earlier edits. Inspect one passage with `hamr show JOB --passage ID`. Restoring a rejected script or take brings back its unresolved complaint.
- **Mastering** checks decoded speech for loss, including individual voices missing from shared replies. Very quiet or similar voices can still leave the comparison inconclusive.

New plans use reading revision 586. Existing jobs retain their saved rules. See [review and repair](docs/USAGE.md#review-saved-speech) before upgrading a book.

## Previous update — HAMR Studio

Run `hamr studio` to open the illustrated local audiobook studio. Start with *The Lantern at the Ford* to hear two readings of the same scene, or bring your own manuscript. Browse voices, preview a reading plan, direct your cast, record chapters and save the finished M4B. Studio shares the command line’s local library and listening decisions.

Studio includes its artwork, fonts and sample recordings. Use `hamr studio --no-browser` to print the private address. [Make your first book](docs/USAGE.md#open-hamr-studio).

Windows preview also checks source files consistently across opened handles and validates original ZIP names before extracting a runtime.

## Previous update — Less repetition in listening review

Speech review groups repeated source words across different recognizer spellings and passages with several edits. Browser and CLI acceptance record each reviewed word site on its exact recording. A passage clears only after all its residual edits are accepted; missing clauses, altered values and listening findings retain their holds.

Speech comparison recognizes productive British/American verb inflections and prefixes, additional `-our` forms, learnt/learned, exact compound joins and named Saint/St variants. Source-bound title alternatives keep their independent readback checks. Recognizer homophones can be reviewed together without globally equating different words or names. Obvious duplicated source function words/comparators may be spoken once; meaningful repetitions remain distinct.

The existing two-attempt recovery budget now catches one missing opening word or number and single-word bracket omissions. A repeated, independently confirmed bracket loss tries commas in the second TTS request, retaining the canonical text, voice and all words. Standalone shortened year ranges such as `1901–74` now read as `1901 to 1974` in new plans; saved reading revisions retain their behavior.

Independently corroborated repeated-word stutters and spoken quote/slash labels at printed punctuation use the existing word-recovery route. The Unix installer also gives its pre-install export and child processes an owned checkout scratch directory, cleaned on success or failure.

Use `hamr qa JOB --recheck` to rescore existing exact-take transcripts. Use the normal `run`/`resume` flow for automatic retakes; QA alone does not synthesize audio. Replanning an old book remains an explicit repair.

## Previous update — Shared speaker evidence traversal

Full Cast's evidence producers share one lazy paragraph traversal. It checks quotation count, source eligibility and scene ownership through the existing parser. Source witnesses retain their order and saved rules retain their original registrations.

Faithful revision 576 gives the managed speaker pass a printed recipient cue in commands such as “Hold the rope, Ada! It’s slipping.” Conflicting names produce no recipient hint. A reporting witness still takes precedence.

## Previous update — Simpler attribution replay

Source discovery and saved-analysis replay now share one ordered exchange catalogue and one paragraph grouping pass for 30 rules. They retain their own checks for which evidence may change a speaker. Reporting and continuation rules select their features from the saved identity revision. The quotation scanner uses the same settings when it retries an orphaned apostrophe.

The follow-up removes 545 net lines of production code from dev187. It retains the 511 historical identity mappings and the existing planner revision.

## Previous update — Shared source attribution

Full Cast shares ordered quotation traversal, reporting matchers, unique-name resolution and versioned handoff registration. The shared dispatcher replaces 77 repeated registration branches while retaining lazy proof evaluation, source scopes, evidence barriers and historical rule behavior. Both mechanical consolidations passed exact cast-manifest and utterance comparisons across 3,459 plans. Specialized source rules remain where their distinct guards have not been shown redundant; the [attribution maintenance guide](docs/ATTRIBUTION.md) records where future repairs belong and how to qualify retirement.

New reading revisions preserve both occurrences of a witnessed repeated bid and resolve narrowly grounded `blustered`/`stammered` tags against the completed scoped cast. Ambiguous names retain their literal witness and candidates. Scoped self-reported names now survive in the existing discovery and model-request paths as observations, without silently merging characters or choosing their voices. Shipped revision 572 retains its earlier behavior.

Private whole-novel comparisons preserved all old owners and continuous words, with one recovered directly reported speaker and one ambiguous tag left unresolved. Actual GPU shadow comparisons also ran through the managed runtime. Neither candidate met the evidence needed for automatic replacement, so no new model backend, dependency or automatic route is enabled. These checks qualify source attribution and compatibility, not acoustic performance or an error-free book.

## Previous update: EPUB and speech-review reliability

EPUB placeholders and repeated ornaments no longer become spoken image labels. Section breaks preserve pauses, meaningful descriptions remain reviewable, and a source-bound book policy can silence an individual image resource. EPUB landmarks, section types and conventional reference headings now feed the same companion policy as PDF references; narrative introductions remain spoken.

The existing retry path recognizes shorter cutoffs at opening quotes or brackets and bounded missing parenthetical phrases. Speech comparison covers additional British/American spellings, compound splits and honorifics. Repeated short word disagreements have sampled bulk acceptance in browser review and the CLI, with atomic checks of the exact current recordings. Missing clauses, changed numbers and negation remain distinct. Existing audio needs `hamr qa JOB --recheck` to use the updated comparison policy.

Commands, jobs and subprocesses use owned scratch storage and remove it on exit; startup sweeps dead-owner scratch. Stale format dependencies now name the missing package and the dependency-sync command. A suspicious one-character chapter-number suffix produces a hint without rewriting the source. Saved clone requests now check the WAV duration against the existing 30-second preparation limit, including low-rate files that could evade a byte guard. These repairs do not establish the cause of an unavailable user's original audio failures.

## Previous update: keep listener preferences across recasts

A character recast now carries earlier saved biography, direction and voice comments into the existing creative casting stages. Reviews retain their character, original event and recording bindings. Compatible preferences survive a later rejection: replacing an old-fashioned accent does not discard a request for a softer, clearer voice. Newer explicit changes still take precedence, and a chosen audition does not imply approval of every quality.

Previous recast requests remain in the next generation's history. A changed review invalidates an outdated recast preview; unrelated characters, literal source evidence, selected actors and earlier recordings remain separate. Imported review history uses the same bounded, role-scoped contract. These are input and recovery guarantees, not evidence that a new persona or voice sounds right; listening qualification remains required.

## Previous update: local character objectives


Explicit enhanced Full Cast preparation can interpret selected, already attributed quotations through the existing managed scene stage. Exact words, reader and nearby source witnesses stay fixed. A local acting objective joins the existing delivery texture: a hoarse voice can express recognition or reassurance instead of receiving hoarseness alone. Abstention preserves the prior delivery, and authored passage directions keep precedence.

The ordinary scene/listener and performance request paths carry these objectives with the accepted voice. Bounded native text-model controls and source/request preservation checks have passed. One model explanation confused two participants; that factual explanation was rejected while the independently compatible acting choice remained separate. These checks establish neither general interpretation quality nor convincing audible performance. Casting, performance banks and earlier recordings retain their existing qualification boundaries.

## Previous update: selected narrator objectives

Explicit enhanced Full Cast preparation can review exact, already narrated source ranges through the existing managed scene stage. The model receives the fixed reader, words and nearby source witnesses and proposes a local storytelling objective. Compatible expressive choices remain distinct from literal delivery facts. Uncertain and no-extra-effect results preserve existing delivery; authored passage directions retain precedence. The result follows the ordinary source-scoped performance path with the accepted narrator voice.

Native text-model comparisons retained both failed interpretations and a corrected prompt with opaque control IDs. Source interpretation and request transport are qualified separately from audible acting. The new route selects neither a new actor nor a reviewed performance bank.

Word review also recognizes a narrowly bounded written hesitation at a later sentence inside a quotation. It retains the sound and neighboring words while keeping other interjections, missing sounds and protected names distinct. This resolves an ASR spelling difference; timing, emotion and performance still require their own review.

## Previous update: reviewed methods across equivalent installations

Reviewed prompt banks can opt into a verified recipe scope for the pinned Linux CUDA adapter. The same reviewed methods can then follow verified assets to another installation folder. Model, runtime, Python binary, inference source, worker, environment fingerprint, execution settings and exact voice conditioning remain part of the scope. Unknown execution options or changed fingerprints do not match. Normal runtime asset and device admission still applies.

The bank retains the original reviewed backend hash; actual generation retains its own backend and PCM receipt. Legacy banks still require their exact backend identity, and existing selections and audio keys remain unchanged. This carries an existing review within the same execution recipe; it does not establish acting quality for another voice, intended state, seed or passage.

Full Cast also captures explicit named vocal actions after an owned thought boundary or a bounded physical-response clause. Standalone intransitive choking now has a semantic action record. Existing scene and source-participant guards apply, and the reporting words remain narration. Newly captured actions stay pending an execution mapping or performance qualification; a source verb alone does not enable a sound.

## Previous update: source-marked name spellings

Speech review can reconcile a joined spelling inside a complete, italic-marked named utterance when an independent recognizer recovers the exact reading from the same recording. The check requires the owned raw source range and hash, an unchanged neighboring word, and timing from at least one observer. Context-only source blocks do not replace the spoken range. Changed letters, missing words, stale source witnesses, unmarked phrases and two-word utterances remain outside this route.

This extends the existing compound-spelling review without changing the source, synthesis request, recording, actor or acting decision. Earlier transcripts remain in the report. Recheck saved recordings to apply the new comparison; a word-check pass does not establish good performance.

## Previous update: anonymous source participants

Casting evidence for an anonymous reporting label now follows the existing source identity anchors. Ordinary phrases such as “one by one” and “another day” no longer manufacture character mentions. The same guard applies before semantic source linking, so unrelated actions cannot gain a character link from these common words alone.

New character-evidence requests use revision 71; earlier revision-70 requests remain readable without rewriting their saved evidence or choices. Exact owned speech, narrator reporting, other descriptive roles and accepted voices remain separate. Compatible creative invention is still welcome: this repair concerns whose literal source evidence is supplied to the creative stage. A new model interpretation and its actual voice still require their own qualification.

## Previous update: witnessed title identity with retained casting

An exact scene-local nickname proof can now resolve a quotation even when its generic role is present in a retained production roster. Other uses of the title, chosen voices and explicit source overrides remain separate. This repairs a difference between lean research inputs and complete production settings through the existing attribution path.

Scene-direction regression checks also retain exact source-word ownership when capturing a separate vocal action splits a narrator passage. The captured action stays pending execution qualification, and an intervening actor still prevents an unsupported delivery direction from reaching the next quotation.

## Previous update: source ownership through reporting beats

Full Cast can recover a named speaker through bounded local reporting and self-correction beats, with independent participant and scene witnesses. The reporting prose stays with the narrator. These paths repair source-only planning gaps while preserving the checked saved-analysis readings.

Standalone vocal actions can also inherit their performer from a completed, strongly attributed reporting clause in the same paragraph. Quoted vocal delivery, competing actors, negation and weak last-speaker guesses remain separate. Captured actions retain their witnesses and stay pending execution qualification; this update does not enable unreviewed vocal synthesis.

The integrated changes passed 2,396 relevant software checks, four complete Book One/Book Two planning replays against the qualified production inputs, and preservation checks on nine earlier native bank requests. This qualifies source routing and request preservation, not acting quality or a finished audiobook. Existing casting choices, recordings and listening history remain available.

## Previous update: approved passages and adjacent voice evidence

Full Cast repair keeps an approved recording when a chapter selection changes only its positional utterance ID. It verifies the exact source occurrence, words, actor, reference, direction and seed, retaining the actual producer receipt. Changed inputs invalidate the choice; ambiguous source matches stop the repair.

Character retrieval can carry an adjacent narrated voice description alongside an independently owned utterance. The evidence names the described speaker while the reporting sentence stays with the narrator. The normal managed extraction/review path has retained a real high/almost-melodic observation and a temporary-voice control with their local scope. This does not select a permanent voice trait, replace accepted casting or establish acoustic quality. Earlier evidence recipes and auditions remain available.

## Previous update: retain reviewed performance seeds

Prompt-bank variants can retain a reviewed native seed while the occurrence seed varies the choice among acting methods. This keeps the tested instruction, guidance and seed together when other seeds produce a different emotion. Saved choices resume unchanged; explicit retakes can still resample, and their request identity records when the reviewed seed was changed. Existing banks without variant seeds retain their earlier requests. A matching seed does not establish acting quality on new words or in a new scene.

Refining an exact reviewed vocal action also retains independently captured source qualities such as a long, slow sigh or a strangled gasp. The merge requires the same actor, action kind and exact source span. It changes neither spoken words nor narrator ownership and does not enable unqualified vocal execution.

## Previous update: reviewed performance variation

Reviewed prompt banks select among several acting methods within the existing performance path. A saved seed varies the method across occurrences while preserving the choice during resume. Banks match the actor's exact conditioning, backend, intended state and vocal-action kind. A spoken method preserves the source words; a separate vocal method retains its performer and narrator reporting. Later rejections can retire methods without rewriting earlier takes. See [the prompt-bank contract](docs/PERFORMANCE_PROMPT_BANKS.md).

Exact source-span directions now carry their expected narrator or character through passage splitting, including adjacent quotation punctuation. Named vocal-action capture recognizes qualified “let out” and “gave a” forms while retaining literal physical qualities and source affect. These captures remain pending execution qualification. A corroborated same-paragraph speech continuation can follow its named speaker's coordinated step without taking the reporting action from the narrator.

The combined performance/source changes passed 2,265 relevant software checks. Nine native requests through the reviewed bank entry path have verified device, request and PCM identities; their new artistic quality still requires listening. No installed book, selected actor or unreviewed source opportunity is automatically replaced by this feature.

## Prior Full Cast development foundation

Full Cast progress is consolidated on `main` for continued development. This snapshot includes source attribution and shared ticket claims, character evidence and creative casting, dedicated cast review, series continuity, targeted repair, mastering and managed NVIDIA CUDA. It preserves the earlier main-branch export, decimal-reading and cold-start fixes. See [current scope and remaining work](docs/FULL_CAST_STATUS.md).

Linux qualification passed 6,256 tests with one platform skip. Windows preview is unfinished: its initial job status masked 14 failed checks. The workflow now stops on native command failures, and the remaining portability cases are recorded in the status page. A green job from the earlier workflow does not establish Windows qualification.

- Source vocal actions retain their performer separately from narrator reporting, exact witnesses and semantic kinds. New non-laugh actions remain pending execution qualification even when a marker exists. Explicit synthetic previews preserve the book words and never bind automatically; existing laughs and saved takes remain compatible.
- Source-backed repeated interruptions follow the witnessed blocker. A clothing reveal prefers its explicitly printed full name over an unrelated person sharing the first name, while preserving the short-role fallback.
- Normal automatic RTX 5090 CUDA activation and three subsequent accepted-reference requests passed native device, request and PCM checks. Host and device budgets, model settings and existing routes are unchanged. Listening quality remains separate.
- Failed experimental casting reviewers and unfinished acoustic recipes are not promoted. Full Cast still needs character-fidelity, emotional-performance and complete-book listening work. Research retains its private checkpoints and listening feedback separately from adopted book performances.

## Accumulated development changes

- Full Cast repair retains an explicitly selected recording when chapter selection changes only its positional utterance ID. It requires one exact source occurrence with unchanged words, actor, reference, direction and seed, preserves the recording's original producer receipt, and rejects ambiguous matches. Explicit retakes and changed performance inputs still release the choice.

- Rebinding an earlier approved delivery can recover its words from the saved passage when the delivery record omits its redundant speech field. The original words, request and approval history remain intact, including directions whose synthesis text contains vocal markers.

- Suggested and automatic setup can choose the locally tested native BF16 CUDA engine on a single Linux RTX 5090 when its device and system-memory budgets fit. Previously the recommendation loop considered only CPU and Vulkan despite the working CUDA installer. Unknown fit, device masking, multiple GPUs and memory pressure retain the existing choices. Setup still verifies native speech before activation. Guided setup describes the full BF16 model correctly; other GPU models retain their existing routes.

- A single quoted utterance no longer becomes a lasting speech characteristic solely from a model's phase label. Fresh character evidence reuses its existing utterance/property audit and duration check to keep that observation local. Narrated vocal qualities and supported longer speech patterns remain available, while the exact words, speaker, source evidence and earlier saved recipes are preserved. No model stage is added.

- Characterization evidence retains the immediately preceding named narration when a selected passage uses third-person pronouns. That exact context travels with the passage through extraction, source review, smaller-window recovery and creative casting. The existing ownership check can distinguish a trait's subject from someone merely mentioned in the passage. Context resolves the person; it does not establish that the main passage states a quality. Source wording, dialogue ownership and selected voices stay unchanged.

- New character evidence checks whether a denial was actually expressed when a model labels an observation `denied`. The existing reviewer records that decision separately from its general verdict, so hostile criticism and unfavorable descriptions do not become denied facts. Earlier extraction can be reused, while the changed review is checked again. Saved older recipes and selected actors retain their existing contracts. Broader source interpretation and vocal quality remain under qualification.

- Creative casting can rewrite a malformed or clipped portrait once within the existing writer. It preserves the rejected draft and resumes the correction without repeating the concept or source dossier. Repeated conflict IDs receive one independent anchor check while retaining the reported list. Independent character review and the complete-prose limit still apply; repeated failures stay held. Completed personas and selected voices keep their existing bindings.

- Character biography writing keeps distinct notes in the same category, including complementary speech habits and development that a later note describes. Exact repeated prose is omitted. Writer refreshes retain earlier paragraphs and keep an existing voice reference when its complete casting material is unchanged.

- Fresh source rules can keep an interrogator's untagged follow-up question after a cut-off denial when a checked voice introduction, the named respondent and the continuing physical challenge agree. Reporting prose keeps the narrator, conflicting evidence preserves the prior owner, and earlier saved rules retain their behavior.

- Creative casting retains bounded full cited paragraphs so a short claim can keep its surrounding character context. It prioritizes the source facts behind identity summaries within the existing topic budget and omits a summary when those facts are already present. The portrait writer expands the interpreted concept with explicit constraints and dialogue; independent review still receives the full material. Changed writer generations retain their history and selected actors. Character and audible quality remain under qualification.

- Creative character concepts request complete, concise trait phrases within the existing field limits. The versioned writer refreshes generated concepts while retaining source dossiers, prior generations and selected actors. This repairs observed clipped phrases; broader character and audible quality remain under qualification.

- Fresh enhanced character evidence retains a clearly attributed origin inside a longer self-introduction, including passages added by semantic retrieval. It keeps the speaker's account and exact source clause without consuming the model's claim budget or hiding the rest of the passage. Earlier evidence recipes retain their behavior; creative portraits and chosen voices remain separate.

- Fresh Full Cast source rules keep a bare boy/girl description from imposing a child voice. The wording still informs presentation and characterization; explicit youth and numeric ages retain their existing constraints. Saved earlier source rules remain readable with their original behavior.

- A series cast file can automatically carry cited background from other confirmed character appearances into original actor design. It retains each observation's source volume and scope, uses an earlier printed accent when the current book omits it, and preserves current explicit voice cues and chosen actors. Background can be combined with an existing reviewed cast without changing its speaker ranges. New identity links still require review; audible casting quality remains under qualification.

- Explicit development preparation can interpret how an already-attributed turn tries to build listeners' enthusiasm. It uses the complete turn and bounded source context independently of biography claims. The saved choice survives recovery; changed prompts or context retain earlier decisions, and disabling the stage preserves its results. Narrator, System, hidden text and changed reading ownership are excluded. This remains experimental, with no default activation or completed-book acting qualification.

- An explicit development `vocal_body_strategy='techniques'` classifies physical form separately and lets the model select versioned vocal techniques whose instructions are compiled by code. Classification, selection and compilation resume independently; unknown forms or unavailable techniques remain held for research. Existing preparations retain their method, and selected actors stay pinned. The technique inventory and rendered combinations remain experimental and do not enable a new default casting path.

- Explicit development actor preparation can add a checked vocal-body instruction after defining the character's voice. In this mode, stock creature phrasing and the special soft-siren direction are deferred; explicit vocal facts remain fixed. The stage preserves the base direction, records writer/readback/comparison decisions separately, retains failed attempts and resumes without repeating completed work. Existing preparations stay on their saved stages. Body realization and transfer to the target text and speech models remain under qualification.
- The development vocal-body writer retains stable construction details alongside a recognized or descriptive creature type. A general form no longer hides a separate feature such as an articulated metal jaw. Changed details refresh the additive decision while preserving its earlier attempts and the base actor.

- Experimental `setup --profile cuda-bf16-fast-decode` acquires the pinned RTX 5090 runtime, weights and isolated package environment through normal setup. Native speech verification precedes activation; the existing engine remains active on failure. Cached environments recheck their complete package inventory. Managed reconstruction, native GPU activation and saved-backend voice-design/ordinary-clone checks passed on the RTX 5090. Automatic CUDA recommendation and audible casting quality remain open.

- Character-direction review distinguishes essential embodiment and vocal identity from decorative human appearance. Compatible omitted or invented clothing no longer has to satisfy a literal appearance inventory. The versioned comparison refreshes older holds and retains their history.

- Preparation retains per-character recasting feedback, generation and seed allocation when switching text-model profiles or importing a recipe into a new checkpoint. A current recipe's newer request also takes precedence over an older completed checkpoint. Model-dependent outputs can be rebuilt while listener intent, saved stage choices and selected voices remain in place.

- Character-direction distillation reads the proposed direction independently before comparing it with the intended persona. Generic voice descriptions cannot inherit missing personality from that reference, while compatible invented imagery remains valid. Each readback resumes independently and is bound to the accepted result.

- The engine guide documents the existing staged RTX 5090 CUDA setup and the pinned tokenizer's nonfatal SoX import warning. Automatic CUDA acquisition and selection remain separate work.

- Experimental actor preparation can distil an oversized character frame with a local writer and separate meaning check. It preserves the complete acoustic direction, saves each attempt for resumption, and holds uncertain or changed character meaning. Existing preparations retain their selected stages; fitting frames require no additional inference.

- Optional character-frame auditions check the complete reference instruction against the existing speech byte limit before GPU work. Body, personality and acoustic cues remain intact when an oversized direction needs correction.

- Optional reference-voice auditions retain unfamiliar bodies for proper-named characters from stable embodiment descriptions, alongside their personality and acoustic direction. Complete selected descriptions and their origins stay visible, without requiring a species catalogue. Existing selected voices, body/role routes and default requests keep their behavior; audible fantasy casting remains under qualification.

- Reference-voice auditions can explicitly carry the generated character archetype and defining qualities into Breeze, alongside the locked acoustic direction. Established bodies and open descriptive role labels can retain fantastic forms without a closed species list. This comparison mode preserves existing actors, guidance, seeds and ordinary clone requests; automatic adoption still requires listening qualification.

- Recasting rejects an excluded accent returned by a text model, including common equivalent labels, and retries before holding the actor for review. The same check covers older source defaults. Updated rejection bindings refresh cached decisions while selected voices stay pinned.

- Recasting preserves a requested accent reported missing in a rejected take, including its degree and exact review wording. This correction reaches every actor stage and takes priority over a default or older source accent; explicit prohibitions and bare rejection labels keep their separate routes.

- Listening comparisons support two to eight separately labeled recordings, with saved choices and comments tied to the exact option. Existing single recordings and A/B/C comparisons keep their bindings.

- Refreshing character evidence preserves an unchanged actor's planned reference seeds when another character is awaiting a new design. Deliberate recasting and changed designs retain their own fresh allocations.

- Creative casting samples a character's attributed dialogue across scenes, with more coverage for frequent roles. The writer can use conversational manner alongside biography facts, while exact ownership and source ranges remain intact. Earlier creative generations and their context stay in history.
- Creative review separately checks flagged anchors for an actual contradiction. Compatible inventions and omitted history can clear false conflicts; genuine contradictions and uncertainty continue to hold the actor for review.

- Cast feedback includes exact-audition replacement requests saved with acceptance decisions. New recasts carry explicit rejection meaning through character and voice design, so terse complaints such as “UK” identify unwanted qualities. Undoing a request removes it from the merged readout while ordinary comments remain intact.

- Agent capabilities now list the supported whole-request instruction guidance values and serial requirement, using the same values as the speech validator. Operators can check a proposed comparison before loading speech weights.

- Fresh enhanced actor preparation uses a creative persona stage: a unifying character concept, imaginative actor portrait and conceptual-fidelity review feed voice design and phrasing. Source dossiers remain separate, saved stages resume, and selected actors stay pinned.
- Cast review can explicitly recast one rejected character, including an older saved actor. The affected passages are previewed; its previous voice, design and performances stay in history while normal resume prepares a replacement. Other actors and source ownership stay fixed.
- Creative persona inputs retain semantic categories and capability context while combining repeated statements. The portrait writer leaves voice instructions to the acoustic compiler.

- Saved character evidence preserves an exact identity anchor for a separately named observer without treating that observer as the dossier subject. Fresh review and replay agree on the supporting source, while independent unresolved pronouns remain uncertain.

- Character dossier upgrades can reuse raw evidence extractions across skipped, compatible review revisions. Exact source windows stay bound to their character, while the current source judgments run again and incompatible extraction changes start fresh.

- Narrated biography properties receive an independent source check when their witnesses include dialogue. Body, background and acoustic descriptions stay separate from what somebody says about an addressee, while actual speech acts and quoted wording keep their own evidence route. Saved judgments refresh without replacing selected actors.

- Semantically retrieved character passages require their own source identity witness before supplying biography facts. An unrelated pronoun paragraph no longer supplies personality, public demeanor or physical traits merely because it ranked highly in retrieval; named, spoken and verified viewpoint links remain usable.

- Character evidence can retain a skill, magical aptitude, physical description or public persona in its appropriate biography category. A separate dimension judgment prevents a proposed personality claim from turning competence into temperament, while the original proposal and independent source review remain available.

- Narrated personality checks keep a quoted description of an addressee separate from the speaker's own disposition, including saved judgments. Uncertain dispositions stay outside the central archetype; independent narration and self-reports keep their existing evidence routes.

- Listening packs can target the dedicated cast review without appearing in the general listening mailbox. Moving a registered pack preserves its recordings, choices, comments and completion history.

- Full Cast recognizes bounded audience reactions from printed crowd and vocal cues. Anonymous onlookers receive a local supporting cast role, keeping the person they discuss and nearby narrator prose separate without inventing a shared personal biography.

- Speaker reports can resolve an expected descriptive role within the quotation's source scene using `--local-role`. Repeated unnamed labels stay distinct during verification and shared claims; existing reports retain their original identity matching.

- Local greeters, guards and announcing officials can enter the cast from their printed vocal actions. Exact source witnesses keep the worker's speech separate from named visitors and announced names, without extending the new identity through weak nearby dialogue cues.

- Full Cast links a directly witnessed self-introduction to its printed short name and can recognize a professional title declared by that speaker. Compatible native roster entries keep the chosen actor; conflicting voice choices, distinct participants and successors remain separate.

- Casting recognizes playful dispositions such as jokey, fun-loving and whimsical when offering vocal phrasing choices. Cached actors can reconsider phrasing while retaining their acoustic design and pronunciation, including linked series observations.

- Cast separation can retain a character's accepted design or make one optional acoustic distinction. Shared category labels no longer force every overlapping voice trait to change. Superseded cached contrasts are marked for native refresh while chosen voice references stay pinned.

- Bounded dossier preparations preserve their evidence packet window separately from the model allocation, so later inspection and repair reconstruct the same source packets without changing the attribution profile. Ordinary preparation keeps its existing window.

- Voice repairs reconcile completed biographies, actor designs and scene directions against the accepted claims, reusing matching requests and preserving the original attribution profile.

- Full Cast carries literal speaker descriptions such as “the male reporter” and “a curly-haired blonde lady” into the generated voice request, while leaving unnamed or conflicting presentation unresolved.

- Character dossiers keep a feeling attributed to “you” separate from the speaker's own state, including in saved model judgments. Independent first-person or named narration can still establish that state.

- Character evidence retrieval searches the same characterization questions used by dossier extraction, including narrated contrasts between a public persona and the person beneath it.

- Character dossiers preserve who uses a quoted title when a passive description continues into a reply.

- Character dossiers check the named main participant after temporal introductions, keeping another person's unrelated actions out of the biography.

- Managed text models keep diagnostic and temporary files in their owned runtime workspace, preserving the verified program directory across launches.

- Full Cast compiles source-reported warnings and reassurances into local phrasing directions, checking pace and projection against separate printed cues.

- An interrupted, gasped command keeps both quoted halves with its source-witnessed speaker, while the reporting clause stays with the narrator.

- Full Cast distinguishes explicitly narrated hyperventilation from ordinary breathlessness, asking for a tight, shaky opening and short breaths in the character's existing voice.

- Full Cast writes smaller analysis checkpoints during intake and dossier repairs. Existing checkpoints remain resumable, and each saved decision keeps its original verification digest.

- A resumed natural export keeps measurements and shared-reply speech checks saved by earlier stages, including when the export stops during a later check.

- Natural mastering measures groups of speech regions in one FFmpeg process while keeping each region’s loudness and peak reading independent. Resumed jobs reuse their saved measurements.

- Full Cast follows the named participants through recollections, calls for cover, recorded replies, and survivor exchanges. Established source witnesses keep the speaker consistent throughout each exchange.

- Full Cast uses independently witnessed viewpoint cues to assign direct decisions embedded in narration, while preserving surrounding prose and existing quotation boundaries.

- Full Cast checks the words a character actually speaks before using a self-report as a lasting characterization. A quoted line beside narration no longer gives that narrator observation the authority of a self-report.
- Full Cast requires a source witness linking a retrieved turning point to the character before adding it to their biography.
- Speech verification accepts joined and hyphenated spellings of “re-summon” when the surrounding words agree.
- Full Cast checks claims that a character behaves the same regardless of a condition. An individual scene supports a description of that scene.
- Full Cast keeps conditional dialogue scoped to what the character said. A biography needs its own source witness before presenting the condition as a fact established by the narrator.
- Full Cast uses a credited expedition correspondent’s later reports to identify their tagged remarks in the same broadcast. The surrounding reporting prose stays with the narrator.
- Full Cast excludes bare replies from character biographies when the claim leaves out what a character agreed to, confirmed, or denied. A reply with a concrete subject or a supported manner of speaking can still inform casting.
- Full Cast checks the cited text for audible behavior before using a physical description as evidence of how a character speaks.
- A Full Cast biography checks who observed whom before turning a narrated description into a claim about a character’s perception.
- Full Cast checks who actually gave a description in a reported conversation before adding it to a character’s biography.
- Full Cast keeps a narrated observation local to its scene when the source gives no duration for a longer character phase.
- Full Cast checks the speaker, listener, and viewpoint of dossier claims, including continued speech tied to an adjacent printed reporting clause.

- Full Cast uses exact printed emphasis, a witnessed viewpoint and the ensuing action to assign scouting decisions and skill calls.

- Full Cast carries the speaker through witnessed companion training and check-ins, and uses printed challenges and safety appeals to keep replies with the right people.

- Full Cast follows a printed, named vocal preparation into a matching self-introduction. The reading uses the established role and its confirmed voice.

- Full Cast preserves the speaker in a reported encounter through its replies and departure. Marked battle thoughts follow the named viewpoint when nearby printed action corroborates it.

- Full Cast follows a scene-local arena announcer through the crowd greeting, the opposing corner introductions, and the starting call when the printed staging establishes one speaker.

- Full Cast can confirm a speaker’s scene-local identity from a printed identification panel. Ticket verification follows the exact retired role ID after an evidenced alias, and attached reporting clauses keep continued dialogue with the same speaker.

- Full Cast keeps companions’ voices through witnessed planning, instruction, and replies. Printed actions and repeated addresses identify the speaker during interruptions and changes of listener.

- Full Cast uses credited presenters and known interview partners to assign broadcast remarks. Exact printed thoughts use the character’s voice when nearby source evidence establishes the same viewpoint.

- Full Cast uses printed introductions and named reactions to identify short greetings and celebrations. A lesson’s outline and reported first step link a shortened title to the instructor’s established voice.

- Full Cast follows a named speaker through a witnessed reaction, departure, or interrupted greeting. Changes of person in the surrounding prose keep those assignments from carrying across turns.

- Full Cast follows named companions through planning, care, and reassurance, and follows named opponents through a negotiation. It recognizes pronoun speech tags after “In the end” without creating a spurious character.

- Full Cast uses separately witnessed actions to assign companions’ celebrations, replies, and observations.

- Full Cast follows a named actor through the actions around a reply, departure, or warning. Array result announcements follow the technician established for the same run.

- Full Cast follows the named defender through a call for help and the named companion through objections. After a shared danger, a party leader’s printed actions ground the response.

- Full Cast identifies the maker and recipient in a gift exchange from the printed dialogue. Marked combat reactions follow the named viewpoint and the action immediately around the line.

- Full Cast follows witnessed pursuit and apology dialogue, keeps a named speaker’s outcries with that speaker, and follows explicitly credited presenters through a field report.

- Full Cast follows a marked battle decision when the source identifies the fighter, names the learned skill and shows that skill being used.

- Full Cast follows a trainer and partner through practical feedback, tracks a studio guest’s introduction, and uses independently witnessed actions to assign breakthrough reactions.

- Full Cast uses marked skill text, a named battle action, and the actor’s follow-through to identify battle invocations.

- Full Cast uses visible actions to identify a guest’s congratulations, a listener’s refusal, and a speaker’s brief greetings. Recorded workshop demonstrations use their own participants’ voice cues.

- Full Cast follows named speakers through an invitation, a challenge, a rescue, and a reunion. Printed commentator nicknames also identify their earlier voices in the same broadcast.

- Full Cast keeps directly witnessed reactions with the character in focus. An isolated italic outcry requires the same named character’s soundless response, and a retreat decision stays with the fighter shown receiving help.

- Full Cast follows directly cued reactions through the same witnessed viewpoint. Intervening dialogue from another identified speaker preserves the narrator’s reading.

- Full Cast grounds speakers in witnessed bout preparations and battle exchanges. Companion, scout and vision voices follow separate source cues through the surrounding action.

- Full Cast uses emphasis together with named action to distinguish a character’s decisions from surrounding dialogue and narration.

- Full Cast keeps an auction bidder’s voice across numbered booth reports and uses the surrounding action to ground the companion’s replies and a challenger’s interrupted demonstration.

- Full Cast can read a directly cued character thought when the source establishes who is thinking. Stage action and conflicting viewpoint cues retain narrator ownership.

- Full Cast grounds a field reporter’s lines in her printed credit, separates a daughter’s outcry from her mother’s reply, and follows the named guide and evaluator through their exchanges.

- Full Cast follows the named speakers through a duel and its aftermath. An expedition’s later broadcast credit also restores the reporter’s earlier introduction and profiles.

- Full Cast assigns the quoted auction briefing to the character who brings the funds and delivers the pass. A separately witnessed rescue keeps the injured speaker’s instructions distinct from the companion’s encouragement.

- Full Cast uses named reporting and action to follow two sides of an investment visit and to ground a duelist’s reactions around the ring.

- Full Cast follows source cues through contract replies, healing, and a resumed duel. A witnessed faction warning carries the speaker across a scene break.

- Full Cast follows a named speaker through a lesson, a farewell, or an escort. Adjacent reactions retain their separately witnessed speakers.

- Full Cast uses named actions to attribute a cry, a disagreement, and companion dialogue during a demonstration. It keeps the surrounding action in the narrator’s voice.

- Full Cast can retain a defense captain’s identity across a rescue and use a witnessed warning to ground the character’s following styled skill call.

- Full Cast can attribute short reactions to the listener when a news report and its follow-up independently establish both speakers.

- Full Cast can recover a challenger’s short name from a corroborated recognition. It can also distinguish a companion’s congratulations from the storyteller’s following question.

- Full Cast can use a printed auction catalogue handoff, a stated purchase preference, or a recognized bidder followed by a named bid to resolve the relevant quotes.

- Full Cast uses printed introductions and direct address to resolve reassurance and hesitant replies. The surrounding reactions keep their narration.

- Full Cast can identify a bidder from a reported voice, verify an auction host across a presentation pause, and keep a purchaser’s replies with the speaker established by the surrounding exchange.

- Full Cast can follow corroborated speakers through a greeting, a departure order, or a nickname exchange. It also keeps a character’s replies distinct from an adjacent game prompt.

- Full Cast can keep a marked direct thought adjacent to dialogue in the established character's voice. It can also attribute an unmarked skill call when a printed skill notice, the release, and its immediate effect agree.

- Full Cast can follow a shy greeting through a confirmed self-introduction and resolve speakers in a witnessed assessment, family update, or timed session.

- Full Cast follows trainees and instructors through witnessed lessons. It can carry a locally identified captain through a series of ship orders while preserving intervening narration.

- Full Cast uses nearby printed evidence to resolve a first name or full name across a family exchange. It keeps the confirmed question and continuation with the speaker established by that evidence.

- Full Cast uses named actions and replies to keep speakers consistent through training, an interrupted reunion, a duel, and reactions during a broadcast.

- Full Cast keeps a witnessed identity across a continued confrontation. It uses a broadcast handoff or companion action to resolve who speaks in the following exchange.

- Full Cast follows the named speakers through quiet visits, paired questions, and warnings that continue after an arrival.

- Full Cast retains the witnessed speaker after a renewed sparring challenge, a named report, or a group leader’s order.

- Full Cast follows explicitly witnessed sparring participants, recorded speakers, and correspondents. It preserves narration inside a split speech passage and carries a scout's proven short name through the same exchange.

- Full Cast keeps witnessed briefings and negotiations with their source-supported speakers. It preserves narration between turns and distinguishes a duelist from a separately named figure or a responding chorus.

- Shared Full Cast claims can replay source rules and reserve only the reports that still reproduce in that mode.

- Game Interface retakes can separate a printed grade from the name when two speech checks hear the complete name and miss the same grade.

- Official CUDA startup allows up to thirty minutes for a cold model load. Storage timeouts during environment checks remain distinct from changed assets.
- Speech review can match verifier spacing inside a printed decimal when the complete reading agrees and the decimal precision is preserved.
- Speech review can verify stand-alone printed web addresses when a reader varies the spacing but preserves the exact address.
- Full Cast can identify a reported shout when a character is warned by name and the text shows that same character acknowledging the warning.

- Full Cast uses printed speech tags to separate a reported update from the listener’s reaction when inconsistent quotation marks join the exchange. Intervening prose keeps the narrator.

- Full Cast can keep a speaker identified by a direct action within the same paragraph when a model abstains without citing evidence. Existing reviews and ambiguous roles keep their previous treatment.

- Full Cast follows questions and answers during a lesson when the text independently identifies the instructor and pupil. A printed follow-up and grading response can recover a mismatched closing quote.

- Full Cast follows written introductions and explicit changes of addressee through a group conversation. Pronouns and the surrounding actions must agree before it assigns the connected replies.

- Full Cast can retain the voice of an identified actor through an attached pronoun speech tag and immediate continuation. It checks for conflicting tags and changes in perspective.

- Full Cast can recover a malformed quotation before a narrated interruption when the source identifies both the continuing speaker and the person who answers. Named speakers can also retain corroborated continuations through brief reactions.

- Full Cast can attribute additional unquoted skill invocations when a printed skill notice and nearby action establish who used the skill. The action and any Game Interface notice retain their own readings.

- Speech review matches “on-ramp” and “onramp” when the surrounding words support the same printed occurrence.

- Full Cast can attribute cries and interrupted speech to an injured character when the surrounding action establishes who was hurt and who heard or approached them.

- Full Cast can keep speech with a named actor when their physical or vocal action and the surrounding source support the continuation.
- Full Cast repairs certain mixed quotation marks around written signs and witnessed dialogue. It can recover a missing quotation opener when a named auctioneer repeats the bid.
- A source-verified creature voice now carries its narrated form and durable voice description into the casting dossier and Breeze direction.
- Full Cast can identify unquoted capitalized dialogue from a named creature’s vocal action and spoken wording. Status announcements retain their existing reading.
- Full Cast recovers mismatched quotation cutoffs with printed evidence of an interrupted speaker. Named broadcasts and supported pronoun reports can retain their speaker across a restart.
- Full Cast recovers a mismatched closing quote when a named speaker restarts the same words. It can also attribute a question introduced by a named speaker and a dash-delimited aside.
- A short reply can keep its source-identified speaker when a matching named gesture and the spoken words agree.
- Full Cast can match a character’s spoken introduction to their printed profile when a nearby action confirms the speaker. The profile and unquoted descriptions keep their own reading.
- Full Cast can keep a speaker across an attached breath or reaction when the source names the speaker and supports the continuation. The reaction and dialogue tag stay with the narrator.
- Full Cast can attribute unquoted thoughts when an explicit thought introduction and nearby evidence establish the same character, leaving the introducing prose with the narrator.
- Full Cast can identify a recorded instructor from an author credit and two independently supported self-identifications. The instructor’s voice can resume after a corroborated pause or playback skip. An explicit end to the recording scopes the lesson voice to the recording.
- Full Cast resolves an explicit pronoun thought tag when nearby narration establishes a single named speaker. It can also assign a styled skill invocation from the same character’s printed status panel and immediate action.
- Full Cast recognizes named confirmations, spoken receiver reports, and vocal preparation as attribution cues for adjacent speech. Spoken replies and reporting narration keep their separate readings.
- Full Cast can close a mismatched quote after a printed vocal cutoff when a direct reply identifies the named addressee. Intervening narration keeps its own reading.
- Game Interface suggestions recognize looked-up rankings, validated quest counters and rewards, combat stat changes, and structured inspections and item cards. Nearby evidence that a character is reading a physical document keeps those readings with their existing voice.
- Full Cast can use a character’s voice for an unquoted question followed by their printed thought tag or for a styled skill invocation supported by a prior ability notice and a clear action. The reporting words stay with the narrator.
- Full Cast can recover a reversed closing quote before a narrated silence when the following turns independently identify distinct speakers.
- An immediate question or paired reaction can use a character’s voice when the source explicitly introduces their thoughts. Short italicized reactions without a direct thought or speech cue keep the narrator.
- Full Cast can use a locally named character for an italicized direct reaction. Nearby letters, signs, and recordings keep their existing source ownership.
- EPUB display suggestions can use already assigned Game Interface paragraphs to verify adjacent fields. Older manual cast recipes can add those ranges with the saved Game Interface voice.
- A printed mini-map readout can use the Game Interface voice for the map label while retaining the surrounding narration.
- EPUB display suggestions recognize complete game rankings and status panels with numeric fields, including rows without paragraph styling. Lists identified as paper or written reports retain their existing voice.
- Full Cast recognizes directly reported thoughts and repeated self-speech when the printed text establishes the speaker. Indirect reports and uncertain pronouns retain their existing reading.
- Displayed speech treatment edits can reuse the verified dry take for the same synthesis request, including during a resume with synthesis disabled.
- Full Cast can verify a reply introduced by a named action when the same other speaker is explicitly identified in the turns on each side.
- Full Cast can use a named action at the start of a paragraph to ground a following pronoun speech tag when the local source identifies a single speaker.
- EPUB Game Interface suggestions include formatted class descriptions and choice rows when the surrounding catalogue supports their role. Existing quotation assignments and unrelated prose are preserved.
- Printed class choices can also carry their grouped weapon forms and upgrade descriptions into the Game Interface.
- Game Interface display suggestions include formatted name, skill, and prerequisite fields when adjacent rows establish the display.
- A speaker identified from surrounding context keeps their voice when the source has no separate reporting words to narrate.
- Speech review recognizes a printed clause-ending “too” that a verifier writes as “two,” and matches the joined and hyphenated spellings of “footlong.” A short “dunno” reading can match “don’t know” at the same source occurrence. A second reader verifies the surrounding words before that reading clears review.
- Displayed speech roles can use an explicit electronic treatment. Previews and speech checks use the treated recordings, and publication records the treatment and recording hashes.
- Full Cast can recover a spoken turn after a malformed quotation boundary when the printed speaker evidence identifies the new turn. The original reading words are preserved.
- Speech review can match a number in an italicized title to the same printed Roman numeral. The check uses the exact source occurrence and a separate reading of the same recording. Changed numbers and words remain reviewable.

- Speech review accepts “Mm” as a spelling of an isolated printed “Hmm.” Acknowledgments, other interjections, and millimeter measurements keep their own checks.
- Comparison-only speech review can reuse every eligible pair of saved word-timed readings, including longer recordings that lack an ordinary timed readback. New recognition still uses the bounded batch.
- Speech review matches the spellings “big-wig” and “bigwig” when both occur at the same place in the reading.
- Speech review recognizes “has come to help” at a printed contraction such as “she’s come to help.” It still verifies the rest of the line.
- Speech review can clear a split spelling of a chapter-attested compound when three readings recover the complete passage and the recording has no sustained quiet break between the two parts.
- Speech review recognizes an expanded copula when a repeated terminal predicate has an explicit copula in the preceding sentence.
- Speech review recognizes shortened spellings of a clearly marked opening hesitation while preserving its neighboring words and any recorded delivery finding.
- Speech review recognizes the usual spoken letter D at a printed grade and the joined “de-ranked” transcription at a printed “D-ranked” occurrence.
- An optional third local speech checker can help verify recordings when coarse timestamps extend past the clip. Both word-timed readers must recover the complete source wording on the same audio.
- Speech review recognizes the attested spellings “treeline,” “tree line” and “tree-line” at the same place in a recording.
- Speech review can verify multiple divided spellings in the same passage when EPUB chapter titles and the exact printed occurrences support each word.
- Speech review recognizes contracted “is” before a comparison such as “the size of.” It still checks what was measured and preserves possessive forms.
- A concurrent listening review can link a saved take without interrupting book assembly. Hamr repeats the recording and receipt check when their file metadata changes during verification.
- If two speech checkers miss the rarity in a printed Game Interface ability heading, Hamr can retry the same voice with a pause between the status and rarity. The replacement needs a complete reading from both checkers.
- Speech review recognizes “y’know,” “kinda,” and supported uses of “gonna” when they preserve the same reading. The rest of the sentence still needs to match.
- Narration reads a compact source percentage range as two values joined by “to.” Speech review verifies both endpoints and the percent unit when the recognizer writes the range with a dash.
- Speech review recognizes a supported past-perfect contraction when the following participle requires “had.” It still checks the auxiliary and the rest of the sentence.
- Speech verification keeps the printed site of a known name spelling when a reader expands an adjacent “would’ve” or another supported “have” contraction.
- Speech verification recognizes “I dunno” as a reduced form of “I don't know” and still checks whether the negation was spoken.
- Speech verification uses local measurement context for singular “volt.” It keeps mismatches in named abilities visible as word disagreements.
- Full Cast can give distinct voices to speakers tagged “one” and “another” in an adjacent exchange. An immediately resumed line in the first paragraph keeps the first speaker's voice.
- Hamr keeps the first reading of a printed EPUB count. If two independent speech checks miss a value at the same position in an italic sequence, a bounded retake spells out the count. Hamr checks the full replacement with both readers before publication.
- The series dossier exposes supported fantasy forms with exact source citations. Cast files can carry a confirmed form into an earlier volume, and new Full Cast plans name that form in the Breeze actor direction.
- An experimental setup option can activate a staged Breeze CUDA runtime on Linux RTX 5090 after verifying its speech output.
- A voice-only dossier refresh preserves verified voices when a different actor changes seed allocation for a shared casting direction.
- Render progress reuses the planned take keys between checkpoints for the same saved job. A committed change refreshes the counts.
- Live synthesis progress uses a small checkpoint. A resumed render still verifies and reattaches committed recordings by their take keys.
- Render progress shows when Hamr is checking the timing of a continued dialogue turn or directed quotation.
- The staged CUDA adapter can stay loaded during CPU dialogue timing checks when the resident pipeline has enough system RAM.
- Full Cast can propose exact EPUB game-interface passages from the edition's formatting and wording, then export the suggestion with an explicitly chosen voice. Quoted skill titles can stay within a printed item description. Standalone written impacts such as “BOOM!” stay in the reading when they share the interface style.
- EPUB chapter labels and their matching contents links read a source-confirmed Roman suffix as a spoken part number.
- Hamr announces the number at EPUB navigation targets with a printed decimal chapter heading. The source title and chapter destination retain their printed text.
- Full Cast reads verified Game Interface progress counters with “out of” so the completed count and the total stay distinct.
- Full Cast announces Roman numerals in verified Game Interface affliction notices as ranks, as in “Healing Touch, rank two.”
- Speech verification recognizes alternate spacing and spelling for “good night” and harbor master titles at the printed phrase.
- Speech verification can reconcile a split chapter-attested word in prose when the same recording has a second complete reading and the surrounding source words distinguish the printed phrases.
- Speech verification checks joined words in a printed EPUB chapter title against a second exact reading of the same recording. The check also covers titles that share a recording with the following prose.
- Speech verification recognizes the written-out homophone “one” at a printed “won” with matching neighboring words. The original transcript stays in the report.
- Speech verification recognizes the same numbered title when a printed rarity label is followed by another capitalized entry in the passage. It also recognizes the two-word spelling of “secondhand” at the same source site.
- Automatic speech recovery checks source omissions and changes to quantities, units and negation before ordinary word substitutions when the retake budget is limited. The two readers must agree on the same source disagreement.
- Full Cast can attribute a brief greeting reply when the same character is established as the person being greeted and is directly addressed again after a newcomer appears.

- If both speech checkers recover a casting reference except for its final word, Full Cast can keep the two complete opening sentences. It uses a quiet cut, checks the excerpt with both readers, and records its relationship to the original take.
- Full Cast refreshes stale automatic voice designs when a character has only the narrator reference. Chapter synthesis waits for the refreshed cast. The refresh keeps the saved speaker assignments and reading layout and retains its checkpoint when the local model needs setup.
- Full Cast can save a fresh book and scan its cast tickets when printed evidence resolves a passage outside the saved model review. A verified correction in a saved model review records both speaker identities in its ticket.

- In development, `hamr series` keeps ordered source editions, links roles after editorial review, and shows the per-volume biographies and citations together. Append a volume and use `series link --extends` to add an appearance while preserving the earlier dossier. Export a cast recipe to reuse a linked actor's exact reference while naming the role as it appears in the destination book.
- A linked dossier can reopen an exact, source-verified cast record from an earlier development branch through its saved digest.
- Automatic Full Cast leaves accent open when the source and casting brief give no pronunciation direction.
- The local cast review shows character biographies, casting instructions, saved voice references, and rendered examples together. The character-only view saves feedback against the selected cast revision.
- Full Cast can recover a straight opening quote with a malformed curly closing mark. A reversed mark on an interrupted line can use an adjacent speech report or an independently delimited quotation in the next paragraph. Paragraph narration and later speakers keep their own ranges.
- When a malformed cutoff is followed by a printed reaction and the speech resumes, the reaction keeps its narration range.
- Mixed quotation marks can separate an inline vocal report from resumed speech. A reaction about getting carried away separates the two quotes when the resumed speech has a closing delimiter.
- A printed speaker tag can anchor a multi-paragraph quotation whose final mark uses a different glyph. Named reporting clauses also separate adjacent narration from mixed quotation marks.
- Full Cast recognizes a named speaker who pipes up before a quotation or whose printed tag says they laughed or gushed.
- A self-introduction immediately after a reported reassurance can identify the speaker of both lines.
- A printed warning can direct the same speaker's next attributed precaution when it addresses the named hazard in the same scene.
- Full Cast can recover printed pronunciation when a screen caption identifies the speaker or a named speech tag splits the quotation. Source-only casting uses unambiguous printed pronunciation and honors supported edition instructions.
- A narrated fantasy form can guide the voice of a character whose immediately following speech is fully owned by a verified cast correction.
- A direct description of the voice at that introduction can supply the actor's register and vocal texture.
- Setup reports catalog-only speech profiles before checking the prerequisites for an installation.
- Character dossiers retain fatal events and bare incoming blows as source observations. A character's response to an attack can inform their portrayal when the text describes it.
- Full Cast counts a source-confirmed replay as one occasion for the person in the remembered scene. The viewer's later actions and both printed passages keep their own source locations.
- A dossier flags a repeated-action claim for review when its only witnesses show the same original performance and its replay. The source observations remain available.
- A dossier checks that exact witnesses link a claimed place of origin to the character. Printed accents remain separate evidence for the voice.
- A motive found through semantic retrieval needs a source witness tied to that character before it can shape the biography.
- Character dossiers check both narrative anchors before treating a reflection as a lasting trait. A named character experiencing a thought can establish where the focus changes.
- Biography synthesis uses verified dialogue examples for the character.
- A single spoken scene can show how an actor sounds in that moment. Full Cast uses lasting traits such as an explicitly described usual register or accent to inform the permanent voice.
- Full Cast offers character-specific phrasing when an accepted portrayal or edition brief supports it. Cross-volume casting can also draw on a selected, verified portrayal from another book.
- Full Cast can assign a short name reply when another speaker immediately confirms the same name. It can also use a named reaction in the next paragraph to identify an answer to the preceding question.
- A named listener's request for clarification can identify the answer when the original speaker restates the same question with more detail.
- Full Cast can keep a proven actor through an attached laugh or a narrated self-correction. A named introduction can establish the speaker of a following pronoun-tagged gasp and reply.
- A named speech tag at the end of a paragraph can corroborate a mixed closing quotation mark when the tag includes an adverb. A quoted phrase within a named speaker's indirect report stays with the narrator.
- Full Cast can identify the reply after a named actor laughs when the two characters explicitly address each other in consecutive turns.
- Full Cast can use a tagged call and repeated address to identify the caller's reply. Named reports can also identify the speakers of a recalled exchange.
- A named returning caller and a repeated report can establish both speakers across a request for clarification.
- Full Cast keeps the two parts of a source-verified dialogue turn together across an intervening speech tag. A mixed closing mark before such a tag no longer lets the quotation absorb later paragraphs. This also covers tags that name a listener and a following quote with a different opening mark.
- A saved speaker decision can identify either half of a turn around a shared printed speech tag. The tag is still read by the narrator.
- Full Cast can register a newly introduced speaker when the paragraph keeps that person as its subject and an attached speech tag confirms the turn.
- After a rules upgrade, Full Cast sends newly eligible dialogue through local speaker review and reuses the saved decisions that still match the source.
- Long renders checkpoint their committed takes and reuse verified take receipts. Fluid speech checks reuse verified hashes for unchanged model files.
- A cast register retry can use two matching readings that differ from the printed line only by spacing inside one name.
- Speech review can clear isolated interior word disagreements when each unprompted observer recovers the printed word and its adjacent context at every site disputed by the other. The report keeps both observations bound to the same saved take.
- Speech comparison recognizes matching spoken forms of numbered parts, ranks, place names and English spelling variants. It preserves changed numeric values and distinct cast names.
- Speech comparison matches written plural numbers such as “early 20s” or “Level 30s and 40s” to their spoken forms when the values and surrounding words agree. It preserves separate checks for durations and changed values.
- The narration planner keeps supported decorative text faces at the end of a sentence in the source companion and omits them from synthesis. Literal source spans and explicit emoji reading settings still apply.
- Speech review compares supported Roman level and rank notation by its exact value and location. An independent readback must recover the complete passage before this equivalence clears its last review flag.
- Full Cast can retake a short actor reply when two speech checkers corroborate the same missing opening word. Both checkers must recover the complete replacement reading.
- The automatic retake pass checks source-loss candidates first and stops ordinary second-observer batches when enough eligible readings fill the remaining budget. The publication check still evaluates the entire reading.
- Automatic speech retakes retain the exact previous recording and both observer identities, including when the readers agree on a changed number or negation.

## hamr 0.4.9.dev162

- Full Cast can use an explicitly recalled meeting to connect an anonymous arrival and a returning character. The identity can carry across chapters when the source witnesses agree.
- Local reporting clauses, consecutive questions and replies, and explicitly repeated words can establish speech during the witnessed exchange. The narrator and visitor keep their own lines, and a new participant stops the local inference.
- The cast dossier keeps an aside spoken by the narrator available as prose. It records an actor’s action when the source supplies an actor and a turn for it.

## hamr 0.4.9.dev161

- Full Cast keeps an actor’s thought together when the next line has a report such as “she repeated her words.” The pronoun is the subject of that report. The preceding speech keeps its own speaker evidence.
- When the speech check disputes the ending of a repeated line read by the narrator, Hamr can try a sentence break in the Breeze request. Both speech checkers must recover the planned words. The companion keeps the original punctuation.

## hamr 0.4.9.dev160

- Full Cast can retry a continuing actor sentence with a pause at the printed comma before a source-verified narrator tag when the first take has no checked cut. It verifies the complete take and both sides of the insertion and keeps the printed punctuation in the companion.
- Speech timing recognizes the exact abbreviated or spoken title before the same name, such as “Mr Markham” and “Mister Markham.” Treating those spellings alike leaves the physical cut and word checks in force.

## hamr 0.4.9.dev159

- If the continuous take fails at a printed place initial such as “at L—” just before a verified narrator aside, Hamr can retry it with the letter spelled out and a pause. The speech checks recognize exact spellings of the spoken letter at that source position. The companion keeps the original spelling and punctuation.

## hamr 0.4.9.dev158

- Full Cast can give a continuing actor sentence one performance around a short narrator aside in parentheses. It checks both pieces of the take before restoring the aside at its printed position. A reply can recover its named speaker from an immediately addressed remark or a witnessed recognition in the same exchange.
- The narrator's aside is sent to Breeze as plain prose, with its printed punctuation still in the companion. The cut checker accepts an exact numeral spelling such as “5 days” for “five days” at the same word positions.
- Speech verification accepts British and American spellings of “recognised” and the other forms of the verb. Rechecking cached speech retains the original text, recording and verifier transcript.

## hamr 0.4.9.dev157

- Full Cast follows the subject of a speech report through an attached action or gesture. In “Grimsby repulsed him … and then turning to me, continued,” Grimsby speaks the quotation and the narrator reads the action. Hamr also recognizes these clauses across verified line wraps in native PDFs.
- Speech verification recognizes “to-night” and “tonight” as spellings of the same word at the same point in a passage. A saved take can be rechecked without synthesis.

## hamr 0.4.9.dev156

- Full Cast can ask for a pause at both a reporting tag and a spoken interruption within one actor’s thought. When all readers recover the complete performance, a physically quiet cut inside their shared timing and two exact independent reads of every slice can resolve a short-fragment disagreement. A silent region claimed as a whole word rejects the take.

## hamr 0.4.9.dev155

- Full Cast can retry a joint performance with a pause cue at the actual speaker interruption when it also contains a narrator tag and the speech check cannot locate the problem. The cue only affects the synthesis request. Hamr verifies every slice before inserting the other performances in their printed order.

## hamr 0.4.9.dev154

- Full Cast can return a dashed pickup to its original speaker when a separately attributed reply supplies the missing noun. The actor who answers still speaks their own words. Hamr keeps that contribution in the book's original order and avoids generating an incomplete sentence as a single-actor request.

## hamr 0.4.9.dev153

- Full Cast can follow a named reporting tag when the title and surname wrap onto two lines within one paragraph. It keeps the exact printed ranges and does not treat separate paragraphs as one name.

## hamr 0.4.9.dev152

- Full Cast can synthesize one speaker’s thought across both a narrator’s reporting tag and an interruption from another character. It independently checks the words on both sides of each cut and restores every voice in printed order. If the whole take has no verified cut, an already supported shorter continuation can still be used.

## hamr 0.4.9.dev151

- Full Cast recovers dialogue hidden by unclosed straight apostrophes in expressions such as ’tis and ’em. It keeps existing closed quotes and their printed ranges.
- When the same surname belongs to several characters, two explicit reports of a uniquely titled speaker in the scene can identify a bare surname between them.

## hamr 0.4.9.dev150

- Full Cast can preserve an actor’s thought around a reporting tag that contains a relative clause. The full tag stays with the narrator, and a polite lead-in such as “If you please, miss” can carry through to the first complete sentence of the resumed speech.
- In a tag such as “said Charley, who asked Ada,” Charley voices the new question as a separate turn. Ada remains the listener.
- A sustained, near-silent gap can serve as a cut in an ordinary actor take. Hamr checks each extracted part with all three readers before restoring the narrator’s words.

## hamr 0.4.9.dev149

- Full Cast can retain an uninterrupted performance when an early word timestamp hides a nearby quiet cut. Hamr verifies each restored slice with all three speech checkers and keeps the original words, recording and speaker order.
- Quoted possibilities in a “whether” report remain part of the narration and stay out of confirmed dialogue evidence for character dossiers.

## hamr 0.4.9.dev148

- Full Cast can keep a narrator's sentence together across a separately voiced quotation. Hamr verifies both slices before restoring the actor's line in source order, with the original speaker and delivery. A verified native PDF line wrap can carry an introductory report such as “The Colonel said quietly” into the quotation that follows.

## hamr 0.4.9.dev147

- Natural mastering uses one gain for the verified slices of a continuing Full Cast performance. The actor keeps the emphasis and volume changes from the original reading across reporting tags and spoken interruptions.

## hamr 0.4.9.dev146

- Linux CPU Q6 uses the checked narration runtime for Full Cast and timed whispers. Setup suggests Q6 when its estimated memory range fits and the larger Q8 range is tight.

## hamr 0.4.9.dev145

- Speech review recognizes the shared pronunciation of “Syme” and “Sime” while retaining the printed name. A different cast member keeps the dispute open, including when the text gives one member a title or uses a possessive.

## hamr 0.4.9.dev144

- When both halves of one actor’s thought have the same authored delivery, Hamr can carry that direction through a single performance across a narrator tag. Both parts still need independently checked words. A sustained quiet span can provide a cut when all readers agree on the gap and the waveform is near zero at the seam. Separate takes remain available for a change of direction or an unclear boundary.
- Unattended resume saves newly linked actor passages before looking for reusable takes. A narrator’s existing clip is kept while the affected actor passages are rendered and checked again.
- Hamr reuses the encoded audiobook for metadata edits only when the same checked recordings still apply. A changed performance is assembled from its current recordings, even when the text is identical.

## hamr 0.4.9.dev143

- Full Cast can record a short direct address such as “My dear Rick” together with the actor’s following speech across a narrator tag. Hamr restores the narrator between checked slices. If either slice fails verification, it uses separate takes. The actor’s following passage keeps its existing sentence boundaries.
- A rules upgrade preserves a prior scoped retake when it would otherwise create a joint performance for only one side of a turn. Targeted repairs of an existing joint performance retain the other checked slices.
- Scanned dialogue can use the full quoted paragraph to distinguish a first-person “I” from a vertical bar. Hamr checks the candidate's shape on the printed line before restoring it.

## hamr 0.4.9.dev142

- Full Cast preserves the named speaker on both sides of a reporting clause with an attached action or speaking direction. In “said Richard in a whisper,” the narrator reads the printed tag and Richard whispers both parts of his speech. The rule also handles a verified native PDF line wrap through the tag.

## hamr 0.4.9.dev141

- Full Cast recognizes complete reporting tags such as “replied the smooth Mr. Davies” and can link earlier descriptions to the same actor when the scene identifies them. Qualifiers such as “the younger Mr. Bell” still distinguish characters.
- A verified PDF line wrap inside a reporting tag keeps the surrounding speech with its actor. Breeze can perform both halves of the thought together, with the narrator’s complete tag restored between the checked audio slices.
- Speech checking recognizes the shared pronunciation of “Davies” and “Davis” while keeping the author’s spelling and retaining disputes between distinct cast roles.

## hamr 0.4.9.dev140

- Full Cast uses the same short handoff for a printed double hyphen, en dash or em dash that cuts off dialogue. Hamr adjusts its added pause while preserving the source, the speakers and any authored wait. Updating a saved book can reuse its original audio and speech checks.

## hamr 0.4.9.dev139

- Full Cast can keep a thought together when the author explicitly names the person who interrupts and the surrounding dialogue confirms who resumes. Breeze performs the continuing thought as one take. If the original dash yields no verified cut, Hamr can try a pause cue with the same words, then restore the interruption and reporting tag in their original positions.

## hamr 0.4.9.dev138

- Full Cast recognizes complete reporting clauses such as “screamed the Gryphon.” The named character reads the quotation and the narrator reads the printed report. Hamr evaluates a reply in a preceding paragraph on its own evidence.
- The offline checker can match “Griffon” and “Gryphon” at the same spoken word. It keeps the original spelling and retains a dispute when the book identifies them as separate roles.
- Speech checking recognizes “jelly-fish” and “jellyfish” at the same spoken occurrence.

## hamr 0.4.9.dev137

- Full Cast can retake a verified standalone actor quote with its exterior quote marks removed from the speech request when offline checkers disagree about a trailing word. The source keeps the printed quote, and a second checker must confirm the replacement before publication.

## hamr 0.4.9.dev136

- Full Cast recognizes a continuing sentence with independently attributed replies printed in parentheses. The narrator keeps the reporting words, and a speaker’s false start and correction keep their own takes. Hamr can generate the interrupted actor’s thought as one request and use it when every cut passes the existing timing and speech checks.

## hamr 0.4.9.dev135

- Full Cast can recover the boundary when a nested quote ends with a repeated opening mark next to the enclosing closing mark. This keeps later dialogue available for speaker attribution while preserving the printed punctuation and source offsets.

## hamr 0.4.9.dev134

- Full Cast can continue a thought across a narrator’s reporting clause in single quotes and guillemets. When a quote also contains a neighboring sentence, Hamr keeps that sentence in its own take and maps every word back to the printed edition.

## hamr 0.4.9.dev133

- Full Cast can recover a quiet cut when a speech checker’s early token timestamp marks only part of a real pause. Hamr corroborates the word timing, stays inside the same quiet interval, and checks the words in every original slice.

## hamr 0.4.9.dev132

- Full Cast uses the source quotation parser for interrupted thoughts across actors. An edition can use double quotes, single quotes or guillemets and keep the same continuation. Apostrophes inside the actor’s words stay in the synthesis request.

## hamr 0.4.9.dev131

- Native PDF intake carries visible italic runs into the existing emphasis rules. A supported marked pronoun can guide solo narration or its exact Full Cast actor while preserving every source word and its block identifier.

## hamr 0.4.9.dev130

- Full Cast can let one actor finish a thought across another speaker’s interjection when the printed dashes and source ownership establish the continuation. Hamr verifies the cut and keeps the other speaker and narrator in their original positions.
- Full Cast keeps supported italics-based emphasis with the actor’s exact words after separating a quote from its narrator tag. A reporting instruction such as whispering can coexist with the marked stress.

## hamr 0.4.9.dev129

- Full Cast can keep a continuing thought together through a verified near-silent gap. Hamr checks the gap against the surrounding audio and verifies every original word on each side before restoring the narrator.

## hamr 0.4.9.dev128

- Full Cast can recover a verified actor take when the first cut produces an ambiguous fragment transcript. Hamr checks other positions in the same quiet interval, keeps every sample, and rechecks all affected fragments before assembling the book.

## hamr 0.4.9.dev127

- Full Cast can keep a first-person sentence together when a reporting tag interrupts an opening such as “Before you go”. Hamr restores the narrator at the checked cut and keeps subsequent sentences in their original order under the same actor.

## hamr 0.4.9.dev126

- New jobs keep ebook layout marks next to em dashes and ellipses in the source and companion. Hamr leaves those marks out of the speech request so they do not interfere with delivery. Guided quotations still target the same words, and saved jobs keep their original synthesis requests.

## hamr 0.4.9.dev125

- Full Cast can recognize the same speaker on either side of a dash-delimited narrator aside, using an explicit speech cue or evidence from the surrounding exchange. Breeze can read the complete thought together while Hamr checks where the original aside can be inserted.

## hamr 0.4.9.dev124

- Full Cast can record a continuing thought together when the individual quotes themselves wrap across adjacent PDF lines. Hamr preserves the original speaker and every source range.

## hamr 0.4.9.dev123

- Full Cast can carry a character’s continuing sentence across a narrator’s parenthetical comment or an attached gesture. The narrator reads the aside at its printed position, and Hamr checks the actor’s audio before using the cut.

## hamr 0.4.9.dev122

- Full Cast follows a continuing thought across verified line wraps in a PDF. Both reporting tags keep their original words and narrator voice.

## hamr 0.4.9.dev121

- Full Cast can carry a named speaker through repeated pronoun tags in one sentence. Breeze can read the full thought together, and Hamr restores each narrator tag only when both the words and all cut boundaries check out.

## hamr 0.4.9.dev120

- If an uninterrupted dialogue take passes the word check but offers no verified cut, Full Cast can try one new joint take before using the separate recordings.

## hamr 0.4.9.dev119

- Full Cast can render both sides of an interrupted dialogue sentence together. It restores the original narrator tag at a checked quiet boundary and keeps separate takes available when the audio check cannot verify a clean cut.

## hamr 0.4.9.dev118

- Full Cast revisits a clear narrator description of training or lasting interests when the first dossier pass leaves it out. The follow-up keeps durable background distinct from a character’s recollection or an action in one scene, and reuses previously checked passages.

## hamr 0.4.9.dev117

- Full Cast keeps clear descriptions of a character’s education and interests in the material used to write their biography. It prioritizes evidence attached to the named character within the existing model budget.

## hamr 0.4.9.dev116

- Full Cast keeps the same character when a reporting tag adds a phrase such as “with enthusiasm” or “in a soft voice.” The narrator still reads the complete tag, and saved voice choices remain in effect.

## hamr 0.4.9.dev115

- Full Cast recognizes attached reporting clauses such as “the coachman rejoined” and “retorted Richard.” The character reads the dialogue, and the narrator reads the tag. On a saved book, a reading-rule upgrade can correct these speaker assignments and reuse unaffected takes.

## hamr 0.4.9.dev114

- Full Cast can keep the same character across tags such as “said the footman” and “said the footman sneeringly.” The narrator reads the entire tag. In a clause like “to his master he merely said,” Hamr can use the nearby scene to identify who spoke.

## hamr 0.4.9.dev113

- When a repair gives an automatic character a new voice recipe, Hamr tries that recipe even if the old one fell back to the narrator. Approved and explicitly chosen voices stay pinned. Unchanged speech can reuse its saved takes.

## hamr 0.4.9.dev112

- Full Cast reserves the narrator’s recording and any explicitly chosen voices when designing automatic actors. When a new or recovered take repeats an occupied recording, Hamr tries the next reference candidate while keeping the chosen voice.

## hamr 0.4.9.dev111

- Hamr gives a printed “(Signed)” its own spoken phrase when the edition marks the sender or signature. The companion preserves the original wording and punctuation. In Full Cast, a character already identified as reading the letter aloud keeps the sign-off.

## hamr 0.4.9.dev110

- Speech review raises a missing opening phrase beside other possible omissions. When both installed speech checkers agree on the missing phrase and recover the rest of the passage, Hamr can retry the same reading and voice. Both checkers must confirm the replacement before it can publish automatically.

## hamr 0.4.9.dev109

- On the qualified 4B CPU route, Full Cast now reuses shared source context between different questions about the same character. Each question keeps its source order and saved checkpoint. A resumed job starts its first pending review with a fresh prompt.

## hamr 0.4.9.dev108

- Speech review now recognizes common compound spelling variants at the same source position, including “motorcar” and “motor car.” Recheck a held book to apply the comparison to its saved recordings. The original script, audio, verifier transcript and listening findings stay available.

## hamr 0.4.9.dev107

- When local voice analysis exhausts its context or returns an unusable design, Full Cast uses the available source-based voice. The character keeps their lines, and the dossier records why the alternate design was used.

## hamr 0.4.9.dev106

- Full Cast keeps one voice and dossier when the narration and dialogue establish that a full titled name, its shorter titled form, and its surname refer to the same person. The book retains the printed name at each occurrence. Distinct family members and separately pinned actors keep their own voices.

## hamr 0.4.9.dev105

- Full Cast can follow the person who turns to someone and asks a question, including a short reading and action with a clear continuing subject. The question and named answer keep separate voices, and character dossiers use the corrected speaker evidence.

## hamr 0.4.9.dev104

- Speech review highlights possible names mentioned in Full Cast books, including characters who have no lines. Open the existing review to see the printed names alongside the saved recording and verifier transcript. The same spoken-word checks still apply.

## hamr 0.4.9.dev103

- Full Cast can follow a named speaker through an impersonal reaction and two matching “he added” or “she added” reports. The character keeps the continued dialogue, and the narrator reads the reaction and reporting words.

## hamr 0.4.9.dev102

- Speech review can reconcile “Horsley” with the source's “hoarsely” in an otherwise matching spoken reporting phrase. Hamr keeps the printed text, original recording, and raw verifier transcript.

## hamr 0.4.9.dev101

- Hamr can retake an intact but extended passage when two speech checkers hear an extra final word at the same source position, even if they transcribe that word differently. The retake keeps the speaker and delivery, retains the original recording, and requires both checkers to recover the intended ending before automatic publication.

## hamr 0.4.9.dev100

- Speech review groups reports of extra words after a complete passage under possible extra speech and shows the words to listen for. The original recordings, transcripts and review decisions remain available.

## hamr 0.4.9.dev99

- Speech review reconciles joined, hyphenated, and spaced spellings of supported compounds at the same spoken phrase. A transcript that writes “any one” for “anyone” no longer introduces a count error. Changed values and missing words still go to review.

## hamr 0.4.9.dev98

- Full Cast can follow a named speaker’s account through a narrated aside about a listener and an explicit resumption such as “he went on.” The narrator reads the aside and the reporting words. The supported speech becomes evidence for the speaker’s dossier.
- When two speech checkers locate the same missing words in a passage whose performance direction leaves its spoken script intact, Hamr can retake it with the same actor and direction.

## hamr 0.4.9.dev97

- Hamr keeps an intentionally unspecified year in a printed date. For example, it reads “August 190‒” in a dated passage as “August nineteen-oh-something” and preserves the original date in the companion.

## hamr 0.4.9.dev96

- Speech checking can automatically replace a take when two independent checkers hear the same extra words after the complete planned passage. Hamr retains the original recording and the exact observations, and checks the new take before export.

## hamr 0.4.9.dev95

- Full Cast keeps both pieces of an interrupted reply in the same voice when a named speaker's reporting phrase contains an attached action. The narrator reads the reporting words and the action. A separate named speaker or a break in PDF reading order keeps its own boundary.

## hamr 0.4.9.dev94

- Full Cast can resolve a shared family name when the speaker identifies themselves and a named relative immediately recognizes them. An interrupted quote keeps one voice, and the printed reporting words stay with the narrator. The same check follows verified line breaks in native PDFs.

## hamr 0.4.9.dev93

- The qualified Bonsai 2 4B Linux CPU recipe now reuses shared source context when checking several dossier topics for the same character. Extractions and reviews save independently, so a restart can pick up with the next unfinished check.

## hamr 0.4.9.dev92

- Full Cast recognizes a named listener in reporting clauses such as “said he to Temple,” including between two pieces of the same sentence. A shared surname requires separate speaker evidence before Hamr gives either possible listener the line.

## hamr 0.4.9.dev91

- Saved Full Cast text and embedding profiles keep working when you move their parent workspace and leave a directory link at the old location. Hamr still verifies the installed model bytes and runtime before use.

## hamr 0.4.9.dev90

- Full Cast can follow a narrated character through a question about an injury even when the text switches pronouns. Attached dialogue keeps the character’s voice, and the narrator reads the printed reporting words.
- Full Cast speech review groups name differences when the verifier gets the surrounding title right, including a printed name shared by multiple cast roles. It still checks the complete spoken line and flags a different known cast name.
- Plain-text Gutenberg editions read through paired italics around dates, names, and wrapped passages. The companion retains the original typography, and identifiers keep their underscores.
- Speech review recognizes matching compact or dotted clock transcripts, named dates, and spacing inside edition revision IDs. A changed day, time, AM/PM, or revision still raises a flag.
- Export verifies the M4B audio track's declared sample count and the actual decoded samples separately. It accounts for the bounded AAC end padding emitted by some FFmpeg versions.
- A compatible 24 kHz mono PCM WAV imported with `--wash off` keeps its exact bytes, so existing takes using that approved voice reference can be reused.
- Restore a printed pronunciation with `hamr repair JOB --pronounce 'SOURCE='`. Hamr reuses the exact earlier take when it still matches.
- Print and ebook clocks such as “4:30 o’clock” and “4:40 p.m.” now read as times. The speech checker keeps the exact minute, seconds and AM/PM values when a transcript writes them as digits.
- A passage retake keeps the saved reading, performance directions and cast bindings. A job created with older contextual rules can generate a new seed without upgrading its plan.
- Hamr can retake a passage when two speech checkers locate the same missing ending, even if one reports a couple of stray words. Confirmed omissions get priority within the existing retry limit.
- An edited casting brief refreshes the affected automatic actor on resume. The preview lists its affected passages, and explicit voice selections take priority. Hamr carries plain descriptions such as “adult masculine voice with low pitch and chest resonance” into the planned Breeze direction.
- Full Cast can corroborate multiple character names on the same recording when the speech checkers disagree only at those names. The review shows which printed names to listen for and still flags other missing or changed speech.
- Breeze requests now send the exact reference audio bytes that Hamr verified. A missing or changed reference produces an error naming the affected file before speech synthesis starts.
- Full Cast carries confirmed descriptions from the narrator into the resolved character’s dossier and voice design. A source-backed Sand-fairy voice keeps its weathered texture and uses connected phrasing for its reference recording.
- Full Cast follows a named speech introduction into the next quoted paragraph and keeps first-person dialogue together across a short action by the speaker. When the source confirms that one speaker announces and restates the same result, that voice can carry the whole exchange.
- Full Cast can keep the same voice across chapters when a named character is reminded of a specific agreement in the text. It uses the original exchange and corroborating narrator descriptions, including physically wrapped passages in native PDFs.
- Full Cast checks a saved but unbound character reference against its current Breeze request before reusing it. If the saved direction, seed, script or guidance cannot be confirmed, Hamr regenerates that reference when the job resumes.
- Full Cast recovers short exchanges where named reports establish both participants and a reply tagged “it said” echoes the preceding question. The narrator keeps the printed reporting clauses.
- Full Cast keeps two printed descriptions with one actor when the narrator repeatedly identifies them as equivalent and the scene supports the same speaker. It preserves both descriptions in the text and keeps separate actors where the scene distinguishes them.
- Full Cast keeps a monologue with its speaker when a reporting tag and a named pause support the assignment. It follows verified native PDF line wraps, and the narrator reads the intervening gesture.
- Speech checks recognize “senor” as a spelling of “señor” while keeping the source wording.
- Full Cast checks isolated name disagreements with the available offline recognizers and groups unresolved readings by printed name. The review keeps the exact recordings and transcripts.
- Full Cast designs an original voice for an identified speaking role when the book gives few acoustic clues. The cast dossier identifies the creative choices, and explicit voice assignments still take priority.
- Full Cast can link a character's given name and surname when the text gives both names and attributes the same personal gesture to them. It uses that identity to carry a continuing quote through a narrator's comment about the speaker's sincerity.
- EPUB titles and subtitles in heading groups get heading delivery and a clear break before the prose begins.
- Hamr reads Roman numerals marked as EPUB chapter numbers aloud. The chapter list and companion keep the printed numerals.
- Speech checks recognize the English spelling “Cadiz” for “Cádiz” in verifier transcripts. The book keeps the printed spelling.
- Speech checks treat “I’ve” and “I have” as equivalent while still detecting a missing subject.
- Full Cast can compare a second take when a low-register voice lands unusually high against comparable voices in the same book. It checks actual lines before replacing the reference.
- The same audio check can catch a pronounced mismatch for a low, chest-centered adult masculine voice in a small cast or a single-character preview.
- New automatic cast references retain the exact Breeze instruction, generation settings and execution device alongside the audio and speech checks. Hamr stops actor preparation with a diagnostic if Breeze's receipt is missing or disagrees with the request.
- Full Cast resolves “the former” and “the latter” when the preceding prose identifies an ordered pair of speakers. Other such tags stay available to speaker analysis without creating a character named “the latter.”
- Full Cast recognizes reporting tags such as “indignantly demanded Billy,” including when the tag wraps onto a second line in a native PDF. It gives the quotation to the named speaker and keeps the reporting prose with the narrator.
- Full Cast checks the saved actor binding before using a recording for speech verification or assembly. An ordinary resume restores a mismatched take and reuses the rest.
- Job status counts saved audio that matches the current plan, including verified takes kept across a repair or reading-rules upgrade.
- Hamr reads Project Gutenberg plain-text captions separately from the story. Empty illustration markers stay in the companion, and dialogue quoted in a caption is read by the narrator.
- Natural mastering reduces short, unusually loud high-frequency bursts in solo and full-cast books. It keeps authored vocal sounds, the verified takes, and the book's timing. [Audio mastering](docs/USAGE.md#audio-mastering)
- Full Cast designs original character voices. Saved and built-in clones are selected directly for a narrator or a specific role. The cast report identifies any dialogue delivered by the narrator.
- Characters with identical voice directions get separate generation seeds. Preview, resume and full rendering use the same saved seed for each take.
- Full Cast carries a narrator’s explicit childhood descriptions into the voice direction. A corroborated group description can inform several named characters, with source evidence retained in their dossiers.
- Full Cast keeps standalone punctuation in the companion source and skips it in synthesis. A change of speaker inside a caption or aside no longer schedules a bare closing bracket as speech.
- Full Cast can use a narrator’s description of a speaker’s own action to support casting. The dossier retains the printed cue.
- Full Cast gives a source-established sand-fairy a weathered voice with compact phrasing. The actor keeps the source's other voice properties and its separate direction for each scene.
- When AAC encoding alters a passage’s measured level, Hamr retries at a higher bitrate using the same verified speech. The exported book still has to pass the decoded audio checks.
- Full Cast can use directly reported designations and titles to design original voices when the text gives few vocal details. The cast report records the source clue and the chosen acoustics. Reporting adverbs stay with the narrator.
- Full Cast uses a printed self-introduction or direct answer to a request for recognition to keep one character’s voice across name variants. Nearby dialogue guesses stop counting an exchange between those variants as two speakers.
- Full Cast recognizes a narrator who explicitly addresses themself by name. A name printed in an untagged introduction can become a speaker candidate for local review while existing dialogue ownership stays intact.
- When a third-person speech tag clearly refers to another person in a first-person scene, Full Cast excludes the narrator from the speaker choices and keeps the exact printed reason for review.
- Full Cast can trace an interrupted reporting clause back to its printed subject. An earlier explicit role description and a nearby named report can identify a speaker such as “the courier.” The narrator reads the aside and reporting words.
- Full Cast can follow a named speaker from an explanation into the next quoted line and distinguish them from the person being addressed. A full name spoken directly to someone and corroborated by their tagged reply can keep both name forms on one actor.
- Full Cast recognizes the person addressed in greetings such as “Morning, Mrs Gildea.” It clears an unsupported proposal for that listener even when the verifier leaves the speaker unresolved.
- Full Cast preserves leading name apostrophes in prose, such as “to ’Becca,” while keeping the surrounding dialogue in separate turns.
- Full Cast keeps each scene’s speaker when you export and reimport a cast with repeated labels such as “the captain.”
- Full Cast retains character evidence from companion-only material. Actor preparation limits its work to characters who have lines in the audiobook.
- Reporting words such as “kindly” stay with the narrator when the speaker is described as “her mistress” or “the station-master.” Updating the reading rules refreshes character evidence affected by the change.
- Full Cast can recognize a named speaker in a speech tag such as “the Psammead went on.” A nearby source passage can then identify who speaks in an attached “it said” report.
- Full Cast can ground “said it” and “it said in a weak voice” in a named action or an explicitly acknowledged reply. It follows verified native PDF wraps and keeps the speech tag with the narrator.
- Full Cast keeps a character’s interrupted reply together when a reporting clause ends with a semicolon. It can use nearby named reactions to resolve “it said,” including when the reaction wraps across a printed line break.
- Full Cast keeps a same-paragraph continuation with its speaker when the printed dialogue tag ends with a phrase such as “still more quietly.” It follows verified line wraps in native PDFs, and the narrator reads the full tag.
- A reporting tag such as “said the hopeful Jane” keeps Jane’s voice when the scene also establishes her by name. The narrator still reads the full printed tag.
- After a speaker correction or reading-rule upgrade, `hamr status` shows the character evidence refresh, the saved preparation stage and the affected role count.
- During character voice preparation, `hamr status` shows how many roles have saved reference recordings, how many passed speech verification, and how many use their assigned fallback voices.
- Full Cast preparation and playback use the same source evidence rules. Resume can reopen an older refresh and rebuild the missing character evidence while reusing completed speaker checks and matching packets.
- Cast review can merge two roles that belong to one person. The preview shows which passages will use the kept role’s voice and which speech requests will be reused.
- Full Cast can use a named voice that breaks in, or a speaker who continues after a brief shared action, to resolve the next pronoun-tagged line. The narrator keeps the printed reporting words.
- Full Cast can use both sides of an exchange to confirm who replies. It checks that the addressed character acknowledges the caller and that the caller then acts on the reply.
- Full Cast keeps the complete name in a speech tag such as “said Mrs. van der Luyden.” A distinct title can identify another person with the same surname.
- A slow single-stream Breeze request can continue while the engine reports advancing audio and Hamr receives the corresponding samples. If verified progress stops, Hamr closes the worker and keeps completed takes for resume.
- Full Cast can read a verified illustration caption after the surrounding paragraph. The narrator reads the caption announcement and any reporting words. Quoted speech within the caption keeps its source-assigned actor.
- Plain text can use a legacy Project Gutenberg Latin-1 or Windows-1252 declaration automatically. The original file and exact decoded source positions remain available.
- Project Gutenberg text with matched book markers keeps the publisher wrapper in the companion. Matched printed contents and chapter headings supply chapter navigation.
- Full Cast can link a scene’s visiting role to a named character when the source repeats distinctive details at arrival and departure. It can recover a matching untagged reply and retain the printed evidence.
- Natural mastering can remove a brief burst at the end of a cast take after a long quiet gap. It retains the original take and checks the remaining words with two speech checkers.
- A complete quote can retain its speaker after a reporting sentence in the same paragraph. Full Cast keeps the narrator’s report, includes the continuation in the character’s evidence, and counts both quoted parts as one turn when inferring the next speaker.
- Full Cast keeps names such as McBryde intact in dialogue reports and reads connective words such as “then” as narration.
- Plain-text books can use paired underscores for italics. Hamr reads the enclosed prose and preserves the printed source, including literal identifiers and paths.
- Full Cast keeps the words and speaker of a repeated quotation attached to their source, including lines that begin with a quote or end in a spaced ellipsis.
- Full Cast checks quoted reading and first-person narration separately when both appear in the same passage. This helps it keep a letter’s reader distinct from the character who wrote it and from the story’s narrator.
- Natural mastering can shorten the silence before an immediate action following an attributed speech tag. It cites the exact timing cue and preserves authored breaks. [Full Cast pacing](docs/CAST.md)
- For two characters speaking the same line, Full Cast checks timing with either actor leading when the prose leaves the order open. It keeps explicit unison aligned, verifies the words in the exported audiobook, and gives the line one caption covering both takes. [Shared dialogue](docs/CAST.md)
- `hamr status JOB` shows which Full Cast preparation stage has saved progress, including speaker proposals, source checks, and dossier counts when available. [Full Cast preparation](docs/CAST.md)
- Resume commands in saved speech-check progress use the current Hamr executable and the job's state directory.
- When a printed dialogue tag uses a shared surname, Full Cast checks the surrounding scene for the speaker among the characters with that name and shows those candidates in cast review.
- Full Cast checks who spoke before using a dialogue tag to support a relationship in a character dossier. The audiobook keeps the tag and the surrounding narration.
- Character dossiers cite the source that links a pronoun to a person and distinguish what a character intended from what happened.
- A character's dossier checks who is telling a first-person account and who the cited passage describes. The reporting line can identify an unnamed speaker when the narrator turns to see them.
- Full Cast checks relatives named in the narration when a dialogue tag uses their shared surname. It keeps the speaker unresolved if the scene leaves both possible.
- Correcting a speaker can change what Hamr knows about a character. On resume, Full Cast refreshes the affected dossiers from their revised evidence and reuses checked work for unchanged evidence.
- Speech QA can match recognizer spellings like “Mr Everwind” to “Mister Everwind” at the same name in the planned reading. Reports retain both the raw transcript and any remaining speech differences.
- Full Cast restarts a timed-out local text worker and keeps completed decisions. It saves a split for a large speaker batch before retrying the smaller groups. After repeated timeouts the job stays resumable with an explicit error.
- Full Cast can keep a caller’s voice through an intervening physical description when a named call and a following instruction tie the lines together. The narrator reads the description and the cast report cites it.
- Full Cast resolves uncertain speakers before it builds character dossiers. Exact reporting clauses can recover misassigned lines, and source-supported exchanges can inform delivery in the scene. The cast report records unresolved assignments with the original source positions.

- Full Cast can let named actors perform their source-authored laughs in sequence after the narrator finishes the sentence describing them. The narrator keeps every word, including imagined or uncertain reactions. Each performance has its own playable clip, speaker, and repair target.
- If independent speech checks find added words in a wordless reaction, Hamr retries the sound. When those attempts are exhausted, it publishes the complete narration and records the omitted sound in the companion. A targeted retake can restore that sound later.
- Full Cast can identify a first-person speaker from their answer to a name question and corroborating forms of address. It keeps the character’s voice through their dialogue and supported reactions, with a neutral label until the source reveals their name.
- Full Cast can follow source-supported changes in a character’s delivery across a scene and return to their ordinary voice after a recovery.
- Full Cast can follow datelines, countdowns to the same named event, and explicit flashback and return cues, including paired cues printed as plain paragraphs. A stated multi-day condition can carry across chapters and clear at recovery or at its known end. Chapters play in the written order.
- OCR can recover a first-person “I” misread as a vertical bar at the start of quoted dialogue or inside a quotation. The correction checks the surrounding words and printed glyph against nearby capital letters. The companion records the original OCR token and the correction.
- Full Cast can design and verify a character’s voice from a source-cited dossier. The assigned reference stays with the book across renders, previews and repairs. Explicit cast choices take precedence.
- Full-cast narration recognizes source-linked speaking turns, keeps reporting words with the narrator, and supports an editable `hamr cast export JOB --output cast.json` workflow. Cast-aware pauses account for generated quiet margins and changes of delivery.
- Use `hamr cast dossier JOB` to inspect whole-book dialogue, source descriptions, and suggested voice briefs. Focus on a role to see nearby exchanges and listen to representative passages from the saved chapter selection.
- When local cast analysis is configured, Hamr indexes the whole book and retrieves passages for each character before writing the dossiers. A narrator identified later in the story can draw on earlier passages when the printed evidence supports the link.
- Full Cast resolves pronunciation from each character’s own checked dossier before designing the rest of the voice. A specific edition choice takes precedence, short model answers are expanded into English pronunciation cues, and the cast report identifies the facts behind source-derived accents.
- Switching between speech profiles that use identical pinned model weights reuses the installed file and its disk space.
- Use `hamr cast review JOB --serve` to edit a saved cast in a local browser. Filter dialogue, listen to the saved takes, and preview affected recordings before saving a revised actor assignment, brief, or speaker for a specific line.
- **Link series actor** in cast review carries a saved voice into another book by explicit role selection. It keeps the exact reference and transcript available for later repairs, along with the originating job and role. [Series voice continuity](docs/CAST.md#carry-a-voice-into-another-book)
- Cast inspection reports neighboring roles that share the same conditioning audio.
- Full Cast uses explicit descriptions of a character’s voice to guide casting. It preserves the narration and gives habitual descriptions priority over the delivery of a single line.
- Full Cast keeps one voice across supported title and name variants. The cast report retains the printed labels and the evidence for each link.
- Full Cast carries explicit narrator descriptions of named characters into actor design, with the original source passages visible in the dossier.
- Full Cast gives letters read aloud and recited verses to the supported reader, keeps the surrounding reporting words with the narrator, and records the source cue separately from the reader’s own testimony.
- Full Cast keeps borrowed words out of character fact checks while retaining their exact source. Source-linked TEI quotations preserve both the speaking actor and the original citation.
- Full Cast can follow a writer who reads a line back aloud. It checks the nearby writing action and retains the original performer cue when local cast analysis supplies the actor.
- Full Cast follows quoted speech reported by tags such as “hissed the dockhand” and “came the voice of Mira.” A supported continuation keeps the character’s voice across an intervening description, which the narrator reads in full.
- Full Cast can keep a character’s voice through two spoken lines separated by a single action in the same paragraph. The narrator reads the action, and the cast report records the exact source evidence for the continuation.
- Speech QA accepts standard spellings such as “traveling” and “travelling,” and spoken compounds such as “stonemason” and “stone mason.”
- Speech QA matches common historical spellings such as “syphon” and “siphon” or “to-morrow” and “tomorrow.” Run `hamr qa JOB --recheck` to recheck saved recordings. Reports retain the original transcript and flag remaining speech differences.
- TEI verse follows marked running lines in one speech request, preserving the original line breaks and each line’s source location. Full Cast keeps separate actors at a change of speaker.
- Speech QA can retry a short line when two independent recognizers agree on the same substituted word inside a longer mismatch. The repair history retains the original take and the exact word position.
- Speech QA accounts for known alternate name spellings and source-supported phonetic spellings in dialogue. Reports keep the raw transcript and flag remaining differences.
- Full Cast ranks likely speakers for some untagged replies and pronouns using nearby dialogue and action. The cast report shows the evidence. Spaced apostrophes and dialect contractions inside double quotes no longer hide later dialogue.
- Full Cast recognizes chapter viewpoint labels and some source-supported first-person identities. A character can speak their own quoted lines while the narrator reads the surrounding prose. Ordinary repairs retain saved voice choices for recognized roles.
- Natural mastering calibrates ordinary speech per voice, then controls explicit quiet and forceful delivery using measured loudness. It preserves the acting while handling sparse roles, short lines and verified mixed dialogue/reporting scopes. Decoded speech levels are checked after export. Existing books can be remastered without new speech; original recordings and previous editions stay available.
- New timed-whisper jobs keep verified performances for engine level control instead of retrying solely because their raw volume is wrong. Existing frozen synthesis choices remain reusable when mastering changes. Ordinary passage previews use the same voice-relative delivery policy.
- Mixed solo passages can reuse offline word timing to control dialogue and reporting words separately. Final gain follows the ordinary-speech baseline, keeping a mostly whispered book quieter instead of bringing the whisper back to normal volume.
- Passage previews reuse matching cached speech and timing observations, avoiding another model startup or a different rendition of the line being reviewed.
- Reimport full-cast books without losing exact manual speaker spans, saved delivery decisions, direction dependencies or selected retakes. Reassigning a speaker preserves the author's delivery over those words. Conflicting source mappings leave the saved job unchanged.
- Retake one occurrence of repeated dialogue in a long speaking turn. Identical synthesis requests can still share a cached recording until a specific occurrence needs a retake.
- Read a sentence opening like “At 7:43, the keeper opened the gate” as “at seven forty-three.” The rule uses shared text preparation for documents and scans. Existing jobs can adopt it with `hamr repair JOB --upgrade-rules`.

# hamr 0.4.9.dev89

- Open HEIC and HEIF still photos and AVIF scans directly, in scan folders, or in ZIPs. Hamr follows the designated primary HEIF image and its display orientation, and keeps the exact original file with the book.
- Raise the page image limit to 16 megapixels so standard 12-megapixel phone photos can go straight into OCR.

# hamr 0.4.9.dev88

- Read English QuarkXPress 3.1, 3.2 and 3.3 publications from files, folders and ZIPs. Follow saved story chains across pages, keep distinct repeats, and retain the original publication and source byte ranges.

# hamr 0.4.9.dev87

- Read Adobe PageMaker publications with the PageMaker 6 and 6.5–7 record layouts. Follow the stored byte ranges of threaded text across pages, keep independently authored repeats, and preserve the original publication in the finished book.

# hamr 0.4.9.dev86

- Open UTF-8 FrameMaker MIF manuscripts directly or in folders and ZIPs. Hamr follows saved body flows, reads anchored text and footnotes, and keeps exact source locations for unresolved figures or variables.

# hamr 0.4.9.dev85

- Open Scribus SLA and SLA.GZ manuscripts from files, folders, and ZIPs. Follow saved text-frame links once, keep paragraph and style cues, and recover the exact manuscript and local artwork from the finished book.

# hamr 0.4.9.dev84

- Open InDesign IDML exports and InCopy ICML stories directly, in folders, and in ZIPs. Follow article order and page placement, read threaded text once, and retain the original story and layout parts with the audiobook.
- Read floating sidebars and illustrations beside their anchor paragraph so they do not interrupt the sentence.

# hamr 0.4.9.dev83

- Open historical Rails Guides Textile sources. Hamr reads the guide's title, introduction, and body, and preserves the authored programming examples for the usual code settings.
- Keep an embedded HTML example from taking over the title or reading order of an enclosing HTML fragment.

# hamr 0.4.9.dev82

- Open Textile manuscripts from a `.textile` file, folder, or ZIP. Numbered footnotes and named notes use the usual note settings. Local illustrations stay with the source, and code blocks follow the selected reading mode.
- Read a simple table's authored caption before its rows. The source companion keeps the caption at its original location.

# hamr 0.4.9.dev81

- Open DAISY Z39.98 authoring books (ZedAI) from `.xml`, `.zai`, a folder, or a ZIP. Hamr follows authored talking-book alternatives, preserves verse lines and linked notes, and reads the author's descriptions of figures. Index entries follow the ordinary reference setting.
- When opening a folder of publishing XML, keep relative links to chapters, illustrations, and descriptions inside the selected folder. Hamr now resolves links across its subfolders the same way it does inside a ZIP.

# hamr 0.4.9.dev80

- Open original OpenOffice.org Writer templates (`.stw`) and master documents (`.sxg`). For master sections, Hamr follows the older Writer links to nearby chapters and retains the exact files for recovery.

# hamr 0.4.9.dev79

- Read unpacked Writer master documents and linked chapters from folders and ZIPs. Hamr follows Writer's section order, keeps the original package parts for recovery, and recognizes an unrelated scan as a separate publication.

# hamr 0.4.9.dev78

- Read unpacked Writer document packages from a folder or ZIP. Hamr follows the authored text and table structure and retains each original package part for recovery.
- Open OpenOffice.org 1.x Writer documents (`.sxw`) through the built-in OpenDocument text reader. Hamr recognizes both a media marker and a manifest declaration, and retains the saved figure numbers, notes, text frames and list structure.
- Preserve explicitly continued list numbering across an intervening bulleted list in Writer documents.

# hamr 0.4.9.dev77

- Open Writer templates (`.ott`) as text. Templates use the same reading and source companion as ordinary Writer documents.
- Open a Writer master document (`.odm`), its folder of chapters, or a ZIP containing both. Hamr reads saved sections and follows local chapter references in Writer's order, including named sections. The companion retains the source files used for reading. Missing or unreadable chapters appear at their place in source review.

# hamr 0.4.9.dev76

- Read tracked row and column deletions in LibreOffice Writer ODT and Flat ODF. Surviving merged cells, inserted rows, and deliberately blank positions follow the visible table. The source companion records the deleted locations.

# hamr 0.4.9.dev75

- Read tracked paragraph joins and table revisions in Word documents. Joined words stay intact, and deleted rows and cells stay out of narration. The companion retains the original Word source and records the affected locations.

# hamr 0.4.9.dev74

- Read the current text of tracked RTF edits. Insertions and moved text are read in their final locations, and deleted words, note anchors, and breaks are omitted. The original file remains available from the companion.
- Reimport can repair planned text after automatic retakes have tried the old wording. Unchanged take selections and the attempt history are kept. User-selected takes still require an exact match.
- Recompute automatic narration directions when reimport changes their source. Passage-specific directions supplied by the reader remain bound to their exact source.

# hamr 0.4.9.dev73

- Preserve inline bold and italics from RTF documents and Scrivener manuscript text. Named style inheritance and local resets follow the exact words into the shared narration planner.

# hamr 0.4.9.dev72

- Carry bold, italic and oblique character styles from OpenDocument text and presentations into the same narration planner as Word, EPUB and HTML. Hamr follows inherited and nested text styles, respects explicit resets and keeps the style definition linked to its exact source words.

# hamr 0.4.9.dev71

- Read simple text examples from the verified lshort LaTeX package. The generated result is read in order and its exact source stays linked beside the printed code. The code is quiet in listen mode and available to the procedure reading. Examples that need a separate compilation still appear in source review.
- Preserve explicit emphasis and font-shape marks in HTML-derived documents and clearly defined Word character styles. Eligible dialogue uses the same expressive narration in both.
- Read nonbreaking digit groups with compound units as one measurement. For example, 299 792 458 m/s reads as a single speed.

# hamr 0.4.9.dev70

- Speech review accepts an exact filename written compactly by a verifier when the planned reading spells out its extension at the same location. Different names, extensions and paths still require review. Run `hamr qa JOB --recheck` to apply the comparison to saved recordings.

# hamr 0.4.9.dev69

- Keep two short displayed commands inside their written either-or sentence. This works in structured source and in native PDF with matching framed, fixed-pitch lines. The companion keeps the exact locations of the pieces. Standalone code blocks follow the selected code policy.
- Recognize declared paragraph styles for preformatted text and source code in Word and OpenDocument. Consecutive code paragraphs within the same source container retain their lines as one quiet companion reference in listen mode.

# hamr 0.4.9.dev68

- Source review, interrupted jobs and speech-review findings print follow-up commands for the Hamr installation and state folder that opened the job. This also works with custom state paths that contain spaces or apostrophes.

# hamr 0.4.9.dev67

- Open LaTeX chapters with inline verbatim commands and locally declared code readers. A code example containing `\begin` or unmatched braces stays bound to its own source range. Formatting-only environments retain their prose, and verified code displays follow the ordinary companion policy. Generated example input stays recoverable and its rendered output has a scoped source-review entry. [LaTeX intake](docs/INTAKE.md#latex)

# hamr 0.4.9.dev66

- Read supported LaTeX text commands declared in the manuscript or a local style file. Hamr follows fixed argument lists, optional text and star branches when their visible output can be read from the source. It keeps the original style files and command locations in the companion. Generated content that needs verification appears in source review. [LaTeX intake](docs/INTAKE.md#latex)

# hamr 0.4.9.dev65

- Read primes and bound sums and products in authored equations. TeX, MathML and Word equations use the shared math reader. Word keeps the author's limit visibility.
- Read equations that use local LaTeX command definitions with literal argument lists. The plan retains both the equation and the definitions it used. [LaTeX intake](docs/INTAKE.md#latex)
- Follow linked endnotes written as native list items in an HTML or EPUB endnote collection. [Document notes](docs/INTAKE.md#linked-notes)

# hamr 0.4.9.dev64

- Read explicitly introduced lists of symbols aloud, such as “dollar sign, ampersand, and number sign.” The plan preserves the exact source characters. Ordinary prices, conjunctions, and protected code keep their established readings.
- Read supported inline dollar-delimited Markdown equations through the shared expression reader. Currency and code examples retain their usual handling. [Document intake](docs/INTAKE.md#source-readers)

# hamr 0.4.9.dev63

- Open a LaTeX manuscript, source folder, or archive with the built-in reader. Hamr follows literal chapter includes and reads supported notes, lists, equations, and tables through the shared planner. Text that spans an input file stays together in narration and points back to its source locations. [LaTeX intake](docs/INTAKE.md#latex)

# hamr 0.4.9.dev62

- Honor explicitly decorative EPUB images while keeping missing descriptions and damaged text in source review. Retain an authored em-dash cutoff at the end of a spine item before reviewing damage in the next item.
- Recognize a scanned PDF bibliography when the heading and author-year citation structure agree in the native and visual observations. Respect the existing reference-reading setting. Flag corroborated repeated page sequences and keep both scans in the source.
- When a source-bound caption decision resolves a PDF reading-order hold, clear that hold from the adjoining prose. Keep independent OCR findings.
- Compare British and American spellings such as “behaviour,” “traveller,” and “defence” without treating them as changed speech. Preserve the original verifier text.

# hamr 0.4.9.dev61

- Review flagged speech in a local browser with source text, the intended reading, verifier transcripts, and exact recordings. Filter or sample recurring disagreements, see likely missing speech and changed values first, and revisit saved decisions. Use `hamr review JOB` for a short summary and playback and export commands. [Speech review](docs/USAGE.md#review-saved-speech)
- Recheck saved transcripts after a comparison fix with `hamr qa JOB --recheck`. Matching spoken and written line ranges compare by their endpoints. Changed numbers, missing words, and listening findings still need inspection.
- Plan natural time readings in explicit narration contexts, such as “woke at 7:43.” Report a planned reading problem separately from a faulty recording so a retake starts with the corrected words.

# hamr 0.4.9.dev60

- Open Apple Pages documents through the bundled Linux reader. Tested XML and IWA editions preserve tables, linked notes and editable layout stories through the usual audiobook pipeline. Open a `.pages` file, a package folder, or one inside an archive. [Apple Pages intake](docs/INTAKE.md#apple-pages)

# hamr 0.4.9.dev59

- Read keyboard instructions in prose. Named chords such as `Ctrl+Shift+P` keep their modifiers together, and contextual legacy shortcuts such as `^OD` read as sequential keys. The plan keeps each printed shortcut and its source range.
- Compare equivalent modifier spellings, written email addresses, and common English spelling variants during speech checks. Changed keys, address fields, and words still require review.

# hamr 0.4.9.dev58

- Open WordStar 7 for DOS manuscripts directly, from a folder, or within an archive. The built-in reader follows saved paragraph styles and notes, restores prose across soft line endings, and preserves the original byte ranges. [WordStar intake](docs/INTAKE.md#wordstar-7)
- Treat a written apostrophe before the same spoken s suffix as a spelling difference during speech verification. A missing suffix or changed word still needs inspection.

# hamr 0.4.9.dev57

- Compare `50%`, “fifty percent” and “fifty per cent” as the same spoken rate. Preserve a missing unit or changed value. Match plural SHA spellings and equivalent Git terminology during speech checks.
- Compare “open parentheses” with “open parenthesis” while preserving missing or reversed grouping markers.

# hamr 0.4.9.dev56

- Read explicitly introduced caret equations through the shared math reader. Ordinary text, HTML and native PDF keep the original expression and speak its operators and powers.
- Preserve verified boxed PDF terminal transcripts in the companion under the ordinary code policy. Read a native PDF folio as page furniture when its isolated printed number matches the declared page label.
- Read verified Asciidoctor PDF Tip panels without sending the surrounding native text through OCR. Retain the icon, divider and source coordinates.
- Treat matching SHA spellings such as `SHA-1` and `SHA1` as the same identifier in speech checks. A changed hash variant or nearby quantity still needs inspection.

# hamr 0.4.9.dev55

- Read styled numeric powers aloud when the surrounding expression establishes the role. AsciiDoc, Markdown, HTML, EPUB, Word, OpenDocument and native PDF pass their source evidence to the same reader. Linked notes still follow their target and uncertain markers appear in source review.
- Keep adjacent raised digits on their native PDF line when size, position and glyph order identify the base. Original glyph positions remain available in the plan.
- Keep native PDF text when a verified information icon repeats an adjacent written Note label. The original icon remains recorded with its page coordinates.

# hamr 0.4.9.dev54

- Open AsciiDoc manuscripts and local chapter includes through shared reading preparation. Hamr reads tables, captions, callouts and footnotes, and keeps the included originals recoverable. [AsciiDoc intake](docs/INTAKE.md#asciidoc)

# hamr 0.4.9.dev53

- Open Org manuscripts from a file, folder, or archive. The built-in reader follows the authored export selection, notes, tables, lists and local includes through shared reading preparation. Complete included files remain recoverable. [Org mode intake](docs/INTAKE.md#org-mode)
- Read the written task label `TODO` as “to-do” in ordinary prose. Saved plans and literal identifiers preserve their own reading.

# hamr 0.4.9.dev52

- Open tested ClarisWorks word processing and WriteNow documents with the bundled Linux reader. They pass through the same text preparation as OpenDocument. Hamr recognizes extensionless originals and retains the source in the companion. [Classic Mac intake](docs/INTAKE.md#classic-mac-writing-documents)
- Read editable text stories and their tables from OpenDocument text frames. Preserve the source positions of merged cells during classic Macintosh conversion.

# hamr 0.4.9.dev51

- Read automatic list labels in OpenDocument Writer and Flat OpenDocument text. Hamr follows saved item starts and explicit continuation links and uses the same spoken labels as Word and HTML.
- Read RTF’s saved list marker when its declared type and displayed text agree. The plan retains the original byte range. An unresolved numbered item appears in source review.
- Treat equivalent legacy apostrophes, initials, and clock spellings as the same spoken words during verification. Preserve changes in meaning and the original recognition record.

# hamr 0.4.9.dev50

- Read saved automatic numbering in Word documents and Roman markers in HTML and EPUB. The plan keeps the original marker notation, start values, and supported nesting and restarts.
- Keep a compound description such as “she whispered angrily” attached to that speaker’s dialogue. Continuing quotes keep their delivery when plain narration follows.
- Recover multiword labels in searchable PDF tables when native print runs and repeated alignment agree. Preserve every fragment when column order needs review.
- Report the exact disputed words when required speech checks find a mismatch. A low overall error rate can still hide a word that changes the meaning. Automatic retakes for a residual word change require independent observations of the same change.
- Check that Bubblewrap can start the required isolation before reporting a local converter ready.

# hamr 0.4.9.dev49

- Open tested MacWrite, MacWrite Pro and Nisus Writer documents with the bundled Linux reader. Read their text, linked notes and tables through the ordinary OpenDocument preparation.
- Preserve both original files for a matched AppleDouble pair, including inside ZIP archives. Verify all three BinHex checksums and keep unidentified or incomplete fork material out of narration.

# hamr 0.4.9.dev48

- Read printed clocks with seconds and an explicit AM or PM, and related identifiers that share a printed prefix, through the shared contextual reader. Preserve their original spelling and exact field values in the plan.
- Distinguish calendar ordinals from time units in speech QA. Compare exact identifier groups and time fields across common transcript spellings. A changed digit, quantity sign, or AM/PM still needs inspection.

# hamr 0.4.9.dev47

- Open tested WordPerfect documents with the resident Linux reader. It uses the shared OpenDocument narration path and keeps the exact original. [WordPerfect intake](docs/INTAKE.md#wordperfect-documents)
- Open Flat OpenDocument text directly, from a folder, or inside an archive. Body text and inline MathML use the same reader as packaged OpenDocument Writer documents.

# hamr 0.4.9.dev46

- Open Shanda Bambook ebooks through the shared narration pipeline. Follow the authored chapter directory and retain exact embedded chapter files and artwork. [Bambook intake](docs/INTAKE.md#bambook-ebooks)
- Bind Rocket eBook artwork when its reference differs only by letter case and identifies one embedded file.

# hamr 0.4.9.dev45

- Open unprotected Rocket eBooks through the built-in HTML pipeline. Preserve the declared first page, original chapter and image records, and linked source locations in the companion. [Rocket eBook intake](docs/INTAKE.md#rocket-ebooks)
- Keep verified legacy HTML contents lists and misplaced document metadata out of the spoken chapter text. Links to named HTML anchors resolve to their source passages.
- Recover legacy HTML with deeply nested unclosed paragraphs when an independent parse preserves every word in order.
- Reuse authored illustration titles from verified local index links. Inline image titles stay in the companion so surrounding sentences remain continuous.

# hamr 0.4.9.dev44

- Read Weasel Reader zTXT books directly or from archives. The built-in reader handles both serial and random-access compression and preserves the original text, reader bookmarks, and annotations. Weasel Reader books use the same narration preparation as ordinary text. [Palm Database books](docs/INTAKE.md#palm-database-books)

# hamr 0.4.9.dev43

- Read ordered-list numbers and repeated printed paragraph labels as part of the narration. Recognized Roman chapter labels stay with their headings, and the original notation remains in the companion. Lists and numbered paragraphs use the same preparation across document readers.

# hamr 0.4.9.dev42

- Read PalmDOC and unencrypted eReader books natively. PalmDOC reads the complete text across record boundaries, including saved books with a reading bookmark. eReader uses shared chapters and notes, with exact record and artwork recovery. [Palm Database books](docs/INTAKE.md#palm-database-books)

# hamr 0.4.9.dev41

- Open Palm Markup Language books and PMLZ archives with the built-in reader. Authored chapters, footnotes, and sidebars use shared narration, while the companion keeps original source locations and images. [Palm ebook intake](docs/INTAKE.md#palm-markup-language)

# hamr 0.4.9.dev40

- Open OpenDocument presentations, templates, and flat XML directly. Hamr follows saved slides and presenter notes, reads authored tables and supported chart data, and uses resident OCR for eligible image-only slides. Recover exact package members and embedded flat XML images. [OpenDocument presentation intake](docs/INTAKE.md#opendocument-presentations)

# hamr 0.4.9.dev39

- Turn a PowerPoint deck into chapters with its saved slide order, grouped text, presenter notes, merged tables, and supported chart data. Image-only slides can use Hamr's built-in OCR. Recover exact slide, note, chart, and image parts from the companion. [PowerPoint intake](docs/INTAKE.md#powerpoint-presentations)

# hamr 0.4.9.dev38

- Open Jupyter v3 and v4 notebooks directly or in a ZIP. Hamr reads saved cells in order, speaks a single reading of each usable result, and keeps code and graphics in the companion. Source recovery can return exact embedded images. [Notebook intake](docs/INTAKE.md#jupyter-notebooks)
- Speech verification resolves a documented spelling variation for the name SymPy in matching context and retains the unedited recognition report.

# hamr 0.4.9.dev37

- Read XPS and OpenXPS pages printed as images or glyph outlines using the bundled renderer and OCR on compatible Linux hosts. Hamr compares readings at multiple resolutions, keeps unresolved text at its original page location, and preserves exact page parts for later recovery. [Document intake](docs/INTAKE.md#source-readers)

# hamr 0.4.9.dev36

- Open text-bearing XPS and OpenXPS packages directly, from an extracted folder, or inside a ZIP. Hamr follows declared pages and page stories, reads table spans, and preserves exact page parts in the companion. Pages with graphics and no text report where a visual reading is needed. [Document intake](docs/INTAKE.md#source-readers)

# hamr 0.4.9.dev35

- Searchable PDFs and scans can read simple borderless tables with aligned headings and repeated numeric or date columns. Detected tables with competing grouped readings appear at their page location in source review. Native PDF extraction caches follow updates to the table reader. [Table intake](docs/INTAKE.md#source-readers)

# hamr 0.4.9.dev34

- Searchable PDFs and scanned pages can read tables with a visible grid, including merged cells. The companion keeps each cell's page and glyph or OCR location. Hamr checks possible OCR border characters against a separate crop of the cell. [Table intake](docs/INTAKE.md#source-readers)

# hamr 0.4.9.dev33

- A tagged PDF can use the shared table reader when its tags identify the visible text. Hamr can read merged and nested cells, continue one table across pages, and retain repeated print headings in the companion. Conflicting tags preserve the visible reading or identify the table for source review.
- Writer/Web OpenDocument packages, including `.oth` files and copies inside ZIPs, open as documents. Their embedded previews stay with the original.
- Long structured tables use shorter synthesis requests that end at complete sentences. Speech QA matches spoken leading-zero identifiers with the same printed digits and still checks each digit for errors.

# hamr 0.4.9.dev32

- Word, OpenDocument, HTML and EPUB read merged and nested table cells through one shared model. Grouped headers, cell notes, nested reading order and original locations stay attached to the facts they describe. [Document intake](docs/INTAKE.md#source-readers)

# hamr 0.4.9.dev31

- Word DOCX reads grouped, nested and linked editable text boxes, selecting the authored compatibility branch once. Ordinary table cells can read their linked notes. Hamr preserves the Word source locations through ZIP selection, narration and companion export. [Document intake](docs/INTAKE.md#source-readers)

# hamr 0.4.9.dev30

- RTF reads authored chapter outlines, footnotes, endnotes, text boxes, and font-specific encodings. The same reader works in TextBundle and Scrivener. Notes keep their anchors in the companion, and tables with merged or nested cells show the exact passage to verify. [Document intake](docs/INTAKE.md#source-readers)

# hamr 0.4.9.dev29

- Open AbiWord documents, templates and compressed copies directly or inside an archive. The resident reader follows chapter styles, notes, table coordinates, text boxes and line breaks. Page headers and footers stay in the companion, and unsaved field values appear at their source locations. [Document intake](docs/INTAKE.md#source-readers)
- Speech verification compares explicit amendment labels in square brackets or parentheses by value, so a spoken “Amendment three” can verify a printed “Amendment III.”

# hamr 0.4.9.dev28

- Open FictionBook 3 files, ZIPs, or extracted books. Hamr follows the package’s declared text and illustration links and keeps the original files in the companion. FictionBook 2 uses the same section, note, and verse preparation. Long stanzas split at their authored line breaks when a single request is too large. [Document intake](docs/INTAKE.md#source-readers)
- A heading that exceeds the M4B chapter-track limit gets a shortened navigation label. Its full wording stays in the source companion. Long unbroken words also pass through preparation without repeated email scans.

# hamr 0.4.9.dev27

- Open DocBook 4 and 5 manuals, chapters, and reference entries as XML files, source folders, or ZIPs. Hamr follows local XML includes and reads authored headings, footnotes, figure descriptions, and simple CALS tables. The source companion retains the chapter and illustration files. [Document intake](docs/INTAKE.md#source-readers)

# hamr 0.4.9.dev26

- Open BITS books, individual book-part XML exports, and NCBI Bookshelf source archives. Hamr reads the declared chapter order, resolves local XML includes, and keeps chapter originals and accompanying renditions in the source companion. [Document intake](docs/INTAKE.md#source-readers)
- Structured documents accept tables whose row and column spans explicitly say one cell. Actual merged or nested tables still get a source-specific review location.

# hamr 0.4.9.dev25

- Open TEI editions as `.tei` or `.xml` files, source folders or ZIPs. Hamr reads the authored main lemma or normalized form. Competing witness readings stay accessible in the source companion. Notes, illustrations and the original package use the same reading and recovery tools as JATS. [Document intake](docs/INTAKE.md#source-readers)

# hamr 0.4.9.dev24

- JATS articles read their title, primary abstract, body, and linked footnotes in order. Figures use authored descriptions, and tables with a text rendition read its cells once. Open a `.jats` or `.xml` file, the containing folder, or a source ZIP. The companion preserves the original article and declared local assets. [Document intake](docs/INTAKE.md#source-readers)
- A verified block replacement becomes the reading for that occurrence. A missing note or formula in the original passage can stay visible in the source companion while the supplied reading proceeds.

# hamr 0.4.9.dev23

- Open text-bearing DAISY 2.02 from a source folder, ZIP, NCC document or component SMIL. Hamr reads synchronized HTML in the authored order, applies the standard footnote settings, and keeps original source files available in the companion. Missing text cues identify the exact SMIL member and line. [Document intake](docs/INTAKE.md)

# hamr 0.4.9.dev22

- Read text-bearing DAISY 3 through the package OPF and SMIL sequence. The companion can recover exact text, synchronization and existing media files. Repeated passages in the authored order are preserved.
- Speech verification recognizes equivalent ISBN and web address formatting, paired year readings in matching contexts, and spelling variants such as Dust Bowl, MathML and DTBook. The report keeps the original ASR transcript and continues to compare actual numeric values and identifier digits.

# hamr 0.4.9.dev21

- Open a NIMAS textbook ZIP, source folder or `.opf` and follow its declared DTBook reading order. Recover the exact XML, package descriptor and illustrations from the finished companion.
- Read DTBook headings, linked notes, image descriptions and MathML through the same preparation as other structured documents. Printed page labels and marked contents stay available for reference in the companion.
- Other recent intake additions include TextBundle, mdBook, GitBook, Sphinx, Scrivener and standalone reStructuredText includes. The companion identifies original files and archive members. [Document intake](docs/INTAKE.md)

# hamr 0.4.9.dev8

- Prepare reading order, printed page boundaries, and prose wraps before applying narration rules. The same readable passage can carry its dialogue delivery through text, Word, PDFs, and scans. Preserve authored line breaks and keep timing and source evidence tied to the original text.

# hamr 0.4.9.dev7

- Read verified PAGE XML transcriptions with either modern coordinate attributes or the earlier point elements. Preserve multiline region text when reading archival sidecars.

# hamr 0.4.9.dev6

- Keep standalone scan page names and repair IDs stable from the reading plan to the saved job.

# hamr 0.4.9.dev5

- Open loose page images as one book and follow natural filename order or an authored manifest. Hamr captures the original pages, resumes in-progress intake, and publishes a portable original with exact member and crop references.
- Open raw ZIP and TAR archives when their selected contents have a readable route. ZIPs can carry their own page order, crops and OCR sidecars. The [intake guide](docs/INTAKE.md) lists the resident readers and their supported variants.
- Linux x86-64 and Windows x64 include the English OCR model and compact Kindle worker. Linux also carries the DjVu worker. The larger converter for LRF and unencrypted LIT is installed into Hamr on first use, with a download size and progress display.

# hamr 0.4.9.dev4

- A description after a quotation can guide the words it describes. When a narrator reports that a speaker's voice has softened, Hamr can read the preceding quotation more gently and return to the usual voice for the attribution. Tagged PDF paragraphs keep the lead-in together when it belongs to the same paragraph.
- On compatible timed-guidance runtimes, Hamr checks quote placement and wording in the short searchable PDF case. It can lower the strength, adjust the exit on the resulting take, and reuse saved attempts after an interruption. If the directed take stays uncertain, the job continues with ordinary narration. [Expressive narration guide](docs/USAGE.md#expressive-narration)

# hamr 0.4.9.dev3

- The timing verifier recognizes a small set of equivalent transcript word breaks within a source phrase, such as “all right” and “alright.” The text and its guide boundaries stay intact.

# hamr 0.4.9.dev2

- Timed whispers now check the narrator's reporting words when they come out weak. Hamr compares the phrase with the same words in an ordinary take, and can choose another reading when both speech checkers confirm a substantial local drop. The comparison appears in the finished book's `quote_timing` report. [Expressive narration guide](docs/USAGE.md#expressive-narration)
- When a character cuts off a word and another character immediately echoes those letters as a name, Hamr can use that echo to clarify the unfinished sound. The source and companion retain the printed fragment.

# hamr 0.4.8

- An explicitly whispered quotation can start a passage. Hamr measures it against the ordinary narration that follows, checks the words and delivery boundaries, and keeps the passage in one speech request.
- For a single opening quotation, Hamr measures timing from its ordinary take first. It can reuse that exact audio if directed attempts fail. An interrupted run can pick up the saved take. Existing jobs retain their pinned timing method.
- `hamr agent inspect JOB --content` reports the timed narration used in a published book. [Expressive narration guide](docs/USAGE.md#expressive-narration)

# hamr 0.4.7

- A whispered quote can follow the words Breeze actually speaks. Hamr can adjust the timing of an inline cue and check the resulting passage again. The narrator has its own direction between quoted lines. Resume reuses verified intermediate takes after an interruption.
- Attached phrases such as “in an undertone,” “in a whisper,” and “under her breath” can guide the dialogue they describe. The ordinary expressive workflow was exercised with text, Markdown, EPUB, searchable PDF and scanned PDF. Scanned pages can corroborate a disputed pronoun against the printed line before committing a reading.
- Run `hamr setup` to activate the new Linux runtime on Vulkan F16, Vulkan Q8 and CPU Q8. Each used the portable executable to publish a checked audiobook and play it to the end. The Windows runtime remains the upstream build. [Engine support](docs/ENGINES.md#timed-whispers)
- Render reports count new and reused clips across the entire command, including normal resume. The CLI and finished book report show the same elapsed time and take counts.

# hamr 0.4.6

- Hamr can time an explicit whisper inside a passage and follow a continuing speaker through a second quotation. Both quotes and the intervening narration stay in one speech request. Each directed take is independently checked for words and timing. Resume can pick up saved trials, and the book report includes the decision.
- The updated Linux runtime has passed setup, render, forced interruption, recovery, and decoded playback on CPU Q8, Vulkan Q8, and Vulkan F16. Run `hamr setup` to install it for one of these profiles. See [engine support](docs/ENGINES.md#timed-whispers) for platform coverage and the corresponding source.
- If two installed checkers point to the same substituted word in a held ordinary passage, Hamr can try the passage again automatically. A fresh take must pass the usual checks, and the disputed original is retained with its repair record. Neighboring recordings are reused.

# hamr 0.4.5

Hamr respects a sentence boundary after a finished quotation. In `“Stay here.” The trees whispered.` the second sentence stays ordinary narration. In `“Stay here,” she whispered.` the reporting clause still directs the spoken line. This applies to new books across text, Markdown, EPUB, and searchable and scanned PDF. Existing jobs retain their saved reading.

# hamr 0.4.4

- Dialogue attributed “in a hushed tone” or introduced by “she lowered her voice” can use a softer speaking voice. Explicit whisper cues direct a whisper. The reporting clause or immediate setup must belong to the same turn.
- Expressive narration can recognize a single quotation with a straight mark at one end and a curly mark at the other, a combination produced by some scanned PDF pages. The extracted characters and source locations are preserved.
- “He muttered” can give the quoted words a low, private delivery. Hamr asks Breeze to keep the words clear and the narration around the line in its usual voice.
- Setup can resume a transfer that ends early after receiving part of a model. If the transfer ends early again, Hamr reports how much it saved so setup can resume from there.

# hamr 0.4.3

### Audio mastering

New books balance their overall volume automatically. The CPU mastering pass uses one gain for the entire book, preserving the levels of whispers and shouts relative to the surrounding narration. Hamr checks the decoded M4B before publication, including its audio sample count independently of the chapter markers. Hamr can correct an isolated level jump against steady neutral narration, credit quiet margins at ordinary joins, and smooth an isolated discontinuity at the edge of a take. It records each edit in the book report and derives companion timing from the finished sequence. Existing checked books can be remastered without resynthesizing speech.

All 45 cast introductions have also been balanced for more consistent listening in the guide and in `hamr voice sample`. [Mastering and remastering commands](docs/USAGE.md#audio-mastering)

### Voice reference preparation

Custom voice import can recover a reference affected by steady electrical hum before Breeze sees it. Install the local CPU preparation worker with `hamr setup --wash-only`. Hamr retains the original media and records what it selected. The lighter FastEnhancer profile is available for explicitly requested preparation comparisons. [Preparation and hardware choices](docs/USAGE.md#prepare-a-voice-reference)

Carl Sagan and HAL 9000 build on the references chosen in blind comparisons. Sagan adds a second excerpt from the Library of Congress recording. HAL adds a third film excerpt. Dr. Orpheus uses the same two turns with their background noise and music reduced. Existing books retain the reference they were made with. [Carl Sagan](docs/CAST.md#carl-sagan) · [HAL 9000](docs/CAST.md#hal-9000) · [Dr. Orpheus](docs/CAST.md#dr-orpheus)

The three voices have new introductions that let you hear them change register within a short scene. HAL shifts from courtesy to unease, Sagan from invitation to wonder, and Dr. Orpheus from theatrical command to sincerity. Play them with `hamr voice sample CHARACTER --play`.

Blind listening across all 45 cast voices identified 22 preferred cleaned references. Each of those voices has a freshly recorded introduction made from its selected reference. [Cast guide](docs/CAST.md)

### Expressive narration

- When a plain paragraph needs multiple speech requests, Hamr can give a short closing sentence some preceding context. It keeps complete sentences together and uses the same request limits.
- Direct attributions can convey a caught breath, an eager or shy whisper, or a delivery introduced by a colon.
- An attribution inside a quoted sentence can direct both spoken fragments, even with narrator sentences around the turn. The whole passage stays in one request.
- Dialogue can take its direction from a fuller attribution such as “the doctor replied firmly” or “she said, her voice barely audible.” Hamr uses the reporting clause to tie the delivery to the right speaker.
- If the same turn continues in a second complete quotation in the paragraph, Hamr sends both quotes and the intervening attribution together. This lets a whisper or another attributed delivery carry into the second line without adding an audio join.
- Adjacent quotations across two aligned native PDF lines can stay in one speech request. If a paragraph tag covers both, Hamr can continue the delivery across the wrap. For an untagged wrap, Breeze handles the passage in its usual reading voice.
- An authored sigh or cough between complete sentences can stay in the same request as the quotation's delivery and emphasis. The companion shows the spoken words beside the original marker.
- An author-marked pronoun can carry the stress in a spoken line. EPUB stylesheet italics and Markdown emphasis can supply that cue. The plan records the marked word and its source location.
- `hamr preview --compare` auditions named seeds, directions, and sampling settings on the same saved passage. It saves the alternate WAVs with exact request receipts and leaves the book intact.
- A source-bound document policy can keep the auditioned direction, guidance, and sampling for one exact passage. Repair reuses the neighboring takes.

These changes run in ordinary listening mode. See the [expressive narration guide](docs/USAGE.md#expressive-narration) for examples, settings, and how to refresh an older EPUB.

### Scanned PDF source checks

Hamr can recover an opening “I” that OCR read as “T” in a quotation. Two enlarged readings of the source line must agree on the correction and reproduce the surrounding words. The source inventory keeps both readings. To apply the check to an existing job, run `hamr repair JOB --reimport`, then `hamr resume JOB`.

# hamr 0.4.2

### Expressive narration for every supported input format

Hamr 0.4.1 enabled several directions in normal listening but skipped expressive PDF delivery. Other supported directions still required a separate flag. In 0.4.2 the ordinary `hamr open` path applies dialogue direction, authored sounds, and heading cadence to EPUB, searchable and scanned PDF, Markdown, and plain text. Scanned PDF uses the existing offline English OCR setup. A PDF cue can span adjacent source lines and keeps its original locations in the companion.

- **Tone and pace.** Reporting phrases and nearby speaker evidence can guide whispering, measured delivery, urgency, irony, reassurance, and other authored tones.
- **Changes within a passage.** Hamr can preserve delivery through an attribution, build or fade across a quotation, and emphasize a phrase the author identifies.
- **Authored sounds and transitions.** Explicit sounds, heading cadence, and gentle entrances are available in the ordinary workflow. [Complete cue and command guide](docs/USAGE.md#expressive-narration)

Save `hamr settings --performance off --mode study` for plain technical reading. Existing jobs keep their saved takes and instructions. To apply the current directions to an existing job, run `hamr repair JOB --performance auto`, then `hamr resume JOB`. [Commands and available directions](docs/USAGE.md#expressive-narration)

Contextual English readings and offline speech checking also run in the normal workflow. The status and published report now show the result of the offline speech check instead of leaving a completed check marked pending. Use the [front page](README.md#what-hamr-can-do) for the feature and command overview, the [verifier presets](docs/USAGE.md#speech-verifier-presets) for available speech checkers, and the [engine guide](docs/ENGINES.md) for hardware-specific results.

## hamr 0.4.1

### Expressive narration by default

New books in listening mode use clear cues in the prose to shape delivery. Hamr can whisper through an intervening attribution, carry a supported tone into the same speaker's next turn, build urgency, mark an author's chosen emphasis, and enter gently after a whisper. The complete passage stays together. The normal speech check looks for missing or changed words before publication.

Nigel's authored opening chuckle is also available automatically on Linux Vulkan F16. Save plain or technical delivery for new books with `hamr settings --performance off --mode study`. The setting can be overridden for an individual book, and existing jobs keep their saved delivery until revised. [How to use expressive narration](docs/USAGE.md#expressive-narration)

## hamr 0.4.0

### Expressive narration

Hamr uses cues in the prose to guide dialogue and quiet scenes. Automatic delivery supports authored leading sighs for Nigel Thornberry and Cave Johnson on Linux CPU Q8. On Linux Vulkan Q8, it supports trailing sighs and directly attributed shouts for both voices. Nigel can also perform an authored opening chuckle and read a quiet scene with restrained anticipation.

Additional delivery controls cover whispers across an attribution, emphasis on an author-specified phrase, growing urgency, and other authored directions. Matched listening and word checks cover these cases on selected passages. The ordinary book workflow has passed real chaptered publication tests with automatic delivery.

Speech checking keeps the take when a directed reading needs review. It reports an ambiguous vocalization at an authored cue separately from missing or changed words. [Delivery controls and commands](docs/USAGE.md#expressive-narration)

### Reading and recovery fixes

EPUB tables now read the first data row, use authored column labels, and carry image descriptions, equations and linked notes into the reading. Existing jobs can opt in with `hamr repair JOB --reimport --upgrade-rules`.

Speech checks now keep quantities with their units and negation with its place in the sentence. Setup selects the offline verifier by hardware. Fluid INT8 becomes the primary whole-book verifier on eligible Linux x86-64 hosts. The lighter Whisper pair remains available from `--asr-profile whisper`. `hamr transcribe` uses the active verifier to investigate saved speech or local audio. Automatic retakes of ordinary narration require matching evidence from two distinct models and keep their budget through interruption. Reimport preserves a selected retake when it can identify the same passage. [Verifier presets](docs/USAGE.md#speech-verifier-presets)

Setup verifies extracted runtime bytes against the pinned archive and accounts for downloads already on disk. Combined setup runs the requested checks before activating the speech profile. The queue records blocked jobs with a recovery action. New audiobook publications preserve literal text in WebVTT and decode the complete M4B before making it available.

If the offline speech checker is missing, Hamr prints a recovery command for the current checkout or installation and the same state directory. `setup --checks-only` can upgrade the verifier in an existing installation without an engine profile.

### Scanned and mixed PDFs

Hamr can now OCR a scan inset without replacing the surrounding native text. It reads simple two-column scans in column order, keeps the source positions of captions and recognized labels, and reuses completed OCR observations after an interruption. For English scanned PDFs, run `hamr setup --ocr-only` with Tesseract installed. Dense historical layouts still need broader qualification. [PDF and OCR guide](docs/USAGE.md#pdf-and-ocr)

`hamr status JOB` shows where the M4B will be written and whether a saved book is awaiting an automatic check or a particular source or listening review. Ordinary `hamr render` runs through speech checking and publication, as does `hamr resume`. If a recording needs listening, the status gives a command to export the first flagged passage. [Recovery and repair](docs/USAGE.md#recovery-and-repair)

An installed Linux build turned a two-page scan into a checked, playable 36.94-second M4B. The render reused the first OCR page after a controlled interruption, and the finished book verified after cleanup. Separate layout checks covered mixed pages and simple two-column reading order. The Linux suite for this update passed 771 tests with one Windows-only test skipped.

### Speech engine setup

`hamr setup` starts with one plain-language recommendation. `--choose` opens the advanced list. `--auto` accepts an eligible recommendation for scripted installs. The engine guide records the evidence and exact model recipes behind the choices. [Engine comparison and Windows setup](docs/ENGINES.md)

Hamr includes a Windows x64 installer and the pinned Hoppou Windows runtime. A native hosted runner installed the wheel, downloaded and checked CPU Q8, then rendered, checked and verified a chaptered M4B. Windows and Linux CPU Q8 recovered from forced exits with the original committed audio hashes. Both Windows M4Bs still verified after cleanup. Native Windows GPU rendering remains unqualified. CUDA and Apple candidates have their own qualification plans in the engine guide. [Windows trial](https://github.com/MimirLab/hamr/actions/runs/44863152453)

The Radeon comparison covers F16, stock Q8 and Q8 with original depth and codec tensors. Each produced a continuous take longer than 45 seconds. The engine guide records the measured time and word checks. Model placement and audible quality are separate checks.

### Natural English readings and document import

Document normalization introduced `faithful-13`. Markdown imports whole footnote definitions and retains reference locations. EPUB checks the protection method and the declared resource type before admitting font-only obfuscation. Its source inventory includes opaque embedded media. Plain text has a strict Unicode decoder with source line locations. [Document planning guide](docs/USAGE.md#check-how-a-document-will-be-read)

The planner preserves leading identifier zeros and decimal precision in supported readings. It records exact offsets in the input used for each typed rewrite. Known PDF nonpainting text objects can trigger an independent OCR observation. Conflicting text, unmapped glyphs and inaccessible content can hold a job before speech generation.

A two-paragraph Markdown note survived real synthesis and publication. A plain-text control retained its unaffected PCM through a targeted clock-reading repair and published after offline QA. Both M4Bs decoded with mpv. A hidden PDF text disagreement and a private-use glyph in plain text each held publication at source review. DOCX, HTML, general PDF table recognition and other adapters still need their own source and reading-order qualification.

Contextual reading runs in the default English narration path. Hamr uses nearby phrasing, table columns, explicit definitions and selected conventions. It can read $100 as “one hundred dollars,” distinguish an elapsed time from a clock reading, and preserve a command option in the companion while saying it aloud. A settings file can change cue lists, lexicon readings or weights without changing code. The plan records its candidates and their evidence. Ordinary ambiguity keeps its source wording. Strict mode and validated local reviewer replies are optional. The installed planner was exercised on 240 EPUB, Markdown and PDF cases. Selected natural readings also passed local speech checks and M4B playback. [Context settings and review](docs/USAGE.md#tune-readings-that-depend-on-context)

## hamr 0.3.0

[Install hamr and make a first book](README.md#epub-to-audiobook-in-three-commands). Run `man hamr` from the terminal for command help.

Setup now prepares offline speech checking alongside the chosen speech model. It shows the size and speed of asset transfers and checks that the models load. If your current installation already has a working engine, run `hamr setup --checks-only` after upgrading.

`hamr open DOCUMENT --voice cast:nigel-thornberry` renders, checks and assembles an M4B in one workflow. Resume continues that workflow after an interruption. Source and speech findings still hold publication. Progress and review state are also available through the JSON CLI.

## Checks

- Installed the wheel in a fresh user directory, used the direct command outside the source checkout, and verified section-1 lookup for `hamr` and the `audiobook` alias.
- Downloaded and verified both pinned recognition models, loaded them on CPU and started the F16 Vulkan engine from checked assets.
- Published a real two-chapter EPUB control after speech checks, then verified the chapters and decoded the M4B in mpv. A separate control with a speech disagreement stayed in review.
- Interrupted a Markdown render after a committed take and resumed it to publication. The retained take kept its original PCM checksum.
- Retook one EPUB passage, checked the new speech and published a second revision. Cleanup preserved both ready books.
- The source archive and wheel checks verify the public asset boundaries. The installer keeps existing saved jobs, voices and model pins.

The [profile guide](README.md#which-profile-should-i-choose) lists supported profiles and memory estimates. F16 long narration and Q8 short controls have prior rendering evidence on an RX 6800 XT. Cast introductions are the 45 approved offline playback previews. Breeze conditions on the separate original recordings and exact transcripts.

## Remaining qualification

Q6 and Q4 on Vulkan, Q8 with CPU text encoding, and CPU F16, Q6 and Q4 are selectable in setup. Render trials for these six profiles are pending. CPU Q8 passed short-book publication and recovery on Linux and native Windows. Its long-book timing and memory characterization are still open. The RAM ranges are planning estimates. CUDA and MLX are research entries that still need setup adapters. The [profile guide](README.md#which-profile-should-i-choose) distinguishes these states.

To test a profile, run a control in an isolated state directory. The following example uses Vulkan Q6.

```sh
trial=$(mktemp -d)
mkdir -p "$trial/output"
printf '%s\n' 'The fox waits beneath the old oak tree. Do not open the gate. Fifty-seven birds return at dawn, and four remain beside the river.' > "$trial/control.md"
hamr --home "$trial/state" doctor --json > "$trial/doctor.json"
hamr --home "$trial/state" setup --profile vulkan-q6 --json > "$trial/setup.json"
hamr --home "$trial/state" open "$trial/control.md" --voice cast:nigel-thornberry --output "$trial/output" --yes --json
```

Compare the whole spoken control to the exact planned text and an F16 control, including negation, numbers, voice detail, boundaries and nonverbal artifacts. Record elapsed generation time and sample peak process RSS, system RAM and GPU memory through model startup and speech; desktop usage and sampling interval belong with those measurements. Then qualify longer narration with at least two cast references, offline ASR and full listening. Inspect any held publication through the field guide's source/speech review workflow rather than bypassing it. Repeat on AMD, NVIDIA and Intel hardware before claiming broad compatibility or publishing benchmark rankings.

Synthetic controls, decoder checks and transcript comparisons cannot certify expressive delivery or exclude every audible defect. Full-book listening and broader difficult-document qualification continue separately. No hardware-stability claim follows from this release. Missing narration remains a publication hold; the engine does not silently skip failed takes.
