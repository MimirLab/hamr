"""Measure and verify direction within a single continuous speech take."""
from . import scratch as runtime_scratch
from dataclasses import asdict, dataclass
from functools import lru_cache
import json
from math import isfinite
from pathlib import Path
import re
import subprocess

from . import asr_fluid, performance
from .abbreviations import NAMED_SPOKEN_TITLE, SPOKEN_TITLE_VARIANTS
from .boundaries import sentence_spans
from .core import Error, RATE, atomic, digest, fault, filehash, key, loadjson, writejson
from .pronunciation import MASKED_LETTER, MASKED_LETTER_READINGS, SOURCE_WORD, WORD, name_observation_spellings, words
from .spoken_forms import ONES, TENS


VERSION = 1
OPENING_VERSION = 3
INSTRUCTION = ('Give only the middle quotation a quiet, breathy whisper. '
               'Use the usual narrator voice before and after the quotation.')
OPENING_INSTRUCTION = ('Start with a quiet, breathy whisper for the opening quotation. '
                       'Return to the usual fully voiced narrator after the quoted words.')
CONTINUING_INSTRUCTION = ('Give both quotations a quiet, breathy whisper. '
                          'Use the usual narrator voice in the narration and the reporting words between them.')
NARRATION_INSTRUCTION = 'Read in the original speaker’s natural, fully voiced audiobook narration.'
FRAME = performance.FRAME_GUIDANCE_CAPABILITY['frame_samples']
ANCHOR = {'start_frame': 0, 'end_frame': 1, 'scale': 0, 'base_scale': 0}
WORKER = Path(__file__).with_name('timing_worker.py')
MODEL_FILES = ('model.bin', 'config.json', 'tokenizer.json', 'vocabulary.txt')
OBSERVER_WORD_BREAKS = {'alright': ('all','right'), 'maybe': ('may','be')}
OBSERVER_PHRASES = '|'.join(r'[ \t]+'.join(parts) for parts in OBSERVER_WORD_BREAKS.values())
OBSERVER_ALTERNATIVES = {
    form: f'(?:{re.escape(joined)}|{re.escape(" ".join(parts))})'
    for joined,parts in OBSERVER_WORD_BREAKS.items() for form in (joined,' '.join(parts))
}
# One spoken count can be written as one numeral by an observer. Keep its
# raw token position so the caller still checks the actual time boundaries.
OBSERVER_COUNTS = {
    spelling:f'(?:{spoken}|{value})'
    for value,spoken in (*enumerate(ONES),*((i*10,word) for i,word in enumerate(TENS) if word))
    for spelling in (spoken,str(value))
}
ATTACHED_NUMBER_MARKS = frozenset('.,-+/:−–—‐‑$£€¥')
OBSERVER_TERMS = re.compile(
    rf"(?<![a-z\d'‐‑-])(?:{OBSERVER_PHRASES})(?![a-z\d'‐‑-])|"
    r"[a-z]+(?:'[a-z]+)?(?:[-‐‑][a-z]+(?:'[a-z]+)?)*|\d+")
QUIET_QUOTE_POWER = 0.5
NARRATOR_RETURN_VERSION = 1
REPORTING_POWER_FLOOR = 0.25


def owned_whisper(text, context_version):
    """Return the complete quotation spans owned by one explicit whisper clause."""
    turn = owned_whisper_turn(text,context_version)
    return turn[0] if turn else None


@lru_cache(maxsize=8)
def whisper_grammar(context_version):
    if context_version<36:
        return 'whispered',None,{'whispered':'whisper'}
    meanings,_,postposed = performance.attribution_rules(loadjson(performance.RULES_FILE),context_version,{})
    cue = '|'.join(re.escape(phrase) for phrase,kind in meanings.items() if kind=='whisper')
    return cue,postposed,meanings


def owned_whisper_turn(text, context_version):
    """Return the unique owned quotations and their reporting clause."""
    quoted = performance.quotation_text(text, context_version)
    sentences = list(sentence_spans(quoted))
    actor = performance.attribution_actor(context_version)
    cue,postposed,meanings = whisper_grammar(context_version)
    found = []
    for quote in re.finditer(performance.QUOTATION, quoted):
        boundary = max((part['end'] for part in sentences if part['end'] <= quote.start()), default=0)
        start = len(quoted) - len(quoted[boundary:].lstrip())
        for part in sentences:
            if part['end'] < quote.end():
                continue
            turn = performance.dialogue_attribution(quoted[start:part['end']].rstrip(),cue,postposed,
                actor=actor,allow_colon=True,context_version=context_version)
            if (turn and meanings.get(performance.attribution_phrase(turn))=='whisper'
                    and not turn.groupdict().get('continuation')):
                offsets = tuple(start + offset for offset in turn.span('quote'))
                if offsets == quote.span():
                    end = turn.end('modifier') if turn.groupdict().get('modifier') else turn.end('verb')
                    reporting = (start+min(turn.start('actor'),turn.start('verb')),
                                 start+max(turn.end('actor'),end))
                    continuation = performance.attributed_turn_continuation(
                        quoted[quote.start():],cue,postposed,actor=actor,context_version=context_version)
                    if (continuation and context_version>=21
                            and meanings.get(performance.attribution_phrase(continuation[0]))=='whisper'):
                        following = tuple(quote.start()+offset for offset in continuation[1])
                        found.append(((offsets,following),reporting))
                    elif not continuation:
                        found.append(((offsets,),reporting))
                    break
    return found[0] if len(found) == 1 else None


def source_spellings(decisions, *, include_names=False):
    """Index observer spellings using the compiled wording and its expansion trace."""
    choices = []
    offset = 0
    readings = []
    for decision in decisions:
        audit = decision.get('abbreviations', {})
        compiled = words(decision['spoken'])
        if include_names:
            readings.append(decision['spoken'])
        edits = audit.get('readings', ())
        if edits:
            raw = (decision['source'] if audit['input_basis'] == 'block_source' else audit['input'])
            cursor = 0
            expanded = []
            found = []
            for edit in edits:
                start, stop = edit['input_start'], edit['input_end']
                if not cursor <= start < stop <= len(raw) or raw[start:stop] != edit['source']:
                    break
                printed = words(edit['source'])
                spoken = words(edit['spoken'])
                expanded.extend(words(raw[cursor:start]))
                if len(printed) == len(spoken) == 1 and printed != spoken:
                    found.append([offset+len(expanded), printed[0], spoken[0]])
                expanded.extend(spoken)
                cursor = stop
            else:
                expanded.extend(words(raw[cursor:]))
                if expanded == compiled:
                    choices.extend(found)
        offset += len(compiled)
    if include_names:
        choices.extend(name_observation_spellings(' '.join(readings)))
    return choices


def observation_spellings(rows, expected, spellings, *, allow_trailing=False):
    """Apply a printed form only at a known word position in the complete take."""
    if not spellings or len(rows)<len(expected) or (len(rows)>len(expected) and not allow_trailing):
        return rows
    updated = list(rows)
    for index, printed, spoken in spellings:
        if 0<=index<len(expected) and rows[index]['word'] == printed and expected[index] == spoken:
            updated[index] = {**rows[index], 'word':spoken}
    if len(rows)>len(expected) and [row['word'] for row in updated[:len(expected)]]!=expected:
        return rows
    return updated


def primary_word_groups(parts, labels):
    groups = [words(part) for part in parts]
    if labels == [word for group in groups for word in group]:
        return groups

    # Accept a source hyphen or a known spelling boundary inside each region.
    # Keep the observer's original word positions for the timing calculations.
    patterns = []
    for part in parts:
        initials = {len(part[:match.start('letter')].lower()):match['letter']
                    for match in MASKED_LETTER.finditer(part)}
        titles = {len(part[:match.start()].lower()):SPOKEN_TITLE_VARIANTS[match['title'].casefold()]
                  for match in NAMED_SPOKEN_TITLE.finditer(part) if match['name'][0].isupper()}
        part = part.lower().replace('’', "'")
        compounds = []
        for term in OBSERVER_TERMS.finditer(part):
            form = ' '.join(term[0].split())
            spelling = OBSERVER_ALTERNATIVES.get(form)
            preceding = part[term.start()-1:term.start()]
            following = part[term.end():term.end()+2]
            attached = form.isdigit() and (preceding in ATTACHED_NUMBER_MARKS
                or following[:1] in ATTACHED_NUMBER_MARKS and following[1:].isalnum()
                or following.startswith('%'))
            if form in OBSERVER_COUNTS and not attached:
                spelling = OBSERVER_COUNTS[form]
            if letter:=initials.get(term.start()):
                spelling = '(?:'+'|'.join((form,*MASKED_LETTER_READINGS[letter]))+')'
            if title:=titles.get(term.start()):
                spelling = f'(?:{form}|{title})'
            compounds.append(spelling or ' ?'.join(re.escape(word) for word in words(term[0])))
        patterns.append(' '.join(compounds))
    if not any(' ?' in pattern or '(?:' in pattern for pattern in patterns):
        return None
    joined = ' '.join(f'({pattern})' for pattern in patterns if pattern)
    match = re.fullmatch(joined,' '.join(labels))
    if match:
        found = iter(match.groups())
        return [next(found).split() if pattern else [] for pattern in patterns]
    return None


def scope(source, spoken, context_version):
    source = performance.normalize_space(source)
    quoted = owned_whisper(spoken, context_version)
    if not quoted:
        return None
    if source != spoken:
        if context_version < 22:
            return None
        source_owned = owned_whisper(source, context_version)
        if not source_owned:
            return None
        # The spoken compiler can expand words anywhere in the paragraph.
        # Establish ownership on each text and compare quote order before
        # using the offsets of the version actually sent to Breeze.
        if quotation_indexes(source, source_owned, context_version) != quotation_indexes(spoken, quoted, context_version):
            return None
    opening = not words(spoken[:quoted[0][0]])
    if opening and context_version < 25:
        return None
    if any(not words(spoken[a+1:b-1]) for a,b in quoted):
        return None
    if len(quoted)>1:
        first, second = quoted
        if len(words(spoken[first[1]:second[0]]))<2:
            return None
        return {'quotations':[list(span) for span in quoted],
                'version':OPENING_VERSION if opening else 2}
    (start, stop), = quoted
    if len(words(spoken[stop:]))<2:
        return None
    return {'quotation': [start,stop], 'version': OPENING_VERSION if opening else VERSION}


def quotation_indexes(text, owned, context_version):
    quoted = performance.quotation_text(text, context_version)
    ranges = [match.span() for match in re.finditer(performance.QUOTATION, quoted)]
    return len(ranges), tuple(index for index, span in enumerate(ranges) if span in owned)


def narrator_return_regions(text, quotations, context_version):
    """Find the owned reporting words and a nearby excerpt of narration."""
    turn = owned_whisper_turn(text,context_version)
    if not turn or turn[0]!=tuple(tuple(span) for span in quotations):
        return None
    first_quote = quotations[0]
    _,reporting = turn
    if reporting[0]<first_quote[1]:
        return None
    quoted = performance.quotation_text(text,context_version)
    other_quotes = [match.span() for match in re.finditer(performance.QUOTATION,quoted)]
    left = max((end for _,end in other_quotes if end<=first_quote[0]),default=0)
    right = min((begin for begin,_ in other_quotes if begin>=reporting[1]),default=len(text))
    for begin,end,from_end in ((reporting[1],right,False),(left,first_quote[0],True)):
        tokens = list(SOURCE_WORD.finditer(text,begin,end))
        if len(tokens)>=4:
            excerpt = tokens[-6:] if from_end else tokens[:6]
            return reporting,(excerpt[0].start(),excerpt[-1].end())
    return None


def local_phrase_bounds(text, span, transcript, samples):
    """Time a source phrase when a free transcript recognizes its local words."""
    left,right = span
    parts = text[:left],text[left:right],text[right:]
    labels = [row['word'] for row in transcript]
    if exact := primary_word_groups(parts,labels):
        index, length = len(exact[0]),len(exact[1])
    else:
        before,phrase,after = map(words,parts)
        expected = before+phrase+after
        length = len(phrase)
        anchors = ((before[-2:],after[:2]),(before[-2:],[]),([],after[:2]))
        matches = set()
        for lead,tail in anchors:
            if not lead and not tail:
                continue
            pattern = lead+phrase+tail
            if sum(expected[i:i+len(pattern)]==pattern for i in range(len(expected)))!=1:
                continue
            hits = [i+len(lead) for i in range(len(labels)) if labels[i:i+len(pattern)]==pattern]
            if len(hits)==1:
                matches.add(hits[0])
        if len(matches)!=1:
            return None
        index, = matches
    if not length:
        return None
    start,end = transcript[index]['start'],transcript[index+length-1]['end']
    if 0<=start<end<=samples/RATE:
        return round(start*RATE),round(end*RATE)
    return None


def narrator_return_power(text, regions, transcripts, data):
    """Measure the reporting phrase relative to nearby narrator speech."""
    import numpy as np

    if len(transcripts)!=2:
        return None
    samples = len(data)//2
    bounds = [[local_phrase_bounds(text,span,rows,samples) for span in regions] for rows in transcripts]
    for first,second in zip(*bounds,strict=True):
        if first is None or second is None:
            return None
        common = min(first[1],second[1])-max(first[0],second[0])
        if common<max(FRAME,min(first[1]-first[0],second[1]-second[0])/2):
            return None
    audio = np.frombuffer(data,dtype='<i2')
    ratios = []
    for reporting,reference in bounds:
        report_power,reference_power = (float(np.mean(audio[start:end].astype('float64')**2))
                                        for start,end in (reporting,reference))
        if min(report_power,reference_power)<=0:
            return None
        ratios.append(report_power/reference_power)
    return ratios


@dataclass(frozen=True)
class Edges:
    before: int
    start: int
    end: int
    after: int

    def valid_start(self, start_frame):
        return self.before <= start_frame*FRAME <= self.start+FRAME

    def proposal(self, prior=None):
        start = max((self.before+FRAME-1)//FRAME, self.start//FRAME)
        if prior is not None and self.valid_start(prior['start_frame']):
            start = prior['start_frame']
        stop = (self.end+FRAME-1)//FRAME
        if start >= stop or not self.valid_start(start):
            return None
        # A sub-frame gap may still fit after the directed words change
        # length. Try the snapped interval and verify it on that take.
        available = max(0,self.after//FRAME-stop)
        return performance.validated_frame_guidance({
            'start_frame':start, 'end_frame':stop, 'scale':1.5,
            'release_frames':min(2,available),
        })

    def contains(self, schedule, *, allow_tapered_tail=False):
        if schedule['end_frame']=='speech':
            return self.valid_start(schedule['start_frame'])
        hold = schedule['end_frame']*FRAME
        release = hold+schedule['release_frames']*FRAME
        # At 80 ms per frame, the last part of a quotation can fit inside a
        # taper even when no longer full-strength window fits before narration.
        covered = self.end <= hold or (allow_tapered_tail and self.end <= min(hold+FRAME,release))
        return self.valid_start(schedule['start_frame']) and covered and release <= self.after


@dataclass(frozen=True)
class ExitOverlap:
    before: int
    start: int
    last_end: int
    next_start: int

    def proposal(self):
        start = max((self.before+FRAME-1)//FRAME,self.start//FRAME)
        # Snap the midpoint of the two estimates to the nearest frame. The
        # next take must still establish an independent, measurable exit.
        stop = (self.last_end+self.next_start+FRAME)//(2*FRAME)
        if self.before <= start*FRAME <= self.start+FRAME and start < stop <= 1500:
            return performance.validated_frame_guidance({'start_frame':start,'end_frame':stop,'scale':1.5})
        return None


def exit_overlap(text, quotation, primary, secondary, samples):
    """Find a one-frame exit disagreement after two complete free transcripts."""
    left, right = quotation
    parts = text[:left],text[left+1:right-1],text[right:]
    intervals = []
    for rows in (primary,secondary):
        groups = primary_word_groups(parts,[row['word'] for row in rows])
        if groups is None:
            return None
        prefix, quoted, suffix = groups
        if not (quoted and suffix):
            return None
        begin, end = len(prefix), len(prefix)+len(quoted)
        before = rows[begin-1]['end'] if prefix else 0
        times = (before,rows[begin]['start'],rows[end-1]['end'],rows[end]['start'])
        if not (all(isfinite(point) for point in times) and 0<=times[0]<=times[1]<times[2]<=times[3]<=samples/RATE):
            return None
        intervals.append(tuple(round(point*RATE) for point in times))
    first, second = intervals
    overlap = ExitOverlap(max(first[0],second[0]),min(first[1],second[1]),
                          max(first[2],second[2]),min(first[3],second[3]))
    if overlap.before<=overlap.start<overlap.next_start and 0<overlap.last_end-overlap.next_start<=FRAME:
        return overlap
    return None


def measurements(text, quotation, primary, secondary, *, samples=None):
    """Use one complete timed transcript and confirm the local edges independently."""
    left, right = quotation
    parts = text[:left],text[left+1:right-1],text[right:]
    groups = primary_word_groups(parts,[row['word'] for row in primary])
    if groups is None or not groups[1]:
        return None
    prefix, target, suffix = groups
    expected = prefix + target + suffix
    begin, end = len(prefix), len(prefix)+len(target)

    labels = [row['word'] for row in secondary]
    if labels[:len(expected)] == expected:
        other_begin, other_end = begin, end
    elif other_groups := primary_word_groups(parts,labels):
        other_begin = len(other_groups[0])
        other_end = other_begin + len(other_groups[1])
    else:
        lead, head = prefix[-2:], target[:3]
        tail = target[-4:]
        first = lead + head
        last = tail + suffix[:2]
        begins = [i+len(lead) for i in range(len(labels)) if labels[i:i+len(first)] == first]
        if suffix:
            ends = [i+len(tail) for i in range(len(labels)) if labels[i:i+len(last)] == last]
        else:
            ends = [len(labels)] if labels[-len(tail):] == tail else []
        if len(begins) != 1 or len(ends) != 1 or begins[0] >= ends[0]:
            return None
        other_begin, other_end = begins[0], ends[0]

    if not prefix and other_begin:
        return None
    before = max(primary[begin-1]['end'],secondary[other_begin-1]['end']) if prefix else 0
    start = min(primary[begin]['start'],secondary[other_begin]['start'])
    stop = max(primary[end-1]['end'],secondary[other_end-1]['end'])
    if suffix:
        after = min(primary[end]['start'],secondary[other_end]['start'])
    elif samples is not None:
        after = samples/RATE
    else:
        return None
    if not (before <= start < stop <= after and all(isfinite(v) for v in (before,start,stop,after))):
        return None
    return Edges(*(round(value*RATE) for value in (before,start,stop,after)))


def emitted_words(observation):
    """Map token emission points to their words without inventing word ends."""
    tokens = [token.lower().replace('’', "'") for token in observation['tokens']]
    points = [time for token,time in zip(tokens,observation['timestamps'],strict=True) for _ in token]
    lexemes = list(WORD.finditer(''.join(tokens)))
    if [word[0] for word in lexemes] != words(observation['text']):
        return None
    return [{'word':word[0], 'first':points[word.start()], 'last':points[word.end()-1]}
            for word in lexemes]


def corroborated_edges(text, quotation, primary, independent, samples):
    """Require the full words and nearby token emissions before trusting an edge."""
    left, right = quotation
    parts = text[:left],text[left+1:right-1],text[right:]
    chunks = primary_word_groups(parts,[row['word'] for row in primary])
    other = primary_word_groups(parts,[row['word'] for row in independent])
    if chunks is None or other is None or not chunks[1] or not other[1]:
        return None
    begin, end = len(chunks[0]),len(chunks[0])+len(chunks[1])
    head, tail = len(other[0]),len(other[0])+len(other[1])
    pairs = [(primary[begin],independent[head]),(primary[end-1],independent[tail-1])]
    if begin:
        pairs.insert(0,(primary[begin-1],independent[head-1]))
    if chunks[2]:
        pairs.append((primary[end],independent[tail]))
    # Fluid emits token positions on an 80 ms grid. Use them to corroborate
    # the approximate word intervals, retaining the other model's word ends.
    slop = 2*FRAME/RATE
    if any(not timed['start']-slop<=heard['first']<=heard['last']<=timed['end']+slop
           for timed,heard in pairs):
        return None
    before = max(primary[begin-1]['end'],independent[head-1]['last']) if begin else 0
    start = min(primary[begin]['start'],independent[head]['first'])
    stop = max(primary[end-1]['end'],independent[tail-1]['last'])
    after = min(primary[end]['start'],independent[tail]['first']) if chunks[2] else samples/RATE
    if not 0<=before<=start<stop<=after<=samples/RATE:
        return None
    return Edges(*(round(value*RATE) for value in (before,start,stop,after)))


@lru_cache(maxsize=32)
def cached_digest(path, size, modified, changed):
    return filehash(path)


def fingerprint(path):
    status = path.stat()
    return cached_digest(path,status.st_size,status.st_mtime_ns,status.st_ctime_ns)


def bind(store, job):
    """Pin the already installed timing models for an eligible new job."""
    if ('quote_timing_models' in job or not performance.supports_frame_guidance(job.get('backend') or {})
            or not (job.get('voice') or {}).get('reference_sha256')
            or not any(unit.get('quote_timing') for unit in job['plan']['utterances'])):
        return
    if recipe:=alignment_models(store):
        has_opening = any(target.get('version')==OPENING_VERSION and 'quotation' in target
                          for unit in job['plan']['utterances'] if (target:=unit.get('quote_timing')))
        revision = 11 if has_opening else 9 if supports_inline_whisper(job['backend']) else 7
        job['quote_timing_models'] = {**recipe,'timing_algorithm':revision,'narrator_return':NARRATOR_RETURN_VERSION}
        if job.get('mastering_contract',1)>=3:
            # Freeze synthesis selection independently of later output modes.
            job['quote_timing_models']['level_owner'] = 'mastering-v1'


def alignment_models(store):
    """Use the same installed observers for post-synthesis word-bound analysis."""
    from .checks_setup import configured, configured_fluid
    saved = configured(store)
    if not saved:
        return None
    try:
        models = [{'path':saved[field], 'files':{name:fingerprint(Path(saved[field])/name) for name in MODEL_FILES}}
                  for field in ('second_model','model')]
        if models[0]['files']['model.bin']==models[1]['files']['model.bin']:
            return None
        recipe = {'worker':fingerprint(WORKER),'python':saved['python'],'models':models,'timing_algorithm':11}
        if saved.get('requested_profile')!='whisper' and (fluid:=configured_fluid(saved)):
            try:
                _,identity = asr_fluid.observer_identity()
                recipe['fluid']={'observer_sha256':identity,'model':fluid['model'],'python':fluid['python']}
            except Error:
                pass
        return recipe
    except OSError:
        return None


def active(job, unit):
    from .full_cast import effective_voice
    target = unit.get('quote_timing')
    backend = job.get('backend') or {}
    if not (target and job.get('quote_timing_models') and (effective_voice(job,unit) or {}).get('reference_sha256')):
        return False
    direction = unit.get('performance') or {}
    if target.get('direction')=='softened':
        return (direction.get('recipe')=='murmured' and direction.get('instruction')
                and not any(field in direction for field in ('passage_instruction','frame_guidance',
                                                             'narration_instruction','tuning'))
                and supports_inline_whisper(backend))
    return (not direction
            and performance.supports_frame_guidance(backend,multiple='quotations' in target))


def summarize(job, selection_for):
    outcomes = [selection_for(unit['id']) for unit in job['plan']['utterances'] if active(job,unit)]
    if outcomes:
        directed = outcomes.count('directed')
        ordinary = outcomes.count('ordinary')
        return {'directed':directed,'ordinary':ordinary,'pending':len(outcomes)-directed-ordinary}
    return None


def owned_checkpoint(path):
    if path.is_symlink() or path.is_junction() or (path.exists() and not path.is_dir()):
        raise Error('unsafe_path','The timing checkpoint must be an owned directory.')
    path.mkdir(mode=0o700,exist_ok=True)


def read_take(path, request):
    try:
        record = path/'receipt.json'
        if record.is_symlink():
            return None
        receipt = loadjson(record)
        pcm = path/'audio.pcm'
        if receipt['request'] != request or pcm.is_symlink() or pcm.stat().st_size > 2*RATE*125:
            return None
        data = pcm.read_bytes()
        if digest(data) == receipt['audio']['sha256'] and len(data) == 2*receipt['audio']['samples']:
            return data,receipt['audio']
    except (OSError, ValueError, TypeError, KeyError):
        pass
    return None


def observe(recipe, path, receipt):
    seconds = receipt['samples']/RATE
    observations = []
    for index, model in enumerate(recipe['models']):
        record = path/f'words-{index}.json'
        identity = key([receipt['sha256'],model,recipe['worker']])
        try:
            if record.is_symlink():
                raise ValueError('Timing observations must be regular files.')
            saved = loadjson(record)
            if saved['identity'] == identity and saved['word_sha256'] == key(saved['words']):
                observations.append(saved['words'])
                continue
        except (OSError, ValueError, TypeError, KeyError):
            pass
        request = {'pcm':str(path/'audio.pcm'),'model':model['path']}
        output = subprocess.check_output([recipe['python'],str(WORKER)],input=json.dumps(request).encode(),
                                         stderr=subprocess.PIPE,timeout=180, env=runtime_scratch.environment())
        found = []
        for row in json.loads(output):
            start, end = row['start'],row['end']
            if not (isfinite(start) and isfinite(end) and 0<=start<=end<=seconds+0.12):
                return None
            found.extend({'word':word,'start':start,'end':end} for word in words(row['text']))
        writejson(record,{'identity':identity,'word_sha256':key(found),'words':found})
        observations.append(found)
    return observations


def verified_models(recipe):
    try:
        return (fingerprint(WORKER) == recipe['worker'] and Path(recipe['python']).is_file()
                and all(fingerprint(Path(model['path'])/name) == expected
                        for model in recipe['models'] for name,expected in model['files'].items()))
    except OSError:
        return False


def observe_fluid_many(recipe, takes):
    """Share the token observer across the slices that still need a readback."""
    if asr_fluid.observer_identity()[1] != recipe['observer_sha256']:
        return [None for _ in takes]
    rows = []
    pending = []
    for index,(path,receipt) in enumerate(takes):
        cache = path/'fluid-tokens.json'
        row = asr_fluid.cached_observation(cache,recipe['observer_sha256'],receipt)
        rows.append(row)
        if row is None:
            pending.append((index,cache,{'pcm':str(path/'audio.pcm'),'samples':receipt['samples'],
                                         'pcm_sha256':receipt['sha256']}))
    if pending:
        model = asr_fluid.Recipe(recipe['python'],recipe['model'])
        observed = asr_fluid.observe_many(model,[clip for _,_,clip in pending],timestamps=True)
        for (index,cache,_),row in zip(pending,observed,strict=True):
            if row['observer_sha256']==recipe['observer_sha256']:
                writejson(cache,{'observation':row,'observation_sha256':key(row)})
                rows[index] = row
    return [emitted_words(row) if row and row.get('timing_kind')=='tokens' else None for row in rows]


def observe_fluid(recipe, path, receipt):
    result, = observe_fluid_many(recipe,[(path,receipt)])
    return result


def timed_transcripts(recipe, trial, receipt, text, spellings):
    observations = observe(recipe,trial,receipt)
    if not observations:
        return []
    expected = words(text)
    allow_trailing = recipe.get('timing_algorithm',3)>=7
    return [observation_spellings(rows,expected,spellings,allow_trailing=allow_trailing) for rows in observations]


def measure_take(recipe, trial, receipt, text, quotations, spellings):
    transcripts = timed_transcripts(recipe,trial,receipt,text,spellings)
    if not transcripts:
        return [], []
    samples = receipt['samples']
    expected = words(text)
    primary,secondary = transcripts
    measured = [measurements(text,span,primary,secondary,samples=samples) for span in quotations]
    corroborated = []
    if not all(measured) and recipe.get('fluid') and primary_word_groups((text,),[row['word'] for row in primary]):
        try:
            independent = observe_fluid(recipe['fluid'],trial,receipt)
        except Error:
            independent = None
        if independent:
            independent = observation_spellings(independent,expected,spellings)
            for index, span in enumerate(quotations):
                if measured[index] is None and (edges:=corroborated_edges(text,span,primary,independent,samples)):
                    measured[index] = edges
                    corroborated.append(index)
    return measured,corroborated


def refine(measured, schedule, *, ends_in_quote=False, overlaps=None):
    overlaps = overlaps or {}
    if len(measured)==1:
        if 0 in overlaps:
            return overlaps[0].proposal()
        return measured[0].proposal(schedule)
    previous = schedule['windows'] if schedule is not None else [None]*len(measured)
    windows = []
    for index, (edges, prior) in enumerate(zip(measured,previous,strict=True)):
        overlap = overlaps.get(index)
        if overlap:
            chosen = overlap.proposal()
        else:
            chosen = prior if prior and edges.contains(prior) else edges.proposal(prior)
        if chosen is None:
            return None
        windows.append({name:value for name,value in chosen.items() if name!='base_scale'})
    if ends_in_quote:
        # There is no following narration to protect. Use the speech's actual
        # end, which is free to move as the director changes the last words.
        windows[-1].update(end_frame='speech',release_frames=0)
    for left,right in zip(windows,windows[1:]):
        if left['end_frame'] > right['start_frame']:
            return None
        left['release_frames'] = min(left['release_frames'],right['start_frame']-left['end_frame'])
    return performance.validated_frame_guidance({'windows':windows})


def one_frame_taper(measured, schedule):
    """Try a short release when exactly one quote ends just beyond a hard cut."""
    windows = schedule['windows']
    changes = []
    for index, (edges, window) in enumerate(zip(measured, windows, strict=True)):
        if edges.contains(window, allow_tapered_tail=True):
            continue
        if (window['end_frame']=='speech' or window['release_frames']
                or window['end_frame'] >= (windows[index+1]['start_frame'] if index+1<len(windows) else 1500)):
            return None
        tapered = {**window,'release_frames':1}
        if not edges.contains(tapered, allow_tapered_tail=True):
            return None
        changes.append((index,tapered))
    if len(changes)!=1:
        return None
    index, window = changes[0]
    return {**schedule,'windows':[ *windows[:index], window, *windows[index+1:]]}


def supports_inline_whisper(backend):
    return (performance.supports_quote_guidance(backend)
            and performance.supports_narration_conditioning(backend)
            and performance.supports_frame_guidance(backend,multiple=True))


def checkpoint_take(trial, text, options, synthesize, fault_stage, *, identity=None):
    owned_checkpoint(trial)
    identity = options if identity is None else identity
    if (saved:=read_take(trial,identity)) is not None:
        return saved,True
    data,receipt = synthesize(text,options)
    atomic(trial/'audio.pcm',data)
    writejson(trial/'receipt.json',{'request':identity,'audio':receipt})
    fault(fault_stage)
    return (data,receipt),False


def verified_edges(job, trial, receipt, text, quotations, target):
    try:
        return measure_take(job['quote_timing_models'],trial,receipt,text,quotations,
                            target.get('source_spellings'))
    except (OSError, ValueError, TypeError, KeyError, OverflowError, subprocess.SubprocessError):
        return [],[]


def engine_level_control(job):
    return job.get('quote_timing_models',{}).get('level_owner')=='mastering-v1'


def check_narrator_return(checkpoint, job, text, ordinary, target, quotations, synthesize, anchors):
    """Compare a weak reporting phrase with an ordinary take at the same seed."""
    recipe = job['quote_timing_models']
    if engine_level_control(job):
        # This comparison diagnoses level, not phonation. Verified reporting
        # regions receive ordinary gain independently during natural mastering.
        return None
    if recipe.get('narrator_return')!=NARRATOR_RETURN_VERSION:
        return None
    version = job['plan'].get('performance',{}).get('context_version',performance.CONTEXT_VERSION)
    if not (regions:=narrator_return_regions(text,quotations,version)):
        return None

    def measure(trial, take):
        audio,receipt = take
        try:
            rows = timed_transcripts(recipe,trial,receipt,text,target.get('source_spellings'))
            return narrator_return_power(text,regions,rows,audio)
        except (OSError, ValueError, TypeError, KeyError, OverflowError, subprocess.SubprocessError):
            return None

    def accept(trial, take, options, report):
        directed = measure(trial,take)
        if not directed or max(directed)>REPORTING_POWER_FLOOR:
            return True
        seed = options['seed']
        if seed not in anchors:
            slot = checkpoint/f'narrator-anchor-{seed}'
            anchor,_ = checkpoint_take(slot,text,{**ordinary,'seed':seed},synthesize,'after_narrator_anchor')
            anchors[seed] = slot,anchor
        slot,anchor = anchors[seed]
        baseline = measure(slot,anchor)
        if not baseline:
            return True
        relative = [candidate/reference for candidate,reference in zip(directed,baseline,strict=True)]
        retained = max(relative)>REPORTING_POWER_FLOOR
        report['narrator_return'] = {'reporting_span':list(regions[0]),'reference_span':list(regions[1]),
                                    'ordinary_pcm_sha256':anchor[1]['sha256'],
                                    'reporting_power_ratio':relative,'retained':retained}
        if not retained:
            report['reason'] = 'narrator_return_too_quiet'
        return retained

    return accept


def maximum_quote_power(data, measured):
    """Measure the strongest quoted interval relative to ordinary narration."""
    import numpy as np
    pcm = np.frombuffer(data,dtype='<i2').astype('float64')
    first = measured[0]
    if first.before:
        narration = pcm[:first.before]
    else:
        # A quote can open the passage. The next verified narration begins
        # after the quote and ends before the next quote, if there is one.
        end = measured[1].before if len(measured)>1 else len(pcm)
        narration = pcm[first.after:end]
    narration_power = np.mean(narration**2) if narration.size else 0
    if narration_power>0 and all(0<=edge.start<edge.end<=len(pcm) for edge in measured):
        return max(float(np.mean(pcm[edge.start:edge.end]**2)/narration_power) for edge in measured)
    return None


def decoder_take(trial, job, text, ordinary, target, quotations, instruction, synthesize, check_return=None):
    """Try one causal take and verify its actual speech and emitted frame intervals."""
    scopes = [[len(text[:left+1].encode('utf-8')),len(text[:right-1].encode('utf-8'))]
              for left,right in quotations]
    options = {**ordinary,'instruction':instruction,'quote_guidance':scopes}
    if performance.supports_narration_conditioning(job['backend']):
        options['narration_instruction'] = NARRATION_INSTRUCTION
    try:
        result,reused = checkpoint_take(trial,text,options,synthesize,'after_quote_decoder')
    except Error as exc:
        if exc.code not in ('quote_guidance_unavailable','quote_guidance_unconfirmed'):
            raise
        return None,{'reason':exc.code}
    data,receipt = result
    report = {'pcm_sha256':receipt['sha256'],'checkpoint_reused':reused}
    trace = receipt.get('quote_guidance') or {}
    windows = trace.get('windows',[])
    report['windows'] = windows
    if trace.get('scopes')!=scopes or [w['scope'] for w in windows]!=list(range(1,len(scopes)+1)):
        return None,{**report,'reason':'guidance_scope_mismatch'}
    measured,corroborated = verified_edges(job,trial,receipt,text,quotations,target)
    if len(measured)!=len(windows) or not all(measured):
        return None,{**report,'reason':'words_or_timing_uncertain'}
    report['quote_edges_samples'] = [asdict(edges) for edges in measured]
    verify_contrast = target.get('direction')!='softened'
    if verify_contrast:
        report['maximum_quote_power_ratio'] = contrast = maximum_quote_power(data,measured)
    if corroborated:
        report['fluid_corroborated_quotes'] = corroborated
    if not all(edges.contains(window) for edges,window in zip(measured,windows,strict=True)):
        return None,{**report,'reason':'guidance_outside_quote'}
    if not verify_contrast:
        return result,report
    # A scoped whisper may be voiced, but a quote louder than the reading
    # around it is a poor automatic substitution. Keep the timed fallback.
    opening = target.get('version') == OPENING_VERSION
    limit = QUIET_QUOTE_POWER if opening else 1
    if not engine_level_control(job) and (contrast is None or contrast>limit):
        reason = 'insufficient_contrast' if opening else 'whisper_louder_than_opening'
        return None,{**report,'reason':reason}
    if check_return and not check_return(trial,result,options,report):
        return None,report
    return result,report


def inline_request(text, quotations):
    """Insert engine cues and keep their UTF-8 scopes separate from spoken offsets."""
    parts, scopes = [], []
    cursor = size = 0
    for left,right in quotations:
        lead = text[cursor:left+1]
        line = '(whispering) '+text[left+1:right-1]
        start = size + len(lead.encode('utf-8'))
        size = start + len(line.encode('utf-8'))
        scopes.append([start,size])
        parts.extend((lead,line))
        cursor = right-1
    return ''.join([*parts,text[cursor:]]),scopes


def inline_schedule(fragments, measured, *, terminal, prefer_fragment_starts=True):
    """Calibrate one continuous window per quote from measured words and causal frames."""
    scopes = {}
    for window in fragments:
        scopes.setdefault(window['scope'],[]).append(window)
    if list(scopes)!=list(range(1,len(measured)+1)):
        return None
    windows = []
    for index,edge in enumerate(measured,1):
        fragments = scopes[index]
        end = fragments[-1]['end_frame']
        starts = fragments if prefer_fragment_starts else fragments[:1]
        fallback = max((edge.before+FRAME-1)//FRAME,edge.start//FRAME)
        start = next((piece['start_frame'] for piece in starts if edge.valid_start(piece['start_frame'])),fallback)
        end = min(edge.after//FRAME,max((edge.end+FRAME-1)//FRAME,end))
        if terminal and index==len(measured):
            end = 'speech'
        window = {'start_frame':start,'end_frame':end,'scale':1.5,'release_frames':0}
        if (end!='speech' and end<=start) or not edge.contains(window):
            return None
        if windows and windows[-1]['end_frame']>start:
            return None
        windows.append(window)
    return performance.validated_frame_guidance({'windows':windows,'base_scale':0})


def inline_take(checkpoint, job, text, ordinary, target, quotations, instruction, synthesize, check_return=None):
    """Try semantic cues and one independently verified adjustment of their timing."""
    marked,scopes = inline_request(text,quotations)
    common = {**ordinary,'instruction':instruction,'narration_instruction':NARRATION_INSTRUCTION}
    options = {**common,'quote_guidance':scopes}
    trials = []
    for index in range(2):
        trial = checkpoint/f'inline-{index}'
        try:
            result,reused = checkpoint_take(trial,marked,options,synthesize,'after_quote_inline',
                                            identity={'text':marked,**options})
        except Error as exc:
            if exc.code not in ('quote_guidance_unavailable','quote_guidance_unconfirmed',
                                'frame_guidance_unreached','frame_guidance_unavailable',
                                'frame_guidance_unconfirmed','speech_input_limit'):
                raise
            trials.append({'reason':exc.code})
            break
        data,receipt = result
        trace = receipt.get('quote_guidance' if index==0 else 'frame_guidance') or {}
        windows = trace.get('windows',[])
        report = {'pcm_sha256':receipt['sha256'],'checkpoint_reused':reused,'windows':windows}
        trials.append(report)
        if index==0 and trace.get('scopes')!=scopes:
            report['reason'] = 'guidance_scope_mismatch'
            break
        measured, corroborated = verified_edges(job,trial,receipt,text,quotations,target)
        if not windows or len(measured)!=len(quotations) or not all(measured):
            report['reason'] = 'words_or_timing_uncertain'
            break
        report['quote_edges_samples'] = [asdict(edge) for edge in measured]
        if corroborated:
            report['fluid_corroborated_quotes'] = corroborated
        report['maximum_quote_power_ratio'] = contrast = maximum_quote_power(data,measured)
        if not engine_level_control(job) and (contrast is None or contrast>QUIET_QUOTE_POWER):
            report['reason'] = 'insufficient_contrast'
            break
        if (len(windows)==len(quotations) and (index or
                [window['scope'] for window in windows]==list(range(1,len(quotations)+1)))
                and all(edge.contains(window) for edge,window in zip(measured,windows,strict=True))):
            if not check_return or check_return(trial,result,options,report):
                return result,trials
            break
        report['reason'] = 'guidance_outside_quote'
        if index==0:
            terminal = not words(text[quotations[-1][1]:])
            prefer_fragments = job['quote_timing_models'].get('timing_algorithm',8)>=9
            if not (schedule:=inline_schedule(windows,measured,terminal=terminal,
                                               prefer_fragment_starts=prefer_fragments)):
                break
            options = {**common,'frame_guidance':schedule}
    return None,trials


def causal_take(checkpoint, job, text, ordinary, target, quotations, instruction, synthesize, check_return=None):
    if not performance.supports_quote_guidance(job.get('backend') or {}):
        return None,None,{}
    decoded, attempt = decoder_take(checkpoint/'decoder',job,text,ordinary,target,quotations,
                                    instruction,synthesize,check_return)
    reports = {'decoder_attempt':attempt}
    power = attempt.get('maximum_quote_power_ratio')
    if (job['quote_timing_models'].get('timing_algorithm',3)>=8 and supports_inline_whisper(job['backend'])
            and attempt.get('reason')!='quote_guidance_unavailable'
            and (decoded is None or not engine_level_control(job) and (power is None or power>QUIET_QUOTE_POWER))):
        inline, trials = inline_take(checkpoint,job,text,ordinary,target,quotations,instruction,synthesize,check_return)
        reports['inline_attempts'] = trials
        if inline is not None:
            return inline,'inline',reports
    return decoded,'decoder',reports


def render_softened(checkpoint, job, text, seed, target, instruction, synthesize):
    """Keep retrospective softening inside its quote, with one lower-strength retry."""
    quotations = [target['quotation']]
    ordinary = {'seed':seed}
    detail = {**target,'trials':[]}
    reason = 'timing_models_changed'
    if verified_models(job['quote_timing_models']):
        result,report = decoder_take(checkpoint/'decoder',job,text,ordinary,target,quotations,instruction,synthesize)
        detail['decoder_attempt'] = report
        if result:
            data,receipt = result
            return data,{**receipt,'quote_timing':{**detail,'selected':'directed','controller':'decoder'}}

        reason = report['reason']
        window = None
        if reason=='guidance_outside_quote':
            checked, = report['quote_edges_samples']
            actual, = report['windows']
            window = Edges(**checked).proposal(actual)
            if not window:
                reason = 'no_clear_frame_window'
        gentler = False
        for index in range(3):
            if not window:
                break
            schedule = {'windows':[{field:window[field] for field in (
                'start_frame','end_frame','release_frames','scale')}],'base_scale':0}
            if any(row['schedule']==schedule for row in detail['trials']):
                break
            trial = checkpoint/str(index)
            options = {**ordinary,'instruction':instruction,'narration_instruction':NARRATION_INSTRUCTION,
                       'frame_guidance':schedule}
            try:
                (data,receipt),reused = checkpoint_take(trial,text,options,synthesize,'after_quote_candidate')
            except Error as exc:
                if exc.code not in ('frame_guidance_unavailable','frame_guidance_unconfirmed','frame_guidance_unreached'):
                    raise
                reason = exc.code
                break
            row = {'pcm_sha256':receipt['sha256'],'schedule':schedule,'checkpoint_reused':reused}
            detail['trials'].append(row)
            trace = receipt.get('frame_guidance') or {}
            if any(trace.get(field)!=value for field,value in schedule.items()):
                reason = 'guidance_scope_mismatch'
                break
            measured,corroborated = verified_edges(job,trial,receipt,text,quotations,target)
            if corroborated:
                row['fluid_corroborated_quotes'] = corroborated
            if not measured or measured[0] is None:
                reason = row['reason'] = 'words_or_timing_uncertain'
                if gentler:
                    break
                window = {**window,'scale':window['scale']/2}
                gentler = True
                continue
            edge = measured[0]
            row['edges_samples'] = asdict(edge)
            if edge.contains(window):
                return data,{**receipt,'quote_timing':{**detail,'selected':'directed','controller':'frames'}}
            reason = row['reason'] = 'guidance_outside_quote'
            adjusted = edge.proposal(window)
            window = {**adjusted,'scale':window['scale']} if adjusted else None

    (data,receipt),_ = checkpoint_take(checkpoint/'ordinary',text,ordinary,synthesize,'after_quote_anchor')
    return data,{**receipt,'quote_timing':{**detail,'selected':'ordinary','reason':reason}}


def render(store, job, unit, clip, synthesize):
    """Reuse completed trials and adopt a direction only on measured speech."""
    recipe = job['quote_timing_models']
    target = unit['quote_timing']
    multiple = 'quotations' in target
    quotations = target['quotations'] if multiple else [target['quotation']]
    opening = target.get('version') == OPENING_VERSION
    instruction = CONTINUING_INSTRUCTION if multiple else OPENING_INSTRUCTION if opening else INSTRUCTION
    root = store.path(job)/'quote-timing'
    owned_checkpoint(root)
    checkpoint = root/clip
    owned_checkpoint(checkpoint)
    text, ordinary = performance.request(unit)
    if target.get('direction')=='softened':
        return render_softened(checkpoint,job,text,ordinary['seed'],target,ordinary['instruction'],synthesize)
    ends_in_quote = multiple and not words(text[quotations[-1][1]:])
    history = []
    reason = 'timing_models_changed'
    schedule = ANCHOR
    seed = ordinary['seed']
    anchors = {}
    ordinary_anchor = opening and not multiple and recipe.get('timing_algorithm',3)>=10 and not engine_level_control(job)
    attempts = 4 if multiple or ordinary_anchor else 3
    allow_short_taper = multiple and recipe.get('timing_algorithm',3)>=4
    allow_exit_overlap = recipe.get('timing_algorithm',3)>=5
    decoder = {}
    if verified_models(recipe):
        check_return = check_narrator_return(checkpoint,job,text,ordinary,target,quotations,synthesize,anchors)
        if not ordinary_anchor:
            guided,controller,decoder = causal_take(checkpoint,job,text,ordinary,target,quotations,
                                                     instruction,synthesize,check_return)
            if guided is not None:
                data,receipt = guided
                return data,{**receipt,'quote_timing':{**target,'selected':'directed','controller':controller,
                                                       'trials':[],**decoder}}
        for index in range(attempts+allow_short_taper):
            trial = checkpoint/str(index)
            owned_checkpoint(trial)
            anchoring = schedule==ANCHOR
            options = {**ordinary,'seed':seed}
            if not (ordinary_anchor and anchoring):
                options.update(instruction=instruction,frame_guidance=schedule)
            result = read_take(trial,options)
            reused = result is not None
            if result is None:
                try:
                    result = synthesize(text,options)
                except Error as exc:
                    if exc.code not in ('frame_guidance_unreached','frame_guidance_unavailable','frame_guidance_unconfirmed'):
                        raise
                    reason = exc.code
                    break
                data,receipt = result
                atomic(trial/'audio.pcm',data)
                writejson(trial/'receipt.json',{'request':options,'audio':receipt})
                fault('after_quote_anchor' if anchoring else 'after_quote_candidate')
            data,receipt = result
            history.append({'pcm_sha256':receipt['sha256'],'schedule':schedule,'checkpoint_reused':reused})
            if ordinary_anchor and anchoring:
                history[-1].update(schedule=None,anchor='ordinary')
                anchors[seed] = trial,result
            overlaps = {}
            try:
                spellings = target.get('source_spellings')
                measured, corroborated = measure_take(recipe,trial,receipt,text,quotations,
                                                       spellings)
                if allow_exit_overlap and measured and not all(measured) and index<attempts-1:
                    missing = [position for position,edges in enumerate(measured) if edges is None]
                    if len(missing)==1 and (transcripts:=timed_transcripts(recipe,trial,receipt,text,spellings)):
                        position, = missing
                        if hint:=exit_overlap(text,quotations[position],*transcripts,receipt['samples']):
                            overlaps[position] = hint
            except (OSError, ValueError, TypeError, KeyError, OverflowError, subprocess.SubprocessError):
                measured, corroborated = [], []
            if not measured or (not all(measured) and not overlaps):
                reason = 'words_or_timing_uncertain'
                break
            if overlaps:
                history[-1]['exit_overlap_proposals'] = {str(i):asdict(hint) for i,hint in overlaps.items()}
            if allow_exit_overlap:
                history[-1]['seed'] = seed
            if multiple:
                history[-1]['quote_edges_samples'] = [asdict(edges) if edges else None for edges in measured]
            else:
                history[-1]['edges_samples'] = asdict(measured[0]) if measured[0] else None
            if corroborated:
                history[-1]['fluid_corroborated_quotes'] = corroborated
            if not anchoring and not overlaps:
                windows = schedule['windows'] if multiple else [schedule]
                pairs = list(zip(measured,windows,strict=True))
                contained = all(edges.contains(window) for edges,window in pairs)
                tapered = (not contained and multiple and index >= attempts-1
                           and all(edges.contains(window,allow_tapered_tail=True) for edges,window in pairs))
                if contained or tapered:
                    if opening and not engine_level_control(job):
                        contrast = maximum_quote_power(data,measured)
                        history[-1]['maximum_quote_power_ratio'] = contrast
                        if contrast is None or contrast>QUIET_QUOTE_POWER:
                            reason = 'insufficient_contrast'
                            if ordinary_anchor and contrast is not None and schedule['release_frames']:
                                # Use a little more of the existing interval at
                                # full strength, then check the actual new take.
                                stronger = {**schedule,'end_frame':schedule['end_frame']+1,
                                            'release_frames':schedule['release_frames']-1}
                                if not any(row['schedule']==stronger for row in history):
                                    schedule = stronger
                                    continue
                            break
                    if check_return and not check_return(trial,result,options,history[-1]):
                        reason = 'narrator_return_too_quiet'
                        break
                    return data,{**receipt,'quote_timing':{**target,'selected':'directed','trials':history,
                        **({'exit_taper_covers_last_word':True} if tapered else {}),**decoder}}
            if index==attempts:
                break
            if ordinary_anchor and recipe['timing_algorithm']>=11 and index>=attempts-2:
                # Reserve the extra take for a measured contrast correction
                # after containment. Keep the ordinary timing retry budget.
                break
            if index==0 and overlaps and recipe.get('timing_algorithm',3)>=6:
                # Timing can move when the seed changes. Measure the alternate
                # seed in ordinary delivery before using it for direction.
                seed += 1 if seed<2**31-1 else -1
                continue
            tried = [trial['schedule'] for trial in history]
            proposal = refine(measured,None if anchoring else schedule,ends_in_quote=ends_in_quote,overlaps=overlaps)
            if allow_short_taper and index==attempts-1:
                if proposal is not None and proposal not in tried:
                    break
                proposal = one_frame_taper(measured,schedule)
            if proposal is None or proposal in tried:
                reason = 'no_clear_frame_window'
                break
            schedule = proposal
            reason = 'corrected_take_outside_quote'
        if ordinary_anchor:
            guided,controller,decoder = causal_take(checkpoint,job,text,ordinary,target,quotations,
                                                     instruction,synthesize,check_return)
            if guided is not None:
                data,receipt = guided
                return data,{**receipt,'quote_timing':{**target,'selected':'directed','controller':controller,
                                                       'trials':history,**decoder}}
    saved_ordinary = anchors.get(ordinary['seed'])
    data,receipt = saved_ordinary[1] if saved_ordinary else synthesize(text,ordinary)
    return data,{**receipt,'quote_timing':{**target,'selected':'ordinary','reason':reason,'trials':history,**decoder}}
