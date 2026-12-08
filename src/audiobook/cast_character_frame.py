"""Carry a creative casting concept into an optional reference-voice instruction."""
import re
import unicodedata

from .core import Error, key


REVISION = 1
TEMPLATE = 'Speak with the presence of {archetype}. Convey {qualities}.'
FORM_TEMPLATE = 'Speak as {form}. '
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


def compile_frame(creative, *, form=None, label=''):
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
    if len(instruction) > 500:
        # This is HAMR's candidate instruction budget, not a Breeze model limit.
        raise Error('cast_character_frame', 'The creative character frame exceeds its instruction budget.')
    return {**frame, 'instruction': instruction}


def apply(proposal, role):
    """Opt in for an audition; retain locked acoustics and the ordinary clone path."""
    if role.get('voice') or proposal.get('status') != 'proposed':
        return proposal
    frame = compile_frame(proposal.get('creative_casting'),
                          form=proposal.get('embodiment', {}).get('name'), label=role.get('label', ''))
    if frame is None:
        return proposal
    return {**proposal, 'reference_character_frame': frame,
            'input_sha256': key([proposal['input_sha256'], 'character_frame', frame]),
            'reference_direction': frame['instruction'] + ' ' + proposal['reference_direction']}
