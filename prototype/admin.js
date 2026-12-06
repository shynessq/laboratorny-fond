'use strict';
function accessPage() {
    ensure(head(), 'Требуются права заведующего');
    const k = q.get('lab') || scope || actor.labs[0];
    checkLab(k);
    return heading('Управление доступом', 'Прикрепление пользователей к лаборатории.') + filterForm(select('lab', 'Лаборатория', labChoices(), k)) + panel(lName(k), table(['Пользователь', 'Роль', 'Доступ', 'Действие'], db.users.map(u => [esc(u.name), esc(roles[u.role]), badge(u.labs.includes(k) ? 'Назначен' : 'Без доступа'), button(u.labs.includes(k) ? 'Отозвать' : 'Назначить', 'access', 'btn', `data-user="${u.id}" data-lab="${k}"`)])));
}
function setAccess(user, k, on) {
    ensure(head(), 'Требуются права заведующего');
    checkLab(k);
    const u = by(db.users, user);
    ensure(u, 'Пользователь не найден');
    if (!on) {
        ensure(u.role !== 'head' || db.users.some(v => v !== u && v.role === 'head' && v.labs.includes(k)), 'Сохраните последнего заведующего');
        ensure(!db.requests.some(r => asset(r.asset).lab === k && [approved, pending, issued].includes(state(r)) && r.user === user) && !db.works.some(w => asset(w.asset).lab === k && w.tech === user && [planned, working, todo].includes(w.status)), 'Сначала завершите заявки и выдачи или переназначьте открытые работы');
    }
    u.labs = on ? [...new Set([...u.labs, k])] : u.labs.filter(v => v !== k);
    record(lab(k), `${u.name} · ${on ? 'Доступ предоставлен' : 'Доступ отозван'}`, 'lab', k);
}
function journalPage() {
    ensure(staff(), 'Требуются права сотрудника');
    const query = norm(q.get('search') || '');
    const ev = db.events.filter(e => visible(e.lab) && (!q.get('date') || day(e.time) === q.get('date')) && (!q.get('who') || e.who === q.get('who')) && norm(e.text + ' ' + e.asset + ' ' + e.obj).includes(query)).sort((a, b) => b.time.localeCompare(a.time));
    return heading('Журнал событий', 'История операций в доступных лабораториях.') + filterForm(input('search', 'Объект или действие', query, 'search') + input('date', 'Дата', q.get('date'), 'date') + select('who', 'Автор', [['', 'Все'], ...db.users.filter(u => u.labs.some(visible)).map(u => [u.id, u.name])], q.get('who'))) + panel('События · ' + ev.length, timeline(ev));
}
function notesPage() {
    const ns = db.notes.filter(n => n.user === actor.id).sort((a, b) => b.time.localeCompare(a.time));
    return heading('Уведомления', 'Изменения по вашим операциям.') + ['Новые', 'Прочитанные'].map((g, i) => panel(g, table(['Время', 'Событие', 'Действие'], ns.filter(n => !!n.read === !!i).map(n => [esc(fmt(n.time)), esc(n.text), button('Открыть', 'note', 'btn', `data-id="${esc(n.id)}"`)])))).join('');
}
function workHours(l, s, e) {
    if (!s || s >= e)
        return 0;
    let total = 0;
    for (let t = day(s) + 'T00:00'; t < e; t = add(t, 24)) {
        if (l.days.includes(weekday(t)))
            total += Math.max(0, Math.min(ms(e), ms(day(t) + 'T' + l.shut)) - Math.max(ms(s), ms(day(t) + 'T' + l.open)));
    }
    return total / 3600000;
}
function reportData() {
    const s = (q.get('from') || day(db.now).slice(0, 8) + '01') + 'T00:00', requestedEnd = add((q.get('to') || day(db.now)) + 'T00:00', 24), e = requestedEnd < db.now ? requestedEnd : db.now;
    const k = q.get('lab'), xs = db.assets.filter(x => visible(x.lab) && (!k || x.lab === k)), ids = new Set(xs.map(x => x.id)), works = db.works.filter(w => ids.has(w.asset) && w.status === finished && w.type === 'Плановое ТО' && w.result === ok && w.done >= s && w.done < requestedEnd && w.done <= db.now);
    const hours = (x, start, end) => workHours(lab(x.lab), start > s ? start : s, end < e ? end : e);
    let capacity = 0, usedHours = 0;
    for (const x of xs) {
        capacity += hours(x, x.created, x.archAt || e);
        for (const r of db.requests.filter(r => r.asset === x.id && r.out))
            usedHours += hours(x, r.out, r.back || e);
    }
    return {
        s, e, works, capacity, usedHours, xs, loans: db.requests.filter(r => ids.has(r.asset) && r.out && overlap(s, e, r.out, r.back || db.now))
    };
}
function reportsPage() {
    ensure(head(), 'Требуются права заведующего');
    const d = reportData(), tab = q.get('tab') || 'Завершённые ТО', par = Object.fromEntries(q), late = mine().filter(r => r.status === issued && r.end < db.now && (!q.get('lab') || asset(r.asset).lab === q.get('lab')));
    return heading('Отчёты', 'Загрузка приборов и обслуживание фонда.', button('Скачать строки CSV', 'csv')) + filterForm(input('from', 'С даты', day(d.s), 'date', 'required') + input('to', 'По дату', q.get('to') || day(db.now), 'date', 'required') + select('lab', 'Лаборатория', [['', 'Все доступные'], ...labChoices()], q.get('lab'))) + metrics([['reports', { ...par, tab: 'Выдачи' }, d.capacity ? Math.round(d.usedHours / d.capacity * 100) + '%' : '—', 'Загрузка фонда', 'reports'], ['reports', { ...par, tab: 'Завершённые ТО' }, d.works.length, 'Завершённые ТО', 'maintenance'], ['reports', { ...par, tab: 'Просрочено сейчас' }, late.length, 'Просрочено сейчас', 'loans']]) + panel('Загрузка по неделям', weekChart(d)) + panel('Исходные строки', tabs('reports', ['Завершённые ТО', 'Выдачи', 'Просрочено сейчас'], tab, 'tab', par) + (tab === 'Завершённые ТО' ? workTable(d.works) : loanTable(tab === 'Выдачи' ? d.loans : late)));
}
function weekChart(d) {
    const rows = [];
    for (let t = d.s; t < d.e; t = add(t, 168)) {
        const end = add(t, 168) < d.e ? add(t, 168) : d.e;
        let sum = 0;
        for (const r of d.loans)
            sum += workHours(lab(asset(r.asset).lab), r.out > t ? r.out : t, (r.back || d.e) < end ? (r.back || d.e) : end);
        rows.push([t, sum]);
    }
    return `<p>${d.usedHours.toFixed(1)} ч выдачи / ${d.capacity.toFixed(1)} рабочих приборо-часов</p>` + table(['С начала недели периода', 'Часы выдачи'], rows.map(([t, h]) => [esc(fmt(t, false)), `<meter value="${h}" max="${Math.max(1, ...rows.map(v => v[1]))}"></meter> ${h.toFixed(1)} ч`]));
}
function archive() {
    ensure(head(), 'Требуются права заведующего');
    const xs = page === 'asset-edit' ? [getAsset(id)] : db.assets.filter(x => x.lab === id && !x.arch);
    if (page === 'lab-edit') {
        checkLab(id);
        ensure(!xs.length, 'Сначала архивируйте активные приборы: ' + xs.map(x => x.num).join(', '));
        lab(id).arch = true;
        record(lab(id), 'Лаборатория архивирована', 'lab', id);
    }
    else {
        const x = xs[0], deps = [...reservations(x), ...activeJobs(x), ...db.requests.filter(r => r.asset === id && r.status === draft)];
        ensure(!deps.length, 'Открытые записи: ' + deps.map(v => v.id).join(', '));
        x.arch = true;
        x.archAt = db.now;
        record(x, 'Прибор архивирован', 'asset', id);
    }
}
function saveAsset(d) {
    ensure(staff(), 'Требуются права сотрудника');
    checkLab(d.lab);
    ensure(!lab(d.lab).arch, 'Лаборатория в архиве');
    const old = id ? getAsset(id) : null;
    ensure(!old || old.lab === d.lab && old.cell === d.cell, 'Для смены места используйте перемещение');
    ensure(!db.assets.some(x => x.id !== id && norm(x.num) === norm(d.num)), 'Инвентарный номер уже используется');
    const x = {
        ...old, ...d, id: id || uid('EQ'), num: d.num.trim(), kit: [...new Set(d.kit.split(',').map(s => s.trim()).filter(Boolean))], slots: +d.slots, freq: +d.freq, duration: +d.duration, created: old?.created || db.now, arch: old?.arch || false
    };
    ensure(x.kit.length && x.slots > 0 && x.freq > 0 && x.duration > 0, 'Заполните комплект и регламент');
    const c = by(db.cells, x.cell);
    ensure(c && c.lab === x.lab && c.enabled && c.cond === x.cond && (c.kind === 'Все' || c.kind === x.category) && used(c) - (old && !old.arch ? old.slots : 0) + x.slots <= c.cap, 'Ячейка отсутствует, несовместима или заполнена');
    if (old)
        Object.assign(old, x);
    else
        db.assets.push(x);
    record(x, (id ? 'Обновлён паспорт' : 'Добавлен прибор') + ' · ' + x.num, 'asset', x.id);
    return x.id;
}
function saveLab(d, fd) {
    ensure(head(), 'Требуются права заведующего');
    if (id)
        checkLab(id);
    ensure(!db.labs.some(l => l.id !== id && norm(l.name) === norm(d.name)), 'Название уже используется');
    let days = fd.getAll('days').map(Number);
    ensure(days.length && d.open < d.shut, 'Проверьте дни и часы работы');
    const l = id ? lab(id) : { id: uid('Л'), arch: false };
    Object.assign(l, {
        name: d.name.trim(), room: d.room.trim(), point: d.point, open: d.open, shut: d.shut, days, rules: d.rules
    });
    if (!id) {
        db.labs.push(l);
        actor.labs.push(l.id);
    }
    for (const u of db.users.filter(u => u.role === 'tech')) {
        const on = fd.getAll('tech').includes(u.id);
        if (on !== u.labs.includes(l.id))
            setAccess(u.id, l.id, on);
    }
    record(l, 'Сохранён паспорт · ' + l.name, 'lab', l.id);
    const conflicts = db.requests.filter(r => asset(r.asset).lab === l.id && state(r) === approved && (!hours(l, r.start) || !hours(l, r.end)));
    for (const r of conflicts)
        notify(actor.id, 'Новые часы затрагивают бронь ' + r.id, 'request', r.id);
    return l.id;
}
function saveCell(d) {
    ensure(staff(), 'Требуются права сотрудника');
    checkLab(d.lab);
    let c = d.old ? by(db.cells, d.old) : null;
    ensure(!c || c.lab === d.lab, 'Ячейка недоступна');
    ensure(c || !by(db.cells, d.cell.trim()), 'Код ячейки уже используется');
    const target = {
        id: d.cell.trim(), lab: d.lab, cab: d.cab, cap: +d.cap, dist: +d.dist, kind: d.kind, cond: d.cond, enabled: !!d.enabled
    };
    ensure(!c || used(c) <= target.cap, 'Вместимость меньше закреплённого объёма');
    if (c) {
        ensure(!db.assets.some(x => !x.arch && x.cell === c.id && (x.cond !== target.cond || target.kind !== 'Все' && x.category !== target.kind)), 'Параметры несовместимы с закреплённым оборудованием');
        Object.assign(c, target);
    }
    else
        db.cells.push(target);
    record(lab(d.lab), 'Сохранена ячейка ' + target.id, 'storage', '');
    return target.id;
}
