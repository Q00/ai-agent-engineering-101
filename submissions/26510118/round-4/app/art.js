// art.js: hand-drawn line pictures of what the shop sells (drawn by hand for this app, 12/14; no web photos).
// Thick uneven ink lines in a 64x64 box, a little sky fill here and there. Static strings only: the page puts them in
// with innerHTML, and nothing from data ever goes into them.
'use strict';
(function () {
  const SKY = '#e2f1fc';
  const ART = {
    fridge: `<path fill="${SKY}" stroke="none" d="M22 23.4 L42.6 22.9 L43.2 55 L22.4 55.6Z"/>
      <path d="M21 7.6 Q20.3 6.7 21.6 6.5 L42.4 6.1 Q44 6.3 43.9 8.1 L44.4 55.4 Q44.3 57.5 42.3 57.6 L21.8 57.9 Q19.9 57.7 19.9 55.7 L20.6 9"/>
      <path d="M20.4 21.9 Q31 21.1 44 22.5"/><path d="M24.6 11.4 L24.3 17.3"/><path d="M24.8 26.6 L24.9 35.2"/>
      <path d="M23.2 58.2 L22.7 60.6"/><path d="M41.2 58 L41.7 60.3"/><circle cx="37.6" cy="29.8" r="1.3" fill="#1d2b38" stroke="none"/>`,
    mattress: `<path fill="${SKY}" stroke="none" d="M13 21.6 Q13.6 17.4 18.6 17.6 L27.6 17.4 Q31.4 17.8 31 21.4Z"/>
      <path d="M12.4 21.8 Q13 16.6 18.6 16.7 L27.8 16.5 Q32.2 16.9 31.8 21.6"/>
      <path d="M8 26.4 Q8 22.1 12.2 22 L52 21.6 Q56 21.8 56 25.8 L56.3 38.6 Q56.1 42.2 52.2 42.2 L12 42.5 Q8.2 42.3 8.3 38.6Z"/>
      <path d="M8.3 27.6 Q32 26.6 55.9 27.1"/><path d="M8.4 37.2 Q32 36.2 56.2 36.8"/>
      <path d="M15.6 31.6 l1.6 1.4 M17.2 31.6 l-1.6 1.4"/><path d="M25.6 31.5 l1.6 1.4 M27.2 31.5 l-1.6 1.4"/>
      <path d="M35.6 31.4 l1.6 1.4 M37.2 31.4 l-1.6 1.4"/><path d="M45.6 31.3 l1.6 1.4 M47.2 31.3 l-1.6 1.4"/>`,
    bed: `<path fill="${SKY}" stroke="none" d="M15 33.6 Q30 32.2 51 33 L51.2 40.6 L14.6 41.2Z"/>
      <path d="M9.6 47.6 L9.4 22.6 Q9.6 18.8 13 18.6 Q16.4 18.8 16.3 22.4 L16.2 33.4"/>
      <path d="M9.7 41.2 Q31 40.4 55.4 40.9 L55.6 47.4"/><path d="M16.2 33.4 Q33 32.4 51.6 33.2 Q55.4 33.6 55.3 37.4 L55.4 41"/>
      <path d="M19.4 31.8 Q19 28.4 22.6 28.2 L28.8 28.4 Q31.6 28.8 31 31.8"/><path d="M9.5 47.8 L9.6 51.2"/><path d="M55.6 47.4 L55.4 50.8"/>`,
    vacuum: `<path fill="${SKY}" stroke="none" d="M11 45.6 Q10.4 38 17 36.4 Q24.6 35 27.6 40.4 Q29.4 45.2 26.8 48.4 Q20 50.6 13.2 49.4 Q11.2 48.4 11 45.6Z"/>
      <path d="M10.2 46 Q9.5 37.4 17 35.4 Q25.2 33.8 28.6 40 Q30.6 45.6 27.5 49.2 Q20 51.6 12.6 50.1 Q10.3 49 10.2 46Z"/>
      <circle cx="15.2" cy="50.6" r="3.1" fill="#fff"/><path d="M27.2 40.2 Q34.4 36.2 33.2 28.4 Q32.2 21.2 38.2 18.6"/>
      <path d="M38.2 18.6 L52.4 47.4"/><path d="M47.4 49.1 Q52.2 46.5 58 48.3 Q59.7 49.7 58 50.9 L47 51.5 Q45.5 50.3 47.4 49.1Z"/>
      <path d="M17.4 40.4 q2.4 -1.4 5 -.2"/>`,
    sofa: `<path fill="${SKY}" stroke="none" d="M16.6 38.6 L47.6 38.3 L47.7 46.8 L16.6 47Z"/>
      <path d="M14 29.8 Q13.5 21.3 18.6 20.6 L45.4 20.1 Q50.7 20.8 50.4 29.8"/>
      <path d="M9.1 35.2 Q8.4 29.5 14 29.8 Q16.7 30.2 16.5 34.2 L16.5 38.7 L47.7 38.3 L47.8 34.1 Q47.7 30 50.4 29.8 Q55.9 29.6 55.4 35.2 L55 45.6 Q55 47.5 53 47.5 L11.1 47.7 Q9.2 47.5 9.3 45.7Z"/>
      <path d="M32 21 L32.2 38.4"/><path d="M32.1 38.6 L32 47.5"/><path d="M13.2 47.8 L12.6 51.3"/><path d="M51 47.5 L51.6 51"/>`,
    chair: `<path fill="${SKY}" stroke="none" d="M19.6 35.6 L44.4 35.2 L44.6 39.6 L19.8 40Z"/>
      <path d="M22 35.4 L21.4 12.6 Q21.6 9.6 24.6 9.6 L40 9.4 Q43 9.6 42.8 12.6 L42.2 35.2"/>
      <path d="M18.6 35.8 Q31 34.8 45.6 35.2 Q46.6 37.6 45.4 39.8 Q31.6 40.6 19 40 Q17.6 37.8 18.6 35.8Z"/>
      <path d="M21 40.2 L19.4 56.2"/><path d="M43.4 39.8 L45.2 55.8"/><path d="M26.4 40.2 L27 52"/><path d="M38.2 40 L37.6 51.6"/><path d="M26 17 Q32 16 38.4 16.6"/>`,
    tv: `<path fill="${SKY}" stroke="none" d="M12.4 15.4 L52.2 14.9 L51.8 39.6 L12.7 40Z"/>
      <path d="M8.6 14 Q8.1 12.3 9.9 12.2 L54.3 11.6 Q56.2 11.8 56 13.7 L55.6 41.4 Q55.4 43.3 53.6 43.3 L10.4 43.6 Q8.6 43.4 8.7 41.6Z"/>
      <path d="M15 21.4 L20.4 17.8"/><path d="M15.2 27.2 L25.6 19.6"/><path d="M22.2 43.6 L18.2 51.6"/><path d="M42 43.4 L46 51.3"/>
      <path d="M15.4 51.7 L21.2 51.5"/><path d="M43.2 51.3 L49 51.5"/>`,
    monitor: `<path fill="${SKY}" stroke="none" d="M14.2 15 L50.2 14.6 L50 32.6 L14.4 32.9Z"/>
      <path d="M11.1 13.6 Q10.7 11.9 12.5 11.8 L51.6 11.4 Q53.4 11.6 53.2 13.5 L52.8 38 Q52.6 39.8 50.8 39.8 L12.8 40.2 Q11 40 11.2 38.2Z"/>
      <path d="M11.4 35.4 Q32 34.6 52.8 35"/><path d="M29.9 40.2 L29.4 49.4"/><path d="M34.4 40.1 L34.9 49.5"/>
      <path d="M21.8 51.6 Q32 48.4 42.6 51.3 Q32.4 53.6 21.8 51.6Z"/>`,
    microwave: `<path fill="${SKY}" stroke="none" d="M12.6 21.6 L41.4 21.1 L41.3 43.2 L12.8 43.5Z"/>
      <path d="M7.6 18.1 Q7.2 16 9.4 16 L54.6 15.6 Q56.8 15.8 56.6 18 L56.4 46.4 Q56.2 48.5 54.2 48.5 L9.8 48.8 Q7.8 48.6 7.8 46.6Z"/>
      <path d="M12.4 21.4 L41.6 21 L41.4 43.4 L12.6 43.6Z"/><path d="M45.6 16 L45.8 48.4"/>
      <circle cx="51" cy="23.8" r="2.4"/><circle cx="51.1" cy="32.4" r="2.4"/><path d="M48.6 41.2 L53.6 41"/>
      <path d="M16.6 26 L20.8 23.6"/><path d="M11.6 48.8 L11.4 51"/><path d="M52.4 48.6 L52.6 50.8"/>`,
    duvet: `<path fill="${SKY}" stroke="none" d="M11.4 30 Q11.4 25.8 16 25.6 L48.4 25 Q53 25.2 52.8 29.6 Q52.6 34 48.2 34 L16 34.4 Q11.4 34.2 11.4 30Z"/>
      <path d="M10 30 Q10 24.6 15.6 24.4 L48.6 23.8 Q54.4 24 54.2 29.6 Q54 35.2 48.4 35.2 L15.8 35.6 Q10 35.4 10 30Z"/>
      <path d="M10.6 35.4 Q8.4 40.8 13.4 43.6 Q15.8 44.7 19 44.6 L50.4 44.2 Q55.8 43.6 54.2 38 Q53.6 36.2 52.4 35"/>
      <path d="M16.4 29.6 h2.6"/><path d="M23.4 29.4 h2.6"/><path d="M30.4 29.3 h2.6"/><path d="M37.4 29.2 h2.6"/><path d="M44.4 29.1 h2.6"/>
      <path d="M16 40.2 q2 -1.4 4 0 q2 1.4 4 0 q2 -1.4 4 0"/>`,
    bedding: `<path fill="${SKY}" stroke="none" d="M19 21 Q24.6 18.6 33 19 Q41.4 18.6 45.4 20.8 Q47.4 23 45.4 25.2 Q38 26.8 32.6 26.4 Q24.4 26.8 19.2 25.4 Q17.2 23.2 19 21Z"/>
      <path d="M18.4 20.4 Q24.4 17.8 33 18.3 Q42 17.8 46 20.3 Q48.4 23.2 46 26 Q38 27.8 32.6 27.3 Q24 27.8 18.6 26.2 Q16 23.2 18.4 20.4Z"/>
      <path d="M10 34.6 Q10 29.4 15.6 29.2 L48.6 28.6 Q54.4 28.8 54.2 34.2 Q54 39.6 48.4 39.6 L15.8 40 Q10 39.8 10 34.6Z"/>
      <path d="M10.6 39.8 Q8.4 45 13.4 47.8 Q15.8 48.9 19 48.8 L50.4 48.4 Q55.8 47.8 54.2 42.4 Q53.6 40.6 52.4 39.4"/>
      <path d="M18 31 L15 37.8"/><path d="M26 30.8 L23 37.6"/><path d="M34 30.6 L31 37.6"/><path d="M42 30.4 L39 37.4"/><path d="M50 30.4 L47 37.4"/>`,
    desk: `<path fill="${SKY}" stroke="none" d="M14.2 22.4 L14.3 17.6 L19.4 17.4 L19.2 22.4Z"/>
      <path d="M6.5 24.7 Q6.4 22.9 8.4 22.7 L55.6 22 Q57.6 22.2 57.4 24.1 L57.4 26 Q57.2 27.5 55.6 27.5 L8.4 27.9 Q6.6 27.9 6.6 26.2Z"/>
      <path d="M15.9 27.9 L16.4 50.4"/><path d="M19.2 27.9 L19.4 50.4"/><path d="M45 27.5 L44.8 50.1"/><path d="M48.2 27.5 L48.1 50.1"/>
      <path d="M10.6 51 L24.8 50.6"/><path d="M39 50.4 L53.6 50.2"/><path d="M50.2 27.6 L50.2 30.2 L55 30 L55 27.6"/>
      <path d="M14 22.5 L14.2 17.4 L19.4 17.2 L19.2 22.4"/><path d="M19.5 18.5 q2.4 .2 2.2 2 q-.2 1.6 -2.2 1.4"/>`,
    washer: `<circle cx="32" cy="35.6" r="8.4" fill="${SKY}" stroke="none"/>
      <path d="M13 8.7 Q12.8 7 14.6 6.8 L49.4 6.4 Q51.2 6.6 51 8.5 L51.4 55 Q51.2 56.9 49.4 56.9 L15 57.2 Q13.2 57 13.2 55.2Z"/>
      <path d="M13.2 16.4 Q32 15.6 51 16"/><circle cx="32" cy="35.6" r="12.6"/><path d="M26.6 32.6 Q28.6 28.4 33.6 28.6"/>
      <circle cx="44.2" cy="11.4" r="2.1"/><path d="M18 11.4 L26.4 11.2"/>`,
    cabinet: `<path fill="${SKY}" stroke="none" d="M14.6 12.6 L49.2 12.2 L49.3 22.4 L14.8 22.8Z"/>
      <path d="M12.6 11.2 Q12.4 9.4 14.4 9.3 L49.8 8.8 Q51.6 9 51.5 10.9 L51.8 50.6 Q51.6 52.4 49.8 52.4 L14.2 52.8 Q12.6 52.6 12.7 50.8Z"/>
      <path d="M12.8 24.4 Q32 23.6 51.6 24"/><path d="M12.8 38.2 Q32 37.4 51.7 37.8"/>
      <path d="M28 16.6 Q32 17.6 36 16.4"/><path d="M28 30.6 Q32 31.6 36 30.4"/><path d="M28 44.6 Q32 45.6 36 44.4"/>
      <path d="M16 52.8 L15.4 56"/><path d="M48.6 52.4 L49.2 55.6"/>`,
    fan: `<path fill="${SKY}" stroke="none" d="M32 24 Q25 18.6 27.6 12.6 Q33.4 13.8 32 24Z M32 24 Q38.6 29.8 35.4 35.4 Q30 33 32 24Z M32 24 Q23.6 27.6 20 22.6 Q24 17.8 32 24Z"/>
      <circle cx="32" cy="24" r="14.2"/><path d="M32 24 Q25 18.6 27.6 12.6 Q33.4 13.8 32 24"/>
      <path d="M32 24 Q38.6 29.8 35.4 35.4 Q30 33 32 24"/><path d="M32 24 Q23.6 27.6 20 22.6 Q24 17.8 32 24"/>
      <path d="M32.2 38.2 L31.8 51.6"/><path d="M21.4 54.2 Q32 50 42.8 54 Q32.2 57.2 21.4 54.2Z"/>`,
    computer: `<path fill="${SKY}" stroke="none" d="M22.6 13 L41.2 12.7 L41.3 19 L22.8 19.3Z"/>
      <path d="M20 9.8 Q19.8 8 21.8 7.9 L42.4 7.6 Q44.2 7.8 44.1 9.6 L44.6 54.4 Q44.4 56.3 42.6 56.3 L22 56.6 Q20.2 56.4 20.3 54.6Z"/>
      <path d="M22.4 13 L41.4 12.6 L41.5 19.2 L22.6 19.5Z"/><circle cx="32.2" cy="28" r="2.6"/>
      <path d="M25 40 h14"/><path d="M25 43.6 h14"/><path d="M25 47.2 h14"/><path d="M23.6 56.6 L23.2 59"/><path d="M40.8 56.4 L41.2 58.8"/>`,
    speaker: `<circle cx="32" cy="38.6" r="7.6" fill="${SKY}" stroke="none"/>
      <path d="M17 9.6 Q16.8 7.8 18.8 7.7 L45.4 7.4 Q47.2 7.6 47.1 9.4 L47.6 54.4 Q47.4 56.3 45.6 56.3 L19 56.6 Q17.2 56.4 17.3 54.6Z"/>
      <circle cx="32" cy="38.6" r="11"/><circle cx="32" cy="38.6" r="3"/><circle cx="32" cy="18.2" r="5"/><path d="M44 12 l.1 .1"/>`,
    camera: `<circle cx="32" cy="36" r="6.4" fill="${SKY}" stroke="none"/>
      <path d="M9.2 24.4 Q9 21.6 12 21.4 L21.6 21.2 L24.6 15.6 Q25.4 14.4 27 14.4 L37.4 14.3 Q38.8 14.4 39.6 15.6 L42.6 21 L52 20.8 Q55 21 54.9 24 L55.4 47.6 Q55.2 50.4 52.4 50.4 L12 50.8 Q9.4 50.6 9.5 47.8Z"/>
      <circle cx="32" cy="36" r="10.6"/><circle cx="32" cy="36" r="5.2"/><path d="M46.6 26.6 l3.6 -.1"/>`,
    box: `<path fill="${SKY}" stroke="none" d="M29.6 21.4 L34.6 21.2 L34.8 30 L29.8 30.2Z"/>
      <path d="M10.8 22 L32 13.2 L53.4 21.4 L53.2 46.2 L32.2 55.4 L10.6 46.6Z"/><path d="M10.8 22 L32.2 30.4 L53.4 21.4"/>
      <path d="M32.2 30.4 L32.2 55.2"/><path d="M21.4 17.6 L43 26"/>`,
  };
  const RULES = [
    ['fridge', /냉장|냉동|김치/], ['washer', /건조기|세탁기/], ['mattress', /매트리스/], ['bed', /침대|프레임/],
    ['vacuum', /청소기/], ['sofa', /소파/], ['chair', /의자|스툴|체어/], ['tv', /\bTV\b|tv|티비|텔레비전/],
    ['monitor', /모니터/], ['microwave', /레인지|오븐/], ['bedding', /차렵|세트|베개|침구/], ['duvet', /이불|담요|토퍼/],
    ['desk', /책상|데스크|테이블|식탁/], ['cabinet', /수납|서랍|옷장|장롱|선반|캐비닛|책장|협탁/],
    ['fan', /선풍기|에어컨|히터|난로|온풍|냉풍|서큘레이터|제습|가습|냉방|난방/], ['computer', /컴퓨터|PC|본체/],
    ['speaker', /스피커|사운드바|오디오|음향/], ['camera', /카메라|캠코더/],
  ];
  function key(name, category) {
    const s = String(name || '');
    for (const [k, re] of RULES) if (re.test(s)) return k;
    const c = String(category || '');
    for (const [k, re] of RULES) if (re.test(c)) return k;
    return 'box';
  }
  // A drawing as an element; size in px. aria-hidden: the name next to it says what it is.
  // a little wobble on every line, like a pen on paper (one shared filter)
  function rough() {
    if (document.getElementById('kiro-rough')) return;
    const box = document.createElementNS('http://www.w3.org/2000/svg', 'svg');
    box.setAttribute('width', '0'); box.setAttribute('height', '0'); box.setAttribute('aria-hidden', 'true');
    box.style.position = 'absolute';
    box.innerHTML = '<filter id="kiro-rough" x="-5%" y="-5%" width="110%" height="110%"><feTurbulence type="fractalNoise" baseFrequency="0.045" numOctaves="2" seed="7"/><feDisplacementMap in="SourceGraphic" scale="1.8"/></filter>';
    document.body.append(box);
  }
  function draw(name, category, size) {
    rough();
    const d = document.createElement('span');
    d.className = 'art';
    d.setAttribute('aria-hidden', 'true');
    if (size) d.style.setProperty('--art', size + 'px');
    d.innerHTML = `<svg viewBox="0 0 64 64" fill="none" stroke="#1d2b38" stroke-width="2.7" stroke-linecap="round" stroke-linejoin="round"><g filter="url(#kiro-rough)">${ART[key(name, category)]}</g></svg>`;
    return d;
  }
  window.ART = {draw, key, names: Object.keys(ART)};
})();
