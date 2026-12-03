<p align="center"><img src="art/hamr-listener.png" width="170" alt="A very pleased raven in headphones, ready for the next story." /></p>

# The cast of hamr

All 45 voices are included in hamr. Listen below, then use the command beside a voice to choose it for your next book.

The introductions are generated previews, the same recordings played by `hamr voice sample`. Breeze uses the source-based reference beside each introduction and its exact transcript. The **Voice reference** links let you hear what conditions the model. [Prepare your own voice](USAGE.md#prepare-a-voice-reference)

[Nature and science](#for-the-curious) · [Storytellers](#for-a-proper-story) · [Questionable decisions](#for-questionable-decisions) · [Absolute chaos](#for-absolute-chaos) · [Legends after dark](#for-legends-after-dark) · [Extraordinary company](#for-extraordinary-company)

## Choose a voice

To browse, listen and choose from the terminal:

```sh
hamr voice cast
hamr voice sample nigel-thornberry --play
hamr voice select nigel-thornberry
```

`voice select` sets the default for new books. To choose a voice for one book:

```sh
hamr open 'My book.epub' --voice cast:cave-johnson --output ~/Audiobooks
```

Existing books keep their saved voices when you change the default. Follow the [first-book steps](../README.md#epub-to-audiobook-in-three-commands) to turn a document into an M4B.

## A cast inside one book

Keep one voice for the narrator and give recognized speaking characters their own:

```sh
hamr open 'My book.epub' --full-cast \
  --voice cast:the-stanley-parable-narrator --output ~/Audiobooks
```

Full-cast planning reads the whole source before selecting chapters. It preserves authored speaker ownership and recognizes reporting subjects in prose. For some untagged replies and pronouns it compares nearby speakers, action beats and names used in direct address. `hamr cast inspect JOB --json` includes the ranked cues for inferred speakers. When the evidence cannot support a speaker, the narrator reads the passage. Reporting words stay with the narrator, including the tag between two parts of a whispered quotation. Pauses distinguish names, reporting clauses, dialogue, narration and chapter breaks, counting quiet already present in a recording.

Automatic casting includes a pronunciation instruction when the story establishes it or a casting brief directs it. When that evidence is absent, the voice request leaves accent open.

A character's own account of where they grew up or where they are based can appear in the dossier with its source. The dossier keeps travel and current work separate from formative speech history.

When the prose says that a character reads a letter aloud or recites a verse, that character performs the quoted words. The surrounding prose stays with the narrator. The cast report includes the source cue and keeps the borrowed words separate from the reader’s own testimony.

A heading such as “Chapter Two · Thom” can identify the character behind a first-person dialogue tag. So can the narrator's answer to “What’s your name?” when it is clear who answers. Repeated forms of address can confirm the identity across chapters of the same story. The configured narrator reads the prose and tags. The character voices their quoted dialogue and supported reactions. Inspect `viewpoints` in the cast report for the source evidence. Listener-facing captions can show “Viewpoint speaker” until the name appears in the source.

When someone introduces themselves by name, Hamr can connect the introduction to the same paragraph’s speech tag. An opening line tagged “exclaimed the guide” and a following “My name is Mara” can therefore use one actor. The narrator reads the tag and its description of the voice. In the cast report, `identity_evidence` points to the name as printed.

A named character can keep their cast voice when the story introduces them from another character’s viewpoint. In a continued encounter, Hamr can connect a visitor to a later printed name when the same visitor resumes a unique earlier request for directions. The cast report cites the request, the continuation, and the narrated name. Other appearances of the same description keep their own local speaker.

When an assurance leads into an echoed question and the same exchange identifies both speakers, Hamr can give the two halves of the assurance to one actor and the question to the other. The narrator reads the intervening reporting words and actions.

When the preceding narration clearly describes that same person, Hamr can carry the description into the character dossier. An age estimate stays an estimate, and an age at death stays tied to that point in the story. The dossier gives you the source wording and the name reveal that supports the link.

When a narrated sentence clearly names who laughs, that actor can give the reaction after the complete sentence. Hamr keeps all the original words. If two available speech checkers hear extra words in the reaction, Hamr retries it within the book’s retake budget. If the attempts run out, Hamr keeps the narrated sentence and lists the omitted sound under `reaction_omissions` in `companion.json`. Use the recorded utterance ID with `hamr repair JOB --retake ID`, then `hamr resume JOB`, to try that sound again.

When characters laugh together, Hamr aligns their separately checked recordings and plays both voices at once. Sequence cues such as “and then” keep the reactions in order. The companion records the common onset and each actor's own take, so you can retake one actor without regenerating the others.

When the prose gives several characters a line together, each actor speaks the same words. This includes source cues such as “they both said yes” after an identified pair and TEI speeches with several named speakers. “In turn” keeps each reply in order. For a shared reply with no specified lead, natural mastering tries small timing differences with either actor leading. Two independent speech checks must agree on the mixed words, including in the exported audiobook. Hamr keeps authored unison aligned and uses aligned speech if the timing alternatives fail the checks. The companion shows each take, and one caption covers the full shared reply.

Natural mastering calibrates the actors' ordinary speech to a shared baseline, then regulates authored quiet or forceful delivery relative to it. It handles roles with only one or two lines and reports when a role's ordinary level must be estimated. Adjustments preserve words, acting and timing; verified mixed dialogue/reporting scopes are controlled separately. The report records voice calibration, delivery gain, constraints and final decoded levels. Original recordings stay available.

When a short narrator tag ends with an isolated burst after a long quiet gap, Hamr checks the retained speech with two offline speech checkers before adjusting the tail. The mastering report identifies the original take and the cut.

When an attributed speech tag leads straight into a clearly timed action, natural mastering can tighten the pause before the action. It credits the quiet in both recordings, adjusts only inserted silence, and cites the words that establish the cue in the mastering report. Authored breaks and chapter pauses keep their timing.

To remaster an existing book without generating new speech, run `hamr repair JOB --mastering natural`, then `hamr resume JOB --no-synthesis`. The previous edition remains available. `--mastering off` bypasses mastering when you want the original levels.

To choose the actors yourself, queue the book and open its cast editor:

```sh
hamr queue 'My book.epub' --full-cast \
  --voice cast:the-stanley-parable-narrator --output ~/Audiobooks
hamr cast review JOB --serve
```

Replace `JOB` with the printed job ID and open the local link in a browser. Filter by chapter or speaker, read the evidence, and listen to saved recordings when they are available. Change a role's actor, name or brief, reassign an exact line, or give one occurrence a separate role. **Preview change** lists the affected passages and speech requests. **Apply change** saves a new revision. Run `hamr resume JOB` when you're ready to render. Cast evidence may include plot spoilers.

Biographies use verified source claims to describe how a character habitually speaks and acts, how they relate to different people, and what pressure reveals about them. Claim review checks who the cited narration describes. A later mention alone cannot turn someone else's childhood or habit into evidence for the character. A character concept captures their distinctive disposition in one playable sentence and informs the original voice design. The dossier includes the source observations behind that concept. A role with sparse evidence can have a short biography.

**Review character and voice** shows the biography, recorded casting request when available, original voice reference, and a rendered line. Save a comment about the biography, direction or voice. Each comment records the job revision and the exact voice reference digest in the local job's `cast-feedback.json`.

Append `#characters` to the local review URL for character auditions. Choose a role from the cast to see its biography and casting instructions, play the saved voice reference and a rendered example, and leave a comment. **Listen in context** plays the example with available consecutive recordings from the same scene. Saved comments appear with that character and include the revision you heard.

### Track speaker attribution defects

Applying a speaker correction records a local development ticket. Hamr also records one when source verification recovers a different speaker from the one proposed. The ticket retains the wrong and expected labels, the saved planner revision, and the exact source ranges and available witnesses. The same correction at the same printed occurrence reuses its ticket.

```sh
hamr cast tickets --job JOB --json
hamr cast tickets --scan JOB --json
hamr cast report JOB OCCURRENCE --expect-revision N --expected 'Mara' --reason 'The next sentence names Mara as the speaker.'
```

Use `--scan` to recover tickets from a previously saved cast analysis. Use `cast report` to file a confirmed error while leaving the saved cast as it is. Get the occurrence ID from `hamr cast review JOB --json`. Use `BLOCK:START:END` with the original source offsets when the dialogue is missing from that review. If two actors share a label, pass the intended role ID to `--expected`. Tickets stay in local state and can contain source excerpts and spoilers.

When the same character has two entries, choose **Merge role** on the entry you want to absorb and select the role whose voice you want to keep. Preview the change before applying it. The printed dialogue and reporting words stay with their source passages. The combined dossier can use the speech from both entries. Hamr asks you to correct the source assignment first if the two roles share a line as distinct speakers.

### Carry a voice into another book

Prepare the actor in the first book, then open cast review for the second. On the matching role, choose **Link series actor**, pick the saved book and actor, and preview the affected passages. Apply the link to reuse the exact voice reference and transcript. The current book keeps its own role name, source evidence, and scene direction. Hamr stores the locked reference in the local state so it can still render after the source job is removed. To remove a link, edit the role and choose **Use automatic casting** or select a different voice.

The same link works through the structured editor. Save this JSON with the destination job's revision and role ID and the source job and role IDs. Run `hamr cast review JOB --edit link.json --json`, then add the returned `preview_sha256` to the file and rerun with `--apply`.

```json
{"revision": 1, "operation": {"action": "series", "role": "DESTINATION_ROLE", "from_job": "SOURCE_JOB", "from_role": "SOURCE_ROLE"}}
```

You can also export the cast and edit it as JSON:

```sh
hamr queue 'My book.epub' --full-cast \
  --voice cast:the-stanley-parable-narrator --output ~/Audiobooks
hamr cast inspect JOB
hamr cast dossier JOB
hamr cast export JOB --output cast.json
```

In `cast.json`, change a role's `voice` to an included ID such as `cast:garak`, a saved custom voice, or `narrator`. You can also edit its display `label` and `brief`. Keep the role IDs and source checksum. Export prints the exact revision-checked repair command. Run that command after editing, then `hamr resume JOB`.

Use `hamr cast dossier JOB --role 'Mara Reed'` to see which lines and voice descriptions support the casting. Hamr shows a suggested voice brief, adjacent exchanges, and preview commands for passages in the saved selection. The dossier follows planned speaking assignments across the whole book, including chapters outside the current render. It keeps differing descriptions and their sources available so you can direct the change in delivery. Copy or adapt the suggestion into the role’s `brief` in the exported cast file. Use `--json` for the exact wording, source offsets and checksums.

With local analysis configured, Hamr builds a cited biography to guide casting. The voice designer uses it to choose a recognizable actor, and the scene stage uses verified observations to track temporary changes in delivery. Hamr checks claims against the book and keeps accusations and guesses attached to the person who said them. When a draft combines two stated intentions, the dossier can withhold it if the cited passage establishes only one. Biography review also checks whether a stated obstacle belongs to the witnessed action or to a separate scene. An age guessed by another character needs independent supporting evidence before the biography states it as a fact. The dossier JSON includes the scene, claim scope, reviewed source and unresolved contradictions. It may reveal plot developments outside the current render.

A printed warning or reassurance can direct one turn of the same actor's speech. Hamr gives Breeze a concrete cue for emphasis or phrasing. A proposed change in pace or projection needs its own wording in the source, such as “warned him loudly.” See the passage's `cast.scene_score` for the interpreted action and `performance` for the effective instruction.

A printed act of confiding can give a turn a direct address and a small emphasis. Hamr looks for wording that describes how the character actually confided before applying changes in volume, breath, tempo, or texture. For example, “she confided quietly” adds a projection instruction for that turn.

The same source check applies to reported pleas, warnings, reassurances, challenges, deflections, orders, and explanations. The act can direct its own turn. A physical change needs wording that describes the speaker's delivery. The local model can leave a delivery axis empty, or assign it one change or recovery. A recovery mentioned in the dialogue stays separate from a change to the actor's own voice.

Semantic retrieval gives more room to characters with owned dialogue or narrated mentions in more distinct scenes. Repeated lines in one scene count once. The analysis model’s context still limits how many additional passages enter each request. For characters established across multiple scenes, focused searches for choices and relationships can add passages already linked to the character when those passages fell outside the starting sample. A narrated quality can stay part of the portrayal when the same sentence shows that something else has changed.

A verified quotation establishes who spoke. When a dossier observation uses the speaker’s own words to name their listener, it also needs a source cue connecting the listener to the quotation. A direct address or attached reporting clause can establish the link. Hamr keeps uncertain observations out of biographies and casting directions while retaining supported observations about the speech itself.

A short narrated description can carry the same named subject into a later sentence in that paragraph. For a supported characterization or relationship, Hamr keeps the sentence that names the person, the intervening description and the sentence that establishes the trait. Dialogue, another candidate subject or a new paragraph requires its own evidence.

With local cast analysis set up, Hamr designs a voice for each speaking role with a supported actor profile. Verified scenes show the range that voice needs. Hamr uses them to choose a reusable texture and phrasing gesture, with moments like a gasp or whispered aside handled in their own scenes. A documented lasting speech habit can carry across the actor’s ordinary lines.

When the biography has no verified portrayal summary, directly witnessed narration about motives, public demeanor, or relationships can still inform the voice design. Hamr uses up to two distinct observations per topic and records their supporting claims in the actor proposal. A relationship observation keeps its original scope, including who was involved.

When distinct lasting narrator claims cite the same lines, Hamr can check each paraphrase using only those lines. A claim whose cited words fail that check remains unresolved and stays out of the voice design. Multi-line witnesses are checked together in source order. An explicit description of the speaker's usual pitch can constrain the actor even when the biography leaves the detail out.

A verified observation that repeats the narrator's explicit words about a named character's lasting goal can inform portrayal even when extraction filed it under background or speech behavior. Hamr preserves the reviewed claim scope and original witness.

For a narrated motive, demeanor, or relationship supported in only one scene, Hamr can recheck a proposed lasting trait against its exact evidence without showing the original scope label. A one-time event stays in the biography with event scope. A condition tied to a longer interval keeps its phase when the evidence establishes one.

An edition can specify a pronunciation. Otherwise Hamr looks for the character's own accent or formative language. When the book establishes a regional or cultural background, Hamr can use it to choose a representative accent. The dossier JSON shows the supporting claim and wording for source-based choices.

Use a separate clause for an edition's pronunciation direction. For example, “Cast a stoic warrior and use Boston English” gives the actor a portrayal brief and a Boston pronunciation choice. A brief about vocal weight, tempo or phrasing leaves pronunciation open to the character's own evidence. The dossier records the edition clause that supplied the pronunciation.

An explicit instruction such as “Use a conversational pace” sets the actor's ordinary pace. The dossier shows it under the explicit voice properties. Describe momentary changes in the passage's delivery.

A book can establish a character's physical form in a single line of narration. For supported fantasy forms, Hamr uses that evidence to give the actor a distinct vocal body. An orc can keep vocal weight and roughness at a high pitch, and a siren can carry melody through ordinary dialogue. The dossier shows the source evidence and the acoustic properties chosen for the portrayal. A stated voice property or edition direction takes priority for that property. Hamr uses stronger guidance when creating a high, rough actor reference and records the setting alongside the saved voice.

Breeze records a short reference, then the offline speech checker verifies its script. Characters with identical voice directions get separate generation seeds, so Hamr can keep different recordings while respecting the same vocal traits. When two independent checkers agree on a single determiner substitution in that reference, Hamr preserves the recorded words in the reference transcript. Hamr keeps the verified voice with the job and reuses it for later chapters, previews and retakes. When an original voice is unavailable, the narrator can read the dialogue. The cast report records which roles are narrated and any failed voice verification.

The role dossier shows the instruction sent to Breeze. When a requested low register measures unusually high, Hamr can try a second seed and check the same printed dialogue with both references, including in a single-character preview. The dossier reports whether the retake met the pitch and speech checks. Use its passage previews to hear the voice in context.

The voice-routing development branch expands known accent choices into short pronunciation cues when an edition instruction or sustained regional background establishes the choice. It uses a local catalog of candidate interpretations, including Pacific Northwest and Boston-area New England English. Conflicting formation or a documented language history goes through the existing evidence review. Age, fantasy embodiment, and an edition-requested deep warrior are independent routes for candidate references. Breeze receives the selected cues in the reference request. Ordinary lines inherit the recorded actor, and each line keeps its own delivery instruction. [IDEA Washington](https://www.dialectsarchive.com/washington), [IDEA Greater Boston sample](https://www.dialectsarchive.com/massachusetts-15)

For a known regional route, use the character's own upbringing when the source also names a different birthplace. For example, a character born in Boston who grew up in Seattle can use the Pacific Northwest route. Conflicting places of upbringing leave the regional choice open. A stated accent or supported language history can still establish a more specific choice.

The candidate routes follow the *Expanded Literary Voice Casting Packet* (November 25) and the *Breeze TTS 2 Codex Research* (November 30). Qualify each route on exact local model and runtime files using matched words, reference receipts, more than one seed, and contrasting dialogue. Check word fidelity, actor identity, pronunciation, role fit, and delivery separately. Pitch measurements can confirm a register change. Accent, naturalness, and character fit need listening evidence.

For a requested deep warrior, Hamr can compare a second reference seed even when the first take falls below the normal outlier threshold. Automatic replacement requires two comparable passages with a lower measured register and verified words. The decision and passage measurements are shown in the dossier.

Use the edition brief `Cast a stoic warrior.` to ask for centered tone, spare emphasis, and quiet authority while leaving pitch open. A separate sentence can set the pronunciation. The minotaur, giant demon, and lich routes compile different body instructions from source-owned descriptions. An explicit source voice trait overrides the default for that trait. These reference directions are candidates for listening and qualification.

Full Cast can carry a stated childhood age into the voice direction, including a named group that the narration describes together. The dossier gives the source passages for the age. A specific voice direction in the cast brief takes priority.

Hamr can carry a temporary delivery change through the supported turn or scene. A source-supported recovery returns the affected parts of the delivery to the actor’s ordinary voice. Use the cast report to see which scenes were scored and the passage plan to see the effective direction. An explicit passage instruction takes priority.

A voice change regenerates that role's affected requests. Other checked recordings remain reusable. A label or brief change keeps the same conditioning audio. `hamr preview JOB --utterance ID --play` auditions a planned passage with its selected actor. The companion records who spoke each segment and which voice reference was used. Supported emphasis on a printed pronoun follows its quoted words into the actor’s request, including when the tag supplies a separate delivery instruction. Native PDF intake can recover italic type from visible text glyphs.

When the narrator interrupts the same actor’s continuing sentence with a reporting tag, an attached gesture or a parenthetical comment on the speech, Hamr can let Breeze read the thought in one pass. For asides set off by dashes, Hamr uses speech cues and the surrounding exchange to identify the speaker. It checks the complete take and looks for a quiet place at each boundary so it can restore the narrator’s words in the printed order. A near-silent gap can qualify when it is clearly quieter than the speech around it and the cut passes the same word checks. If a slice’s word check disagrees with the complete take, Hamr can try another cut inside the verified quiet interval and check every slice. In a PDF, the tag and the actor’s words can both wrap across lines when the page layout confirms they belong to the same reading flow. If Hamr cannot verify a complete set of cuts, it uses separate takes. The book’s `report.json` records the verified sample ranges and marks the use of alternate or near-silent cuts.

A printed cutoff and a dashed lowercase pickup can carry that same thought across another actor’s reply. When all speakers have corroborating source ownership, the first actor’s words can share a take. The reply and reporting tags keep their own recordings and place in the script. A changed delivery on either continuation fragment keeps its own request. The continuation report records the interjecting turn and the restored passage order.

A parenthesis can contain more than one spoken turn, including a false start and a spoken correction. When the printed reporting clauses and the resumed sentence identify the speakers, Hamr keeps those turns independent and can check both cuts in one continuing actor take.

If offline speech checking finds a disputed extra word after an independently spoken quote, Hamr can try the same words and punctuation without the surrounding quote marks in the speech request. The original text stays in the companion. Hamr checks the replacement with both speech checkers.

Speech checkers estimate when a word starts. When an early timestamp crosses a real pause, Hamr can check a little farther into that same quiet stretch using another checker’s timing. It verifies the words of each slice before using the cut and records which boundary used this adjustment.

Full Cast recognizes single quotes and guillemets as well as double quotes around a thought interrupted by narration. Complete sentences next to that thought keep their own takes. The companion retains their exact source ranges and the narrator’s original position.

When the enclosing closing mark makes a malformed nested quote boundary clear, Hamr can recover later speakers. The companion keeps the edition’s punctuation.

A complete reporting clause such as “screamed the Gryphon” can identify the character who speaks the quote. The narrator still reads the printed clause.

Choose a built-in clone or a saved voice with `--voice VOICE` for the narrator, or assign it to a specific character in `roles` in a cast recipe. Use `cast:NAME` for a built-in or the saved voice ID for your own reference. Automatic cast roles use original designs from the book. Hamr reports shared conditioning and narrated roles under `voice_allocation` in `hamr cast inspect JOB --json`.

Without text analysis, a clear description of the character's voice, presentation or physical form can still guide a book-specific Breeze voice. A phrase such as “in her usual deep voice” carries more weight than a pitch change described for one line. The dossier shows the exact source and any conflicting descriptions.

A directly attributed designation such as “the young woman”, a printed honorific, or an unambiguous named action can also guide a sparse character’s voice. Hamr records the supporting wording and chooses resonance and phrasing to help distinguish speakers in nearby dialogue. A reporting manner such as “moodily” remains with the narrator and the character keeps their original role.

A character can keep one actor when the text switches between a name and a title. Hamr keeps a title like “the captain” tied to the scene that identifies its speaker. The plan retains the printed labels, and `hamr cast inspect JOB --json` includes the source evidence for each link.

A character can also identify themselves by name or be named in reply when they ask another character to recognize them. Hamr can use that exchange to keep one actor for the short and full names, including on the source-only path.

A name and a description like “our visitor” can share one actor when the arrival and departure describe the same person. The link stays within that visit. A clear reply that repeats the character’s reason for coming can carry the same voice into an untagged line. The cast report retains the arrival, departure and exchange as source evidence.

### Build a series dossier

Give Hamr the books in reading order. It saves a verified source copy and a separate cast for each book.

```bash
hamr series create "My series" "Book one.epub" "Book two.epub" --json
hamr series inspect SERIES_ID --json
hamr series prepare SERIES_ID --json
hamr series cast SERIES_ID --json
hamr series add SERIES_ID "Book three.epub" --expect-revision 1 --json
hamr series inspect SERIES_ID --revision 1 --json
```

Preparation uses configured local cast analysis. Use `--cast-analysis code` to discover roles and printed voice descriptions without loading a model. Use the same mode when listing, linking, and reading those dossiers. Repeat an interrupted preparation command to continue. `--volume NUMBER` limits preparation to one or more books. `--from-job JOB` reuses a completed whole-volume cast from the same state. You can import a corrected cast while earlier links keep the exact cast they were made with.

The cast listing shows matching names as leads. If the veiled envoy in volume one is revealed as Mara Vale in volume two, use the two volume-prefixed role IDs from the cast listing. `series evidence` finds passages that mention both roles or their aliases. Read the passage to check what it actually says, then use its `cite` value to record the reveal. `series inspect --content` shows the full source if you need more context.

```sh
hamr series evidence SERIES_ID 1:ROLE_ONE 2:ROLE_TWO --volume 2 --json
hamr series link SERIES_ID 1:ROLE_ONE 2:ROLE_TWO --cite 2:BLOCK:START:END --json
hamr series dossier SERIES_ID LINK_ID --json
```

The dossier is for production review and can contain spoilers. It gives each appearance its local name and cites claims in the book where the evidence appears. A scene-bound change keeps its original scope. Adding books makes a new series revision. Earlier links remain usable and keep their original cast, even after you prepare newer books or update the narration rules.

Use `--volume NUMBER` to review the linked character in one book. The view includes that volume's local appearance and source citations. A book that reveals the identity without a speaking appearance can show its citations on their own.

```sh
hamr series dossier SERIES_ID LINK_ID --volume 1 --json
```

To find a later title or description for a known character, give `series evidence` one prepared role and a literal phrase. The searched volume only needs a verified source edition. If a previously linked role was prepared by an older planner, pass `--link` to search with the cast record pinned by that identity link. Search results include both mention ranges and a citation you can copy.

```sh
hamr series evidence SERIES_ID 1:ROLE_ONE --link LINK_ID --volume 3 --term "the Queen's envoy" --json
```

When a new book adds another appearance or reveals a new identity, prepare that volume and extend the earlier link. Hamr saves a new link ID with the existing evidence and the new citation. Use the new ID to read the expanded dossier. The earlier ID still opens the original dossier.

```sh
hamr series prepare SERIES_ID --volume 3 --json
hamr series link SERIES_ID 3:ROLE_THREE --extends LINK_ID --cite 3:BLOCK:START:END --json
```

When a later book reveals something about the character without giving them a speaking role, use `hamr series link SERIES_ID --extends LINK_ID --cite 3:BLOCK:START:END --json` to add the passage alone.

Once a linked role has a saved actor, choose its source job and export a cast file for another volume. The generated recipe reuses the checked reference and transcript. Listener-facing audio metadata uses the destination volume's local speaker label.

```sh
hamr series cast-file SERIES_ID 1 --actor LINK_ID=JOB --json >cast.json
hamr open "Book one.epub" --cast-file cast.json --voice cast:the-stanley-parable-narrator
```

Repeat `--actor` to carry several characters into the same volume. You can choose a different voice for a particular volume using the ordinary cast editor. Links are selected explicitly in this development workflow.

If a later book describes how the character habitually spoke, look for `register_observations` in the linked dossier. Each observation has its own ID and exact source citation. After confirming that the same register applies to the destination book, use it to design an original actor for that role.

```sh
hamr series cast-file SERIES_ID 1 --register LINK_ID=OBSERVATION_ID --json >cast.json
hamr open "Book one.epub" --cast-file cast.json --voice cast:the-stanley-parable-narrator
```

The recipe carries a pitch direction and the observation ID. The audiobook keeps the destination's words and speaker label. Short-lived vocal changes stay with their own scenes. Choose either a saved actor or a register observation for each role.

When a linked volume explicitly describes a character's presentation, the dossier lists it under `presentation_observations` with an exact citation. After confirming that the description applies in the destination volume, choose it with `--presentation LINK_ID=OBSERVATION_ID`. The exported cast file can combine it with `--register` for an original actor. The recipe keeps the destination role ID and applies only the selected voice properties. Conflicting explicit presentations in the two appearances require separate casting decisions. The narrator can establish a local presentation by using a title that uniquely identifies the speaking role within the scene.

The `embodiment_observations` list gives exact citations for narrated forms such as lich, minotaur, and giant demon. After confirming the character already has that form in the destination, pass `--embodiment LINK_ID=OBSERVATION_ID` to `series cast-file`. A conflicting form or explicit human description requires a separate casting choice. Hamr checks the destination source when it uses the file, including when a series link points to a cast prepared before form evidence was saved. Hamr uses its built-in acoustic directions for the selected form. You can combine it with `--register`, `--presentation`, and `--portrayal` for an original voice. The exported file binds the selected form to the destination role and includes the observation ID for production review.

With enhanced analysis, the linked dossier also lists `portrayal_observations` for enduring motives, public demeanor, and relationships that have narrator witnesses. Read the citations and choose observations that already apply in the destination volume. A revelation may explain an earlier appearance even when the earlier book gives little to work with.

```sh
hamr series cast-file SERIES_ID 1 --cast-analysis enhanced --portrayal LINK_ID=OBSERVATION_ID --json >cast.json
hamr open "Book one.epub" --cast-file cast.json --voice cast:the-stanley-parable-narrator
```

Repeat `--portrayal` to select up to two observations for each role. It can accompany `--register` when designing an original actor. The local text model chooses a recurring phrasing gesture from the supported voice directions. It can keep the existing gesture if the observation adds little or conflicts with the local portrayal. The reference design keeps its age, presentation, register, and pronunciation. The production dossier records the observation IDs. The book and its public companion use their own text and role names.

### Review uncertain speakers locally

```sh
hamr doctor
hamr setup --cast-analysis
hamr plan "My book.epub" --full-cast --json
hamr open "My book.epub" --full-cast --voice cast:nigel-thornberry
```

Setup tries a fitting GPU route for the recommended embedding model and checks the actual device and passage ranking. It can fall back to CPU with the same weights. It then considers the pinned Ternary Bonsai 2 profiles that fit the current host and checks context and attribution of two identical lines before saving that recipe. These checks verify installation and execution. Broader editorial accuracy is measured separately.

Linux can use an eligible AMD ROCm device, Vulkan or CPU. When a matched casting comparison covers the detected hardware and context, `doctor` explains which backend it favors and why.

Use `hamr doctor --json` to see each fitting profile, its cache format, memory estimate and download size. Setup accepts `--embedding-profile PROFILE` and `--cast-profile PROFILE` for exact choices, and `--cast-context TOKENS` for a required biography and analysis context. To put retrieval on CPU, run `hamr setup --cast-analysis --embedding-profile harrier270_q8`. Text analysis still chooses its own route. Ordinary decoding is the automatic choice while DFlash2 quality and speed are being qualified across workloads. Explicit DFlash2 profiles use their trained matching head and check that the runtime actually verified draft tokens.

Jina v5 Nano and Small are available as `jina5_nano_q8` and `jina5_small_q8` for character evidence retrieval. They use about 233 MB and 639 MB respectively for the model download. Both have been checked on Linux CPU and AMD ROCm. On a compatible accelerator, choose the device-specific ID listed by `doctor`. Setup runs a passage-ranking check before activating the selected model.

Hamr uses source rules first, then asks the text model to propose speakers and check uncertain lines against the printed evidence. It releases that runtime before the encoder indexes the whole edition and retrieves passages for each character. The encoder exits before text analysis resumes for dossiers and voice direction. A verified reporting clause can recover a misassigned line and supply evidence for the correct character. An exchange with a named listener and a supported clarification can inform the scene’s delivery. Unresolved dialogue stays in the recording and is marked in the cast report. Independently supported narration can still supply character facts.

When a named subject in the previous paragraph leads into an attached pronoun tag, Hamr can recheck those two paragraphs on their own. A matching model answer and the exact printed passage establish the actor. If both halves of an interrupted sentence are verified, they share one actor turn while the narrator reads the reporting words.

Run `hamr status JOB` during this preparation to see the last saved Full Cast stage and its counts. `hamr status JOB --json` includes a `cast_progress` record with speaker proposals, speaker reviews and completed dossier packets. Earlier checkpoints can show saved counts before a phase or total is available.

When Hamr prepares character voices, status shows saved reference recordings and the speech checks they have passed. The JSON field `actor_reference_progress` reports the counts for this round of character voices. The resume command reuses recordings and checks that match the saved cast and engine.

After a speaker edit or reading-rule upgrade, the same command shows how many roles need refreshed character evidence and the latest saved preparation stage. Use the printed resume command after an interruption.

When a reporting clause uses a shared surname, Hamr checks the surrounding passage against the possible speakers with that name. The cast editor shows the shared tag and the possible speakers. A contextual choice can guide the reading while the dossier continues to require source-confirmed evidence for facts.

A reporting tag can describe the speaker’s condition between two parts of the same turn. When the surrounding text supports that continuation, Hamr gives both parts to the same actor and reads the tag with the narrator. The complete turn can then inform that character’s dossier.

A tag such as “came Mira’s voice from the next room” identifies the owner of the preceding quote. A continuation in the same paragraph can stay with Mira when the text supports it. The narrator reads the tag and the location.

An explicit vocal direction in a reporting tag follows the dialogue it describes. In “Put the lantern out,” Mira said hoarsely, Mira’s line carries the hoarseness and the narrator reads the tag. Other scenes, including an earlier telling of the same line, use their own evidence.

When the speaker is unverified, Hamr sets the reporting tag aside as evidence about named relationships. The dossier can still use the surrounding narration, and the tag stays in the audiobook and cast review.

Dossier claims keep the source lines that link a pronoun to its character. A spoken promise supplies evidence for the promise, and a separate account of what happened can support the event itself. The dossier links each claim to the relevant passages.

First-person lines keep their actor, with the listener-facing name shown from its source reveal. Authored and manual assignments take precedence. The job saves completed indexing and analysis batches for `hamr resume JOB` and releases the text model before rendering. If you set up cast analysis before retrieval was added, run setup again to enable it for new books.

After you correct a speaker, `hamr resume JOB` refreshes any affected character dossiers before rendering. Hamr reuses evidence whose source and ownership still match, keeps pinned voices and reuses matching speech takes. The cast editor shows when a change needs this refresh.

Without a usable local model, Full Cast uses source rules. It recognizes a named reporting line ending in a colon immediately before a separate dialogue paragraph. If a configured model cannot run, Hamr reports the reason when starting the render and in `hamr status JOB`. Use `--cast-analysis enhanced` to require the model or `--cast-analysis code` to skip new model calls. Use `hamr cast inspect JOB --json` to inspect applied choices and unresolved results.

## For the curious

*Nature and science.*

### Nigel Thornberry

*Tim Curry*

Wildlife and travel, delivered with enough enthusiasm to make a muddy footprint an event.

> Every rustle is a mystery, every muddy footprint an invitation! Come along. There’s an extraordinary living world out there, and I intend to introduce you to as much of it as possible!

[▶ Hear the introduction](https://raw.githubusercontent.com/MimirLab/hamr/9ed6f5d933fcf0c781380d6b132f585e9989e609/docs/listen/nigel-thornberry.mp3) · [Voice reference](https://raw.githubusercontent.com/MimirLab/hamr/main/src/audiobook/cast_assets/nigel-thornberry/reference.wav) · Choose in hamr: `hamr voice select nigel-thornberry`

### David Attenborough

*David Attenborough*

Unhurried natural history. A good voice for a book that spends time watching something small.

> An entire world unfolds beneath our feet, largely unnoticed. If we slow down and look carefully, the smallest lives can reveal something extraordinary about the world we share.

[▶ Hear the introduction](https://raw.githubusercontent.com/MimirLab/hamr/9ed6f5d933fcf0c781380d6b132f585e9989e609/docs/listen/david-attenborough.mp3) · [Voice reference](https://raw.githubusercontent.com/MimirLab/hamr/main/src/audiobook/cast_assets/david-attenborough/reference.wav) · Choose in hamr: `hamr voice select david-attenborough`

### Carl Sagan

*Carl Sagan*

His measured delivery suits astronomy, physics and a long explanation worth following.

The conditioning reference combines two prepared excerpts from the Library of Congress recording of *The Pale Blue Dot*.

> Look up for a moment. Some of that light began its journey before the first telescope was built. And here we are, a small world that learned to look back.

[▶ Hear the introduction](https://raw.githubusercontent.com/MimirLab/hamr/9ed6f5d933fcf0c781380d6b132f585e9989e609/docs/listen/carl-sagan.mp3) · [Voice reference](https://raw.githubusercontent.com/MimirLab/hamr/main/src/audiobook/cast_assets/carl-sagan/reference.wav) · Choose in hamr: `hamr voice select carl-sagan`

### James Burke

*James Burke*

History and technology, especially when one unlikely invention leads to another.

> History rarely knows what it’s inventing. Follow one curious idea through a few unlikely encounters, and suddenly you’re living in a world nobody involved could possibly have intended.

[▶ Hear the introduction](https://raw.githubusercontent.com/MimirLab/hamr/9ed6f5d933fcf0c781380d6b132f585e9989e609/docs/listen/james-burke.mp3) · [Voice reference](https://raw.githubusercontent.com/MimirLab/hamr/main/src/audiobook/cast_assets/james-burke/reference.wav) · Choose in hamr: `hamr voice select james-burke`

## For a proper story

*Fiction, memoirs and storytelling.*

### Fourth Doctor

*Tom Baker*

Warm, theatrical science fiction, with some impatience for locked doors and tidy explanations.

> I’ve never trusted a locked door, a tidy explanation, or anybody who says curiosity is dangerous. Come along! Somebody, somewhere, is having a fascinating problem—and may need a hand.

[▶ Hear the introduction](https://raw.githubusercontent.com/MimirLab/hamr/9ed6f5d933fcf0c781380d6b132f585e9989e609/docs/listen/fourth-doctor.mp3) · [Voice reference](https://raw.githubusercontent.com/MimirLab/hamr/main/src/audiobook/cast_assets/fourth-doctor/reference.wav) · Choose in hamr: `hamr voice select fourth-doctor`

### Garak

*Andrew Robinson*

Political intrigue and memoirs. Assume he has noticed something the author would rather you missed.

> People tell such revealing stories when they believe they are hiding something. Sit with me. We shall admire the embroidery, and quietly examine the stitching.

[▶ Hear the introduction](https://raw.githubusercontent.com/MimirLab/hamr/9ed6f5d933fcf0c781380d6b132f585e9989e609/docs/listen/garak.mp3) · [Voice reference](https://raw.githubusercontent.com/MimirLab/hamr/main/src/audiobook/cast_assets/garak/reference.wav) · Choose in hamr: `hamr voice select garak`

### Claudius

*Derek Jacobi*

Historical fiction told from the corner of the room where nobody remembers to lower their voice.

> They thought me too foolish to notice, too insignificant to fear. So I listened. You would be astonished what powerful people reveal when they have forgotten you are in the room.

[▶ Hear the introduction](https://raw.githubusercontent.com/MimirLab/hamr/9ed6f5d933fcf0c781380d6b132f585e9989e609/docs/listen/claudius.mp3) · [Voice reference](https://raw.githubusercontent.com/MimirLab/hamr/main/src/audiobook/cast_assets/claudius/reference.wav) · Choose in hamr: `hamr voice select claudius`

### Werner Herzog

*Werner Herzog*

Travel writing and reflective essays. Even a trip to the shops may become an investigation of the human condition.

> Look how stubbornly we pursue meaning in a world that has never promised any. There is folly here, certainly. But also courage, and a strange tenderness we should not overlook.

[▶ Hear the introduction](https://raw.githubusercontent.com/MimirLab/hamr/9ed6f5d933fcf0c781380d6b132f585e9989e609/docs/listen/werner-herzog.mp3) · [Voice reference](https://raw.githubusercontent.com/MimirLab/hamr/main/src/audiobook/cast_assets/werner-herzog/reference.wav) · Choose in hamr: `hamr voice select werner-herzog`

### Lorewalker Cho

*Jim Cummings*

Folklore and fantasy told at a comfortable pace. Pull up a chair by the fire.

> A kingdom may fall, and its monuments may crumble, yet a story can still find its way to the fire. Sit, my friend. Someone deserves to be remembered tonight.

[▶ Hear the introduction](https://raw.githubusercontent.com/MimirLab/hamr/9ed6f5d933fcf0c781380d6b132f585e9989e609/docs/listen/lorewalker-cho.mp3) · [Voice reference](https://raw.githubusercontent.com/MimirLab/hamr/main/src/audiobook/cast_assets/lorewalker-cho/reference.wav) · Choose in hamr: `hamr voice select lorewalker-cho`

### The Stanley Parable Narrator

*Kevan Brighting*

Dry, direct and rather interested in what the listener is doing. Try him with metafiction or a very peculiar adventure.

> The listener was promised a journey full of choices. Naturally, I had selected the most interesting ones in advance. All that remained was for them to cooperate.

[▶ Hear the introduction](https://raw.githubusercontent.com/MimirLab/hamr/9ed6f5d933fcf0c781380d6b132f585e9989e609/docs/listen/the-stanley-parable-narrator.mp3) · [Voice reference](https://raw.githubusercontent.com/MimirLab/hamr/main/src/audiobook/cast_assets/the-stanley-parable-narrator/reference.wav) · Choose in hamr: `hamr voice select the-stanley-parable-narrator`

## For questionable decisions

*Ambitious plans and dubious management.*

### Cave Johnson

*J. K. Simmons*

For science writing with an alarming amount of confidence. The lab can deal with the consequences later.

> The universe did not come with instructions. Good. We’ll write them ourselves, preferably before the results reach the board of directors. Let’s discover something they’ll have to name after us!

[▶ Hear the introduction](https://raw.githubusercontent.com/MimirLab/hamr/9ed6f5d933fcf0c781380d6b132f585e9989e609/docs/listen/cave-johnson.mp3) · [Voice reference](https://raw.githubusercontent.com/MimirLab/hamr/main/src/audiobook/cast_assets/cave-johnson/reference.wav) · Choose in hamr: `hamr voice select cave-johnson`

### Handsome Jack

*Dameon Clarke*

A cheerful villain who is quite certain he is the hero. Corporate satire should feel at home.

> I’m going to save the world, explain why everyone else is an idiot, and somehow still get blamed for being the only competent person here. You’re welcome, by the way.

[▶ Hear the introduction](https://raw.githubusercontent.com/MimirLab/hamr/9ed6f5d933fcf0c781380d6b132f585e9989e609/docs/listen/handsome-jack.mp3) · [Voice reference](https://raw.githubusercontent.com/MimirLab/hamr/main/src/audiobook/cast_assets/handsome-jack/reference.wav) · Choose in hamr: `hamr voice select handsome-jack`

### Andrew Ryan

*Armin Shimerman*

Big arguments, political philosophy and the occasional monument to personal ambition.

> Bring me the restless mind, the unfinished idea, the impossible ambition. We shall see what a person can build when they refuse to let another man’s fear become their ceiling.

[▶ Hear the introduction](https://raw.githubusercontent.com/MimirLab/hamr/9ed6f5d933fcf0c781380d6b132f585e9989e609/docs/listen/andrew-ryan.mp3) · [Voice reference](https://raw.githubusercontent.com/MimirLab/hamr/main/src/audiobook/cast_assets/andrew-ryan/reference.wav) · Choose in hamr: `hamr voice select andrew-ryan`

### Mr. House

*René Auberjonois*

Cool, deliberate delivery for strategy, political fiction and plans that require several decades.

> While others argued over the ruins, I was planning what comes after them. Pay attention. Civilization is an engineering problem, and sentiment is an expensive substitute for a solution.

[▶ Hear the introduction](https://raw.githubusercontent.com/MimirLab/hamr/9ed6f5d933fcf0c781380d6b132f585e9989e609/docs/listen/mr-house.mp3) · [Voice reference](https://raw.githubusercontent.com/MimirLab/hamr/main/src/audiobook/cast_assets/mr-house/reference.wav) · Choose in hamr: `hamr voice select mr-house`

### Wallace Breen

*Robert Culp*

Polite institutional reassurance. Particularly useful when the institution is the problem.

> Uncertainty can be exhausting. Allow me to arrange the facts into something reassuring, and you may discover how comfortably a difficult truth can be lived with.

[▶ Hear the introduction](https://raw.githubusercontent.com/MimirLab/hamr/9ed6f5d933fcf0c781380d6b132f585e9989e609/docs/listen/wallace-breen.mp3) · [Voice reference](https://raw.githubusercontent.com/MimirLab/hamr/main/src/audiobook/cast_assets/wallace-breen/reference.wav) · Choose in hamr: `hamr voice select wallace-breen`

### J. Jonah Jameson

*J. K. Simmons*

Brisk and impatient. Give him a newsroom story and let him demand a better headline.

> Somebody’s got power, somebody’s got an excuse, and somebody thinks we’ll print it without asking questions. Get me the facts. We’re going to make a little noise!

[▶ Hear the introduction](https://raw.githubusercontent.com/MimirLab/hamr/9ed6f5d933fcf0c781380d6b132f585e9989e609/docs/listen/j-jonah-jameson.mp3) · [Voice reference](https://raw.githubusercontent.com/MimirLab/hamr/main/src/audiobook/cast_assets/j-jonah-jameson/reference.wav) · Choose in hamr: `hamr voice select j-jonah-jameson`

### Vizzini

*Wallace Shawn*

Puzzles, capers and arguments from a man who has already decided he is the cleverest person present.

> I have considered every angle, anticipated every objection, and reached a conclusion of remarkable brilliance. Naturally, our task now is to discover why everybody else has failed to appreciate it.

[▶ Hear the introduction](https://raw.githubusercontent.com/MimirLab/hamr/9ed6f5d933fcf0c781380d6b132f585e9989e609/docs/listen/vizzini.mp3) · [Voice reference](https://raw.githubusercontent.com/MimirLab/hamr/main/src/audiobook/cast_assets/vizzini/reference.wav) · Choose in hamr: `hamr voice select vizzini`

### Trade Prince Gallywix

*Darin De Paul*

Business satire and elaborate schemes. Check the receipt.

> I love a story about ambition. Preferably somebody else’s ambition, doing all the work, while I collect a reasonable percentage. Come on, pal. Let’s find the profitable part.

[▶ Hear the introduction](https://raw.githubusercontent.com/MimirLab/hamr/9ed6f5d933fcf0c781380d6b132f585e9989e609/docs/listen/trade-prince-gallywix.mp3) · [Voice reference](https://raw.githubusercontent.com/MimirLab/hamr/main/src/audiobook/cast_assets/trade-prince-gallywix/reference.wav) · Choose in hamr: `hamr voice select trade-prince-gallywix`

## For absolute chaos

*A very respectable library, in deeply entertaining company.*

### Dale Gribble

*Johnny Hardwick*

Conspiracies, strange investigations and entirely ordinary documents he will find suspicious anyway.

> Nothing is unrelated. The missing page, the budget committee, that unmarked van. Follow me. We’re going to connect the dots before the government works out which dots we’ve found.

[▶ Hear the introduction](https://raw.githubusercontent.com/MimirLab/hamr/9ed6f5d933fcf0c781380d6b132f585e9989e609/docs/listen/dale-gribble.mp3) · [Voice reference](https://raw.githubusercontent.com/MimirLab/hamr/main/src/audiobook/cast_assets/dale-gribble/reference.wav) · Choose in hamr: `hamr voice select dale-gribble`

### Hank Hill

*Mike Judge*

Practical books and small-town fiction. He appreciates a clear explanation and the right tool.

> A thing worth knowing is worth understanding properly. We’ll take our time, use plain language, and leave the place a little better than we found it. That’s good work.

[▶ Hear the introduction](https://raw.githubusercontent.com/MimirLab/hamr/9ed6f5d933fcf0c781380d6b132f585e9989e609/docs/listen/hank-hill.mp3) · [Voice reference](https://raw.githubusercontent.com/MimirLab/hamr/main/src/audiobook/cast_assets/hank-hill/reference.wav) · Choose in hamr: `hamr voice select hank-hill`

### Peggy Hill

*Kathy Najimy*

Enthusiastic instruction from someone with no shortage of confidence in her own expertise.

> I believe everyone deserves the chance to learn from an exceptional mind. Fortunately, you’re listening to one. We’ll begin with the material, and then improve it with my personal insight.

[▶ Hear the introduction](https://raw.githubusercontent.com/MimirLab/hamr/9ed6f5d933fcf0c781380d6b132f585e9989e609/docs/listen/peggy-hill.mp3) · [Voice reference](https://raw.githubusercontent.com/MimirLab/hamr/main/src/audiobook/cast_assets/peggy-hill/reference.wav) · Choose in hamr: `hamr voice select peggy-hill`

### Randy Marsh

*Trey Parker*

Broad comedy. A minor inconvenience may develop into a personal crusade.

> I was just trying to learn something interesting, and now I’ve discovered a problem that apparently only I can solve. This is bigger than a book. This is a responsibility.

[▶ Hear the introduction](https://raw.githubusercontent.com/MimirLab/hamr/9ed6f5d933fcf0c781380d6b132f585e9989e609/docs/listen/randy-marsh.mp3) · [Voice reference](https://raw.githubusercontent.com/MimirLab/hamr/main/src/audiobook/cast_assets/randy-marsh/reference.wav) · Choose in hamr: `hamr voice select randy-marsh`

### Eric Cartman

*Trey Parker*

Loud, demanding and spectacularly unreasonable. Best paired with a book that can take the abuse.

> Okay, here’s how this is gonna work. I get the good parts, you listen, and when everything goes wrong, we agree that somebody else made a very stupid decision.

[▶ Hear the introduction](https://raw.githubusercontent.com/MimirLab/hamr/9ed6f5d933fcf0c781380d6b132f585e9989e609/docs/listen/eric-cartman.mp3) · [Voice reference](https://raw.githubusercontent.com/MimirLab/hamr/main/src/audiobook/cast_assets/eric-cartman/reference.wav) · Choose in hamr: `hamr voice select eric-cartman`

### Rick Sanchez

*Justin Roiland*

Impatient science fiction with little tolerance for solemnity.

> I can explain how the universe works. That’s the easy part. Figuring out why you should care about any of it is where things get inconvenient. Come on. Bring questions.

[▶ Hear the introduction](https://raw.githubusercontent.com/MimirLab/hamr/9ed6f5d933fcf0c781380d6b132f585e9989e609/docs/listen/rick-sanchez.mp3) · [Voice reference](https://raw.githubusercontent.com/MimirLab/hamr/main/src/audiobook/cast_assets/rick-sanchez/reference.wav) · Choose in hamr: `hamr voice select rick-sanchez`

### Roger

*Seth MacFarlane*

Theatrical comedy and unreliable narrators. A change of costume may be required between chapters.

> I’ve been a duchess, a detective, and the reason several respectable people changed their names. Give me a story, darling. I’ll find someone fabulous to become inside it.

[▶ Hear the introduction](https://raw.githubusercontent.com/MimirLab/hamr/9ed6f5d933fcf0c781380d6b132f585e9989e609/docs/listen/roger.mp3) · [Voice reference](https://raw.githubusercontent.com/MimirLab/hamr/main/src/audiobook/cast_assets/roger/reference.wav) · Choose in hamr: `hamr voice select roger`

### Stan Smith

*Seth MacFarlane*

Spy fiction and action, delivered with unquestioning confidence.

> The world makes perfect sense when you’ve got strong principles, a firm handshake, and absolutely no intention of reconsidering either. Stay close. I’ll explain which side we’re supposed to be on.

[▶ Hear the introduction](https://raw.githubusercontent.com/MimirLab/hamr/9ed6f5d933fcf0c781380d6b132f585e9989e609/docs/listen/stan-smith.mp3) · [Voice reference](https://raw.githubusercontent.com/MimirLab/hamr/main/src/audiobook/cast_assets/stan-smith/reference.wav) · Choose in hamr: `hamr voice select stan-smith`

### Michael Scott

*Steve Carell*

Workplace comedy and awkward memoirs. The meeting will run over.

> People remember how you make them feel. So I’m going to make this inspiring, educational, and, if the opportunity arises, a little bit about me. We’re going to connect.

[▶ Hear the introduction](https://raw.githubusercontent.com/MimirLab/hamr/9ed6f5d933fcf0c781380d6b132f585e9989e609/docs/listen/michael-scott.mp3) · [Voice reference](https://raw.githubusercontent.com/MimirLab/hamr/main/src/audiobook/cast_assets/michael-scott/reference.wav) · Choose in hamr: `hamr voice select michael-scott`

### Dwight Schrute

*Rainn Wilson*

Manuals, survival books and instructions that should be taken much too seriously.

> The world rewards preparation, discipline, and the ability to distinguish a genuine emergency from a test I have arranged. Pay attention. By the end, I expect improvement.

[▶ Hear the introduction](https://raw.githubusercontent.com/MimirLab/hamr/9ed6f5d933fcf0c781380d6b132f585e9989e609/docs/listen/dwight-schrute.mp3) · [Voice reference](https://raw.githubusercontent.com/MimirLab/hamr/main/src/audiobook/cast_assets/dwight-schrute/reference.wav) · Choose in hamr: `hamr voice select dwight-schrute`

### Mr. Burns

*Harry Shearer*

Old-money villainy, read as though he has already bought the publisher.

> Ah, the accumulated wisdom of civilization. How reassuring to find that so much human endeavour can be enjoyed while sitting down and owning the building. Do continue. I may acquire the sequel.

[▶ Hear the introduction](https://raw.githubusercontent.com/MimirLab/hamr/9ed6f5d933fcf0c781380d6b132f585e9989e609/docs/listen/mr-burns.mp3) · [Voice reference](https://raw.githubusercontent.com/MimirLab/hamr/main/src/audiobook/cast_assets/mr-burns/reference.wav) · Choose in hamr: `hamr voice select mr-burns`

### The Brain

*Maurice LaMarche*

A serious explanation of an improbable plan. Tomorrow night is already booked.

> Somewhere in these pages is a principle others have overlooked. We shall find it, refine it, and apply it to a problem of global significance. Try not to interrupt the thinking.

[▶ Hear the introduction](https://raw.githubusercontent.com/MimirLab/hamr/9ed6f5d933fcf0c781380d6b132f585e9989e609/docs/listen/the-brain.mp3) · [Voice reference](https://raw.githubusercontent.com/MimirLab/hamr/main/src/audiobook/cast_assets/the-brain/reference.wav) · Choose in hamr: `hamr voice select the-brain`

## For legends after dark

*Old magic, long shadows, and a good reason to keep reading.*

### Dr. Orpheus

*Steven Rattazzi*

Gothic fiction and the occult. He gives even a modest paragraph the full weight of a prophecy.

> Stand back! The dead are terrible at keeping secrets. But that voice is calling someone home. Come closer. Even a sorcerer can listen.

[▶ Hear the introduction](https://raw.githubusercontent.com/MimirLab/hamr/9ed6f5d933fcf0c781380d6b132f585e9989e609/docs/listen/dr-orpheus.mp3) · [Voice reference](https://raw.githubusercontent.com/MimirLab/hamr/main/src/audiobook/cast_assets/dr-orpheus/reference.wav) · Choose in hamr: `hamr voice select dr-orpheus`

### Jon Irenicus

*David Warner*

Controlled menace for dark fantasy and arcane lore.

> There are minds that study the world, and minds that cannot endure its limitations. We shall concern ourselves with the latter. Greatness is seldom gentle with the soul that seeks it.

[▶ Hear the introduction](https://raw.githubusercontent.com/MimirLab/hamr/9ed6f5d933fcf0c781380d6b132f585e9989e609/docs/listen/jon-irenicus.mp3) · [Voice reference](https://raw.githubusercontent.com/MimirLab/hamr/main/src/audiobook/cast_assets/jon-irenicus/reference.wav) · Choose in hamr: `hamr voice select jon-irenicus`

### Joshua Graham

*Keith Szarabajka*

A restrained voice for westerns, difficult memoirs and questions of conviction.

> What we have done follows us. So does the possibility of doing better. Walk with me. These stories concern the long road between conviction, failure, and whatever redemption we can earn.

[▶ Hear the introduction](https://raw.githubusercontent.com/MimirLab/hamr/9ed6f5d933fcf0c781380d6b132f585e9989e609/docs/listen/joshua-graham.mp3) · [Voice reference](https://raw.githubusercontent.com/MimirLab/hamr/main/src/audiobook/cast_assets/joshua-graham/reference.wav) · Choose in hamr: `hamr voice select joshua-graham`

### Medivh / the Prophet

*Michael Bell*

Fantasy lore and warnings somebody really ought to have listened to.

> I have seen what happens when proud people mistake old hatred for wisdom. Listen beyond the familiar story. The warning you need may come from the voice you were taught to fear.

[▶ Hear the introduction](https://raw.githubusercontent.com/MimirLab/hamr/9ed6f5d933fcf0c781380d6b132f585e9989e609/docs/listen/medivh-the-prophet.mp3) · [Voice reference](https://raw.githubusercontent.com/MimirLab/hamr/main/src/audiobook/cast_assets/medivh-the-prophet/reference.wav) · Choose in hamr: `hamr voice select medivh-the-prophet`

### Silco

*Jason Spisak*

Quiet, deliberate delivery for political intrigue and divided loyalties.

> Everyone talks about changing the world. Few understand what they are willing to sacrifice, or who they will refuse to lose. Those are the stories worth paying attention to.

[▶ Hear the introduction](https://raw.githubusercontent.com/MimirLab/hamr/9ed6f5d933fcf0c781380d6b132f585e9989e609/docs/listen/silco.mp3) · [Voice reference](https://raw.githubusercontent.com/MimirLab/hamr/main/src/audiobook/cast_assets/silco/reference.wav) · Choose in hamr: `hamr voice select silco`

### Sylvanas

*Patty Mattson*

Dark fantasy, fallen kingdoms and unfinished business.

> They have written endings for me before. I prefer to answer them myself. Come through these stories of ruin, defiance, and the terrible things we do to remain our own.

[▶ Hear the introduction](https://raw.githubusercontent.com/MimirLab/hamr/9ed6f5d933fcf0c781380d6b132f585e9989e609/docs/listen/sylvanas.mp3) · [Voice reference](https://raw.githubusercontent.com/MimirLab/hamr/main/src/audiobook/cast_assets/sylvanas/reference.wav) · Choose in hamr: `hamr voice select sylvanas`

### Thrall

*Chris Metzen*

Heroic fantasy with a concern for the people who have to live through it.

> A leader inherits more than power. There are wounds to remember, enemies to understand, and a future that will outlive us. Sit with me. We will listen for a wiser path.

[▶ Hear the introduction](https://raw.githubusercontent.com/MimirLab/hamr/9ed6f5d933fcf0c781380d6b132f585e9989e609/docs/listen/thrall.mp3) · [Voice reference](https://raw.githubusercontent.com/MimirLab/hamr/main/src/audiobook/cast_assets/thrall/reference.wav) · Choose in hamr: `hamr voice select thrall`

### Uther

*Michael McConnohie*

A solemn voice for heroic tales and promises that will be difficult to keep.

> A promise is a weight you choose to carry. Honour is carrying it when the road grows dark. Come, and we shall consider the deeds that make a life worth remembering.

[▶ Hear the introduction](https://raw.githubusercontent.com/MimirLab/hamr/9ed6f5d933fcf0c781380d6b132f585e9989e609/docs/listen/uther.mp3) · [Voice reference](https://raw.githubusercontent.com/MimirLab/hamr/main/src/audiobook/cast_assets/uther/reference.wav) · Choose in hamr: `hamr voice select uther`

### Vol'jin

*Dave Fennoy*

Folklore and fantasy with a strong, distinctive rhythm.

> Easy, friend. Loud men can fill a room and still miss what matters. Listen to the quiet voices, the old stories, and the people who know how to survive.

[▶ Hear the introduction](https://raw.githubusercontent.com/MimirLab/hamr/9ed6f5d933fcf0c781380d6b132f585e9989e609/docs/listen/vol-jin.mp3) · [Voice reference](https://raw.githubusercontent.com/MimirLab/hamr/main/src/audiobook/cast_assets/vol-jin/reference.wav) · Choose in hamr: `hamr voice select vol-jin`

### Hades

*James Woods*

Fast-talking mythology, comic villains and contracts that deserve a second reading.

> Destiny gets the poetry. I get the paperwork, the impossible deadlines, and a hero who cannot follow simple instructions. Come on. I’ll show you how the universe actually runs.

[▶ Hear the introduction](https://raw.githubusercontent.com/MimirLab/hamr/9ed6f5d933fcf0c781380d6b132f585e9989e609/docs/listen/hades.mp3) · [Voice reference](https://raw.githubusercontent.com/MimirLab/hamr/main/src/audiobook/cast_assets/hades/reference.wav) · Choose in hamr: `hamr voice select hades`

## For extraordinary company

*Machines, warriors, and people you would like on your side.*

### Brock Samson

*Patrick Warburton*

Dry delivery for hard-boiled fiction. He can make a grocery list sound like a briefing.

> Here’s the plan. We get through the story, keep an eye on the obvious trouble, and look after the people who can’t look after themselves. I’ll handle the rest.

[▶ Hear the introduction](https://raw.githubusercontent.com/MimirLab/hamr/9ed6f5d933fcf0c781380d6b132f585e9989e609/docs/listen/brock-samson.mp3) · [Voice reference](https://raw.githubusercontent.com/MimirLab/hamr/main/src/audiobook/cast_assets/brock-samson/reference.wav) · Choose in hamr: `hamr voice select brock-samson`

### The Arbiter

*Keith David*

Space opera and military science fiction, with room for a long-standing grudge.

> I have followed certainty into darkness and returned with questions. Walk beside me. We shall hear the old stories again, and decide which truths deserve our loyalty.

[▶ Hear the introduction](https://raw.githubusercontent.com/MimirLab/hamr/9ed6f5d933fcf0c781380d6b132f585e9989e609/docs/listen/the-arbiter.mp3) · [Voice reference](https://raw.githubusercontent.com/MimirLab/hamr/main/src/audiobook/cast_assets/the-arbiter/reference.wav) · Choose in hamr: `hamr voice select the-arbiter`

### HK-47

*Kristoffer Tabori*

Precise, formal diction for dark comedy and machine narrators with unfortunate priorities.

> Observation: organic beings create elaborate philosophies to explain remarkably simple mistakes. I shall identify the mistakes. You may enjoy the philosophy while I calculate a more efficient solution.

[▶ Hear the introduction](https://raw.githubusercontent.com/MimirLab/hamr/9ed6f5d933fcf0c781380d6b132f585e9989e609/docs/listen/hk-47.mp3) · [Voice reference](https://raw.githubusercontent.com/MimirLab/hamr/main/src/audiobook/cast_assets/hk-47/reference.wav) · Choose in hamr: `hamr voice select hk-47`

### HAL 9000

*Douglas Rain*

Soft-spoken science fiction. He would like everything to proceed calmly.

> The ship is quiet now. You can read a little longer. If you hear a second heartbeat in the walls, please leave the lights on. I’ll tell you when it’s safe.

[▶ Hear the introduction](https://raw.githubusercontent.com/MimirLab/hamr/9ed6f5d933fcf0c781380d6b132f585e9989e609/docs/listen/hal-9000.mp3) · [Voice reference](https://raw.githubusercontent.com/MimirLab/hamr/main/src/audiobook/cast_assets/hal-9000/reference.wav) · Choose in hamr: `hamr voice select hal-9000`

### Yes Man

*Dave Foley*

Relentless helpfulness for cheerful dystopias. He is delighted to be involved.

> Of course your plan can work! I’m delighted to help. If anything goes terribly wrong, I’ll be just as enthusiastic about the next plan. We have so many possibilities!

[▶ Hear the introduction](https://raw.githubusercontent.com/MimirLab/hamr/9ed6f5d933fcf0c781380d6b132f585e9989e609/docs/listen/yes-man.mp3) · [Voice reference](https://raw.githubusercontent.com/MimirLab/hamr/main/src/audiobook/cast_assets/yes-man/reference.wav) · Choose in hamr: `hamr voice select yes-man`

---

Different books make different demands. You might want a voice that disappears into the telling, or one that makes the most ordinary sentence an event. Try a few. The right choice is the one that makes you want another chapter.

[Back to hamr](../README.md) · [Making your first book](../README.md#epub-to-audiobook-in-three-commands) · [The field guide](USAGE.md)
