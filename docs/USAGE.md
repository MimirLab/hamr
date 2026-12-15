# Using hamr

[Studio](#open-hamr-studio) · [First book](#make-your-first-book) · [Full Cast](#choose-a-cast) · [Document formats](INTAKE.md#source-readers) · [Expression](#expressive-narration) · [Review](#review-saved-speech) · [Repairs](#recovery-and-repair)

## Open HAMR Studio

After [installing hamr](../README.md#install-on-linux), run `hamr studio`. Leave the terminal open. Use `hamr studio --no-browser` to print the private address without opening a tab. The address works only on this computer and changes each time you launch. Press Ctrl+C in the terminal to close the studio after work finishes.

On the bookshelf, open **The Lantern at the Ford** by selecting the title. Choose a line in **Overview**, then switch between **Expressive** and **Plain reading** to hear the same moment two ways. Both recordings use Nigel Thornberry. **Meet the cast** shows imagined character directions for the story. You can try the sample, hear voice introductions and preview a reading plan without installing speech models.

Use the stars in **Voices** to build a **Shortlist**. You can compare the introductions and find the starred voices at the top of both narrator and casting menus. The shortlist and unsaved draft stay in the open tab until you reload or close it.

1. Choose **New book**. Drop in a single EPUB, PDF, DOCX, ODT, RTF, FB2, HTML, Markdown, text or single-file JATS article (including XML and NXML) up to 256 MB, or paste a story and give it a title. Use [the command line](INTAKE.md) for larger books, folders and multi-file projects.
2. Pick a narrator and listen. **Browse voices** lets you try other narrators while keeping the draft in this tab. Choose **Resume draft** to pick it up again or **Cancel** to discard it. For one voice throughout, choose **One narrator**. For a speaking cast, choose **Full Cast**. Manual casting starts with the narrator reading every part. With local analysis configured, you can also choose **Design original voices**. **System** offers optional local analysis for designing original voices.
3. **Preview reading plan** gives an initial estimate and highlights source issues. **Add to queue** saves the original and reading plan. Enhanced analysis can revise the initial cast at this step. A separately running queue worker can pick up the book.
4. On **Cast**, choose a role, read its source passage and listen to its saved voice if available. **Edit casting** lets you audition a replacement voice and preview affected passages before you apply a change. A brief records direction. Changing a brief alone does not replace the voice. The full editor lets you correct speakers, review references and request a recast.
5. Choose **Create audiobook** in **Overview** to record and check the book. Follow **System** for first-time speech setup. Downloads and recording require explicit confirmation. Open **Jobs** to see the last saved checkpoint. After an interruption, open the book and choose **Resume recording**.
6. Pick a chapter in **Overview** to go to its first passage in **Performance**. **Play through this page** plays the available takes in order from the one you select. It stops at the end of the visible results page.
7. **Review** links to the detailed listening tools. Use **Editions** to save the finished M4B or play it in a browser that supports AAC in MP4. The companion and source stay in the displayed edition folder.

Switch between **List** and **Covers** or search the shelf by title, author, series, topic, publication identifier, narrator or recording status. [Artwork and publication details](#artwork-and-publication-details) explains how to identify an edition and choose a cover.

Studio uses the same state directory as the command line. Use `hamr --home DIRECTORY studio` to choose another library. The Series screen browses registered volumes. Use [series commands](CAST.md#build-a-series-dossier) to register books and link characters.

### Following a recording

While Studio is idle, twelve animals take shape among the stars above the lake. The order changes after each round. During import, matching and recording, the same animals cross the sky in gold, taking a different path with each visit. A sound wave follows every third animal. The listener tilts its head and blinks during playback and review.

The waterfront changes every 90 seconds, dissolving over 12 seconds between the village, a fairy-tale castle, a gaslit mystery town and a science-fiction observatory. Each has its own boat and reflections. The paintings live in Studio and the cycle runs independently of your book. Watch the smoke above the roofs and the waterfall on the left. Small visitors appear more often in the animation preview.

In **System → Studio motion → Preview animation**, switch between **Night sky** and **Recording**. Choose **Next setting** to visit a different shore. Under **Jump to…**, choose a spirit or try **Around the lake** to see a detail like the shooting star or the elusive lake serpent. Pause before choosing to inspect a moment up close. **Next shape** steps through the spirits. You can also use **Jump to…** to browse still illustrations with reduced motion enabled. Previewing leaves recording jobs and their checkpoint messages alone. **End preview** returns the banner to the library’s current state. Studio remembers your motion preference in this browser and shows still artwork when your device requests reduced motion.

During recording the progress bar counts saved passages. A separate label shows the age of the latest checkpoint. When no new checkpoint has arrived for two minutes, Studio stops the animation and shows **No recent checkpoint**. Long passages and final assembly can take time. Check **Jobs** before deciding whether to resume. The sound wave is decorative.

### Artwork and publication details

Studio starts with the document’s own details and embedded cover. It can use headings, bylines, a short excerpt and a distinctive binding even when the book has never been published. Open **Overview → Edit** to correct details. Studio prefers your edits and the document’s own synopsis or abstract. If those are missing, a confirmed publication can supply a short description from Open Library, OpenAlex or Crossref. Follow the credit to the public record. If there is no description, Studio labels the opening passage as an excerpt. Online descriptions stay in Studio, separate from the script, casting and audiobook tags. Manual edits survive refreshes. Use **Reset edits** to return to the source and matching results.

On your first import, choose whether to use online matching for this library. You can change this in **System → Artwork & metadata**. Leave it off for offline use. **Keep this document private** excludes a file from online matching. Pasted text starts private. A book’s **Sources & privacy** panel controls its individual setting.

With matching enabled, Studio looks for an ISBN, DOI or a title and author with a publication imprint. It sends those search terms to the enabled providers. Open Library supplies book records and covers. OpenAlex and Crossref supply research metadata. For a matched book, Studio can use public work and image identifiers with Wikidata, Wikimedia Commons and supported fan wikis. It compares public character names to roles on your computer. It never sends manuscript passages, private character records or audio. An optional OpenAlex key is stored locally in this library’s Studio settings.

- **Identify book** lets you enter public search terms yourself, select an edition or dismiss a mismatch. Try a specific ISBN or DOI when a title has several matches.
- **Choose cover** lets you choose another image, upload one, return to the embedded cover or use a designed binding. The binding is a Studio decoration. Choosing it removes the cover from the proposed audiobook tags.
- **Cast → Choose portrait** previews each picture as it appears in the cast. Tall images start at the top. Select **Adjust crop** to tap a point on the original, drag the portrait or use the sliders. **Apply crop** keeps the original available. Select **Use initials** to hide the picture. Artist and provider details appear with the image when available. Pictures never influence character identity, biography, voice direction or dialogue.
- **System → Refresh library artwork and metadata** checks existing books in the background. Work runs while Studio is open. If a provider is unavailable, keep listening and retry later. Turning off matching leaves saved artwork available.
- **Local AI synopses and topics** uses the configured local analysis model for unmatched documents. The model reads an opening excerpt. Review the result in Overview. This setting works independently of online matching.

Studio changes stay in your library until you choose **Editions → Apply to audiobook**. Review the proposed title, authors, series, volume and cover. Select only the changes you want and confirm that you may use a chosen image. For a finished book, Studio verifies the previous edition and recordings before copying the audio into a new edition. It checks the new tags and audio packets, keeps the old folder and records cover credits in the new report. Keep Studio and any queue worker on the same build when using custom covers.

## Make your first book

[Install hamr](../README.md#install-on-linux), then run these commands with a terminal. Replace the EPUB path with your file. PDF, Markdown and plain-text files work with the same command.

```sh
hamr setup
hamr voice sample nigel-thornberry --play
hamr open "$HOME/Downloads/Ravens in Winter.epub" --voice cast:nigel-thornberry
```

Accept the suggested profile during setup and enter `y` after checking the book plan. The second command is an optional listening sample. Once the narration passes its checks, hamr prints the job ID and M4B path. The folder under `~/Audiobooks` also contains the original source, a timed companion and a report. Use `hamr play JOB` to listen or `hamr resume JOB` to continue an interrupted book.

## What runs automatically

| Feature | Where to see it |
| --- | --- |
| **Tone and performance** | Ordinary listening follows speaker and scene cues, including whispers, restraint, urgency, distress, and authored sounds. Works in EPUB, PDF, Markdown, and text. [Expressive narration](#expressive-narration) |
| **Contextual readings** | Nearby words and document structure guide the reading of dates, abbreviations, amounts, and similar text. `hamr plan DOCUMENT --json` shows the selection and its evidence. [Contextual readings](#tune-readings-that-depend-on-context) |
| **Scanned and mixed PDF** | With the English OCR assets installed, `hamr open` reads scanned pages and supported scan regions. `hamr doctor` reports OCR readiness. [PDF and OCR](#pdf-and-ocr) |
| **Offline speech checks** | `hamr open` checks speech before publishing. `hamr status JOB --json` reports which verifier ran and whether the check passed. [Speech verifier presets](#speech-verifier-presets) |

## Choose a cast

For one narrator, pick a voice with `--voice`. For an ensemble, add `--full-cast`. The narrator keeps the prose, including tags such as *she asked*, while characters perform their dialogue. You can [see a small plan](CAST.md#try-the-locksmith-scene) before installing any models.

| I want to… | Where to start |
| --- | --- |
| See how the source assigns dialogue | `hamr plan DOCUMENT --full-cast --cast-analysis code --json` |
| Have local models develop biographies and design actors | [Set up enhanced casting and make a book](../README.md#make-a-full-cast-book) |
| See the evidence behind an actor | `hamr cast dossier JOB` can reveal details from later chapters. |
| Correct a speaker, audition a character or request a recast | [Open the book’s cast review](CAST.md#review-the-cast) with `hamr cast review JOB --serve`. |
| Check a recording flagged for missing or changed words | [Open speech review](#review-saved-speech) with `hamr review JOB --serve`. |
| Reuse a voice in the next book | [Link series actor](CAST.md#carry-a-voice-into-another-book) preserves the selected reference and transcript. |

## Install and setup

The [installation commands](../README.md#install-on-linux) build and install the app for your account. Run `hamr --version` and `man hamr` to check discovery. The installer uses locked dependencies. A source checkout can also run `uv run hamr` from the project directory. The installer accepts `./install.sh APP_DIRECTORY COMMAND_DIRECTORY` for a separate installation. Set `HAMR_MAN_DIR` to choose its manual hierarchy, then use `man -M "$HAMR_MAN_DIR" hamr` if needed.

Use [the profile guide](../README.md#which-profile-should-i-choose) if you need a different speech engine. Setup selects the offline speech verifier separately. It keeps verified partial downloads for retry. `--cache DIRECTORY` accepts verified engine files by filename and checker files in `base.en/`, `small.en/`, and `fluid-int8/`. Run `hamr setup --checks-only` after upgrading an installation that already has a working engine. Use `--engine-only` when configuring speech generation for a separate manual QA workflow.

```sh
hamr doctor
hamr setup --profile vulkan-q8
hamr profiles --json
```

Backend profiles choose model precision and execution hardware. A saved listening profile chooses document reading rules. For example, save `hamr profile technical --mode study`, then apply it with `hamr plan book.epub --profile technical`.

Fresh installs use `~/.local/share/hamr` for jobs, models and cache. Prepend `--home PATH` before the command or set `HAMR_HOME` to use an isolated state directory on a local filesystem. Upgrades retain owned legacy state and pinned paths. Keep the installed environment fixed during rendering and upgrade at a stopped checkpoint.

Commands and jobs use owned scratch storage under the selected state's `runtime/scratch/`, including child-process temporary files. Scratch is removed on success or failure; startup removes marked scratch whose owner has exited. Finished takes, job records and reusable assets are separate. A small or unwritable system `/tmp` does not choose Hamr's working storage. Disk budgets apply to the filesystem holding the relevant file.

To upgrade an existing checkout, run the following from that checkout.

```sh
git pull --ff-only
uv build --wheel
./install.sh
hamr --version
hamr setup --checks-only
```

If you use the checkout directly, `git pull --ff-only` followed by `uv run hamr setup --checks-only` updates the checkout and installs its speech checker. Repeat your original book command afterward. Keep the same `--home` before the subcommand if you use custom state. The recovery command Hamr prints includes the exact state directory and keeps checkout commands in their checkout.

## EPUB listening and image descriptions

Listen mode sends EPUB copyright pages, contents, bibliographies, credits and publisher signup pages to the existing companion. It uses authored section types, navigation landmarks and conventional headings. Forewords, introductions, prologues and other narrative sections remain spoken. Use study mode when you want reference sections included.

For an older saved book, use `hamr repair JOB --reimport --upgrade-rules`, inspect the revised plan, then resume. Existing recordings whose requests remain identical can be reused; changed readings need replacement audio.

Generic image labels such as “page break”, “Images”, “photo” and “divider” are decorative. Section-break images create a pause, including repeated unnamed ornaments between paragraphs. Meaningful descriptions such as “Map of Somerset cheese dairies” remain spoken. The JSON plan's `review_groups` lists speakable image descriptions with their source resource and occurrences.

To silence one resource for a particular book, use its exact `image_resource` from the plan in a source-bound document policy:

```json
{"document":{"source_sha256":"SOURCE_SHA256","silenced_images":["Images/map.jpg"]}}
```

Pass that file to `hamr plan BOOK --document-policy POLICY.json`, or to `hamr repair JOB --document-policy POLICY.json` before resuming. This affects only that resource's description; neighboring prose and other images remain intact.

Speech comparison normalizes supported British/American spellings, including productive verb inflections and prefixes, `-our` forms and learnt/learned. Exact compound joins and splits use recovered neighboring words; source-bound title alternatives keep their existing independent readback checks. Saint/St and other ambiguous abbreviations still need context. Missing clauses, negation and changed values remain separate findings. Likely early stops, including short prefixes at opening quotes or brackets, enter the existing bounded retake process when independently corroborated. A repeatedly omitted bracketed aside first gets a new seed, then comma boundaries in the second request. The source text and spoken words remain intact. After the retry budget runs out, Hamr can export with unresolved alerts.

In `hamr review JOB --serve`, repeated short substitutions have a group card with sample playback and **Accept all**. Sample the pronunciation before accepting the group. The JSON/Markdown review includes the same exact group ID and CLI command:

```sh
hamr review JOB --accept-group GROUP --expect-revision REVISION --reason 'Listened to samples; the name was pronounced correctly'
```

Groups combine the same expected word across recognizer variants, even when a passage has several edits. Accepting a group records only those exact word sites on the checked recordings. A passage stays pending until every remaining edit is accepted. Missing words, numbers and open listening findings cannot be cleared by accepting a name. Decisions survive comparison-only rechecks and are not transferred to replacement audio. Use a source-bound pronunciation alias when you deliberately want to change a book's chosen spoken form; a global phonetic match must not silently interchange different names or words.

A standalone abbreviated year span such as `1901–74` reads as `1901 to 1974` in new reading revisions. Embedded prose and measurements are left literal. A recognized duplicated source function word or comparator, such as `into into` or `less than less than`, can be spoken once without requiring a stutter; raw source and transcripts remain available.

Acceptance is bound to every current recording in that group. A changed member, recording or revision requires a fresh review. Truncations, changed numbers and other disagreements stay pending. To apply updated comparison rules to existing recordings, run `hamr qa JOB --recheck`; this does not synthesize speech.

## Everyday commands

```sh
hamr plan 'My book.epub' --json
# Correct a new reference transcript before saving it:
hamr voice design narrator --transcript-file reference.txt --description 'A calm clear English narrator'
# Or supply a clean 2–30 second recording and its exact transcript:
hamr voice clone my-voice --reference clean.wav --transcript-file exact.txt
mkdir -p ~/Audiobooks
hamr open 'My book.epub' --voice narrator --output ~/Audiobooks
# A saved narrator is selected by default; a clean EPUB takes one confirmation.
# Headless: no prompts, explicit approved defaults:
hamr open 'My book.epub' --yes --voice narrator --output ~/Audiobooks --json
# Queue without rendering, then let an owned detached worker finish it:
hamr queue 'Project report.md' --mode procedure --output ~/Audiobooks --json
hamr worker --once --detach
hamr status --json
hamr show JOB --content
hamr preview JOB --utterance u00003 --play
hamr resume JOB
hamr play JOB
```

Listen mode preserves claims and qualifiers, speaks tables with explicit headers, and inserts linked notes beside their claim. Short displayed commands that complete an explicit either-or sentence read inline. Standalone code stays in the companion. Study mode also speaks reference sections. Procedure mode speaks literal blocks. Explicit category choices override mode defaults. These deterministic modes do not summarize or infer content. Exact-heading section policies are available. When a scanned PDF has a corroborated bibliography heading and matching citation structure on consecutive pages, listen mode keeps those references in the companion. Use `--references speak` to include them in speech.

For EPUBs, `--references companion` also keeps identified bibliography entries in Notes and inline citation details out of the speech. Explanatory prose stays in the reading, including the text of linked notes. A name and a year in parentheses can describe an event, product or game statistic. Hamr keeps that wording audible unless it has stronger citation evidence such as a bibliography link, a page label or a group of references introduced by “see”. A reference repair rebuilds linked notes from saved text and markup when available. Check the intended reading with `hamr show JOB --passage ID`. A saved book can switch with `hamr repair JOB --references companion` or `hamr repair JOB --references speak`. Resume to reuse matching recordings. For an older EPUB extraction without the original citation markup, add `--reimport` to read the saved source again.

Use `--notes after_paragraph|inline|companion` to control linked notes. `--chapters '5,2-3,2'` selects chapters 2, 3 and 5 in source order. Use `hamr repair JOB --chapters all` to restore the complete selection.

### Check how a document will be read

Run `hamr plan DOCUMENT --json` before speech setup to inspect the source decisions, planned utterances and review locations. Use the source block IDs to trace a planned passage back to its extraction and any review finding. The command runs without synthesis. The plan keeps the extracted `source` and final `spoken` text separately and identifies the rule revision used. When a plain paragraph needs two requests, Hamr can move a complete sentence across the split so the final sentence keeps some preceding context.

- Markdown note definitions can contain several paragraphs or list items. A code span containing a note marker stays literal. Missing, duplicate and nested note targets need review when selected for speech.
- Plain `.txt` files accept UTF-8 or BOM-marked UTF-16/UTF-32. Blank lines separate paragraphs. The source locations retain exact decoded lines and line endings. Convert files from other encodings before opening them.
- EPUB can read the text of a book that uses the standard font-obfuscation method on declared fonts. Its inventory records the affected resources. Hamr uses the EPUB navigation target to give its matching chapter heading a separate spoken passage and keeps the number with the title when the heading fits in one request. Embedded media that needs an accessible reading appears in source review. [EPUB 3.3 font obfuscation](https://www.w3.org/TR/epub-33/#sec-obfuscation)
- PDF text objects declared invisible or clip-only can trigger visual OCR, even on pages without raster images. The plan retains conflicting observations for review. Private-use and unmapped characters in a selected reading also need review. Complex layouts and vector-only labels still need separate source checks.
- Supported explicit readings include `Room 007`, `Departure 08:05`, `0.080`, `mL` and `°C` or `°F` after a number. At the start of a copyright notice, Hamr reads the copyright mark as “Copyright” and preserves the printed year and owner. An authored copyright heading gets its own phrase before the notice. A bare `$` is read as a symbol without assigning a country. Numeric dates without a locale cue retain their written field order.

In a decision’s `normalization.edits`, the input and output ranges use half-open Unicode code-point offsets. Read input offsets against `source` when `input_basis` is `block_source`. When earlier processing changed the text, use the included `normalization.input`. Output offsets point into `spoken`. These mappings cover the new typed readings. Other transformations have their own provenance, such as note links, PDF locations and abbreviation evidence.

Reading 595 recognizes more travel times in prose, including “Leave Oxford by the 11:15,” and reads “2-3 hours” as “two to three hours” in a duration. Technical settings and evidence of arithmetic, scores or references keep their own readings.

A matching Project Gutenberg sign-off can span lines in plain text. On native PDF pages Hamr also checks the title, byline, paired markers and license before keeping a publisher wrapper in the companion. A scanned running head with a damaged page number needs matching margin positions, an alternating page sequence and a separate heading on that page. Check the first and last spoken passages when reviewing an import.

For an existing job, use `hamr repair JOB --upgrade-rules` to opt into the new spoken rules. Add `--reimport` to pick up importer fixes from the original snapshot. Examine the new review state with `hamr show JOB --content` before resuming.

<a name="audition-dialogue-delivery"></a>

### Expressive narration

| What Hamr can direct | What triggers it |
| --- | --- |
| Speaking softly, muttering, whispering, shouting, or using deliberate pacing | An attributed reporting phrase such as “she answered quietly,” “he muttered,” or “Ada said slowly.” Nearby descriptions can also establish how the speaker delivered the line. |
| A clear, immediate warning | The narrator names the speaker and the hazard. The same speaker follows with an attributed precaution about that hazard in the next paragraph. |
| Surprise, reassurance, irony, amusement, affection, or distress | Clear attribution or local speaker evidence. An identifiable speaker change or conflicting evidence limits carryover. |
| Growing urgency, fading delivery, or emphasis on a specific phrase | An authored change over multiple sentences, or a unique quoted phrase the author explicitly singles out. |
| Sighs, chuckles, sobs and other nonverbal sounds | An explicit marker associated with a dialogue turn. |
| Heading cadence and technical articulation | Heading structure, or a complete table or equation in study or procedure mode. |

An attribution inside a quoted sentence can direct both parts of the same turn. In “We will,” she whispered, “stay until dawn,” the quoted words share the whisper and the words around and between them stay in the narrator voice. Hamr can send the entire paragraph in one request when the surrounding sentences and the quoted turn fit.

Hamr can give Breeze a delivery instruction for clearly attributed dialogue and for prose with a clear local cue. “She lowered her voice” can soften the same speaker’s next line, as can “he said, in a hushed tone.” An explicit phrase such as “she lowered her voice to a whisper” asks for a whisper. Two details can support a direction together, as when a character leans closer and their words become barely audible. Competing directions leave the reading plain. Additional delivery controls recognize reporting verbs before the speaker as well, as in “whispered Alice.” A quiet scene requires corroborating details, such as a silent room and a character holding their breath. The plan records the source spans and delivery cues behind a decision. Hamr requires an explicit authored marker to perform a sound.

Authored sounds include sighs, laughter, chuckles, gasps, coughs, throat clearing, groans, sniffles, lip smacks, hiccups, sneezes, and sobs. Hamr attaches a sound to an identifiable dialogue turn. A written laugh at the start of an eligible line calls for a short chuckle. Clearly attributed dialogue can also carry delivery such as whispering, urgency, restraint, irony, or distress. These cues apply in listening mode to EPUB, searchable and scanned PDF, Markdown, and plain text. Scanned pages first need local English OCR. Hamr keeps each affected utterance intact and preserves the original wording in the companion.

**Expressive delivery** is on in normal listening mode. On the built-in Breeze profiles, Hamr can direct clearly attributed dialogue, let a named speaker carry a supported tone into the next turn, and shape a gentle entrance after a whisper. It applies the instruction to the complete passage, keeping the narrator's attribution and the words on both sides of an interruption. It reads conflicting and uncertain cues plainly. PDF line breaks can split a cue across source fragments. The plan records the original PDF blocks and spans for those cues.

When a speaker stops mid-word and the next line repeats the fragment as a name, Hamr can use the name spelling to guide pronunciation on both sides of the exchange. The companion uses the original spelling. The book's `report.json` records these occurrences under `fragment_echoes`.

With a compatible frame-guidance backend, Hamr can also direct an explicitly whispered quotation inside a longer passage. When a second quote continues the same turn, a backend with multiple guidance windows can keep the reporting words between the quotes in the narrator's voice. Hamr measures the first reading with the installed offline speech checkers and verifies the timing on the directed take. If timing adjustments cycle and one quotation ends just past its scheduled interval, Hamr can try one short taper that fits before the reporting words. If two checkers agree on the words but disagree slightly at the first measured exit, Hamr can measure one alternate reading before trying direction. The resulting take must pass the independent timing checks. The exact source spelling of a known abbreviation can help a timing checker align the passage. Speech QA receives the original transcript, including any added words. Uncertain timing uses the ordinary reading. The entire passage stays in one request for each take. Completed trials survive interruption, and the finished book's `report.json` records the decision under `quote_timing`.

The quotation can also open the passage. Hamr verifies the beginning against the first spoken words and measures the whisper against the following narration. When it cannot verify the words, timing, or a quieter delivery, it uses the ordinary whole-passage reading.
Hamr can use that ordinary recording to estimate the quote's timing, then reuse it if the directed readings fail verification.

After a timed whisper, Hamr checks the return to the narrator on phrases such as “she whispered.” When that phrase comes out weak, Hamr compares it with the same words in an ordinary take of the passage. If both speech checkers confirm a substantial local drop, Hamr tries another reading. Naturally quiet narration can pass the comparison. The take's `quote_timing` report records the comparison when Hamr makes it.

The timing check can recognize spellings the book compiler already expanded, such as “Dr.” and “Doctor” at the same place in the passage. When the two timing checks disagree, an installed Fluid checker can corroborate the complete wording and the location of the disputed quote. The Whisper profile uses the existing pair of lower-memory checks.

“Wait for the lantern,” she whispered. “The latch is still closed.” When the same turn continues in a second complete quotation within the paragraph, Hamr can keep both lines in one Breeze request. The narrator reads the attribution and any trailing narration in the usual voice. The plan records both quotation spans.

On a searchable PDF these quotations can sit on separate printed lines. Hamr can keep adjacent aligned lines together for speech. A shared authored paragraph tag lets the delivery carry across both quotations. With only line geometry, Breeze reads the combined passage in its usual voice. The companion retains both source locations. Use `hamr repair JOB --reimport --performance auto` to check an older PDF for paragraph tags.

Phrases such as “she answered quietly” and “he said slowly” can shape the quoted line even when a short sentence of narration shares the paragraph. A description that clearly refers back to the speaker's voice can also guide the line just spoken. Hamr asks Breeze to read the surrounding narration in its usual voice.

Reporting phrases also distinguish firm emphasis and calm delivery. “Ada replied firmly” and “said Ada firmly” describe the same delivery. “Answered quickly” can refer to the timing of a reply, so Hamr leaves its pace to Breeze. The plan shows which words supported each direction.

Full Cast can give stronger projection to an attached shriek or a recalled outburst when the source establishes who speaks the quoted line. The direction applies to that turn and the reporting prose keeps its narrator voice.

When a named speaker is still out of breath and the next quoted turn is interrupted by an attached gasp, Full Cast can direct the speaker to take short, urgent breaths. It keeps the reporting clause with the narrator.

Both quoted halves of that interrupted statement can use the named speaker when the immediate breathlessness and attached reporting clause agree. Conflicting explicit speaker assignments stay protected.

When the same source explicitly describes hyperventilation, the direction asks for a tight, shaky opening and short breaths between phrases in the speaker's existing voice. The direction applies to the quoted words beside the attached gasp.

When a character recoils and shouts a short order, Full Cast can attribute it to that character if their own followers immediately carry it out. The surrounding actions and the reporting clause stay with the narrator.

A separately styled reaction to a game health alert can use the character’s voice when the display names its recipient and the surrounding prose follows that person from seeing the alert to checking their injury. The alert keeps its configured reading voice.

Full Cast also records wordless actions such as “Mira sobbed” or “Jon gasped” with the named performer. The reporting sentence keeps its narrator reading. The action records its event type, source span, and surrounding sentence so the delivery can distinguish pain, relief, pleasure, or another emotional context. An unbound pronoun, a figurative sound, or an ambiguous “cried” tag does not establish a new vocal performer.

An explicitly named “let out” action also retains supported physical descriptions such as a long, slow sigh or a choked gasp. A directly following fragment that states the same action's emotional intent can accompany it, including simultaneously stated feelings. These source qualifiers have their own exact spans and checksums. They inform the performance direction while the descriptive words remain Narrator's reading; they do not qualify an acoustic recipe.

Reviewed semantic event names can use lowercase words joined by underscores, such as `spectral_wail`, independently of registered synthesis markers. Named bellows, howls, grunts, growls and screeches also retain their source performer. An event without a registered marker remains pending execution mapping.

A reviewed action can be supplied in `document.performance.vocal_reactions`. Each entry selects a `speaker` from the book’s cast, a supported `kind`, and a `source` containing the raw `block`, `start`, `end`, and `sha256`. Optional `witnesses` use the same source-span format to retain the actor and emotional context; `instruction` carries the reviewed performance direction. Source checksums, edition binding, and a unique narrated occurrence must match. This supports a witnessed action such as “She sobbed” without guessing its owner from a pronoun. Narrator delivery directions remain in `passage_instructions`. An action with no registered synthesis marker stays captured with `execution_state=awaiting_mapping`. Planned actions need execution and listening qualification before they establish the audible result.

When several directions work, [performance prompt banks](PERFORMANCE_PROMPT_BANKS.md) can vary them by saved seed while retaining the character and intended state. An explicit reviewed bank can supply the execution of a source vocal action, including its synthetic sound. Bank selections are frozen in the saved request and remain separate from unqualified candidate previews.

Newly captured non-laugh actions stay `awaiting_qualification` when a catalogue marker exists, or `awaiting_mapping` when it does not. Marker availability alone does not add a synthesized event to the book. Exact source/context and the existing laugh route remain available; explicit research previews can assess a proposed execution separately.

An action can also propose `candidate_synthesis: {"text": "GAHHHH", "origin": "synthetic_nonlinguistic"}` alongside an explicit instruction. This is a synthetic performance hypothesis, kept separately from the book words and marked unqualified. It does not bind automatically, even when the event also has a named marker. Research callers can inspect its text and direction through `performance.request(unit, candidate=True)` and obtain a distinct identity through `performance.request_identity(unit, candidate=True)`. Neither call renders audio or qualifies the result. Speech through pain retains its original spoken text and delivery instruction; a standalone pain cry remains a separate action with its own actor and source scope.

The same rules recognize locally attached speaker descriptions, such as “whispered the night watchman,” “the doctor replied firmly,” and “her brother answered quietly.” Those descriptions identify the turn being directed.

Voice descriptions attached to the reporting clause can also direct one quotation. “She said, her voice barely audible” asks for softer speech when the possessive refers to the same speaker. An introduction such as “She said, in a whisper:” directs the quotation that follows. Hamr records the reporting verb, voice description and quoted span together.

A written sigh or cough can also fall between two complete sentences in one attributed quotation. For example, in “The last box is empty. [sigh] At least we found the key,” she said, Hamr sends one continuous speech request and asks Breeze to place the sigh at the marked sentence break.

If the same quotation is whispered, Hamr can keep the whisper and the authored sound in that request. It can also carry one unambiguous author-marked stress. The plan records the attribution, the marked sound, and the emphasized word separately. The sound marker tells Breeze where to act and is omitted from the expected spoken words.

An attribution can specify both delivery and emotion. “She whispered eagerly” asks for a whisper with a little anticipation. “She whispered angrily” keeps the line quiet and gives it restrained anger. Hamr can connect longer speaker descriptions such as “the tall man with a scar” to the same reporting clause. If the attribution interrupts one continuous turn, both quoted parts share the delivery and the attribution uses the usual narrator voice.

Full Cast can follow a speaker through an action before the quote. In “Mary gave John the key, and then said,” Mary speaks and the narrator reads the action. In “Mary gave John the key, and John answered,” the explicit change of subject gives the quote to John.

A short narrator aside can also sit inside an actor's unfinished sentence. In “I haven’t seen them—” (he counted on his fingers) “five days,” Hamr can perform the thought together and restore the narrator at the checked break.

In Full Cast, the narrator also reads a clearly described action printed inside a quotation, such as “Lizzy! Georgy! (calling to his sisters) Tell mother I am coming!” The same actor speaks on both sides, and parentheses that belong to the spoken line stay with the actor. The action can inform how the character resumes speaking. A lasting trait needs supporting evidence beyond that exchange. Source coordinates in the companion preserve the original text and the action's location.

When an actor continues a proven thought after another character interrupts, Hamr can ask Breeze to perform the actor's whole thought together. It verifies the words and checks the audio at each cut before placing the other actor and narrator back in printed order. If the dash does not yield a verified cut, Hamr can try a pause cue in the speech request while keeping the printed script intact. If the checks still cannot confirm the cuts, Hamr uses separate takes. A double hyphen, en dash or em dash at a dialogue cutoff produces the same pause target, with any authored wait still respected.

A reporting tag such as “replied the smooth Mr. Davies” can interrupt a thought too. In a native PDF, a confirmed line wrap through the title or just after the tag can still preserve the complete narrator tag and one continuous actor reading.

A thought can cross both a narrator tag and another character’s interruption. When the source confirms who resumes, Hamr can perform the original speaker’s fragments together. It verifies each piece before restoring the narrator and the other actor. If either cut fails, it can still keep the shorter verified continuation.

If a rejected take leaves the trouble spot unclear, Hamr can try a synthesis pause at the printed dash where the other speaker comes in. The printed text, narrator’s tag and intervening line keep their original places.

Hamr can also mark both interruptions in a single synthesis request. For a short-slice disagreement it checks the complete take, looks for quiet inside the bounds supported by all three readers, and checks the exact words of each slice with two independent readers. A word that both timed readers place entirely in silence fails the check.

Another character can supply a word needed to finish a sentence. When the text shows that handoff, Hamr keeps the contribution with the second voice and returns the rest of the thought to the first voice.

The narrator can also continue one sentence around an actor's line. In “The Colonel said quietly, ‘Engage!’ and the two blades touched and tingled,” Hamr can generate the narrator's two clauses together and restore the Colonel's line at a verified cut. Both pieces keep the narrator's cadence and share a mastering level. Other sentences in the paragraph keep their source positions. If the cut or words cannot be confirmed, the narrator uses separate takes.

An older edition may spell an elision like ’tis or ’em with a straight apostrophe. Full Cast can recover later dialogue when that apostrophe never acquired a closing mark. Existing closed quotations keep their printed ranges. A surname shared by several characters can resolve locally when two explicit reports of one titled speaker enclose the bare name.

Speech checkers can agree on the words while disagreeing on their exact timing. Hamr can use a nearby quiet cut supported by another timestamp when all three checkers recover the words on each side independently. Quoted alternatives in a report such as “whether she said ‘yes’ or ‘no’” stay with the narrator and do not count as dialogue evidence for casting.

A narrator’s description inside a tag can sit between two fragments of the same actor’s speech. In “If you please, miss,” said Charley, to whom I looked in some astonishment, “Jenny says…”, Hamr gives both quoted fragments to Charley and the whole tag to the narrator. A fresh speech verb can start a separate turn. The person being asked remains the listener.

When a report interrupts the same spoken sentence, an attached action such as “poking the fire” stays with the narrator. An explicit direction such as “said Richard in a whisper” applies to both parts of Richard’s speech.

Authored sounds are available in the ordinary workflow. Listening evidence includes leading sighs for Nigel Thornberry and Cave Johnson on Linux CPU Q8, trailing sighs on Linux Vulkan Q8, and Nigel's opening chuckle on Vulkan Q8 and F16. The plan records the direction that ran. Delivery varies with the voice, engine and passage.

Save plain delivery for new books with `hamr settings --performance off`. Add `--mode study` or `--mode procedure` for a technical reading policy. Use `hamr settings --mode listen --performance auto` to restore expressive listening. A per-book flag or an explicitly selected listening profile can override the saved preference. Existing jobs keep their delivery until you choose a revision. Use `hamr repair JOB --performance auto` to apply the current expressive rules to an existing job.

When a repair to an older Full Cast job adds a printed speech cue, such as “whispered,” the direction stays with the actor who owns the quotation. The job keeps its saved prose delivery scope. Explicit `--performance off` disables the direction.

Hamr can give a heading a measured cadence and use clear articulation for a complete table or equation in study or procedure mode. Cave Johnson’s tearful direction asks Breeze to retain his usual register and timbre.

When the author names a phrase to stress, Hamr requires a single matching occurrence inside the quotation. Rising and fading delivery across two or more sentences follow an explicit attribution. Inferred distress requires local speaker evidence. Use the ordinary command to make the audiobook.

An author-marked personal pronoun can guide the stress in a complete spoken turn. For example, “Did *you* see who left?” asks Breeze to stress who saw it. Hamr uses semantic emphasis or an authored italic style in EPUB and emphasis markup in Markdown. The plan ties the marked word to its original source span. Use `hamr repair JOB --reimport --performance auto` to refresh stylesheet evidence on an older EPUB job.

```sh
hamr open 'Scene.pdf' --voice cast:nigel-thornberry
```

To inspect the choices or preview a single passage first, use `plan` and `queue`.

```sh
hamr plan 'Scene.pdf' --json
hamr queue 'Scene.pdf' --voice cast:nigel-thornberry --json
hamr preview JOB --utterance u00003 --play
hamr resume JOB
```

The plan lists a candidate's source block, intended words and Breeze request. Use the actual utterance ID shown by `hamr show JOB --content`. To change editions on a saved job, run `hamr repair JOB --performance off` or select another performance mode. A source-bound document policy can suppress specific occurrences with `"performance": {"disabled_blocks": ["BLOCK_ID"]}`.

Set `"performance": {"contextual_dialogue": "explicit"}` in the document policy to require a decisive cue for inferred dialogue. The default `corroborated` also takes two independent, compatible cues. Use `off` for dialogue with explicit attributions only. Direct attributions and authored sounds still follow the selected `--performance` mode.

For a book's own reporting phrases, add exact lowercase phrases to its source-bound policy. This example gives an even, measured delivery to quotes attributed with “replied carefully.” Run `hamr open BOOK --document-policy POLICY.json` as usual. `hamr agent capabilities` lists the available dialogue recipe names under `expressive_narration.dialogue_recipes`.

```json
{
  "source_sha256": "REPLACE_WITH_SOURCE_SHA256",
  "performance": {"attribution_cues": {"replied carefully": "measured"}}
}
```

To compare delivery before changing a book, save named settings in `takes.json` and preview one of its saved passages.

```json
{
  "Saved reading": {},
  "Plain control": {"instruction": null, "markers": false},
  "Quieter reading": {"instruction": "Read the passage softly, with clear consonants."},
  "Another seed": {"seed": 43}
}
```

```sh
hamr preview JOB --utterance u00003 --compare takes.json --play
```

All variants start from the same bound passage, voice and engine. An empty object uses the saved book recording when available and follows its timing and retake settings when a new recording is needed. `instruction` replaces Breeze's text direction. Use `null` to clear it and `"markers": false` to remove optional vocal cues from the synthesis text while keeping the planned words. You can also override a signed 32-bit `seed`, `cfg_scale`, or a sampling setting from the list below. Each variant inherits any settings it omits. The command returns the WAV paths and a local manifest with the original source locations, the exact requests and audio hashes. Use `--json` to read the result in a script. Rerun the same command after an interruption to reuse completed takes that pass a hash check.

To use the exact performance you heard, keep the comparison manifest and its original WAV together. Pass the chosen name and the current job revision. Resume runs the ordinary speech checks before assembling the new edition.

```sh
hamr repair JOB --adopt-audition MANIFEST.json --take 'Another seed' --expect-revision 4
hamr resume JOB
```

The source passage, intended words, speaker and voice must match. The audition can come from another local state or synthesis profile. The published report identifies the recording's actual producer. Hamr keeps an owned copy of the approved audio for resume and protects it from automatic retakes. An unchanged Full Cast passage retains its approved recording when an earlier chapter selection moves its utterance ID; the exact source occurrence, voice, direction and seed must still match. Ambiguous source matches stop the repair. When the book already has all its recordings, this repair uses the pinned plan and cast for the next assembly. Choose `hamr repair JOB --retake UTTERANCE` if you want a different recording for that passage.

To keep an auditioned instruction on one saved passage, copy the source block ID and expected spoken text from `hamr show JOB --content`. Add the chosen instruction to the source-bound policy.

```json
{
  "source_sha256": "SOURCE_FILE_SHA256",
  "performance": {
    "passage_instructions": {
      "SOURCE_BLOCK_ID": {
        "text": "The river was quiet.",
        "instruction": "Read this line softly with a clear, natural ending."
      }
    }
  }
}
```

Run `hamr repair JOB --document-policy POLICY.json`, then `hamr resume JOB`. The source block and exact text must identify one rendered passage. The instruction is sent separately from those words. Other passages keep their existing directions. Plain mode leaves passage instructions inactive.

For a direction covering only part of a Full Cast passage, the block's value can instead be a list of entries with `source: {"start": START, "end": END, "sha256": "SLICE_SHA256"}`, `speaker`, and `instruction`. Coordinates are half-open character offsets in the raw imported block. The checksum binds that exact slice; `speaker` must match its current cast ID, including `"narrator"` for narration. Hamr reuses the cast's source projection to split the delivery boundary while preserving every prepared word and reader. One entry may cover several bounded requests by the same reader. Overlapping entries, a range crossing readers, or an unprojectable boundary require correction instead of applying a direction to neighboring words. This source-span form requires the current Full Cast rules. It records a requested performance, not an acoustic qualification.

To keep the audition's guidance or sampling for that passage, add a `"tuning"` object beside `"text"` and `"instruction"`, such as `"tuning": {"cfg_scale": 2, "top_k": 48}`. Its settings override those from the recipe for that passage. Omitted settings still come from the recipe or engine.

With a configured frame-guidance backend, a passage instruction or a named preview take can include `"frame_guidance": {"start_frame": 58, "end_frame": 75, "scale": 1.5, "release_frames": 2}`. Frames are zero-indexed, the end is exclusive, and each frame represents 80 ms on protocol 1. The release interpolates back to `base_scale`, which defaults to zero. Use a schedule timed to the passage's own spoken audio. Hamr checks what the backend confirms and records how many frames were actually generated. Use `"frame_guidance": null` in a preview variant to hear the passage with ordinary guidance.

For a backend that advertises `frame_guidance_windows`, `frame_guidance` can contain a `windows` array and an optional shared `base_scale`. Use the start, end, scale and release fields in each window. Provide the intervals in time order, with room for each release to finish before the next window. Hamr verifies completion of a fixed interval and its release. The final window may use `"end_frame": "speech"` with zero release when the instruction should stay active through the last spoken words.

On a runtime that advertises `narration_conditioning`, add `"narration_instruction": "Read in the narrator's natural, fully voiced audiobook voice."` beside the passage instruction and its frame schedule. Use a clone voice and zero `base_scale`. Breeze uses the narration instruction at zero guidance and increases the influence of the passage instruction inside each scheduled interval. A named preview can replace the narration instruction or set it to `null`. Compare the whole passage, including the words on each side of the interval, since changing the delivery can move the timing.

For automatically detected whispers, a runtime that advertises `quote_guidance` can guide the quotation during the first render. Hamr checks the words and the actual frames reported by the runtime. With separate narration conditioning and multiple frame windows available, Hamr can try a whisper cue at the start of each quotation when the first take needs more contrast or has uncertain timing. It measures the quoted words and can adjust the timing once. If the alternate take fails the checks, Hamr uses a verified take or the ordinary measured fallback. See `quote_timing` in the book report for the chosen reading and the attempts that led to it.

When a reporting clause describes its own quotation as spoken *sotto voce*, in an undertone, or scarcely above a whisper, Hamr uses a soft speaking delivery. If the reporting clause interrupts the quotation, Hamr keeps both quoted parts in the same delivery and includes every written word.

To apply recipe-specific guidance or sampling to a book, put the settings in its source-bound policy and use `--document-policy POLICY.json`. Omitted controls use the pinned engine defaults. Whole-request instruction guidance accepts 1, 2, 2.5, or 3; values above 1 require serial synthesis. These controls are listed under `expressive_narration.instruction_guidance` in `hamr agent capabilities`. Frame schedules have their own guidance rules. Hamr keeps these fields in the exact request receipt and reuses recordings whose requests are unchanged.

```json
{
  "source_sha256": "SOURCE_FILE_SHA256",
  "performance": {
    "tuning": {
      "contrastive_emphasis": {"cfg_scale": 1, "temperature": 0.7, "top_k": 48}
    }
  }
}
```

Set `source_sha256` to the file hash from `hamr plan`. Guidance accepts 1, 2, 2.5, or 3. Sampling ranges are 0.1–2 for `temperature`, 1–256 for `top_k`, 0.05–1 for `top_p`, and 0.8–1.4 for `repetition_penalty`. The controls change how Breeze generates a take. They can affect word fidelity and performance, so listen to matched takes before applying a tuned policy to a whole book.

Hamr keeps a directed take when speech recognition flags it. You can listen to high-risk differences after export. When the surrounding words match, a short interjection or recognized cue label at the position of an authored sound is recorded as uncertain. A recognizer can transcribe an actual chuckle as “mm-hmm.” The raw transcript stays in the QA report.

The timing check can recognize the same pronunciation at a printed name, such as hearing “Rachael” and transcribing “Rachel.” Hamr keeps the book’s spelling in its narration request and companion files. The spelling table uses the CMU Pronouncing Dictionary and Mark Kantrowitz and Bill Ross’s Names Corpus, with credits included in the package.

Compare two unprompted readings of the same committed take with `hamr transcribe JOB --utterance u00003 --json`. The report gives the PCM hash, native transcripts, word disagreements, and any intervals of exact digital silence lasting at least a quarter second. You can also run `hamr transcribe clip.wav --json` on a local excerpt up to 125 seconds. Neither command changes the take, job, or publication review. Use the actual audio to decide questions of performance, pronunciation, or sound quality.

### Speech verifier presets

`hamr setup` and `hamr setup --checks-only` select the verifier automatically. `hamr doctor` shows the active verifier, recommendation, and the reason for it. Set `--asr-profile` on either setup command to make an explicit choice.

| Preset | Hardware and download | How Hamr uses it |
| --- | --- | --- |
| `auto` | Checks available system RAM, platform, and remaining download space | Chooses the strongest qualified fit and checks its installed runtime before activation. |
| `fluid-int8` | Qualified on Linux x86-64 CPU. Requires 2.75 GiB available RAM for whole takes. The model adds about 801 MB to the baseline downloads. | Reads every take for publication. Whisper can corroborate a critical fault before an ordinary take is retried. |
| `whisper` | Lower-memory CPU preset and the baseline for Windows x64. Model files total about 634 MB. | Uses the faster-whisper pair. Choose it explicitly when limiting setup size or memory. |

The verifier uses system RAM and runs in a separate process. When memory is tight during synthesis, Hamr defers the heavier check until the synthesis process releases its resources. Each recognizer exits before the next starts. Fluid keeps the raw words, including fillers and repeats, and reports its segment timing as unavailable. Hamr keeps directed takes for review when a recognizer flags them. [Fluid Speech Pro ONNX model and license](https://huggingface.co/FluidVoice-Labs/fluid-speech-pro-onnx)

When both checkers identify a consequential change at the same place in ordinary narration, Hamr can retake that passage automatically. The replacement goes through the normal publication checks, and the disputed original stays available for comparison.

When both checkers agree on a word substitution in a short narrator sentence, Hamr can synthesize it with an adjacent sentence by the same narrator. Timing checks must verify both parts and find a quiet cut before Hamr uses the recovered sentence. The neighboring recording stays in place. If the cut fails verification, Hamr tries the ordinary retake. This route requires the installed timing observers.

When both checkers miss a contracted `is` in the same clear predicate, Hamr can retry with the expanded wording using the same voice. It keeps the printed text and reports an alert if the replacement lacks independent confirmation.

Hamr can also retry a disputed extra word at the end of a passage. When the independent checker reads the complete source and the extra word changes after a brief silence is added for checking, Hamr can try one fresh recording. The original audio stays intact. The new take has to pass the regular speech check.

Fluid INT8 and Whisper are the installed verifier choices. The local comparison also ran Nemotron Streaming Q8 and Fluid FP32. Nemotron lost a softly spoken quote that Fluid recovered, and Fluid FP32 matched INT8's results on the controls with higher memory use. Those comparison models have no Hamr setup preset. For a finished book, `hamr status JOB --json` reports the active observer and `metrics.semantic_qa` for the saved job.

### Tune readings that depend on context

Contextual reading is part of normal English narration. It uses surrounding wording and the document’s structure to resolve a reading. Use the settings below when a book has its own terminology or conventions.

Inspect `decisions[].context_events` in `hamr plan DOCUMENT --json`. Each event records its source span, possible readings, evidence and selected candidate. Defaults keep uncertain dates in their printed field order and continue the book. Choose `"mode": "strict"` in the settings file to hold unresolved choices for review. Existing source and speech checks apply in either mode.

Ordinary narration reads `$12.50` as “twelve dollars and fifty cents” and `3/4 cup` as “three quarters of a cup”. Set `"conventions": {"narration_style": "technical"}` when the spoken form should preserve printed currency symbols and decimal places. Either style keeps the exact source and separate reading evidence in the companion.

In ordinary prose, Hamr reads `$7.25 million` as “seven point two five million dollars”. It keeps explicit currency labels such as CAD and uses local wording to distinguish meeting times, street names and progress counts from identifiers. If a separator could mark either a decimal or a group of digits, set the book’s `number_locale` to resolve the amount.

Start with explicit conventions. This file selects day/month dates where the context identifies a date, and negative parentheses for labeled financial values.

```json
{
  "conventions": {"date_order": "DM", "accounting_parentheses": true}
}
```

```sh
hamr plan report.txt --context context.json --json > plan.json
hamr profile technical --context context.json
hamr open report.txt --profile technical --voice cast:nigel-thornberry
hamr repair JOB --context context.json --expect-revision REVISION
```

The effective settings are in `.policy.context` in the plan. Edit a cue group's literal phrases to try a new context. A term in `cues.date_topic` can support a date when an adjacent word such as “on” governs the value. The `lexicon` maps lowercase dotted tokens to cue-based readings. The `initialisms` map selects `word` or `letters` for uppercase tokens. Evidence weights and `minimum_margin` are heuristic ranking settings. Check a change against a similar phrase that needs a different reading.

A document policy bound to the file's SHA-256 can set `context.conventions` for the book, `context.chapters` for exact chapter names or occurrence IDs, and `context.tables` for exact table block IDs. Find those IDs in `hamr plan SOURCE --json`. Hamr can also recognize a date-order declaration within the same quotation and apply it to that date. A date can be recognized while month and day stay unresolved. The plan exposes that distinction, scoped evidence, and the selected reading.

For technical books, set `number_locale` in the applicable conventions when you know the notation. Supported values are `en-US`, `en-GB`, `de-DE`, and `fr-FR`. Without a setting, unambiguous measurements can establish a decimal separator for other measurements in the same source section. The plan records the exact passages that support the reading. Printed thin spaces and nonbreaking spaces can join groups of digits inside a number.

Use a scoped `notation` setting for sources with plain-text symbols whose meaning is already known. Supported values include `ASCII_subscript`, `ASCII_power`, `propositional_implication`, and `chess`. A table convention `ditto_marker: "double_quote"` lets a bare quote inherit the verified value immediately above it. `emoji_speech: "localized_name"` names supported single pictographs. `expand_contractions` controls spoken expansion in recognized grammatical constructions.

An optional top-level `native_names` list records particular names whose reading is being checked. The narrator receives the full printed name. A supplied pronunciation alias takes precedence.

The contextual reader gives whole forms such as rates, ranges, dimensions, and measurements priority over their component numbers. It still draws on the established EPUB handling for authored links, literal text, and publisher pronunciation. For words such as “read” or “record”, a recorded contextual interpretation may rely on Breeze for pronunciation. Hearing and acoustic evaluation are required to verify the resulting stress or vowel.

In instructions, `Ctrl+Shift+P` reads as “Control Shift P.” Nearby keyboard wording can also identify compact notation in older manuals. A WordStar instruction containing `^OD` reads “Control O, then D.” The plan keeps the printed keys and the spoken sequence. Literal code spans and signatures that belong to expressions such as regular expressions keep their existing treatment.

An EPUB expression split by inline markup can have multiple `source_leaves` in the plan. Each part records its parsed XHTML text node and half-open Unicode code point range. In a simple table, a unique authored `headers` reference supplies the column label and its source ID. A ditto cell follows the preceding value within the same authored column, and a chain retains the original value cell as well as its immediate antecedent.

Hamr speaks a printed HTTP or HTTPS address when the visible link text is the address or the address is set on its own. It reads the separators and identifier digits explicitly. Ordinary link labels keep their authored wording. A line of decorative diamonds becomes a pause in ordinary narration. The source and companion keep the printed address and divider.

In an instruction to copy `"$222"` exactly, Hamr reads the dollar sign and digits as characters. The same amount in ordinary prose reads as money. Recognized vocal markers such as `[laughs]` and `(clears throat)` are read as text. Their original spelling and punctuation remain in the companion.

Normal narration reads `$100` as “one hundred dollars,” `£100` as “one hundred pounds,” and `JPY 100` as “one hundred yen.” The plan keeps the currency code when it is known. Technical narration can speak the full currency label.

English narration passes through mixed-language text such as scientific names and short quotations. EPUB language tags remain in the source and help match a publisher’s pronunciation lexicon. Speech QA still checks the rendered audio, and an unresolved publisher pronunciation instruction can be repaired for its exact occurrence.

HAMR reads a complete EPUB ruby annotation written in kana for its ideographic base once. In other ruby markup, it reads the base and any explicitly authored definition. The companion retains the original markup. The default narration and speech checks are qualified for English.

A duration label such as `Elapsed time (mm:ss)` supplies the units for `03:20`. Normal narration says the duration in minutes and seconds once. When a source omits the unit order, normal narration says “three twenty.” The plan keeps both interpretations, and technical narration says the printed components and colon. Set `duration_fields` in a context convention to apply a known order to a document, chapter, or table.

Hamr keeps “et al.” in ordinary narration. Set `expand_citations: true` in the context conventions to read it as “and others.” In explicit command examples, Hamr can voice the dollar sign in a shell variable and the double dash in a long option. The plan and companion keep the command as written.

In a measurement context, `1.234(5) m` is read as a length with an uncertainty of five in the final digits. The plan retains the unit, coefficient precision, and exact uncertainty digits.

For matched ruled PDF tables, the original cell coordinates and glyph ranges appear in the plan. A scientific table with `Quantity`, `Symbol`, `Numerical value`, and `Unit` headers can supply exact grouped digits, raised exponents, and compound units. An authored declaration can supply the meaning of parenthesized uncertainty digits. A mathematical mark or ambiguous row appears with its own source location for inspection.

The PDF reading can include positioned formulas and independent equations under a common heading. When a PDF's font encoding and text layer disagree on a letter, a document policy can supply `pdf_glyph_aliases`. Map the unresolved row's block ID to a list of verified entries. Each entry has `column` and `offset` as zero-based indices into an original cell's text, `source` as the exact original letter, `reading` as the verified mathematical letter, a `reason`, and `verified: true`. The policy uses the original file's `source_sha256`. The companion keeps the original PDF and its extracted letter, and the audit records the derived reading.

Hamr exports ambiguous candidate requests in `.contextual_resolution.review_requests`. Pass a local JSON array of replies with `--context-review FILE`, or explicitly opt into a local service with `--context-review-endpoint http://127.0.0.1:PORT/review`. The service receives a POST containing a versioned `{"schema_version":1,"requests":[...]}` batch of unresolved candidates and nearby source snippets. It returns the same reply array as the file interface. A selection includes the request's `source_digest` and `occurrence_id`, `action` set to `select`, a listed `candidate_id`, listed `evidence_ids`, and an empty `requested_context` array. An endpoint can ask for `neighbors` or `chapter` using `action: "request_context"` and a null candidate. Hamr sends at most one follow-up, with an `additional_context` field containing available excerpts from the same source scope. The same candidate and evidence IDs apply. Invalid, stale, or unavailable replies leave the automatic reading in place. Settings and accepted replies are saved with the job. Resuming uses those choices without contacting the endpoint again.

A preview is stored beside the job snapshot. Hamr returns its path, the SHA-256 of the WAV, and the exact source locations. Each passage and take keeps its own file, so a later audition leaves earlier recordings available. JSON diagnostics use exit 2 for failures, 3 for needs-review, 130 for interruption. Normal success is 0. Source and script export requires `show --content`.

## Built-in character cast

All 45 reviewed character voices are included in the program. Listening samples play the same approved introductions as the cast guide, offline before model setup. Select a character for new books or use a per-book `cast:` voice ID.

```sh
hamr voice cast
hamr voice sample dale-gribble --play
hamr voice sample nigel-thornberry --play
hamr voice select nigel-thornberry
hamr queue 'My book.epub' --voice cast:nigel-thornberry --output ~/Audiobooks
```

`voice select` sets the narrator for new books. The `cast:` voice ID selects a preset for one new book or a scoped repair. Queued jobs pin their reference audio and transcript in app state for recovery across package updates.

### Prepare a voice reference

Choose 2–30 seconds of one speaker with whole words at both ends. Write the exact transcript, including repetitions and intended sounds as appropriate to the recording. Hamr saves the original bytes and the final 24 kHz mono reference once. Subsequent books reuse the reference.

The speech request also checks the saved WAV's actual duration. A long low-rate recording cannot bypass the limit by having a small file size. An older overlong reference needs a new short recording and matching transcript; Hamr does not silently trim it.

```sh
hamr setup --wash-only
hamr voice clone my-narrator --reference recording.wav --transcript-file exact.txt
```

Setup downloads the selected worker and model. Automatic preparation uses DPDFNet HR for detected steady electrical hum when that profile fits and the local speech checkers can verify the result. Clear recordings and inconclusive results use the original reading. The import result gives the decision and path to the preparation receipt. Use `--wash off` for a direct import, `--wash PROFILE` to request an installed treatment explicitly, or `--channel 1` to choose a clean source channel before conversion. Use `hamr setup --checks-only` to add the offline speech checkers if they are missing.

| Linux x86-64 CPU profile | Model download | Measured peak worker RAM | Use |
| --- | ---: | ---: | --- |
| `dpdfnet-hr` | 10.5 MB | about 181 MiB | Steady-hum auto route and explicit preparation. |
| `fastenhancer-tiny` | 151 KB | about 102 MiB | Lighter explicit comparison when the recording needs cleanup. |

Worker dependencies are an additional download. Hamr runs the local speech checkers after the treatment and releases the preparation worker before Breeze starts. `hamr doctor` explains which profiles fit. Keep the original or choose a better passage when music, overlapping voices, or damaged words make the speaker uncertain.

To add a character, put its ID, display name, description, and language in `src/audiobook/cast.json`. Add its 24 kHz mono PCM `reference.wav` and a `voice.json` with `transcript` and `reference_sha256` under `src/audiobook/cast_assets/CHARACTER/`. A reference can contain 2–30 seconds of speech. Add the approved introduction under `docs/listen/CHARACTER.mp3` and its exact text, duration and SHA-256 to `docs/listen/manifest.json`. The wheel bundles that same audio for offline previews. The cast catalogue uses `"preview_kind": "introduction"`; voice conditioning continues to use the original reference and transcript. Review candidates, rejected clips and source archives stay outside the installed program.

## Unattended speech and verification

The ordinary book workflow already renders, checks speech and assembles the book. Use `hamr run JOB` when you want control over batch sizes, pauses or the choice of checker. For example, to use a separate offline speech recognition environment:

```sh
hamr run JOB --asr-python ~/.local/share/audiobook-tools/asr/bin/python \
  --asr-model ~/.local/share/audiobook-tools/asr-base-en-model \
  --second-model ~/.local/share/audiobook-tools/asr-model --json
```

The explicit Python and model paths must refer to an installed local checker. The low-level `run` default is one new take per engine session. `--max-new-takes 1` limits one invocation. Repeat the same command to continue. `--prepare-clear` prepares accounted speech while unresolved source regions remain publication holds. The optional second observer can corroborate critical-content discrepancies for bounded seed retakes. The default allows two retakes per exact text and source range and eight across the job. When both checkers recover an otherwise exact short passage but miss its final word, Hamr can retry that take and check the replacement independently. A matching transcript cannot clear a recorded listening finding.

Set `word_timing_model` in the state directory’s `speech-checks.json` to the absolute path of an installed third faster-whisper model. Hamr checks a bounded set of passages with unreliable or missing timing evidence and passages where a saved independent readback already recovered the printed words. Two different models must recover every printed word on the same recording within the audio’s duration, with a quarter-second alignment allowance. The report preserves the original transcript and both confirming observations. Recorded listening findings stay in review.

A comparison-only recheck can use all eligible saved readings with word timing, including longer takes that lack an ordinary timed readback. It performs the same checks on each exact recording.

When a recognition run reaches its word-timing limit, another run can check the next eligible recordings. Saved confirmations and saved disagreements are reused for the exact take and observer. Changing the configured timing model keeps earlier confirmations available for recheck on the same audio.

For a cast-name spelling dispute, both confirming transcripts must recover the exact planned spelling. Hamr keeps the flag when another transcript identifies a different cast member at the disputed name.

For a compound printed as one word and anchored by an authored chapter title, three checks can agree on the whole passage while transcribing that word with a space. Hamr verifies the unique source occurrence and measures the waveform at the word boundary. A sustained quiet break or a plausible competing source phrase leaves the passage in review.

Add `--resident --batch-takes 1 --batch-rest-seconds 10` to retain one owned model across batches, CPU recognition and generation rests. The model loads lazily when speech is actually missing. A batch of one bounds generation to one whole narration block at a time even when the backend supports more parallel requests. Larger batches reuse the same model and follow the saved parallel limit. All text, voice, seed, cache identities and source/speech gates stay pinned. Cancellation, failure or pipeline completion closes the owned engine; there is no automatic restart of a failed resident server.

Use `hamr run JOB --max-new-takes 0` to check committed takes on CPU. The run uses the saved reading and voices, queues corroborated retakes within the usual budget, and stops when it needs new audio. When the checks clear all takes, it can assemble the book from those recordings. A normal run can continue with any required source preparation, actor preparation, or synthesis.

`status JOB --json` reports the pipeline phase and cumulative retake use. After interruption or reboot, invoke `run` again with the same observer options. There is no automatic boot launch.

The render ETA uses the number of distinct recordings still required and carries recent synthesis measurements across batches for the same saved requests. Speech review and assembly report their own phases.

Natural mastering uses an oversampled scan for long programme inputs and for decoded AAC. Peaks near the output ceiling receive a full loudnorm measurement before the book is accepted or re-encoded at a lower gain. The mastering report records the meters used for the input and the delivered file.

Source locations, planned speech and committed takes remain inspectable through `show --content`, `excerpt` and offline `qa`. Unresolved source issues can stop publication. Speech alerts remain open for optional listening after export.

Speech QA can reconcile a chapter-attested name that the recognizer splits into two words. In body text it checks the exact printed occurrence and every surrounding word. A competing printed phrase keeps the split reviewable unless a matching hyphenated prefix identifies the name.

Speech QA also compares a limited set of dictionary-confirmed same-sound words, such as `roc` and `rock`, at their printed word sites. It checks neighboring words and keeps cast names distinct. A spelling such as `sea` can represent the letter `C` beside an explicit rank, grade, or tier. The planned reading and raw transcript remain available for review.

Speech QA can match `D two` to a printed `D2` when the surrounding words identify the site. It also matches equivalent ranking ranges such as `top thirties` and `top 30s`. It continues to flag different values and wording.

When two additional installed recognizers are available, speech QA can recheck a number, unit, or negation disagreement. Both must recover the complete planned reading on the exact recording. The original disagreement remains in the report, along with both independent readbacks. Listening findings continue to require their own decision.

Speech review can also reconcile a joined spelling inside a complete, italic-marked named utterance. Its raw source scope must match, a neighboring word must remain unchanged, and an independent readback must recover the exact reading on the same recording. Changed words and acting quality remain separate checks; source text and audio are preserved.

When an ability display gives a title, Roman numeral, and explicit tier label, speech QA recognizes the equivalent spoken number while checking the title and rarity separately. With a unique printed tier or stage, it can confirm the value even when the reader changes the following word, which remains open for review. Marked colloquial spellings of known phrases can also match their printed spelling while preserving the surrounding words for review.

Speech QA can match contracted and expanded wording in direct dialogue. It checks the phrase after a contracted copula to establish the predicate, and requires a clear verbal construction before comparing `gotta` with `got to`. The planned reading and both raw transcripts remain available. [Cambridge on contractions](https://dictionary.cambridge.org/grammar/british-grammar/contraction) · [Oxford on gotta](https://www.oxfordlearnersdictionaries.com/us/definition/english/gotta)

The default planner keeps complete paragraphs and sentences together within its input budget. It separates an unfinished tail from preceding complete sentences and holds unfinished sentences at known source gaps. A single complete sentence can use up to 160 words and 1,000 UTF-8 bytes. A 136-word control passed speech and playback checks. Longer inputs use recorded clause or forced boundaries. Saved plans retain their rules until explicitly upgraded. Verified document policies can defer a photograph caption until its interrupted paragraph finishes, with a spoken “Illustration caption” cue, or give a synopsis a standalone boundary.

## Audio mastering

Natural mastering checks the decoded export against the speech timeline. Publication stops if a previously measurable passage or shared reply decodes to silence. Quiet audio below the loudness meter’s range is inconclusive.

For measurable shared replies Hamr compares the decoded waveform with the planned mix and with each version missing one actor. A close match to an omission that fits substantially better than the full mix stops publication and identifies the affected passages. The saved takes remain available for rebuilding. In `report.json`, the shared reply’s `mix_comparison` records both scores. A very short reply, similar takes or a quiet voice can make the comparison inconclusive. Listen to judge each actor’s audibility and performance.

Natural mastering is automatic, including unfinished saved jobs resumed with natural mastering enabled. After speech verification, Hamr measures ordinary speech for each voice, brings the actors to a shared baseline, then regulates explicit quiet or forceful delivery relative to it. Whisper phonation and audible volume are separate: Breeze supplies the performance and Hamr controls its level. Other emotional readings keep their natural relationship to that voice's baseline. This works for solo and full-cast books on the CPU. Headings, technical readings, verse and brief replies retain their source pacing while receiving ordinary volume control.

Hamr also reduces short, unusually loud high-frequency bursts during export. It treats the affected samples in the high band and protects authored vocal events such as laughter and sighs. If the speech checker reports a new word discrepancy after treatment, Hamr keeps the original take for that passage. Exact treatment ranges and decisions appear in the mastering report.

When a book is exported again, Hamr can reuse the burst scan for recordings with the same verified PCM and detection recipe. The speech check still uses the planned text and the exact treatment.

For short dialogue and reporting clauses with a detached end noise, Hamr asks two independent speech checkers to read the exact retained audio. It groups prefixes so each checker can load once per batch and saves verified trims as it goes. A trim requires both checkers to recover every planned word.

When a character's continuing thought comes from one checked performance, Hamr measures the actor's slices together and applies one gain to them. A change in emphasis carries across the restored narrator or other speaker. Their own performances keep their own levels.

Repeated use of one recording counts once when estimating a voice's ordinary level. When a voice has no standalone ordinary take, Hamr can use verified reporting speech around dialogue. Each verified region gets its own peak headroom. The report records any gain that peak or safety limits prevented.

Gain is constant within each controlled performance, with smooth transitions at verified boundaries. When a take combines dialogue and reporting words, timing evidence tied to that exact recording lets Hamr adjust them separately. Unverified mixed scopes remain visible in the report. Very brief speech uses a labeled short-region estimate; a role without ordinary book speech uses its pinned reference or a reported context estimate. The final decoded export is checked for speech-level drift as well as peaks. Original takes and timing remain available for recovery and revision.

At joins, Hamr counts quiet already present toward the planned pause and can smooth an isolated edge discontinuity. Dialogue handoffs, reporting clauses and chapter breaks keep their source-aware pause rules. Speech and authored sounds remain tied to their original recordings.

Mastering gathers missing level and boundary measurements for a take together and reuses valid measurements for unchanged recording bytes. Revising a book with a few new recordings can reuse the measurements for the rest of the book.

Ordinary speech regions use bounded groups of independent loudness and peak measurements. Hamr checkpoints completed readings and can measure regions individually when a grouped measurement is unavailable.

A mastering interruption preserves completed delivery scopes, speech levels, and shared-reply checks. On resume, Hamr reuses observations that still match the recording and its measurement settings.

The ordinary-speech target is −19 LUFS for mono playback. Final gain uses that speech baseline, so a mostly whispered book stays quieter. Corrections and programme boost are bounded to 18 dB, with peak headroom; the decoded M4B must meet a −2 dBTP ceiling. Strong peaks can keep ordinary speech below target. On a peak overshoot Hamr lowers gain and encodes again from the saved recordings. `report.json` records the baselines, gain components, constraints and decoded measurements. Chapter and subtitle times follow the finished sample sequence, and each export checks its decoded sample count independently of chapter markers. A failed export retains the checked speech and prints its resume command.

Use `--mastering off` on `open` or `queue` to keep the assembly's original playback level. Saved jobs retain their mastering mode. Published editions stay unchanged; an explicit remaster uses the current recipe. To master an existing book from its checked takes:

```sh
hamr repair JOB --mastering natural
hamr resume JOB --no-synthesis
```

Hamr makes a new edition and keeps the previous one playable. When a saved take is missing or needs speech checking, `hamr resume JOB` uses the ordinary recovery workflow. Use `hamr repair JOB --mastering off` to make an edition at the original playback level. A metadata-only revision copies the existing audio packets.

Cast introductions are balanced separately for browsing. They are the clips you hear from the cast guide and `hamr voice sample CHARACTER --play`.

Ordinary passage previews use the book's render path for timing, continued dialogue, and contextual retakes. They reuse a matching cached recording when available. For playback, they apply the same delivery policy against a consistent normal-voice reference, so a whisper stays quieter than ordinary speech. Preview JSON identifies the saved plan and binds the audition to the source passage, speaker, voice, and backend. The advanced `preview --compare` workflow attaches the same source binding to its manifest and saves raw synthesis variants for comparing model settings.

## Recovery and repair

When publication is on hold, `hamr status JOB` shows the planned M4B path and the next step. **Speech check pending** means saved narration still needs the automatic check. Run `hamr resume JOB` to check it and finish the book. If the checker is missing, run `hamr setup --checks-only` first. **Optional speech alerts** identify recordings worth checking. The status shows the first few passage IDs, a WAV export command, and how to open the grouped review. **Source review needed** means a passage in the original document must be resolved before publication.

### Review saved speech

```sh
hamr review JOB
hamr review JOB --serve
hamr review JOB --report speech-review.md
```

The first command shows grouped counts and retrieves the playback and export commands. Use `hamr review JOB --instructions PASSAGE` for a specific passage. The second prints a browser link on your computer. In **Queue**, choose **Listen first** for listener findings, possible cutoffs, additions, omissions, changed values and conflicting evidence. The expanded diagnostic view also includes recurring words and smaller differences. Speech alerts never require a decision to export the book. Filter by chapter, reason or recurring word. A repeated single substitution appears once with up to three distinct recordings, favoring different speakers and chapters. Select **Show every passage** to expand the list. Each passage shows the source, intended reading, saved verifier transcript, words to listen for, and a playable WAV. Check the recording before saving a decision. Reopen an acceptance from the decision history if you hear a problem on another listen. The report includes all flagged passages and the decision history. Use a `.json` filename for structured output.

A review item may represent many passages. Minutes count the full pending passages with known durations. Playing a sample leaves all decisions open. Use **Recurring word** to compare all reported variants of one word. Check each variant and voice. A group decision covers every listed occurrence of the disputed word, including later pages. Other disagreements remain open. If a filter hides any member, the page offers individual decisions only.

Run `hamr qa JOB --recheck` after a comparison update to reuse saved transcripts on unchanged recordings. Run `hamr resume JOB` to finish an unpublished book. The normal check keeps spelling, spacing and ordinary word differences in the verifier JSON under `diagnostic_reasons`. It preserves the original transcript, edits and raw error counts. A space alone cannot trigger a word retake. A real one-word substitution or a change in stress can escape detection. Export and an empty alert list both leave listener decisions untouched.

Hamr checks which value actually changed. A chapter number elsewhere in the passage does not turn an unrelated spelling difference into a changed value. Short substitutions such as a joined name can stay in diagnostics even when the transcript has fewer words. This can miss a short substitution that changes the meaning. Recurring missing labels share a sampling card. Each recording keeps its own decision.

Hamr can reuse a second verifier’s complete reading of the same recording to move a suspected gap or repetition into diagnostics. A meaning disagreement needs two distinct additional verifiers to recover the complete intended reading. Hamr skips the last check if the first readback already disagrees. The verifier JSON retains these readbacks under `alert_readbacks`. Listener findings remain open.

For an investigation, use `hamr qa JOB --recheck --all-differences` to include smaller differences in the review, or `hamr qa JOB --require-review --all-differences` for additional word checks with the installed verifiers. Both update the saved review. Run `hamr qa JOB --recheck` to restore the default view. The older option name `--require-review` means Hamr saves a check covering every recording. Listening is optional.

If the plan is right and the audio is faulty, use the displayed retake command. If the intended reading is wrong, report a planned reading problem and run `hamr show JOB --passage u00042` with the ID you heard. The output includes the line, each contributing source block and its repair command. A block can span several passages. Supply the verified reading of the entire block when replacing it. Review links include `--expect-revision` so they stop working if the plan has changed. Apply a verified reading with `hamr repair JOB --block BLOCK --text-file corrected.txt` or use a scoped pronunciation correction with `hamr repair JOB --pronounce 'SOURCE=SPOKEN'`. The changed passage gets new audio when you resume. Check the replacement recording before clearing it.

Review history keeps the original passage ID. When a line moves, the browser can show the new ID and reopen the exact take. Older decisions that identify only a unique recording can reopen a recording complaint. Reopening a script complaint also requires a match to the original source occurrence.

When a line repeats, select the passage ID for the occurrence you heard. New plans track its printed words through changes to earlier lines. A retake follows the same source slice, speaker and performance. If that slice splits across new requests, Hamr keeps the original selection and leaves the new requests unseeded. An open script complaint follows every affected piece. Undoing a correction reopens a complaint when its original script or exact recording returns. An explicit listener acceptance stays recorded. Checking one piece leaves the others pending. If Hamr cannot locate the original words with confidence, the review report keeps the unresolved finding visible after export.

Run `hamr repair JOB --pronounce 'SOURCE='` to remove an override and restore the printed reading. On resume, Hamr reuses any saved take that still matches that reading.

The speech check can match a known pronunciation to the name printed at that position, or match a standard spelling to supported phonetic spellings inside a line of dialogue. The narrator reads the original planned text, and the report keeps the verifier’s raw wording alongside the comparison.

Full Cast groups isolated name disagreements by the printed name and includes saved independent transcripts. With Fluid and both Whisper checkpoints installed, Hamr can clear a name-only discrepancy when both additional checks recover the entire planned line. A disagreement involving a different cast name stays available for review.

The checker compares alternate spellings of acknowledgments at the same spoken site. It also allows a transcription space inside a printed codename when all letters and digits match, including leading zeros.

For a source-verified Game Interface upgrade, the speech checker can read a dash between the exact ranks as transition notation. It can also match a transcript’s “2” to the spoken “to” in a verified rarity transition. Both endpoints and all surrounding words have to agree. The report keeps the original transcript and the source evidence.

In a Game Interface status panel, the checker can match a joined transcription of a printed two-word title or skill name. An independent reading must confirm the complete panel, including any printed rank and rarity. The report identifies the source fields used for the comparison.

During independent speech checks, `hamr status JOB` shows the last saved stage and how many takes that stage has checked. The JSON output also retains the primary observation counts. The saved checkpoint can be inspected after an interruption.

Speech QA can also match a recognizer's split spelling to a joined word in a navigation-confirmed EPUB chapter title or linked contents entry. Every other word has to agree. If the book also prints the divided spelling, the surrounding name must identify a different phrase. The report retains the original transcript and the chapter title used as evidence.

To apply the new planning rules to a saved book, run `hamr repair JOB --upgrade-rules` followed by `hamr resume JOB`. Hamr reuses compatible takes. A diagnostic speech check writes its own report so that it cannot replace the verification record used for publication.

After a comparison-rule fix, run `hamr qa JOB --recheck` to compare the full set of saved transcripts again without synthesis or recognition. If some transcripts are missing, `hamr qa JOB --all --require-review` fills them from the recordings using the installed checker. Existing listening decisions stay bound to the audio you reviewed. Once the flags are resolved, `hamr resume JOB` publishes the book.

When the primary speech check reports an internal omission, Hamr can recheck the same recording with a distinct observer. The second reading must recover the full phrase and its unique surrounding words. Any other word differences in that reading stay in the listening review, and the original transcript remains in the report.

```sh
hamr status JOB --json
hamr resume JOB
# Output mount unavailable/collision/corruption: preserve prior output and select a new parent:
mkdir -p ~/Audiobooks-recovered
hamr resume JOB --output ~/Audiobooks-recovered
# Only a pronunciation changes; unchanged speech/conditioning keys reuse their PCM:
hamr repair JOB --pronounce '2.4.10=two point four point ten'
hamr resume JOB
# Resolve one exact uncertain occurrence with a verified source reading:
hamr repair JOB --block BLOCK_ID --text-file verified.txt
hamr resume JOB
```

Ctrl-C, HUP and TERM stop owned work and retain verified clips. A single managed writer prevents rendering/GC races. Abrupt parent death terminates the owned Breeze child on Linux. The detached worker survives terminal close via a new session and private log, and continues unrelated queued jobs when one fails or needs review. A worker must be started again after logout/reboot; no boot/login service is installed. `pause`/`cancel` mark idle jobs; signal the owned foreground process to interrupt active work.

For a foreground queue pass, `hamr worker --once --json` lists the jobs processed and their outcomes. Exit code 2 means a job failed. Exit code 3 means a job needs review and none failed. Jobs blocked before rendering retain a reason and a recovery command in `hamr status JOB`. After fixing the cause, run `hamr resume JOB`.

Every source is copied by bytes before import; changing the original path does not change queued content. Repairs create a new output revision and preserve prior publications. The source occurrence ID is retained; no automatic rebasing across changed source bytes is claimed. The current state schema is 16. Supported older state is migrated transactionally, and newer schemas are rejected. Existing jobs retain their saved narration rules, sources, voice and model pins.

PCM clips and receipts are promoted together. M4B time derives from 64-bit final sample counts. Assembly pipes bounded chunks to FFmpeg and encodes AAC once at explicit 24 kHz. All ready files, companion and report are promoted in one same-filesystem directory rename with no-replace semantics, checksums and a manifest. Recovery reconciles promotion before/after the DB ready checkpoint. Process-crash tests do not prove universal power-loss durability.

Ready output is `~/Audiobooks/JOB-rREV/`: `book.m4b`, `source.html`, `companion.json`, `companion.vtt`, `report.json`, `manifest.json`. The HTML contains exact lookup text and source locators; source identity points to the retained immutable snapshot in app state. Segment times are precise; word-level forced alignment is not implemented. AAC decode padding differs from source PCM; verified container offsets use PCM chapter boundaries with a 2 ms tolerance.

## Document intake

Use the same `hamr open` command for one document, a folder of page images, or a supported publication inside an archive. The [intake guide](INTAKE.md) covers resident readers, the rare-format helper, page order, and portable originals.

## PDF and OCR

English OCR is available in the ordinary book workflow after `hamr setup --ocr-only` with Tesseract installed. An installed Linux build resumed after an OCR interruption and published a verified two-page scan as a chaptered M4B. [Qualification and scope](../RELEASE.md#scanned-and-mixed-pdfs)

Searchable PDFs with reliable visible text go straight to planning. In a mixed PDF, Hamr retains native text and reads scan insets in their own crops when their boundaries are clear. It keeps competing visible and hidden text observations, checks reliable column geometry, and reports unresolved regions by page. On a uniquely captioned figure, the companion keeps the crop, its recognized labels, and its authored caption together. Captions follow the normal reading policy.

When page OCR reads “T” at the start of a quoted line, Hamr can recheck the line at two larger sizes. It accepts “I” when both reads agree and recover the same surrounding words. The source inventory records the original reading alongside the correction. Use `hamr repair JOB --reimport` to apply current OCR checks to a saved job.

When Tesseract is installed, guided setup offers English scanned-PDF support. Run `hamr setup --ocr-only` to add the pinned English model to an existing installation, or `hamr setup --ocr-profile auto` with your ordinary setup options. The model and notice total about 4.1 MB, with Tesseract supplied by your system. `hamr doctor` reports whether OCR is ready. The model runs on the CPU and recognition stays local. Tesseract can be on PATH or in a user-space tree selected by `AUDIOBOOK_OCR_ROOT`.

If interrupted before a job ID appears, repeat `hamr open` with the same PDF to reuse completed OCR checkpoints. Once you have a job ID, use `hamr resume JOB`. For an existing job held on a page whose OCR engine was missing, enable OCR and use `hamr repair JOB --reimport` before resuming. Large or unresolved regions remain source findings, with their observations available locally for review.

## Cleanup and uninstall

```sh
hamr cleanup --json                 # dry run
hamr cleanup --apply --json         # unreferenced cache and scratch only
hamr cleanup --purge-job JOB --json # inspect intentional source/edit removal
hamr cleanup --purge-job JOB --apply
```

Active, paused and retained jobs pin their verified speech. Saved voices, models, source snapshots and published results survive ordinary cleanup. Explicit job purge removes that job's durable data, then future cleanup may remove its unreferenced clips. Cleanup refuses symlinks; it never follows them or deletes outside app state. Published output is intentionally never removed by cleanup.

To uninstall the app, remove the owned `hamr.1` and `audiobook.1` links under `~/.local/share/man/man1` (or the custom manual directory), its `~/.local/bin/hamr` and `~/.local/bin/audiobook` links and the environment they point into (`hamr-app/venv`, or `audiobook-app/venv` on an upgraded installation). Your app data, models and published books live separately from these installed files. Keep state backed up before upgrades. Reinstalling the wheel leaves state unchanged.

## Development and qualification

```sh
uv sync --python 3.12 --extra test
uv run pytest -q
uv build --wheel
```

The distribution is `hamr`; the existing `audiobook` Python package is retained for compatible integrations and saved qualification launchers. The `hamr` module provides the canonical module entry point. Models, job formats and reference identities are independent of the product name.

Signal fixtures verify recovery and packaging without certifying narration. ASR comparisons can identify missing words and quantities; a matching transcript cannot rule out honking, clipped delivery or other audible artifacts. Listener findings remain visible independently of verifier agreement. They do not block export. Record an issue with:

```sh
hamr review JOB --flag u00003 --reason 'Clipped ending at 01:03:52' --json
# After checking the current take against its source and completing required QA:
hamr review JOB --accept u00003 --expect-pcm SHA256 --reason 'Checked the complete replacement passage' --json
```

Release archives include the program, voice references, approved listening samples, Linux manual and required installation inputs. The [release notes](../RELEASE.md) record what has been qualified.

```sh
uv build
python3 tools/check_release.py
```

The checker validates archive membership and asset identities. Keep private book and job material in app state.

For shell completion, load the output of `hamr completion bash`, `hamr completion zsh` or `hamr completion fish` using your shell's usual completion setup. For a one-session Bash example, use `source <(hamr completion bash)`.
