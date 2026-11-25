"""Bounded scene-level balancing for independently conditioned actors.

Use ordinary speech as the reference, never the level of a conditioning file.
One constant gain per take preserves its envelope, timing and performance.
"""
from collections import defaultdict
from statistics import median

from .core import RATE


RECIPE = 'cast-levels-1'
POLICY = {'outlier_db': 6, 'ordinary_band_db': 3, 'max_gain_db': 12,
          'whisper_below_db': 3, 'boost_ceiling_dbfs': -3,
          'minimum_anchors': 2, 'minimum_active_samples': RATE}
QUIET_DELIVERIES = ('whisper', 'murmured', 'quiet_scene')


def _ordinary(unit, level):
    return (level['protection'] is None and unit.get('cast', {}).get('kind', 'narration')
            in ('narration', 'reporting_clause', 'dialogue'))


def plan(units, levels):
    scenes = defaultdict(list)
    for unit, level in zip(units, levels, strict=True):
        if level['scene'] is not None:
            scenes[level['chapter'], level['scene']].append((unit, level))
    edits = {}
    for scene in scenes.values():
        ordinary = [(u, r) for u, r in scene if _ordinary(u, r)]
        narration = [(u, r) for u, r in ordinary if u.get('cast', {}).get('speaker', 'narrator') == 'narrator']
        anchors = narration if len(narration) >= POLICY['minimum_anchors'] else ordinary
        if (len(anchors) < POLICY['minimum_anchors']
                or sum(r['active_samples'] for _, r in anchors) < POLICY['minimum_active_samples']):
            continue
        # Prefer the narrator's local register. Without it, give each actor one
        # vote so a prolific actor cannot set the level of every other voice.
        actors = defaultdict(list)
        for _, row in anchors:
            actors[row.get('voice_identity')].append(row['active_rms_dbfs'])
        baseline = median(median(values) for values in actors.values())
        for unit, row in scene:
            rms, peak = row['active_rms_dbfs'], row['sample_peak_dbfs']
            if (rms is None or peak is None
                    or row['active_samples'] < max(RATE // 2, row['samples'] // 5)):
                continue
            offset = rms - baseline
            if unit.get('cast') and _ordinary(unit, row) and abs(offset) >= POLICY['outlier_db']:
                target = baseline + (POLICY['ordinary_band_db'] if offset > 0 else -POLICY['ordinary_band_db'])
                reason = 'ordinary_cast_offset'
            elif (unit.get('performance', {}).get('recipe') in QUIET_DELIVERIES
                  and row['protection'] == 'directed_or_possible_performance'
                  and rms > baseline - POLICY['whisper_below_db']):
                # A whispered phonation can still be louder than normal speech.
                # Only attenuate; already quiet whispers keep their full dynamics.
                target = baseline - POLICY['whisper_below_db']
                reason = 'quiet_delivery_ceiling'
            else:
                continue
            gain = max(-POLICY['max_gain_db'], min(POLICY['max_gain_db'], target - rms))
            if gain > 0:
                gain = min(gain, max(0, POLICY['boost_ceiling_dbfs'] - peak))
            if abs(gain) < .25:
                continue
            edits[unit['id']] = {'gain_db': round(gain, 2), 'level_recipe': RECIPE,
                'level_reason': reason, 'offset_db': round(offset, 2),
                'scene_baseline_dbfs': round(baseline, 2),
                'target_dbfs': round(target, 2),
                'residual_db': round(target - rms - gain, 2),
                'anchor_count': len(anchors),
                'anchors': [r['utterance'] for _, r in anchors[:8]]}
    return edits
