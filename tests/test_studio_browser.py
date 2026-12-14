"""Optional UI regression. Install Playwright and its Chromium browser in a test environment."""
from contextlib import closing

import pytest

from audiobook.core import Store
from test_studio import studio


def test_compare_and_shortlist_without_losing_the_story(tmp_path):
    pw = pytest.importorskip('playwright.sync_api')
    store = Store(tmp_path/'studio')
    with closing(store.db), studio(store) as url, pw.sync_playwright() as app:
        browser = app.chromium.launch()
        page = browser.new_page(viewport={'width':390, 'height':844}, has_touch=True)
        errors = []
        page.on('pageerror', lambda exc: errors.append(str(exc)))
        page.goto(url)
        page.locator('.lantern h2 a').click()
        page.locator('[data-cue="1"]').click()
        page.locator('.scene [data-audio="lantern-plain.mp3"]').click()
        pw.expect(page.locator('.cue.sounding')).to_contain_text('latch')
        pw.expect(page.locator('#track')).to_contain_text('Plain')
        page.locator('#close').click()

        page.locator('.banner a[href="#new"]').click()
        page.fill('#writing','“Stay a little longer,” said Ada.')
        page.fill('#title','A summer evening')
        page.locator('#mode label').last.click()
        page.locator('#style label').last.click()
        page.locator('#create a[href="#voices"]').click()
        page.locator('.voice-library input[type=search]').fill('Carl Sagan')
        page.locator('.voice-row:visible .star').click()
        page.locator('.voice-library input[type=search]').clear()
        page.locator('#short').click()
        pw.expect(page.locator('.voice-row:visible')).to_have_count(1)
        page.locator('.voice-row:visible [data-act=choose]').click()
        pw.expect(page.locator('#voice')).to_have_value('cast:carl-sagan')
        assert page.input_value('#mode :checked') == 'roles'
        assert page.input_value('#style :checked') == 'off'
        page.locator('#create .primary').click()
        pw.expect(page.locator('#modal-title')).to_have_text('A summer evening', timeout=30000)
        pw.expect(page.locator('#modal blockquote')).to_contain_text('Stay a little longer')
        assert not store.jobs()
        page.keyboard.press('Escape')
        page.locator('[data-act=discard]').click()
        page.locator('.open-book a[href="#new"]').click()
        pw.expect(page.locator('#writing')).to_have_value('')
        assert page.evaluate('document.documentElement.scrollWidth <= innerWidth')
        assert not errors
        browser.close()


def test_manual_cast_points_to_pending_voice_in_saved_book(tmp_path):
    from test_studio import upload

    pw = pytest.importorskip('playwright.sync_api')
    store = Store(tmp_path/'studio')
    source = '“Wait here,” said Nora.\n\n“Why?” asked Daniel.'.encode()
    with closing(store.db), studio(store) as url, pw.sync_playwright() as app:
        preview = upload(url,source)
        jid = upload(url,source,'queue',sha=preview['sha'])['id']
        browser = app.chromium.launch()
        page = browser.new_page(viewport={'width':390,'height':844},has_touch=True)
        errors = []
        page.on('pageerror',lambda exc:errors.append(str(exc)))
        page.goto(url+'#'+jid+'/overview')
        pw.expect(page.locator('.open-book h2')).to_have_text('Finish casting')
        pw.expect(page.locator('.open-book')).to_contain_text('2 speaking roles')
        page.locator('.open-book').get_by_text('Choose voices',exact=True).click()
        pw.expect(page.locator('#character')).to_contain_text('Narrator preview')
        pw.expect(page.locator('#character')).to_contain_text('Needs a voice')
        pw.expect(page.locator('#character')).not_to_contain_text('Voice saved')
        assert page.evaluate('document.documentElement.scrollWidth <= innerWidth')
        assert not errors
        browser.close()
