"""Local cast editing and playback of exact saved requests."""
from pathlib import Path
import re

from . import cast_review, local_review, speech_review
from .core import Error, check_revision
from .jobs import clip_key, valid_take


def server(store, jid):
    cast_review.book(store.get(jid))

    class CastRequest(local_review.Request):
        def failure(self,exc):
            self.json(409,{'error':exc.message,'code':exc.code,'action':exc.action})

        def missing_file(self, exc):
            self.failure(Error('local_io',f'A local cast review file is missing: {exc.filename}.',
                               'Check the saved job and voice files, then reload the cast editor.'))

        def do_GET(self):
            try:
                route = self.route()
                assets = {'':('html','text/html'),'cast.js':('js','text/javascript'),'cast.css':('css','text/css')}
                if route in assets:
                    extension,media = assets[route]
                    path = Path(__file__).with_name('cast_review.'+extension)
                    self.reply(200,path.read_bytes(),media+'; charset=utf-8')
                elif route=='data':
                    self.json(200,cast_review.snapshot(self.store,self.store.get(jid)))
                elif route=='characters':
                    self.json(200,cast_review.character_snapshot(self.store,self.store.get(jid)))
                elif route=='series':
                    from .cast_series import choices

                    self.json(200,{'books':choices(self.store,jid)})
                elif sample:=re.fullmatch(r'voice/(\d{1,10})/([a-zA-Z0-9:_-]{1,120})\.wav',route):
                    job = self.store.get(jid)
                    check_revision(job,int(sample[1]))
                    self.reply(200,cast_review.voice_audio(job,sample[2]),'audio/wav')
                elif audio:=re.fullmatch(r'audio/(\d{1,10})/(u\d{5,9})\.wav',route):
                    job = self.store.get(jid)
                    check_revision(job,int(audio[1]))
                    unit = next((u for u in job['plan']['utterances'] if u['id']==audio[2]),None)
                    clip = clip_key(unit,job) if unit else None
                    receipt = valid_take(self.store,job,unit,clip) if clip else None
                    if not receipt:
                        raise Error('review_audio','No saved recording matches this passage.')
                    self.reply(200,speech_review.read_audio(self.store,clip,receipt['sha256']),'audio/wav')
                else:
                    self.json(404,{'error':'This cast review page does not exist.'})
            except Error as exc:
                self.failure(exc)
            except FileNotFoundError as exc:
                self.missing_file(exc)

        def do_POST(self):
            try:
                route = self.route()
                if route not in ('preview','apply','comment','accept'):
                    self.json(404,{'error':'This cast review action does not exist.'})
                    return
                value = self.read_json()
                revision,operation = value.get('revision'),value.get('operation')
                if route=='preview':
                    self.json(200,cast_review.preview(self.store,jid,revision,operation))
                elif route=='comment':
                    self.json(200,cast_review.comment(self.store,jid,revision,value.get('role'),
                                                      value.get('area'),value.get('comment')))
                elif route=='accept':
                    if type(revision) is not int:
                        raise Error('cast_feedback','Reload the character before reviewing the current cast.')
                    job = self.store.get(jid)
                    check_revision(job,revision)
                    self.json(200,cast_review.accept_casting(self.store,job,value.get('role'),
                                                            value.get('reference_sha256'),value.get('accepted')))
                else:
                    self.json(200,cast_review.apply(self.store,jid,revision,operation,
                                                    value.get('preview_sha256')))
            except (ValueError,UnicodeError):
                self.json(400,{'error':'Supply a valid JSON cast edit.'})
            except Error as exc:
                self.failure(exc)
            except FileNotFoundError as exc:
                self.missing_file(exc)

    return local_review.server(store,CastRequest)


def serve(store,jid):
    local_review.serve(*server(store,jid))
