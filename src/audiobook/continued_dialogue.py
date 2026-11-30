"""Render one attributed thought and keep its original listening order."""
import subprocess

import numpy as np

from . import full_cast, quote_timing
from .backend import validate_pcm, validate_request
from .core import Error, RATE, atomic, digest, fault, key, loadjson, writejson
from .pronunciation import words


REVISION = 1
QUIET_PEAK = 32
CUT_GUARD = RATE * 12 // 1000
REJECTED_SIGNAL = {'invalid_pcm','take_duration','silent_take','clipped_take','take_pacing'}


def source_turns(plan):
    """Find a single spelled-out continuation around its own reporting tag."""
    units = plan['utterances']
    for first, tag, second in zip(units, units[1:], units[2:]):
        candidates = first, tag, second
        if any(unit.get('performance') or unit.get('performance_candidate')
               or unit.get('performance_state') or unit.get('quote_timing')
               or unit.get('reaction') or unit.get('fragment_echo')
               or unit.get('authored_pause_samples')
               or unit.get('delivery_boundary') in ('authored_lines','incomplete')
               for unit in candidates):
            continue
        a,b,c = (unit.get('cast',{}) for unit in candidates)
        if (a.get('kind'),b.get('kind'),c.get('kind'))!=('dialogue','reporting_clause','dialogue'):
            continue
        turn = a.get('source_turns',[])
        if (len(turn)!=1 or turn!=b.get('reported_turns') or turn!=c.get('source_turns')
                or a['speaker']!=c['speaker'] or a['speaker']==full_cast.NARRATOR
                or b['speaker']!=full_cast.NARRATOR or any(row.get('delivery') for row in (a,b,c))
                or len({unit.get('chapter_id') or unit['chapter'] for unit in candidates})!=1
                or len({unit['language'] for unit in candidates})!=1
                or any(row.get('shared_dialogue') for row in (a,b,c))):
            continue
        parts = [row.get('reading_parts',()) for row in (a,b,c)]
        if any(len(row)!=1 for row in parts):
            continue
        x,y,z = (part[0] for part in parts)
        if (len({part['block'] for part in (x,y,z)})!=1
                or not x['end']<=y['start']<y['end']<=z['start']):
            continue
        left,right = (unit['text'].strip().strip('“”"').strip() for unit in (first,second))
        if (not left.endswith(',') or not right[:1].islower()
                or any(mark in left+right for mark in '“”"')
                or not words(left) or not words(right)):
            continue
        yield first,second,{'turn':turn[0],'reporter':tag['id'],
                            'source':[x,y,z],'parts':[left,right]}


def bind(store, job):
    if job.get('continued_dialogue_contract')!=REVISION or 'full_cast' not in job['plan']:
        return
    possible = list(source_turns(job['plan']))
    if not possible:
        job.pop('continued_dialogue',None)
        return
    recipe = job.get('continued_dialogue',{}).get('observers') or quote_timing.alignment_models(store)
    if not recipe or 'fluid' not in recipe:
        return
    units = {}
    occurrences = {unit['id']:0 for first,second,_ in possible for unit in (first,second)}
    for first,second,_ in possible:
        for unit in (first,second):
            occurrences[unit['id']] += 1
    for first,second,turn in possible:
        if any(occurrences[unit['id']]!=1 for unit in (first,second)):
            continue
        voice = full_cast.effective_voice(job,first)
        if not voice or not voice.get('reference_sha256'):
            continue
        reference = full_cast.voice_identity(voice)
        if reference!=full_cast.voice_identity(full_cast.effective_voice(job,second)):
            continue
        try:
            validate_request(' '.join(turn['parts']),voice)
        except Error as error:
            if error.code!='speech_input_limit':
                raise
            continue
        binding = key([REVISION,turn,reference,job['backend'],recipe])
        for index,unit in enumerate((first,second)):
            units[unit['id']] = {**turn,'binding':binding,'side':index}
    job['continued_dialogue'] = {'observers':recipe,'units':units}


def selection(job, unit):
    if unit.get('seed',42)==42:
        return job.get('continued_dialogue',{}).get('units',{}).get(unit['id'])
    # A targeted retake can vary just the reported phrase.
    return None


def sound_parts(path, receipt, parts, recipe):
    """Require independent words plus a measurable quiet margin for the cut."""
    data = (path/'audio.pcm').read_bytes()
    transcript = ' '.join(parts)
    notes = quote_timing.timed_transcripts(recipe,path,receipt,transcript,[])
    if len(notes)!=2 or not all(quote_timing.primary_word_groups(
            parts,[word['word'] for word in observation]) for observation in notes):
        return None
    emissions = quote_timing.observe_fluid(recipe['fluid'],path,receipt)
    if not (groups := quote_timing.primary_word_groups(
            parts,[word['word'] for word in emissions]) if emissions else None):
        return None
    edge = len(groups[0])
    begin = round(emissions[edge-1]['last']*RATE)
    end = round(emissions[edge]['first']*RATE)
    pcm = np.frombuffer(data,dtype='<i2').astype(np.int32)
    if not 0<=begin<end<=len(pcm):
        return None
    loud = (np.flatnonzero(np.abs(pcm[begin:end])>QUIET_PEAK)+begin).tolist()
    gaps = [(a+1,b) for a,b in zip([begin-1,*loud],[*loud,end]) if b-a-1>=2*CUT_GUARD]
    if not gaps:
        return None
    start,stop = max(gaps,key=lambda interval:interval[1]-interval[0])
    split = (start+stop)//2
    checks = {**recipe,'models':recipe['models'][:1]}
    for index,(chunk,part) in enumerate(zip((data[:2*split],data[2*split:]),parts,strict=True)):
        fragment = path/str(index)
        quote_timing.owned_checkpoint(fragment)
        _,record = validate_pcm(chunk,part)
        atomic(fragment/'audio.pcm',chunk)
        readers = quote_timing.timed_transcripts(checks,fragment,record,part,[])
        independent = quote_timing.observe_fluid(recipe['fluid'],fragment,record)
        if len(readers)!=1 or not independent or not all(quote_timing.primary_word_groups(
                (part,),[word['word'] for word in observed]) for observed in (*readers,independent)):
            return None
    return {'split':split,'quiet':[start,stop],'sha256':receipt['sha256']}


def render(store, job, option, synthesize):
    recipe = job['continued_dialogue']['observers']
    root = store.path(job)/'continued-dialogue'
    if not quote_timing.verified_models(recipe):
        return None
    quote_timing.owned_checkpoint(root)
    path = root/option['binding']
    quote_timing.owned_checkpoint(path)
    identity = {'binding':option['binding'],'parts':option['parts']}
    text = ' '.join(option['parts'])
    try:
        (data,receipt),_ = quote_timing.checkpoint_take(
            path,text,{'seed':42},synthesize,'after_continued_dialogue_synthesis',identity=identity)
    except Error as error:
        if error.code not in REJECTED_SIGNAL:
            raise
        return None
    state = path/'cut.json'
    try:
        cut = None if state.is_symlink() else loadjson(state)
        if not isinstance(cut,dict) or cut.get('sha256')!=receipt['sha256'] or 'split' not in cut:
            cut = None
        elif cut['split'] is not None:
            quiet = cut.get('quiet')
            if (not isinstance(quiet,list) or len(quiet)!=2 or
                    not all(type(value) is int for value in [cut['split'],*quiet]) or
                    not 0<=quiet[0]+CUT_GUARD<=cut['split']<=quiet[1]-CUT_GUARD<receipt['samples']):
                cut = None
    except (OSError,ValueError):
        cut = None
    if cut is None:
        try:
            cut = sound_parts(path,receipt,option['parts'],recipe)
        except (Error,OSError,ValueError,TypeError,KeyError,OverflowError,subprocess.SubprocessError):
            cut = None
        cut = cut or {'sha256':receipt['sha256'],'split':None}
        writejson(state,cut)
        fault('after_continued_dialogue_cut')
    if cut['split'] is None:
        return None
    split = cut['split']
    total = receipt['samples']
    start,end = (0,split) if option['side']==0 else (split,total)
    fragment,audio = validate_pcm(data[2*start:2*end],option['parts'][option['side']])
    origin = {'revision':REVISION,'binding':option['binding'],'native_pcm_sha256':receipt['sha256'],
              'native_samples':total,'sample_range':[start,end],'quiet_range':cut['quiet'],
              'actor_turn':option['turn'],'reporting_utterance':option['reporter']}
    return fragment,{**receipt,**audio,'continued_dialogue':origin}
