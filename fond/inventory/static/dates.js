// The month and its inspector refresh together, including on back/forward navigation.
(() => {
  const page = document.querySelector(".planner.by-date");
  if (!page) return;

  const getPanel = () => document.getElementById("date-panel");
  const caption = page.querySelector(".date-caption h2");
  const toggle = document.getElementById("compare-toggle");
  const form = document.getElementById("calendar-search");
  const filters = page.querySelector(".month-filter-toggle");
  filters.hidden = false;
  filters.onclick = () => {
    const opening = filters.getAttribute("aria-expanded") !== "true";
    filters.setAttribute("aria-expanded",opening);
    if (!opening) form.querySelector(".window-filter").open = false;
  };
  const mobile = matchMedia("(max-width:900px)");
  function showDay() {
    if (!mobile.matches) return;
    if (document.activeElement?.matches(":focus-visible")) caption.focus({preventScroll:true});
    page.querySelector(".date-main").scrollIntoView({block:"start",behavior:matchMedia("(prefers-reduced-motion: reduce)").matches ? "instant" : "smooth"});
  }

  const setDay = (doc, date, change) => {
    const next = doc.getElementById("date-panel");
    const active = document.activeElement;
    const label = active.closest("#date-panel") && active.getAttribute("aria-label");
    const sameDay = form.elements.date.value === date;
    const previous = page.querySelector("#schedule");
    const incoming = doc.getElementById("schedule");
    const agenda = incoming.querySelector(".day-agenda");
    if (agenda && sameDay) agenda.open = !!previous.querySelector(".day-agenda[open]");
    const top = sameDay ? previous.scrollTop : 0;
    requestAnimationFrame(() => {
      if (!incoming.isConnected) return;
      incoming.scrollTop = top;
      if (change?.push && !change.browse) showDay();
    });
    const focusedDay = active.dataset.day;
    getPanel().replaceWith(next);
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
      active.matches(".jump-today") ? next.querySelector(".jump-today") :
      label ? [...next.querySelectorAll("a")].find(a => a.getAttribute("aria-label")===label) : null;
    focus?.focus({preventScroll:true});
  };

  function bindDates(navigate) {
    page.addEventListener("click", event => {
      const link = event.target.closest("[data-pick]");
      if (!link || event.button!==0 || event.ctrlKey || event.metaKey || event.shiftKey || event.altKey) return;
      event.preventDefault();
      const url = new URL(link.href);
      const current = JSON.parse(document.getElementById("day-data").textContent);
      const day = url.searchParams.get("date");
      if (day === current.day && !page.hasAttribute("aria-busy")) { showDay(); return; }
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
      const booked = item.blocks.filter(b => b.type === "busy" || b.type === "used");
      const ends = b => time(b.a)+"–"+time(b.b);
      if (past()) return booked.length ? ["Занят "+booked.map(ends).join(", "),"past"] : ["Без брони","past"];
      if (item.service) return [item.service,"service"];
      const slots = item.blocks.filter(block => block.type === "free");
      if (!slots.length) return ["Занято","busy"];
      const wanted = selected();
      if (wanted && slots.some(s=>s.a<=wanted[0] && s.b>=wanted[1])) {
        return [time(wanted[0])+"–"+time(wanted[1]),"free"];
      }
      const upcoming = booked.filter(b => b.type==="busy" && b.b>api.earliest());
      if (upcoming.length) return ["Занят "+upcoming.map(ends).join(", "),"partial"];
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
      const holds = item.blocks.filter(b=>b.type==="busy" && b.b>api.earliest());
      const ownBooking = !readOnly && state==="busy" && holds.length===1 && holds[0].url;
      let title = "Выбрать время";
      if (readOnly) title = "Расписание";
      else if (ownBooking) title = "Открыть заявку";
      else if (state==="busy" && holds.some(b=>b.url)) title = "Посмотреть брони";
      else if (state==="busy" || state==="service") title = "В лист ожидания";
      const open = () => {
        if (readOnly) details(item);
        else if (ownBooking) location.assign(ownBooking);
        else pick([item]);
      };
      const action = button("pick-time",null,open);
      action.setAttribute("aria-label",title+" · "+item.name+" "+item.code);
      action.title = title;
      action.append(document.getElementById("next-icon").content.cloneNode(true));
      const focus = node("a","focus-month");
      const url = new URL(location.href);
      url.searchParams.delete("page");
      url.searchParams.delete("q");
      url.searchParams.set("asset",item.id);
      focus.href = url.href;
      focus.title = "Показать занятость за месяц · "+item.code;
      focus.setAttribute("aria-label",focus.title);
      focus.append(document.getElementById("month-icon").content.cloneNode(true));
      if (comparing) {
        const box = compare(item,row);
        row.append(box);
        row.onclick = e => { if (!e.target.closest("a,button,input")) box.click(); };
      } else {
        row.onclick = e => { if (!e.target.closest("a,button,input")) open(); };
      }
      row.append(label,status);
      if (!comparing) {
        if (getPanel().dataset.total === "1") {
          row.classList.add("single-instrument");
          action.prepend(document.createTextNode(title));
        } else {
          row.append(focus);
        }
        row.append(action);
      }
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
      // Show reservations first, so the dates with a reduced count explain themselves.
      const priority = item => item.blocks.some(b=>b.url) ? 0 :
        item.blocks.some(b=>b.type==="busy" || b.type==="used") ? 1 : item.service ? 3 : 2;
      rows.sort((a,b)=>priority(a)-priority(b));
      for (const item of [...pinned,...rows]) table.append(rowFor(item));
      board.append(table);
    };
  }};
})();
