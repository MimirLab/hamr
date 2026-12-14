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


def test_edit_cover_crop_and_review_on_mobile(tmp_path):
    import io
    from PIL import Image
    from test_studio_publication import photo

    # The top and center of the artwork must be distinguishable at avatar size.
    artwork = Image.new('RGB',(160,320),'navy')
    artwork.paste('orange',(0,0,160,110))
    data = io.BytesIO()
    artwork.save(data,format='PNG')

    def shows_top(selector):
        with Image.open(io.BytesIO(page.locator(selector).screenshot())) as preview:
            red, _, blue = preview.getpixel((preview.width//2,preview.height//2))[:3]
            return red > blue
    pw = pytest.importorskip('playwright.sync_api')
    store = Store(tmp_path/'shelf')
    with closing(store.db), studio(store) as url, pw.sync_playwright() as app:
        browser = app.chromium.launch()
        page = browser.new_page(viewport={'width':390,'height':844},has_touch=True)
        page.set_default_timeout(8000)
        errors = []
        page.on('pageerror', lambda exc:errors.append(str(exc)))
        page.goto(url+'#new')
        page.fill('#writing','“Hello,” Ada whispered.\n\n“Yes,” Ben replied.')
        page.fill('#title','Lanterns')
        page.select_option('#voice','cast:carl-sagan')
        page.locator('#mode label').last.click()
        page.locator('#create .primary').click()
        page.locator('#consent').wait_for()
        page.click('#save')
        page.click('[data-act=detailsEdit]')
        page.fill('#meta-title','Lanterns at Sea')
        page.fill('#meta-authors','Coral West')
        page.click('[data-act=detailsSave]')
        pw.expect(page.locator('h1')).to_have_text('Lanterns at Sea')
        page.click('[data-act=artPicker]')
        pw.expect(page.locator('.art-choice .binding strong')).to_have_text('Lanterns at Sea')
        page.set_input_files('#local-art',{'name':'sample.png','mimeType':'image/png','buffer':photo()})
        page.click('[data-act=artUpload]')
        page.wait_for_selector('.open-book .binding img')
        page.click('.tabs a[href$="/cast"]')
        page.locator('#roles a').filter(has_text='Ada').click()
        page.click('[data-act=portrait]')
        page.set_input_files('#local-art',{'name':'face.png','mimeType':'image/png','buffer':data.getvalue()})
        assert shows_top('.upload-preview .avatar')
        page.click('[data-act=artUpload]')
        page.wait_for_selector('.profile .avatar img')
        assert shows_top('.profile .avatar') and shows_top('#roles [aria-current] .avatar')
        page.click('[data-act=portrait]')
        assert shows_top('.art-choice .avatar')
        page.click('[data-act=crop]')
        pw.expect(page.locator('[data-act=cropSave]')).to_be_enabled()
        assert shows_top('.crop')
        page.locator('.original').tap(position={'x':35,'y':125})
        assert not shows_top('.crop')
        page.click('[data-act=cropReset]')
        assert shows_top('.crop')
        page.locator('#crop-zoom').fill('1.8')
        box = page.locator('.crop').bounding_box()
        x, y = box['x']+box['width']/2, box['y']+box['height']*.9
        page.mouse.move(x,y)
        page.mouse.down()
        page.mouse.move(x,y-box['height']*.88,steps=6)
        page.mouse.up()
        assert float(page.input_value('#crop-y'))>0
        page.locator('#crop-y').fill('1')
        assert not shows_top('.crop')
        page.click('[data-act=cropSave]')
        page.wait_for_selector('.profile .avatar img')
        # A square chosen by hand keeps its framing, including on reload.
        page.reload()
        page.wait_for_selector('.profile .avatar img')
        assert not shows_top('.profile .avatar')
        page.click('[data-act=portrait]')
        pw.expect(page.locator('.art-choice')).to_have_count(2)
        page.keyboard.press('Escape')
        page.click('.tabs a[href$="/editions"]')
        page.click('[data-act=editionReview]')
        pw.expect(page.locator('#changes')).to_contain_text('Coral West')
        page.check('#rights')
        page.click('[data-act=applyTags]')
        pw.expect(page.locator('h2').filter(has_text='Edition 2')).to_be_visible()
        assert page.evaluate('document.documentElement.scrollWidth <= innerWidth')
        assert not errors
        job,=store.jobs()
        assert job['metadata_overrides']['authors']==['Coral West']
        assert job['metadata_overrides']['cover'].startswith('art-')
        assert job['document']['title']!='Lanterns at Sea'
        browser.close()


def test_motion_follows_live_work_and_respects_the_listener(tmp_path):
    from audiobook import jobs
    from audiobook.core import writejson
    from test_studio import upload
    pw = pytest.importorskip('playwright.sync_api')
    store = Store(tmp_path/'studio')
    with closing(store.db), studio(store) as url, pw.sync_playwright() as app:
        text=b'A lighthouse in the fog.\n\nA gull on the road.'
        preview=upload(url,text)
        jid=upload(url,text,'queue',sha=preview['sha'])['id']
        job=store.get(jid)
        browser=app.chromium.launch()
        page=browser.new_page(viewport={'width':1280,'height':840})
        errors=[]
        page.on('pageerror',lambda e:errors.append(str(e)))
        def assert_full_banner():
            frame=page.locator('.banner').bounding_box()
            painting=page.locator('.banner .horizon').bounding_box()
            assert painting['x']<=frame['x']+1
            assert painting['x']+painting['width']>=frame['x']+frame['width']-1
            assert page.locator('.lamplight').bounding_box()==painting
            page.wait_for_function("""()=>{
              const moon=document.querySelector('.moon').getBoundingClientRect();
              const reflection=document.querySelector('.moon-track ellipse').getBoundingClientRect();
              return Math.abs(moon.x+moon.width/2-reflection.x-reflection.width/2)<1;
            }""")
            assert page.locator('.banner .panorama').bounding_box()==frame
            assert painting['y']+painting['height']>=frame['y']+frame['height']-1
            stars=page.locator('.fixed-stars')
            pw.expect(stars).to_be_visible()
            assert stars.bounding_box()['width']>frame['width']*.95
            # The highest peak is just over 20% down the source painting.
            peak=painting['y']+painting['height']*.20
            if page.locator('.constellation').count():
                shape=page.locator('.constellation').bounding_box()
                assert shape['y']+shape['height']<peak
            # Probe the highest peak and two low passes in painting coordinates.
            # A flat cutoff would leave the passes bare. On phones the painting crops.
            assert page.locator('.banner .distant-stars').evaluate("""field=>{
              const art=document.querySelector('.horizon').getBoundingClientRect();
              const hits=(x,y)=>document.elementsFromPoint(art.left+art.width*x/2172,
                 art.top+art.height*y/724).includes(field);
              field.style.pointerEvents='all';
              const clipped=[[556,149],[1017,281],[1265,280]].every(([x,y])=>
                hits(x,y-12) && !hits(x,y+12));
              field.style.removeProperty('pointer-events');
              return clipped;
            }""")
            assert page.evaluate('document.documentElement.scrollWidth<=innerWidth')

        def assert_moon_blocks_stars():
            # With motion paused, replacing the stars with red must change the
            # sky around the moon but leave both sides of the lunar disc intact.
            moon=page.locator('.moon').bounding_box()
            field=page.locator('.distant-stars')
            def sample(fraction):
                r=round(min(moon['width'],moon['height'])*fraction)
                return page.screenshot(clip=dict(x=round(moon['x']+moon['width']/2)-r,
                    y=round(moon['y']+moon['height']/2)-r,width=2*r,height=2*r))
            sky,disc=sample(.32),sample(.08)
            field.evaluate('e=>e.style.background="red"')
            assert sample(.32)!=sky
            assert sample(.08)==disc
            field.evaluate('e=>e.style.removeProperty("background")')

        def assert_moving():
            flight=page.locator('.form.chosen')
            pw.expect(flight).to_have_css('animation-play-state','running')
            assert flight.evaluate("""async node=>{
              const animation=await node.getAnimations()[0].ready;
              const start=animation.currentTime;
              await new Promise(done=>requestAnimationFrame(()=>requestAnimationFrame(done)));
              return animation.currentTime>start;
            }""")
        page.goto(url+'#system')
        pw.expect(page.locator('.star-map')).to_be_visible()
        pw.expect(page.locator('.ink-work')).to_be_hidden()
        assert page.locator('.horizon').evaluate('async image=>{await image.decode();return image.naturalWidth>0}')
        assert_full_banner()
        # Between shapes the lines go dark, but their stars must still be there.
        page.locator('.star-map').evaluate('e=>e.getAnimations({subtree:true}).forEach(a=>a.currentTime=9300)')
        pw.expect(page.locator('.constellation')).to_have_css('opacity','0')
        stars=page.locator('.fixed-stars')
        pw.expect(stars).to_be_visible()
        assert stars.evaluate('e=>!e.getAnimations({subtree:true}).length')
        page.set_viewport_size({'width':1920,'height':810})
        assert_full_banner()
        page.check('#online')
        page.click('.motion-controls .btn')
        pw.expect(page.locator('#motion-preview')).to_be_visible()
        pw.expect(stars).to_be_visible()
        pw.expect(page.locator('#task')).to_have_count(0)
        assert_moving()
        page.click('#motion-preview .motion-toggle')
        pw.expect(page.locator('.form.chosen')).to_have_css('animation-play-state','paused')
        picker=page.get_by_role('combobox',name='Jump to a spirit')
        picker.select_option('Wolf')
        pw.expect(page.locator('.song.chosen')).to_have_css('opacity','1')
        assert_moon_blocks_stars()
        page.click('#motion-preview a[href="#system/sky"]')
        pw.expect(page.locator('.constellation')).to_have_attribute('data-spirit','Wolf')
        assert_moon_blocks_stars()
        pw.expect(page.locator('#online')).to_be_checked()
        picker.select_option('Stag')
        pw.expect(page.locator('.constellation')).to_have_attribute('data-spirit','Stag')
        page.click('#motion-preview a[href="#system/preview"]')
        pw.expect(page.locator('.forest.chosen')).to_have_css('opacity','1')
        frozen=page.evaluate("document.querySelector('.forest.chosen').getAnimations()[0].currentTime")
        page.click('[data-act=refresh]')
        pw.expect(page.locator('.forest.chosen')).to_have_css('opacity','1')
        assert page.evaluate("document.querySelector('.forest.chosen').getAnimations()[0].currentTime")==frozen
        page.click('#motion-preview .motion-toggle')
        assert_moving()
        assert page.evaluate("document.querySelector('.forest.chosen').getAnimations()[0].currentTime")>frozen
        page.emulate_media(reduced_motion='reduce')
        pw.expect(page.locator('#motion-preview .motion-toggle')).to_be_hidden()
        assert not page.evaluate('document.getAnimations().some(a=>["blink","consider","passage","outline","trace"].includes(a.animationName))')
        page.click('#motion-preview a[href="#system/sky"]')
        pw.expect(page.locator('.constellation')).to_have_attribute('data-spirit','Stag')
        picker.select_option('Owl')
        pw.expect(page.locator('.constellation')).to_have_attribute('data-spirit','Owl')
        pw.expect(page.locator('.constellation')).to_have_css('opacity','1')
        assert not page.locator('.story-motion').evaluate('e=>e.getAnimations({subtree:true}).length')
        page.emulate_media(reduced_motion='no-preference')
        with page.expect_request(url+'books'):
            page.click('#main-nav a[href="#books"]')
        pw.expect(page.locator('#motion-preview')).to_be_hidden()
        pw.expect(page.locator('.ink-work')).to_be_hidden()
        page.goto(url+'#sample/review')
        pw.expect(page.locator('.raven.attentive')).to_be_visible()
        pw.expect(page.locator('#task')).to_have_count(0)
        page.goto(url+'#jobs')
        page.wait_for_selector('#shelf')
        job.update(status='rendering',progress={'completed_utterances':0,'total_utterances':2})
        store.save(job)
        path=store.path(job)/jobs.RENDER_PROGRESS_FILE
        writejson(path,{'job_updated':job['updated'],'plan_sha256':job['plan']['plan_sha256'],
                        'progress':{'completed_utterances':1,'total_utterances':2}})
        page.evaluate('document.dispatchEvent(new Event("visibilitychange"))')
        pw.expect(page.locator('#task')).to_contain_text('1 of 2 passages',timeout=9000)
        pw.expect(page.locator('#task progress')).to_have_attribute('value','1')
        pw.expect(page.locator('.ink-work')).to_be_visible()
        page.set_viewport_size({'width':320,'height':750})
        assert_full_banner()
        button=page.locator('.banner .btn').bounding_box()
        art=page.locator('.horizon').bounding_box()
        assert button['y']+button['height']<art['y']+art['height']*.4
        # Reproduce an old rendering row in the library. It must not take over
        # the preview or suggest the engine is still making progress.
        path.unlink()
        store.save(job)
        with store.db:
            store.db.execute('UPDATE jobs SET updated=updated-600 WHERE id=?',(jid,))
        page.evaluate('document.dispatchEvent(new Event("visibilitychange"))')
        pw.expect(page.locator('#task')).to_contain_text('No recent checkpoint',timeout=9000)
        pw.expect(page.locator('.ink-work')).to_be_hidden()
        page.goto(url+'#system')
        page.click('.motion-controls .btn')
        pw.expect(page.locator('#motion-preview')).to_be_in_viewport()
        pw.expect(page.locator('.ink-work')).to_be_in_viewport()
        pw.expect(page.locator('#task')).to_contain_text('No recent checkpoint')
        assert_moving()
        assert page.evaluate('document.documentElement.scrollWidth<=innerWidth')
        page.click('#motion-preview a[href="#system"]')
        pw.expect(page.locator('.ink-work')).to_be_hidden()
        job.update(status='paused')
        store.save(job)
        page.evaluate('document.dispatchEvent(new Event("visibilitychange"))')
        pw.expect(page.locator('#task')).to_have_count(0,timeout=9000)
        pw.expect(page.locator('.star-map')).to_be_visible()
        pw.expect(page.locator('.ink-work')).to_be_hidden()
        assert not errors
        browser.close()


def test_preview_cycles_through_each_spirit_and_keeps_its_pair(tmp_path):
    pw = pytest.importorskip('playwright.sync_api')
    store = Store(tmp_path/'studio')
    with closing(store.db), studio(store) as url, pw.sync_playwright() as app:
        browser=app.chromium.launch()
        page=browser.new_page()
        page.add_init_script("localStorage.setItem('studio-motion','off')")
        page.goto(url+'#system/sky')
        picker=page.get_by_role('combobox',name='Jump to a spirit')
        pw.expect(picker).to_be_visible()
        names=picker.locator('optgroup[label="Spirits"] option:enabled').all_text_contents()
        assert len(set(names))==len(names)==12
        advance=page.get_by_role('button',name='Next shape')

        shape=page.locator('.constellation')
        form=page.locator('.form.chosen')

        def switch_scene(target):
            link=page.locator(f'#motion-preview a[href="#system/{target}"]')
            link.click()
            pw.expect(link).to_have_attribute('aria-current','page')

        # Shuffling changes order, but every figure must appear before a repeat.
        field=page.locator('.fixed-stars').inner_html()
        rounds=[]
        for _ in range(2):
            order=[]
            for _ in names:
                pw.expect(shape).to_have_css('opacity','1')
                order.append(shape.get_attribute('data-spirit'))
                advance.click()
            assert sorted(order)==sorted(names)
            rounds.append(order)
        assert rounds[1][0] not in rounds[0][-3:]
        assert page.locator('.fixed-stars').inner_html()==field

        first=shape.get_attribute('data-spirit')
        switch_scene('preview')
        pw.expect(form).to_have_attribute('data-spirit',first)
        seen=[]
        for i in range(12):
            pw.expect(form).to_have_css('opacity','1')
            seen.append(form.get_attribute('data-spirit'))
            advance.click()
            if i%3==2:
                pw.expect(page.locator('.wave.chosen')).to_have_css('opacity','1')
                advance.click()
        assert sorted(seen)==sorted(names)
        picker.select_option('Swan')
        switch_scene('sky')
        pw.expect(shape).to_have_attribute('data-spirit','Swan')
        picker.select_option('Owl')
        switch_scene('preview')
        pw.expect(form).to_have_attribute('data-spirit','Owl')
        # Sample the body in flight. The beak must lead the body either way.
        assert form.evaluate("""owl=>{
          const clock=owl.getAnimations()[0], {duration,delay}=clock.effect.getTiming();
          const poses=Array.from({length:9},(_,i)=>{
            clock.currentTime=duration*(i+1)/10+delay;
            const body=owl.getBoundingClientRect();
            return {x:body.x+body.width/2,y:body.y+body.height/2,
              head:owl.querySelector('.owl-head').getBoundingClientRect().x+
                   owl.querySelector('.owl-head').getBoundingClientRect().width/2};
          });
          const dy=poses.map(p=>p.y), dx=poses[8].x-poses[0].x;
          return Math.abs(dx)>100 && Math.max(...dy)-Math.min(...dy)>12 &&
            poses.every(p=>(p.head-p.x)*dx>0);
        }""")
        # Compare the drawings through an entire pass. The wolf lifts its
        # muzzle once, the whale pitches gently and the hare still bounds.
        def motion(name, part=None):
            picker.select_option(name)
            return form.evaluate("""(body,part)=>{
              const clocks=body.getAnimations({subtree:true});
              const {duration,delay}=clocks[0].effect.getTiming();
              const drawing=part?body.querySelector(part):body;
              const pitch=Array.from({length:21},(_,i)=>{
                for(const clock of clocks) clock.currentTime=duration*i/20+delay;
                const {a,b}=drawing.getScreenCTM();
                return Math.atan(b/a)*180/Math.PI;
              });
              return {duration,pitch:Math.max(...pitch)-Math.min(...pitch)};
            }""",part)

        wolf=motion('Wolf','.muzzle')
        whale=motion('Whale')
        hare=motion('Hare')
        assert 1<wolf['pitch']<8
        assert 1<whale['pitch']<17<hare['pitch']
        assert whale['duration']>hare['duration']
        picker.select_option('Raven')
        switch_scene('sky')
        pw.expect(shape).to_have_attribute('data-spirit','Raven')
        browser.close()


def test_shore_changes_independently_and_respects_pause(tmp_path):
    pw=pytest.importorskip('playwright.sync_api')
    store=Store(tmp_path/'studio')
    with closing(store.db), studio(store) as url, pw.sync_playwright() as app:
        browser=app.chromium.launch()
        page=browser.new_page()
        page.goto(url+'#system/sky')
        next_setting=page.get_by_role('button',name='Next setting')
        pw.expect(next_setting).to_be_visible()
        current=page.locator('.shore:not(.pending)').last
        pw.expect(current).to_have_attribute('data-setting','village')
        # End the long dwell, then inspect the middle of the automatic dissolve.
        current.evaluate('s=>s.getAnimations()[0].finish()')
        pw.expect(current).to_have_attribute('data-setting','fantasy')
        pw.expect(page.locator('.shore')).to_have_count(2)
        page.click('#motion-preview .motion-toggle')
        assert current.evaluate("""s=>{
          const fade=s.getAnimations().find(a=>a.animationName==='settle');
          const duration=fade.effect.getTiming().duration;
          fade.currentTime=duration/2;
          return duration>=8000 && Math.abs(Number(getComputedStyle(s).opacity)-.5)<.01;
        }""")
        assert page.locator('.valley').evaluate("""v=>{
          const animations=v.getAnimations({subtree:true});
          return ['rustle','shimmer','cascade','billow'].every(name=>animations.some(a=>a.animationName===name)) &&
                 animations.every(a=>a.playState==='paused');
        }""")
        star=page.locator('.constellation').get_attribute('data-spirit')
        for name in ('mystery','observatory','village'):
            next_setting.click()
            pw.expect(current).to_have_attribute('data-setting',name)
            pw.expect(page.locator('.shore')).to_have_count(1)
            pw.expect(current.locator('.chimney').first).to_be_visible()
            if name=='mystery':
                # A separate, low plume rises from the ferry.
                assert current.locator('.chimney').evaluate_all(
                    'flues=>flues.some(g=>g.transform.baseVal[0].matrix.e<1000)')
            pw.expect(page.locator('.constellation')).to_have_attribute('data-spirit',star)
        page.emulate_media(reduced_motion='reduce')
        next_setting.click()
        pw.expect(current).to_have_attribute('data-setting','fantasy')
        assert not page.locator('.valley').evaluate('v=>v.getAnimations({subtree:true}).length')
        browser.close()


def test_lake_visitors_are_solitary_and_leave_the_water_quiet(tmp_path):
    pw=pytest.importorskip('playwright.sync_api')
    store=Store(tmp_path/'studio')
    with closing(store.db), studio(store) as url, pw.sync_playwright() as app:
        browser=app.chromium.launch()
        page=browser.new_page()
        page.add_init_script("localStorage.setItem('studio-motion','off')")
        page.goto(url+'#system/sky')
        stage=page.locator('.wildlife')
        visitor=stage.locator('.visitor')
        pw.expect(stage).to_be_attached()
        # Advance the quiet intervals deterministically without waiting minutes.
        page.evaluate("Math.random=()=>.9")
        for kind in ('breach','owl','breach'):
            stage.evaluate("s=>s.getAnimations()[0].finish()")
            pw.expect(visitor).to_have_count(1)
            pw.expect(visitor.locator('.'+kind)).to_be_attached()
            if kind=='owl':
                # The little owl hunts below the stars, clear of the gold spirits.
                assert visitor.evaluate("""v=>{
                  const sky=document.querySelector('.distant-stars').getBoundingClientRect();
                  const duration=v.getAnimations()[0].effect.getTiming().duration;
                  return [.1,.34,.55,.77,.9].every(t=>{
                    for(const a of v.getAnimations({subtree:true})) a.currentTime=t*duration;
                    const owl=v.querySelector('.owl').getBoundingClientRect();
                    return owl.top>sky.bottom && owl.bottom<v.parentNode.getBoundingClientRect().bottom;
                  });
                }""")
            if kind=='breach':
                assert visitor.evaluate("""v=>{
                  const at=ms=>{
                    for(const a of v.getAnimations({subtree:true})) a.currentTime=ms;
                    return v.querySelector('.turning-fish').getBoundingClientRect();
                  };
                  const ring=v.querySelector('.landing .ring');
                  const peak=at(500), surface=ring.getBoundingClientRect().y;
                  if(peak.bottom>=surface || +getComputedStyle(ring).opacity!==0) return false;
                  return at(1150).top>surface && +getComputedStyle(ring).opacity>0;
                }""")
            visitor.evaluate("v=>v.getAnimations()[0].finish()")
            pw.expect(visitor).to_have_count(0)
        picker=page.get_by_role('combobox',name='Jump to a spirit or detail')
        shape=page.locator('.constellation').get_attribute('data-spirit')
        # The two wisps move at different speeds even with the scene
        # frozen between samples. A name collision used to pin them at x=0.
        assert page.locator('.cirrus').evaluate_all("""layers=>{
          const travel=layers.map(layer=>{
            const clock=layer.getAnimations()[0];
            clock.currentTime=0;
            const start=layer.getBoundingClientRect().left;
            clock.currentTime=5000;
            return layer.getBoundingClientRect().left-start;
          });
          return travel[0]>0 && travel[1]>travel[0];
        }""")
        picker.select_option('bat')
        assert visitor.evaluate("""v=>{
          const sky=document.querySelector('.distant-stars').getBoundingClientRect();
          const boxes=[.1,.32,.63,.9].map(t=>{
            for (const a of v.getAnimations({subtree:true}))
              a.currentTime=t*v.getAnimations()[0].effect.getTiming().duration;
            return v.querySelector('.bat').getBoundingClientRect();
          });
          const y=boxes.map(b=>b.top);
          return boxes.every(b=>b.top>sky.bottom && b.width<13) && Math.max(...y)-Math.min(...y)<12;
        }""")
        picker.select_option('serpent')
        pw.expect(visitor).to_have_count(1)
        assert visitor.evaluate("""v=>{
          const neck=v.querySelector('.neck'), water=v.querySelector('.wash').getBoundingClientRect().top;
          if(neck.getBoundingClientRect().top>=water) return false;
          for(const a of v.getAnimations({subtree:true})) a.currentTime=9300;
          return neck.getBoundingClientRect().top>water;
        }""")
        visitor.evaluate('v=>v.getAnimations()[0].finish()')
        pw.expect(visitor).to_have_count(0)
        picker.select_option('meteor')
        meteor=page.locator('.night-sky .meteor')
        meteor.evaluate('m=>m.getAnimations({subtree:true})[0].finish()')
        pw.expect(meteor).to_have_count(0)
        picker.select_option('fireflies')
        assert page.locator('.firefly').evaluate_all(
            "flies=>flies.length===2 && flies.every(f=>+getComputedStyle(f).opacity>.5)")
        pw.expect(page.locator('.constellation')).to_have_attribute('data-spirit',shape)
        page.click('#motion-preview a[href="#system/preview"]')
        pw.expect(page.locator('.ink-work')).to_be_visible()
        stage.evaluate('s=>s.getAnimations()[0].finish()')
        pw.expect(visitor.locator('.keeper')).to_be_visible()
        for width in (1440,320):
            page.set_viewport_size(dict(width=width,height=800))
            assert visitor.evaluate("""v=>{
              const art=document.querySelector('.horizon').getBoundingClientRect();
              const clocks=v.getAnimations({subtree:true});
              const at=t=>{
                for (const a of clocks) a.currentTime=t*clocks[0].effect.getTiming().duration;
                const p=v.querySelector('.keeper').getBoundingClientRect();
                return [(p.left+p.width/2-art.left)*2172/art.width,(p.bottom-art.top)*724/art.height];
              };
              const out=at(.1), stop=at(.46), back=at(.9);
              return clocks.every(a=>a.playState==='paused') &&
                [out,stop,back].every(([,y])=>Math.abs(y-405)<1) &&
                Math.abs(stop[0]-1336)<2 && Math.min(out[0],back[0])>1420;
            }""")
        visitor.evaluate('v=>v.getAnimations()[0].finish()')
        pw.expect(visitor).to_have_count(0)
        stage.evaluate('s=>s.getAnimations()[0].finish()')
        pw.expect(visitor.locator('.owl')).to_be_attached()
        page.emulate_media(reduced_motion='reduce')
        pw.expect(stage).to_be_hidden()
        pw.expect(picker.locator('option[value="serpent"]')).to_be_disabled()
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
        pw.expect(page.locator('#character [data-act=portrait]')).to_be_visible()
        pw.expect(page.locator('#character')).not_to_contain_text('Voice saved')
        assert page.evaluate('document.documentElement.scrollWidth <= innerWidth')
        assert not errors
        browser.close()
