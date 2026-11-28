"""Follow printed titles without treating an office as a book-wide name."""
from collections import defaultdict
import re

from .core import digest
from .dialogue_identity import NON_NAMES, address, source_at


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
PERSON = r'[^\W\d_]+(?:[-\x27’][^\W\d_]+)*'
NAME_SEQUENCE = re.compile(r'\s+('+PERSON+r')')
REPLACEMENT = re.compile(r'\b(?:another|new|former|next|acting|deputy)\s+([a-z]+)\b',re.I)
JURISDICTION = re.compile(r'\s+(?:of|from|for)\s+',re.I)
REPLY_VERBS = {'answered','replied','responded'}


def styled(form):
    first,_,rest = form.partition(' ')
    title = TITLES.get(first.rstrip('.'))
    return (title,rest) if title and rest else None


def printed_styles(text, quotes, locations):
    """Yield only title-name compounds in visible narration."""
    offsets = [start for _,start,_ in locations]
    blocks = {block.id:block.source for block,_,_ in locations}
    cursor = 0
    for first,last in [*((row['start'],row['end']) for row in quotes),(len(text),len(text))]:
        for match in STYLE.finditer(text,cursor,first):
            title = TITLES[match[0].casefold().rstrip('.')]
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


def reconcile_titles(scenes, reports, bindings, roles, fixed, *, distinct=None, origin_roles=frozenset()):
    """Use the exact name in title compounds and limit bare offices to one scene."""
    forms = defaultdict(set)
    families = defaultdict(set)
    for (label,scope),role in bindings.items():
        if scope is not None:
            continue
        if style:=styled(label):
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
        for style,proof in printed_styles(text,quotes,locations):
            printings[style].append(proof)
            all_styles[style[1].split()[-1]].add(style)
        if printings and (by_label.keys() & titled_labels
                          or any(label.startswith('the ') and label[4:] in OFFICES for label in by_label)):
            observations.append((quotes[0]['fragment']['scene'],text,by_label,printings))

    links = []
    redirected = {}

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
            if len(families[name.split()[-1]]|all_styles[name.split()[-1]])>2:
                continue
            variants = forms[style]
            if len(variants)!=1 or name not in by_label:
                continue
            full,_ = next(iter(variants))
            short_role = bindings.get((name,None))
            full_role = bindings.get((full,None))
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

    return links,redirected
