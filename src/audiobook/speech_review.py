"""Local review of uncertain speech evidence and exact recordings."""
from . import scratch as runtime_scratch
from collections import defaultdict
from io import BytesIO
from pathlib import Path
import re
import subprocess
import tempfile
import wave

from .core import Error, RATE, digest, key, loadjson
from .cast_name_qa import mentioned_name_sites, name_roles
from .installation import command
from .jobs import clip_key, final_path, valid_clip, valid_take
from .qa_cache import saved_transcript
from .speech_compare import comparison_tokens, extra_final_words


REASONS = {
    'planned_reading': (0, 'Reported planned reading problem'),
    'recording': (1, 'Reported recording problem'),
    'cutoff': (2, 'Possible clipped ending'),
    'omission': (3, 'Possible missing phrase'),
    'meaning': (4, 'Possible change in value or meaning'),
    'extra_audio': (5, 'Possible extra speech'),
    'notation': (8, 'Same values with a notation disagreement'),
    'name': (7, 'Name pronunciation or transcription'),
    'words': (6, 'Other word disagreement'),
}


def category(flags, findings, edits, intended, row, ending=()):
    open_kinds = {finding.get('kind', 'recording') for finding in findings if finding['status'] == 'open'}
    if 'planned_reading' in open_kinds:
        return 'planned_reading'
    flags = ' '.join(flags).casefold()
    if 'recording' in open_kinds or 'listening finding:' in flags:
        return 'recording'
    if 'missing final clause' in flags or 'mid-sentence truncation' in flags:
        return 'cutoff'
    if edits:
        length = len(comparison_tokens(intended))
        first, end = edits[-1]['expected_token_range']
        earlier_edits = sum(max(len(edit['expected']), len(edit['observed'])) for edit in edits[:-1])
        if (end == length and end-first >= 3 and first >= 3 and len(edits[-1]['observed']) <= 1
                and (earlier_edits <= min(2, first//2)
                     or end-first>=max(8,length//2) and earlier_edits<=max(3,first))):
            return 'cutoff'
    if any(term in flags for term in ('internal source phrase','opening verb','opening words')):
        return 'omission'
    if any(term in flags for term in ('quantity', 'negation', 'count not recovered', 'operator', 'checklist status')):
        return 'meaning'
    if (len(edits) == 1 and edits[0]['operation'] == 'delete'
            and edits[0]['expected_token_range'] == [0, 1]
            and edits[0]['observed_token_range'] == [0, 0]
            and length >= 2 and not row.get('observation_warnings')):
        return 'omission'
    if ending or any(term in flags for term in ('extra speech', 'unplanned words', 'reference-only phrase')):
        return 'extra_audio'
    values = row.get('comparison_quantities_expected')
    both_values_match = values and values == row.get('comparison_quantities_observed')
    if (both_values_match and edits and
            all(set(edit['expected'] + edit['observed']) <= {'to', 'through', 'and', 'dash', 'hyphen'}
                for edit in edits)):
        return 'notation'
    if (name:=row.get('cast_name_dispute')) and not name['different_cast_name']:
        return 'name'
    return 'words'


def second_observer(directory, jid, plan, primary):
    path = directory / 'pipeline.json'
    try:
        if path.is_symlink():
            return None
        state = loadjson(path)
        secondary = state['second_observer_sha256']
        if (state['job']==jid and state['plan_sha256']==plan
                and state['observer_sha256']==key(primary)
                and secondary!=state['observer_sha256']
                and re.fullmatch(r'[0-9a-f]{64}',secondary)):
            return secondary
    except (OSError, ValueError, TypeError, KeyError):
        return None


def inspect_passage(store, job, uid):
    """The saved reading and only the source blocks needed to repair it."""
    unit = next((u for u in job['plan']['utterances'] if u['id']==uid), None)
    if unit is None:
        raise Error('unknown_utterance', 'That passage is outside the current reading plan.')
    jid, rev = job['id'], job['revision']
    wanted = set(unit['sources'])
    decisions = {d['block']: d for d in job['plan']['decisions'] if d['block'] in wanted}
    blocks = {b['id']: b['source'] for b in job['document']['blocks'] if b['id'] in wanted}
    sources = []
    for block in dict.fromkeys(unit['sources']):
        decision = decisions.get(block, {})
        sources.append({'id': block, 'text': blocks[block], 'reading': decision.get('spoken'),
                        'repair': command(store.root, 'repair', jid, '--block', block,
                                          '--text-file', 'verified-reading.txt', '--expect-revision', str(rev))})
    return {'schema_version': 1, 'job': jid, 'revision': rev, 'utterance': uid,
            'chapter': unit.get('chapter'), 'intended': unit['text'], 'source': sources}


def snapshot(store, job):
    from .qa import planned_reviews, reading_identity, unaccepted_word_edits
    planned,unattached=planned_reviews(store,job)
    jid, rev = job['id'], job['revision']
    directory = store.path(job)
    report_path = directory / f'qa-r{rev}.json'
    reports = {}
    verifier = None
    secondary = None
    try:
        if not report_path.is_symlink():
            report = loadjson(report_path)
            if (report['job'], report['revision'], report['plan_sha256']) == (jid, rev, job['plan']['plan_sha256']):
                reports = {row['utterance']: row for row in report['rows']}
                verifier = report.get('primary_profile')
                if isinstance(report.get('observer'),dict):
                    secondary = second_observer(directory,jid,report['plan_sha256'],report['observer'])
    except (OSError, ValueError, TypeError, KeyError):
        pass
    blocks = {block['id']: block for block in job['document']['blocks']}
    cast_names = name_roles(job)
    passages = {u['id']: u for u in job['plan']['utterances']}
    by_take = defaultdict(list)
    history = []
    current_takes = {}
    moved = None

    def locate(row, uid, clip):
        # Passage numbers can be reused by an unrelated occurrence after a replan.
        nonlocal moved
        if row.get('source_sha256') != job['document']['source_sha256']:
            return None, False
        if row.get('plan_sha256') == job['plan']['plan_sha256'] or row.get('revision') == rev:
            return passages.get(uid), True
        if moved is None:
            moved = defaultdict(list)
            if job.get('voice') and job.get('backend'):
                for unit in passages.values():
                    moved[clip_key(unit,job)].append(unit)
        matches = moved.get(clip, ())
        if row.get('reading_sha256'):
            matches = [u for u in matches if reading_identity(job,u) == row['reading_sha256']
                       and ('speaker' not in row or u.get('cast',{}).get('speaker') == row['speaker'])]
        # Older records may identify the recording without identifying its script.
        if len(matches) != 1:
            return None, False
        return matches[0], bool(row.get('reading_sha256'))

    for field, decision in (('audio_acceptances', 'Accepted'), ('word_edit_acceptances', 'Word accepted'),
                            ('revoked_audio_acceptances', 'Acceptance withdrawn'),
                            ('listening_findings', 'Reported')):
        for row in job.get(field, []):
            uid, clip, pcm = (row.get(field) for field in ('utterance', 'clip_key', 'pcm_sha256'))
            if not pcm:
                continue
            u, bound = locate(row, uid, clip)
            current = u is not None and clip_key(u, job) == clip
            if current:
                if u['id'] not in current_takes:
                    current_takes[u['id']] = (valid_take(store,job,u,clip) or {}).get('sha256')
                current = current_takes[u['id']] == pcm
            history.append({'utterance': uid, 'decision': decision, 'reason': row['reason'],
                            'current_utterance': u['id'] if current else None,
                            'can_report_planned_reading': current and bound,
                            'kind': row.get('kind'), 'status': row.get('status'),
                            'at': row.get('at', row.get('created', 0)), 'current_key': current,
                            'clip_key': clip, 'pcm_sha256': pcm})
            if field == 'listening_findings' and not row.get('reading_sha256') and row['status']=='open':
                by_take[clip, pcm].append(row)

    groups = defaultdict(list)
    repeated = defaultdict(list)
    name_patterns = {}
    for pending in job.get('audio_review', []):
        uid = pending['utterance']
        if uid not in passages or not pending.get('pcm_sha256'):
            continue
        u = passages[uid]
        clip, pcm = pending['clip_key'], pending['pcm_sha256']
        row = reports.get(uid, {})
        if row.get('pcm_sha256') != pcm:
            row = {}
        intended = u['text']
        findings = by_take[clip, pcm] + planned.get(uid,[])
        reading = pending.get('reading_sha256')
        edits = unaccepted_word_edits(job,u,pcm,
                                     row.get('residual_word_edits') or pending.get('residual_word_edits', []))
        compared = row.get('comparison_text')
        ending = extra_final_words(comparison_tokens(intended), comparison_tokens(compared)) if compared else ()
        reason = pending.get('kind') or category(pending['flags'], findings, edits, intended, row, ending)
        listen_for = []
        for edit in edits:
            if edit['expected']:
                listen_for.append(' '.join(word.removeprefix('#') for word in edit['expected']))
        if not listen_for:
            listen_for = list(dict.fromkeys(finding['reason'] for finding in findings if finding['status']=='open'))
        source = [blocks[source_id] for source_id in u['sources'] if source_id in blocks]
        chapter = u.get('chapter') or next((b['chapter'] for b in source if b.get('chapter')), None) or 'Unassigned'
        export = command(store.root, 'excerpt', jid, '--start', uid, '--count', '1',
                         '--output', f'hamr-review-{jid}-{uid}-r{rev}')
        repair = (command(store.root, 'show', jid, '--passage', uid, '--expect-revision', str(rev))
                  if reason == 'planned_reading'
                  else command(store.root, 'repair', jid, '--retake', uid, '--expect-revision', str(rev)))
        name = row.get('cast_name_dispute', {})
        mentioned = []
        if reason == 'words' and not name and row:
            mentioned = mentioned_name_sites(u, row, blocks, cast_names)
            if mentioned:
                reason = 'name'
        pattern = REASONS[reason][1]
        if reason == 'words' and len(edits) == 1:
            edit = edits[0]
            if 0 < len(edit['expected']) + len(edit['observed']) <= 4:
                pattern = (' '.join(edit['expected']) or 'No planned words') + ' → ' + (' '.join(edit['observed']) or 'Omitted')
        elif reason == 'extra_audio' and ending:
            pattern = 'Words after the planned ending'
            listen_for = [' '.join(ending)]
        elif reason == 'meaning':
            pattern = pending['flags'][0]
        if reason=='name':
            listen_for = mentioned or list(dict.fromkeys(site['printed'] for site in name.get('sites',[name])))
            printed = ', '.join(listen_for)
            pattern = name_patterns.setdefault(printed.casefold(),printed)
        comparison = name.get('second_observation') or {}
        second = (comparison or row.get('replacement_opening_confirmation')
                  or row.get('replacement_ending_confirmation')
                  or row.get('internal_gap_resolution')
                  or row.get('roman_rank_readback') or row.get('brief_negation_readback') or {}).get('text')
        if second is None:
            second = (row.get('challenger_observation') or {}).get('text')
        if second is None and row and secondary and clip_key(u,job)==clip:
            receipt = valid_take(store,job,u,clip)
            if receipt and receipt['sha256']==pcm:
                second = saved_transcript(store,clip,pcm,secondary)
        warnings = list(row.get('observation_warnings',[]))
        if 'internal_gap_resolution' in row:
            warnings.append('An independent speech check recovered the phrase previously flagged as missing.')
        if mentioned:
            warnings.append('The disagreement falls on possible names printed in the source. Listen to verify their pronunciation.')
        if comparison.get('matches_reading'):
            warnings.append('The independent checker recovered the planned words from this take.')
        if third:=name.get('third_observation'):
            warnings.append('Additional speech check: '+third['text'])
        groups[reason].append({
            'utterance': uid, 'clip_key': clip, 'pcm_sha256': pcm, 'chapter': chapter,
            'source': [{'id': b['id'], 'text': b['source']} for b in source],
            'intended': intended, 'transcript': row.get('text'), 'observer': verifier if row else None,
            'play': command(store.root, 'review', jid, '--play', uid),
            'pattern': pattern,
            'comparison_text': row.get('comparison_text'), 'listen_for': listen_for,
            'second_transcript': second,
            'flags': pending['flags'], 'warnings': warnings,
            'export': export, 'repair': repair,
        })
        if reason in ('words','name') and not any(finding['status']=='open' for finding in findings):
            for edit in edits:
                if (edit['operation']=='replace' and edit['expected'] and edit['observed']
                        and len(edit['expected'])+len(edit['observed'])<=4
                        and not any(token.startswith('#') or token in ('not','never','no')
                                    for token in edit['expected']+edit['observed'])):
                    repeated[tuple(edit['expected'])].append({
                        'utterance':uid,'clip_key':clip,'pcm_sha256':pcm,
                        'reading_sha256':reading,'edit':edit})

    ordered = [{'reason': reason, 'label': label, 'count': len(groups[reason]), 'passages': groups[reason]}
               for reason, (_, label) in sorted(REASONS.items(), key=lambda pair: pair[1][0]) if groups[reason]]
    word_groups=[]
    for expected,members in repeated.items():
        count = len({member['utterance'] for member in members})
        if count<2:
            continue
        identity={'job':jid,'revision':rev,'plan':job['plan']['plan_sha256'],
                  'expected':expected,'members':members}
        variants = sorted({tuple(member['edit']['observed']) for member in members})
        group={'id':key(identity),'reason':'words','expected':list(expected),'observed':list(variants[0]),
               'variants':[list(words) for words in variants],
               'label':' '.join(expected)+f' ×{count}','count':count,'members':members}
        group['accept']=command(store.root,'review',jid,'--accept-group',group['id'],
                                '--expect-revision',str(rev),'--reason','Describe the sampled recordings you checked')
        word_groups.append(group)
    return {
        'schema_version': 1, 'job': jid, 'revision': rev, 'title': job.get('metadata_overrides',{}).get('title') or job['document']['title'],
        'status': job['status'], 'count': sum(group['count'] for group in ordered), 'groups': ordered,
        'word_groups':word_groups,
        'unmapped_readings':[{'utterance':f['utterance'],'sources':f['sources'],'reason':f['reason']} for f in unattached],
        'history': sorted(history, key=lambda row: row['at'], reverse=True),
        'report': str(report_path) if reports else None, 'planned_output': str(final_path(job) / 'book.m4b'),
        'source_review_count': len(job['plan']['issues']),
        'commands': {
            'review': command(store.root, 'review', jid, '--serve'),
            'report': command(store.root, 'review', jid, '--report', f'hamr-review-{jid}-r{rev}.md'),
            'recheck': command(store.root, 'qa', jid, '--recheck'),
            'resume': command(store.root, 'resume', jid),
            'status': command(store.root, 'status', jid),
        },
    }


def print_summary(data):
    print(f'{data["job"]} · revision {data["revision"]} · {data["title"]}')
    print(f'{data["count"]} passages awaiting speech review.')
    if data.get('unmapped_readings'):
        print(f"{len(data['unmapped_readings'])} planned reading findings have incomplete source coverage. Publication is held.")
    if data['report']:
        print(f'Verifier report: {data["report"]}')
    for group in data['groups']:
        first = group['passages'][0]['utterance']
        print(f'  {group["count"]:>4}  {group["label"]} · first {first}')
    for group in data.get('word_groups',[]):
        print(f'  {group["label"]} · sample recordings, then accept the exact group:\n{group["accept"]}')
    commands = data['commands']
    if data['count']:
        first = data['groups'][0]['passages'][0]
        print(f'Publication is on hold. Planned file: {data["planned_output"]}')
        print(f'Play {first["utterance"]}:\n{first["play"]}')
        print(f'Export it as a WAV:\n{first["export"]}')
        print(f'Write the full review report:\n{commands["report"]}')
        print(f'Next, open the local listening review:\n{commands["review"]}')
    elif data.get('unmapped_readings'):
        print(f'Write the full review report:\n{commands["report"]}')
        print(f'Next, inspect the source locations:\n{commands["status"]}')
    else:
        next_command = commands['status'] if data['source_review_count'] or data['status']=='ready' else commands['resume']
        print(f'Next, check publication or continue the job:\n{next_command}')


def markdown(data):
    lines = [f'# Speech review · {data["title"]}', '',
             f'Job {data["job"]} · revision {data["revision"]} · {data["count"]} pending passages', '',
             'Verifier transcripts are uncertain. Listen to the recording before deciding.',
             'A decision applies to the recording identified by its PCM checksum.', '']
    for group in data.get('word_groups',[]):
        lines.extend([f'## {group["label"]}', '',
                      'Observed: '+ ' '.join(group['observed']),
                      'Listen to several recordings before accepting every member of this exact group.',
                      '', '```sh', group['accept'], '```', ''])
    if data['report']:
        lines.extend((f'Verifier report: {data["report"]}', ''))
    for group in data['groups']:
        lines.extend((f'## {group["label"]} ({group["count"]})', ''))
        for row in group['passages']:
            lines.extend((f'### {row["utterance"]} · {row["chapter"]}', '',
                          'PCM SHA-256: ' + row['pcm_sha256'], '',
                          'Source', '', *[f'> {block["id"]} · {block["text"]}' for block in row['source']], '',
                          'Intended reading', '', row['intended'], '',
                          'Verifier transcript', '', row['transcript'] if row['transcript'] is not None else 'Unavailable for this recording.', '',
                          *(['Additional verifier transcript', '', row['second_transcript'], ''] if row['second_transcript'] is not None else []),
                          *(f'- Listen for: {phrase}' for phrase in row['listen_for']),
                          *(f'- {flag}' for flag in row['flags'] + row['warnings']), '',
                          'Play or export the recording', '', f'    {row["play"]}', '', f'    {row["export"]}', '',
                          ('Correct the planned reading before generating a replacement' if group['reason']=='planned_reading'
                           else 'Retake if listening confirms a recording defect'), '', f'    {row["repair"]}', ''))
    if data.get('unmapped_readings'):
        lines.extend(('## Unmapped planned readings holding publication',''))
        lines.extend(f"- {r['utterance']} · {r['reason']}" for r in data['unmapped_readings'])
    if data['history']:
        lines.extend(('## Decision history', ''))
        for row in data['history']:
            lines.append(f'- {row["utterance"]} · {row["decision"]} · {row["reason"]} · {row["pcm_sha256"]}')
        lines.append('')
    lines.extend(('## Commands', '', *(f'    {cmd}' for cmd in data['commands'].values()), ''))
    return '\n'.join(lines)


def read_audio(store, clip, pcm):
    receipt = valid_clip(store, clip)
    if not receipt or receipt['sha256'] != pcm:
        raise Error('review_changed', 'The exact recording is unavailable. Reload the review for the current take.')
    audio = (store.root / 'clips' / clip / 'audio.pcm').read_bytes()
    if digest(audio) != pcm:
        raise Error('review_changed', 'The recording changed during playback. Reload the review.')
    target = BytesIO()
    with wave.open(target, 'wb') as writer:
        writer.setparams((1, 2, RATE, 0, 'NONE', 'not compressed'))
        writer.writeframes(audio)
    return target.getvalue()


def play(store, job, uid):
    unit = next((u for u in job['plan']['utterances'] if u['id']==uid), None)
    if unit is None:
        raise Error('unknown_utterance', 'That passage is outside the current reading plan.')
    clip = clip_key(unit, job)
    row = next((r for r in job.get('audio_review', []) if r['utterance']==uid), None)
    receipt = valid_take(store, job, unit, clip)
    if not receipt:
        raise Error('review_missing_clip', 'This passage has no verified recording.')
    pcm = (row or {}).get('pcm_sha256', receipt['sha256'])
    audio = read_audio(store, clip, pcm)
    with tempfile.TemporaryDirectory(prefix='hamr-review-', dir=runtime_scratch.directory()) as scratch:
        path = Path(scratch) / 'audio.wav'
        path.write_bytes(audio)
        try:
            subprocess.run(['mpv', '--no-video', '--really-quiet', str(path)], check=True, env=runtime_scratch.environment())
        except (OSError, subprocess.SubprocessError) as exc:
            export = command(store.root, 'excerpt', job['id'], '--start', uid, '--count', '1',
                             '--output', f'hamr-review-{job["id"]}-{uid}-r{job["revision"]}')
            raise Error('playback_failed', 'mpv could not play the recording.',
                        'Check mpv or export a WAV to play in your audio player.\n'+export) from exc
    return {'schema_version': 1, 'job': job['id'], 'revision': job['revision'], 'utterance': uid, 'pcm_sha256': pcm}
