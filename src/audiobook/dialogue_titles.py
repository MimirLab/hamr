"""Follow printed titles without treating an office as a book-wide name."""
from bisect import bisect_left, bisect_right
from collections import defaultdict
import re

from .core import digest
from .dialogue_identity import NON_NAMES, address, normalize_name, source_at


TITLES = {
    'baron':'baron','capt':'captain','captain':'captain','colonel':'colonel','col':'colonel',
    'doctor':'doctor','dr':'doctor','general':'general','governor':'governor','king':'king',
    'lady':'lady','lord':'lord','mayor':'mayor','miss':'miss','mr':'mr','mrs':'mrs','ms':'ms',
    'president':'president','prof':'professor','professor':'professor','queen':'queen',
    'sergeant':'sergeant','sgt':'sergeant','sir':'sir',
}
OFFICES = set(TITLES.values())-{'mr','mrs','ms','miss','sir','lady'}
ABBREVIATIONS = {'capt','col','dr','mr','mrs','ms','prof','sgt'}
STYLE = re.compile(r'(?<![\w’\x27-])(?:'+ '|'.join(
    form+r'\.?' if form in ABBREVIATIONS else form for form in sorted(TITLES,key=lambda item:(-len(item),item))
)+r')(?=\s)',re.I)
STYLE_WITH_ELDER = re.compile(rf"(?:{STYLE.pattern}|(?<![\w’'\-])elder(?=\s))",re.I)
PERSON = r'[^\W\d_]+(?:[-\x27’][^\W\d_]+)*'
NAME_SEQUENCE = re.compile(r'\s+('+PERSON+r')')
INLINE_TITLE_WRAP = re.compile(STYLE.pattern+r'[ \t]*\n[ \t]*(?P<name>'+PERSON+r')',re.I)
REPLACEMENT = re.compile(r'\b(?:another|new|former|next|acting|deputy)\s+([a-z]+)\b',re.I)
JURISDICTION = re.compile(r'\s+(?:of|from|for)\s+',re.I)
REPLY_VERBS = {'answered','replied','responded'}
NAME_RELATION = re.compile(
    r"\b(?:father|mother|son|daughter|brother|sister|wife|husband|junior|senior|namesake)\b",re.I)


def styled(form, *, elder_title=False):
    first,_,rest = form.partition(' ')
    title = 'elder' if elder_title and first=='elder' else TITLES.get(first.rstrip('.'))
    return (title,rest) if title and rest else None


def fold_title_wraps(text):
    """Read one physical line wrap inside a title, preserving source offsets."""
    if '\n' not in text:
        return text

    def fold(match):
        name = match['name']
        if match[0][0].isupper() and name[0].isupper() and name.casefold() not in NON_NAMES:
            return match[0].replace('\n',' ',1)
        return match[0]

    return INLINE_TITLE_WRAP.sub(fold,text)


def printed_styles(text, quotes, locations, *, elder_title=False):
    """Yield only title-name compounds in visible narration."""
    offsets = [start for _,start,_ in locations]
    blocks = {block.id:block.source for block,_,_ in locations}
    cursor = 0
    style_pattern = STYLE_WITH_ELDER if elder_title else STYLE
    for first,last in [*((row['start'],row['end']) for row in quotes),(len(text),len(text))]:
        for match in style_pattern.finditer(text,cursor,first):
            form = match[0].casefold().rstrip('.')
            title = 'elder' if form=='elder' else TITLES[form]
            stop = match.end()
            words = []
            for _ in range(3):
                word = NAME_SEQUENCE.match(text,stop,first)
                if word is None or not word[1][0].isupper() or word[1].casefold() in NON_NAMES:
                    break
                stop = word.end()
                lexeme = word[1].casefold()
                if lexeme.endswith(("'s","’s")):
                    words.append(lexeme[:-2])
                    stop -= 2
                    break
                words.append(lexeme)
            if words and match[0][0].isupper() and (span:=source_at(locations,offsets,match.start(),stop)):
                value = text[match.start():stop]
                if blocks[span['block']][span['start']:span['end']]!=value:
                    continue
                yield (title,' '.join(words)),{
                    **span,'sha256':digest(value.encode()),'offset':match.start()}
        cursor = last


def interaction(text, title_form, short_form, by_label):
    """Check for expressly separate participants sharing a name."""
    a,b = (r'\s+'.join(map(re.escape,label.split())) for label in (title_form,short_form))
    action = r'(?:and|or|(?:asked|answered|addressed|told|followed|introduced|greeted|'
    action += r'turned to|looked at|spoke to|replied to))'
    boundary = r'(?![\w\x27’-])'
    if re.search(rf'(?<![\w\x27’-])(?:{a}\s+{action}\s+{b}|{b}\s+{action}\s+{a}){boundary}',text,re.I):
        return True
    for form,other in ((title_form,short_form),(short_form,title_form)):
        for report in by_label.get(form,()):
            quote = report['quote']
            if (named := address(text[quote.start+1:quote.end-1])) and named[0].casefold()==other:
                return True
            for reply in by_label.get(other,()):
                end = report['reporting_end']
                following = reply['quote'].start
                if (reply['verb'] in REPLY_VERBS and quote.end<=end<=following
                        and following-end<=100 and not text[end:following].strip()):
                    return True
    return False


def title_contractions(scenes, reports, bindings, block_order, *, distinct=None):
    """Link a full title and its shorter reports through narrated name changes."""
    from .dialogue_context import continues_native_paragraph, protected_ownership

    families = defaultdict(set)
    pairs = {}
    for (form,scope),role in bindings.items():
        if scope is not None:
            continue
        families[form.split()[-1]].add(form)
        style = styled(form)
        if not style or style[0]=='mrs' or ' ' in style[1]:
            continue
        surname = style[1]
        bare = bindings.get((surname,None))
        if bare and bare!=role and not (distinct and distinct(bare,role)):
            pairs[style] = (surname,form)
    pairs = {style:forms for style,forms in pairs.items() if families[style[1]]==set(forms)}
    if not pairs:
        return {}
    surnames = {surname for surname,_ in pairs.values()}

    printed = defaultdict(set)
    exchanges = []
    supports = {}
    for _,text,quotes,locations in scenes:
        by_label = defaultdict(list)
        for quote in quotes:
            if report:=reports.get(quote['fragment']['id']):
                by_label[report['actor'].casefold()].append(report)
        exchanges.append((text,by_label))
        offsets = [start for _,start,_ in locations]
        quote_starts = [quote['start'] for quote in quotes]
        visible = defaultdict(list)
        for style,part in printed_styles(text,(),locations):
            surname = style[1].split()[-1]
            if surname not in surnames:
                continue
            printed[surname].add(style)
            previous = bisect_right(quote_starts,part['offset'])-1
            if previous<0 or quotes[previous]['end']<=part['offset']:
                visible[style].append(part)
        if not visible:
            continue

        def literal(start,end):
            part = source_at(locations,offsets,start,end)
            block = locations[bisect_right(offsets,start)-1][0]
            if part and not protected_ownership(block,part):
                return {**part,'sha256':digest(text[start:end].encode())}
            return None

        def narrated_bare(part, pattern):
            start = part['offset']
            stop = start+part['end']-part['start']
            index = bisect_right(offsets,start)-1
            last = index
            while (last+1<len(locations) and continues_native_paragraph(locations[last][0],locations[last+1][0])
                   and block_order[locations[last][0].id]+1==block_order[locations[last+1][0].id]):
                last += 1
            next_quote = bisect_left(quote_starts,stop)
            end = min(locations[last][2],quote_starts[next_quote] if next_quote<len(quotes) else len(text))
            for hit in pattern.finditer(text,stop,end):
                # A period in “Mr.” can look like the end of a sentence.
                if (not hit['bare'][0].isupper()
                        or re.search(r'(?i)\b(?:mr|mrs|ms|dr|sgt|capt|prof|col)\.\s*$',text[stop:hit.start('bare')])):
                    continue
                if name:=literal(*hit.span('bare')):
                    return (hit.end('bare'),last,name)
            return None

        for style,pair in pairs.items():
            surname,titled = pair
            if not (by_label[surname] and by_label[titled] and visible[style]):
                continue
            pattern = re.compile(rf'(?:[.!?]\s+|[,;]\s+(?:and|but|while)\s+)'
                                 rf'(?P<bare>(?i:{re.escape(surname)}))(?=[\s,]+[a-z])')
            for long_style,long_parts in visible.items():
                title, expanded = long_style
                if title!=style[0] or not expanded.endswith(' '+surname):
                    continue
                for lead in long_parts:
                    if not (first:=narrated_bare(lead,pattern)):
                        continue
                    for repeat in visible[style]:
                        start = repeat['offset']
                        index = bisect_right(offsets,start)-1
                        if (start<first[0] or index not in (first[1],first[1]+1)
                                or block_order[locations[index][0].id]-block_order[locations[first[1]][0].id]>1
                                or bisect_left(quote_starts,first[0])!=bisect_left(quote_starts,start)):
                            continue
                        if not (second:=narrated_bare(repeat,pattern)):
                            continue
                        following = bisect_left(quote_starts,second[0])
                        if following==len(quotes):
                            continue
                        call = quotes[following]
                        call_index = bisect_right(offsets,call['start'])-1
                        named = address(text[call['start']+1:call['end']-1])
                        if (call_index not in (second[1],second[1]+1)
                                or block_order[locations[call_index][0].id]-block_order[locations[second[1]][0].id]>1
                                or not named or normalize_name(named[0])!=surname
                                or NAME_RELATION.search(text,lead['offset'],call['end'])):
                            continue
                        call_start = call['start']+1+named[1]
                        full_end = lead['offset']+lead['end']-lead['start']
                        short_end = start+repeat['end']-repeat['start']
                        evidence = [literal(lead['offset'],full_end),first[2],literal(start,short_end),
                                    second[2],literal(call_start,call_start+len(named[0]))]
                        if all(evidence):
                            surface = ' '.join(text[lead['offset']:full_end].split())
                            supports.setdefault(pair,(style,long_style,surface,evidence))
    result = {}
    for pair,(style,long_style,surface,evidence) in supports.items():
        surname,titled = pair
        if printed[surname]!={style,long_style}:
            continue
        if any(interaction(text,a,b,by_label) for text,by_label in exchanges
               for a,b in ((titled,surname),(surface.casefold(),surname),(surface.casefold(),titled))):
            continue
        result[pair] = (surface,evidence)
    return result


def bracketed_surname_reports(text, name, full_label, by_label, printings):
    """Bind a bare reporting name to two enclosing reports of one local title."""
    if len(printings)!=1:
        return
    witnesses = {part['offset']:part for part in next(iter(printings.values()))}
    positions = sorted({r['scene_mention'][0] for r in by_label[full_label]} & witnesses.keys())
    full_name = re.compile(r'(?<!\w)'+r'\s+'.join(map(re.escape,full_label.split()))+r'(?!\w)',re.I)
    for report in by_label[name]:
        index = bisect_left(positions,report['scene_mention'][0])
        said = report['quote']
        if 0<index<len(positions) and not full_name.search(text,said.start+1,said.end-1):
            yield report,(witnesses[positions[index-1]],witnesses[positions[index]])


def reconcile_titles(scenes, reports, bindings, roles, fixed, *, distinct=None, origin_roles=frozenset(),
                     bracketed_names=False, elder_title=False):
    """Use the exact name in title compounds and limit bare offices to one scene."""
    forms = defaultdict(set)
    families = defaultdict(set)
    for (label,scope),role in bindings.items():
        if scope is not None:
            continue
        if style:=styled(label,elder_title=elder_title):
            forms[style].add((label,role))
            families[style[1].split()[-1]].add(style)
        else:
            families[label.split()[-1]].add((None,label))

    observations = []
    spoken_scenes = []
    all_styles = defaultdict(set)
    titled_labels = {form for matches in forms.values() for form,_ in matches}
    for _,text,quotes,locations in scenes:
        by_label = defaultdict(list)
        for row in quotes:
            if report:=reports.get(row['fragment']['id']):
                by_label[report['actor'].casefold()].append(report)
        spoken_scenes.append((text,by_label))
        printings = defaultdict(list)
        for style,proof in printed_styles(text,quotes,locations,elder_title=elder_title):
            printings[style].append(proof)
            all_styles[style[1].split()[-1]].add(style)
        if printings and (by_label.keys() & titled_labels
                          or any(label.startswith('the ') and label[4:] in OFFICES for label in by_label)):
            observations.append((quotes[0]['fragment']['scene'],text,by_label,printings))

    links = []
    redirected = {}
    bracketed = []

    def bind(old, new, label, printing, report, text, kind):
        if old==new or old in fixed or distinct and distinct(old,new):
            return
        for form in bindings:
            if bindings[form]==old:
                bindings[form] = new
        former = roles.pop(old)
        redirected[old] = new,former['label']
        if kind=='titled_alias':
            roles[new]['aliases'] = list(dict.fromkeys([*roles[new].get('aliases',[]),*former.get('aliases',[])]))
        start,end = report['scene_mention']
        source = {'block':report['block'],'start':report['mention_start'],'end':report['mention_end'],
                  'sha256':digest(text[start:end].encode())}
        links.append({'kind':kind,'role':new,'forms':[former['label'],roles[new]['label']],
                      'label':label,'scene':report['scene'],
                      'evidence':[{field:value for field,value in printing.items() if field!='offset'},source]})

    # Exact titled/untitled spellings can travel with a named role across
    # scenes once both reported forms occur beside a printed compound.
    for scene,text,by_label,printings in observations:
        for style,printings_for_name in printings.items():
            title,name = style
            # A married title plus surname leaves a distinct family member
            # plausible even when the other person never uses an honorific.
            if title=='mrs' and ' ' not in name:
                continue
            variants = forms[style]
            if len(variants)!=1 or name not in by_label:
                continue
            full,_ = next(iter(variants))
            short_role = bindings.get((name,None))
            full_role = bindings.get((full,None))
            surname = name.split()[-1]
            if len(families[surname]|all_styles[surname])>2:
                if (bracketed_names and name==surname and full_role and full in by_label
                        and short_role not in fixed and not interaction(text,full,name,by_label)
                        and not (short_role and distinct and distinct(short_role,full_role))):
                    local = {local_style:parts for local_style,parts in printings.items()
                             if local_style[1].split()[-1]==surname}
                    bracketed.extend((report,full_role,evidence) for report,evidence in
                                     bracketed_surname_reports(text,name,full,by_label,local))
                continue
            if not (short_role and full_role and full in by_label):
                continue
            if any(interaction(prose,full,name,spoken) for prose,spoken in spoken_scenes):
                continue
            keep_short = short_role in fixed or (full_role in origin_roles and short_role not in origin_roles)
            old,new,label = (full_role,short_role,full) if keep_short else (short_role,full_role,name)
            bind(old,new,label,printings_for_name[0],by_label[label][0],text,'titled_alias')

    # A bare office is usable only here, with one printed candidate and
    # nearby reports. Subsequent scenes have their own evidence and office.
    for scene,text,by_label,printings in observations:
        offices = defaultdict(list)
        for style in printings:
            offices[style[0]].append(style)
        replacements = {TITLES.get(match[1].casefold()) for match in REPLACEMENT.finditer(text)}
        for label,spoken in by_label.items():
            if not label.startswith('the ') or (title:=label[4:]) not in OFFICES:
                continue
            if title in replacements or len(offices[title])!=1:
                continue
            old = bindings.get((label,scene))
            style = offices[title][0]
            candidates = {bindings[form,None] for form,_ in forms[style]}
            if plain:=bindings.get((style[1],None)):
                candidates.add(plain)
            if not old or len(candidates)!=1 or any(JURISDICTION.match(text,row['scene_mention'][1]) for row in spoken):
                continue
            near = [min(((abs(proof['offset']-row['scene_mention'][0]),row,proof)
                         for proof in printings[style]),key=lambda match:match[0]) for row in spoken]
            if max(match[0] for match in near)<=1800:
                _,report,proof = min(near,key=lambda match:match[0])
                bind(old,next(iter(candidates)),label,proof,report,text,'scoped_title')

    return links,redirected,bracketed
