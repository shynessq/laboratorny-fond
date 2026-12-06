'use strict';
function labsPage() {
    return heading('Лаборатории', 'Фонд, места хранения и условия получения.', head() ? btnLink('lab-edit', '+ Создать лабораторию', {}, true) : '') + filterForm(check('arch', 'Показать архивные лаборатории', '1', q.has('arch'))) + `<div class="cards">${db.labs.filter(l => visible(l.id) && (!l.arch || q.has('arch') && staff())).map(l => `<section class="panel labcard">${icon('labs')}<small>${esc(l.room)} · ${l.arch ? 'Архив' : 'Корпус Б'}</small><h2>${esc(l.name)}</h2><p>Свободно на период: ${db.assets.filter(x => x.lab === l.id && !bookingIssue(x, ...startEnd())).length}</p>${btnLink('lab', 'Открыть лабораторию', { id: l.id })}</section>`).join('')}</div>`;
}
function labPage() {
    checkLab(id);
    const l = lab(id);
    ensure(l && (!l.arch || staff()), 'Лаборатория недоступна');
    return heading(l.name, l.room, head() ? btnLink('lab-edit', 'Редактировать', { id }) + btnLink('access', 'Доступ', { lab: id }) : '') + panel('Условия получения', facts([['Пункт выдачи', esc(l.point)], ['Часы работы', esc(l.days.map(d => [
                'вс', 'пн', 'вт', 'ср', 'чт', 'пт', 'сб'
            ][d]).join(', ') + ' · ' + l.open + '–' + l.shut)], ['Правила', esc(l.rules)], ['Заведующий', esc(db.users.filter(u => u.role === 'head' && u.labs.includes(id)).map(u => u.name).join(', '))], ...(staff() ? [['Сотрудники', esc(staffChoices(id).map(v => v[1]).join(', '))]] : [])])) + panel('Оборудование', table(['Прибор', 'Состояние'], db.assets.filter(x => x.lab === id && !x.arch).map(x => [alink(x), badge(x.state)])), a('catalog', 'В каталог →', { lab: id })) + (staff() ? panel('Хранение и обслуживание', btnLink('storage', 'Места хранения', { lab: id }) + btnLink('maintenance', 'Работы', { lab: id })) : '');
}
function labEdit() {
    ensure(head(), 'Требуются права заведующего');
    if (id)
        checkLab(id);
    const l = lab(id) || { days: [1, 2, 3, 4, 5] };
    return heading(id ? 'Редактировать лабораторию' : 'Создать лабораторию') + panel('Паспорт лаборатории', form('lab', input('name', 'Название', l.name, 'text', 'required') + input('room', 'Аудитория', l.room, 'text', 'required') + input('point', 'Пункт выдачи', l.point, 'text', 'required') + input('open', 'Открытие', l.open || '09:00', 'time', 'required') + input('shut', 'Закрытие', l.shut || '17:00', 'time', 'required') + '<h3 class="wide">Рабочие дни</h3>' + [
        'Вс', 'Пн', 'Вт', 'Ср', 'Чт', 'Пт', 'Сб'
    ].map((v, d) => check('days', v, d, l.days.includes(d))).join('') + textarea('rules', 'Правила выдачи', l.rules, true) + '<h3 class="wide">Ответственные лаборанты</h3>' + db.users.filter(u => u.role === 'tech').map(u => check('tech', u.name, u.id, u.labs.includes(id))).join(''), cmd('Сохранить лабораторию') + (id && !l.arch ? button('Архивировать', 'archive', 'btn danger') : '')));
}
function assetEdit() {
    ensure(staff(), 'Требуются права сотрудника');
    const x = id ? getAsset(id) : {}, k = x.lab || q.get('lab') || scope || labChoices()[0]?.[0];
    checkLab(k);
    return heading(id ? 'Редактировать прибор' : 'Добавить прибор', lName(k)) + panel('Инвентарный паспорт', form('asset', select('lab', 'Лаборатория', id ? [[k, lName(k)]] : labChoices(), k) + input('num', 'Инвентарный номер', x.num, 'text', 'required') + input('name', 'Название', x.name, 'text', 'required') + input('model', 'Модель', x.model, 'text', 'required') + input('category', 'Категория', x.category, 'text', 'required') + input('serial', 'Серийный номер', x.serial) + input('purpose', 'Назначение', x.purpose, 'text', 'required') + input('kit', 'Комплект через запятую', x.kit?.join(', '), 'text', 'required') + select('cell', 'Закреплённая ячейка', db.cells.filter(c => c.lab === k && (!id || c.id === x.cell)).map(c => c.id), x.cell) + input('cond', 'Условия хранения', x.cond || 'Сухое помещение', 'text', 'required') + input('slots', 'Число мест', x.slots || 1, 'number', 'min="1" required') + select('state', 'Техническое состояние', [ok, inspect, broken], x.state) + input('last', 'Последнее плановое ТО', x.last, 'date') + input('first', 'Первое ТО по регламенту', x.first, 'date') + input('freq', 'Регламент, дней', x.freq || 30, 'number', 'min="1" required') + input('duration', 'Длительность ТО, часов', x.duration || 2, 'number', 'min=".5" step=".5" required'), cmd('Сохранить прибор') + (id && head() && !x.arch ? button('Архивировать', 'archive', 'btn danger') : '')));
}
function storagePage() {
    ensure(staff(), 'Требуются права сотрудника');
    const rec = q.get('rec'), x = q.get('asset') ? getAsset(q.get('asset')) : null, k = x?.lab || q.get('lab') || scope || labChoices()[0]?.[0];
    checkLab(k);
    const cells = db.cells.filter(c => c.lab === k), sel = by(cells, q.get('cell')) || cells[0], edit = q.get('edit'), c = edit && edit !== 'new' ? by(cells, edit) : null;
    let more = '';
    if (x) {
        more = panel('Переместить ' + x.num, form('move', hidden('asset', x.id) + hidden('rec', rec || '') + select('destination', 'Новая ячейка', cells.filter(c => c.id !== x.cell).map(c => [c.id, c.id + ' · ' + used(c) + '/' + c.cap + (cellIssue(c, x) ? ' · ' + cellIssue(c, x) : '')]), q.get('destination')) + textarea('reason', 'Основание', rec ? 'Рекомендация по сокращению пути' : '', true) + '<div class="wide" id="move-preview"></div>', cmd('Подтвердить перемещение') + btnLink('storage', 'Отмена', { lab: k })));
    }
    if (edit) {
        more += panel(c ? 'Редактировать ячейку' : 'Добавить ячейку', form('cell', hidden('lab', k) + hidden('old', c?.id || '') + input('cell', 'Код ячейки', c?.id, 'text', c ? 'readonly' : 'required') + input('cab', 'Шкаф', c?.cab, 'text', 'required') + input('cap', 'Вместимость', c?.cap || 4, 'number', 'min="1" required') + input('dist', 'Расстояние до стойки, м', c?.dist ?? 6, 'number', 'min="0" required') + input('kind', 'Совместимая категория', c?.kind || 'Все', 'text', 'required') + input('cond', 'Условия', c?.cond || 'Сухое помещение', 'text', 'required') + check('enabled', 'Место доступно', '1', c ? c.enabled : true), cmd('Сохранить ячейку')));
    }
    return heading('Места хранения', lName(k) + ' · ' + loc(k), btnLink('storage', '+ Добавить ячейку', { lab: k, edit: 'new' }, true)) + more + filterForm(select('lab', 'Лаборатория', labChoices(), k)) + panel('Помещения и шкафы', table(['Шкаф / ячейка', 'Занято мест', 'Удалённость', 'Условия'], cells.map(c => [a('storage', `${loc(k)} / ${c.cab} / ${c.id}`, { lab: k, cell: c.id }), `${used(c)} / ${c.cap}`, c.dist + ' м', esc(c.cond)]))) + (sel ? panel('Ячейка ' + sel.id, table(['Закреплённый прибор', 'Положение', 'Действие'], db.assets.filter(x => !x.arch && x.cell === sel.id).map(x => [alink(x), activeLoan(x) ? 'На выдаче' : 'В лаборатории', btnLink('storage', 'Переместить', { asset: x.id })])), a('storage', 'Редактировать', { lab: k, cell: sel.id, edit: sel.id })) : '');
}
function calendarPage() {
    let d = q.get('day') || day(db.now), mode = q.get('mode') || 'Неделя', s = d + 'T00:00', len = mode === 'Неделя' ? 7 : 1, e = add(s, len * 24);
    const rows = [];
    for (const x of db.assets.filter(x => visible(x.lab) && !x.arch && (!q.get('lab') || x.lab === q.get('lab')))) {
        for (const v of schedules(x).filter(b => overlap(s, e, b.s, b.e)))
            rows.push({ s: v.s, row: [alink(x), esc(interval(v.s, v.e)), badge(v.title), v.link] });
    }
    let days = '';
    for (let i = 0; i < len; i++) {
        const t = add(s, i * 24);
        days += a('calendar', fmt(t, false), { day: day(t), mode: 'День', lab: q.get('lab') }, day(t) === day(db.now) ? 'current' : '');
    }
    const pick = db.assets.filter(x => visible(x.lab) && !x.arch && (!q.get('lab') || x.lab === q.get('lab'))).map(x => [x.id, x.num + ' · ' + assetName(x)]);
    return heading('Календарь', 'Выдачи, брони и обслуживание по экземплярам.') + filterForm(input('day', 'Начало периода', d, 'date', 'required') + select('mode', 'Представление', ['Неделя', 'День'], mode) + select('lab', 'Лаборатория', [['', 'Все доступные'], ...labChoices()], q.get('lab'))) + `<div class="actions">${btnLink('calendar', '← Назад', { day: day(add(s, -len * 24)), mode, lab: q.get('lab') })}${btnLink('calendar', 'Сегодня', { mode, lab: q.get('lab') })}${btnLink('calendar', 'Вперёд →', { day: day(e), mode, lab: q.get('lab') })}</div><div class="daystrip">${days}</div>` + panel('Расписание', table(['Экземпляр', 'Период', 'Событие', 'Документ'], rows.sort((a, b) => a.s.localeCompare(b.s)).map(v => v.row))) + panel(staff() ? 'Выбрать время работы' : 'Выбрать период выдачи', form('calendar', select('asset', 'Экземпляр', pick) + dateFields(d === day(db.now) ? db.now : d + 'T10:00', d + 'T12:00'), cmd(staff() ? 'К планированию' : 'Перейти к заявке')));
}
function workTable(ws) {
    return table(['Работа', 'Оборудование', 'Исполнитель', 'Период', 'Статус'], ws.map(w => [a('work-order', w.type + ' · ' + w.id, { id: w.id }, 'strong'), alink(asset(w.asset)), esc(person(w.tech)), w.start ? esc(interval(w.start, w.end)) : 'Требует планирования', badge(w.status)]));
}
function maintenancePage() {
    ensure(staff(), 'Требуются права сотрудника');
    let ws = db.works.filter(w => visible(asset(w.asset).lab) && (!q.get('lab') || asset(w.asset).lab === q.get('lab')) && (!q.get('filter') || w.status === q.get('filter')) && (!q.get('type') || w.type === q.get('type')));
    return heading('Обслуживание', 'Дефекты, проверки и плановые работы.', btnLink('work-order', '+ Создать работу', {}, true)) + filterForm(select('filter', 'Статус', [
        ['', 'Все статусы'], todo, planned, working, finished, 'Отменено'
    ], q.get('filter')) + select('type', 'Тип', [['', 'Все типы'], 'Плановое ТО', 'Проверка', 'Дефект'], q.get('type')) + select('lab', 'Лаборатория', [['', 'Все доступные'], ...labChoices()], q.get('lab'))) + panel('Работы · ' + ws.length, workTable(ws)) + panel('Предстоящие ТО', recTable(recommendations().filter(r => r.type === 'Обслуживание' && !r.status)));
}
function workPage() {
    ensure(staff(), 'Требуются права сотрудника');
    const w = id ? getWork(id) : {}, x = getAsset(w.asset || q.get('asset') || assetChoices()[0]?.[0]);
    const workers = staffChoices(x.lab), [s, e] = startEnd();
    let content = '';
    if (!id || [planned, todo].includes(w.status))
        content = form('work', hidden('rec', q.get('rec') || '') + select('asset', 'Оборудование', id ? [[x.id, x.num]] : assetChoices(), x.id) + select('type', 'Тип работы', ['Плановое ТО', 'Проверка', 'Дефект'], w.type || q.get('type')) + select('tech', 'Исполнитель', workers, w.tech || q.get('tech') || workers.find(v => by(db.users, v[0]).role === 'tech')?.[0]) + dateFields(w.start || s, w.end || e) + textarea('desc', 'Причина', w.desc || q.get('desc') || '', true), cmd('Запланировать', 'plan') + (!q.has('rec') ? cmd('К планированию', 'todo', '') : '') + btnLink('maintenance', 'Отмена'));
    if (id && w.status === planned)
        content += button('Начать работу', 'start-work', 'btn primary');
    if (id && [planned, todo].includes(w.status))
        content += button('Отменить работу', 'reason', 'btn', 'data-kind="cancelwork"');
    if (w.status === working)
        content = form('finish-work', select('result', 'Состояние после работ', [ok, broken], ok) + textarea('summary', 'Заключение', '', true), cmd('Завершить работу'));
    if (w.status === finished && w.result !== ok)
        content += btnLink('work-order', 'Повторная работа', { asset: x.id, type: 'Проверка' });
    return heading(w.id ? w.type + ' · ' + id : 'Новая работа', assetName(x) + ' · ' + x.num) + panel(w.id ? 'Сведения о работе' : 'Планирование', (w.id ? facts([
        ['Статус', badge(w.status)], ['Оборудование', alink(x)], ['Исполнитель', esc(person(w.tech))], ['Причина', esc(w.desc)], ['Источник', w.source ? btnLink('loan', 'Выдача ' + w.source, { id: w.source }) : 'Сотрудник'], ['Результат', esc(w.summary || '—')]
    ]) : '') + content) + panel('Действующие заявки и брони по прибору', requestTable(reservations(x)));
}
function recTable(rs) {
    return table(['Решение', 'Оборудование', 'Основание', 'Статус'], rs.map(r => [a('recommendation', r.title, { id: r.id }, 'strong'), alink(asset(r.asset)), esc(r.detail), badge(r.status || 'Новая')]));
}
function recsPage() {
    ensure(staff(), 'Требуются права сотрудника');
    const rs = recommendations().filter(r => (!q.get('type') || q.get('type') === r.type) && (!q.get('filter') || (r.status || 'Новая') === q.get('filter')));
    return heading('Рекомендации', 'Расчёт по текущему состоянию фонда.', button('Пересчитать', 'recalc')) + filterForm(select('type', 'Алгоритм', [['', 'Все'], 'Хранение', 'Обслуживание'], q.get('type')) + select('filter', 'Статус', [['', 'Все'], 'Новая', 'Выполнена', 'Отклонена'], q.get('filter'))) + panel('Предложения и решения', recTable(rs));
}
function recPage() {
    ensure(staff(), 'Требуются права сотрудника');
    const r = recommendations().find(r => r.id === id);
    if (!r)
        return heading('Расчёт устарел') + panel('Исходные условия изменились', btnLink('recommendations', 'Пересчитать предложения'));
    const x = getAsset(r.asset), store = r.type === 'Хранение';
    let body;
    if (store)
        body = facts([['Завершённые выдачи за 30 дней', r.best.count], ['Расчётный путь', esc(r.detail)], ['Ожидаемая экономия', r.best.gain + ' м'], ['Мест после перемещения', (used(by(db.cells, r.best.cell)) + (x.cell === r.best.cell ? 0 : x.slots)) + ' / ' + by(db.cells, r.best.cell).cap]]) + table(['Вариант', 'Экономия', 'Условия'], r.options.map(v => [esc(v.cell), v.gain + ' м', esc(v.why || 'Подходит')]));
    else
        body = facts([['Основание', esc(r.detail)], ['Длительность', x.duration + ' ч'], ['Предложенное окно', r.slot ? esc(interval(r.slot.start, r.slot.end)) : 'Нет свободного окна за 14 дней'], ['Исполнитель', esc(person(r.slot?.tech))], ['Задержка', r.slot && r.due ? Math.max(0, Math.round((ms(day(r.slot.end) + 'T00:00') - ms(r.due + 'T00:00')) / 86400000)) + ' дн.' : '—']]) + table(['Ограничение', 'Интервал'], [...schedules(x).map(v => [esc(v.title), esc(interval(v.s, v.e))]), ...db.works.filter(w => r.slot && w.tech === r.slot.tech && w.start && day(w.start) === day(r.slot.start) && [planned, working].includes(w.status)).map(w => ['Занят исполнитель · ' + esc(person(w.tech)), esc(interval(w.start, w.end))])]);
    let actions = '';
    if (head() && !r.status) {
        actions = (store ? btnLink('storage', 'Подготовить перемещение', { asset: x.id, destination: r.best.cell, rec: id }, true) : r.slot ? btnLink('work-order', 'Подготовить план', {
            asset: x.id, ...r.slot, desc: r.title, rec: id, type: x.state === ok ? 'Плановое ТО' : 'Проверка'
        }, true) : '') + button('Отклонить', 'reason', 'btn', 'data-kind="rejectrec"');
    }
    return heading(r.title, r.type + ' · Правило 1.0 · ' + fmt(r.time || db.now)) + panel(assetName(x) + ' · ' + x.num, body + `<div class="actions">${actions}${r.status ? badge(r.status) + ' ' + esc(r.reason || '') + (r.link ? btnLink(r.page, 'Связанная операция', { id: r.link }) : '') : ''}</div>`);
}
