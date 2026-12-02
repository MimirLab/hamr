"""Conservative boundary projection through an already completed text reading."""

from difflib import SequenceMatcher


class SpanProjection:
    """Map complete source ranges without cutting an indivisible replacement.

    Equal runs and complete replacement endpoints supply the evidence. A boundary
    inside a replacement, or across an insertion with two possible owners, stays
    unresolved. This aligns a whole occurrence, including repeated phrases.
    """

    def __init__(self, source, reading, *, edits=None):
        self.source = source
        self.reading = reading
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
        start, end = self.boundary(first), self.boundary(last)
        if start is None or end is None or start >= end:
            return None
        for text, boundary in ((self.reading, start), (self.reading, end)):
            if 0 < boundary < len(text) and text[boundary - 1].isalnum() and text[boundary].isalnum():
                return None
        return start, end
