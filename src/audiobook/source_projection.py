"""Conservative boundary projection through an already completed text reading."""

from difflib import SequenceMatcher
import re

from .core import Error


def complete_span(text, start, end):
    """A projected boundary must not cut a word, even on an unchanged run."""
    if start is None or end is None or not 0 <= start < end <= len(text):
        return None
    for edge in (start, end):
        if 0 < edge < len(text) and text[edge-1].isalnum() and text[edge].isalnum():
            return None
    return start, end


class SpanProjection:
    """Map complete source ranges without cutting an indivisible replacement.

    Equal runs and complete replacement endpoints supply the evidence. A boundary
    inside a replacement, or across an insertion with two possible owners, stays
    unresolved. This aligns a whole occurrence, including repeated phrases.
    """

    def __init__(self, source, reading, *, edits=None):
        self.source = source
        self.reading = reading
        if source == reading and edits is None:
            self.operations = [('equal',0,len(source),0,len(source))]
            return
        if edits is None:
            self.operations = SequenceMatcher(None, source, reading, autojunk=False).get_opcodes()
            return
        self.operations = []
        cursor = output = 0
        reconstructed = []
        for first, last, value in edits:
            if not cursor <= first <= last <= len(source):
                raise ValueError('Reading edits overlap or exceed their source.')
            if cursor < first:
                self.operations.append(('equal', cursor, first, output, output + first - cursor))
                reconstructed.append(source[cursor:first])
                output += first - cursor
            self.operations.append(('replace', first, last, output, output + len(value)))
            reconstructed.append(value)
            output += len(value)
            cursor = last
        if cursor < len(source):
            self.operations.append(('equal', cursor, len(source), output, output + len(source) - cursor))
            reconstructed.append(source[cursor:])
        if ''.join(reconstructed) != reading:
            raise ValueError('Reading edits do not reconstruct the completed reading.')

    def boundary(self, position):
        if position == 0:
            return 0
        if position == len(self.source):
            return len(self.reading)
        candidates = set()
        for kind, first, last, start, end in self.operations:
            if kind == 'equal' and first <= position <= last:
                candidates.add(start + position - first)
            elif first <= position <= last:
                if position == first:
                    candidates.add(start)
                if position == last:
                    candidates.add(end)
        return next(iter(candidates)) if len(candidates) == 1 else None

    def span(self, first, last):
        if not 0 <= first < last <= len(self.source):
            return None
        return complete_span(self.reading, self.boundary(first), self.boundary(last))


class ReadingMap:
    """Compose sparse edits in their own coordinate systems, in production order."""

    def __init__(self, source, layers=(), *, reading=None):
        self.source = source
        self.text = source if reading is None else reading
        self.layers = list(layers)

    def advance(self, text, edits=None):
        if text == self.text:
            return
        projection = SpanProjection(self.text, text, edits=edits)
        self.layers.append([[a,b,c,d] for kind,a,b,c,d in projection.operations if kind != 'equal'])
        self.text = text

    @staticmethod
    def _edge(point, layer, right, reverse):
        shift = 0
        for a,b,c,d in layer:
            if reverse:
                a,b,c,d = c,d,a,b
            if point < a or (point == a and right):
                break
            if a < point < b:
                return None
            if point == a and b > a:
                return c
            shift = d-b
        return point+shift

    def span(self, first, last, *, reverse=False):
        original, result = (self.text, self.source) if reverse else (self.source, self.text)
        if not 0 <= first < last <= len(original):
            return None
        # A reading added at the outer edge (e.g. a signed line's final
        # period) belongs to that turn. Never absorb hidden source on inversion.
        opening = not reverse and first == 0
        closing = not reverse and last == len(original)
        for layer in reversed(self.layers) if reverse else self.layers:
            first = self._edge(first, layer, False, reverse)
            last = self._edge(last, layer, True, reverse)
            if first is None or last is None or first >= last:
                return None
        return complete_span(result, 0 if opening else first, len(result) if closing else last)


def decision_projection(source, decision):
    if 'reading_map' in decision:
        return ReadingMap(source, decision['reading_map'], reading=decision['spoken'])
    return SpanProjection(source, decision['spoken'])


def piece_spans(joined, pieces):
    """Consume each split in order, including identical consecutive phrases."""
    words = iter(re.finditer(r'\S+', joined))
    for piece in pieces:
        expected = piece['text'].split()
        actual = [next(words,None) for _ in expected]
        if any(m is None or m[0]!=word for m,word in zip(actual,expected)):
            raise Error('cast_reading_changed', 'A prepared passage changed its word order during splitting.')
        yield piece, actual[0].start() if actual else 0, actual[-1].end() if actual else 0
    if next(words,None) is not None:
        raise Error('cast_coverage', 'The passage split omitted prepared words.')


def reading_parts(offsets, first, last):
    return [{'block':block,'start':max(first,a)-a,'end':min(last,b)-a}
            for block,a,b in offsets if first<b and a<last]


def solo_parts(joined, fragments, blocks, pieces):
    offsets = []
    offset = 0
    for block, fragment in zip(blocks, fragments):
        offsets.append((block,offset,offset+len(fragment)))
        offset += len(fragment)+1
    for piece,first,last in piece_spans(joined,pieces):
        piece['reading_parts'] = reading_parts(offsets,first,last)


def bind_sources(units, decisions):
    """Only grant exact edit addresses when the whole request round-trips."""
    lookup = {d['block']:d for d in decisions}
    for unit in units:
        parts = unit.get('cast',{}).get('reading_parts') or unit.get('reading_parts',())
        source = []
        for part in parts:
            block = part['block']
            decision = lookup[block]
            offset = len(decision.get('spoken_prefix',''))
            first,last = part['start']-offset,part['end']-offset
            mapping = ReadingMap(decision['source'], decision.get('reading_map',()), reading=decision['spoken'])
            interval = mapping.span(first,last,reverse=True)
            if (not interval or interval[1]>len(decision['source'])
                    or mapping.span(*interval)!=(first,last)):
                break
            source.append({'block':block,'start':interval[0],'end':interval[1]})
        else:
            if source:
                unit['source_parts'] = source
