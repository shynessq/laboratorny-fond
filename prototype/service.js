'use strict';
let db, actor, scope = '', storageError = '';
function loadState() {
    let raw = localStorage.getItem(KEY);
    if (!raw) {
        const fresh = seed();
        localStorage.setItem(KEY, JSON.stringify(fresh));
        return fresh;
    }
    const value = JSON.parse(raw);
    if (value.schema !== 1)
        throw Error('Неизвестная версия данных.');
    return value;
}
function refresh() {
    db = loadState();
    actor = by(db.users, sessionStorage.getItem(SESSION));
    scope = sessionStorage.getItem('labfond.scope') || '';
    if (!actor?.labs.includes(scope))
        scope = '';
}
function ensure(test, msg) {
    if (!test)
        throw Error(msg);
}
const staff = () => actor && actor.role !== 'student', head = () => actor?.role === 'head', allowed = lab => !!actor?.labs.includes(lab), visible = lab => allowed(lab) && (!scope || lab === scope);
const asset = id => by(db.assets, id), lab = id => by(db.labs, id), person = id => by(db.users, id)?.name || '—';
function checkLab(id) {
    ensure(allowed(id), 'Нет доступа к этой лаборатории');
}
function getAsset(id) {
    const a = asset(id);
    ensure(a && allowed(a.lab) && (!a.arch || staff()), 'Прибор недоступен');
    return a;
}
function state(r) {
    return r.status === approved && r.end <= db.now ? expired : r.status;
}
function getReq(id) {
    const r = by(db.requests, id);
    ensure(r && allowed(asset(r.asset)?.lab) && (r.user === actor.id || staff() && r.status !== draft), 'Запись недоступна');
    return r;
}
function mine() {
    return db.requests.filter(r => visible(asset(r.asset).lab) && (r.user === actor.id || staff() && r.status !== draft));
}
function getWork(id) {
    const w = by(db.works, id);
    ensure(staff() && w && allowed(asset(w.asset).lab), 'Работа недоступна');
    return w;
}
function transact(fn) {
    const previous = db.rev;
    refresh();
    ensure(previous === db.rev, 'Данные изменились в другой вкладке. Проверьте форму и повторите действие.');
    try {
        const result = fn();
        db.rev++;
        localStorage.setItem(KEY, JSON.stringify(db));
        return result;
    }
    catch (err) {
        refresh();
        throw err;
    }
}
function record(a, text, page, obj, owner = '', assetId = '') {
    db.events.unshift({
        id: uid('E'), lab: a.lab || a.id, asset: assetId || a.num && a.id || '', who: actor.id, time: db.now, text, page, obj, owner
    });
}
function notify(user, text, page, obj) {
    db.notes.unshift({
        id: uid('N'), user, text, page, obj, time: db.now
    });
}
function notifyStaff(a, text, page, id) {
    db.users.filter(u => u.role !== 'student' && u.labs.includes(a.lab)).forEach(u => notify(u.id, text, page, id));
}
function hours(l, s) {
    return l.days.includes(weekday(s)) && hour(s) >= l.open && hour(s) <= l.shut;
}
function bookingIssue(a, s, e, except = '') {
    if (!s || !e || !Number.isFinite(ms(s)) || !Number.isFinite(ms(e)) || s >= e)
        return 'Конец периода должен быть позже начала';
    if (a.arch || lab(a.lab).arch)
        return 'Архив';
    if (a.state !== ok)
        return a.state;
    if (!hours(lab(a.lab), s) || !hours(lab(a.lab), e))
        return 'Вне часов выдачи';
    for (const r of db.requests.filter(r => r.asset === a.id && r.id !== except)) {
        if (r.status === issued && r.end <= db.now)
            return 'Ожидается возврат';
        if ([approved, issued].includes(state(r)) && overlap(s, e, r.start, r.end))
            return r.status === issued ? 'На выдаче' : 'Забронирован';
    }
    if (db.works.some(w => w.asset === a.id && [planned, working].includes(w.status) && (overlap(s, e, w.start, w.end) || w.end <= db.now)))
        return 'Обслуживание';
    return '';
}
function alternatives(a, s, e) {
    if (!s || !e || e <= s)
        return [];
    const matches = db.assets.filter(b => b.id !== a.id && allowed(b.lab) && b.model === a.model && !bookingIssue(b, s, e)).sort((x, y) => Number(y.lab === a.lab) - Number(x.lab === a.lab) || x.num.localeCompare(y.num)).map(b => ({ a: b, s, e }));
    if (matches.length)
        return matches.slice(0, 3);
    for (let i = 1; i <= 336; i++) {
        const t = add(s, i / 2), u = add(e, i / 2);
        if (t >= db.now && !bookingIssue(a, t, u))
            return [{ a, s: t, e: u }];
    }
    return [];
}
const activeLoan = a => db.requests.find(r => r.asset === a.id && r.status === issued);
const activeJobs = a => db.works.filter(w => w.asset === a.id && [todo, planned, working].includes(w.status));
const reservations = a => db.requests.filter(r => r.asset === a.id && [pending, approved, issued].includes(state(r)));
function saveRequest(id, data, submit) {
    ensure(!staff(), 'Заявку подаёт студент');
    let r = id ? getReq(id) : { id: uid('З'), user: actor.id, created: db.now, status: draft };
    ensure(state(r) === draft, 'Редактирование недоступно');
    const a = getAsset(data.asset);
    if (submit) {
        ensure(data.goal.trim(), 'Укажите учебную цель');
        ensure(data.start >= db.now, 'Начало уже прошло');
        const issue = bookingIssue(a, data.start, data.end, r.id);
        ensure(!issue, issue);
    }
    Object.assign(r, data, { status: submit ? pending : draft });
    if (!id)
        db.requests.unshift(r);
    record(a, r.status + ' · ' + a.num, 'request', r.id, r.user);
    if (submit)
        notifyStaff(a, 'Новая заявка · ' + a.name, 'request', r.id);
    return r.id;
}
function decide(id, action, reason) {
    const r = getReq(id), a = getAsset(r.asset), prev = state(r);
    if (action === approved) {
        ensure(staff() && prev === pending, 'Согласование недоступно');
        ensure(r.end > db.now, 'Период заявки уже завершён');
        const issue = bookingIssue(a, r.start, r.end, r.id);
        ensure(!issue, issue);
    }
    else if (action === withdrawn)
        ensure(r.user === actor.id && [pending, approved, draft].includes(prev), 'Отзыв недоступен');
    else
        ensure(staff() && ((prev === pending && action === rejected) || (prev === approved && action === cancelled)) && reason.trim(), 'Укажите причину решения');
    Object.assign(r, { status: action, reason, decider: actor.id, decisionTime: db.now });
    record(a, `${prev} → ${action}${reason ? ' · ' + reason : ''}`, 'request', id, r.user);
    notify(r.user, action + ' · ' + a.name + (reason ? ' · ' + reason : ''), 'request', id);
}
function issueAsset(id, number, checked, recipient) {
    const r = getReq(id), a = getAsset(r.asset);
    ensure(staff(), 'Требуются права сотрудника');
    if (r.status === issued)
        return;
    ensure(state(r) === approved && db.now >= r.start && db.now < r.end, 'Выдача доступна в согласованный интервал');
    ensure(!activeLoan(a), 'Прибор ещё не вернули');
    const problem = bookingIssue(a, db.now, r.end, r.id);
    ensure(!problem, problem);
    ensure(number.trim().toUpperCase() === a.num.toUpperCase() && recipient && a.kit.every(k => checked.includes(k)), 'Сверьте номер, получателя и все позиции комплекта');
    Object.assign(r, { status: issued, out: db.now, issuer: actor.id, kit: [...a.kit] });
    record(a, 'Выдано · ' + a.num, 'loan', id, r.user);
    notify(r.user, 'Прибор выдан · ' + a.name, 'loan', id);
}
function acceptReturn(id, actual, result, comment) {
    const r = getReq(id), a = getAsset(r.asset);
    ensure(staff() && r.status === issued, 'Приёмка недоступна');
    const diff = result !== ok || r.kit.some(k => !actual.includes(k));
    ensure(!diff || comment.trim(), 'Опишите повреждение или недостачу');
    Object.assign(r, {
        back: db.now, returner: actor.id, actual, result: diff ? inspect : ok, comment, status: closed
    });
    a.state = diff ? inspect : ok;
    if (diff) {
        const w = {
            id: uid('ТО'), asset: a.id, type: 'Проверка', desc: comment, status: todo, source: id, tech: actor.id
        };
        db.works.unshift(w);
        record(a, 'Создана проверка · ' + comment, 'work-order', w.id);
        notifyStaff(a, 'Требуется проверка · ' + a.name, 'work-order', w.id);
    }
    record(a, `${issued} → ${closed} · ${r.result}`, 'loan', id, r.user);
    notify(r.user, 'Возврат принят · ' + r.result, 'loan', id);
}
function used(cell) {
    return db.assets.filter(a => a.cell === cell.id && a.lab === cell.lab && !a.arch).reduce((s, a) => s + a.slots, 0);
}
function cellIssue(c, a) {
    if (!c || !c.enabled || c.lab !== a.lab)
        return 'Место недоступно';
    if (c.kind !== 'Все' && c.kind !== a.category || c.cond !== a.cond)
        return 'Несовместимые условия';
    return used(c) + (a.cell === c.id ? 0 : a.slots) > c.cap ? 'Недостаточно мест' : '';
}
function moveAsset(id, destination, reason) {
    const a = getAsset(id), c = by(db.cells, destination);
    ensure(staff() && !a.arch && !activeLoan(a) && !activeJobs(a).length, 'Перемещение сейчас недоступно');
    ensure(reason.trim() && destination !== a.cell, 'Выберите новое место и укажите основание');
    const problem = cellIssue(c, a);
    ensure(!problem, problem);
    record(a, `Перемещение ${a.cell} → ${c.id} · ${reason}`, 'asset', id);
    a.cell = c.id;
}
function workConflict(a, s, e, tech, except = '') {
    if (!s || !e || s >= e || s < db.now || day(s) !== day(e) || !hours(lab(a.lab), s) || !hours(lab(a.lab), e))
        return 'Выберите будущий интервал в одной смене';
    if (!by(db.users, tech)?.labs.includes(a.lab) || by(db.users, tech).role === 'student')
        return 'Исполнитель недоступен';
    if (db.requests.some(r => r.asset === a.id && [approved, issued].includes(state(r)) && (overlap(s, e, r.start, r.end) || r.status === issued && r.end <= db.now)))
        return 'Прибор занят выдачей или бронью';
    if (db.works.some(w => w.id !== except && [working, planned].includes(w.status) && (w.asset === a.id || w.tech === tech) && (overlap(s, e, w.start, w.end) || w.end <= db.now)))
        return 'Прибор или исполнитель занят обслуживанием';
    return '';
}
function saveWork(id, d, plan) {
    const a = getAsset(d.asset);
    ensure(staff() && !a.arch && d.desc.trim(), 'Укажите причину работы');
    let w = id ? getWork(id) : { id: uid('ТО') };
    ensure(!id || [todo, planned].includes(w.status) && w.asset === a.id, 'Работу нельзя изменить');
    if (plan) {
        const why = workConflict(a, d.start, d.end, d.tech, w.id);
        ensure(!why, why);
    }
    Object.assign(w, d, { status: plan ? planned : todo });
    if (!id)
        db.works.unshift(w);
    if (d.type === 'Дефект')
        a.state = inspect;
    record(a, w.status + ' · ' + w.type, 'work-order', w.id);
    return w.id;
}
function changeWork(id, action, result, summary) {
    const w = getWork(id), a = getAsset(w.asset);
    if (action === working) {
        ensure(w.status === planned && db.now >= w.start && !activeLoan(a), 'Проверьте время начала и фактический возврат прибора');
    }
    else if (action === finished) {
        ensure(w.status === working && summary.trim(), 'Введите заключение');
        a.state = result;
        Object.assign(w, { done: db.now, result, summary });
        if (w.type === 'Плановое ТО' && result === ok)
            a.last = day(db.now);
    }
    else
        ensure([todo, planned].includes(w.status) && summary.trim(), 'Укажите причину отмены');
    w.status = action;
    w.summary = summary;
    record(a, action + ' · ' + w.type + ' ' + summary, 'work-order', id);
}
function storageRecs(a) {
    const c = by(db.cells, a.cell);
    if (!c || a.arch || a.state !== ok || activeLoan(a) || activeJobs(a).length)
        return [];
    const count = db.requests.filter(r => r.asset === a.id && r.status === closed && r.back >= add(db.now, -720) && r.back <= db.now).length;
    return db.cells.filter(b => b.id !== c.id && b.lab === a.lab).map(b => ({
        cell: b.id, why: cellIssue(b, a), gain: 2 * count * (c.dist - b.dist), before: 2 * count * c.dist, after: 2 * count * b.dist, count
    })).sort((x, y) => y.gain - x.gain || x.cell.localeCompare(y.cell));
}
function serviceSlot(a) {
    const techs = db.users.filter(u => u.role === 'tech' && u.labs.includes(a.lab));
    const start = iso(Math.ceil(ms(db.now) / 1800000) * 1800000);
    for (let i = 0; i < 672; i++) {
        const s = add(start, i / 2), e = add(s, a.duration);
        const options = techs.filter(u => !workConflict(a, s, e, u.id));
        if (options.length) {
            const load = u => db.works.filter(w => w.tech === u.id && [planned, working].includes(w.status) && day(w.start) === day(s)).reduce((n, w) => n + ms(w.end) - ms(w.start), 0);
            options.sort((x, y) => load(x) - load(y) || x.id.localeCompare(y.id));
            return { start: s, end: e, tech: options[0].id };
        }
    }
    return null;
}
function recommendations() {
    let rows = [];
    for (const a of db.assets.filter(a => visible(a.lab) && !a.arch)) {
        const options = storageRecs(a), best = options.find(o => !o.why && o.gain >= 50);
        if (best)
            rows.push({
                id: 'S-' + a.id + '-' + a.cell + '-' + best.cell + '-' + best.gain, type: 'Хранение', asset: a.id, title: 'Переместить в ' + best.cell, detail: `${best.before} → ${best.after} м за 30 дней`, best, options, rank: 0
            });
        const due = a.last ? day(add(a.last + 'T00:00', a.freq * 24)) : a.first;
        const defect = a.state !== ok, jobs = activeJobs(a);
        if ((defect || due && due <= day(add(db.now, 168))) && !jobs.some(w => defect || w.type === 'Плановое ТО')) {
            const slot = serviceSlot(a);
            rows.push({
                id: 'M-' + a.id + '-' + (due || a.state) + '-' + (slot?.start || 'none'), type: 'Обслуживание', asset: a.id, title: defect ? 'Проверить состояние' : 'Запланировать ТО', detail: defect ? a.state : 'Срок ТО · ' + fmt(due, false), due, slot, rank: defect ? 1 : due < day(db.now) ? 2 : 3
            });
        }
    }
    rows.sort((x, y) => x.rank - y.rank || (x.best && y.best ? y.best.gain - x.best.gain : (x.due || '').localeCompare(y.due || '')) || x.asset.localeCompare(y.asset));
    const history = db.decisions.filter(d => visible(asset(d.asset).lab));
    return rows.filter(r => !history.some(h => h.id === r.id)).concat(history);
}
