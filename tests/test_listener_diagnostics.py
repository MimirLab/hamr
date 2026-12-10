import builtins
from io import BytesIO

import pytest

from audiobook.core import Error


@pytest.mark.parametrize('dependency', ['textile','olefile','pillow_heif'])
def test_stale_format_dependencies_name_the_package_and_sync_command(monkeypatch, dependency):
    original=builtins.__import__
    def unavailable(name,*args,**kwargs):
        if name.split('.')[0]==dependency: raise ModuleNotFoundError(name)
        return original(name,*args,**kwargs)
    monkeypatch.setattr(builtins,'__import__',unavailable)
    with pytest.raises(Error) as error:
        if dependency=='textile':
            from audiobook.textile_intake import render
            render('h1. Test')
        elif dependency=='olefile':
            from audiobook.pagemaker_binary import COMPOUND,read_stream
            read_stream(COMPOUND)
        else:
            from audiobook.scan_intake import read_heif
            read_heif(BytesIO(),{})
    assert dependency in str(error.value)
    assert 'uv sync --extra test' in error.value.action


def test_conditioning_limit_message_separates_the_number():
    from audiobook.backend import validate_request
    with pytest.raises(Error) as error:
        validate_request('A short sentence.',instruction='x'*1025)
    assert 'conservative 1024-byte' in str(error.value)


def test_suspicious_heading_number_is_a_hint_and_never_rewritten(tmp_path):
    from audiobook.intake import inspect_source
    from audiobook.planner import plan
    source=tmp_path/'book.md'
    source.write_text('# Chapter SixL\n\nThe keeper returned.\n\n# Chapter Sixteen\n\nThe next morning.\n\n# Chapter XL\n\nThe ending.')
    document=inspect_source(source)
    result=plan(document)
    assert any('Chapter SixL' in warning and 'typo' in warning.lower() for warning in result['warnings'])
    assert 'Chapter SixL' in ' '.join(row['text'] for row in result['utterances'])
    assert len(result['warnings'])==1
