"""Index a private edition and rank additional character evidence."""
from collections import defaultdict
from contextlib import closing
import heapq
import json
from math import isqrt
import sqlite3

import numpy as np

from . import cast_evidence, embedding_setup
from .core import Error, fault, key
from .dialogue_identity import in_scene, scene_scope
from .local_text import ContextLimit, LocalTextRuntime


REVISION = 3
INDEX_REVISION = 1
RANK_REVISION = 3
BATCH = 12
PER_CHANNEL = 3
FOCUSED_LINKED_QUESTIONS = {
    'disposition': ('Someone wants them to obey or fall in line. They refuse the hierarchy '
                    'or choose their own way forward.'),
    'relationships': ('They risk their own safety to shield, comfort, defend or help a particular person.'),
}


def retrieval_budgets(linked):
    """Spend more retrieval slots on roles established across more scenes."""
    budgets = {}
    for role,entries in linked.items():
        distinct = {(row['chapter'],row['scene']) for row,weight in entries.values() if weight>=2}
        additional = isqrt(max(0,len(distinct)-1))
        budgets[role] = {'scenes':len(distinct),'linked':min(20,PER_CHANNEL+additional),
                         'open':min(12,PER_CHANNEL+additional//2)}
    return budgets


def role_forms(role):
    return sorted({role['label'].casefold(),*(alias.casefold() for alias in role.get('aliases',()))})


def match_ranks(analysis, receipt):
    """Conserve source scope when a later identity pass merges names."""
    result = defaultdict(dict)
    forms = {role:role_forms(row) for role,row in analysis.roles.items()}
    redirects = getattr(analysis,'role_redirects',{})
    merged_roles = set(redirects.values())
    viewpoints = {
        key([row['frame'],row['form'],row['evidence']]):analysis.discovery['viewpoints'][row['frame']]['speaker']
        for row in analysis.discovery['identity_links'] if row['kind']=='viewpoint'
    }
    for entry in receipt.get('roles',[]):
        identifier = entry['role']
        scope = entry['scene_scope']
        if source := entry.get('viewpoint'):
            role = viewpoints.get(key(source))
            eligible = [role] if role in forms else []
        elif identifier in redirects:
            eligible = [redirects[identifier]]
        elif identifier in forms and (scene_scope(analysis.roles[identifier])==scope or identifier in merged_roles):
            eligible = [identifier]
        else:
            eligible = [item for item,row in analysis.roles.items() if scene_scope(row)==scope
                        and set(entry['forms']).intersection(forms[item])]
        if len(eligible)!=1:
            continue
        by_group = result[eligible[0]]
        for group,hits in entry['groups'].items():
            group_hits = {hit['id']:hit for hit in by_group.get(group,[])}
            for hit in hits:
                if hit['id'] not in group_hits or hit['rank']<group_hits[hit['id']]['rank']:
                    group_hits[hit['id']] = hit
            by_group[group] = sorted(group_hits.values(),key=lambda hit:(hit['rank'],hit['id']))
    return result


def query_roles(analysis):
    for role, actor in sorted(analysis.roles.items()):
        if role=='narrator':
            continue
        label = actor['label']
        aliases = ', '.join(sorted(set(actor.get('aliases',()))-{label}))
        yield {'role':role,'scene_scope':scene_scope(actor),'forms':role_forms(actor)}, (
            f'{label} ({aliases})' if aliases else label)
    for row in analysis.discovery['identity_questions']:
        if row['kind']!='viewpoint':
            continue
        label, = row['pair']
        yield {'role':row['id'],'scene_scope':None,'forms':[label.casefold()],
               'viewpoint':[row['frame'],label,row['evidence']]}, (
            f'the first-person narrator when addressed as {label}; their first-person descriptions and speech')


def missing_rows(db, keys, first, last, dimensions):
    existing = db.execute('SELECT position,occurrence,length(vector),skipped FROM windows '
                          'WHERE position>=? AND position<?',(first,last)).fetchall()
    valid = {position for position,occurrence,length,skipped in existing
             if occurrence==keys[position] and (length==dimensions*4 or skipped and length is None)}
    return [position for position in range(first,last) if position not in valid]


def embed_windows(db,runtime,row,corpus,keys,title,head):
    def commit(positions):
        try:
            vectors,_ = embedding_setup.embed(runtime,row,[corpus[i]['source']['text'] for i in positions],
                                              title=title,head=head)
        except ContextLimit:
            if len(positions)>1:
                middle = len(positions)//2
                commit(positions[:middle])
                commit(positions[middle:])
            else:
                index, = positions
                with db:
                    db.execute('INSERT OR REPLACE INTO windows VALUES (?,?,?,?)',
                               (index,keys[index],None,'context_limit'))
            return
        with db:
            db.executemany('INSERT OR REPLACE INTO windows VALUES (?,?,?,NULL)',(
                (index,keys[index],vector.tobytes()) for index,vector in zip(positions,vectors,strict=True)))

    for first in range(0,len(corpus),BATCH):
        todo = missing_rows(db,keys,first,min(first+BATCH,len(corpus)),row['dimensions'])
        if todo:
            commit(todo)
            fault('after_cast_embedding_batch')


def rank(db, corpus, linked, vectors, queries, frames, budgets):
    # Read a few hundred vectors at a time. More chapters affect disk space and
    # duration while the scoring workspace stays bounded.
    heaps = [[[],[]] for _ in queries]
    limits = [(entry['linked'],entry['open']) if (entry:=budgets.get(role))
              else (PER_CHANNEL,PER_CHANNEL) for role,*_ in queries]
    cursor = db.execute('SELECT position,occurrence,vector FROM windows WHERE vector IS NOT NULL ORDER BY position')
    while rows:=cursor.fetchmany(256):
        matrix = np.stack([np.frombuffer(blob,dtype='<f4') for _,_,blob in rows])
        scores = np.einsum('ij,kj->ik',matrix,vectors)
        for row_scores,(position,occurrence,_) in zip(scores,rows,strict=True):
            source = corpus[position]
            claims = {m['role'] for m in source['mentions']}
            claims.update(m['speaker'] for m in source['speech'] if m['speaker'] not in (None,'narrator'))
            for query_no,(role,_,_,scope,frame) in enumerate(queries):
                if (not in_scene(scope,source['scene'])
                        or frame is not None and frames[source['scene']]!=frame
                        or frame is None and claims and role not in claims):
                    continue
                channel = 0 if source['id'] in linked.get(role,{}) else 1
                heap = heaps[query_no][channel]
                candidate = (float(row_scores[query_no]),-position,occurrence)
                if len(heap)<limits[query_no][channel]:
                    heapq.heappush(heap,candidate)
                else:
                    heapq.heappushpop(heap,candidate)
    results = []
    for known,open_hits in heaps:
        results.append([{'id':hit[2],'rank':index+1,'channel':channel,'similarity':round(hit[0],6)}
                        for channel,items in (('linked',known),('open',open_hits))
                        for index,hit in enumerate(sorted(items,reverse=True))])
    return results


def query_batches(db, runtime, row, corpus, linked, queries, head, binding, frames, budgets):
    for start in range(0,len(queries),BATCH):
        batch = queries[start:start+BATCH]
        query_key = key([binding,batch])
        cached = db.execute('SELECT hits FROM query_batches WHERE fingerprint=?',(query_key,)).fetchone()
        if cached is not None:
            found = json.loads(cached[0])
        else:
            vectors,_ = embedding_setup.embed(runtime,row,[item[2] for item in batch],query=True,head=head)
            found = rank(db,corpus,linked,vectors,batch,frames,budgets)
            with db:
                db.execute('INSERT INTO query_batches VALUES (?,?)',(query_key,json.dumps(found)))
            fault('after_cast_embedding_queries')
        yield from zip(batch,found,strict=True)


def collect(store,analysis,record,checkpoint,*,discovery=False,previous=None):
    """Return only source identifiers and coverage after the native worker exits."""
    linked,corpus = cast_evidence.scan(analysis,whole_edition=True,viewpoint_evidence=discovery,
        exact_named_subjects=discovery,authored_quotations=discovery,verify_ownership=discovery,verify_reporting=discovery,
        bind_indefinite_references=discovery)
    if discovery:
        # Adjacency alone is a search lead, not an already established link.
        linked = {role:{identifier:entry for identifier,entry in entries.items() if entry[1]}
                  for role,entries in linked.items()}
    budgets = retrieval_budgets(linked)
    keys = [cast_evidence.occurrence_id(entry) for entry in corpus]
    edition = analysis.document
    binding = key([INDEX_REVISION,record['identity'],edition.json()])
    seeds = list(query_roles(analysis))
    roles = {entry['role']:entry for entry,_ in seeds}
    questions = cast_evidence.dossier_questions(cast_evidence.ROLE_EVIDENCE_REVISION)
    queries = [(entry['role'],group,f'In the story, evidence about {character}. {question}',
                entry['scene_scope'],entry['viewpoint'][0] if 'viewpoint' in entry else None)
               for entry,character in seeds for group,(_,_,question) in questions.items()]
    focused = [(entry['role'],group,f'In the story, evidence about {character}. {question}',
                entry['scene_scope'],None)
               for entry,character in seeds if discovery and budgets.get(entry['role'],{}).get('scenes',0)>1
               for group,question in FOCUSED_LINKED_QUESTIONS.items()
               if group in questions]
    frames = analysis.discovery['frames_by_scene']
    # Corrected speakers can change eligibility and ranking without changing the indexed words.
    query_binding = key([REVISION,RANK_REVISION,binding,[entry['id'] for entry in corpus],
                         {role:sorted(entries) for role,entries in linked.items()},budgets,frames,discovery])
    ranking = key([query_binding,queries,focused])
    if (previous and previous.get('binding')==binding and previous.get('ranking_sha256')==ranking
            and previous.get('rank_revision')==RANK_REVISION):
        return previous
    recipe,row,head = embedding_setup.verified_recipe(store,record)
    path = checkpoint.with_name('cast-evidence.sqlite') if checkpoint else None
    if path and (path.is_symlink() or path.is_junction() or path.exists() and not path.is_file()):
        raise Error('unsafe_path','The character evidence index must be a private regular file.')
    coverage = {}
    results = {}
    try:
        with closing(sqlite3.connect(path or ':memory:')) as db:
            with db:
                db.execute('CREATE TABLE IF NOT EXISTS index_identity (fingerprint TEXT PRIMARY KEY)')
                db.execute('CREATE TABLE IF NOT EXISTS windows (position INTEGER PRIMARY KEY, '
                           'occurrence TEXT NOT NULL, vector BLOB, skipped TEXT)')
                db.execute('CREATE TABLE IF NOT EXISTS query_batches (fingerprint TEXT PRIMARY KEY, hits TEXT NOT NULL)')
                if db.execute('SELECT fingerprint FROM index_identity').fetchall()!=[(binding,)]:
                    db.execute('DELETE FROM index_identity')
                    db.execute('DELETE FROM windows')
                    db.execute('DELETE FROM query_batches')
                    db.execute('INSERT INTO index_identity VALUES (?)',(binding,))
                db.execute('DELETE FROM windows WHERE position>=?',(len(keys),))
            if corpus:
                with LocalTextRuntime(recipe,store.root/'runtime') as runtime:
                    embed_windows(db,runtime,row,corpus,keys,edition.title,head)
                    for (role,group,_,_,_),hits in query_batches(
                        db,runtime,row,corpus,linked,queries,head,query_binding,frames,budgets
                    ):
                        entry = results.setdefault(role,{**roles[role],'groups':{},
                            'retrieval_budget':budgets.get(role,{'scenes':0,'linked':PER_CHANNEL,'open':PER_CHANNEL})})
                        entry['groups'][group] = hits
                    for (role,group,_,_,_),hits in query_batches(
                        db,runtime,row,corpus,linked,focused,head,query_binding,frames,budgets
                    ):
                        groups = results[role]['groups']
                        # The narrower questions can use established names and
                        # relationships. Broad retrieval still supplies open leads.
                        groups[group] = [hit for hit in hits if hit['channel']=='linked'] + [
                            hit for hit in groups[group] if hit['channel']=='open']
            for block in edition.blocks:
                chapter = block.locator.get('chapter_id') or block.chapter
                count = coverage.setdefault(chapter,{'title':block.chapter,'indexed':0,'unavailable':0,'excluded_blocks':0})
                if block.issue or block.role!='body':
                    count['excluded_blocks'] += 1
            for position,skipped in db.execute('SELECT position,skipped FROM windows ORDER BY position'):
                coverage[corpus[position]['chapter']]['unavailable' if skipped else 'indexed'] += 1
    except (sqlite3.Error, json.JSONDecodeError) as error:
        raise Error('embedding_index','The saved character evidence index could not be read or committed.',
                    'Check free space and the job state before resuming.') from error
    return {'revision':REVISION,'rank_revision':RANK_REVISION,'profile':row['profile'],'binding':binding,
            'ranking_sha256':ranking,'portrayal_queries':True,
            **({'purpose':'additional_evidence'} if discovery else {}),
            'source_sha256':edition.source_sha256,'chapters':dict(coverage),'roles':list(results.values())}
