<h1 align="center">hamr</h1>

<p align="center"><strong>Let your books change shape.</strong></p>

<p align="center">Turn ebooks, manuscripts and scans into English audiobooks on your computer.<br>Choose a narrator or let <strong>Full Cast</strong> design original voices from the characters’ biographies.</p>

<p align="center">
  <a href="#open-hamr-studio">Open Studio</a> · <a href="#new-on-main">What’s new</a> ·
  <a href="#listen">Hear a scene</a> ·
  <a href="#a-voice-for-each-character">Inside Full Cast</a> ·
  <a href="#scans-and-archives">Find your format</a> ·
  <a href="#install-on-linux">Install</a> ·
  <a href="#epub-to-audiobook-in-three-commands">Make a book</a>
</p>

<p align="center">
  <img src="docs/art/hamr-storyforge.png" width="840" alt="An illuminated book sends golden ink into the shapes of a raven, a wolf and a sound wave. A raven in headphones listens beside a brass microphone." />
</p>

## Open HAMR Studio

Run **`hamr studio`** and open **The Lantern at the Ford**. Pick a sentence and switch between two readings to hear how a whisper changes the scene. Open **Meet the cast** to see why Mara whispers and when she should break into a shout. You can explore the sample before downloading any speech models.

[![HAMR Studio’s Cast view under a starlit sky. Mara’s casting direction pairs her usual dry wit with a whisper meant to keep Ivo calm. The source passage appears alongside it.](docs/art/hamr-studio.jpg)](docs/USAGE.md#open-hamr-studio)

Choose **New book** to bring your own manuscript. Studio and the command line share your books, voices and review decisions. A finished edition includes a **chaptered M4B**, the original document, a timed companion and a report. [Make your first book in Studio](docs/USAGE.md#open-hamr-studio).

## New on main

- **Follow the conversation.** Full Cast can connect a nickname to a character when the narrator explains it, follow a reply across a line break and distinguish the writer of a letter from the person [reading it aloud](docs/CAST.md#who-gets-the-line).
- **Hear the difference between a voice and a moment.** A description just after a line can guide that actor’s pitch. If a voice rises *with fear*, the change belongs to that scene. [See how casting uses the evidence](docs/CAST.md#from-biography-to-voice).
- **Give game messages their own voice.** [Local display review](#a-voice-for-the-game-interface) can find status panels, rewards and prompts even when an ebook has lost its formatting.
- **Organize a series in Studio.** Search by author, series, narrator or recording status. Choose covers and cast portraits. You can [update a finished book’s cover and tags](docs/USAGE.md#artwork-and-publication-details) in a new edition without recording it again.

[Install from `main`](#install-on-linux) for these features. [Release notes](RELEASE.md) explain how to upgrade a saved job. [Tagged releases](https://github.com/MimirLab/hamr/releases) may have fewer features.

## Listen

> “Keep your eyes on the lantern,” she whispered, “until the footsteps fade.”
>
> The latch began to turn.
>
> “Run for the bridge!” she shouted.

**[▶ Plain reading](https://raw.githubusercontent.com/MimirLab/hamr/9ed6f5d933fcf0c781380d6b132f585e9989e609/docs/demo/lantern-plain.mp3)** · **[▶ Expressive reading](https://raw.githubusercontent.com/MimirLab/hamr/9ed6f5d933fcf0c781380d6b132f585e9989e609/docs/demo/lantern-expressive.mp3)** · [Read the source](docs/demo/lantern.md)

Both recordings use **one narrator**, Nigel Thornberry. Listen for the whisper picking up again after *she whispered*, the sound of the narrator returning for the latch, and the sudden change at the bridge.

[Hear the 45 included voices](docs/CAST.md#for-the-curious) or play a sample offline with `hamr voice sample nigel-thornberry --play` before downloading a model.

<details>
<summary>Listen to five cast introductions</summary>

| Voice | Reach for it when… | Hear the introduction |
| --- | --- | --- |
| **Nigel Thornberry** | You'd like someone to get genuinely excited about a footprint. | [▶ Nigel](https://raw.githubusercontent.com/MimirLab/hamr/9ed6f5d933fcf0c781380d6b132f585e9989e609/docs/listen/nigel-thornberry.mp3) |
| **Carl Sagan** | The book has a way of making the room feel a little bigger. | [▶ Sagan](https://raw.githubusercontent.com/MimirLab/hamr/9ed6f5d933fcf0c781380d6b132f585e9989e609/docs/listen/carl-sagan.mp3) |
| **Cave Johnson** | The experiment probably goes better if nobody reads the liability waiver. | [▶ Cave](https://raw.githubusercontent.com/MimirLab/hamr/9ed6f5d933fcf0c781380d6b132f585e9989e609/docs/listen/cave-johnson.mp3) |
| **Dr. Orpheus** | There's a cellar door, and naturally you're going to open it. | [▶ Orpheus](https://raw.githubusercontent.com/MimirLab/hamr/9ed6f5d933fcf0c781380d6b132f585e9989e609/docs/listen/dr-orpheus.mp3) |
| **HAL 9000** | A voice this calm should be reassuring. | [▶ HAL](https://raw.githubusercontent.com/MimirLab/hamr/9ed6f5d933fcf0c781380d6b132f585e9989e609/docs/listen/hal-9000.mp3) |

</details>

## What hamr can do

### A voice for each character

> “Quiet,” whispered Nessa, “the lock is dreaming.”
>
> The key turned by itself.
>
> “Was that you?” asked Otis.
>
> “Of course,” said Nessa.

**Full Cast** gives Nessa both halves of the whisper. The narrator reads *whispered Nessa* and describes the turn of the key. Otis asks the question.

**How should Nessa say “Of course”?** Maybe she’s enjoying a trick she pulled off. Maybe the key surprised her just as much as it surprised Otis. A whole book can tell you things about her that these four lines leave open.

1. **Read the whole book.** Hamr follows dialogue tags, actions, forms of address and later introductions. A later introduction can reveal the name of someone you first met as “the captain.” With enhanced analysis, local models revisit uncertain speakers and search across chapters for the details that give each person a history.
2. **Write a biography.** A childhood home, a stated accent, a reputation and a habit of joking when scared can each shape a voice. Hamr keeps the supporting passages and distinguishes an enduring trait from a voice gone hoarse for one night.
3. **Cast the part.** A creative pass turns that evidence into a character concept, an imaginative portrait and directions for the voice and phrasing. Imagine a locksmith who treats every boast as an invitation to share the joke. That gives the actor something to play. The invention stays out of the record of who said what.
4. **Give the actor a voice.** Breeze records a short reference and Hamr checks the spoken words. Automatic casting designs original voices. The 45 familiar voices are yours to select explicitly.
5. **Direct the scene.** Keep Nessa’s voice and change the timing of those last two words. A beat of hesitation could give away the whole trick.

[Try this scene and inspect the plan](docs/CAST.md#try-the-locksmith-scene) · [Follow a biography into casting](docs/CAST.md#from-biography-to-voice) · [Full Cast status](docs/FULL_CAST_STATUS.md)

### Expressive narration

An actor can sound frightened while trying to reassure a child. A storyteller can find the same incident funny. Hamr can give a character and the narrator different directions for their parts of a passage. Ordinary reading follows cues for tone, emphasis and pace. Enhanced preparation can also interpret selected passages for the effect a speaker is trying to have.

When a narrator interrupts a thought, Hamr can ask Breeze for the actor’s **whole line**, check where to cut it and put the narrator back in the middle. The two halves keep a common level. That lets the thought carry across the interruption.

When two characters answer together, Hamr can [record each voice and mix the reply](docs/CAST.md#laughter-and-shared-lines).

How do you keep a recurring reaction from sounding like the same recording played twenty times? [Reviewed prompt banks](docs/PERFORMANCE_PROMPT_BANKS.md) can vary a direction within a specific voice, emotion and engine, then remember the choice on resume. **Acting still needs ears.** A transcript can confirm every word of a plea and miss that the speaker sounds perfectly calm.

[Delivery controls and alternate takes](docs/USAGE.md#expressive-narration) · [Timed whispers and engine support](docs/ENGINES.md#timed-whispers) · [How we test casting](docs/CASTING_QUALITY.md)

### A voice for the game interface

> The interface displayed [Mana: 8.5/10].
>
> “That should be enough,” said Nessa.

The narrator reads *The interface displayed*. Give the meter a cool, precise voice and let Nessa sound a little less certain about the odds.

With a local text model configured, run `hamr cast displays JOB --local` on a Full Cast book to see counts, examples and eligible named replies. It works from the saved words across formats. If someone answers for a teammate, check the proposed speaker separately from the person named on the quest receipt. [Review game conversations](docs/CAST.md#give-a-display-a-voice) to save the proposed passages and choose which replies belong to an existing character or a new voice. Export the selection without rerunning the model. You decide when to apply it.

[Choose an interface voice and review the proposed passages](docs/CAST.md#give-a-display-a-voice) before applying them. Check where the message ends and who answers. A character reading a notice aloud should keep their own voice. Running the search alone leaves the book unchanged.

### Scans and archives

**Start with the copy you have.** Open a manuscript, a scan folder or a whole publishing project with the same `hamr open` command. Hamr builds a reading plan before making sound.

| On your shelf | What Hamr looks for |
| --- | --- |
| EPUB, FictionBook, unencrypted classic Kindle, DAISY | Chapter order, dialogue and notes. EPUB listening keeps forewords and puts publishing boilerplate in the companion. |
| PDF, TIFF, HEIC, CBZ, loose page images | Searchable text where available, local English OCR where needed, page order and captions. A folder of scans can be one book. |
| DOCX, ODT, RTF, Pages, Scrivener | Manuscript order, headings and readable text, including supported revisions and embedded text boxes. |
| Markdown, HTML, plain text, LaTeX, Jupyter, Sphinx | Sections, linked material and the distinction between prose and code. |
| JATS, TEI, BITS, DocBook, PowerPoint, InDesign | Structured articles, editions, slides and publication layouts, with format-specific readers. |
| WordStar, WordPerfect, classic Mac documents, old ebooks | Older writing formats that can be difficult to open on a modern machine. |

Some formats require a particular platform, converter or file version. [Browse the complete reader guide](docs/INTAKE.md#source-readers) · [EPUB and image descriptions](docs/USAGE.md#epub-listening-and-image-descriptions)

### Scanned and mixed PDFs (OCR)

A single page can have searchable paragraphs and a scanned inset. Hamr can read the text directly, run local English OCR on the image, and keep the figure, its labels and its caption together in the companion. Uncertain readings point back to the page. [See how PDF and OCR work](docs/USAGE.md#pdf-and-ocr)

### Contextual reading and book structure

The zeroes in `Room 007` belong there. `1:30` might be a clock time or a duration. Hamr uses nearby words and page structure to decide how to say them. It can carry column headings into table values and place a note near the passage that cites it. Inspect the planned words with `hamr plan "My book.epub" --json`. [Adjust a reading](docs/USAGE.md#tune-readings-that-depend-on-context)

## EPUB to audiobook in three commands

[Install on Linux](#install-on-linux) or see the [Windows preview](docs/ENGINES.md#set-up-on-windows). Replace the filename with your book.

```sh
hamr setup
hamr voice sample nigel-thornberry --play
hamr open "$HOME/Downloads/My book.epub" --voice cast:nigel-thornberry
```

Accept the suggested model in setup, listen to the optional sample, then check the plan and enter `y`. Hamr prints the job ID and saves the finished edition under `~/Audiobooks/JOB-r1/` by default. Use `--output DIRECTORY` for another destination or `--yes` to accept the plan unattended.

### Make a Full Cast book

After speech setup, add the local text and retrieval models for biographies and creative casting.

```sh
hamr setup --cast-analysis
hamr open "My book.epub" --full-cast --cast-analysis enhanced --voice cast:nigel-thornberry
```

When two local judgments disagree about a line, Hamr checks the reporting clause and who speaks on either side. For example, in “Wait,” interrupted Maya, “we need the key,” Maya can keep both halves while the narrator reads the interruption. A listener’s explicit speaker assignment takes priority.

A manuscript might wrap a line between “Wait,” and “interrupted Maya.” Hamr can follow the sentence across that break and still point to the exact words that identify Maya. It [checks those words again](docs/ATTRIBUTION.md#replaying-attribution-evidence) when it reuses a saved analysis.

Here Nigel narrates the prose. `enhanced` requires the configured analysis models. To try speaker identification without loading them, run `hamr plan "My book.epub" --full-cast --cast-analysis code --json`.

Use the printed job ID in place of `JOB`. In `hamr cast review JOB --serve`, hear a voice beside a line from the book, correct who speaks, or request a new actor for one role. See which recordings will change. [Link a returning actor](docs/CAST.md#carry-a-voice-into-another-book) to carry the exact voice into a sequel, or [build a series dossier](docs/CAST.md#build-a-series-dossier) to carry their history forward.

When two characters sound equally plausible on the page, [optional speaker review](docs/ATTRIBUTION.md#optional-speaker-review) checks the line again with nearby dialogue. Studio groups the suggestions by pair. Listen in context and decide on each line individually.

### Bring your own narrator

Import a clean 2–30 second recording you have permission to use, with an exact transcript.

```sh
hamr voice clone my-narrator --reference clean.wav --transcript-file exact.txt
```

Use `--voice my-narrator` for a book. [Prepare a reference and check its transcript](docs/USAGE.md#prepare-a-voice-reference)

### Offline speech-to-text (STT)

“Do open the hatch” and “Do **not** open the hatch” are different instructions. Local recognizers check the recording against the plan for missing words, wrong numbers, repetitions and early endings. Hamr can retry a cutoff or try different punctuation when an aside keeps disappearing.

**Speech alerts are optional.** Once the current recordings have been checked, Hamr can write the M4B with open alerts. The default review highlights likely omissions, repetitions, changes to values or meaning, and listener reports. Ordinary transcript differences stay in the diagnostic evidence. Some real substitutions can go unflagged.

Run `hamr review JOB` for counts and playback commands, or `hamr review JOB --serve` to compare the source, intended reading, transcript and playable take. Run `hamr qa JOB --recheck` to apply updated rules to existing transcripts. [Speech checks](docs/USAGE.md#speech-verifier-presets) · [Review a saved book](docs/USAGE.md#review-saved-speech)

### Resume and repair

After an interruption, `hamr resume JOB` verifies saved takes and continues. To check one line, compare the planned words with the source blocks. If the script is right and the delivery needs work, give just that line another take.

```sh
hamr show JOB --passage u00042
hamr repair JOB --retake u00042
hamr resume JOB
```

Hamr tracks the printed words through edits and reuses unchanged recordings. During mastering it checks the decoded audio for speech lost during export. For a shared line it compares the finished recording with the full mix and with a version missing each actor in turn. A repair publishes a new edition and keeps the old one. [Recovery and repair](docs/USAGE.md#recovery-and-repair) · [Audio mastering](docs/USAGE.md#audio-mastering)

## Install on Linux

You'll need Git, Python 3.12 or newer, [uv](https://docs.astral.sh/uv/getting-started/installation/), FFmpeg with ffprobe, and mpv for playback. The Linux x86-64 CPU and Vulkan builds require AVX2 and the Vulkan loader. A Vulkan GPU needs a working driver.

```sh
git clone https://github.com/MimirLab/hamr.git
cd hamr
uv build --wheel
./install.sh
export PATH="$HOME/.local/bin:$PATH"
hamr --version
hamr studio
```

Run `man hamr` for help. From the checkout, `uv run hamr` runs the source directly. After updating the checkout, rebuild and reinstall the wheel to update the separate command on your PATH.

**Windows x64 is a preview.** CPU Q8 has completed a short audiobook and a forced-exit recovery test. The broader Windows suite still has [open failures](docs/FULL_CAST_STATUS.md#continuing-work). [Windows setup](docs/ENGINES.md#set-up-on-windows)

### Which profile should I choose?

Start with `hamr doctor` to see what fits without loading a model. `hamr setup` considers the device and available memory, checks the chosen runtime and selects speech verification separately. Enhanced casting loads text analysis, retrieval and speech in phases so they can share memory.

Try Q8 on CPU or an 8 GiB Vulkan GPU. F16 is a starting point for a 12–16 GiB discrete GPU. Q6 and Q4 are smaller and can change the delivery. Linux RTX 5090 systems also have a [managed CUDA option](docs/ENGINES.md#rtx-5090-cuda-trial). [Engine guide and listening comparisons](docs/ENGINES.md)

<details>
<summary>Compare profiles, download sizes, and hardware requirements</summary>

The sizes below are the engine and its weights. Checker setup adds approximately 605 MiB for the Whisper pair plus runtime dependencies, or about 801 MB of model files for Fluid INT8.

| Profile | Hardware route¹ | Approx. peak VRAM² | System RAM budget² | Fresh download³ | Quality / speed and testing |
| --- | --- | ---: | ---: | ---: | --- |
| `vulkan-f16` | AMD / NVIDIA / Intel Vulkan GPU | 7–9 GiB | 4–8 GiB | 5.87 GiB | Least weight compression. **Locally tested**, including long narration. |
| `vulkan-q8` | AMD / NVIDIA / Intel Vulkan GPU | 4–6 GiB | 3–6 GiB | 3.34 GiB | Smaller weights and lower memory use. **Tested on Radeon** with matched voice controls and chaptered books. |
| `vulkan-q6` | AMD / NVIDIA / Intel Vulkan GPU | 3.5–5 GiB | 3–6 GiB | 2.93 GiB | More compression. Available in setup, render trials pending. |
| `vulkan-q4` | AMD / NVIDIA / Intel Vulkan GPU | 3–4.5 GiB | 3–6 GiB | 2.43 GiB | Smallest GPU model. Available in setup, render trials pending. |
| `vulkan-q8-cpu-text-encoder` | Vulkan GPU + CPU text encoding | 4–6 GiB | 8–12 GiB | 3.39 GiB | Moves text encoding to CPU. Available in setup, memory savings and render trials pending. |
| `cpu-f16` | CPU | 0 | 10–16 GiB | 5.92 GiB | Least compression and largest RAM budget. Available in setup, render trials pending. |
| `cpu-q8` | CPU | 0 | 8–12 GiB | 3.34 GiB | **Tested on Linux and Windows** with short audiobook renders, speech checks and resume after forced exit. Long-book timing depends on the CPU. |
| `cpu-q6` | CPU | 0 | 7–11 GiB | 2.88 GiB | Lower memory than Q8. Short Full Cast and timed-whisper controls passed on Linux x86_64. |
| `cpu-q4` | CPU | 0 | 6–10 GiB | 2.43 GiB | Smallest CPU model. Available in setup, render trials pending. |

¹ Estimates are for Linux x86-64 with AVX2. GPU profiles need a Vulkan driver. CPU profiles still need the Vulkan loader. The [Windows setup](docs/ENGINES.md#what-hamr-can-use) uses its own pinned runtime.

² Memory figures are estimates for planning. GPU ranges use the [upstream footprints](https://github.com/HoppouAI/Breeze-TTS-2.cpp/blob/4110a9fff4e47d4d1ba850d92d81f3ba86bf39c6/README.md#weights) with headroom. System RAM and CPU-offload peaks haven't been measured. Other applications, reference length and parallel generation affect what fits. Integrated graphics share system RAM.

³ Linux downloads include the runtime, selected weights and model terms, before cache reuse. Windows downloads about 52 MiB more for the four profiles with the updated Linux runtime. Leave at least another 1 GiB for extraction and headroom. One GiB is 1,024³ bytes.

F16 has rendered long narration on a Radeon RX 6800 XT with 16 GiB. Q8 has produced a continuous take over 45 seconds on the same card. See the [measured controls and tensor recipes](docs/ENGINES.md#what-the-quantization-labels-mean). The experimental [RTX 5090 CUDA adapter](docs/ENGINES.md#rtx-5090-cuda-trial) supports managed acquisition with `hamr setup --profile cuda-bf16-fast-decode`, or an existing isolated installation with `hamr setup --cuda-stage`. Native setup, voice design and ordinary cloning have passed on Linux x86_64. Suggested and `--auto` setup prefer it on a single supported GPU with at least 27 GiB free VRAM and the full 20 GiB host planning budget available. Normal automatic CUDA activation and subsequent accepted-reference speech have also passed locally. Setup verifies native speech before replacing the current engine. Audible character quality remains a separate assessment. Other CUDA recipes and MLX remain under research.

As a rough starting point, try **12–16 GiB GPU → F16**, **8 GiB → Q8**, **6 GiB → Q6**, **4 GiB → Q4**. F16 should have at least 9 GiB available. Q4 on a 4 GiB card will be tight. Start small on integrated graphics. For CPU rendering, follow `hamr doctor` to choose a profile that fits current system memory. An open game or another model can change its recommendation.

You can also check the hardware yourself.

```sh
hamr doctor
hamr profiles
lspci -nn | grep -Ei 'VGA|3D|Display'
free -h
vulkaninfo --summary              # Optional: supplied by vulkan-tools
nvidia-smi                        # Optional: NVIDIA hardware
```

If setup runs out of memory, close other GPU-heavy applications or step down from Q8 to Q6 to Q4. Q8 with CPU text encoding may help when system RAM is plentiful. CPU Q4 avoids GPU allocation. If Vulkan is unavailable, check the loader, vendor driver/ICD and device access with `hamr doctor` and `vulkaninfo --summary`. Repeating setup resumes matching partial downloads. A failed setup leaves your active settings and existing books in place.

To choose a specific engine, run `hamr setup --profile vulkan-f16`, replacing `vulkan-f16` as needed. Scripts can use `hamr setup --auto` on eligible hosts. [Engine evidence and benchmarks](docs/ENGINES.md)

</details>

## Files and privacy

Setup downloads models and runtimes. Planning, synthesis, review and speech verification run locally.

Studio can optionally look up public artwork and publication details. With matching enabled, it sends publication identifiers or a title and author to the providers you select. Manuscript passages, private cast records and audio stay on your computer. Leave matching off in **System → Artwork & metadata** or [keep an individual book private](docs/USAGE.md#artwork-and-publication-details).

New Linux installs keep working files in `~/.local/share/hamr`. Set `HAMR_HOME` or pass `--home` to choose another directory. Keep the same home when resuming a job.

## Working on hamr

[Command guide](docs/USAGE.md) · [Operator and automation guide](src/audiobook/agent_guide.md) · [Attribution design](docs/ATTRIBUTION.md) · [Release notes](RELEASE.md) · [MIT application code](LICENSE)

For scripting and accessibility tools, `hamr agent capabilities` lists the JSON commands. Inspect a saved job with `hamr agent inspect JOB`.

For a [bug report](https://github.com/MimirLab/hamr/issues/new), a short invented example, the expected reading and what you heard are ideal. Keep private manuscripts, voice references and job folders off public issues.

```sh
uv sync --frozen --extra test
uv run pytest -q
uv build
python3 tools/check_release.py
```

## Why hamr?

*Hamr* is Old Norse for skin or shape. In *Ynglinga saga*, Odin leaves his body resting while he travels in another form. A book taking on a voice seemed a good use for the name. [Dictionary entry](https://www.germanic-lexicon-project.org/html/oi_cleasbyvigfusson/b0236.html) · [Saga, chapter 7](https://sacred-texts.com/book/heimskringla-or-the-chronicle-of-the-kings-of-norway/the-ynglinga-saga) · [About the artwork](docs/ARTWORK.md)

<p align="center">
  <img src="docs/art/hamr-listener.png" width="160" alt="A raven in copper headphones perches on a book." />
</p>
