"""Deterministic playback treatment for an explicitly cast display."""
import math
import re

import numpy as np

from .backend import validate_pcm
from .core import Error, RATE, digest


FIELD = 'electronic_effect'
REVISION = 1
CHECKSUM = re.compile(r'[0-9a-f]{64}')
LIMITS = {'ring_hz': RATE / 2, 'ring_mix': 1, 'delay_ms': 1000, 'delay_mix': 1}


def checked_recipe(recipe):
    if (not isinstance(recipe, dict) or recipe.keys() != LIMITS.keys()
            or any(type(value) not in (int, float) or not 0 <= value <= LIMITS[name]
                   for name, value in recipe.items())):
        raise Error('cast_electronic_effect', 'Set ring_hz, ring_mix, delay_ms and delay_mix to valid numbers.')
    if (math.fsum((recipe['ring_mix'], recipe['delay_mix'])) > 1
            or (recipe['ring_mix'] and not recipe['ring_hz'])
            or (recipe['delay_mix'] and round(recipe['delay_ms'] * RATE / 1000) == 0)):
        raise Error('cast_electronic_effect', 'Use a positive frequency or delay for its mix and keep the total mix at or below one.')
    return {name: float(value) or 0.0 for name, value in recipe.items()}


def for_unit(unit):
    return unit.get('cast', {}).get(FIELD)


def identity(unit):
    if recipe := for_unit(unit):
        return {'revision': REVISION, 'recipe': recipe}
    return None


def apply(unit, pcm, receipt):
    recipe = for_unit(unit)
    if recipe is None:
        return pcm, receipt
    raw = digest(pcm)
    if receipt.get('sha256') != raw or 'electronic_effect_revision' in receipt:
        raise Error('cast_electronic_pcm', 'Electronic treatment needs the exact untreated speech recording.')
    samples = np.frombuffer(pcm, dtype='<i2').astype(np.float64)
    phase = 2 * np.pi * recipe['ring_hz'] * np.arange(len(samples)) / RATE
    dry = 1 - recipe['ring_mix'] - recipe['delay_mix']
    output = samples * (dry + recipe['ring_mix'] * np.cos(phase))
    delay = round(recipe['delay_ms'] * RATE / 1000)
    if delay:
        output[delay:] += recipe['delay_mix'] * samples[:-delay]
    audio, signal = validate_pcm(np.rint(output).astype('<i2').tobytes())
    return audio, {**receipt, **signal, FIELD: recipe, 'electronic_effect_revision': REVISION,
                   'raw_pcm_sha256': raw}


def matches(unit, receipt):
    recipe = for_unit(unit)
    revision = receipt.get('electronic_effect_revision')
    if recipe is None:
        # Existing publication archives may have an unversioned private filter receipt.
        return revision is None
    raw = receipt.get('raw_pcm_sha256')
    return (type(revision) is int and revision == REVISION and receipt.get(FIELD) == recipe
            and isinstance(raw, str) and CHECKSUM.fullmatch(raw) is not None)
