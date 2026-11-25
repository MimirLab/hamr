"""Turn verified character claims into cited biography and playable observations."""
import json
import re

from .cast_claims import EVIDENCE_COMMENT, enumeration
from .core import Error, key
from .local_judgment import choose
from .local_text import ContextLimit


TOPICS = ('identity_and_formation','wants_and_costs','public_mask','relationships',
          'speech_behavior','knowledge','contradictions_and_change')
WORKING_NOTE = re.compile(r'\[(?:c\d+|claim)\b|\b(?:note\s*:|the (?:prompt|schema)\b)',re.I)
COMPLETE_SENTENCE = re.compile(r'[.!?][”’"\')\]]*$')
WRITE = (
    'Build a specific, causal biography of this fictional character from the accepted claims. '
    'Show what drives the character, what it costs, how they speak and what changes with a person '
    'or situation. Preserve any established language history, species, age and lasting speech '
    'behaviors. Keep events, phases and recurring dispositions distinct. A belief or accusation '
    'remains someone’s belief or accusation. Keep contradictory accounts unresolved when the '
    'accepted claims do not resolve them. Preserve a coherent strong character when the evidence '
    'points one way. Use the sections the cards support. Write one short observation per entry. '
    'Put the supporting IDs only in the claims field. The text field is clean biography for a reader. '
    'Keep identity, baseline speech and supported recovery visible. Do not repeat a trait in several '
    'entries or include drafting commentary. Keep each complete section under 45 words. Do not '
    'make up repetition, consequences, motives, knowledge, biography, dialogue or acting. Preserve '
    'the direction of interactions and whether the recipient responded. Keep narration about the '
    'world separate from what a character knows about it.'
)


def write(runtime, labels, role, claims):
    ids = {f'c{index+1}':identifier for index,identifier in enumerate(claims)}
    cards = {slot:{name:claims[identifier][name] for name in ('facet','basis','stance','scope','statement')}
             for slot,identifier in ids.items()}
    fields = {'topic':enumeration(TOPICS),'text':{'type':'string','maxLength':360},
              'claims':{'type':'array','minItems':1,'maxItems':4,'items':enumeration(ids)}}
    schema = {'type':'object','properties':{'sections':{'type':'array','maxItems':7,'items':{
        'type':'object','properties':fields,'required':list(fields),'additionalProperties':False}}},
        'required':['sections'],'additionalProperties':False}
    messages = [{'role':'system','content':WRITE},{'role':'user','content':json.dumps(
        {'character':labels[role],'accepted_claims':cards},ensure_ascii=False)}]
    reply,observation = runtime.decide(messages,schema,min(1056,96*len(claims)+112))
    rows = reply.get('sections')
    if reply.keys()!={'sections'} or not isinstance(rows,list) or len(rows)>7 or any(
        not isinstance(row,dict) or row.keys()!=fields.keys() or row['topic'] not in TOPICS
        or not isinstance(row['text'],str) or not 4<=len(row['text'].strip())<=360
        or not isinstance(row['claims'],list) or not 1<=len(row['claims'])<=4
        or any(not isinstance(value,str) or value not in ids for value in row['claims']) for row in rows
    ):
        raise Error('local_text_reply','A local biography section did not cite its declared claim IDs.')
    sections = [{**row,'text':' '.join(row['text'].split()),
                 'claims':list(dict.fromkeys(ids[slot] for slot in row['claims']))}
                for row in rows if COMPLETE_SENTENCE.search(row['text'].strip())
                and not WORKING_NOTE.search(row['text']) and not EVIDENCE_COMMENT.search(row['text'])]
    return sections,observation


def verify(acquire, sections, claims):
    state = {f's{index+1}':{'biography':row['text'],'accepted_claims':[
                {name:claims[identifier][name] for name in ('statement','scope','basis','stance')}
                for identifier in row['claims']]} for index,row in enumerate(sections)}
    questions = {slot:{'question':f'Try to find a reading where all cited claims for {slot} hold '
                       'and an assertion in the biography would still be false. Check actor, '
                       'recipient, response, knowledge, frequency, cause and motive. For example '
                       'being asked can be true whether or not the character agreed. Choose '
                       'unsettled if any material part could be false.',
                       'options':{'supported':'Cited claims support the whole section.',
                                  'unsettled':'The section adds or alters a claim or overstates scope.'}}
                 for slot in state}
    reply,observed = choose(acquire(),state,questions) if questions else ({},None)
    return [reply[slot] for slot in questions],observed


def complete(acquire, results, labels, ledger, checkpoint):
    for role,row in results.items():
        claims = row['claims']
        if not claims:
            continue
        persona = ledger['personas'].setdefault(role,{})

        def section_group(group):
            identifier = key(group)[:24]
            item = persona.setdefault(identifier,{'claims':list(group)})
            if 'verdicts' in item or 'error' in item:
                return
            identifiers = list(group)
            middle = len(group)//2
            if 'split' in item:
                section_group({identifier:group[identifier] for identifier in identifiers[:middle]})
                section_group({identifier:group[identifier] for identifier in identifiers[middle:]})
                return
            try:
                if 'sections' not in item:
                    item['sections'],item['writing'] = write(acquire(),labels,role,group)
                    checkpoint('after_cast_persona')
                item['verdicts'],item['judgment'] = verify(acquire,item['sections'],group)
            except ContextLimit:
                if middle:
                    item['split'] = True
                    checkpoint()
                    section_group({identifier:group[identifier] for identifier in identifiers[:middle]})
                    section_group({identifier:group[identifier] for identifier in identifiers[middle:]})
                else:
                    item['error'] = 'context_limit'
            except Error as error:
                if error.code!='local_text_reply':
                    raise
                item['error'] = error.code
            checkpoint()

        section_group(claims)


def biographies(results, ledger):
    for role,row in results.items():
        claims = row['claims']
        sections = []
        used = set()
        unresolved = list(row['unresolved'])
        for item in ledger['personas'].get(role,{}).values():
            if not set(item['claims'])<=claims.keys():
                continue
            if 'error' in item:
                unresolved.append({'reason':item['error'],'stage':'biography','claims':item['claims']})
            if 'verdicts' not in item:
                continue
            for section,verdict in zip(item['sections'],item['verdicts'],strict=True):
                if (verdict not in ('supported','unsettled') or not section['claims']
                        or not set(section['claims'])<=set(item['claims'])):
                    raise Error('cast_analysis_receipt','A saved biography section lacks current claim support.')
                if verdict=='supported':
                    sections.append(section)
                    used.update(section['claims'])
                else:
                    unresolved.append({'reason':'biography_uncertain','claims':section['claims']})
        # Keep verified cards visible even when a synthesis section abstains or
        # leaves out a fact. Scope uses the reading order of exact occurrences.
        observations = []
        for claim in claims.values():
            parts = [row['evidence'][identifier] for identifier in claim['support']]
            witnesses = []
            for span in claim.get('witnesses',()):
                source = row['evidence'][span['evidence']]['source']
                start,end = span['start'],span['end']
                witnesses.append({'evidence':span['evidence'],'block':source['block'],
                                  'start':source['start']+start,'end':source['start']+end,
                                  'text':source['text'][start:end]})
            observations.append({**claim,**({'witnesses':witnesses} if witnesses else {}),'observed_at':[{
                'chapter':part['chapter'],'scene':part['scene'],'evidence':part['id']} for part in parts]})
        yield role,{'claims':observations,'evidence':list(row['evidence'].values()),'sections':sections,
                    'unsummarized_claims':[identifier for identifier in claims if identifier not in used],
                    'unresolved':unresolved,'review':row['review']}
