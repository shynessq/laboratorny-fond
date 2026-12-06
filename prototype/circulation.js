'use strict';
function metrics(items) {
    return `<div class="metrics">${items.map(([p, params, n, label, ic]) => `<a href="${url(p, params)}"><span>${icon(ic || p)}${esc(label)}</span><strong>${esc(n)}</strong><i>↗</i></a>`).join('')}</div>`;
}
function requestTable(rs) {
    return table(['Заявка', 'Оборудование', staff() ? 'Получатель' : 'Лаборатория', 'Период', 'Статус'], rs.map(r => [a('request', r.id, { id: r.id }, 'strong mono'), alink(asset(r.asset)), esc(staff() ? person(r.user) : loc(asset(r.asset).lab)), esc(interval(r.start, r.end)), badge(state(r))]));
}
function loanTable(rs) {
    return table(['Выдача', 'Оборудование', 'Получатель', 'Вернуть до', 'Состояние'], rs.map(r => [a('loan', r.id, { id: r.id }, 'strong mono'), alink(asset(r.asset)), esc(person(r.user)), esc(fmt(r.end)), badge(r.back ? 'Завершена' : r.end < db.now ? 'Просрочено' : 'На выдаче')]));
}
function home() {
    const rs = mine(), assets = db.assets.filter(a => visible(a.lab) && !a.arch), loans = rs.filter(r => r.status === issued), soon = loans.filter(r => day(r.end) === day(db.now)), late = loans.filter(r => r.end < db.now), waiting = rs.filter(r => state(r) === pending), name = actor.name.split(' ')[0];
    let items = [['catalog', { free: '1' }, assets.filter(a => !bookingIssue(a, ...startEnd())).length, 'Доступно на период'], ['requests', { filter: pending }, waiting.length, 'На согласовании'], ['loans', { filter: 'Активные' }, loans.length, 'Активные выдачи']];
    if (staff())
        items.push(['loans', { filter: 'Просрочено' }, late.length, 'Просрочено']);
    else
        items.push(['loans', { filter: 'Сегодня' }, soon.length, 'Вернуть сегодня']);
    return heading('Рабочий стол', new Intl.DateTimeFormat('ru-RU', { weekday: 'long', day: 'numeric', month: 'long', timeZone: 'UTC' }).format(new Date(ms(db.now)))) + `<section class="welcome"><div><div class="kicker light"> ${roles[actor.role]} · ${esc(scope ? loc(scope) : 'ИКТИБ')}</div><h2>Здравствуйте, ${esc(name)}!</h2><p>${staff() ? `Заявок на согласовании: ${waiting.length}. К возврату сегодня: ${soon.length}.` : soon.length ? `Сегодня до ${hour(soon[0].end)} верните ${esc(asset(soon[0].asset).name.toLowerCase())} в ${loc(asset(soon[0].asset).lab)}.` : 'Выберите прибор и удобное время получения.'}</p>${btnLink(staff() ? 'requests' : 'catalog', staff() ? 'Обработать заявки →' : 'Найти оборудование →', staff() ? { filter: pending } : {})}</div><div class="miniplot"><canvas id="wave"></canvas></div></section>` + metrics(items) + panel(staff() ? 'Очередь согласования' : 'Мои ближайшие заявки', requestTable((staff() ? waiting : rs.filter(r => [pending, approved].includes(state(r)))).sort((a, b) => a.start.localeCompare(b.start)).slice(0, 5)), a('requests', 'Все заявки →')) + panel('Активные выдачи', loanTable(loans), a('loans', 'Все выдачи →')) + (head() ? panel('Решения по фонду', recTable(recommendations().filter(r => !r.status).slice(0, 3)), a('recommendations', 'Все рекомендации →')) : '');
}
function filterForm(fields) {
    return form('filter', fields, cmd('Применить', 'filter') + btnLink(page, 'Сбросить', id ? { id } : {}), 'class="filters"');
}
function catalog() {
    const [s, e] = startEnd(), query = norm(q.get('search') || ''), items = db.assets.filter(x => visible(x.lab)), free = q.get('free') === '1';
    const rows = items.filter(x => (staff() && q.has('arch') ? x.arch : !x.arch) && (!q.get('lab') || q.get('lab') === x.lab) && (!q.get('category') || q.get('category') === x.category) && (!q.get('state') || q.get('state') === x.state) && norm([x.num, x.name, x.model, x.purpose].join(' ')).includes(query) && (!free || !bookingIssue(x, s, e)));
    const rank = x => norm(x.num) === query ? 0 : norm(x.model) === query ? 1 : norm(x.name).includes(query) ? 2 : 3;
    rows.sort((x, y) => rank(x) - rank(y) || x.num.localeCompare(y.num));
    return heading(titleMap.catalog, 'Инвентарные экземпляры и доступность на выбранный период.', staff() ? btnLink('asset-edit', '+ Добавить прибор', {}, true) : '') + filterForm(input('search', 'Поиск', q.get('search'), 'search', 'placeholder="Название, модель или номер"') + dateFields(s, e) + select('lab', 'Лаборатория', [['', 'Все доступные'], ...labChoices()], q.get('lab')) + select('category', 'Категория', [['', 'Все категории'], ...new Set(items.map(x => x.category))], q.get('category')) + select('state', 'Состояние', [['', 'Все состояния'], ok, inspect, broken], q.get('state')) + check('free', 'Только свободные', '1', free) + (staff() ? check('arch', 'Архив', '1', q.has('arch')) : '')) + panel(`Оборудование · ${rows.length}`, table(['Прибор', 'Лаборатория', 'Доступность', staff() ? 'Ячейка' : 'Действие'], rows.map(x => [alink(x), esc(loc(x.lab)), badge(bookingIssue(x, s, e) || 'Доступен'), staff() ? esc(x.cell) : btnLink(bookingIssue(x, s, e) ? 'asset' : 'request-edit', bookingIssue(x, s, e) ? 'Подробнее' : 'Запросить', { [bookingIssue(x, s, e) ? 'id' : 'asset']: x.id, start: s, end: e })])));
}
function relatedHistory(x) {
    return db.events.filter(v => v.asset === x.id && (staff() || v.owner === actor.id)).sort((a, b) => b.time.localeCompare(a.time));
}
function timeline(events) {
    return events.length ? `<ol class="timeline">${events.map(e => `<li><small>${fmt(e.time)} · ${esc(person(e.who))}</small>${a(e.page, e.text, { id: e.obj })}</li>`).join('')}</ol>` : empty('Событий пока нет.');
}
function schedules(x) {
    const entries = [];
    for (const r of db.requests.filter(r => r.asset === x.id && [approved, issued].includes(state(r)))) {
        const own = staff() || r.user === actor.id;
        entries.push({ s: r.start, e: r.end, title: own ? r.status : 'Занято', link: own ? a(r.out ? 'loan' : 'request', r.id, { id: r.id }) : '' });
    }
    for (const w of db.works.filter(w => w.asset === x.id && [planned, working].includes(w.status)))
        entries.push({ s: w.start, e: w.end, title: staff() ? w.type : 'Занято', link: staff() ? a('work-order', w.id, { id: w.id }) : '' });
    return entries.sort((a, b) => a.s.localeCompare(b.s));
}
function assetPage() {
    const x = getAsset(id), t = q.get('tab') || 'Обзор', [s, e] = startEnd(), issue = bookingIssue(x, s, e), loan = activeLoan(x), job = activeJobs(x).find(w => w.status === working), place = loan ? (staff() || loan.user === actor.id ? 'На выдаче · ' + person(loan.user) : 'На выдаче') : job ? 'Мастерская' : staff() ? x.cell : lab(x.lab).point;
    const actions = staff() ? btnLink('asset-edit', 'Редактировать', { id }) + btnLink('storage', 'Переместить', { asset: id }) + btnLink('work-order', 'Создать работу', { asset: id }) : btnLink('request-edit', 'Подать заявку', { asset: id, start: s, end: e }, true);
    return heading(assetName(x), x.num + ' · ' + lName(x.lab), actions) + tabs('asset', ['Обзор', 'Доступность', 'История'], t, 'tab', { id, start: s, end: e }) + (t === 'История' ? panel('История операций', timeline(relatedHistory(x))) : t === 'Доступность' ? panel('Проверить период', filterForm(hidden('id', id) + hidden('tab', t) + dateFields(s, e)) + badge(issue || 'Доступен') + altList(x, s, e, issue)) + panel('Расписание', table(['Период', 'Событие', 'Документ'], schedules(x).map(v => [esc(interval(v.s, v.e)), esc(v.title), v.link]))) : panel('Паспорт экземпляра', facts([
        ['Инвентарный номер', esc(x.num)], ['Состояние', badge(x.state)], ['Местонахождение', esc(place)], ['Доступность на период', badge(issue || 'Доступен')], ['Комплект', esc(x.kit.join(', '))], ['Назначение', esc(x.purpose)], ['Получение', esc(lab(x.lab).point)], ['Правила', esc(lab(x.lab).rules)], ...(staff() ? [['Серийный номер', esc(x.serial)], ['Последнее плановое ТО', esc(fmt(x.last, false))], ['Условия хранения', esc(x.cond)]] : [])
    ])) + panel('Ближайшие операции', table(['Период', 'Событие', 'Документ'], schedules(x).slice(0, 4).map(v => [esc(interval(v.s, v.e)), esc(v.title), v.link]))));
}
function altList(x, s, e, issue) {
    if (!issue)
        return '';
    const alts = alternatives(x, s, e);
    return `<div class="notice"><strong>${esc(issue)}</strong><p>${alts.length ? 'Доступные варианты' : 'Свободного варианта в ближайшие семь дней нет.'}</p>${alts.map(v => staff() ? `<p>${esc(v.a.num + ' · ' + interval(v.s, v.e))}</p>` : button(v.a.num + ' · ' + interval(v.s, v.e), 'alternative', 'btn', `data-asset="${esc(v.a.id)}" data-start="${v.s}" data-end="${v.e}"`)).join('')}</div>`;
}
function requestEdit() {
    ensure(!staff(), 'Заявки оформляет студент');
    const r = id ? getReq(id) : null;
    if (r)
        ensure(state(r) === draft, 'Заявка уже отправлена');
    const copy = q.get('copy') ? getReq(q.get('copy')) : null;
    const x = getAsset(q.get('asset') || r?.asset || copy?.asset || assetChoices()[0]?.[0]), [s, e] = startEnd();
    return heading(r ? 'Редактировать черновик' : 'Новая заявка', lab(x.lab).point) + panel('Параметры выдачи', form('request', select('asset', 'Экземпляр', db.assets.filter(v => allowed(v.lab) && !v.arch).map(v => [v.id, v.num + ' · ' + assetName(v)]), x.id) + dateFields(r?.start || s, r?.end || e) + textarea('goal', 'Учебная цель', r?.goal || copy?.goal || '', false) + '<div class="wide" id="availability"></div>', cmd('Отправить заявку', 'submit') + cmd('Сохранить черновик', 'draft', '')));
}
function requestsPage() {
    const filter = q.get('filter') || '', query = norm(q.get('search') || '');
    const rs = mine().filter(r => (!filter || state(r) === filter) && norm(r.id + ' ' + asset(r.asset).num + ' ' + person(r.user)).includes(query)).sort((a, b) => a.start.localeCompare(b.start) || b.created.localeCompare(a.created));
    return heading(staff() ? 'Заявки' : 'Мои заявки', 'Решения, сроки и история согласования.', staff() ? '' : btnLink('catalog', '+ Новая заявка', {}, true)) + filterForm(input('search', 'Поиск', query, 'search') + select('filter', 'Этап', [['', 'Все этапы'], ...statuses.filter(s => !staff() || s !== draft)], filter)) + panel('Заявки · ' + rs.length, requestTable(rs));
}
function requestPage() {
    const r = getReq(id), x = getAsset(r.asset), st = state(r), issue = bookingIssue(x, r.start, r.end, id);
    let controls = '';
    if (staff() && st === pending)
        controls = (!issue ? button('Согласовать', 'approve', 'btn primary') : altList(x, r.start, r.end, issue)) + button('Отклонить', 'reason', 'btn', 'data-kind="reject"');
    if (st === approved && staff())
        controls = btnLink('loan', 'Оформить выдачу', { id }, true) + button('Отменить согласование', 'reason', 'btn', 'data-kind="cancel"');
    if (!staff() && [draft, pending, approved].includes(st))
        controls = (st === draft ? btnLink('request-edit', 'Редактировать', { id }, true) : '') + button('Отозвать', 'reason', 'btn', 'data-kind="withdraw"');
    if (!staff() && [closed, expired, rejected, cancelled, withdrawn].includes(st))
        controls = btnLink('request-edit', 'Скопировать заявку', { copy: id }, true);
    if (r.out)
        controls += btnLink('loan', 'Открыть выдачу', { id }, true);
    const steps = { [pending]: 'Ожидает решения сотрудника', [approved]: 'Получите прибор в согласованный интервал', [issued]: 'Верните комплект к указанному сроку', [draft]: 'Заполните и отправьте заявку' };
    return heading('Заявка ' + id, steps[st] || 'Обработка заявки завершена.') + panel('Сведения о заявке', facts([
        ['Статус', badge(st)], ['Экземпляр', alink(x)], ['Получатель', esc(person(r.user))], ['Период', esc(interval(r.start, r.end))], ['Пункт выдачи', esc(lab(x.lab).point)], ['Учебная цель', esc(r.goal)], ...(r.decider ? [['Решение', esc(person(r.decider) + ' · ' + fmt(r.decisionTime))]] : []), ...(r.reason ? [['Причина', esc(r.reason)]] : [])
    ]) + `<div class="actions">${controls}</div>`) + panel('Ход заявки', timeline(relatedHistory(x).filter(e => e.obj === id)));
}
function loansPage() {
    const f = q.get('filter') || '', search = norm(q.get('search') || '');
    const rs = mine().filter(r => r.out && norm(asset(r.asset).num + ' ' + person(r.user) + ' ' + r.id).includes(search) && (!f || (f === 'Завершённые' ? r.back : !r.back && (f === 'Активные' || f === 'Сегодня' && day(r.end) === day(db.now) || f === 'Просрочено' && r.end < db.now))));
    return heading(staff() ? 'Выдачи' : 'Мои выдачи', 'Фактические передачи и возвраты.', staff() ? button('Скачать CSV', 'csv') : '') + filterForm(input('search', 'Поиск', search, 'search') + select('filter', 'Состояние', [['', 'Все'], 'Активные', 'Сегодня', 'Просрочено', 'Завершённые'], f)) + panel('Операции · ' + rs.length, loanTable(rs));
}
function loanPage() {
    const r = getReq(id), a = getAsset(r.asset);
    ensure(r.out || staff() && state(r) === approved, 'Выдача недоступна');
    let body = '';
    if (!r.out) {
        const issue = bookingIssue(a, db.now, r.end, r.id);
        body = db.now < r.start || db.now >= r.end || activeLoan(a) || issue ? empty(issue || 'Выдача доступна в согласованный интервал при наличии прибора.') : form('issue', input('number', 'Введите номер с маркировки', '', 'text', 'required placeholder="' + esc(a.num) + '"') + check('recipient', 'Получатель сверён · ' + person(r.user)) + '<h3 class="wide">Сверка комплекта</h3>' + a.kit.map(k => check('kit', k, k)).join(''), cmd('Подтвердить выдачу'));
    }
    else if (!r.back && staff())
        body = form('return', '<p class="wide">Отметьте фактически возвращённые позиции.</p>' + r.kit.map(k => check('actual', k, k, true)).join('') + select('result', 'Результат осмотра', [ok, 'Есть повреждение'], ok) + textarea('comment', 'Комментарий к приёмке'), cmd('Принять возврат'));
    else if (!r.back)
        body = form('report-defect', textarea('desc', 'Что произошло?', '', true), cmd('Сообщить о проблеме'));
    else
        body = facts([['Принял', esc(person(r.returner))], ['Дата приёмки', esc(fmt(r.back))], ['Возвращено', esc(r.actual.join(', ') || 'Нет позиций')], ['Состояние', badge(r.result)], ['Комментарий', esc(r.comment || '—')]]) + (staff() ? db.works.filter(w => w.source === id).map(w => btnLink('work-order', 'Открыть проверку', { id: w.id })).join('') : '');
    const late = (r.back || db.now) > r.end ? Math.ceil((ms(r.back || db.now) - ms(r.end)) / 3600000) : 0;
    return heading((r.back ? 'Завершённая выдача' : r.out ? 'Активная выдача' : 'Оформление выдачи') + ' · ' + id, lab(a.lab).point) + panel('Карточка передачи', facts([
        ['Оборудование', alink(a)], ['Получатель', esc(person(r.user))], ['Срок возврата', esc(fmt(r.end))], ['Комплект выдачи', esc((r.kit || a.kit).join(', '))], ['Заявка', aLinkReq(r)], ...(r.out ? [['Передача', esc(fmt(r.out) + ' · ' + person(r.issuer))]] : []), ...(late ? [['Просрочка', badge('Просрочено') + ' ' + late + ' ч']] : [])
    ])) + panel(r.back ? 'Итог приёмки' : !r.out ? 'Передача прибора' : staff() ? 'Приёмка' : 'Сообщить о дефекте', body) + (r.result === inspect && staff() ? panel('Будущие брони для проверки', requestTable(reservations(a))) : '');
}
function aLinkReq(r) {
    return a('request', r.id, { id: r.id });
}
