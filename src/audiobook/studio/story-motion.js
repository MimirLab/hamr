import {spirits} from './spirits.js';
import {panorama,animateShore} from './shore.js';

// The print stays intact on disk. These shapes follow the original pen strokes
// in the two illustrations' own coordinate systems.
export const listener = `<svg viewBox="0 0 1278 1230" class="raven" aria-hidden="true">
  <defs>
    <image id="listener-print" width="1278" height="1230" href="hamr-listener.png"/>
    <clipPath id="perch"><path d="M0 540L350 540 450 450 660 386 773 410 800 479 891 546 1278 555V1230H0Z"/></clipPath>
    <clipPath id="crown"><path d="M0 0H864V421L783 461 757 426 741 472 706 429 682 475 663 456 620 504 629 469 563 527 560 483 506 562 498 520 468 576 472 504 412 540 429 493 350 506H0Z"/></clipPath>
    <clipPath id="quill"><path d="M815 492L955 315 1150 300V540L927 546Z"/></clipPath>
  </defs>
  <g class="ear-feather"><use href="#listener-print" clip-path="url(#quill)"/></g>
  <use href="#listener-print" clip-path="url(#perch)"/>
  <g class="turn">
    <use href="#listener-print" clip-path="url(#crown)"/>
    <g class="blink">
      <path fill="#141c33" d="M476 324Q496 196 598 284L576 298Q522 270 476 324Z"/>
      <path d="M482 308Q523 248 585 278M497 315Q530 280 563 288" fill="none" stroke="#60738e" stroke-width="8" stroke-linecap="round"/>
      <path d="M479 310Q534 267 591 286" fill="none" stroke="#060f20" stroke-width="12" stroke-linecap="round"/>
    </g>
    <g class="echo" fill="none" stroke="#eaa244" stroke-width="17" stroke-linecap="round">
      <path d="M898 209Q957 245 907 287"/>
      <path d="M942 176Q1032 229 961 282"/>
      <path d="M980 140Q1104 212 1025 282"/>
    </g>
  </g>
</svg>`;

// Each figure has its own pose and articulation. The common ink trail ties
// the beats together, and the sound wave is ornamental, never a meter.
const print = (shape) => `<use href="#story-print" clip-path="url(#${shape})"/>`;
const gildedStag = `<g transform="translate(201 7)"><g class="stag">
  <path fill="url(#leaf)" d="M-45 189Q76 177 106 119L119 86 137 83Q197 98 225 54L233 62 241 58 252 71 248 80 214 94Q190 121 161 120 156 174 123 184 128 174 129 168 107 191 68 192L80 184Q26 203-45 189Z"/>
  <path fill="#1c2932" d="M146 98Q165 88 187 86L171 103Q164 99 146 98M235 63L250 71 232 75 226 69M245 78Q222 80 205 95L219 90Z"/>
  <circle cx="172" cy="95" r="3.2" fill="#f8c56c"/>
  <path d="M150 92Q107 59 69 72 95 96 132 100L119 94 152 101" fill="url(#leaf)"/>
  <path d="M135 93Q105 72 81 76L121 91 106 80M110 157Q143 132 145 111 147 153 92 181L115 160 59 180 99 151 76 163Q118 126 122 109L111 144 139 106" fill="#243039"/>
  <g fill="none" stroke-linecap="round" stroke-linejoin="round">
    <g stroke="url(#leaf)" stroke-width="5" class="antlers">
      <path d="M152 94C132 45 69 71 34 31L22 12M75 53Q49 32 59 10M96 57Q71 22 92 7M123 65Q102 47 118 19M43 39L12 32 0 21"/>
      <path d="M156 89Q167 59 149 26L133 10M155 42Q173 24 166 6M158 64Q192 43 192 22L189 12M181 40L202 31"/>
    </g>
    <path d="M141 83Q100 62 64 67M144 154L155 133M85 191Q135 170 144 140M5 179Q91 162 103 140M51 172Q89 155 96 144M117 90L89 78" stroke="#e69b43" stroke-width="2"/>
    <path d="M242 74Q211 78 205 87M128 146L145 118M127 112Q110 143 96 151M155 93L183 85M120 88L99 82M117 171Q138 156 148 128M130 181L147 162" stroke="#fff1af" stroke-width="2"/>
    <path d="M197 85L218 74M170 115L185 108M155 119L151 128M137 107L115 138M80 176Q51 191 7 193" stroke="#a35d27" stroke-width="2"/>
  </g>
</g></g>`;

// A wave follows each trio in ink. Both scenes draw from the same cast.
const animals = [
  {
    name:'Raven', pose:'flight', frame:'174 0 302 220',
    motion:{arcs:1.6, height:.15, pitch:19, seconds:7.2, spread:true},
    line:'M363 80L323 54 260 45 184 14 206 46 250 69 221 63 251 88 310 109 258 121 211 155 307 142 388 110 418 81 450 74 435 65 459 54 429 48 403 54 384 75 363 80',
    detail:'M206 46L281 66 323 54 338 89 388 110 384 75M250 69L281 66 310 109 338 89 363 80M251 88L281 66M258 121L307 142 310 109 388 110M403 54L416 63 435 65',
    gold:`<g transform="translate(-60 10) scale(.50)">
      <g class="wing">${print('wing')}</g>${print('flying')}
    </g>`
  },
  {
    name:'Wolf', pose:'song', frame:'169 0 308 220',
    motion:{arcs:1.21, height:.055, pitch:0, seconds:7.4, crest:true},
    line:'M181 148L260 115 288 91 328 80 303 50 344 56 373 46 410 38 452 12 460 25 438 53 412 70 434 67 455 52 449 72 414 88 395 129 358 153 371 127 333 143 279 139 239 151',
    detail:'M260 115L325 110 328 80 344 56 380 62 410 38 412 70 392 94 358 153M303 50L338 73 380 62 392 94 325 110 279 139M328 80L367 95 333 143M414 88L392 94M452 12L447 34 460 25',
    gold:`<g transform="translate(-223 -31) scale(.50)">
      <g class="muzzle"><g class="jaw">${print('howl')}</g>${print('wolf')}</g>
    </g>`
  },
  {
    name:'Stag', pose:'forest', frame:'156 0 299 220',
    motion:{arcs:1.15, height:.074, pitch:0, seconds:7, crest:true},
    line:'M211 154L294 131 337 93 300 86 268 63 314 66 350 83 389 75 428 53 455 67 442 83 408 92 377 112 358 149 312 153',
    detail:'M337 93L350 83 374 91 389 75 408 92M374 91L377 112 337 93 312 153M294 131L377 112M428 53L434 71 455 67M350 83L325 56 281 47 230 37 196 18M230 37L216 10M281 47L265 31 267 13M325 56L305 32 310 17M357 81L359 45 344 23 326 14M359 45L379 28 381 12M357 69L396 45 407 23',
    gold:`<g transform="translate(33 11) scale(.90)">${gildedStag}</g>`
  },
  ...spirits
];

function inkAnimal({pose='carving',frame='0 -26 304 220',gold,name}) {
  return `<svg class="form ${pose}" viewBox="${frame}" data-spirit="${name}">${gold}</svg>`;
}

// Broken edges in a feathered veil. The higher wisp is behind the
// spirits, while the nearer one picks up the light of a passing figure.
const cloud=depth=>`<i class="cirrus ${depth}"><svg width="100%" height="100%" viewBox="0 0 400 52" preserveAspectRatio="none" fill="#88aac5">
  <path opacity=".29" d="M4 40Q56 35 106 28T181 26Q222 27 255 16Q287 5 325 10L399 7Q309 10 286 20Q244 33 196 31T4 40"/>
  <path opacity=".21" d="M30 32L158 13 133 20Q200 11 221 20Q182 16 121 25ZM202 39Q261 27 290 29L358 21 290 32Z"/>
  <path opacity=".36" d="M31 41L133 29 90 36ZM159 19Q190 14 204 16L182 16ZM235 22Q271 12 296 12L277 15ZM275 34L380 22 317 32Z"/>
</svg></i>`;

const sky=`${panorama}
<div class="night-sky">
  <svg class="distant-stars" fill="none" stroke-linecap="round">
    <defs>
      <marker id="beacon" markerUnits="userSpaceOnUse" markerWidth="10" markerHeight="10" refX="5" refY="5">
        <circle cx="5" cy="5" r="3.5" fill="url(#shine)" opacity=".32"/>
        <circle cx="5" cy="5" r=".85" fill="#fff4d2"/>
      </marker>
    </defs>
    <g class="fixed-stars"></g>
  </svg>
  <svg class="star-map" fill="none"></svg>
  ${cloud('high')}
</div>
<svg class="moon" viewBox="-61 -61 122 122">
  <defs>
    <radialGradient id="shine"><stop stop-color="#fff4b9"/><stop offset=".23" stop-color="#ffd784" stop-opacity=".7"/><stop offset="1" stop-color="#f7a04f" stop-opacity="0"/></radialGradient>
    <radialGradient id="earthshine" cx=".78" cy=".22" r=".7">
      <stop stop-color="#16283b"/><stop offset=".72" stop-color="#233448"/><stop offset="1" stop-color="#465061"/>
    </radialGradient>
  </defs>
  <circle class="moonlight" r="61" fill="url(#shine)" fill-opacity=".33"/>
  <!-- The unlit limb still blocks the stars while the crescent dims. -->
  <circle cx="-.5" cy=".5" r="19" fill="url(#earthshine)"/>
  <g class="moonlight">
    <path fill="#edd19b" d="M5-18Q-13-22-19-3C-22 20 9 29 18 5Q-2 3 5-18Z"/>
    <path fill="#d49f68" opacity=".6" d="M-13-6Q-8-12-6-5L-9-1-13-2ZM-4 7L1 5 5 9 0 11-3 10ZM-6-14L-3-15-4-11Z"/>
    <path fill="#fff9cc" d="M-14-12Q-22 12 2 17Q-24 15-14-12"/>
  </g>
</svg>`;

const forge = `<div class="story-motion" aria-hidden="true">
  ${sky}
  <div class="ink-work">
  <svg class="stream" viewBox="-60 0 780 220" preserveAspectRatio="none">
    <defs>
      <linearGradient id="leaf" x2=".3" y2="1"><stop stop-color="#b9672d"/><stop offset=".44" stop-color="#ffdb84"/><stop offset=".7" stop-color="#ec9239"/><stop offset="1" stop-color="#ffda83"/></linearGradient>
      <image id="story-print" href="hamr-storyforge.png" width="1774" height="887"/>
      <clipPath id="wing"><path d="M842 187Q806 167 794 119L739 90 645 68 532 19 503 62 537 117 582 172 674 227 759 235 820 214Z"/></clipPath>
      <clipPath id="flying"><path d="M716 204L803 143Q837 187 870 161L864 157 891 148 880 144Q926 121 953 126 1003 103 1018 130Q999 124 969 155 1001 155 1013 166Q950 169 941 224L931 245 931 229 903 272 903 263Q871 294 854 287L852 281 823 295 827 288 780 294 737 331 738 324 710 336 715 328 671 366 676 339Q650 367 674 408 614 381 634 314L626 313 653 275 613 300Q630 257 697 252L760 232Z"/></clipPath>
      <clipPath id="wolf"><path d="M798 393Q854 341 940 346L1005 340 1042 326 1003 324 1030 310 1067 301 1000 291 1031 276 1067 279 1119 263 1077 263 1125 243Q1094 229 1151 213L1131 196 1184 186 1218 162 1263 152 1276 158 1343 106Q1367 103 1363 156L1359 162 1355 151 1277 241 1215 332 1189 413 1116 432 1015 397Q888 364 800 412Z"/></clipPath>
      <clipPath id="howl"><path d="M1251 238L1309 204 1349 176 1354 166 1360 172 1362 160Q1384 179 1360 205 1310 220 1304 268L1307 308 1296 289 1283 350 1281 323 1253 396 1258 372Q1222 444 1122 433L1202 383Z"/></clipPath>
    </defs>
    <g class="music" fill="none" stroke="url(#leaf)" stroke-linecap="round">
      <path stroke-width="2" d="M-370 113Q-75 185-20 131C93 43 83 243 233 176S475 204 507 122Q546 43 680 108T1078 89"/>
      <path stroke-width="4" class="tracer" pathLength="100" d="M-370 96Q-75 171-20 117C94 46 91 235 226 176S478 201 508 117Q554 37 680 100T1078 75"/>
      <path d="M17 100Q80 70 122 139T221 184M420 172C551 218 482 49 634 68M99 116Q142 130 158 105T140 88Q129 94 145 100M498 157Q525 140 535 156T526 172"/>
    </g>
  </svg>
  <div class="cinders">${'<i></i>'.repeat(16)}</div>
  <svg class="wake" fill="none" stroke-linecap="round">
    <path pathLength="100" stroke="#f0ad56" stroke-width="1.2"/>
    <path pathLength="100" stroke="#ffe9a0" stroke-width="2.5"/>
    <path pathLength="100" stroke="#f9c167" stroke-width="1"/>
    <path pathLength="100" stroke="#ffdb8e" stroke-width="1.6"/>
  </svg>
  ${animals.map(inkAnimal).join('')}
  <svg class="form wave" viewBox="182 0 292 220" preserveAspectRatio="none" fill="url(#leaf)">
      ${[10,22,36,57,88,121,108,76,39,25,37,58,91,130,153,126,95,69,55,77,89,60,38,20,10].map((v,i)=>`<rect x="${205+i*10}" y="${110-v/2}" width="6" height="${v}" rx="3"/>`).join('')}
  </svg>
  </div>
  ${cloud('near')}
</div>`;

const between = (a,b) => a + Math.random()*(b-a);

// Follow the distant peaks, steeple and tree tips in the original painting.
// Project the edge whenever the banner changes size, including a phone crop.
const ridge=[
  [0,0],[193,0],[275,36],[251,72],[357,109],[323,162],[279,170],[281,203],[264,221],
  [324,198],[348,202],[401,178],[418,184],[443,168],[466,179],[511,162],[519,151],
  [534,156],[556,148],[589,174],[614,165],[658,201],[676,207],[721,193],[738,202],
  [787,243],[806,234],[839,261],[896,239],[925,242],[1017,281],[1074,265],
  [1111,247],[1180,267],[1199,264],[1265,280],[1299,268],[1349,281],[1423,250],
  [1490,239],[1564,259],[1586,224],[1614,213],[1624,173],[1636,215],[1692,186],[1705,204],[1669,232],[1687,253],
  [1740,264],[1801,236],[1873,223],[1891,166],[1906,167],[1933,111],[1940,81],
  [1954,94],[1917,40],[1993,32],[2032,0],[2172,0]
];
function clipSky(field,painting) {
  const sky=field.getBoundingClientRect(), art=painting.getBoundingClientRect();
  const edge=ridge.map(([x,y])=>{
    const left=art.x-sky.x+x*art.width/2172;
    const top=art.y-sky.y+y*art.height/724;
    return `${left.toFixed(1)}px ${top.toFixed(1)}px`;
  });
  field.parentElement.style.clipPath=`polygon(0 0,${edge.join(',')},100% 0)`;
}

// One faint point per jittered cell, with a few brighter stars. Four paths
// cover the entire sky. The jitter stays the same when the window resizes.
function scatter(field) {
  const {width,height}=field.getBoundingClientRect();
  const step=Math.max(2.6, Math.min(6.5,width/133,height/29));
  const stars=['','','',''];
  function point(i,j) {
    let hash=Math.imul(i+53,0x9e3779b1)^Math.imul(j+151,0x85ebca77);
    hash=Math.imul(hash^(hash>>>16),0x7feb352d);
    hash^=hash>>>15;
    return [(i+.06+(hash&255)/290)*step,(j+.06+((hash>>>8)&255)/290)*step,hash>>>24];
  }
  for (let j=0;j*step<height;j++) {
    for (let i=0;i*step<width;i++) {
      const [x,y,luminance]=point(i,j);
      const tier=luminance<186 ? 0 : luminance<230 ? 1 : luminance<250 ? 2 : 3;
      stars[tier]+=`M${x.toFixed(1)} ${y.toFixed(1)}h.01`;
    }
  }
  field.querySelector('.fixed-stars').innerHTML=stars.map(d=>`<path d="${d}"/>`).join('');
  return (x,y)=>point(Math.floor(x/step),Math.floor(y/step));
}

function traceFigure(map,field,star,animal,place) {
  const box=map.getBoundingClientRect(), sky=field.getBoundingClientRect();
  const dx=box.left-sky.left, dy=box.top-sky.top;
  // Stay clear of the trees, the moon, and the current book's title.
  const left=Math.max(0,.15*sky.width-dx);
  const right=Math.min(.90*box.width,.845*sky.width-dx);
  const scale=Math.min((right-left)/335,box.height/171)*place.size;
  if (scale<=0) return;
  const x0=dx+left+(right-left-304*scale)*place.x;
  const y0=dy+(box.height-169*scale)*place.y;
  // The three original drawings have a different viewBox origin.
  const project=d=>d.replace(/(\d+) (\d+)/g,(_,x,y)=>{
    const [sx,sy]=star(x0+(x-(animal.frame?168:0))*scale,y0+(+y+(animal.frame?2:0))*scale);
    return `${(sx-dx).toFixed(1)} ${(sy-dy).toFixed(1)}`;
  });
  const line=project(animal.line), detail=project(animal.detail);
  const paths=map.querySelectorAll('.constellation path');
  paths[0].setAttribute('d',detail);
  paths[1].setAttribute('d',line);
  paths[2].setAttribute('d',line+detail);
}

// Arcs count half-waves per crossing. Limit both the height of a leap
// and the slope on a short screen. A portrait rises once and holds its pose.
function journey({arcs,height,pitch,seconds,spread,crest}) {
  const turns=Math.PI*arcs*between(.85,1.15);
  return {reverse:Math.random()<.5,enter:between(.01,.23),leave:between(.02,.23),
    size:spread ? between(.81,.87) : between(.85,.96), turns, height,
    phase:crest ? Math.PI-turns*between(.43,.57) : between(0,Math.PI*2),
    slope:Math.tan(pitch*Math.PI/180),bend:between(-.17,.17),duration:seconds*between(.92,1.08)};
}

// Match the tangent at each bend so the spirit can bank without a kink.
// The gold threads use the same course, trailing a little behind the body.
function course(work,form,flight) {
  const {width,height}=work.getBoundingClientRect();
  if (!width || !height) return;
  const size=Math.min(height*flight.size,width*.51);
  const range=width-size;
  const span=range*(1-flight.enter-flight.leave);
  const start=size/2+range*flight.enter;
  const {reverse,phase,turns,bend,slope}=flight;
  const lift=height*flight.height;
  const amplitude=slope ? Math.min(lift,span*slope/(turns*(1+Math.abs(bend)))) : lift;
  const x=t=>reverse ? width-(start+span*t) : start+span*t;
  // Let a short climb open into a longer glide, or the reverse.
  const angle=t=>phase+turns*t+bend*Math.sin(turns*t);
  const step=1/6;
  function ribbon(flourish) {
    const y=t=>height/2+amplitude*Math.cos(angle(t))+flourish*Math.sin(13*t+phase);
    const rise=t=>(-amplitude*turns*(1+bend*Math.cos(turns*t))*Math.sin(angle(t))
                     +13*flourish*Math.cos(13*t+phase))*step/3;
    let path=`M${x(0)} ${y(0)}`;
    for (let i=0;i<6;i++) {
      const a=i*step,b=(i+1)*step;
      path+=`C${x(a+step/3)} ${y(a)+rise(a)} ${x(b-step/3)} ${y(b)-rise(b)} ${x(b)} ${y(b)}`;
    }
    return path;
  }
  const path=ribbon(0);
  form.style.width=`${size}px`;
  work.style.setProperty('--course',`path("${path}")`);
  form.style.offsetPath='var(--course)';
  form.classList.toggle('westbound',reverse);
  form.classList.toggle('upright',!slope);
  const curl=Math.min(.07*height,.04*span);
  const ribbons=[path,path,ribbon(curl),ribbon(-.72*curl)];
  work.querySelectorAll('.wake path').forEach((p,i)=>p.setAttribute('d',ribbons[i]));
}

// Draw a whole cast before repeating one. Keep the previous few animals
// away from the join between shuffles, even in a multi-hour recording.
function shuffle(previous) {
  const deck=animals.slice();
  for (let i=deck.length-1;i>0;i--) {
    const j=Math.floor(Math.random()*(i+1));
    [deck[i],deck[j]]=[deck[j],deck[i]];
  }
  if (previous.includes(deck[0])) {
    const i=deck.findIndex(a=>!previous.includes(a));
    [deck[0],deck[i]]=[deck[i],deck[0]];
  }
  return deck;
}

export function createIllustration(picker) {
  const scene=document.createElement('template');
  scene.innerHTML=forge;
  const illustration=scene.content.firstElementChild;
  const field=illustration.querySelector('.distant-stars');
  const painting=illustration.querySelector('.horizon');
  const moon=illustration.querySelector('.moon');
  const track=illustration.querySelector('.moon-track');
  const {nextSetting,visit}=animateShore(illustration);
  const map=illustration.querySelector('.star-map');
  const work=illustration.querySelector('.ink-work');
  const forms=[...work.querySelectorAll('.form')];
  let deck=[], recent=[], animal, form, place, flight, star, ink=false, beats=0;

  function layout() {
    if (ink) {
      if (form.dataset.spirit) course(work,form,flight);
    } else if (star) traceFigure(map,field,star,animal,place);
  }
  const resize=new ResizeObserver(entries=>{
    const art=painting.getBoundingClientRect(), light=moon.getBoundingClientRect();
    if (art.width) {
      const x=(light.left+light.width/2-art.left)*2172/art.width;
      track.setAttribute('transform',`translate(${x} ${x>1880?22:0})`);
    }
    if (entries.some(e=>e.target===field || e.target===painting)) {
      clipSky(field,painting);
      star=scatter(field);
    }
    layout();
  });
  [map,field,work,painting,moon].forEach(node=>resize.observe(node));

  function show(manual) {
    // A manual selection starts partway in so it reads even while paused.
    const wave=ink && beats===3;
    illustration.style.setProperty('--seek',manual ? (ink?'-1.95s':'-5s') : '0s');
    work.style.setProperty('--pass',wave ? '6.3s' : `${flight.duration.toFixed(2)}s`);
    work.classList.toggle('sounding',wave);
    if (form) form.classList.remove('chosen');
    map.replaceChildren();
    if (ink) {
      form=wave ? forms.at(-1) : forms[animals.indexOf(animal)];
      form.classList.add('chosen');
      // Restart the wake with the body, including consecutive manual jumps.
      work.insertBefore(work.querySelector('.wake'),form);
      work.insertBefore(work.querySelector('.cinders'),form);
    } else {
      map.innerHTML=`<g class="constellation" data-spirit="${animal.name}">
        <path stroke="#b6d6d9" stroke-opacity=".44" stroke-width=".8"/>
        <path class="thread" pathLength="100" stroke="#ffda8b" stroke-opacity=".68"/>
        <path opacity=".8" marker-start="url(#beacon)" marker-mid="url(#beacon)" marker-end="url(#beacon)"/>
      </g>`;
    }
    layout();
    if (manual) {
      // Flush a re-selection of the same pose without advancing the listener's clock.
      for (const animation of (ink?work:map).getAnimations({subtree:true})) {
        if (animation.animationName) animation.currentTime=0;
      }
    }
  }

  function choose(selected) {
    if (selected) {
      animal=selected;
      deck=deck.filter(a=>a!==animal);
    } else {
      if (!deck.length) deck=shuffle(recent);
      animal=deck.shift();
    }
    recent=[animal,...recent.slice(0,2)];
    const x=place ? (place.x+between(.27,.73))%1 : Math.random();
    place={x,y:Math.random(),size:between(.80,.98)};
    flight=journey(animal.motion);
  }

  function nextShape(manual=true) {
    beats=ink ? (beats+1)%4 : 0;
    if (beats!==3) choose();
    show(manual);
  }
  // Only the visible figure owns a clock. CSS pauses it when hidden or offstage.
  illustration.addEventListener('animationend',event=>{
    if (ink ? event.target!==form || event.animationName!=='passage' : event.animationName!=='outline') return;
    if (event.target.getAnimations().some(a=>a.playState==='finished')) nextShape(false);
  });
  function showInk(active) {
    if (ink===active) return;
    ink=active;
    beats=0;
    illustration.classList.toggle('ink',ink);
    show(true);
  }

  for (const mote of work.querySelectorAll('.cinders i')) {
    mote.style.setProperty('--stop',`${between(23,92)}%`);
    mote.style.setProperty('--phase',`${-Math.random()*5}s`);
    mote.style.setProperty('--lift',`${between(-21,21)}px`);
  }
  for (const part of illustration.querySelectorAll('[data-turn]')) part.style.setProperty('--turn',part.dataset.turn);
  const figures=document.createElement('optgroup'), details=document.createElement('optgroup');
  figures.label='Spirits';
  details.label='Around the lake';
  for (const {name} of animals) figures.append(new Option(name,name));
  for (const [key,label] of Object.entries({bat:'Woodland bat',owl:'Hunting owl',fish:'Jumping fish',
    keeper:'Lantern keeper',fireflies:'Fireflies',meteor:'Shooting star',serpent:'Lake serpent'})) details.append(new Option(label,key));
  picker.append(figures,details);
  const reduced=matchMedia('(prefers-reduced-motion: reduce)');
  const syncDetails=()=>{details.hidden=details.disabled=reduced.matches;};
  reduced.addEventListener('change',syncDetails);
  syncDetails();
  picker.onchange=()=>{
    const selected=picker.selectedOptions[0];
    picker.selectedIndex=0;
    if (selected.parentNode===details) return visit(selected.value);
    choose(animals.find(a=>a.name===selected.value));
    beats=0;
    show(true);
  };
  choose();
  show(true);
  return {illustration,nextShape,nextSetting,showInk};
}
