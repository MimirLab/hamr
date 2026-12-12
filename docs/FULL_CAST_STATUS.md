# Full Cast development foundation

Full Cast lives on `main`. Start with the [listening guide](../README.md#listen), [try an original scene](CAST.md#try-the-locksmith-scene) or [make a Full Cast book](../README.md#make-a-full-cast-book). This page describes the development build and the limits of the evidence behind it.

## Choose a starting point

| Your goal | Start here |
| --- | --- |
| See how the book divides between speakers | `hamr plan "My book.epub" --full-cast --cast-analysis code --json` uses source rules without a text model. |
| Design original actors from their biographies | After speech setup, run `hamr setup --cast-analysis`. [Enhanced analysis](CAST.md#review-uncertain-speakers-locally) uses separate local models for retrieval and interpretation. |
| Audition or replace a role | [Cast review](CAST.md#review-the-cast) connects the character, the voice reference and a rendered example. |
| Keep a familiar voice across a series | [Link an actor](CAST.md#carry-a-voice-into-another-book) for an exact voice match. A [series dossier](CAST.md#build-a-series-dossier) carries evidence from earlier appearances. |
| Direct a scene | [Ordinary performance](USAGE.md#expressive-narration) follows printed cues. [Selected acting objectives](#acting-and-storytelling) and [reviewed prompt banks](#variation-and-repeatability) require explicit preparation. |

## Included capabilities

| Area | Available foundation | Qualification boundary |
| --- | --- | --- |
| Attribution | Source-bound quotations, narration, thoughts, interface displays, local identities and continuation rules; exact-range reports, shared claims and current-build rechecks | Reviewed source ranges and preservation controls pass. Additional source review continues to find cases; a completed ticket cohort does not prove an error-free book. |
| Character evidence | Whole-book retrieval, linked series evidence, explicit voice and background cues, age and presentation scope | Explicit character evidence outranks artistic inference. A name remains a useful casting cue when stronger information is absent. |
| Creative casting | Character concepts, imaginative portraits, pronunciation and voice directions; retained writer and review history | Personality leads; anatomy modifies the character's voice. Compatible invention is welcome. Native model checks still miss some concept conflicts and sometimes reject compatible portraits. Those failed reviewer replacements are excluded. |
| Cast review and repair | Dedicated book cast review, exact sample/feedback binding, retained choices and later rejections, targeted recasting and passage replacement | Successful synthesis or transcript agreement does not establish good acting, accent or reference quality. Full-book listening remains necessary. |
| Series continuity | Reviewed role links, cited evidence across volumes and exact accepted voice reuse | Keep identity evidence separate from creative casting inventions; preserve independent people who share a name or description. |
| Rendering and recovery | Pinned local inference, cached references and takes, source-preserving repair, natural mastering and checked export | Existing accepted audio and earlier editions remain available. A private audition plan must not replace a newer complete book. |
| NVIDIA CUDA | Managed RTX 5090 BF16 setup, automatic selection when budgets fit, verified native device/request/PCM receipts and cold-start recovery | Normal automatic setup and subsequent reference speech have passed locally. This does not qualify other GPU models or guarantee artistic quality. |
| Windows portability | Windows runtime, installation and preview paths remain available for development | The original consolidation log had 14 failed runtime-contract checks masked by PowerShell. CI now propagates native command errors. The published dev184 hosted preview reports 15 failures, 114 passes and one skip; its Linux job passes with 6,512 checks and one skip. The changed count does not establish the cause of individual failures. Remaining failures include archive paths, profile defaults, source snapshots/newlines, encoding and document reading. Windows remains unqualified. |
| Vocal actions | Separate source performer and narrator ownership, semantic event kinds, exact witnesses and explicit synthetic request previews | Newly captured non-laugh actions remain pending execution qualification, including those with catalogue markers. Synthetic candidates never bind automatically. The existing laugh route and saved recordings remain compatible. |

## What we check

**A correct reader, a faithful character and a convincing performance are three different tests.** A passage can pass the first two and still sound wrong. Planning tests compare source words, speakers and unaffected passages. Voice tests need the actual model and a listener. A whole chapter can reveal a tiring delivery or a change of accent that a short reference hides.

### Speakers and returning roles

Approved Full Cast recordings can survive chapter-selection renumbering when their exact source occurrence and performance inputs remain unchanged. Adjacent narrated voice observations can also reach the existing character-evidence path with an independently established speaker. A bounded native model check passed extraction and review for a real observation and a temporary-voice control; full creative casting and audible realization of that cue still need qualification. Neither change installs a new book or replaces an accepted voice.

Scene-local nickname attribution can use its existing exact source proof with a retained generic production role. The role's other scenes and chosen voice remain available; an explicit source override still takes precedence. This addresses an actual difference between reduced research settings and a complete production roster.

Current character-evidence requests bind indefinite reporting labels to their existing source participants. Common phrases such as “one by one” cannot make an anonymous speaker the subject of someone else’s actions. This also guards semantic source linking. Earlier evidence requests remain readable; corrected evidence still needs model interpretation and audible casting review. The change adds no restriction on compatible creative invention.

The dev178 source update adds bounded named reporting-beat recovery and performer capture for standalone vocal actions after a completed report. Four complete planning replays match the independently qualified inputs; eleven source-only speaker corrections preserve saved-analysis ownership and both modes on a second book. The integrated cohort passed 2,396 relevant software checks, and nine earlier native bank requests retain their inputs. Captured vocal actions still require an execution recipe and listening qualification.

### Acting and storytelling

New recasts retain compatible earlier listener comments and prior recast requests through the existing creative path, with original review and voice bindings. Updated target feedback invalidates a stale preview. Literal character evidence and other actors remain separate; software input preservation is not a casting-quality verdict.

Selected character quotations can receive local acting objectives during explicit enhanced preparation through the existing managed scene stage. Exact source ownership and words stay fixed; an objective augments compatible physical delivery rather than erasing it. A missing or uncertain objective preserves the baseline. A bounded three-case model study and ordinary request transport passed their software/source checks, with one incorrect relationship explanation explicitly rejected. Audible acting and broader transfer remain unqualified.

Selected Narrator ranges can enter the existing managed scene interpretation during explicit enhanced preparation. Exact source ownership and witnesses bind a local storytelling objective while the narrator's voice and words remain fixed. Optional compatible style is distinct from literal source evidence; uncertain results preserve existing delivery. Opaque-control model checks and ordinary request transport have passed for the bounded initial cases. Listening and transfer remain pending.

Local vocal-action capture can follow an owned thought seam or an explicit named act inside a bounded physical-response clause, and can record standalone choking. Four complete book planning comparisons preserve the words, readers, roles and prior delivery candidates. These capture records retain their performer and source witnesses while waiting for qualified execution; their reporting prose stays with the narrator.

### Variation and repeatability

The subsequent performance work adds [reviewed prompt banks](PERFORMANCE_PROMPT_BANKS.md), source-span directions with an expected reader, and capture of more explicitly named vocal actions. Banks preserve seeded choices and separate actors, intended states, event kinds and backends. Nine normal-path native requests have device/request/PCM evidence; this is not a general acting-quality qualification. An earlier combined source and performance regression cohort passed 2,265 checks. Existing selections and the installed books stay separate from research publication.

Variants can now retain a reviewed native seed while occurrence seeds vary the chosen method. Explicit resampling remains possible and records that it left the reviewed seed. Exact reviewed vocal actions retain their captured physical qualifiers. These changes preserve existing requests for banks that do not select a reviewed seed; they do not establish quality for arbitrary words, seeds or characters.

Banks can also opt into a verified recipe scope for the pinned Linux CUDA adapter, allowing the same reviewed methods to follow equivalent installations without treating folder paths as a new renderer. The original review backend and actual generation producer remain separate. Legacy banks and saved selections retain their previous contract. Software transport checks preserve seven actual reviewed request parameter sets and nine earlier native bank requests; these checks produce no new audio or acting verdict.

### Speech review

Lexical review also preserves quotation-internal hesitation sounds when an ASR spelling differs. A cached replay of 277 actual recordings resolves one spelling-only review row while preserving the other flags, source, voices and audio. This does not establish the hesitation's duration or acting.

## Continuing work

Character understanding and the resulting audio remain the primary targets. Further work must address missed or distorted temperament, accent, age, physical form and expressive intent using actual model output and listening. Software regressions and transcripts establish their narrower contracts only.

The original Linux consolidation run passed 6,256 tests with one platform skip. The later published dev181 run passed 6,445 tests with one skip and its archive checks. These counts describe their exact revisions, not new candidate changes or acting quality. The outstanding Windows cases include CRLF/source-span handling in document readers, default text encoding, flat ODF intake and an unsafe-archive-path fixture. Preserve their failing evidence and repair them before claiming Windows qualification; these are deferred portability work, separate from vocal-performance research.

Pain, pleasure, alarm, laughter and crying comparisons continue with retained checkpoints and individual listener verdicts. Some exact takes work while other seeds or characters produce a different affect; held-out speech and joined-scene review remain necessary. Private inputs, recordings, books and listener data are not shipped in this repository. No general CUDA vocal-event capability is enabled by this consolidation. A source verb, a marker spelling and a convincing acoustic performance remain separate pieces of evidence.

Use the [casting quality target](CASTING_QUALITY.md), [operator guide](../src/audiobook/agent_guide.md) and [cast guide](CAST.md) for the maintained contracts. Keep improvements in the shared engine and qualify them across characters and books while continuing to deliver complete books for review.

The December 2026 consolidation brought Full Cast onto `main`. The older `dev/full-cast-*` branches are historical snapshots. [Release history](../RELEASE.md)
