import contextlib
import http.server
import json
import os
import subprocess
import sys
import threading
import time
import pytest
from audiobook import backend
from audiobook.core import Error,digest


@contextlib.contextmanager
def server(handler):
    with http.server.ThreadingHTTPServer(('127.0.0.1',0),handler) as service:
        thread=threading.Thread(target=lambda:service.serve_forever(poll_interval=.02),daemon=True);thread.start()
        try:yield f'http://127.0.0.1:{service.server_address[1]}/asset'
        finally:service.shutdown();thread.join()


class Quiet(http.server.BaseHTTPRequestHandler):
    def log_message(self,*args):pass


@pytest.mark.parametrize('mode,code',[('body_stall','download_stalled'),('header_chatter','download_stalled'),('body_chatter','download_timeout')])
def test_watchdog_reaps_transfer_without_touching_other_workers(tmp_path,monkeypatch,mode,code):
    stop=threading.Event();content=b'z'*500
    class Handler(Quiet):
        def do_GET(self):
            try:
                self.send_response(200);self.send_header('Content-Length',str(len(content)))
                if mode=='header_chatter':
                    self.flush_headers()
                    while not stop.wait(.025):self.wfile.write(b'X-Chatter: alive\r\n');self.wfile.flush()
                    return
                self.end_headers();self.wfile.write(content[:1]);self.wfile.flush()
                while not stop.wait(.025):
                    if mode=='body_chatter':self.wfile.write(b'z');self.wfile.flush()
            except (BrokenPipeError,ConnectionResetError):pass
    # Leave time for a cold Python worker to import before testing its network
    # behavior. The stall cutoff still expires before the total wall budget.
    monkeypatch.setattr(backend,'DOWNLOAD_STALL_SECONDS',1.0)
    monkeypatch.setattr(backend,'DOWNLOAD_TOTAL_SECONDS',2.2)
    monkeypatch.setattr(backend,'DOWNLOAD_POLL_SECONDS',.01)
    sentinel=subprocess.Popen([sys.executable,'-c','import time;time.sleep(30)'])
    try:
        with server(Handler) as url:
            start=time.monotonic()
            with pytest.raises(Error) as failure:backend.acquire(url,tmp_path/'model',digest(content),len(content))
            assert failure.value.code==code and time.monotonic()-start<6
            assert sentinel.poll() is None and not (tmp_path/'model').exists()
            binding=json.loads((tmp_path/'model.part.json').read_text());assert binding['sha256']==digest(content)
            if mode!='header_chatter':assert 0<(tmp_path/'model.part').stat().st_size<len(content)
    finally:stop.set();sentinel.terminate();sentinel.wait()


@pytest.mark.parametrize('mode',['full_fallback','wrong_start','wrong_total','wrong_length'])
def test_exact_range_identity_and_full_response_fallback(tmp_path,mode):
    content=b'correct pinned asset'*100;dest=tmp_path/'model';partial=tmp_path/'model.part'
    class Handler(Quiet):
        def do_GET(self):
            assert self.headers['Range']=='bytes=7-'
            self.send_response(200 if mode=='full_fallback' else 206)
            if mode!='full_fallback':self.send_header('Content-Range',f'bytes {8 if mode=="wrong_start" else 7}-{len(content)-1}/{len(content)+1 if mode=="wrong_total" else len(content)}')
            body=content if mode=='full_fallback' else content[7:]
            self.send_header('Content-Length',str(len(body)+1 if mode=='wrong_length' else len(body)));self.end_headers()
            self.wfile.write(body)
    with server(Handler) as url:
        partial.write_bytes(content[:7]);(tmp_path/'model.part.json').write_text(json.dumps({'url':url,'sha256':digest(content),'bytes':len(content)}))
        if mode=='full_fallback':
            backend.acquire(url,dest,digest(content),len(content));assert dest.read_bytes()==content and not partial.exists()
        else:
            with pytest.raises(Error) as failure:backend.acquire(url,dest,digest(content),len(content))
            assert failure.value.code=='download_identity' and partial.read_bytes()==content[:7] and not dest.exists()


def test_partial_hardlink_cannot_truncate_an_unrelated_file(tmp_path):
    sentinel=tmp_path/'sentinel';sentinel.write_bytes(b'preserve this byte identity');before=sentinel.read_bytes()
    os.link(sentinel,tmp_path/'model.part')
    with pytest.raises(Error) as failure:backend.acquire('https://example.invalid/asset',tmp_path/'model','0'*64,100)
    assert failure.value.code=='unsafe_path' and sentinel.read_bytes()==before


@pytest.mark.parametrize('short_twice',[False,True])
def test_short_eof_retries_from_received_bytes(tmp_path,short_twice):
    content=b'the same pinned asset on each request'*100
    dest=tmp_path/'model'
    requests=[]

    class Handler(Quiet):
        def do_GET(self):
            header=self.headers.get('Range')
            offset=int(header.removeprefix('bytes=').removesuffix('-')) if header else 0
            requests.append(offset)
            self.send_response(206 if offset else 200)
            if offset:
                self.send_header('Content-Range',f'bytes {offset}-{len(content)-1}/{len(content)}')
            self.send_header('Content-Length',str(len(content)-offset))
            self.end_headers()
            truncate=len(requests)==1 or (len(requests)==2 and short_twice)
            stop=offset+7 if truncate else len(content)
            self.wfile.write(content[offset:stop])
            self.close_connection=True

    with server(Handler) as url:
        if short_twice:
            with pytest.raises(Error,match=r'14\.0 B of') as caught:
                backend.acquire(url,dest,digest(content),len(content))
            assert caught.value.code=='download_incomplete'
            assert (tmp_path/'model.part').read_bytes()==content[:14]
            assert not dest.exists()
        backend.acquire(url,dest,digest(content),len(content))
    assert requests==([0,7,14] if short_twice else [0,7])
    assert dest.read_bytes()==content and not (tmp_path/'model.part').exists()
