// A single confirmation step for new requests, waiting and moving a whole booking.
(() => {
  const dialog = document.getElementById("calendar-action");
  if (!dialog) return;
  const find = name => dialog.querySelector(name);
  const form = find("form");
  const {start, end, purpose} = form.elements;
  const submit = find('[type="submit"]');
  const result = find(".period-result");
  const error = find(".errorlist");
  const quick = find(".quick-time");
  const confirm = find(".period-confirm");
  const back = find(".quick-back");
  let draft, action, serial = 0, submitting = false, timer;
  let length = 60;
  const allHours = find("[data-all-hours]");
  let wholeDay = false;

  function choose(startAt, endAt) {
    quick.hidden = true;
    confirm.hidden = false;
    start.value = draft.at(startAt);
    end.value = draft.at(endAt);
    draft.immediate = startAt === draft.earliest();
    dialog.scrollTop = 0;
    check();
  }

  function showTimes() {
    clearTimeout(timer);
    ++serial;
    action = "";
    submit.disabled = true;
    purpose.required = false;
    quick.hidden = false;
    confirm.hidden = true;
    find("#period-title").textContent = draft.caption;
    const min = draft.earliest();
    const free = draft.available();
    const mine = draft.ownBookings();
    const grid = find(".quick-slots");
    const focus = document.activeElement?.dataset.minute;
    const starts = new Set();
    const extended = wholeDay || min >= 1200;
    const first = extended ? 0 : 480;
    const last = extended ? 1440 : 1200;
    allHours.hidden = min >= 1200;
    allHours.textContent = extended ? "Только 08:00–20:00" : "Все часы";
    allHours.setAttribute("aria-pressed",extended);
    for (let a = first; a < last && a + length <= 1440; a += 30) {
      if (a >= min) starts.add(a);
    }
    // Preserve narrow gaps, e.g. 10:15–11:15 for a one-hour request.
    for (const slot of free) {
      const a = Math.max(slot.a, first);
      if (a + length <= slot.b && a < last && Math.ceil(a/30)*30 + length > slot.b) starts.add(a);
    }
    let busy = false, owned = false;
    grid.replaceChildren();
    for (const a of [...starts].sort((a,b)=>a-b)) {
      const open = free.some(slot=>slot.a<=a && a+length<=slot.b);
      const booking = mine.find(slot=>slot.a<a+length && a<slot.b);
      const button = document.createElement("button");
      button.type = "button";
      button.dataset.minute = a;
      button.textContent = draft.time(a);
      button.className = booking ? "pick-mine" : open ? "pick-free" : "pick-busy";
      const title = booking ? draft.time(a)+", моя бронь · открыть "+booking.number :
        draft.time(a)+"–"+draft.time(a+length)+(open ? ", свободно" : ", лист ожидания");
      button.setAttribute("aria-label", title);
      button.title = title;
      button.onclick = () => {
        if (booking) { location.assign(booking.url); return; }
        choose(a,a+length);
        back.focus({preventScroll:true});
      };
      grid.append(button);
      if (booking) owned = true;
      else if (!open) busy = true;
    }
    for (const el of find(".quick-duration").children) el.setAttribute("aria-pressed", Number(el.dataset.duration) === length);
    const legend = find(".quick-legend");
    const hints = [];
    if (owned) hints.push("Подчёркнутые интервалы пересекаются с вашей бронью. Нажмите на время, чтобы открыть заявку.");
    if (busy) hints.push("Нажмите на зачёркнутое время, чтобы открыть лист ожидания.");
    if (!starts.size) hints.push("На сегодня готовых интервалов нет. Укажите время вручную или выберите другую дату.");
    legend.hidden = !hints.length;
    legend.textContent = hints.join(" ");
    if (focus) grid.querySelector('[data-minute="'+focus+'"]')?.focus({preventScroll:true});
  }
  allHours.onclick = () => {
    wholeDay = !wholeDay;
    showTimes();
  };
  for (const el of find(".quick-duration").children) el.onclick = () => {
    length = Number(el.dataset.duration);
    showTimes();
  };
  find(".quick-manual").onclick = () => {
    const min = Math.max(wholeDay ? 0 : 540, draft.earliest());
    const slot = draft.available().find(p => p.b - Math.max(min,p.a) >= length);
    const a = slot ? Math.max(min,slot.a) : min;
    choose(a,a+length);
    start.focus({preventScroll:true});
  };
  back.onclick = () => {
    showTimes();
    dialog.scrollTop = 0;
    quick.querySelector('[aria-pressed="true"]').focus({preventScroll:true});
  };

  function setItems(items) {
    const box = find(".period-items");
    box.replaceChildren();
    for (const item of items) {
      const row = document.createElement("div");
      const code = document.createElement("small");
      code.textContent = item.code + " · " + item.room;
      const name = document.createElement("a");
      name.href = item.url + "?date=" + draft.start.slice(0,10) + "#schedule";
      name.textContent = item.name;
      name.title = "Открыть карточку прибора";
      row.append(name,code);
      box.append(row);
    }
  }

  function message(text) {
    error.hidden = !text;
    error.textContent = text;
  }

  async function send(operation) {
    const data = new FormData(form);
    data.set("action",operation);
    data.set("key",draft.key);
    for (const item of draft.items) data.append("asset",item.id);
    if (draft.move) {
      data.set("move",draft.move.id);
      data.set("original",draft.move.original);
    }
    const response = await fetch(form.action,{method:"POST",body:data,signal:AbortSignal.timeout(15000)});
    if (response.redirected || response.status===403) throw Error("Обновите страницу и войдите в аккаунт.");
    if (!response.headers.get("content-type")?.includes("application/json")) throw Error("Сервер не ответил. Повторите попытку.");
    const json = await response.json();
    if (!response.ok) throw Error(json.error);
    return json;
  }

  function useMode(info) {
    const blocked = info.blocked.length>0;
    const move = draft.move;
    const same = move && start.value === move.start && end.value === move.end;
    const following = draft.watch && start.value === draft.start && end.value === draft.end;
    action = move ? "move" : blocked ? "watch" : "book";
    submit.disabled = Boolean(same || (blocked && (move || following)));
    find(".period-waiting").hidden = !(blocked && following);
    find(".period-purpose").hidden = action !== "book";
    purpose.required = action === "book";
    find("[data-watch-note]").hidden = !blocked || !!move;
    find("[data-move-note]").hidden = !move || move.state !== "ready";
    find("#period-title").textContent = move ? "Перенос " + move.number : blocked ? "Лист ожидания" :
      info.items.length === 1 ? "Заявка на прибор" : "Заявка на комплект";
    if (move) setItems(info.items);
    result.classList.toggle("conflict",blocked);
    result.textContent = blocked ? "Недоступно · " + info.blocked.join(", ") :
      same ? "Укажите новое время или дату." : info.items.length===1 ? "Прибор свободен" : "Все приборы свободны";
    submit.textContent = move ? "Подтвердить перенос" : blocked ?
      (following ? "Уже в листе ожидания" : "Сообщить, когда освободится") : "Отправить заявку";
  }

  function check(delay = 0) {
    if (submitting || !dialog.open) return;
    clearTimeout(timer);
    const id = ++serial;
    action = "";
    submit.disabled = true;
    message("");
    result.classList.remove("conflict");
    result.textContent = "Проверяем время…";
    timer = setTimeout(async () => {
      try {
        const info = await send("check");
        if (id === serial) useMode(info);
      } catch (e) {
        if (id !== serial) return;
        result.textContent = "";
        message(e.name === "Error" ? e.message : "Нет связи. Проверьте время ещё раз.");
        submit.textContent = "Проверить ещё раз";
        submit.disabled = false;
      }
    },delay);
  }

  function open(input) {
    draft = {...input,key:crypto.randomUUID(),
      immediate:input.start===JSON.parse(document.getElementById("day-data").textContent).now};
    submit.textContent = "Проверяем время…";
    form.reset();
    start.value = input.start;
    end.value = input.end;
    setItems(input.items);
    find("#period-title").textContent = input.move ? "Перенос " + input.move.number : "Выбранное время";
    const original = find("[data-original]");
    original.hidden = !input.move;
    const more = find(".period-more");
    more.hidden = !input.move;
    if (input.move) {
      const fmt = t => t.slice(8,10) + "." + t.slice(5,7) + " в " + t.slice(11);
      original.textContent = "Было · " + fmt(input.move.start) + " – " + fmt(input.move.end);
      more.href = input.move.url;
    }
    for (const el of dialog.querySelectorAll(".period-waiting,.period-purpose,[data-watch-note],[data-move-note]")) el.hidden=true;
    purpose.required=false;
    length = 60;
    wholeDay = false;
    back.hidden = !input.available;
    quick.hidden = !input.available;
    confirm.hidden = !!input.available;
    if (input.available) showTimes();
    dialog.showModal();
    dialog.scrollTop = 0;
    if (!input.available) check();
  }

  find("[data-dismiss]").onclick=()=>dialog.close();
  dialog.addEventListener("cancel",e=>{ if (submitting) e.preventDefault(); });
  dialog.addEventListener("close",()=>{ ++serial;clearTimeout(timer); });
  for (const el of [start,end]) el.addEventListener("input",()=>{
    if (el===start) draft.immediate=false;
    check(210);
  });
  form.onsubmit = async e => {
    e.preventDefault();
    if (submitting || !quick.hidden) return;
    if (!action) { check();return; }
    submitting=true;
    submit.disabled=true;
    find("[data-dismiss]").disabled=back.disabled=true;
    start.readOnly=end.readOnly=purpose.readOnly=true;
    try {
      const data = await send(action);
      location.assign(data.url);
    } catch (e) {
      submitting=false;
      start.readOnly=end.readOnly=purpose.readOnly=false;
      find("[data-dismiss]").disabled=back.disabled=false;
      check();
      message(e.name==="Error" ? e.message : "Нет связи. Попробуйте ещё раз.");
    }
  };
  function refresh(now) {
    if (!dialog.open || submitting) return;
    if (!quick.hidden) { showTimes(); return; }
    if (draft.immediate && start.value < now && end.value > now) {
      draft.start = start.value = now;
    }
    check();
  }
  window.calendarDialog={open,refresh};
})();
