import ast
import json
import os
from pathlib import Path
import subprocess
import sys

import pytest

from audiobook import core


def test_every_source_tempfile_has_an_explicit_directory():
    missing=[]
    for path in (Path(__file__).parents[1]/'src').rglob('*.py'):
        tree=ast.parse(path.read_text())
        for node in ast.walk(tree):
            if not isinstance(node,ast.Call): continue
            name=node.func.attr if isinstance(node.func,ast.Attribute) else getattr(node.func,'id','')
            if name in ('TemporaryDirectory','TemporaryFile','NamedTemporaryFile','SpooledTemporaryFile','mkdtemp','mkstemp'):
                directory=next((kw.value for kw in node.keywords if kw.arg=='dir'),None)
                if directory is None or isinstance(directory,ast.Constant) and directory.value is None:
                    missing.append(f'{path.name}:{node.lineno}')
    assert not missing, missing


@pytest.mark.parametrize('fail', [False,True])
def test_command_scratch_overrides_hostile_temp_and_is_removed(tmp_path,monkeypatch,fail):
    from audiobook import scratch
    state=tmp_path/'state'
    core.Store(state).db.close()
    hostile=tmp_path/'read-only-system-temp';hostile.mkdir(mode=0o500)
    for name in ('TMPDIR','TEMP','TMP'): monkeypatch.setenv(name,str(hostile))
    directory=None
    try:
        with scratch.command_scope(state,'test'):
            result=core.run([sys.executable,'-c',
                'import json,os,tempfile; print(json.dumps([tempfile.gettempdir(),*[os.environ[k] for k in ("TMPDIR","TEMP","TMP")]])); tempfile.NamedTemporaryFile()'])
            paths=json.loads(result.stdout)
            directory=Path(paths[0])
            assert all(Path(path)==directory for path in paths)
            assert directory.is_relative_to(state/'runtime/scratch') and directory.is_dir()
            if fail: raise RuntimeError('controlled failure')
    except RuntimeError:
        assert fail
    assert directory and not directory.exists()
    assert not list(hostile.iterdir())
    assert not list((state/'runtime/scratch').iterdir())


def test_startup_sweeps_dead_owners_and_preserves_live_unknown_and_symlink(tmp_path):
    from audiobook import scratch
    state=tmp_path/'state';core.Store(state).db.close()
    code='''from pathlib import Path
import os
from audiobook.scratch import directory
print(directory(),flush=True)
os._exit(19)
'''
    env={**os.environ,'HAMR_HOME':str(state)}
    child=subprocess.run([sys.executable,'-c',code],env=env,capture_output=True,text=True)
    assert child.returncode==19,child.stderr
    abandoned=Path(child.stdout.strip());assert abandoned.is_dir()
    unknown=abandoned.parent/'not-owned';unknown.mkdir();(unknown/'keep').write_text('user file')
    target=tmp_path/'outside';target.mkdir();(target/'keep').write_text('user file')
    link=abandoned.parent/'link'
    try: link.symlink_to(target,target_is_directory=True)
    except OSError: pass
    with scratch.command_scope(state,'live'):
        live=scratch.directory()
        core.Store(state).db.close()
        assert live.is_dir() and not abandoned.exists()
    assert (unknown/'keep').is_file() and (target/'keep').is_file()


def test_real_audio_spooling_uses_command_scratch(tmp_path,monkeypatch):
    import tempfile
    from audiobook import mastering,scratch
    state=tmp_path/'state';core.Store(state).db.close()
    original=tempfile.TemporaryFile
    directories=[]
    def checked(*args,**kwargs):
        assert kwargs.get('dir') is not None
        directories.append(Path(kwargs['dir']))
        return original(*args,**kwargs)
    monkeypatch.setattr(tempfile,'TemporaryFile',checked)
    with scratch.command_scope(state,'audio'):
        mastering.run_audio(['ffmpeg','-v','error','-f','s16le','-ar','24000','-ac','1','-i','pipe:0','-f','null','-'],
                            [bytes(24000*2)],error_code='test',message='ffmpeg failed')
        assert directories and all(path.is_relative_to(state/'runtime/scratch') for path in directories)
    assert all(not path.exists() for path in directories)


def test_detached_command_owns_its_temp_after_launcher_finishes(tmp_path):
    from audiobook import scratch
    state=tmp_path/'state';core.Store(state).db.close()
    observed=tmp_path/'child-path';release=tmp_path/'release'
    code='''from pathlib import Path
import sys,time
from audiobook.scratch import command_scope,directory
with command_scope():
    Path(sys.argv[1]).write_text(str(directory()))
    while not Path(sys.argv[2]).exists(): time.sleep(.01)
'''
    with scratch.command_scope(state,'launcher'):
        parent=scratch.directory()
        with scratch.detached_environment(state) as (env,workspace):
            child=subprocess.Popen([sys.executable,'-c',code,str(observed),str(release)],env=env)
            scratch.handoff(workspace,child.pid)
    try:
        import time
        deadline=time.monotonic()+10
        while not observed.exists():
            assert child.poll() is None and time.monotonic()<deadline
            time.sleep(.01)
        path=Path(observed.read_text())
        assert path.is_dir() and not parent.exists()
        core.Store(state).db.close()
        assert path.is_dir()
        release.touch();assert child.wait(10)==0
        assert not path.exists()
    finally:
        if child.poll() is None: child.kill();child.wait()


def test_inherited_scratch_never_adopts_an_unowned_directory(tmp_path,monkeypatch):
    from audiobook import scratch
    state=tmp_path/'state';core.Store(state).db.close()
    outside=tmp_path/'unowned/runtime/scratch/hamr-detached-untrusted'
    outside.mkdir(parents=True)
    (outside/scratch.MARKER).write_text(json.dumps({'schema':1,'pid':os.getpid()}))
    (outside/'keep').write_text('unowned user file')
    monkeypatch.setenv('HAMR_HOME',str(state))
    monkeypatch.setenv('HAMR_COMMAND_SCRATCH',str(outside))
    with scratch.command_scope():
        assert scratch.directory().is_relative_to(state/'runtime/scratch')
    assert (outside/'keep').is_file()


def test_programmatic_process_uses_the_selected_store_not_default_home(tmp_path,monkeypatch):
    from audiobook import scratch
    selected=tmp_path/'selected-state'
    monkeypatch.setenv('HAMR_HOME',str(tmp_path/'other-default-state'))
    core.Store(selected).db.close()
    with scratch.command_scope():
        result=core.run([sys.executable,'-c','import tempfile;print(tempfile.gettempdir())'])
        path=Path(result.stdout.decode().strip())
        assert path.is_relative_to(selected/'runtime/scratch')
    assert not path.exists()
