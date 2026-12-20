'use strict';
const $ = (s) => document.querySelector(s);
const esc = (x) =>
  String(x ?? '').replace(
    /[&<>"']/g,
    (c) => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' })[c],
  );
const icon = (name, size = 20) =>
  `<svg class="icon" width="${size}" height="${size}" aria-hidden="true"><use href="static/icons.svg#${name}"/></svg>`;
const days = ['Ma', 'Ti', 'On', 'To', 'Fr', 'Lø', 'Sø'];
const fullDays = ['Mandag', 'Tirsdag', 'Onsdag', 'Torsdag', 'Fredag', 'Lørdag', 'Søndag'];
const tabs = {
  ukeplan: ['calendar-days', 'Ukeplan'],
  strommer: ['radio', 'Strømmer'],
  innstillinger: ['settings', 'Innstillinger'],
};
const editor = $('#editor'),
  dialog = $('#dialog');
const uid = () =>
  Array.from(crypto.getRandomValues(new Uint8Array(12)), (x) => x.toString(16).padStart(2, '0')).join(
    '',
  );
let data,
  players = [],
  playerError = '',
  pending = false,
  timer,
  editVersion;
const tab = () => (Object.hasOwn(tabs, location.hash.slice(1)) ? location.hash.slice(1) : 'ukeplan');
const find = (id) => data.plan.sources.find((s) => s.id === id);
const selected = (a, b) => (a === b ? 'selected' : '');
const logo = (s) => {
  let mark,
    kind = s.kind;
  if (kind === 'nrk') {
    const id = s.url.split('/direkte/')[1]?.split(/[/?#]/)[0];
    const regional = id?.startsWith('p1_');
    const label = regional ? 'P1' : (data.nrk[id] || 'NRK Radio').slice(4);
    const wordmark =
      '<svg viewBox="0 0 74 21" aria-hidden="true"><path fill="currentColor" d="M0 0h7v21H0zm9 0h5c5 0 8 3 8 8v13h-7V9q0-3-3-3H9zm17 0h7v21h-7zm9 0h8v7h-8zm11 0h7v21h-7zm17 0h9L62 10.5 73 21h-10l-9-10.5z"/></svg>';
    kind += ' ' + (regional ? 'p1' : Object.hasOwn(data.nrk, id) ? id : '');
    mark = wordmark + `<b class="${label.length > 3 ? 'long' : ''}">${esc(label)}</b>`;
  } else if (kind === 'youtube') {
    mark =
      '<svg viewBox="0 0 32 24"><rect x="1" y="2" width="30" height="20" rx="6" fill="white"/><path d="M13 7.5v9l8-4.5z" fill="#f01824"/></svg>';
  } else if (kind === 'twitch') {
    mark =
      '<svg viewBox="0 0 24 24" fill="white"><path d="M4 1 1.8 5v15H7v3h3l3-3h4l5-5V1zm16 13-3 3h-5l-3 3v-3H5V3h15zM10 6h2v6h-2zm5 0h2v6h-2z"/></svg>';
  } else if (kind === 'soundcloud') {
    mark =
      '<svg viewBox="0 0 38 22"><path fill="white" d="M17 5a9 9 0 0 1 15 5 5 5 0 1 1 0 10H17Z"/><path stroke="white" stroke-width="2" stroke-linecap="round" d="M2 14v3m3-5v7m3-10v10m3-11v11m3-12v12"/></svg>';
  } else if (kind === 'mixcloud') {
    mark =
      '<svg viewBox="0 0 38 24" fill="none" stroke="white" stroke-width="2.5" stroke-linecap="round"><path d="M7.5 19.5a5.5 5.5 0 0 1 0-11A8 8 0 0 1 23 10a4.8 4.8 0 1 1 0 9.5ZM29.5 7.5a10 10 0 0 1 0 14M33 4a14 14 0 0 1 2.7 15"/></svg>';
  } else if (kind === 'bt') {
    mark = '<b>BT</b>';
  } else mark = icon('radio');
  return `<span class="logo ${kind}" aria-hidden="true">${mark}</span>`;
};
const sourceBlock = (s) =>
  `<div class="source">${logo(s)}<div><strong>${esc(s.name)}</strong><small>${data.labels[s.kind]}</small></div></div>`;
const dayList = (slot) =>
  `<div class="days">${days.map((d, i) => `<span class="${slot.days.includes(i) ? 'on' : ''}" title="${fullDays[i]}">${d}</span>`).join('')}</div>`;
const edit = (action, id, label) =>
  `<button class="plain edit" data-action="${action}" data-id="${id}" aria-label="Rediger ${esc(label)}" title="Rediger">${icon('pencil', 17)}</button>`;
function alertIn(id, message) {
  const el = $(id);
  el.hidden = !message;
  el.innerHTML = message ? icon('circle-alert', 19) + '<span>' + esc(message) + '</span>' : '';
}
function toast(message) {
  clearTimeout(timer);
  $('#toast').hidden = false;
  $('#toast').innerHTML = icon('circle-check', 18) + esc(message);
  timer = setTimeout(() => ($('#toast').hidden = true), 2800);
}
async function api(path, payload) {
  const res = await fetch(
    'api/' + path,
    payload
      ? {
          method: 'POST',
          headers: { 'Content-Type': 'application/json', 'X-Lydplan': '1' },
          body: JSON.stringify(payload),
        }
      : {},
  );
  if (!res.ok)
    throw Error(
      [400, 409, 502].includes(res.status)
        ? await res.text()
        : 'Fikk ikke kontakt. Last siden på nytt.',
    );
  return res.json();
}
async function refresh() {
  if (pending) return;
  const previous = data;
  try {
    const fresh = await api('state');
    if (previous !== data || pending) return;
    data = fresh;
    alertIn('#network', '');
    if (previous?.version !== data.version) render();
    else renderNow();
  } catch {
    alertIn('#network', 'Mistet kontakten med Lydplan. Prøver igjen automatisk.');
  }
}
async function getPlayers() {
  try {
    players = await api('players');
    playerError = '';
  } catch {
    playerError = 'Kunne ikke hente spillere. Skriv inn enhets-ID manuelt.';
  }
  if (data) render();
}
async function change(mutator, message) {
  if (pending) return;
  const plan = structuredClone(data.plan);
  mutator(plan);
  pending = true;
  try {
    data = await api('plan', { plan, version: dialog.open ? editVersion : data.version });
    dialog.close();
    render();
    toast(message);
  } catch (err) {
    alertIn(dialog.open ? '#form-error' : '#network', err.message);
    if (!dialog.open) toast(err.message);
  } finally {
    pending = false;
  }
}
function renderNow() {
  const { plan, status, slot } = data;
  const ready = plan.player && plan.host;
  const playing = plan.enabled && status.connected;
  const source = find(status.active) || find(slot?.source) || find(plan.fallback);
  const state = !ready
    ? 'Kom i gang'
    : !plan.enabled
      ? 'På pause'
      : playing
        ? 'Spiller nå'
        : 'Kobler til';
  const details = !plan.enabled
    ? 'Ukeplanen er satt på pause'
    : slot && slot.source === source.id
      ? 'Til kl. ' + slot.end
      : slot
        ? 'Reservestrøm'
        : 'Standardstrøm';
  const control = plan.enabled ? 'Sett på pause' : 'Start avspilling';
  const html = `<div class="station">${ready ? logo(source) : '<span class="logo setup">' + icon('speaker', 44) + '</span>'}
    <div class="playing">
      <div class="eyebrow"><i class="${playing ? 'green' : plan.enabled ? 'waiting' : ''}"></i>${state}${data.demo ? ' · Demo' : ''}</div>
      <h1>${ready ? esc(source.name) : 'Koble til Sonos'}</h1>
      <div class="details">${ready ? data.labels[source.kind] + '<em>·</em>' + details : 'Velg rom og IP-adresse for å begynne.'}</div>
    </div></div>
    ${
      ready
        ? `<button data-action="power" class="power" aria-label="${control}" title="${control}"><svg width="24" height="24" viewBox="0 0 24 24" fill="currentColor" aria-hidden="true">${plan.enabled ? '<rect x="5" y="3" width="5" height="18" rx="1.4"/><rect x="14" y="3" width="5" height="18" rx="1.4"/>' : '<path d="M6 4q0-2 2-1l13 8q1.8 1 0 2L8 21q-2 1-2-1z"/>'}</svg></button>`
        : '<button class="outline connect" data-action="room">Velg spiller ' +
          icon('arrow-right', 18) +
          '</button>'
    }`;
  if ($('#now')._last !== html) {
    $('#now').innerHTML = html;
    $('#now')._last = html;
  }
  alertIn('#warning', plan.enabled ? status.errors.join(' ') : '');
}
function schedule() {
  const { slots, fallback } = data.plan,
    base = find(fallback);
  const rows = slots
    .map((s) => {
      const source = find(s.source);
      return `<div class="grid row ${s.enabled ? '' : 'off'}">
      <button class="source-link" data-action="slot" data-id="${s.id}">${sourceBlock(source)}</button>
      ${dayList(s)}
      <div class="time">${icon('clock', 17)}${s.start} <span>–</span> ${s.end}${s.end < s.start ? '<sup title="Neste dag">+1</sup>' : ''}</div>
      <button class="toggle" role="switch" aria-checked="${s.enabled}" aria-label="Aktiver tidsrom for ${esc(source.name)}" data-action="toggle" data-id="${s.id}"></button>
      ${edit('slot', s.id, source.name)}
    </div>`;
    })
    .join('');
  return `<div class="heading"><h2>Ukeplan</h2><button class="primary" data-action="slot">${icon('plus', 19)}Nytt tidsrom</button></div>
    <section class="card" aria-label="Tidsrom">
      ${
        slots.length
          ? '<div class="grid headings"><span>Strøm</span><span>Ukedager</span><span>Tidspunkt</span><span>Aktiv</span></div>' +
            rows
          : '<div class="empty">' +
            icon('calendar-plus', 32) +
            '<h3>Ingen tidsrom ennå</h3><p>Legg til et tidsrom for å bytte fra standardstrømmen på faste ukedager.</p></div>'
      }
    </section>
    <section class="card fallback">
      <span class="tile">${icon('repeat-2', 23)}</span>
      <div><h3>Standardstrøm</h3><p>Spilles utenom tidsrommene og ved avbrudd.</p></div>
      <button class="outline select-stream" data-action="fallback">${logo(base)}<strong>${esc(base.name)}</strong>${icon('chevron-down', 17)}</button>
    </section>`;
}
function library() {
  return `<div class="heading"><h2>Strømmer</h2><button class="primary" data-action="source">${icon('plus', 18)}Ny strøm</button></div>
    <section class="card">${data.plan.sources
      .map(
        (s) => `<div class="row stream">
      ${sourceBlock(s)}<span class="address">${esc(s.url)}</span>
      ${data.plan.fallback === s.id ? '<span class="tag">Standard</span>' : ''}
      ${edit('source', s.id, s.name)}
    </div>`,
      )
      .join('')}</section>`;
}
function settings() {
  const { plan } = data;
  return `<div class="heading"><h2>Innstillinger</h2></div><section class="card settings">
    <div class="row">${icon('speaker')}<div><h3>Sonos-spiller</h3><p>${esc(plan.player || 'Ingen spiller er valgt')} · ${esc(plan.host || 'Mangler IP-adresse')}</p></div><button class="outline" data-action="room">Endre</button></div>
    <div class="row">${icon('clock')}<div><h3>Norsk tid</h3><p>Europe/Oslo med automatisk skifte mellom sommer- og vintertid. Ved passering av midnatt gjelder ukedagen for starten.</p></div></div>
    <div class="row">${icon('refresh-cw')}<div><h3>Automatisk gjenoppstart</h3><p>Ved avbrudd prøver Lydplan på nytt etter 10–120 sekunder. Standardstrømmen spiller i mellomtiden hvis den er tilgjengelig.</p></div></div>
    <div class="row">${icon('info')}<div><h3>Styring av Sonos</h3><p>Mens planen er på kan Lydplan starte avspillingen på nytt etter manuell stopp i Sonos. Sett planen på pause her når du vil bruke spilleren til noe annet.</p></div></div></section>`;
}
function roomName() {
  const id = data.plan.player;
  return players.find((p) => p.id === id)?.name || id?.replace('media_player.', '') || 'Velg spiller';
}
function render() {
  const page = tab();
  $('nav').innerHTML = Object.entries(tabs)
    .map(
      ([id, [symbol, label]]) =>
        `<a href="#${id}" ${page === id ? 'aria-current="page"' : ''}>${icon(symbol, 18)}${label}</a>`,
    )
    .join('');
  $('#room').innerHTML =
    icon('speaker', 18) + '<span>' + esc(roomName()) + '</span>' + icon('chevron-down', 16);
  $('#content').innerHTML =
    page === 'ukeplan' ? schedule() : page === 'strommer' ? library() : settings();
  $('footer').innerHTML =
    '<span>' +
    icon('shield-check', 17) +
    'Automatisk gjenoppstart</span>' +
    (data.demo
      ? '<span>Demo · Ingen høyttaler er tilkoblet</span>'
      : '<span>' + icon('clock', 15) + 'Norsk tid</span>');
  renderNow();
}
function modal(title, fields, submit, action, remove) {
  editVersion = data.version;
  editor.innerHTML = `<div class="modal-head"><h2 id="dialog-title">${title}</h2><button type="button" class="plain" data-action="close" aria-label="Lukk">${icon('x')}</button></div>
    ${fields}<div id="form-error" role="alert" hidden></div><div class="actions">
    ${remove ? '<button type="button" id="delete" class="plain danger" aria-label="Slett">' + icon('trash-2', 18) + 'Slett</button>' : ''}
    <button type="button" class="outline" data-action="close">Avbryt</button><button class="primary" type="submit">${submit}</button></div>`;
  editor.onsubmit = (e) => {
    e.preventDefault();
    action(new FormData(editor));
  };
  if (remove)
    $('#delete').onclick = () => {
      if ($('#delete').dataset.confirm) remove();
      else {
        $('#delete').textContent = 'Bekreft sletting';
        $('#delete').dataset.confirm = '1';
      }
    };
  if (!dialog.open) dialog.showModal();
}
function sourceOptions(id) {
  const district = (s) => s.kind === 'nrk' && s.url.includes('/direkte/p1_');
  const options = (sources) =>
    sources
      .map(
        (s) =>
          `<option value="${s.id}" ${selected(s.id, id)}>${esc(s.name)} · ${data.labels[s.kind]}</option>`,
      )
      .join('');
  const regions = data.plan.sources.filter(district);
  return regions.length
    ? '<optgroup label="NRK P1 · Distrikt">' +
        options(regions) +
        '</optgroup><optgroup label="Andre strømmer">' +
        options(data.plan.sources.filter((s) => !district(s))) +
        '</optgroup>'
    : options(data.plan.sources);
}
function editSlot(id) {
  const slot = data.plan.slots.find((s) => s.id === id) || {
    start: '07:00',
    end: '09:00',
    days: [0, 1, 2, 3, 4],
    enabled: true,
  };
  modal(
    id ? 'Rediger tidsrom' : 'Nytt tidsrom',
    `<label>Strøm<select name="source">${sourceOptions(slot.source)}</select></label>
     <button type="button" class="text-button" data-action="inline-source">${icon('plus', 16)}Legg til ny strøm</button>
     <fieldset id="inline" hidden disabled>
       <label>Navn på ny strøm<input name="name" required maxlength="60" placeholder="F.eks. Morgenradio"></label>
       <label>Lenke<input type="url" name="url" required placeholder="https://…"></label>
     </fieldset>
     <fieldset><legend>Ukedager</legend><div class="choices">${days.map((d, i) => `<label><input type="checkbox" name="days" aria-label="${fullDays[i]}" value="${i}" ${slot.days.includes(i) ? 'checked' : ''}><span>${d}</span></label>`).join('')}</div></fieldset>
     <div class="times"><label>Fra<input name="start" type="time" required value="${slot.start}"></label><label>Til<input name="end" type="time" required value="${slot.end}"></label></div>
     <p class="help" id="night"></p><label class="check"><input type="checkbox" name="enabled" ${slot.enabled ? 'checked' : ''}>Aktivt tidsrom</label>`,
    'Lagre',
    (form) =>
      change((plan) => {
        const entry = {
          id: id || uid(),
          source: form.get('source'),
          days: form.getAll('days').map(Number),
          start: form.get('start'),
          end: form.get('end'),
          enabled: form.has('enabled'),
        };
        if (form.has('url')) {
          entry.source = uid();
          plan.sources.push({
            id: entry.source,
            name: form.get('name').trim(),
            url: form.get('url').trim(),
          });
        }
        plan.slots = plan.slots.filter((s) => s.id !== id).concat(entry);
      }, 'Tidsrom lagret'),
    id
      ? () =>
          change((plan) => {
            plan.slots = plan.slots.filter((s) => s.id !== id);
          }, 'Tidsrom slettet')
      : null,
  );
  function night() {
    $('#night').textContent =
      editor.elements.end.value < editor.elements.start.value
        ? 'Slutter neste dag. Velg dagene tidsrommet starter.'
        : 'Tidene følger norsk tid.';
  }
  editor.querySelectorAll('input[type="time"]').forEach((x) => (x.oninput = night));
  night();
}
function editSource(id) {
  const s = find(id) || {};
  const inUse = data.plan.fallback === id || data.plan.slots.some((slot) => slot.source === id);
  modal(
    id ? 'Rediger strøm' : 'Ny strøm',
    `
    <label>Navn<input name="name" required maxlength="60" placeholder="F.eks. Morgenradio" value="${esc(s.name)}"></label>
    <label>Lenke<input name="url" required type="url" placeholder="https://…" value="${esc(s.url)}"></label>
    ${data.demo ? '' : '<button type="button" class="text-button" data-action="probe">' + icon('audio-lines', 16) + 'Test lyd uten å spille på Sonos</button><p class="help" id="result" role="status"></p>'}
    <p class="help">Lim inn en åpen lenke fra SoundCloud, Mixcloud, Twitch, YouTube, NRK Radio eller BT. Du kan også bruke en direkte lydstrøm.</p>
    <p class="help">SoundCloud og Mixcloud støtter spillelister. For Mixcloud Live bruker du mixcloud.com/live/kanalnavn/.</p>
    <label>Hurtigvalg for NRK<select id="nrk"><option value="">Velg kanal …</option>${Object.entries(
      data.nrk,
    )
      .map(([key, name]) => `<option value="${key}">${name}</option>`)
      .join('')}</select></label>
    ${inUse ? '<p class="help">Strømmen er i bruk. Bytt den ut i ukeplanen før du sletter den.</p>' : ''}`,
    'Lagre',
    (form) =>
      change((plan) => {
        const source = { id: id || uid(), name: form.get('name').trim(), url: form.get('url').trim() };
        if (id) plan.sources[plan.sources.findIndex((s) => s.id === id)] = source;
        else plan.sources.push(source);
      }, 'Strøm lagret'),
    id && !inUse
      ? () =>
          change((plan) => {
            plan.sources = plan.sources.filter((s) => s.id !== id);
          }, 'Strøm slettet')
      : null,
  );
  $('#nrk').onchange = (e) => {
    if (!e.target.value) return;
    editor.elements.namedItem('name').value = data.nrk[e.target.value];
    editor.elements.url.value = 'https://radio.nrk.no/direkte/' + e.target.value;
    if ($('#result')) $('#result').textContent = '';
  };
  editor.elements.url.oninput = () => {
    if ($('#result')) $('#result').textContent = '';
  };
}
async function probe(button) {
  const field = editor.elements.url;
  if (!field.reportValidity()) return;
  const result = $('#result'),
    url = field.value.trim();
  button.disabled = true;
  result.textContent = 'Venter på lyd …';
  try {
    await api('probe', { url });
    if (field.value.trim() === url) result.textContent = 'Lyd mottatt og konvertert til MP3.';
  } catch (err) {
    if (field.value.trim() === url) result.textContent = err.message;
  } finally {
    button.disabled = false;
  }
}
function editRoom() {
  const { plan } = data;
  modal(
    'Velg spiller',
    `
    <label>Sonos-rom<select id="players"><option value="">Skriv inn enhets-ID</option>
    ${players.map((p) => `<option value="${esc(p.id)}" ${selected(plan.player, p.id)}>${esc(p.name)}${p.state === 'unavailable' ? ' (utilgjengelig)' : ''}</option>`).join('')}</select></label>
    <p class="help">${playerError || 'Listen viser mediespillere fra Home Assistant. Velg Sonos-rommet eller hovedspilleren i en gruppe.'}</p>
    <label>Enhets-ID<input name="player" placeholder="media_player.stue" required value="${esc(plan.player)}"></label>
    <label>Home Assistants lokale IP-adresse<input name="host" required placeholder="192.168.1.20" value="${esc(plan.host)}"></label>
    <p class="help">Sonos må kunne nå denne adressen på port 8765.</p>
    <label class="check"><input type="checkbox" name="enabled" ${plan.enabled ? 'checked' : ''}>Spill av etter ukeplanen</label>`,
    'Lagre',
    (form) =>
      change((p) => {
        p.player = form.get('player').trim();
        p.host = form.get('host').trim();
        p.enabled = form.has('enabled');
      }, 'Spiller lagret'),
  );
  $('#players').onchange = (e) => {
    editor.elements.player.value = e.target.value;
  };
}
document.addEventListener('click', (e) => {
  const button = e.target.closest('[data-action]');
  if (!button || !data || pending) return;
  const { action, id } = button.dataset;
  switch (action) {
    case 'close':
      dialog.close();
      break;
    case 'room':
      editRoom();
      break;
    case 'power':
      change(
        (p) => (p.enabled = !p.enabled),
        data.plan.enabled ? 'Ukeplan satt på pause' : 'Ukeplan startet',
      );
      break;
    case 'toggle':
      change((p) => {
        const s = p.slots.find((s) => s.id === id);
        s.enabled = !s.enabled;
      }, 'Ukeplan oppdatert');
      break;
    case 'inline-source': {
      const section = $('#inline');
      const creating = section.hidden;
      section.hidden = section.disabled = !creating;
      editor.elements.source.disabled = creating;
      button.innerHTML = creating ? 'Velg en lagret strøm' : icon('plus', 16) + 'Legg til ny strøm';
      if (creating) section.querySelector('input').focus();
      break;
    }
    case 'probe':
      probe(button);
      break;
    case 'source':
      editSource(id);
      break;
    case 'slot':
      editSlot(id);
      break;
    case 'fallback':
      modal(
        'Standardstrøm',
        `<label>Strøm<select name="fallback">${sourceOptions(data.plan.fallback)}</select></label>
        <p class="help">Denne strømmen spiller mellom tidsrommene og hvis en planlagt strøm feiler.</p>`,
        'Lagre',
        (form) => change((p) => (p.fallback = form.get('fallback')), 'Standardstrøm lagret'),
      );
      break;
  }
});
window.addEventListener('hashchange', () => {
  dialog.close();
  if (data) render();
});
refresh();
getPlayers();
setInterval(refresh, 5000);
