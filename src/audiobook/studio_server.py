"""Private, loopback-only UI over the same plans, casts and jobs as the CLI."""
from contextlib import ExitStack
import hashlib
import io
import json
import os
from pathlib import Path
import re
import subprocess
import sys
import tempfile
import threading
import time
from urllib.parse import unquote
import webbrowser

from . import __version__, cast, cast_review, cast_setup, checks_setup, jobs, local_review, scratch, volumes
from .core import Error, check_revision, loadjson, regular_file_stamp, reserved_name
from .intake import inspect_source
from .planner import plan
from . import studio_enrichment as enrich, studio_publication as pub

ASSETS = Path(__file__).with_name('studio')
MEDIA = {'html': 'text/html', 'js': 'text/javascript', 'css': 'text/css', 'svg': 'image/svg+xml',
         'woff2': 'font/woff2', 'png': 'image/png', 'mp3': 'audio/mpeg'}
SOURCES = {'.txt', '.md', '.epub', '.pdf', '.docx', '.odt', '.rtf', '.fb2', '.html', '.htm', '.jats', '.nxml', '.xml'}
MAX_UPLOAD = 256 * 1024 * 1024


def catalog(store):
    library = cast.library(store)
    voices = [{'id': v['voice'], 'name': v['name'], 'description': v['description'],
               'audio': 'sample/' + v['id'] if v['sample_available'] else None}
              for v in library['characters'] if v['available']]
    for path in sorted((store.root/'voices').glob('*/voice.json')):
        name = path.parent.name
        if re.fullmatch(r'[A-Za-z0-9_-]{1,64}', name):
            voices.append({'id': name, 'name': name, 'description': 'Saved narrator', 'audio': 'local/' + name})
    settings = store.root/'settings.json'
    has_books = store.db.execute('SELECT 1 FROM jobs LIMIT 1').fetchone() is not None
    return {'hasBooks': has_books, 'voices': voices, 'default': library['default_voice'], 'version': __version__,
            'engine': loadjson(settings).get('profile') if settings.is_file() else None,
            'analysis': bool(cast_setup.active(store)), 'checks': bool(checks_setup.configured(store)),
            'enrichment':enrich.settings(store.root), 'providers':enrich.sources.PROVIDERS,
            'formats': sorted(SOURCES), 'maxUpload': MAX_UPLOAD}


def shelf(store):
    # Leave manuscripts and recorded speech out of the bookshelf response.
    rows = store.db.execute("""SELECT id, status, updated,
        COALESCE(json_extract(payload,'$.metadata_overrides.title'),json_extract(payload,'$.document.title')),
        json_extract(payload,'$.revision'), json_extract(payload,'$.voice.name'),
        json_extract(payload,'$.document.format'), json_array_length(payload,'$.plan.chapters'),
        json_type(payload,'$.plan.full_cast'),
        json_type(payload,'$.document.metadata.cover')='object' AND json_type(payload,'$.metadata_overrides.cover') IS NOT 'null',
        json_extract(payload,'$.progress.completed_utterances'),
        json_extract(payload,'$.progress.total_utterances'), json_extract(payload,'$.plan.plan_sha256'),
        json_extract(payload,'$.document.source_sha256'), json_extract(payload,'$.metadata_overrides'),
        json_extract(payload,'$.document.metadata.authors'),json_extract(payload,'$.document.metadata.series'),
        json_extract(payload,'$.document.metadata.series_part') FROM jobs ORDER BY updated DESC""")
    books = []
    for jid,status,updated,title,revision,voice,fmt,count,kind,cover,done,total,sha,source,overrides,authors,series,part in rows:
        if status == 'rendering':
            progress = jobs.render_progress(store.root/'jobs'/jid,
                {'status': status, 'updated': updated, 'plan': {'plan_sha256': sha}})
            done = progress.get('completed_utterances', done)
            total = progress.get('total_utterances', total)
        meta = {'authors':json.loads(authors or '[]'),'series':series,'series_part':part, 'cover':cover}
        data = pub.state(store.root/'jobs'/jid,source)
        info = pub.display(data, {'document':{'title':title,'metadata':meta},
                                  'metadata_overrides':json.loads(overrides or '{}')})
        info.pop('synopsis',None)
        books.append(dict(id=jid, status=status, updated=updated, **info, revision=revision,
                          narrator=voice, format=fmt, chapters=count, full=kind=='object',
                          completed=done, total=total, cover=bool(info['art'])))
    return books


def reading(store, job):
    """Keep casting interpretation, literal source and planned speech distinct."""
    script, document = job['plan'], job['document']
    base = f"book/{job['id']}/{job['revision']}/"
    narrator = job.get('voice') or {}
    full = script.get('full_cast') is not None
    from .cast_reference import casting_readiness
    readiness = casting_readiness(script,job) if full else None
    pending = set(readiness['pending_roles']) if full else set()
    if full:
        roles = cast_review.cast_roles(store, job)['roles']
    else:
        roles = [{'id': 'narrator', 'label': 'Narrator', 'saved_voice': narrator}]
    characters = []
    for role in roles:
        proposal = role.get('actor_proposal') or {}
        creative = proposal.get('creative_casting') or {}
        saved = role.get('saved_voice') or {}
        characters.append({
            'id': role['id'], 'name': role['label'], 'voice': saved.get('name'),
            'pending': role['id'] in pending,
            'reference': base + 'voice/' + role['id'] if saved else None,
            'accepted': role.get('casting_accepted', False), 'choice': role.get('configured_voice'),
            'portrait': (creative.get('persona') or {}).get('portrait'),
            'brief': role.get('brief'), 'suggestion': role.get('suggested_brief'),
            'direction': (role.get('reference_request') or {}).get('instruction') or proposal.get('reference_direction'),
        })
    characters.sort(key=lambda r: r['id'] != 'narrator')
    positions,verified,_ = jobs.checked_takes(store,job)
    lines = []
    chapter_by_source = {}
    for unit in script['utterances']:
        if (unit.get('chapter_id') or '').startswith('text:section:'):
            chapter_by_source.update(dict.fromkeys(unit['sources'],unit['chapter']))
        performance = unit.get('performance') or unit.get('performance_candidate') or {}
        lines.append({'id': unit['id'], 'text': unit['text'], 'chapter': unit['chapter'],
                      'role': unit.get('cast', {}).get('speaker', 'narrator'), 'blocks': unit['sources'],
                      'delivery': performance.get('recipe'), 'direction': performance.get('instruction'),
                      'audio': base + 'take/' + unit['id'] if positions.get(unit['id']) in verified else None})
    # Expose only the same current, per-occurrence leads as the detailed editor.
    suggestions = {}
    if full and script['full_cast'].get('analysis', {}).get('speaker_challenges'):
        leads = [lead for row in cast_review.targets(job) if (lead := row.get('speaker_challenge'))]
        if leads:
            suggestions = {'reader_pairs': len({(x['incumbent'], x['alternative']) for x in leads}),
                           'reader_lines': len(leads)}
    details = pub.detail(pub.record(store,job),job)
    return {'id': job['id'], 'title': details['title'], 'details':details, 'art':details['art'], 'revision': job['revision'], 'status': job['status'],
            'cover':bool(details['art']),
            'format': document['format'], 'narrator': narrator.get('name'), 'full': full, 'roles': characters, **suggestions,
            'casting':readiness, 'cast_fallback':script.get('full_cast',{}).get('analysis_fallback'),
            'blocks': [{'id':b['id'],'chapter':chapter_by_source.get(b['id'],b['chapter']),
                        'source':b['source'],'role':b['role']} for b in document['blocks']],
            'lines': lines, 'minutes': script['estimated_minutes'], 'chapters': script['chapters'],
            'issues': script['issues'], 'holds': len(job.get('audio_review', [])), 'error': job.get('error'),
            'output': str(jobs.final_path(job)/'book.m4b'), 'download': base+'edition'}


def import_book(store, source, options, save):
    mode = options.get('mode')
    if options.get('performance') not in ('auto','off') or mode not in ('solo','roles','enhanced'):
        raise ValueError
    policy = {**cast.preference(store).get('reading', {}), 'performance': options['performance']}
    title = options.get('title')
    if title is not None and (not isinstance(title,str) or not title.strip() or len(title)>200):
        raise ValueError
    if mode != 'solo':
        policy['full_cast'] = {}
    if not save:
        doc = inspect_source(source, store.root/'extractions', offline=True)
        script = plan(doc, policy)
        from .cast_displays import review_examples
        local,_,_=pub.local_details({'format':doc.format,'title':doc.title,'metadata':doc.metadata,
                                    'blocks':[vars(b) for b in doc.blocks[:60]]})
        authors=local.get('authors',[])
        byline=' · '.join(x for x in (', '.join(authors[:2])+(' et al.' if len(authors)>2 else ''),
                         local.get('journal') or local.get('publisher'),local.get('date')) if x)
        return {'title': title or local.get('title') or script.get('document_title') or doc.title,
                'display_review':bool(review_examples(script,map(vars,doc.blocks))),
                'byline':byline,'casting':script.get('casting_preview'),'sha': doc.source_sha256,
                'minutes': script['estimated_minutes'], 'chapters': len(script['chapters']),
                'issues': len(script['issues']), 'sample': [u['text'] for u in script['utterances'][:4]],
                'roles': [r['label'] for r in script.get('full_cast', {}).get('roles', [])]}
    if not re.fullmatch('[0-9a-f]{64}', options.get('sha','')):
        raise Error('preview_required','Review the reading plan before adding this book.')
    if mode == 'enhanced' and not cast_setup.active(store):
        raise Error('cast_setup','Set up Full Cast analysis in System first.')
    voice = options.get('voice')
    if not isinstance(voice, str) or not re.fullmatch(r'(?:cast:)?[a-zA-Z0-9_-]{1,64}', voice):
        raise Error('voice_required','Choose a narrator for this book.')
    result = jobs.create(store, source, voice, policy, preview_sha=options['sha'], source_options={'offline': True},
                         metadata={'title':title} if title else None,
                         cast_analysis='enhanced' if mode == 'enhanced' else None)
    return {'id': result['job']}


def recording_status(directory, jid, attempt):
    stamp=attempt['updated']
    progress=attempt['initial']
    checkpoint=None
    if attempt['status']=='rendering':
        try:
            modified=regular_file_stamp(directory/jobs.RENDER_PROGRESS_FILE)[3]/1e9
            checkpoint=jobs.render_progress(directory,attempt)
            if checkpoint:
                progress=checkpoint
                stamp=max(stamp,modified)
        except OSError:
            pass
    done,total=progress.get('completed_utterances'),progress.get('total_utterances')
    if type(done) is not int or type(total) is not int or not 0<=done<=total or not total:
        done=total=None
    age=max(0,int(time.time()-stamp))
    return {'id':jid,'title':attempt['title'],'status':attempt['status'],
            'done':done,'total':total,'age':age,'stale':age>=120,'checkpoint':bool(checkpoint)}


class StudioRequest(local_review.Request):
    def handle(self):
        with scratch.command_scope(self.server.state_root, 'studio'):
            super().handle()

    def do_GET(self):
        self.dispatch(False)

    def do_POST(self):
        self.dispatch(True)

    def dispatch(self, post):
        try:
            route = self.route()
            if post:
                result = self.submit(route)
            else:
                result = self.read(route)
            if result is not None:
                self.json(200, result)
        except Error as exc:
            self.json(409, {'error': exc.message, 'action': exc.action})
        except (ValueError, KeyError, TypeError, StopIteration, AttributeError):
            self.json(400, {'error': 'Check the book and the selected options, then try again.'})
        except (BrokenPipeError, ConnectionResetError):
            pass
        except OSError as exc:
            self.json(409, {'error': exc.strerror or 'The local file is unavailable.'})

    def read(self, route):
        if not route or re.fullmatch(r'[a-z0-9.-]+\.(?:js|css|svg|png|woff2|mp3)', route):
            path = ASSETS/(route or 'index.html')
            if not path.is_file() and path.name in ('hamr-storyforge.png','hamr-listener.png',
                                                     'lantern-expressive.mp3','lantern-plain.mp3'):
                path = ASSETS.parents[2]/'docs'/('art' if path.suffix == '.png' else 'demo')/path.name
            if path.is_file():
                if path.suffix=='.mp3':
                    return self.clip(path.read_bytes(), 'audio/mpeg')
                return self.reply(200, path.read_bytes(), MEDIA[path.suffix[1:]])
        if route == 'catalog':
            return {**catalog(self.store), 'activity':self.server.enrichment.status()}
        if route == 'activity':
            return self.server.activity(self.store)
        if route == 'enrichment':
            return self.server.enrichment.status()
        if match := re.fullmatch(r'book/([a-f0-9]{16})/art/(art-[a-f0-9]{64})',route):
            from .media import artwork
            return self.reply(200,artwork(self.store.root/'jobs'/match[1],match[2]),'image/jpeg')
        if route == 'books' or route.startswith('book/'):
            # This connection serves one GET. Let the OS read ahead through large
            # saved plans on archive drives without changing the library on disk.
            self.store.db.execute('PRAGMA mmap_size=536870912')
        if route == 'books':
            return shelf(self.store)
        if route == 'series':
            return volumes.inspect(self.store)['series']
        if match := re.fullmatch(r'series/([a-f0-9]+)', route):
            series = volumes.read(self.store, match[1])
            return [{'title': v['title'], 'number': v['number'], 'format': v['format']} for v in series['volumes']]
        if match := re.fullmatch(r'sample/([a-z0-9-]+)', route):
            sample = Path(cast.sample(match[1])['sample'])
            return self.clip(sample.read_bytes(), 'audio/mpeg' if sample.suffix=='.mp3' else 'audio/wav')
        if match := re.fullmatch(r'local/([A-Za-z0-9_-]{1,64})', route):
            return self.reference(cast.resolve_voice(self.store, match[1]))
        if match := re.fullmatch(r'book/([a-f0-9]{16})', route):
            return reading(self.store, self.store.get(match[1]))
        if match := re.fullmatch(r'book/([a-f0-9]{16})/(\d{1,10})/(edition|stream|cover|original|voice/[\w:-]+|take/u\d+)', route):
            job = self.store.get(match[1])
            check_revision(job, int(match[2]))
            kind, _, item = match[3].partition('/')
            if kind in ('edition', 'stream'):
                return self.edition(job, download=kind=='edition')
            if kind in ('cover','original'):
                from zipfile import BadZipFile
                from .media import source_cover
                selected = 'source' if kind=='original' else pub.display(pub.record(self.store,job),job)['art']
                if selected and selected!='source':
                    return self.reply(200,pub.media.artwork(self.store.path(job),selected),'image/jpeg')
                if selected:
                    try:
                        data, _ = source_cover(job, max_bytes=12*1024*1024)
                    except (Error, OSError, ValueError, KeyError, BadZipFile):
                        pass
                    else:
                        return self.reply(200, data, 'image/png' if data.startswith(b'\x89PNG') else 'image/jpeg')
                return self.reply(204, b'', 'image/png')
            if kind == 'voice':
                if item == 'narrator':
                    return self.reference(job['voice'])
                return self.clip(cast_review.voice_audio(job, item))
            from .speech_review import read_audio
            unit = next((u for u in job['plan']['utterances'] if u['id']==item), None)
            if unit:
                clip = jobs.clip_key(unit, job)
                if receipt := jobs.valid_take(self.store, job, unit, clip):
                    return self.clip(read_audio(self.store, clip, receipt['sha256']))
            raise Error('review_audio','This passage has no matching recording yet.')
        if match := re.fullmatch(r'review/(speech|cast)/([a-f0-9]{16})', route):
            url = self.server.review(self.store, *match.groups())
            return self.reply(302, b'', Location=url)
        self.json(404, {'error': 'This page is unavailable.'})

    def reference(self, voice):
        if not voice:
            raise Error('voice_required','There is no saved narrator.')
        data, _ = cast.audio(Path(voice['reference']), voice['reference_sha256'], 2, 30)
        self.clip(data)

    def edition(self, job, *, download):
        folder = jobs.final_path(job)
        file = folder/'book.m4b'
        manifest = jobs.publication_manifest(folder, job)
        invalid = Error('publication','The finished edition is missing or has changed.')
        if job['status']!='ready' or not manifest or file.is_symlink():
            raise invalid
        expected = manifest['files']['book.m4b']
        with file.open('rb') as audio:
            stat = os.fstat(audio.fileno())
            length = stat.st_size
            # A seek may issue many requests. Recheck when the file or manifest changes.
            stamp = (stat.st_dev,stat.st_ino,length,stat.st_mtime_ns,stat.st_ctime_ns,expected)
            if self.server.verified.get(file) != stamp:
                if hashlib.file_digest(audio,'sha256').hexdigest() != expected:
                    raise invalid
                self.server.verified[file] = stamp
            self.stream_audio(audio, length, 'audio/mp4', attachment=folder.name+'.m4b' if download else None)

    def clip(self, data, media='audio/wav'):
        self.stream_audio(io.BytesIO(data), len(data), media)

    def stream_audio(self, audio, length, media, *, attachment=None):
        # Browsers seek within a voice sample just as they do a complete edition.
        segment = re.fullmatch(r'bytes=(\d*)-(\d*)', self.headers.get('Range',''))
        first, end = 0, length
        if segment:
            if segment[1]:
                first = int(segment[1])
                if segment[2]:
                    end = min(length, int(segment[2])+1)
            else:
                first = max(0, length-int(segment[2] or 0))
            if first >= end:
                return self.reply(416,b'', **{'Content-Range': f'bytes */{length}'})
        audio.seek(first)
        self.send_response(206 if segment else 200)
        if segment:
            self.send_header('Content-Range',f'bytes {first}-{end-1}/{length}')
        self.send_header('Accept-Ranges','bytes')
        self.send_header('Content-Type',media)
        self.send_header('X-Content-Type-Options','nosniff')
        self.send_header('Referrer-Policy','no-referrer')
        self.send_header('Content-Length',str(end-first))
        if attachment:
            self.send_header('Content-Disposition', f'attachment; filename="{attachment}"')
        self.send_header('Cache-Control','no-store')
        self.end_headers()
        while first < end:
            chunk = audio.read(min(1024*1024, end-first))
            if not chunk:
                break
            self.wfile.write(chunk)
            first += len(chunk)

    def upload(self, save):
        if self.headers.get('Origin') != 'http://'+self.server.address:
            raise Error('review_origin','Import from the Studio window.')
        size = int(self.headers.get('Content-Length','0'))
        if not 0 < size <= MAX_UPLOAD or self.headers.get_content_type() != 'application/octet-stream':
            raise Error('upload','Choose a nonempty book up to 256 MB.')
        options = json.loads(unquote(self.headers.get('X-Hamr-Book','')))
        if not isinstance(options, dict):
            raise ValueError
        name = options['name']
        if (not isinstance(name, str) or not re.fullmatch(r'[^/\\:\x00-\x1f]{1,200}', name)
                or Path(name).suffix.lower() not in SOURCES or reserved_name(name)):
            raise Error('format','Choose a supported document with a simple filename.')
        with tempfile.TemporaryDirectory(dir=scratch.directory()) as staging:
            source = Path(staging)/name
            with source.open('xb') as dest:
                while size:
                    chunk = self.rfile.read(min(size, 1024*1024))
                    if not chunk:
                        raise ValueError
                    dest.write(chunk)
                    size -= len(chunk)
            result = import_book(self.store, source, options, save)
            if save:
                job = self.store.get(result['id'])
                try:
                    data = pub.record(self.store,job)
                    data['private'] = bool(options.get('private') or name=='story.txt')
                    pub.save(self.store.path(job),data)
                    cfg = enrich.settings(self.store.root)
                    if cfg['summaries'] or (cfg['online'] and pub.public_query(data,job['document'],name)):
                        self.server.enrichment.schedule(self.store,job['id'])
                except (Error,ValueError,TypeError,OSError):
                    result['warning']='Book saved. Refresh its details from Overview.'
            return result

    def submit(self, route):
        if route in ('plan','queue'):
            return self.upload(route == 'queue')
        if match := re.fullmatch(r'book/([a-f0-9]{16})/art',route):
            size = int(self.headers.get('Content-Length','0'))
            if (self.headers.get('Origin')!='http://'+self.server.address or not 0<size<=pub.MAX_IMAGE
                    or self.headers.get_content_type()!='application/octet-stream'):
                raise Error('image','Choose a JPEG, PNG or WebP image up to 12 MB.')
            options = json.loads(unquote(self.headers.get('X-Hamr-Art','')))
            if not isinstance(options,dict) or options.get('action')!='art':
                raise ValueError
            return enrich.submit(self.server.enrichment,self.store,match[1],options,self.rfile.read(size))
        value = self.read_json()
        if route=='enrichment/settings':
            return enrich.configure(self.store,value)
        if route=='enrichment/refresh':
            return self.server.enrichment.schedule(self.store)
        if match := re.fullmatch(r'book/([a-f0-9]{16})/details',route):
            return enrich.submit(self.server.enrichment,self.store,match[1],value)
        if route == 'setup' and value.get('kind') in ('speech','cast'):
            return self.run_cli('setup', '--auto' if value['kind']=='speech' else '--cast-analysis')
        if match := re.fullmatch(r'book/([a-f0-9]{16})/(preview|apply|resume)', route):
            jid, action = match.groups()
            revision = value.get('revision')
            if type(revision) is not int:
                raise ValueError
            if action == 'resume':
                check_revision(self.store.get(jid), revision)
                return self.run_cli('resume', jid)
            operation = value['operation']
            if action == 'preview':
                result = cast_review.preview(self.store, jid, revision, operation)
                return {k: result[k] for k in ('preview_sha256', 'affected', 'same_requests', 'total_requests')}
            cast_review.apply(self.store, jid, revision, operation, value.get('preview_sha256'))
            return {'id': jid}
        self.json(404, {'error':'Unknown action.'})

    def run_cli(self, *args):
        # Retain normal CLI signal handling, checks, pipeline locks and recovery.
        with self.store.lock('studio-command'):
            result = subprocess.run([sys.executable, '-m', 'hamr', '--home', self.store.root, '--json', *args],
                                    stdin=subprocess.DEVNULL, stdout=subprocess.PIPE, env=scratch.environment())
            data = json.loads(result.stdout)
            if result.returncode not in (0, 3):
                error = data.get('error') or {}
                raise Error('command', error.get('message','The operation stopped.'), error.get('action',''))
            return {'status': data.get('status')}


class StudioServer(local_review.Server):
    """Close the existing detailed review servers with this Studio session."""

    def __init__(self, *args):
        self.enrichment = enrich.Worker()
        self.attempt = {}
        self.editors = {}
        self.verified = {}
        self.resources = ExitStack()
        self.lock = threading.Lock()
        super().__init__(*args)

    def activity(self, store):
        """Poll the light status columns and live checkpoint, never recheck audio."""
        db=store.db
        result={'enrichment':self.enrichment.status(), 'recording':None}
        # A single writer owns recording. Prefer its latest attempt over abandoned rows.
        active=db.execute("SELECT id,status FROM jobs WHERE status IN ('rendering','assembling')").fetchall()
        row=active[0] if active else None
        if len(active)>1:
            row=db.execute("""SELECT id,status FROM jobs WHERE status IN ('rendering','assembling')
                              ORDER BY updated DESC LIMIT 1""").fetchone()
        if not row:
            self.attempt={}
            return result
        jid,status=row
        event=db.execute('SELECT max(rowid) FROM events').fetchone()[0]
        attempt=self.attempt
        if attempt.get('key')!=(jid,status,event):
            db.execute('PRAGMA mmap_size=536870912')
            row=db.execute("""SELECT updated,json_extract(payload,'$.plan.plan_sha256'),
                COALESCE(json_extract(payload,'$.metadata_overrides.title'),json_extract(payload,'$.document.title')),
                json_extract(payload,'$.progress') FROM jobs WHERE id=? AND status=?""",(jid,status)).fetchone()
            if not row:
                return result
            stamp,plan,title,progress=row
            attempt={'key':(jid,status,event),'status':status,'updated':stamp,'plan':{'plan_sha256':plan},
                     'title':title,'initial':json.loads(progress or '{}')}
            self.attempt=attempt
        result['recording']=recording_status(store.root/'jobs'/jid,jid,attempt)
        return result

    def review(self, store, kind, jid):
        from . import cast_review_server, speech_review_server

        with self.lock:
            if (kind,jid) not in self.editors:
                module = cast_review_server if kind=='cast' else speech_review_server
                editor, link = module.server(store, jid)
                self.resources.enter_context(editor)
                threading.Thread(target=editor.serve_forever, daemon=True).start()
                self.resources.callback(editor.shutdown)
                self.editors[kind,jid] = link
            return self.editors[kind,jid]

    def server_close(self):
        super().server_close()
        self.enrichment.close()
        with self.lock:
            self.resources.close()


def server(store):
    return local_review.server(store, StudioRequest, server_class=StudioServer)


def serve(store, *, open_browser):
    httpd, url = server(store)
    if open_browser:
        webbrowser.open(url)
    with httpd:
        print(f'Open HAMR Studio in your browser.\n{url}\nPress Ctrl-C to close it.', flush=True)
        try:
            httpd.serve_forever()
        except KeyboardInterrupt:
            pass
