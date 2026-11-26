"""Keep speaking neighbors distinct when a book must reuse voices."""
from collections import Counter
from functools import cache
from pathlib import Path

from .core import loadjson
from .dialogue_identity import TITLES, person_name


BASELINE = {'recurring_voice_description','named_narration'}


@cache
def name_usage():
    return loadjson(Path(__file__).with_name('cast_name_usage.json'))['names']


def name_preference(role, dossier, *, skip_titles=False):
    """Use the printed name as a weak performance choice for a sparse role."""
    if (role.get('voice') is not None or role.get('brief') or not dossier.get('spoken_words')
            or any(row['dimension']=='presentation' for row in dossier.get('voice_fit_evidence',()))):
        return None
    name = person_name(role['label'])
    if not name:
        return None
    first = name.split()[0]
    printed = first.casefold()
    if skip_titles and printed.rstrip('.') in TITLES:
        return None
    if hint := name_usage().get(printed):
        value,older,recent = hint
        return {'value':value,'scope':'name_usage','name':first,'observed_counts':[older,recent]}
    return None


def shared_voices(voices, dossiers, fingerprints=None):
    identities = voices if fingerprints is None else fingerprints
    return [{'roles':[role,row['role']], 'voices':[voices[role],voices[row['role']]],
             'nearby_dialogue_count':row['nearby_dialogue_count']}
            for role in sorted(voices) for row in dossiers.get(role,{}).get('nearby_roles',())
            if role<row['role'] and identities.get(role) is not None
            and identities[role]==identities.get(row['role'])]


def source_preferences(dossier):
    evidence = dossier.get('voice_fit_evidence',())
    preferences = {}
    for dimension in ('presentation','register'):
        relevant = [row for row in evidence if row['dimension']==dimension]
        stable = [row for row in relevant if row['scope'] in BASELINE]
        selected = stable or relevant
        values = {row['value'] for row in selected}
        if len(values)==1:
            preferences[dimension] = {'value':next(iter(values)),'scope':selected[0]['scope']}
    return preferences


def improve_fit(voices, palette, pins, preferences, profiles, neighbors, *, unique, reuse, words):
    """Improve audible fit without increasing weighted speaker collisions."""
    def cost(role, voice):
        profile = profiles.get(voice,{})
        total = 0
        for dimension, target in preferences.get(role,{}).items():
            measured = profile.get(dimension)
            distance = 0 if measured==target['value'] else 1 if measured in (None,'middle') else 2
            importance = (1 if target['scope']=='name_usage' else 6 if dimension=='presentation'
                          else 2 if target['scope'] in BASELINE else 1)
            total += importance*distance
        return total

    def collision_change(changes):
        return sum(count*((choice==changes.get(other,voices[other]))-(voices[role]==voices[other]))
                   for role,choice in changes.items() for other,count in neighbors[role].items()
                   if other in voices and (other not in changes or role<other))

    automatic = sorted(voices.keys()-pins.keys())
    for role in sorted(preferences.keys()-pins.keys(),key=lambda item:(-len(preferences[item]),item)):
        current = voices[role]
        best = None
        for voice in palette:
            if cost(role,voice)>=cost(role,current):
                continue
            holders = [other for other,value in voices.items() if value==voice]
            options = [{role:voice}] if not unique or not holders else []
            if current in palette:
                options.extend({role:voice,other:current} for other in automatic if other in holders)
            for changes in options:
                delta = sum(cost(other,value)-cost(other,voices[other]) for other,value in changes.items())
                collision = collision_change(changes)
                if delta<0 and collision<=0:
                    score = (collision,delta,len(changes),voice,tuple(sorted(changes)))
                    if best is None or score<best[0]:
                        best = score,changes
        if best:
            voices.update(best[1])

    if not unique or reuse is None:
        return {}
    # Keep the distinct assignments where the fit pass found a match. When
    # the suitable voices are occupied, test an exact match away from roles
    # already using it. A short exchange is still protected if it has a
    # third speaker between the two roles.
    adjusted = {}
    usage = Counter(voices.values())
    for role in sorted(preferences.keys()-pins.keys(),key=lambda r:(-cost(r,voices[r]),-words[r],r)):
        if cost(role,voices[role])==0:
            continue
        blocked = set(reuse[role]) | neighbors[role].keys() | pins.keys()
        forbidden = {voices[other] for other in blocked if other in voices}
        available = [choice for choice in palette if choice not in forbidden and cost(role,choice)==0]
        if available:
            old = voices[role]
            voices[role] = choice = min(available,key=lambda voice:(usage[voice],voice))
            if usage[choice]:
                adjusted[role] = {'before':old,'voice':choice}
            usage[old] -= 1
            usage[choice] += 1
    return adjusted


def assign(roles, dossiers, palette, narrator, *, profiles=None, use_name_usage=False, reuse_fitting=False):
    speakers = sorted(identifier for identifier in roles if identifier!=narrator)
    pins = {role:roles[role]['voice'] for role in speakers if roles[role].get('voice') is not None}
    pending = set(speakers)-pins.keys()
    voices = dict(pins)
    palette = sorted(set(palette)) or [narrator]
    neighbors = {role:{row['role']:row['nearby_dialogue_count']
                       for row in dossiers.get(role,{}).get('nearby_roles',())}
                 for role in speakers}
    words = {role:dossiers.get(role,{}).get('spoken_words',0) for role in speakers}
    weight = {role:sum(edges.values()) for role,edges in neighbors.items()}
    usage = Counter(voices.values())
    unused = [voice for voice in palette if not usage[voice]]
    unique = len(unused)>=len(pending)
    if unique:
        voices.update(zip(sorted(pending),unused))
    else:
        while pending:
            def priority(role):
                adjacent_voices = {voices[other] for other in neighbors[role] if voices.get(other) in palette}
                return -len(adjacent_voices),-weight[role],-words[role],role

            role = min(pending,key=priority)
            pending.remove(role)
            voice = min(palette,key=lambda choice:(
                sum(count for other,count in neighbors[role].items() if voices.get(other)==choice),
                usage[choice],choice))
            voices[role] = voice
            usage[voice] += 1

        # Repair greedy choices when moving an unpinned role helps both sides
        # of an exchange. Strict improvement prevents repeated tie changes.
        for role in sorted(set(speakers)-pins.keys(),key=lambda item:(-weight[item],item)):
            collision_cost = Counter()
            for other,count in neighbors[role].items():
                collision_cost[voices[other]] += count
            current = voices[role]
            best = min(palette,key=lambda choice:(collision_cost[choice],usage[choice],choice))
            if collision_cost[best]<collision_cost[current]:
                usage[current] -= 1
                usage[best] += 1
                voices[role] = best

    preferences = ({role:values for role in speakers if (values:=source_preferences(dossiers.get(role,{})))}
                   if profiles else {})
    named = ({role:hint for role in speakers
              if (hint:=name_preference(roles[role],dossiers.get(role,{}),skip_titles=reuse_fitting))}
             if profiles and use_name_usage else {})
    combined = {**preferences,**{role:{**preferences.get(role,{}),'presentation':hint}
                                for role,hint in named.items()}}
    reuse = ({role:dossiers.get(role,{}).get('voice_proximity',()) for role in speakers}
             if reuse_fitting else None)
    adjusted = (improve_fit(voices,palette,pins,combined,profiles,neighbors,unique=unique,reuse=reuse,words=words)
                if combined else {})

    for role,voice in voices.items():
        roles[role]['voice'] = voice
    result = {'method':'dialogue_neighbors','pinned':sorted(pins),'palette':palette,
              'shared_neighbor_voices':shared_voices(voices,dossiers)}
    if preferences:
        result['source_voice_fit'] = {
            role:{'preferred':preferred,'palette_voice':voices[role],
                  'profile':profiles.get(voices[role],{}),'pinned':role in pins}
            for role,preferred in preferences.items()}
    if named:
        result['name_voice_fit'] = {role:{'preferred':hint,'palette_voice':voices[role],
                                         'profile':profiles.get(voices[role],{})}
                                    for role,hint in named.items()}
    if adjusted:
        result['fit_reuse'] = adjusted
    return result
