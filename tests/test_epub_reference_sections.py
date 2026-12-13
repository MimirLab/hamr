import io
from zipfile import ZipFile

from audiobook.importers import epub
from audiobook.planner import plan


def package(resources, *, landmarks='', guide=''):
    data=io.BytesIO()
    with ZipFile(data,'w') as archive:
        archive.writestr('META-INF/container.xml','<container><rootfiles><rootfile full-path="book.opf"/></rootfiles></container>')
        manifest=''.join(f'<item id="{key}" href="{key}.xhtml" media-type="application/xhtml+xml"/>' for key in resources)
        manifest+='<item id="nav" href="nav.xhtml" properties="nav" media-type="application/xhtml+xml"/>'
        archive.writestr('book.opf','<package><metadata><title>Section controls</title></metadata><manifest>'+manifest+
                        '</manifest><spine>'+''.join(f'<itemref idref="{key}"/>' for key in resources)+
                        '</spine><guide>'+guide+'</guide></package>')
        for key,body in resources.items():
            archive.writestr(key+'.xhtml','<html xmlns:epub="http://www.idpf.org/2007/ops"><body>'+body+'</body></html>')
        archive.writestr('nav.xhtml','<html xmlns:epub="http://www.idpf.org/2007/ops"><body><nav epub:type="landmarks">'+landmarks+'</nav></body></html>')
    return data.getvalue()


def words(result):
    return ' '.join(row['text'] for row in result['utterances'])


def test_epub_listen_keeps_reference_matter_in_the_existing_companion_path():
    resources={
        'rights':'<section epub:type="copyright-page"><h1>Publication details</h1><p>RIGHTS_POSTCODE_CANARY.</p></section>',
        'contents':'<nav epub:type="toc"><h1>Table of Contents</h1><p>CONTENTS_CANARY.</p></nav>',
        'foreword':'<section epub:type="frontmatter"><h1>Foreword</h1><p>The narrator welcomes the reader.</p></section>',
        'chapter':'<h1>The Dairy</h1><p><img src="common.jpg" alt="page break"/>Narrative starts here.</p>'
                  '<img src="photo.jpg" alt="Images"/><img src="map.jpg" alt="Map of Somerset cheese dairies"/>',
        'sources':'<h1>Sources &amp; Further Reading</h1><p>BIBLIOGRAPHY_CANARY.</p>',
        'credits':'<h1>Photo Credits</h1><p>CREDITS_CANARY.</p>',
        'advert':'<h1>Join our mailing list</h1><p>MAILING_LIST_CANARY.</p>',
    }
    document=epub(package(resources));result=plan(document)
    spoken=words(result)
    for forbidden in ['RIGHTS_POSTCODE_CANARY','CONTENTS_CANARY','BIBLIOGRAPHY_CANARY','CREDITS_CANARY','MAILING_LIST_CANARY','page break','Images']:
        assert forbidden not in spoken
    assert 'The narrator welcomes the reader.' in spoken
    assert 'Narrative starts here.' in spoken and 'Map of Somerset cheese dairies' in spoken
    suppressed={row['block'] for row in result['decisions'] if row['action']=='companion'}
    assert all(block.id in suppressed for block in document.blocks if '_CANARY' in block.source)
    assert any('_CANARY' in block.source for block in document.blocks)


def test_landmark_and_guide_classification_does_not_require_a_matching_heading():
    document=epub(package({'rights':'<h1>Notice</h1><p>Postal address stays outside the narration.</p>',
                          'intro':'<h1>Introduction</h1><p>Introduction prose stays in.</p>',
                          'bibliography':'<h1>Reading list</h1><p>Citation list stays outside.</p>'},
        landmarks='<a epub:type="copyright-page" href="rights.xhtml">Rights</a><a epub:type="bodymatter" href="intro.xhtml">Start</a>',
        guide='<reference type="bibliography" href="bibliography.xhtml" title="References"/>'))
    spoken=words(plan(document))
    assert 'Postal address' not in spoken and 'Citation list' not in spoken
    assert 'Introduction prose stays in.' in spoken


def test_anchored_backmatter_and_nested_narrative_sections_have_bounded_scope():
    data=package({'chapter':'<h1 id="credits">Picture acknowledgements</h1><p>CREDIT_CANARY.</p>'
                             '<h1 id="prologue">Prologue</h1><p>The story is beginning.</p>'
                             '<section epub:type="backmatter"><p>BACK_CANARY.</p>'
                             '<section epub:type="epilogue"><h2>Epilogue</h2><p>The final story returns.</p></section></section>'},
        landmarks='<a epub:type="credits" href="chapter.xhtml#credits">Credits</a>')
    spoken=words(plan(epub(data)))
    assert 'CREDIT_CANARY' not in spoken and 'BACK_CANARY' not in spoken
    assert 'The story is beginning.' in spoken and 'The final story returns.' in spoken


def test_study_mode_can_read_reference_sections_and_a_new_heading_resets_the_scope():
    document=epub(package({'book':'<h1>Copyright</h1><p>Copyright details.</p>'
                                '<h1>First Chapter</h1><p>New narrative.</p>'
                                '<h1>Bibliography</h1><p>Reference details.</p>'}))
    assert 'Copyright details.' not in words(plan(document))
    assert 'New narrative.' in words(plan(document))
    assert 'Copyright details.' in words(plan(document,{'mode':'study'}))


def test_heading_typo_hint_before_a_colon_keeps_the_printed_reading(tmp_path):
    from audiobook.intake import inspect_source
    source=tmp_path/'heading.epub'
    source.write_bytes(package({'chapter':'<h1>Chapter SixL: The Dairy</h1><p>The story starts here.</p>'}))
    document=inspect_source(source)
    result=plan(document)
    assert any('single-character typo' in warning for warning in document.warnings)
    assert 'Chapter SixL: The Dairy' in words(result)


def test_unwrapped_runs_preserve_semantics_and_heading_order():
    inline = 'The island<a epub:type="noteref" href="#n">1</a> sank.'
    note = '<aside id="n" epub:type="footnote">Note here.</aside>'
    for container in ('div','section','aside','blockquote','article','body'):
        content = 'Read 1<br/>23.<h2>Island</h2>'+inline
        body = content if container=='body' else f'<{container}>{content}</{container}>'
        doc = epub(package({'ch':body+note}))
        assert [b.role for b in doc.blocks]==['body','heading','body','note']
        assert ' '.join(words(plan(doc)).split())=='Read 1 23. Island The island sank. Note. Note here. End note.'
        assert plan(epub(package({'ch':body})))['issues']


def test_hidden_duplicate_and_split_visible_source_use_the_same_ticket_coverage():
    from audiobook.cast_tickets import source_target

    for html,visible in [('<span hidden="">Yes.</span> Yes.',5),('Yes. <span hidden="">Yes.</span>',0)]:
        doc = epub(package({'ch':'<div>'+html+'</div>'}))
        job = {'document':doc.json(),'plan':plan(doc,{'full_cast':True})}
        block, = doc.blocks
        assert block.source=='Yes. Yes.'
        assert source_target(job,f'{block.id}:{visible}:{visible+4}')['speaker']=='narrator'
        assert source_target(job,f'{block.id}:{5-visible}:{9-visible}') is None
    doc = epub(package({'ch':'<p>'+('Stay back. '*140)+'</p>'}))
    job = {'document':doc.json(),'plan':plan(doc,{'full_cast':True})}
    block, = doc.blocks
    assert len(job['plan']['utterances'])>1
    assert source_target(job,f'{block.id}:0:{len(block.source)}')['speaker']=='narrator'
