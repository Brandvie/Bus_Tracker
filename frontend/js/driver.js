import {
  el, getBuses, getCameraEvents, resetCount, setCapacity, requireLogin, occupancy, STATUS_LABEL, CAPACITY_EDITABLE,
  showNotice, hideNotice, startPolling, redirectToLogin, AuthError, ForbiddenError, formatTime,
} from './api.js';
import { legend, keepUpdatedLabel, setupAccount } from './ui.js';

const $ = (id) => document.getElementById(id);
const notice = $('notice');
let busId = null;
let currentCapacity = 0;
let lastOk = null;
let tick = () => {};

function render(bus) {
  const o = occupancy(bus);
  currentCapacity = o.capacity;

  $('bus-card').className = `card st-${o.status}`;
  $('bus-title').textContent = bus.title;
  $('route-line').textContent = bus.path;
  $('pill').textContent = STATUS_LABEL[o.status];
  $('count').textContent = o.count;
  $('capacity').textContent = o.capacity;
  $('bar-fill').style.width = `${o.pct}%`;
  $('pct').textContent = `${o.pctRound}% full`;
  $('seats').textContent = `${o.placesLeft} seats available`;

  $('alert').hidden = !o.atCapacity;
  $('alert-text').textContent = o.over > 0
    ? `Over capacity by ${o.over}. Wait for passengers to exit before boarding more.`
    : 'No seats remaining. Wait for passengers to exit before boarding more.';

  $('sensor-motion').textContent = bus.motion ? 'Person detected' : 'No movement';
  $('sensor-active').textContent = bus.active ? 'Active' : 'Inactive';
  $('last-sample').textContent = bus.lastCamera ? formatTime(bus.lastCamera) : 'no camera data yet';
}

function renderEvents(events) {
  const list = $('camera-events');
  list.replaceChildren();
  const real = events.filter((e) => e.direction); // old motion-only rows have no direction
  if (!real.length) {
    list.append(el('li', { className: 'muted', text: 'No camera events yet.' }));
    return;
  }
  for (const e of real) {
    const entered = e.direction === 'in';
    list.append(el('li', { className: 'event' },
      el('span', { className: `event-dir ${entered ? 'in' : 'out'}`, text: entered ? 'Entered' : 'Left' }),
      el('span', { text: `${e.quantity > 1 ? `${e.quantity} people` : '1 person'} \u00b7 ${e.camera_id || 'camera'}` }),
      el('time', { text: formatTime(e.timestamp) })));
  }
}

async function loadEvents(id) {
  try {
    renderEvents(await getCameraEvents(id, 10));
  } catch (err) {
    if (err instanceof AuthError) redirectToLogin();
    // any other problem: keep the list as it is, the main card shows connection errors
  }
}

async function refresh() {
  try {
    const buses = await getBuses();
    if (!buses.length) {
      showNotice(notice, 'No bus is assigned to you yet.');
      return;
    }
    const bus = buses.find((b) => b.id === busId) || buses[0];
    busId = bus.id;
    render(bus);
    loadEvents(bus.id);
    lastOk = Date.now();
    hideNotice(notice);
  } catch (err) {
    if (err instanceof AuthError) return redirectToLogin();
    showNotice(notice, 'Cannot reach the server. The numbers on screen may be out of date.');
  }
}

// ----- reset
const resetDialog = $('reset-dialog');
$('reset-btn').addEventListener('click', () => resetDialog.showModal());
resetDialog.addEventListener('close', async () => {
  if (resetDialog.returnValue !== 'ok' || !busId) return;
  try {
    await resetCount(busId);
    await tick();
  } catch (err) {
    if (err instanceof AuthError) return redirectToLogin();
    showNotice(notice, err instanceof ForbiddenError ? 'Only the driver can reset the count.' : 'Reset failed. Try again.');
  }
});

// ----- capacity
const capDialog = $('capacity-dialog');
const capInput = $('capacity-input');
const capError = $('capacity-error');
$('capacity-btn').hidden = !CAPACITY_EDITABLE;
$('capacity-btn').addEventListener('click', () => {
  capInput.value = currentCapacity || '';
  capError.hidden = true;
  capDialog.showModal();
  capInput.select();
});
$('capacity-form').addEventListener('submit', async (event) => {
  if (event.submitter && event.submitter.value === 'cancel') return; // the dialog closes itself
  event.preventDefault();
  const value = Number(capInput.value);
  if (!Number.isInteger(value) || value < 1 || value > 200) {
    capError.textContent = 'Enter a whole number from 1 to 200.';
    capError.hidden = false;
    return;
  }
  try {
    await setCapacity(busId, value);
    capDialog.close();
    await tick();
  } catch (err) {
    if (err instanceof AuthError) return redirectToLogin();
    capError.textContent = err instanceof ForbiddenError
      ? 'Only the driver can change the capacity.'
      : [404, 405].includes(err.status)
        ? 'Changing the capacity is not available on the server yet.'
        : 'Could not save. Try again.';
    capError.hidden = false;
  }
});

$('legend').replaceWith(legend());

requireLogin().then((user) => {
  if (!user) return;
  if (user.role === 'passenger') { location.replace('index.html'); return; }
  setupAccount(user);
  keepUpdatedLabel($('updated'), () => lastOk);
  tick = startPolling(refresh);
});
