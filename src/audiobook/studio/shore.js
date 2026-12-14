// Coordinates in the 2172 × 724 painting. A change of setting affects just
// the mooring, the waterfront and the light each casts onto the same lake.
const settings=[
  {name:'village', boat:[794,405], stacks:[[1707,272],[1582,301,.39],[1937,273,.34]],
    windows:[[1564,356],[1599,359],[1682,361],[1745,363],
    [1806,360],[1829,359],[1899,321],[1909,361]], pools:[794,1568,1683,1816,1908]},
  {name:'fantasy', boat:[770,378], stacks:[[1707,272]],
    windows:[[1478,375],[1524,383],[1575,369],[1622,266],
    [1622,304],[1685,373],[1683,329],[1746,367],[1808,379],[1829,305],[1894,357]],
    pools:[771,799,1478,1574,1685,1808,1894]},
  {name:'mystery', boat:[758,410], stacks:[[1720,262],[814,380,.8],[1493,289,.38],[1850,261,.45]],
    windows:[[805,417],[841,417],[1492,359],[1538,383],
    [1582,382],[1618,279],[1620,327],[1687,382],[1746,353],[1816,364],[1861,352],
    [1917,380],[1946,355]], pools:[798,836,1492,1570,1620,1685,1746,1811,1861,1917]},
  {name:'observatory', boat:[770,406], stacks:[[1738,284]],
    windows:[[837,418],[1473,377],[1546,378],
    [1601,330],[1626,328],[1651,328],[1697,355],[1730,355],[1855,368],[1903,333],
    [1934,333],[1965,333]], pools:[770,835,1473,1546,1626,1704,1855,1929]}
];

const spots=(points,w,h)=>points.map(([x,y])=>
  `<ellipse cx="${x}" cy="${y}" rx="${w}" ry="${h}"/>`).join('');

// Short tapered strokes catch the light at different phases of the swell.
// The trail spreads and the ripples lengthen towards the viewer.
function glints(sources,colour,spread=1,openWater=false) {
  let seed=47;
  const noise=()=>((seed=Math.imul(seed,1664525)+1013904223>>>0)/4294967296);
  const paths=['','','',''];
  for (const [x,y] of sources) {
    const count=openWater ? 8 : 25;
    for (let i=0;i<count;i++) {
      const depth=(i+noise())/count;
      const length=(2+noise()*10)*(1+depth)*spread;
      const left=x+(noise()-noise())*(openWater?65:9+24*depth)*spread-length/2;
      const top=y+depth*(503-y);
      const h=spread>1.9?3.4:2;
      paths[i%4]+=`M${left.toFixed(1)} ${top.toFixed(1)}q${(length*.44).toFixed(1)} -${h} ${length.toFixed(1)} 0q-${(length*.6).toFixed(1)} ${h} -${length.toFixed(1)} 0`;
    }
  }
  return `<g class="glints" fill="${colour}">${paths.map(d=>`<path d="${d}"/>`).join('')}</g>`;
}

// Dim the fixed brushstrokes just above each flue before adding moving
// strands. The ferry leaves a shorter, flatter wake than the chimneys.
function smokeMask(name) {
  const line=name==='observatory' ? 'M1738 283C1736 251 1786 252 1768 220S1797 191 1814 159'
    : name==='mystery' ? 'M1720 262C1716 229 1756 239 1735 211S1760 192 1751 167'
    : 'M1707 272C1704 230 1747 244 1718 211S1754 192 1738 156';
  return `<g fill="none" stroke="#232323">
    <path d="${line}" stroke-width="22" filter="url(#diffuse)"/>
    ${name==='mystery'?'<path d="M814 380Q826 366 870 355" stroke-width="14" filter="url(#diffuse)"/>':''}
  </g>`;
}

function chimney([x,y,size=1]) {
  const ferry=x<1000;
  const plume='M0 0C0 -25 25 -22 14 -45S32 -76 38 -89S48 -110 67 -128';
  return `<g class="chimney" transform="translate(${x} ${y}) scale(${size} ${ferry ? .46 : size}) skewX(${ferry?-23:0})"
      opacity="${ferry ? 1 : size<.5 ? .38 : .76}">
    <g class="breeze" stroke="url(#vapour)" fill="none" stroke-linecap="round">
      <path d="M-2 0Q-3 -12 8 -23T8 -49Q6 -67 28 -84L61 -120Q57 -96 39 -77T22 -46Q28 -32 14 -20T2 0Z"
        fill="url(#vapour)" stroke="none" opacity=".47"/>
      <path class="wisp" d="${plume}" stroke-width="3.2" opacity=".74" pathLength="100"/>
      <path class="wisp fine" d="M0 0C-3 -19 23 -32 11 -41S12 -63 32 -80S36 -101 60 -126"
        stroke-width="2.5" pathLength="100"/>
      ${'<ellipse class="eddy" fill="url(#haze)" stroke="none" rx="14" ry="17"/>'.repeat(4)}
    </g>
  </g>`;
}

function waterfront({name,boat,windows,pools,stacks}) {
  const lamps=[boat,[1358,374],[1419,364]];
  const water=[...pools,1358,1421].map(x=>[x,x<910?446:x>1880?460:440]);
  return `<g class="shore" data-setting="${name}">
    <defs>
      <mask id="dusk-${name}">
        <rect width="2172" height="724" fill="url(#nightfall)"/>
        ${smokeMask(name)}
      </mask>
      <mask id="lit-${name}" fill="url(#pane)">
        ${spots(lamps,12,18)}
        <g opacity=".76">${spots(windows,20,26)}</g>
        <g opacity=".38">${spots(water.map(([x,y])=>[x,y+30]),27,51)}</g>
      </mask>
      <image id="art-${name}" href="starlit-${name}.png" width="2172" height="724"/>
    </defs>
    <rect width="2172" height="724" fill="#06182d"/>
    <use class="paint" href="#art-${name}" mask="url(#dusk-${name})"/>
    <use href="#art-${name}" mask="url(#lit-${name})" class="warmth"/>
    <g fill="url(#amber)">${spots(lamps,27,47)}${spots(windows,32,57)}</g>
    <g fill="#fff2b7">${spots(lamps,2.3,4.5)}</g>
    ${stacks.map(chimney).join('')}
    ${glints(water,'#ffd589')}
  </g>`;
}

// A few independent boughs meet the painted trunks. Needles turn with
// their own twig while the whole branch bends gently at its base.
function bough(x,y,scale) {
  const sprays=Array.from({length:7},(_,i)=>{
    const needles=Array.from({length:13},(_,j)=>{
      const t=j*3;
      const rise=6+Math.sin(j*2+i)*3;
      return `M${t} 0l-5 -${rise.toFixed(1)} 8 7 -4 6Z`;
    }).join('');
    return `<g transform="translate(${i*24} ${Math.round(30*Math.sin(i*.42))}) rotate(${(i%2?27:-18)-i*3})">
      <path class="needles" fill="#123547" stroke="#537583" stroke-width=".65" d="M0 0H40${needles}"/>
    </g>`;
  }).join('');
  return `<g transform="translate(${x} ${y}) scale(${scale} ${Math.abs(scale)})">
    <g class="bough">
      <path fill="#071626" stroke="#354957" stroke-width="1.2" d="M0 -6Q80 42 168 8Q90 52 0 6Z"/>
      ${sprays}
    </g>
  </g>`;
}

// Wildlife is drawn at lake scale, independently of the gold figures.
function flight(kind) {
  if (kind==='owl') return `<svg class="flyby owl" viewBox="0 0 38 29">
    <linearGradient id="owl-dusk" x2="0" y2="1">
      <stop stop-color="#64839a"/><stop offset=".32" stop-color="#213d58"/>
      <stop offset=".7" stop-color="#050e1b"/><stop offset="1" stop-color="#020814"/>
    </linearGradient>
    <path class="far-pinions" fill="url(#owl-dusk)"
      d="M17 15C21 9 22 1 34 1L32 3 37 2 33 5 36 4Q35 6 31 7L33 7Q27 9 25 16Z"/>
    <path fill="url(#owl-dusk)"
      d="M5 17L14 15Q21 12 26 12C31 9 35 11 35 15L36 17 34 16Q33 20 25 20L13 18 6 21 7 20 4 20Z"/>
    <path fill="#34485a" d="M34 14Q32 11 29 13L31 13Q29 15 31 18L32 14Z M6 18L18 15 11 16Z"/>
    <g class="near-pinions">
      <path fill="url(#owl-dusk)"
        d="M25 16C18 3 12 2 1 2L5 4 0 3Q1 5 6 6L1 6Q3 8 7 9L3 9 9 12 7 12Q13 17 21 18Z"/>
      <path fill="#4c697d" d="M23 14L15 6 7 4 15 5Z M15 9L4 6 11 7Z M17 13L9 10 14 11Z"/>
    </g>
  </svg>`;
  return `<svg class="flyby bat" viewBox="0 0 36 26">
    <linearGradient id="bat-dusk" x2="0" y2="1">
      <stop stop-color="#597489"/><stop offset=".34" stop-color="#1f394e"/>
      <stop offset=".82" stop-color="#040e1c"/>
    </linearGradient>
    <path class="far-pinions" fill="url(#bat-dusk)" d="M17 15Q24 0 35 5Q30 6 31 10Q26 8 24 15Z"/>
    <path fill="url(#bat-dusk)" d="M6 17L17 13Q19 11 23 12L23 8 26 12 29 10 28 14 32 16Q26 19 17 17Z"/>
    <path class="near-pinions" fill="url(#bat-dusk)"
      d="M23 15C19 9 17 5 13 4Q9 3 0 7Q7 6 8 11Q14 9 14 14Q18 12 20 16Z"/>
  </svg>`;
}

function splash(x,landing) {
  return `<g transform="translate(${x} 46)" class="${landing?'landing':'takeoff'}">
    <ellipse class="ring" rx="16" ry="1.9" stroke="#829fab" fill="none" stroke-dasharray="14 4 7 3"/>
    <ellipse class="ring echo" rx="10" ry="1.2" stroke="#557a93" fill="none" stroke-dasharray="9 2 5 2"/>
    <path class="spray" fill="#99b4be" d="M-6 2l1 3 -2 -2Z M1 -2l-1 4 -1 -2Z M4 4l3 -1 -2 2Z"/>
  </g>`;
}

const fish=`<svg class="breach" viewBox="0 0 100 60">
  <clipPath id="surface"><rect width="100" height="46"/></clipPath>
  <linearGradient id="trout-dusk" x2="0" y2="1">
    <stop offset=".26" stop-color="#020c19"/><stop offset=".59" stop-color="#486578"/>
    <stop offset=".85" stop-color="#09192a"/>
  </linearGradient>
  <g clip-path="url(#surface)">
    <g class="swim"><g class="leap"><g class="turning-fish">
      <path class="flick-tail" fill="url(#trout-dusk)" d="M-5 .1Q-10 .8 -13 -1Q-11 2 -13 5Q-10 2 -5 2Z"/>
      <path fill="url(#trout-dusk)"
        d="M-8 .8L-4 -.7 -5 -2.5Q-3 -2.8 -1 -1.9Q5 -3 10 .6Q8 2 3 2.5L1 3.7 1 2.5Q-4 1.5 -8 2Z"/>
      <path class="flank" fill="#839ead" d="M-6 1Q1 -1 7 .6L4 .5 5 1Q2 .3 -6 1Z"/>
    </g></g></g>
  </g>
  ${splash(19,false)}${splash(81,true)}
</svg>`;

// A long neck breaks the surface first. The back rolls up as it slips
// under, and the wake outlasts both. All three travel at the same speed.
const serpent=`<svg class="lake-serpent" viewBox="0 0 100 40">
  <clipPath id="waterline"><rect width="100" height="32"/></clipPath>
  <linearGradient id="wet-scales" x2="0" y2="1">
    <stop stop-color="#668091"/><stop offset=".18" stop-color="#233d4f"/><stop offset=".56" stop-color="#040e1c"/>
  </linearGradient>
  <g clip-path="url(#waterline)" fill="url(#wet-scales)">
    <path class="neck" d="M51 37C82 27 55 21 73 10L70 6 78 8Q82 7 84 10L92 12 89 14 79 13C67 17 88 28 69 37Z"/>
    <path class="back" d="M6 36Q15 23 25 35Q39 12 59 36L54 39Q38 26 25 37Q17 30 6 36Z"/>
  </g>
  <path class="wash" fill="#698ca1" d="M1 33Q34 30 51 33H22ZM54 33Q75 31 95 33ZM22 36L62 35 45 37Z"/>
</svg>`;

// The four paintings share a pier. Keep the lantern and its reflection on
// the same track, with the feet on the planks at y=405.
const keeper=`<svg class="keeper" viewBox="-18 -32 36 32">
  <g fill="#08111e">
    <path class="boot" d="M-3 -12H0V0H-5L-3 -2Z"/>
    <path class="boot" d="M0 -12H3L4 0H0Z"/>
  </g>
  <g class="coat">
    <path fill="#111f2c" d="M-3 -23Q-7 -20 -5 -13L-7 -5Q0 -3 9 -6L5 -19Q4 -24 -3 -23"/>
    <path fill="#0a1723" stroke="#526071" stroke-width=".6" d="M-5 -21Q-6 -32 1 -30Q5 -29 5 -21Z"/>
    <path fill="#be8148" d="M-5 -23L-4 -28 -3 -24 0 -22Z M-5 -21L3 -20 -4 -19 -6 -7Z"/>
    <path d="M-2 -20L-6 -16 -10 -17" stroke="#4f4035" stroke-width="3" fill="none"/>
  </g>
  <g class="handheld">
    <g class="lamp">
      <circle cx="-10" cy="-12" r="17" fill="url(#amber)"/>
      <path fill="#e59a4b" d="M-13 -15L-10 -17 -7 -15 -8 -9H-12Z"/>
      <ellipse cx="-10" cy="-12" rx="1.6" ry="2.6" fill="#fff2bd"/>
    </g>
    <ellipse cx="-10" rx="13" ry="1.8" fill="url(#amber)"/>
    <g transform="translate(0 -405)" opacity=".74">${glints([[-10,444]],'#ffce85',.73)}</g>
  </g>
</svg>`;

// One CSS clock at a time, including the quiet interval. The same pause,
// visibility and reduced-motion rules as the rest of the banner apply.
function wildlife(scene) {
  const stage=scene.querySelector('.wildlife');
  const sky=scene.querySelector('.night-sky');
  const between=(a,b)=>a+(b-a)*Math.random();
  let last, untilWatch=0, untilStar=Math.floor(between(2,6)), untilSerpent=Math.floor(between(55,136));
  function rest() {
    const preview=['#system/sky','#system/preview'].includes(location.hash);
    const seconds=preview ? (last?between(14,24):between(5,9)) : (last?between(38,88):between(18,36));
    stage.classList.toggle('due',untilWatch===0);
    stage.style.setProperty('--rest',`${seconds}s`);
    stage.replaceChildren();
  }
  // Show a characteristic pose when stepping through the preview on pause.
  function pose(element,ms) {
    if (document.body.classList.contains('still')) {
      for (const a of element.getAnimations({subtree:true})) a.currentTime=ms;
    }
  }
  function shoot() {
    const star=document.createElement('i');
    star.className='meteor';
    star.style.left=`${between(34,71)}%`;
    star.style.top=`${between(5,17)}%`;
    star.style.transform=`scaleX(${Math.random()<.5?-1:1}) rotate(${between(13,29)}deg)`;
    star.append(document.createElement('i'));
    star.addEventListener('animationend',()=>star.remove(),{once:true});
    sky.querySelector('.meteor')?.remove();
    sky.append(star);
    pose(star,560);
  }
  function visit(kind) {
    const visitor=document.createElement('div');
    visitor.className='visitor '+({keeper:'pier',fish:'lake',serpent:'deep',owl:'inlet',bat:'wood'})[kind];
    if (kind!=='keeper' && Math.random()<.5) visitor.classList.add('returning');
    if (kind==='keeper') visitor.innerHTML=keeper;
    else if (kind==='serpent') {
      visitor.style.left=`${between(27.5,30.5)}%`;
      visitor.innerHTML=serpent;
    } else if (kind==='fish') {
      visitor.style.left=`${Math.random()<.5?between(25,31):between(57,59)}%`;
      visitor.innerHTML=fish;
    } else {
      if (kind==='owl') {
        visitor.style.left=`${between(39,44)}%`;
        visitor.style.right=`${between(37,39)}%`;
        visitor.style.setProperty('--crossing',`${between(6,8)}s`);
      } else {
        visitor.style.left=`${Math.random()<.5?between(19,24):between(41,46)}%`;
        visitor.style.width=`${between(12,16)}%`;
        visitor.style.setProperty('--crossing',`${between(5,6.5)}s`);
      }
      visitor.innerHTML=flight(kind);
    }
    stage.replaceChildren(visitor);
    pose(visitor,({keeper:10000,serpent:4400,fish:500,owl:2450,bat:2630})[kind]);
  }
  stage.addEventListener('animationend',event=>{
    if (event.animationName==='sighting') {
      rest();
      if (--untilStar===0) {
        shoot();
        untilStar=Math.floor(between(4,9));
      }
      return;
    }
    if (event.animationName!=='quiet' || stage.firstElementChild) return;
    // Count visible visits, so background tabs never accumulate events.
    if (!untilWatch && scene.classList.contains('ink')) {
      untilWatch=3+Math.floor(Math.random()*3);
      return visit('keeper');
    }
    if (untilWatch) untilWatch--;
    if (--untilSerpent===0) {
      untilSerpent=Math.floor(between(105,175));
      return visit('serpent');
    }
    const choices=['bat','owl','fish'].filter(kind=>kind!==last);
    last=choices[Math.floor(Math.random()*choices.length)];
    visit(last);
  });
  rest();
  return function preview(kind) {
    if (kind==='meteor') return shoot();
    if (kind==='fireflies') {
      // Bring the next two pulses forward without moving either insect.
      scene.querySelectorAll('.firefly').forEach((fly,i)=>{
        const light=fly.getAnimations().find(a=>a.animationName==='signal');
        if (!light) return;
        const {delay,duration}=light.effect.getTiming();
        const lead=document.body.classList.contains('still')?0:750+i*1050;
        light.currentTime=duration*1.16+delay-lead;
      });
      return;
    }
    visit(kind);
  };
}

export const panorama=`<div class="panorama">
  <div class="valley">
    <i class="firefly"></i><i class="firefly"></i>
    <img class="horizon" src="starlit-village.png" alt="">
    <svg class="lamplight" viewBox="0 0 2172 724" preserveAspectRatio="none">
      <defs>
        <radialGradient id="pane">
          <stop offset=".38" stop-color="white"/><stop offset="1" stop-color="white" stop-opacity="0"/>
        </radialGradient>
        <radialGradient id="amber">
          <stop stop-color="#ffb347" stop-opacity=".35"/>
          <stop offset=".35" stop-color="#fa8028" stop-opacity=".16"/>
          <stop offset="1" stop-color="#f88b27" stop-opacity="0"/>
        </radialGradient>
        <linearGradient id="nightfall" x2="0" y2="1">
          <stop stop-color="#000"/><stop offset=".22" stop-color="#aaa"/>
          <stop offset=".42" stop-color="#aaa"/><stop offset=".54" stop-color="white"/>
          <stop offset=".68" stop-color="#bbb"/>
        </linearGradient>
        <filter id="diffuse" x="-60%" y="-60%" width="220%" height="220%">
          <feGaussianBlur stdDeviation="5.5"/>
        </filter>
        <linearGradient id="vapour" gradientUnits="userSpaceOnUse" x1="0" x2="0" y1="0" y2="-126">
          <stop stop-color="#f7efde" stop-opacity=".78"/>
          <stop offset=".32" stop-color="#bcd4e3" stop-opacity=".34"/>
          <stop offset="1" stop-color="#869eb9" stop-opacity="0"/>
        </linearGradient>
        <radialGradient id="haze">
          <stop stop-color="#bdd8ea" stop-opacity=".46"/>
          <stop offset="1" stop-color="#83a6bd" stop-opacity="0"/>
        </radialGradient>
      </defs>
      <g class="settings">${waterfront(settings[0])}</g>
      <g class="pines">
        ${bough(94,44,1)}${bough(156,96,1.08)}${bough(92,168,.94)}
        ${bough(2107,29,-1.06)}${bough(2104,98,-.72)}${bough(2134,161,-.88)}
      </g>
      <g class="falls" stroke="#c2e8f6" fill="none" stroke-linecap="round">
        <path pathLength="100" d="M420 301Q428 305 426 317M438 326C460 331 458 348 461 373"/>
        <path pathLength="100" d="M441 329C462 335 464 344 468 374Q486 377 484 388"/>
        <path pathLength="100" d="M442 331Q450 335 452 372M461 375Q473 376 474 387Q492 391 489 401"/>
        <path pathLength="100" d="M482 388Q499 387 498 401Q516 402 516 421M490 400Q501 401 502 422"/>
        <path class="foam" d="M481 425Q506 421 528 424M493 428H511"/>
      </g>
      <g class="ripples">
        ${glints(Array.from({length:26},(_,i)=>[280+i*64,i<3?470:438]),'#9dcce4',1.65,true)}
      </g>
      <g class="moon-track">
        <ellipse cy="477" rx="65" ry="46" fill="url(#pane)" opacity=".095"/>
        ${glints([[0,440]],'#fff1cb',2.35)}
      </g>
    </svg>
  </div>
</div>
<div class="foreground"><div class="wildlife"></div></div>`;

export function animateShore(scene) {
  const visit=wildlife(scene);
  const layers=scene.querySelector('.settings');
  let index=0;
  // Load only the next painting. Keep the last good one visible until
  // the new art is decoded, even when stepping quickly through the preview.
  async function nextSetting(manual=true) {
    layers.querySelector('.pending')?.remove();
    index=(index+1)%settings.length;
    const old=layers.lastElementChild;
    layers.insertAdjacentHTML('beforeend',waterfront(settings[index]));
    const incoming=layers.lastElementChild;
    incoming.classList.add('pending');
    try {
      await incoming.querySelector('image').decode();
    } catch {
      incoming.remove();
      return;
    }
    if (incoming!==layers.lastElementChild) return;
    old.previousElementSibling?.remove();
    old.classList.remove('visit','dissolve');
    incoming.classList.remove('pending');
    if (document.body.classList.contains('still')) old.remove();
    else incoming.classList.add(manual?'visit':'dissolve');
  }
  layers.addEventListener('animationend',event=>{
    if (event.target!==layers.lastElementChild) return;
    if (event.animationName==='settle') event.target.previousElementSibling?.remove();
    if (event.animationName==='chapter') nextSetting(false);
  });
  return {nextSetting,visit};
}
