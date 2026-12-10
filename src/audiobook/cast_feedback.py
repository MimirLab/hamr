"""Keep the meaning of an explicit rejected-actor review attached to model requests."""

from .core import Error, key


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
HISTORY = (
    'Read history as earlier reviews and recast requests, keeping their recorded origins, choices and comments. '
    'Retain compatible requested qualities unless newer feedback explicitly changes them. '
    'Rejecting a recording or its accent does not erase a preference for its temperament, '
    'pitch, softness or clarity. A selected audition is not an endorsement of every quality. '
    'A tie is not an acceptance; interpret its comment and recorded context. '
    'The current comment is the latest replacement request. Listener reviews guide artistic '
    'casting; they are not printed biography or evidence for assigning dialogue.'
)


def review_history(role, *groups):
    """Bind role-scoped reviews without dropping older preferences or their origin."""
    selected = {}
    for rows in groups:
        if not isinstance(rows,(list,tuple)):
            raise Error('cast_operation','Casting feedback history must be a list of saved reviews.')
        for row in rows:
            if (not isinstance(row,dict) or row.get('role')!=role
                    or not isinstance(row.get('id'),str) or not 1<=len(row['id'])<=256
                    or row.get('area') not in ('biography','direction','voice')
                    or not isinstance(row.get('comment'),str) or len(row['comment'])>1800
                    or not row['comment'].strip() and not row.get('choice')):
                raise Error('cast_operation','Casting feedback history must retain its review ID, role, area and comment.')
            item = {name:row[name] for name in ('id','role','area','comment')}
            for field in ('reference_sha256','source_binding'):
                value = row.get(field)
                if value is not None and (not isinstance(value,str) or len(value)!=64
                        or any(c not in '0123456789abcdef' for c in value)):
                    raise Error('cast_operation','Casting feedback history has an invalid recording or source binding.')
                item[field] = value
            for field in ('origin','choice'):
                if field in row:
                    value = row[field]
                    if value is not None and (not isinstance(value,str) or not 1<=len(value)<=120
                            or field=='choice' and value not in (*'ABCDEFGH','tie','accept','reject','neither')):
                        raise Error('cast_operation','Casting feedback history has invalid review context.')
                    item[field] = value
            if item['source_binding'] is None:
                item['source_binding'] = key(row)
            # A newer read of an edited review replaces that event in this
            # request. Earlier requests and their stored histories stay intact.
            if selected.get(item['id'])!=item:
                selected.pop(item['id'],None)
                selected[item['id']] = item
    result = list(selected.values())
    if len(result)>64 or sum(len(row['comment'].encode('utf-8')) for row in result)>16384:
        raise Error('cast_operation','Casting feedback history exceeds this bounded request; no reviews were discarded.')
    return result


def rejected_actor(comment, *, history=()):
    # Include the exact interpretation in the projection's input binding. Legacy
    # scopes lack the decision marker and retain their original prompts and keys.
    from .cast_missing_accent import requested_missing_accent
    from .cast_rejected_accent import REVISION

    result = {'about':'previous_actor','decision':'rejected','comment':comment,'interpretation':REJECTION,
              'accent_validation_revision':REVISION}
    if history:
        result.update(history=list(history),history_interpretation=HISTORY)
    if direction := requested_missing_accent(result):
        result['requested_pronunciation'] = direction
        result['interpretation'] += ' ' + REQUESTED_PRONUNCIATION
    return result


def guidance(prompt,state):
    if state.get('casting_feedback',{}).get('decision')=='rejected':
        return (prompt+' '+REJECTION+(' '+REQUESTED_PRONUNCIATION
                                     if state['casting_feedback'].get('requested_pronunciation') else '')
                +(' '+HISTORY if state['casting_feedback'].get('history') else ''))
    return prompt
