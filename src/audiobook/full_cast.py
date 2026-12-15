"""Source-owned characters and request boundaries for a book's cast."""

import re
from functools import cached_property

from . import electronic_treatment
from .core import Error, digest, key, loadjson
from .source_projection import SpanProjection, piece_spans, reading_parts


REVISION = 'full-cast-3'
NARRATOR = 'narrator'
PLAYBACK_FIELDS = {'voice', electronic_treatment.FIELD}


def authored_ownership(source, locator):
    if owner := locator.get('speech_owner'):
        yield {'start':0,'end':len(source),**owner}
    for span in locator.get('inline_semantics',[]):
        if span['kind']=='speech_owner':
            yield {**span,'start':span['source_start'],'end':span['source_end']}


def effective_voice(job, unit):
    """Use the immutable job binding at every synthesis and checking entry point."""
    if 'cast' not in unit:
        return job.get('voice')
    speaker = unit['cast']['speaker']
    if speaker == NARRATOR:
        return job['voice']
    try:
        return job['cast_voices'][speaker]
    except KeyError as error:
        if job.get('cast_voice_selections',{}).get(speaker)==NARRATOR:
            return job['voice']
        raise Error('cast_voice_missing', f'The saved cast has no voice for {speaker} at {unit["id"]}.',
                    'Restore the pinned reference or apply a cast assignment with hamr repair.') from error


def voice_identity(voice):
    """The conditioning bytes and transcript determine acoustically reusable audio."""
    if voice is None:
        return None
    return {'reference_sha256':voice['reference_sha256'], 'transcript':voice['transcript']}


def selected_role_voice(policy, identifier):
    role = policy.get('roles',{}).get(identifier) if isinstance(policy,dict) else None
    return role if isinstance(role,str) else role.get('voice') if isinstance(role,dict) else None


def saved_voice_palette(palette):
    from .cast import PREFIX
    from .cast_series import PREFIX as SERIES

    if not palette:
        return palette
    return [voice for voice in palette if not voice.startswith((PREFIX,SERIES))] or None


def requires_direct_selection(policy, identifier, selector, binding=None):
    from .cast import PREFIX
    from .cast_series import PREFIX as SERIES

    explicit = bool(selector and selector!=NARRATOR and
                    (selector.startswith((PREFIX,SERIES)) or binding and
                     (binding.get('character') or binding.get('origin') in ('clone','series_actor'))))
    return explicit and selected_role_voice(policy,identifier)!=selector


def bind(store, job, *, preserve_choices=False):
    """Pin references once while retaining earlier bindings across resume."""
    from .cast import resolve_voice
    from .cast_reference import actor_report, automatic

    cast = job['plan'].get('full_cast')
    if not cast:
        return
    bindings = job.setdefault('cast_voices', {})
    selected = job.setdefault('cast_voice_selections', {})
    policy = job['plan'].get('policy',{}).get('full_cast',{})
    pinned = []
    actor_bindings = {}
    narrated = []
    changed = False
    for role in cast['roles']:
        identifier, voice = role['id'], role.get('voice')
        if identifier == NARRATOR or voice is None:
            continue
        if (preserve_choices and identifier in selected and not
                requires_direct_selection(policy,identifier,selected[identifier],bindings.get(identifier))):
            voice = selected[identifier]
            pinned.append(identifier)
        if requires_direct_selection(policy,identifier,voice):
            voice = selected_role_voice(policy,identifier) or NARRATOR
        changed |= voice!=role['voice']
        role['voice'] = voice
        actor = job.get('actor_references',{}).get(identifier) if automatic(job,identifier) else None
        if actor:
            actor_bindings[identifier] = actor_report(actor)
            if actor['status']=='verified':
                bindings[identifier] = actor['voice']
                selected[identifier] = voice
                continue
        if voice == NARRATOR:
            bindings[identifier] = job.get('voice')
            selected[identifier] = voice
            narrated.append(identifier)
            continue
        binding = bindings.get(identifier)
        if binding is None or selected.get(identifier)!=voice or binding.get('origin') in ('book_actor','series_actor'):
            binding = resolve_voice(store,voice)
        if requires_direct_selection(policy,identifier,voice,binding):
            voice = role['voice'] = NARRATOR
            binding = job.get('voice')
            narrated.append(identifier)
            changed = True
        if bindings.get(identifier)!=binding or selected.get(identifier)!=voice:
            bindings[identifier] = binding
            selected[identifier] = voice
        if binding and binding.get('origin')=='series_actor':
            actor_bindings[identifier] = {'status':'series_locked','name':binding['name'],
                'reference_sha256':binding['reference_sha256'],'continuity':binding['continuity']}
    previous = cast.pop('actor_bindings',{})
    if actor_bindings:
        cast['actor_bindings'] = actor_bindings
    changed |= actor_bindings != previous
    if allocation:=cast.get('voice_allocation'):
        from .cast_allocator import shared_voices

        selectors = {role['id']:role['voice'] for role in cast['roles']
                     if role['id']!=NARRATOR and role.get('voice') is not None}
        fingerprints = {role:key(voice_identity(bindings[role])) for role in selectors if bindings.get(role)}
        clashes = shared_voices(selectors,cast['dossiers'],fingerprints)
        basis = 'pinned_conditioning' if len(fingerprints)==len(selectors) else 'partial_conditioning'
        actual = {**allocation,'pinned':sorted(set(allocation['pinned'])|set(pinned)),
                  'collision_basis':basis,
                  'shared_neighbor_voices':clashes}
        actual.pop('narrated_roles',None)
        if narrated:
            actual['narrated_roles'] = sorted(narrated)
        if actual!=allocation:
            cast['voice_allocation'] = actual
            changed = True
    if changed:
        job['plan']['plan_sha256'] = key({name:value for name,value in job['plan'].items()
                                         if name!='plan_sha256'})
    return changed


def export_assignments(job):
    """Export an editable recipe rather than the inspection/report envelope."""
    from .cast_reference import automatic, proposed

    config = job['plan']['policy'].get('full_cast',{})
    result = dict(config) if isinstance(config,dict) else {}
    prior = result.get('roles',{})
    roles = {}
    for role in job['plan']['full_cast']['roles']:
        identifier = role['id']
        if identifier==NARRATOR:
            continue
        fields = {field:role[field] for field in ('label','voice','brief',electronic_treatment.FIELD) if field in role}
        if (requires_direct_selection(config,identifier,fields.get('voice'),job.get('cast_voices',{}).get(identifier))
                or automatic(job,identifier) and (fields.get('voice')==NARRATOR or proposed(job,identifier)
                                           or identifier in job.get('actor_references',{}))):
            fields.pop('voice',None)
        saved = prior.get(identifier,{})
        if isinstance(saved,dict) and 'displayed_spans' in saved:
            fields['displayed_spans'] = saved['displayed_spans']
        roles[identifier] = fields
    for identifier in result.get('role_merges',{}):
        if identifier in prior:
            roles[identifier] = prior[identifier]
    result.update(schema_version=1,source_sha256=job['document']['source_sha256'],roles=roles)
    return result


def playback_changes(job, proposed):
    """Recognize voice and treatment edits that leave the approved reading intact."""
    plan = job['plan']
    if not plan.get('full_cast') or not isinstance(proposed,dict):
        return {}
    saved = plan['policy']['full_cast']
    if saved is True:
        saved = {}
    if not isinstance(saved,dict):
        return {}
    configured = {r['id'] for r in plan['full_cast']['roles'] if r['id']!=NARRATOR}

    def fields(settings):
        return {'voice':settings} if isinstance(settings,str) else settings

    for prior in (saved,export_assignments(job)):
        if {k:v for k,v in prior.items() if k!='roles'}!={k:v for k,v in proposed.items() if k!='roles'}:
            continue
        before,after = prior.get('roles',{}),proposed.get('roles',{})
        if not isinstance(after,dict):
            return {}
        changes = {}
        for role in before.keys()|after.keys():
            old,new = fields(before.get(role,{})),fields(after.get(role,{}))
            if not isinstance(old,dict) or not isinstance(new,dict):
                break
            if old==new:
                continue
            if ({k:v for k,v in old.items() if k not in PLAYBACK_FIELDS}!={
                    k:v for k,v in new.items() if k not in PLAYBACK_FIELDS} or role not in configured):
                break
            update = {}
            if old.get('voice')!=new.get('voice'):
                voice = new.get('voice')
                if not isinstance(voice,str) or not voice.strip():
                    break
                update['voice'] = voice
            effect = electronic_treatment.FIELD
            if effect in old or effect in new:
                if 'displayed_spans' not in new:
                    break
                checked = electronic_treatment.checked_recipe(new[effect]) if effect in new else None
                if old.get(effect)!=checked:
                    update[effect] = checked
            if update:
                changes[role] = update
        else:
            complex_roles = {unit.get('cast',{}).get('speaker') for unit in plan['utterances']
                             if unit.get('performance') or unit.get('reaction')}
            complex_roles.update(row['unit']['cast']['speaker'] for row in job.get('reaction_omissions',())
                                 if not row.get('restored') and row.get('unit',{}).get('cast'))
            if not any('voice' in changes.get(role,{}) for role in complex_roles):
                return changes
    return {}


def change_playback(store, job, changes):
    """Apply playback changes to existing cast roles without rebuilding attribution."""
    cast = job['plan']['full_cast']
    policies = job['plan']['policy']
    if policies['full_cast'] is True:
        policies['full_cast'] = {}
    policy = policies['full_cast']
    selectors = policy.setdefault('roles',{})
    effect = electronic_treatment.FIELD
    effects = {}
    for role in cast['roles']:
        identifier = role['id']
        if not (update := changes.get(identifier)):
            continue
        previous = selectors.get(identifier,{})
        settings = selectors[identifier] = {**(previous if isinstance(previous,dict) else {}),**update}
        role.update(update)
        if effect in update:
            effects[identifier] = update[effect]
            if update[effect] is None:
                settings.pop(effect)
                role.pop(effect)
    for unit in job['plan']['utterances']:
        planned = unit.get('cast',{})
        if planned.get('speaker') in effects:
            if recipe := effects[planned['speaker']]:
                planned[effect] = recipe
            else:
                planned.pop(effect,None)
    if any('voice' in update for update in changes.values()):
        bind(store,job)


class Analysis:
    def __init__(self, document, config, *, identity=None, identity_revision=None,
                 source_voice_fit=0, shared_speech=False, defer_role_merges=False,
                 name_actor_forms=False, conflict_trial=None):
        if config is True:
            config = {}
        if not isinstance(config, dict):
            raise Error('cast_policy', 'Full-cast settings must be a JSON object.')
        if 'review_sha256' in config or 'display_review' in config:
            raise Error('cast_display_review','Export the saved display review and repair its original job.')
        if config.get('source_sha256', document.source_sha256) != document.source_sha256:
            raise Error('cast_source_changed', 'The cast file belongs to different source bytes.')
        from .dialogue_identity import REVISION as identity_current
        from .text_source import project_apparatus, project_chapters, project_illustrations

        revision = identity_revision if identity_revision is not None else identity_current
        if revision>=462:
            document = project_chapters(document,words=revision>=467)
        if revision>=463:
            document = project_apparatus(document,layout=revision==465 or revision>=467)
        if revision>=68:
            document = project_illustrations(document)
        self.document = document
        self.config = config
        self.name_actor_forms = name_actor_forms
        self.series_portrayal = {}
        self.series_embodiment = {}
        from .cast_actor import background_inputs

        self.series_background = background_inputs(config)
        if 'series_portrayal' in config:
            from .cast_actor import series_inputs

            self.series_portrayal = series_inputs(config)
        if 'series_embodiment' in config:
            from .cast_embodiment import series_forms

            self.series_embodiment = series_forms(config)
        self.source_voice_fit = source_voice_fit
        self.shared_speech = shared_speech
        self.roles = {NARRATOR:{'id':NARRATOR, 'label':'Narrator', 'voice':None}}
        self.roles.update({role['id']:dict(role) for role in document.metadata.get('authored_speakers', [])})
        if shared_speech:
            for block in document.blocks:
                for span in authored_ownership(block.source,block.locator):
                    for member in span.get('joint_members',()):
                        self.roles.setdefault(member['id'],dict(member))
        self.manual = {}
        self.displayed_roles = {}
        self.displayed = {}
        self.unquoted = {}
        self.role_redirects = {}
        self.fallbacks = []
        self.projected = {}
        self.reaction_stops = {}
        self.instruction_ranges = {}
        from .performance import CONTEXT_VERSION, RULES_FILE, attribution_rules
        self.performance_registry = loadjson(RULES_FILE)
        self.reporting_rules = attribution_rules(self.performance_registry,CONTEXT_VERSION,{})
        self.blocks = {block.id:block for block in document.blocks}
        self.block_order = {block:index for index,block in enumerate(self.blocks)}
        supplied = config.get('roles', {})
        if not isinstance(supplied, dict):
            raise Error('cast_roles', 'Cast roles must map role IDs to voice or role settings.')
        for identifier, settings in supplied.items():
            if isinstance(settings, str):
                settings = {'voice':settings}
            if not isinstance(identifier, str) or not identifier or not isinstance(settings, dict):
                raise Error('cast_roles', 'Each role needs a nonempty ID and settings object.')
            effect = electronic_treatment.FIELD
            if settings.keys() - {'label','voice','brief','displayed_spans',effect}:
                raise Error('cast_roles', f'Unknown role settings for {identifier}.')
            roster = self.displayed_roles if 'displayed_spans' in settings else self.roles
            role = roster.setdefault(identifier, {'id':identifier, 'label':identifier})
            for field, value in settings.items():
                if field=='displayed_spans':
                    continue
                if field==effect:
                    if 'displayed_spans' not in settings:
                        raise Error('cast_electronic_effect', 'Electronic treatment requires a displayed speech role.')
                    role[field] = electronic_treatment.checked_recipe(value)
                    continue
                if not isinstance(value, str) or not value.strip():
                    raise Error('cast_roles', f'{identifier} needs nonempty text for {field}.')
                role[field] = value
        spans = config.get('spans', [])
        if not isinstance(spans, list):
            raise Error('cast_spans', 'Manual cast spans must be a JSON array.')
        reviewed = []
        for span in spans:
            if isinstance(span,dict) and span.get('reviewed') is True:
                reviewed.append(span)
            else:
                self.add_manual(span)
        if reviewed and 'source_sha256' not in config:
            raise Error('cast_reviewed_source', 'Reviewed cast spans need the exact edition source checksum.')
        from .dialogue_analysis import discover
        from .cast_analysis import identity_results
        if identity is None:
            identity = identity_results(self.config.get('analysis'),document.source_sha256)
        merges = config.get('role_merges')
        saved_merge_roles = ()
        if isinstance(merges,dict):
            saved_merge_roles = (*merges,*(role for role in merges.values() if isinstance(role,str)))
        self.discovery = discover(document,self.roles,self.reporting_rules,identity,
                                  identity_revision=identity_revision,shared_speech=shared_speech,
                                  source_bound_roles=bool(supplied.keys()-self.displayed_roles.keys())
                                  and 'source_sha256' in config,saved_merge_roles=saved_merge_roles,
                                  reviewed_roles={span['speaker'] for span in reviewed
                                                  if isinstance(span.get('speaker'),str)})
        self.ambiguous_reports = {}
        if self.discovery['identity_revision']>=19:
            for fragment in self.discovery['quotation_fragments']:
                if fragment.get('ambiguous_name') and fragment['speaker'] is None:
                    for part in fragment['parts']:
                        self.ambiguous_reports.setdefault(part['block'], []).append(part)
        self.roles = self.discovery['roles']
        self.enhanced = None
        if config.get('analysis') is not None:
            from .cast_analysis import apply
            self.enhanced = apply(self, conflict_trial=conflict_trial)
        if self.discovery['identity_revision']>=432:
            from .dialogue_declared_names import apply as apply_declared_names

            apply_declared_names(self,saved_merge_roles)
        # Binding a reviewed line must not invalidate the automatic decision for
        # the rest of its quotation or change the roles available to discovery.
        source_aliases = self.discovery.get('source_role_aliases',{})
        for span in reviewed:
            speaker = span.get('speaker')
            if isinstance(speaker,str) and speaker not in self.roles and (owner:=source_aliases.get(speaker)):
                span = {**span,'speaker':owner}
            self.add_manual(span)
        self.capture_reported_names()
        if not defer_role_merges:
            self.apply_role_merges()
        self.narrated_actions = {}
        for fragment in self.discovery['quotation_fragments']:
            for part in fragment.get('narrated_actions',()):
                span = {'start':part['start'],'end':part['end'],'speaker':NARRATOR,'basis':'narrated_action',
                        'action_turn':fragment['turn'] or fragment['id'],
                        'action_actor':fragment['speaker'],
                        'reported_turns':[fragment['turn']] if fragment['turn'] else []}
                self.narrated_actions.setdefault(part['block'],[]).append(span)
        self.spoken_forms = {row['turn'] or row['id']:row['spoken_form']
                             for row in self.discovery['quotation_fragments'] if 'spoken_form' in row}
        if self.displayed_roles:
            self.add_displayed(supplied)
        if self.discovery['identity_revision']>=464:
            from .dialogue_self_report import explicit_readings

            for event in explicit_readings(self):
                self.unquoted.setdefault(event['block'],[]).append(event)
        from .cast import characters

        palette = config.get('palette')
        if palette is None:
            palette = [] if self.source_voice_fit>=6 else ['cast:' + row['id'] for row in characters()]
        if not isinstance(palette, list) or not all(isinstance(v, str) and v for v in palette):
            raise Error('cast_palette', 'Supply an array of saved or built-in voice IDs.')
        if self.source_voice_fit>=6:
            direct = self.discovery['identity_revision']>=17
            palette = [] if direct else saved_voice_palette(config.get('palette')) or []
            for role in self.roles.values():
                voice = role.get('voice')
                if (direct and voice and voice!=selected_role_voice(config,role['id'])
                        or requires_direct_selection(config,role['id'],voice)):
                    role.pop('voice',None)
        self.palette = palette
        if any(role not in self.roles for role in self.series_background):
            raise Error('series_background_role', 'Use background for the exact linked role in this edition.')
        for role in self.series_portrayal:
            if role not in self.roles or self.roles[role].get('voice'):
                raise Error('series_portrayal_role', 'Choose an original actor for the exact linked role in this edition.')
        for role in self.series_embodiment:
            if role not in self.roles or self.roles[role].get('voice'):
                raise Error('series_embodiment_role', 'Choose an original actor for the exact linked role in this edition.')

    def apply_role_merges(self):
        if self.discovery['identity_revision']>=459:
            from .dialogue_declared_names import apply_titles

            apply_titles(self)
        if 'role_merges' not in self.config:
            return
        from .cast_role_merge import apply, resolve

        self.role_redirects = resolve(self.config,self.roles,self.document.source_sha256)
        if self.role_redirects:
            self.source_roles = [dict(role) for role in self.roles.values()]
            apply(self,self.role_redirects)

    def capture_reported_names(self):
        if self.discovery['identity_revision']>=446:
            from .dialogue_declared_names import reported_names

            if observations:=reported_names(self):
                self.discovery['naming_observations'] = observations
            else:
                self.discovery.pop('naming_observations',None)

    def checked_span(self, span):
        if not isinstance(span, dict):
            raise Error('cast_spans', 'Each manual cast span must be an object.')
        block = self.blocks.get(span.get('block'))
        if block is None:
            raise Error('cast_span_source', 'A manual cast span names an unknown source block.')
        start, end = span.get('start'), span.get('end')
        if type(start) is not int or type(end) is not int or not 0 <= start < end <= len(block.source):
            raise Error('cast_span_range', f'A cast span has invalid bounds in {block.id}.')
        if span.get('expected_source_sha256') != digest(block.source[start:end].encode()):
            raise Error('cast_span_changed', f'The exact cast text has changed in {block.id}.')
        if not isinstance(span.get('reason'), str) or not span['reason'].strip():
            raise Error('cast_span_role', 'A manual cast span needs a declared speaker and a reason.')
        return block,start,end

    def add_manual(self, span):
        block,start,end = self.checked_span(span)
        speaker = span.get('speaker')
        if speaker not in self.roles:
            raise Error('cast_span_role', 'A manual cast span needs a declared speaker and a reason.')
        existing = self.manual.setdefault(block.id, [])
        if any(start < other['end'] and other['start'] < end for other in existing):
            raise Error('cast_span_overlap', f'Manual cast spans overlap in {block.id}.')
        existing.append({'start':start, 'end':end, 'speaker':speaker, 'basis':'manual', 'reason':span['reason']})

    def add_displayed(self, supplied):
        """Keep an edition's displayed speech independent of human speaker discovery."""
        from collections import defaultdict

        from .cast_displays import displayed_title, skill_title

        if 'source_sha256' not in self.config:
            raise Error('cast_displayed_source', 'Displayed speech assignments need the exact edition source checksum.')
        protected = defaultdict(list)
        display_titles = defaultdict(list)
        for fragment in self.discovery['quotation_fragments']:
            for part in fragment['parts']:
                title = displayed_title(self.document,self.blocks[part['block']],fragment,
                                        unified=self.discovery['identity_revision']>=460)
                (display_titles if title else protected)[part['block']].append({**part,'fragment':fragment})
        for speaker,role in self.displayed_roles.items():
            if speaker in self.roles or speaker in self.role_redirects or not role.get('voice'):
                raise Error('cast_displayed_role', 'Choose a distinct displayed speech role and its voice.')
            spans = supplied[speaker]['displayed_spans']
            if not isinstance(spans,list):
                raise Error('cast_displayed_spans', 'Displayed speech assignments must be a JSON array.')
            for span in spans:
                block,start,end = self.checked_span(span)
                if block.role!='body' or block.issue:
                    raise Error('cast_displayed_source', 'Displayed speech needs a readable body passage.')
                assignments = self.displayed.setdefault(block.id,[])
                complete_paragraph = (start==len(block.source)-len(block.source.lstrip())
                                      and end==len(block.source.rstrip()))
                title_quotes = () if complete_paragraph else display_titles[block.id]
                if any(start<row['end'] and row['start']<end and not (
                        'fragment' in row and skill_title(block.source[start:end],start,row['fragment']))
                        for row in (*protected[block.id],*title_quotes,*self.source_spans(block),*assignments)):
                    raise Error('cast_displayed_overlap',
                                f'Displayed speech overlaps an existing quotation or speaker assignment in {block.id}.')
                assignments.append({'start':start,'end':end,'speaker':speaker,'basis':'displayed_speech'})

    def viewpoint_at(self, block_id):
        scene = self.discovery['block_scenes'][block_id]
        return self.discovery['viewpoints'].get(self.discovery['frames_by_scene'][scene])

    def presentation_label(self, viewpoint, block_id, offset, speaker):
        if not viewpoint or speaker!=viewpoint['speaker']:
            return None
        evidence = viewpoint['evidence'][0]
        reveal = viewpoint.get('reveal') or (evidence['source'] if evidence['kind']=='local_viewpoint_address' else None)
        if reveal and (self.block_order[block_id],offset)<(self.block_order[reveal['block']],reveal['end']):
            return 'Viewpoint speaker'
        return None

    def source_spans(self, block):
        """Apply the same ownership precedence for reading and evidence."""
        discovered_spans = self.discovery['spans'].get(block.id,[])
        explicit = self.manual.get(block.id,[])
        shared = [row for row in discovered_spans if 'shared_dialogue' in row]
        authored = []
        for row in authored_ownership(block.source,block.locator):
            row = {'basis':'authored',**row}
            if self.shared_speech and (members:=row.get('joint_members')):
                start,end = row['start'],row['end']
                part = {'block':block.id,'start':start,'end':end}
                witness = {**part,'sha256':digest(block.source[start:end].encode())}
                group = {'id':key([self.document.source_sha256,part])[:24],
                         'members':[{'speaker':member['id'],'label':member['label']} for member in members],
                         'edition_sha256':self.document.source_sha256,'simultaneous':True,'witness':witness,
                         'pointers':row['pointers']}
                row.update(speaker=members[0]['id'],basis='tei_who')
                if not any(item['start']<end and start<item['end'] for item in explicit):
                    row['shared_dialogue'] = group
            if self.role_redirects:
                speaker = row.get('speaker')
                if speaker in self.role_redirects:
                    row['speaker'] = self.role_redirects[speaker]
                if 'shared_dialogue' in row:
                    from .cast_role_merge import shared_group

                    row['shared_dialogue'] = shared_group(row['shared_dialogue'],self.role_redirects)
            authored.append(row)
        return [*(row for row in discovered_spans if 'shared_dialogue' not in row),*self.known_attribution(block),
                *(row for row in shared if not any(item['start']<row['end'] and row['start']<item['end']
                                                   for item in explicit)),
                *self.narrated_actions.get(block.id,()),*authored,*explicit]

    def prepare(self, block, spoken, *, reading=None, audit=None, reactions=(), instructions=(), reading_offset=0,
                semantic=None, projection=None):
        """Project ownership after all source and pronunciation changes finish."""
        spans = [*self.source_spans(block),*self.displayed.get(block.id,()),*self.unquoted.get(block.id,())]
        reading = block.source if reading is None else reading
        semantic = semantic or SpanProjection(block.source, reading, edits=(audit or {}).get('edits'))
        projection = projection or SpanProjection(reading, spoken)
        boundaries = {0, reading_offset, reading_offset+len(spoken)}
        projected = []
        viewpoint = self.viewpoint_at(block.id)
        for span in spans:
            speaker = span.get('speaker', NARRATOR)
            if speaker not in self.roles and speaker not in self.displayed_roles:
                speaker = NARRATOR
            semantic_target = semantic.span(span['start'], span['end'])
            target = projection.span(*semantic_target) if semantic_target else None
            hidden = [item for item in block.locator.get('inline_semantics',[]) if item['kind']=='hidden']
            if any(item['source_start']<=span['start'] and span['end']<=item['source_end'] for item in hidden):
                continue
            if target is None:
                self.fallbacks.append({'block':block.id, 'reason':'The source speaker boundary cannot be projected through the completed reading.',
                                       'source_start':span['start'], 'source_end':span['end']})
                if span.get('basis') in ('displayed_speech','private_thought','read_aloud'):
                    continue
                # A partial attribution could steal a neighbor's words.
                self.projected[block.id] = []
                return
            start, end = (value+reading_offset for value in target)
            boundaries.update((start, end))
            from .dialogue_analysis import source_turn_id
            part = {'block':block.id,'start':span['start'],'end':span['end']}
            discovered = next((row for row in self.discovery['spans'].get(block.id,[])
                               if row['start']==span['start'] and row['end']==span['end']),{})
            label = span.get('presentation_label')
            if (not label and span.get('basis')=='explicit_reporting_clause'
                    and speaker==discovered.get('speaker')):
                label = discovered.get('presentation_label')
            projected.append({'start':start, 'end':end, 'speaker':speaker, 'basis':span.get('basis', 'authored'),
                              'delivery':span.get('delivery'),
                              'presentation_label':self.presentation_label(viewpoint,block.id,span['start'],speaker) or label,
                              'reported_turns':span.get('reported_turns',[]),
                              **({'shared_dialogue':span['shared_dialogue']} if 'shared_dialogue' in span else {}),
                              'source':{**part,'turn':span.get('turn') or discovered.get('turn') or source_turn_id(self.document.source_sha256,[part]),
                                        'sha256':digest(block.source[span['start']:span['end']].encode())}})
        for start,end in (audit or {}).get('narration',[]):
            if target:=projection.span(start,end):
                first,last = (value+reading_offset for value in target)
                boundaries.update((first,last))
                projected.append({'start':first,'end':last,'speaker':NARRATOR,'basis':'source_companion',
                                  'source':{'block':block.id,'start':0,'end':len(block.source),
                                            'sha256':digest(block.source.encode())}})
        rows = []
        ordered = sorted(boundaries)
        for start, end in zip(ordered, ordered[1:]):
            owner = next((span for span in reversed(projected) if span['start'] <= start and end <= span['end']), None)
            speaker = owner['speaker'] if owner else NARRATOR
            basis = owner['basis'] if owner else 'narration'
            delivery = owner.get('delivery') if owner else None
            if basis=='manual' and delivery is None:
                # Reassigning the actor does not erase the author's direction
                # over the same words. Keep delivery independent of ownership.
                delivery = next((span['delivery'] for span in reversed(projected)
                                 if span['start']<=start and end<=span['end'] and span.get('delivery')),None)
            kind = (basis if basis in ('displayed_speech','private_thought','read_aloud') else 'dialogue' if speaker!=NARRATOR else 'speaker_label' if basis=='tei_speaker'
                    else 'reporting_clause' if basis in ('reporting_clause','narrated_action') else block.role if block.role!='body'
                    else 'narration')
            rows.append({'start':start, 'end':end, 'speaker':speaker, 'kind':kind,
                         'evidence':[owner['source']] if owner else [], 'basis':owner['basis'] if owner else 'narration',
                         'delivery':delivery,
                         **({'shared_dialogue':owner['shared_dialogue']} if owner and 'shared_dialogue' in owner else {}),
                         'presentation_label':owner.get('presentation_label') if owner else None,
                         'reported_turns':owner.get('reported_turns',[]) if owner else []})
        self.projected[block.id] = rows
        for entry in instructions:
            source = entry['source']
            original = semantic.span(source['start'],source['end'])
            target = projection.span(*original) if original else None
            if target is None:
                raise Error('performance_instruction_scope', 'A performance boundary cannot be projected through the completed reading.')
            start,end = target
            # Keep attached quotation marks and punctuation with their words;
            # they cannot become a separate speech request at a delivery seam.
            while start>0 and spoken[start-1] in '\"“‘«([':
                start -= 1
            while end<len(spoken) and spoken[end] in '\"”’»)].,!?;:':
                end += 1
            start,end = start+reading_offset,end+reading_offset
            if any(start<row['end'] and row['start']<end for row in self.instruction_ranges.get(block.id,())):
                raise Error('performance_instruction_scope', 'Projected performance instructions overlap at attached punctuation.')
            self.instruction_ranges.setdefault(block.id,[]).append({
                'start':start,'end':end,'source':{'block':block.id,**source},'speaker':entry['speaker']})
        for reaction in reactions:
            source = reaction['source']
            original = semantic.span(source['start'],reaction['sentence_end'])
            if original and (target:=projection.span(*original)):
                first,last = target
                stop = first+len(spoken[first:last].rstrip())
                first,stop = first+reading_offset,stop+reading_offset
                projected = {**reaction,'reading_parts':[{'block':block.id,'start':first,'end':stop}]}
                self.reaction_stops.setdefault(block.id,{}).setdefault(stop,[]).append(projected)

    def known_attribution(self, block):
        """Reuse the narration grammar for explicit references to known roles."""
        from .performance import CONTEXT_VERSION, attribution_actor, dialogue_attribution

        if block.role!='body':
            return []
        recipes, cue_pattern, postposed = self.reporting_rules
        match = dialogue_attribution(block.source,cue_pattern,postposed,actor=attribution_actor(CONTEXT_VERSION),
                                     allow_colon=True,context_version=CONTEXT_VERSION)
        if match is None:
            return []
        if any(
            part['start']<match.end('quote') and match.start('quote')<part['end']
            for part in self.ambiguous_reports.get(block.id,())
        ):
            return []
        actor = match['actor'].casefold()
        if self.discovery['identity_revision']>=462:
            from .dialogue_analysis import complete_subject

            span = complete_subject(block.source,*match.span('actor'),match.start('verb'))
            if span is None:
                return []
            actor = block.source[slice(*span)].casefold()
        roles = self.source_roles if self.role_redirects else self.roles.values()
        if self.discovery['identity_revision']>=462:
            from .dialogue_identity import in_scene, scene_scope

            scene = self.discovery['block_scenes'].get(block.id)
            roles = (role for role in roles if in_scene(scene_scope(role),scene))
        candidates = [role['id'] for role in roles if actor in {
            name.casefold() for name in [role['label'],*role.get('aliases',[])]}]
        if self.discovery['identity_revision']>=462 and self.role_redirects:
            candidates = list(dict.fromkeys(self.role_redirects.get(role,role) for role in candidates))
        if len(candidates) != 1:
            return []
        speaker, = candidates
        spans = [{'start':match.start(field),'end':match.end(field),'speaker':self.role_redirects.get(speaker,speaker),
                 'basis':'explicit_reporting_clause','delivery':recipes.get(match['verb'])}
                for field in ('quote','continuation')
                if match.groupdict().get(field)]
        from .dialogue_analysis import source_turn_id
        parent = source_turn_id(self.document.source_sha256,
            [{'block':block.id,'start':span['start'],'end':span['end']} for span in spans])
        if self.discovery['identity_revision']>=93:
            # The local fallback can rediscover the first line of a longer turn.
            discovered = {(span['start'],span['end'],span['speaker']):span['turn']
                          for span in self.discovery['spans'].get(block.id,()) if span.get('turn')}
            owners = {discovered.get((span['start'],span['end'],span['speaker'])) for span in spans}
            if len(owners)==1 and None not in owners:
                parent, = owners
        for span in spans:
            span['turn'] = parent
        cursor = 0
        for span in list(spans):
            if block.source[cursor:span['start']].strip():
                spans.append({'start':cursor,'end':span['start'],'speaker':NARRATOR,'basis':'reporting_clause',
                              'reported_turns':[parent]})
            cursor = span['end']
        if block.source[cursor:].strip():
            spans.append({'start':cursor,'end':len(block.source),'speaker':NARRATOR,'basis':'reporting_clause',
                          'reported_turns':[parent]})
        if self.discovery['identity_revision']>=130:
            # The fallback uses a local quote matcher. It cannot erase a
            # separately parsed speech or reporting boundary in this block.
            known = [row for row in self.discovery['spans'].get(block.id,()) if row['basis'] in (
                'explicit_reporting_clause','reporting_clause','verified_cast_report')]
            if any(row['speaker']!=span['speaker'] and row['start']<span['end']
                   and span['start']<row['end'] for span in spans for row in known):
                return []
        return spans

    def same_boundary_voice(self, left, right):
        before,after = self.projected.get(left),self.projected.get(right)
        return bool(before and after and
                    (before[-1]['speaker'],before[-1]['delivery'])==(after[0]['speaker'],after[0]['delivery']))

    def split(self, joined, fragments, source_ids, pieces):
        """Walk all planned tokens once so repeated dialogue retains its occurrence."""
        ranges = []
        block_ranges = []
        reaction_stops = {}
        instruction_ranges = []
        offset = 0
        for fragment, block in zip(fragments, source_ids):
            block_ranges.append((block, offset, offset + len(fragment)))
            reaction_stops.update({offset+position:actions for position,actions in self.reaction_stops.get(block,{}).items()})
            instruction_ranges.extend({**row,'start':offset+row['start'],'end':offset+row['end']}
                                      for row in self.instruction_ranges.get(block,()))
            for span in self.projected.get(block, []):
                ranges.append({**span, 'start':span['start'] + offset, 'end':span['end'] + offset})
            offset += len(fragment) + 1
        for piece,first,last in piece_spans(joined,pieces):
            text = piece['text']
            source = joined[first:last]
            projection = SpanProjection(source, text)
            to_reading = SpanProjection(text, source) if source != text else None
            scoped = []
            boundaries = {0, len(text)}
            stops = {position:actions for stop,actions in reaction_stops.items()
                     if first<stop<=last and (position:=projection.boundary(stop-first)) is not None}
            boundaries.update(stops)
            instructions = []
            for entry in instruction_ranges:
                start,end = max(first,entry['start']),min(last,entry['end'])
                if start>=end:
                    continue
                mapped = projection.span(start-first,end-first)
                if mapped is None:
                    raise Error('performance_instruction_scope', 'A performance boundary no longer matches the prepared passage.')
                start,end = mapped
                instructions.append({**entry,'start':start,'end':end})
                boundaries.update((start,end))
            for span in ranges:
                start, end = max(first, span['start']), min(last, span['end'])
                if start >= end:
                    continue
                mapped = projection.span(start - first, end - first)
                if mapped is None:
                    raise Error('cast_reading_changed', 'A cast boundary no longer matches the prepared passage.')
                start, end = mapped
                scoped.append({**span, 'start':start, 'end':end})
                boundaries.update((start, end))
            runs = []
            ordered = sorted(boundaries)
            for start, end in zip(ordered, ordered[1:]):
                if not text[start:end].strip():
                    continue
                owner = next((span for span in scoped if span['start'] <= start and end <= span['end']), None)
                speaker = owner['speaker'] if owner else NARRATOR
                delivery = owner.get('delivery') if owner else None
                kind = owner['kind'] if owner else 'narration'
                reported = owner.get('reported_turns',[]) if owner else []
                shared = owner.get('shared_dialogue') if owner else None
                instruction = next((row for row in instructions if row['start']<=start and end<=row['end']),None)
                if instruction and speaker!=instruction['speaker']:
                    raise Error('performance_instruction_scope', 'A source performance instruction does not match its current speaker.')
                instruction_source = instruction['source'] if instruction else None
                edge = {'kind':kind,'reported_turns':reported}
                if (runs and runs[-1]['end'] not in stops
                        and (runs[-1]['kind']==kind or not {'private_thought','read_aloud'}.intersection((runs[-1]['kind'],kind)))
                        and (runs[-1]['speaker'],runs[-1]['delivery'],runs[-1]['shared_dialogue'],runs[-1]['instruction'])
                            == (speaker,delivery,shared,instruction_source)):
                    runs[-1]['end'] = end
                    runs[-1]['evidence'].extend(owner['evidence'] if owner else [])
                    runs[-1]['reported_turns'] = list(dict.fromkeys(runs[-1]['reported_turns']+reported))
                    runs[-1]['exit'] = edge
                    if runs[-1]['kind']!=kind:
                        runs[-1]['kind'] = 'narration'
                else:
                    runs.append({'start':start, 'end':end, 'speaker':speaker, 'delivery':delivery,'kind':kind,
                                 'presentation_label':owner.get('presentation_label') if owner else None,
                                 'reported_turns':reported,'entry':edge,'exit':edge,
                                 'shared_dialogue':shared,
                                 'instruction':instruction_source,
                                 'evidence':list(owner['evidence']) if owner else []})
            emitted = []
            for run in runs:
                raw = text[run['start']:run['end']]
                spoken = raw.strip()
                if not spoken:
                    continue
                speaker = run['speaker']
                role = self.roles.get(speaker) or self.displayed_roles[speaker]
                cast = {'speaker':speaker, 'label':run['presentation_label'] or role['label'],
                        'evidence':run['evidence'],'kind':run['kind']}
                if recipe := role.get(electronic_treatment.FIELD):
                    cast[electronic_treatment.FIELD] = recipe
                a = run['start'] + len(raw) - len(raw.lstrip())
                b = run['start'] + len(raw.rstrip())
                actions = stops.get(b) if speaker==NARRATOR else None
                reading = to_reading.span(a, b) if to_reading else (a, b)
                if reading is None:
                    raise Error('cast_reading_changed', 'A passage no longer maps to its prepared reading.')
                a, b = (first + point for point in reading)
                # These coordinates refer to the completed block reading.
                # Keep the original quotation spans as attribution evidence.
                cast['reading_parts'] = reading_parts(block_ranges,a,b)
                cast['entry'],cast['exit'] = run['entry'],run['exit']
                cast['source_turns'] = list(dict.fromkeys(row['turn'] for row in run['evidence'] if 'turn' in row))
                if forms := [{'turn':turn,**self.spoken_forms[turn]} for turn in cast['source_turns']
                             if turn in self.spoken_forms]:
                    cast['spoken_forms'] = forms
                if run['reported_turns']:
                    cast['reported_turns'] = run['reported_turns']
                if run['delivery']:
                    cast['delivery'] = run['delivery']
                if run['shared_dialogue']:
                    cast['shared_dialogue'] = run['shared_dialogue']
                cast['occurrence'] = key([source_ids, first + run['start'], last, speaker])[:24]
                emitted.append({**piece, 'text':spoken, 'cast':cast, 'cast_seam':len(runs) > 1,
                                **({'source_instruction':run['instruction']} if run['instruction'] else {}),
                                **({'reactions_after':actions} if actions else {})})
            if ''.join(''.join(row['text'].split()) for row in emitted) != ''.join(text.split()):
                raise Error('cast_coverage', 'Cast projection did not preserve every prepared word.')
            yield from emitted

    @cached_property
    def named_descriptions(self):
        from .cast_descriptions import NAMED_APPOSITION_REVISION, named_descriptions

        return named_descriptions(self,possessives=self.source_voice_fit>=4,
                                  ages=self.source_voice_fit>=9,numerical_ages=self.source_voice_fit>=12,
                                  appositives=self.discovery['identity_revision']>=NAMED_APPOSITION_REVISION)

    @cached_property
    def named_bodies(self):
        from .cast_descriptions import linked_bodies, named_descriptions, reviewed_speaking_descriptions

        result = named_descriptions(self,bodies=True)
        for role,clues in linked_bodies(self).items():
            result.setdefault(role,[]).extend(clues)
        revision = self.discovery['identity_revision']
        if revision>=239:
            for role,clues in reviewed_speaking_descriptions(self,voice_quality=revision>=240).items():
                result.setdefault(role,[]).extend(clues)
        return result

    @cached_property
    def narrated_forms(self):
        from .cast_descriptions import named_descriptions

        result = named_descriptions(self,series_forms=True)
        for role,observations in self.named_bodies.items():
            known = {(row['value'],key(row['source'])) for row in result.get(role,())}
            for row in observations:
                binding = row['value'],key(row['source'])
                if row['dimension']=='body' and binding not in known:
                    result.setdefault(role,[]).append(row)
                    known.add(binding)
        return result

    @cached_property
    def source_presentations(self):
        from .cast_dossier import source_presentation

        return source_presentation(self)

    @cached_property
    def voice_observations(self):
        from .cast_evidence import associated_voice_observations

        return associated_voice_observations(self)

    @cached_property
    def observed_registers(self):
        from .cast_descriptions import observed_registers

        return observed_registers(self)

    @cached_property
    def source_registers(self):
        from .cast_dossier import source_registers

        return source_registers(self)

    @cached_property
    def source_pronunciation(self):
        from .cast_voice_evidence import pronunciation

        return pronunciation(self)

    @cached_property
    def reviewed_source_pronunciation(self):
        from .cast_voice_evidence import pronunciation

        return pronunciation(self,reviewed_pronunciation=True)

    @cached_property
    def source_voice_introductions(self):
        from .cast_voice_evidence import introductions

        return introductions(self)

    def report(self, utterances, *, breeze_actions=False):
        from .cast import palette_profiles
        from .cast_allocator import assign
        from .cast_actor import EXPLICIT_AGE_BRIEF_REVISION
        from .cast_dossier import EXACT_PORTRAYAL_REVISION, build
        from .cast_embodiment import CREATURE_VOICE_FIT

        from .shared_dialogue import voices

        creature_frames = self.source_voice_fit>=CREATURE_VOICE_FIT
        specific_edition_ages = self.discovery['identity_revision']>=EXPLICIT_AGE_BRIEF_REVISION
        from .cast_actor import casting_inference_enabled, casting_setting

        inference = casting_inference_enabled(self)
        dossiers = build(self.blocks, list(voices(utterances)), self.discovery['block_scenes'],
                         self.discovery['quotation_fragments'],fit_sources=self.source_voice_fit)
        displayed_dossiers = {role:dossiers.pop(role) for role in self.displayed_roles if role in dossiers}
        if self.source_voice_fit>=2:
            for role,descriptions in self.named_descriptions.items():
                if role in dossiers:
                    dossiers[role].setdefault('voice_fit_evidence',[]).extend(descriptions)
        speech_witnesses = {'resolved_reporting_pronoun','reporting_action','portrayal_age'}
        if self.discovery['identity_revision']>=EXACT_PORTRAYAL_REVISION:
            speech_witnesses.add('reported_subject')
        for role,descriptions in self.source_presentations.items():
            if role in dossiers and (reports:=[row for row in descriptions if row['scope'] in speech_witnesses]):
                evidence = dossiers[role].setdefault('voice_fit_evidence',[])
                evidence.extend(row for row in reports if row not in evidence)
        if self.discovery['identity_revision']>=248:
            for role,introductions in self.source_voice_introductions.items():
                if role in dossiers and (ages:=[row for row in introductions
                                               if row.get('basis') in ('school_roster','same_paragraph_teenage')]):
                    dossiers[role].setdefault('voice_fit_evidence',[]).extend(ages)
        if self.name_actor_forms or self.series_embodiment:
            for role,descriptions in self.narrated_forms.items():
                if (chosen:=self.series_embodiment.get(role)) and any(
                    row['value']!=chosen['form'] for row in descriptions
                ):
                    raise Error('series_embodiment_conflict',
                                'The destination edition describes a conflicting form for this role.')
                if role in dossiers and self.name_actor_forms:
                    dossiers[role]['form_evidence'] = descriptions
        receipt = self.config.get('analysis',{})
        from .cast_analysis import actor_source_fit
        fit = actor_source_fit(self,receipt)
        if fit>=28:
            for role,rows in self.observed_registers.items():
                if role in dossiers:
                    dossiers[role].setdefault('voice_fit_evidence',[]).extend(rows)
        scene_direction = None
        biographies = {}
        if ledger := receipt.get('dossier'):
            from . import cast_actor, cast_claims, cast_persona
            from .cast_analysis import accepted_dossier_evidence, dossier_packets

            if ledger.get('revision') not in cast_claims.READABLE_REVISIONS:
                raise Error('cast_analysis_receipt','This character dossier has an unsupported revision.')
            evidence = accepted_dossier_evidence(self,dossier_packets(self,receipt),ledger)
            biographies = dict(cast_persona.biographies(evidence,ledger,series=self.series_portrayal))
            actors = receipt.get('actors',{})
            pronunciation = cast_actor.source_pronunciation(self,actors)
            design_biographies = cast_actor.voice_biographies(
                self,dict(biographies),pronunciation=pronunciation if actors.get('reviewed_pronunciation') else (),
                actors=actors)
            for role,biography in design_biographies.items():
                role_inference = inference or cast_actor.creative_enabled(actors,role)
                if role in biographies or role in self.series_background:
                    dossiers.setdefault(role,{})['biography'] = biography
                if proposal:=cast_actor.inspect(self.roles[role],biography,actors,
                                               source_portrayal=self.source_voice_fit>=3,
                                               narration=self.source_presentations.get(role,()),
                                               registers=(self.source_registers.get(role)
                                                          if receipt.get('role_evidence_revision',0)>=26 else None),
                                               source_age=self.source_voice_fit>=9,
                                               source_voice_fit=fit,
                                               series=self.series_portrayal.get(role,()),
                                               series_body=self.series_embodiment.get(role),
                                               name_actor_forms=self.name_actor_forms,
                                               creature_frames=creature_frames,
                                               specific_edition_ages=specific_edition_ages,
                                               casting_inference=role_inference,
                                               casting_setting=casting_setting(self) if role_inference else '',
                                               register_descriptions=cast_actor.register_descriptions(self,role,fit),
                                               pronunciation_witnesses=pronunciation.get(role,()),
                                               identity_witnesses=self.source_voice_introductions.get(role,())):
                    field = ('actor_analysis' if self.source_voice_fit>=17
                             and proposal['status'] in ('context_limit','local_text_reply')
                             else 'actor_proposal')
                    dossiers.setdefault(role,{})[field] = proposal
        listener_direction = None
        if effects := receipt.get('listener_effects'):
            from . import cast_listener

            if cast_listener.enabled(effects):
                listener_direction = cast_listener.project(self,utterances,effects)
        source_reports = self.discovery['identity_revision']>=12
        scenes = receipt.get('scenes') if biographies or self.config.get('narration_requests') or self.config.get('speech_requests') else None
        if scenes or source_reports:
            from . import cast_scene

            scene_direction = cast_scene.projected(self,utterances,scenes or {'revision':cast_scene.REVISION},
                                                   biographies,source_reports=source_reports,
                                                   source_explanations=receipt.get('role_evidence_revision',0)>=37,
                                                   source_warnings=self.discovery['identity_revision']>=237,
                                                   breeze_actions=breeze_actions)
            if not scenes and not scene_direction['events'] and not scene_direction.get('narration_reviews') and not scene_direction.get('speech_reviews'):
                scene_direction = None
        if self.source_voice_fit>=3:
            from .cast_actor import source_proposal
            from .dialogue_analysis import visible_source

            visible = {}
            for role,dossier in dossiers.items():
                if role==NARRATOR or 'actor_proposal' in dossier:
                    continue
                recurring = []
                for description in dossier.get('voice_descriptions',()):
                    source = description['source']
                    if source['block'] not in visible:
                        visible[source['block']] = visible_source(self.blocks[source['block']])
                    if visible[source['block']][source['start']:source['end']]==source['text']:
                        recurring.append(description)
                bodies = self.named_bodies.get(role,())
                descriptions = [*dossier.get('voice_fit_evidence',()),*bodies]
                if proposal:=source_proposal(self.roles[role],descriptions,recurring,
                                             actor_revision=10 if self.discovery['identity_revision']>=456 else 9,
                                             allow_placement=self.source_voice_fit>=6,
                                             series_body=self.series_embodiment.get(role),
                                             creature_frames=creature_frames,
                                             specific_edition_ages=specific_edition_ages):
                    dossier['actor_proposal'] = proposal
        if self.source_voice_fit>=7:
            from .cast_actor import complete_source_portrayals

            complete_source_portrayals(dossiers,self.roles,editorial_baseline=self.source_voice_fit>=16)
        if self.discovery['identity_revision']>=238:
            from .cast_actor import carry_source_pronunciation

            carry_source_pronunciation(dossiers,self.roles,self.reviewed_source_pronunciation)
        from .cast_age import SPOKEN_AGE_REVISION

        if self.discovery['identity_revision']>=SPOKEN_AGE_REVISION:
            from .cast_actor import carry_reported_age

            carry_reported_age(dossiers,self.source_presentations)
        if self.source_voice_fit>=8:
            from .cast_actor import creative_enabled
            from .cast_reference import separate_identical_directions

            actors = receipt.get('actors',{})
            if inference or creative_enabled(actors):
                for role,dossier in dossiers.items():
                    creative = creative_enabled(actors,role)
                    if (role==NARRATOR or self.roles[role].get('voice') or not dossier.get('spoken_words')
                            or not (inference or creative)):
                        continue
                    proposal = dossier.get('actor_proposal',{})
                    if (not proposal.get('casting_inference_revision')
                            or creative and proposal.get('creative_casting',{}).get('status')!='ready'):
                        if proposal:
                            dossier['source_actor_proposal'] = proposal
                        dossier['actor_proposal'] = {**proposal,'status':'needs_refresh',
                                                     'reason':'casting_inference_pending'}
            separate_identical_directions(dossiers,self.roles)
        use_names = self.source_voice_fit>=4
        profiles = (palette_profiles(self.palette)
                    if use_names or any('voice_fit_evidence' in row for row in dossiers.values()) else None)
        allocation = assign(self.roles,dossiers,self.palette,NARRATOR,profiles=profiles,
                            use_name_usage=use_names,reuse_fitting=self.source_voice_fit>=5)
        roles = {**self.roles,**self.displayed_roles}
        return {'schema_version':2, 'revision':REVISION,
                **({'analysis':self.enhanced} if self.enhanced is not None else {}),
                **({'evidence_retrieval':{field:retrieval[field] for field in ('profile','chapters')}}
                   if (retrieval:=receipt.get('retrieval')) else {}),
                **({'scene_direction':scene_direction} if scene_direction else {}),
                'context_revision':self.discovery['context_revision'],
                'identity_revision':self.discovery['identity_revision'],
                **({'identity_links':self.discovery['identity_links']} if self.discovery['identity_links'] else {}),
                **({'naming_observations':self.discovery['naming_observations']}
                   if self.discovery.get('naming_observations') else {}),
                **({'analysis_fallback':self.config['analysis_fallback']} if 'analysis_fallback' in self.config else {}),
                'viewpoints':self.discovery['viewpoints'],
                'source_sha256':self.document.source_sha256,
                'roles':[roles[role] for role in sorted(roles)], 'fallbacks':self.fallbacks,
                'dossiers':{**dossiers,**displayed_dossiers},
                **({'listener_direction':listener_direction} if listener_direction else {}),
                'voice_allocation':allocation,
                'mentions':self.discovery['mentions'],'unresolved':self.discovery['unresolved'],
                **({'unquoted':[r for rows in self.unquoted.values() for r in rows]} if self.unquoted else {}),
                'quotation_fragments':self.discovery['quotation_fragments'],
                'dialogue_turns':self.discovery['dialogue_turns']}


def cast_focus(unit, blocks, decisions, disabled, config, version):
    """Find eligible printed emphasis within the exact words this actor owns."""
    from .performance import attribution_actor, eligible, typographic_focus

    cast = unit['cast']
    if (version<9 or cast['kind']!='dialogue' or cast.get('shared_dialogue')
            or len(cast['evidence'])!=1 or len(cast['source_turns'])!=1):
        return None
    part, = cast['evidence']
    owner, start, end = part['block'], part['start'], part['end']
    block = blocks[owner]
    if not eligible(block,decisions[owner],disabled):
        return None
    source = block.source[start:end]
    if digest(source.encode())!=part['sha256']:
        return None
    semantics = [{**row,'source_start':max(start,row['source_start'])-start,
                  'source_end':min(end,row['source_end'])-start}
                 for row in block.locator.get('inline_semantics',())
                 if start<row['source_end'] and row['source_start']<end]
    if not semantics:
        return None
    focus = typographic_focus(source,unit['text'],semantics,config,attribution_actor(version),
                              owned_span=(0,len(source)))
    if not focus:
        return None
    phrase, evidence = focus
    evidence = {**evidence,'block':owner,'speaker':cast['speaker'],
                'span':[start+i for i in evidence['span']],
                'target_span':[start+i for i in evidence['target_span']],
                'quotation_spans':[[start,end]]}
    return phrase,evidence


def annotate_performance(plan, document, *, owned_focus=False, context_version=1, automatic_prose=False):
    """Keep an authored direction with the quote's actor after a cast split."""
    from .performance import RULES_FILE, candidate_id, candidate_summary, performance_preferences

    mode = plan['policy'].get('performance','auto')
    if mode=='off':
        return
    disabled, preference = performance_preferences(plan['policy'].get('document',{}),{b.id for b in document.blocks})
    if preference=='off':
        return
    registry = loadjson(RULES_FILE)
    registry_sha = key(registry)
    blocks = {block.id:block for block in document.blocks}
    decisions = {row['block']:row for row in plan['decisions']}
    summary = plan.get('performance')
    version = (summary or {}).get('context_version',1) if owned_focus else 1
    emphasis = registry['context']['emphasis']
    for unit in plan['utterances']:
        cast = unit['cast']
        if (cast['speaker']==NARRATOR or 'performance_candidate' in unit
                or any(block in disabled for block in unit['sources'])):
            continue
        recipe = cast.get('delivery')
        focus = cast_focus(unit,blocks,decisions,disabled,emphasis,version)
        if not (recipe or focus):
            continue
        if recipe:
            direction = registry['directions'][recipe]
            instruction = direction.get('cast_instruction',direction['instruction'])
            evidence = [{'kind':'direct_attribution','form':'cast_owned_quote',
                         'speaker':cast['speaker'],'source_spans':cast['evidence']}]
        else:
            recipe = 'contrastive_emphasis'
            instruction = emphasis['typographic_instruction'].format(phrase=focus[0])
            evidence = []
        candidate = {'recipe':recipe,'speech':unit['text'],'synthesis':unit['text'],
                     'instruction':instruction,'cfg_scale':1,
                     'source':{'parts':cast['evidence'], 'reading_parts':cast['reading_parts']},
                     'evidence':evidence,'contextual':True,'neutral':unit['text'],'registry_sha256':registry_sha,
                     'revision':registry['schema_version']}
        if focus:
            phrase, target = focus
            evidence.append(target)
            if cast.get('delivery'):
                candidate['instruction'] += ' '+registry['composition']['focus'].format(phrase=phrase)
                candidate['composition'] = {'delivery':recipe,'focus':phrase}
        candidate['id'] = candidate_id(document.source_sha256,candidate)
        unit['performance_candidate'] = candidate
        if summary is None:
            # Cast-only directions can be the first to need a binding.
            summary = plan['performance'] = candidate_summary(mode,0,registry_sha,context_version=context_version,
                                                               automatic_prose=automatic_prose)
        summary['candidates'] += 1
        summary['bound'] = False

    has_listener_effects = any(unit['cast'].get('speech_objective') or unit.get('performance_candidate',{}).get('speech_objective')
                               or unit['cast'].get('listener_effect')
                               or unit.get('performance_candidate',{}).get('listener_effect')
                               for unit in plan['utterances'])
    if summary is None and has_listener_effects:
        summary = plan['performance'] = candidate_summary(mode,0,registry_sha,context_version=context_version,
                                                           automatic_prose=automatic_prose)
    if summary:
        from .cast_scene import compose

        compose(plan,document,registry,disabled)
        if has_listener_effects:
            from . import cast_listener

            cast_listener.compose(plan,document,registry,disabled)
