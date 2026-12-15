from __future__ import annotations
import re
from .abbreviations import EMAIL_LOCAL
from .boundaries import GUILLEMET_END, SENTENCE_END
from .cast_embodiment import CREATURE_VOICE_FIT
from .core import Document,key,Error,digest

RULE_NUMBER=600
RULES=f'faithful-{RULE_NUMBER}'
# Separate development branches used 184 through 205 and 330 for different rules.
RULE_NUMBERS=(*range(1,184),*range(206,330),*range(331,RULE_NUMBER+1))


def rules_since(start):
    return tuple(f'faithful-{number}' for number in RULE_NUMBERS if number>=start)


LAYOUT_READINGS=('faithful-598',*rules_since(600))
CITATION_READINGS=rules_since(587)
SUPPORTED_READINGS=rules_since(600)
SHARED_SPEECH_RULES=rules_since(52)
# Pitch evidence first ran on the 591 branch. Readers 592–595 were built
# without it and must replay their original actor designs.
CAST_SOURCE_VOICE_FIT = {
    f'faithful-{number}':level
    for first,last,level in ((42,43,1),(44,54,2),(55,58,3),(59,60,4),
                             (61,62,5),(63,64,6),(65,103,7),(104,104,8),(105,105,9),(106,118,10),
                             (119,119,11),(120,124,12),(125,129,13),(130,130,14),(131,132,15),
                             (133,152,16),(153,337,17),(338,590,CREATURE_VOICE_FIT),
                             (591,591,19),(592,595,CREATURE_VOICE_FIT),(596,RULE_NUMBER,19))
    for number in RULE_NUMBERS if first<=number<=last
}
BREEZE_ACTION_RULES=rules_since(548)
BID_READBACK_RULES=rules_since(573)
NAMED_ACTOR_FORMS = rules_since(337)
TOKEN_EXACT_REPEATS=rules_since(60)
PLAIN_EMPHASIS_RULES=rules_since(62)
CAPTION_READING_RULES=rules_since(82)
PUBLISHER_CAPTION_RULES=rules_since(126)
PUBLISHER_EMPHASIS_RULES=rules_since(143)
SIGNOFF_READING_RULES=rules_since(154)
CHAPTER_PART_READING_RULES=rules_since(345)
COPYRIGHT_READING_RULES=rules_since(346)
COPYRIGHT_HEADING_RULES=rules_since(347)
EPUB_CHAPTER_HEADING_RULES=rules_since(348)
EPUB_CONTINUOUS_HEADING_RULES=rules_since(349)
EPUB_NUMBERED_HEADING_RULES=rules_since(369)
NUMERIC_TRANSITION_RULES=rules_since(354)
WRITTEN_PROGRESSION_RULES=rules_since(359)
DISPLAY_LABEL_READINGS=rules_since(360)
EXTENDED_DISPLAY_READINGS=rules_since(362)
DISPLAY_HEADING_READINGS=rules_since(364)
DISPLAY_COMPLETION_READINGS=rules_since(365)
DISPLAY_COMPLETION_TOTAL_READINGS=rules_since(370)
DISPLAY_AFFLICTION_RANK_READINGS=rules_since(371)
DETAILED_DISPLAY_READINGS=rules_since(366)
RANK_MODIFIER_READINGS=rules_since(367)
DECORATIVE_FACE_READINGS=rules_since(368)
COUNTED_BEAT_READINGS=rules_since(372)
PRINTED_WEB_ADDRESSES=rules_since(396)
DECORATIVE_DIVIDER_READINGS=rules_since(396)
CONTINUED_SENTENCE_RULES=rules_since(163)
CAST_FOCUS_RULES=rules_since(164)
NATIVE_PDF_STYLE_RULES=rules_since(165)
NARRATED_THOUGHT_RULES=rules_since(166)
POLITE_PICKUP_RULES=rules_since(175)
TYPOGRAPHIC_CUTOFF_RULES=rules_since(170)
NARRATOR_PICKUP_RULES=rules_since(173)
NARRATOR_PARENTHETICAL_RULES=rules_since(180)
CORROBORATED_CHARACTER_RULES=rules_since(112)
SPARSE_REGISTER_SCREEN_RULES=rules_since(134)
VIEWPOINT_HEADING_RULES=rules_since(117)
CONTINUITY_RULES=rules_since(33)
TASK_LABEL_RULES=rules_since(28)
NUMBERING_RULES=rules_since(26)
TABLE_PASSAGE_RULES=rules_since(25)
AUTHORED_LINE_RULES=rules_since(24)
PROJECTED_SOURCE_RULES=rules_since(20)
PROSE_SOURCE_RULES=rules_since(18)
CURRENT_DELIVERY_RULES=rules_since(17)
PERFORMANCE_RULES=rules_since(16)
CONTEXTUAL_RULES=rules_since(14)
SOURCE_STRUCTURE=rules_since(12)
NORMALIZATION_TRACE=rules_since(13)
MODERN=rules_since(6)
ASIDES=rules_since(3)
BOUNDED=rules_since(4)
KNOWN_RULES=rules_since(1)
PAUSE_ONLY=re.compile(r'''[\s.,…—–\-"'“”‘’!?;:]+''')
NUMERIC_TRANSITION=re.compile(r'(?<![\w.])([+-]?\d+(?:\.\d+)?)[ \t]*(?:->|→)[ \t]*(?=[+-]?\d)')
SCENE_MARKER=re.compile(r'(?:\*\s*){3,}')
COPYRIGHT_NOTICE=re.compile(r'^(?:copyright[ \t]*:?[ \t]*)?©[ \t]*(?=[0-9]{4}\b(?![.,][0-9]))',re.I|re.M)
DECORATIVE_FACE = re.compile(
    r'(?<=\s)\([ \t]*๑?(?P<eye>[¯‾])[\u0300-\u036f]{0,3}[‿⌣︶]'
    r'(?P=eye)[\u0300-\u036f]{0,3}[ \t]*\)[σノ]?(?=[ \t]*["”’»]?[ \t]*\Z)')
CAPTION_ANNOUNCEMENT='Illustration caption. '
SMALL=['zero','one','two','three','four','five','six','seven','eight','nine','ten','eleven','twelve','thirteen','fourteen','fifteen','sixteen','seventeen','eighteen','nineteen']
TENS=['','','twenty','thirty','forty','fifty','sixty','seventy','eighty','ninety']
def count_words(n):
    if n<20:return SMALL[n]
    if n<100:return TENS[n//10]+(' '+SMALL[n%10] if n%10 else '')
    return SMALL[n//100]+' hundred'+(' '+count_words(n%100) if n%100 else '')

COUNT_RE=re.compile(r'\(\s*((?:0|[1-9]\d{0,2})|'+ '|'.join(SMALL+TENS[2:])+r')\s*\)',re.I)

def copyright_readings(block):
    """Read a notice mark as a word while keeping its exact source span."""
    if block.role not in ('body','heading') or block.issue:
        return []
    protected = [span for span in block.locator.get('inline_semantics',())
                 if span['kind'] in ('hidden','literal','note_reference','pronunciation_hint',
                                     'ruby','layout_reading','typed_reading')]
    readings = []
    for match in COPYRIGHT_NOTICE.finditer(block.source):
        start,end = match.span()
        if not any(span['source_start']<end and start<span['source_end'] for span in protected):
            readings.append({'kind':'layout_reading','source_start':start,'source_end':end,'source':match[0],
                             'reading':'Copyright ','origin':'Printed copyright notice'})
    return readings


def copyright_headings(document, notices):
    """Keep a printed heading distinct from the notice that follows it."""
    from .epub_navigation import chapter_title_occurrences

    candidates = [heading for heading,following in zip(document.blocks,document.blocks[1:])
                  if following.id in notices and notices[following.id][0]['source_start']==0
                  and heading.chapter==following.chapter and not heading.issue
                  and heading.source.strip().casefold()=='copyright']
    if not candidates:
        return {}
    titles = chapter_title_occurrences(document)
    return {block.id:[{'kind':'layout_reading','source_start':0,'source_end':len(block.source),
                       'source':block.source,'reading':'Copyright.','origin':'Authored copyright heading'}]
            for block in candidates if block.role=='heading' or titles.get(block.id)==block.id}


def decorative_face_reading(block,occupied):
    """Keep a terminal Unicode face in the source without asking TTS to read it."""
    if block.role not in ('body','heading') or block.issue:
        return ()
    match = DECORATIVE_FACE.search(block.source)
    if not match or block.source[:match.start()].rstrip()[-1:] not in {'.','!','?','…'}:
        return ()
    start,end = match.span()
    authored = [s for s in block.locator.get('inline_semantics',())
                if s['kind'] not in ('hyperlink','display_case')]
    if any(s['source_start']<end and start<s['source_end']
           for s in (*authored,*occupied)):
        return ()
    return ({'kind':'layout_reading','source_start':start,'source_end':end,'source':match[0],
             'reading':' ','origin':'Decorative terminal face'},)


def normalize(text,aliases=None,rule_revision=RULES,abbreviation_audit=None,preserve_lines=False,*,normalization_audit=None,source=None,literals=(),typed=True,mapping=None,turns=()):
    text=text.replace('\u00ad','').replace('\u00a0',' ')
    if rule_revision in rules_since(577):
        from .spoken_forms import abbreviated_years
        text=abbreviated_years(text)
    progression = rule_revision in WRITTEN_PROGRESSION_RULES
    if rule_revision in NUMERIC_TRANSITION_RULES:
        text=NUMERIC_TRANSITION.sub(r'\1 to ',text)
    # Literal spelling is distinct from the runtime's performance-cue syntax.
    from .linguistic import literal_cues
    text=literal_cues(text,current=rule_revision in CONTEXTUAL_RULES)
    if rule_revision in PERFORMANCE_RULES:
        from .performance import neutralize_controls
        text=neutralize_controls(text)
    if rule_revision in ('faithful-5','faithful-6','faithful-7','faithful-8','faithful-9','faithful-10','faithful-11',*SOURCE_STRUCTURE):
        if rule_revision in MODERN:
            from .linguistic import technical
            from .boundaries import expand
            text=technical(text,preserve_lines=preserve_lines,preserve_arrows=progression)
        else:
            from .abbreviations import expand
        if mapping is None:
            expanded,edits,pending=expand(text,aliases)
        else:
            mapping.advance(text)
            boundaries = {point for turn in turns if (span:=mapping.span(turn['start'],turn['end']))
                          for point in span}
            changes=[]
            expanded,edits,pending=expand(text,aliases,boundaries=boundaries,changes=changes)
            mapping.advance(expanded,changes)
        if abbreviation_audit is not None:
            abbreviation_audit.update(readings=edits,review=pending)
            if rule_revision in NORMALIZATION_TRACE and (edits or pending):
                abbreviation_audit['input_basis']='block_source' if text==source else 'abbreviation_input'
                if text!=source:abbreviation_audit['input']=text
        text=expanded
    else:
        for src,dst in sorted((aliases or {}).items(),key=lambda p:-len(p[0])):
            text=re.sub(r'(?<!\w)'+re.escape(src)+r'(?!\w)',lambda _:dst,text)
    if rule_revision in ('faithful-2',)+ASIDES:
        comparisons={'>=':'greater than or equal to','<=':'less than or equal to','>':'greater than','<':'less than','≥':'greater than or equal to','≤':'less than or equal to'}
        boundary = r'(?<![<>=-])' if progression else r'(?<![<>=])'
        text=re.sub(boundary+r'(?:>=|<=|>|<|≥|≤)(?=\s*[+-]?\d)',lambda m:' '+comparisons[m[0]]+' ',text)
        digits=dict(zip('0123456789',['zero','one','two','three','four','five','six','seven','eight','nine']))
        text=re.sub(r'\b(\d{1,2})/(\d{1,2})/(\d{4})\b',lambda m:' slash '.join(' '.join(digits[c] for c in group) for group in m.groups()),text)
    if rule_revision in ASIDES:
        # Breeze may treat parenthesized counts as performance cues. Keep their
        # values in the spoken line, with ordinary aside punctuation instead.
        text=COUNT_RE.sub(lambda m:', '+(count_words(int(m[1])) if m[1].isdigit() else m[1])+',',text)
        text=re.sub(r'(?<!\S)#{2,}!([^\s:]+)(?=:|\s+signed (?:in|out))',lambda m:m[1].replace('_',' '),text)
        text=re.sub('('+EMAIL_LOCAL+r')@([\w.-]+\.[A-Za-z]{2,})',lambda m:m[1]+' at '+m[2].replace('.',' dot '),text)
        text=re.sub(r'\s+,',',',text)
        text=re.sub(r',\s*([.!?;:])',r'\1',text)
    if rule_revision in SOURCE_STRUCTURE:
        from .spoken_forms import expand as written_forms
        text=written_forms(text,literal_clocks=rule_revision not in NORMALIZATION_TRACE or not typed,
                           contextual_names=rule_revision in SUPPORTED_READINGS)
    text=re.sub(r'[^\S\n]+' if preserve_lines else r'\s+',' ',text).strip()
    if rule_revision in NORMALIZATION_TRACE and typed and (not literals or text==source):
        from .typed_readings import expand as typed_readings
        revised,edits=typed_readings(text,literals,task_label=rule_revision in TASK_LABEL_RULES,progression=progression)
        if normalization_audit is not None and edits:
            normalization_audit.update(input_basis='block_source' if text==source else 'normalization_input',
                                       offsets='half-open Unicode code points',edits=edits)
            if text!=source:normalization_audit['input']=text
        if mapping is not None:
            mapping.advance(text)
            mapping.advance(revised,[(row['input_start'],row['input_end'],row['spoken']) for row in edits])
        text=revised
    if mapping is not None:
        mapping.advance(text)
    return text

def repeat_runs(text):
    """Find the earliest shortest exact word-period; retain original case/tokens."""
    patterns=[(n,re.compile(r'(\b[\w’]+(?:\s+[\w’]+){'+str(n-1)+r'}\b)(?:\s+\1){3,}',re.I)) for n in range(2,5)]
    cursor=0
    while cursor<len(text):
        matches=[(m.start(),n,m) for n,p in patterns if (m:=p.search(text,cursor))]
        if not matches:return
        _,n,m=min(matches,key=lambda x:(x[0],x[1]));yield m,n;cursor=m.end()

def split(text,words=65,rule_revision=RULES):
    # End sentences at punctuation followed by whitespace, preserving version/decimal tokens.
    # Repeated commands and verbose chat/email labels can produce much more
    # speech than whitespace word counts predict. Bound these observed cases.
    if rule_revision in BOUNDED:
        runs=list(repeat_runs(text))
        if runs:
            pieces=[];cursor=0;units=set()
            for m,n in runs:
                start,end = m.span()
                if rule_revision in TOKEN_EXACT_REPEATS:
                    if start<cursor:
                        continue
                    # Retain quotation marks, sentence endings and other
                    # punctuation attached to a repeated word.
                    while start>cursor and not text[start-1].isspace():
                        start -= 1
                    while end<len(text) and not text[end].isspace():
                        end += 1
                pieces.extend(split(text[cursor:start],words,rule_revision))
                ts=text[start:end].split();current=[' '.join(ts[i:i+n]) for i in range(0,len(ts),n)];units.update(current);pieces.extend(current);cursor=end
            pieces.extend(split(text[cursor:],words,rule_revision))
            if len(pieces)>1 and pieces[0] not in units and len(pieces[0].split())<3:
                first=pieces.pop(0);pieces[0]=first+' '+pieces[0]
            if len(pieces)>1 and pieces[-1] not in units and (len(pieces[-1].split())<3
                    or rule_revision in TOKEN_EXACT_REPEATS and PAUSE_ONLY.fullmatch(pieces[-1])):
                last=pieces.pop();pieces[-1]+=' '+last
            return pieces
    structured=rule_revision in ASIDES and (bool(re.search(r'@|\bat\b [\w.-]+ dot \w+|#{2,}!',text)) or len(re.findall(r'\b[\w’_]+:',text))>=2)
    repeated=rule_revision=='faithful-3' and bool(re.search(r'(\b[\w’]+\s+[\w’]+\b)(?:\s+\1){3,}',text,re.I))
    budget=18 if repeated else (32 if structured else words)
    def cost(s):
        if not structured:return len(s.split())
        return sum(max(1,(len(w)+9)//10) for w in re.findall(r"[^\W_]+(?:['’][^\W_]+)*",s))
    from .abbreviations import attached_boundary
    if rule_revision in MODERN:
        from .boundaries import sentence_parts,safe_cut
        sentences=sentence_parts(text)
    elif rule_revision=='faithful-5':
        from .abbreviations import sentence_parts
        sentences=sentence_parts(text)
    else:sentences=re.split(r'(?<=[.!?;])\s+',text)
    pieces=[]; buf=[]
    for sentence in sentences:
        toks=sentence.split()
        while cost(' '.join(toks))>budget:
            if buf: pieces.append(' '.join(buf)); buf=[]
            end=1
            while end<len(toks) and cost(' '.join(toks[:end+1]))<=budget:end+=1
            if rule_revision=='faithful-5':end=attached_boundary(toks,end)
            elif rule_revision in MODERN:end=safe_cut(toks,end)
            pieces.append(' '.join(toks[:end])); toks=toks[end:]
        if sum(cost(x) for x in buf)+cost(' '.join(toks))>budget and buf: pieces.append(' '.join(buf)); buf=[]
        if toks: buf.append(' '.join(toks))
    if buf: pieces.append(' '.join(buf))
    if rule_revision in BOUNDED and len(pieces)>1:
        # Shorter structured budgets exposed one-word leftovers. Keep those in
        # neighboring context, allowing at most two words of budget overhang.
        i=0
        while i<len(pieces):
            if cost(pieces[i])<3:
                if i>0 and cost(pieces[i-1]+' '+pieces[i])<=budget+2:
                    pieces[i-1]+=' '+pieces.pop(i);continue
                if i+1<len(pieces) and cost(pieces[i]+' '+pieces[i+1])<=budget+2:
                    pieces[i]+=' '+pieces.pop(i+1);continue
            i+=1
    return pieces

def plan(doc:Document,policy=None,aliases=None,rule_revision=RULES,*,context_reviewer=None,automatic_prose=True,
         delivery_context=None, conflict_trial=None):
    if conflict_trial is not None and context_reviewer is not None:
        raise ValueError("Conflict trials require a frozen reading")
    if context_reviewer is not None:
        from .context_reviewer import reviewed_plan
        return reviewed_plan(doc,policy,aliases,rule_revision,context_reviewer,automatic_prose=automatic_prose,
                             delivery_context=delivery_context)
    if rule_revision not in KNOWN_RULES:raise Error('newer_rules','This narration rule revision is not supported by this build.','Use the matching or newer application; the saved job and approved plan are retained.')
    from .source_projection import ReadingMap, bind_sources, solo_parts
    mapped = rule_revision in rules_since(586)
    guillemets = rule_revision in NARRATED_THOUGHT_RULES
    sentence_end = GUILLEMET_END if guillemets else SENTENCE_END
    if doc.format=='pdf' and rule_revision in NATIVE_PDF_STYLE_RULES:
        from .pdf_reading_spans import include_font_styles

        doc = include_font_styles(doc)
    if rule_revision in rules_since(594):
        from .text_source import project_chapters

        doc = project_chapters(doc,words=rule_revision in SUPPORTED_READINGS)
    if rule_revision in rules_since(595):
        from .text_source import project_apparatus

        doc = project_apparatus(doc,layout=rule_revision in LAYOUT_READINGS)
    publisher_emphasis = False
    if rule_revision in PUBLISHER_CAPTION_RULES:
        from .text_source import gutenberg_plain_text, project_illustrations

        doc = project_illustrations(doc)
        publisher_emphasis = rule_revision in PUBLISHER_EMPHASIS_RULES and gutenberg_plain_text(doc)
    selected=policy or {}; mode=selected.get('mode','listen')
    casting = None
    if selected.get('full_cast') is not None and selected.get('full_cast') is not False:
        from .full_cast import Analysis
        from .dialogue_identity import for_rules

        casting = Analysis(doc,selected['full_cast'],identity_revision=for_rules(rule_revision),
                           conflict_trial=conflict_trial,
                           source_voice_fit=CAST_SOURCE_VOICE_FIT.get(rule_revision,0),
                           name_actor_forms=rule_revision in NAMED_ACTOR_FORMS,
                           shared_speech=rule_revision in SHARED_SPEECH_RULES)
    if selected.get('notes','after_paragraph') not in ('after_paragraph','inline','companion'):raise Error('note_policy','Notes must be after_paragraph, inline or companion.')
    policy={'mode':mode,'tables':'speak','code':'speak' if mode=='procedure' else 'companion','references':'speak' if mode=='study' else 'companion',**selected}
    document_policy=policy.get('document',{})
    if casting and rule_revision in rules_since(570):
        from .cast_scene import narration_policy

        document_policy=narration_policy(casting,document_policy)
    if not isinstance(document_policy,dict): raise Error('document_policy_format','Document policy must be a JSON object.')
    overrides=document_policy.get('blocks',{})
    if document_policy:
        if document_policy.get('source_sha256')!=doc.source_sha256:
            raise Error('document_policy_source','Document policy does not match these source bytes.')
        known={b.id for b in doc.blocks}
        if not isinstance(overrides,dict) or set(overrides)-known:
            raise Error('document_policy_blocks','Document policy names unknown source blocks; review the current import.')
        by_id={b.id:b for b in doc.blocks}
        for bid,override in overrides.items():
            if not isinstance(override,dict) or override.get('action') not in ('companion','speak','pause') or override.get('verified') is not True or not isinstance(override.get('reason'),str) or not override['reason'].strip():
                raise Error('document_policy_verification','Each source override needs a supported action, verified=true and a source-supported reason.')
            if override['action']=='speak' and (override.get('expected_source_sha256')!=digest(by_id[bid].source.encode()) or ('spoken' in override and (not isinstance(override['spoken'],str) or not override['spoken'].strip()))):
                raise Error('document_policy_verification','A verified speech reading must bind the exact extracted source text and contain a nonempty reading.')
            if override['action']=='pause' and (override.get('expected_source_sha256')!=digest(by_id[bid].source.encode()) or not (by_id[bid].role=='scene_break' or SCENE_MARKER.fullmatch(by_id[bid].source.strip()))):
                raise Error('document_policy_verification','A pause override must bind an exact source scene marker; words cannot be replaced by a pause.')
            if override.get('announce') not in (None,'table','figure'):
                raise Error('document_policy_verification','Companion announcements support only a table or figure.')
    if 'pdf_glyph_aliases' in document_policy:
        from .pdf_table_readings import apply_glyph_aliases
        doc=apply_glyph_aliases(doc,document_policy['pdf_glyph_aliases'])
    from .epub_semantics import silenced_image_resources, with_silenced_images

    silenced_images=silenced_image_resources(doc,document_policy)
    reactions = {}
    if casting and automatic_prose and rule_revision in ('faithful-38','faithful-39','faithful-40','faithful-41','faithful-42','faithful-43','faithful-44','faithful-45','faithful-46','faithful-47','faithful-48','faithful-49','faithful-50','faithful-51',*SHARED_SPEECH_RULES):
        from .cast_reactions import collect
        reactions = collect(casting,policy,document_policy,expanded=rule_revision!='faithful-38',
                            simultaneous=rule_revision in ('faithful-51',*SHARED_SPEECH_RULES),
                            vocal_actions=rule_revision in rules_since(558),
                            described_actions=rule_revision in rules_since(561),
                            nominal_actions=rule_revision in rules_since(564),
                            retain_source_qualifiers=rule_revision in rules_since(565),
                            reported_actions=rule_revision in rules_since(566),
                            local_actions=rule_revision in rules_since(569))
    reaction_config = document_policy.get('performance',{})
    from .performance import passage_instructions
    source_instructions = {block:[entry for entry in entries if 'source' in entry]
                           for block,entries in passage_instructions(reaction_config,{b.id:b for b in doc.blocks}).items()}
    source_instructions = {block:entries for block,entries in source_instructions.items() if entries}
    if source_instructions and (not casting or rule_revision not in rules_since(562)):
        raise Error('performance_instruction_scope','Source-span performance instructions require Full Cast and current planning rules.')
    if policy.get('performance')=='off':
        source_instructions = {}
    if isinstance(reaction_config,dict) and reaction_config.get('vocal_reactions') and (
            not casting or rule_revision not in rules_since(558)):
        raise Error('performance_policy','Reviewed vocal reactions require Full Cast and the current planning rules.')
    resolver=None
    unified_source = rule_revision in PROSE_SOURCE_RULES
    if rule_revision in CONTEXTUAL_RULES:
        from .contextual import Resolver
        resolver=Resolver(doc,policy,document_policy,aliases or {},unified=unified_source,rule_revision=rule_revision)
    section_defaults={k:v for k,v in policy.items() if k not in (
        'document','context','context_implementation','context_review','context_review_receipt','full_cast')}
    from .source_passages import (SourcePassages, SourceReadings, authored_verse_links, chapter_at, chapter_layout,
                                  layout_disputes, prepared_paragraph, split_printed_word)
    projected_source = rule_revision in PROJECTED_SOURCE_RULES
    by_source = rule_revision in SOURCE_STRUCTURE
    document_title,source_chapters=chapter_layout(doc,document_policy,by_source=by_source,unified=unified_source)
    source_positions={b.id:i for i,b in enumerate(doc.blocks)}
    from .performance import CONTEXT_VERSION
    current_context = CONTEXT_VERSION if rule_revision in SUPPORTED_READINGS else 36
    performance_context = delivery_context or (
        (current_context if unified_source else 34) if automatic_prose else 1)
    source_passages = SourcePassages(doc,unified=unified_source and performance_context>=35)
    join_inline_events = automatic_prose and policy.get('performance')!='off' and performance_context>=6
    dialogue_flow = rule_revision in CURRENT_DELIVERY_RULES and performance_context>=11
    quote_pairs = {}
    delivery=document_policy.get('delivery',{})
    if not isinstance(delivery,dict) or delivery.get('flow','continuous') not in ('continuous','segmented'):raise Error('delivery_policy','Delivery flow must be continuous or segmented.')
    continuous=delivery.get('flow','continuous' if rule_revision in ('faithful-8','faithful-9','faithful-10','faithful-11',*SOURCE_STRUCTURE) else 'segmented')=='continuous'
    anchor=delivery.get('anchor','paragraph' if rule_revision in ('faithful-9','faithful-10','faithful-11',*SOURCE_STRUCTURE) else 'passage')
    if anchor not in ('paragraph','passage'):raise Error('delivery_policy','Delivery anchor must be paragraph or passage.')
    whole_sentences=delivery.get('whole_sentences',False)
    if type(whole_sentences) is not bool or whole_sentences and not continuous:
        raise Error('delivery_policy','Whole-sentence delivery requires continuous flow and a Boolean setting.')
    decisions=[]; utterances=[]; buffer=[]; source_ids=[]; chapter=None;chapter_id=None;flow_issues=[];captions=[];after_source_gap=False
    protected_readings={}
    heading_ids={item['source_block'] for item in document_policy.get('structure',{}).get('chapters',[])}
    epub_headings = set()
    chapter_number_cues = (rule_revision in EPUB_NUMBERED_HEADING_RULES
                           and doc.language.casefold().partition('-')[0]=='en')
    if continuous and rule_revision in EPUB_CHAPTER_HEADING_RULES:
        from .epub_navigation import chapter_title_occurrences

        epub_headings = {block for block,target in chapter_title_occurrences(doc).items()
                         if block==target and block not in overrides}
        heading_ids.update(epub_headings)
    if rule_revision in VIEWPOINT_HEADING_RULES:
        from .dialogue_identity import heading as viewpoint_heading

        heading_ids.update(block.id for block in doc.blocks
                           if block.role=='body' and not block.issue and viewpoint_heading(block)[1])
    paragraph_links = set()
    if continuous and anchor=='paragraph' and dialogue_flow:
        from .performance import voice_paragraphs

        for paragraph in voice_paragraphs(source_passages,heading_ids|overrides.keys(),performance_context):
            quote_pairs[paragraph] = 'tagged_pdf_voice_description'
            paragraph_links.update(zip(paragraph,paragraph[1:]))
    if casting and continuous and anchor=='paragraph':
        excluded = heading_ids|overrides.keys()
        for turn in casting.discovery['dialogue_turns']:
            if turn.get('wrapped_titled_report') or turn.get('wrapped_reporting_attachment'):
                lines = turn['native_continuation_blocks']
                if excluded.isdisjoint(lines):
                    paragraph_links.update(zip(lines,lines[1:]))
    flow_disputes=layout_disputes(doc,overrides,expanded=rule_revision in ('faithful-9','faithful-10','faithful-11',*SOURCE_STRUCTURE),
                                 margin_numbers=rule_revision in ('faithful-11',*SOURCE_STRUCTURE),
                                 unified=unified_source) if continuous else {}
    from .source_numbering import collect as source_numbering, item_key, split_numbered

    numbered = source_numbering(doc) if rule_revision in NUMBERING_RULES else {}
    from .epub_navigation import chapter_number_reading, chapter_part_readings

    chapter_parts = chapter_part_readings(doc) if rule_revision in CHAPTER_PART_READING_RULES else {}
    copyright_notices = ({b.id:spans for b in doc.blocks if b.id not in overrides and (spans:=copyright_readings(b))}
                         if rule_revision in COPYRIGHT_READING_RULES else {})
    copyright_titles = copyright_headings(doc,copyright_notices) if rule_revision in COPYRIGHT_HEADING_RULES else {}
    display_counts = {}
    if casting and rule_revision in DISPLAY_COMPLETION_READINGS:
        from .cast_displays import completion_readings

        display_counts = completion_readings(
            doc.blocks,casting,overrides,explicit_total=rule_revision in DISPLAY_COMPLETION_TOTAL_READINGS)
    from .text_evidence import repeated_mail_headers, suspect_characters

    character_repairs = repeated_mail_headers(doc.blocks, overrides) if rule_revision in CORROBORATED_CHARACTER_RULES else {}
    original_by_id={b.id:b.source for b in doc.blocks}
    authored_lines={b.id for b in doc.blocks if b.locator.get('authored_line_breaks')}
    verse_links = authored_verse_links(doc.blocks) if continuous and rule_revision in ('faithful-48','faithful-49','faithful-50','faithful-51',*SHARED_SPEECH_RULES) else {}
    verse_next = None
    table_context=' '.join(b.source for b in doc.blocks) if rule_revision in SOURCE_STRUCTURE else ''
    def flush(hold_tail=False):
        nonlocal buffer,source_ids,verse_next
        if buffer:
            joined=' '.join(buffer)
            protected=[];position=0
            for fragment,bid in zip(buffer,source_ids):
                if bid in protected_readings:
                    spoken,edits=protected_readings[bid]
                    shift=len(fragment)-len(spoken)
                    if fragment==spoken or fragment==CAPTION_ANNOUNCEMENT+spoken:
                        protected.extend((position+shift+edit['output_start'],position+shift+edit['output_end']) for edit in edits)
                position+=len(fragment)+1
            if hold_tail:
                from .boundaries import sentence_spans
                spans=list(sentence_spans(joined))
                if spans and not re.search(r'[.!?]["”’\')\]]*$',spans[-1]['text']):
                    flow_issues.append({'block':source_ids[-1],'reason':'An unfinished source sentence meets an unresolved region. Keep the fragment out of speech until its continuation is accounted for.','source_blocks':list(source_ids)})
                    if protected:
                        joined=joined[:spans[-1]['start']].rstrip()
                        protected=[(a,b) for a,b in protected if b<=len(joined)]
                    else:joined=' '.join(s['text'] for s in spans[:-1])
            repeated_units=set()
            repetitions=list(repeat_runs(joined)) if rule_revision in BOUNDED or continuous else []
            if rule_revision in BOUNDED and not protected:
                for m,n in repetitions:
                    ts=m[0].split();repeated_units.update(' '.join(ts[i:i+n]) for i in range(0,len(ts),n))
            if len(source_ids)>1 and source_ids[0] in verse_links:
                from .continuous import authored_line_ranges, AUTHORED_LINE_BYTES, AUTHORED_LINE_WORDS

                pieces = []
                for first,end in authored_line_ranges(buffer):
                    text = '\n'.join(buffer[first:end])
                    pieces.append({'text':text,'boundary':'authored_lines','source_ids':source_ids[first:end],
                                   'over_budget':len(text.split())>AUTHORED_LINE_WORDS or len(text.encode())>AUTHORED_LINE_BYTES})
            elif rule_revision in SOURCE_STRUCTURE and len(source_ids)==1 and source_ids[0] in authored_lines:
                if rule_revision in AUTHORED_LINE_RULES:
                    from .continuous import authored_passages

                    pieces=list(authored_passages(joined,protected))
                else:
                    pieces=[{'text':joined,'boundary':'authored_lines','over_budget':len(joined.split())>160 or len(joined.encode())>1000}]
            elif protected or continuous and not repetitions:
                from .continuous import passages
                from .performance import MARKER,QUOTATION
                table_passage=(rule_revision in TABLE_PASSAGE_RULES and len(source_ids)==1 and
                               doc.blocks[source_positions[source_ids[0]]].locator.get('table_grid'))
                limit=55 if table_passage else 120 if continuous else 65
                sentence_limit=(160 if rule_revision in ('faithful-9','faithful-10','faithful-11',*SOURCE_STRUCTURE) else 120) if continuous else limit
                balance_tail=(rule_revision in CURRENT_DELIVERY_RULES and continuous and len(source_ids)==1
                              and doc.blocks[source_positions[source_ids[0]]].role=='body'
                              and not re.search(f'{QUOTATION}|{MARKER}',joined))
                labelled = numbered.get(source_ids[0],()) if len(source_ids)==1 and source_ids[0] not in overrides else ()
                ranges = split_numbered(joined,labelled) if labelled else [(0,len(joined))]
                chapter_heading = (rule_revision in EPUB_CONTINUOUS_HEADING_RULES and len(source_ids)==1
                                   and source_ids[0] in epub_headings)
                pieces = [piece for start,end in ranges for piece in passages(
                    joined[start:end],max_words=limit,separate_incomplete=continuous and not chapter_heading and (
                        rule_revision in ('faithful-9','faithful-10','faithful-11',*SOURCE_STRUCTURE) or anchor=='paragraph'),
                    max_sentence_words=sentence_limit,whole_sentences=whole_sentences,
                    protected=[(a-start,b-start) for a,b in protected if start<=a and b<=end],
                    balance_tail=balance_tail,guillemets=guillemets)]
            else:pieces=[{'text':part,'boundary':'legacy','over_budget':False} for part in split(joined,rule_revision=rule_revision)]
            if casting:
                pieces = list(casting.split(joined,buffer,source_ids,pieces))
            elif mapped:
                solo_parts(joined,buffer,source_ids,pieces)
            for piece in pieces:
                part=piece['text']
                covered = piece.get('source_ids',source_ids)
                if 'source_ids' in piece and casting:
                    covered = [span['block'] for span in piece['cast']['reading_parts']]
                if hold_tail and piece['boundary']=='incomplete':
                    flow_issues.append({'block':source_ids[-1],'reason':'An unfinished source sentence meets an unresolved region. Keep the fragment out of speech until its continuation is accounted for.','source_blocks':list(source_ids)})
                    continue
                if piece['over_budget']:
                    reason='A source token or protected phrase exceeds the bounded continuous input budget. Supply an explicit source-supported reading.'
                    if whole_sentences:
                        reason='A source sentence exceeds the bounded one-request budget. Review the source and qualify an intact reading.'
                    flow_issues.append({'block':covered[0],'reason':reason,'source_blocks':list(covered)})
                    continue
                if rule_revision in ASIDES and PAUSE_ONLY.fullmatch(part):
                    if utterances and utterances[-1]['chapter']==chapter and utterances[-1].get('chapter_id')==chapter_id:
                        utterances[-1]['pause_samples']=max(12000,utterances[-1]['pause_samples'])
                        if casting:
                            utterances[-1]['authored_pause_samples']=12000
                        utterances[-1]['sources']=list(dict.fromkeys(utterances[-1]['sources']+source_ids))
                    continue
                if casting and not any(char.isalnum() for char in part):
                    # A cast seam can leave silent delimiters behind. The
                    # complete printing stays in the source decision.
                    continue
                utterance={'text':part,'sources':list(dict.fromkeys(covered)),'chapter':chapter,'language':'en','pause_samples':4320 if continuous else 7200}
                if 'reading_parts' in piece:
                    utterance['reading_parts'] = piece['reading_parts']
                if casting:
                    utterance['cast'] = piece['cast']
                    if planned := piece.get('reactions_after'):
                        utterance['reactions_after'] = planned
                    if scope := piece.get('source_instruction'):
                        utterance['source_instruction'] = scope
                    if piece.get('cast_seam'):
                        utterance['cast_seam'] = True
                        if not sentence_end.search(part):
                            utterance['pause_samples'] = 960
                if continuous:
                    utterance['delivery_boundary'] = piece['boundary']
                    if (quote_flow := quote_pairs.get(tuple(source_ids))) and part == ' '.join(joined.split()):
                        utterance['delivery_boundary'] = quote_flow
                if chapter_id is not None:utterance['chapter_id']=chapter_id
                if part in repeated_units:
                    utterance['literal_repeat']=True;utterance['pause_samples']=1200
                if rule_revision in ASIDES:
                    counts={v.lower() for bid in source_ids for v in COUNT_RE.findall(original_by_id[bid])}
                    spellings={count_words(int(v)) if v.isdigit() else v:v for v in counts}
                    protected=[spellings[m.strip().lower()] for m in re.findall(r',\s*([A-Za-z -]+)(?=[,.;!?])',part) if m.strip().lower() in spellings]
                    if protected:utterance['protected_counts']=protected
                utterances.append(utterance)
        buffer=[]; source_ids=[]; verse_next=None
    def flush_captions():
        nonlocal captions
        if captions:
            flush()
            for caption,bid in captions:buffer.append(CAPTION_ANNOUNCEMENT+caption);source_ids.append(bid)
            flush();captions=[]
    def narrative_pause(block, *, include_source=True):
        flush()
        if utterances and utterances[-1]['chapter']==chapter and utterances[-1].get('chapter_id')==chapter_id:
            utterances[-1]['pause_samples']=max(12000,utterances[-1]['pause_samples'])
            if casting:
                utterances[-1]['authored_pause_samples']=12000
            if include_source:
                utterances[-1]['sources']=list(dict.fromkeys(utterances[-1]['sources']+[block.id]))
    supported_citations=rule_revision in SUPPORTED_READINGS or policy.get('epub_citations')==2
    note_destinations=None
    formula_blocks = set() if projected_source else None
    for b in doc.blocks:
        b=with_silenced_images(b,silenced_images)
        block_chapter,block_chapter_id=chapter_at(b,source_positions[b.id],source_chapters,
                                                   by_source=by_source,unified=unified_source)
        if rule_revision in SOURCE_STRUCTURE and b.locator.get('auxiliary'):
            block_chapter=chapter or block_chapter;block_chapter_id=chapter_id
        section=policy.get('sections',{}).get(block_chapter,{})
        effective={**section_defaults,**section}
        if 'mode' in section:
            effective={**section_defaults,'code':'speak' if section['mode']=='procedure' else 'companion','references':'speak' if section['mode']=='study' else 'companion',**section}
        action='speak'; reason='Preserve authored content and qualifiers.'; connector=False;force_pause=False;cells=()
        publisher_caption=b.locator.get('publisher_caption') and b.id not in overrides
        if publisher_caption:
            reason=b.evidence[-1]
        omit_citations = (effective['references']=='companion' and b.locator.get('format')=='epub'
                          and (rule_revision in CITATION_READINGS or policy.get('epub_citations'))
                          and b.id not in overrides)
        if supported_citations and omit_citations and b.links:
            from .source_notes import reproject_links
            if note_destinations is None:
                note_destinations={'source.html#'+item.id:item for item in doc.blocks}
            b=reproject_links(b,note_destinations)
        source_readings = SourceReadings(b)
        source_issue = b.issue
        if rule_revision in CONTINUITY_RULES and (flow := b.locator.get('flow_review')):
            placement = overrides.get(flow['block'],{})
            if source_issue==flow['reason'] and (placement.get('action')=='companion'
                    or placement.get('placement')=='caption_after_paragraph'):
                source_issue = None
        if projected_source:
            source_issue = source_issue or source_readings.binding_issue()
            if source_readings.has_formula():
                formula_blocks.add(b.id)
        note_policy = effective.get('notes','after_paragraph')
        labels = numbered.get(b.id,()) if b.id not in overrides else ()
        label_spans = [label.span(b.source) for label in labels]
        chapter_part_spans = chapter_parts.get(b.id,()) if b.id not in overrides else ()
        copyright_spans = copyright_notices.get(b.id,())
        copyright_title = copyright_titles.get(b.id,()) if b.id not in overrides else ()
        numbered_body = bool(labels) and b.role=='body'
        signoff_spans = ()
        if rule_revision in SIGNOFF_READING_RULES and b.role=='body' and b.id not in overrides:
            from .epub_semantics import signoff_reading

            signoff_spans = signoff_reading(b)
        display_labels = ()
        assignments = ()
        if casting and rule_revision in DISPLAY_LABEL_READINGS and b.id not in overrides:
            from .cast_displays import label_readings

            assignments = (*casting.displayed.get(b.id,()),*casting.manual.get(b.id,()))
            display_labels = label_readings(b,assignments,extended=rule_revision in EXTENDED_DISPLAY_READINGS,
                                            headings=rule_revision in DISPLAY_HEADING_READINGS,
                                            details=rule_revision in DETAILED_DISPLAY_READINGS,
                                            affliction_ranks=rule_revision in DISPLAY_AFFLICTION_RANK_READINGS)
            if counts := display_counts.get(b.id):
                display_labels = sorted([*display_labels,*counts],key=lambda span:span['source_start'])
        occupied = [*label_spans,*signoff_spans,*chapter_part_spans,*copyright_spans,*copyright_title,
                    *display_labels,*(span for span,_ in source_readings.paragraph_spans)]
        chapter_number = (chapter_number_reading(b,occupied)
                          if chapter_number_cues and b.id in epub_headings else ())
        occupied.extend(chapter_number)
        rank_modifiers = ()
        if rule_revision in RANK_MODIFIER_READINGS and b.id not in overrides and b.role in ('body','heading'):
            from .rank_modifiers import source_spans as rank_modifier_spans

            rank_modifiers = rank_modifier_spans(b,assignments,occupied)
        decorative_face = ()
        if rule_revision in DECORATIVE_FACE_READINGS and b.id not in overrides and effective['mode']!='procedure':
            decorative_face = decorative_face_reading(b,[*occupied,*rank_modifiers])
            if decorative_face and any('emoji_speech' in settings
                                       for _,settings in resolver.scoped_conventions(block_chapter,block_chapter_id,None)):
                decorative_face = ()
        web_addresses = ()
        if rule_revision in PRINTED_WEB_ADDRESSES and b.id not in overrides:
            from .web_reading import source_addresses

            web_addresses = source_addresses(b, [*occupied, *rank_modifiers, *decorative_face])
        bid_pauses = ()
        if (rule_revision in BID_READBACK_RULES and b.role=='body' and not b.issue and b.id not in overrides
                and ('—' in b.source or '–' in b.source)):
            from .dialogue_live_speech import bid_readback_pauses

            bid_pauses = bid_readback_pauses(b, [*occupied, *rank_modifiers, *decorative_face, *web_addresses,
                                                 *b.locator.get('inline_semantics', ())])
        counted_beats = ()
        if (rule_revision in COUNTED_BEAT_READINGS and doc.format=='epub' and b.role=='body'
                and b.id not in overrides and effective['mode']!='procedure'):
            from .epub_semantics import counted_beat_readings

            counted_beats = counted_beat_readings(b,[*occupied,*rank_modifiers,*decorative_face])
        citation_only, citations = False, []
        if omit_citations:
            from .epub_citations import NOTES, reference_content
            citation_only, citations = reference_content(b,block_chapter or '',supported=supported_citations)
        reading_projection = {} if casting or mapped else None
        text,prepared_spans = source_readings.paragraph(note_policy,modern=rule_revision in MODERN,contextual=bool(resolver),
                                                      unified=unified_source,projected=projected_source,
                                                      extra_spans=[*label_spans,*signoff_spans,*chapter_part_spans,*chapter_number,
                                                                   *copyright_spans,*copyright_title,*display_labels,
                                                                   *rank_modifiers,*decorative_face,*web_addresses,*bid_pauses,
                                                                   *({**span,'kind':'hidden'} for span in citations)],
                                                      projection_audit=reading_projection,omit_citations=omit_citations)
        initial_reading=text
        if numbered_body and any(label.start for label in labels):
            text = text.replace('\r','\n')
        table_fragments=[]
        prepared_text=text
        task=b.locator.get('checklist')
        if task and text.startswith(task['marker']):
            text=('Checked. ' if task['checked'] else 'Unchecked. ')+text[len(task['marker']):]
        reference_section=b.role=='reference' or b.locator.get('reference_classification',{}).get('kind')=='epub_reference_section'
        # A bibliography nested under Notes may introduce a list with explanatory prose.
        if (omit_citations and b.role=='body' and NOTES.fullmatch((block_chapter or '').strip())
                and b.locator.get('reference_classification',{}).get('section')=='bibliography'):
            reference_section=False
        optional_reference=rule_revision in ('faithful-7','faithful-8','faithful-9','faithful-10','faithful-11',*SOURCE_STRUCTURE) and reference_section and effective['references']=='companion'
        if citation_only: action='companion';reason='Bibliographic citation retained in the companion by the selected reference policy.';text=''
        elif optional_reference: action='companion';reason='Positively identified optional reference material retained in the companion by the selected policy.';text=''
        elif b.role=='furniture' and 'publisher_section' in b.locator:
            action='companion'; reason=b.evidence[-1]; text=''
        elif continuous and b.role=='furniture':action='companion';reason='Repeated margin furniture retained in companion.';text=''
        elif b.id in flow_disputes:action='unreadable';reason=flow_disputes[b.id];text=''
        elif source_issue: action='unreadable'; reason=source_issue; text=''
        elif b.role in ('hidden','navigation'):action='companion';reason='Explicit hidden or navigation structure retained in source companion; primary prose continues in spine order.';text=''
        elif b.role=='furniture': action='companion'; reason='Position and repeated page-number sequence identify a printed folio; original text is retained.'; text=''
        elif b.role=='cover': action='companion'; reason='Package-declared cover asset preserved in the original EPUB and source companion.'; text=''
        elif b.role=='placeholder': action='companion'; reason='Source edition supplies only an illustration placeholder; preserve it without inventing visual content.'; text=''
        elif b.role=='reference' and effective['references']=='companion': action='companion'; reason='Explicitly labeled publisher/license lookup material retained by the approved reference policy.'; text=''
        elif b.role=='note': action='companion'; reason='Note preserved beside its linked claim in speech and in the companion.'; text=''
        elif b.locator.get('supplemental_note') and note_policy=='companion':
            action='companion'; reason='Supplemental note retained in the companion by the selected notes policy.';text=''
        elif b.role=='code' and effective['code']=='companion':
            action='companion'; reason='Exact literal retained in timed companion.'; text=''
            if not b.locator.get('alternate_rendering'):
                text='A literal block is available in the companion.'
                connector=True
        elif b.role=='code':
            text='Literal block. '+b.source; reason='Follow a procedure: speak the exact literal block by explicit policy.'; connector=True
        elif b.role=='table':
            rows=b.locator.get('rows',[])
            column_headers=b.locator.get('table_header_cells') if rule_revision in ('faithful-15',*CURRENT_DELIVERY_RULES) else None
            excluded={tuple(pair) for pair in b.locator.get('table_hidden_cells',())} if column_headers is not None else set()
            caption='';note_suffix='';cell_spans={}
            if resolver and rows and not b.locator.get('table_grid'):
                from .table_readings import split_cell_fractions
                table_fragments=split_cell_fractions(rows,0 if column_headers==[] else 1,excluded=excluded)
            if effective['tables']=='companion': action='companion'; reason='User explicitly selected table lookup in companion.'; text='The full table is available in the companion.'; connector=True
            elif table_fragments:
                action='companion';reason='The table contains fraction-like fragments in separate cells.'
                text='The full table is available in the companion.';connector=True
            elif b.locator.get('table_grid'):
                from .table_readings import grid_for_speech

                marker = resolver.table_ditto(b,block_chapter,block_chapter_id) if resolver else None
                text,cells,prepared_spans,table_issue = grid_for_speech(b,note_policy,table_context,marker=marker)
                prepared_text = text
                reason = ('Read the cells in the order established by the printed layout.' if b.locator.get('table_evidence')
                          else 'Read each authored table cell with its verified labels in source order.')
                if table_issue:
                    action,reason,text,cells = 'unreadable',table_issue,'',()
            elif rows:
                if rule_revision in SOURCE_STRUCTURE:
                    from .table_readings import rows_for_speech
                    marker=resolver.table_ditto(b,block_chapter,block_chapter_id) if resolver else None
                    readings,cell_spans,note_suffix,caption = source_readings.table(
                        note_policy,column_headers,projected=projected_source)
                    rows,table_issue=rows_for_speech(rows,table_context,marker=marker,cell_readings=readings,
                                                   header_columns=b.locator.get('header_columns') if resolver else None,
                                                   column_headers=column_headers,excluded=excluded)
                    if table_issue:action='unreadable';reason=table_issue;text='';rows=[]
            if rows and action=='speak' and not b.locator.get('table_grid'):
                headers=rows[0]
                if column_headers!=[] and any(len(r)!=len(headers) for r in rows): action='unreadable'; reason='Table cells do not have reliable header associations.'; text=''
                else:
                    if resolver:
                        from .contextual import table_view
                        text,cells=table_view(rows,b.locator.get('header_columns'),column_headers=column_headers,caption=caption,excluded=excluded)
                        text+=note_suffix
                        if cell_spans or column_headers is not None:
                            prepared_text=text
                            caption_end=len(caption.rstrip())
                            prepared_spans=[(len('Table. ')+a,len('Table. ')+min(b,caption_end))
                                            for a,b in cell_spans.get((-1,0),()) if a<caption_end]
                            for start,_,row,column,*_ in cells:
                                prepared_spans.extend((start+a,start+b) for a,b in cell_spans.get((row,column),()))
                    else:text='Table. '+' '.join('; '.join(f'{h}: {v}' for h,v in zip(headers,row))+'.' for row in rows[1:])
                    reason='Speak every data row with its authored labels where available.' if column_headers is not None else 'Speak every row with explicit header labels; keep exact table in companion.'
        if effective['references']=='companion' and re.search(r'^(bibliography|references|works cited|index)$',block_chapter,re.I):
            action='companion'; reason='Bibliography lookup retained in companion by selected policy.'; text=''
        if b.id in overrides:
            override=overrides[b.id];action=override['action'];reason=override['reason'];connector=False
            force_pause=action=='pause'
            if action in ('companion','pause'):
                text=''
            elif 'spoken' in override:
                text=override['spoken']
            elif not projected_source and (rule_revision not in MODERN or b.issue):
                text=prepared_paragraph(b,unified=unified_source)
            elif source_issue:
                text=prepared_text
            if action=='companion' and override.get('announce'):
                text='The '+override['announce']+' is available in the companion.';connector=True
        if rule_revision in SOURCE_STRUCTURE and action=='speak' and b.id not in overrides:
            from .pronunciation import unresolved
            from .epub_semantics import note_issues
            hints=unresolved(b)+note_issues(b,note_policy)
            if hints:action='unreadable';reason=' '.join(hints);text=''
        damaged=character_repair=None
        if rule_revision in NORMALIZATION_TRACE and text:
            damaged=suspect_characters(text)
            if damaged:
                damaged['input_basis']='block_source' if text==b.source else 'prepared_reading'
                if text!=b.source:damaged['input']=text
                if action=='speak' and text==b.source and (repair:=character_repairs.get(b.id)):
                    text=text[:repair['start']]+repair['replacement']+text[repair['end']:]
                    character_repair=repair
                    reason='Restore closing punctuation from an intact mail header with the same field, printed name and address.'
                else:
                    action='unreadable';reason='Source reading has an unmapped, private-use or control character. Check the original and supply a verified reading.';text=''
        if rule_revision in ('faithful-10','faithful-11',*SOURCE_STRUCTURE):
            if chapter!=block_chapter or chapter_id!=block_chapter_id:after_source_gap=False
            placement=overrides.get(b.id,{}).get('placement')
            independent_caption=publisher_caption or placement=='caption_after_paragraph'
            prose=bool(text) and not (PAUSE_ONLY.fullmatch(text) or SCENE_MARKER.fullmatch(text))
            if action=='speak' and after_source_gap and prose and not independent_caption and b.role!='heading' and b.id not in heading_ids and placement!='standalone' and re.match(r'^[\s"“‘(\[]*[a-z]',text):
                action='unreadable';reason='A source continuation follows an unresolved body region. Verify its missing prefix before narration.';text=''
            if action=='unreadable':after_source_gap=True
            elif action=='speak' and prose and not independent_caption:after_source_gap=False
        scene_marker=rule_revision in MODERN and b.id not in overrides and action=='speak' and (b.role=='scene_break' or bool(SCENE_MARKER.fullmatch(text.strip())))
        divider=False
        if (rule_revision in DECORATIVE_DIVIDER_READINGS and b.id not in overrides and action=='speak'
                and effective['mode']!='procedure'):
            from .web_reading import decorative_divider

            divider=decorative_divider(b)
        pause_marker=force_pause or scene_marker or divider or (rule_revision in ASIDES and action=='speak' and bool(PAUSE_ONLY.fullmatch(text)))
        if pause_marker:
            action='pause'; text=''
            reason=('Printed decorative divider between passages.' if divider else
                    'Punctuation-only narrative pause; preserve the exact source without asking the voice model to invent speech.')
        abbreviation_audit={};normalization_audit={}
        explicit_reading=rule_revision in MODERN and b.id in overrides and 'spoken' in overrides[b.id]
        preserve_lines=rule_revision in SOURCE_STRUCTURE and b.id in authored_lines and not explicit_reading
        literals=tuple((s['source_start'],s['source_end']) for s in b.locator.get('inline_semantics',[]) if s['kind']=='literal')
        projection=None;context_events=[];context_spans=[]
        if resolver and action=='speak' and b.id not in overrides:
            from .source_passages import plain_emphasis_delimiters

            emphasis = (plain_emphasis_delimiters(b,text,publisher=publisher_emphasis)
                        if rule_revision in PLAIN_EMPHASIS_RULES and effective['mode']!='procedure' else ())
            projection,context_events=resolver.prepare(b,text,chapter=block_chapter,chapter_id=block_chapter_id,cells=cells,
                                                       prepared_spans=prepared_spans if text==prepared_text else None,
                                                       omit_delimiters=emphasis)
        mapping=None
        turns=()
        if mapped and action=='speak':
            from .full_cast import authored_ownership
            mapping=ReadingMap(b.source)
            mapping.advance(initial_reading,reading_projection.get('edits'))
            mapping.advance(prepared_text)
            semantic_layers=len(mapping.layers)
            mapping.advance(text)
            if projection:
                mapping.advance(projection.text,projection.mask_edits)
            turns=authored_ownership(b.source,b.locator)
        spoken=normalize(projection.text if projection else text,{} if explicit_reading else aliases,rule_revision,abbreviation_audit,
                         preserve_lines=preserve_lines or numbered_body,normalization_audit=normalization_audit,source=b.source,
                         literals=() if projection and projection.slots else literals,typed=b.role!='code' and not explicit_reading,mapping=mapping,turns=turns)
        if projection:
            spoken,context_spans=projection.finish(spoken,abbreviation_audit,normalization_audit,mapping=mapping)
        placement=overrides.get(b.id,{}).get('placement')
        prefix=(CAPTION_ANNOUNCEMENT if action=='speak' and (publisher_caption or
                rule_revision in CAPTION_READING_RULES and continuous and placement=='caption_after_paragraph') else '')
        if casting and action=='speak':
            casting.prepare(b,spoken,reading=prepared_text,audit=reading_projection,reactions=reactions.get(b.id,()),
                            instructions=source_instructions.get(b.id,()),
                            reading_offset=len(prefix),
                            semantic=ReadingMap(b.source,mapping.layers[:semantic_layers],reading=prepared_text) if mapping else None,
                            projection=ReadingMap(prepared_text,mapping.layers[semantic_layers:],reading=spoken) if mapping else None)
        decisions.append({'block':b.id,'action':action,'reason':reason,'evidence':b.evidence,'rule':rule_revision,'destination':'source.html#'+b.id,'source':b.source,'spoken':spoken,'connector':connector,'section_policy':effective})
        if citations:
            decisions[-1]['companion_citations']=citations
            if supported_citations and action=='speak' and reason=='Preserve authored content and qualifiers.':
                decisions[-1]['reason']='Read the prose and keep the marked citation details in the companion.'
        if mapping is not None and mapping.layers:
            decisions[-1]['reading_map']=mapping.layers
        if prefix:
            decisions[-1]['spoken_prefix']=prefix
        if rule_revision in SOURCE_STRUCTURE:decisions[-1].update(chapter=block_chapter,chapter_occurrence=block_chapter_id or block_chapter)
        if label_spans and action=='speak':decisions[-1]['source_numbering']=label_spans
        if chapter_part_spans and action=='speak':decisions[-1]['source_chapter_part']=chapter_part_spans
        if b.id in epub_headings and action=='speak': decisions[-1]['source_chapter_heading']='EPUB navigation target'
        if chapter_number and action=='speak':decisions[-1]['source_chapter_number']=list(chapter_number)
        if copyright_spans and action=='speak':decisions[-1]['source_copyright_notice']=copyright_spans
        if copyright_title and action=='speak':decisions[-1]['source_copyright_heading']=copyright_title
        if signoff_spans and action=='speak':decisions[-1]['source_signoff']=list(signoff_spans)
        if display_labels and action=='speak':decisions[-1]['source_display_labels']=display_labels
        if rank_modifiers and action=='speak':decisions[-1]['source_rank_modifiers']=rank_modifiers
        if decorative_face and action=='speak':decisions[-1]['source_decorative_face']=list(decorative_face)
        if counted_beats and action=='speak':decisions[-1]['source_counted_beats']=counted_beats
        if web_addresses and action=='speak':decisions[-1]['source_web_addresses']=web_addresses
        if bid_pauses and action=='speak':decisions[-1]['source_bid_readbacks']=bid_pauses
        if normalization_audit:
            decisions[-1]['normalization']=normalization_audit
        if normalization_audit or context_spans:
            protected_readings[b.id]=(spoken,normalization_audit.get('edits',[])+[{'output_start':a,'output_end':z} for a,z in context_spans])
        if context_events:
            decisions[-1]['context_events']=context_events
            if any(row['view']['kind']=='prepared_reading' for row in context_events):decisions[-1]['context_input']=text
        if resolver and (structure:=resolver.structural_evidence(
                b,cells,table_fragments if action=='companion' else (),source_readings)):
            decisions[-1]['context_structure']=structure
        if damaged:decisions[-1]['source_characters']=damaged
        if character_repair:decisions[-1]['source_character_repair']=character_repair
        if (optional_reference or continuous and b.role=='furniture') and b.issue:decisions[-1]['source_warning']=b.issue
        if rule_revision in ('faithful-5','faithful-6','faithful-7','faithful-8','faithful-9','faithful-10','faithful-11',*SOURCE_STRUCTURE):decisions[-1]['abbreviations']=abbreviation_audit
        if rule_revision in MODERN:
            from .boundaries import sentence_spans
            decisions[-1]['sentence_spans']=list(sentence_spans(spoken))
        if chapter!=block_chapter or chapter_id!=block_chapter_id:
            flush();flush_captions()
            if continuous and utterances:utterances[-1]['pause_samples']=36000
            chapter=block_chapter;chapter_id=block_chapter_id
        if (action=='speak' and b.locator.get('decorative_divider_before')
                and not b.locator.get('decorative_divider_offsets') and b.id not in overrides):
            narrative_pause(b,include_source=False)
        verse = (preserve_lines and b.role=='body' and action=='speak' and bool(spoken)
                 and not overrides.get(b.id,{}).get('placement') and not b.locator.get('standalone_passage') and not signoff_spans
                 and (b.id in verse_links or b.id==verse_next))
        if verse_next and (b.id!=verse_next or not verse):
            flush()
        heading=continuous and (b.role=='heading' or b.id in heading_ids)
        if continuous and action=='unreadable':
            hold = rule_revision in ('faithful-9','faithful-10','faithful-11',*SOURCE_STRUCTURE)
            if rule_revision in CONTINUITY_RULES and source_ids:
                previous = doc.blocks[source_positions[source_ids[-1]]]
                left,right = previous.locator,b.locator
                # An authored last line cut off with an em dash can be read
                # through its printed ending before the next spine item.
                if (left.get('occurrence') is not None and right.get('occurrence') is not None
                        and left['occurrence']!=right['occurrence'] and left.get('path')!=right.get('path')
                        and left.get('page') is None and right.get('page') is None
                        and previous.source.rstrip().rstrip('”’"»').endswith('—')):
                    hold = False
            flush(hold_tail=hold)
            flush_captions()
        if placement is not None and (placement not in ('caption_after_paragraph','standalone') or action!='speak'):
            raise Error('delivery_policy','Caption or standalone placement requires a verified speech reading.')
        if publisher_caption and action=='speak':
            captions.append((spoken,b.id))
            if not continuous or not buffer:
                flush_captions()
            continue
        if continuous and rule_revision in SUPPORTED_READINGS and action=='speak':
            from .text_source import display_line
            if placement is None and b.id not in overrides and display_line(b):
                placement='standalone'
            if buffer and source_ids:
                prior=doc.blocks[source_positions[source_ids[-1]]].locator
                if item_key(prior)!=item_key(b.locator):
                    flush()
        if placement is None and action=='speak' and (b.locator.get('standalone_passage') or signoff_spans):
            placement = 'standalone'
        if continuous and placement=='caption_after_paragraph':
            captions.append((spoken,b.id));continue
        if continuous and placement=='standalone':flush();flush_captions()
        if heading:flush()
        if pause_marker:
            narrative_pause(b)
        if verse:
            if b.id!=verse_next:
                flush()
            elif casting and not casting.same_boundary_voice(source_ids[-1],b.id):
                flush()
            buffer.append(spoken)
            source_ids.append(b.id)
            verse_next = verse_links.get(b.id)
            if verse_next is None:
                flush()
            continue
        if text:
            table_passage=rule_revision in TABLE_PASSAGE_RULES and b.locator.get('table_grid') and action=='speak'
            if preserve_lines or table_passage or numbered_body:flush()
            if not continuous and sum(len(x.split()) for x in buffer)+len(text.split())>65: flush()
            if continuous and buffer and source_ids:
                previous=doc.blocks[source_positions[source_ids[-1]]]
                if split_printed_word(previous,b,buffer[-1],unified=unified_source):
                    reason='Unresolved printed word split across source pages. Verify discretionary versus lexical hyphenation; no word is guessed.'
                    for decision in decisions:
                        if decision['block'] in (previous.id,b.id):decision.update(action='unreadable',reason=reason)
                    buffer.pop();source_ids.pop();flush(hold_tail=rule_revision in ('faithful-9','faithful-10','faithful-11',*SOURCE_STRUCTURE));flush_captions();after_source_gap=rule_revision in ('faithful-10','faithful-11',*SOURCE_STRUCTURE);continue
            if b.locator.get('decorative_divider_offsets') and b.id not in overrides:
                from .source_projection import SpanProjection
                projection=SpanProjection(b.source,spoken)
                cuts=sorted({at for offset in b.locator['decorative_divider_offsets']
                             if (at:=projection.boundary(offset)) is not None})
                start=0
                for end in cuts:
                    if part:=spoken[start:end].strip():
                        buffer.append(part);source_ids.append(b.id)
                    narrative_pause(b,include_source=False)
                    start=end
                spoken=spoken[start:].strip()
                if not spoken:continue
            buffer.append(spoken); source_ids.append(b.id)
            if preserve_lines:flush();continue
            if table_passage or numbered_body:
                flush()
                if continuous and utterances:
                    utterances[-1]['pause_samples']=8400
                continue
            if continuous and placement=='standalone':
                flush()
                if utterances:utterances[-1]['pause_samples']=8400
            if heading:
                flush()
                if utterances:utterances[-1]['pause_samples']=14400
            if continuous and anchor=='paragraph' and not heading and re.search(r'[.!?]["”’\')\]]*$',spoken):
                following = source_positions[b.id]+1
                continue_passage = (effective['mode']=='listen' and following<len(doc.blocks)
                                    and (b.id,doc.blocks[following].id) in paragraph_links)
                if (not continue_passage and (dialogue_flow or join_inline_events) and effective['mode']=='listen'
                        and following < len(doc.blocks) and len(buffer) == 1):
                    next_block = doc.blocks[following]
                    relationship = source_passages.between(b,next_block)
                    if relationship and next_block.id not in heading_ids and next_block.id not in overrides:
                        from .performance import quotation_flow, inline_event_continues
                        config = document_policy.get('performance', {})
                        if (dialogue_flow and b.id not in overrides and
                                (quote_flow := quotation_flow(
                                    source_passages.text(b,legacy_layout=False),
                                    source_passages.text(next_block,legacy_layout=False),
                                    relationship,config,performance_context))):
                            quote_pairs[b.id, next_block.id] = quote_flow
                            continue_passage = True
                        elif join_inline_events:
                            continue_passage = inline_event_continues(
                                source_passages.text(b),source_passages.text(next_block),
                                relationship,performance_context,config)
                if not continue_passage:
                    flush()
                    if utterances:utterances[-1]['pause_samples']=8400
            if continuous and captions and re.search(r'[.!?]["”’\')\]]*$',spoken):
                flush_captions()
    flush();flush_captions()
    for i,u in enumerate(utterances): u['id']=f'u{i+1:05d}'
    issues=[{'block':d['block'],'location':doc.blocks[i].locator,'reason':d['reason'],'repair':f'Use repair --block {d["block"]} --text-file verified.txt'} for i,d in enumerate(decisions) if d['action']=='unreadable']
    for i,d in enumerate(decisions):
        for reading in d.get('abbreviations',{}).get('review',[]):
            if resolver and resolver.config['mode']=='automatic':continue
            issues.append({'block':d['block'],'location':doc.blocks[i].locator,'reason':reading['reason'],'abbreviation':reading['source'],'repair':f'Use repair --pronounce "{reading["source"]}=VERIFIED READING" or a source-bound document policy for this occurrence.'})
        held=[event for event in d.get('context_events',[]) if event.get('hold')]
        if held:
            issues.append({'block':d['block'],'location':doc.blocks[i].locator,'kind':'context',
                           'reason_code':'ambiguous_context','reason':'The selected strict reading policy requires a decision for ambiguous expressions in this source block.',
                           'occurrences':[event['occurrence_id'] for event in held],
                           'repair':'Use contextual settings for the applicable scope or supply validated candidate selections.'})
    for issue in flow_issues:
        location=next(b.locator for b in doc.blocks if b.id==issue['block'])
        issues.append({**issue,'location':location,'repair':'Use a verified reading for this exact source occurrence.'})
    cast_report=casting.report(utterances,breeze_actions=rule_revision in BREEZE_ACTION_RULES) if casting else None
    if casting and rule_revision in CONTINUED_SENTENCE_RULES:
        from .continued_dialogue import partition_following_sentences

        readings = {row['block']:row.get('spoken_prefix','')+row['spoken'] for row in decisions}
        utterances = partition_following_sentences(utterances,casting.discovery['dialogue_turns'],readings,
                                                   whole_thought=rule_revision in NARRATED_THOUGHT_RULES,
                                                   polite_pickups=rule_revision in POLITE_PICKUP_RULES,
                                                   parenthetical_notes=rule_revision in NARRATOR_PARENTHETICAL_RULES)
        if rule_revision in NARRATOR_PICKUP_RULES:
            from .continued_dialogue import partition_narrator_pickups

            utterances = partition_narrator_pickups(utterances,cast_report,decisions,doc.json())
        for i,unit in enumerate(utterances,1):
            unit['id']=f'u{i:05d}'
    catalog=None
    if 'chapters' in policy:
        if rule_revision not in SOURCE_STRUCTURE:raise Error('selection_rules','Chapter selection requires an explicit narration-rules upgrade.')
        from .selection import parse,project
        selected_chapters=parse(policy['chapters']);policy['chapters']=selected_chapters
        utterances,issues,catalog=project(decisions,utterances,issues,selected_chapters)
    words=sum(len(u['text'].split()) for u in utterances)
    result={'schema_version':1,'rule_revision':rule_revision,'source_sha256':doc.source_sha256,'policy':policy,'aliases':aliases or {},'decisions':decisions,'utterances':utterances,'issues':issues,'estimated_minutes':round(words/150,1),'estimate_basis':'150 words/minute; excludes unresolved material','chapters':[u['chapter'] for i,u in enumerate(utterances) if i==0 or (utterances[i-1]['chapter'],utterances[i-1].get('chapter_id'))!=(u['chapter'],u.get('chapter_id'))], 'warnings':doc.warnings}
    if document_title:result['document_title']=document_title
    if catalog is not None:result['chapter_catalog']=catalog
    if resolver:result['contextual_resolution']=resolver.report([event for row in decisions for event in row.get('context_events',[])])
    if rule_revision in SOURCE_STRUCTURE:
        from .review_grouping import source_groups
        result['review_groups']=source_groups(doc.json(),result)
    if rule_revision in PERFORMANCE_RULES:
        from .performance import annotate
        annotate(result,doc,automatic_prose=automatic_prose,context_version=performance_context,
                 passages=source_passages,formula_blocks=formula_blocks,
                 **({'document_policy':document_policy} if document_policy!=policy.get('document',{}) else {}))
    if casting:
        from .full_cast import annotate_performance
        from .cadence import annotate as annotate_cadence
        result['full_cast'] = cast_report
        annotate_performance(result,doc,owned_focus=rule_revision in CAST_FOCUS_RULES,
                             context_version=performance_context if rule_revision in PERFORMANCE_RULES else 1,
                             automatic_prose=automatic_prose and rule_revision in PERFORMANCE_RULES)
        annotate_cadence(result,typographic_cutoffs=rule_revision in TYPOGRAPHIC_CUTOFF_RULES)
        if rule_revision in SHARED_SPEECH_RULES:
            from .shared_dialogue import expand
            from .cast_mix import GROUP

            result['utterances'] = expand(utterances)
            copies = [unit for unit in result['utterances'] if 'shared_take_of' in unit]
            additional = sum('performance_candidate' in unit for unit in copies)
            if additional:
                result['performance']['candidates'] += additional
            if ordered_words := sum(len(unit['text'].split()) for unit in copies if GROUP not in unit):
                result['estimated_minutes'] = round((words+ordered_words)/150,1)
        result['schema_version'] = 2
        if any(unit.get('reactions_after') for unit in utterances):
            result['performance']['bound'] = False
        if rule_revision in rules_since(558):
            from .cast_reactions import verify_reviewed_scope

            verify_reviewed_scope(result,reactions)
    if intake:=doc.metadata.get('intake'):
        source_fields = ('page','member','occurrence','frame','label','route','status',
                         'raw_OCR_reused','reason','location_id','sheet','slide','part')
        result['intake'] = {**intake,'language':doc.language,'units':[
            {field:item[field] for field in source_fields if field in item}
            for item in doc.inventory if isinstance(item,dict)]}
    if rule_revision in COUNTED_BEAT_READINGS:
        from .speech_text import attach_counted_beats

        attach_counted_beats(result['utterances'],decisions)
    if mapped:
        bind_sources(result['utterances'],decisions)
    if casting and rule_revision in rules_since(594):
        from .cast_reference import casting_readiness

        result['casting_preview'] = casting_readiness(result)
    result['plan_sha256']=key(result)
    return result
