"""Recover a short narrator sentence using adjacent source text as context."""

from . import continued_dialogue, full_cast, quote_timing, speech_text
from .backend import validate_pcm
from .core import key
from .speech_compare import comparison_tokens, notation_observation


REASON = 'short_narration_misreading'


def short_text(unit):
    words = comparison_tokens(unit['text'])
    return 2 <= len(words) <= 6 and all(word.isalpha() for word in words)


def corroborated(unit, first, second):
    """Require a shared substitution in both readings of the short sentence."""
    expected = comparison_tokens(unit['text'])
    a, b = [comparison_tokens(notation_observation(unit['text'],heard)) for heard in (first,second)]
    if not short_text(unit) or len(expected)!=len(a) or len(a)!=len(b):
        return False
    if expected[-1]=='won' and {a[-1],b[-1]}=={'won','#1'}:
        a[-1] = b[-1] = 'won'
    return a==b and all(word.isalpha() for word in a) and sum(x!=y for x,y in zip(expected,a))==1


def plain_narration(job, unit):
    cast = unit.get('cast',{})
    return (cast.get('speaker')=='narrator' and cast.get('kind')=='narration' and cast.get('reading_parts')
            and not cast.get('source_turns') and unit.get('delivery_boundary')=='sentence'
            and unit['text'].rstrip().endswith(('.', '!', '?'))
            and not any(unit.get(field) for field in (
                'performance','performance_candidate','performance_state','reaction','reactions_after',
                'fragment_echo','literal_repeat','protected_counts','quote_timing'))
            and not (cast.get('delivery') or cast.get('shared_dialogue')
                     or continued_dialogue.selection(job,unit)))


def source_adjacent(job, left, right):
    before = left['cast']['reading_parts'][-1]
    after = right['cast']['reading_parts'][0]
    blocks = job['document']['blocks']
    indexes = {block['id']:i for i,block in enumerate(blocks)}
    parts = [*left['cast']['reading_parts'],*right['cast']['reading_parts']]
    if any(part['block'] not in indexes or blocks[indexes[part['block']]]['role']!='body'
           or not 0 <= part['start'] < part['end'] <= len(blocks[indexes[part['block']]]['source'])
           for part in parts):
        return False
    i,j = indexes[before['block']],indexes[after['block']]
    if i==j:
        return (before['end']<=after['start']
                and not blocks[i]['source'][before['end']:after['start']].strip())
    return (i+1==j and not blocks[i]['source'][before['end']:].strip()
            and not blocks[j]['source'][:after['start']].strip())


def companion(job, unit, blocked=(), *, expected_id=None):
    if not short_text(unit) or not plain_narration(job,unit):
        return None
    voice = full_cast.effective_voice(job,unit)
    if not (voice or {}).get('reference_sha256'):
        return None
    utterances = job['plan']['utterances']
    index = next((i for i,row in enumerate(utterances) if row['id']==unit['id']),None)
    if index is None:
        return None
    for i in (index-1,index+1):
        if not 0<=i<len(utterances):
            continue
        neighbor = utterances[i]
        if (neighbor['id'] in blocked or expected_id is not None and neighbor['id']!=expected_id
                or not plain_narration(job,neighbor) or not 3<=len(comparison_tokens(neighbor['text']))<=35
                or any(unit.get(field)!=neighbor.get(field) for field in ('chapter','chapter_id','language'))
                or full_cast.voice_identity(full_cast.effective_voice(job,neighbor))!=full_cast.voice_identity(voice)):
            continue
        left,right = (neighbor,unit) if i<index else (unit,neighbor)
        if (not left.get('authored_pause_samples') and 0<=left.get('pause_samples',0)<=12000
                and source_adjacent(job,left,right)):
            return left,right
    return None


def option(job, pair, unit, seed, observers):
    parts = [speech_text.clean(job,member['text']) for member in pair]
    members = [{'utterance':member['id'],'source':member['cast']['reading_parts']} for member in pair]
    side = int(pair[-1]['id']==unit['id'])
    binding = key([1,members,parts,side,seed,job['document']['source_sha256'],job['backend'],
                   full_cast.voice_identity(full_cast.effective_voice(job,unit)),observers])
    return {'binding':binding,'parts':parts,'members':members,'side':side,'seed':seed,'observers':observers}


def register(store, job, unit, neighbor, seed):
    review = {row['utterance'] for row in job.get('audio_review',())}
    if not (pair := companion(job,unit,review,expected_id=neighbor)):
        return None
    observers = ((job.get('continued_dialogue') or {}).get('observers')
                 or job.get('quote_timing_models') or quote_timing.alignment_models(store))
    if not observers or 'fluid' not in observers:
        return None
    selected = option(job,pair,unit,seed,observers)
    job.setdefault('narration_retake_contexts',{})[unit['id']] = selected
    return selected['binding']


def selection(job, unit):
    saved = job.get('narration_retake_contexts',{}).get(unit.get('id'))
    if not saved or saved['seed']!=unit.get('seed',42):
        return None
    neighbor = saved['members'][1-saved['side']]['utterance']
    if (pair := companion(job,unit,expected_id=neighbor)) and (
            option(job,pair,unit,saved['seed'],saved['observers'])['binding']==saved['binding']):
        return saved
    return None


def render(store, job, selected, synthesize):
    observers = selected['observers']
    if not quote_timing.verified_models(observers):
        return None
    root = store.path(job)/'narration-retakes'
    quote_timing.owned_checkpoint(root)
    # The same exact whole-take and fragment checks used for continued dialogue
    # must validate the cut before either fragment is eligible.
    parts = selected['parts']
    data,receipt,cut = continued_dialogue.render_seed(
        root/selected['binding'],{**selected,'revision':26},observers,42,synthesize,
        synthesis_text='\n\n'.join(parts))
    if not receipt or cut['split'] is None or not (
            geometry := continued_dialogue.cut_geometry(cut,receipt['samples'],len(parts))):
        return None
    edges,_ = geometry
    side = selected['side']
    start,stop = edges[side:side+2]
    fragment,signal = validate_pcm(data[2*start:2*stop],parts[side])
    return fragment,{**receipt,**signal,'narration_context':{
        'binding':selected['binding'],'source':selected['members'],'native_pcm_sha256':receipt['sha256'],
        'native_samples':receipt['samples'],'sample_range':[start,stop],'quiet_range':cut['quiet']}}
