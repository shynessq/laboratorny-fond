'use strict';
const app = document.querySelector('#app'), direct = location.protocol === 'file:';
const currentRoute = () => direct && location.hash.startsWith('#/') ? location.hash.slice(2) : (location.pathname.split('/').pop() || 'index.html') + location.search;
let route, page, q, id, dirty = false;
function readRoute() {
    route = currentRoute();
    const [f, search] = route.split('?');
    page = f.replace(/\.html$/, '') || 'index';
    q = new URLSearchParams(search);
    id = q.get('id') || '';
}
const esc = v => String(v ?? '').replace(/[&<>"']/g, c => ({
    '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;'
}[c]));
function url(p, params = {}) {
    const query = new URLSearchParams(Object.entries(params).filter(([, v]) => v !== undefined && v !== null && v !== ''));
    return (direct ? '#/' : '') + p + '.html' + (query.size ? '?' + query : '');
}
function go(p, params = {}) {
    dirty = false;
    const target = url(p, params);
    if (direct && location.hash === target)
        render();
    else
        location.href = target;
}
function a(p, label, params = {}, cls = '') {
    return `<a class="${cls}" href="${esc(url(p, params))}">${esc(label)}</a>`;
}
const button = (text, action, cls = 'btn', attrs = '') => `<button type="button" class="${cls}" data-action="${action}" ${attrs}>${esc(text)}</button>`;
const btnLink = (p, label, params = {}, primary = false) => a(p, label, params, 'btn ' + (primary ? 'primary' : ''));
const cmd = (label, name = 'save', cls = 'primary') => `<button class="btn ${cls}" name="command" value="${name}">${esc(label)}</button>`;
const hidden = (name, v) => `<input type="hidden" name="${esc(name)}" value="${esc(v)}">`;
const opts = (list, sel) => list.map(x => {
    const [v, l] = Array.isArray(x) ? x : [x, x];
    return `<option value="${esc(v)}"${String(v) === String(sel) ? ' selected' : ''}>${esc(l)}</option>`;
}).join('');
const select = (name, label, values, v) => `<label>${esc(label)}<select name="${name}">${opts(values, v)}</select></label>`;
const input = (name, label, v = '', type = 'text', extra = '') => `<label>${esc(label)}<input name="${name}" type="${type}" value="${esc(v)}" ${extra}></label>`;
const textarea = (name, label, v = '', required = false) => `<label class="wide">${esc(label)}<textarea name="${name}" rows="3" ${required ? 'required' : ''}>${esc(v)}</textarea></label>`;
const check = (name, label, v = '1', on = false) => `<label class="check"><input type="checkbox" name="${name}" value="${esc(v)}"${on ? ' checked' : ''}>${esc(label)}</label>`;
const form = (name, body, actions = '', extra = '') => `<form data-form="${name}" ${extra}><div class="fields">${body}</div><div class="error" role="alert"></div>${actions ? '<div class="actions">' + actions + '</div>' : ''}</form>`;
const panel = (title, body, action = '') => `<section class="panel"><div class="panelhead"><h2>${esc(title)}</h2>${action}</div>${body}</section>`;
const heading = (title, sub = '', actions = '') => `<header class="heading"><div><h1>${esc(title)}</h1>${sub ? `<p>${esc(sub)}</p>` : ''}</div><div class="actions">${actions}</div></header>`;
const empty = (msg = 'Записей пока нет', after = '') => `<div class="empty">${esc(msg)} ${after}</div>`;
const badge = s => `<span class="badge ${[
    ok, approved, closed, finished, 'Доступен', 'Выполнена'
].includes(s) ? 'green' : [broken, 'Просрочено', rejected].includes(s) ? 'red' : [
    inspect, pending, planned, 'На выдаче', 'Забронирован', 'Ожидается возврат'
].includes(s) ? 'amber' : 'blue'}">${esc(s)}</span>`;
const table = (heads, rows, emptyMsg) => rows.length ? `<div class="tablewrap"><table><thead><tr>${heads.map(h => `<th>${esc(h)}</th>`).join('')}</tr></thead><tbody>${rows.map(row => '<tr>' + row.map((v, i) => `<td data-col="${esc(heads[i])}">${v}</td>`).join('') + '</tr>').join('')}</tbody></table></div>` : empty(emptyMsg || 'По этим условиям записей нет. Измените фильтр или период.');
const facts = rows => `<dl class="facts">${rows.map(([k, v]) => `<div><dt>${esc(k)}</dt><dd>${v}</dd></div>`).join('')}</dl>`;
const tabs = (p, values, value, key = 'tab', params = {}) => `<div class="tabs">${values.map(v => a(p, v, { ...params, [key]: v }, v === value ? 'selected' : '')).join('')}</div>`;
const lName = k => lab(k)?.name || '—', loc = k => lab(k)?.room || '—', assetName = x => x.name + ' ' + x.model;
const alink = x => a('asset', assetName(x), { id: x.id }, 'strong') + `<small class="mono">${esc(x.num)}</small>`;
function dateFields(s, e) {
    return input('start', 'Начало', s, 'datetime-local', 'required') + input('end', 'Окончание', e, 'datetime-local', 'required');
}
function startEnd() {
    let s = q.get('start') || db.now, e = q.get('end') || add(s, 2);
    return [s, e];
}
const labChoices = () => db.labs.filter(l => allowed(l.id) && !l.arch).map(l => [l.id, l.name + ' · ' + l.room]);
const staffChoices = k => db.users.filter(u => u.role !== 'student' && u.labs.includes(k)).map(u => [u.id, u.name]);
const assetChoices = () => db.assets.filter(a => visible(a.lab) && !a.arch).map(a => [a.id, a.num + ' · ' + assetName(a)]);
const norm = s => s.toLowerCase().replace(/ё/g, 'е').trim().replace(/\s+/g, ' ');
const icoPaths = {
    home: 'M3 10 12 3l9 7v10h-6v-6H9v6H3z', catalog: 'M3 3h7v7H3z M14 3h7v7h-7z M3 14h7v7H3z M14 14h7v7h-7z', requests: 'M6 3h12v18H6z M9 8h6 M9 12h6 M9 16h4', loans: 'M3 7h15m-4-4 4 4-4 4 M21 17H6m4-4-4 4 4 4', calendar: 'M3 6h18v15H3z M3 11h18 M7 3v6 M17 3v6', labs: 'M4 21h16 M6 21V4h12v17 M9 8h1m4 0h1m-6 4h1m4 0h1', storage: 'M3 7l9-4 9 4v11l-9 4-9-4z M3 7l9 4 9-4 M12 11v11', maintenance: 'M5 19l9-9 M13 5l3 3 4-4a6 6 0 0 1-7 9l-7 8-3-3 8-7a6 6 0 0 1 2-6z', recommendations: 'M12 2l2.4 7.6L22 12l-7.6 2.4L12 22l-2.4-7.6L2 12l7.6-2.4z', reports: 'M3 3v18h18 M7 17v-6 M12 17V6 M17 17v-9', access: 'M4 20a7 7 0 0 1 14 0 M15 8a4 4 0 1 1-8 0 4 4 0 1 1 8 0', journal: 'M3 5h18 M3 12h18 M3 19h18', notifications: 'M5 16h14l-2-3V9a5 5 0 0 0-10 0v4z M10 19q2 3 4 0'
};
const icon = (key) => `<svg class="icon" aria-hidden="true" viewBox="0 0 24 24"><path d="${icoPaths[key] || icoPaths.catalog}"/></svg>`;
const brand = () => `<div class="brand"><span class="mark"><i></i><i></i><i></i></span><span>Лабораторный фонд</span></div>`;
const av = (u) => `<span class="avatar ${u.role}">${esc(u.name.split(' ').map(n => n[0]).join(''))}</span>`;
const menus = () => [['Рабочее место', ['home', 'catalog', 'requests', 'loans', 'calendar']], ['Лаборатории', ['labs', ...(staff() ? ['storage', 'maintenance', 'recommendations'] : [])]], ...(staff() ? [['Управление', [...(head() ? ['reports', 'access'] : []), 'journal']]] : [])];
const navParent = {
    asset: 'catalog', 'asset-edit': 'catalog', 'request-edit': 'requests', request: 'requests', loan: 'loans', lab: 'labs', 'lab-edit': 'labs', 'work-order': 'maintenance', recommendation: 'recommendations'
};
function navLabel(p) {
    if (!staff())
        return ({ catalog: 'Найти оборудование', requests: 'Мои заявки', loans: 'Мои выдачи' })[p] || titleMap[p];
    return titleMap[p];
}
function shell(content) {
    let active = navParent[page] || page;
    return `<div class="layout"><aside class="sidebar" id="nav">${brand()}<nav>${menus().map(([group, items]) => `<p>${group}</p>` + items.map(p => `<a href="${url(p)}" class="${active === p ? 'active' : ''}">${icon(p)}${navLabel(p)}</a>`).join('')).join('')}</nav><button class="profile" data-action="profile">${av(actor)}<span>${esc(actor.name)}<small>${roles[actor.role]}</small></span><b>⌄</b></button></aside><div class="workarea"><div class="topbar"><button class="mobilemenu" data-action="menu" aria-label="Открыть меню">☰</button><span class="crumb">Фонд <i>/</i> ${esc(titleMap[page] || 'Страница')}</span><div class="topright"><select aria-label="Текущая лаборатория" id="scope">${opts([['', 'Все мои лаборатории'], ...labChoices()], scope)}</select><a class="bell" href="${url('notifications')}" aria-label="Уведомления">${icon('notifications')}${db.notes.some(n => n.user === actor.id && !n.read) ? '<b></b>' : ''}</a><button class="topavatar" data-action="profile" aria-label="Меню профиля">${av(actor)}</button></div></div><main>${content}</main><footer>Лабораторный фонд <span>ИКТИБ · ${fmt(db.now)} МСК</span></footer></div></div>`;
}
function dialog(title, content) {
    let d = document.createElement('dialog');
    d.innerHTML = `<div class="panelhead"><h2>${esc(title)}</h2>${button('×', 'dismiss', 'close', 'aria-label="Закрыть"')}</div>${content}`;
    document.body.appendChild(d);
    d.addEventListener('close', () => d.remove());
    d.showModal();
}
function toast(t) {
    if (!t)
        return;
    let n = document.createElement('div');
    n.className = 'toast';
    n.setAttribute('role', 'status');
    n.textContent = t;
    document.body.append(n);
    setTimeout(() => n.remove(), 3800);
}
function next(p, params, msg) {
    if (msg)
        sessionStorage.setItem('labfond.toast', msg);
    go(p, params);
}
function login() {
    const role = q.get('role') || 'student', people = db.users.filter(u => u.role === role), u = by(people, q.get('user')) || people[0] || db.users[0];
    return `<div class="entry"><header>${brand()}<span class="institute">ИКТИБ <i></i> Проектный офис</span></header><main class="entrygrid"><section class="poster"><div class="postercap"><span class="signal"></span> Система учёта оборудования</div><h1>Лабораторный<br>фонд<span>.</span></h1><p>Оборудование, выдача и обслуживание<br>в лабораториях института.</p><div class="plot"><div><span>Осциллограмма</span><span>CH 01</span></div><canvas id="wave" aria-label="Демонстрационная осциллограмма синусоидального сигнала"></canvas><div><span>1 мс / дел.</span><span>1 В / дел.</span></div></div><div class="posterfoot"><span>Институт компьютерных технологий<br>и информационной безопасности</span><span>ИКТИБ</span></div></section><section class="entryform"><div class="kicker"><b></b> Рабочее пространство</div><h2>Вход в систему</h2><p>Выберите роль и демо-профиль для входа.</p><h3>Роль</h3><div class="rolegrid">${[['student', 'Студент', 'access'], ['tech', 'Лаборант', 'maintenance'], ['head', 'Заведующий', 'labs']].map(([k, l, i]) => `<a class="${role === k ? 'chosen' : ''}" href="${url('index', { role: k })}">${icon(i)}${l}</a>`).join('')}</div><h3>Профиль</h3><div class="people">${people.map(x => `<a class="person ${x.id === u.id ? 'chosen' : ''}" href="${url('index', { role, user: x.id })}">${av(x)}<span><strong>${esc(x.name)}</strong><small>${esc(x.info)}</small></span><i></i></a>`).join('')}</div>${button('Войти в рабочее пространство   →', 'login', 'btn primary enter', `data-id="${u.id}"`)}<div class="democlock"><i></i> Демо-время <strong>${fmt(db.now)} МСК</strong></div></section></main></div>`;
}
function drawWave() {
    const c = document.querySelector('#wave');
    if (!c)
        return;
    const w = c.clientWidth, h = c.clientHeight;
    if (!w || !h)
        return;
    const ratio = devicePixelRatio || 1;
    c.width = w * ratio;
    c.height = h * ratio;
    const ctx = c.getContext('2d');
    ctx.scale(ratio, ratio);
    ctx.lineWidth = 1;
    for (let x = 0; x < w; x += w / 12) {
        ctx.strokeStyle = 'rgba(180,203,255,.22)';
        ctx.beginPath();
        ctx.moveTo(x, 0);
        ctx.lineTo(x, h);
        ctx.stroke();
    }
    for (let y = 0; y <= h; y += h / 6) {
        ctx.beginPath();
        ctx.moveTo(0, y);
        ctx.lineTo(w, y);
        ctx.stroke();
    }
    for (const [color, freq, amp, phase] of [['#aebffb', 2.2, .19, .8], ['#bafb76', 2.2, .37, 0]]) {
        ctx.strokeStyle = color;
        ctx.lineWidth = 2.8;
        ctx.beginPath();
        for (let x = 0; x <= w; x++) {
            const y = h * (.5 - amp * Math.sin(x / w * Math.PI * 2 * freq + phase));
            x ? ctx.lineTo(x, y) : ctx.moveTo(x, y);
        }
        ctx.stroke();
    }
}
