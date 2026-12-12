import {sample, readings} from './sample.js';

const $ = selector => document.querySelector(selector);
const all = selector => [...document.querySelectorAll(selector)];
const main = $('#content'), audio = $('#audio'), modal = $('#modal');
const escape = value => String(value ?? '').replace(/[&<>"']/g, c =>
  ({'&':'&amp;', '<':'&lt;', '>':'&gt;', '"':'&quot;', "'":'&#39;'})[c]);
const icon = name => `<svg class="glyph" aria-hidden="true"><use href="icons.svg#${name}"/></svg>`;
const button = (action, glyph, label, cls='', value='') =>
  `<button type="button" class="${cls}" data-act="${action}" data-value="${escape(value)}">${glyph ? icon(glyph) : ''}${escape(label)}</button>`;
const newBook = `<a class="btn primary" href="#new">${icon('plus')}New book</a>`;
const knot = `<div class="divider">${icon('knot')}</div>`;
const searchBox = (label, id='search') => `<label class="search">${icon('search')}<input type="search" id="${id}" placeholder="${label}" aria-label="${label}"></label>`;
const plural = (n, text) => `${n} ${text}${n === 1 ? '' : 's'}`;
const duration = n => n < 1 ? 'Under a minute' : `About ${Math.round(n)} min`;
const clock = n => (n>=3600?Math.floor(n/3600)+':':'')+`${String(Math.floor(n/60)%60).padStart(n>=3600?2:1,'0')}:${String(Math.floor(n%60)).padStart(2,'0')}`;
const titleCase = str => str[0].toUpperCase() + str.slice(1).replaceAll('_',' ');
const pages = ['books','series','voices','jobs','system'];
const tabs = ['overview','source','cast','performance','review','editions'];
let catalog, book, role, passage, tab, view, generation = 0, messageTimer, refreshTimer;
let queue = [], index = 0, lastPreview, activeTask = '', narrator = '';
// Keep a book in this tab while its reader browses voices. Never persist draft manuscripts.
let draft = {};
const demo = () => book?.id === 'sample';
const ready = () => catalog.engine && catalog.checks;
const status = b => ({rendering:'Recording checkpoint',assembling:'Assembly checkpoint'})[b.status] || titleCase(b.status);
const badge = (text, glyph='') => `<span class="badge">${glyph ? icon(glyph) : ''}${escape(text)}</span>`;
const nav = (items, selected, path) => items.map(id =>
  `<a href="#${path}${id}" ${id===selected?'aria-current="page"':''}>${path?'':icon(id)}${titleCase(id)}</a>`).join('');

async function request(path, init) {
  const response = await fetch(path, init);
  const data = await response.json();
  if (!response.ok) throw new Error([data.error, data.action].filter(Boolean).join(' '));
  return data;
}
const post = (path, value) => request(path,{method:'POST', headers:{'Content-Type':'application/json'}, body:JSON.stringify(value)});
function notice(text) {
  clearTimeout(messageTimer);
  $('#notice').hidden = false;
  $('#notice').textContent = text;
  messageTimer = setTimeout(() => $('#notice').hidden = true, 6500);
}
function dialog(title, body) {
  modal.innerHTML = `<div class="row"><h2 id="modal-title">${escape(title)}</h2>
     <button type="button" class="icon" data-act="dismiss" aria-label="Close dialog">${icon('x')}</button></div>
     ${body}<p class="error" role="alert"></p>`;
  if (!modal.open) modal.showModal();
}
function problem(error) {
  const target = modal.open ? $('#modal .error') : $('#form-error');
  if (target) target.textContent = error.message;
  else dialog('Something needs attention', `<p>${escape(error.message)}</p>${button('dismiss',null,'Close')}`);
}
function header(title, subtitle, crumb = '') {
  document.title = title + ' · hamr';
  $('#head').innerHTML = `<div class="banner"><div class="heading">
    ${crumb ? `<div class="crumb"><a href="#books">Books</a>${icon('right')}${escape(crumb)}</div>` : ''}
    <h1>${escape(title)}</h1><p>${escape(subtitle)}</p></div>${view === 'new' ? '' : newBook}</div>
    ${view==='book' ? `<nav class="tabs" aria-label="Book">${nav(tabs,tab,book.id+'/')}</nav>` : ''}`;
  $('#main-nav').innerHTML = nav(pages, view==='book'||view==='new'?'books':view, '');
  $('.tabs [aria-current]')?.scrollIntoView({block:'nearest', inline:'nearest'});
}
function bookHeader() {
  header(book.title, demo() ? 'A sample story · Read by Nigel Thornberry' :
    [book.full?'Full Cast':'Single narrator',book.narrator, 'Revision ' + book.revision].filter(Boolean).join(' · '),
    demo() ? 'Sample book' : book.format.toUpperCase());
}
function listFilter(container, input) {
  const rows = all(container+' [data-search]');
  input.oninput = () => {
    const q = input.value.toLowerCase().trim();
    for (const row of rows) row.hidden = !row.dataset.search.toLowerCase().includes(q);
    $(container+' .no-match').hidden = rows.some(row => !row.hidden);
  };
}
const noMatch = '<p class="muted no-match" hidden>No matches. Try a different search.</p>';
function details(items) {
  return '<dl>'+items.map(([label,value]) => `<div><dt>${escape(label)}</dt><dd>${escape(value)}</dd></div>`).join('')+'</dl>';
}

// One player follows the listener between screens.
function syncPlayer() {
  const track = queue[index], playing = !audio.paused;
  $('#player').hidden = !track;
  document.body.classList.toggle('listening', !!track);
  $('#play').innerHTML = icon(playing?'pause':'play');
  $('#play').ariaLabel = playing?'Pause':'Play';
  $('#next').hidden = queue.length < 2;
  for (const btn of all('[data-audio]')) {
    const active = playing && btn.dataset.audio === track?.src;
    btn.classList.toggle('playing',active);
    btn.ariaLabel = (active ? 'Pause' : btn.dataset.label) + ' · ' + btn.dataset.title;
    btn.innerHTML = icon(active?'pause':'play')+(active ? 'Pause' : escape(btn.dataset.label));
  }
}
function timeUpdate() {
  const seconds = audio.duration || 0;
  $('#time').textContent = clock(audio.currentTime)+' / '+clock(seconds);
  $('#seek').max = seconds || 1;
  $('#seek').value = audio.currentTime;
  $('#seek').setAttribute('aria-valuetext',$('#time').textContent);
  $('#seek').style.setProperty('--filled',(audio.currentTime/(seconds||1)*100)+'%');
}
function listen(tracks, at=0, start=true) {
  if (!tracks[at]) return;
  const changed = tracks[at].src !== queue[index]?.src;
  queue = tracks; index = at;
  const track = tracks[at];
  if (changed) {
    audio.src = track.src;
    audio.defaultPlaybackRate = audio.playbackRate = Number($('#speed').value);
  }
  $('#track b').textContent = track.title;
  $('#track span').textContent = track.subtitle;
  if (start) {
    if (!changed && !audio.paused) audio.pause();
    else audio.play().catch(error => { if (error.name!=='AbortError') notice('Unable to play this recording. Refresh the book and try again.'); });
  }
  syncPlayer();
}
function playButton(track, label='Listen', cls='') {
  return `<button type="button" data-act="listen" data-audio="${escape(track.src)}" data-title="${escape(track.title)}"
    data-sub="${escape(track.subtitle)}" data-label="${escape(label)}" class="${cls}">${icon('play')}${escape(label)}</button>`;
}
function playFrom(btn) {
  const group = btn.closest('[data-playlist]');
  const rows = group ? [...group.querySelectorAll('[data-audio]')].filter(el=>!el.closest('[hidden]')) : [btn];
  if (readings.some(t=>t.src===btn.dataset.audio)) {
    listen(readings, readings.findIndex(t=>t.src===btn.dataset.audio));
  } else listen(rows.map(({dataset:d})=>({src:d.audio,title:d.title,subtitle:d.sub})), rows.indexOf(btn));
}
$('#play').onclick = () => listen(queue,index);
$('#back').onclick = () => audio.currentTime = Math.max(0,audio.currentTime-10);
$('#next').onclick = () => listen(queue,(index+1)%queue.length);
$('#seek').oninput = event => audio.currentTime = Number(event.target.value);
$('#speed').onchange = event => audio.defaultPlaybackRate = audio.playbackRate = Number(event.target.value);
$('#mute').onclick = () => { if (!audio.volume) audio.volume=1; else audio.muted=!audio.muted; };
$('#volume').oninput = event => { audio.volume=Number(event.target.value); audio.muted=false; };
function volume() {
  $('#volume').value = audio.muted ? 0 : audio.volume;
  $('#volume').style.setProperty('--filled',$('#volume').value*100+'%');
  $('#mute').innerHTML = icon(Number($('#volume').value)?'volume':'mute');
  $('#mute').ariaLabel = Number($('#volume').value)?'Mute':'Unmute';
}
$('#close').onclick = () => {
  queue=[]; index=0; audio.pause(); audio.removeAttribute('src'); audio.load(); syncPlayer();
};
$('#back').innerHTML = icon('back'); $('#next').innerHTML = icon('next'); $('#close').innerHTML = icon('x');
audio.onplay=audio.onpause=syncPlayer;
audio.ontimeupdate=audio.ondurationchange=timeUpdate;
audio.onvolumechange=volume;
volume();

function avatar(r) {
  return `<span aria-hidden="true" class="avatar ${demo()?r.id:''}">${demo()?'':escape(r.name[0])}</span>`;
}
function samplePlayback() {
  if (tab==='cast' && ['ivo','ferry'].includes(role.id)) return `<div class="recording">
    <h3>${icon('feather')}Story sketch</h3><p>This character appears in the written lead-in. The recorded excerpt follows Mara and the narrator.</p>
    <a class="text-link" href="#sample/performance">Compare the readings ${icon('arrow')}</a></div>`;
  return `<div class="recording">
    <h3>${icon('wave')}Listen to the scene</h3>
    <p>One narrator, two readings. Listen for the whisper.</p>
    <div class="actions">${playButton(readings[0],'Expressive','primary')}${playButton(readings[1],'Plain reading')}</div></div>`;
}
const advanced = kind => `<a class="btn" target="_blank" rel="noopener" href="review/${kind}/${book.id}">${icon('link')}${kind==='cast'?'Full cast editor':'Speech review'}</a>`;
const trackFor = line => ({src:line.audio, title:line.chapter, subtitle:roleName(line.role)+' · Scene playback'});
const roleName = id => book.roles.find(r=>r.id===id)?.name || 'Unknown';
function actorRecording(r, line) {
  const reference = {src:r.reference, title:r.name, subtitle:(r.voice || 'Actor') + ' · Voice reference'};
  return `<div class="recording"><h3>${icon('wave')}Voice reference</h3>
    <p>${escape(r.voice||'No recording has been saved for this role yet.')}</p>
    <div class="actions">${r.reference?playButton(reference,'Play voice','primary'):''}
      ${line?.audio ? playButton(trackFor(line),'Hear in scene'):''}
      ${r.id!=='narrator'?button('edit','edit','Edit casting'):''}</div></div>`;
}
function castPage(selected, requested) {
  role = book.roles.find(r=>r.id===selected) || book.roles[demo()?1:0];
  const lines = book.lines.filter(l=>l.role===role.id);
  passage = lines.find(l=>l.id===requested && requested) || lines.find(l=>l.audio) || lines[0];
  const roster = book.roles.map(r=>`<a href="#${book.id}/cast/${encodeURIComponent(r.id)}" data-search="${escape(r.name)}"
    ${r===role?'aria-current="true"':''}>${avatar(r)}<span><b>${escape(r.name)}</b>
    <small>${escape(r.part||r.voice||'Awaiting voice')}</small></span>${icon('right')}</a>`).join('');
  main.innerHTML = `<div class="cast-grid">
    <section class="panel roster"><div class="row"><h2>Characters</h2><span class="count">${book.roles.length}</span></div>
      ${searchBox('Find a character')}<div id="roles">${roster}${noMatch}</div>
      <div class="roster-end">${demo()?`<h3>${icon('listen')}Voice library</h3><p>Try a different narrator for your own story.</p>
        <a class="text-link" href="#voices">Explore voices ${icon('arrow')}</a>`:book.full?advanced('cast'):'<a class="text-link" href="#voices">Explore voices</a>'}</div>
    </section>
    <section class="panel character" id="character">
      <div class="profile">${avatar(role)}<div><h2>${escape(role.name)}</h2>
        <i>${escape(role.part||role.voice||'Character voice')}</i></div>
        ${demo()?badge('Sample cast','spark'):role.accepted?badge('Accepted','check'):role.voice?badge('Voice saved','voices'):''}</div>
      ${knot}
      ${role.portrait?`<h3>Creative portrait</h3><p class="prose">${escape(role.portrait)}</p>`:''}
      <section class="directions"><h3>Casting direction</h3>
      ${details([[demo()?'Lasting voice':'Voice direction',role.direction || role.voice || 'Not yet assigned'],
        [demo()?'In this scene':role.brief?'Saved brief':'Suggested brief',role.brief||role.suggestion||'Follow the narrator’s reading.']])}</section>
      ${demo() ? samplePlayback() : actorRecording(role,passage)}
    </section>
    <section class="panel source-side"></section></div>`;
  listFilter('.roster',$('#search'));
  sourceSide(lines);
  $('#roles [aria-current]')?.scrollIntoView({block:'nearest',inline:'nearest'});
  if (selected && matchMedia('(max-width: 760px)').matches) $('#character').scrollIntoView({block:'start'});
}
function sourceSide(lines) {
  const pos = lines.indexOf(passage);
  const source = book.blocks.find(b => passage?.blocks.includes(b.id));
  $('.source-side').innerHTML = `<h2>Source material</h2>${!passage?'<p>No passages assigned.</p>':`
    <p class="chapter">${escape(passage.chapter)}</p>
    <blockquote>${escape(source?.source || passage.text)}</blockquote>
    ${source?`<a class="text-link" href="#${book.id}/source/${encodeURIComponent(source.id)}">Open source passage ${icon('link')}</a>`:''}
    <section><h3>Performance</h3>${details([['Speaker',role.name],['Delivery',titleCase(passage.delivery || 'natural')],
      ['Reading',source?.source===passage.text?'Source wording':'Planned speech']])}</section>
    ${lines.length>1?`<div class="stepper">${button('prevLine','right','Previous passage','icon prev')}
        <span>${pos+1} of ${lines.length} passages</span>${button('nextLine','right','Next passage','icon')}</div>`:''}
    ${!demo() && passage.audio?playButton(trackFor(passage),'Play passage'):''}`}`;
  syncPlayer();
}
function editCasting() {
  dialog('Edit casting', `<form id="edit-form">
    <p>${escape(role.name)} · ${escape(book.title)}</p>
    <label>Voice<select id="voice"><option value="">Automatic</option><option value="narrator">Use narrator</option>${voiceOptions()}</select></label>
    <div class="audition"></div>
    <label>Character brief<textarea id="brief" rows="4" maxlength="900">${escape(role.brief)}</textarea></label>
    <p class="muted">A brief records your direction. Changing the voice can replace recordings. You’ll see which passages are affected first.</p>
    <button class="primary">Preview changes ${icon('arrow')}</button></form>`);
  if (role.choice && ![...$('#voice').options].some(o=>o.value===role.choice)) $('#voice').add(new Option('Keep current voice',role.choice));
  $('#voice').value = role.choice || '';
  $('#voice').onchange = () => audition($('#voice').value, 'Hear voice');
  $('#voice').onchange();
  $('#edit-form').onsubmit = event => {
    event.preventDefault();
    const operation = {action:'role', role:role.id};
    if ($('#voice').value !== (role.choice||'')) operation.voice = $('#voice').value;
    if ($('#brief').value.trim() !== (role.brief || '')) operation.brief = $('#brief').value.trim();
    if (Object.keys(operation).length===2) return problem(new Error('Choose a different voice or change the brief first.'));
    const value = {revision:book.revision, operation};
    busy(event.submitter, 'Checking passages…', async () => {
      const preview = await post('book/'+book.id+'/preview', value);
      if (!modal.open || !event.target.isConnected) return;
      lastPreview = {...value,preview_sha256:preview.preview_sha256};
      dialog('Review changes', `<p>${escape(role.name)} · ${plural(preview.affected.length,'changed passage')}. ${preview.same_requests} of ${preview.total_requests} recording requests can stay the same.</p>
        <ul>${preview.affected.slice(0,6).map(a=>`<li>${escape((a.after||a.before).text)}</li>`).join('')}</ul>
        ${preview.affected.length>6?`<p>And ${preview.affected.length-6} more.</p>`:''}
        <div class="actions">${button('apply','check','Apply changes','primary')}${button('dismiss',null,'Cancel')}</div>`);
    });
  };
}

function passagePage(source, focus) {
  const rows = source ? book.blocks : book.lines;
  const target = focus && rows.find(r=>r.id===focus);
  let page = target ? Math.floor(rows.indexOf(target)/30) : 0;
  main.innerHTML = `<section class="panel reading"><div class="row"><h2>${source?'Source text':'Performance'}</h2>
    ${searchBox(source?'Find source text':'Find a line or speaker')}</div>
    ${demo() && !source ? samplePlayback() : ''}
    <div class="row"><label>Chapter <select id="chapter"><option value="">All chapters</option>${book.chapters.map(c=>`<option>${escape(c)}</option>`).join('')}</select></label>
    <span id="matches"></span></div><div id="results" data-playlist></div>
    <div class="actions">${button('prevPage',null,'Previous')}<span id="pages"></span>${button('nextPage',null,'Next')}</div></section>`;
  const render = () => {
    const query = $('#search').value.toLowerCase().trim();
    const list = rows.filter(r=>(!$('#chapter').value || r.chapter===$('#chapter').value)
      && (source?r.source:r.text+' '+roleName(r.role)).toLowerCase().includes(query));
    const max = Math.max(Math.ceil(list.length/30),1);
    page = Math.max(0, Math.min(page,max-1));
    $('#matches').textContent = plural(list.length,'passage');
    $('#pages').textContent = `Page ${page+1} of ${max}`;
    $('[data-act=prevPage]').disabled = !page;
    $('[data-act=nextPage]').disabled = page===max-1;
    $('#results').innerHTML = list.slice(page*30,page*30+30).map(r => `<article ${r===target?'class="selected"':''}>
      <div class="line-meta">${escape(r.chapter)}${source?'':` · <a href="#${book.id}/cast/${encodeURIComponent(r.role)}/${r.id||''}">${escape(roleName(r.role))}</a>
      · ${escape(titleCase(r.delivery || 'natural'))}`}</div><p>${escape(source?r.source:r.text)}</p>
      ${!source && r.direction?`<p class="muted">${escape(r.direction)}</p>`:''}
      ${r.audio?playButton(trackFor(r),'Play take'):''}</article>`).join('') || '<p>No passages match.</p>';
    syncPlayer();
  };
  $('#search').oninput = $('#chapter').onchange = () => {page=0; render();};
  for (const [name,delta] of [['prevPage',-1],['nextPage',1]]) {
    $('[data-act='+name+']').onclick = () => {page+=delta;render();main.scrollIntoView();};
  }
  render();
  $('#results .selected')?.scrollIntoView({block:'center'});
}
function recordAction() {
  if (book.status==='ready') {
    const edition = {src:book.download.replace('/edition','/stream'), title:book.title, subtitle:'Edition '+book.revision};
    return `${audio.canPlayType('audio/mp4') ? playButton(edition,'Play edition','primary') : ''}<a class="btn" href="${book.download}" download>${icon('download')}Save M4B</a>`;
  }
  if (!ready()) return '<a class="btn primary" href="#system">Set up speech</a>';
  if (activeTask) return '<a class="btn" href="#jobs">See recording jobs</a>';
  if (book.status==='cancelled') return '';
  return button('resume','voices',book.status==='queued'?'Create audiobook':'Resume recording','primary');
}
function bookPage(id, focus) {
  if (tab==='cast') return castPage(id,focus);
  if (tab==='performance'||tab==='source') return passagePage(tab==='source',id);
  if (demo()) {
    const intro = {
      overview:['A story to try','Mara has one lantern, one passenger and seconds to get across the river. Explore the imagined cast, then listen to the same narrator read the pivotal scene two ways.'],
      review:['What do you hear?', 'Listen for the change in volume around “she whispered”. Does the warning sound urgent enough? These two readings are here for comparison.'],
      editions:['The lantern recordings','This sample includes two short readings by Nigel Thornberry. Create a book with your own manuscript to export a chaptered M4B.']
    }[tab];
    main.innerHTML = `<section class="panel narrow"><h2>${intro[0]}</h2><p class="prose">${intro[1]}</p>${knot}
      ${samplePlayback()}<div class="actions">${tab==='editions'?readings.map(t=>`<a href="${t.src}" class="text-link" download>${icon('download')}${t.subtitle.split(' · ')[0]} MP3</a>`).join(''):
      '<a href="#sample/cast" class="text-link">Meet the cast</a><a href="#sample/source" class="text-link">Read along</a>'}</div></section>`;
    return;
  }
  const holds = book.holds+book.issues.length;
  const metrics = details([['Status',status(book)],['Chapters',book.chapters.length],['Reading time',duration(book.minutes)],
    ['Passages',book.lines.length],['Saved clips',book.lines.filter(l=>l.audio).length],['For review',holds]]);
  const issues = `<h2>Review</h2><p>${plural(book.issues.length,'source issue')} · ${plural(book.holds,'speech check')} on hold</p>
    ${book.issues.map(i=>`<p>${escape(i.reason || i.message || i.issue || 'Check the reading plan.')}</p>`).join('')}
    ${book.reader_pairs ? `<p>${plural(book.reader_pairs,'reader comparison')} across ${plural(book.reader_lines,'line')}. Open the cast editor to listen. Each line keeps its current reader until you change it.</p>` : ''}
    <p>Open the detailed review to listen and record decisions about exact takes. Use the cast editor to correct a speaker.</p>
    <div class="actions">${advanced('speech')}${book.full ? advanced('cast') : ''}</div>`;
  const edition = `<h2>Edition ${book.revision}</h2><p>${book.status==='ready'?'Your chaptered audiobook is saved here.':'HAMR will save the finished M4B and companion together on this computer.'}</p>
    <code>${escape(book.output)}</code>
    ${book.error?`<p class="error">${escape(book.error.message)} ${escape(book.error.action)}</p>`:''}
    <div class="actions">${recordAction()}${holds?`<a class="btn" href="#${book.id}/review">Review issues</a>`:''}</div>`;
  main.innerHTML = `<div class="columns"><section class="panel"><div class="row"><h2>Reading plan</h2>${button('refresh',null,'Refresh','text-link')}</div>
    ${metrics}<a class="text-link" href="#${book.id}/cast">Meet the cast ${icon('arrow')}</a></section>
    <section class="panel">${tab==='review'?issues:edition}</section></div>`;
}
const tutorial = `<a class="tutorial" href="#sample/cast"><span class="avatar mara"></span><span><b>The Lantern at the Ford</b>
  <small>Explore the sample cast and listen to two readings</small></span>${icon('right')}</a>`;
async function library(jobs, token) {
  header(jobs?'Recording jobs':'Your bookshelf', jobs?'Follow a book from reading plan to finished edition.':'Choose a book or start a new story.');
  // A cold archive drive can take time to read a book's complete saved plan.
  // Keep the rest of Studio usable while fetching its summary.
  if (!main.querySelector('.book-row')) main.innerHTML = `<section class="panel library" role="status">
    <h2>${jobs?'Recording jobs':'Saved books'}</h2><p>Reading the local library…</p></section>${tutorial}`;
  const rows = await request('books');
  if (token!==generation) return;
  main.innerHTML = `<section class="panel library"><div class="row"><h2>${jobs?'Jobs':'Books'} <span class="count">${rows.length}</span></h2>
    ${rows.length? searchBox('Search by title or voice'):''}${jobs?button('refresh',null,'Refresh','text-link'):''}</div>
    ${!rows.length?`<div class="empty">${icon('books')}<h3>${jobs?'No recordings in progress':'Give your first book a voice'}</h3>
      <p>Bring an ebook, a manuscript or just a few sentences.</p>${newBook}</div>`:''}
    ${rows.map(b=>`<a class="book-row" data-search="${escape(b.title+' '+b.narrator)}" href="#${b.id}/overview">
      <span class="spine">${icon('books')}</span><span><b>${escape(b.title)}</b>
      <small>${escape([b.narrator,plural(b.chapters,'chapter'),b.format.toUpperCase(), 'Rev. '+b.revision].filter(Boolean).join(' · '))}</small>
      ${b.status==='rendering' && b.total?`<small>Last checkpoint · ${b.completed||0} of ${b.total} passages</small><progress max="${b.total}" value="${b.completed||0}"></progress>`:''}
      ${jobs?`<small>${new Date(b.updated*1000).toLocaleString()} · ${b.id}</small>`:''}</span>
      ${badge(status(b),b.status==='ready'?'check':'')}${icon('right')}</a>`).join('')}${noMatch}</section>${tutorial}`;
  if (rows.length) listFilter('.library',$('#search'));
  if (jobs && (activeTask || rows.some(r=>['rendering','assembling'].includes(r.status) && Date.now()/1000-r.updated<86400))) {
    refreshTimer = setTimeout(()=>{ if (!$('#search')?.value && !main.contains(document.activeElement)) navigate(true); },6000);
  }
}
function voiceOptions() {
  return catalog.voices.map(v=>`<option value="${escape(v.id)}">${escape(v.name)}</option>`).join('');
}
const voiceTrack = v => ({src:v.audio,title:v.name,subtitle:v.id.startsWith('cast:')?'Voice introduction':'Saved narrator'});
function audition(id, label) {
  const voice = catalog.voices.find(v=>v.id===id);
  const track = id==='narrator' && book ? book.roles.find(r=>r.id==='narrator') : null;
  const preview = track?.reference ? {src:track.reference,title:book.narrator,subtitle:book.title}
    : voice?.audio ? voiceTrack(voice) : null;
  $('.audition').innerHTML=preview?playButton(preview,label,'text-link'):'';
  syncPlayer();
}
function voices() {
  header('Voices','Listen before you choose your narrator.');
  main.innerHTML = `<section class="panel library" data-playlist><div class="row"><h2>Voice library <span class="count">${catalog.voices.length}</span></h2>
    ${searchBox('Find a voice')}</div>${catalog.voices.map(v=>`<div class="voice-row" data-search="${escape(v.name+' '+v.description)}">
    <span><b>${escape(v.name)}</b><small>${escape(v.description)}</small></span>
    ${v.audio?playButton(voiceTrack(v)):''}${button('choose',null,'Use for new book','text-link',v.id)}</div>`).join('')}${noMatch}</section>`;
  listFilter('.library',$('#search'));
}
async function series(token) {
  header('Series','Browse linked books in reading order.');
  const rows=await request('series');
  if (token!==generation) return;
  main.innerHTML = `<section class="panel narrow"><h2>Saved series</h2>${rows.map(r=>`<details><summary>${escape(r.title)} · ${plural(r.volumes,'volume')}</summary>
    <ol data-series="${r.id}"></ol></details>`).join('')||'<p>Series gather related volumes so characters can keep their voices from book to book. No series have been registered in this library.</p>'}
    <p>Register a series with the HAMR command line, then browse it here.</p><code>hamr series create "My series" first.epub second.epub</code></section>`;
  for (const box of all('[data-series]')) box.parentElement.ontoggle = async () => {
    if (!box.parentElement.open || box.childElementCount) return;
    try {
      const volumes = await request('series/'+box.dataset.series);
      box.innerHTML = volumes.map(v=>`<li>${escape(v.title)} · ${escape(v.format)}</li>`).join('');
    } catch(e) {problem(e);}
  };
}
function system() {
  header('System','Local audiobook studio · hamr '+catalog.version);
  main.innerHTML = `<div class="columns"><section class="panel"><h2>Speech setup</h2>
    ${details([['Engine',catalog.engine || 'Not configured'],['Speech checks',catalog.checks?'Configured':'Not configured'],
      ['Full Cast analysis',catalog.analysis?'Configured':'Optional']])}
    <p>Import and preview books without a speech engine. Setup downloads the local models needed for recording.</p>
    <div class="actions">${!ready()?button('setup','download','Set up speech','primary','speech'):''}
      ${!catalog.analysis?button('setup','download','Set up Full Cast','','cast'):''}${button('refresh',null,'Refresh','text-link')}</div></section>
    <section class="panel"><h2>On this computer</h2><p>Books, references and listening decisions stay in your local HAMR library. Keep the studio running during setup and recording.</p>
    <p>The private address changes at launch. Close the studio with Ctrl+C in its terminal.</p>
    ${knot}<h3>Supported imports</h3><p>${catalog.formats.join(' · ')} · up to 256 MB</p></section></div>`;
}

function createBook() {
  header('New book','Start with a file or paste a little of your story.');
  main.innerHTML = `<form id="create"><div class="columns"><section class="panel">
    <h2>1. Bring your story</h2>
    <label class="dropzone" id="drop">${icon('upload')}<b id="filename">Choose a book or drop it here</b>
      <small>EPUB, PDF, DOCX, TXT and more · up to 256 MB</small>
      <input id="file" type="file" accept="${catalog.formats.join(',')}"></label>
    <p id="formats">${catalog.formats.join(' · ')}</p>
    <label>Or paste text<textarea id="writing" rows="5" placeholder="It began with a knock at the door…"></textarea></label>
    <label id="title-field" hidden>Book title<input id="title" maxlength="90" placeholder="My story"></label></section>
    <section class="panel"><h2>2. Choose a reading</h2>
    <label>Narrator<select id="voice" required><option value="">Choose a voice</option>${voiceOptions()}</select></label>
    <div class="actions"><div class="audition"></div><a class="text-link" href="#voices">Browse voices</a></div>
    <label>Cast<select id="mode"><option value="solo">One narrator</option><option value="roles">Full Cast · manual voices</option>
      ${catalog.analysis?'<option value="enhanced">Full Cast · design original voices</option>':''}</select></label>
    <p id="mode-info" class="muted"></p>
    <label>Delivery<select id="style"><option value="auto">Expressive</option><option value="off">Plain</option></select></label>
    <p id="form-error" role="alert" class="error"></p>
    <div class="actions"><button class="primary">${icon('books')}Preview reading plan</button><a class="text-link" data-act="discard" href="#books">Cancel</a></div>
    </section></div></form>`;
  const file = $('#file'), writing = $('#writing'), form = $('#create');
  const voice = $('#voice'), mode = $('#mode');
  let chosen;
  function remember() {
    draft={file:chosen,text:writing.value,title:$('#title').value,mode:mode.value,style:$('#style').value};
  }
  form.oninput = remember;
  function chooseFile(item) {
    if (!item) return;
    chosen = item;
    writing.value=''; $('#title-field').hidden=false;
    $('#title').value=''; $('#title').placeholder='Use title from file';
    $('#filename').textContent = item.name;
    remember();
  }
  file.onchange = () => chooseFile(file.files[0]);
  $('#drop').ondragover = e => {e.preventDefault(); $('#drop').classList.add('over');};
  $('#drop').ondragleave = () => $('#drop').classList.remove('over');
  $('#drop').ondrop = e => {e.preventDefault(); $('#drop').classList.remove('over'); chooseFile(e.dataTransfer.files[0]);};
  writing.oninput = () => {
    if (chosen) $('#title').value='';
    chosen=null; file.value=''; $('#title-field').hidden=!writing.value.trim();
    $('#title').placeholder='My story';
    $('#filename').textContent='Choose a book or drop it here';
  };
  const saved = draft;
  if (saved.file) chooseFile(saved.file);
  if (saved.text) { writing.value=saved.text; writing.oninput(); }
  $('#title').value=saved.title || '';
  if (saved.mode && [...mode.options].some(o=>o.value===saved.mode)) mode.value=saved.mode;
  $('#style').value=saved.style || 'auto';
  remember();
  mode.onchange = () => $('#mode-info').textContent = {
    solo:'One voice reads the entire story, including dialogue.',
    roles:'HAMR finds speakers. Everyone uses your narrator until you assign voices in Cast.',
    enhanced:'After preview, local models prepare character portraits and original voices. This can take time.'
  }[mode.value];
  mode.onchange();
  voice.onchange = () => {
    narrator=voice.value;
    audition(narrator,'Hear narrator');
  };
  voice.value=narrator || catalog.default || '';
  voice.onchange();
  form.onsubmit = event => {
    event.preventDefault();
    $('#form-error').textContent='';
    const title = $('#title').value.trim() || (chosen ? undefined : 'My story');
    const manuscript = chosen || (writing.value.trim() && new File([writing.value],'story.txt'));
    if (!manuscript || !manuscript.size || manuscript.size>catalog.maxUpload)
      return problem(new Error('Choose a nonempty file up to 256 MB or paste your story.'));
    const opts={name:manuscript.name, title, mode:mode.value, performance:$('#style').value, voice:voice.value};
    function send(path, sha) {
      return request(path,{method:'POST',headers:{'Content-Type':'application/octet-stream',
        'X-Hamr-Book':encodeURIComponent(JSON.stringify({...opts,sha}))},body:manuscript});
    }
    const name = voice.selectedOptions[0].text;
    busy(event.submitter,'Reading your book…',async()=>{
      const data = await send('plan');
      if (!form.isConnected) return;
      dialog(data.title, `<p>${escape(name)} · ${opts.performance==='auto'?'Expressive':'Plain'} · ${duration(data.minutes)}</p>
        <h3>Reading plan</h3><p>${plural(data.chapters,'chapter')} · ${plural(data.issues,'source issue')}</p>
        ${data.roles.length?`<p>Initial cast · ${escape(data.roles.join(', '))}</p>`:''}
        <blockquote>${escape(data.sample.join(' ').slice(0,400))}</blockquote>
        <p>Save the source and queue this book locally. ${opts.mode==='enhanced'?'Character analysis starts now. ':''}A running HAMR worker can pick up queued books.</p>
        <div class="actions"><button id="save" class="primary">${icon('plus')}Add to queue</button>${button('dismiss',null,'Back')}</div>`);
      $('#save').onclick=event=>busy(event.currentTarget,'Saving…',async()=>{
        const result = await send('queue',data.sha);
        draft={}; modal.close(); location.hash=result.id+'/overview';
      });
    });
  };
}
async function busy(btn, label, work) {
  const before = btn.innerHTML;
  btn.textContent=label; btn.disabled=true;
  try {await work();}
  catch(e) {problem(e);}
  finally {btn.disabled=false; btn.innerHTML=before;}
}
async function runTask(path, value, label) {
  if (activeTask) return notice('Already running · '+activeTask);
  activeTask=label;
  modal.close();
  audio.pause();
  showTask();
  try {
    const result=await post(path,value);
    catalog=await request('catalog');
    notice(result.status==='needs_review'?'Recording paused for review.':label+' · '+titleCase(result.status || 'complete'));
  } catch(e) { problem(e); }
  finally {
    activeTask=''; showTask();
    if (['system','book','jobs','books'].includes(view) && !modal.open) navigate(true);
  }
}
function showTask() {
  $('#task')?.remove();
  if (!activeTask) return;
  const task=document.createElement('div');
  task.id='task'; task.setAttribute('role','status'); task.textContent=activeTask+'… Keep Studio open.';
  if (activeTask.startsWith('Recording ')) {
    const link = document.createElement('a');
    link.href='#jobs'; link.textContent=' View jobs';
    task.append(link);
  }
  $('#head').after(task);
}
const actions = {
  listen:playFrom, dismiss:()=>modal.close(), refresh:()=>navigate(true), edit:editCasting,
  discard:()=>{draft={};},
  choose:btn=>{narrator=btn.dataset.value;location.hash='new';},
  prevLine:()=>move(-1), nextLine:()=>move(1),
  apply:btn=>busy(btn,'Applying…',async()=>{
    await post('book/'+book.id+'/apply',lastPreview);
    modal.close(); notice('Cast updated.'); navigate(true);
  }),
  setup:btn=>{
    const kind=btn.dataset.value;
    dialog('Set up '+(kind==='speech'?'speech':'Full Cast'),`<p>HAMR will download and check the recommended local models. This can use several gigabytes of disk space and your graphics processor. Keep Studio open until it finishes.</p>
      <div class="actions">${button('install','download','Download and set up','primary',kind)}${button('dismiss',null,'Cancel')}</div>`);
  },
  install:btn=>runTask('setup',{kind:btn.dataset.value},'Setting up models'),
  resume:()=>dialog('Start recording?',`<p>Record and check <b>${escape(book.title)}</b> on this computer using the saved reading plan. This can take a while. HAMR reuses matching takes.</p>
    <code>${escape(book.output)}</code><div class="actions">${button('start','voices','Start recording','primary')}${button('dismiss',null,'Cancel')}</div>`),
  start:()=>runTask('book/'+book.id+'/resume',{revision:book.revision},'Recording '+book.title)
};
function move(delta) {
  const lines=book.lines.filter(l=>l.role===role.id);
  passage=lines[(lines.indexOf(passage)+delta+lines.length)%lines.length];
  sourceSide(lines);
  $(delta<0?'.prev':'.stepper button:last-child')?.focus({preventScroll:true});
  if (!demo()) { $('.recording').outerHTML=actorRecording(role,passage); syncPlayer(); }
}
document.addEventListener('click',event=>{
  const btn=event.target.closest('[data-act]');
  if (btn) actions[btn.dataset.act]?.(btn);
});
$('.skip').onclick=event=>{event.preventDefault(); main.focus();};
async function navigate(refresh=false) {
  const token=++generation;
  clearTimeout(refreshTimer);
  if (modal.open) modal.close();
  if (!refresh) window.scrollTo(0,0);
  try {
    if (!catalog) main.innerHTML='<p role="status">Opening your studio…</p>';
    if (!catalog || refresh) catalog=await request('catalog');
    if (token!==generation) return;
    let [id,section,selected,focus]=location.hash.slice(1).split('/').map(decodeURIComponent);
    if (!id) {
      id=catalog.hasBooks?'books':'sample'; section='cast';
      history.replaceState(null,'','#'+id+(catalog.hasBooks?'':'/cast'));
    }
    view = id==='new' || pages.includes(id) ? id : 'book';
    if (view==='book') {
      tab=tabs.includes(section)?section:'overview';
      if (refresh || book?.id!==id) {
        if (!/^(sample|[a-f0-9]{16})$/.test(id)) throw new Error('Unknown book.');
        main.innerHTML='<p role="status">Opening the book…</p>';
        const data=id==='sample'?sample:await request('book/'+id);
        if (token!==generation) return;
        book=data;
      }
      bookHeader(); bookPage(selected,focus);
      if (demo() && !queue.length && !refresh) listen(readings,0,false);
    } else {
      book=null;
      if (view==='new') createBook();
      else if (view==='voices') voices();
      else if (view==='system') system();
      else if (view==='series') await series(token);
      else await library(view==='jobs',token);
    }
    syncPlayer();
  } catch(error) {
    if (token!==generation) return;
    view='books'; header('Studio','Your local audiobook library');
    main.innerHTML=`<section class="panel narrow" role="alert"><h2>We couldn’t open that page</h2>
      <p>${escape(error.message)}</p><div class="actions">${button('refresh',null,'Try again')}<a class="text-link" href="#books">Books</a></div></section>`;
  }
}
window.addEventListener('hashchange',()=>navigate());
navigate();
