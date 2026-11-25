"""Keep speaking neighbors distinct when a book must reuse voices."""
from collections import Counter


def shared_voices(voices, dossiers, fingerprints=None):
    identities = voices if fingerprints is None else fingerprints
    return [{'roles':[role,row['role']], 'voices':[voices[role],voices[row['role']]],
             'nearby_dialogue_count':row['nearby_dialogue_count']}
            for role in sorted(voices) for row in dossiers.get(role,{}).get('nearby_roles',())
            if role<row['role'] and identities.get(role) is not None
            and identities[role]==identities.get(row['role'])]


def assign(roles, dossiers, palette, narrator):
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
    if len(unused)>=len(pending):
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

    for role,voice in voices.items():
        roles[role]['voice'] = voice
    return {'method':'dialogue_neighbors','pinned':sorted(pins),'palette':palette,
            'shared_neighbor_voices':shared_voices(voices,dossiers)}
