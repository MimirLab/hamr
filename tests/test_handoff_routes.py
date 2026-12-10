"""The shared scheduler must preserve lazy, versioned source-proof ordering."""
from types import SimpleNamespace

from audiobook.cast_sequence import SourceRoute, combine_handoffs


def providers(monkeypatch, **members):
    from audiobook import cast_sequence
    imports = []

    def load(name, package):
        imports.append((name, package))
        return SimpleNamespace(**members)

    monkeypatch.setattr(cast_sequence, 'import_module', load)
    return imports


def test_construction_and_yield_order_are_independent(monkeypatch):
    events = []

    def factory(name):
        def build(sequence):
            events.append(('construct', name))

            def stream():
                events.append(('yield', name))
                yield name

            return stream()
        return build

    imports = providers(monkeypatch, early=factory('early'), middle=factory('middle'),
                        later=factory('later'), last=factory('last'))
    result = combine_handoffs(iter(['existing']), object(), {}, 4, (
        SourceRoute(1, ('example.early',), append=True),
        SourceRoute(2, ('example.middle', 'example.later')),
        SourceRoute(3, ('example.last',), append=True),
    ))
    assert events == [('construct', name) for name in ('early', 'middle', 'later', 'last')]
    assert len(imports) == 4
    assert list(result) == ['middle', 'later', 'existing', 'early', 'last']
    assert events[4:] == [('yield', name) for name in ('middle', 'later', 'early', 'last')]


def test_provider_reads_ownership_when_consumed(monkeypatch):
    sequence = {'owner': None}

    def observe(source):
        yield source['owner']

    providers(monkeypatch, observe=observe)
    result = combine_handoffs(iter(()), sequence, {}, 1, (
        SourceRoute(1, ('example.observe',)),
    ))
    sequence['owner'] = 'reviewed-person'
    assert list(result) == ['reviewed-person']


def test_later_proof_sees_assignment_from_an_earlier_handoff(monkeypatch):
    sequence = {'owner': None}

    def observe(source):
        yield source['owner']

    def existing():
        sequence['owner'] = 'printed-person'
        yield 'assignment'

    providers(monkeypatch, observe=observe)
    result = combine_handoffs(existing(), sequence, {}, 1, (
        SourceRoute(1, ('example.observe',), append=True),
    ))
    assert list(result) == ['assignment', 'printed-person']


def test_revision_features_and_report_objects_are_preserved(monkeypatch):
    calls = []
    source, reports = object(), object()

    def reported(sequence, evidence, **flags):
        calls.append((sequence, evidence, flags))
        return iter(['reported'])

    def ordinary(sequence):
        calls.append((sequence,))
        return iter(['ordinary'])

    imports = providers(monkeypatch, reported=reported, ordinary=ordinary)
    routes = (
        SourceRoute(2, ('example.reported',), reports=True,
                    flags=(('identity_revision', None), ('new_guard', 4))),
        SourceRoute(4, ('example.ordinary',)),
    )
    assert list(combine_handoffs(iter(['old']), source, reports, 1, routes)) == ['old']
    assert calls == imports == []
    assert list(combine_handoffs(iter(['old']), source, reports, 3, routes)) == ['reported', 'old']
    assert calls == [(source, reports, {'identity_revision': 3, 'new_guard': False})]
    calls.clear()
    assert list(combine_handoffs(iter(['old']), source, reports, 4, routes)) == ['ordinary', 'reported', 'old']
    assert calls == [(source, reports, {'identity_revision': 4, 'new_guard': True}), (source,)]


def test_special_evidence_barriers_still_consume_before_the_next_group(monkeypatch):
    source = {'grounded': False}

    def proof(sequence):
        if sequence['grounded']:
            yield 'later-proof'

    providers(monkeypatch, proof=proof)
    first = combine_handoffs(iter(['old']), source, {}, 1, ())
    # The caller collects title/parent/descriptor evidence between registration groups.
    source['grounded'] = True
    later = combine_handoffs(first, source, {}, 1, (SourceRoute(1, ('example.proof',)),))
    assert list(later) == ['later-proof', 'old']
