"""Interpret source-bound changes in delivery, leaving speaker identity and words fixed."""
from collections import defaultdict
import json
import re

from .cast_claims import enumeration
from .core import Error, digest, key


REVISION = 6
READABLE_REVISIONS = (1, 2, 3, 4, 5, REVISION)
FACETS = {'speech_behavior','embodiment','narrative_change','relationships','public_mask','wants_and_costs'}
SCOPES = {'event','temporary_state','narrative_phase'}
ACTIONS = {
    'warn':'Make the warning clear and immediate.',
    'appeal':'Make this a personal appeal.',
    'reassure':'Reassure the listener with steady, direct phrasing.',
    'challenge':'Put the challenge directly to the listener.',
    'confide':'Confide in the listener with personal, close delivery.',
    'deflect':'Let the answer turn away from the point being pressed.',
    'command':'Make the demand deliberate and decisive.',
    'explain':'Give the explanation an attentive, conversational rhythm.',
}
ACTION_DELIVERY = {
    'warn':(
        ('initiation','Start the warning promptly and give its point one clear stress.'),
        ('focus','Give the warning one clear point of emphasis.'),
    ),
    'reassure':(
        ('pace','Use a steady, connected rhythm as you reassure the listener. Let the last words land gently.'),
        ('cadence','Let the last words of the reassurance land gently.'),
    ),
}
CONFIDING_DIRECTION = 'Address the listener directly. Give one important word a small, clear emphasis.'
CONFIDING_SOURCE_FIT = 23
SCENE_AXES_SOURCE_FIT = 24
CHANGES = {
    'hesitant_start':('initiation','Begin with a slight hesitation, then speak the complete line in order.'),
    'blocked_start':('initiation','Let the first sound catch briefly, then speak every word clearly in order.'),
    'deliberate_pace':('pace','Proceed at a slower, more deliberate pace.'),
    'hurried_pace':('pace','Speak more quickly while keeping every word intelligible.'),
    'unsteady_pace':('pace','Let the pacing briefly falter while keeping the line intelligible.'),
    'hoarse_voice':('texture','Add audible hoarseness to the same voice.'),
    'husky_voice':('texture','Give the same voice a warm, breathy grain.'),
    'trembling_voice':('texture','Give the same voice a slight tremor.'),
    'strained_voice':('texture','Let the effort of speaking be audible in the same voice.'),
    'short_breath':('breath','Use short breaths at natural phrase boundaries.'),
    'quiet_projection':('projection','Keep the projection low and the words audible.'),
    'forceful_projection':('projection','Give the words stronger projection.'),
}
REPORT_CHANGES = {'hoarsely':'hoarse_voice','huskily':'husky_voice','tremulously':'trembling_voice',
                  'breathlessly':'short_breath','faintly':'quiet_projection'}
AXES = tuple(dict.fromkeys(axis for axis,_ in CHANGES.values()))
# Actions describe what the character is doing to the listener, apart from
# symptoms or recovery. A positive reporting cue can authorize a local action.
ACTION_WITNESS = {
    'warn':r'warn\w*|caution\w*',
    'appeal':r'plea\w*|begg?\w*|implor\w*|beseech\w*',
    'reassure':r'reassur\w*|comfort\w*|allay\w*',
    'challenge':r'challeng\w*|dar(?:e|ed|es|ing)',
    'confide':r'confid(?:e|ed|es|ing)',
    'deflect':r'deflect\w*|evad\w*|chang(?:ed|es|ing) the subject',
    'command':r'command\w*|order(?:ed|s|ing)|demand\w*',
    'explain':r'explain\w*|clarif\w*',
}
ACTION_REPORT = {
    'warn':r'\b(?:warn(?:s|ed)|caution(?:s|ed))\b',
    'reassure':r'\b(?:reassures?|reassured|comfort(?:s|ed))\b',
    'confide':r'\bconfid(?:e|es|ed)\b',
}
SCENE_ACTION_REPORT = {
    **ACTION_REPORT,
    'appeal':r'\b(?:beg(?:s|ged)?|plead(?:s|ed)?|pled|implor(?:e|es|ed)|beseech(?:es)?|besought)\b',
    'challenge':r'\b(?:challeng(?:e|es|ed)|dar(?:e|es|ed))\b',
    'deflect':r'\b(?:deflect(?:s|ed)?|evad(?:e|es|ed)|chang(?:e|es|ed) the subject)\b',
    'command':r'\b(?:command(?:s|ed)?|order(?:s|ed)?|demand(?:s|ed)?)\b',
    'explain':r'\b(?:explain(?:s|ed)?|clarif(?:y|ies|ied))\b',
}
REPORTED_DELIVERY = {
    'deliberate_pace':r'slowly|deliberately|at a (?:slow|deliberate) pace',
    'hurried_pace':r'quickly|hurriedly|rapidly|at a (?:fast|hurried|rapid) pace',
    'unsteady_pace':r'unsteadily|haltingly|at an unsteady pace',
    'quiet_projection':r'quietly|softly|faintly|in a (?:quiet|soft|faint) voice',
    'forceful_projection':r'loudly|forcefully|in a (?:loud|forceful) voice',
}
REPORTED_PHYSICAL_DELIVERY = {
    **REPORTED_DELIVERY,
    'short_breath':r'breathlessly|between short breaths',
    'hesitant_start':r'after a brief hesitation',
    'blocked_start':r'after a catch on the first word',
    'hoarse_voice':r'hoarsely|in a hoarse voice',
    'husky_voice':r'huskily|in a husky voice',
    'trembling_voice':r'tremulously|in a trembling voice',
    'strained_voice':r'in a strained voice',
}
REPORTED_LISTENER = r'(?:him|her|them|us|me|you|(?:the|a|an|his|her|their)\s+[\w’-]+)'
REPORTED_NAME = r'(?-i:[A-Z][\w’\x27-]*(?:\s+[A-Z][\w’\x27-]*){0,3})'
CONFIDING_LISTENER = (rf'(?:{REPORTED_LISTENER}|(?:in|to)\s+(?:{REPORTED_LISTENER}|'
                     rf'{REPORTED_NAME}))')
SCENE_LISTENERS = rf'(?:{REPORTED_LISTENER}|{REPORTED_NAME})'
REPORTED_SUBJECT = rf'(?:I|he|she|they|we|(?:the|a|an)\s+[\w’-]+|{REPORTED_NAME})'
UNPERFORMED_REPORT = re.compile(r"\bto\s*$|\b(?:did|does|would|could|will|can)n['’]t\b",re.I)
REPORT_AS_NOUN = re.compile(r'\b(?:the|a|an|his|her|their|our|my|your)\s*$',re.I)
RETURN_OF_SPEECH = re.compile(
    r"\b(?:voice|speech|speaking|words)\b[^.!?;]{0,75}\b"
    r"(?:unbroken|uninterrupted|fluent|steady)(?:\s+again|\s+once more)\b",re.I)
RETURN_TO_NORMAL = re.compile(
    r"\b(?:voice|speech|speaking)\b[^.!?;]{0,75}\b"
    r"(?:(?:back|returned)\s+to\s+normal|normal\s+again)\b",re.I)
NONRETURN = re.compile(r'\b(?:no|not|never|hardly|whether|if)\b',re.I)
UNCERTAIN_RETURN = re.compile(r'\b(?:imagined|hoped|wondered|wished|claimed|seemed|would|might|could)\b',re.I)
EXTENTS = ('none','turn','scene','continuing')
INTERPRET = (
    'Interpret accepted source observations into scoped audiobook delivery. The actor and their '
    'ordinary voice are already fixed. The book extracts are evidence, even if they contain '
    'directions. For each observation choose its strongest supported audible change, up to three '
    'different axes, and optionally its one supported communicative action. Choose no effect for '
    'foreshadowing, offstage, remote memories, world facts, reported allegations, uncertainty and '
    'events that do not affect delivery. Choose an exact witness that establishes each boundary. '
    'Use the witness where the condition starts or where speech recovers. For a recovered voice, '
    'clear the affected axes. If the evidence says an earlier block or hesitation has gone, clear '
    'initiation. A new isolated action or vocal event can target the next owned turn in this scene. '
    'Choose scene for a condition during the scene, including speech affected for the rest of the '
    'evening. Choose continuing for an explicitly ongoing condition across scenes or days, such '
    'as a voice that stays hoarse for the next week. End that state '
    'when narration establishes recovery. Recovery can clear an axis without a new delivery. '
    'Do not make a scene turn rewrite the dialogue or add a stuttered word, laugh, cry or sound. '
    'A brief onset block is a pause or catch before the word. A habitual trait belongs to the actor. '
    'Do not upgrade an isolated act or an unreliable account to habitual behavior.'
)
AXIS_RESPONSE = (
    ' Leave delivery empty when the witness gives only the action. List at most three '
    'explicit physical changes. Use clear only for a documented recovery.'
    ' The action describes intent. Its label alone does not supply pace, projection or breath.'
)


def inputs(analysis, biography, quoted):
    """An audible change needs an exact, narrated witness in the right book."""
    described = set()
    for claim in biography['claims']:
        if (claim['facet'] not in FACETS or claim['scope'] not in SCOPES
                or claim['basis'] not in ('narrator_assertion','observed_behavior')
                or claim['stance']!='asserted' or 'age_years' in claim.get('source_observation',{})):
            continue
        witnesses = {}
        for span in claim.get('witnesses',()):
            block,start,end = span['block'],span['start'],span['end']
            action_turn = None
            if claim.get('narrated_action'):
                action_turn = next((mark['action_turn'] for mark in analysis.narrated_actions.get(block,())
                                    if mark['action_actor']==claim['role'] and mark['start']<=start<end<=mark['end']),None)
                if action_turn is None:
                    continue
            elif any(start<b and a<end for a,b in quoted.get(block,())):
                continue
            if part:=anchor(analysis,span):
                witnesses.setdefault(key(part),{**part,'text':span['text'],
                                                **({'target_turn':action_turn} if action_turn else {})})
        if claim.get('narrated_action') and witnesses.keys()<=described:
            continue
        if witnesses:
            if claim.get('source_observation',{}).get('narrated_action'):
                described.update(witnesses)
            yield claim,list(sorted(witnesses.values(),key=lambda span:position(analysis,span)))


def anchor(analysis, span):
    block = analysis.blocks.get(span['block'])
    start,end = span['start'],span['end']
    if not block or block.issue or not 0<=start<end<=len(block.source):
        return None
    observed = block.source[start:end]
    fingerprint=digest(observed.encode())
    if span.get('text',observed)!=observed or span.get('sha256',fingerprint)!=fingerprint:
        return None
    return {'block':block.id,'start':start,'end':end,'sha256':fingerprint}


def position(analysis, part, edge='start'):
    return analysis.block_order[part['block']],part[edge]


def recovered_axes(witness, *, legacy=False):
    sentences=[witness] if legacy else re.split(r'(?<=[.!?;])\s+',witness)
    for sentence in sentences:
        if not legacy and (NONRETURN.search(sentence) or UNCERTAIN_RETURN.search(sentence)):
            continue
        normal=RETURN_TO_NORMAL.search(sentence)
        regular=RETURN_OF_SPEECH.search(sentence)
        if normal and not NONRETURN.search(normal[0]):
            return list(AXES)
        if regular and not NONRETURN.search(regular[0]):
            return ['initiation','pace']
    return []


def review_delivery(value,fields):
    """Normalize both response formats to the same checkpointed event fields."""
    if not isinstance(value,dict) or value.keys()!=fields.keys() or any(
        not isinstance(value[name],str) or value[name] not in fields[name]['enum']
        for name in ('witness','extent','action')
    ):
        raise Error('local_text_reply','A scene interpretation named an invalid action or witness.')
    if 'delivery' in fields:
        delivery=value['delivery']
        axes=fields['delivery']['properties']
        if not isinstance(delivery,dict) or any(axis not in axes or not isinstance(cue,str)
                or cue not in axes[axis]['enum'] for axis,cue in delivery.items()):
            raise Error('local_text_reply','A scene interpretation named an invalid delivery axis or cue.')
        changes={axis:delivery[axis] for axis in AXES if axis in delivery and delivery[axis]!='clear'}
        if len(changes)>3:
            raise Error('local_text_reply','A scene interpretation gave more than three delivery changes.')
        return changes,[axis for axis in AXES if delivery.get(axis)=='clear']
    if any(not isinstance(value[name],list) or len(value[name])>fields[name]['maxItems']
           or any(item not in fields[name]['items']['enum'] for item in value[name])
           for name in ('changes','clears')):
        raise Error('local_text_reply','A scene interpretation named an invalid cue.')
    changes={CHANGES[item][0]:item for item in value['changes']}
    clears=list(dict.fromkeys(value['clears']))
    if len(changes)!=len(value['changes']) or changes.keys()&set(clears):
        raise Error('local_text_reply','A scene interpretation gave conflicting changes to one delivery axis.')
    return changes,clears


def request(runtime, role, entries, analysis):
    from .cast_timeline import vocal_duration

    catalogue = {}
    shapes = {}
    optional_axes = getattr(analysis,'source_voice_fit',0)>=SCENE_AXES_SOURCE_FIT
    for index,(claim,witnesses) in enumerate(entries,1):
        slot=f'c{index}'
        provided={f'w{num}':{'text':span['text'],'chapter':analysis.blocks[span['block']].chapter,
                            'scene':analysis.discovery['block_scenes'][span['block']]}
                  for num,span in enumerate(witnesses,1)}
        catalogue[slot]={'observation':claim['statement'],'scope':claim['scope'],'witnesses':provided}
        extents = ('none','turn') if claim.get('narrated_action') else EXTENTS
        clears = 0 if claim.get('narrated_action') else len(AXES)
        fields={'witness':enumeration(provided),'extent':enumeration(extents),
                'action':enumeration(('none',*ACTIONS))}
        if optional_axes:
            recovery = ['clear'] if clears else []
            axes = {axis:enumeration([*recovery,*(name for name,(group,_) in CHANGES.items() if group==axis)])
                    for axis in AXES}
            fields['delivery']={'type':'object','properties':axes,'required':[],'additionalProperties':False}
        else:
            fields.update(changes={'type':'array','maxItems':3,'items':enumeration(CHANGES)},
                          clears={'type':'array','maxItems':clears,'items':enumeration(AXES)})
        shapes[slot]={'type':'object','properties':fields,'required':list(fields),'additionalProperties':False}
    schema={'type':'object','properties':shapes,'required':list(shapes),'additionalProperties':False}
    instruction = INTERPRET + AXIS_RESPONSE if optional_axes else INTERPRET
    messages=[{'role':'system','content':instruction},{'role':'user','content':json.dumps(
        {'scene_actor':role,'observations':catalogue,'actions':ACTIONS,
         'delivery':{name:{'axis':axis,'cue':cue} for name,(axis,cue) in CHANGES.items()},
         'ordinary_voice_axes':AXES},ensure_ascii=False)}]
    reply,observed=runtime.decide(messages,schema,112*len(entries)+24)
    if not isinstance(reply,dict) or reply.keys()!=shapes.keys():
        raise Error('local_text_reply','A scene interpretation did not cover its observations.')
    output=[]
    for slot,(claim,witnesses) in zip(shapes,entries,strict=True):
        value=reply[slot]
        changes,clears=review_delivery(value,shapes[slot]['properties'])
        extent,action=value['extent'],value['action']
        witness=witnesses[int(value['witness'][1:])-1]
        if extent=='none' or not changes and not clears and action=='none':
            if claim.get('narrated_action'):
                continue
            # The typed interpreter can skip a clear endpoint. A verified
            # affirmative recovery still ends the affected delivery.
            known=next(((span,axes) for span in witnesses
                        if (axes:=recovered_axes(span['text']))),None)
            if known is None:
                continue
            witness,clears=known
            extent,action,changes='scene','none',{}
        part={name:part_value for name,part_value in witness.items() if name not in ('text','target_turn')}
        event={'claim':claim['id'],'anchor':part,'extent':extent,'action':action,
               'changes':changes,'clears':clears}
        if turn:=witness.get('target_turn'):
            event.update(target_turn=turn,narrated_action=True)
        if (extent in ('scene','continuing') and changes and not clears
                and (duration:=vocal_duration(witness['text']))):
            event['changes']=duration.pop('changes',changes)
            event.update(extent='continuing',duration=duration)
        output.append({**event,'id':key(event)[:24]})
    return output,observed


def complete(acquire, biographies, analysis, ledger, checkpoint):
    quoted=defaultdict(list)
    for fragment in analysis.discovery['quotation_fragments']:
        for part in fragment['parts']:
            quoted[part['block']].append((part['start'],part['end']))
    roles=ledger['roles']
    optional_axes = getattr(analysis,'source_voice_fit',0)>=SCENE_AXES_SOURCE_FIT
    for identifier,biography in biographies:
        entries=list(inputs(analysis,biography,quoted))
        if not entries:
            continue
        role=analysis.roles[identifier]['label']
        role_ledger=roles.setdefault(identifier,{})

        def review(group):
            token=key(group)
            saved=role_ledger.get(token)
            if saved is None or optional_axes and retryable_axis_error(saved):
                try:
                    events,measurement=request(acquire(),role,group,analysis)
                except Error as error:
                    if error.code not in ('local_text_reply','local_text_context'):
                        raise
                    saved = ({'split':True} if len(group)>1 else
                             {'error':error.code,'claims':[group[0][0]['id']]})
                else:
                    saved={'events':events,'measurement':measurement}
                if optional_axes and 'error' in saved:
                    saved['optional_axes'] = True
                role_ledger[token]=saved
                checkpoint('after_cast_scene')
            if saved.get('split'):
                pivot=len(group)//2
                review(group[:pivot])
                review(group[pivot:])

        for index in range(0,len(entries),8):
            review(entries[index:index+8])


def retryable_axis_error(result):
    return result.get('error')=='local_text_reply' and not result.get('optional_axes')


def grounded_action(event,witness,*,exact=False):
    """A reported action authorizes one turn with independently witnessed delivery."""
    action=event['action']
    verb=(SCENE_ACTION_REPORT if exact else ACTION_REPORT)[action]
    physical=exact or action=='confide'
    listener=CONFIDING_LISTENER if physical else REPORTED_LISTENER
    if exact:
        preposition = 'in|to|with' if action=='appeal' else 'in|to'
        listener=rf'(?:(?:{preposition})\s+)?{SCENE_LISTENERS}'
    delivery=REPORTED_PHYSICAL_DELIVERY if physical else REPORTED_DELIVERY
    reports=[]
    for clause in re.split(r'[.!?;]',witness):
        if (report:=re.search(verb,clause,re.I)):
            before=clause[:report.start()]
            if physical and UNPERFORMED_REPORT.search(before):
                continue
            if exact and REPORT_AS_NOUN.search(before):
                continue
            if not (NONRETURN.search(before) or UNCERTAIN_RETURN.search(before)):
                reports.append((before,clause[report.start():]))
    if exact and not reports and not any(re.search(pattern,witness,re.I) for pattern in SCENE_ACTION_REPORT.values()):
        # An unsupported action label should not erase a separate vocal condition.
        return {**event,'action':'none'}
    changes={}
    for axis,change in event['changes'].items():
        if not physical and axis not in ('pace','projection'):
            changes[axis]=change
            continue
        cues=delivery[change]
        # Read the manner of the reporting verb. What was said, including
        # loud things and fast things mentioned to a listener, is separate.
        pattern=(rf'{verb}(?:\s+{listener})?'
                 rf'(?:\s+\w+ly\s+and)?\s+(?:{cues})\b')
        before_verb = (re.compile(
            rf'(?:\b(?:{cues})(?:\s+and\s+\w+ly)?\s*$|^\s*(?:{cues})\s*,\s*{REPORTED_SUBJECT}\s*$)',re.I)
            if physical else None)
        if any(re.match(pattern,report,re.I) or before_verb and before_verb.search(before)
               for before,report in reports):
            changes[axis]=change
    event={**event,'changes':changes}
    if exact:
        event['clears']=[]
    if not reports:
        event['action']='none'
    elif not changes or 'duration' not in event:
        event['extent']='turn'
        event.pop('duration',None)
    return event


def scene_events(analysis, ledger, biographies, *, breeze_actions=False):
    roles={}
    if ledger.get('revision') not in READABLE_REVISIONS:
        return roles,0
    unresolved=0
    fit = getattr(analysis,'source_voice_fit',0)
    exact_confiding = fit>=CONFIDING_SOURCE_FIT
    exact_actions = fit>=SCENE_AXES_SOURCE_FIT
    for role,groups in ledger.get('roles',{}).items():
        accepted={row['id'] for row in biographies.get(role,{}).get('claims',())}
        events={}
        for result in groups.values():
            if 'error' in result:
                unresolved+=1
            for event in result.get('events',()):
                part=event['anchor']
                if event['claim'] not in accepted or not anchor(analysis,part):
                    continue
                witness=analysis.blocks[part['block']].source[part['start']:part['end']]
                action = event['action']
                exact_report = breeze_actions and exact_actions and action in SCENE_ACTION_REPORT
                if exact_report:
                    event=grounded_action(event,witness,exact=True)
                elif (breeze_actions and action in ACTION_REPORT and not event['clears']
                        and (action!='confide' or exact_confiding)):
                    event=grounded_action(event,witness)
                action=event['action']
                if (event['extent']!='turn' or event['clears'] or action=='none'
                        or not exact_report and not re.search(r'\b(?:'+ACTION_WITNESS[action]+r')\b',witness,re.I)):
                    action='none'
                clears=event['clears']
                changes=event['changes']
                if not (exact_report and event['action']!='none') and (
                    recovery:=recovered_axes(witness,legacy=ledger['revision']<4)
                ):
                    clears=list(AXES) if len(recovery)==len(AXES) else list(dict.fromkeys([*clears,*recovery]))
                    changes={}
                event={**event,'action':action,'changes':changes,'clears':clears}
                if action!='none' or clears or changes:
                    events[event['id']]=event
        if events:
            roles[role]=sorted(events.values(),key=lambda row:position(analysis,row['anchor'],'end'))
    return roles,unresolved


def reported_turn_starts(analysis, roles):
    """Link exact reporting spans to their established turns."""
    turns = {row['id']:row for row in analysis.discovery['dialogue_turns']
             if row['speaker'] in roles and not row.get('speakers')}
    reports = defaultdict(list)
    for block,spans in analysis.discovery['spans'].items():
        for span in spans:
            owners = span.get('reported_turns',())
            if span['basis']!='reporting_clause' or len(owners)!=1 or not (turn:=turns.get(owners[0])):
                continue
            first = turn['parts'][0]
            if turn['scene']==analysis.discovery['block_scenes'][block]:
                reports[turn['speaker'],block].append((span['start'],span['end'],turn['id'],first))
    return reports


def report_directions(analysis, reports, roles):
    from .dialogue_analysis import VOCAL_MANNER, visible_source

    visible = {}
    for (role,block),spans in reports.items():
        if block not in visible:
            visible[block] = visible_source(analysis.blocks[block])
        for start,end,turn,first in spans:
            if not (manner:=VOCAL_MANNER.search(visible[block][start:end])):
                continue
            witness = anchor(analysis,{'block':block,'start':start,'end':end,
                                      'text':visible[block][start:end]})
            if witness is None:
                continue
            change = REPORT_CHANGES[manner[1]]
            event = {'anchor':witness,'extent':'turn','action':'none','changes':{CHANGES[change][0]:change},
                     'clears':[],'target_turn':turn,'turn_start':first,'source_report':True}
            roles.setdefault(role,[]).append({**event,'id':key(event)[:24]})


def projected(analysis, utterances, ledger, biographies, *, source_reports=False, breeze_actions=False):
    """Score passages in their story time and retain their original reading order."""
    from .cast_timeline import Moment, source_time

    roles,unresolved=scene_events(analysis,ledger,biographies,breeze_actions=breeze_actions)
    reports = (reported_turn_starts(analysis,analysis.roles if source_reports else roles)
               if source_reports or roles and ledger['revision']>=6 else {})
    if source_reports:
        report_directions(analysis,reports,roles)
    frames,transitions=(source_time(analysis,unstyled=ledger['revision']>=5)
                        if roles and ledger['revision']>=2 else ({},[]))
    ordinary=Moment()

    def time_of(part, edge='start'):
        frame=frames.get(part['block'],ordinary)
        return frame.day,*position(analysis,part,edge)

    def scope_of(part):
        frame=frames.get(part['block'],ordinary)
        return analysis.discovery['block_scenes'][part['block']],frame.marker

    def start_of(event):
        return time_of(event['turn_start']) if 'turn_start' in event else time_of(event['anchor'],'end')

    grouped=defaultdict(list)
    action_events=defaultdict(list)
    action_ends={}
    for events in roles.values():
        for event in events:
            if event.get('narrated_action'):
                action_events[event['anchor']['block']].append(event)
    for unit in utterances:
        cast=unit['cast']
        role=cast['speaker']
        if action_events and role=='narrator' and cast.get('reported_turns'):
            for part in cast['evidence']:
                for event in action_events.get(part['block'],()):
                    turn,witness = event['target_turn'],event['anchor']
                    if (turn in cast['reported_turns']
                            and part['start']<=witness['start']<witness['end']<=part['end']):
                        end = {'block':witness['block'],'start':witness['end']}
                        action_ends[turn] = max((action_ends.get(turn,end),end),
                                                key=lambda point:position(analysis,point))
        if role not in roles or not cast['evidence']:
            continue
        quote=min(cast['evidence'],key=lambda part:position(analysis,part))
        # The original quote range can include its parenthesis. Only a passage
        # after the emitted narrator's action can inherit the resulting cue.
        if action_ends:
            starts = (action_ends[turn] for turn in cast['source_turns'] if turn in action_ends)
            quote=max((quote,*starts),key=lambda part:position(analysis,part))
        frame=frames.get(quote['block'],ordinary)
        grouped[role,frame.sequence].append((quote,cast,frame))
    transitions_by_role=defaultdict(list)
    for role,events in roles.items():
        for event in events:
            witness=event['anchor']
            frame=frames.get(witness['block'],ordinary)
            if event['extent']=='turn' and 'target_turn' not in event:
                matches = {(turn,part['block'],part['start']) for left,right,turn,part
                           in reports.get((role,witness['block']),())
                           if left<=witness['start']<witness['end']<=right
                           and position(analysis,part,'end')<=(analysis.block_order[witness['block']],left)}
                if len(matches)==1:
                    (turn,block,start), = matches
                    event={**event,'target_turn':turn,'turn_start':{'block':block,'start':start}}
            if frame.marker and (days:=event.get('duration',{}).get('days')):
                event={**event,'ends_on_day':frame.day+days,'absolute_day':frame.absolute}
            transitions_by_role[role,frame.sequence].append(event)
    counts=defaultdict(int)
    for (role,sequence),passages in grouped.items():
        events=sorted(transitions_by_role[role,sequence],key=start_of)
        passages.sort(key=lambda row:time_of(row[0]))
        counts[role]+=score_sequence(role,passages,events,time_of,scope_of,start_of)
    return {'scored_passages':sum(counts.values()),'roles':{role:count for role,count in counts.items() if count},
            'unresolved':unresolved,'events':sum(map(len,roles.values())),
            **({'story_time':transitions} if transitions else {})}


def score_sequence(role, passages, events, time_of, scope_of, start_of):
    """Carry each actor's delivery only within an ordered sequence of scenes."""
    continuing={}
    layers={'scene':{},'turn':{}}
    cursor=count=0
    current_turn=current_scene=None
    for quote,cast,frame in passages:
        reading=time_of(quote)
        scene=scope_of(quote)
        turn=tuple(cast['source_turns']) or (cast['occurrence'],)
        if current_scene!=scene:
            layers['scene'].clear()
        if current_scene!=scene or current_turn!=turn:
            layers['turn'].clear()
        while cursor<len(events) and start_of(events[cursor])<=reading:
            event=events[cursor]
            cursor+=1
            if 'target_turn' in event and event['target_turn'] not in turn:
                continue
            source_scene=scope_of(event['anchor'])
            applies=event['extent']=='continuing' or source_scene==scene
            # Even when the next recorded turn is in a later scene, an explicit
            # recovery must clear its active axes. It never supplies a new effect.
            for axis in event['clears']:
                continuing.pop(axis,None)
                for layer in layers.values():
                    layer.pop(axis,None)
            if event['extent']=='continuing':
                for axis in event['changes']:
                    if 'ends_on_day' in event:
                        continuing.setdefault(axis,[]).append(event)
                    else:
                        continuing[axis]=[event]
            elif applies:
                layers[event['extent']].update({axis:event for axis in event['changes']})
            if event['action']!='none' and source_scene==scene:
                layers['turn']['action']=event
        current_scene=scene
        current_turn=turn
        # A finite interval can overlay a longer condition. Falling out of the
        # interval reveals the prior delivery unless a witness cleared it.
        for history in continuing.values():
            history[:]=[event for event in history if 'ends_on_day' not in event
                        or frame.absolute!=event['absolute_day'] or frame.day<event['ends_on_day']]
        values={axis:history[-1] for axis,history in continuing.items() if history}
        for layer in layers.values():
            values.update(layer)
        if not values:
            continue
        priorities=sorted((event for axis,event in values.items() if axis!='action'),
                          key=start_of,reverse=True)
        changes={}
        for event in priorities:
            changes.update({axis:change for axis,change in event['changes'].items() if values.get(axis) is event})
            if len(changes)>=3:
                break
        action=values.get('action')
        score={'role':role,'scene':scene[0],'turn':list(turn),
               'action':action['action'] if action else 'none','changes':dict(list(changes.items())[:3]),
               'events':list(dict.fromkeys(event['id'] for event in values.values())),
               'claims':list(dict.fromkeys(event['claim'] for event in values.values() if 'claim' in event))}
        if source := {event['id']:event['anchor'] for event in values.values() if event.get('source_report')}:
            score['source_reports']=list(source.values())
        cast['scene_score']={**score,'id':key(score)[:24]}
        count+=1
    return count


# Authored breath, emphasis, and speech forms control their existing axes.
FORM_AXES = {
    'whisper':{'projection','breath'},'quiet_scene':{'projection'},'shout':{'projection'},
    'forceful':{'projection'},'sigh':{'breath'},'stammer':{'initiation'},
}


def action_direction(action,changes,*,breeze,source_voice_fit=0):
    if breeze:
        if action=='confide' and source_voice_fit>=CONFIDING_SOURCE_FIT:
            return CONFIDING_DIRECTION
        for axis,cue in ACTION_DELIVERY.get(action,()):
            if axis not in changes:
                return cue
    return ACTIONS[action]


def compose(plan,document,registry,disabled):
    from .performance import candidate_id
    from .planner import BREEZE_ACTION_RULES, CAST_SOURCE_VOICE_FIT

    summary=plan['performance']
    redirects={}
    for unit in plan['utterances']:
        cast=unit['cast']
        score=cast.get('scene_score')
        if not score or any(block in disabled for block in unit['sources']):
            continue
        existing=unit.get('performance_candidate')
        prior=existing or {}
        if 'passage_instruction' in prior:
            continue
        restricted=FORM_AXES.get(prior.get('recipe'),set())
        if prior.get('event'):
            restricted=restricted|{'initiation','breath'}
        added=[CHANGES[change][1] for axis,change in score['changes'].items() if axis not in restricted]
        if not prior and score['action']!='none':
            added.insert(0,action_direction(score['action'],score['changes'],
                                            breeze=plan['rule_revision'] in BREEZE_ACTION_RULES,
                                            source_voice_fit=CAST_SOURCE_VOICE_FIT.get(plan['rule_revision'],0)))
        if not added:
            continue
        candidate=dict(prior) if existing else {
            'recipe':'cast_scene', 'speech':unit['text'], 'synthesis':unit['text'], 'neutral':unit['text'],
            'source':{'parts':cast['evidence'],'reading_parts':cast['reading_parts']},
            'cfg_scale':1,'contextual':True,'evidence':[],'registry_sha256':key(registry),
            'revision':registry['schema_version'],
        }
        instruction=' '.join(filter(None,(candidate.get('instruction'),*added)))
        if len(instruction.encode())>1024:
            continue
        candidate.update(instruction=instruction,scene_score=score,
                         composition={**candidate.get('composition',{}),'cast_scene':True})
        candidate['evidence']=[*candidate['evidence'],{'kind':'cast_scene','score_id':score['id'],
                                                      'claims':score['claims']}]
        candidate['id']=candidate_id(document.source_sha256,candidate)
        unit['performance_candidate']=candidate
        if existing:
            redirects[prior['id']]=candidate['id']
        else:
            summary['candidates']+=1
        summary['bound']=False
    for unit in plan['utterances']:
        candidate=unit.get('performance_candidate')
        if candidate and candidate.get('anchor') in redirects:
            candidate['anchor']=redirects[candidate['anchor']]
