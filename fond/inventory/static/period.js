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
  let draft, action, serial = 0, submitting = false, timer;

  function setItems(items) {
    const box = find(".period-items");
    box.replaceChildren();
    for (const item of items) {
      const row = document.createElement("div");
      const code = document.createElement("small");
      code.textContent = item.code + " · " + item.room;
      row.append(item.name,code);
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
    dialog.showModal();
    dialog.scrollTop = 0;
    check();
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
    if (submitting) return;
    if (!action) { check();return; }
    submitting=true;
    submit.disabled=true;
    find("[data-dismiss]").disabled=true;
    start.readOnly=end.readOnly=purpose.readOnly=true;
    try {
      const data = await send(action);
      location.assign(data.url);
    } catch (e) {
      submitting=false;
      start.readOnly=end.readOnly=purpose.readOnly=false;
      find("[data-dismiss]").disabled=false;
      check();
      message(e.name==="Error" ? e.message : "Нет связи. Попробуйте ещё раз.");
    }
  };
  function refresh(now) {
    if (!dialog.open || submitting) return;
    if (draft.immediate && start.value < now && end.value > now) {
      draft.start = start.value = now;
    }
    check();
  }
  window.calendarDialog={open,refresh};
})();
