// Small pieces both screens share: wheelchair icon, "What the labels mean", account dialog, clocks.
import { el, logout, goToLogin, timeAgo } from './api.js';

const SVG = 'http://www.w3.org/2000/svg';

export function wheelchairIcon() {
  const svg = document.createElementNS(SVG, 'svg');
  svg.setAttribute('viewBox', '0 0 24 24');
  svg.setAttribute('class', 'icon');
  svg.setAttribute('aria-hidden', 'true');
  svg.setAttribute('fill', 'none');
  svg.setAttribute('stroke', 'currentColor');
  svg.setAttribute('stroke-width', '2');
  svg.setAttribute('stroke-linecap', 'round');
  svg.setAttribute('stroke-linejoin', 'round');
  const circle = document.createElementNS(SVG, 'circle');
  circle.setAttribute('cx', '11'); circle.setAttribute('cy', '4'); circle.setAttribute('r', '1.6');
  svg.append(circle);
  for (const d of ['M11 7.5v6.5h5l2.5 5', 'M11 11h5', 'M8 12.5a5 5 0 1 0 6.5 6.5']) {
    const path = document.createElementNS(SVG, 'path');
    path.setAttribute('d', d);
    svg.append(path);
  }
  return svg;
}

export const DESCRIPTION = {
  quiet: 'Plenty of seats',
  busy: 'Few seats left',
  full: 'No seats left',
  unknown: 'No data',
};

export function wheelchairState(bus) {
  if (bus.wheelchair_free === true) return { cls: 'wc-ok', text: 'Available' };
  if (bus.wheelchair_free === false) return { cls: 'wc-no', text: 'Occupied' };
  return { cls: 'wc-unknown', text: 'Not reported' };
}

export function progressBar(o) {
  const fill = el('div', { className: 'bar-fill' });
  fill.style.width = `${o.pct}%`;
  return el('div', { className: 'bar', attrs: { role: 'img', 'aria-label': `${o.pctRound}% full` } }, fill);
}

export function legend() {
  const tile = (cls, name, line1, line2) => {
    const box = el('div', { className: cls }, el('strong', { text: name }));
    if (line1) box.append(el('span', { text: line1 }), el('br'));
    box.append(el('span', { text: line2 }));
    return box;
  };
  return el('div', { className: 'legend' },
    tile('st-quiet', 'Quiet', 'Plenty of seats', '0–49% full'),
    tile('st-busy', 'Busy', 'Few seats left', '50–99% full'),
    tile('st-full', 'Full', 'No seats', '100% full'));
}

export function greeting(date = new Date()) {
  const h = date.getHours();
  return h < 12 ? 'Good morning' : h < 18 ? 'Good afternoon' : 'Good evening';
}

// "Updates automatically . 5 seconds ago"
export function keepUpdatedLabel(node, getLastOk) {
  const paint = () => {
    const t = getLastOk();
    node.textContent = t ? timeAgo(Date.now() - t) : 'loading';
  };
  paint();
  setInterval(paint, 1000);
  return paint;
}

// Account tab: shows who is signed in and a Sign out button.
export function setupAccount(user) {
  const dialog = document.getElementById('account-dialog');
  const guest = user.role === 'guest';
  document.getElementById('account-name').textContent = guest ? 'Not signed in' : user.username;
  document.getElementById('account-role').textContent = guest ? 'Guest view' : `Signed in as ${user.role}`;
  const out = document.getElementById('signout-btn');
  out.hidden = guest;
  out.addEventListener('click', async () => {
    try { await logout(); } catch { /* leave anyway */ }
    goToLogin();
  });
  document.getElementById('account-btn').addEventListener('click', () => dialog.showModal());
  document.getElementById('account-close').addEventListener('click', () => dialog.close());
}
