"""Carry a creative casting concept into an optional reference-voice instruction."""
import re
import unicodedata

from .core import Error, key


REVISION = 1
TEMPLATE = 'Speak with the presence of {archetype}. Convey {qualities}.'
FORM_TEMPLATE = 'Speak as {form}. '
PHYSICAL_REVISION = 2
PHYSICAL_TEMPLATE = 'Physical casting frame: {statements} '
PHYSICAL_LIMIT = 2
DESCRIPTIVE_ROLE = re.compile(r'^(?:the|an?)\s+[^.!?;:\n]+$', re.I)
GENERIC_ROLES = {'the man', 'a man', 'the woman', 'a woman', 'the person', 'a person',
                 'the boy', 'a boy', 'the girl', 'a girl', 'the voice', 'a voice'}


def phrase(value, limit):
    if (not isinstance(value, str) or not value.strip() or len(value) > limit
            or any(unicodedata.category(c) in ('Cc', 'Cf') and not c.isspace() for c in value)):
        raise Error('cast_character_frame', 'The creative character frame is incomplete or malformed.')
    result = ' '.join(value.split()).rstrip('. ')
    if not result:
        raise Error('cast_character_frame', 'The creative character frame is incomplete or malformed.')
    return result


def physical_context(facts, label):
    """Carry complete typed body descriptions without a closed species vocabulary."""
    subject = rf'(?:{re.escape(label)}|he|she|they|it)'
    primary = re.compile(rf'^{subject}\s+(?:is|was|are|were)\s+an?\b', re.I)
    descriptions = {}
    for identifier, row in (facts or {}).items():
        if (row.get('facet') != 'embodiment' or row.get('scope') not in ('identity', 'recurring_habit')
                or row.get('stance') not in ('asserted', 'claimed', 'inferred')):
            continue
        # The accepted claim contract permits 260 characters. Preserve a whole
        # statement, including a form unfamiliar to either HAMR or its model.
        phrase(row.get('statement'), 260)
        statement = ' '.join(row['statement'].split())
        if not statement.endswith(('.', '!', '?', '…')):
            statement += '.'
        marker = statement.casefold()
        if marker not in descriptions:
            descriptions[marker] = {'statement': statement, 'claims': [], 'observations': []}
        item = descriptions[marker]
        item['claims'].append(identifier)
        item['observations'].append({name: row[name] for name in ('scope', 'basis', 'stance')})
    # Prefer a complete description of what the character is over cosmetic
    # details. This ranks grammatical shape, not a list of known creatures.
    ordered = sorted(descriptions.values(), key=lambda row: (
        not bool(primary.search(row['statement'])),
        not any(item['scope'] == 'identity' for item in row['observations'])))
    if not ordered:
        return None
    return {'statements': ordered[:PHYSICAL_LIMIT],
            'omitted_claims': [identifier for row in ordered[PHYSICAL_LIMIT:] for identifier in row['claims']]}


def compile_frame(creative, *, form=None, label='', durable_facts=None):
    """Use the generated concept directly; do not invent another actor biography."""
    if not creative or creative.get('status') != 'ready':
        return None
    concept = creative.get('concept', {})
    archetype = phrase(concept.get('archetype'), 100)
    qualities = concept.get('defining_qualities')
    if not isinstance(qualities, list) or not 1 <= len(qualities) <= 4:
        raise Error('cast_character_frame', 'The creative character frame needs defining qualities.')
    # Preserve the complete labels. The small model has already distilled them;
    # silently cutting a phrase can remove precisely the quality being cast.
    chosen = [phrase(value, 100) for value in qualities[:2]]
    frame = {'revision': REVISION, 'archetype': archetype, 'qualities': chosen,
             'recipe_sha256': key([REVISION, TEMPLATE, FORM_TEMPLATE])}
    instruction = TEMPLATE.format(archetype=archetype, qualities=' and '.join(chosen))
    if form:
        form = phrase(form, 80).replace('-', ' ')
        description = ('an ' if form[:1].casefold() in 'aeiou' else 'a ') + form
        frame['form'] = {'value': form, 'basis': 'established_embodiment'}
    elif (isinstance(label, str) and len(label) <= 80 and DESCRIPTIVE_ROLE.fullmatch(label.strip())
          and label.strip().casefold() not in GENERIC_ROLES):
        # An open descriptive label can carry an unfamiliar fantastic form too.
        # It is an artistic frame, not a newly asserted source-dossier claim.
        description = phrase(label, 80)
        frame['form'] = {'value': description, 'basis': 'descriptive_role'}
    else:
        description = None
    if description:
        instruction = FORM_TEMPLATE.format(form=description) + instruction
    elif physical := physical_context(durable_facts, label):
        frame.update(revision=PHYSICAL_REVISION, physical_context=physical,
                     recipe_sha256=key([REVISION, TEMPLATE, FORM_TEMPLATE, PHYSICAL_REVISION,
                                        PHYSICAL_TEMPLATE, PHYSICAL_LIMIT]))
        instruction = PHYSICAL_TEMPLATE.format(
            statements=' '.join(row['statement'] for row in physical['statements'])) + instruction
    if len(instruction) > (1100 if 'physical_context' in frame else 500):
        # This is HAMR's candidate instruction budget, not a Breeze model limit.
        raise Error('cast_character_frame', 'The creative character frame exceeds its instruction budget.')
    return {**frame, 'instruction': instruction}


def apply(proposal, role, *, durable_facts=None, distillation=None):
    """Opt in for an audition; retain locked acoustics and the ordinary clone path."""
    if role.get('voice') or proposal.get('status') != 'proposed':
        return proposal
    frame = compile_frame(proposal.get('creative_casting'),
                          form=proposal.get('embodiment', {}).get('name'), label=role.get('label', ''),
                          durable_facts=durable_facts)
    if frame is None:
        return proposal
    from .backend import validate_request
    from .cast_reference import SCRIPT

    direction = frame['instruction'] + ' ' + proposal['reference_direction']
    # The speech guard applies to the complete UTF-8 instruction, not just
    # this compiler's frame. Hold oversized directions before loading speech
    # weights; never silently cut the body, personality or acoustic cues.
    try:
        validate_request(SCRIPT, instruction=direction)
    except Error as error:
        if error.code != 'speech_input_limit':
            raise
        from .cast_frame_distillation import material, read

        saved = read(material(proposal, role, frame), distillation)
        if saved is None:
            raise
        if saved['status'] == 'needs_review':
            return {**proposal, 'status': 'needs_review', 'reason': 'character_frame_distillation',
                    'reference_character_frame': frame}
        frame = {**frame, 'uncompressed_instruction': frame['instruction'],
                 'instruction': saved['direction'], 'distillation': saved}
        direction = frame['instruction'] + ' ' + proposal['reference_direction']
        validate_request(SCRIPT, instruction=direction)
    return {**proposal, 'reference_character_frame': frame,
            'input_sha256': key([proposal['input_sha256'], 'character_frame', frame]),
            'reference_direction': direction}
