"""Reuse offline word observers to scope mixed-delivery output gain."""
from dataclasses import asdict
import re
import subprocess

from . import quote_timing
from .core import Error, digest, key
from .mastering_levels import POLICY_FILE, _edges, delivery_recipe
from .core import loadjson
from .performance import QUOTATION


RECIPE = 'mastering-word-scopes-1'


def prepare(store, job, takes, receipts, cache, *, checkpoint=None):
    observations = dict(cache or {})
    analyzed = []
    models = None
    attempted_models = False
    bands = loadjson(POLICY_FILE)['delivery_bands_lu']
    decisions = {d['block']:d for d in job['plan']['decisions']}
    for unit,(path,_),receipt in zip(job['plan']['utterances'],takes,receipts,strict=True):
        if delivery_recipe(unit,receipt) not in bands or _edges(unit,receipt) is not None:
            analyzed.append(receipt)
            continue
        quotations = [match.span() for match in re.finditer(QUOTATION,unit['text'])]
        identity = key([RECIPE,receipt['sha256'],unit['text'],quotations])
        saved = observations.get(identity)
        enriched = {**receipt,'mastering_scopes':saved} if isinstance(saved,dict) else receipt
        if _edges(unit,enriched) is None:
            if not attempted_models:
                models = quote_timing.alignment_models(store)
                attempted_models = True
            if models and quote_timing.verified_models(models):
                spellings = quote_timing.source_spellings(
                    (decisions[bid] for bid in unit['sources'] if bid in decisions and decisions[bid].get('spoken')),
                    include_names=True)
                try:
                    measured,corroborated = quote_timing.measure_take(models,path.parent,receipt,unit['text'],quotations,spellings)
                except (Error,OSError,ValueError,TypeError,KeyError,OverflowError,subprocess.SubprocessError):
                    measured,corroborated = [],[]
                if len(measured)==len(quotations) and all(measured):
                    saved = {'recipe':RECIPE,'pcm_sha256':receipt['sha256'],
                             'source_text_sha256':digest(unit['text'].encode()),
                             'quote_edges_samples':[asdict(edge) for edge in measured],
                             'observer_identity':key(models),'corroborated_quotes':corroborated}
                    enriched = {**receipt,'mastering_scopes':saved}
                    if _edges(unit,enriched) is not None:
                        observations[identity] = saved
                        if checkpoint:
                            checkpoint(observations)
        analyzed.append(enriched)
    return analyzed,observations
