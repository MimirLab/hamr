"""Owned, short-lived storage shared by commands and their child processes."""
import atexit
from contextlib import contextmanager
from contextvars import ContextVar
from functools import wraps
import json
import os
from pathlib import Path
import re
import shutil
import tempfile
import threading


_current=ContextVar('hamr_scratch',default=None)
_state=ContextVar('hamr_scratch_state',default=None)
_fallbacks={}
_lock=threading.RLock()
MARKER='.hamr-scratch-owner.json'


def process_start(pid):
    if os.name=='nt':
        import ctypes
        from ctypes import wintypes as W
        from .platform_support import windows_api
        handle=windows_api('OpenProcess',W.HANDLE,W.DWORD,W.BOOL,W.DWORD)(0x1000,False,pid)
        if not handle:return None
        try:
            times=[W.FILETIME() for _ in range(4)]
            query=windows_api('GetProcessTimes',W.BOOL,W.HANDLE,*([ctypes.POINTER(W.FILETIME)]*4))
            if query(handle,*(ctypes.byref(value) for value in times)):
                return str(times[0].dwHighDateTime<<32|times[0].dwLowDateTime)
        finally: windows_api('CloseHandle',W.BOOL,W.HANDLE)(handle)
        return None
    # Linux start ticks plus boot ID distinguish PID reuse and a reboot.
    try:
        return Path('/proc/sys/kernel/random/boot_id').read_text().strip()+':'+Path(f'/proc/{pid}/stat').read_text().rsplit(')',1)[1].split()[19]
    except (OSError,IndexError):
        return None


def alive(owner):
    pid=owner.get('pid')
    if type(pid) is not int or pid<=0: return True
    if os.name=='nt':
        import ctypes
        from ctypes import wintypes as W
        from .platform_support import windows_api
        handle=windows_api('OpenProcess',W.HANDLE,W.DWORD,W.BOOL,W.DWORD)(0x1000,False,pid)
        if not handle:
            return ctypes.get_last_error()!=87  # Access denied is not evidence of death.
        try:
            code=W.DWORD()
            if windows_api('GetExitCodeProcess',W.BOOL,W.HANDLE,ctypes.POINTER(W.DWORD))(handle,ctypes.byref(code)) and code.value!=259:
                return False
        finally: windows_api('CloseHandle',W.BOOL,W.HANDLE)(handle)
        start=process_start(pid)
        return not (start and owner.get('start') and start!=owner['start'])
    try: os.kill(pid,0)
    except ProcessLookupError: return False
    except PermissionError: return True
    start=process_start(pid)
    return not (start and owner.get('start') and start!=owner['start'])


def marker(path):
    source=path/MARKER
    if path.is_symlink() or path.is_junction() or source.is_symlink(): return None
    try:
        owner=json.loads(source.read_text())
        return owner if owner.get('schema')==1 else None
    except (OSError,ValueError,AttributeError): return None


def write_owner(path,pid):
    fd,temporary=tempfile.mkstemp(prefix='.owner-',dir=path)
    try:
        with os.fdopen(fd,'w') as stream:
            json.dump({'schema':1,'pid':pid,'start':process_start(pid)},stream)
        os.replace(temporary,path/MARKER)
    finally: Path(temporary).unlink(missing_ok=True)


def sweep(root):
    """Remove only marked namespaces whose owning process is gone."""
    parent=Path(root)/'runtime/scratch'
    if (parent.is_symlink() or parent.is_junction() or parent.parent.is_symlink()
            or parent.parent.is_junction() or not parent.is_dir()): return
    for path in parent.iterdir():
        if path.name.startswith('hamr-') and (owner:=marker(path)) and not alive(owner):
            try: shutil.rmtree(path)
            except FileNotFoundError: pass  # Another startup can sweep the same dead owner.


class Workspace:
    def __init__(self,root=None,label='command'):
        self.root=Path(root).absolute() if root is not None else None
        self.label=re.sub(r'[^A-Za-z0-9_-]','-',label)[:48]
        self.path=None
        self.pid=os.getpid()

    def directory(self):
        with _lock:
            if self.path is None:
                from .core import Error,Store,state_root
                root=self.root or _state.get() or state_root().absolute()
                # Reuse Store's existing ownership and unsafe-path checks.
                app=Store(root);app.db.close()
                parent=root/'runtime/scratch'
                if parent.is_symlink() or parent.is_junction():
                    raise Error('unsafe_path','Scratch storage cannot be a symlink or junction.')
                parent.mkdir(exist_ok=True,mode=0o700)
                self.path=Path(tempfile.mkdtemp(prefix=f'hamr-{self.label}-{self.pid}-',dir=parent))
                write_owner(self.path,self.pid)
            return self.path

    @contextmanager
    def active(self):
        """Use this workspace while launching a child without transferring lifetime."""
        token=_current.set(self)
        try: yield self
        finally: _current.reset(token)

    def close(self):
        with _lock:
            if self.path and (owner:=marker(self.path)) and owner.get('pid')==os.getpid()==self.pid:
                shutil.rmtree(self.path)
                self.path=None


@contextmanager
def command_scope(root=None,label='command'):
    """Lazy allocation also lets help/version commands avoid touching state."""
    workspace=Workspace(root,label)
    inherited=os.environ.get('HAMR_COMMAND_SCRATCH')
    if inherited and _current.get() is None:
        path=Path(inherited)
        owner=marker(path)
        if (owner and owner.get('pid') in (os.getpid(),os.getppid())
                and path.parent.name=='scratch' and path.parent.parent.name=='runtime'
                and path.name.startswith('hamr-detached-') and path.is_absolute()
                and (path.parents[2]/'.audiobook-owned').is_file()
                and not (path.parents[2]/'.audiobook-owned').is_symlink()
                and not any(parent.is_symlink() or parent.is_junction() for parent in path.parents[:3])
                and (root is None or Path(root).absolute()==path.parents[2])):
            workspace.root=path.parents[2]
            workspace.path=path
            write_owner(path,os.getpid())
    try:
        with workspace.active(): yield workspace
    finally:
        workspace.close()


def use_state(root):
    _state.set(Path(root))
    if (workspace:=_current.get()) is not None and workspace.root is None and workspace.path is None:
        workspace.root=Path(root)


def directory(preferred=None):
    """Keep explicit atomic/cache staging locations; never fall back to /tmp."""
    if preferred is not None: return Path(preferred)
    workspace=_current.get()
    with _lock:
        if workspace is None:
            from .core import state_root
            root=_state.get() or state_root().absolute()
            identity=(os.getpid(),str(root))
            if identity not in _fallbacks:
                _fallbacks[identity]=Workspace(root,label='process')
                atexit.register(_fallbacks[identity].close)
            workspace=_fallbacks[identity]
        return workspace.directory()


def environment(base=None):
    env=dict(os.environ if base is None else base)
    path=str(directory())
    env.update(TMPDIR=path,TEMP=path,TMP=path)
    env.pop('HAMR_COMMAND_SCRATCH',None)
    return env


@contextmanager
def detached_environment(root):
    """Transfer a launch namespace to a detached Hamr command, never its parent."""
    workspace=Workspace(root,'detached')
    path=workspace.directory()
    env=dict(os.environ,TMPDIR=str(path),TEMP=str(path),TMP=str(path),HAMR_COMMAND_SCRATCH=str(path))
    try:
        yield env,workspace
    finally:
        workspace.close()


def handoff(workspace,pid):
    try:
        write_owner(workspace.path,pid)
    except FileNotFoundError:
        # A very short command can finish its adopted scope before handoff.
        pass


@contextmanager
def process_scope():
    if _current.get() is not None:
        yield
    else:
        with command_scope(): yield


def command(function):
    @wraps(function)
    def scoped(*args,**kwargs):
        with process_scope(): return function(*args,**kwargs)
    return scoped


def job_scope(function):
    @wraps(function)
    def scoped(store,*args,**kwargs):
        with command_scope(store.root,function.__name__):
            return function(store,*args,**kwargs)
    return scoped
