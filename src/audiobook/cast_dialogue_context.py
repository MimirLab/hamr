"""Sample source-owned speech for creative casting without requiring a biography claim."""
from collections import defaultdict
from math import isqrt
import re

from .core import digest


def samples(analysis,roles):
    if not roles or not hasattr(analysis,'source_spans'):
        return {}
    from .cast_analysis import weak_context

    uncertain={row['id'] for row in analysis.discovery.get('quotation_fragments',()) if weak_context(row)}
    uncertain_parts=defaultdict(list)
    for row in analysis.discovery.get('quotation_fragments',()):
        if row.get('id') in uncertain:
            for part in row['parts']:
                uncertain_parts[part['block']].append(part)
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
                    or owner.get('basis') in ('reporting_clause','narrated_action','unverified_dialogue','enhanced_cast')
                    or owner.get('fragment') in uncertain
                    or owner.get('basis')=='contextual_speaker' and any(
                        row['start']<end and start<row['end'] for row in uncertain_parts[block.id])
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
            context={}
            for name,left,right in (('before',max(0,first-96),first),('after',last,min(len(block.source),last+64))):
                if left<right and not any(row['source_start']<right and left<row['source_end'] for row in hidden):
                    context[name]=block.source[left:right]
            row={'words':text,'speaker':analysis.roles[speaker]['label'],
                 'surrounding_context':context,'chapter':block.locator.get('chapter_id') or block.chapter,
                 'scene':analysis.discovery.get('block_scenes',{}).get(block.id),
                 'source':{'block':block.id,'start':first,'end':last,'sha256':digest(text.encode())}}
            rows[speaker].append(row)
    return {role:select(rows.get(role,[])) for role in roles}


def select(rows):
    """Balance brief and extended speech within presence, scene and text budgets."""
    unique={}
    for row in rows:
        unique.setdefault(' '.join(row['words'].casefold().split()),row)
    available=list(unique.values())
    limit=min(10,2+isqrt(len(rows)))
    budget=min(1800,400+160*isqrt(len(rows)))
    pool=list(available)
    def brief(row):
        return len(row['words'].split())<4
    # An event with many terse exchanges is not a whole-book personality.
    # Allocate by the spread of each speech length across source scenes.
    sizes={kind:len({(row['chapter'],row['scene']) for row in available if brief(row)==kind})
           for kind in (False,True)}
    total=sum(sizes.values())
    counts={kind:0 for kind,size in sizes.items() if size}
    words=set();scenes=set();chosen=[]
    while pool and len(chosen)<limit:
        def cost(row):
            return len(row['words'])+sum(map(len,row.get('surrounding_context',{}).values()))
        eligible=[row for row in pool if cost(row)<=budget]
        if not eligible:
            break
        missing={kind for kind,count in counts.items() if not count}
        reserve={kind:min(cost(row) for row in eligible if brief(row)==kind)
                 for kind in missing if any(brief(row)==kind for row in eligible)}
        # Keep space for an unrepresented speech length when an exact pair
        # fits. A short reply's surrounding context counts too; never trim it
        # or an expanded line merely to satisfy the balance.
        affordable=[row for row in eligible if all(
            cost(row)+amount<=budget for kind,amount in reserve.items() if kind!=brief(row))]
        if affordable:
            eligible=affordable
        if limit-len(chosen)<=len(missing):
            pending=[row for row in eligible if brief(row) in missing]
            if pending:
                eligible=pending
        def score(row):
            tokens=set(re.findall(r'[^\W\d_]+',row['words'].casefold()))
            # A length's deficit follows its scene coverage, so one answer
            # or one unusually talkative event cannot dominate the role.
            deficit=(len(chosen)+1)*sizes[brief(row)]-counts[brief(row)]*total
            return (deficit,(row['chapter'],row['scene']) not in scenes,len(tokens-words),len(tokens))
        row=max(eligible,key=score)
        chosen.append(row);pool.remove(row);budget-=cost(row)
        counts[brief(row)]+=1
        words.update(re.findall(r'[^\W\d_]+',row['words'].casefold()))
        scenes.add((row['chapter'],row['scene']))
    return {'occurrences':len(rows),'samples':chosen}
