"""Keep the meaning of an explicit rejected-actor review attached to model requests."""


REJECTION = (
    'The listener rejected the previous actor. Interpret casting_feedback.comment as a complaint '
    'or a request for correction. A bare label such as UK or old names an unwanted quality in '
    'that rejected actor. Apply any explicitly requested replacement qualities and infer the '
    'remaining choices from the character material. Preserve the character\'s other defining '
    'traits and explicit casting constraints.'
)
REQUESTED_PRONUNCIATION = (
    'When requested_pronunciation is supplied, it '
    'preserves an accent the listener says was missing; supply that desired quality rather '
    'than treating its absence in the rejected take as an instruction to omit it.'
)


def rejected_actor(comment):
    # Include the exact interpretation in the projection's input binding. Legacy
    # scopes lack the decision marker and retain their original prompts and keys.
    from .cast_missing_accent import requested_missing_accent
    from .cast_rejected_accent import REVISION

    result = {'about':'previous_actor','decision':'rejected','comment':comment,'interpretation':REJECTION,
              'accent_validation_revision':REVISION}
    if direction := requested_missing_accent(result):
        result['requested_pronunciation'] = direction
        result['interpretation'] += ' ' + REQUESTED_PRONUNCIATION
    return result


def guidance(prompt,state):
    if state.get('casting_feedback',{}).get('decision')=='rejected':
        return prompt+' '+REJECTION+(' '+REQUESTED_PRONUNCIATION
                                    if state['casting_feedback'].get('requested_pronunciation') else '')
    return prompt
