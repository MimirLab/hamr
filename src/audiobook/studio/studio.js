import {createIllustration, listener} from './story-motion.js';
import {publication} from './publication.js';
import {sample, readings} from './sample.js';

const $ = selector => document.querySelector(selector);
const all = selector => [...document.querySelectorAll(selector)];
const main = $('#content'), audio = $('#audio'), modal = $('#modal');
const escape = value => String(value ?? '').replace(/[&<>"']/g, c =>
  ({'&':'&amp;', '<':'&lt;', '>':'&gt;', '"':'&quot;', "'":'&#39;'})[c]);
const icon = name => `<svg class="glyph" aria-hidden="true"><use href="icons.svg#${name}"/></svg>`;
const button = (action, glyph, label, cls='', value='') =>
  `<button type="button" class="${cls}" data-act="${action}" data-value="${escape(value)}">${glyph ? icon(glyph) : ''}${escape(label)}</button>`;
const newBook = () => `<a class="btn primary" href="#new">${draft.text||draft.file?icon('edit')+'Resume draft':icon('plus')+'New book'}</a>`;
const knot = `<div class="divider">${icon('knot')}</div>`;
const searchBox = (label, id='search') => `<label class="search">${icon('search')}<input type="search" id="${id}" placeholder="${label}" aria-label="${label}"></label>`;
const plural = (n, text) => `${n} ${text}${n === 1 ? '' : 's'}`;
function duration(n) {
  if (n<1) return 'Under a minute';
  const minutes=Math.round(n);
  if (minutes<60) return `About ${minutes} min`;
  return `About ${Math.floor(minutes/60)} hr` + (minutes%60 ? ` ${minutes%60} min` : '');
}
const clock = n => (n>=3600?Math.floor(n/3600)+':':'')+`${String(Math.floor(n/60)%60).padStart(n>=3600?2:1,'0')}:${String(Math.floor(n%60)).padStart(2,'0')}`;
const titleCase = str => str[0].toUpperCase() + str.slice(1).replaceAll('_',' ');
const pages = ['books','series','voices','jobs','system'];
const tabs = ['overview','source','cast','performance','review','editions'];
let catalog, book, role, passage, tab, view, generation = 0, messageTimer;
let queue = [], index = 0, lastPreview, activeTask = '', narrator = '';
// Keep a book in this tab while its reader browses voices. Never persist draft manuscripts.
let draft = {};
$('.raven').outerHTML=listener;
const raven=$('.raven');
const {illustration, nextShape, nextSetting, showInk}=createIllustration($('#motion-preview select'));
$('.banner').prepend(illustration);
const visible=new IntersectionObserver(entries=>{
  for (const e of entries) e.target.classList.toggle('offstage',!e.isIntersecting);
});
visible.observe(raven);
visible.observe(illustration);
const reduced=matchMedia('(prefers-reduced-motion: reduce)');
let recording=null, offline=false, pollTimer, readingTask='', playMotion=true;
try {playMotion=localStorage.getItem('studio-motion')!=='off';} catch {}
const motionPreview=()=>['#system/preview','#system/sky'].includes(location.hash);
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
const pub=publication({$,all,escape,button,binding,dialog,modal,post,request,notice,busy,navigate,current:()=>({catalog,book,role})});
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
  modal.scrollTop=0;
}
function problem(error) {
  const target = modal.open ? $('#modal .error') : $('#form-error');
  if (target) target.textContent = error.message;
  else dialog('Something needs attention', `<p>${escape(error.message)}</p>${button('dismiss',null,'Close')}`);
}
function header(title, subtitle, crumb = '') {
  document.title = title + ' · hamr';
  $('.banner .heading').innerHTML = `
    ${crumb ? `<div class="crumb"><a href="#books">Books</a>${icon('right')}${escape(crumb)}</div>` : ''}
    <h1>${escape(title)}</h1><p>${escape(subtitle)}</p>`;
  // Keep the sky and its clock in place through navigation and checkpoint refreshes.
  $('.banner .btn')?.remove();
  if (view!=='new' && (view!=='books' || catalog?.hasBooks)) $('.banner').insertAdjacentHTML('beforeend',newBook());
  $('#head .tabs')?.remove();
  if (view==='book') $('#head').insertAdjacentHTML('beforeend',
    `<nav class="tabs" aria-label="Book">${nav(tabs,tab,book.id+'/')}</nav>`);
  $('#main-nav').innerHTML = nav(pages, view==='book'||view==='new'?'books':view, '');
  const strip=$('.tabs'), active=$('.tabs [aria-current]');
  if (active) strip.scrollLeft=active.offsetLeft-strip.clientWidth/2;
}
function bookHeader() {
  header(book.title, demo() ? 'A sample story · Read by Nigel Thornberry' :
    [book.full?'Full Cast':'Single narrator',book.narrator, 'Revision ' + book.revision].filter(Boolean).join(' · '),
    demo() ? 'Sample book' : book.details.article?'Research article':book.format.toUpperCase());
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
// Only short clips get a waveform. Finished books continue to stream on demand.
async function drawWave(src) {
  const wave=$('#wave');
  wave.hidden=true;
  if (src.startsWith('book/') || !window.OfflineAudioContext) return;
  try {
    const response=await fetch(src);
    if (!response.ok || !(Number(response.headers.get('content-length'))<=4*1024*1024)) return;
    const context=new OfflineAudioContext(1,1,24000);
    const decoded=await context.decodeAudioData(await response.arrayBuffer());
    if (queue[index]?.src!==src) return;
    const data=decoded.getChannelData(0), bins=120;
    const peaks=Array.from({length:bins}, (_,i)=>{
      let peak=0;
      for(let j=Math.floor(i*data.length/bins);j<(i+1)*data.length/bins;j++) peak=Math.max(peak,Math.abs(data[j]));
      return peak;
    });
    const scale=Math.max(...peaks,.01);
    const path=peaks.map((v,i)=>{
      const h=1+Math.round(13*Math.sqrt(v/scale));
      return `M${i*4+2} ${16-h}v${2*h}`;
    }).join('');
    wave.innerHTML=`<svg viewBox="0 0 480 32" preserveAspectRatio="none"><path d="${path}" stroke="currentColor" stroke-width="2.5" stroke-linecap="round"/></svg>`;
    wave.hidden=false;
  } catch { /* The native seek bar also works without a decoder. */ }
}
function currentLine() {
  const cues=queue[index]?.cues;
  return cues ? cues.filter(start=>audio.currentTime>=start).length-1 : -1;
}
function highlight(line=currentLine()) {
  for (const target of all('[data-cue]')) {
    const here=Number(target.dataset.cue)===line;
    target.classList.toggle('sounding',here);
    if (target.matches('button')) target.setAttribute('aria-current',String(here));
  }
}
function playLine(selected, line) {
  listen(readings,selected,false);
  audio.currentTime=readings[selected].cues[line];
  // A second click can precede the browser's next timeupdate.
  highlight(line);
  audio.play().catch(e=>{if (e.name!=='AbortError') notice('Could not play the sample. Try again.');});
}
function cue(btn) {
  playLine(queue[index]?.cues?index:0,Number(btn.dataset.value));
}
audio.onended=()=>{
  if (!$('#continuous')?.checked) return;
  const clips=all('#results [data-audio]');
  const at=clips.findIndex(btn=>btn.dataset.audio===queue[index]?.src);
  if (at>=0 && clips[at+1]) {
    playFrom(clips[at+1]);
    clips[at+1].closest('article').scrollIntoView({block:'nearest'});
  }
};
document.addEventListener('keydown',e=>{
  if (modal.open || !queue.length || e.altKey || e.ctrlKey || e.metaKey || e.shiftKey ||
      e.target.closest('input,select,textarea,button,a,summary,[contenteditable]')) return;
  if (e.code==='Space') { e.preventDefault(); if (!e.repeat) $('#play').click(); }
});
function syncPlayer() {
  const track = queue[index], playing = !audio.paused;
  $('#player').hidden = !track;
  highlight();
  document.body.classList.toggle('listening', !!track);
  listenAlong();
  $('#play').innerHTML = icon(playing?'pause':'play');
  $('#play').ariaLabel = playing?'Pause':'Play';
  $('#next').hidden = queue.length < 2;
  for (const btn of all('[data-audio]')) {
    const active = playing && btn.dataset.audio === track?.src;
    btn.classList.toggle('playing',active);
    btn.closest('article, .voice-row')?.classList.toggle('sounding',btn.dataset.audio===track?.src);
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
  if (demo()) highlight();
  $('.scrub').style.setProperty('--filled',(audio.currentTime/(seconds||1)*100)+'%');
}
function listen(tracks, at=0, start=true) {
  if (!tracks[at]) return;
  const changed = tracks[at].src !== queue[index]?.src;
  queue = tracks; index = at;
  const track = tracks[at];
  if (changed) {
    audio.src = track.src;
    drawWave(track.src);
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
  const style=readings.findIndex(t=>t.src===btn.dataset.audio);
  if (style>=0) {
    const here=$('.cue.sounding');
    if (here && queue[index]?.src!==btn.dataset.audio && !audio.ended) playLine(style,Number(here.dataset.cue));
    else listen(readings, style);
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
function listenAlong() {
  const playing=!audio.paused && !audio.ended && audio.readyState>=3;
  raven.classList.toggle('hearing',playing);
  raven.classList.toggle('attentive',playing || motionPreview() ||
    (view==='book' && ['source','cast','performance','review'].includes(tab)));
}
audio.onplaying=audio.onwaiting=listenAlong;
audio.onplay=audio.onpause=syncPlayer;
audio.ontimeupdate=audio.ondurationchange=timeUpdate;
audio.onvolumechange=volume;
volume();

function avatar(r) {
  const picture=book.details?.portraits[r.id];
  return `<span aria-hidden="true" class="avatar ${demo()?r.id:'ink-'+book.roles.indexOf(r)%4}">${demo()?'':escape(r.name[0])}${pub.image(book,picture)}</span>`;
}
function samplePlayback() {
  if (tab==='cast' && ['ivo','ferry'].includes(role.id)) return `<div class="recording">
    <h3>${icon('feather')}Story sketch</h3><p>This character appears in the written lead-in. The recorded excerpt follows Mara and the narrator.</p>
    <a class="text-link" href="#sample/performance">Compare the readings ${icon('arrow')}</a></div>`;
  return `<div class="recording">
    <div class="row"><h3>${icon('wave')}Listen to the scene</h3>${tab==='overview'?'':'<a class="text-link" href="#sample/overview">Read along</a>'}</div>
    <p>One narrator, two readings. Listen for the whisper.</p>
    <div class="actions">${playButton(readings[0],'Expressive','primary')}${playButton(readings[1],'Plain reading')}</div></div>`;
}
const advanced = kind => `<a class="btn" target="_blank" rel="noopener" href="review/${kind}/${book.id}">${icon('link')}${kind==='cast'?'Full cast editor':'Speech review'}</a>`;
const trackFor = line => ({src:line.audio, title:line.chapter, subtitle:roleName(line.role)+' · Scene playback'});
const roleName = id => book.roles.find(r=>r.id===id)?.name || 'Unknown';
function actorRecording(r, line) {
  const reference = {src:r.reference, title:r.name, subtitle:(r.voice || 'Actor') + ' · Voice reference'};
  return `<div class="recording"><h3>${icon('wave')}Voice reference</h3>
    <p>${escape(r.pending?'Narrator preview · choose a character voice':r.voice||'No recording has been saved for this role yet.')}</p>
    <div class="actions">${r.reference?playButton(reference,r.pending?'Play narrator preview':'Play voice','primary'):''}
      ${line?.audio ? playButton(trackFor(line),'Hear in scene'):''}
      ${r.id!=='narrator'?button('edit','edit','Edit casting'):''}</div></div>`;
}
function castPage(selected, requested, refresh) {
  role = book.roles.find(r=>r.id===selected) || book.roles[demo()?1:0];
  const query=$('.roster #search')?.value || '';
  const lines = book.lines.filter(l=>l.role===role.id);
  passage = lines.find(l=>l.id===requested && requested) || lines.find(l=>l.audio) || lines[0];
  const art=book.details?.artwork[book.details.portraits[role.id]];
  const chooser=!demo() && role.id!=='narrator'?
    `<div class="portrait-options">${button('portrait',null,art?'Change portrait':'Choose portrait','text-link')}${pub.credit(art,true)}</div>`:'';
  const roster = book.roles.map(r=>`<a href="#${book.id}/cast/${encodeURIComponent(r.id)}" data-search="${escape(r.name)}"
    ${r===role?'aria-current="true"':''}>${avatar(r)}<span><b>${escape(r.name)}</b>
    <small>${escape(r.pending?'Needs a voice':r.part||r.voice||'Awaiting voice')}</small></span>${icon('right')}</a>`).join('');
  main.innerHTML = `<div class="cast-grid">
    <section class="panel roster"><div class="row"><h2>Characters</h2><span class="count">${book.roles.length}</span></div>
      ${searchBox('Find a character')}<div id="roles">${roster}${noMatch}</div>
      <div class="roster-end">${demo()?`<h3>${icon('listen')}Voice library</h3><p>Try a different narrator for your own story.</p>
        <a class="text-link" href="#voices">Explore voices ${icon('arrow')}</a>`:book.full?advanced('cast'):'<a class="text-link" href="#voices">Explore voices</a>'}</div>
    </section>
    <section class="panel character" id="character">
      <div class="profile">${avatar(role)}<div class="identity"><h2>${escape(role.name)}</h2>
        <i>${escape(role.pending?'Narrator preview':role.part||role.voice||'Character voice')}</i>${chooser}</div>
        ${demo()?badge('Sample cast','spark'):role.pending?badge('Needs a voice','voices'):role.accepted?badge('Accepted','check'):role.voice?badge('Voice saved','voices'):''}</div>
      ${knot}
      ${role.portrait?`<h3>Creative portrait</h3><p class="prose">${escape(role.portrait)}</p>`:''}
      <section class="directions"><h3>Casting direction</h3>
      ${details([[demo()?'Lasting voice':'Voice direction',role.direction || role.voice || 'Not yet assigned'],
        [demo()?'In this scene':role.brief?'Saved brief':'Suggested brief',role.brief||role.suggestion||'Follow the narrator’s reading.']])}</section>
      ${demo() ? samplePlayback() : actorRecording(role,passage)}
    </section>
    <section class="panel source-side"></section></div>`;
  listFilter('.roster',$('#search'));
  if (query && role.name.toLowerCase().includes(query.toLowerCase().trim())) {
    $('#search').value=query;
    $('#search').oninput();
  }
  sourceSide(lines);
  const current=$('#roles [aria-current]'), rosterList=$('#roles');
  if (current) {
    rosterList.scrollTop=current.offsetTop-rosterList.clientHeight/2;
    rosterList.scrollLeft=current.offsetLeft-rosterList.clientWidth/2;
  }
  if (selected && !refresh && matchMedia('(max-width: 760px)').matches) $('#character').scrollIntoView({block:'start'});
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
    ${!source && !demo() && rows.some(r=>r.audio)?'<label><input type="checkbox" id="continuous"> Play through this page</label>':''}
    <span id="matches"></span></div><div id="results" data-playlist></div>
    <div class="actions">${button('prevPage',null,'Previous')}<span id="pages"></span>${button('nextPage',null,'Next')}</div></section>`;
  function cueAttribute(row) {
    if (!demo()) return '';
    const line=Number(source?row.id:row.blocks[0])-2;
    return line<0?'':`data-cue="${line}"`;
  }
  const render = () => {
    const query = $('#search').value.toLowerCase().trim();
    const chapter=$('#chapter').value;
    const list = rows.filter(r=>(!chapter || r.chapter===chapter)
      && (!query || (source?r.source:r.text+' '+roleName(r.role)).toLowerCase().includes(query)));
    const max = Math.max(Math.ceil(list.length/30),1);
    page = Math.max(0, Math.min(page,max-1));
    $('#matches').textContent = plural(list.length,'passage');
    $('#pages').textContent = `Page ${page+1} of ${max}`;
    $('[data-act=prevPage]').disabled = !page;
    $('[data-act=nextPage]').disabled = page===max-1;
    $('#results').innerHTML = list.slice(page*30,page*30+30).map(r => `<article ${cueAttribute(r)} ${r===target?'class="selected"':''}>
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
function castingStep() {
  const cast=book.casting;
  if (!cast?.count || ['ready','rendering','assembling','cancelled'].includes(book.status) || recording?.id===book.id) return '';
  const first=encodeURIComponent(cast.pending_roles[0]);
  return `<a class="btn primary" href="#${book.id}/cast/${first}">Choose voices</a>`;
}
function recordAction() {
  if (book.status==='ready') {
    const edition = {src:book.download.replace('/edition','/stream'), title:book.title, subtitle:'Edition '+book.revision};
    return `${audio.canPlayType('audio/mp4') ? playButton(edition,'Play edition','primary') : ''}<a class="btn" href="${book.download}" download>${icon('download')}Save M4B</a>`;
  }
  if (['rendering','assembling'].includes(book.status) || recording?.id===book.id)
    return '<a class="btn" href="#jobs">View recording jobs</a>';
  const casting=castingStep();
  if (casting && !book.casting.has_analysis) return casting;
  if (!ready()) return '<a class="btn primary" href="#system">Set up speech</a>';
  if (activeTask) return '<a class="btn" href="#jobs">See recording jobs</a>';
  if (book.status==='cancelled') return '';
  return button('resume','voices',book.status==='queued'?'Create audiobook':'Resume recording','primary');
}
function overview(holds) {
  const clips=book.lines.filter(l=>l.audio).length;
  const done=book.status==='ready';
  const casting=castingStep();
  const manual=casting && !book.casting.has_analysis;
  const guidance = casting ? `${plural(book.casting.count,'speaking role')} still need${book.casting.count===1?'s':''} a voice. The narrator plays as a preview. `+
    (manual?'Pick voices in this draft. For a new edition, reopen the source and choose One narrator or Full Cast with Design original voices.':
      'Choose voices or resume to refresh the original actors.') : done?'Your audiobook is ready. Play it here or save a chaptered M4B.':
    book.status==='cancelled'?'This recording was cancelled. Your reading plan is still here.':
    book.status==='needs_review'?'Check the source or resume the saved job to complete verification.':
    !ready()?'Your reading plan is saved. Set up speech on this computer to record it.':
    book.status==='rendering'?'The recording checkpoint tracks saved passages.':
    book.status==='assembling'?'HAMR is preparing the audiobook edition.':
    book.status==='queued'?'Your plan is saved. Check the voices or start recording.':
    'Review your saved work. HAMR can reuse matching recordings when you resume.';
  const chapters = new Map();
  for (const line of book.lines) {
    if (!chapters.has(line.chapter)) chapters.set(line.chapter,{first:line.id, count:0, audio:0});
    const part=chapters.get(line.chapter);
    part.count++; if (line.audio) part.audio++;
  }
  const heading=casting?'Finish casting':done?'Ready to listen':book.status==='needs_review'?'Time for a listen':
    book.status==='queued'?(ready()?'Ready to record':'Plan saved'):status(book);
  const next = manual ? casting+(catalog.analysis?newBook():'<a class="btn" href="#system">Set up Full Cast for new books</a>') : book.status==='needs_review'?`<a class="btn primary" href="#${book.id}/review">Open review ${icon('arrow')}</a>`:recordAction();
  const header=`<section class="panel open-book">${binding(book)}<div><div class="eyebrow">Reading plan · ${escape(status(book))}</div>
    <h2>${escape(heading)}</h2>
    <small>${plural(book.chapters.length,'chapter')} · ${duration(book.minutes)} · ${plural(book.lines.length,'passage')}</small><p>${guidance}</p>
    ${book.cast_fallback?`<p>${escape(book.cast_fallback.message)}</p>`:''}
    <div class="actions">${next}<a class="text-link" href="#${book.id}/cast">${book.full?'Meet the cast':'Hear narrator'} ${icon('arrow')}</a></div></div></section>`;
  main.innerHTML=`<div class="desk"><div class="featured">${header}
    <section class="panel"><div class="row"><h2>Recording</h2>${button('refresh',null,'Refresh','text-link')}</div>
      ${details([['Saved clips',clips.toLocaleString()+' of '+book.lines.length.toLocaleString()],['Characters',book.roles.length],['For review',holds]])}
      <a class="text-link" href="#${book.id}/${holds?'review':'performance'}">${holds?'Review issues':'Explore performance'} ${icon('arrow')}</a>
    </section></div>
    ${pub.panel()}
    <section class="panel chapters"><div class="row"><h2>Chapters</h2>${chapters.size>6?searchBox('Find a chapter'):''}</div>
      ${[...chapters].map(([name,c])=>`<a href="#${book.id}/performance/${c.first}" data-search="${escape(name)}">
      <b>${escape(name)}</b><small>${plural(c.count,'passage')} · ${c.audio} recorded</small>${icon('right')}</a>`).join('')||'<p>No passages planned yet.</p>'}
      ${noMatch}</section></div>`;
  if ($('#search')) listFilter('.chapters',$('#search'));
}
function scenePage() {
  main.innerHTML=`<div class="desk scene-page">
    <section class="panel scene"><div class="eyebrow">${icon('listen')} Read along</div>
      <h2>The crossing</h2><p>Select a line to hear it. Switch readings to compare the same line.</p>
      <div class="actions">${playButton(readings[0],'Expressive','primary')}${playButton(readings[1],'Plain reading')}</div>
      ${knot}
      ${sample.lines.slice(2).map((l,i)=>`<button class="cue" data-act="cue" data-value="${i}" data-cue="${i}">
        ${icon('play')}<span><small>${escape(roleName(l.role))} · ${l.delivery}</small>${escape(l.text)}</span></button>`).join('')}
    </section>
    <aside class="panel encounter"><div class="landscape"></div>
      <div class="eyebrow">A story to try</div><h2>${sample.title}</h2>
      <p>Mara has one lantern, one passenger and seconds to get across the river.</p>
      <a class="text-link" href="#sample/cast">Meet the cast ${icon('arrow')}</a>
      <hr><small>Both readings use ${sample.narrator}. The cast portraits are imagined directions for the story.</small>
      ${button('choose','voices','Use this narrator','text-link','cast:nigel-thornberry')}</aside></div>`;
  highlight();
}
function bookPage(id, focus, refresh) {
  if (tab==='cast') return castPage(id,refresh?passage?.id||focus:focus,refresh);
  if (tab==='performance'||tab==='source') return passagePage(tab==='source',id);
  if (demo()) {
    if (tab==='overview') return scenePage();
    const intro = {
      review:['What do you hear?', 'Listen for the change in volume around “she whispered”. Does the warning sound urgent enough? These two readings are here for comparison.'],
      editions:['The lantern recordings','This sample includes two short readings by Nigel Thornberry. Create a book with your own manuscript to export a chaptered M4B.']
    }[tab];
    main.innerHTML = `<section class="panel narrow"><h2>${intro[0]}</h2><p class="prose">${intro[1]}</p>${knot}
      ${samplePlayback()}<div class="actions">${tab==='editions'?readings.map(t=>`<a href="${t.src}" class="text-link" download>${icon('download')}${t.subtitle.split(' · ')[0]} MP3</a>`).join(''):
      '<a href="#sample/cast" class="text-link">Meet the cast</a><a href="#sample/source" class="text-link">Read along</a>'}</div></section>`;
    return;
  }
  const holds = book.holds+book.issues.length;
  if (tab==='overview') return overview(holds);
  const metrics = details([['Status',status(book)],['Chapters',book.chapters.length],['Reading time',duration(book.minutes)],
    ['Passages',book.lines.length],['Saved clips',book.lines.filter(l=>l.audio).length],['For review',holds]]);
  const issues = `<h2>Review</h2><p>${plural(book.issues.length,'source issue')} · ${plural(book.holds,'optional speech alert')}</p>
    ${book.issues.map(i=>`<p>${escape(i.reason || i.message || i.issue || 'Check the reading plan.')}</p>`).join('')}
    ${book.reader_pairs ? `<p>${plural(book.reader_pairs,'reader comparison')} across ${plural(book.reader_lines,'line')}. Open the cast editor to listen. Each line keeps its current reader until you change it.</p>` : ''}
    <p>Open the detailed review to listen and record decisions about exact takes. Use the cast editor to correct a speaker.</p>
    <div class="actions">${advanced('speech')}${book.full ? advanced('cast') : ''}</div>`;
  const edition = `<h2>Edition ${book.revision}</h2><p>${book.status==='ready'?'Your chaptered audiobook is saved here.':'HAMR will save the finished M4B and companion together on this computer.'}</p>
    <code>${escape(book.output)}</code>
    ${book.error?`<p class="error">${escape(book.error.message)} ${escape(book.error.action)}</p>`:''}
    <div class="actions">${recordAction()}${holds?`<a class="btn" href="#${book.id}/review">Review issues</a>`:''}</div>
    <hr><h3>Publication details</h3><p>Review the Studio title, authors, series and cover before saving them with your audio.</p>
    <div class="actions">${button('editionReview',null,'Apply to audiobook')}<a class="text-link" href="#${book.id}/overview">Edit in Overview</a></div>`;
  main.innerHTML = `<div class="columns"><section class="panel"><div class="row"><h2>Reading plan</h2>${button('refresh',null,'Refresh','text-link')}</div>
    ${metrics}<a class="text-link" href="#${book.id}/cast">Meet the cast ${icon('arrow')}</a></section>
    <section class="panel">${tab==='review'?issues:edition}</section></div>`;
}
// Derive cloth, plate and ornament independently from the original source.
function binding(b) {
  const d=b.details||b, seed=parseInt(d.seed||'24',16);
  return `<span class="binding plate-${seed%3+1} cloth-${(seed>>4)&7} cut-${(seed>>8)&3} ${d.article?'paper-cover':''}" aria-hidden="true">
    <span class="plate"></span><strong>${escape(b.title)}</strong>
    ${d.authors?.length?`<i>${escape(d.authors[0])}</i>`:''}${pub.image(b,b.art)}</span>`;
}
document.addEventListener('error',e=>{
  const img=e.target;
  if (img.matches?.('.art-choice img')) {
    const option=img.closest('.art-choice');
    option.querySelectorAll('button').forEach(btn=>btn.disabled=true);
    option.querySelector('[aria-pressed]').textContent='Image unavailable';
  } else if (img.matches?.('.binding img,.avatar img,.author-picture,.candidate img')) img.remove();
},true);
const chapterCount = b => Array.isArray(b.chapters)?b.chapters.length:b.chapters;
const byline = b => b.authors?.length>2?b.authors[0]+' et al.':b.authors?.join(' & ');
const bookInfo = b => [pub.headline(b,byline(b)),b.narrator && 'Read by '+b.narrator,plural(chapterCount(b),'chapter'),b.full?'Full Cast':'One narrator'].filter(Boolean).join(' · ');
function checkpoint(b) {
  if (b.status!=='rendering' || !b.total) return '';
  const n = b.completed || 0;
  return `<div class="checkpoint" data-recording="${b.id}"><small>Last checkpoint · ${n.toLocaleString()} of ${b.total.toLocaleString()} passages</small>
    <progress aria-label="Recorded passages" value="${n}" max="${b.total}"></progress></div>`;
}
const tutorial = `<section class="panel lantern">
  <div class="eyebrow">${icon('listen')} Sample story</div>
  <h2><a href="#sample/overview" title="Read along with the sample">The Lantern at the Ford</a></h2><blockquote>“Keep your eyes on the lantern,” she whispered.</blockquote>
  <div class="actions">${playButton(readings[0],'Listen')}<a class="text-link" href="#sample/cast">Meet the cast ${icon('arrow')}</a></div>
</section>`;
function currentBook(b) {
  if (!b) return `<section class="panel open-book">${binding({title:'Your story'})}<div>
    <div class="eyebrow">${icon('feather')} Your first audiobook</div>
    <h2>Give your story a voice</h2><p>Bring a whole manuscript or paste a few sentences. You can hear the narrators and check the plan before recording.</p>
    <div class="actions">${newBook()}</div></div></section>`;
  return `<section class="panel open-book"><a href="#${b.id}/overview" aria-label="Open ${escape(b.title)}">${binding(b)}</a>
    <div><div class="eyebrow">Recently updated</div><h2>${escape(b.title)}</h2>
    <p>${escape(bookInfo(b))}</p>${checkpoint(b)||badge(status(b))}
    <div class="actions"><a class="btn primary" href="#${b.id}/overview">${icon('books')}Open book</a>
    <a class="text-link" href="#${b.id}/${b.status==='ready'?'editions':b.status==='needs_review'?'review':'cast'}">
    ${b.status==='ready'?'Listen & save':b.status==='needs_review'?'Review':'Cast'} ${icon('arrow')}</a></div></div></section>`;
}
function bookRow(b,jobs) {
  const imprint=[b.journal || b.series,b.date?.match(/\b\d{4}\b/)?.[0]].filter(Boolean).join(' · ');
  const summary=[byline(b),imprint].filter(Boolean);
  return `<a class="book-row" data-search="${escape([b.title,bookInfo(b),b.authors,status(b),b.topics,b.isbn,b.doi,b.publisher].join(' '))}" href="#${b.id}/overview">
    ${binding(b)}<span><b>${escape(b.title)}</b>
    <small class="book-info">${escape(bookInfo(b))} · ${escape(b.article?'Article':b.format.toUpperCase())}</small>
    ${jobs?'':`<small class="shelf-byline">${(summary.length?summary:[b.narrator?'Read by '+b.narrator:b.format.toUpperCase()]).map(x=>`<span>${escape(x)}</span>`).join('')}</small>`}
    ${checkpoint(b)}${jobs?`<small>${new Date(b.updated*1000).toLocaleString()} · Revision ${b.revision} · ${b.id}</small>`:''}</span>
    ${badge(status(b),b.status==='ready'?'check':'')}${icon('right')}</a>`;
}
async function library(jobs, token) {
  header(jobs?'Recording jobs':'Your bookshelf', jobs?'The latest saved checkpoint for each book.':'Pick up a story or start a new one.');
  if (!jobs || !main.querySelector('.book-row')) main.innerHTML = `<div class="desk ${jobs?'':'featured'}"><section class="panel" role="status">
    <h2>${jobs?'Recording jobs':'Saved books'}</h2><p>Reading the local library…</p></section>${jobs?'':tutorial}</div>`;
  const rows = await request('books');
  if (token!==generation) return;
  catalog.hasBooks=!!rows.length;
  const many = rows.length>1;
  const books = `<section class="panel library"><div class="row"><h2>${jobs?'Jobs':'All books'} <span class="count">${rows.length}</span></h2>
    ${rows.length?searchBox('Title, author, series, topic or ID'):''}
    ${jobs?button('refresh',null,'Refresh','text-link'):button('layout','grid','Covers')}</div>
    ${!rows.length?`<div class="empty">${icon('books')}<h3>No recordings in progress</h3>
      <p>Start with a file or a few words.</p>${newBook()}</div>`:''}
    <div id="shelf">${rows.map(b=>bookRow(b,jobs)).join('')}${noMatch}</div></section>`;
  main.innerHTML = jobs?books:`<div class="desk"><div class="featured">${currentBook(rows[0])}${tutorial}</div>
    ${many?books:voiceSampler()}</div>`;
  if (rows.length && (jobs || many)) listFilter('#shelf',$('#search'));
  if (!jobs && many) {
    const toggle=$('[data-act=layout]');
    const layout=()=>{
      $('#shelf').classList.toggle('covers',coverView);
      toggle.innerHTML=coverView?icon('list')+'List':icon('grid')+'Covers';
    };
    toggle.onclick=()=>{coverView=!coverView; layout();};
    layout();
  }

}
let coverView = true;
const starred = new Set();
const favorites = () => catalog.voices.filter(v=>starred.has(v.id));
function voiceOptions() {
  const options = list => list.map(v=>`<option value="${escape(v.id)}">${escape(v.name)}</option>`).join('');
  if (!starred.size) return options(catalog.voices);
  return `<optgroup label="Shortlist">${options(favorites())}</optgroup>
    <optgroup label="Other voices">${options(catalog.voices.filter(v=>!starred.has(v.id)))}</optgroup>`;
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
function voiceRow(v, compact=false) {
  return `<div class="voice-row" data-search="${escape(v.name+' '+v.description)}" data-voice="${escape(v.id)}">
    ${v.audio?playButton(voiceTrack(v),'Listen','listen-btn'):icon('voices')}
    <span><b>${escape(v.name)}</b>${compact?'':`<small>${escape(v.description)}</small>`}</span>
    <button class="icon star" type="button" data-act="star" data-value="${escape(v.id)}" aria-label="Shortlist ${escape(v.name)}"
      aria-pressed="${starred.has(v.id)}" title="Add or remove from shortlist">${icon('star')}</button>
    ${button('choose',null,draft.text||draft.file?'Use for draft':'Use for new book','text-link',v.id)}</div>`;
}
function voiceSampler() {
  const names=['cast:nigel-thornberry','cast:peggy-hill','cast:carl-sagan'];
  const picks = [...new Set([...favorites(), ...names.map(id=>catalog.voices.find(v=>v.id===id)), ...catalog.voices])].filter(v=>v?.audio).slice(0,3);
  if (!picks.length) return '';
  return `<section class="panel sampler" data-playlist><div class="row"><h2>Find your narrator</h2>
    <a class="text-link" href="#voices">Browse all ${catalog.voices.length} voices ${icon('arrow')}</a></div>
    <div class="picks">${picks.map(v=>voiceRow(v,true)).join('')}</div></section>`;
}
function star(btn) {
  const id=btn.dataset.value;
  if (starred.has(id)) starred.delete(id); else starred.add(id);
  btn.setAttribute('aria-pressed',String(starred.has(id)));
  if (view==='voices') {
    $('#short-count').textContent=starred.size;
    filterVoices();
    if (btn.closest('[hidden]')) $('#short').focus();
  }
  notice(starred.has(id)?'Added to your shortlist in this tab.':'Removed from your shortlist.');
}
function filterVoices() {
  const search=$('#search').value.trim().toLowerCase();
  const short=$('#short').getAttribute('aria-pressed')==='true';
  const list=all('.voice-row');
  for (const row of list) row.hidden=(!starred.has(row.dataset.voice) && short) || !row.dataset.search.toLowerCase().includes(search);
  const count=list.filter(row=>!row.hidden).length;
  $('.library .count').textContent=count;
  $('.no-match').hidden=!!count;
  $('.no-match').textContent=short && !starred.size?'Your shortlist is empty. Switch back to All voices and star a narrator to compare later.':'No matches. Try a different search.';
}
function voices() {
  header('Voices','Listen, star your favourites and compare them.');
  main.innerHTML = `<section class="panel library voice-library" data-playlist><div class="row"><h2>Voice library <span class="count">${catalog.voices.length}</span></h2>
    ${searchBox('Find a voice')}</div>
    <div class="row"><div class="switcher"><button id="all-voices" aria-pressed="true">All voices</button>
      <button id="short" aria-pressed="false">${icon('star')}Shortlist <span id="short-count">${starred.size}</span></button></div>
      ${draft.text||draft.file?`<a class="text-link" href="#new">Return to draft ${icon('arrow')}</a>`:'<small>Starred voices stay in this tab.</small>'}</div>
    ${catalog.voices.map(v=>voiceRow(v)).join('')}${noMatch}</section>`;
  $('#search').oninput=filterVoices;
  for (const btn of all('.switcher button')) btn.onclick=()=>{
    for (const option of all('.switcher button')) option.setAttribute('aria-pressed',String(option===btn));
    filterVoices();
  };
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
function system(refresh) {
  // Preview links stay on System. Leave unfinished settings in their inputs.
  if (!refresh && $('.motion-controls')) return;
  header('System','Local audiobook studio · hamr '+catalog.version);
  main.innerHTML = `<div class="columns"><section class="panel"><h2>Speech setup</h2>
    ${details([['Engine',catalog.engine || 'Not configured'],['Speech checks',catalog.checks?'Configured':'Not configured'],
      ['Full Cast analysis',catalog.analysis?'Configured':'Optional']])}
    <p>Import and preview books without a speech engine. Setup downloads the local models needed for recording.</p>
    <div class="actions">${!ready()?button('setup','download','Set up speech','primary','speech'):''}
      ${!catalog.analysis?button('setup','download','Set up Full Cast','','cast'):''}${button('refresh',null,'Refresh','text-link')}</div></section>
    <section class="panel"><h2>On this computer</h2><p>Books, references and listening decisions stay in your local HAMR library. Keep the studio running during setup and recording.</p>
    <p>The private address changes at launch. Close the studio with Ctrl+C in its terminal.</p>
    ${knot}<h3>Supported imports</h3><p>${catalog.formats.join(' · ')} · up to 256 MB</p></section>${pub.settingsPanel()}
    <section class="panel motion-controls"><h2>Studio motion</h2>
      <p>Stars trace animals over the lake. They come to life in gold as HAMR works. The raven listens along during playback and review.</p>
      <div class="actions"><a class="btn" href="#system/preview">Preview animation</a>
        <button type="button" class="text-link" data-act="toggleMotion"></button></div>
      <small id="motion-info"></small></section></div>`;
}

function createBook() {
  header('New book','Give your story a voice.');
  const option = (group, value, label, glyph) => `<label><input type="radio" name="${group}" value="${value}">${icon(glyph)}${label}</label>`;
  main.innerHTML = `<form id="create"><div class="columns"><section class="panel manuscript">
    <div class="eyebrow">Step 1 of 2</div><h2>Bring your story</h2>
    <label class="dropzone" id="drop"><span class="miniature"></span><b id="filename">Choose a book or drop it here</b>
      <small>EPUB, PDF, DOCX, TXT and more · up to 256 MB</small>
      <input id="file" type="file" aria-label="Choose a manuscript" accept="${catalog.formats.join(',')}"></label>
    <div class="row"><button class="text-link" type="button" id="formats">Supported formats</button>
      <button class="text-link" type="button" id="remove" hidden>Remove file</button></div>
    <label id="paste">Or paste text<textarea id="writing" rows="5" placeholder="It began with a knock at the door…"></textarea></label>
    <label id="title-field" hidden>Book title<input id="title" maxlength="90" placeholder="My story"></label>
    <small id="draft-note" hidden>Kept in this tab while you browse. Reloading clears the draft.</small>
    <label class="option" id="private-file" hidden><input id="private-book" type="checkbox"> Keep this document private</label>
    </section><section class="panel reading-options"><div class="eyebrow">Step 2 of 2</div><h2>Choose a reading</h2>
    <label>Narrator<select id="voice" required><option value="">Choose a voice</option>${voiceOptions()}</select></label>
    <div class="row"><div class="audition"></div><a class="text-link" href="#voices">${icon('listen')}Browse voices</a></div>
    <fieldset id="mode"><legend>Cast</legend><div class="switcher">
      ${option('cast','solo','One narrator','voices')}${option('cast','roles','Full Cast','cast')}</div></fieldset>
    <label id="design" hidden><input type="checkbox"> Design original voices</label>
    <small id="mode-info"></small>
    <fieldset id="style"><legend>Delivery</legend><div class="switcher">
      ${option('style','auto','Expressive','wave')}${option('style','off','Plain','books')}</div></fieldset>
    <small id="delivery-info"></small>
    <p id="form-error" role="alert" class="error"></p>
    <div class="actions"><button class="primary">${icon('books')}Preview reading plan</button><a class="text-link" data-act="discard" href="#books">Cancel</a></div>
    </section></div></form>`;
  const file = $('#file'), writing = $('#writing'), form = $('#create'), voice = $('#voice');
  const {cast, style}=form.elements, design=$('#design input');
  let chosen=draft.file;
  writing.value=draft.text||'';
  $('#title').value=draft.title||'';
  $('#private-book').checked=!!draft.private;
  cast.value=draft.mode && draft.mode!=='solo'?'roles':'solo';
  design.checked=catalog.analysis && draft.mode==='enhanced';
  style.value=draft.style||'auto';
  function remember() {
    const mode = cast.value==='roles' && design.checked?'enhanced':cast.value;
    $('#private-file').hidden=!chosen;
    draft={file:chosen,private:$('#private-book').checked,text:writing.value,title:$('#title').value,mode,style:style.value};
    $('#title-field').hidden=$('#draft-note').hidden=!(chosen||writing.value.trim());
    $('#filename').textContent=chosen?.name || 'Choose a book or drop it here';
    $('#title').placeholder=chosen?'Use title from file':'My story';
    $('#remove').hidden=!chosen;
    $('#paste').hidden=!!chosen;
    $('#design').hidden=!catalog.analysis || cast.value!=='roles';
    $('#mode-info').textContent={
      solo:'One voice reads the entire story, including dialogue.',
      roles:'HAMR finds the speakers. Choose their voices in Cast after you add the book.',
      enhanced:'Local models design a voice for each character when you add the book. This can take time.'
    }[mode];
    $('#delivery-info').textContent=style.value==='auto'?'Give cues like “she whispered” a change of tone.':'Read at a steady pace without automatic acting cues.';
  }
  form.oninput=remember;
  function chooseFile(item) {
    if (!item) return;
    if (!item.size || item.size>catalog.maxUpload || !catalog.formats.some(ext=>item.name.toLowerCase().endsWith(ext))) {
      file.value='';
      return problem(new Error('Choose a supported, nonempty book up to 256 MB.'));
    }
    $('#form-error').textContent='';
    chosen=item;
    remember();
  }
  $('#formats').onclick=()=>dialog('Supported formats',`<p>${catalog.formats.join(' · ')}</p><p>Choose a single file up to 256 MB. For a folder or larger project, use the HAMR command line.</p>${button('dismiss',null,'Back to book')}`);
  $('#remove').onclick=()=>{chosen=null;file.value='';remember();writing.focus();};
  file.onchange = () => chooseFile(file.files[0]);
  $('#drop').ondragover = e => {e.preventDefault(); $('#drop').classList.add('over');};
  $('#drop').ondragleave = () => $('#drop').classList.remove('over');
  $('#drop').ondrop = e => {e.preventDefault(); $('#drop').classList.remove('over'); chooseFile(e.dataTransfer.files[0]);};
  remember();
  voice.onchange = () => {
    narrator=voice.value;
    audition(narrator,'Hear narrator');
  };
  voice.value=narrator || catalog.default || '';
  voice.onchange();
  form.onsubmit = event => {
    event.preventDefault();
    $('#form-error').textContent='';
    if (readingTask) return notice('A document is already being prepared.');
    const title = $('#title').value.trim() || undefined;
    const manuscript = chosen || (writing.value.trim() && new File([writing.value],'story.txt'));
    if (!manuscript || !manuscript.size || manuscript.size>catalog.maxUpload)
      return problem(new Error('Choose a nonempty file up to 256 MB or paste your story.'));
    const opts={name:manuscript.name, private:!chosen || draft.private, title, mode:draft.mode, performance:draft.style, voice:voice.value};
    function send(path, sha) {
      readingTask=path==='plan'?'Reading document':opts.mode==='enhanced'?'Preparing Full Cast':'Saving reading plan';
      if (path==='queue') {
        dialog(readingTask,`<div class="import-scene"></div>
          <p>${opts.mode==='enhanced'?'Finding speakers and preparing voices locally. This can take a while.':'Saving the document and its reading plan.'}</p>
          <small>Keep Studio open while this finishes.</small>
          <button type="button" class="text-link" data-act="toggleMotion"></button>`);
        $('.import-scene').append(illustration);
      }
      showTask();
      return request(path,{method:'POST',headers:{'Content-Type':'application/octet-stream',
        'X-Hamr-Book':encodeURIComponent(JSON.stringify({...opts,sha}))},body:manuscript})
        .finally(()=>{
          readingTask='';
          if (illustration.parentElement!==$('.banner')) $('.banner').prepend(illustration);
          showTask();
        });
    }
    const name = voice.selectedOptions[0].text;
    busy(event.submitter,'Reading your book…',async()=>{
      const data = await send('plan');
      if (!form.isConnected) return;
      dialog(data.title, `${data.byline?`<p class="plan-byline">${escape(data.byline)}</p>`:''}<p>${escape(name)} · ${opts.performance==='auto'?'Expressive':'Plain'} · ${duration(data.minutes)}</p>
        <h3>Reading plan</h3><p>${plural(data.chapters,'chapter')} · ${plural(data.issues,'source issue')}</p>
        ${data.roles.length?`<p>Initial cast · ${escape(data.roles.join(', '))}</p>`:''}
        ${data.casting?.count?`<p>Preview · ${plural(data.casting.count,'speaking role')} pending. ${opts.mode==='enhanced'?'Analysis will refine these choices.':'Choose voices in Cast after saving. The narrator is a preview.'}</p>`:''}
        ${data.display_review?'<details><summary>Recurring game notices · optional voice review</summary><p>After queuing, run <code>hamr cast displays JOB</code> with the book’s job ID. Add <code>--local</code> for the configured text model. Previewing leaves the cast unchanged.</p></details>':''}
        <small>Reading sample</small><blockquote>${escape(data.sample.join(' ').slice(0,400))}</blockquote>
        <p>Save the source and queue this book locally. ${opts.mode==='enhanced'?'Character analysis starts now. ':''}A running HAMR worker can pick up queued books.</p>
        ${pub.consent()}
        <div class="actions"><button id="save" class="primary">${icon('plus')}Add to queue</button>${button('dismiss',null,'Back')}</div>`);
      $('#save').onclick=event=>busy(event.currentTarget,'Saving…',async()=>{
        await pub.rememberConsent();
        const result = await send('queue',data.sha);
        if(result.warning) notice(result.warning);
        draft={}; catalog=await request('catalog'); catalog.hasBooks=true; modal.close(); location.hash=result.id+'/overview';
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
  pollActivity();
  modal.close();
  audio.pause();
  showTask();
  try {
    const result=await post(path,value);
    catalog=await request('catalog');
    notice(result.status==='needs_review'?'Recording paused for review.':label+' · '+titleCase(result.status || 'complete'));
  } catch(e) { problem(e); }
  finally {
    activeTask=''; pollActivity(); showTask();
    if (['system','book','jobs','books'].includes(view) && !modal.open) navigate(true);
  }
}
function showMotion(processing) {
  const preview=motionPreview(), still=!playMotion || reduced.matches;
  const controls=$('#motion-preview');
  const entering=preview && controls.hidden;
  controls.hidden=!preview;
  const launch=$('.motion-controls .btn');
  if (launch) {
    launch.href=preview?'#system':'#system/preview';
    launch.textContent=preview?'End preview':'Preview animation';
  }
  // A visual rehearsal never replaces live job information or changes the job.
  document.body.classList.toggle('still',still);
  showInk(preview ? location.hash==='#system/preview' : processing);
  if (preview) {
    for (const a of all('#motion-preview .scenes a')) {
      if (a.hash===location.hash) a.setAttribute('aria-current','page');
      else a.removeAttribute('aria-current');
    }
    if (entering && document.activeElement===launch) $('#motion-preview [aria-current]').focus({preventScroll:true});
    $('#motion-preview [data-act=nextShape]').hidden=reduced.matches;
    $('#motion-preview span').hidden=!reduced.matches;
  }
  for (const pause of all('.motion-toggle')) {
    pause.hidden=reduced.matches || (preview && !!pause.closest('#task'));
    pause.ariaLabel=pause.title=still?'Resume motion':'Pause motion';
    pause.innerHTML=icon(still?'play':'pause');
  }
  for (const toggle of all('.motion-controls [data-act=toggleMotion],#modal [data-act=toggleMotion]')) {
    toggle.textContent=playMotion?'Pause motion':'Resume motion';
    toggle.disabled=reduced.matches;
  }
  if ($('#motion-info')) $('#motion-info').textContent=reduced.matches?'Your device requests reduced motion.':
    'Preview the artwork without starting a recording.';
}

function showTask() {
  const pending=catalog?.activity?.pending.length;
  const busy=recording || activeTask || readingTask || pending;
  const stopped=offline || recording?.stale;
  let task=$('#task');
  if (!busy) { task?.remove(); showMotion(false); return; }
  if (!task) {
    task=document.createElement('div');
    task.id='task';
    task.innerHTML=`<div class="work-label">${icon('wave')}<b role="status"></b><span></span></div>
      <div class="work-stats"><progress aria-label="Recorded passages"></progress><span></span><small></small></div>
      <a></a><button class="icon motion-toggle" data-act="toggleMotion"></button>`;
    $('#head').after(task);
  }
  showMotion(!stopped || !!readingTask || !!activeTask || (!!pending && !offline));
  task.classList.toggle('stale',!!stopped);
  const phase=offline?'Updates unavailable':recording?.stale?'No recent checkpoint':
    recording?recording.status==='assembling'?'Assembling audiobook':'Recording':
    readingTask || activeTask || 'Finding publication details';
  const label=$('#task b');
  if (label.textContent!==phase) label.textContent=phase;
  $('#task .work-label span').textContent=recording?.title || (activeTask?'Keep Studio open':'');
  const stats=$('#task .work-stats'), meter=$('#task progress');
  stats.hidden=!recording;
  if (recording) {
    const {done,total,age,status}=recording;
    meter.hidden=!total || status==='assembling';
    if (!meter.hidden) { meter.max=total; meter.value=done; }
    $('#task .work-stats span').textContent=meter.hidden?'':done.toLocaleString()+' of '+total.toLocaleString()+' passages';
    $('#task small').textContent=offline?'Last known progress':(recording.checkpoint?'Saved ':'Started ')+
      (age<10?'just now':age<60?age+'s ago':age<3600?Math.floor(age/60)+'m ago':age<86400?Math.floor(age/3600)+'h ago':Math.floor(age/86400)+'d ago');
    for (const bar of all('[data-recording="'+recording.id+'"]')) {
      if (!total) continue;
      bar.querySelector('progress').max=total;
      bar.querySelector('progress').value=done;
      bar.querySelector('small').textContent='Last checkpoint · '+done.toLocaleString()+' of '+total.toLocaleString()+' passages';
    }
  }
  const link=$('#task a');
  link.hidden=!recording;
  if (recording) {
    link.href=view==='jobs'?'#'+recording.id+'/overview':'#jobs';
    link.textContent=view==='jobs'?'Book':'Jobs';
  }
}
let polling=false, refreshPending=false;
async function pollActivity() {
  clearTimeout(pollTimer);
  if (document.hidden || polling) return;
  polling=true;
  try {
    const before=recording;
    const activity=await request('activity',{signal:AbortSignal.timeout(15000)});
    recording=activity.recording;
    offline=false;
    if (catalog) {
      const previous=catalog.activity, next=activity.enrichment;
      const detailsReady=book?previous.pending.includes(book.id) && !next.pending.includes(book.id):
        previous.finished!==next.finished;
      catalog.activity=next;
      const changed=before?.id!==recording?.id || before?.status!==recording?.status;
      if (detailsReady && ['book','books','system'].includes(view)) refreshPending=true;
      if (changed && (view==='jobs' || view==='books' || (book && [before?.id,recording?.id].includes(book.id)))) {
        refreshPending=true;
      }
      if (refreshPending && !modal.open && !$('#search')?.value && !activeTask &&
          !(view==='system' && main.contains(document.activeElement)) &&
          (view!=='book' || ['overview','cast','editions'].includes(tab))) {
        refreshPending=false;
        navigate(true);
      }
    }
  } catch { offline=true; }
  finally {
    polling=false;
    showTask();
    if (!document.hidden) pollTimer=setTimeout(pollActivity,
      catalog?.activity.pending.length || refreshPending?1800:recording || activeTask || offline?6000:20000);
  }
}
document.addEventListener('visibilitychange',()=>{
  document.body.classList.toggle('motion-hidden',document.hidden);
  pollActivity();
});
reduced.addEventListener('change',showTask);
const actions = {
  ...pub.actions,
  nextShape:()=>nextShape(),
  nextSetting:()=>nextSetting(),
  toggleMotion:()=>{
    playMotion=!playMotion;
    try { localStorage.setItem('studio-motion',playMotion?'on':'off'); } catch {}
    showTask();
  },
  star, cue, listen:playFrom, dismiss:()=>modal.close(), refresh:()=>navigate(true), edit:editCasting,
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
  start:()=>runTask('book/'+book.id+'/resume',{revision:book.revision},'Preparing recording')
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
modal.addEventListener('close',()=>{
  if (modal.contains(illustration)) $('.banner')?.prepend(illustration);
});
$('.skip').onclick=event=>{event.preventDefault(); main.focus();};
async function navigate(refresh=false) {
  const token=++generation;
  if (modal.contains(illustration)) $('.banner').prepend(illustration);
  if (modal.open) modal.close();
  if (!refresh) window.scrollTo(0,0);
  modal.replaceChildren();
  // Leave preview immediately, even when the next page has a long library read.
  if (!$('#motion-preview').hidden && !motionPreview()) {
    showTask();
    listenAlong();
  }
  try {
    if (!catalog) main.innerHTML='<p role="status">Opening your studio…</p>';
    if (!catalog || refresh) catalog=await request('catalog');
    if (token!==generation) return;
    let [id,section,selected,focus]=location.hash.slice(1).split('/').map(decodeURIComponent);
    if (!id) {
      id='books';
      history.replaceState(null,'','#books');
    }
    if (refreshPending && book && id===book.id && ['overview','cast','editions'].includes(section)) refresh=true;
    refreshPending=false;
    view = id==='new' || pages.includes(id) ? id : 'book';
    if (view==='book') {
      tab=tabs.includes(section)?section:'overview';
      if (refresh || book?.id!==id) {
        if (!/^(sample|[a-f0-9]{16})$/.test(id)) throw new Error('Unknown book.');
        if (book?.id!==id) main.innerHTML='<p role="status">Opening the book…</p>';
        const data=id==='sample'?sample:await request('book/'+id);
        if (token!==generation) return;
        book=data;
      }
      bookHeader(); bookPage(selected,focus,refresh);
      if (demo() && !queue.length && !refresh) listen(readings,0,false);
    } else {
      book=null;
      if (view==='new') createBook();
      else if (view==='voices') voices();
      else if (view==='system') system(refresh);
      else if (view==='series') await series(token);
      else await library(view==='jobs',token);
    }
    syncPlayer();
    showTask();
    if (catalog.activity.pending.length || recording || book?.status==='rendering' || view==='jobs') {
      clearTimeout(pollTimer);
      pollTimer=setTimeout(pollActivity,1200);
    }
  } catch(error) {
    if (token!==generation) return;
    view='books'; header('Studio','Your local audiobook library');
    main.innerHTML=`<section class="panel narrow" role="alert"><h2>We couldn’t open that page</h2>
      <p>${escape(error.message)}</p><div class="actions">${button('refresh',null,'Try again')}<a class="text-link" href="#books">Books</a></div></section>`;
  }
}
window.addEventListener('hashchange',()=>navigate());
navigate();
pollActivity();
