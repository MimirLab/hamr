from __future__ import annotations
from . import scratch as runtime_scratch
import argparse,json,os,signal,subprocess,sys,tempfile,time,wave
from pathlib import Path
from . import __version__
from .core import Error,Store,RATE,atomic,digest,dumps,filehash,loadjson,writejson,key
from .importers import inspect,cached_inspect
from .planner import plan
from .backend import Engine,doctor,save_voice,setup,setup_cuda,setup_profile
from .cast import preference
from .jobs import bind_speech,clip_key,cleanup,create,render,repair,preview_binding,preview_take,summary,excerpt
from .installation import command, shell_command


def save_passage_preview(store, job, unit, data, receipt):
    root = store.path(job)
    presentation = {'mode': 'off'}
    with tempfile.TemporaryDirectory(prefix='preview-', dir=root) as staging:
        wave_path = Path(staging) / 'audio.wav'
        if job.get('mastering') == 'natural':
            from .mastering_levels import preview_wav
            presentation = preview_wav(store, job, unit, data, receipt, wave_path)
        else:
            with wave.open(str(wave_path), 'wb') as output:
                output.setparams((1, 2, RATE, 0, 'NONE', 'not compressed'))
                output.writeframes(data)
        audio = wave_path.read_bytes()
    checksum = digest(audio)
    destination = root / f'preview-{unit["id"]}-{checksum}.wav'
    if destination.is_symlink() or destination.exists() and not destination.is_file():
        raise Error('unsafe_path', 'The passage preview path must be a regular file.')
    if not destination.exists() or filehash(destination) != checksum:
        atomic(destination, audio)
    return destination, checksum, presentation


def emit(value,json_mode=False):
    if json_mode: print(dumps(value),end=''); return
    if isinstance(value,dict) and 'job' in value:
        error=value.get('error') or {}
        status=value['status']
        cast_progress=value.get('cast_progress')
        references=value.get('actor_reference_progress')
        if status=='queued' and cast_progress:
            status='Full Cast preparation'
        elif status=='queued' and references:
            status='Character voice preparation'
        if status=='needs_review':
            status={'speech_qa_pending':'Speech check pending', 'speech_qa_review':'Listening review needed',
                    'listening_review':'Listening review needed', 'source_review':'Source review needed'}.get(error.get('code'),'Needs review')
        print(f'{value["job"]} · {status} · {value.get("title","")}')
        if review:=value.get('display_review'):
            print(review['reason'])
            print(review['command'])
        if value['status']!='ready' and (verified:=value.get('verified_clips')):
            total = value.get('total_unique_takes')
            count = f'{verified:,} of {total:,}' if total is not None else f'{verified:,}'
            print(f'Saved audio matches {count} takes in the current plan.')
        if (qa_progress:=value.get('qa_progress')) and (stage:=qa_progress.get('supplemental')):
            print(f'{stage["label"]} · {stage["completed_unique_takes"]:,} of '
                  f'{stage["total_unique_takes"]:,} takes saved')
        if cast_progress and 'roles_to_refresh' in cast_progress:
            count = cast_progress['roles_to_refresh']
            print(f'Character evidence refresh · {count:,} affected {"role" if count==1 else "roles"}')
        if cast_progress and cast_progress['phase']!='starting':
            label=cast_progress['label']
            if 'total' in cast_progress:
                label+=f' · {cast_progress["completed"]:,} of {cast_progress["total"]:,} saved'
            elif 'roles_to_refresh' in cast_progress and cast_progress['phase'] in ('saved','dossiers'):
                label+=f' · {cast_progress["dossier_packets"]:,} dossier packets saved'
            elif cast_progress['phase']=='saved':
                label+=f' · {cast_progress["speaker_proposals"]:,} proposals · {cast_progress["speaker_reviews"]:,} speaker checks'
            print(label)
        if cast_progress:
            if analysis := cast_progress.get('analysis_profile'):
                print('Saved local analysis route · '+analysis['profile'])
            if profile := cast_progress.get('embedding_profile'):
                print('Saved character retrieval · '+profile)
            if profile := cast_progress.get('breeze_profile'):
                print('Configured Breeze rendering · '+profile)
        if references:
            counts = (f'{references["recorded_roles"]:,} of {references["total_roles"]:,} recorded'
                      f' · {references["verified_roles"]:,} speech-verified')
            if references['attempted_roles']>references['recorded_roles']:
                counts+=f' · {references["attempted_roles"]:,} attempted'
            if references['fallback_roles']:
                counts+=f' · {references["fallback_roles"]:,} fell back to assigned voices'
            print('Saved character voice references · '+counts)
        if value.get('output'): print(Path(value['output']) / 'book.m4b')
        if (casting:=value.get('casting')) and casting['count']:
            print(f'Full Cast · {casting["count"]} pending speaking role(s). Narrator playback is a preview.')
            print(casting['review'])
            if not casting['has_analysis']:
                print('Choose voices here or reopen the source with --full-cast --cast-analysis enhanced for original actors.')
        if fallback:=value.get('cast_analysis_fallback'):
            print('Full Cast used code-based speaker attribution. '+fallback['message'])
            if fallback.get('action'):
                print(fallback['action'])
        if (checks:=value.get('mastering_checks')) and checks['unresolved_delivery_regions']:
            print(f'Hamr kept the model\'s volume changes in {checks["unresolved_passages"]} passage(s) because timing or loudness was uncertain.')
            print(f'Level report: {checks["report"]}\nPreview the first affected passage:\n{checks["preview"]}')
        if (delivery:=value.get('performance')) and delivery['fallbacks']:
            print(f'Ordinary reading used after a speech check on {delivery["fallbacks"]} directed passage(s).')
        if reactions:=value.get('reaction_omissions'):
            print(f'Kept the narration for {len(reactions)} character reaction(s) after speech checks found extra words.')
            if value.get('output'): print(Path(value['output']) / 'companion.json')
        if error.get('message'): print(error['message'])
        if value['status']=='needs_review' and value.get('planned_output'):
            print(f'Current audiobook publication is on hold. Planned file: {value["planned_output"]}')
        if error.get('action'): print(error['action'])
        if (refresh:=value.get('cast_dossier_refresh')) and not error.get('action'):
            print('If interrupted, resume the saved book.')
            print(refresh['resume'])
        if detail:=value.get('speech_review'):
            names=', '.join(detail['first_passages'])
            if names:
                suffix=f' and {detail["count"]-len(detail["first_passages"])} more' if detail['count']>len(detail['first_passages']) else ''
                print(f'Optional speech alerts · {names}{suffix}')
                print(f'Export the first clip as a WAV:\n{detail["export"]}')
            print(f'For grouped counts, report and WAV export commands:\n{detail["command"]}')
    elif isinstance(value,dict) and 'jobs' in value:
        if not value['jobs']: print('No audiobook jobs yet. Run hamr open DOCUMENT.')
        for job in value['jobs']: emit(job)
    else: print(dumps(value),end='')


def print_profiles(rows):
    print('Built-in model choices — downloaded when selected')
    print(f'{"Profile":31} {"Download":>9}  {"VRAM estimate":>15}  Status')
    labels = {'locally_tested': 'tested on RX 6800 XT', 'short_control_tested': 'short control tested',
              'implemented_experimental': 'implemented; experimental'}
    for row in rows:
        if not row['implemented']: continue
        low,high=row['estimated_peak_vram_gib']
        memory='CPU only' if high==0 else f'{low:g}–{high:g} GiB'
        label=labels[row['testing_status']]
        print(f'{row["id"]:31} {row["download_bytes"]/1024**3:6.2f} GiB  {memory:>15}  {label}')


def print_doctor(result):
    from .checks_setup import setup_argv

    root=result['state']
    host=result['hardware']
    print(f'hamr doctor · {host["system"]} {host["arch"]}')
    if installation:=result.get('installation'):
        print(f'Running hamr {installation["version"]} · {installation["invoked_as"]}')
        print(f'Command on PATH: {installation["path_command"] or "unavailable"}')
        if host['system'] != 'Windows':
            print(f'Manual: {installation["manual"] or "unavailable on the manual path"}')
        print(f'Speech checking: {"ready" if result["speech_checks_ready"] else "setup needed"}')
    if diagnostic:=result.get('speech_diagnostic'):
        label='installed' if diagnostic['installed'] else diagnostic['recommended']
        if 'speech_verifier' not in result:print(f'Speech diagnostic: {label}. {diagnostic["reason"]}')
    if verifier:=result.get('speech_verifier'):
        print(f'Speech verifier: {verifier["active"] or "setup needed"}. Recommended: {verifier["recommended"]}.')
        print(f'  {verifier["reason"]}')
        if verifier['active']!=verifier['recommended'] and verifier['requested']=='auto':
            print('  To install the recommended verifier, run:')
            print('  '+shell_command(setup_argv(root)))
    if ocr:=result.get('ocr'):
        print(f'Scanned PDFs: {ocr["active_profile"] or "setup available" if ocr["local_engine"] else "Tesseract required"}')
        print(f'  {ocr["reason"]}')
        if not ocr['ready']: print(f'  {ocr["action"]}')
    if washing:=result.get('voice_preparation'):
        names=', '.join(row['profile'] for row in washing['profiles'] if row['installed'])
        print(f'Voice preparation: {names or "setup available"}.')
        print(f'  {washing["reason"]}')
        if not names and washing['recommended_profile']:
            print(f'  {washing["setup_command"]}')
    if analysis:=result.get('cast_analysis'):
        active=analysis['active']
        print(f'Local cast analysis runtime: {active["identity"]["profile"] if active else "optional setup available" if analysis["recommended"] else "unavailable"}.')
        print(f'  {analysis["reason"]}')
        if choice:=analysis['recommended']:
            print(f'  Setup candidate {choice["profile"]} · {choice["context"]} tokens · '
                  f'{choice["cache_key"]}/{choice["cache_value"]} cache · {choice["decoding"]} decoding.')
        if analysis['setup_command'] and not analysis['ready']:
            print(f'  {analysis["setup_command"]}')
    if retrieval:=result.get('cast_embedding'):
        installed = retrieval['active']
        label = installed['identity']['profile'] if installed else 'setup available' if retrieval['recommended'] else 'unavailable'
        print(f'Full Cast character retrieval: {label}.')
        if not installed and retrieval['setup_command']:
            print('  '+retrieval['setup_command'])
    for gpu in host['gpus']:
        memory=gpu.get('available_vram_bytes')
        detail=f'{memory/1024**3:.1f} GiB available budget/free memory' if memory is not None else 'shared or unknown memory'
        print(f'GPU: {gpu["name"]} · {detail}')
    print(f'Vulkan: {host["vulkan"]["status"]} · {host["vulkan"]["reason"]}')
    if host['ram_available_bytes'] is not None:print(f'System RAM available: {host["ram_available_bytes"]/1024**3:.1f} GiB')
    choice=result['recommended_profile']
    if choice:
        print(f'\nSuggested starting choice: {choice["profile"]} ({choice["confidence"]})')
        row=next(r for r in result['profiles'] if r['id']==choice['profile'])
        print('  '+(row['testing_evidence'] or 'Implemented, experimental: real local rendering qualification is pending.'))
        for reason in choice['reasons']:print('  '+reason)
        print('  '+choice['uncertainty'])
        print('\n'+choice['command'])
    else:
        print('\nNo starting choice could be established:')
        fallback=next((r for r in result['profiles'] if r['id']=='cpu-q4'),None)
        for reason in fallback.get('reasons',[]) if fallback else []:print('  '+reason)
    for note in result['uncertainties']:print('Note: '+note)
    for issue in result['issues']:print('Issue: '+issue['action'])
    print('\nFor guided setup, run:')
    print(command(root,'setup'))


def choose_backend(store, json_mode, *, automatic=False, advanced=False, include_checks=True):
    if not automatic and (json_mode or not sys.stdin.isatty()):
        raise Error('profile_required','Select a speech model before downloading.',
                    'Run hamr setup in a terminal, or use --auto or --profile PROFILE in a script.')
    result = doctor(store)
    choice = result['recommended_profile']
    rows = [r for r in result['profiles'] if r['implemented']
            and r['compatibility'] in ('likely', 'tentative')]
    if automatic:
        if choice and choice['automatic_eligible']:
            return choice['profile']
        raise Error('no_automatic_profile','There is no well-established automatic choice for this computer.',
                    'Run hamr setup to choose interactively, or hamr doctor for the hardware details.')
    if not rows:
        print_doctor(result)
        raise Error('no_compatible_profile','No packaged speech model fits the current setup.',
                    'See the hardware and installation notes from hamr doctor.')
    default = choice['profile'] if choice else None
    if default and not advanced:
        row = next(r for r in rows if r['id'] == default)
        if row['settings'].get('device') == 'cpu':
            label = 'Compact model, using your processor'
            reason = 'This choice can make books without a supported graphics device. Rendering may take much longer than playback.'
        elif row['precision'] in ('F16','BF16'):
            label = 'Full model, using your graphics device'
            reason = 'This computer appears to have room for the full model.'
        else:
            label = 'Compact model, using your graphics device'
            reason = 'The smaller model leaves more room for other programs. Listen to a short passage if voice detail matters.'
        print(f'Suggested starting choice: {label}')
        print(reason)
        if row['testing_status'] == 'implemented_experimental':
            print('This choice is experimental on your platform. Setup will check that it starts.')
        elif row['testing_status'] == 'short_control_tested':
            print('This choice passed a short book test. Long-book speed varies by processor.')
        checking = ' Speech checking adds about 0.60 GiB of models plus runtime dependencies.' if include_checks else ''
        print(f'First download: about {row["download_bytes"]/1024**3:.2f} GiB for speech.{checking}')
        while True:
            try: answer = input('Enter to install, a for model choices, or q to cancel: ').strip().lower()
            except EOFError: answer = 'q'
            if not answer:
                return default
            if answer in ('q', 'quit'):
                raise Error('setup_cancelled','Setup cancelled before acquiring any assets.')
            if answer == 'a':
                break
            print('Press Enter to install, a for choices, or q to cancel.')
    else:
        print_doctor(result)
    for i, row in enumerate(rows, 1):
        print(f'{i:2d}. {row["id"]} · {row["download_bytes"]/1024**3:.2f} GiB · {row["compatibility"]}')
        print('    ' + row['tradeoff'])
    while True:
        try: answer = input(f'Choose a number or model ID{f" [{default}]" if default else ""}, or q to cancel: ').strip()
        except EOFError: answer = 'q'
        if answer.lower() in ('q','quit'):
            raise Error('setup_cancelled','Setup cancelled before acquiring any assets.')
        if not answer and default:
            return default
        if answer.isdecimal() and len(answer) < 4 and 1 <= int(answer) <= len(rows):
            return rows[int(answer)-1]['id']
        if any(row['id'] == answer for row in rows):
            return answer
        print('Please enter a listed number or model ID, or q to cancel.')

def add_source(p):
    p.add_argument('--full-cast',action='store_true',help='Give speaking characters distinct voices')
    p.add_argument('--cast-file',type=Path,help='Source-bound character assignments and voice choices as JSON')
    p.add_argument('--cast-analysis',choices=['enhanced','code'],
                   help='Require local text analysis or skip new model calls. Full Cast uses a configured model by default.')
    p.add_argument('--entry',help='Publication ID when a directory or archive contains more than one book')
    p.add_argument('--format',dest='source_format',help='Reader to use for an ambiguous file type')
    p.add_argument('--encoding',help='Known encoding of plain text, AsciiDoc, Org, LaTeX, reStructuredText, TextBundle or compiled HTML Help')
    p.add_argument('--offline',action='store_true',help='Use only installed source readers and OCR assets')
    p.add_argument('--document-policy',type=Path,help='Source-hash-bound verified companion decisions as JSON'); p.add_argument('source',type=Path); p.add_argument('--mode',choices=['listen','study','procedure'],default=None); p.add_argument('--profile',dest='listening_profile',help='Saved listening defaults created with hamr profile'); p.add_argument('--section',action='append',default=[],help='Exact chapter=listen|study|procedure'); p.add_argument('--tables',choices=['speak','companion'],default=None); p.add_argument('--code',choices=['speak','companion'],default=None); p.add_argument('--references',choices=['speak','companion'],default=None); p.add_argument('--notes',choices=['after_paragraph','inline','companion'],default=None)
    p.add_argument('--chapters',help='Source chapter occurrences, e.g.5,2-3,2; original order is retained. Use all to reset.')
    p.add_argument('--context',type=Path,help='Context cue weights, conventions and review mode as JSON')
    add_performance(p)
    add_context_review(p)


def add_performance(p):
    from .performance import MODES
    p.add_argument('--performance',choices=MODES,metavar='{auto,off}',
                   help='Follow expressive cues (the default) or read plainly (off)')


def add_context_review(p):
    group=p.add_mutually_exclusive_group()
    group.add_argument('--context-review',type=Path,help='Local JSON array of replies to source-bound context review requests')
    group.add_argument('--context-review-endpoint',help='Explicit loopback HTTP candidate reviewer for this command')

def policy(a):
    selected={**getattr(a,'reading_defaults',{}),**getattr(a,'saved_policy',{}),**{k:getattr(a,k) for k in ('mode','tables','code','references','notes','performance') if getattr(a,k,None) is not None}}
    sections=dict(selected.get('sections',{}))
    for item in getattr(a,'section',[]):
        name,sep,mode=item.rpartition('=')
        if not sep or not name or mode not in ('listen','study','procedure'): raise Error('section_policy','Use --section EXACT_CHAPTER=listen|study|procedure.')
        sections[name]={'mode':mode}
    if sections: selected['sections']=sections
    if getattr(a,'document_policy',None): selected['document']=loadjson(a.document_policy)
    if getattr(a,'context',None):
        from .context_config import effective,read
        selected['context']=effective(read(a.context))
    if getattr(a,'context_review',None):
        from .context_config import read
        selected['context_review']=read(a.context_review)
    if getattr(a,'chapters',None) is not None:
        from .selection import parse
        selected['chapters']=parse(a.chapters)
    if getattr(a,'cast_file',None):
        selected['full_cast']=loadjson(a.cast_file)
    elif getattr(a,'full_cast',False):
        selected['full_cast']={}
    return selected

def parser():
    from .mastering import MODES as mastering_modes, DEFAULT as mastering_default
    p=argparse.ArgumentParser(prog='hamr',description='hamr — local audiobooks with character voices, source review and recoverable rendering. Models acquired only by setup.'); p.add_argument('--version',action='version',version=__version__)
    p.add_argument('--home',type=Path,help='Private app state (or HAMR_HOME; AUDIOBOOK_HOME is also supported)'); p.add_argument('--json',action='store_true',help='Versioned JSON, no prompts')
    subs=p.add_subparsers(dest='command',required=True,metavar='COMMAND')
    def sub(name,help):
        q=subs.add_parser(name,help=help); q.add_argument('--json',action='store_true',default=argparse.SUPPRESS); return q
    q=sub('studio','Open the local audiobook studio in a browser')
    q.add_argument('--no-browser',action='store_true',help='Print the private URL without opening it')
    sub('doctor','Inspect host and dependencies without downloading')
    q=sub('settings','Show or change the default reading style for new books')
    q.add_argument('--performance',choices=('auto','off'),help='Set expressive (auto) or plain (off) delivery')
    q.add_argument('--mode',choices=('listen','study','procedure'),help='Set the default document reading mode')
    q=sub('profile','Save explicit reusable listening defaults'); q.add_argument('name'); q.add_argument('--mode',choices=['listen','study','procedure'],default='listen'); q.add_argument('--tables',choices=['speak','companion'],default='speak'); q.add_argument('--code',choices=['speak','companion']); q.add_argument('--references',choices=['speak','companion']); q.add_argument('--notes',choices=['after_paragraph','inline','companion']); q.add_argument('--pronounce',action='append',default=[]); q.add_argument('--section',action='append',default=[])
    q.add_argument('--context',type=Path,help='Save reusable context settings from JSON')
    add_performance(q)
    q=sub('setup','Prepare and check a speech engine')
    selection=q.add_mutually_exclusive_group()
    selection.add_argument('--profile',dest='backend_profile',help='Choose a specific model from hamr profiles')
    selection.add_argument('--auto',action='store_true',help='Install the recommendation if hardware fit and evidence support it')
    selection.add_argument('--choose',action='store_true',help='Show advanced model choices')
    selection.add_argument('--cuda-stage',type=Path,help='Verify and activate an existing staged RTX 5090 CUDA runtime')
    q.add_argument('--cache',type=Path)
    scope=q.add_mutually_exclusive_group()
    scope.add_argument('--engine-only',action='store_true',help='Set up just the speech engine')
    scope.add_argument('--checks-only',action='store_true',help='Set up offline speech checking without an engine profile')
    scope.add_argument('--diagnostic-asr',choices=('auto','fluid-int8'),help='Install only the optional local speech diagnostic')
    scope.add_argument('--ocr-only',action='store_true',help='Set up offline OCR for scanned PDFs')
    scope.add_argument('--wash-only',action='store_true',help='Set up local preparation of custom voice references')
    scope.add_argument('--cast-analysis',action='store_true',help='Set up local Full Cast character retrieval and analysis')
    q.add_argument('--cast-profile',help='Select a profile from hamr doctor --json or speaker-pass for a complete ordinary pass or speaker-comparison for experimental scoring')
    q.add_argument('--embedding-profile',help='Select an exact Full Cast embedding profile from hamr doctor --json')
    q.add_argument('--cast-context',type=int,help='Analysis context tokens. By default, setup chooses a window that fits.')
    q.add_argument('--wash-profile',help='Voice preparation profile from hamr doctor (default: auto)')
    from .checks_setup import PROFILES as asr_profiles
    q.add_argument('--asr-profile',choices=asr_profiles,help='Choose offline speech verification (default: auto)')
    q.add_argument('--ocr-profile',choices=('auto','tesseract-fast'),help='Also set up scanned PDF support using this profile')
    sub('profiles','Show pinned candidate catalog and implemented profiles')
    from .volume_cli import add_commands as add_volume_commands
    add_volume_commands(sub)
    for name in ['plan','queue','open']:
        q=sub(name,{'plan':'Inspect and plan without model setup','queue':'Persist a headless job','open':'Review and start a document'}[name]); add_source(q)
        if name!='plan': q.add_argument('--voice',help='Saved voice name or cast:CHARACTER'); q.add_argument('--output',type=Path); q.add_argument('--parallel',type=int,choices=range(1,5),default=1,help='Concurrent generation streams; default 1'); q.add_argument('--label',help='Publication label appended to title, for example AI-generated comparison')
        if name!='plan':
            q.add_argument('--skip-display-review',action='store_true',
                           help='Skip the one-time Game Interface review suggestion for a new Full Cast book')
            q.add_argument('--mastering',choices=mastering_modes,default=mastering_default,
                           help='Balance finished book volume (natural, default) or leave the original playback level (off)')
        if name=='open':
            q.add_argument('--yes',action='store_true')
            q.add_argument('--play',action='store_true',help='Play the M4B after publication')
    q=sub('source','Recover an exact original file or archive member from a finished book')
    q.add_argument('book',type=Path); q.add_argument('location',help='Source location or passage ID from source.html'); q.add_argument('--output',type=Path,required=True)
    for name in ['render','resume']:
        q=sub(name,'Render, check and publish a saved book'); q.add_argument('job'); q.add_argument('--output',type=Path);q.add_argument('--no-synthesis',action='store_true',help='Assemble only verified, already checked takes; never start the speech backend');q.add_argument('--max-new-takes',type=int,help='Use a manual render batch with this limit; resume normally to check and publish')
    q=sub('run','Run the durable speech/CPU-QA/review/publication pipeline');q.add_argument('job');q.add_argument('--asr-python',type=Path);q.add_argument('--asr-model',type=Path);q.add_argument('--second-model',type=Path);q.add_argument('--batch-takes',type=int,default=1);q.add_argument('--max-retakes',type=int,default=8);q.add_argument('--max-new-takes',type=int,help='Limit new recordings for this run. Use 0 to check saved takes and queue corroborated retakes.');q.add_argument('--prepare-clear',action='store_true',help='Prepare accounted speech while source issues still hold publication');q.add_argument('--resident',action='store_true',help='Retain the owned model across render batches, CPU review and batch rests');q.add_argument('--batch-rest-seconds',type=float,default=0,help='Pause new generation between resident batches while retaining the model')
    q.add_argument('--overlap-batch-rest',action='store_true',help='Count CPU review after a committed render batch toward its minimum rest interval')
    q=sub('status','List jobs or reconcile ready output'); q.add_argument('job',nargs='?')
    q=sub('show','Inspect saved plan and exact unresolved locations'); q.add_argument('job')
    scope=q.add_mutually_exclusive_group()
    scope.add_argument('--content',action='store_true',help='Explicitly export source/script content')
    scope.add_argument('--passage',metavar='ID',help='Inspect one reading and its source blocks')
    q.add_argument('--expect-revision',type=int,help='Inspect only this saved revision')
    q=sub('repair','Change only a scoped pronunciation, verified passage or saved voice'); q.add_argument('job'); q.add_argument('--pronounce'); q.add_argument('--repackage',action='store_true'); q.add_argument('--reimport',action='store_true'); q.add_argument('--upgrade-rules',action='store_true'); q.add_argument('--retake'); q.add_argument('--block'); q.add_argument('--text-file',type=Path); q.add_argument('--voice'); q.add_argument('--document-policy',type=Path);q.add_argument('--metadata',type=Path,help='Source-preserving publication metadata overrides as JSON; null clears, inherit resets')
    q.add_argument('--context',type=Path,help='Replace contextual reading settings and replan'); add_context_review(q)
    add_performance(q)
    q.add_argument('--mastering',choices=mastering_modes,help='Reassemble using the accepted narration with this mastering mode')
    q.add_argument('--references',choices=['speak','companion'],help='Change how the saved job reads citations and reference material')
    q.add_argument('--chapters',help='Replace source chapter occurrence selection; all restores complete source order.')
    q.add_argument('--expect-revision',type=int,help='Apply only to the specified job revision')
    q.add_argument('--cast-file',type=Path,help='Replace the source-bound character assignments and cast')
    q.add_argument('--adopt-audition',type=Path,metavar='MANIFEST',help='Use an approved passage recording from preview --compare')
    q.add_argument('--take',metavar='NAME',help='Exact take name from the comparison manifest')
    for state in ['pause','cancel']:
        q=sub(state,'Mark a non-running job '+state+'d'); q.add_argument('job')
    q=sub('cleanup','Report or remove unreferenced owned scratch/cache'); q.add_argument('--apply',action='store_true'); q.add_argument('--purge-job')
    q=sub('worker','Process the durable queue; failed/review jobs do not block others'); q.add_argument('--once',action='store_true'); q.add_argument('--detach',action='store_true')
    q=sub('review','Summarize, listen to or resolve speech-review flags'); q.add_argument('job')
    action=q.add_mutually_exclusive_group()
    action.add_argument('--serve',action='store_true',help='Open a local browser review with playable recordings')
    action.add_argument('--play',dest='play_utterance',metavar='PASSAGE',help='Play one committed recording with mpv')
    action.add_argument('--instructions',nargs='?',const='',metavar='PASSAGE',
                        help='Print report, playback and WAV export commands for a passage')
    action.add_argument('--report',type=Path,help='Write the grouped report as Markdown, or JSON with a .json extension')
    action.add_argument('--accept',dest='accept_utterance');action.add_argument('--flag',dest='flag_utterance')
    action.add_argument('--accept-group',metavar='GROUP',help='Accept every exact recording in a sampled repeated-word group')
    q.add_argument('--reason',help='Record what you checked or heard')
    q.add_argument('--kind',choices=('recording','planned_reading'),help='Type of finding with --flag')
    q.add_argument('--expect-pcm',metavar='SHA256',help='Save a decision only for the specified PCM checksum')
    q.add_argument('--expect-revision',type=int,help='Apply only to the specified job revision')
    q=sub('qa','Check saved narration locally; resume normally to check and publish'); q.add_argument('job'); q.add_argument('--asr-python',type=Path,help='Optional Python executable for a custom checker'); q.add_argument('--asr-model',type=Path,help='Optional local model directory for a custom checker'); q.add_argument('--all',action='store_true'); q.add_argument('--require-review',action='store_true',help='Check all takes and save nonblocking speech alerts')
    q.add_argument('--all-differences', action='store_true', help='Include ordinary transcript differences and additional word checks for diagnosis')
    q.add_argument('--recheck',action='store_true',help='Recompare existing exact-audio transcripts without speech generation or recognition')
    q=sub('transcribe','Compare unprompted local transcripts without changing audio or job state')
    q.add_argument('input',help='Local audio file, or a job ID with --utterance')
    q.add_argument('--utterance',help='Read this exact committed passage from the given job')
    q.add_argument('--asr-python',type=Path)
    q.add_argument('--asr-model',type=Path)
    q.add_argument('--second-model',type=Path)
    q=sub('excerpt','Export consecutive committed takes while a render continues'); q.add_argument('job'); q.add_argument('--start',default='u00001'); q.add_argument('--count',type=int,default=4); q.add_argument('--output',type=Path,required=True)
    q=sub('preview','Audition an actual planned passage outside ready output'); q.add_argument('job'); q.add_argument('--utterance',default='u00001'); q.add_argument('--play',action='store_true')
    q.add_argument('--compare',type=Path,help='Audition named overrides from a JSON file without changing the job')
    q=sub('play','Open ready M4B in the real target player'); q.add_argument('job'); q.add_argument('--start',type=float,default=0)
    q=sub('voice','Browse the built-in cast and manage reusable narrators'); v=q.add_subparsers(dest='voice_command',required=True)
    z=v.add_parser('list',help='List saved custom narrators'); z.add_argument('--json',action='store_true',default=argparse.SUPPRESS)
    for command, help_text in (
        ('cast', 'Browse the built-in character cast'),
        ('sample', 'Find or play a built-in listening sample'),
        ('select', 'Select a built-in character for new books'),
    ):
        z = v.add_parser(command, help=help_text)
        z.add_argument('--json', action='store_true', default=argparse.SUPPRESS)
        if command != 'cast':
            z.add_argument('character', help='Character ID from hamr voice cast')
        if command == 'sample':
            z.add_argument('--play', action='store_true')
    for mode in ['design','clone']:
        z=v.add_parser(mode); z.add_argument('--json',action='store_true',default=argparse.SUPPRESS); z.add_argument('name'); z.add_argument('--no-default',action='store_true',help='Keep the current default narrator'); z.add_argument('--transcript-file',type=Path,required=True); z.add_argument('--description',default='A calm, clear English audiobook narrator with a natural, steady delivery.')
        if mode=='clone':
            z.add_argument('--reference',type=Path,required=True)
            z.add_argument('--wash',default='auto',help='Use an installed qualified treatment when needed, off, or an explicit profile')
            z.add_argument('--channel',type=int,help='Use one source channel, numbered from 1')
    q=sub('cast','Inspect and edit a book’s character assignments')
    cast_commands=q.add_subparsers(dest='cast_command',required=True)
    z=cast_commands.add_parser('inspect',help='Show a saved book cast and voice fingerprints')
    z.add_argument('job')
    z.add_argument('--json',action='store_true',default=argparse.SUPPRESS)
    z=cast_commands.add_parser('dossier',help='Read character evidence and suggested voice briefs')
    z.add_argument('job')
    z.add_argument('--role',help='Show one character by name or exact role ID')
    z.add_argument('--json',action='store_true',default=argparse.SUPPRESS)
    z=cast_commands.add_parser('export',help='Write an editable, source-bound cast recipe')
    z.add_argument('job')
    z.add_argument('--output',type=Path,help='Write a new cast file; omit to print the JSON recipe')
    z.add_argument('--json',action='store_true',default=argparse.SUPPRESS)
    z=cast_commands.add_parser('displays',help='Review game-interface readings in the current plan')
    z.add_argument('job')
    z.add_argument('--list-styles',action='store_true',help='List available EPUB paragraph styles for manual selection')
    z.add_argument('--style',action='append',default=[],help='Select eligible paragraphs in this exact EPUB style with --voice')
    z.add_argument('--local',action='store_true',help='Look for additional game messages with the configured local text model')
    z.add_argument('--from-review',type=Path,help='Use a saved display preview without another model pass')
    z.add_argument('--reply-voice',action='append',default=[],metavar='CHOICE=VOICE',
                   help='Give a reply a new voice. Join choice IDs with commas only for the same person.')
    z.add_argument('--reply-role',action='append',default=[],metavar='CHOICE=ROLE_ID',
                   help='Confirm a reply belongs to an existing cast member and keep their voice.')
    z.add_argument('--voice',help='Export proposed display spans for this chosen voice')
    z.add_argument('--json',action='store_true',default=argparse.SUPPRESS)
    z=cast_commands.add_parser('review',help='Review and edit a saved cast')
    z.add_argument('job')
    modes=z.add_mutually_exclusive_group()
    modes.add_argument('--serve',action='store_true',help='Open a local browser review')
    modes.add_argument('--edit',type=Path,help='Preview a revision-bound JSON edit')
    z.add_argument('--apply',action='store_true',help='Apply the previously previewed JSON edit')
    z.add_argument('--json',action='store_true',default=argparse.SUPPRESS)
    z=cast_commands.add_parser('tickets',help='List confirmed speaker attribution defects')
    view=z.add_mutually_exclusive_group()
    view.add_argument('--job',help='List tickets first found in this job')
    view.add_argument('--scan',metavar='JOB',help='Record verified corrections from an existing cast analysis')
    z.add_argument('--claim-store',type=Path,help='Show work claims from this shared SQLite file when listing tickets')
    z.add_argument('--json',action='store_true',default=argparse.SUPPRESS)
    z=cast_commands.add_parser('report',help='File a speaker attribution defect without editing the cast')
    z.add_argument('job')
    z.add_argument('occurrence',help='Exact occurrence ID from cast review')
    z.add_argument('--expect-revision',type=int,required=True)
    z.add_argument('--expected',required=True,help='Correct speaker label or exact role ID')
    z.add_argument('--local-role',action='store_true',help='Resolve the expected descriptive label within this quotation’s source scene')
    z.add_argument('--reason',required=True,help='Source evidence that establishes the correction')
    z.add_argument('--json',action='store_true',default=argparse.SUPPRESS)
    z=cast_commands.add_parser('claim',help='Reserve one or more speaker tickets in a shared claims file')
    z.add_argument('tickets',nargs='+',metavar='TICKET')
    z.add_argument('--owner',required=True,help='Unique worker or thread ID')
    z.add_argument('--claim-store',type=Path,required=True,help='Shared SQLite file for attribution claims')
    z.add_argument('--verify',action='store_true',help='Record a current planner recheck and claim only defects that reproduce')
    z.add_argument('--source-only',action='store_true',help='Check current source rules and claim only defects that reproduce without saved model decisions')
    z.add_argument('--reopen',action='store_true',help='Claim previously completed source ranges for a new fix')
    z.add_argument('--json',action='store_true',default=argparse.SUPPRESS)
    z=cast_commands.add_parser('verify-ticket',help='Check speaker tickets against the current planner')
    z.add_argument('tickets',nargs='+',metavar='TICKET')
    z.add_argument('--source-only',action='store_true',help='Check source rules without replaying saved model decisions')
    z.add_argument('--claim-store',type=Path,help='Record the recheck in this shared SQLite file without taking a claim')
    z.add_argument('--owner',help='Unique worker or thread ID for a shared recheck')
    z.add_argument('--json',action='store_true',default=argparse.SUPPRESS)
    z=cast_commands.add_parser('claims',help='Show attribution claims and their results')
    z.add_argument('--claim-store',type=Path,required=True,help='Shared SQLite file for attribution claims')
    z.add_argument('--json',action='store_true',default=argparse.SUPPRESS)
    for name,help_text in (('release-claim','Release uncompleted attribution work'),
                           ('complete-claim','Record the result of a completed attribution claim')):
        z=cast_commands.add_parser(name,help=help_text)
        z.add_argument('claim',metavar='CLAIM')
        z.add_argument('--owner',required=True,help='Owner ID returned with the claim')
        z.add_argument('--claim-store',type=Path,required=True,help='Shared SQLite file for attribution claims')
        if name=='complete-claim':
            z.add_argument('--result',required=True,help='Commit or exact qualification receipt')
        z.add_argument('--json',action='store_true',default=argparse.SUPPRESS)
    sub('completion','Print shell completion').add_argument('shell',choices=('bash','zsh','fish'))
    from .operator_cli import add_commands
    add_commands(subs)
    return p


def cast_command(store, args):
    from . import cast

    if args.voice_command == 'cast':
        result = cast.library(store)
        if args.json:
            emit(result, True)
            return
        print('Character cast')
        for entry in result['characters']:
            status = ' · default for new books' if entry['voice'] == result['default_voice'] else ''
            if entry['sample_kind'] == 'introduction' and entry['sample_available']:
                status += ' · introduction available'
            elif entry['sample_kind'] == 'reference' and entry['sample_available']:
                status += ' · plays source reference'
            elif not entry['sample_available']:
                status += ' · preview unavailable'
            if not entry['available']:
                status += ' · audio unavailable in this build'
            print(f"{entry['name']} · {entry['id']}{status}")
            print(f"  {entry['description']}")
        print('Listen with hamr voice sample CHARACTER --play')
        print('Select with hamr voice select CHARACTER')
    elif args.voice_command == 'sample':
        result = cast.sample(args.character)
        if args.json:
            emit(result, True)
        else:
            print(result['sample'])
        if args.play:
            from .core import run
            run(['mpv', '--no-video', result['sample']])
    else:
        result = cast.select(store, args.character)
        if args.json:
            emit(result, True)
        else:
            print(f"{result['name']} selected for new books.")


def discard_closed_output():
    # The controlling terminal is gone; avoid a second failure during interpreter flush.
    for stream in (sys.stdout,sys.stderr):
        try:
            target=stream.fileno(); replacement=os.open(os.devnull,os.O_WRONLY)
            if replacement!=target: os.dup2(replacement,target); os.close(replacement)
        except (OSError,ValueError,AttributeError): pass


def main(argv=None):
    if os.name == 'nt':
        for stream in (sys.stdout,sys.stderr):
            if hasattr(stream,'reconfigure'):
                stream.reconfigure(encoding='utf-8')
    try:
        from .scratch import command_scope
        with command_scope():
            return dispatch(argv)
    except BrokenPipeError:
        discard_closed_output()
        return 0


def emit_error(error, json_mode):
    if json_mode:
        emit({'schema_version':1,'error':{'code':error.code,'message':error.message,'action':error.action, **({'candidates':error.candidates} if hasattr(error,'candidates') else {})}},True)
    else:
        print(f'hamr: {error.message}', file=sys.stderr)
        if error.action: print(error.action, file=sys.stderr)
    return 2


def dispatch(argv=None):
    arguments = list(sys.argv[1:] if argv is None else argv)
    p = parser()
    if arguments == ['--help-json']:
        from .operator_cli import capabilities
        emit(capabilities(p), True)
        return 0
    a=p.parse_args(arguments); jm=a.json
    s=None
    def interrupted(signum,frame): raise KeyboardInterrupt
    for name in ('SIGTERM','SIGHUP','SIGBREAK'):
        if (handler:=getattr(signal,name,None)) is not None:
            signal.signal(handler,interrupted)
    try:
        if a.command in ('agent','completion'):
            from .operator_cli import dispatch as operator_dispatch
            return operator_dispatch(p,a)
        if a.command=='cast' and a.cast_command in ('claims','release-claim','complete-claim'):
            from . import cast_ticket_claims

            if a.cast_command=='claims':
                result=cast_ticket_claims.claims(a.claim_store)
            else:
                result=cast_ticket_claims.finish(a.claim_store,a.claim,a.owner,result=getattr(a,'result',None))
            emit(result,True)
            return 0
        s=Store(a.home)
        if a.command=='studio':
            from .studio_server import serve
            serve(s,open_browser=not a.no_browser)
            return 0
        if a.command in ('plan','queue','open'):
            a.reading_defaults=preference(s).get('reading',{})
        if getattr(a,'listening_profile',None):
            import re
            if not re.fullmatch('[A-Za-z0-9_-]{1,64}',a.listening_profile): raise Error('profile_name','Invalid listening profile name.')
            path=s.root/'profiles'/(a.listening_profile+'.json')
            if not path.is_file(): raise Error('listening_profile_missing',f'Saved listening profile not found: {path}',f'Create it with hamr profile {a.listening_profile}, or omit --profile. Backend profiles belong to hamr setup --profile.')
            saved=loadjson(path); a.saved_policy=saved['policy']; a.aliases=saved['aliases']
        else: a.aliases={}
        if a.command=='doctor':
            result=doctor(s)
            emit(result,True) if jm else print_doctor(result)
        elif a.command=='settings':
            changes={name:getattr(a,name) for name in ('mode','performance') if getattr(a,name) is not None}
            if changes:
                with s.lock():
                    saved=preference(s)
                    reading={**saved.get('reading',{}),**changes}
                    writejson(s.root/'preferences.json',{**saved,'reading':reading})
            else:
                reading=preference(s).get('reading',{})
            effective={'mode':'listen','performance':'auto',**reading}
            if jm: emit({'schema_version':1,'reading':effective},True)
            else:
                print('Delivery: '+{'auto':'Expressive','off':'Plain'}[effective['performance']])
                print('Reading mode: '+effective['mode'])
        elif a.command=='profiles':
            from .backend import CATALOG
            from .hardware import profile_catalog
            c=loadjson(CATALOG);rows=profile_catalog(c)
            if jm:emit({'schema_version':1,'profiles':rows,'implemented_runtime':'hoppou',
                        'implemented_runtimes':sorted({r['runtime'] for r in rows if r['implemented']}),
                        'automatic_selection':False},True)
            else:
                print_profiles(rows)
                print('\nResearch catalog only (no setup adapter in this build):')
                print(', '.join(r['id'] for r in rows if not r['implemented']))
        elif a.command=='profile':
            import re
            if not re.fullmatch('[A-Za-z0-9_-]{1,64}',a.name): raise Error('profile_name','Invalid profile name.')
            aliases={}
            for pair in a.pronounce:
                src,sep,dst=pair.partition('=')
                if not sep or not src or not dst: raise Error('alias_format','Pronunciation format is SOURCE=SPOKEN.')
                aliases[src]=dst
            value={'schema_version':1,'name':a.name,'policy':policy(a),'aliases':aliases}
            writejson(s.root/'profiles'/(a.name+'.json'),value); emit(value,True)
        elif a.command=='setup':
            from .checks_setup import preflight, provision, setup_argv, speech_advice
            from .ocr_setup import provision as provision_ocr
            from .setup_progress import SetupProgress
            progress=SetupProgress()
            asr_options={'asr_profile':a.asr_profile} if a.asr_profile else {}
            staged_cuda = a.cuda_stage is not None
            if staged_cuda and any((a.cast_analysis,a.wash_only,a.ocr_only,a.checks_only,a.diagnostic_asr)):
                raise Error('setup_scope','--cuda-stage requires speech engine setup.')
            if not a.cast_analysis and (a.cast_profile is not None or a.cast_context is not None or a.embedding_profile is not None):
                raise Error('setup_scope','--cast-profile, --cast-context, and --embedding-profile require --cast-analysis.')
            if a.wash_profile and not a.wash_only:
                raise Error('setup_scope','--wash-profile requires --wash-only.')
            if a.wash_only and (a.asr_profile or a.ocr_profile or a.backend_profile or a.auto or a.choose):
                raise Error('setup_scope','--wash-only sets up voice preparation independently.')
            if a.asr_profile and (a.engine_only or a.ocr_only or a.diagnostic_asr):
                raise Error('setup_scope','--asr-profile requires ordinary setup or --checks-only.')
            if a.ocr_profile and (a.checks_only or a.engine_only or a.diagnostic_asr):
                raise Error('setup_scope','--ocr-profile needs ordinary setup or --ocr-only.')
            if a.cast_analysis:
                if a.asr_profile or a.ocr_profile or a.backend_profile or a.auto or a.choose:
                    raise Error('setup_scope','--cast-analysis installs character retrieval and analysis independently.')
                from .cast_setup import provision as provision_cast
                from .embedding_setup import provision as provision_embeddings
                with s.lock('pipeline'):
                    embedding = provision_embeddings(s,progress,a.cache,a.embedding_profile)
                    analysis = provision_cast(s,progress,a.cache,a.cast_profile,a.cast_context)
                result={'schema_version':1,'cast_analysis':analysis,'cast_embedding':embedding}
            elif a.wash_only:
                from .wash_setup import provision as provision_wash
                with s.lock():
                    result={'schema_version':1,'voice_preparation':provision_wash(s,progress,a.cache,a.wash_profile or 'auto')}
            elif a.ocr_only:
                if a.backend_profile or a.auto or a.choose:
                    raise Error('setup_scope','--ocr-only does not select a speech engine.')
                with s.lock():
                    result={'schema_version':1,'ocr':provision_ocr(s,progress,a.cache,a.ocr_profile or 'auto')}
            elif a.checks_only:
                if a.backend_profile or a.auto or a.choose:
                    raise Error('setup_scope', '--checks-only does not select a speech engine.')
                with s.lock():
                    result={'schema_version':1,'speech_checks':provision(s,progress,a.cache,**asr_options)}
            elif a.diagnostic_asr:
                if a.backend_profile or a.auto or a.choose:
                    raise Error('setup_scope','--diagnostic-asr installs the speech diagnostic on its own.')
                from .asr_fluid import advice as diagnostic_advice, provision as provision_diagnostic
                from .hardware import inspect_host
                fit=diagnostic_advice(s,inspect_host())
                if not fit['fits']:
                    if a.diagnostic_asr!='auto':
                        raise Error('asr_diagnostic_fit',fit['reason'],
                                    'To install the Whisper checker, run:\n'+shell_command(setup_argv(s.root,'whisper')))
                    result={'schema_version':1,'speech_diagnostic_advice':fit}
                else:
                    with s.lock():
                        result={'schema_version':1,'speech_diagnostic':provision_diagnostic(s,progress,a.cache),
                                'speech_diagnostic_advice':fit}
            else:
                selected = None if staged_cuda else (a.backend_profile or choose_backend(
                    s,jm,automatic=a.auto,advanced=a.choose,include_checks=not a.engine_only))
                if not a.engine_only:
                    if selected is not None:
                        setup_profile(selected)
                    preflight()
                stage=None if a.engine_only else lambda: provision(s,progress,a.cache,activate=False,**asr_options)
                ocr_profile=a.ocr_profile
                if not ocr_profile and not (a.engine_only or jm or a.auto) and sys.stdin.isatty():
                    from .ocr_setup import MODEL_BYTES, NOTICE_BYTES
                    from .pdf_ocr import tesseract_binary
                    if tesseract_binary()[0].is_file():
                        megabytes=(MODEL_BYTES+NOTICE_BYTES) / 1_000_000
                        try: answer=input(f'Add offline scanned PDF support using installed Tesseract ({megabytes:.1f} MB)? [Y/n] ').strip().lower()
                        except EOFError: answer='n'
                        if answer in ('','y','yes'): ocr_profile='auto'
                    else:
                        print('Scanned PDFs can be enabled after installing Tesseract. Run hamr setup --ocr-only.')
                ocr_stage=None
                if ocr_profile:
                    from .ocr_setup import preflight as preflight_ocr
                    preflight_ocr(ocr_profile)
                    ocr_stage=lambda: provision_ocr(s,progress,a.cache,ocr_profile,activate=False)
                options = {'progress':progress,'before_activate':stage,'before_ocr_activate':ocr_stage}
                result = (setup_cuda(s,a.cuda_stage,**options) if staged_cuda else
                          setup(s,selected,a.cache,**options))
            if result.get('speech_checks'):
                result['speech_verifier']=speech_advice(s)
            if jm: emit(result,True)
            else:
                if result.get('profile'): print(f'Speech engine ready: {result["profile"]}')
                if checks:=result.get('speech_checks'):
                    print(f'Offline speech verifier ready: {result["speech_verifier"]["active"]}.')
                    if reason:=checks.get('selection_reason'):print(reason)
                if result.get('ocr'): print('Offline scanned PDF support ready.')
                if result.get('voice_preparation'):
                    print(f'Local voice preparation ready: {result["voice_preparation"]["profile"]}.')
                if analysis:=result.get('cast_analysis'):
                    installed=analysis['qualification']['identity']
                    print(f'Local cast analysis runtime verified: {installed["profile"]} · {installed["context"]} tokens.')
                    print(f'Local character evidence retrieval verified: {result["cast_embedding"]["identity"]["profile"]}.')
                if result.get('speech_diagnostic'):
                    print('Fluid diagnostic ready. Use hamr transcribe CLIP.wav to compare local recognizers.')
                elif result.get('speech_diagnostic_advice'):
                    print(result['speech_diagnostic_advice']['reason'])
                    print('To install the Whisper checker, run:')
                    print(shell_command(setup_argv(s.root,'whisper')))
                elif a.checks_only:
                    print('Repeat the command that needed speech checking.')
                elif result.get('profile'):
                    print('To make a book, replace the example filename with your document:')
                    print(command(s.root,'open','My book.epub','--voice','cast:nigel-thornberry'))
        elif a.command=='source':
            from .intake import extract_location
            emit(extract_location(a.book,a.location,a.output),jm)
        elif a.command=='series':
            from .volume_cli import execute
            emit(execute(s,a),True)
        elif a.command=='plan':
            from .cast_analysis import mode, prepare
            from .intake import inspect_source
            selected = policy(a)
            cast_mode = mode(s,selected,a.cast_analysis)
            doc=inspect_source(a.source,s.root/'extractions',entry=a.entry,format=a.source_format,offline=a.offline,
                               encoding=a.encoding)
            if cast_mode:
                with s.lock('pipeline'):
                    selected = prepare(s,doc,selected,cast_mode)
            result = plan(doc,selected,a.aliases,context_reviewer=a.context_review_endpoint)
            emit(result,True)
        elif a.command in ('queue','open'):
            from .book_flow import check_source, finish_book, play_output, preflight
            from .cast_analysis import mode
            from .intake import inspect_source
            cast_mode = mode(s,policy(a),a.cast_analysis)
            source_options = {'entry':a.entry,'format':a.source_format,'offline':a.offline,'encoding':a.encoding}
            check_source(a.source,**source_options)
            preview_sha = None
            voice=a.voice or preference(s).get('voice')
            if a.command=='open': preflight(s,voice,a.output,a.play)
            if a.command=='open' and not a.yes:
                if jm or not sys.stdin.isatty(): raise Error('confirmation_required','Headless open requires --yes with explicit/saved settings.','Use plan to inspect, then open --yes or queue.')
                doc = inspect_source(a.source,s.root/'extractions',**source_options)
                preview_sha = doc.source_sha256
                if doc.format=='scan':
                    pages = doc.inventory
                    order = ', '.join(f'{row["page"]}: {row["member"]}' for row in pages[:8])
                    print(f'{len(pages)} source pages · {order}'+(' …' if len(pages)>8 else ''),file=sys.stderr)
                from .cast_displays import review_examples
                display_choice = None
                while True:
                    p=plan(doc,policy(a),a.aliases); counts={role:sum(b.role==role for b in doc.blocks) for role in ['table','code','note','figure']}
                    print(f'{doc.title} · {len(p["chapters"])} chapters · about {p["estimated_minutes"]} minutes\nRecommended: {p["policy"]["mode"]}. Narrator: {voice or "not selected"}.',file=sys.stderr)
                    if preview:=p.get('casting_preview'):
                        count = preview['count']
                        if count:
                            step = 'Original voices will be prepared.' if cast_mode=='enhanced' else 'Choose voices before recording.'
                            print(f'Full Cast preview · {count} pending speaking role(s). {step}',file=sys.stderr)
                    if counts['table']:
                        example=next(b.source for b in doc.blocks if b.role=='table'); print(f'{counts["table"]} tables: {p["policy"]["tables"]}. Example: {example[:220]}',file=sys.stderr)
                        alternative=plan(doc,{**policy(a),'tables':'companion'},a.aliases)
                        print(f'Keep exact tables in companion: estimated speech delta {alternative["estimated_minutes"]-p["estimated_minutes"]:+.1f} minutes. Enter t to change.',file=sys.stderr)
                    if counts['code']: print(f'{counts["code"]} literal blocks: {p["policy"]["code"]}. Exact commands remain in the timed companion. Enter c to change.',file=sys.stderr)
                    if delivery:=p.get('performance'):
                        print(f'Delivery cues identified: {delivery["candidates"]} ({delivery["mode"]}).',file=sys.stderr)
                    if cast_mode:
                        print('After confirmation, the installed local model will review uncertain dialogue before synthesis.',file=sys.stderr)
                    print(f'{len(p["issues"])} locations need review.',file=sys.stderr)
                    if display_choice is None:
                        display_choice = not a.skip_display_review and review_examples(p,map(vars,doc.blocks))
                        if display_choice:
                            print('Recurring game notices may suit a separate voice. Enter d to queue and get a preview command.',file=sys.stderr)
                    try: answer=input('Start recommended? [y/N, t tables, c literals] ').strip().lower()
                    except EOFError: return 0
                    if answer=='t' and counts['table']: a.tables='companion' if p['policy']['tables']=='speak' else 'speak'; continue
                    if answer=='c' and counts['code']: a.code='companion' if p['policy']['code']=='speak' else 'speak'; continue
                    if answer=='d' and display_choice:
                        a.command='queue'
                        break
                    if answer not in ('y','yes'): return 0
                    break
            result=create(s,a.source,voice,policy(a),a.output,a.aliases,label=a.label,parallel=a.parallel,
                          context_reviewer=a.context_review_endpoint,mastering_mode=a.mastering,
                          source_options=source_options,announce=not jm,preview_sha=preview_sha,
                          cast_analysis=cast_mode,offer_displays=a.command=='queue' and not a.skip_display_review)
            if a.command=='open' and result['status']=='queued': result=finish_book(s,result['job'],announce=not jm)
            if not jm: emit(result)
            if a.command=='open' and a.play and result['status']=='ready': play_output(result,quiet=jm)
            if jm: emit(result,True)
            if result['status']=='needs_review': return 3
        elif a.command in ('render','resume'):
            if not a.no_synthesis and a.max_new_takes is None:
                from .book_flow import finish_book
                result=finish_book(s,a.job,output=a.output,announce=not jm)
            else:
                from . import cast_reference, jobs
                current=s.get(a.job)
                if result := jobs.prepare_for_speech(s,current,refresh_actors=not a.no_synthesis):
                    emit(result,jm)
                    return 3 if result['status']=='needs_review' else 0
                current=s.get(a.job)
                if not a.no_synthesis and not current['plan']['issues']:
                    cast_reference.prepare_request(s,current)
                with s.lock('pipeline'):
                    result=render(s,a.job,a.output,allow_synthesis=not a.no_synthesis,max_new_takes=a.max_new_takes)
            emit(result,jm)
            if result['status']=='needs_review': return 3
        elif a.command=='run':
            from .checks_setup import observer
            from .pipeline import run as run_pipeline
            python,model,second=observer(s,a.asr_python,a.asr_model,a.second_model)
            result=run_pipeline(s,a.job,python,model,second,a.batch_takes,a.max_retakes,a.prepare_clear,a.max_new_takes,resident=a.resident,batch_rest_seconds=a.batch_rest_seconds,overlap_batch_rest=a.overlap_batch_rest,report_progress=not jm);emit(result,jm)
            if result['status']=='needs_review':return 3
        elif a.command=='status':
            result=summary(s,s.get(a.job)) if a.job else {'schema_version':1,'jobs':[summary(s,j) for j in s.jobs()]}; emit(result,jm)
        elif a.command=='cast' and a.cast_command in ('tickets','report','claim','verify-ticket'):
            from . import cast_ticket_claims, cast_tickets

            if a.cast_command=='tickets':
                emit(cast_tickets.scan(s,a.scan) if a.scan else
                     cast_tickets.inspect(s,a.job,claim_store=a.claim_store),True)
            elif a.cast_command=='claim':
                if a.verify or a.source_only:
                    result = cast_ticket_claims.verify_and_claim(
                        s,a.claim_store,a.tickets,a.owner,reopen=a.reopen,source_only=a.source_only)
                else:
                    result = cast_ticket_claims.claim(s,a.claim_store,a.tickets,a.owner,reopen=a.reopen)
                emit(result,True)
            elif a.cast_command=='verify-ticket':
                from .cast_ticket_check import verify

                if (a.claim_store is None)!=(a.owner is None):
                    raise Error('cast_claim','Pass both --claim-store and --owner to record a shared recheck.')
                result = (cast_ticket_claims.verify_and_record(s,a.claim_store,a.tickets,a.owner,source_only=a.source_only)
                          if a.claim_store is not None else verify(s,a.tickets,source_only=a.source_only))
                emit(result,True)
            else:
                emit(cast_tickets.report(s,a.job,a.expect_revision,a.occurrence,a.expected,a.reason,
                                         local_role=a.local_role),True)
        elif a.command=='cast':
            j=s.get(a.job)
            if 'full_cast' not in j['plan']:
                raise Error('cast_required','This book uses a single narrator.',
                            'Use --full-cast for a new book or repair --cast-file FILE for this job.')
            if a.cast_command=='review':
                from . import cast_review
                if a.apply and not a.edit:
                    raise Error('cast_operation','Use --edit FILE with --apply.')
                if a.serve:
                    from .cast_review_server import serve
                    serve(s,j['id'])
                elif a.edit:
                    value=loadjson(a.edit)
                    if not isinstance(value,dict):
                        raise Error('cast_operation','Supply a JSON object with revision and operation.')
                    args=s,j['id'],value.get('revision'),value.get('operation')
                    result=(cast_review.apply(*args,value.get('preview_sha256')) if a.apply
                            else cast_review.preview(*args))
                    emit(result,True)
                else:
                    emit(cast_review.snapshot(s,j),True)
            elif a.cast_command=='displays':
                from .cast_displays import inspect as displays

                if a.from_review:
                    from .cast_displays import reviewed

                    if not a.voice or a.style or a.local or a.list_styles:
                        raise Error('cast_display_review','Use --from-review with --voice alone or with reply selections.')
                    result = reviewed(s,j,loadjson(a.from_review),a.voice,a.reply_voice,a.reply_role)
                else:
                    if a.reply_voice or a.reply_role:
                        raise Error('cast_reply_voice','Save cast displays JOB --local and select by choice ID with --from-review.')
                    result = displays(j,styles=a.style,voice=a.voice,local=s if a.local else None,list_styles=a.list_styles)
                emit(result,True)
            elif a.cast_command=='dossier':
                from .cast_dossier import inspect as dossier
                result = dossier(j,a.role,lambda uid:command(s.root,'preview',j['id'],'--utterance',uid,'--play'))
                if jm:
                    emit(result,True)
                else:
                    print(f'{result["title"]} · Cast dossiers · revision {result["revision"]}')
                    if result['scope']=='saved_selection':
                        print('This older plan supplies dialogue evidence for its saved chapter selection.')
                    for role in result['roles']:
                        words = role.get('spoken_words',0)
                        print(f'{role["label"]} · {words:,} planned words · {role["id"]}')
                        if a.role is None:
                            continue
                        actor = role.get('actor_binding',{})
                        if actor.get('status')=='verified':
                            print(f'  Voice  {actor["name"]} · designed for this book')
                        elif actor.get('status')=='series_locked':
                            print(f'  Voice  {actor["name"]} · from saved job {actor["continuity"]["job"]}')
                        elif voice:=role.get('voice'):
                            print(f'  Voice  {voice}')
                            if actor.get('status')=='palette_fallback':
                                print(f'  {actor["reason"]}')
                        if brief:=role.get('brief'):
                            print(f'  Saved brief\n  {brief}')
                        if suggested:=role['suggested_brief']:
                            print(f'  Suggested brief\n  {suggested}')
                        if proposal:=role.get('actor_proposal'):
                            if direction:=proposal.get('reference_direction'):
                                print(f'  Proposed actor direction\n  {direction}')
                            else:
                                print(f'  Actor direction · {proposal["status"].replace("_"," ")}')
                        if analysis:=role.get('actor_analysis'):
                            reason = ('the local model ran out of context'
                                      if analysis['status']=='context_limit'
                                      else 'the local model returned an invalid voice design')
                            print(f'  Local voice analysis · {reason}.')
                        if request:=role.get('reference_request'):
                            if request['status']=='recorded':
                                print(f'  Recorded Breeze instruction\n  {request["instruction"]}')
                                print(f'  {request["device"]} · Seed {request["seed"]} · Guidance {request["guidance"]}')
                            elif request['status']=='not_recorded':
                                print('  This older reference predates saved Breeze requests.')
                            else:
                                print('  The saved Breeze request could not be verified for this reference.')
                        if register:=role.get('reference_register_check'):
                            if register['status']=='retry_selected':
                                print(f'  Register check · Selected a checked retake at {register["retry_hz"]:g} Hz '
                                      f'(original {register["baseline_hz"]:g} Hz).')
                            else:
                                print('  Register check · No checked retake met the selection criteria.')
                        if biography:=role.get('biography'):
                            if biography['sections']:
                                print('  Character biography')
                                for section in biography['sections']:
                                    print(f'  {section["text"]}')
                            remaining = set(biography['unsummarized_claims'])
                            for claim in biography['claims']:
                                if claim['id'] in remaining:
                                    print(f'  Source finding  {claim["statement"]}')
                            if count:=len(biography['unresolved']):
                                print(f'  {count} unresolved dossier observations · Use --json for their evidence.')
                        for description in role.get('voice_descriptions',[]):
                            print(f'  Source description  {description["source"]["text"]}')
                        for relation in role.get('nearby_roles',[])[:4]:
                            print(f'  Nearby dialogue with {relation["label"]} · {relation["nearby_dialogue_count"]}')
                        for example in role.get('examples',[]):
                            print(f'  {example["chapter"]} · {example["spoken"]}')
                            if example.get('preview'):
                                if spoken := example.get('preview_spoken'):
                                    print(f'  Preview · {spoken}')
                                print(f'  {example["preview"]}')
                    if a.role is None:
                        print('Show a character’s voice brief and representative lines with --role NAME.')
            elif a.cast_command=='export':
                from .full_cast import export_assignments
                recipe=export_assignments(j)
                if a.output is None:
                    emit(recipe,True)
                else:
                    target=a.output.absolute()
                    if target.exists() or target.is_symlink():
                        raise Error('cast_export_exists',f'A cast file already exists at {target}.',
                                    'Choose a new output filename to preserve existing edits.')
                    writejson(target,recipe)
                    emit({'schema_version':1,'job':j['id'],'revision':j['revision'],'file':str(target),
                          'roles':len(recipe['roles']),
                          'message':'Edit the voice, label or brief for a role, then apply the saved cast.',
                          'action':command(s.root,'repair',j['id'],'--cast-file',str(target),
                                           '--expect-revision',str(j['revision']))},True)
            else:
                emit({'schema_version':1,'job':j['id'],'revision':j['revision'],'cast':j['plan']['full_cast'],
                      'voices':{role:{'name':voice['name'],'reference_sha256':voice['reference_sha256']}
                                for role,voice in j.get('cast_voices',{}).items() if voice is not None}},True)
        elif a.command=='show':
            from .core import check_revision
            j=s.get(a.job)
            check_revision(j,a.expect_revision)
            if a.passage is not None:
                from .speech_review import inspect_passage
                emit(inspect_passage(s,j,a.passage),True)
            else:
                emit({'schema_version':1,'job':j['id'],'plan':j['plan']} if a.content else summary(s,j),True)
        elif a.command=='repair':
            if a.block and not a.text_file: raise Error('repair_text','--block requires --text-file containing a verified reading.')
            other_repairs = any((a.pronounce,a.block,a.voice,a.retake,a.repackage,a.reimport,a.upgrade_rules,
                                 a.document_policy,a.metadata,a.chapters,a.context,a.context_review,
                                 a.context_review_endpoint,a.performance,a.mastering,a.cast_file,a.references))
            if a.adopt_audition is not None or a.take is not None:
                from .passage_audition import adopt

                if not a.adopt_audition or not a.take or other_repairs or a.text_file:
                    raise Error('audition_options','Pass --adopt-audition MANIFEST and --take NAME in a standalone repair.')
                emit(adopt(s,a.job,a.adopt_audition,a.take,expect_revision=a.expect_revision),jm)
            else:
                if not other_repairs: raise Error('repair_required','Specify a scoped repair, --cast-file, --document-policy, --context, --metadata, --chapters, --performance or --mastering.')
                from .context_config import read as read_context

                result=repair(s,a.job,a.pronounce,a.block,a.text_file.read_text() if a.text_file else None,a.voice,a.retake,a.reimport,a.upgrade_rules,loadjson(a.document_policy) if a.document_policy else None,loadjson(a.metadata) if a.metadata else None,chapters=a.chapters,expect_revision=a.expect_revision,
                            context=read_context(a.context) if a.context else None,context_review=read_context(a.context_review) if a.context_review else None,
                            context_reviewer=a.context_review_endpoint,performance_mode=a.performance,mastering_mode=a.mastering,
                            cast_policy=loadjson(a.cast_file) if a.cast_file else None,references=a.references)
                emit(result,jm)
                if not jm and result.get('status')=='queued':
                    print(f'Resume the repaired job\n{result["resume"]}')
        elif a.command in ('pause','cancel'):
            with s.lock():
                j=s.get(a.job); j['status']='paused' if a.command=='pause' else 'cancelled'
                if a.command=='pause':j['error']={'code':'user_paused','message':'Paused by request.',
                    'action':command(s.root,'resume',a.job)}
                s.save(j); emit(summary(s,j),jm)
        elif a.command=='cleanup': emit(cleanup(s,a.purge_job,a.apply),jm)
        elif a.command=='voice':
            if a.voice_command=='list': emit({'schema_version':1,'voices':[{'name':loadjson(p)['name'],'origin':loadjson(p)['origin'],'language':loadjson(p)['language']} for p in (s.root/'voices').glob('*/voice.json')]},True)
            elif a.voice_command in ('cast','sample','select'): cast_command(s,a)
            else:
                transcript=a.transcript_file.read_text()
                with s.lock():
                    if a.voice_command=='design':
                        with Engine(s) as e: data,receipt=e.speech(transcript,instruction=a.description)
                        temp=s.root/'runtime'/'design-preview.wav'
                        with wave.open(str(temp),'wb') as w: w.setnchannels(1); w.setsampwidth(2); w.setframerate(RATE); w.writeframes(data)
                        reference=temp
                    else: reference=a.reference
                    options={'wash':a.wash,'channel':a.channel} if a.voice_command=='clone' else {}
                    v=save_voice(s,a.name,reference,transcript,a.description,a.voice_command,**options)
                    if not a.no_default: writejson(s.root/'preferences.json',{**preference(s),'voice':a.name})
                    if a.voice_command=='design': temp.unlink(missing_ok=True)
                    emit({'schema_version':1,'voice':v['name'],'origin':v['origin'],'seconds':v['seconds'],
                          'reference':v['reference'],'preparation':v['preparation'],
                          'preparation_receipt':v['preparation_receipt'],
                          'next':'The reference is saved for reuse in new books.'},True)
        elif a.command=='worker':
            if a.detach:
                args=[sys.executable,'-m','hamr','--home',str(s.root),'worker']+(['--once'] if a.once else [])
                from .platform_support import detached_flags
                with runtime_scratch.detached_environment(s.root) as (env,workspace), (s.root/'runtime'/'worker.log').open('ab') as log:
                    child=subprocess.Popen(args,stdin=subprocess.DEVNULL,stdout=log,stderr=log,**detached_flags(),env=env)
                    runtime_scratch.handoff(workspace,child.pid)
                emit({'schema_version':1,'pid':child.pid,'log':str(s.root/'runtime'/'worker.log'),'restart':f'hamr --home {s.root} worker --detach'},True)
            else:
                with s.lock('queue-worker'):
                    from .book_flow import finish_book, record_worker_failure
                    while True:
                        queued=[j for j in s.jobs() if j['status']=='queued']
                        results=[]
                        for j in queued:
                            try:
                                result=finish_book(s,j['id'],announce=not jm)
                                results.append({'job':j['id'],'status':result['status']})
                            except Error as e:
                                failure={'code':e.code,'message':e.message,'action':e.action}
                                status=record_worker_failure(s,j,failure)
                                results.append({'job':j['id'],'status':status,'error':failure})
                                if not jm or not a.once:
                                    print(f"{j['id']}: {e.message}",file=sys.stderr)
                                    if e.action: print(e.action,file=sys.stderr)
                        if a.once:
                            if jm: emit({'schema_version':1,'processed':results},True)
                            elif results: print(f'Queue pass processed {len(results)} job(s). Run hamr jobs for status.')
                            if any('error' in result or result['status']=='failed' for result in results): return 2
                            if any(result['status']=='needs_review' for result in results): return 3
                            break
                        time.sleep(2)
        elif a.command=='review':
            from . import qa, speech_review
            if a.flag_utterance or a.accept_utterance or a.accept_group:
                if not a.reason or a.kind and not a.flag_utterance:
                    raise Error('review_reason','Give a --reason for the decision. Use --kind with --flag.')
                options={'expect_revision':a.expect_revision}
                if a.accept_group and a.expect_pcm:
                    raise Error('review_pcm','A group is bound to all its recording checksums; use its current group ID and --expect-revision.')
                if a.expect_pcm:
                    import re
                    if not re.fullmatch('[a-f0-9]{64}',a.expect_pcm):
                        raise Error('review_pcm','Use the 64-character PCM checksum from the review or excerpt.')
                    options['expected_take']=(None,a.expect_pcm)
                if a.accept_group:
                    result=qa.accept_group(s,a.job,a.accept_group,a.reason,**options)
                elif a.flag_utterance:
                    result=qa.flag(s,a.job,a.flag_utterance,a.reason,kind=a.kind or 'recording',**options)
                else:
                    result=qa.accept(s,a.job,a.accept_utterance,a.reason,**options)
                emit(result,True)
            elif a.reason is not None or a.kind or a.expect_revision is not None or a.expect_pcm is not None:
                raise Error('review_action','Use decision options with --accept, --accept-group or --flag.')
            elif a.play_utterance:
                result=speech_review.play(s,s.get(a.job),a.play_utterance)
                if jm:
                    emit(result,True)
                else:
                    print(f'Played {a.play_utterance} · PCM SHA-256 {result["pcm_sha256"]}')
            elif a.instructions is not None:
                job=s.get(a.job)
                data=speech_review.snapshot(s,job)
                uid=a.instructions or (data['groups'][0]['passages'][0]['utterance'] if data['groups'] else None)
                if uid and not any(u['id']==uid for u in job['plan']['utterances']):
                    raise Error('unknown_utterance','That passage is outside the current reading plan.')
                instructions={'job':job['id'],'utterance':uid,'verifier_report':data['report'],
                              **(speech_review.playback_commands(s,job,uid) if uid else {}),
                              'report':data['commands']['report'],'review':data['commands']['review']}
                if jm:
                    emit({'schema_version':1,**instructions},True)
                else:
                    for label,name in (('Verifier report','verifier_report'),('Play the recording','play'),
                                       ('Export a WAV','export'),('Write the full report','report'),('Open local review','review')):
                        if instructions.get(name):
                            print(f'{label}\n{instructions[name]}')
            elif a.serve:
                if jm:
                    raise Error('review_serve_json','Open the browser review without --json, or use review JOB --json to inspect the data.')
                from .speech_review_server import serve
                serve(s,a.job)
            else:
                data=speech_review.snapshot(s,s.get(a.job))
                if a.report:
                    path=a.report.absolute()
                    if path.exists() or path.is_symlink():
                        raise Error('output_collision',f'The report destination already exists: {path}',
                                    'Choose a new report path.')
                    content=dumps(data) if path.suffix.lower()=='.json' else speech_review.markdown(data)
                    fd=os.open(path,os.O_WRONLY|os.O_CREAT|os.O_EXCL,0o600)
                    with os.fdopen(fd,'w',encoding='utf-8') as stream:
                        stream.write(content)
                    if jm:
                        emit({'schema_version':1,'job':a.job,'report':str(path),'flagged_passages':data['count']},True)
                    else:
                        print(f'Review report written to {path}')
                        speech_review.print_summary(data)
                elif jm:
                    emit(data,True)
                else:
                    speech_review.print_summary(data)
        elif a.command=='qa':
            from .qa import check
            from .checks_setup import observer
            if a.recheck:
                if a.asr_python or a.asr_model:
                    raise Error('qa_recheck_options','Recheck uses the previous verifier’s saved transcripts.',
                                'Run qa without --recheck to use a different verifier.')
                result=check(s,a.job,None,None,recheck=True,all_differences=a.all_differences)
            else:
                python,model,second=observer(s,a.asr_python,a.asr_model,use_second=a.require_review)
                result=check(s,a.job,python,model,a.all,a.require_review,second_model=second,all_differences=a.all_differences)
            if jm:
                emit(result,True)
            else:
                print(f'{result["clips_checked"]} passages checked. Verifier report: {result["report"]}')
                if a.require_review or a.recheck:
                    from .speech_review import print_summary,snapshot
                    print_summary(snapshot(s,s.get(a.job)))
                else:
                    print(f'{result["flagged_passages"]} verifier disagreements. Save a publication review with:\n'
                          + command(s.root,'qa',a.job,'--all','--require-review'))
            if result['status']=='needs_review': return 3
        elif a.command=='transcribe':
            from .asr_diagnostic import transcribe
            result=transcribe(s,a.input,utterance=a.utterance,python=a.asr_python,model=a.asr_model,second=a.second_model)
            if jm:
                emit(result,True)
            else:
                for reading in result['observations']:
                    print(f'{reading["role"].capitalize()} ({reading["model"]})\n{reading["raw"]["text"]}')
                if (extra:=result['challenger']) and extra['status']=='observed':
                    print(f'Fluid CPU diagnostic\n{extra["text"]}')
                elif extra and extra['status']=='unavailable':
                    print(extra['message'],file=sys.stderr)
                elif extra:
                    print('Fluid diagnostics cover excerpts up to 30 seconds.',file=sys.stderr)
                print(result['assessment'])
        elif a.command=='excerpt': emit(excerpt(s,a.job,a.start,a.count,a.output),True)
        elif a.command=='preview':
            from .cast_reference import prepare_request

            current=s.get(a.job)
            unit=next((row for row in current['plan']['utterances'] if row['id']==a.utterance),None)
            if current.get('voice') and unit and 'cast' in unit:
                prepare_request(s,current,only={unit['cast']['speaker']})
            with s.lock('pipeline'), s.lock():
                j=s.get(a.job); u=next((u for u in j['plan']['utterances'] if u['id']==a.utterance),None)
                if not u: raise Error('unknown_utterance','Unknown utterance ID.')
                if not j['voice']: raise Error('voice_required','Preview needs a saved narrator.')
                # Audition the same request that would be bound by render.
                bind_speech(s,j)
                if a.compare:
                    from .preview_compare import audition, read_controls
                    comparison = audition(s, j, u, read_controls(a.compare))
                else:
                    k=clip_key(u,j)
                    data,receipt,cached=preview_take(s,j,u,k)
                    dest,checksum,presentation=save_passage_preview(s,j,u,data,receipt)
                    emit({'schema_version':1,'preview':str(dest),'audio_sha256':checksum,'ready':False,
                          'cached_recording':cached,'clip_key':k,'plan_sha256':j['plan']['plan_sha256'],
                          'backend_sha256':key(j['backend']),
                          'source_binding':preview_binding(j,u,k),
                          'sources':[b['locator'] for b in j['document']['blocks'] if b['id'] in u['sources']],
                          'receipt':receipt,'mastering':presentation},True)
            if a.compare:
                if jm:
                    emit(comparison,True)
                else:
                    for take in comparison['takes']:
                        print(f'{take["name"]} · {take["seconds"]:.2f} s · {take["audio"]}')
                    if comparison['reused_takes']:
                        print(f'Reused {comparison["reused_takes"]} verified comparison take(s).')
                    print(comparison['manifest'])
                if a.play:
                    sys.stdout.flush()
                    subprocess.run(['mpv','--no-video','--really-quiet',*[take['audio'] for take in comparison['takes']]],check=True, env=runtime_scratch.environment())
            elif a.play:
                sys.stdout.flush()
                subprocess.run(['mpv','--no-video',str(dest)],check=True, env=runtime_scratch.environment())
        elif a.command=='play':
            j=s.get(a.job); result=summary(s,j)
            if result['status']!='ready': raise Error('not_ready','Only a verified ready output can be played.','Resume or repair the job first.')
            from .book_flow import play_output
            play_output(result,a.start,quiet=jm)
        sys.stdout.flush()
        return 0
    except BrokenPipeError:
        discard_closed_output()
        return 0
    except Error as e:
        if e.code=='context_rules_changed' and s is not None and getattr(a,'job',None):
            jid=s.get(a.job)['id']
            e=Error(e.code,e.message,'Use the matching build or upgrade the saved reading rules.\n'
                    +command(s.root,'repair',jid,'--upgrade-rules')+'\nThen resume the book\n'
                    +command(s.root,'resume',jid))
        return emit_error(e,jm or a.command=='agent')
    except KeyboardInterrupt:
        status, action = ('interrupted',f'Run the same {a.command} command again.') if a.command in ('transcribe','preview') else (
            'paused','Run hamr status, then resume JOB.')
        try:
            emit({'schema_version':1,'status':status,'action':action},True); sys.stdout.flush()
        except OSError: discard_closed_output()
        return 130
    except FileNotFoundError as e:
        return emit_error(Error('local_io',f'File not found: {e.filename or str(e)}','Check the named path and repeat the command.'),jm or a.command=='agent')
    except OSError as e:
        detail=e.strerror or str(e)
        if e.filename: detail=f'{detail}: {e.filename}'
        return emit_error(Error('local_io',detail,'Fix the filesystem problem and repeat the command.'),jm or a.command=='agent')
    except (ValueError,KeyError) as e:
        return emit_error(Error('local_io',f'Local operation failed ({type(e).__name__}).','Check app/output paths, permissions and free space. Run doctor and resume.'),jm or a.command=='agent')

if __name__=='__main__': sys.exit(main())
