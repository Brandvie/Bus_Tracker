// Shared helpers for every Bus Tracker page.
// The API contract this file relies on is in docs/frontend-api-contract.md.

export const POLL_MS = 5000; // how often the screens refresh themselves

// Crowd levels as a percentage of capacity (as in the prototype's "What the labels mean"):
//   0 - 49% full   -> Quiet
//   50 - 99% full  -> Busy
//   100% (no seats) -> Full
export const THRESHOLDS = { busy: 50 };

// Short names for the small badges ("Full", "Quiet"), as in the mockups.
export const STATUS_TITLE = { quiet: 'Quiet', busy: 'Busy', full: 'Full', unknown: 'No data' };

// Route text shown under each bus name (the back end only stores the bus id).
export const BUS_INFO = {
  DKIT_BUS_01: { path: 'Dundalk Bus Station \u2192 DkIT Campus' },
  DKIT_BUS_02: { path: 'Clarke Station \u2192 DkIT Campus' },
  DKIT_BUS_03: { path: 'Dundalk Town Centre \u2192 DkIT Campus' },
};

export const STATUS_LABEL = {
  quiet: 'QUIET',
  busy: 'BUSY',
  full: 'FULL',
  unknown: 'NO DATA',
};

const PAGES = ['index.html', 'driver.html', 'timetable.html', 'map.html'];

export class AuthError extends Error {
  constructor(message = 'Not logged in') {
    super(message);
    this.name = 'AuthError';
  }
}

// Logged in, but not allowed to do this (for example a passenger pressing "Reset count").
export class ForbiddenError extends Error {
  constructor(message = 'Not allowed') {
    super(message);
    this.name = 'ForbiddenError';
  }
}

// ---------------------------------------------------------------- API calls
// Talks to the FastAPI back end in ../backend (same server, so no CORS needed).

// The driver page shows a "Set capacity" button, as in the mockup. The back end has no route
// for it yet (capacity is fixed in database.py), so the page then says it is not available.
// Set to false to hide the button.
export const CAPACITY_EDITABLE = true;

async function request(path, { method = 'GET', body } = {}) {
  const options = {
    method,
    credentials: 'same-origin', // session cookie (once the back end has login)
    headers: { Accept: 'application/json' },
  };
  if (body !== undefined) {
    options.headers['Content-Type'] = 'application/json';
    options.body = JSON.stringify(body);
  }
  const res = await fetch(path, options);
  if (res.status === 401) throw new AuthError();
  if (res.status === 403) throw new ForbiddenError();
  if (!res.ok) {
    const err = new Error(`Request failed (${res.status})`);
    err.status = res.status;
    throw err;
  }
  return res.status === 204 ? null : res.json();
}

// Back end field names -> the names the pages use.
function normaliseBus(b) {
  const info = BUS_INFO[b.bus_id] || {};
  const number = /(\d+)$/.exec(String(b.bus_id));
  return {
    id: b.bus_id,
    title: number ? `Bus ${number[1]}` : String(b.bus_id).replace(/_/g, ' '),
    path: b.path || info.path || '',
    capacity: b.capacity,
    count: b.current_passengers,
    wheelchair_free: b.wheelchair_free ?? null,
    eta_minutes: b.eta_minutes ?? null,
    motion: Boolean(b.motion_detected),
    lastCamera: b.camera_last_updated ?? null,
    active: b.active !== false,
  };
}

export const login = (username, password) =>
  request('/api/login', { method: 'POST', body: { username, password } });
export const logout = () => request('/api/logout', { method: 'POST' });

// While the back end has no login there is no /api/me (404). With ALLOW_GUEST on, everyone
// is then a "guest" and the pages open without signing in. Set ALLOW_GUEST to false for the
// deployed version, so every page always requires a login.
export const ALLOW_GUEST = true;

export async function getMe() {
  try {
    return await request('/api/me');
  } catch (err) {
    if (ALLOW_GUEST && err.status === 404) return { username: 'guest', role: 'guest' };
    if (err.status === 404) throw new AuthError();
    throw err;
  }
}

export const getBuses = async () => (await request('/api/buses/')).map(normaliseBus);
// Timetable, stops, camera events and the map key
export const getSchedule = async () => (await request('/api/schedule/')).departures;
export const getNextDeparture = () => request('/api/schedule/next');
export const getRoute = (id) => request(`/api/schedule/${encodeURIComponent(id)}/route`);
export const getStops = async () => (await request('/api/locations/stops')).stops;
export const getCameraEvents = async (busId, limit = 10) =>
  (await request(`/api/camera/events/${encodeURIComponent(busId)}?limit=${limit}`)).events;

export const resetCount = (id) =>
  request(`/api/occupancy/${encodeURIComponent(id)}/reset`, { method: 'POST' });
export const setCapacity = (id, capacity) =>
  request(`/api/buses/${encodeURIComponent(id)}/capacity`, { method: 'POST', body: { capacity } });

// ------------------------------------------------------------ login handling

export function redirectToLogin() {
  const page = location.pathname.split('/').pop();
  const next = PAGES.includes(page) ? `?next=${encodeURIComponent(page)}` : '';
  location.replace(`login.html${next}`);
}

// Only ever redirect to one of our own pages (stops "open redirect" tricks).
export function safeNext() {
  const next = new URLSearchParams(location.search).get('next');
  return PAGES.includes(next) ? next : null;
}

export function goToLogin() {
  location.replace('login.html');
}

export async function requireLogin() {
  try {
    return await getMe();
  } catch (err) {
    if (err instanceof AuthError) {
      redirectToLogin();
      return null;
    }
    throw err;
  }
}

// ------------------------------------------------------- occupancy / status

export function occupancy(bus) {
  const capacity = Number(bus.capacity) || 0;
  const count = Math.max(0, Math.round(Number(bus.count) || 0));
  const raw = capacity > 0 ? (count / capacity) * 100 : 0;
  const atCapacity = capacity > 0 && count >= capacity;

  let status = 'unknown';
  if (capacity > 0) status = atCapacity ? 'full' : raw >= THRESHOLDS.busy ? 'busy' : 'quiet';

  return {
    count,
    capacity,
    pct: Math.min(raw, 100),
    pctRound: atCapacity ? 100 : Math.min(Math.floor(raw), 99), // only "100% full" when no seat is left
    placesLeft: Math.max(capacity - count, 0),
    over: Math.max(count - capacity, 0),
    atCapacity,
    status,
  };
}

// ---------------------------------------------------------------- formatting

export function formatTime(iso) {
  const d = new Date(iso);
  if (Number.isNaN(d.getTime())) return '--:--:--';
  return d.toLocaleTimeString('en-IE', { hour12: false });
}

export function timeAgo(ms) {
  const s = Math.max(0, Math.floor(ms / 1000));
  if (s < 5) return 'just now';
  if (s < 60) return `${s} seconds ago`;
  const m = Math.floor(s / 60);
  return m === 1 ? '1 minute ago' : `${m} minutes ago`;
}

// ------------------------------------------------------------------- DOM

// Builds elements with textContent only, so text from the server can never become HTML.
export function el(tag, { className, text, attrs } = {}, ...children) {
  const node = document.createElement(tag);
  if (className) node.className = className;
  if (text !== undefined) node.textContent = text;
  if (attrs) for (const [k, v] of Object.entries(attrs)) node.setAttribute(k, v);
  for (const child of children) node.append(child);
  return node;
}

export function showNotice(node, message) {
  node.textContent = message;
  node.hidden = false;
}

export function hideNotice(node) {
  node.hidden = true;
  node.textContent = '';
}

// Runs fn now and then every POLL_MS, skipping ticks while the tab is hidden.
export function startPolling(fn) {
  let running = false;
  const tick = async () => {
    if (running) return;
    running = true;
    try {
      await fn();
    } finally {
      running = false;
    }
  };
  tick();
  setInterval(() => {
    if (!document.hidden) tick();
  }, POLL_MS);
  document.addEventListener('visibilitychange', () => {
    if (!document.hidden) tick();
  });
  return tick;
}
