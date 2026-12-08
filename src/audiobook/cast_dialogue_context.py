"""Sample source-owned speech for creative casting without requiring a biography claim."""
from collections import defaultdict
from math import isqrt
import re

from .core import digest


def samples(analysis,roles):
    if not roles or not hasattr(analysis,'source_spans'):
        return {}
    rows=defaultdict(list)
    for block in analysis.blocks.values():
        if block.role!='body' or block.issue:
            continue
        # Match reading precedence, including manual reassignment and narrator
        # overrides. Never borrow a neighbor's words from an overlapping quote.
        spans=analysis.source_spans(block)
        bounds=sorted({edge for row in spans for edge in (row['start'],row['end'])})
        hidden=[row for row in block.locator.get('inline_semantics',()) if row['kind']=='hidden']
        segments=[]
        for start,end in zip(bounds,bounds[1:]):
            owner=next((row for row in reversed(spans) if row['start']<=start<end<=row['end']),None)
            if (not owner or owner.get('speaker') not in roles or owner.get('shared_dialogue')
                    or owner.get('basis') in ('reporting_clause','narrated_action','unverified_dialogue')
                    or any(row['source_start']<end and start<row['source_end'] for row in hidden)):
                continue
            speaker=owner['speaker']
            if segments and segments[-1][0]==speaker and segments[-1][2]==start:
                segments[-1]=(speaker,segments[-1][1],end)
            else:
                segments.append((speaker,start,end))
        for speaker,start,end in segments:
            first=start+len(block.source[start:end])-len(block.source[start:end].lstrip())
            last=end-len(block.source[first:end])+len(block.source[first:end].rstrip())
            if first>=last:
                continue
            text=block.source[first:last]
            if not re.search(r'[^\W\d_]',text):
                continue
            # A complete short line is useful. A long line contributes one exact
            # word-bounded excerpt; keep its source offsets alongside the words.
            if len(text)>240:
                text=text[:241].rsplit(maxsplit=1)[0]
                last=first+len(text)
            row={'words':text,'chapter':block.locator.get('chapter_id') or block.chapter,
                 'scene':analysis.discovery.get('block_scenes',{}).get(block.id),
                 'source':{'block':block.id,'start':first,'end':last,'sha256':digest(text.encode())}}
            rows[speaker].append(row)
    return {role:select(rows.get(role,[])) for role in roles}


def select(rows):
    """Give frequent roles more coverage, with scene and vocabulary diversity."""
    unique={}
    for row in rows:
        unique.setdefault(' '.join(row['words'].casefold().split()),row)
    available=list(unique.values())
    limit=min(10,2+isqrt(len(rows)))
    budget=min(1800,400+160*isqrt(len(rows)))
    pool=[row for row in available if len(row['words'].split())>=4] or available
    words=set();scenes=set();chosen=[]
    while pool and len(chosen)<limit:
        eligible=[row for row in pool if len(row['words'])<=budget]
        if not eligible:
            break
        def score(row):
            tokens=set(re.findall(r'[^\W\d_]+',row['words'].casefold()))
            return ((row['chapter'],row['scene']) not in scenes,len(tokens-words),len(tokens))
        row=max(eligible,key=score)
        chosen.append(row);pool.remove(row);budget-=len(row['words'])
        words.update(re.findall(r'[^\W\d_]+',row['words'].casefold()))
        scenes.add((row['chapter'],row['scene']))
    return {'occurrences':len(rows),'samples':chosen}
