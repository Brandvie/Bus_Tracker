import {
  getBuses, requireLogin, occupancy, STATUS_LABEL, el, showNotice, hideNotice,
  startPolling, redirectToLogin, AuthError,
} from './api.js';
import {
  wheelchairIcon, wheelchairState, progressBar, legend, greeting, keepUpdatedLabel,
  setupAccount, DESCRIPTION,
} from './ui.js';

const $ = (id) => document.getElementById(id);
let lastOk = null;

function pill(o) {
  return el('span', { className: 'pill', text: STATUS_LABEL[o.status] });
}

function nextBusCard(bus) {
  const o = occupancy(bus);
  const top = el('div', { className: 'card-top' }, el('span', { className: 'kicker', text: 'NEXT BUS TO CAMPUS' }));
  if (bus.eta_minutes != null) top.append(el('strong', { text: `Arrives in ${bus.eta_minutes} min` }));

  const wc = wheelchairState(bus);
  const card = el('article', { className: `card st-${o.status}` }, top,
    el('h2', { className: 'bus-title', text: bus.title }));
  if (bus.path) card.append(el('p', { className: 'route-line', text: bus.path }));
  card.append(
    el('div', { className: 'status-row' }, pill(o), el('span', { className: 'status-desc', text: DESCRIPTION[o.status] })),
    el('div', { className: 'count-row' },
      el('p', { className: 'count-line' }, el('strong', { text: `${o.count}/${o.capacity}` }), el('span', { className: 'muted', text: ' passengers' })),
      el('strong', { className: 'pct', text: `${o.pctRound}% full` })),
    progressBar(o),
    el('p', { className: 'seats', text: `${o.placesLeft} seats available` }),
    el('div', { className: `wc-box ${wc.cls}` }, wheelchairIcon(),
      el('div', {}, el('small', { text: 'Wheelchair space' }), el('strong', { text: wc.text }))));
  return card;
}

function laterBusCard(bus) {
  const o = occupancy(bus);
  const title = el('h3', { className: 'bus-title', text: bus.title });
  if (bus.eta_minutes != null) title.append(' ', el('small', { text: `in ${bus.eta_minutes} min` }));
  const wc = wheelchairState(bus);

  const card = el('article', { className: `card later-card st-${o.status}` },
    el('div', { className: 'card-top' }, title, pill(o)));
  if (bus.path) card.append(el('p', { className: 'route-line', text: bus.path }));
  card.append(
    el('div', { className: 'count-row' },
      el('p', { className: 'count-line' }, el('strong', { text: `${o.count}/${o.capacity}` }), el('span', { className: 'muted', text: ' passengers' })),
      el('strong', { className: 'pct', text: `${o.pctRound}% full` })),
    progressBar(o),
    el('div', { className: 'card-foot' },
      el('span', { className: `wc-line ${wc.cls}` }, wheelchairIcon(), el('span', { text: `Wheelchair space: ${wc.text}` })),
      el('span', { text: o.atCapacity ? 'No seats left' : o.status === 'busy' ? 'Few seats left' : `${o.placesLeft} seats left` })));
  return card;
}

function render(buses) {
  const box = $('buses');
  box.replaceChildren();
  $('later-list').replaceChildren();
  if (!buses.length) {
    box.append(el('p', { className: 'empty-state', text: 'No buses are reporting right now.' }));
    $('later').hidden = true;
    return;
  }
  const [first, ...rest] = buses;
  box.append(nextBusCard(first));
  rest.forEach((b) => $('later-list').append(laterBusCard(b)));
  $('later').hidden = rest.length === 0;
  $('later-count').textContent = `${rest.length} upcoming`;
}

async function refresh() {
  try {
    render(await getBuses());
    lastOk = Date.now();
    hideNotice($('notice'));
  } catch (err) {
    if (err instanceof AuthError) return redirectToLogin();
    showNotice($('notice'), 'Cannot reach the server. Showing the last known data.');
  }
}

$('greeting').textContent = greeting();
$('legend').replaceWith(legend());

requireLogin().then((user) => {
  if (!user) return;
  setupAccount(user);
  keepUpdatedLabel($('updated'), () => lastOk);
  startPolling(refresh);
});
