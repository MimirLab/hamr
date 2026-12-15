"""Review game messages in the saved text. EPUB styles are manual selections only."""
from collections import defaultdict
from itertools import chain, groupby, pairwise
from pathlib import Path
import re

from .core import Error, digest, filehash, key
from .dialogue_identity import CHAPTER, person_name
from .importers import epub
from .source_math import MATH_SPANS
from .spoken_forms import ABILITY_RARITY, number


ROLE = 'system:game-interface'
GAME_CUE = re.compile(
    r'^(?:Warning\s*!|Level[- ]up\s*!|(?:Initializing|Scanning|Terraforming)\b|'
    r'(?:Essence|Soul|Class) (?:Level|Skill|Weapon)\b|Law comprehended\s*!|'
    r'You have entered\b|Health (?:effect|under)\b|'
    r'.{1,90}\((?:Monster|Item|Active|Passive)\)(?:\s*\[|[.!:\s]*$))',re.I)
OPEN_QUOTE = ('"', '“', '‘', '«')
IMPACT_WORD = r'(?:ba+n+g+|(?:ka-?)?bo{2,}m+|crack|crash|clang|thud|thump)'
IMPACT_SOUND = re.compile(rf'{IMPACT_WORD}(?:[\s.!?…–—-]+{IMPACT_WORD})*[.!?…]+',re.I)
PRINTED_LABEL = re.compile(rf'(?<=[\w)])[ \t]+\[(?P<label>{ABILITY_RARITY}|Mythic|Signature)\](?P<colon>:)?'
                           r'(?=[ \t\n,.!?;…]|$)')
LABEL_PROTECTED = {'hidden','literal','note_reference','pronunciation_hint','lexicon_hint','ruby',*MATH_SPANS}
ITEM_TITLE = re.compile(
    r'^(?:This|The) (?:Skill )?(?:Scroll|Tome|Manual|Manuscript) '
    r'(?:contains|teaches|grants) (?:the )?'
    r'(?:(?:Common|Uncommon|Rare|Epic|Legendary|Mythic|Unique) )?'
    r"(?:Skill|Spell|Technique)\s+(?P<title>‘[^’\n]+’|'[^'\n]+')"
    r'(?:,\s+|\s+)(?:an?|the)\s+',re.I)
CLASS_RARITY = rf'\[(?:{ABILITY_RARITY}|Mythic|Signature)\]'
CLASS_TITLE = r'[^\W\d_][\w\x27’ -]{0,60}'
CLASS_HEADING = re.compile(rf'Class:[ \t]+{CLASS_TITLE}[ \t]+{CLASS_RARITY}',re.I)
CLASS_RANKED_HEADING = re.compile(rf'{CLASS_TITLE}[ \t]+{CLASS_RARITY}',re.I)
CLASS_OPTION = re.compile(rf'[ \t]*{CLASS_TITLE}[ \t]+{CLASS_RARITY}:[ \t]*(?=\S)',re.I)
CLASS_PROMPT = re.compile(
    r'\b(?:select|choose) (?:your|a) (?:foundational |starting |base )?class(?: evolution| path)?[.:!]'
    r'|\bgrants? you (?:a|the) choice of (?:its |a |the )?(?:signature |special )?class path[.:!]'
    r'|\bclass evolutions? unlocked[.!]',re.I)
CLASS_EVOLUTIONS = re.compile(r'\b(?:(?:common|possible|first|class) ){0,3}evolutions:[ \t]+\S',re.I)
CLASS_FEATURE = r'(?:Soul Weapon|Class Skill|Class Ability)'
CLASS_FEATURE_ROW = re.compile(rf'^{CLASS_FEATURE}:[ \t]+\S',re.I)
CLASS_FEATURE_UPGRADE = re.compile(rf'{CLASS_FEATURE} Upgrades?:',re.I)
CLASS_FEATURE_DETAIL = re.compile(rf'[ \t]*{CLASS_TITLE}:[ \t]*(?=\S)',re.I)
CLASS_FEATURE_FORM = re.compile(rf'[ \t]*(?:New )?{CLASS_FEATURE} Form:[ \t]*(?=\S)',re.I)
ESSENCE_LEVEL_ROW = re.compile(r'Essence Level[ \t]+[0-9][0-9,]*',re.I)
CLASS_FIELD = re.compile(r'Class:[ \t]+\S.*',re.I)
SIGNATURE_FIELD = re.compile(r'Signature Title:[ \t]+\S.*',re.I)
NUMERIC_STAT = re.compile(r'(Vitality|Regeneration|Strength|Dexterity|Speed|Health):[ \t]+[0-9]+(?:\.[0-9]+)?',re.I)
RANKING_CONTEXT = re.compile(r'\b(?:leaderboard|(?:world|global|server|guild|faction|regional) rankings?)\b',re.I)
RANKING_HEADER = re.compile(
    r'(?:the )?top (?P<count>[1-9][0-9]?)(?: (?:players|people|ranks|entries|competitors))?'
    r'(?: (?:appeared|were shown|were displayed|loaded)(?: (?:before|for) (?:him|her|them))?)?:',re.I)
RANKING_ENTRY = re.compile(r'(?:(?P<ordinal>[1-9][0-9]?)\.[ \t]+)?(?P<name>[^()]+?)[ \t]+\([A-Z](?:[0-9]|[-+])?\)')
RANKING_LOOKUP = re.compile(r'\b(?:checked|viewed|opened|consulted|looked at|pulled up)\b',re.I)
RANKING_SCREEN = re.compile(r'\b(?:beacon|in-game (?:menu|screen|leaderboard))\b',re.I)
RANKING_POSITION = re.compile(r'\b(?:world|global|server|guild|faction|regional) rank(?:ings?)?\b',re.I)
PAPER_READING = re.compile(
    r"\b(?:read|studied|copied|checked|opened|unfolded|looked at)\b[ \t]+"
    r"(?:[\w’'-]+[ \t]+){0,7}"
    r"(?:paper|sheet of paper|notebook|ledger|letter|written report|printed (?:list|catalogue|catalog))\b",re.I)
QUEST_REWARD = re.compile(r'Rewards?:[ \t]+(?=[^\n]*\bquest\b)[^\n]*\bvalidated by (?:the )?system\b[^\n]*',re.I)
QUEST_FOOTER = re.compile(r'(?:And )?(?:below|beneath|underneath) (?:it|all that|the reward|the quest)[ \t]*[:—–]',re.I)
QUEST_PARTICIPANTS = re.compile(r'Participants:[ \t]+([1-9][0-9]{0,5})',re.I)
QUEST_TEAMS = re.compile(r'Teams:[ \t]+([1-9][0-9]{0,5})',re.I)
QUEST_CLEARED = re.compile(r"Quest:[ \t]+(?P<title>['‘][^'’\n]{1,120}['’]) has been (?:cleared|completed)!",re.I)
QUANTITY_REWARD = re.compile(r'[1-9][0-9,]{0,8}[ \t]+[A-Za-z][^.!?"“”\n]{1,80}')
REWARD_DISPENSAL = re.compile(r'Dispensing(?:…|\.{3}|[.!])',re.I)
HEALTH_THRESHOLD = re.compile(r'Health (?:under|below) [1-9][0-9]{0,2}%[.!]?',re.I)
EFFECT_ACTIVATION = re.compile(r'[A-Z][\w’\x27-]*(?: [A-Z][\w’\x27-]*){0,5} [Aa]ctivated!')
STAT_PERCENT = re.compile(r'(Vitality|Regeneration|Strength|Dexterity|Speed|Health) (?:increased|decreased) '
                          r'[1-9][0-9]*(?:\.[0-9]+)?%[.!]?',re.I)
MONSTER_NAME = re.compile(rf'{CLASS_TITLE}[ \t]+\(Monster\)',re.I)
LAW_HEADING = re.compile(r'(?:(?:Key|Known) )?Laws:?',re.I)
LAW_FIELD = re.compile(rf'(?:Major|Minor|Elemental) Law of {CLASS_TITLE}'
                       rf'(?:[ \t]+\((?:Major|Minor|Elemental) Law of {CLASS_TITLE}\))?',re.I)
SKILL_DESCRIPTION = re.compile(r'(?:A|An|The) [^.!?\n]{1,55}\b(?:forged|woven|made|imbued|charged|formed)\b'
                               r'[^\n]{3,180}[.!]')
FACTION_FIELD = re.compile(rf'Faction:[ \t]+{CLASS_TITLE}',re.I)
ITEM_DESCRIPTION = re.compile(r'(?:This [\w -]{1,30} (?:can be redeemed|contains|grants|teaches)\b'
                              r'|Grants (?:an increase of|the bearer|the wearer)\b'
                              r'|(?:A|An) [\w -]{1,40} (?:made|forged|woven|grown) (?:of|from|with)\b)'
                              r'[^\n]{4,330}[.!]')
SKILL_PANEL_CONTEXT = re.compile(r'(?:(?:Essence )?Level[ \t]+[0-9][0-9,]*|Laws:[ \t]+\S.*)',re.I)
PANEL_SKILL_ROW = re.compile(rf'{CLASS_TITLE}[ \t]+\((?:Active|Passive)\)[ \t]+{CLASS_RARITY}',re.I)
ITEM_GRADE_ROW = re.compile(rf'{CLASS_TITLE}[ \t]+\([A-Z](?:[0-9]|[-+])?\)')
ITEM_SKILL_DESCRIPTION = re.compile(rf'Teaches the (?:{ABILITY_RARITY}|Mythic|Signature) Skill:[ \t]+\S',re.I)
MAP_TITLE_WORD = r'[A-Z][^\W\d_]*(?:[-\x27’][^\W\d_]+)*'
MAP_READOUT = re.compile(
    r'(?:^|[.!?][ \t]+)(?i:(?:the|his|her|their) (?:mini[ -]?map|in-game map) (?:reads?|displayed))'
    rf'[ \t]*[:—–][ \t]*(?P<label>{MAP_TITLE_WORD}(?:[ \t]+(?:(?:of|the|and|de)[ \t]+)?'
    rf'{MAP_TITLE_WORD}){{1,5}})(?=[.!?]?[ \t]*$)')


def paragraph_location(row):
    # Never join adjacent fragments across a source boundary.
    return row['chapter'],row['locator'].get('occurrence'),row['locator'].get('path')


def simple_labels(source):
    for match in PRINTED_LABEL.finditer(source):
        start,end = match.span()
        row_start = source.rfind('\n',0,start)+1
        row_end = source.find('\n',end)
        if row_end<0:
            row_end = len(source)
        row = source[row_start:row_end]
        if '->' in row or '→' in row:
            continue
        tail = source[end:row_end].lstrip()
        punctuation = '.' if match['colon'] or not tail else ('' if tail[0] in ',.!?;…' else ',')
        yield start,end,', '+match['label']+punctuation


def label_readings(block, assignments, *, extended=False, headings=False, details=False, affliction_ranks=False):
    """Speak eligible printed labels inside a verified game-interface assignment."""
    interface = [(row['start'],row['end']) for row in assignments if row['speaker']==ROLE]
    if not interface:
        return []
    from .interface_readings import readings

    candidates = (readings(block.source,headings=headings,details=details,affliction_ranks=affliction_ranks)
                  if extended else simple_labels(block.source))
    return _project_readings(block,interface,candidates,'Printed game-interface label')


def _project_readings(block, interface, candidates, origin):
    protected = [(row['source_start'],row['source_end']) for row in block.locator.get('inline_semantics',())
                 if row['kind'] in LABEL_PROTECTED]
    return [{'kind':'typed_reading','source_start':start,'source_end':end,
             'source':block.source[start:end],'reading':value,'origin':origin}
            for start,end,value in candidates
            if any(a<=start and end<=b for a,b in interface)
            and not any(a<end and start<b for a,b in protected)]


def completion_readings(blocks, casting, overrides, *, explicit_total=False):
    """Bind standalone counts to the adjacent task in the same display."""
    from .interface_readings import CLEARANCE_TASK, completion_counts

    result = {}
    previous_task = None
    for block in blocks:
        is_task = CLEARANCE_TASK.fullmatch(block.source.strip())
        location = (block.locator.get('occurrence'),block.locator.get('path'))
        if ((not is_task and '/' not in block.source) or block.id in overrides
                or block.role!='body' or block.issue
                or any(row['kind'] in LABEL_PROTECTED for row in block.locator.get('inline_semantics',()))):
            previous_task = None
            continue
        assignments = (*casting.displayed.get(block.id,()),*casting.manual.get(block.id,()))
        start = len(block.source)-len(block.source.lstrip())
        end = len(block.source.rstrip())
        interface = [(row['start'],row['end']) for row in assignments
                     if row['speaker']==ROLE and row['start']<=start and row['end']>=end]
        if not interface:
            previous_task = None
            continue
        candidates = completion_counts(block.source,after_task=previous_task==location,explicit_total=explicit_total)
        if edits := _project_readings(block,interface,candidates,'Printed game-interface objective count'):
            result[block.id] = edits
        previous_task = location if is_task else None
    return result


def displayed_title(document, block, fragment, *, unified):
    # Older saved policies trusted complete display titles in EPUB paragraphs only.
    return (unified or document.format=='epub') and quoted_display_title(block.source,fragment)


def skill_title(source, start, fragment):
    # A quoted skill label inside a numerical game breakdown is a title.
    # Require the whole itemization, an exact name and no speech punctuation.
    if (fragment.get('speaker') or fragment.get('basis') or fragment.get('turn')
            or fragment.get('continued') or fragment.get('mixed_delimiters') or len(fragment['parts'])!=1):
        return False
    part, = fragment['parts']
    a,b=part['start']-start,part['end']-start
    if not 0<=a<b<=len(source):
        return False
    # A definite noun inside an addressed task field can be quoted for
    # naming, just like a skill in a score breakdown. Never infer this
    # from quotation marks alone, or from an entire quoted sentence.
    if (re.fullmatch(r"""[‘'][A-Z][\w-]*(?: [A-Z][\w-]*){0,3}[’']""",source[a:b])
            and not re.fullmatch(r"yes|no|stop|help|wait|go",source[a+1:b-1],re.I)
            and re.search(r"\b(?:the|called|named) $",source[:a],re.I)
            and re.search(r"\b(?:description|objective|effect): [^.!?]{0,280}\byou(?:r)?\b[^.!?]*$",source[:a],re.I)):
        return True
    if (re.match(r'^(?:(?:System|Game|HUD|Interface): .{0,120}: )?\d+ (?:stats?|points?|xp) (?:for|from) ',source,re.I)
            and re.search(r'\btotal \d+ (?:stats?|points?|xp)\b[^.!?]{0,60}\b(?:skill|ability) $',source[:a],re.I)
            and re.fullmatch(r"""[‘“"'][A-Z][\w-]*(?: [\w-]+){0,4}[’”"']""",source[a:b])
            and re.fullmatch(r'(?:,? (?:making|giving|for) [\w ]{0,20}\d+)?[.!]?',source[b:],re.I)):
        return True
    return False


def quoted_display_title(source, fragment):
    """Recognize a title printed within a complete item or quest display."""
    if (fragment.get('speaker') is not None or fragment.get('basis') or fragment.get('turn')
            or fragment.get('continued') or fragment.get('mixed_delimiters') or len(fragment['parts'])!=1):
        return False
    part, = fragment['parts']
    if title:=QUEST_CLEARED.fullmatch(source):
        return (part['start'],part['end'])==title.span('title')
    title = ITEM_TITLE.match(source)
    if title is None:
        return False
    name = title['title'][1:-1].removesuffix(',')
    if not name or not name[0].isupper() or any(mark in name for mark in ',.!?:;'):
        return False
    return (part['start'],part['end'])==title.span('title')


def protected_blocks(plan, paragraphs):
    protected = {part['block'] for fragment in plan['full_cast']['quotation_fragments']
                 for part in fragment['parts']
                 if part['block'] not in paragraphs
                 or not quoted_display_title(paragraphs[part['block']].source,fragment)}
    for unit in plan['utterances']:
        cast = unit.get('cast')
        if cast and cast['speaker']!='narrator':
            protected.update(part['block'] for part in cast['reading_parts'])
    protected.update(span['block'] for span in saved_assignments(plan))
    return protected


def saved_assignments(plan):
    config = plan['policy']['full_cast']
    if isinstance(config,dict):
        yield from config.get('spans',())
        for role in config.get('roles',{}).values():
            if isinstance(role,dict):
                yield from role.get('displayed_spans',())


def manual_styles(job, requested, eligible):
    """Read layout only for an explicit style inventory or user selection."""
    saved = job['document']
    if saved['format']!='epub':
        raise Error('cast_display_format','Manual paragraph styles require an EPUB.')
    styles = {}
    fresh = epub(Path(job['snapshot']), paragraph_styles=styles)
    if fresh.source_sha256!=saved['source_sha256']:
        raise Error('snapshot_changed','The EPUB changed during style selection.')
    groups = defaultdict(list)
    for block in fresh.blocks:
        if block.id not in eligible or eligible[block.id].source!=block.source:
            continue
        loc = block.locator
        layout = styles.get((loc.get('occurrence'),loc.get('path'),loc.get('dom_rank')))
        if layout and layout[0]:
            groups[layout[0]].append(block)
    selected = {' '.join(sorted(set(name.split()))) for name in requested}
    if selected - groups.keys():
        raise Error('cast_display_style','Choose a named style with eligible paragraphs from --list-styles.')
    if selected:
        return {b.id:f'Manually selected EPUB style {name}.' for name in selected for b in groups[name]}
    return [{'style':name, 'eligible':len(rows), 'examples':[b.source.strip() for b in rows[:2]]}
            for name,rows in sorted(groups.items())]


def assigned_interface_blocks(job):
    """Use exact, already assigned display paragraphs as structural evidence."""
    config = job['plan']['policy']['full_cast']
    if not isinstance(config,dict):
        return set()
    role = config.get('roles',{}).get(ROLE)
    displayed = role.get('displayed_spans',()) if isinstance(role,dict) else ()
    manual = (span for span in config.get('spans',()) if span['speaker']==ROLE)
    quoted = {part['block'] for fragment in job['plan']['full_cast']['quotation_fragments']
              for part in fragment['parts']}
    blocks = {row['id']:row['source'] for row in job['document']['blocks'] if row['id'] not in quoted}
    assigned = set()
    for span in chain(displayed,manual):
        block = span['block']
        source = blocks.get(block)
        if (source and source.strip() and span['start']==len(source)-len(source.lstrip())
                and span['end']==len(source.rstrip())
                and span['expected_source_sha256']==digest(source.strip().encode())):
            assigned.add(block)
    return assigned


def adjacent_skill_changes(source_blocks, readable):
    from .interface_readings import is_detailed_skill_change

    for first,second in pairwise(source_blocks):
        header,row = readable.get(first['id']),readable.get(second['id'])
        if (header and row and header.chapter==row.chapter
                and is_detailed_skill_change(header.source,row.source)):
            yield header.id
            yield row.id


def class_catalogue_options(source_blocks, visible):
    """Look for repeated choices under an actual class prompt."""
    ordered = [visible.get(row['id']) for row in source_blocks]
    location = list(map(paragraph_location,source_blocks))

    def follows_prompt(index):
        return any(location[prior]==location[index] and (block:=ordered[prior])
                   and CLASS_PROMPT.search(block.source) for prior in range(max(0,index-4),index))

    def catalogue_runs(indices, stride):
        for _,group in groupby(enumerate(indices),lambda row:(location[row[1]],row[1]-stride*row[0])):
            yield [index for _,index in group]

    pairs = []
    ranked = []
    for index,block in enumerate(ordered):
        if block is None:
            continue
        if CLASS_OPTION.match(block.source):
            ranked.append(index)
        if (index+1>=len(ordered) or location[index]!=location[index+1]
                or not CLASS_HEADING.fullmatch(block.source.strip()) or not (description:=ordered[index+1])):
            continue
        if CLASS_EVOLUTIONS.search(description.source):
            pairs.append(index)

    for indices in catalogue_runs(pairs,2):
        if len(indices)>=2 and follows_prompt(indices[0]):
            for index in indices:
                yield ordered[index+1].id

    for indices in catalogue_runs(ranked,1):
        start = indices[0]
        next_block = ordered[start+1] if start+1<len(ordered) and location[start+1]==location[start] else None
        if (len(indices)>=2 or (next_block and CLASS_FEATURE_ROW.match(next_block.source.strip()))) and follows_prompt(start):
            yield from (ordered[index].id for index in indices)

    # An evolution choice can put the description and each upgrade in its own paragraph.
    expanded = []
    for index,heading in enumerate(ordered[:-4]):
        if (not heading or location[index]!=location[index+4]
                or not CLASS_RANKED_HEADING.fullmatch(heading.source.strip())):
            continue
        description,upgrade,detail,form = ordered[index+1:index+5]
        if (not all((description,upgrade,detail,form))
                or not CLASS_FEATURE_UPGRADE.fullmatch(upgrade.source.strip())
                or not CLASS_FEATURE_DETAIL.match(detail.source)
                or not CLASS_FEATURE_FORM.match(form.source)):
            continue
        expanded.append(index)
    for indices in catalogue_runs(expanded,5):
        if len(indices)>=2 and follows_prompt(indices[0]):
            for index in indices:
                yield from (block.id for block in ordered[index:index+5])


def structured_display_fields(source_blocks, available):
    """Recognize fields corroborated by neighboring game rows."""
    for source,rows in eligible_display_paragraphs(source_blocks,available):
        physical = physical_reading_starts(source)
        for i,(left,middle,right) in enumerate(zip(rows,rows[1:],rows[2:])):
            if i in physical or not all((left,middle,right)):
                continue
            head,field,tail = (block.source.strip() for block in (left,middle,right))
            if (' ' in head and person_name(head)==head
                    and ESSENCE_LEVEL_ROW.fullmatch(field) and CLASS_FIELD.fullmatch(tail)):
                yield left.id
            elif field.casefold() in ('key skills:','skills:'):
                if SKILL_PANEL_CONTEXT.fullmatch(head) and PANEL_SKILL_ROW.fullmatch(tail):
                    yield middle.id
            elif (field.casefold().startswith('prerequisites:')
                    and ITEM_GRADE_ROW.fullmatch(head) and ITEM_SKILL_DESCRIPTION.match(tail)):
                yield middle.id


def eligible_display_paragraphs(source_blocks, available):
    for _,scope in groupby(source_blocks,paragraph_location):
        rows = list(scope)
        yield rows,[available.get(row['id']) for row in rows]


def physical_reading_starts(source):
    return {start for index,row in enumerate(source) if PAPER_READING.search(row['source'])
            for start in range(index+1,index+4)}


def structured_status_panels(source_blocks, available):
    """Keep an unstyled identity header with the numeric fields of its status panel."""
    for source,rows in eligible_display_paragraphs(source_blocks,available):
        physical = physical_reading_starts(source)
        for index,(heading,level) in enumerate(pairwise(rows)):
            if not heading or not level or index in physical:
                continue
            name = heading.source.strip()
            if ' ' not in name or person_name(name)!=name or not ESSENCE_LEVEL_ROW.fullmatch(level.source.strip()):
                continue
            class_index = index+2
            if (class_index<len(rows) and (faction:=rows[class_index])
                    and FACTION_FIELD.fullmatch(faction.source.strip())):
                yield heading.id
                yield level.id
                yield faction.id
                continue
            if (class_index<len(rows) and (title:=rows[class_index])
                    and SIGNATURE_FIELD.fullmatch(title.source.strip())):
                class_index += 1
            if class_index>=len(rows) or not (class_row:=rows[class_index]) or not CLASS_FIELD.fullmatch(class_row.source.strip()):
                continue
            stats = set()
            end = class_index+1
            while (end<len(rows) and (stat:=rows[end]) and (field:=NUMERIC_STAT.fullmatch(stat.source.strip()))
                   and field[1].casefold() not in stats):
                stats.add(field[1].casefold())
                end += 1
            if len(stats)>=2:
                yield from (block.id for block in rows[index:end])


def ranking_lookup_cues(job):
    """Use visible narration as evidence, even when it contains a protected quotation."""
    quotations = defaultdict(list)
    for fragment in job['plan']['full_cast']['quotation_fragments']:
        for part in fragment['parts']:
            quotations[part['block']].append((part['start'],part['end']))
    for block in job['document']['blocks']:
        source = block['source']
        if (block['role']!='body' or block.get('issue') or source.lstrip().startswith(OPEN_QUOTE)
                or PAPER_READING.search(source)
                or any(span['kind'] in LABEL_PROTECTED for span in block['locator'].get('inline_semantics',()))):
            continue
        marks = [pattern.search(source) for pattern in (RANKING_POSITION,RANKING_LOOKUP,RANKING_SCREEN)]
        if all(mark and not any(start<mark.end() and mark.start()<end for start,end in quotations[block['id']])
               for mark in marks):
            yield block['id']


def structured_rankings(source_blocks, available, lookups):
    """Recognize an exact numbered roster after a printed game ranking cue."""
    for source,blocks in eligible_display_paragraphs(source_blocks,available):
        texts = [block.source.strip() if block else '' for block in blocks]
        physical = physical_reading_starts(source)
        for index,header in enumerate(texts):
            if index in physical:
                continue
            if header.startswith('1.') and any(row['id'] in lookups for row in source[max(0,index-3):index]):
                entries = []
                for text in texts[index:]:
                    entry = RANKING_ENTRY.fullmatch(text)
                    if not entry or not entry['ordinal']:
                        break
                    entries.append(entry)
                if len(entries)>=3 and all(entry['ordinal']==str(position) and person_name(entry['name'])
                                           for position,entry in enumerate(entries,1)):
                    yield from (block.id for block in blocks[index:index+len(entries)])
            if (not (count_match:=RANKING_HEADER.fullmatch(header))
                    or not any(RANKING_CONTEXT.search(text) for text in texts[max(0,index-2):index])):
                continue
            count = int(count_match['count'])
            if count<2 or index+count>=len(blocks):
                continue
            last = index+count
            numbered = [RANKING_ENTRY.fullmatch(text) for text in texts[index+1:last]]
            if not all(entry and entry['ordinal']==str(position) and person_name(entry['name'])
                       for position,entry in enumerate(numbered,1)):
                continue
            closing = RANKING_ENTRY.fullmatch(texts[last])
            if closing and closing['ordinal']==str(count) and person_name(closing['name']):
                yield from (block.id for block in blocks[index+1:last+1])
            elif (last+1<len(blocks) and (closing:=RANKING_ENTRY.fullmatch(texts[last+1])) and not closing['ordinal']
                  and person_name(closing['name']) and re.search(
                      rf'\bnumber[ \t]+(?:{count}|{re.escape(number(count))})\b',texts[last],re.I)):
                yield from (block.id for block in blocks[index+1:last])
                yield blocks[last+1].id


def structured_quest_counts(source_blocks, available):
    """Keep printed counters with a validated in-game quest reward."""
    for source,blocks in eligible_display_paragraphs(source_blocks,available):
        texts = [block.source.strip() if block else '' for block in blocks]
        physical = physical_reading_starts(source)
        for index,(participants,teams) in enumerate(pairwise(texts)):
            if not (people:=QUEST_PARTICIPANTS.fullmatch(participants)) or not (team_count:=QUEST_TEAMS.fullmatch(teams)):
                continue
            context = index-1
            if context>=0 and QUEST_FOOTER.fullmatch(texts[context]):
                context -= 1
            if (context>=0 and context not in physical and int(team_count[1])<=int(people[1])
                    and QUEST_REWARD.fullmatch(texts[context])):
                yield blocks[index].id
                yield blocks[index+1].id


def structured_quest_rewards(blocks, texts, physical):
    for index,text in enumerate(texts):
        if index in physical or not QUEST_CLEARED.fullmatch(text):
            continue
        for first in range(index+1,min(len(texts),index+3)):
            if texts[first].casefold() not in ('reward:','rewards:'):
                continue
            end = first+1
            while end<len(texts) and QUANTITY_REWARD.fullmatch(texts[end]):
                end += 1
            if end>first+1 and end<len(texts) and REWARD_DISPENSAL.fullmatch(texts[end]):
                yield blocks[index].id
                yield from (block.id for block in blocks[first:end+1])
            break


def structured_effects(blocks, texts, physical):
    for index,(threshold,activation) in enumerate(pairwise(texts)):
        if index in physical or not HEALTH_THRESHOLD.fullmatch(threshold) or not EFFECT_ACTIVATION.fullmatch(activation):
            continue
        end = index+2
        stats = set()
        while (end<len(texts) and (change:=STAT_PERCENT.fullmatch(texts[end]))
               and change[1].casefold() not in stats):
            stats.add(change[1].casefold())
            end += 1
        if len(stats)>=2:
            yield from (block.id for block in blocks[index:end])


def structured_monster_laws(blocks, texts, physical):
    for index,head in enumerate(texts[:-5]):
        if index in physical or not (MONSTER_NAME.fullmatch(head) and ESSENCE_LEVEL_ROW.fullmatch(texts[index+1])
                and LAW_HEADING.fullmatch(texts[index+2])):
            continue
        field = index+3
        while field<len(texts) and LAW_FIELD.fullmatch(texts[field]):
            field += 1
        if (field==index+3 or field+1>=len(texts) or texts[field].casefold() not in ('key skills:','skills:')
                or not PANEL_SKILL_ROW.fullmatch(texts[field+1])):
            continue
        end = field+2
        if end<len(texts) and SKILL_DESCRIPTION.fullmatch(texts[end]):
            noun = texts[field+1].partition(' (')[0].split()[-1]
            if re.match(rf'(?:A|An|The)[ \t]+(?:[\w-]+[ \t]+){{0,2}}{re.escape(noun)}\b',texts[end],re.I):
                end += 1
        yield from (block.id for block in blocks[index:end])


def structured_graded_catalogue(blocks, texts, physical):
    entries = [i for i,(title,description) in enumerate(pairwise(texts))
               if ITEM_GRADE_ROW.fullmatch(title) and ITEM_DESCRIPTION.fullmatch(description)]
    for first,middle,last in zip(entries,entries[1:],entries[2:]):
        if max(middle-first,last-middle)<=3 and not any(i in physical for i in range(first,last+2)):
            for index in (first,middle,last):
                yield blocks[index].id
                yield blocks[index+1].id


def structured_inspection_and_notices(source_blocks, available):
    for source,blocks in eligible_display_paragraphs(source_blocks,available):
        texts = [block.source.strip() if block else '' for block in blocks]
        physical = physical_reading_starts(source)
        for recognize,reason in ((structured_quest_rewards,'Printed quest completion or reward.'),
                                 (structured_effects,'Printed automatic activation and stat changes.'),
                                 (structured_monster_laws,'Field in a printed monster inspection.')):
            for block in recognize(blocks,texts,physical):
                yield block,reason
        for block in structured_graded_catalogue(blocks,texts,physical):
            yield block,'Graded item and description in the printed catalogue.'


def character_ranges(plan, sources):
    """Other readers use spoken offsets. Hold a whole block only if projection fails."""
    from .source_projection import SpanProjection

    spoken = {d['block']:d['spoken'] for d in plan.get('decisions',())}
    projections = {}
    for u in plan['utterances']:
        if u.get('cast',{}).get('speaker') in (None,'narrator',ROLE):
            continue
        for p in u['cast']['reading_parts']:
            block = p['block']
            if block not in projections:
                projections[block] = SpanProjection(spoken[block],sources[block])
            yield block,projections[block].span(p['start'],p['end'])


def supplement(job, spans, store, *, assigned=()):
    """Consider local suggestions only for otherwise unassigned body passages."""
    from . import cast_display_model as model
    from .jobs import document

    doc = document(job)
    blocks = doc.blocks
    plan = job['plan']
    texts = [b.source for b in blocks]
    reserved = defaultdict(list)
    titles = defaultdict(list)
    by_id = {b.id:b for b in blocks}
    for part in saved_assignments(plan):
        reserved[part['block']].append(part)
    cast = plan['full_cast']
    for q in cast['quotation_fragments']:
        for p in q['parts']:
            title = displayed_title(doc, by_id[p['block']], q, unified=cast.get('identity_revision',0)>=460)
            (titles if title else reserved)[p['block']].append({**p,'fragment':q})
    held = {b.id for b in blocks if b.issue or b.role!='body' or b.locator.get('speech_owner')}
    held.update(d['block'] for d in plan['decisions'] if d.get('action','speak')!='speak')
    for b in blocks:
        for part in b.locator.get('inline_semantics',()):
            if part['kind'] in LABEL_PROTECTED or part['kind']=='speech_owner':
                reserved[b.id].append(dict(start=part['source_start'],end=part['source_end']))
    for block,bounds in character_ranges(plan,{b.id:b.source for b in blocks}):
        if bounds:
            reserved[block].append(dict(start=bounds[0],end=bounds[1]))
        else:
            held.add(block)

    links = set()
    with model.session(store) as runtime:
        offers = list(model.proposals(texts,runtime,links=links))
    offers.extend(model.score_runs(['' if b.id in held or b.id in reserved else b.source for b in blocks]))
    enclosed = set(model.embedded(texts))
    offers.extend(enclosed)
    anchors = {i for i,b in enumerate(blocks) if b.id in assigned and b.id not in held}
    def conflicts(key, a, b):
        return key in held or any(
            a<p['end'] and p['start']<b and not (
                'fragment' in p and skill_title(by_id[key].source[a:b],a,p['fragment']))
            for p in reserved.get(key,()))

    # A broad offer may straddle an existing reading. Keep the reserved
    # words as context, and test complete statements on either side anew.
    def split_offers(proposed):
        for i,a,b in proposed:
            key = blocks[i].id
            if (key in reserved and key not in held and key not in titles
                    and (i,a,b) not in enclosed and conflicts(key,a,b)):
                cuts = [(max(a,p['start'])-a,min(b,p['end'])-a) for p in reserved[key]
                        if a < p['end'] and p['start'] < b]
                parts = model.closed_parts(texts[i][a:b], cuts)
                if len(parts)>1:
                    for lo,hi in parts:
                        yield i,a+lo,a+hi
                    continue
            yield i,a,b

    offers = list(split_offers(offers))
    protected = set()
    for i,a,b in offers:
        key = blocks[i].id
        if conflicts(key,a,b) or (key in titles and texts[i][a:b] != texts[i].strip()):
            protected.add((i,a,b))
    end = {}
    for i,a,b in model.supported(texts,offers,anchors,links=links,enclosed=enclosed,protected=protected,
                                 chapters=[b.chapter for b in blocks]):
        # Exchange evidence may narrow a mixed offer. Recheck the actual
        # coordinates against all existing readings, including saved choices.
        if a < end.get(i,0) or conflicts(blocks[i].id, a, b):
            continue
        end[i] = b
        spans.append(dict(block=blocks[i].id, start=a, end=b,
                          expected_source_sha256=digest(texts[i][a:b].encode()),
                          reason='Local game display with supporting game language.'))


def _review(job, spans):
    from .cast_replies import candidates

    blocks = {b['id']:b for b in job['document']['blocks']}
    additions = [dict(**r,text=blocks[r['block']]['source'][r['start']:r['end']]) for r in spans]
    examples = [dict(block=r['block'],chapter=blocks[r['block']]['chapter'],cue=True,
                     text=r['text']) for r in additions[:4]]
    styles = [dict(style='',eligible=len(spans),protected=0,cue_count=len(spans),
                   suggested_style=False,examples=examples)] if spans else []
    config = job['plan']['policy']['full_cast']
    base = config if isinstance(config,dict) else {}
    preview = dict(schema_version=2, job=job['id'], revision=job['revision'],
                   plan_sha256=job['plan']['plan_sha256'], source_sha256=job['document']['source_sha256'],
                   styles=styles, additions=additions)
    # Resolve replies over the same union of saved and newly proposed ranges
    # regardless of how a previous display was assigned.
    recipe = dict(roles=base.get('roles',{}),spans=[*base.get('spans',()),
                  *(dict(**s,speaker=ROLE) for s in spans)])
    preview['reply_candidates'] = list(candidates(job,recipe,key(preview)))
    if not additions and not preview['reply_candidates']:
        if signals := review_examples(job['plan'],blocks.values()):
            preview['unselected_examples'] = signals
            preview['guidance'] = ('These examples explain the invitation. No assignments were proposed. '
                                   'Use --local with configured analysis or select exact spans manually.')
    return {**preview,'review_sha256':key(preview)}


def reviewed(store, job, review, voice, voices, existing):
    """Export an exact saved review without acquiring the text model again."""
    from .cast_replies import include
    from .jobs import repair

    if not isinstance(review,dict) or review.get('schema_version')!=2:
        raise Error('cast_display_review','Supply the saved JSON preview from cast displays.')
    original = dict(review)
    checksum = original.pop('review_sha256',None)
    if (key(original)!=checksum or original.get('job')!=job['id'] or original.get('revision')!=job['revision']
            or original.get('plan_sha256')!=job['plan']['plan_sha256']
            or filehash(Path(job['snapshot']))!=job['document']['source_sha256']):
        raise Error('cast_display_review','The job, revision, source or review changed. Preview it again.')
    try:
        spans = [{k:r[k] for k in ('block','start','end','expected_source_sha256','reason')}
                 for r in review['additions']]
        current = _review(job,spans)
    except (TypeError,KeyError,ValueError,IndexError) as exc:
        raise Error('cast_display_review','Invalid saved display review.') from exc
    if current!=review:
        raise Error('cast_display_review','The display evidence or cast changed. Preview it again.')
    if spans:
        recipe = _recipe(job,spans,voice,assigned_interface_blocks(job),keep_voice=True)
    else:
        base = job['plan']['policy']['full_cast']
        role = base.get('roles',{}).get(ROLE) if isinstance(base,dict) else None
        if not (voices or existing) or (role.get('voice') if isinstance(role,dict) else role)!=voice:
            raise Error('cast_display_empty','Select a reply and retain the existing display voice.')
        recipe = {**base,'source_sha256':job['document']['source_sha256']}
    if voices or existing:
        recipe = include(recipe,current['reply_candidates'],voices,existing)
    checked = repair(store,job['id'],cast_policy=recipe,expect_revision=job['revision'],cast_preview=True)
    return {**recipe,'display_review':{k:checked[k] for k in ('job','revision','preview_sha256')}}


def review_examples(plan, blocks):
    if not plan.get('full_cast'):
        return []
    config = plan['policy']['full_cast']
    if isinstance(config,dict) and (ROLE in config.get('roles',{})
            or any(s.get('speaker')==ROLE for s in config.get('spans',()))):
        return []
    from .cast_display_model import recurring_notices

    # No review invitation based on an existing character's words or on a quotation.
    held = protected_blocks(plan,{})
    held.update(d['block'] for d in plan['decisions'] if d.get('action','speak')!='speak')
    return recurring_notices(b['source'] for b in blocks if b['role']=='body' and not b.get('issue')
                             and b['id'] not in held and not b['locator'].get('speech_owner'))


def offline_fields(job, available):
    from .interface_readings import is_skill_announcement
    from .planner import DETAILED_DISPLAY_READINGS, EXTENDED_DISPLAY_READINGS

    rows = job['document']['blocks']
    revision = job['plan']['rule_revision']
    if revision in EXTENDED_DISPLAY_READINGS:
        details = revision in DETAILED_DISPLAY_READINGS
        for block in available.values():
            if is_skill_announcement(block.source,details=details):
                yield block.id,'Printed skill announcement with a structured display row.'
        if details:
            for key in adjacent_skill_changes(rows,available):
                yield key,'Printed skill announcement with a structured display row.'
    for key in class_catalogue_options(rows,available):
        yield key,'Description in a printed class menu.'
    for key in structured_display_fields(rows,available):
        yield key,'Field between corroborating game-interface rows.'
    for key in structured_status_panels(rows,available):
        yield key,'Field in a corroborated game status panel.'
    for key in structured_rankings(rows,available,set(ranking_lookup_cues(job))):
        yield key,'Entry in an explicitly printed game ranking.'
    for key in structured_quest_counts(rows,available):
        yield key,'Counter in a validated game quest display.'
    yield from structured_inspection_and_notices(rows,available)


def inspect(job, *, styles=(), voice=None, local=None, list_styles=False):
    """Use one preview and export contract. Only explicit local review runs inference."""
    from .jobs import document

    if local is not None and (styles or list_styles):
        raise Error('cast_display_style','Use local analysis or a manual style selection separately.')
    if list_styles and (styles or voice) or styles and not voice:
        raise Error('cast_display_voice','List styles separately. Select with --style and --voice together.')
    plan = job['plan']
    if not plan.get('full_cast'):
        raise Error('cast_display_format','Display review needs a Full Cast reading.')
    if filehash(Path(job['snapshot']))!=job['document']['source_sha256'] or job['document']['source_sha256']!=plan['source_sha256']:
        raise Error('snapshot_changed','The saved reading and source checksum must agree.')
    spans = []
    assigned = assigned_interface_blocks(job)
    if local is not None:
        supplement(job,spans,local,assigned=assigned)
    else:
        blocks = {b.id:b for b in document(job).blocks if b.role=='body' and not b.issue}
        held = protected_blocks(plan,blocks)
        held.update(d['block'] for d in plan['decisions'] if d.get('action','speak')!='speak')
        available = {k:b for k,b in blocks.items() if (k not in held or k in assigned)
                     and not b.locator.get('speech_owner') and not b.source.lstrip().startswith(OPEN_QUOTE)
                     and not CHAPTER.match(b.source.strip()) and not IMPACT_SOUND.fullmatch(b.source.strip())
                     and any(c.isalnum() for c in b.source)
                     and not any(s['kind'] in LABEL_PROTECTED or s['kind']=='speech_owner'
                                 for s in b.locator.get('inline_semantics',()))}
        if styles or list_styles:
            chosen = manual_styles(job,styles,{k:b for k,b in available.items() if k not in held})
            if list_styles:
                return {'job':job['id'],'revision':job['revision'],'styles':chosen}
        else:
            chosen = {}
            for block,reason in offline_fields(job,available):
                chosen.setdefault(block,reason)
        for key,block in available.items():
            if key in held:
                continue
            source = block.source
            if not styles and (match:=MAP_READOUT.search(source)):
                start,end = match.span('label')
                reason = 'Exact label introduced as a game map readout.'
            elif key in chosen:
                start,end = len(source)-len(source.lstrip()),len(source.rstrip())
                reason = chosen[key]
            else:
                continue
            spans.append(dict(block=key,start=start,end=end,
                              expected_source_sha256=digest(source[start:end].encode()),reason=reason))
    if not voice:
        return _review(job,spans)
    return _recipe(job,spans,voice,assigned,keep_voice=True)


def _recipe(job, spans, voice, assigned, *, keep_voice=False):
    if not spans:
        raise Error('cast_display_empty','The saved reading has no eligible displays for this selection.')
    order = {block['id']:index for index,block in enumerate(job['document']['blocks'])}
    spans.sort(key=lambda row:order[row['block']])
    config = job['plan']['policy']['full_cast']
    recipe = {**(config if isinstance(config,dict) else {}),'schema_version':1,
              'source_sha256':job['document']['source_sha256']}
    roles = dict(recipe.get('roles',{}))
    existing = roles.get(ROLE)
    if existing is not None and (not isinstance(existing,dict) or 'displayed_spans' not in existing):
        saved_voice = existing.get('voice') if isinstance(existing,dict) else existing
        if not (assigned or keep_voice and any(s['speaker']==ROLE for s in recipe.get('spans',()))) or saved_voice!=voice:
            raise Error('cast_display_role','Reuse the assigned Game Interface voice to extend its manual cast spans.')
        additions = [{**span,'speaker':ROLE,'reviewed':True} for span in spans]
        return {**recipe,'spans':[*recipe['spans'],*additions]}
    if keep_voice and existing and existing.get('voice') and existing['voice']!=voice:
        raise Error('cast_display_role','Keep the voice of the reviewed Game Interface spans.')
    role = existing or {'label':'Game interface','displayed_spans':[]}
    roles[ROLE] = {**role,'voice':voice,'displayed_spans':[*role['displayed_spans'],*spans]}
    return {**recipe,'roles':roles}
