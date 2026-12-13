"""Preserve linked character appearances and the source of each observation."""
from itertools import combinations
import re

from . import volume_cast, volumes
from .core import Error, digest, key, writejson
from .full_cast import NARRATOR


SCHEMA = 1
ADDRESS = re.compile(r'[a-f0-9]{64}')
REGISTER = ('low', 'mid', 'high')


def resolve_members(store, series, mode, addresses, *, pinned=None):
    sources = {row['number']: row for row in series['volumes']}
    records = {}
    for address in addresses:
        number, separator, role_id = address.partition(':')
        if (not separator or not number.isascii() or not number.isdecimal()
                or len(number) > 9 or not role_id or role_id == NARRATOR):
            raise Error('series_cast_member', 'Use the exact volume and role ID from hamr series cast.')
        number = int(number)
        if number not in sources:
            raise Error('series_volume', 'Choose an existing volume number.')
        volume = sources[number]
        expected = pinned[address] if pinned is not None else None
        if (number, expected) not in records:
            records[number, expected] = volume_cast.find_record(store, series, volume, mode, expected_sha=expected)
        saved = records[number, expected]
        if saved is None:
            if pinned is not None:
                raise Error('series_link_changed', f'The series identity link cannot find its saved cast for volume {number}.')
            raise Error('series_cast_pending', f'Prepare Full Cast for volume {number} first.')
        role = next((role for role in saved['roles'] if role['id'] == role_id), None)
        if role is None:
            raise Error('series_cast_member', f'The chosen role is absent from volume {number}.')
        yield volume, saved, role


def citation(volume, blocks, anchor):
    block = blocks.get(anchor.get('block'))
    start, end = anchor.get('start'), anchor.get('end')
    if block is None or type(start) is not int or type(end) is not int or not 0 <= start < end <= len(block.source):
        raise Error('series_evidence_changed', f'An evidence range is unavailable in volume {volume["number"]}.')
    source = block.source[start:end]
    checksum = digest(source.encode())
    if anchor.get('sha256', checksum) != checksum or anchor.get('text', source) != source:
        raise Error('series_evidence_changed', f'An evidence range has changed in volume {volume["number"]}.')
    return {'volume': volume['number'], 'volume_id': volume['id'], 'source_sha256': volume['source_sha256'],
            'block': block.id, 'start': start, 'end': end, 'text': source, 'sha256': checksum,
            'locator': block.locator}


def edition_blocks(store, series, numbers):
    return {volume['number']: (volume, {block.id: block for block in doc.blocks})
            for volume, doc in volumes.documents(store, series, numbers)}


def mention_pattern(names):
    forms = {tuple(name.split()) for name in names if name.strip()}
    expressions = [r'\s+'.join(map(re.escape, words))
                   for words in sorted(forms, key=lambda words: (-len(' '.join(words)), words))]
    return re.compile(r'(?<![\w’\'-])(?:' + '|'.join(expressions) + r')(?![\w’\'-])', re.I)


def term_passages(volume, document, roles, terms):
    """Find a role and a literal clue in the same source block."""
    for block in document.blocks:
        names = {address: list(pattern.finditer(block.source)) for address, pattern in roles.items()}
        if not any(names.values()):
            continue
        for term, pattern in terms.items():
            clues = list(pattern.finditer(block.source))
            for address, mentions in names.items():
                nearest = None
                for mention in mentions:
                    for clue in clues:
                        if mention.end() <= clue.start():
                            distance = clue.start() - mention.end()
                        elif clue.end() <= mention.start():
                            distance = mention.start() - clue.end()
                        else:
                            continue
                        pair = (distance, mention.span(), clue.span())
                        if nearest is None or pair < nearest:
                            nearest = pair
                if nearest is None:
                    continue
                distance, mention_span, clue_span = nearest
                anchor = {'block': block.id, 'start': 0, 'end': len(block.source)}
                spans = [('role', mention_span), ('term', clue_span)]
                yield {'cite': f'{volume["number"]}:{block.id}:0:{len(block.source)}',
                       'source': citation(volume, {block.id: block}, anchor), 'members': [address],
                       'term': term, 'distance': distance, 'mentions': [
                           {'kind': kind, 'start': first, 'end': last}
                           for kind, (first, last) in sorted(spans, key=lambda item: item[1])]}


def find_evidence(store, series, mode, addresses, numbers=(), *, terms=(), link_id=None):
    """Find exact source clues for editorial review without assigning an identity."""
    addresses, terms = tuple(addresses), tuple(terms)
    pins = None
    if link_id is not None:
        identity, _ = read_link(store, series, mode, link_id)
        pins = {member['id']:member['record_sha256'] for member in identity['members']}
        if any(address not in pins for address in addresses):
            raise Error('series_cast_member', 'Choose a role belonging to the saved identity link.')
    members = list(resolve_members(store, series, mode, addresses, pinned=pins))
    patterns = {f'{volume["number"]}:{role["id"]}':
                mention_pattern((role['label'], *role.get('aliases', ())))
                for volume, _, role in members}
    if not patterns or len(patterns) != len(members) or (not terms and len(patterns) < 2):
        raise Error('series_evidence_members', 'Choose distinct prepared roles, or a role and a search term.')
    normalized_terms = {}
    for text in terms:
        term = ' '.join(text.split())
        if not term:
            raise Error('series_evidence_term', 'Enter a nonempty source phrase to find alongside the role.')
        normalized_terms.setdefault(term.casefold(), term)
    term_patterns = {term: mention_pattern((term,)) for term in normalized_terms.values()}
    passages = []
    for volume, document in volumes.documents(store, series, volume_cast.selection(series, numbers)):
        if term_patterns:
            passages.extend(term_passages(volume, document, patterns, term_patterns))
            continue
        for block in document.blocks:
            hits = [(match.start(), match.end(), address, ' '.join(match[0].casefold().split()))
                    for address, pattern in patterns.items()
                    for match in pattern.finditer(block.source)]
            nearest = {}
            for left, right in combinations(sorted(hits), 2):
                first, left_end, left_role, left_name = left
                right_start, end, right_role, right_name = right
                if left_end > right_start or left_role == right_role or left_name == right_name:
                    continue
                pair = tuple(sorted((left_role, right_role)))
                candidate = (right_start - left_end, first, left_end, right_start, end)
                if pair not in nearest or candidate < nearest[pair]:
                    nearest[pair] = candidate
            for pair, (distance, first, left_end, right_start, end) in nearest.items():
                anchor = {'block': block.id, 'start': 0, 'end': len(block.source)}
                passages.append({'cite': f'{volume["number"]}:{block.id}:0:{len(block.source)}',
                                 'source': citation(volume, {block.id: block}, anchor),
                                 'members': list(pair), 'distance': distance,
                                 'mentions': [{'start': first, 'end': left_end},
                                              {'start': right_start, 'end': end}]})
    return {'schema_version': SCHEMA, 'series': series['id'], 'revision': series['revision'], 'mode': mode,
            **({'identity_link': link_id} if link_id is not None else {}),
            **({'terms': list(term_patterns)} if term_patterns else {}),
            'matches': sorted(passages, key=lambda row: row['distance'])}


def link_path(store, series, identifier, *, create=False):
    if not ADDRESS.fullmatch(identifier):
        raise Error('series_link_id', 'Use the exact identity link ID printed by hamr series link.')
    parent = volumes.directory(store, series['id']) / 'cast-links'
    if parent.is_symlink() or parent.is_junction() or (parent.exists() and not parent.is_dir()):
        raise Error('unsafe_path', 'Series links must use a real directory.')
    if create:
        parent.mkdir(mode=0o700, exist_ok=True)
    return parent / f'{identifier}.json'


def link(store, series, mode, addresses, citations, *, extends=None):
    members = list(resolve_members(store, series, mode, addresses))
    previous_evidence = []
    if extends is not None:
        previous, _ = read_link(store, series, mode, extends)
        pins = {item['id']: item['record_sha256'] for item in previous['members']}
        members.extend(resolve_members(store, series, mode, pins, pinned=pins))
        previous_evidence = previous['evidence']
    members.sort(key=lambda item: item[0]['number'])
    if len(members) < 2 or len({volume['number'] for volume, _, _ in members}) != len(members):
        raise Error('series_link_members', 'Choose one role per volume from two or more volumes.')
    if not (addresses or citations):
        raise Error('series_link_witness', 'Add another appearance or an exact source citation to extend a link.')
    witnesses = []
    for value in citations:
        volume_address, _, source_range = value.partition(':')
        parts = [volume_address, *source_range.rsplit(':', 2)]
        if len(parts) != 4 or not all(parts[index].isascii() and parts[index].isdecimal()
                                      and len(parts[index]) <= 9 for index in (0, 2, 3)):
            raise Error('series_link_witness', 'Use VOLUME:BLOCK:START:END for each source citation.')
        number, block, start, end = parts
        witnesses.append((int(number), {'block': block, 'start': int(start), 'end': int(end)}))
    volume_cast.selection(series, [number for number, _ in witnesses])
    sources = edition_blocks(store, series, {number for number, _ in witnesses})
    row = {'schema_version': SCHEMA, 'series_sha256': series['sha256'], 'series_revision': series['revision'],
           'mode': mode, 'basis': 'editorial',
           'members': [{'id': f'{volume["number"]}:{role["id"]}', 'record_sha256': record['sha256']}
                       for volume, record, role in members],
           'evidence': [*previous_evidence, *(citation(*sources[number], anchor) for number, anchor in witnesses)]}
    if extends is not None:
        row['extends'] = extends
    identifier = key(row)
    with store.lock('series-cast'):
        path = link_path(store, series, identifier, create=True)
        if path.exists() or path.is_symlink():
            if volumes.checked_json(path) != row:
                raise Error('series_link_changed', 'The saved series identity link has changed.')
        else:
            writejson(path, row)
    return {'id': identifier, **row}


def read_link(store, series, mode, identifier):
    row = volumes.checked_json(link_path(store, series, identifier))
    if (not isinstance(row, dict) or key(row) != identifier or row.get('schema_version') != SCHEMA
            or row.get('mode') != mode):
        raise Error('series_link_changed', 'Use an identity link for this series and analysis mode.')
    revision = row.get('series_revision')
    if row.get('series_sha256') == series['sha256'] and revision in (None, series['revision']):
        return {'id': identifier, **row}, series['revision']
    # Early links only recorded the manifest digest. Match their prior manifest
    # against the already verified source prefix of the selected revision.
    if revision is None:
        earlier = range(series['revision'] - 1, 0, -1)
    elif type(revision) is int and 0 < revision < series['revision']:
        earlier = (revision,)
    else:
        earlier = ()
    for number in earlier:
        ancestor = volumes.manifest(store, series['id'], number)
        if (ancestor['sha256'] == row.get('series_sha256') and ancestor['title'] == series['title']
                and ancestor['volumes'] == series['volumes'][:len(ancestor['volumes'])]):
            return {'id': identifier, **row}, number
    raise Error('series_link_changed', 'Use a link from this or an earlier revision of the series.')


def cited_biography(volume, blocks, biography):
    evidence = {row['id']: {**row, 'source': citation(volume, blocks, row['source'])}
                for row in biography['evidence']}
    claims = []
    for claim in biography['claims']:
        if not claim['support'] or any(item not in evidence for item in claim['support']):
            raise Error('series_evidence_changed', 'A character claim has lost its source evidence.')
        if any(span.get('evidence') not in claim['support'] for span in claim.get('witnesses', ())):
            raise Error('series_evidence_changed', 'A character claim has a witness outside its cited evidence.')
        for span in claim.get('witnesses', ()):
            source = evidence[span['evidence']]['source']
            if span['block'] != source['block'] or not source['start'] <= span['start'] < span['end'] <= source['end']:
                raise Error('series_evidence_changed', 'A character claim has a witness outside its cited range.')
        claims.append({**claim, 'observed_volume': volume['number'],
                       'witnesses': [{**citation(volume, blocks, span), 'evidence': span['evidence']}
                                     for span in claim.get('witnesses', ())]})
    return {**biography, 'claims': claims, 'evidence': list(evidence.values())}


def casting_claims(appearance):
    from .cast_persona import effective_claims

    return effective_claims(appearance.get('biography', {}))


def register_observations(appearance):
    from .cast_dossier import PITCH

    observations = []
    for cue in appearance.get('voice_descriptions', ()):
        if cue.get('scope') != 'recurring_voice_description':
            continue
        pitches = {PITCH[trait] for trait in cue['traits'] if trait in PITCH}
        if len(pitches) == 1:
            pitch, = pitches
            observations.append({'register': pitch, 'sources': [cue['source']]})
    for claim in casting_claims(appearance):
        pitch = claim.get('source_observation', {}).get('register')
        if (pitch in REGISTER and claim['facet'] == 'speech_behavior'
                and claim['scope'] == 'recurring_habit' and claim['basis'] == 'narrator_assertion'
                and claim['stance'] == 'asserted' and claim['witnesses']):
            observations.append({'register': pitch, 'sources': claim['witnesses']})
    unique = {}
    for observation in observations:
        identifier = key([appearance['id'], observation])
        unique[identifier] = {'id': identifier, **observation}
    return list(unique.values())


def portrayal_observations(appearance, role):
    from .cast_actor import portrayal_claims

    claims = casting_claims(appearance)
    observations = []
    for claim in portrayal_claims(role, claims):
        observation = {field: claim[field] for field in ('facet', 'scope', 'statement')}
        observation.update(claim=claim['id'], sources=claim['witnesses'])
        observations.append({'id': key([appearance['id'], observation]), **observation})
    return observations


def embodiment_observations(appearance, source, evidence):
    observations = {}
    for cue in evidence:
        observation = {'form':cue['value'],'sources':[
            citation(*source,part) for part in (*cue.get('related_sources',()),cue['source'])]}
        identifier = key([appearance['id'],observation])
        observations[identifier] = {'id':identifier, **observation}
    return list(observations.values())


def dossier(store, series, mode, identifier, *, number=None):
    identity, revision = read_link(store, series, mode, identifier)
    pins = {item['id']: item['record_sha256'] for item in identity['members']}
    local_evidence = []
    if number is not None:
        volume_cast.selection(series, (number,))
        pins = {address: checksum for address, checksum in pins.items() if address.startswith(f'{number}:')}
        local_evidence = [item for item in identity['evidence'] if item['volume'] == number]
        if not pins and not local_evidence:
            raise Error('series_link_volume', f'The identity link has no appearance or citation in volume {number}.')
    members = list(resolve_members(store, series, mode, pins, pinned=pins))
    numbers = {number} if number is not None else {volume['number'] for volume, _, _ in members}
    sources = edition_blocks(store, series, numbers)
    appearances = []
    for volume, record, role in members:
        local_number = volume['number']
        local = record['dossiers'].get(role['id'], {})
        row = {'volume': local_number, 'title': volume['title'], 'id': f'{local_number}:{role["id"]}',
               'label': role['label'], 'source_sha256': volume['source_sha256']}
        if biography := local.get('biography'):
            row['biography'] = cited_biography(*sources[local_number], biography)
        if descriptions := local.get('voice_descriptions'):
            row['voice_descriptions'] = [{**description, 'source': citation(*sources[local_number], description['source'])}
                                         for description in descriptions]
        if observations := register_observations(row):
            row['register_observations'] = observations
        if observations := embodiment_observations(row,sources[local_number],local.get('form_evidence',())):
            row['embodiment_observations'] = observations
        if observations := portrayal_observations(row, role['id']):
            row['portrayal_observations'] = observations
        appearances.append(row)
    result = {'schema_version': SCHEMA, 'series': series['id'], 'revision': revision}
    if number is None:
        return {**result, 'identity': identity, 'appearances': appearances}
    volume, blocks = sources[number]
    if any(item['volume_id'] != volume['id'] or item['source_sha256'] != volume['source_sha256']
           for item in local_evidence):
        raise Error('series_evidence_changed', f'An identity citation is unavailable in volume {number}.')
    return {**result, 'identity_link': identifier, 'volume': number, 'appearances': appearances,
            'evidence': [citation(volume, blocks, item) for item in local_evidence]}


def actor_file(store, series, mode, number, choices, registers=(), portrayals=(), embodiments=()):
    """Bind chosen saved voices or reviewed directions in a source-specific cast file."""
    from . import cast_actor, cast_series

    volume_cast.selection(series, [number])
    volume = series['volumes'][number - 1]
    if not (choices or registers or portrayals or embodiments):
        background = linked_background(store, series, mode, number)
        if not background:
            raise Error('series_actor_choice', 'Prepare and link character appearances with background, or choose a saved actor or reviewed observation.')
        return {'schema_version': 1, 'source_sha256': volume['source_sha256'],
                'roles': {}, 'series_background': background}
    selected = {}
    for choice in choices:
        identifier, separator, job_id = choice.partition('=')
        if not separator or not job_id:
            raise Error('series_actor_choice', 'Use LINK_ID=JOB for each saved actor.')
        identity, _ = read_link(store, series, mode, identifier)
        job = store.get(job_id)
        pins = {item['id']: item['record_sha256'] for item in identity['members']}
        appearances = list(resolve_members(store, series, mode, pins, pinned=pins))
        target = next((role for source, _, role in appearances if source['number'] == number), None)
        origin = next((role for source, _, role in appearances
                       if source['source_sha256'] == job['document']['source_sha256']), None)
        if target is None or origin is None:
            raise Error('series_actor_choice', 'The target volume and saved job must both belong to the identity link.')
        if target['id'] in selected:
            raise Error('series_actor_choice', 'Choose one actor reference for each destination role.')
        selected[target['id']] = (job, origin['id'])
    directions = {}
    provenance = {}
    for role, identifier, observation in chosen_observations(store, series, mode, number, registers, 'register'):
        if role in directions or role in selected:
            raise Error('series_register_choice', 'Choose one register observation or saved actor for each role.')
        directions[role] = {'brief': f'Use a {observation["register"]}-pitched speaking voice.'}
        provenance[role] = {'link': identifier, 'observation': observation['id']}
    embodied = {}
    for role, identifier, observation in chosen_observations(store,series,mode,number,embodiments,'embodiment'):
        if role in embodied or role in selected:
            raise Error('series_embodiment_choice','Choose one form observation or saved actor for each role.')
        embodied[role] = {'link':identifier,'observation':observation['id'],'form':observation['form']}
    portrayed = {}
    for role, identifier, observation in chosen_observations(store, series, mode, number, portrayals, 'portrayal'):
        if role in selected:
            raise Error('series_portrayal_choice', 'A saved actor already fixes the reference for that role.')
        cards = portrayed.setdefault(role, [])
        if len(cards) >= cast_actor.MAX_SERIES_PORTRAYAL or any(card['observation'] == observation['id'] for card in cards):
            raise Error('series_portrayal_choice', 'Choose up to two different portrayal observations per role.')
        cards.append({'link': identifier, 'observation': observation['id'],
                      **{field: observation[field] for field in ('facet', 'scope', 'statement')}})
    with store.lock('series-cast'):
        roles = {role: {'voice': cast_series.pin(store, job, origin)}
                 for role, (job, origin) in selected.items()}
    return {'schema_version': 1, 'source_sha256': volume['source_sha256'], 'roles': {**roles, **directions},
            **({'series_register': provenance} if provenance else {}),
            **({'series_embodiment': embodied} if embodied else {}),
            **({'series_portrayal': portrayed} if portrayed else {})}


def linked_background(store, series, mode, number):
    """Carry cited character material through already confirmed identity links."""
    parent = volumes.directory(store, series['id']) / 'cast-links'
    if not parent.exists():
        return {}
    volumes.owned_folder(parent.parent, parent.name)
    background, identities = {}, {}
    for path in sorted(parent.glob('*.json')):
        identity = volumes.checked_json(path)
        if identity.get('mode') != mode or not any(
                row['id'].startswith(f'{number}:') for row in identity['members']):
            continue
        linked = dossier(store, series, mode, path.stem)
        target, = [row for row in linked['appearances'] if row['volume'] == number]
        role = target['id'].partition(':')[2]
        known = identities.setdefault(role, {})
        for row in linked['appearances']:
            previous = known.setdefault(row['volume'], row['id'])
            if previous != row['id']:
                raise Error('series_background_identity', 'Resolve conflicting identity links before importing character background.')
            if row['volume'] == number or not row.get('biography', {}).get('claims'):
                continue
            biography = row['biography']
            claims = [claim for claim in casting_claims(row) if claim.get('role') == row['id'].partition(':')[2]]
            if not claims:
                continue
            claimed = {claim['id'] for claim in claims}
            supported = {item for claim in claims for item in claim['support']}
            biography = {**({'persona_revision':biography['persona_revision']} if 'persona_revision' in biography else {}),
                         'claims':claims, 'evidence':[item for item in biography['evidence'] if item['id'] in supported],
                         'sections':[item for item in biography.get('sections', ()) if set(item['claims']) <= claimed]}
            if scene := claimed.intersection(row['biography'].get('scene_voice_claims', ())):
                biography['scene_voice_claims'] = sorted(scene)
            card = {'link': path.stem, 'appearance': row['id'],
                    'source_sha256': row['source_sha256'], 'biography': biography}
            cards = background.setdefault(role, [])
            if not any(item['appearance'] == row['id'] and item['biography'] == biography for item in cards):
                cards.append({**card, 'sha256': key(card)})
    return background


def chosen_observations(store, series, mode, number, choices, kind):
    by_link = {}
    for choice in choices:
        identifier, separator, observation_id = choice.partition('=')
        if not separator or not ADDRESS.fullmatch(observation_id):
            raise Error(f'series_{kind}_choice', 'Use LINK_ID=OBSERVATION_ID from hamr series dossier.')
        if identifier not in by_link:
            by_link[identifier] = dossier(store, series, mode, identifier)['appearances']
        appearances = by_link[identifier]
        target = next((row for row in appearances if row['volume'] == number), None)
        source, observation = next(((row,item) for row in appearances
                                    if kind == 'register' or row['volume'] != number
                                    for item in row.get(f'{kind}_observations', ()) if item['id'] == observation_id),
                                   (None,None))
        if target is None or observation is None:
            raise Error(f'series_{kind}_choice', f'Choose a linked destination role and a verified {kind} observation.')
        if kind=='embodiment':
            if observation['form']=='human':
                raise Error('series_embodiment_choice','Choose an observation with a supported fantasy form.')
            if any(item['form']!=observation['form'] for row in (source,target)
                   for item in row.get('embodiment_observations', ())):
                raise Error('series_embodiment_conflict','The source and destination must support a compatible form.')
        yield target['id'].partition(':')[2], identifier, observation
