"""Retrieve literal whole-edition evidence for character interpretation."""
from collections import defaultdict
import re

from .boundaries import sentence_spans
from .cast_dossier import source_part
from .core import key


EVIDENCE_CHARS = 760
ROLE_EVIDENCE_REVISION = 1
FORMATION_CONTEXT = re.compile(
    r'\b(?:born|grew up|years? old|older than|younger than|learning English|'
    r'learned to (?:speak|read)|came from|brought up|raised)\b', re.I)
DIRECT = {'explicit_reporting_clause', 'direct_attribution', 'first_person_viewpoint', 'self_introduction', 'manual',
          'authored', 'tei_speech', 'epub_speech', 'docx_speech', 'html_speech'}
QUESTIONS = {
    'formation': (
        ('embodiment', 'social_formation'),
        r'\b(?:born|grew up|years old|learned|tongue|came from|worked|trained|brought up|raised)\b',
        'Where did this person come from, what formed their speech or social identity, and who '
        'or what are they? Prioritize explicit origin, upbringing, species, age and learned languages.'),
    'voice_and_phases': (
        ('speech_behavior', 'narrative_change', 'embodiment'),
        r'\b(?:voice|accent|stammer\w*|speech|spoke|healed|recovered|again|no longer|at first|by summer)\b',
        'How do their voice and speech ordinarily behave? Identify any separately evidenced onset '
        'and recovery after injury, disguise, age or a major event. Preserve stable voice traits '
        'alongside episode-specific changes.'),
    'disposition': (
        ('wants_and_costs', 'public_mask', 'knowledge'),
        r'\b(?:wanted?|wished?|refused?|dared?|feared?|pretended?|laughed?|promised?|believed?|swore|rather)\b',
        'What do they pursue or protect and what does it cost them? What do they know, deny, '
        'pretend or fear? Find evidence of the behavior and its cause when present.'),
    'relationships': (
        ('relationships', 'public_mask', 'wants_and_costs'),
        r'\b(?:protect\w*|owe\w*|trust\w*|betray\w*|gave|told|toward|apprentice|aunt|father|mother)\b',
        'How does their behavior change with distinct people? Consider the recipient of each action '
        'and who made a charged claim. Preserve an accusation or joke as reported speech.'),
}


def literal_ranges(block):
    """Keep windows contiguous and exclude hidden source rather than shipping it to the worker."""
    hidden = sorted((span['source_start'],span['source_end'])
                    for span in block.locator.get('inline_semantics',()) if span['kind']=='hidden')
    start = 0
    for first,last in [*hidden,(len(block.source),len(block.source))]:
        if start < first:
            text = block.source[start:first]
            edges = [row['end'] for row in sentence_spans(text)] if len(text)>EVIDENCE_CHARS else []
            left = 0
            while len(text)-left > EVIDENCE_CHARS:
                target = left+EVIDENCE_CHARS
                end = max((edge for edge in edges if left<edge<=target),default=left)
                if end==left:
                    blank = text.rfind(' ',left,target)
                    end = blank+1 if blank>left else target
                yield start+left,start+end
                left = end
            if text[left:].strip():
                yield start+left,first
        start = max(start,last)


def scan(analysis, whole_edition=False, *, viewpoint_evidence=False):
    from .full_cast import NARRATOR, authored_ownership

    roles = analysis.roles
    discovery = analysis.discovery
    by_name = defaultdict(set)
    for role,row in roles.items():
        if role!=NARRATOR:
            for name in {row['label'],*row.get('aliases',())}-{role}:
                by_name[name.casefold()].add(role)
    names = sorted(by_name,key=lambda name:(-len(name),name))
    pattern = re.compile(r'(?<!\w)(?:'+'|'.join(map(re.escape,names))+r')(?!\w)',re.I) if names else None
    if not whole_edition and not pattern and not analysis.manual and not analysis.document.metadata.get('authored_speakers'):
        return {}, []

    quotes = defaultdict(list)
    for fragment in discovery['quotation_fragments']:
        for part in fragment['parts']:
            quotes[part['block']].append({'start':part['start'],'end':part['end'],
                'speaker':None,'basis':'unassigned_quotation'})
    index = defaultdict(dict)
    corpus = []
    previous = None
    previous_targets = set()
    for block in analysis.document.blocks:
        if block.issue or block.role!='body':
            previous,previous_targets = None,set()
            continue
        scene = discovery['block_scenes'][block.id]
        viewpoint = (discovery['viewpoints'].get(discovery['frames_by_scene'][scene])
                     if viewpoint_evidence else None)
        original = block.source
        authored = [dict(span,basis=span.get('basis','authored'))
                    for span in authored_ownership(original,block.locator)]
        spans = [*quotes.get(block.id,()),*discovery['spans'].get(block.id,()),
                 *analysis.known_attribution(block),*authored,*analysis.manual.get(block.id,())]
        # Use the same precedence as the spoken projection. Narrator reporting
        # clauses may overlap unknown quotation ranges but cannot turn them into facts.
        edges = sorted({value for row in spans for value in (row['start'],row['end'])})
        speech = []
        for left,right in zip(edges,edges[1:]):
            owner = next((row for row in reversed(spans) if row['start']<=left<right<=row['end']
                          and (row.get('speaker')!=NARRATOR or row.get('basis')=='manual')),None)
            if owner is not None:
                speaker = owner.get('speaker')
                basis = owner.get('basis','authored')
                if speech and speech[-1]['end']==left and (speech[-1]['speaker'],speech[-1]['basis'])==(speaker,basis):
                    speech[-1]['end'] = right
                else:
                    speech.append({'start':left,'end':right,'speaker':speaker,'basis':basis})
        windows = []
        targets = set()
        for start,end in literal_ranges(block):
            part = source_part(analysis.blocks,{'block':block.id,'start':start,'end':end})
            if not part or not part['text'].strip():
                continue
            markings = [{**mark,'start':max(mark['start'],start)-start,'end':min(mark['end'],end)-start}
                        for mark in speech if mark['start']<end and start<mark['end']]
            mentions = []
            for match in pattern.finditer(part['text']) if pattern else ():
                eligible = [role for role in by_name.get(match[0].casefold(),())
                            if roles[role].get('scope_scene') in (None,scene)]
                if len(eligible)==1:
                    mentions.append({'role':eligible[0],'start':match.start(),'end':match.end()})
            row = {'source':part,'chapter':block.locator.get('chapter_id') or block.chapter,
                   'scene':scene,'mentions':mentions,'speech':markings}
            if viewpoint:
                row['viewpoint'] = {'speaker':viewpoint['speaker'],'source':viewpoint['evidence'][0]['source']}
            row['id'] = key(row)[:24]
            windows.append(row)
            if whole_edition:
                corpus.append(row)
            named = {mark['role'] for mark in mentions}
            owned = {mark['speaker'] for mark in markings if mark['speaker'] in roles}-{NARRATOR}
            direct = {mark['speaker'] for mark in markings if mark['basis'] in DIRECT}&owned
            for role in named|owned:
                index[role][row['id']] = (row,3 if role in direct else 2 if role in named else 1)
            targets.update(named|direct)
        if previous and windows and previous[-1]['scene']==scene:
            # Keep neighboring narration available as context when the author
            # carries on with pronouns. It carries no automatic ownership.
            for role in targets:
                row = previous[-1]
                index[role].setdefault(row['id'],(row,0))
            for role in previous_targets:
                row = windows[0]
                index[role].setdefault(row['id'],(row,0))
        previous,previous_targets = windows,targets
    return index,corpus


def evidence_index(analysis):
    return scan(analysis)[0]


def occurrence_id(row):
    source = row['source']
    return key([source[field] for field in ('block','start','end','sha256')])


def introductory_context(rows,role,block_order):
    """Keep identity evidence next to the first strongly owned introduction."""
    for index,(row,_) in enumerate(rows):
        if not any(mark['speaker']==role and mark['basis']=='self_introduction' for mark in row['speech']):
            continue
        if index:
            prior,weight = rows[index-1]
            if (not weight and row['scene']==prior['scene']
                    and block_order[row['source']['block']]-block_order[prior['source']['block']]==1
                    and FORMATION_CONTEXT.search(prior['source']['text'])):
                return index-1
        break
    return None


def retrieve(rows, cue_pattern, count, *, context_index=None):
    """Mix early, late, relevant and nearby evidence across the actual edition."""
    anchors = [index for index,(_,weight) in enumerate(rows) if weight]
    seen = set()
    if not anchors:
        return []
    chosen = [anchors[0]]
    if anchors[-1]!=anchors[0]:
        chosen.append(anchors[-1])
    if context_index is not None:
        chosen.append(context_index)
    for index in chosen:
        seen.add((rows[index][0]['chapter'],rows[index][0]['scene']))
    cue = re.compile(cue_pattern,re.I) if cue_pattern else None
    for _ in range(min(count,len(rows))-len(chosen)):
        index = max((i for i in range(len(rows)) if i not in chosen),key=lambda i:(
            bool(cue and cue.search(rows[i][0]['source']['text'])),
            (rows[i][0]['chapter'],rows[i][0]['scene']) not in seen,
            rows[i][1],min(abs(i-j) for j in chosen),-i))
        chosen.append(index)
        seen.add((rows[index][0]['chapter'],rows[index][0]['scene']))
    return [rows[index][0] for index in sorted(chosen)]


def packets(analysis, context, semantic=None, *, role_evidence_revision=0):
    facets = tuple(dict.fromkeys(facet for group,_,_ in QUESTIONS.values() for facet in group))
    labels_by_role = {identifier:record['label'] for identifier,record in analysis.roles.items()}
    # Keep the evidence IDs of earlier saved dossiers stable during playback and repair.
    attached,corpus = scan(analysis, bool(semantic),
                           viewpoint_evidence=bool(semantic and semantic.get('revision',0)>=3))
    catalog = {occurrence_id(row):row for row in corpus}
    if semantic:
        from .cast_embeddings import match_ranks
        ranked = match_ranks(analysis,semantic)
    else:
        ranked = {}
    role_ids = attached.keys() | ranked.keys()
    for role in sorted(role_ids):
        entries = attached.get(role,{})
        rows = sorted(entries.values(),key=lambda entry:(analysis.block_order[entry[0]['source']['block']],
                                                       entry[0]['source']['start']))
        # Large roles get separate topical passes. Smaller ones can share a
        # single pass while whole-book retrieval still looks beyond their first line.
        count = min(8,max(4,context//960))
        groups = QUESTIONS if role in ranked or len(rows)>min(5,count) else {'character':(facets,None,
            'What does the evidence establish about this person, their voice or their behavior with others?')}
        introduction = (introductory_context(rows,role,analysis.block_order)
                        if role_evidence_revision>=1 else None)
        for group,(wanted,cue,prompt) in groups.items():
            evidence = retrieve(rows,cue,count,context_index=introduction if group in ('formation','character') else None)
            existing = {row['id'] for row in evidence}
            for hit in ranked.get(role,{}).get(group,()):
                row = catalog.get(hit['id'])
                if row is None or row['id'] in existing:
                    continue
                named = {mark['role'] for mark in row['mentions']}
                spoken = {mark['speaker'] for mark in row['speech'] if mark['speaker'] in labels_by_role}
                scope = analysis.roles[role].get('scope_scene')
                if scope not in (None,row['scene']) or role not in (named|spoken) and (named|spoken)-{'narrator'}:
                    continue
                existing.add(row['id'])
                evidence.append({**row,'retrieval':{
                    'channel':'semantic','rank':hit['rank'],
                    'character_link':'attached' if row['id'] in entries else 'candidate'}})
            evidence.sort(key=lambda row:(analysis.block_order[row['source']['block']],row['source']['start']))
            if evidence:
                seen = {mark['role'] for row in evidence for mark in row['mentions']}
                seen.update(mark['speaker'] for row in evidence for mark in row['speech'])
                seen.update(row['viewpoint']['speaker'] for row in evidence if 'viewpoint' in row)
                labels = {item:labels_by_role[item] for item in sorted((seen|{role})&labels_by_role.keys())}
                yield {'id':key([role,group,wanted,prompt,evidence,labels])[:24],'role':role,
                       'group':group,'facets':list(wanted),'question':prompt,'evidence':evidence,'labels':labels}
