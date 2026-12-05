import {
  el, getStops, getSchedule, getRoute, requireLogin, showNotice, hideNotice,
  redirectToLogin, AuthError,
} from './api.js';
import { setupAccount } from './ui.js';

// Map: OpenStreetMap tiles drawn with Leaflet (free, no key, no account).
// Leaflet is a local copy in js/vendor/leaflet.
const $ = (id) => document.getElementById(id);
const notice = $('notice');
const L = window.L;

// Approximate positions of the stops (latitude, longitude). If the database
// has real coordinates for a stop, those are used instead. To fix a spot:
// open openstreetmap.org, right-click the place, "Show address", copy the numbers.
const FALLBACK = {
  main_campus: [53.9849, -6.3940],
  main_reception: [53.9851, -6.3943],
  dkit_sport: [53.9867, -6.3905],
  hoeys_lane: [53.9873, -6.3965],
  train_station: [54.0015, -6.4128],
};
const DKIT = [53.9849, -6.3940];

let map = null;
let routeLine = null;
let stops = [];
const positions = new Map(); // stop_id -> [lat, lng]

function positionOf(stop) {
  if (Number.isFinite(stop.latitude) && Number.isFinite(stop.longitude)) {
    return [stop.latitude, stop.longitude];
  }
  return FALLBACK[stop.stop_id] || null;
}

function renderStopList() {
  const box = $('stops');
  box.replaceChildren();
  $('stop-count').textContent = `${stops.length} stops`;
  if (!stops.length) box.append(el('p', { className: 'muted', text: 'No stops found.' }));
  for (const s of stops) {
    const row = el('div', { className: 'stop', text: s.stop_name });
    if (s.address) row.append(el('small', { text: s.address }));
    box.append(row);
  }
}

function startMap() {
  if (!L) {
    showNotice(notice, 'The map library could not be loaded. The stops are listed below.');
    return;
  }
  map = L.map('map', { center: DKIT, zoom: 14 });
  L.tileLayer('https://tile.openstreetmap.org/{z}/{x}/{y}.png', {
    maxZoom: 19,
    // The site sends no referrer by default (security header). OpenStreetMap
    // needs to know which site asks for tiles, so tile requests send the origin only.
    referrerPolicy: 'origin',
    attribution: '&copy; <a href="https://www.openstreetmap.org/copyright">OpenStreetMap</a> contributors',
  }).addTo(map);

  const bounds = [];
  for (const s of stops) {
    const pos = positionOf(s);
    if (!pos) continue;
    positions.set(s.stop_id, pos);
    bounds.push(pos);
    const content = el('div', {}, el('strong', { text: s.stop_name }),
      el('p', { text: s.address || '' }));
    L.marker(pos, { title: s.stop_name }).addTo(map).bindPopup(content);
  }
  if (bounds.length > 1) map.fitBounds(bounds, { padding: [30, 30] });
}

async function showOnMap(departureId) {
  const info = $('route-info');
  if (!departureId) { info.textContent = 'Choose a departure first.'; return; }
  if (!map) { info.textContent = 'The map is not available.'; return; }
  info.textContent = 'Loading route...';
  try {
    const route = await getRoute(departureId);
    const points = route.stops.map((s) => positions.get(s.stop_id));
    if (points.length < 2 || points.some((p) => !p)) {
      info.textContent = 'This route has a stop that is not on the map.';
      return;
    }
    if (routeLine) routeLine.remove();
    routeLine = L.polyline(points, { color: '#13294b', weight: 5, opacity: 0.8 }).addTo(map);
    map.fitBounds(routeLine.getBounds(), { padding: [40, 40] });
    info.textContent = `${route.departure_time}: ${route.stops.map((s) => s.stop_name).join(' → ')}`;
  } catch (err) {
    if (err instanceof AuthError) return redirectToLogin();
    info.textContent = 'Could not load this route.';
  }
}

async function loadLists() {
  try {
    stops = await getStops();
    renderStopList();
    const departures = await getSchedule();
    const select = $('departure-select');
    select.replaceChildren(el('option', { text: 'Choose a departure', attrs: { value: '' } }));
    for (const d of departures) {
      select.append(el('option', {
        text: `${d.departure_time} - ${d.origin_name} to ${d.destination_name}`,
        attrs: { value: String(d.id) },
      }));
    }
  } catch (err) {
    if (err instanceof AuthError) return redirectToLogin();
    showNotice(notice, 'Cannot reach the server.');
    return false;
  }
  return true;
}

requireLogin().then(async (user) => {
  if (!user) return;
  setupAccount(user);
  if (user.role === 'driver') {
    $('home-tab').href = 'driver.html';
    $('home-tab').textContent = 'Dashboard';
  }
  $('route-btn').addEventListener('click', () => showOnMap($('departure-select').value));
  const ok = await loadLists();
  if (ok) hideNotice(notice);
  startMap();
  const wanted = new URLSearchParams(location.search).get('departure');
  if (map && wanted && /^\d+$/.test(wanted)) {
    $('departure-select').value = wanted;
    showOnMap(wanted);
  }
});
