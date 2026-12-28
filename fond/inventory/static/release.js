(() => {
  "use strict";
  const tray = document.querySelector("[data-tray]");
  if (tray) {
    const warning = document.querySelector(".selection-error");
    const forms = [...document.querySelectorAll("[data-pick]")];
    let queue = Promise.resolve();
    let timeout;
    const flash = message => {
      warning.textContent = message;
      warning.hidden = !message;
      clearTimeout(timeout);
      timeout = setTimeout(() => { warning.hidden = true; }, 5500);
    };

    async function apply(form, button) {
      const body = new FormData(form);
      body.set("action", button.value);
      try {
        const response = await fetch(form.getAttribute("action"), {
          method: "POST", headers: {Accept: "application/json"}, body,
        });
        if (response.redirected) return location.reload();
        if (!response.ok) throw new Error();
        const data = await response.json();
        tray.innerHTML = data.html;
        for (const item of forms) {
          const chosen = data.chosen.includes(item.dataset.pick);
          const control = item.querySelector("button");
          const changed = control.getAttribute("aria-pressed") !== String(chosen);
          item.elements.revision.value = data.revision;
          control.setAttribute("aria-pressed", String(chosen));
          control.value = chosen ? "remove" : "add";
          if (control === button && changed && !data.error && matchMedia("(prefers-reduced-motion: no-preference)").matches) {
            const icon = control.querySelector(chosen ? ".icon:last-child" : ".icon:first-child");
            icon?.animate?.(
              [{transform: chosen ? "rotate(-45deg)" : "rotate(45deg)"}, {transform: "rotate(0deg)"}],
              {duration: 160, easing: "ease-out"}
            );
          }
          if (!control.disabled) {
            control.title = chosen ? "Убрать из комплекта" : "Добавить в комплект";
            control.setAttribute("aria-label", control.title + " " + control.dataset.code);
          }
        }
        flash(data.error);
        if (!form.isConnected) {
          const source = forms.find(f => f.dataset.pick === body.get("asset"));
          (source?.querySelector("button") || tray.querySelector("a"))?.focus({preventScroll:true});
        }
      } catch {
        flash("Не удалось обновить выбор. Проверьте соединение и обновите страницу.");
      } finally {
        button.removeAttribute("aria-busy");
      }
    }

    document.addEventListener("submit", e => {
      if (!e.target.matches("[data-pick], [data-tray] [data-edit]") || !e.submitter) return;
      e.preventDefault();
      const button = e.submitter;
      if (button.hasAttribute("aria-busy")) return;
      button.setAttribute("aria-busy", "true");
      queue = queue.then(() => apply(e.target, button));
    });
    window.addEventListener("pageshow", e => { if (e.persisted) location.reload(); });
  }

  const duration = document.querySelector(".duration");
  if (duration) {
    const form = duration.closest("form");
    const {start, end} = form.elements;
    const windows = [...document.querySelectorAll("[data-inline-slot]")];
    const buttons = [...duration.querySelectorAll("button")];
    // Work in wall-clock minutes, independent of the device's own time zone.
    const addMinutes = (value, n) =>
      new Date(Date.parse(value + "Z") + n * 60000).toISOString().slice(0, 16);
    const refresh = () => {
      const current = windows.find(slot => slot.dataset.windowStart <= start.value &&
        start.value < slot.dataset.windowEnd);
      for (const button of buttons) {
        const finish = start.value ? addMinutes(start.value, Number(button.dataset.minutes)) : "";
        button.disabled = !current || finish > current.dataset.windowEnd;
        button.setAttribute("aria-pressed", String(!button.disabled && end.value === finish));
      }
    };
    duration.addEventListener("click", e => {
      const button = e.target.closest("button");
      if (!button || !start.value) return;
      end.value = addMinutes(start.value, Number(button.dataset.minutes));
      end.dispatchEvent(new Event("input", {bubbles:true}));
    });
    for (const event of ["slotselect", "input", "clocktick"]) form.addEventListener(event, refresh);
    duration.hidden = false;
    refresh();
  }

  document.addEventListener("click", event => {
    const link = event.target.closest("a.swap");
    const request = document.querySelector(".checkout #request");
    if (!link || !request) return;
    const {start, end} = request.elements;
    if (start.value && start.value.slice(0,10) === end.value.slice(0,10)) {
      link.search = new URLSearchParams({date:start.value.slice(0,10),start:start.value,end:end.value});
    }
  });

  const chosenTime = document.querySelector(".chosen-time");
  if (chosenTime) {
    const form = document.getElementById("request");
    const {start, end} = form.elements;
    const updateTime = () => {
      chosenTime.hidden = !start.value || !end.value || start.value >= end.value;
      const label = field => field.value.slice(8,10) + "." + field.value.slice(5,7);
      const sameDay = start.value.slice(0,10) === end.value.slice(0,10);
      chosenTime.textContent = "Выбрано · " + label(start) + ", " + start.value.slice(11,16) + "–" +
        (sameDay ? "" : label(end) + ", ") + end.value.slice(11,16);
    };
    for (const event of ["slotselect","clocktick","input"]) {
      form.addEventListener(event,e=>{if(e.target !== form.elements.purpose) updateTime()});
    }
  }

  const inSet = document.querySelector("[data-in-set]");
  if (inSet) {
    inSet.addEventListener("input", () => {
      const term = inSet.value.toLocaleLowerCase().trim().split(/\s+/);
      const rows = document.querySelectorAll(".checkout-items .picked,.kit-chosen .choice");
      let visible = 0;
      for (const row of rows) {
        const text = [...row.querySelectorAll("strong,small,a:first-child")].map(el=>el.textContent).join(" ").toLocaleLowerCase();
        row.hidden = !term.every(word => text.includes(word));
        if (!row.hidden) visible++;
      }
      document.querySelector("[data-no-match]").hidden = visible > 0;
    });
  }

  for (const select of document.querySelectorAll(".catalog-filters select")) {
    select.addEventListener("change", () => select.form.requestSubmit());
  }

  const filters = document.getElementById("kit-filters");
  if (filters) {
    const period = document.querySelector(".period-filter");
    const {date, from, to, free, lab} = filters.elements;
    if (matchMedia("(min-width:961px)").matches) period.open = true;
    const plusHour = value => {
      const [hour, mins] = value.split(":").map(Number);
      return hour === 23 ? "23:59" : String(hour+1).padStart(2,"0") + ":" + String(mins).padStart(2,"0");
    };
    date.addEventListener("change", () => {
      if (date.value > date.min && !from.value && !to.value) {
        from.value = "09:00";
        to.value = "10:00";
      }
    });
    from.addEventListener("change", () => {
      if (from.value && (!to.value || from.value >= to.value)) to.value = plusHour(from.value);
    });
    for (const control of [free, lab]) control.addEventListener("change", ()=>filters.requestSubmit());
  }

  const handover = document.querySelector(".handover");
  if (handover) {
    const items = [...handover.querySelectorAll("fieldset")];
    const issuing = handover.dataset.state === "ready";
    function update() {
      let count = 0;
      for (const item of items) {
        const missing = item.querySelector("input[type=checkbox]:not(:checked)");
        const damage = item.querySelector("select")?.value === "defect";
        const note = item.querySelector("textarea");
        const complete = !missing && !damage;
        item.classList.toggle("checked", complete);
        if (note) {
          note.required = !complete;
          note.closest("label").hidden = complete && !note.value;
        }
        if (complete) count++;
      }
      document.querySelector(".progress-label").textContent = issuing
        ? "Сверено " + count + " из " + items.length
        : count === items.length ? "Без замечаний" : "На проверку · " + (items.length - count);
    }
    handover.addEventListener("change", update);
    update();
  }
})();
