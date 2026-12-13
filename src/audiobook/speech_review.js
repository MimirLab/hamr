'use strict';

const get = id => document.getElementById(id);
const filters = ['queue', 'reason', 'chapter', 'word', 'pattern', 'search'];
const pageSize = 12;
let review, page = 0, sampled = true, visibleDecisions = 12;

function element(tag, text) {
  const node = document.createElement(tag);
  if (text !== undefined && text !== null) node.textContent = text;
  return node;
}

function button(label, action) {
  const node = element('button', label);
  node.type = 'button';
  node.addEventListener('click', action);
  return node;
}

function audio(row) {
  const container = element('div');
  const url = `audio/${row.clip_key}/${row.pcm_sha256}.wav`;
  const load = button('Play recording', () => {
    const player = element('audio');
    player.controls = true;
    player.src = url;
    player.addEventListener('error', () => get('message').textContent = 'The exact recording could not be loaded. Reload the review or use the WAV export.');
    const link = element('a', 'Save WAV');
    link.href = url;
    link.download = `${row.utterance}.wav`;
    container.replaceChildren(player, element('br'), link);
    player.play().catch(() => {});
  });
  container.append(load);
  return container;
}

function passages() {
  return review.groups.flatMap(group => group.passages.map(row => ({...row, reason: group.reason, label: group.label})));
}

function options(id, items) {
  const select = get(id);
  const previous = select.value;
  for (const option of Array.from(select.options).slice(1)) option.remove();
  for (const [value, name] of items) select.add(new Option(name, value));
  if (Array.from(select.options).some(option => option.value === previous)) select.value = previous;
}

function distinct(rows, field) {
  return [...new Set(rows.map(row => row[field]))].map(value => [value, value]);
}

async function request(url, init) {
  const response = await fetch(url, init);
  const data = await response.json();
  if (!response.ok) throw Error([data.error, data.action].filter(Boolean).join(' '));
  return data;
}

async function decision(row, action, input, controls) {
  if (!input.value.trim()) {
    get('message').textContent = 'Add a note describing what you checked or heard.';
    input.focus();
    return;
  }
  for (const control of controls) control.disabled = true;
  try {
    const {utterance, clip_key, pcm_sha256} = row;
    review = await request('decision', {method: 'POST', headers: {'Content-Type': 'application/json'},
      body: JSON.stringify({action, group: row.group, reason: input.value, utterance, clip_key, pcm_sha256, revision: review.revision})});
    get('message').textContent = row.group ? 'Accepted the sampled mismatch group.' : `Saved your decision for ${utterance}.`;
    display();
  } catch (error) {
    get('message').textContent = error.message;
    for (const control of controls) control.disabled = false;
  }
}

function notes(row, actions) {
  const controls = [];
  const label = element('label', 'Review note');
  const input = element('input');
  input.maxLength = 1200;
  label.append(input);
  for (const [name, action] of actions) controls.push(button(name, () => decision(row, action, input, controls)));
  const container = element('div');
  container.append(label, ...controls);
  return container;
}

function commands(row) {
  const panel = element('details');
  panel.append(element('summary', 'Playback, WAV export and repair commands'), element('pre', row.play), element('pre', row.export),
    element('p', row.reason === 'planned_reading' ? 'Correct the planned reading from the source before generating a replacement.' : 'Retake if listening confirms a recording defect.'),
    element('pre', row.repair));
  return panel;
}

function passage(row) {
  const article = element('article');
  article.append(element('h3', `${row.utterance} · ${row.chapter}`), element('p', row.label));
  if (row.listen_for.length) article.append(element('p', 'Listen for “' + row.listen_for.join('” · “') + '”'));
  const reading = element('div');
  reading.className = 'reading';
  const fields = [['Source', row.source.map(block => block.text).join('\n\n')],
    ['Intended reading', row.intended], ['Verifier transcript' + (row.observer ? ' · ' + row.observer : ''),
      row.transcript ?? 'Unavailable for this recording.']];
  if (row.second_transcript !== null) fields.push(['Additional verifier transcript', row.second_transcript]);
  for (const [label, text] of fields) {
    const column = element('div');
    column.append(element('h4', label), element('p', text || 'No words recovered.'));
    reading.append(column);
  }
  article.append(reading, audio(row));
  const evidence = element('details');
  evidence.append(element('summary', 'Flag details and uncertainty'));
  for (const text of [...row.flags, ...row.warnings]) evidence.append(element('p', text));
  evidence.append(element('p', 'PCM SHA-256 ' + row.pcm_sha256));
  article.append(evidence, commands(row), notes(row, [['Accept this take', 'accept'],
    ['Report recording problem', 'recording'], ['Report planned reading problem', 'planned_reading']]));
  return article;
}

function samples(rows) {
  const remaining = [...new Map(rows.map(row => [row.pcm_sha256, row])).values()];
  const chosen = [];
  // Prefer different voices and chapters, then longer takes for context.
  while (remaining.length && chosen.length < 3) {
    const novelty = row => Number(!chosen.some(r => r.speaker === row.speaker)) * 2
      + Number(!chosen.some(r => r.chapter === row.chapter));
    remaining.sort((a, b) => novelty(b) - novelty(a) || b.audio_seconds - a.audio_seconds);
    chosen.push(remaining.shift());
  }
  return chosen;
}

function patternCard(rows, group) {
  const panel = element('article');
  panel.append(element('h3', rows[0].review_pattern + ' ×' + rows.length),
    element('p', 'The same transcript difference can have different causes. Check each voice and listen for a repeated pronunciation problem.'));
  for (const row of samples(rows)) panel.append(passage(row));
  panel.append(button(`Show all ${rows.length} matching passages`, () => {
    get('pattern').value = rows[0].review_pattern;
    sampled = false;
    page = 0;
    renderFlags();
  }));
  if (group) panel.append(notes({group: group.id}, [[`Accept this word in all ${rows.length} passages`, 'accept_group']]));
  return panel;
}

function wordReview(group, rows) {
  const panel = element('article');
  const scope = new Set(rows.map(row => row.utterance));
  const complete = group.members.every(m => scope.has(m.utterance));
  const variants = group.variants.map(words => words.join(' ')).join(' / ');
  panel.append(element('h3', group.label), element('p', 'All reported variants · ' + variants));
  if (complete) {
    panel.append(element('p', 'Check each variant and voice below. A group decision covers this word across every listed passage. Other disputes stay open.'),
      notes({group: group.id}, [[`Accept this word in all ${group.count} passages`, 'accept_group']]));
  } else {
    panel.append(element('p', 'Other filters hide some passages. Only individual decisions are available.'));
  }
  return panel;
}

function renderFlags() {
  const query = get('search').value.trim().toLowerCase();
  const word = review.word_groups.find(group => group.id === get('word').value);
  const scope = word && new Set(word.members.map(member => member.utterance));
  const rows = passages().filter(row => (!scope || scope.has(row.utterance)) && ['queue', 'reason', 'chapter', 'pattern'].every(field =>
    !get(field).value || (field === 'pattern' ? row.review_pattern || row.pattern : row[field]) === get(field).value)
    && (!query || [row.utterance, row.intended, row.transcript, row.second_transcript, ...row.source.map(b => b.text)]
      .some(value => value && value.toLowerCase().includes(query))));
  get('word-review').replaceChildren(...(word ? [wordReview(word, rows)] : []));
  const items = new Map();
  for (const row of rows) {
    const id = sampled && row.review_pattern || row.utterance;
    if (!items.has(id)) items.set(id, []);
    items.get(id).push(row);
  }
  const displayed = [...items.values()];
  const total = Math.max(1, Math.ceil(displayed.length / pageSize));
  page = Math.min(page, total - 1);
  const minutes = rows.reduce((sum, row) => sum + (row.audio_seconds || 0), 0) / 60;
  get('counts').textContent = `${rows.length} matching passages · ${minutes.toFixed(1)} known audio minutes · ${items.size} review items`
    + (sampled ? ' · up to three samples per recurring difference' : '');
  get('sample').textContent = sampled ? 'Show every passage' : 'Group recurring differences';
  const current = displayed.slice(page * pageSize, (page + 1) * pageSize);
  // A word approval may span other variants, chapters or additional edits.
  // Offer it here only when the displayed pattern is the complete exact group.
  const approvals = new Map();
  for (const group of review.word_groups || []) {
    for (const member of group.members) approvals.set(member.utterance, group);
  }
  const cards = current.map(members => {
    if (members.length === 1) return passage(members[0]);
    const ids = new Set(members.map(row => row.utterance));
    const group = approvals.get(members[0].utterance);
    const complete = group && group.members.length === ids.size && group.members.every(m => ids.has(m.utterance));
    return patternCard(members, complete && !word ? group : null);
  });
  get('passages').replaceChildren(...cards);
  get('page').textContent = `${page + 1} / ${total}`;
  get('previous').disabled = page === 0;
  get('next').disabled = page + 1 >= total;
}

function renderHistory() {
  const cards = review.history.slice(0, visibleDecisions).map(row => {
    const node = element('article');
    node.append(element('h3', `${row.utterance} · ${row.decision}` + (row.status ? ` · ${row.status}` : '')),
      element('p', row.reason), element('p', 'PCM SHA-256 ' + row.pcm_sha256), audio(row));
    if (row.current_key && (row.decision === 'Accepted' || row.status === 'accepted')) {
      const actions = [['Reopen as recording problem', 'recording']];
      if (row.can_report_planned_reading) actions.push(['Reopen as planned reading problem', 'planned_reading']);
      if (row.current_utterance !== row.utterance) node.append(element('p', 'Now ' + row.current_utterance));
      node.append(notes({...row, utterance: row.current_utterance}, actions));
    }
    return node;
  });
  get('decisions').replaceChildren(...(cards.length ? cards : [element('p', 'No decisions saved yet.')]));
  get('more').hidden = visibleDecisions >= review.history.length;
}

function display() {
  get('title').textContent = review.title;
  const holds = review.unmapped_readings.map(row => row.utterance + ' · ' + row.reason);
  get('status').textContent = [review.job, 'revision ' + review.revision, review.count + (review.all_differences ? ' diagnostic differences' : ' speech alerts'), 'Listening is optional',
    ...holds.map(detail => 'Unmapped planned reading ' + detail)].join(' · ');
  options('queue', Object.entries(review.workload.queues).map(([label, count]) => [label, `${label} (${count})`]));
  options('reason', review.groups.map(group => [group.reason, `${group.label} (${group.count})`]));
  const rows = passages();
  options('chapter', distinct(rows, 'chapter'));
  options('word', [...review.word_groups].sort((a, b) => b.count - a.count).map(group => [group.id, group.label]));
  options('pattern', distinct(rows.map(row => ({pattern: row.review_pattern || row.pattern})), 'pattern'));
  get('commands').replaceChildren(element('p', 'Planned file: ' + review.planned_output),
    ...Object.entries(review.commands).map(([label, command]) => {
      const section = element('div');
      section.append(element('p', label.charAt(0).toUpperCase() + label.slice(1)), element('pre', command));
      return section;
    }));
  renderFlags();
  renderHistory();
}

async function reload() {
  try {
    review = await request('data');
    display();
  } catch (error) {
    get('message').textContent = error.message;
  }
}

for (const id of filters) get(id).addEventListener('input', () => { if (review) { page = 0; renderFlags(); } });
get('sample').onclick = () => { if (review) { sampled = !sampled; page = 0; renderFlags(); } };
get('previous').onclick = () => { if (review) { page--; renderFlags(); } };
get('next').onclick = () => { if (review) { page++; renderFlags(); } };
get('more').onclick = () => { if (review) { visibleDecisions += pageSize; renderHistory(); } };
get('reload').onclick = reload;
reload();
