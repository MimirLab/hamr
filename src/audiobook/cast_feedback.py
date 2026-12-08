"""Keep the meaning of an explicit rejected-actor review attached to model requests."""


REJECTION = (
    'The listener rejected the previous actor. Interpret casting_feedback.comment as a complaint '
    'or a request for correction. A bare label such as UK or old names an unwanted quality in '
    'that rejected actor. Apply any explicitly requested replacement qualities and infer the '
    'remaining choices from the character material. Preserve the character\'s other defining '
    'traits and explicit casting constraints.'
)


def rejected_actor(comment):
    # Include the exact interpretation in the projection's input binding. Legacy
    # scopes lack the decision marker and retain their original prompts and keys.
    return {'about':'previous_actor','decision':'rejected','comment':comment,'interpretation':REJECTION}


def guidance(prompt,state):
    if state.get('casting_feedback',{}).get('decision')=='rejected':
        return prompt+' '+REJECTION
    return prompt
