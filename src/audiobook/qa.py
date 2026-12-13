from __future__ import annotations
from .scratch import job_scope
import re,time,unicodedata
from difflib import SequenceMatcher
from .core import Error,loadjson,writejson,key,check_revision
from .jobs import (clip_key,valid_take,summary,final_path,verify_publication,take_signature,take_selection,
                   quote_retake,counted_beat_retake,copula_retake,interface_rarity_retake)
from .installation import command
from .full_cast import effective_voice
from .planner import count_words,SMALL,TENS,COUNT_RE
from .speech_compare import (POLICY,comparison_session,comparison_tokens,quantities,negations,mathematical_disagreement,
                             mathematical_markers,notation_observation,unit_sites,residual_edits)


def tokens(s):
    from .linguistic import safe_unicode
    return re.findall(r"[\w]+(?:[.'’][\w]+)*",safe_unicode(s).lower().replace('’',"'"))
def distance(a,b):
    prev=list(range(len(b)+1))
    for i,x in enumerate(a,1):
        row=[i]
        for k,y in enumerate(b,1): row.append(min(row[-1]+1,prev[k]+1,prev[k-1]+(x!=y)))
        prev=row
    return prev[-1]

def missing_final_clause(expected,observed):
    """Flag an ASR ending at an earlier authored clause, even below 20% WER.

    This is uncertain recognizer evidence, never an automatic listening verdict.
    Require a close prefix match and a whole missing tail of at least four words.
    """
    ref=comparison_tokens(expected);hyp=comparison_tokens(observed)
    for match in re.finditer(r'[.!?;:,]\s+',expected):
        prefix=comparison_tokens(expected[:match.end()]);tail=comparison_tokens(expected[match.end():])
        if len(prefix)<12 or len(tail)<4 or len(hyp)>len(prefix)+1:continue
        long_sentence=len(tail)>16
        if long_sentence and match[0][0] not in '.!?':continue
        tolerance=.12 if long_sentence else .06
        if distance(prefix,hyp)>max(1,int(len(prefix)*tolerance)):continue
        # Longer losses need a strongly recovered ending of the earlier
        # sentence. This permits a few unrelated ASR substitutions upstream.
        if long_sentence and distance(prefix[-6:],hyp[-6:])>1:continue
        n=min(6,len(tail),len(hyp))
        if n>=4 and distance(tail[-n:],hyp[-n:])>=n-1:return True
    return False

def missing_final_words(expected,observed):
    """Locate a close source prefix cut inside a sentence, not only at clauses.

    A short exact prefix or an authored opening boundary can identify a cutoff;
    noisy prefix alignments still require twelve recovered words.
    A recovered authored ending or repeated ending abstains. Like other ASR
    findings this is a review lead; bounded retakes require a second observer.
    """
    heard=comparison_tokens(observed)
    return (final_word_cut(comparison_tokens(expected),heard) is not None
            or opening_boundary_cut(expected,heard) is not None)


def opening_boundary_cut(expected, heard):
    """Bind a short exact prefix to a printed opening quote or bracket."""
    reference=comparison_tokens(expected)
    if len(heard)<4 or len(heard)>=len(reference) or reference[:len(heard)]!=heard:
        return None
    closing={'“':'”','‘':'’','"':'"',"'":"'",'(':')','[':']'}
    for match in re.finditer(r'''(?<!\w)[“‘"'(\[]''',expected):
        start=len(comparison_tokens(expected[:match.start()]))
        if start<=len(heard)<=start+2 and closing[match[0]] in expected[match.end():]:
            return len(heard)
    return None


def missing_short_final_word(expected, observed):
    """Find a missing final word after an otherwise exact short reading."""
    reference = comparison_tokens(expected)
    heard = comparison_tokens(notation_observation(expected, observed))
    return (3<=len(reference)<=8 and heard==reference[:-1] and reference[-1].isalpha()
            and reference[-1] not in heard)


def final_word_cut(reference, heard):
    """Locate a recovered prefix even with up to two stray words at the cutoff."""
    if len(heard)<5 or len(reference)-len(heard)<4:
        return None
    # With a short exact prefix, compare equal-sized windows so a missing
    # ending can be distinguished from a repeated phrase.
    window = min(6, len(heard))
    if distance(reference[-window:], heard[-window:])<window-1:
        return None
    if reference[:len(heard)]==heard:
        return len(heard)
    if len(heard)<12:
        return None
    matches = []
    for noise in range(min(2,len(heard)-12)+1):
        observed = heard[:len(heard)-noise]
        for end in range(max(12,len(observed)-2),min(len(reference)-4,len(observed)+2)+1):
            prefix = reference[:end]
            if distance(prefix[-6:], observed[-6:])>1:
                continue
            errors = distance(prefix,observed)
            if errors==0:
                return end
            if errors<=max(1,int(end*.06)):
                matches.append((errors,noise,end))
    return min(matches)[2] if matches else None


def opening_word_cut(reference, heard):
    """Find an absent opening phrase with an otherwise exact recovered reading."""
    missing = len(reference)-len(heard)
    if missing>=1 and len(heard)>=5 and reference[missing:]==heard:
        return missing


INTERNAL_GAP_ANCHOR = 4


def content_gaps(expected,observed):
    """Review multiword internal losses bracketed by recovered source anchors."""
    ref=comparison_tokens(expected);hyp=comparison_tokens(observed)
    operations=SequenceMatcher(a=ref,b=hyp,autojunk=False).get_opcodes();gaps=[]
    for i,(tag,a,b,c,d) in enumerate(operations):
        if tag not in ('delete','replace') or b-a-(d-c)<3 or i==0 or i+1==len(operations):continue
        left,right=operations[i-1],operations[i+1]
        if (left[0]==right[0]=='equal' and left[2]-left[1]>=INTERNAL_GAP_ANCHOR
                and right[2]-right[1]>=INTERNAL_GAP_ANCHOR):
            gaps.append({'expected_token_range':[a,b],'observed_token_range':[c,d]})
    # Printed parentheses supply additional boundary evidence for a short
    # internal omission; both surrounding source phrases must survive exactly.
    for match in re.finditer(r'\([^()]*\)|\[[^\[\]]*\]',expected):
        start=len(comparison_tokens(expected[:match.start()]))
        end=start+len(comparison_tokens(match[0]))
        exact=hyp==ref[:start]+ref[end:]
        short_subject=(start==2 and len(ref)-end>=8 and len(hyp)==len(ref)-(end-start)
                       and distance(ref[:start],hyp[:start])<=1 and hyp[start:]==ref[end:])
        if (start>=2 and len(ref)-end>=3 and 1<=end-start<=12
                and (exact or short_subject)
                and not any(gap['expected_token_range']==[start,end] for gap in gaps)):
            gaps.append({'expected_token_range':[start,end],'observed_token_range':[start,start]})
    return gaps


def missing_measurement_instruction(expected,observed):
    """Catch a dropped measurement verb at an otherwise recovered boundary."""
    from .boundaries import sentence_spans
    starts=set()
    for sentence in sentence_spans(expected):
        words=comparison_tokens(sentence['text'])
        if words and words[0] in ('add','remove') and any(word.startswith('#') for word in words[1:4]):
            starts.add(len(comparison_tokens(expected[:sentence['start']])))
    if not starts:return False
    ref,hyp=comparison_tokens(expected),comparison_tokens(observed)
    alignment=SequenceMatcher(None,ref,hyp,autojunk=False).get_opcodes()
    for index,(action,start,end,_,_) in enumerate(alignment[:-1]):
        if action not in ('delete','replace') or start not in starts or end-start!=1:
            continue
        following=alignment[index+1]
        if following[0]=='equal' and following[2]-following[1]>=3 and (start==0 or alignment[index-1][0]=='equal'):
            return True
    return False

def negation_bindings(tokens):
    from collections import Counter
    words=[]; markers=Counter()
    for token in tokens:
        if token in ('not','never','no',"ain't"):markers[len(words),token]+=1
        else:words.append(token)
    return words,markers


def negation_contexts(text):
    return negation_bindings(comparison_tokens(text))[1]


def negation_sites(ref,hyp):
    """Align whole non-negative clauses before comparing marker positions."""
    ref_words,expected=negation_bindings(ref)
    hyp_words,observed=negation_bindings(hyp)
    alignment={}
    for a,b,length in SequenceMatcher(None,ref_words,hyp_words,autojunk=False).get_matching_blocks():
        alignment.update((b+i,a+i) for i in range(length))
    mapped=expected.copy();mapped.clear();uncertain=False
    for (index,token),count in observed.items():
        left=alignment.get(index-1)
        right=alignment.get(index)
        if right is not None and (left is None or left+1==right):mapped[right,token]+=count
        elif left is not None and right is None:mapped[left+1,token]+=count
        else:uncertain=True
    moved={('added',index,token) for index,token in mapped-expected}
    if not uncertain:moved.update(('missing',index,token) for index,token in expected-mapped)
    return moved

def misplaced_negation(expected,observed):
    ref,hyp=comparison_tokens(expected),comparison_tokens(observed)
    return bool(negations(ref) and negations(ref)==negations(hyp) and negation_sites(ref,hyp))

def reference_leakage(expected,observed,reference):
    ref=comparison_tokens(reference or '');target=comparison_tokens(expected);hyp=comparison_tokens(observed)
    wanted={tuple(target[i:i+7]) for i in range(len(target)-6)}
    reference_only={tuple(ref[i:i+7]) for i in range(len(ref)-6)}-wanted
    return any(tuple(hyp[i:i+7]) in reference_only for i in range(len(hyp)-6))

def missing_parenthetical_counts(expected,observed,protected=None):
    wanted=COUNT_RE.findall(expected) if protected is None else protected
    missing=[];hyp=tokens(observed);used=set()
    for value in wanted:
        spoken=count_words(int(value)) if value.isdigit() else value.lower()
        alternatives=[tokens(spoken)]
        if value.isdigit():alternatives.append(tokens(value))
        else:
            known={w:str(i) for i,w in enumerate(SMALL)}
            known.update({w:str(i*10) for i,w in enumerate(TENS) if w})
            if value.lower() in known:alternatives.append([known[value.lower()]])
        match=next((set(range(i,i+len(a))) for a in alternatives for i in range(len(hyp)-len(a)+1) if hyp[i:i+len(a)]==a and not used.intersection(range(i,i+len(a)))),None)
        if match is None:missing.append(value)
        else:used.update(match)
    return missing

WORD_ERROR_REVIEW = 'WER above 20%; inspect this passage for drops/insertions.'
RESIDUAL_WORD_REVIEW = 'ASR differs from the planned wording.'
QUANTITY_REVIEW = 'Quantity disagreement after comparing numbers by value.'
UNIT_REVIEW = 'A quantity is paired with a different unit or rate denominator; inspect the measurement.'
NEGATION_REVIEW = 'Negation disagreement between the plan and transcript.'
NEGATION_SCOPE_REVIEW = 'Negation is associated with different neighboring words; inspect its scope.'
MATH_REVIEW = 'Fraction, mathematical operator or physical-unit disagreement.'
MEANING_REVIEWS = {QUANTITY_REVIEW,UNIT_REVIEW,NEGATION_REVIEW,NEGATION_SCOPE_REVIEW,MATH_REVIEW}
GAP_REVIEW = 'ASR misses an internal source phrase between recovered anchors; inspect possible missing speech.'
MEASUREMENT_REVIEW = 'ASR loses the opening verb of a measurement instruction; inspect the sentence boundary.'
CLAUSE_REVIEW = 'ASR stops near an earlier clause boundary; inspect a possibly missing final clause.'
TAIL_REVIEW = 'ASR recovers a source prefix but misses its ending; inspect possible mid-sentence truncation.'
RETAKEN_ENDING_REVIEW = 'An independent speech check has yet to confirm the replacement ending.'
OPENING_REVIEW = 'ASR misses the opening words of the planned reading; inspect possible missing speech.'
RETAKEN_OPENING_REVIEW = 'An independent speech check has yet to confirm the replacement opening words.'
RETAKEN_COUNT_REVIEW = 'An independent speech check has yet to confirm the replacement count.'
RETAKEN_COPULA_REVIEW = 'An independent speech check has yet to confirm the replacement wording.'
RETAKEN_INTERFACE_RARITY_REVIEW = 'An independent speech check has yet to confirm the replacement grade or rarity.'
SOURCE_LOSS_REVIEWS = {GAP_REVIEW, MEASUREMENT_REVIEW, CLAUSE_REVIEW, TAIL_REVIEW, OPENING_REVIEW}


def structural_risk(row):
    """Look for a lost phrase, repetition or reversal at an aligned edit."""
    if row.get('word_boundary_only') or row.get('observation_warnings'):
        return None
    from .boundaries import sentence_parts
    reference = comparison_tokens(row['expected'])
    for edit in row.get('residual_word_edits', ()):
        planned, heard = edit['expected'], edit['observed']
        left, right = edit['expected_token_range']
        # An interior three-to-one substitution can be a contraction or
        # a joined name. Require a larger loss there than for a true gap.
        if not heard and (len(planned) >= 2 or not row['comparison_text'].strip()):
            return 'omission'
        if len(heard) == 1 and len(planned) >= 3:
            if len(planned) > 3 or right == len(reference):
                return 'omission'
            if any(comparison_tokens(s)==planned for s in sentence_parts(row['expected'])):
                return 'omission'
        if len(planned) <= 1 and len(heard) - len(planned) >= 3:
            return 'extra_audio'
        if not planned and heard:
            if (heard == reference[right:right+len(heard)]
                    or left >= len(heard) and heard == reference[left-len(heard):left]):
                return 'extra_audio'
        if len(planned) == len(heard) == 1:
            a, b = sorted((planned[0], heard[0]), key=len)
            if (len(a) >= 3 and b in ('un'+a, 'non'+a, 'dis'+a)
                    or {a, b} in ({'on', 'off'}, {'yes', 'no'}, {'before', 'after'}, {'more', 'less'})):
                return 'meaning'


def disputed_value(row):
    """An unrelated number elsewhere in a passage cannot validate an ASR guess."""
    from .spoken_forms import roman

    has_numbers = bool(row.get('comparison_quantities_expected'))
    edits = row.get('residual_word_edits')
    if not edits:
        return has_numbers
    for edit in edits:
        planned = edit['expected']
        if quantities(planned):
            return True
        values = quantities(edit['observed'])
        if not values:
            continue
        # Keep added numbers and wrong rank values. A decimal spelling
        # of the same rank is a diagnostic, with the literal edit intact.
        ranks = [str(rank) for word in planned if (rank := roman(word.upper()))]
        embedded = re.findall(r'\d+', ' '.join(planned))
        if has_numbers and (not planned or embedded and embedded != values):
            return True
        if ranks and ranks != [value.removeprefix('ordinal:') for value in values]:
            # Standalone I can be a pronoun. A printed multi-letter Roman
            # numeral disputed by a single value is stronger evidence.
            if has_numbers or (len(planned)==len(values)==1 and len(planned[0])>1
                               and re.search(r'\b'+re.escape(planned[0].upper())+r'\b',row['expected'])):
                return True
    return False


def classify_alert(row):
    """Keep weak evidence in the report without turning it into a listening task."""
    if row.get('listening_findings') or row.get('cast_name_dispute', {}).get('different_cast_name'):
        return
    flags = set(row['flags'])
    # A number inferred by the decoder from ordinary words is weak evidence
    # by itself. Keep changes to planned values and independent unit checks.
    if QUANTITY_REVIEW in flags and not disputed_value(row):
        flags.discard(QUANTITY_REVIEW)
    if flags - {WORD_ERROR_REVIEW, RESIDUAL_WORD_REVIEW, TAIL_REVIEW, OPENING_REVIEW}:
        return
    if risk := structural_risk(row):
        row['speech_risk'] = risk
    else:
        row['diagnostic_reasons'] = row['flags']
        row['flags'] = []


def previous_report(store,j):
    directory=store.path(j)
    reports=sorted((('diagnostic' not in path.name,int(match[1]),path)
                    for path in directory.glob('qa-*json')
                    if (match:=re.fullmatch(r'qa-(?:diagnostic-)?r([1-9]\d*)\.json',path.name))
                    and int(match[1])<=j['revision']), reverse=True)
    fallback=None
    for _,revision,path in reports:
        if path.is_symlink() or not path.is_file():
            continue
        try:
            report=loadjson(path)
            observer=report['observer']
            if report['job']==j['id'] and report['revision']==revision and isinstance(observer.get('model_files'),dict):
                if report['clips_checked']>=len(j['plan']['utterances']):
                    return report
                if fallback is None:
                    fallback=report
        except (OSError,ValueError,KeyError,TypeError,AttributeError):
            continue
    if fallback is not None:
        return fallback
    raise Error('qa_no_observations','There is no saved verifier report to recheck.',
                'Check the existing recordings first.\n'+command(store.root,'qa',j['id'],'--all','--require-review'))


def replacement_observer(report):
    """Replay only a verifier identified by the replacement-stage evidence."""
    if isinstance(report.get('replacement_observer'),dict):
        return report['replacement_observer']
    # Older reports stored a subset of kind-specific profiles. A different
    # stage's profile is usable only if the confirmation names its hash.
    witnessed = {result['observer_sha256'] for row in report.get('rows',())
                 for name,result in row.items() if name.startswith('replacement_')
                 and name.endswith('_confirmation') and isinstance(result,dict)
                 and isinstance(result.get('observer_sha256'),str)}
    candidates = {key(value):value for name,value in report.items()
                  if name.endswith('_observer') and isinstance(value,dict)
                  and (key(value) in witnessed if witnessed else name.startswith('replacement_'))}
    if len(candidates)==1 and len(witnessed)<=1:
        return next(iter(candidates.values()))


def reading_identity(job, utterance, *, legacy=False):
    values = [job['document']['source_sha256'],utterance['sources'],utterance['text']]
    if not legacy:
        if parts:=utterance.get('source_parts') or utterance.get('cast',{}).get('reading_parts') or utterance.get('reading_parts'):
            values.append(parts)
        else:
            values.extend([job['plan']['plan_sha256'],utterance['id']])
        if utterance.get('cast',{}).get('shared_dialogue'):
            values.append(utterance['cast']['speaker'])
    if reaction:=utterance.get('reaction'):
        values.append(reaction['source'])
    return key(values)


def reading_scope(unit):
    scope = {'source_parts':unit.get('source_parts',[]), 'planned_text':unit['text']}
    if unit.get('cast',{}).get('shared_dialogue'):
        scope['contributor']=unit['cast']['speaker']
    return scope


def bind_legacy_findings(job):
    """Upgrade only uniquely witnessed occurrences before a repair moves them."""
    for finding in job.get('listening_findings',()):
        if finding.get('status')!='open' or not finding.get('reading_sha256') or 'source_parts' in finding:
            continue
        candidates=[u for u in job['plan']['utterances']
                    if reading_identity(job,u,legacy=True)==finding['reading_sha256']]
        if len(candidates)==1:
            unit=candidates[0]
            finding.update(reading_scope(unit),reading_sha256=reading_identity(job,unit))


def reading_targets(job,finding):
    """Return all current uses and whether the printed span is accounted for."""
    units=job['plan']['utterances']
    original=finding.get('source_parts')
    if not original:
        matches=[u for u in units if finding['reading_sha256'] in (
            reading_identity(job,u),reading_identity(job,u,legacy=True))]
        return matches,bool(matches)
    targets=[]
    for unit in units:
        if finding.get('contributor') and unit.get('cast',{}).get('speaker')!=finding['contributor']:
            continue
        parts=unit.get('source_parts',())
        if parts==original and unit['sources']==finding['sources']:
            # A complete, rewritten occurrence can replace the reported script.
            if unit['text']!=finding['planned_text']:
                return [],True
            return [unit],True
        if any(a['block']==b['block'] and a['start']<b['end'] and b['start']<a['end']
               for a in original for b in parts):
            targets.append(unit)
    blocks={b['id']:b['source'] for b in job['document']['blocks']}
    for part in original:
        text=blocks.get(part['block'],'')
        cursor=part['start']
        for first,last in sorted((p['start'],p['end']) for u in targets for p in u['source_parts']
                                 if p['block']==part['block']):
            if first>=part['end']:
                break
            if first>cursor and text[cursor:first].strip():
                return targets,False
            cursor=max(cursor,last)
        if part['end']>len(text) or (cursor<part['end'] and text[cursor:part['end']].strip()):
            return targets,False
    return targets,bool(targets)


def recording_findings(job):
    """A replacement suspends a complaint only while the original take is absent."""
    from collections import defaultdict
    by_take=defaultdict(list)
    for finding in job.get('listening_findings',()):
        if (not finding.get('reading_sha256') and finding['status'] in ('open','superseded')
                and finding['source_sha256']==job['document']['source_sha256']):
            by_take[finding['clip_key'],finding['pcm_sha256']].append(finding)
    return by_take


def reopen(finding):
    if finding['status']=='superseded':
        finding.update(status='open',reopened_at=time.time())
        finding.pop('resolution',None)


def planned_reviews(store,job, *, reconcile=False):
    """Split warnings across coverage. An acceptance covers just the reviewed part."""
    from collections import defaultdict
    pending=defaultdict(list)
    unattached=[]
    for finding in job.get('listening_findings',()):
        if finding['status'] not in ('open','superseded') or not finding.get('reading_sha256'):
            continue
        if finding['source_sha256']!=job['document']['source_sha256']:
            if finding['status']=='open':
                unattached.append(finding)
            continue
        targets,complete=reading_targets(job,finding)
        if finding['status']=='superseded' and not targets:
            continue
        if not complete:
            unattached.append(finding)
        elif not targets and reconcile:
            finding.update(status='superseded',resolution='The reported script was replaced.',superseded_at=time.time())
        for unit in targets:
            resolved = finding.get('resolved_readings', ())
            if resolved and job.get('voice') and job.get('backend'):
                reading = reading_identity(job,unit)
                matches = [row for row in resolved if row['reading_sha256']==reading]
                if matches:
                    clip = clip_key(unit,job)
                    receipt = valid_take(store,job,unit,clip)
                    if receipt and any((row['clip_key'],row['pcm_sha256'])==(clip,receipt['sha256']) for row in matches):
                        continue
            pending[unit['id']].append(finding)
    return pending,unattached


def retaken_boundary_checks(job):
    attempts = {}
    for entry in job.get('automatic_retakes',()):
        if 'seed' not in entry:
            continue
        if {'opening_loss','short_opening_loss'}.intersection(entry.get('reasons',())):
            attempts[entry['identity'],entry['seed']] = ('replacement_opening_confirmation', RETAKEN_OPENING_REVIEW)
        elif ('short_ending_loss' in entry.get('reasons',())
              or 'terminal_endings' in (entry.get('word_disagreement') or {})):
            attempts[entry['identity'],entry['seed']] = ('replacement_ending_confirmation', RETAKEN_ENDING_REVIEW)
    return attempts


def boundary_confirmation(job, unit, attempts):
    if counted_beat_retake(job,unit):
        return 'replacement_count_confirmation', RETAKEN_COUNT_REVIEW
    if copula_retake(job,unit):
        return 'replacement_copula_confirmation', RETAKEN_COPULA_REVIEW
    if interface_rarity_retake(job,unit):
        return 'replacement_interface_rarity_confirmation', RETAKEN_INTERFACE_RARITY_REVIEW
    attempt = attempts.get((take_selection(unit),unit.get('seed',42)))
    if not attempt and quote_retake(job,unit):
        return 'replacement_ending_confirmation', RETAKEN_ENDING_REVIEW
    return attempt


def check_retaken_boundaries(store,job,utterances,rows,roles,primary,python,model,saved,recheck):
    from .qa_cache import model_fingerprint, observe_subset, reading
    from .speech_text import COPULA_RETAKE_FIELD, COUNT_RETAKE_FIELD, INTERFACE_RARITY_RETAKE_FIELD, QUOTE_RETAKE_FIELDS

    attempts = retaken_boundary_checks(job)
    if not attempts and not any(any(field in row for field in (
            *QUOTE_RETAKE_FIELDS,COUNT_RETAKE_FIELD,COPULA_RETAKE_FIELD,INTERFACE_RARITY_RETAKE_FIELD))
                                for row in job.get('automatic_retakes',())):
        return None
    candidates = []
    for unit,row in zip(utterances,rows):
        if row['flags']:
            continue
        if attempt := boundary_confirmation(job,unit,attempts):
            candidates.append((unit,row,attempt))
    targets = [(unit,row) for unit,row,_ in candidates]
    identity, observed = observe_subset(store,job,targets,python,model,{model_fingerprint(primary)},
                                        label='Speech QA replacement boundaries',saved=saved,recheck=recheck,
                                        stage='replacement_boundaries')
    for unit,row,(field,flag) in candidates:
        raw = observed.get(unit['id'])
        result = reading(unit,row,raw,roles,identity) if raw is not None else None
        row[field] = result
        if (row['observation_warnings'] or comparison_tokens(row['comparison_text'])!=comparison_tokens(unit['text'])
                or not result or not result['matches_reading']):
            row['flags'].append(flag)
    return identity


@job_scope
@comparison_session()
def check(store,jid,python,model,all_clips=False,require_review=False,*,recheck=False,second_model=None,all_differences=False):
    with store.lock():
        j=store.get(jid); utterances=j['plan']['utterances']
        from . import passage_audition, performance

        passage_audition.restore_job(store,j)
        from .cast_name_qa import check_spellings, name_roles
        from .chapter_spelling import (body_compound_observation, body_spellings, check_spelling_variants,
                                       compound_observation, joined_title_spellings, title_spellings)
        from .display_speech_qa import check_statuses, display_sources, transition_observation
        from .qa_title_notation import title_number_observation, title_numbers
        roles = name_roles(j)
        chapter_spellings = title_spellings(j)
        story_spellings = body_spellings(j,chapter_spellings)
        title_joins = joined_title_spellings(j,chapter_spellings)
        # Source-bound title/name alternatives keep their existing independent
        # readback route. Generic word joining cannot override that evidence.
        protected_compounds = set(story_spellings[0]) | {
            word for _,names in chapter_spellings[0].values() for word in names}
        displays = display_sources(j)
        checklists={b['id'] for b in j['document']['blocks'] if b.get('locator',{}).get('checklist')}
        if recheck: require_review=True
        if require_review: all_clips=True
        listening_keys={r['clip_key'] for r in j.get('listening_findings',[]) if r['status'] in ('open','superseded')}
        if not all_clips: utterances=[u for i,u in enumerate(utterances) if i in (0,len(utterances)-1) or re.search(r'\d|\bnot\b|\bnever\b|--',u['text']) or mathematical_markers(u['text']) or clip_key(u,j) in listening_keys]
        if not utterances: raise Error('qa_empty','No eligible speech passages.')
        title_ranks = title_numbers(j['document'],utterances)
        from .qa_cache import audible_text, observe, write_verification_progress
        historical_challengers={}
        saved_name_observer=None
        saved_name_challenger=None
        saved_retake_observer=None
        saved_word_observer=None
        saved_status_observer=None
        saved_body_observer=None
        saved_rank_observer=None
        saved_gap_observer=None
        saved_word_timing = {}
        timing_history = {}
        previous = None
        if require_review:
            try:
                previous = previous_report(store,j)
            except Error as error:
                if recheck or error.code!='qa_no_observations':
                    raise
        if previous:
            saved_word_timing = previous.get('word_timing_observers') or {}
            earlier_groups = previous.get('word_timing_observer_history') or ()
            for group in (*earlier_groups,saved_word_timing):
                if (isinstance(group,dict) and isinstance(group.get('second'),dict)
                        and all(isinstance(group[name],dict) for name in ('first','coarse') if name in group)):
                    timing_history[key(group)] = group
        if recheck:
            saved_name_observer=previous.get('cast_name_observer')
            saved_name_challenger=previous.get('cast_name_challenger')
            saved_retake_observer=replacement_observer(previous)
            saved_word_observer=previous.get('word_site_observer') or saved_name_observer or saved_retake_observer
            saved_status_observer=previous.get('display_status_observer') or saved_word_observer
            saved_body_observer=previous.get('body_spelling_observer') or saved_word_observer
            saved_rank_observer=previous.get('roman_rank_observer') or saved_word_observer
            saved_gap_observer=previous.get('internal_gap_observer') or saved_word_observer
            observations,observer,checkpoint=observe(store,j,utterances,None,None,saved_observer=previous['observer'],
                                                      saved_rows=previous['rows'])
            historical_challengers={(row['utterance'],row['pcm_sha256']):row['challenger_observation']
                                    for row in previous['rows'] if 'challenger_observation' in row}
        else:
            observations,observer,checkpoint=observe(store,j,utterances,python,model)
        write_verification_progress(store,j,'comparing')
        by_take=recording_findings(j)
        bind_legacy_findings(j)
        planned,unattached=planned_reviews(store,j,reconcile=require_review)
        rows=[]; errors=0; words=0;raw_errors=0;raw_words=0
        for u,row in zip(utterances,observations):
            if row['utterance']!=u['id']: raise Error('asr_contract','ASR returned an unexpected utterance identity.')
            literal_ref=tokens(u['text']);literal_hyp=tokens(row['text']);literal_edits=distance(literal_ref,literal_hyp);raw_errors+=literal_edits;raw_words+=len(literal_ref)
            plausible=[s for s in row['segments'] if s['start']<row['audio_seconds']+.1]
            observed=audible_text(row,row['audio_seconds'])
            lexical = performance.lexical_observation(u,observed)
            rank_evidence, brief_negation = {}, {}
            if ranks := title_ranks.get(u['id']):
                compared, resolved = title_number_observation(lexical,ranks)
                if resolved:
                    rank_evidence.update(observed_rank_text=lexical,printed_title_ranks=resolved)
                lexical = compared
            comparison_text=notation_observation(u['text'],lexical,name_roles=roles,rank_evidence=rank_evidence,
                                                 brief_negation_evidence=brief_negation,
                                                 protected_compounds=protected_compounds)
            comparison_text,chapter_spelling=compound_observation(u,comparison_text,chapter_spellings)
            comparison_text,body_spelling=body_compound_observation(u,comparison_text,story_spellings)
            comparison_text,display_transition=transition_observation(u,comparison_text,displays)
            sound=performance.authored_sound_observation(u,observed,comparison_text)
            ref=comparison_tokens(u['text']);hyp=comparison_tokens(comparison_text);edits=distance(ref,hyp);errors+=edits;words+=len(ref)
            expected_numbers=re.findall(r'(?<!\w)[+-]?\d+(?:[.,]\d+)*',u['text']); observed_numbers=re.findall(r'(?<!\w)[+-]?\d+(?:[.,]\d+)*',row['text'])
            flags=[]
            take=(clip_key(u,j),row['pcm_sha256'])
            findings=by_take.get(take,[])+planned.get(u['id'],[])
            if require_review:
                for finding in findings:
                    reopen(finding)
            flags.extend('Listening finding: '+r['reason'] for r in findings)
            if not sound and performance.label_spoken(u,literal_ref,tokens(comparison_text)):
                flags.append('ASR reports the intended sound label as extra speech.')
            elif not sound and performance.extra_event_words(u,comparison_text):
                flags.append('ASR reports unplanned words at the authored sound.')
            if quantities(ref)!=quantities(hyp):flags.append(QUANTITY_REVIEW)
            if unit_sites(ref,hyp):flags.append(UNIT_REVIEW)
            if negations(ref)!=negations(hyp):flags.append(NEGATION_REVIEW)
            if misplaced_negation(u['text'],comparison_text):flags.append(NEGATION_SCOPE_REVIEW)
            gaps=content_gaps(u['text'],comparison_text)
            if gaps:flags.append(GAP_REVIEW)
            if missing_measurement_instruction(u['text'],comparison_text):flags.append(MEASUREMENT_REVIEW)
            if not sound and opening_word_cut(ref,hyp) is not None:flags.append(OPENING_REVIEW)
            if reference_leakage(u['text'],comparison_text,(effective_voice(j,u) or {}).get('transcript')):flags.append('ASR contains a reference-only phrase; inspect possible conditioning-audio leakage.')
            if checklists.intersection(u['sources']) and (
                    [t for t in ref if t in ('checked','unchecked')]!=[t for t in hyp if t in ('checked','unchecked')]):
                flags.append('Checklist status disagreement.')
            if mathematical_disagreement(u['text'],comparison_text):flags.append(MATH_REVIEW)
            if u.get('reaction') and hyp:
                flags.append('ASR reports extra words in a planned wordless reaction.')
            elif not sound and edits/max(1,len(ref))>.2: flags.append(WORD_ERROR_REVIEW)
            if missing_final_clause(u['text'],comparison_text):flags.append(CLAUSE_REVIEW)
            if missing_final_words(u['text'],comparison_text):flags.append(TAIL_REVIEW)
            missing_counts=missing_parenthetical_counts(u['text'],comparison_text,u.get('protected_counts'))
            if missing_counts:flags.append('Parenthetical count not recovered by ASR; inspect the source and take: '+', '.join(missing_counts))
            residual = residual_edits(ref,hyp) if edits and not sound else []
            if residual and not flags:
                flags.append(RESIDUAL_WORD_REVIEW)
            warnings=[]
            if sound and sound['status']=='ambiguous_vocalization':
                warnings.append('The words match around an authored sound. The recognizer cannot determine whether the extra tokens were spoken or vocalized.')
            if any(s['start']>row['audio_seconds']+.1 or s['end']>row['audio_seconds']+1 for s in row['segments']):warnings.append('ASR timestamps extend beyond the physical clip; transcript tail is unreliable. Check recognition before changing the audio.')
            retake_action=(command(store.root,'show',jid,'--content') if any(f.get('reading_sha256') for f in findings)
                           else command(store.root,'repair',jid,'--retake',u['id']))
            rows.append({**row,'expected':u['text'],'source_blocks':u['sources'],'listening_findings':findings,'comparison_text':comparison_text,'ASR_segments_wholly_after_audio':len(row['segments'])-len(plausible),'word_errors':edits,'reference_words':len(ref),'wer':edits/max(1,len(ref)),'raw_word_errors':literal_edits,'raw_reference_words':len(literal_ref),'raw_wer':literal_edits/max(1,len(literal_ref)),'comparison_quantities_expected':quantities(ref),'comparison_quantities_observed':quantities(hyp),'expected_numbers':expected_numbers,'asr_numbers':observed_numbers,'missing_parenthetical_counts':missing_counts,'observation_warnings':warnings,'flags':flags,'retake_action':retake_action})
            if challenger:=historical_challengers.get((u['id'],row['pcm_sha256'])):
                compared = performance.lexical_observation(u,challenger['text'])
                compared,_ = title_number_observation(compared,title_ranks.get(u['id'],()))
                compared = notation_observation(u['text'],compared,protected_compounds=protected_compounds)
                compared,_=compound_observation(u,compared,chapter_spellings)
                compared,_=body_compound_observation(u,compared,story_spellings)
                compared,_=transition_observation(u,compared,displays)
                other=comparison_tokens(compared)
                rows[-1]['challenger_observation']={**challenger,'comparison_text':compared,
                                                   'word_edits':distance(ref,other),'agrees_with_primary':other==hyp}
            if residual:
                rows[-1]['residual_word_edits'] = residual
                # Spaces alone do not establish a bad recording. Stress can
                # still change the meaning. Retain both readings for diagnosis.
                if (flags in ([RESIDUAL_WORD_REVIEW], [WORD_ERROR_REVIEW]) and not warnings
                        and all(''.join(e['expected']).isalpha()
                                and ''.join(e['expected'])==''.join(e['observed']) for e in residual)):
                    rows[-1]['word_boundary_only'] = True
            if chapter_spelling:
                rows[-1]['chapter_spelling_resolution'] = chapter_spelling
            if body_spelling:
                rows[-1]['body_spelling_resolution'] = body_spelling
            if display_transition:
                rows[-1]['display_transition_resolution'] = display_transition
            if rank_evidence:
                rows[-1]['roman_rank_observation'] = rank_evidence
            if brief_negation:
                rows[-1]['brief_negation_observation'] = brief_negation
            if event:=(u.get('performance') or {}).get('event'):
                rows[-1]['expected_intentional_event']={k:event[k] for k in ('kind','position')}
            if reaction:=u.get('reaction'):
                rows[-1]['expected_intentional_event']={'kind':reaction['kind'],'position':'after',
                                                       'utterance':reaction['after'],'speaker':reaction['speaker']}
            if sound:
                rows[-1]['authored_sound_observation']=sound
        disputes = [(u, row) for u, row in zip(utterances, rows)
                    if row['flags'] in ([RESIDUAL_WORD_REVIEW], [WORD_ERROR_REVIEW])]
        # Broad word and spelling readbacks belong to an explicit diagnostic pass.
        # Keep source-bound name detection, which can identify a different actor.
        status_observer = check_statuses(store,j,disputes,displays,observer,python,second_model,
                                        saved=saved_status_observer,recheck=recheck) if require_review and all_differences else None
        body_observer = check_spelling_variants(
            store,j,[(u,row) for u,row in disputes if 'display_status_resolution' not in row],
            story_spellings,title_joins,roles,observer,python,second_model,saved=saved_body_observer,recheck=recheck
        ) if require_review and all_differences else None
        for _, row in disputes:
            if any(field in row for field in ('display_status_resolution','body_spelling_resolution',
                                              'joined_title_spelling_resolution','joined_marked_name_spelling_resolution')):
                errors -= row['word_errors']
                row.update(flags=[], word_errors=0, wer=0)
                row.pop('residual_word_edits', None)
        disputes = [(u,row) for u,row in disputes if row['flags']]
        name_observer,name_challenger = check_spellings(
            store,j,disputes,roles,observer,python,second_model if all_differences else None,
            saved_observer=saved_name_observer if all_differences else None,
            saved_challenger=saved_name_challenger,recheck=recheck)
        for _, row in disputes:
            if 'cast_name_resolution' in row:
                errors -= row['word_errors']
                row.update(flags=[], word_errors=0, wer=0)
                row['cast_name_resolution']['original_comparison_text'] = row['comparison_text']
                row['comparison_text'] = row['expected']
                row.pop('residual_word_edits', None)
        if not all_differences:
            disputes = []
        retake_observer = check_retaken_boundaries(store,j,utterances,rows,roles,observer,python,second_model,
                                                  saved_retake_observer,recheck) if require_review else None
        word_observer = None
        rank_observer = None
        gap_observer = None
        meaning_observers = []
        timing_observers = {}
        if require_review:
            from . import qa_word_timing
            from .qa_word_corroboration import check_internal_gaps, check_meaning, check_notation_confirmations, check_words

            word_observer = check_words(store,j,disputes,roles,observer,python,second_model,
                                        saved=saved_word_observer,recheck=recheck) if all_differences else None
            for group in timing_history.values():
                remaining = [(u,row) for u,row in disputes if 'word_timing_resolution' not in row]
                qa_word_timing.check_words(store,j,remaining,roles,observer,None,None,group.get('coarse'),
                                           saved=group,recheck=True,compound_spellings=story_spellings)
            timing_observers = saved_word_timing
            if not recheck and disputes:
                remaining = [(u,row) for u,row in disputes if 'word_timing_resolution' not in row]
                latest = qa_word_timing.check_words(
                    store,j,remaining,roles,observer,python,second_model,word_observer or name_observer,
                    saved={},recheck=False,compound_spellings=story_spellings)
                if latest.get('second') or not timing_observers:
                    timing_observers = latest
            for _,row in disputes:
                if 'word_timing_resolution' in row:
                    errors -= row['word_errors']
                    row.update(flags=[],word_errors=0,wer=0,comparison_text=row['expected'])
                    row.pop('residual_word_edits',None)
            notation_targets = [(u,row) for u,row in zip(utterances,rows,strict=True)
                                if (row.get('roman_rank_observation') or row.get('brief_negation_observation'))
                                and not row['flags']]
            rank_observer = check_notation_confirmations(store,j,notation_targets,roles,observer,python,second_model,
                                                         saved=saved_rank_observer,recheck=recheck)
            gap_observer = check_internal_gaps(store,j,zip(utterances,rows,strict=True),roles,observer,
                                               python,second_model,saved=saved_gap_observer,recheck=recheck)
            errors += sum(row['word_errors']-row['internal_gap_resolution']['original_word_errors']
                          for row in rows if 'internal_gap_resolution' in row)
        for unit,row in zip(utterances,rows,strict=True):
            if (j.get('word_edit_acceptances') and row['flags']
                    and set(row['flags'])<={RESIDUAL_WORD_REVIEW,WORD_ERROR_REVIEW}):
                pending = unaccepted_word_edits(j,unit,row['pcm_sha256'],row.get('residual_word_edits',[]))
                if not pending and row.get('residual_word_edits'):
                    row['flags'] = []
                    row['word_edit_listening_accepted'] = True
            if row['flags'] and not all_differences:
                classify_alert(row)
        if require_review:
            saved = (previous or {}).get('meaning_observers',())
            meaning_observers = check_meaning(
                store,j,zip(utterances,rows,strict=True),roles,observer,python,second_model,
                saved=saved or (saved_word_observer or saved_gap_observer,),recheck=recheck,
                advisory=not all_differences)
            for row in rows:
                if 'meaning_readback_resolution' in row:
                    errors -= row['word_errors']
                    row.update(flags=[],word_errors=0,wer=0,comparison_text=row['expected'])
                    row.pop('residual_word_edits',None)
        report={'schema_version':1,'job':jid,'revision':j['revision'],'plan_sha256':j['plan']['plan_sha256'],'asr_model_files':observer['model_files'],'observer':observer,'observation_checkpoints':checkpoint,'comparison_policy':POLICY,'device':'cpu','compute_type':'int8','prompt':None,'clips_checked':len(rows),'reference_words':words,'word_errors':errors,'wer':errors/max(1,words),'raw_reference_words':raw_words,'raw_word_errors':raw_errors,'raw_wer':raw_errors/max(1,raw_words),'flagged_passages':sum(bool(r['flags']) for r in rows),'disposition':'Speech alerts are advisory. The report retains ordinary differences. A matching transcript cannot resolve a listener finding.','rows':rows}
        if name_observer is not None:
            report['cast_name_observer'] = name_observer
        if name_challenger is not None:
            report['cast_name_challenger'] = name_challenger
        report['diagnostic_passages'] = sum(bool(r.get('diagnostic_reasons')) for r in rows)
        report['all_differences'] = all_differences
        if word_observer is not None:
            report['word_site_observer'] = word_observer
            report['word_site_resolved_passages'] = sum('word_site_resolution' in row for row in rows)
        if timing_observers:
            report['word_timing_observers'] = timing_observers
        if earlier := [group for fingerprint,group in timing_history.items() if fingerprint!=key(timing_observers)]:
            report['word_timing_observer_history'] = earlier
        if timing_observers or timing_history:
            report['word_timing_resolved_passages'] = sum('word_timing_resolution' in row for row in rows)
        if rank_observer is not None:
            report['roman_rank_observer'] = rank_observer
        if gap_observer is not None:
            report['internal_gap_observer'] = gap_observer
        if meaning_observers:
            report['meaning_observers'] = meaning_observers
            report['meaning_resolved_passages'] = sum('meaning_readback_resolution' in row for row in rows)
        if status_observer is not None:
            report['display_status_observer'] = status_observer
        if body_observer is not None:
            report['body_spelling_observer'] = body_observer
        if retake_observer or saved_retake_observer:
            report['replacement_observer'] = retake_observer or saved_retake_observer
        report['purpose'] = 'publication' if require_review else 'diagnostic'
        report['primary_profile']=observer.get('profile','whisper')
        report['device']=observer.get('device','cpu')
        report['compute_type']=observer.get('compute_type','int8')
        if require_review and not recheck and report['primary_profile']!='fluid-int8':
            from .asr_fluid import screen
            from .checks_setup import configured
            if (configured(store) or {}).get('requested_profile')!='whisper':
                write_verification_progress(store,j,'speech_diagnostic')
                if diagnostic:=screen(store,j,rows):
                    report['speech_diagnostic']=diagnostic
        dest=store.path(j)/f'qa-r{j["revision"]}.json'
        write_verification_progress(store,j,'finalizing')
        if not require_review:
            dest=store.path(j)/f'qa-diagnostic-r{j["revision"]}.json'
            writejson(dest,report)
        if require_review:
            current={(clip_key(u,j),r['pcm_sha256']) for u,r in zip(utterances,rows)}
            for finding in j.get('listening_findings',[]):
                if finding['status']=='open' and (finding['clip_key'],finding['pcm_sha256']) not in current and not finding.get('reading_sha256'):
                    finding.update(status='superseded',resolution='The reported reading or recording has been replaced. Replacement audio requires its own check.',superseded_at=time.time())
            accepted={(r['clip_key'],r.get('pcm_sha256')) for r in j.get('audio_acceptances',[]) if r['source_sha256']==j['document']['source_sha256']}
            by_id={u['id']:u for u in utterances}
            observed_signature=key(sorted({(clip_key(by_id[r['utterance']],j),r['pcm_sha256'],r['audio_samples']) for r in rows}))
            if observed_signature!=take_signature(store,j):raise Error('qa_clip_changed','PCM changed during speech QA.','Repeat QA on the current verified takes.')
            j['audio_gate']=True
            j['audio_gate_checked_plan']=j['plan']['plan_sha256']
            j['audio_gate_checked_takes']=observed_signature
            report['takes_sha256']=observed_signature
            j['audio_gate_checked_comparison_policy']=POLICY
            j['audio_review']=[{'utterance':r['utterance'],'clip_key':clip_key(by_id[r['utterance']],j),'pcm_sha256':r['pcm_sha256'],'sources':by_id[r['utterance']]['sources'],'flags':r['flags'],'report':str(dest),
                                **({'kind':'planned_reading','reading_sha256':reading_identity(j,by_id[r['utterance']])}
                                   if any(f.get('kind')=='planned_reading' for f in r['listening_findings']) else {}),
                                **({'residual_word_edits':r['residual_word_edits']} if r.get('residual_word_edits') else {})}
                               for r in rows if r['flags'] and (r['listening_findings']
                                   or (clip_key(by_id[r['utterance']],j),r['pcm_sha256']) not in accepted)]
            j['unmapped_readings']=[{'utterance':f['utterance'],'reason':f['reason'],'sources':f['sources']}
                                    for f in unattached]
            if unattached:
                report['unmapped_readings']=j['unmapped_readings']
            # Publication requires a complete check of the current recordings.
            # Neither this binding nor an advisory alert is a listener acceptance.
            clean = not j['audio_review'] and not unattached
            j['audio_gate_approved_plan']=j['plan']['plan_sha256'] if clean else None
            j['audio_gate_approved_takes']=observed_signature if clean else None
            j['audio_gate_approved_comparison_policy']=POLICY if clean else None
            j['error']=None
            j['status']='needs_review' if j['plan']['issues'] else ('ready' if verify_publication(final_path(j),j) else 'queued')
            writejson(dest,report)
            store.save(j)
        phase = 'report_complete'
        if require_review:
            phase = 'checks_complete'
        write_verification_progress(store,j,phase)
        result={'schema_version':1,'status':j['status'],'job':jid,'clips_checked':len(rows),'wer':report['wer'],'flagged_passages':report['flagged_passages'],'report':str(dest),'primary_profile':report['primary_profile'],'device':report['device'],'prompt':None,'planned_output':str(final_path(j)/'book.m4b'),'observation_checkpoints':checkpoint}
        result['diagnostic_passages']=report['diagnostic_passages']
        if require_review and (j.get('audio_review') or unattached):
            result['review']=command(store.root,'review',jid,'--serve')
        if require_review and j['plan']['issues']:
            result.update(message='The speech check finished. Source passages still need review.',
                          action=command(store.root,'status',jid))
        elif j['status']!='ready':
            result.update(message='The speech check finished. This command does not write the audiobook.',
                          action=command(store.root,'resume',jid))
        return result


def exact_take(identity,k,receipt):
    if identity is not None and (identity[0] not in (None,k) or identity[1]!=receipt['sha256']):
        raise Error('review_changed','This recording changed since you opened the review. Reload and listen to the current take.')


def unaccepted_word_edits(job,unit,pcm,edits):
    """Apply sampled listening only to the recorded word site in the same take."""
    clip = clip_key(unit,job)
    reading = reading_identity(job,unit)
    accepted = {key(row['edit']) for row in job.get('word_edit_acceptances',())
                if (row['clip_key'],row['pcm_sha256'],row['reading_sha256'],row['source_sha256'])==
                (clip,pcm,reading,job['document']['source_sha256'])}
    return [edit for edit in edits if key(edit) not in accepted]


def _accept_review(store,j,utterance,reason,expected_take=None):
    jid=j['id']
    if j.get('audio_gate_checked_plan')!=j['plan']['plan_sha256']: raise Error('review_changed','The plan changed since the last complete required QA pass.',command(store.root,'qa',jid,'--all','--require-review'))
    if j.get('speech_contract',1)>=2 and j.get('audio_gate_checked_comparison_policy')!=POLICY:raise Error('review_changed','The speech comparison policy changed since required QA.',command(store.root,'qa',jid,'--recheck'))
    if expected_take is None and j.get('audio_gate_checked_takes')!=take_signature(store,j):
        raise Error('review_changed','The physical takes changed since required QA.',
                    command(store.root,'qa',jid,'--all','--require-review'))
    u=next((u for u in j['plan']['utterances'] if u['id']==utterance),None)
    review=next((r for r in j.get('audio_review',[]) if r['utterance']==utterance),None)
    if not u or not review: raise Error('unknown_review','No pending speech review for that utterance.')
    k=clip_key(u,j)
    receipt=valid_take(store,j,u,k)
    if k!=review['clip_key'] or not receipt or review.get('pcm_sha256')!=receipt['sha256']: raise Error('review_changed','The reviewed take changed; run QA on the current plan before accepting it.')
    exact_take(expected_take,k,receipt)
    take=(k,receipt['sha256'])
    reading=reading_identity(j,u)
    planned,unattached=planned_reviews(store,j)
    remaining=[r for r in j['audio_review'] if (r['clip_key'],r.get('pcm_sha256'))!=take
               or r['utterance']!=utterance and (r['utterance'] in planned or r.get('kind')=='planned_reading')]
    # Browser decisions validate their one recording. Recheck the full set
    # before marking the entire set clear of alerts.
    if not j.get('audio_gate_checked_takes') or (expected_take is not None and not remaining
            and j['audio_gate_checked_takes']!=take_signature(store,j)):
        raise Error('review_changed','The physical takes changed since required QA.',
                    command(store.root,'qa',jid,'--all','--require-review'))
    j.setdefault('audio_acceptances',[]).append({
        'utterance':utterance, 'clip_key':k, 'pcm_sha256':receipt['sha256'],
        'source_sha256':j['document']['source_sha256'], 'plan_sha256':j['plan']['plan_sha256'],
        'reading_sha256':reading, 'speaker':u.get('cast',{}).get('speaker'),
        'reason':reason, 'at':time.time()})
    for finding in j.get('listening_findings',[]):
        if finding['status']!='open':
            continue
        if finding.get('reading_sha256'):
            if finding not in planned.get(utterance,()):
                continue
            finding.setdefault('resolved_readings',[]).append({
                'reading_sha256':reading,'clip_key':k,'pcm_sha256':receipt['sha256'],
                'utterance':utterance,'revision':j['revision'],'reason':reason,'resolved_at':time.time()})
            if finding in unattached or any(finding in rows for uid,rows in planned.items() if uid!=utterance):
                continue
        elif (finding['clip_key'],finding['pcm_sha256'])!=take:
            continue
        finding.update(status='accepted',resolution=reason,resolved_at=time.time())
    j['audio_review']=remaining
    if not remaining and not unattached:
        j['audio_gate_approved_plan']=j['plan']['plan_sha256']; j['error']=None
        j['audio_gate_approved_takes']=j['audio_gate_checked_takes']
        j['audio_gate_approved_comparison_policy']=POLICY
        j['status']='needs_review' if j['plan']['issues'] else ('ready' if verify_publication(final_path(j),j) else 'queued')


def accept(store,jid,utterance,reason,*,expect_revision=None,expected_take=None,include_summary=True):
    if not reason.strip(): raise Error('review_reason','Record what you checked before accepting a speech reading.')
    with store.lock():
        j=store.get(jid)
        check_revision(j,expect_revision)
        _accept_review(store,j,utterance,reason,expected_take)
        store.save(j)
        return summary(store,j) if include_summary else None


def accept_group(store,jid,group,reason,*,expect_revision=None,include_summary=True):
    """Accept reviewed word sites, releasing a passage after its last disagreement."""
    from .speech_review import snapshot
    if not reason.strip(): raise Error('review_reason','Record which samples you listened to and checked.')
    if expect_revision is None: raise Error('review_changed','Give the revision from the current grouped review.')
    with store.lock():
        j=store.get(jid)
        check_revision(j,expect_revision)
        selected=next((row for row in snapshot(store,j)['word_groups'] if row['id']==group),None)
        if selected is None: raise Error('review_changed','This mismatch group changed. Reload the review and check its current recordings.')
        units={u['id']:u for u in j['plan']['utterances']}
        pending={row['utterance']:row for row in j['audio_review']}
        for member in selected['members']:
            unit=units[member['utterance']]
            clip=clip_key(unit,j)
            receipt=valid_take(store,j,unit,clip)
            if (j.get('audio_gate_checked_plan')!=j['plan']['plan_sha256']
                    or j.get('audio_gate_checked_comparison_policy')!=POLICY or not receipt
                    or (clip,receipt['sha256'])!=(member['clip_key'],member['pcm_sha256'])):
                raise Error('review_changed','The reviewed words or recording changed. Recheck the current takes.')
            j.setdefault('word_edit_acceptances',[]).append({
                **member,'reading_sha256':reading_identity(j,unit),
                'source_sha256':j['document']['source_sha256'],'plan_sha256':j['plan']['plan_sha256'],
                'group':group,'reason':reason,'at':time.time()})
        for uid in dict.fromkeys(member['utterance'] for member in selected['members']):
            row=pending[uid]
            edits=unaccepted_word_edits(j,units[uid],row['pcm_sha256'],row['residual_word_edits'])
            if not edits and set(row['flags'])<={RESIDUAL_WORD_REVIEW,WORD_ERROR_REVIEW}:
                _accept_review(store,j,uid,reason,(row['clip_key'],row['pcm_sha256']))
        store.save(j)
        return summary(store,j) if include_summary else None


def flag(store,jid,utterance,reason,*,expect_revision=None,expected_take=None,
         kind='recording',include_summary=True):
    """Record human audio evidence independently of what ASR recognizes."""
    if not reason.strip():raise Error('review_reason','Record the problem and source/time context.')
    if kind not in ('recording','planned_reading'):
        raise Error('review_kind','Choose a recording or planned reading finding.')
    with store.lock():
        j=store.get(jid)
        check_revision(j,expect_revision)
        u=next((u for u in j['plan']['utterances'] if u['id']==utterance),None)
        if u is None:raise Error('unknown_utterance','Listening finding names no current source occurrence.')
        k=clip_key(u,j);receipt=valid_take(store,j,u,k)
        if not receipt:raise Error('review_missing_clip','A listening finding requires a committed verified take.')
        exact_take(expected_take,k,receipt)
        finding={'kind':kind,'utterance':utterance,'revision':j['revision'],'clip_key':k,'pcm_sha256':receipt['sha256'],'source_sha256':j['document']['source_sha256'],'sources':u['sources'],'reason':reason.strip(),'status':'open','created':time.time()}
        if kind=='planned_reading':
            finding.update(reading_scope(u),reading_sha256=reading_identity(j,u))
        j.setdefault('listening_findings',[]).append(finding)
        revoked=[r for r in j.get('audio_acceptances',[]) if r['clip_key']==k and r.get('pcm_sha256')==receipt['sha256']]
        if revoked:j.setdefault('revoked_audio_acceptances',[]).extend(revoked)
        j['audio_acceptances']=[r for r in j.get('audio_acceptances',[]) if r not in revoked]
        reading=reading_identity(j,u)
        planned,_=planned_reviews(store,j)
        related=planned.get(utterance,[])+[r for r in j['listening_findings'] if r['status']=='open'
                  and not r.get('reading_sha256') and (r['clip_key'],r['pcm_sha256'])==(k,receipt['sha256'])]
        pending={'utterance':utterance,'clip_key':k,'pcm_sha256':receipt['sha256'],'sources':u['sources'],
                 'flags':['Listening finding: '+r['reason'] for r in related],'report':'Recorded listening evidence'}
        if any(r.get('kind')=='planned_reading' for r in related):
            pending.update(kind='planned_reading',reading_sha256=reading)
        j['audio_review']=[r for r in j.get('audio_review',[]) if r['utterance']!=utterance]
        j['audio_review'].append(pending)
        j.update(audio_gate_approved_plan=None,audio_gate_approved_takes=None,audio_gate_approved_comparison_policy=None)
        store.save(j)
        return summary(store,j) if include_summary else None
