'use strict';
const pages = {
    home, catalog, asset: assetPage, 'asset-edit': assetEdit, labs: labsPage, lab: labPage, 'lab-edit': labEdit, storage: storagePage, calendar: calendarPage, 'request-edit': requestEdit, requests: requestsPage, request: requestPage, loans: loansPage, loan: loanPage, maintenance: maintenancePage, 'work-order': workPage, recommendations: recsPage, recommendation: recPage, reports: reportsPage, access: accessPage, journal: journalPage, notifications: notesPage
};
function render() {
    readRoute();
    dirty = false;
    try {
        refresh();
    }
    catch (e) {
        app.innerHTML = heading('Не удалось открыть хранилище', e.message) + empty('Разрешите сохранение данных для этого адреса и обновите страницу.');
        return;
    }
    if (!actor && page !== 'index') {
        go('index');
        return;
    }
    document.title = (titleMap[page] || 'Страница') + ' · Лабораторный фонд';
    try {
        if (page === 'index')
            app.innerHTML = login();
        else {
            ensure(pages[page], 'Страница не найдена');
            app.innerHTML = shell(pages[page]());
        }
    }
    catch (e) {
        app.innerHTML = shell(heading('Страница недоступна', e.message) + btnLink('home', 'На рабочий стол', {}, true));
    }
    if (page !== 'index') {
        const nav = document.createElement('nav');
        nav.className = 'mobile-dock';
        nav.setAttribute('aria-label', 'Быстрая навигация');
        const shortcuts = staff() ? ['home', 'requests', 'loans'] : ['catalog', 'requests', 'loans'];
        nav.innerHTML = shortcuts.map(p => `<a href="${url(p)}" class="${(navParent[page] || page) === p ? 'selected' : ''}">${icon(p)}${({ home: 'Главная', catalog: 'Поиск', requests: 'Заявки', loans: 'Выдачи' })[p]}</a>`).join('') + '<button data-action="menu">' + icon('journal') + 'Ещё</button>';
        app.appendChild(nav);
    }
    if (page === 'catalog' && window.matchMedia('(max-width:620px)').matches) {
        const fields = app.querySelector('.filters .fields');
        if (fields) {
            const advanced = document.createElement('details');
            advanced.className = 'filter-details';
            const [start, end] = startEnd();
            advanced.innerHTML = '<summary>' + esc(interval(start, end)) + ' · Фильтры</summary><div class="fields"></div>';
            const rest = advanced.querySelector('.fields');
            for (const field of Array.from(fields.children).slice(1))
                rest.appendChild(field);
            fields.appendChild(advanced);
        }
    }
    if (page === 'home' && staff()) {
        const ready = mine().filter(r => state(r) === approved && r.start <= db.now && r.end > db.now);
        const defects = db.works.filter(w => visible(asset(w.asset).lab) && w.status === todo);
        app.querySelector('main').insertAdjacentHTML('beforeend', panel('К выдаче сейчас · ' + ready.length, requestTable(ready)) + panel('Проверить дефекты · ' + defects.length, workTable(defects)));
    }
    if (page === 'lab' && head() && allowed(id)) {
        const current = lab(id);
        const conflicts = mine().filter(r => asset(r.asset).lab === id && state(r) === approved && (!hours(current, r.start) || !hours(current, r.end)));
        if (conflicts.length)
            app.querySelector('main').insertAdjacentHTML('beforeend', panel('Брони вне новых часов выдачи', requestTable(conflicts)));
    }
    updatePreview();
    drawWave();
    const message = sessionStorage.getItem('labfond.toast');
    if (message) {
        toast(message);
        sessionStorage.removeItem('labfond.toast');
    }
    window.scrollTo(0, 0);
}
function updatePreview() {
    const f = document.querySelector('[data-form="request"]');
    if (f) {
        const d = Object.fromEntries(new FormData(f)), x = getAsset(d.asset), issue = bookingIssue(x, d.start, d.end);
        document.querySelector('#availability').innerHTML = issue ? altList(x, d.start, d.end, issue) : badge('Доступен') + ' · ' + esc(lab(x.lab).point);
    }
    const m = document.querySelector('[data-form="move"]');
    if (m) {
        const x = getAsset(m.elements.asset.value), c = by(db.cells, m.elements.destination.value), old = by(db.cells, x.cell);
        document.querySelector('#move-preview').textContent = c ? `${old.id}: ${used(old)} → ${used(old) - x.slots} мест · ${c.id}: ${used(c)} → ${used(c) + x.slots} из ${c.cap}` : 'Доступных ячеек нет';
    }
}
function profile() {
    dialog('Демо-профиль', `${av(actor)} <strong>${esc(actor.name)}</strong> · ${roles[actor.role]}<p class="muted">Демо-время · ${fmt(db.now)} МСК</p><div class="actions">${button('+1 час', 'hour')}${button('Следующий рабочий день', 'day')}</div><hr><div class="actions">${button('Сменить пользователя', 'switch', 'btn primary')}${button('Сбросить демоданные', 'reset', 'btn danger')}</div>`);
}
function closeDialogs() {
    document.querySelectorAll('dialog[open]').forEach(d => d.close());
}
function proposal(key) {
    if (!key)
        return null;
    ensure(head(), 'Решение принимает заведующий');
    let r = recommendations().find(r => r.id === key && !r.status);
    ensure(r, 'Расчёт устарел. Откройте рекомендации заново.');
    return r;
}
function storeDecision(r, status, page, link, reason = '') {
    if (r) {
        db.decisions.unshift({
            ...r, status, time: db.now, page, link, reason
        });
        record(asset(r.asset), 'Рекомендация · ' + status, 'recommendation', r.id);
    }
}
function changeClock(action) {
    const old = db.now;
    if (action === 'hour')
        db.now = add(old, 1);
    else {
        let t = add(day(old) + 'T10:00', 24);
        while ([0, 6].includes(weekday(t)))
            t = add(t, 24);
        db.now = t;
    }
    for (const r of db.requests.filter(r => r.status === issued)) {
        if (old < r.end && r.end <= db.now) {
            notify(r.user, 'Наступил срок возврата · ' + asset(r.asset).name, 'loan', r.id);
            notifyStaff(asset(r.asset), 'Ожидается возврат · ' + asset(r.asset).num, 'loan', r.id);
        }
    }
}
function structuredError(err, f) {
    const msg = err.message || 'Не удалось выполнить операцию';
    if (!f) {
        dialog('Действие недоступно', `<p>${esc(msg)}</p>${button('Понятно', 'dismiss')}`);
        return;
    }
    f.querySelectorAll('[aria-invalid]').forEach(field => {
        field.removeAttribute('aria-invalid');
        field.removeAttribute('aria-describedby');
    });
    const n = f.querySelector('.error');
    n.textContent = msg;
    n.id = 'form-error-' + f.dataset.form;
    const names = [
        [/ентарный номер уже/, 'num'], [/Конец|границы периода/, 'end'], [/учебную цель/, 'goal'], [/Опишите повреждение/, 'comment'], [/Введите заключение/, 'summary'], [/Начало уже прошло/, 'start'], [/код ячейки/i, 'cell'], [/Название уже/, 'name']
    ];
    const match = names.find(([rule]) => rule.test(msg));
    const field = match && f.elements.namedItem(match[1]);
    if (field) {
        field.setAttribute('aria-invalid', 'true');
        field.setAttribute('aria-describedby', n.id);
        field.focus();
    }
    else {
        n.tabIndex = -1;
        n.focus();
    }
}
function csv() {
    let tableEl = document.querySelector('main .panel:last-of-type table');
    let rows = tableEl ? Array.from(tableEl.rows, row => Array.from(row.cells, c => c.innerText.trim())) : [];
    const value = '\uFEFF' + rows.map(row => row.map(v => '"' + (/^[=+\-@]/.test(v) ? "'" : '') + v.replace(/"/g, '""') + '"').join(';')).join('\r\n');
    const href = URL.createObjectURL(new Blob([value], { type: 'text/csv;charset=utf-8' }));
    let link = document.createElement('a');
    link.href = href;
    link.download = page + '-' + day(db.now) + '.csv';
    link.click();
    setTimeout(() => URL.revokeObjectURL(href), 5000);
}
document.addEventListener('click', ev => {
    const b = ev.target.closest('[data-action]');
    if (!b)
        return;
    const action = b.dataset.action;
    try {
        if (action === 'login') {
            ensure(by(db.users, b.dataset.id), 'Неизвестный профиль');
            sessionStorage.setItem(SESSION, b.dataset.id);
            sessionStorage.removeItem('labfond.scope');
            go('home');
        }
        if (action === 'profile')
            profile();
        if (action === 'dismiss')
            b.closest('dialog')?.close();
        if (action === 'menu')
            document.querySelector('.sidebar').classList.toggle('open');
        if (action === 'switch') {
            if (dirty && !confirm('Выйти без сохранения изменений?'))
                return;
            sessionStorage.removeItem(SESSION);
            sessionStorage.removeItem('labfond.scope');
            closeDialogs();
            go('index');
        }
        if (action === 'reset') {
            if (!confirm('Восстановить начальные данные и удалить изменения в демонстрации?'))
                return;
            localStorage.setItem(KEY, JSON.stringify(seed()));
            sessionStorage.removeItem(SESSION);
            sessionStorage.removeItem('labfond.scope');
            closeDialogs();
            go('index');
        }
        if (['hour', 'day'].includes(action)) {
            ensure(!dirty, 'Сохраните форму перед переводом часов');
            transact(() => changeClock(action));
            closeDialogs();
            render();
            toast('Демо-время обновлено');
        }
        if (action === 'approve') {
            transact(() => decide(id, approved, ''));
            render();
            toast('Заявка согласована');
        }
        if (action === 'reason') {
            const kind = b.dataset.kind;
            if (kind === 'withdraw') {
                if (confirm('Отозвать заявку ' + id + '?')) {
                    transact(() => decide(id, withdrawn, ''));
                    render();
                }
                return;
            }
            dialog(({ reject: 'Отклонить заявку', cancel: 'Отменить согласование', rejectrec: 'Отклонить рекомендацию', cancelwork: 'Отменить работу' })[kind], form('reason', hidden('kind', kind) + textarea('reason', ['reject', 'cancel'].includes(kind) ? 'Причина для студента' : 'Причина решения', '', true), cmd('Подтвердить решение')));
        }
        if (action === 'alternative') {
            const f = document.querySelector('[data-form="request"]');
            if (f) {
                f.elements.asset.value = b.dataset.asset;
                f.elements.start.value = b.dataset.start;
                f.elements.end.value = b.dataset.end;
                dirty = true;
                updatePreview();
            }
            else
                go('request-edit', { asset: b.dataset.asset, start: b.dataset.start, end: b.dataset.end });
        }
        if (action === 'start-work') {
            transact(() => changeWork(id, working, '', ''));
            render();
            toast('Работа начата');
        }
        if (action === 'recalc') {
            render();
            toast('Рекомендации рассчитаны по текущим данным');
        }
        if (action === 'access') {
            if (!confirm('Изменить доступ пользователя ' + person(b.dataset.user) + ' к лаборатории ' + loc(b.dataset.lab) + '?'))
                return;
            transact(() => setAccess(b.dataset.user, b.dataset.lab, !by(db.users, b.dataset.user).labs.includes(b.dataset.lab)));
            render();
            toast('Доступ обновлён');
        }
        if (action === 'archive') {
            if (!confirm('Архивировать этот объект? Он будет скрыт из активного фонда.'))
                return;
            transact(archive);
            next(page === 'asset-edit' ? 'asset' : 'lab', { id }, 'Объект архивирован');
        }
        if (action === 'csv')
            csv();
        if (action === 'note') {
            const n = transact(() => {
                const n = by(db.notes, b.dataset.id);
                ensure(n?.user === actor.id, 'Уведомление недоступно');
                n.read = true;
                return n;
            });
            go(n.page, { id: n.obj });
        }
    }
    catch (e) {
        structuredError(e, b.closest('form'));
    }
});
document.addEventListener('submit', ev => {
    const f = ev.target.closest('form[data-form]');
    if (!f)
        return;
    ev.preventDefault();
    const type = f.dataset.form, fd = new FormData(f), d = Object.fromEntries(fd), command = ev.submitter?.value;
    try {
        if (type === 'filter') {
            if (d.start && d.end)
                ensure(d.end > d.start, 'Конец должен быть позже начала');
            if (d.from && d.to)
                ensure(d.from <= d.to, 'Проверьте границы периода');
            go(page, d);
            return;
        }
        if (type === 'calendar') {
            ensure(d.end > d.start, 'Проверьте период');
            go(staff() ? 'work-order' : 'request-edit', d);
            return;
        }
        if (type === 'request') {
            const key = transact(() => saveRequest(id, { asset: d.asset, start: d.start, end: d.end, goal: d.goal }, command !== 'draft'));
            next('request', { id: key }, command === 'draft' ? 'Черновик сохранён' : 'Заявка отправлена лаборанту');
        }
        if (type === 'issue') {
            transact(() => issueAsset(id, d.number, fd.getAll('kit'), d.recipient));
            next('loan', { id }, 'Прибор выдан');
        }
        if (type === 'return') {
            transact(() => acceptReturn(id, fd.getAll('actual'), d.result, d.comment));
            next('loan', { id }, 'Возврат принят');
        }
        if (type === 'report-defect') {
            transact(() => {
                const r = getReq(id);
                ensure(!staff() && r.status === issued && d.desc.trim(), 'Сообщение недоступно');
                const x = getAsset(r.asset), w = {
                    id: uid('ТО'), asset: x.id, type: 'Сообщение о дефекте', desc: d.desc, status: todo, source: r.id
                };
                db.works.unshift(w);
                record(x, 'Сообщение о проблеме · ' + d.desc, 'loan', id, r.user);
                notifyStaff(x, 'Получено сообщение о дефекте', 'work-order', w.id);
            });
            next('loan', { id }, 'Сообщение передано сотруднику');
        }
        if (type === 'reason') {
            transact(() => {
                if (d.kind === 'rejectrec') {
                    const r = proposal(id);
                    storeDecision(r, 'Отклонена', '', '', d.reason);
                }
                else if (d.kind === 'cancelwork')
                    changeWork(id, 'Отменено', '', d.reason);
                else
                    decide(id, d.kind === 'reject' ? rejected : cancelled, d.reason);
            });
            closeDialogs();
            next(page, { id }, 'Решение сохранено');
        }
        if (type === 'asset') {
            const key = transact(() => saveAsset(d));
            next('asset', { id: key }, 'Паспорт сохранён');
        }
        if (type === 'lab') {
            const key = transact(() => saveLab(d, fd));
            next('lab', { id: key }, 'Лаборатория сохранена');
        }
        if (type === 'cell') {
            const cell = transact(() => saveCell(d));
            next('storage', { lab: d.lab, cell }, 'Ячейка сохранена');
        }
        if (type === 'move') {
            transact(() => {
                const r = proposal(d.rec);
                ensure(!r || r.asset === d.asset && r.best.cell === d.destination, 'Выберите рекомендованную ячейку');
                moveAsset(d.asset, d.destination, d.reason);
                storeDecision(r, 'Выполнена', 'asset', d.asset);
            });
            next('asset', { id: d.asset }, 'Прибор перемещён');
        }
        if (type === 'work') {
            const key = transact(() => {
                const r = proposal(d.rec);
                ensure(!r || r.asset === d.asset && command === 'plan' && d.start === r.slot.start && d.end === r.slot.end && d.tech === r.slot.tech, 'Для другого окна создайте самостоятельную работу');
                const key = saveWork(id, {
                    asset: d.asset, type: d.type, desc: d.desc, start: d.start, end: d.end, tech: d.tech
                }, command === 'plan');
                storeDecision(r, 'Выполнена', 'work-order', key);
                return key;
            });
            next('work-order', { id: key }, 'Работа сохранена');
        }
        if (type === 'finish-work') {
            transact(() => changeWork(id, finished, d.result, d.summary));
            next('work-order', { id }, 'Работа завершена');
        }
    }
    catch (e) {
        structuredError(e, f);
        updatePreview();
    }
});
document.addEventListener('change', ev => {
    const el = ev.target;
    if (el.id === 'scope') {
        sessionStorage.setItem('labfond.scope', el.value);
        go(navParent[page] || page);
        return;
    }
    const f = el.closest('form');
    if (!f)
        return;
    if (f.dataset.form === 'request')
        updatePreview();
    if (f.dataset.form === 'move')
        updatePreview();
    if (f.dataset.form === 'asset' && el.name === 'lab' && !id) {
        f.elements.cell.innerHTML = opts(db.cells.filter(c => c.lab === el.value).map(c => c.id));
    }
    if (f.dataset.form === 'work' && el.name === 'asset') {
        f.elements.tech.innerHTML = opts(staffChoices(asset(el.value).lab));
    }
});
document.addEventListener('input', ev => {
    if (ev.target.closest('form:not([data-form="filter"])'))
        dirty = true;
});
window.addEventListener('beforeunload', ev => {
    if (dirty) {
        ev.preventDefault();
        ev.returnValue = '';
    }
});
if (direct) {
    document.addEventListener('click', ev => {
        const link = ev.target.closest('a[href^="#/"]');
        if (link && dirty) {
            if (!confirm('Выйти без сохранения изменений?'))
                ev.preventDefault();
            else
                dirty = false;
        }
    });
    window.addEventListener('hashchange', () => {
        closeDialogs();
        render();
    });
}
window.addEventListener('pageshow', ev => {
    if (ev.persisted)
        render();
});
window.addEventListener('resize', drawWave);
render();
