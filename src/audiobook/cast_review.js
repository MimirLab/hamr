'use strict';

const element = id => document.getElementById(id);
const editor = element('editor');
const characterOnly = window.location.hash === '#characters';
if (characterOnly) {
  document.body.classList.add('character-review');
  element('auditions-link').hidden = true;
  element('dialogue').hidden = true;
  element('character').hidden = false;
}
window.addEventListener('hashchange', () => {
  if ((window.location.hash === '#characters') !== characterOnly) window.location.reload();
});
let data, selected, draft;
let visible = 24;
let seriesBooks = [];
let selectedRole;

function add(parent, tag, text, className) {
  const child = document.createElement(tag);
  if (text !== undefined) child.textContent = text;
  if (className) child.className = className;
  parent.append(child);
  return child;
}

function options(select, list, value) {
  select.replaceChildren();
  for (const item of list) {
    const option = add(select, 'option', item.label);
    option.value = item.id;
  }
  if (list.some(item => item.id === value)) select.value = value;
}

async function request(path, payload) {
  const response = await fetch(path, payload ? {
    method: 'POST', headers: {'Content-Type': 'application/json'}, body: JSON.stringify(payload),
  } : undefined);
  const result = await response.json();
  if (!response.ok) throw new Error(result.error || 'The review could not be loaded.');
  return result;
}

function roleLabel(role) {
  const chapter = role.examples?.[0]?.chapter;
  return role.scope_scene != null && chapter ? role.label + ' · ' + chapter : role.label;
}

function byId(role) {
  const record = data.roles.find(row => row.id === role);
  return record ? roleLabel(record) : 'Undecided';
}

function listen(container, passage) {
  const audio = add(container, 'audio');
  audio.controls = true;
  audio.preload = 'none';
  audio.src = passage.audio;
  audio.addEventListener('error', () => {
    const message = 'The saved recording is unavailable for this revision.';
    if (audio.nextSibling?.textContent !== message) {
      const note = document.createElement('p');
      note.textContent = message;
      audio.after(note);
    }
  });
}

const feedbackAreas = [
  {id: 'biography', label: 'Biography'},
  {id: 'direction', label: 'Casting instructions'},
  {id: 'voice', label: 'Cast voice'}
];

function noteForm(container, fields, text, buttonText, path, payload, saved) {
  const revision = data.revision;
  const form = add(container, 'form');
  const select = add(add(form, 'label', fields.label), 'select');
  options(select, fields.options, fields.value);
  select.required = true;
  const comment = add(add(form, 'label', text), 'textarea');
  comment.required = true;
  comment.rows = 3;
  comment.maxLength = 1800;
  const submit = add(form, 'button', buttonText);
  submit.type = 'submit';
  const result = add(form, 'p', '', 'small');
  result.setAttribute('role', 'status');
  form.addEventListener('submit', async event => {
    event.preventDefault();
    submit.disabled = true;
    try {
      const entry = await request(path, {revision, ...payload(select.value, comment.value)});
      comment.value = '';
      result.textContent = saved(entry);
    } catch (error) {
      result.textContent = error.message;
    } finally {
      submit.disabled = false;
    }
  });
}

function reviewActor(card, role, example) {
  const review = characterOnly ? card : add(card, 'details');
  if (!characterOnly) add(review, 'summary', 'Review character and voice');
  if (role.recast_available) {
    const recast = add(review, 'button', 'Recast character');
    recast.type = 'button';
    recast.addEventListener('click', () => startEdit({role, recast: true}));
  }

  const recording = add(review, 'div', undefined, 'recording');
  add(recording, 'h4', 'Cast voice');
  if (role.saved_voice) {
    const revision = data.revision;
    add(recording, 'p', role.saved_voice.name, 'small');
    listen(recording, role.saved_voice);
    const approval = add(recording, 'div', undefined, 'casting-approval');
    const state = add(approval, 'p', undefined, 'small');
    state.setAttribute('role', 'status');
    const button = add(approval, 'button');
    button.type = 'button';
    const update = () => {
      state.textContent = role.casting_accepted ? 'Accepted' : 'Awaiting review';
      button.textContent = role.casting_accepted ? 'Undo acceptance' : 'Accept casting';
    };
    update();
    button.addEventListener('click', async () => {
      button.disabled = true;
      try {
        const result = await request('accept', {revision, role: role.id,
          reference_sha256: role.saved_voice.reference_sha256, accepted: !role.casting_accepted});
        role.casting_accepted = result.accepted;
        update();
        if (characterOnly) characterList();
      } catch (error) {
        state.textContent = error.message;
      } finally {
        button.disabled = false;
      }
    });
  } else {
    add(recording, 'p', 'A voice reference has yet to be saved for this role.', 'small');
  }
  if (example) {
    add(recording, 'h4', 'Rendered sample · ' + example.chapter);
    add(recording, 'blockquote', example.text);
    listen(recording, example);
  } else if (characterOnly) {
    add(recording, 'p', 'A rendered sample is unavailable for this revision.', 'small');
  }

  add(review, 'h4', 'Biography');
  const biography = role.biography;
  const paragraphs = biography?.sections?.map(row => row.text) || [];
  const remaining = new Set(biography?.unsummarized_claims || []);
  for (const claim of biography?.claims || []) {
    if (remaining.has(claim.id)) paragraphs.push(claim.statement);
  }
  for (const text of paragraphs) add(review, 'p', text);
  if (!paragraphs.length) {
    const chapter = role.examples?.[0]?.chapter;
    const description = role.id === 'narrator' ? 'Narrates the book.' :
      'A biography has yet to be saved for this role.' + (chapter ? ' Appears in ' + chapter + '.' : '');
    add(review, 'p', description, 'small');
  }
  add(review, 'h4', 'Casting instructions');
  const recorded = role.reference_request?.instruction;
  const direction = role.actor_proposal?.reference_direction;
  const entries = [
    ['Recorded voice request', recorded], ['Proposed direction', direction === recorded ? null : direction],
    ['Saved brief', role.brief], ['Suggested brief', role.brief ? null : role.suggested_brief]
  ];
  for (const [label, instruction] of entries) {
    if (!instruction) continue;
    add(review, 'p', label, 'small');
    add(review, 'p', instruction);
  }
  for (const source of role.voice_descriptions || []) add(review, 'p', source.source.text, 'small');
  const comments = add(review, 'div', undefined, 'feedback');
  add(comments, 'h4', 'Comments');
  const history = add(comments, 'div');
  const show = entry => {
    const label = feedbackAreas.find(area => area.id === entry.area).label;
    add(history, 'p', label + ' · Revision ' + entry.revision, 'small');
    add(history, 'p', entry.comment);
  };
  for (const entry of role.feedback) show(entry);
  noteForm(comments, {label: 'Review area', options: feedbackAreas, value: 'voice'}, 'Comment', 'Save comment',
    'comment', (area, comment) => ({role: role.id, area, comment}), entry => {
      if (!role.feedback.some(row => row.id === entry.id)) {
        role.feedback.push(entry);
        show(entry);
        if (characterOnly) characterList();
      }
      return 'Comment saved for this cast revision.';
    });
}

function openCharacter(role) {
  selectedRole = role;
  characterList();
  const panel = element('character');
  panel.replaceChildren();
  add(panel, 'h2', roleLabel(role));
  reviewActor(panel, role, role.rendered_sample);
}

function characterList() {
  const panel = element('roles');
  const search = element('cast-filter').value.trim().toLowerCase();
  const scroll = panel.scrollTop;
  panel.replaceChildren();
  for (const role of data.roles) {
    const label = roleLabel(role);
    const names = [label, ...(role.aliases || [])];
    if (search && !names.some(name => name.toLowerCase().includes(search))) continue;
    const choice = add(panel, 'button', label, 'role-choice');
    choice.type = 'button';
    if (role === selectedRole) choice.setAttribute('aria-current', 'true');
    if (role.casting_accepted) add(choice, 'span', 'Accepted', 'small');
    if (role.feedback.length) {
      const count = role.feedback.length;
      add(choice, 'span', count + (count === 1 ? ' comment' : ' comments'), 'small');
    }
    choice.addEventListener('click', () => {
      openCharacter(role);
      const heading = element('character').querySelector('h2');
      heading.tabIndex = -1;
      heading.focus();
    });
  }
  if (!panel.children.length) add(panel, 'p', 'No matching characters.', 'small');
  panel.scrollTop = scroll;
}

function castList() {
  const panel = element('roles');
  const search = element('cast-filter').value.trim().toLowerCase();
  const passages = new Map(data.passages.map(row => [row.id, row]));
  panel.replaceChildren();
  for (const role of data.roles) {
    if (search && !roleLabel(role).toLowerCase().includes(search)) continue;
    const card = add(panel, 'article', undefined, 'card');
    add(card, 'h3', roleLabel(role));
    add(card, 'p', String(role.spoken_words || 0) + ' planned words', 'small');
    if (role.actor_binding?.status === 'series_locked') {
      add(card, 'p', role.actor_binding.name + ' · series voice', 'small');
    } else if (role.actor_binding?.status === 'verified') {
      add(card, 'p', role.actor_binding.name + ' · designed for this book', 'small');
    } else if (role.voice) {
      add(card, 'p', role.voice, 'small');
      if (role.actor_binding?.reason) add(card, 'p', role.actor_binding.reason, 'small');
    }
    reviewActor(card, role, passages.get(role.saved_example));
    if (role.id !== 'narrator') {
      const edit = add(card, 'button', 'Edit role');
      edit.addEventListener('click', () => startEdit({role}));
      const merge = add(card, 'button', 'Merge role');
      merge.disabled = !data.roles.some(other => other.id !== 'narrator' && other.id !== role.id);
      merge.addEventListener('click', () => startEdit({role, merge: true}));
      const link = add(card, 'button', 'Link series actor');
      link.addEventListener('click', () => startEdit({role, series: true}));
    }
  }
}

function render() {
  const search = element('filter').value.trim().toLowerCase();
  const chapter = element('chapters').value;
  const speaker = element('speakers').value;
  const content = element('lines');
  content.replaceChildren();
  const rows = data.occurrences.filter(row =>
    (!chapter || row.parts.some(part => part.chapter === chapter)) &&
    (!speaker || (row.speaker || 'undecided') === speaker) &&
    (!search || row.parts.some(part => part.text.toLowerCase().includes(search))));
  element('matches').textContent = rows.length + (rows.length === 1 ? ' line' : ' lines');
  element('more').hidden = rows.length <= visible;
  const passages = new Map(data.passages.map((row, index) => [row.id, index]));
  const groups = new Map();
  for (const row of rows.slice(0, visible)) {
    const lead = row.speaker_challenge;
    let cards = content;
    if (lead) {
      const pair = JSON.stringify([lead.incumbent, lead.alternative]);
      if (!groups.has(pair)) {
        const group = add(content, 'details');
        const header = add(group, 'summary');
        groups.set(pair, {group, header, count: 0});
      }
      const entry = groups.get(pair);
      cards = entry.group;
      entry.count++;
      entry.header.textContent = byId(lead.incumbent) + ' → ' + byId(lead.alternative) +
        ' · review only · ' + entry.count + (entry.count === 1 ? ' line' : ' lines');
    }
    const card = add(cards, 'article', undefined, 'card');
    add(card, 'h3', (row.mixed ? 'Multiple speakers' : byId(row.speaker)) + ' · ' + row.parts[0].chapter);
    add(card, 'blockquote', row.parts.map(part => part.text).join(' '));
    if (row.speaker_challenge) {
      const lead = row.speaker_challenge;
      add(card, 'p', 'The single-line and exchange readings agree on this alternative. ' +
        (lead.witness ? 'Checked source link · ' + lead.witness.relation.replaceAll('_', ' ') + '. ' :
          'No corroborated source link. ') + 'The current reader is unchanged.', 'small');
    }
    if (row.suggested_speaker) {
      add(card, 'p', 'Review suggestion · ' + byId(row.suggested_speaker));
      add(card, 'p', 'The decision pass agrees with the text reviewer. The original proposal differed. ' +
        'Listen in context before assigning this line.', 'small');
    }
    if (row.shared_surname) {
      add(card, 'p', 'Shared surname in “' + row.shared_surname.words.trim() + '”. Possible speakers include ' +
        row.shared_surname.roles.map(byId).join(' or ') + '.', 'small');
      if (row.shared_surname.preceding_subject) {
        add(card, 'p', 'The preceding action names ' + byId(row.shared_surname.preceding_subject.speaker) + '.', 'small');
      }
    }
    if (row.candidates.length) {
      const candidates = add(card, 'details');
      add(candidates, 'summary', 'Speaker evidence');
      for (const candidate of row.candidates) {
        add(candidates, 'p', byId(candidate.speaker) + ' · ' +
          candidate.evidence.map(evidence => evidence.kind.replaceAll('_', ' ')).join(', '));
      }
    }
    if (row.utterances.length) {
      const context = add(card, 'details');
      add(context, 'summary', 'Listen in context');
      context.addEventListener('toggle', () => {
        if (!context.open || context.children.length > 1) return;
        const indices = row.utterances.map(uid => passages.get(uid));
        for (const passage of data.passages.slice(Math.max(0, Math.min(...indices) - 1), Math.max(...indices) + 2)) {
          add(context, 'p', passage.label + ' · ' + passage.text, 'small');
          listen(context, passage);
        }
      });
    }
    const edit = add(card, 'button', 'Edit speaker');
    edit.addEventListener('click', () => startEdit({line: row}));
  }
}

async function refresh() {
  data = await request(characterOnly ? 'characters' : 'data');
  element('title').textContent = data.title;
  element('revision').textContent = (characterOnly ? 'Cast review · ' : '') + 'Revision ' + data.revision;
  if (characterOnly) {
    if (data.roles.length) openCharacter(data.roles[0]);
    return;
  }
  castList();
  const chapters = [...new Set(data.occurrences.flatMap(row => row.parts.map(part => part.chapter)))];
  options(element('chapters'), [{id: '', label: 'All chapters'}, ...chapters.map(name => ({id: name, label: name}))],
    element('chapters').value);
  options(element('speakers'), [{id: '', label: 'All speakers'}, {id: 'undecided', label: 'Undecided'},
    ...data.roles.map(role => ({id: role.id, label: role.label}))], element('speakers').value);
  render();
}

function changesToFields() {
  const role = Boolean(selected.role);
  const series = selected.series === true;
  const merge = selected.merge === true;
  const recast = selected.recast === true;
  const split = element('operation').value === 'split';
  element('operation-row').hidden = role;
  element('target-row').hidden = !merge && (role || split);
  element('target-label').textContent = merge ? 'Keep this role and voice' : 'Speaker';
  element('name-row').hidden = series || merge || recast || (!role && !split);
  element('voice-row').hidden = series || merge || recast || (!role && !split);
  element('brief-row').hidden = series || merge || (!role && !split);
  element('reason-row').hidden = role && !recast;
  element('reason').required = !role || recast;
  element('series-book-row').hidden = !series;
  element('series-role-row').hidden = !series;
  element('preview').disabled = (series && !element('series-role').value) || (merge && !element('target').value);
  draft = null;
  element('apply').disabled = true;
  element('impact').replaceChildren();
}

function startEdit(selection) {
  selected = selection;
  seriesBooks = [];
  options(element('series-book'), []);
  options(element('series-role'), []);
  element('operation').value = 'reassign';
  const actor = data.roles.find(role => role.id === selection.line?.speaker);
  element('editor-title').textContent = selection.merge ? 'Merge ' + roleLabel(selection.role)
    : selection.recast ? 'Recast ' + selection.role.label
    : selection.series ? 'Link a series actor for ' + selection.role.label
    : selection.role ? 'Edit ' + selection.role.label : 'Change speaker';
  element('selection').textContent = selection.line?.parts.map(part => part.text).join(' ') || '';
  element('name').value = selection.role?.label || '';
  element('brief').value = selection.role?.brief || '';
  element('reason').value = '';
  element('edit-status').textContent = '';
  const targets = selection.merge
    ? data.roles.filter(role => role.id !== 'narrator' && role.id !== selection.role.id) : data.roles;
  options(element('target'), targets.map(role => ({id: role.id, label: roleLabel(role)})), selection.line?.speaker);
  const binding = selection.role?.actor_binding;
  const series = binding?.status === 'series_locked';
  const voices = [...data.inventory];
  if (selection.role) voices.unshift({id: '', label: 'Use automatic casting'});
  if (series) voices.unshift({id: selection.role.voice, label: 'Keep series voice · ' + binding.name});
  options(element('voice'), voices, selection.role ? (selection.role.configured_voice || '')
    : (actor?.configured_voice || 'narrator'));
  changesToFields();
  editor.showModal();
  if (selection.series) loadSeries(selection);
}

function seriesRoles() {
  const source = seriesBooks.find(book => book.id === element('series-book').value);
  options(element('series-role'), source?.roles || []);
  changesToFields();
}

async function loadSeries(selection) {
  const notice = element('edit-status');
  notice.textContent = 'Finding saved actors…';
  try {
    const result = await request('series');
    if (!editor.open || selected !== selection) return;
    seriesBooks = result.books;
    options(element('series-book'), seriesBooks.map(book => ({id: book.id, label: book.title + ' · ' + book.id})));
    seriesRoles();
    notice.textContent = seriesBooks.length ? '' : 'No other saved book has a prepared actor.';
  } catch (error) {
    if (editor.open && selected === selection) notice.textContent = error.message;
  }
}

function operation() {
  if (selected.recast) return {action: 'recast', role: selected.role.id,
    reason: element('reason').value.trim(), brief: element('brief').value.trim()};
  if (selected.merge) return {action: 'merge', role: selected.role.id, into: element('target').value};
  if (selected.series) return {action: 'series', role: selected.role.id,
    from_job: element('series-book').value, from_role: element('series-role').value};
  const voice = element('voice').value;
  const label = element('name').value.trim();
  const brief = element('brief').value.trim();
  if (selected.role) return {action: 'role', role: selected.role.id, voice, label, brief};
  const common = {occurrence: selected.line.id, reason: element('reason').value.trim()};
  if (element('operation').value === 'split') return {...common, action: 'split', label, voice, ...(brief ? {brief} : {})};
  return {...common, action: 'reassign', role: element('target').value};
}

element('edit').addEventListener('submit', async event => {
  event.preventDefault();
  const notice = element('edit-status');
  const change = {revision: data.revision, operation: operation()};
  changesToFields();
  notice.textContent = 'Checking the affected passages…';
  try {
    const result = await request('preview', change);
    if (!editor.open || JSON.stringify(change.operation) !== JSON.stringify(operation())) return;
    draft = {...change, preview_sha256: result.preview_sha256};
    const impact = element('impact');
    for (const row of result.affected) {
      const card = add(impact, 'div', undefined, 'card');
      for (const [change, passage] of [['Before', row.before], ['After', row.after]]) {
        if (!passage) continue;
        const parts = [change, passage.label];
        if (passage.voice && passage.voice !== passage.label) parts.push(passage.voice);
        if (passage.reference_pending) parts.push('New voice reference on resume');
        add(card, 'p', [...parts, passage.text].join(' · '));
      }
    }
    notice.textContent = result.affected.length + ' changed passages in this selection. ' +
      result.same_requests + ' of ' + result.total_requests + ' requests retain the same speech settings.';
    if (result.cast_dossier_refresh) {
      notice.textContent += ' Hamr will refresh the affected character dossiers when you resume.';
    }
    element('apply').disabled = false;
  } catch (error) {
    notice.textContent = error.message;
  }
});

element('apply').addEventListener('click', async () => {
  if (!draft) return;
  element('apply').disabled = true;
  try {
    const result = await request('apply', draft);
    editor.close();
    await refresh();
    element('notice').textContent = 'Saved revision ' + result.revision + '.';
    if (result.cast_tickets?.length) {
      const count = result.cast_tickets.length;
      element('notice').textContent += ' Recorded ' + count + (count === 1 ? ' speaker ticket.' : ' speaker tickets.');
    }
    if (result.cast_dossier_refresh) {
      element('notice').textContent += ' Resume to refresh character evidence and finish the book.';
    }
    add(element('notice'), 'code', ' ' + data.resume);
  } catch (error) {
    element('edit-status').textContent = error.message;
  }
});

element('edit').addEventListener('input', changesToFields);
element('series-book').addEventListener('change', seriesRoles);
element('close').addEventListener('click', () => editor.close());
element('more').addEventListener('click', () => { visible += 24; render(); });
element('cast-filter').addEventListener('input', () => {
  if (data) (characterOnly ? characterList : castList)();
});
for (const id of ['filter', 'chapters', 'speakers']) {
  element(id).addEventListener('input', () => { visible = 24; render(); });
}
refresh().catch(error => { element('notice').textContent = error.message; });
