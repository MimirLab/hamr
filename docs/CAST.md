<p align="center"><img src="art/hamr-listener.png" width="170" alt="A very pleased raven in headphones, ready for the next story." /></p>

# The cast of hamr

Pick a voice you already know or let Hamr design a cast for this particular story. You can listen to all [45 included voices](#for-the-curious) on this page. Full Cast can draw on an entire book to create an original actor for each supported speaking role.

[Choose a narrator](#choose-a-voice) · [Open a Full Cast book](#a-cast-inside-one-book) · [Try a scene](#try-the-locksmith-scene) · [Biography to voice](#from-biography-to-voice) · [Review a book](#review-the-cast) · [Series](#build-a-series-dossier) · [Local analysis setup](#review-uncertain-speakers-locally)

**Reference** · [Speaker identification](#who-gets-the-line) · [Shared lines](#laughter-and-shared-lines) · [Game screens](#give-a-display-a-voice) · [Dossiers](#inspect-the-character-evidence) · [Scene direction](#direct-a-performance) · [Capabilities and limits](FULL_CAST_STATUS.md)

## Try the locksmith scene

After [installing Hamr](../README.md#install-on-linux), save this original scene as `locksmith.txt`. You can inspect the plan without downloading speech or text models.

```text
The Locksmith

“Quiet,” whispered Nessa, “the lock is dreaming.”

The key turned by itself.

“Was that you?” asked Otis.

“Of course,” said Nessa.
```

```sh
hamr plan locksmith.txt --full-cast --cast-analysis code --json
```

Look in `utterances`. Each entry has the printed part it will read and a `cast.label`. The plan picks out a detail that is easy to lose when cutting dialogue into separate recordings.

| Spoken part | Reader | What the plan knows |
| --- | --- | --- |
| “Quiet,” | Nessa | The report just ahead calls for a whisper. |
| whispered Nessa, | Narrator | The storyteller still reads the report. |
| “the lock is dreaming.” | Nessa | The same whisper continues across the report. |
| The key turned by itself. | Narrator | The action belongs to the prose. |
| “Was that you?” | Otis | The following question tag identifies him. |
| “Of course,” | Nessa | Her voice returns. The first line’s whisper has ended. |

The narrator also reads the title and the last two tags. Look for `performance_candidate` on the two whispered fragments. A candidate records a direction. The speech engine still has to perform it.

## From biography to voice

**Try an acting exercise.** Say “Of course” as if you had just pulled off a trick. Now say it as if the lock turned on its own and you desperately need Otis to think you meant that to happen. The words, the speaker and even the voice can stay exactly the same. What changes is what Nessa wants Otis to believe.

A longer story gives Hamr more to work with. Imagine chapters in which Nessa talks her way past a guard, quietly repairs a stranger’s door and makes a joke every time she’s scared. Here is how enhanced casting would use material like that. The readings below illustrate artistic possibilities.

| Part of the process | What changes for the listener |
| --- | --- |
| **Find the speaker** | Source rules read tags, turns and actions. Local text analysis can examine uncertain lines. A later self-introduction can give a name to a voice you heard earlier. |
| **Gather the evidence** | Retrieval searches the edition for descriptions, speech habits, choices and relationships. A boast and a narrator’s account of the same incident can tell different stories. Hamr keeps the passages behind the biography. |
| **Imagine the character** | The creative writer develops a concept into a playable portrait. Perhaps Nessa lets you hear the smile a beat before the punchline. That invention can help direct her voice without becoming evidence that she spoke a disputed line. |
| **Design the sound** | The portrait guides vocal texture, register and phrasing. A stated accent takes priority. The experimental cultural casting option can also use a name as an artistic clue when the history leaves room. A specific speech habit can follow the actor across chapters. |
| **Record and direct** | Breeze makes a short reference. Hamr checks its words and reuses the voice in dialogue. A trembling answer can belong to a particular scene while the actor’s familiar phrasing carries through. |

Personality comes first even for an impossible body. Imagine a timid clockwork giant rehearsing an apology. Weight and mechanical resonance belong to the instrument. The hesitation belongs to the person. [Experiments with vocal form](CASTING_QUALITY.md#giving-a-character-a-vocal-body) test those qualities separately. A written description alone cannot tell us what you’ll hear.

For a full book, [set up enhanced analysis](#review-uncertain-speakers-locally), then [review the cast](#review-the-cast). Try the reference, an ordinary exchange and the scene where the character has the most to hide. A sound that sells one line may wear thin by chapter ten.

## Choose a voice

The introductions are generated previews, the same recordings played by `hamr voice sample`. Follow a **Voice reference** link to hear the separate recording Breeze uses with its exact transcript. [Prepare your own voice](USAGE.md#prepare-a-voice-reference)

[Nature and science](#for-the-curious) · [Storytellers](#for-a-proper-story) · [Questionable decisions](#for-questionable-decisions) · [Absolute chaos](#for-absolute-chaos) · [Legends after dark](#for-legends-after-dark) · [Extraordinary company](#for-extraordinary-company)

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

### Who gets the line

Full-cast planning reads the whole source before selecting chapters. It preserves authored speaker ownership and recognizes reporting subjects in prose. For some untagged replies and pronouns it compares nearby speakers, action beats and names used in direct address. `hamr cast inspect JOB --json` includes the ranked cues for inferred speakers. When the evidence cannot support a speaker, the narrator reads the passage. Reporting words stay with the narrator, including the tag between two parts of a whispered quotation. Pauses distinguish names, reporting clauses, dialogue, narration and chapter breaks, counting quiet already present in a recording.

A direct thought or a message read aloud can belong to a character without quotation marks. In *Florence read aloud: Leave the lantern here.*, the narrator reads the attribution and Florence reads the instruction. A character who merely finds a note does not take over the next sentence. Hamr records the source spans and their supporting passages under `full_cast.unquoted` in the plan. Manual speaker assignments and selected display readings take priority.

A new paragraph with a complete quotation and a named dialogue tag can establish where a preceding interrupted quote ends, even if that quote uses mismatched straight and curly quotation marks. Hamr keeps the printed words and source offsets.

A narrator can describe the voice just after a line. If one speaker clearly owns that line, “The voice was high, almost musical” can guide the actor’s usual pitch. Hamr keeps the line and the description together in the cast report. A change such as “high with fear” stays in the scene. A stated usual register or an explicit casting direction takes precedence. Listen to ordinary dialogue as well as the reference to judge the result.

Automatic casting includes a pronunciation instruction when the story establishes it or a casting brief directs it. When that evidence is absent, the voice request leaves accent open.

When the prose says that a character reads a letter aloud or recites a verse, that character performs the quoted words. The surrounding prose stays with the narrator. The cast report includes the source cue and keeps the borrowed words separate from the reader’s own testimony.

A heading such as “Chapter Two · Thom” can identify the character behind a first-person dialogue tag. So can the narrator's answer to “What’s your name?” when it is clear who answers. Repeated forms of address can confirm the identity across chapters of the same story. The configured narrator reads the prose and tags. The character voices their quoted dialogue and supported reactions. Inspect `viewpoints` in the cast report for the source evidence. Listener-facing captions can show “Viewpoint speaker” until the name appears in the source.

When someone introduces themselves by name, Hamr can connect the introduction to the same paragraph’s speech tag. An opening line tagged “exclaimed the guide” and a following “My name is Mara” can therefore use one actor. The narrator reads the tag and its description of the voice. In the cast report, `identity_evidence` points to the name as printed.

When a scene opens by naming a character in full, a direct address, a short spoken introduction, and a following named speech tag can link the name forms. The cast report cites the printed cues. The spoken greeting and introduction use the same actor.

When a printed character profile identifies a greeter, Hamr can follow that speaker through an acronym clarification and a spoken self-introduction. A pointing gesture followed by directions and a named listener’s thanks can establish the next line from the greeter. The narrator reads the gesture and describes the setting.

When a printed profile identifies a person disputing admission, Hamr can follow their complaint, question about the wait, and interrupted objection. The narrator reads the surrounding actions.

A lecture banner can identify the person speaking on the dais. A field reporter can identify themselves on the feed. When a named transmission is followed by another separately reported call, Hamr can recover mixed quotation marks and give each speaker their own lines. The reporter’s intervening speech tag stays with the narrator.

A visitor’s printed profile can also identify their follow-up remarks. Hamr checks the listener’s named response and the visitor’s repeated form of address before assigning the visitor’s parting call.

A named parent’s question can establish who explains a comparison in the same conversation. Hamr checks the child’s example, the parent’s pronoun tag and gesture, and the measures repeated in the explanation. The cast report cites the source passages.

### Names, titles and turns without tags

A printed “also known as” can connect a full name to a speaking character’s title. A nearby action and a named listener’s reply can establish who asked the question. If the same titled character resumes that action and addresses the listener again, Hamr can keep the resumed line with that actor. The cast report cites the exchange.

Hamr can also follow a named character's outcry through their own startled movements into a directed question. When one character addresses a listener and then explicitly repeats an answer, the listener's intervening clarification can have its own voice. The cast report cites the printed action or exchange that establishes the speaker.

A silent beat can fall inside an exchange. When the printed action and resumed greeting establish the same speaker on each side of that beat, Hamr keeps those lines together. A short answer from the listener still needs its own speaker evidence.

A named companion’s reaction can identify the line that immediately follows it. A nearby dialogue tag can use the same companion’s surname when it identifies one actor in the scene. The narrator reads the reaction and the dialogue tag.

A printed name and rank can identify an observer when their whispered reaction leads into a subordinate’s address. Hamr checks the observer’s named response and closing action before assigning their replies. The subordinate’s words keep a separate assignment.

A named challenger’s entrance and spoken challenge can establish who volunteers for the next bout. When a fighter’s whisper follows their named reaction and the opponent’s reply supports that exchange, Hamr can keep the whisper and the fighter’s follow-up on the same actor. The narrator reads the surrounding action.

A ranked introduction can also establish the leader of a conversation. Hamr can keep their short-name replies with the same actor when the surrounding action and the adviser’s separately named reply agree. The narrator reads the intervening actions.

When the source names who a caller plans to contact, Hamr can identify the remote voice in a later exchange. The caller’s rank, device, and reported words connect the two scenes. A repeated address identifies the caller’s closing line, and background sounds stay with the narrator.

When a named speaker addresses someone and stays in the same exchange, Hamr can follow their later pronoun tags and gestures. The closing narration must name the same speaker and confirm the topic of the exchange. A new speaker or scene break ends this check. Gestures and thoughts stay with the narrator.

When the printed check-in action introduces a concierge or clerk and leads into an addressed courtesy, Hamr can cast the clerk for that line. The role is local to the scene, and the narrator reads the check-in action.

In a negotiation, a named seller can keep the next concession when the buyer's silent reaction, the lower amount, and the account of the settled price support the same exchange.

A brief spoken agreement can use the character's voice when the source names the same thinker immediately before the reply and in the resumed reflection. The narrator reads the reflection.

When the preceding narration clearly describes that same person, Hamr can carry the description into the character dossier. An age estimate stays an estimate, and an age at death stays tied to that point in the story. The dossier gives you the source wording and the name reveal that supports the link.

### Laughter and shared lines

When a narrated sentence clearly names who laughs, that actor can give the reaction after the complete sentence. Hamr keeps all the original words. If two available speech checkers hear extra words in the reaction, Hamr retries it within the book’s retake budget. If the attempts run out, Hamr keeps the narrated sentence and lists the omitted sound under `reaction_omissions` in `companion.json`. Use the recorded utterance ID with `hamr repair JOB --retake ID`, then `hamr resume JOB`, to try that sound again.

When characters laugh together, Hamr aligns their separately checked recordings and plays both voices at once. Sequence cues such as “and then” keep the reactions in order. The companion records the common onset and each actor's own take, so you can retake one actor without regenerating the others.

When the prose gives several characters a line together, each actor speaks the same words. This includes source cues such as “they both said yes” after an identified pair and TEI speeches with several named speakers. “In turn” keeps each reply in order. For a shared reply with no specified lead, natural mastering tries small timing differences with either actor leading. Two independent speech checks must agree on the mixed words, including in the exported audiobook. Hamr keeps authored unison aligned and uses aligned speech if the timing alternatives fail the checks. The companion shows each take, and one caption covers the full shared reply.

### Mixing the ensemble

Natural mastering calibrates the actors' ordinary speech to a shared baseline, then regulates authored quiet or forceful delivery relative to it. It handles roles with only one or two lines and reports when a role's ordinary level must be estimated. Adjustments preserve words, acting and timing; verified mixed dialogue/reporting scopes are controlled separately. The report records voice calibration, delivery gain, constraints and final decoded levels. Original recordings stay available.

When a short narrator tag ends with an isolated burst after a long quiet gap, Hamr checks the retained speech with two offline speech checkers before adjusting the tail. The mastering report identifies the original take and the cut.

When an attributed speech tag leads straight into a clearly timed action, natural mastering can tighten the pause before the action. It credits the quiet in both recordings, adjusts only inserted silence, and cites the words that establish the cue in the mastering report. Authored breaks and chapter pauses keep their timing.

To remaster an existing book without generating new speech, run `hamr repair JOB --mastering natural`, then `hamr resume JOB --no-synthesis`. The previous edition remains available. `--mastering off` bypasses mastering when you want the original levels.

### Review the cast

In Studio, **Finish casting** shows how many speaking roles still need a voice. **Choose voices** opens the first pending role. A **Narrator preview** plays the narrator's reference while you decide. Pick a voice for each remaining speaker, then start or resume recording. A saved draft keeps its choices when you leave Studio.

For automatically designed voices, set up Full Cast and reopen the source as a new book with **Design original voices** enabled. Setup alone leaves an existing manual draft unchanged. To hear one narrator throughout, open a new book with **One narrator**.

The CLI shows the cast review command with your saved job ID. In JSON, `hamr plan` gives a provisional `casting_preview`. A saved job's `casting.pending_roles` accounts for actual voice choices, including those made after import.

To choose the actors yourself, queue the book with code-based speaker discovery and open its cast editor. The commands below leave the narrator in place for previews until you choose the other voices.

```sh
hamr queue 'My book.epub' --full-cast --cast-analysis code \
  --voice cast:the-stanley-parable-narrator --output ~/Audiobooks
hamr cast review JOB --serve
```

Replace `JOB` with the printed job ID and open the local link in a browser. Filter by chapter or speaker, read the evidence, and listen to saved recordings when they are available. Change a role's actor, name or brief, reassign an exact line, or give one occurrence a separate role. **Preview change** lists the affected passages and speech requests. **Apply change** saves a new revision. Run `hamr resume JOB` when you're ready to render. Cast evidence may include plot spoilers.

**Review character and voice** shows the biography, recorded casting request when available, original voice reference, and a rendered line. Save a comment about the biography, direction or voice. Each comment records the job revision and the exact voice reference digest in the local job's `cast-feedback.json`.

Append `#characters` to the local review URL for character auditions. Choose a role from the cast to see its biography and casting instructions, play the saved voice reference and a rendered example, and leave a comment. Saved comments appear with that character and include the revision you heard.

Choose **Accept casting** after listening to a saved reference. The character list marks accepted voices, and **Undo acceptance** reopens the review. A different reference for the same role awaits its own review.

For an enhanced cast, choose **Recast character** to request a new interpretation of one role. Tell Hamr what to keep as well as what to change. For example, “Keep the conspiratorial warmth. Let the joke land a little later.” Preview which lines would change. Earlier feedback stays with the reference you reviewed, and other roles keep their actors. [How recasting uses feedback](CASTING_QUALITY.md#recasting-with-listener-feedback)

Use the book's cast review for character auditions. When registering a pack with the private review helper, pass `inbox DIRECTORY add PACK --destination cast`. Its audio and feedback remain available to the cast page and are excluded from the general listening mailbox. Move existing entries with `inbox DIRECTORY route ENTRY_ID... --destination cast`; this preserves choices, comments and completion history.

### Track speaker attribution defects

Applying a speaker correction records a local development ticket. Hamr also records one when source verification recovers a different speaker from the one proposed. The ticket retains the wrong and expected labels, the saved planner revision, and the exact source ranges and available witnesses. The same correction at the same printed occurrence reuses its ticket.

```sh
hamr cast tickets --job JOB --json
hamr cast tickets --scan JOB --json
hamr cast report JOB OCCURRENCE --expect-revision N --expected 'Mara' --reason 'The next sentence names Mara as the speaker.'
```

Use `--scan` to recover tickets from a previously saved cast analysis. Use `cast report` to file a confirmed error while leaving the saved cast as it is. Get the occurrence ID from `hamr cast review JOB --json`. Use `BLOCK:START:END` with the original source offsets when the dialogue is missing from that review. If two actors share a label, pass the intended role ID to `--expected`. Tickets stay in local state and can contain source excerpts and spoilers.

For an unnamed local speaker, add `--local-role` with a descriptive `--expected` label. Verification matches that label within the quotation's source scene, so another scene's guard or audience voice cannot satisfy the report. A range that does not establish one quotation scene remains inconclusive. Existing reports retain their original matching behavior.

When multiple workers are fixing attribution, give each worker a unique owner ID and point them at the same claims file on shared local storage. Each worker can still use its own `--home` for replay. Claim a ticket before changing the engine or reviewed plan.

```sh
hamr cast tickets --job JOB --claim-store /shared/project/cast-claims.sqlite --json
hamr cast claim TICKET1 TICKET2 --verify --owner THREAD_ID --claim-store /shared/project/cast-claims.sqlite
hamr cast claims --claim-store /shared/project/cast-claims.sqlite
hamr cast complete-claim CLAIM --owner THREAD_ID --claim-store /shared/project/cast-claims.sqlite --result COMMIT
```

A claim reserves the whole batch in one transaction. Overlapping original source ranges conflict even when different job copies give the tickets different IDs. A claim stays active until its owner completes it or runs `hamr cast release-claim CLAIM --owner THREAD_ID --claim-store /shared/project/cast-claims.sqlite`. The completed record keeps the result. If a regression needs another fix, verify that result and use `cast claim --reopen`.

Run `cast claim --verify` from the current build before editing. It replans each affected job once, sets aside cast overrides that overlap the tickets, and checks the exact reading ranges using saved speaker analysis when available. The shared file retains the verdict with its rule revision and plan hash. The command returns a claim for the `still_wrong` tickets and leaves `already_correct` and `inconclusive` unclaimed. Use the source evidence to investigate an inconclusive result. The latest recorded verdict for each ticket appears in `cast tickets --claim-store FILE`. Use `cast verify-ticket TICKET... --source-only` to diagnose the deterministic source rules on their own.

When the same character has two entries, choose **Merge role** on the entry you want to absorb and select the role whose voice you want to keep. Preview the change before applying it. The printed dialogue and reporting words stay with their source passages. The combined dossier can use the speech from both entries. Hamr asks you to correct the source assignment first if the two roles share a line as distinct speakers.

A named speech tag can also establish which character a shorter surname refers to. In the same exchange, an exact follow-up about what that named speaker just did can connect the surname to that actor. Hamr records both passages in the identity link and uses one actor for the shared name.

### Carry a voice into another book

Prepare the actor in the first book, then open cast review for the second. On the matching role, choose **Link series actor**, pick the saved book and actor, and preview the affected passages. Apply the link to reuse the exact voice reference and transcript. The current book keeps its own role name, source evidence, and scene direction. Hamr stores the locked reference in the local state so it can still render after the source job is removed. To remove a link, edit the role and choose **Use automatic casting** or select a different voice.

The same link works through the structured editor. Save this JSON with the destination job's revision and role ID and the source job and role IDs. Run `hamr cast review JOB --edit link.json --json`, then add the returned `preview_sha256` to the file and rerun with `--apply`.

```json
{"revision": 1, "operation": {"action": "series", "role": "DESTINATION_ROLE", "from_job": "SOURCE_JOB", "from_role": "SOURCE_ROLE"}}
```

You can also export the cast and edit it as JSON:
### Edit a cast file

```sh
hamr queue 'My book.epub' --full-cast \
  --voice cast:the-stanley-parable-narrator --output ~/Audiobooks
hamr cast inspect JOB
hamr cast dossier JOB
hamr cast export JOB --output cast.json
```

In `cast.json`, change a role's `voice` to an included ID such as `cast:garak`, a saved custom voice, or `narrator`. You can also edit its display `label` and `brief`. Keep the role IDs and source checksum. Export prints the exact revision-checked repair command. Run that command after editing, then `hamr resume JOB`.

When the edit only replaces explicit voice references for ordinary saved passages, Hamr keeps the approved speakers, words, and chapter layout. It retains takes whose speech requests still match. Edits to character identity, reading, or reference-dependent performance use the source planner.

### Give a display a voice

For printed game notifications or status panels, add a role with an explicit `voice` and a `displayed_spans` array. Each span contains the source `block`, character offsets `start` and `end`, the `expected_source_sha256` of that exact substring, and a source-supported `reason`. Keep the edition's `source_sha256` in the cast file. Hamr applies these assignments after dialogue attribution and protects existing speaker assignments and quoted dialogue. A complete EPUB item description can include a quoted skill name when the wording introduces it as a title and the quotation has no speaker or turn. A role can use a saved voice or a selected cast voice such as `cast:hal-9000`.

When several distinct game updates appear across a Full Cast book, Studio shows a hint in the reading plan and `hamr queue` prints an optional preview command. Agents can read `display_review.command` in the queue result. Interactive `hamr open` offers **d** to queue first. Continue normally to skip, or use `--skip-display-review` with queue or open to bypass the check. Unattended open never waits for a choice. The hint uses story text alone, runs no model and makes no voice assignments. Short panels, repeated identical messages and tables can go unnoticed. You can always start review yourself.

Run `hamr cast displays JOB` for an offline preview of structured fields. Check its `additions`. If the preview is empty, `unselected_examples` can show the three signals behind the hint. These examples never enter a cast file. For deliberate EPUB editing, `hamr cast displays JOB --list-styles` shows eligible paragraph counts and examples. Select each exact style with `--style STYLE` alongside `--voice cast:hal-9000`. This selects eligible paragraphs even when a style also covers ordinary prose. Check the exported file before applying it. HAMR no longer recommends whole styles.

For a broader search, add `--local` to use the [configured local text model](#review-uncertain-speakers-locally). This works from the saved paragraphs across input formats. For example, a countdown that appears again with less time left can belong to the same game voice. A character quoting the countdown keeps their own voice.

In the local review, check the whole notice and the first words after it. Hamr can keep a task, its description and its reward together, including a quoted name inside an addressed field. It can also select an exact reward between two sentences of narration. A rehearsal, a reading aloud or an explicit change of speaker can rule out a suggestion. If a message is incomplete, check the omitted text before applying the cast file. Running the review alone leaves the job unchanged.

```sh
hamr cast displays JOB --local > preview.json
# Check additions and the saved revision before exporting.
hamr cast displays JOB --from-review preview.json --voice cast:hal-9000 > displays.json
# Inspect the proposed ranges, remove any unwanted additions, then apply.
hamr repair JOB --cast-file displays.json --expect-revision REVISION
```

For conversations, save the preview once. It includes the exact proposed messages in `additions`. Under `reply_candidates`, check the words, nearby prose, chapter, current speaker and the reason for suggesting a respondent. A reply can follow a prompt already assigned to the game voice.

A notice can share a paragraph with narration. Local review checks complete statements on either side of an existing reader assignment separately. Check both ends of the notice in the preview. A saved choice stays with its reader, and a reply or a character reading a message aloud can interrupt the game voice.

When the local model proposes one continuous transaction, the preview can include a heading or a measured result alongside an independently supported game notice. For example, a level change and the new level can stay together. Check the text immediately before and after each addition. A player can repeat an award or imagine the next notice, and the suggested range can still include the wrong words. This check uses the existing proposals and requires no extra model pass.

With local review, a proposed stat confirmation can bring back measured attributes separated by commentary. HAMR checks linked announcements for a System issuer and direct address. It also checks neighboring profile fields and bracketed ability descriptions for a shared game panel. Inspect the exact text in the preview, especially when someone is quoting a manual. The preview leaves the job unchanged.
```sh
hamr cast displays JOB --local > preview.json
hamr cast displays JOB --from-review preview.json --voice cast:hal-9000 --reply-role CHOICE=ROLE_ID > conversation.json
hamr repair JOB --cast-file conversation.json --expect-revision REVISION
```

For a quest acceptance, compare the preceding action with the receipt. If Lea Park reads a quest and Kim answers for her, look for Kim on the reply and Lea Park on the receipt. A watcher alone need not displace the reader. An invitation to speak leaves the speaker uncertain. HAMR checks a registered full name against the cast before offering a match. If a name has several matches, check the role and voice. A first-person narrator can already be the right reader.

Copy `CHOICE` from that reply’s `choice` field and `ROLE_ID` from `possible_roles`. Check that the character really is the same person. A matching name or alias only identifies options. If the current speaker is a character, choosing a different role will replace that reading for the selected words. Explicitly assigned words stay protected.

* To cast a new person, use `--reply-voice CHOICE=cast:garak` in place of `--reply-role`. A bare voice or character name can no longer select words.
* To assign several replies to one person, join their IDs with commas, as in `--reply-role FIRST,SECOND=ROLE_ID`. Repeat the option separately for different people, even if they share a name. Give new people distinct voices.
* Leave uncertain replies out. Exporting includes **all** proposed display additions. Check them before applying. If you need to edit the displays, use the editable display-only export above and make a fresh preview after that repair.

`--from-review` uses the saved proposal without another model call. Use its original job and revision. Leave both JSON files intact. HAMR checks the preview against the saved reading and checks the resulting cast and speech requests again on repair. If the evidence, selection or job changes, create a new preview and check the new IDs. Keep these files private because they contain book text.

Local review keeps decimal values, percentages and ratios together in reported game meters. Check where each proposed field ends and who speaks before and after it. A denied or hypothetical display can look like a real notice.

A quest can describe a goal in ordinary prose between its update and reward. Local review now checks those lines together when the model proposes one connected message. It also checks nearby narration for signs of a rehearsal, an example or a correction. Look closely at short replies and at paragraphs where the player acts just before the readout. The preview shows the exact words that would change reader.

Use the current job revision and the existing Game Interface voice if you have one. The export preserves saved role choices and skips protected passages. Each invocation of `--local` runs a fresh analysis. Omit `--voice` to save the review for later selection. Use `--style` separately for EPUB style selection. Ordinary planning and rendering never start this search.

When reopening a saved cast, Hamr can use complete Game Interface paragraphs already assigned to verify adjacent fields in the same printed panel. Export with the saved Game Interface voice if the role was created using manual cast spans. The additional source ranges then extend those manual spans under the existing role and voice.

For a reproducible electronic sound, set `electronic_effect` on the displayed speech role in the cast file. The ring frequency is in hertz, the delay is in milliseconds, and the two mixes must add up to at most one. This example uses ring modulation alone.

```json
{ "ring_hz": 38, "ring_mix": 0.16, "delay_ms": 0, "delay_mix": 0 }
```

Hamr applies the treatment after speech synthesis and uses that recording for previews, speech verification, and publication. An effect-only cast edit preserves the approved script and changes the take keys for the affected passages. When the exact dry take is cached, `hamr resume JOB --no-synthesis` can apply the new treatment from that recording. Review the new treated audio before publication. The publication report records the recipe and the raw and treated recording hashes.

Hamr reads numeric transitions such as `0->1` as “zero to one.” A supported ability rank such as `Ward I -> II` reads as “Ward one to two,” and `1 drop -> 2 drops` reads both counts and their units. Paired rarity changes speak both item names and both rarities. Source-bound game-interface passages also speak standalone labels such as `[Epic]` and `[Signature]` using normal speech punctuation. Each typed reading preserves the printed span in the source record.

Source-bound game-interface readings also preserve `Mythic+`, letter grades, and Roman ranks attached to a rarity. A change within one bracketed label speaks both values in order.

Hamr reads `C+-ranked` as “C plus ranked” in narration, dialogue, and game-interface text. An assigned game-interface display can also carry a grade at the end, as in `Abyssal Crater (C+)`. Speech verification checks the modifier along with the letter.

The Game Interface speaks printed Roman ranks in skill titles, class fields, and volume headings. An affliction notice ending in Healing Touch II says “Healing Touch, rank two.” When a display names the `!` glyph as a mark that conveys information, Hamr says “exclamation mark.”

A Game Interface objective counter such as `Objectives met: 1/3` reads as “Objectives met, one out of three.” The same reading applies to a parenthesized counter immediately after a clearance task in the same display.

The Game Interface also reads claim status and empty stat fields. It says “unclaimed” in a safe-zone or faction field and spells out `N/A` in class, spirit equipment, title, and law fields. A skill’s rarity, letter grade, and named mastery are spoken in print order. When an EPUB puts a skill announcement and its structured upgrade on consecutive paragraphs, Hamr can suggest both paragraphs for the Game Interface and speak both ends of the transition.

Speech QA can resolve a transcript that writes `NA` for printed `N/A` or joins the words of a panel heading. Resolution requires the exact displayed source rows and a matching independent transcript of the same recording. Incorrect initials, names, and numbers stay reviewable.

### Inspect the character evidence

Explicit teenage introductions inform casting when the same paragraph immediately gives the introduced figure a verified speaking turn.
Hamr carries a printed description or reporting pronoun into casting when it belongs to the saved speaker of that quote. Conflicting clues leave the existing portrayal evidence in place.

Use `hamr cast dossier JOB --role 'Mara Reed'` to see which lines and voice descriptions support the casting. Hamr shows a suggested voice brief, adjacent exchanges, and preview commands for passages in the saved selection. The dossier follows planned speaking assignments across the whole book, including chapters outside the current render. It keeps differing descriptions and their sources available so you can direct the change in delivery. Copy or adapt the suggestion into the role’s `brief` in the exported cast file. Use `--json` for the exact wording, source offsets and checksums.

With local analysis configured, Hamr builds a cited biography to guide casting. The voice designer uses it to choose a recognizable actor, and the scene stage uses verified observations to track temporary changes in delivery. Hamr checks claims against the book and keeps accusations and guesses attached to the person who said them. The dossier JSON includes the scene, claim scope, reviewed source and unresolved contradictions. It may reveal plot developments outside the current render.

When a character is established across many distinct scenes, retrieval can inspect more of the edition for choices, relationships, and changes in behavior. Several quotations within one scene count as one scene. The biography draws recurring dispositions and motives from reviewed witnesses. The voice designer can also use scoped portrayal observations directly when a short biography leaves one out.

With local cast analysis set up, Hamr designs a voice for each speaking role with a supported actor profile. Verified scenes show the range that voice needs. Hamr uses them to choose a reusable texture and phrasing gesture, with moments like a gasp or whispered aside handled in their own scenes. A documented lasting speech habit can carry across the actor’s ordinary lines.

When a named dialogue tag ends with a short description such as “faintly amused,” the narrator reads the tag. The speaker can continue in the final quote of the same paragraph. A separate reporting clause carries its own speaker.

A name followed by “screeched” or “shrieked” can identify the speaker of the immediately preceding quoted exclamation. The reporting words stay with the narrator.

An edition can specify a pronunciation. Otherwise Hamr looks for the character's own accent, formative language, or sustained upbringing. If the evidence leaves the accent open, the reference direction omits it. The dossier JSON shows the supporting wording and any selected pronunciation route.

The pronunciation router recognizes General American English, Indian English, Mexican Spanish-influenced English, and Nigerian English. A more specific compatible route takes priority when the brief provides one. The reference direction names the selected variety and includes any documented cues for that route. An established formative location can supply a route. A reported nationality can supply a light pronunciation direction when a named recap clearly identifies the person described. The casting record keeps the report and the passages that identify its subject. [International Dialects of English Archive](https://www.dialectsarchive.com/) · [English and Spanish recordings from Mexico City](https://www.dialectsarchive.com/federal-district-mexico-city)

The biography writer and its reviewer use short excerpts of the character's attributed speech from different scenes. Hamr writes and checks the main character portrait separately from supporting biography sections. The portrait cites a recurring disposition or evidence from independent situations. A source statement about the speaker's pronunciation can reach voice design through an exact source range even when the biography omits it. A nearby introduction can also establish the speaking age and presentation when it clearly belongs to the person in the reporting clause.

Hamr checks that a retrieved turning point belongs to the character whose biography it is writing. A description such as “she stays calm regardless of the danger” needs reviewed evidence that her composure is an enduring trait across levels of danger. Scenes showing how she responds to specific dangers can support a portrait grounded in those situations. The dossier flags uncertain material for review.

A portrait can draw a pattern from several independent scenes. If it presents two scene-specific actions as happening together, Hamr checks whether their cited source passages establish a shared occasion. The original observations remain available when the combined sentence is withheld.

A printed roster of high-schoolers can supply a youthful speaking age for an unambiguously named member who speaks in that scene. This source cue sets age alone and keeps the character’s other voice properties open.

A character can give their speaking age in explicitly attributed dialogue. A short answer such as “I’m nine” needs an immediately preceding age question or estimate. When a child or teenager has one supported age in the portrayal, Hamr carries the exact age into the proposed voice brief. The dossier retains the age statement and any supporting question or estimate.

An edition brief can specify a teenage, late-teen, college-age, or young-adult speaking voice. That direction sets the speaking age in the actor reference while leaving any unspecified properties available to the voice designer.

A reviewed note about a character's ordinary speech can guide phrasing when the biography has no supported archetype. The phrasing decision leaves the actor's established pronunciation and other vocal properties in place. Momentary delivery stays with its scene.

If the writer reaches its reply limit, Hamr retries with fewer biography topics per request and keeps the same verified character evidence available to each request.

### Voice design and pronunciation

A book can establish a character's physical form in a single line of narration. For supported fantasy forms, Hamr uses that evidence to give the actor a distinct vocal body. An orc can keep vocal weight and roughness at a high pitch, and a siren can carry melody through ordinary dialogue. Linked portrayal evidence can guide phrasing where the vocal body leaves it open. The dossier shows the source evidence and the acoustic properties chosen for the portrayal. A stated voice property or edition direction takes priority for that property. Hamr uses stronger guidance when creating a high, rough actor reference and records the setting alongside the saved voice.

The local model chooses acoustic properties such as resonance, pace, and articulation. Where the role has a checked portrait and room to choose its habitual phrasing, the model selects a phrasing direction from a short list of audible choices. This decision keeps the established age, pronunciation, and other vocal properties. Hamr compiles the result into a short Breeze reference instruction. An edition brief of “Cast a stoic warrior” can ask for centered weight and careful phrasing while leaving pitch open. Grounded forms such as a giant demon, minotaur, or lich offer different resonance and texture. The generated reference and in-character passages show how Breeze realized the direction.

The cultural-casting development candidate sends names and aliases alongside history, setting, portrait and body cues to a separate pronunciation decision. A name alone can supply an artistic accent choice; explicit directions and established speaking history take priority. The choice stays separate from established biography facts. A focused vocal-presentation decision precedes the acoustic picker, which keeps that placement while choosing pitch, texture and phrasing. New reference instructions explicitly carry the accent and describe contemporary studio recording acoustics while preserving the character's expression. Sparse automatic actors remain pending preparation instead of silently receiving a generic reference. This candidate is still undergoing preparation/recovery regressions and audio qualification; text-model decisions do not establish audible casting quality.

The candidate also carries selected series portrayal observations directly into the actor request and available phrasing routes. A weak biography rewrite can otherwise retain an observation's citation while losing its defining quality. These original observations remain bound to the casting input, and a changed description requires a fresh automatic design. Explicit selected actors and historical casting inputs retain their existing behavior.

Cue scope is part of that casting input. Avoided qualities do not unlock their matching phrasing route: “avoids playfulness” cannot supply playful delivery. The bounded check distinguishes avoiding that quality from avoiding something else through playful behavior. This interpretation revision applies to the development casting stage; historical actor projections retain their saved cue rules.

### Evidence and biography revisions

Character evidence revision 53 adds bounded characterization packets for named narrator descriptions. This preserves qualities introduced in an apposition or recap even when keyword ranking puts that passage only in a formation or voice topic. The added packets use the ordinary source and claim checks; discovering a description does not assert a trait or assign speech. Earlier packets and saved evidence revisions retain their existing content.

Revision 54 gives ordinary disposition its own evidence category. A directly narrated character quality can establish a standing trait without being misclassified as a mask, speech manner or temporary change. Biography revision 30 prioritizes those observations in the archetype request and can show a separate disposition paragraph. Supported durable qualities also remain available to the actor when the biography writer abstains; they do not become scene-wide delivery effects.

Revision 55 distinguishes a bounded narrator-description window from a choice episode. A person described inside another actor's sentence does not have to be its main actor. Exact source, subject, scope and independent claim review remain required; actual choice episodes retain their actor check.

Revision 56 independently checks dispositions whose exact narrator witnesses mention several people. The model receives the proposed property without its proposed owner and identifies the described people by name. Quoted speech is excluded from narrator evidence. Saved claims require the same source-bound ownership result; a missing, changed or uncertain result withholds that observation. This development check is still being qualified with native models and does not establish casting quality by itself.

The development phrasing stage also reads the disposition paragraph and original durable disposition observations. They remain available when an archetype rewrite emphasizes routine tasks or technical skill. The local and series phrasing decisions use the same source qualities; historical casting projections retain their saved stage inputs.

Biography revision 31 changes the archetype writing request to distill recognizable temperament, attitude and moral spirit. Events support that interpretation rather than becoming the portrait. A genuine mask or change remains relevant, but the writer is not asked to invent a pressure response, contradiction or technical explanation for the personality. Earlier completed writing retains its saved revision and source binding.

The source-cue development candidate also retains a known character's literal named description, such as a name followed by an older person description. It passes exact source evidence into the biography packets and constrains the actor's age and presentation separately from the model's acoustic choices. Quoted claims, other people's descriptions, hypothetical or temporary portrayals, hidden text, ambiguous names and conflicting descriptions are protected controls. This development path still requires whole-book and rendered-audio qualification.

### Recording the reference

Breeze records a short reference, then the offline speech checker verifies its script. Characters with identical voice directions get separate generation seeds, so Hamr can keep different recordings while respecting the same vocal traits. When two independent checkers agree on a single determiner substitution in that reference, Hamr preserves the recorded words in the reference transcript. Hamr keeps the verified voice with the job and reuses it for later chapters, previews and retakes. When an original voice is unavailable, the narrator can read the dialogue. The cast report records which roles are narrated and any failed voice verification.

When Hamr rechecks a saved biography on resume, it reuses the automatic voice design if the casting evidence still matches. An actor keeps the verified conditioning recording when a different role changes the seed allocation for a shared direction. New references avoid the seeds already bound to those recordings. Changes to the evidence can update the direction for characters whose dialogue has yet to be rendered.

The role dossier shows the instruction sent to Breeze. When a requested low register measures unusually high, Hamr can try a second seed and check the same printed dialogue with both references, including in a single-character preview. The dossier reports whether the retake met the pitch and speech checks. Use its passage previews to hear the voice in context.

Full Cast can carry a stated childhood age into the voice direction, including a named group that the narration describes together. The dossier gives the source passages for the age. A specific voice direction in the cast brief takes priority.

### Direct a performance

Hamr can carry a temporary delivery change through the supported turn or scene. A source-supported recovery returns the affected parts of the delivery to the actor’s ordinary voice. Use the cast report to see which scenes were scored and the passage plan to see the effective direction. An explicit passage instruction takes priority.

Explicit enhanced preparation can also review selected complete quotations for a local acting objective. The existing scene interpreter receives the already established speaker, exact words and nearby source witnesses. A compatible objective adds to the existing delivery texture, so hoarseness can accompany reassurance or recognition. Uncertain and no-extra-effect results preserve the prior direction. The reader, accepted voice and spoken text stay fixed; a proposed objective still needs listening review.

A reported warning or reassurance can give the speaker’s next owned turn an emphasis or phrasing direction. Pace and projection require their own printed delivery cues. A warning about a loud object leaves the character’s volume unchanged. Existing onset and pace directions retain their own axes when Hamr adds the action’s phrasing.

When a printed report describes a line as spoken gruffly, Hamr can add that texture to the exact owned quotation. The same actor can return to ordinary delivery in the next quotation, even within the same speaking turn. The staged CUDA recipe sends plain-text scene and passage directions that use its supported speech controls.

A sob narrated directly between two quotations by the same established speaker can add a shaky breath to both lines. The narrator still reads the printed action, and the two actor requests keep the original words.

A voice change regenerates that role's affected requests. Other checked recordings remain reusable. A label or brief change keeps the same conditioning audio. `hamr preview JOB --utterance ID --play` auditions a planned passage with its selected actor. The companion records who spoke each segment and which voice reference was used. Supported emphasis on a printed pronoun follows its quoted words into the actor’s request, including when the tag supplies a separate delivery instruction. Native PDF intake can recover italic type from visible text glyphs.

### Interruptions and cuts

When the narrator interrupts the same actor’s continuing sentence with a reporting tag, an attached gesture or a parenthetical comment on the speech, Hamr can let Breeze read the thought in one pass. For asides set off by dashes, Hamr uses speech cues and the surrounding exchange to identify the speaker. It checks the complete take and looks for a quiet place at each boundary so it can restore the narrator’s words in the printed order. A near-silent gap can qualify when it is clearly quieter than the speech around it and the cut passes the same word checks. If a slice’s word check disagrees with the complete take, Hamr can try another cut inside the verified quiet interval and check every slice. In a PDF, the tag and the actor’s words can both wrap across lines when the page layout confirms they belong to the same reading flow. If Hamr cannot verify a complete set of cuts, it uses separate takes. The book’s `report.json` records the verified sample ranges and marks the use of alternate or near-silent cuts.

A printed cutoff and a dashed lowercase pickup can carry that same thought across another actor’s reply. When all speakers have corroborating source ownership, the first actor’s words can share a take. The reply and reporting tags keep their own recordings and place in the script. A changed delivery on either continuation fragment keeps its own request. The continuation report records the interjecting turn and the restored passage order.

A parenthesis can contain more than one spoken turn, including a false start and a spoken correction. When the printed reporting clauses and the resumed sentence identify the speakers, Hamr keeps those turns independent and can check both cuts in one continuing actor take.

If offline speech checking finds a disputed extra word after an independently spoken quote, Hamr can try the same words and punctuation without the surrounding quote marks in the speech request. The original text stays in the companion. Hamr checks the replacement with both speech checkers.

Speech checkers estimate when a word starts. When an early timestamp crosses a real pause, Hamr can check a little farther into that same quiet stretch using another checker’s timing. It verifies the words of each slice before using the cut and records which boundary used this adjustment.

Full Cast recognizes single quotes and guillemets as well as double quotes around a thought interrupted by narration. Complete sentences next to that thought keep their own takes. The companion retains their exact source ranges and the narrator’s original position.

When the enclosing closing mark makes a malformed nested quote boundary clear, Hamr can recover later speakers. The companion keeps the edition’s punctuation. A reported interruption, such as a grunt followed by background noise, can also establish the boundaries of adjacent lines despite mismatched quote marks. The narrator reads the printed sound descriptions.

A complete reporting clause such as “screamed the Gryphon” can identify the character who speaks the quote. The narrator still reads the printed clause.

### Voice selection and source rules

Choose a built-in clone or a saved voice with `--voice VOICE` for the narrator, or assign it to a specific character in `roles` in a cast recipe. Use `cast:NAME` for a built-in or the saved voice ID for your own reference. Automatic cast roles use original designs from the book. Hamr reports shared conditioning and narrated roles under `voice_allocation` in `hamr cast inspect JOB --json`.

Without text analysis, a clear description of the character's voice, presentation or physical form can still guide a book-specific Breeze voice. A phrase such as “in her usual deep voice” carries more weight than a pitch change described for one line. The dossier shows the exact source and any conflicting descriptions.

When narration directly establishes a very high or very low speaking voice, the Breeze design keeps that degree alongside the character's other voice and creature cues. The dossier includes its source witness. An explicit edition direction still controls pitch.

When updated source evidence makes an automatic actor direction stale, Hamr can regenerate it during cast repair. It uses the current casting prompts for refreshed directions and reuses older directions whose inputs still match.

A directly attributed designation such as “the young woman”, a printed honorific, or an unambiguous named action can also guide a sparse character’s voice. Hamr records the supporting wording and chooses resonance and phrasing to help distinguish speakers in nearby dialogue. A reporting manner such as “moodily” remains with the narrator and the character keeps their original role.

### A character with several names

A character can keep one actor when the text switches between a name and a title. Hamr keeps a title like “the captain” tied to the scene that identifies its speaker. The plan retains the printed labels, and `hamr cast inspect JOB --json` includes the source evidence for each link.

An indirect report can identify an unnamed attendant, receptionist, concierge, or desk clerk before a direct quote attributed with a pronoun. Hamr uses the printed title for that quote and can keep the same speaker across an immediate action by that person. An explicit return to the same staff member can also connect an earlier apology to that role. The reporting prose stays with the narrator.

Dialogue tags retain printed names such as D’Angelo Hall and O’Neill, including when an attached report describes a sigh or a snort. A comma before the closing quote also supports a named reporting verb such as “purred.” An unpaired apostrophe in a mid-sentence elision such as “’cause” can be treated as part of the word when the surrounding quotation ranges still agree.

An identified character panel can establish who speaks after a person’s arrival. Hamr links the printed name to the adjoining speech cue and records the source blocks that establish the link.

When narration introduces a character by full name immediately before a dialogue tag uses their first name, Hamr can link the two forms. A call can also establish the link when the text names the person who opens it and explicitly tags their reply after the remote voice. Hamr checks for competing identities and saves the printed witnesses.

A gesture directed at a named listener can link that listener’s full-name speech tag to a first-name reply. A named action can also carry the speaker’s voice into an immediate qualification of their own speculation. The narrator reads the actions.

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

Use `series dossier SERIES_ID LINK_ID --volume NUMBER` for just one edition's evidence. To find a phrase alongside a confirmed character, add `--term PHRASE --link LINK_ID` to `series evidence` with one linked role ID and the volume to search. The search reopens the exact cast records stored with that link.

When a new book adds another appearance or reveals a new identity, prepare that volume and extend the earlier link. Hamr saves a new link ID with the existing evidence and the new citation. Use the new ID to read the expanded dossier. The earlier ID still opens the original dossier.

```sh
hamr series prepare SERIES_ID --volume 3 --json
hamr series link SERIES_ID 3:ROLE_THREE --extends LINK_ID --cite 3:BLOCK:START:END --json
```

When a later book reveals something about the character without giving them a speaking role, use `hamr series link SERIES_ID --extends LINK_ID --cite 3:BLOCK:START:END --json` to add the passage alone.

Once a linked role has a saved actor, choose its source job and export a cast file for another volume. The generated recipe reuses the checked reference and transcript. Listener-facing audio metadata uses the destination volume's local speaker label.

To design original voices from the prepared linked biographies, export a cast file without selecting individual observations. Hamr gathers the other confirmed appearances automatically, retaining source volume, exact witnesses, scene scope and interpretive prose separately. The ordinary enhanced actor preparation uses this material for background and creative characterization. An earlier printed accent can guide a later actor, while current explicit voice descriptions and chosen voices retain precedence. The source speaker assignments stay local to each book.

```sh
hamr series cast-file SERIES_ID 2 --json >background.json
hamr series cast-file SERIES_ID 2 --base reviewed-cast.json --carry background.json --json >reviewed-with-background.json
hamr open "Book two.epub" --cast-file reviewed-with-background.json --voice cast:the-stanley-parable-narrator
```

This import needs prepared biographies and confirmed character links. Matching names alone do not join people. Links that identify different people from the same volume must be resolved before importing their background. Previously added citation-only passages without a prepared character biography are still available in the dossier; they are not automatically interpreted by this import.

```sh
hamr series cast-file SERIES_ID 1 --actor LINK_ID=JOB --json >cast.json
hamr open "Book one.epub" --cast-file cast.json --voice cast:the-stanley-parable-narrator
```

Repeat `--actor` to carry several characters into the same volume. You can choose a different voice for a particular volume using the ordinary cast editor. Links are selected explicitly in this development workflow.

When the destination already has a reviewed cast, apply the actor file to that cast before opening the book. Both files must refer to the exact destination source. Use the analysis mode that prepared the destination. The combined file preserves the reviewed speaker ranges and other cast settings, checks the saved voice references, and uses the destination's labels.

```sh
hamr series cast-file SERIES_ID 1 --base reviewed-cast.json --carry cast.json --json >reviewed-with-actors.json
hamr open "Book one.epub" --cast-file reviewed-with-actors.json --voice cast:the-stanley-parable-narrator
```

If a later book describes how the character habitually spoke, look for `register_observations` in the linked dossier. Each observation has its own ID and exact source citation. After confirming that the same register applies to the destination book, use it to design an original actor for that role.

```sh
hamr series cast-file SERIES_ID 1 --register LINK_ID=OBSERVATION_ID --json >cast.json
hamr open "Book one.epub" --cast-file cast.json --voice cast:the-stanley-parable-narrator
```

The recipe carries a pitch direction and the observation ID. The audiobook keeps the destination's words and speaker label. Short-lived vocal changes stay with their own scenes. Choose either a saved actor or a register observation for each role.

If a later edition establishes the character's lasting fantasy form, check its cited `embodiment_observations` in the series dossier. Confirm the form applies to the earlier appearance before exporting it.

```sh
hamr series cast-file SERIES_ID 1 --embodiment LINK_ID=OBSERVATION_ID --json >cast.json
```

The resulting recipe names the confirmed form in the original actor's Breeze direction and uses the destination edition's printed words and speaker label. A conflicting narrated form in either edition requires a separate casting decision. Use an original actor when applying this direction.

For new actors, a character’s temperament and the listener’s direction guide phrasing. A nonhuman form can contribute resonance, texture or articulation while leaving that choice open. A later request to change warmth keeps an earlier requested accent. A later instruction to avoid that accent supersedes it. A momentary stammer or pitch change can inform the portrait without becoming a standing vocal constraint in the next volume. Adopting the job keeps each observation tied to the edition that supplied it.

For covered creature forms, Hamr adds acoustic cues to the actor's reference direction. A naga and a talking serpent can share the same hiss and breath cues while keeping their own printed forms, pronunciation and phrasing. The form supplies directions for properties the book leaves open. For example, a harpy can have a quick avian onset alongside the register the author specified. The same rules apply to lasting forms established in the current book and to reviewed forms carried across volumes.

Enhanced analysis also lists `portrayal_observations` for narrator-witnessed motives, public demeanor, and relationships. Check the source citations and choose an observation that applies in the book being cast. A later revelation can explain how the character already behaved in an earlier appearance.

```sh
hamr series cast-file SERIES_ID 1 --portrayal LINK_ID=OBSERVATION_ID --json >cast.json
hamr open "Book one.epub" --cast-file cast.json --voice cast:the-stanley-parable-narrator
```

Repeat `--portrayal` for up to two observations per role. It can accompany `--register` when designing an original actor. The checked portrait can cite the chosen observation and use it to inform recurring phrasing. The cast report records which observation was used, and the audiobook uses the current edition's words and local role names.

### Review uncertain speakers locally

```sh
hamr doctor
hamr setup --cast-analysis
hamr plan "My book.epub" --full-cast --json
hamr open "My book.epub" --full-cast --voice cast:nigel-thornberry
```

Setup tries a fitting GPU route for the recommended embedding model and checks the actual device and passage ranking. It can fall back to CPU with the same weights. It then considers the pinned Ternary Bonsai 2 profiles that fit the current host and checks context and attribution of two identical lines before saving that recipe. These checks verify installation and execution. Broader editorial accuracy is measured separately.

### Choosing local analysis models

Linux can use an eligible AMD ROCm device, Vulkan or CPU. When a matched casting comparison covers the detected hardware and context, `doctor` explains which backend it favors and why.

Use `hamr doctor --json` to see each fitting profile, its cache format, memory estimate and download size. Setup accepts `--embedding-profile PROFILE` and `--cast-profile PROFILE` for exact choices, and `--cast-context TOKENS` for a required biography and analysis context. To put retrieval on CPU, run `hamr setup --cast-analysis --embedding-profile harrier270_q8`. Text analysis still chooses its own route. Ordinary decoding is the automatic choice while DFlash2 quality and speed are being qualified across workloads. Explicit DFlash2 profiles use their trained matching head and check that the runtime actually verified draft tokens.

Jina v5 Nano and Small are available as `jina5_nano_q8` and `jina5_small_q8` for character evidence retrieval. They use about 233 MB and 639 MB respectively for the model download. Both have been checked on Linux CPU and AMD ROCm. On a compatible accelerator, choose the device-specific ID listed by `doctor`. Setup runs a passage-ranking check before activating the selected model.

### How enhanced preparation runs

Hamr uses source rules first, then asks the text model to propose speakers and check uncertain lines against the printed evidence. It releases that runtime before the encoder indexes the whole edition and retrieves passages for each character. The encoder exits before text analysis resumes for dossiers and voice direction. A verified reporting clause can recover a misassigned line and supply evidence for the correct character. An exchange with a named listener and a supported clarification can inform the scene’s delivery. Unresolved dialogue stays in the recording and is marked in the cast report. Independently supported narration can still supply character facts.

When a named subject in the previous paragraph leads into an attached pronoun tag, Hamr can recheck those two paragraphs on their own. A matching model answer and the exact printed passage establish the actor. If both halves of an interrupted sentence are verified, they share one actor turn while the narrator reads the reporting words.

Run `hamr status JOB` during this preparation to see the last saved Full Cast stage and its counts. `hamr status JOB --json` includes a `cast_progress` record with speaker proposals, speaker reviews and completed dossier packets. Earlier checkpoints can show saved counts before a phase or total is available.

When Hamr prepares character voices, status shows saved reference recordings and the speech checks they have passed. The JSON field `actor_reference_progress` reports the counts for this round of character voices. The resume command reuses recordings and checks that match the saved cast and engine.

After a speaker edit or reading-rule upgrade, the same command shows how many roles need refreshed character evidence and the latest saved preparation stage. Use the printed resume command after an interruption.

When a reporting clause uses a shared surname, Hamr checks the surrounding passage against the possible speakers with that name. The cast editor shows the shared tag and the possible speakers. A contextual choice can guide the reading while the dossier continues to require source-confirmed evidence for facts.

A reporting tag can describe the speaker’s condition between two parts of the same turn. When the surrounding text supports that continuation, Hamr gives both parts to the same actor and reads the tag with the narrator. The complete turn can then inform that character’s dossier.

A tag such as “came Mira’s voice from the next room” identifies the owner of the preceding quote. A continuation in the same paragraph can stay with Mira when the text supports it. The narrator reads the tag and the location.

An explicit vocal direction in a reporting tag follows the dialogue it describes. In “Put the lantern out,” Mira said hoarsely, Mira’s line carries the hoarseness and the narrator reads the tag. Other scenes, including an earlier telling of the same line, use their own evidence.

Literal descriptions in a verified reporting tag also inform the generated voice. “The male reporter” supplies a masculine presentation; “a curly-haired blonde lady” supplies a feminine one. A name or an occupation alone leaves that choice open. Descriptions of a different person, conflicting terms and uncertain speaker ownership do not supply this evidence.

When the narration explicitly describes terror in the same actor whose pleas surround a sob, Hamr scopes the frightened delivery to those lines and keeps the sob report with the narrator. The plan records the passage that establishes the terror.

When the speaker is unverified, Hamr sets the reporting tag aside as evidence about named relationships. The dossier can still use the surrounding narration, and the tag stays in the audiobook and cast review.

Dossier claims keep the source lines that link a pronoun to its character. A spoken promise supplies evidence for the promise, and a separate account of what happened can support the event itself. The dossier links each claim to the relevant passages.

Semantic retrieval uses the same topic questions as dossier extraction, including characterization. A narrator's contrast between a public persona and the person beneath it can enter that pass, where the source and scope are checked before it informs the portrait.

For a narrated observation introduced by a time clause, the dossier also checks the named subject of the main clause. Another person's action needs evidence of the character's participation before it can enter that character's biography.

A quoted title stays with the person who uses it. The dossier checks that direction when a passive description of the address continues into a reply.

A feeling attributed to “you” in dialogue describes the listener. It needs a separate first-person statement, a named narrator observation, or an explicit self-address before it can establish the same feeling for the speaker. Fresh and saved dossier judgments receive this check.

First-person lines keep their actor, with the listener-facing name shown from its source reveal. Authored and manual assignments take precedence. The job saves completed indexing and analysis batches for `hamr resume JOB` and releases the text model before rendering. If you set up cast analysis before retrieval was added, run setup again to enable it for new books.

When a saved cast has stale evidence, `hamr resume JOB` refreshes the affected dossiers before rendering. Hamr checks for stale evidence during book preparation and after reading and speaker repairs. It reuses evidence whose source and ownership still match, keeps pinned voices and reuses matching speech takes. The cast editor shows when a change needs this refresh.

An actor repair also checks completed portrait and scene work against the current accepted claims. A rejected claim cannot keep an old portrait in use or cause the new portrait step to be skipped. Matching requests stay cached. If no usable character claims remain, Hamr releases the stale model design so the source description or sparse original-voice route can supply a request. The repair records its selected text profile separately from the original attribution profile.

With an embedding model configured, a dossier repair reranks the indexed passages against the updated speakers. It can reuse the passage embeddings when the indexed text still matches the edition. Resuming reuses rankings that already match the updated cast.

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

When an automatic actor's brief changes, its previous reference binding is released even if the replacement design is still pending. The review preview identifies the affected performances as awaiting a new reference. Cached recordings remain available, and explicitly selected voices keep their bindings.
