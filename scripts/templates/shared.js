// Shared by the seasonality chart and the dot strip.
const framed = (() => { try { return window.self !== window.top; } catch (e) { return true; } })();
if (framed) document.documentElement.classList.add('embed');
const $ = id => document.getElementById(id);
const NS = 'http://www.w3.org/2000/svg';
const el = (n, a, parent) => { const e = document.createElementNS(NS, n); for (const k in a) e.setAttribute(k, a[k]); if (parent) parent.appendChild(e); return e; };
const MON = ['Jan', 'Feb', 'Mar', 'Apr', 'May', 'Jun', 'Jul', 'Aug', 'Sep', 'Oct', 'Nov', 'Dec'];
const fmtDate = s => `${MON[+s.slice(5, 7) - 1]} ${+s.slice(8, 10)}, ${s.slice(0, 4)}`;
const comma = v => Math.round(v).toLocaleString('en-US');
const PLAY = 'M3 1.5v13l11-6.5z', PAUSE = 'M3 1.5h4v13H3zM9 1.5h4v13H9z';
const query = new URLSearchParams(location.search);
const wrap = $('wrap'), box = $('chartbox'), svg = $('chart'), tip = $('tip');
const PRODUCTS = Object.keys(DATA.products);

// Linear interpolation on sorted values
function quantile(sorted, p) {
  const pos = (sorted.length - 1) * p, lo = Math.floor(pos), frac = pos - lo;
  return lo + 1 < sorted.length ? sorted[lo] + (sorted[lo + 1] - sorted[lo]) * frac : sorted[lo];
}
// A round step that gives about n ticks
function niceStep(span, n) {
  const raw = span / n, p = Math.pow(10, Math.floor(Math.log10(raw)));
  return [1, 2, 5, 10].map(k => k * p).find(s => s >= raw);
}
function radios(host, name, items, picked, onPick) {
  for (const [value, label] of items) {
    const l = document.createElement('label'), i = document.createElement('input');
    i.type = 'radio'; i.name = name; i.value = value; i.checked = value === picked;
    i.addEventListener('change', () => onPick(value));
    l.append(i, label); host.appendChild(l);
  }
}
function placeTip(px, py) {   // beside the point, always inside the chart box
  tip.classList.add('on');
  const W = box.clientWidth, H = box.clientHeight, w = tip.offsetWidth, h = tip.offsetHeight;
  let x = px + 16; if (x + w > W - 2) x = px - w - 16;
  let y = py + 16; if (y + h > H - 2) y = py - h - 16;
  tip.style.left = Math.max(2, Math.min(x, W - w - 2)) + 'px';
  tip.style.top = Math.max(2, Math.min(y, H - h - 2)) + 'px';
}
const tipRow = (value, who) => `<div class="row"><span class="val">${value}</span><span class="who">${who}</span></div>`;

// Notes and disclaimers: closed by default; in the frame they open over the chart
const notesBtn = $('notes-btn'), notes = $('notes');
function setNotes(open) {
  notesBtn.setAttribute('aria-expanded', String(open)); notes.hidden = !open;
  if (open && framed) {
    notes.style.setProperty('--d4-notes-bottom', Math.ceil(wrap.getBoundingClientRect().bottom - $('footer').getBoundingClientRect().top + 4) + 'px');
    notes.scrollTop = 0;
  }
}
notesBtn.addEventListener('click', () => setNotes(notes.hidden));
document.addEventListener('keydown', e => { if (e.key === 'Escape' && !notes.hidden) { setNotes(false); notesBtn.focus(); } });
$('through').textContent = `Data through ${fmtDate(DATA.through)}. Updated weekly.`;

function watchSize(draw) {
  let raf = 0;
  new ResizeObserver(() => { cancelAnimationFrame(raf); raf = requestAnimationFrame(draw); }).observe(framed ? box : wrap);
}
