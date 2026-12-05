import {
  el, getSchedule, getNextDeparture, getRoute, requireLogin, showNotice, hideNotice,
  redirectToLogin, AuthError,
} from './api.js';
import { setupAccount } from './ui.js';

const $ = (id) => document.getElementById(id);
const notice = $('notice');
let departures = [];
let selectedId = null;

function routeText(d) {
  return `${d.origin_name} → ${d.destination_name}`;
}

function renderNext(next) {
  const card = $('next-card');
  const d = next && next.next_departure && departures.find((x) => x.id === next.next_departure.id);
  if (!d) {
    card.hidden = true;
    return;
  }
  card.replaceChildren(
    el('span', { className: 'kicker', text: next.next_day ? 'NEXT DEPARTURE (TOMORROW)' : 'NEXT DEPARTURE' }),
    el('h2', { className: 'bus-title', text: d.departure_time }),
    el('p', { className: 'route-line', text: routeText(d) }));
  if (d.route_note) card.append(el('p', { className: 'route-line', text: d.route_note }));
  card.hidden = false;
}

function renderDepartures(nextId) {
  const box = $('departures');
  box.replaceChildren();
  $('dep-count').textContent = `${departures.length} departures`;
  if (!departures.length) {
    box.append(el('p', { className: 'empty-state', text: 'No departures available.' }));
    return;
  }
  for (const d of departures) {
    const btn = el('button', {
      className: `dep${d.id === nextId ? ' dep-next' : ''}`,
      attrs: { type: 'button', 'aria-pressed': String(d.id === selectedId) },
    }, el('span', { className: 'dep-time', text: d.departure_time }), el('span', { text: routeText(d) }));
    if (d.route_note) btn.append(el('small', { text: d.route_note }));
    btn.addEventListener('click', () => showRoute(d.id));
    box.append(btn);
  }
}

async function showRoute(id) {
  selectedId = id;
  document.querySelectorAll('.dep').forEach((b, i) =>
    b.setAttribute('aria-pressed', String(departures[i] && departures[i].id === id)));
  const card = $('route-card');
  try {
    const route = await getRoute(id);
    const list = el('ol', { className: 'route-stops' });
    for (const s of route.stops) {
      const item = el('li', { text: s.stop_name });
      if (s.address) item.append(el('small', { text: s.address }));
      list.append(item);
    }
    card.replaceChildren(
      el('span', { className: 'kicker', text: 'ROUTE' }),
      el('h2', { className: 'bus-title', text: `Departure ${route.departure_time}` }),
      el('p', { className: 'route-line', text: `${route.total_stops} stops` }),
      list);
    if (route.route_note) card.append(el('p', { className: 'info-note', text: route.route_note }));
    card.append(el('a', {
      className: 'btn btn-primary link-btn', text: 'Show on map',
      attrs: { href: `map.html?departure=${encodeURIComponent(route.departure_id)}` },
    }));
    card.hidden = false;
  } catch (err) {
    if (err instanceof AuthError) return redirectToLogin();
    showNotice(notice, 'Could not load this route. Try again.');
  }
}

async function load() {
  try {
    departures = await getSchedule();
    const next = await getNextDeparture();
    renderNext(next);
    renderDepartures(next && next.next_departure ? next.next_departure.id : null);
    hideNotice(notice);
  } catch (err) {
    if (err instanceof AuthError) return redirectToLogin();
    showNotice(notice, 'Cannot reach the server. Try again in a moment.');
  }
}

requireLogin().then((user) => {
  if (!user) return;
  setupAccount(user);
  if (user.role === 'driver') {
    $('home-tab').href = 'driver.html';
    $('home-tab').textContent = 'Dashboard';
  }
  load();
});
