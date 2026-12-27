// Default calendar. The hourly view shares selections and booking rules with this list.
(() => {
  const page = document.querySelector(".planner.by-date");
  if (!page) return;

  const getPanel = () => document.getElementById("date-panel");
  const caption = page.querySelector(".date-caption h2");
  const toggle = document.getElementById("compare-toggle");
  const form = document.getElementById("calendar-search");
  const desktop = matchMedia("(min-width:901px)");
  function showAgenda(open) {
    const agenda = getPanel().querySelector(".day-agenda");
    if (agenda) agenda.open = open;
  }
  showAgenda(desktop.matches);
  desktop.onchange = () => showAgenda(desktop.matches);
  const panelOpen = () => getPanel().classList.contains("expanded");
  const expand = open => {
    getPanel().classList.toggle("expanded", open);
    getPanel().querySelector(".month-open").setAttribute("aria-expanded",open);
  };
  const setDay = (doc, date, browse) => {
    const next = doc.getElementById("date-panel");
    const keepOpen = panelOpen() && browse;
    const active = document.activeElement;
    const label = active.closest("#date-panel") && active.getAttribute("aria-label");
    const sameDay = form.elements.date.value === date;
    const agendaOpen = getPanel().querySelector(".day-agenda")?.open;
    const focusedDay = active.dataset.day;
    getPanel().replaceWith(next);
    expand(keepOpen);
    showAgenda(sameDay ? agendaOpen ?? desktop.matches : desktop.matches);
    caption.textContent = next.dataset.caption;
    form.querySelector("[data-filter-day]").textContent = next.dataset.short;
    form.elements.date.value = date;
    for (const link of page.querySelectorAll(".view-toggle a,.window-actions a")) {
      const url = new URL(link.href);
      url.searchParams.set("date",date);
      url.searchParams.delete("page");
      link.href = url.href;
    }
    const focus = focusedDay ? next.querySelector('[data-day="'+focusedDay+'"]') :
      active.matches(".month-open") ? next.querySelector(".month-open") :
      active.matches(".day-agenda summary") ? next.querySelector(".day-agenda summary") :
      label ? [...next.querySelectorAll("a")].find(a => a.getAttribute("aria-label")===label) : null;
    focus?.focus({preventScroll:true});
  };

  function bindDates(navigate) {
    page.addEventListener("click", event => {
      if (event.target.closest(".month-open")) {
        expand(!panelOpen());
        return;
      }
      const link = event.target.closest("[data-pick]");
      if (!link || event.button!==0 || event.ctrlKey || event.metaKey || event.shiftKey || event.altKey) return;
      event.preventDefault();
      const url = new URL(link.href);
      const current = JSON.parse(document.getElementById("day-data").textContent);
      const day = url.searchParams.get("date");
      if (day === current.day) { expand(false); return; }
      // An expired time filter must not lock users out of today or past days.
      if (url.searchParams.has("from") && (day+"T"+url.searchParams.get("from")<current.now || form.querySelector(".errorlist"))) {
        url.searchParams.delete("from");
        url.searchParams.delete("to");
        location.assign(url.href);
        return;
      }
      navigate(url, link.dataset.pick === "month", true);
    });
    window.addEventListener("popstate", () => {
      page.querySelector("dialog[open]")?.close();
      navigate(new URL(location.href),false,false);
    });
  }

  window.calendarDates = {bindDates, setDay, init(api) {
    const {node, button, common, time, pick, compare, reset, details, pending, selected, past, employee} = api;
    let comparing = api.count()>0;
    toggle.hidden = false;
    toggle.onclick = () => {
      comparing = !comparing;
      reset();
      toggle.focus({preventScroll:true});
    };

    function availability(item) {
      if (past()) return ["Прошло","past"];
      if (item.service) return [item.service,"service"];
      const slots = item.blocks.filter(block => block.type === "free");
      if (!slots.length) return ["Занято","busy"];
      const wanted = selected();
      if (wanted && slots.some(s=>s.a<=wanted[0] && s.b>=wanted[1])) {
        return [time(wanted[0])+"–"+time(wanted[1]),"free"];
      }
      if (slots.length>1) return ["Свободных интервалов · "+slots.length,"free"];
      const {a,b} = slots[0];
      if (b===1440) return [a===0 ? "Свободен весь день" : a===api.earliest() ? "Свободен до конца дня" : "Свободен с "+time(a),"free"];
      return [a===0 || a===api.earliest() ? "Свободен до "+time(b) : time(a)+"–"+time(b),"free"];
    }

    function rowFor(item) {
      const row = node("div","date-item");
      row.dataset.asset = item.id;
      const label = node("div","day-device");
      const name = node("strong","",item.name);
      label.append(name,node("small","",item.code+" · "+item.room));
      const [text,state] = availability(item);
      const status = node("span","date-state "+state,text);
      const readOnly = employee || past();
      const mine = item.blocks.some(b=>b.type==="busy" && b.url);
      const isBusy = !mine && (state==="busy" || state==="service");
      const title = readOnly ? "Расписание" : isBusy ? "В лист ожидания" : "Выбрать время";
      const open = () => readOnly ? details(item) : pick([item]);
      const action = button("pick-time",title,open);
      action.setAttribute("aria-label",title+" · "+item.name+" "+item.code);
      action.append(node("span","short-action",readOnly ? "Открыть" : isBusy ? "Уведомить" : "Время"),document.getElementById("next-icon").content.cloneNode(true));
      if (comparing) {
        const box = compare(item,row);
        row.append(box);
        row.onclick = e => { if (!e.target.closest("a,button,input")) box.click(); };
      } else {
        row.onclick = e => { if (!e.target.closest("a,button,input")) open(); };
      }
      row.append(label,status);
      if (!comparing) row.append(action);
      const own = pending(item);
      if (own) row.append(own);
      return row;
    }

    function group(items) {
      const panel = node("div","date-group");
      const info = node("div");
      const slots = common(items);
      const sameLab = items.every(item=>item.lab===items[0].lab);
      const canChoose = !employee && sameLab && !past();
      info.append(node("strong","","Выбрано приборов · "+items.length));
      const intervals = slots.map(s => time(s.a)+"–"+time(s.b));
      const hint = !sameLab && !employee ? "Для общей заявки нужны приборы одной лаборатории." :
        !intervals.length ? "Общего свободного времени нет" : "Свободны вместе · "+intervals.join(", ");
      info.append(node("small","",hint));
      panel.append(info);
      if (canChoose) panel.append(button("primary",slots.length?"Выбрать время":"В лист ожидания",()=>pick(items)));
      return panel;
    }

    return (board,pinned,rows) => {
      toggle.setAttribute("aria-pressed",comparing);
      toggle.querySelector("span").textContent = comparing ? "Отменить выбор" : "Выбрать несколько";
      if (pinned.length) board.append(group(pinned));
      else if (comparing) board.append(node("p","compare-help","Отметьте приборы, чтобы увидеть общее свободное время."));
      const table = node("div","date-list"+(comparing ? " comparing" : ""));
      for (const item of [...pinned,...rows]) table.append(rowFor(item));
      board.append(table);
    };
  }};
})();
