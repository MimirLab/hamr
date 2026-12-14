// Publication controls share the Studio dialog and leave audio playback alone.
export function publication({$, all, escape, button, binding, dialog, modal, post, request, notice, busy, navigate, current}) {
  const labels = {title:'Title',authors:'Authors',series:'Series',series_part:'Volume',publisher:'Publisher',
    journal:'Journal',date:'Published',isbn:'ISBN',doi:'DOI',topics:'Topics',synopsis:'Synopsis',cover:'Cover'};
  const joined = items => items.filter(Boolean).join(' · ');
  const link = (url, name) => /^https:\/\/[a-z0-9.-]+\//i.test(url||'') ?
    `<a href="${escape(url)}" target="_blank" rel="noopener noreferrer">${escape(name)}</a>` : escape(name);
  const toggle = (id, label, checked=false) => `<label class="option"><input type="checkbox" id="${id}" ${checked?'checked':''}>${escape(label)}</label>`;
  const control = (action,label,value='',cls='text-link') => button(action,null,label,cls,value);
  const field = (id, label, value='', type='text') =>
    `<label>${label}<input id="${id}" type="${type}" maxlength="240" value="${escape(value)}" autocomplete="off"></label>`;
  const imageUrl = (book, id) => id==='source' ? `book/${book.id}/${book.revision}/original` : `book/${book.id}/art/${id}`;
  const image = (book,id,cls='') => id ? `<img alt="" class="${cls}" src="${escape(imageUrl(book,id))}">` : '';
  // Use the same square as Studio's image cropper. With matching origins,
  // object-position and scale distribute all surplus pixels identically.
  function framing(width,height) {
    // Give extra-tall illustrations a closer view. A saved square is already framed.
    const extra=Math.min(.5,Math.max(0,(height/width-1.5)*3));
    return {x:.5,y:0,zoom:1+Math.round(extra*100)/100};
  }
  function frame(img,{x,y,zoom}) {
    img.style.objectPosition=img.style.transformOrigin=`${x*100}% ${y*100}%`;
    img.style.transform=`scale(${zoom})`;
  }
  document.addEventListener('load',event=>{
    const img=event.target;
    if (img.matches?.('.avatar img')) frame(img,framing(img.naturalWidth,img.naturalHeight));
  },true);
  const portraitPreview = (book,id) => `<span class="avatar" aria-hidden="true">${image(book,id)}</span>`;
  const headline = (d,authors=d.authors?.join(', ')) => joined([authors,joined([d.series,d.series_part && '#'+d.series_part]),d.journal]);
  const options = () => current().catalog.enrichment;
  const pending = () => current().catalog.activity.pending.includes(current().book?.id);
  const online = () => options().online && !current().book.details.private;
  function credit(row,compact=false) {
    if (!row) return '';
    const info=joined([row.provider,row.creator,row.license,row.at?.slice(0,10)]);
    const name=compact && row.creator?row.creator:row.provider;
    const extra=joined([!compact && row.creator,row.license]);
    return `<small class="credit" title="${escape(info)}">${link(row.url,name)}${extra?' · '+escape(extra):''}</small>`;
  }
  function panel() {
    const {book}=current(), d=book.details;
    const author=d.candidates.find(c=>c.id===d.match)?.fields.authors?.[0];
    const photo=author && author===d.authors?.[0] && d.authorArt;
    const subjects=(d.topics||[]).flatMap(t=>d.sourceName==='Open Library' && !d.edits.includes('topics')?
      t.split(/,\s+(?=[A-Z])/):[t]);
    const topics=[...new Set(subjects)].slice(0,5);
    const source=d.synopsisSource;
    const blurb=d.synopsis||d.excerpt;
    const label=d.synopsis?(d.article?'Abstract':'Synopsis'):'Excerpt';
    const intro=joined([d.publisher,d.date,d.status && d.status!=='article' && d.status]);
    const meta=joined([d.isbn && 'ISBN '+d.isbn,d.doi && 'DOI '+d.doi]);
    return `<section class="panel publication">
      <div class="row"><h2>${d.article?'Article details':'Book details'}</h2>${control('detailsEdit','Edit')}</div>
      <div class="byline">${image(book,photo,'author-picture')}<div>
        ${headline(d)?`<h3>${escape(headline(d))}</h3>`:''}
        ${intro?`<p>${escape(intro)}</p>`:''}${meta?`<small>${escape(meta)}</small>`:''}</div></div>
      ${topics.length?`<div class="topics">${topics.map(t=>`<span>${escape(t)}</span>`).join('')}</div>`:''}
      ${blurb?`<div class="blurb">
        <div class="blurb-label">${label}${source?`<small>${link(source.url,source.name)}</small>`:''}</div>
        ${d.synopsis?`<p id="synopsis">${escape(blurb)}</p>`:`<blockquote>${escape(blurb)}${blurb.length===240?'…':''}</blockquote>`}
        ${d.synopsis && blurb.length>300?'<button class="text-link" data-act="expandSynopsis" aria-expanded="false" aria-controls="synopsis">Read more</button>':''}
      </div>`:''}
      ${d.generated.includes('topics')?'<small>Topics suggested by local AI</small>':''}
      ${pending()?'<p role="status">Finding details and artwork…</p>':d.message?`<p role="status">${escape(d.message)}</p>`:''}
      <div class="actions">${control('artPicker','Choose cover','','')}${control('identify',d.article?'Identify article':'Identify book')}${control('detailRefresh','Refresh')}</div>
      <details><summary>${escape(d.sourceName||'Local details')} · Sources & privacy</summary>
        ${d.sourceUrl?link(d.sourceUrl,'Publication record'):''}
        ${credit(d.artwork[d.art])}${credit(d.artwork[photo])}
        <p>${d.private?'Private book. Online matching is off.':options().online?'Lookup is enabled for publications.':'Online matching is off for this library.'}</p>
        <div class="actions">${control('privacy',d.private?'Allow lookups for this book':'Keep this book private')}<a href="#system" class="text-link">Settings</a></div>
      </details></section>`;
  }
  function settingsPanel() {
    const {catalog}=current(), cfg=options();
    return `<section class="panel publication"><h2>Artwork & metadata</h2>
      ${toggle('online','Automatically match published documents',cfg.online)}
      <p>Look up publication identifiers or titles and authors. Pasted stories and private books stay local. No manuscript or cast text is uploaded.</p>
      <details><summary>Online sources</summary>
      ${catalog.providers.map((p,i)=>toggle('source-'+i,p,!cfg.disabled.includes(p))).join('')}
      <small>Fan artwork uses public character links from Wikidata. No character biographies are imported.</small>
      ${field('openalex','OpenAlex key (optional)','','password')}
      <small>Saved locally in this library.${cfg.keySaved?' Leave blank to keep the saved key.':''}</small>
      ${cfg.keySaved?toggle('forget','Remove saved key'):''}</details>
      ${toggle('summaries','Local AI synopses and topics for unmatched documents',cfg.summaries)}
      <small>${catalog.analysis?'Uses the configured local model when available.':'Set up local Full Cast analysis to use this option.'}</small>
      <div class="actions">${control('saveSources','Save settings','','primary')}${control('refreshAll','Refresh library artwork and metadata')}</div>
      ${catalog.activity.pending.length?'<p role="status">Updating your shelf…</p>':''}</section>`;
  }
  function consent() {
    return options().online==null ? `<section class="consent">${toggle('consent','Look up artwork and publication details online')}
      <small>Save this choice for this library. Only publication IDs or titles and authors are sent. Private documents stay local. Change this in System.</small></section>` : '';
  }
  async function rememberConsent() {
    if ($('#consent')) current().catalog.enrichment=await post('enrichment/settings',{online:$('#consent').checked});
  }
  function body(action, args={}) {
    const {book}=current();
    return {revision:book.revision,stamp:book.details.stamp,action,...args};
  }
  const send = (action,args) => post('book/'+current().book.id+'/details',body(action,args));
  async function save(action,args,feedback='Details updated') {
    await send(action,args);
    modal.close();
    notice(feedback);
    await navigate(true);
  }
  function edit() {
    const d = current().book.details;
    dialog('Edit details',`<p>These changes appear in Studio. Apply them to the audiobook in Editions.</p>
      <div class="edit-details">${Object.keys(labels).filter(k=>k!=='cover').map(k=>{
        const value=d[k]||'';
        if (['authors','topics','synopsis'].includes(k))
          return `<label class="wide">${labels[k]}${k==='synopsis'?'':' · one per line'}<textarea id="meta-${k}" rows="${k==='synopsis'?4:2}" maxlength="1200">${escape(Array.isArray(value)?value.join('\n'):value)}</textarea></label>`;
        return field('meta-'+k,labels[k],value);
      }).join('')}</div>
      <div class="actions">${control('detailsSave','Save changes','','primary')}${d.edits.length?control('detailsReset','Reset edits'):''}</div>`);
  }
  function identify() {
    const {book}=current(), d=book.details;
    dialog(d.article?'Identify article':'Identify book',`${online()?`<p>Search with a publication identifier or enter the public title and author.</p>
      ${field('identifier','ISBN or DOI',d.isbn||d.doi)}${field('lookupTitle','Title',d.title)}${field('lookupAuthor','Author',d.authors?.[0])}
      ${toggle('isPaper','Research article',d.article)}
      <small>Only the identifier is searched when one is entered.</small>
      <div class="actions">${control('searchPublication','Search','','primary')}</div>`:
      `<p>${d.private?'This book is private. Change its privacy in Overview to enable matching.':'Turn on online matching in System to search.'}</p><a class="text-link" href="#system">Settings</a>`}
      ${d.candidates.map(c=>`<div class="candidate">${image(book,c.art)}
      <div><b>${escape(c.fields.title)}</b><p>${escape(joined([headline(c.fields),c.fields.publisher,c.fields.date,c.language,c.fields.isbn,c.fields.doi]))}</p>
      ${credit(c)}
      <div class="actions">${c.id===d.match?'Selected':control('selectMatch','Use this match',c.id)}${control('dismissMatch','Dismiss',c.id)}</div></div></div>`).join('')}`);
  }
  function artPicker(portrait=false) {
    const {book,role}=current(), d=book.details, slot=portrait?d.slots[role.id]:'cover';
    const selected=portrait?d.portraits[role.id]:d.art;
    const choices=Object.values(d.artwork).filter(a=>(a.slots||[a.slot]).includes(slot));
    if (!portrait && d.hasSource) choices.unshift({id:'source',provider:'Embedded cover'});
    if (!portrait) choices.push({id:null,provider:'Designed binding'});
    dialog(portrait?'Portrait for '+role.name:'Choose cover',`<div id="art-picker" data-role="${escape(portrait?role.id:'')}">
      ${choices.length?`<div class="art-grid">${choices.map(a=>`<div class="art-choice">
        <button data-act="artUse" data-value="${escape(a.id || 'none')}" aria-label="Use ${escape(a.provider)} image" aria-pressed="${a.id===selected}">
          ${portrait?portraitPreview(book,a.id):a.id?image(book,a.id):binding({...book,art:null})}
          <span>${a.id===selected?'Selected':portrait?'Use portrait':'Use cover'}</span>
        </button>
        ${portrait?control('crop','Adjust crop',a.id):''}
        ${credit(a)}
      </div>`).join('')}</div>`:''}
      <div class="art-upload">
        <label>Upload ${portrait?'portrait':'cover'}<input type="file" id="local-art" accept="image/jpeg,image/png,image/webp"></label>
        <small>JPEG, PNG or WebP · up to 12 MB</small>
        <div class="upload-preview" hidden>${portrait?'<span class="avatar"><canvas></canvas></span>':'<canvas></canvas>'}${control('artUpload','Use image','','primary')}</div>
      </div>
      <div class="actions">${!portrait && d.match && !d.article && online()?control('moreArt','Find other covers'):''}
      ${portrait?control('artUse','Use initials','none'):''}${control('artUse','Restore default','reset')}</div></div>`);
    const input=$('#local-art'), preview=$('.upload-preview'), canvas=preview.querySelector('canvas');
    input.onchange=async()=>{
      preview.hidden=true;
      const file=input.files[0], error=$('#modal .error');
      error.textContent='';
      if (!file) return;
      if (!file.size || file.size>12*1024*1024) {
        error.textContent='Choose an image up to 12 MB.';
        return;
      }
      try {
        const bitmap=await createImageBitmap(file);
        try {
          if (file!==input.files[0]) return;
          const scale=Math.min(1,320/Math.max(bitmap.width,bitmap.height));
          canvas.width=Math.max(1,Math.round(bitmap.width*scale));
          canvas.height=Math.max(1,Math.round(bitmap.height*scale));
          canvas.getContext('2d').drawImage(bitmap,0,0,canvas.width,canvas.height);
          if (portrait) frame(canvas,framing(bitmap.width,bitmap.height));
          preview.hidden=false;
          preview.scrollIntoView({block:'nearest'});
        } finally { bitmap.close(); }
      } catch { error.textContent='Choose a readable JPEG, PNG or WebP image.'; }
    };
  }
  function crop(id) {
    const {book}=current();
    dialog('Crop portrait',`<div class="framing">
      <div class="crop-pair">
        <div class="original" aria-hidden="true">${image(book,id)}<span></span></div>
        <div class="crop">${image(book,id)}</div>
      </div>
      <p class="muted">Tap the original or drag the portrait to reframe.</p>
      ${['zoom','x','y'].map((k,i)=>`<label>${['Zoom','Horizontal','Vertical'][i]}<output for="crop-${k}"></output>
        <input id="crop-${k}" type="range" min="${i?0:1}" max="${i?1:4}" step=".01"></label>`).join('')}
      <div class="actions">${control('cropSave','Apply crop',id,'primary')}${control('cropReset','Reset framing')}${control('portrait','Back')}</div>
      </div>`);
    const img=$('.crop img'), area=$('.crop'), zoom=$('#crop-zoom'), x=$('#crop-x'), y=$('#crop-y');
    const save=$('[data-act=cropSave]'), original=$('.original'), ring=$('.original span');
    save.disabled=true;
    let drag;
    function preview() {
      const data=cropData();
      const side=Math.min(img.naturalWidth,img.naturalHeight)/data.zoom;
      if (!side) return;
      frame(img,data);
      ring.style.width=side/img.naturalWidth*100+'%';
      ring.style.height=side/img.naturalHeight*100+'%';
      ring.style.left=(1-side/img.naturalWidth)*data.x*100+'%';
      ring.style.top=(1-side/img.naturalHeight)*data.y*100+'%';
      x.disabled=side>=img.naturalWidth;
      y.disabled=side>=img.naturalHeight;
      for (const slider of [zoom,x,y]) {
        slider.previousElementSibling.value=slider.disabled?'':slider===zoom?
          data.zoom.toFixed(2)+'×':Math.round(Number(slider.value)*100)+'%';
      }
    }
    function reset() {
      if (!img.naturalWidth) return;
      const initial=framing(img.naturalWidth,img.naturalHeight);
      x.value=initial.x; y.value=initial.y; zoom.value=initial.zoom;
      save.disabled=false;
      preview();
    }
    img.draggable=false;
    img.onload=reset;
    img.onerror=()=>{if (img.isConnected) $('#modal .error').textContent='Image unavailable. Choose another portrait.';};
    for (const slider of [zoom,x,y]) slider.oninput=preview;
    $('[data-act=cropReset]').onclick=reset;
    original.onclick=e=>{
      if (save.disabled) return;
      const box=original.getBoundingClientRect();
      const side=Math.min(img.naturalWidth,img.naturalHeight)/Number(zoom.value);
      if (!x.disabled) x.value=((e.clientX-box.left)/box.width*img.naturalWidth-side/2)/(img.naturalWidth-side);
      if (!y.disabled) y.value=((e.clientY-box.top)/box.height*img.naturalHeight-side/2)/(img.naturalHeight-side);
      preview();
    };
    area.onpointerdown=e=>{
      if (!e.isPrimary || e.button!==0 || save.disabled) return;
      area.setPointerCapture(e.pointerId);
      const scale=area.clientWidth*Number(zoom.value)/Math.min(img.naturalWidth,img.naturalHeight);
      drag={left:e.clientX,top:e.clientY,dx:img.naturalWidth*scale-area.clientWidth,
        dy:img.naturalHeight*scale-area.clientHeight,...cropData()};
    };
    area.onpointermove=e=>{
      if (!drag || !area.hasPointerCapture(e.pointerId)) return;
      if (drag.dx>0) x.value=drag.x+(drag.left-e.clientX)/drag.dx;
      if (drag.dy>0) y.value=drag.y+(drag.top-e.clientY)/drag.dy;
      preview();
    };
    area.onlostpointercapture=()=>{drag=null;};
    reset();
  }
  const cropData = () => Object.fromEntries(['x','y','zoom'].map(k=>[k,Number($('#crop-'+k).value)]));
  async function review() {
    const {book}=current(), result=await send('review');
    if (book!==current().book) return;
    if (!Object.keys(result.after).length) {
      notice('The audiobook already matches these details.');
      return;
    }
    const format = (k,v) => !v?'None':k==='cover'?image(book,v):escape(Array.isArray(v)?v.join(', '):v);
    dialog('Apply to audiobook',`<p>${book.status==='ready'?'Create a new edition using the same recording. The current edition remains on disk.':'Update the tags for the next recording. No audio will be generated now.'}</p>
      <div id="changes" data-token="${result.token}">${Object.entries(result.after).map(([k,v])=>`<label class="option">
      <input type="checkbox" checked value="${k}"><span><b>${labels[k]}</b>
      <span class="comparison"><span>${format(k,result.before[k])}</span> → <span>${format(k,v)}</span></span></span></label>`).join('')}</div>
      ${result.after.cover?.startsWith('art-')?toggle('rights','I have permission to include this cover in the audiobook.'):''}
      <div class="actions">${control('applyTags','Apply selected changes','','primary')}${control('dismiss','Cancel')}</div>`);
  }
  const actions = {
    detailsEdit:edit, identify, artPicker:()=>artPicker(), portrait:()=>artPicker(true), crop:b=>crop(b.dataset.value),
    detailsSave:async()=>{
      const changes={}, d=current().book.details;
      for (const input of all('[id^="meta-"]')) {
        const k=input.id.slice(5), list=['authors','topics'].includes(k);
        const value=list?input.value.split('\n').map(x=>x.trim()).filter(Boolean):input.value.trim();
        if (JSON.stringify(value)!==JSON.stringify(d[k] || (list?[]:''))) changes[k]=value;
      }
      await save('edit',{fields:changes});
    },
    detailsReset:()=>save('reset'), privacy:()=>save('private',{private:!current().book.details.private}),
    detailRefresh:()=>save('refresh',{},'Refreshing details…'),
    searchPublication:()=>save('search',{identifier:$('#identifier').value,title:$('#lookupTitle').value,
      author:$('#lookupAuthor').value,article:$('#isPaper').checked},'Looking for a match…'),
    selectMatch:b=>save('select',{id:b.dataset.value}), dismissMatch:b=>save('dismiss',{id:b.dataset.value},'Match dismissed'),
    moreArt:()=>save('alternates',{},'Finding more covers…'),
    artUse:b=>save('art',{role:$('#art-picker').dataset.role,id:b.dataset.value==='none'?null:b.dataset.value},'Artwork updated'),
    cropSave:b=>save('art',{role:current().role.id,id:b.dataset.value,crop:cropData()},'Portrait updated'),
    artUpload:async()=>{
      const file=$('#local-art').files[0];
      if (!file || !file.size || file.size>12*1024*1024) throw new Error('Choose an image up to 12 MB.');
      const options=body('art',{role:$('#art-picker').dataset.role});
      await request('book/'+current().book.id+'/art',{method:'POST',body:file,headers:{
        'Content-Type':'application/octet-stream','X-Hamr-Art':encodeURIComponent(JSON.stringify(options))}});
      modal.close(); notice('Artwork updated'); await navigate(true);
    },
    saveSources:async()=>{
      const cfg={online:$('#online').checked,summaries:$('#summaries').checked,
        disabled:current().catalog.providers.filter((p,i)=>!$('#source-'+i).checked)};
      if ($('#forget')?.checked) cfg.token='';
      else if ($('#openalex').value) cfg.token=$('#openalex').value;
      await post('enrichment/settings',cfg); notice('Library settings saved'); await navigate(true);
    },
    refreshAll:async()=>{await post('enrichment/refresh',{});notice('Refreshing library details…');await navigate(true);},
    editionReview:review,
    applyTags:()=>save('apply',{token:$('#changes').dataset.token,fields:all('#changes input:checked').map(c=>c.value),
      rights:!!$('#rights')?.checked},'Audiobook details applied')
  };
  const handlers=Object.fromEntries(Object.entries(actions).map(([name,run])=>[name,b=>busy(b,'Working…',()=>run(b))]));
  handlers.expandSynopsis=b=>{
    const expanded=$('#synopsis').classList.toggle('expanded');
    b.setAttribute('aria-expanded',String(expanded));
    b.textContent=expanded?'Show less':'Read more';
  };
  return {panel,settingsPanel,headline,consent,rememberConsent,image,credit,actions:handlers};
}
