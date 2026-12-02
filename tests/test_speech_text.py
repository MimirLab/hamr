from audiobook import continued_dialogue, full_cast, jobs, preview_compare, quote_timing, speech_text
from audiobook.importers import inspect
from audiobook.planner import plan


CURRENT = {'speech_text_revision': speech_text.REVISION}


def test_numbered_chapter_opening_uses_exact_whole_title_and_synthesis_only():
    chapter = '6. Through the Pass'
    cast = {'speaker':'narrator','kind':'narration','reading_parts':[
        {'block':'heading','start':0,'end':len(chapter)}, {'block':'body','start':0,'end':13}]}
    unit = {'text':chapter+' Good weather.', 'chapter':chapter,'chapter_id':'chapter-6','language':'en',
            'sources':['heading','body'],'cast':cast}
    old = {'plan':{'rule_revision':'faithful-204'}}
    new = {'plan':{'rule_revision':'faithful-205'}}
    text, options = jobs.planned_request(new,unit,None)
    assert text == 'Six. Through the Pass. Good weather.'
    assert options == jobs.planned_request(old,unit,None)[1]
    assert jobs.planned_request(old,unit,None)[0] == unit['text']
    assert unit['text'] == '6. Through the Pass Good weather.'
    for changed in ({'chapter_id':None},{'language':'fr'},{'sources':['heading']},
                    {'chapter':'7. A Different Pass'},{'quote_timing':{'spoken':True}},
                    {'cast':{**cast,'reading_parts':[{'block':'heading','start':2,'end':len(chapter)},
                                                    cast['reading_parts'][1]]}},
                    {'cast':{**cast,'speaker':'character:1'}}):
        assert speech_text.numbered_chapter({**unit,**changed}) is None


def test_narrated_repeat_requires_a_complete_neutral_report():
    cast = {'speaker':'narrator','kind':'narration'}
    unit = {'cast':cast,'text':'He repeated his words, "We’re beat."'}
    assert speech_text.narrated_repeat(unit)=='He repeated his words. We’re beat.'
    assert not speech_text.narrated_repeat({**unit,'cast':{**cast,'speaker':'character:1'}})
    assert not speech_text.narrated_repeat({**unit,'performance_candidate':{'recipe':'whisper'}})
    for text in ('She repeated my words: “How long?”','He repeated his words, “We’re beat…”',
                 'I repeated my words: “Very well.” Then he laughed.',
                 'She repeated her words, “You said ‘no.’”',
                 'He repeated his words, “We’re beat.'):
        assert not speech_text.narrated_repeat({**unit,'text':text})


def test_punctuation_layout_cleanup_keeps_visible_spacing_and_word_controls():
    source = 'Wait\ufeff—there\u2060\u200a\ufeff… He ran\ufeff \ufeff… no\ufeffbreak or a\u200db.'
    assert speech_text.clean(CURRENT,source)=='Wait—there\u200a… He ran … no\ufeffbreak or a\u200db.'
    assert speech_text.clean({},source)==source


def test_guidance_byte_ranges_are_projected_through_punctuation_cleanup():
    source = 'Élodie\ufeff— “déjà\u2060 \ufeff…” then “oui.”'
    spans = [('déjà\u2060 \ufeff…','déjà …'),('oui.','oui.')]
    scopes=[]
    for before,_ in spans:
        start = len(source[:source.index(before)].encode())
        scopes.append([start,start+len(before.encode())])
    options={'seed':42,'quote_guidance':scopes}
    actual, request=speech_text.request(CURRENT,source,options)
    assert request['seed']==42
    assert request['quote_guidance']!=scopes
    assert [actual.encode()[a:b].decode() for a,b in request['quote_guidance']]==[after for _,after in spans]
    assert options['quote_guidance']==scopes
    assert speech_text.request({},source,options)==(source,options)


def test_new_render_and_audition_keys_use_actual_payload_without_moving_old_keys():
    voice={}
    backend={'settings':{}}
    old={'voice':voice,'backend':backend}
    current={**old,**CURRENT}
    marked={'id':'u00001','language':'en','text':'I can\ufeff—'}
    spoken={**marked,'text':'I can—'}
    plain={**marked,'text':'Ordinary speech.'}
    assert jobs.clip_key(marked,current)==jobs.clip_key(spoken,old)
    assert jobs.clip_key(marked,current)!=jobs.clip_key(marked,old)
    assert jobs.clip_key(plain,current)==jobs.clip_key(plain,old)

    class Speech:
        def speech(self,text,voice,**options):
            return text,options

    result, = jobs.generate_takes(Speech(),current,[(marked,jobs.clip_key(marked,current))],1)
    assert result[2]=='I can—'
    assert marked['text']=='I can\ufeff—'
    audition, = preview_compare.requests(marked,voice,backend,{'original':{}},job=current)
    assert audition[1]=='I can—'


def test_continuation_saves_exact_source_and_uses_a_distinct_corrected_binding(tmp_path,monkeypatch):
    source=tmp_path/'dashed.txt'
    text='“I see”—Mira spoke—“that window\ufeff—the upper one.”'
    source.write_text(text,encoding='utf-8')
    reading=plan(inspect(source),{'full_cast':{}})
    voice={'reference_sha256':'a'*64,'transcript':'The window is open.'}
    monkeypatch.setattr(full_cast,'effective_voice',lambda *_:voice)
    monkeypatch.setattr(quote_timing,'alignment_models',lambda *_:{'fluid':{}})
    legacy={'plan':reading,'backend':{},'continued_dialogue_contract':continued_dialogue.REVISION}
    current={**legacy,**CURRENT}
    continued_dialogue.bind(None,legacy)
    continued_dialogue.bind(None,current)
    unit=reading['utterances'][0]
    clean=continued_dialogue.selection(current,unit)
    raw=continued_dialogue.selection(legacy,unit)
    assert raw['parts']==['I see—','that window\ufeff—the upper one.']
    assert clean['parts']==['I see—','that window—the upper one.']
    assert raw['source']==clean['source']
    assert raw['binding']!=clean['binding']
    assert reading['utterances'][2]['text']=='“that window\ufeff—the upper one.”'
