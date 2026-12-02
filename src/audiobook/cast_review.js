'use strict';

const element = id => document.getElementById(id);
const editor = element('editor');
let data, selected, draft;
let visible = 24;
let seriesBooks = [];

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

function castList() {
  const panel = element('roles');
  panel.replaceChildren();
  for (const role of data.roles) {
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
    if (role.suggested_brief || role.brief) {
      const details = add(card, 'details');
      add(details, 'summary', 'Voice brief');
      add(details, 'p', role.brief || role.suggested_brief);
      for (const source of role.voice_descriptions || []) add(details, 'p', source.source.text, 'small');
    }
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
  const rows = data.occurrences.filter(row =>
    (!chapter || row.parts.some(part => part.chapter === chapter)) &&
    (!speaker || (row.speaker || 'undecided') === speaker) &&
    (!search || row.parts.some(part => part.text.toLowerCase().includes(search))));
  const content = element('lines');
  content.replaceChildren();
  element('matches').textContent = rows.length + (rows.length === 1 ? ' line' : ' lines');
  element('more').hidden = rows.length <= visible;
  const passages = new Map(data.passages.map((row, index) => [row.id, index]));
  for (const row of rows.slice(0, visible)) {
    const card = add(content, 'article', undefined, 'card');
    add(card, 'h3', (row.mixed ? 'Multiple speakers' : byId(row.speaker)) + ' · ' + row.parts[0].chapter);
    add(card, 'blockquote', row.parts.map(part => part.text).join(' '));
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
  data = await request('data');
  element('title').textContent = data.title;
  element('revision').textContent = 'Revision ' + data.revision;
  const chapters = [...new Set(data.occurrences.flatMap(row => row.parts.map(part => part.chapter)))];
  options(element('chapters'), [{id: '', label: 'All chapters'}, ...chapters.map(name => ({id: name, label: name}))],
    element('chapters').value);
  options(element('speakers'), [{id: '', label: 'All speakers'}, {id: 'undecided', label: 'Undecided'},
    ...data.roles.map(role => ({id: role.id, label: role.label}))], element('speakers').value);
  castList();
  render();
}

function changesToFields() {
  const role = Boolean(selected.role);
  const series = selected.series === true;
  const merge = selected.merge === true;
  const split = element('operation').value === 'split';
  element('operation-row').hidden = role;
  element('target-row').hidden = !merge && (role || split);
  element('target-label').textContent = merge ? 'Keep this role and voice' : 'Speaker';
  element('name-row').hidden = series || merge || (!role && !split);
  element('voice-row').hidden = series || merge || (!role && !split);
  element('brief-row').hidden = series || merge || (!role && !split);
  element('reason-row').hidden = role;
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
for (const id of ['filter', 'chapters', 'speakers']) {
  element(id).addEventListener('input', () => { visible = 24; render(); });
}
refresh().catch(error => { element('notice').textContent = error.message; });
