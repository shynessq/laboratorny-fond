// Shared domain constants and demo fixture. All stored timestamps are Moscow wall time.
'use strict';
const KEY = 'labfond.demo.v1', SESSION = 'labfond.actor', roles = { student: 'Студент', tech: 'Лаборант', head: 'Заведующая' };
const titleMap = {
    index: 'Вход', home: 'Рабочий стол', catalog: 'Каталог оборудования', asset: 'Карточка прибора', 'asset-edit': 'Паспорт прибора', labs: 'Лаборатории', lab: 'Лаборатория', 'lab-edit': 'Паспорт лаборатории', storage: 'Места хранения', calendar: 'Календарь', 'request-edit': 'Новая заявка', requests: 'Заявки', request: 'Карточка заявки', loans: 'Выдачи', loan: 'Выдача и возврат', maintenance: 'Обслуживание', 'work-order': 'Работа по обслуживанию', recommendations: 'Рекомендации', recommendation: 'Рекомендация', reports: 'Отчёты', access: 'Управление доступом', journal: 'Журнал событий', notifications: 'Уведомления'
};
const statuses = [
    'Черновик', 'На согласовании', 'Согласована', 'Выдано', 'Завершена', 'Отклонена', 'Отозвана', 'Отменена', 'Истекла'
];
const [draft, pending, approved, issued, closed, rejected, withdrawn, cancelled, expired] = statuses;
const ok = 'Исправен', inspect = 'Требует проверки', broken = 'Неисправен', todo = 'К планированию', planned = 'Запланировано', working = 'В работе', finished = 'Завершено';
const ms = s => Date.parse(s + 'Z'), iso = n => new Date(n).toISOString().slice(0, 16), add = (s, h) => iso(ms(s) + h * 3600000);
const day = s => s.slice(0, 10), hour = s => s.slice(11, 16), weekday = s => new Date(ms(s)).getUTCDay();
const fmt = (s, time = true) => s ? new Intl.DateTimeFormat('ru-RU', { timeZone: 'UTC', day: 'numeric', month: 'short', ...(time ? { hour: '2-digit', minute: '2-digit' } : {}) }).format(new Date(ms(s.length === 10 ? s + 'T00:00' : s))) : '—';
const interval = (s, e) => day(s) === day(e) ? `${fmt(s)} – ${hour(e)}` : `${fmt(s)} – ${fmt(e)}`;
const overlap = (s, e, t, u) => s < u && t < e;
const by = (list, id) => list.find(x => x.id === id);
const uid = p => p + '-' + crypto.randomUUID().slice(0, 8).toUpperCase();
function seed() {
    const now = '2026-10-12T10:00', at = t => '2026-10-12T' + t;
    const users = [
        ['anna', 'Анна Соколова', 'student', ['L1', 'L2'], 'Группа ИВТ-24'],
        ['oleg', 'Олег Миронов', 'tech', ['L1'], 'Стойка выдачи Б-214'],
        ['irina', 'Ирина Белова', 'head', ['L1', 'L2'], 'Кафедра приборостроения'],
        ['max', 'Максим Орлов', 'student', ['L1'], 'Группа РТ-23'],
        ['vera', 'Вера Литвина', 'tech', ['L2'], 'Стойка выдачи Б-216']
    ].map(([id, name, role, labs, info]) => ({
        id, name, role, labs, info
    }));
    const labs = [['L1', 'Измерительная техника', 'Б-214'], ['L2', 'Радиоэлектроника', 'Б-216']].map(([id, name, room]) => ({
        id, name, room, open: '09:00', shut: '17:00', days: [1, 2, 3, 4, 5], point: 'Стойка выдачи, ' + room, rules: 'Предъявите студенческий билет. Перед уходом проверьте комплект вместе с лаборантом.', arch: false
    }));
    const cells = [['A-12', 'L1', 20, 18], ['B-03', 'L1', 4, 6], ['C-01', 'L1', 1, 3], ['D-02', 'L2', 15, 9]].map(([id, lab, cap, dist]) => ({
        id, lab, cap, dist, kind: 'Все', cond: 'Сухое помещение', enabled: true, cab: id.split('-')[0]
    }));
    const assets = [
        ['041', 'Мультиметр', 'UT61E', 'A-12'], ['042', 'Мультиметр', 'UT61E', 'B-03'], ['017', 'Осциллограф', 'DS1054Z', 'A-12'], ['033', 'Блок питания', 'DP832', 'A-12'], ['028', 'Генератор сигналов', 'DG1022', 'C-01'], ['054', 'Датчик температуры', 'TMP36', 'B-03'], ['060', 'Осциллограф', 'DS1054Z', 'A-12'], ['065', 'Измеритель RLC', 'UT612', 'A-12'], ['070', 'Мультиметр', 'UT61E', 'D-02'], ['074', 'Блок питания', 'DP832', 'D-02'], ['080', 'Генератор сигналов', 'DG1022', 'D-02'], ['084', 'Датчик давления', 'MPX10', 'D-02'], ['088', 'Частотомер', 'FC250', 'D-02']
    ].map(([n, name, model, cell]) => ({
        id: 'EQ-' + n, num: 'EQ-' + n, name, model, category: name, cell, lab: by(cells, cell).lab, slots: 1, cond: 'Сухое помещение', purpose: name === 'Мультиметр' ? 'Измерение напряжения, тока и сопротивления' : name === 'Осциллограф' ? 'Наблюдение формы электрического сигнала' : name, kit: name === 'Мультиметр' ? ['Прибор', 'Пара щупов', 'Чехол'] : ['Прибор', 'Кабель', 'Футляр'], serial: 'SN-2026-' + n, state: n === '065' ? inspect : n === '084' ? broken : ok, arch: n === '088', created: '2026-09-01T09:00', archAt: n === '088' ? '2026-10-01T09:00' : '', last: n === '017' ? '2026-09-13' : '2026-10-01', freq: 30, duration: 2
    }));
    const requests = [], works = [], events = [], notes = [];
    function req(id, asset, user, status, start, end, goal = 'Практикум по измерительной технике') {
        const r = {
            id, asset, user, status, start, end, goal, created: start < now ? start : now
        };
        requests.push(r);
        if ([issued, closed].includes(status)) {
            r.out = start;
            r.issuer = 'oleg';
            r.kit = [...by(assets, asset).kit];
            if (status === closed) {
                r.back = end;
                r.returner = 'oleg';
                r.actual = r.kit.slice();
                r.result = ok;
            }
        }
        return r;
    }
    req('З-101', 'EQ-017', 'max', approved, at('10:00'), at('12:00'));
    req('З-102', 'EQ-060', 'anna', pending, at('10:00'), at('13:00'));
    req('З-103', 'EQ-060', 'max', pending, at('11:00'), at('14:00'));
    req('З-104', 'EQ-033', 'anna', issued, '2026-10-09T15:00', at('16:00'));
    req('З-105', 'EQ-028', 'max', issued, '2026-10-08T14:00', '2026-10-09T16:00');
    req('З-106', 'EQ-033', 'max', approved, '2026-10-13T10:00', '2026-10-13T12:00');
    req('З-107', 'EQ-054', 'anna', draft, at('13:00'), at('15:00'));
    req('З-108', 'EQ-070', 'anna', rejected, at('11:00'), at('13:00')).reason = 'На этот период выполнялась проверка.';
    for (let i = 0; i < 10; i++) {
        let s = add('2026-09-21T10:00', 24 * [
            0, 1, 2, 3, 4, 7, 8, 9, 10, 11
        ][i]);
        req('И-' + (101 + i), 'EQ-041', i % 2 ? 'max' : 'anna', closed, s, add(s, 2));
    }
    const defect = req('И-111', 'EQ-065', 'max', closed, '2026-10-09T10:00', '2026-10-09T15:00');
    defect.actual = ['Прибор', 'Кабель'];
    defect.result = inspect;
    defect.comment = 'Отсутствует футляр.';
    works.push({
        id: 'ТО-21', asset: 'EQ-065', type: 'Проверка', desc: defect.comment, status: todo, source: defect.id, tech: 'oleg'
    }, {
        id: 'ТО-22', asset: 'EQ-054', type: 'Проверка', desc: 'Проверить показания датчика', status: planned, start: at('12:00'), end: at('13:00'), tech: 'oleg'
    }, {
        id: 'ТО-23', asset: 'EQ-074', type: 'Плановое ТО', desc: 'Регламентная проверка', status: finished, start: '2026-10-01T10:00', end: '2026-10-01T12:00', done: '2026-10-01T12:00', result: ok, summary: 'Параметры в норме', tech: 'vera'
    });
    for (const r of requests) {
        const a = by(assets, r.asset);
        events.push({
            id: 'E' + r.id, lab: a.lab, asset: a.id, who: r.back ? r.returner : r.user, time: r.back || r.created, text: r.status + ' · ' + a.num, obj: r.id, page: r.out ? 'loan' : 'request', owner: r.user
        });
    }
    notes.push({
        id: 'N1', user: 'anna', text: 'Сегодня до 16:00 верните блок питания в Б-214', page: 'loan', obj: 'З-104', time: now
    }, {
        id: 'N2', user: 'oleg', text: 'Две заявки на осциллограф ожидают решения', page: 'requests', obj: '', time: now
    });
    return {
        schema: 1, rev: 0, now, users, labs, cells, assets, requests, works, events, notes, decisions: []
    };
}
