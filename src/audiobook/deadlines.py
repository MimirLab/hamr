"""Abort owned work after a deadline or a verified-progress stall."""
from contextlib import contextmanager
import threading
import time
from .core import Error


@contextmanager
def wall_budget(seconds,abort,code,message,*,progress=None,max_seconds=None):
    expired=threading.Event()
    def finish():
        expired.set();abort()

    done=threading.Event()
    if progress is None:
        timer=threading.Timer(seconds,finish)
    else:
        started=time.monotonic()

        def watch():
            last=started
            while not done.wait(min(2,seconds/8)):
                now=time.monotonic()
                if max_seconds is not None and now-started>=max_seconds:
                    finish()
                    return
                if progress():
                    last=now
                elif now-last>=seconds:
                    finish()
                    return

        timer=threading.Thread(target=watch)
    timer.daemon=True;timer.start()
    try:
        try:yield
        except Exception as exc:
            if expired.is_set():raise Error(code,message,'Resume the saved job; verified takes are retained.') from exc
            raise
        if expired.is_set():raise Error(code,message,'Resume the saved job; verified takes are retained.')
    finally:
        done.set()
        if progress is None:
            timer.cancel()
        timer.join()
