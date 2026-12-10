"""Serve one saved job's review over loopback until the operator closes it."""
from pathlib import Path
import re

from . import local_review, qa, speech_review
from .core import Error


def server(store, jid):
    store.get(jid)
    class ReviewRequest(local_review.Request):
        def do_GET(self):
            try:
                route = self.route()
                assets = {'': ('html', 'text/html'), 'review.js': ('js', 'text/javascript'),
                          'review.css': ('css', 'text/css')}
                if route in assets:
                    extension, media = assets[route]
                    asset = Path(__file__).with_name('speech_review.' + extension)
                    self.reply(200, asset.read_bytes(), media + '; charset=utf-8')
                    return
                job = self.store.get(jid)
                if route == 'data':
                    self.json(200, speech_review.snapshot(self.store, job))
                elif route == 'report.md':
                    data = speech_review.snapshot(self.store, job)
                    self.reply(200, speech_review.markdown(data).encode('utf-8'), 'text/markdown; charset=utf-8',
                               **{'Content-Disposition': f'attachment; filename="hamr-review-{jid}.md"'})
                elif match := re.fullmatch(r'audio/([a-f0-9]{64})/([a-f0-9]{64})\.wav', route):
                    clip, pcm = match.groups()
                    rows = ('audio_review', 'audio_acceptances', 'revoked_audio_acceptances', 'listening_findings')
                    if not any((row['clip_key'], row.get('pcm_sha256')) == (clip, pcm)
                               for field in rows for row in job.get(field, [])):
                        raise Error('review_audio', 'This recording is outside the current job review.')
                    audio = speech_review.read_audio(self.store, clip, pcm)
                    self.reply(200, audio, 'audio/wav')
                else:
                    self.json(404, {'error': 'This review page does not exist.'})
            except Error as exc:
                self.json(409, {'error': str(exc), 'action': exc.action})

        def do_POST(self):
            try:
                if self.route() != 'decision':
                    raise Error('review_origin', 'Submit decisions from this job’s review page.')
                data = self.read_json()
                if data.get('action')=='accept_group':
                    if (not isinstance(data.get('group'),str) or not isinstance(data.get('reason'),str)
                            or type(data.get('revision')) is not int):
                        raise ValueError
                    qa.accept_group(self.store,jid,data['group'],data['reason'],
                                    expect_revision=data['revision'],include_summary=False)
                    self.json(200,speech_review.snapshot(self.store,self.store.get(jid)))
                    return
                fields = ('action', 'utterance', 'reason', 'clip_key', 'pcm_sha256')
                if any(not isinstance(data.get(field), str) for field in fields) or type(data.get('revision')) is not int:
                    raise ValueError
                take = data['clip_key'], data['pcm_sha256']
                kwargs = dict(expect_revision=data['revision'], expected_take=take, include_summary=False)
                uid, reason = data['utterance'], data['reason']
                if data['action'] == 'accept':
                    qa.accept(self.store, jid, uid, reason, **kwargs)
                elif data['action'] in ('recording', 'planned_reading'):
                    qa.flag(self.store, jid, uid, reason, kind=data['action'], **kwargs)
                else:
                    raise ValueError
                self.json(200, speech_review.snapshot(self.store, self.store.get(jid)))
            except (ValueError, UnicodeError):
                self.json(400, {'error': 'A valid decision, exact recording and reason are required.'})
            except Error as exc:
                self.json(409, {'error': str(exc), 'action': exc.action})

    return local_review.server(store,ReviewRequest)


def serve(store, jid):
    local_review.serve(*server(store,jid))
