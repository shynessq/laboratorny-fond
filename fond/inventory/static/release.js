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
          item.elements.revision.value = data.revision;
          control.setAttribute("aria-pressed", String(chosen));
          control.value = chosen ? "remove" : "add";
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

  const editor = document.querySelector(".kit-editor");
  if (editor) {
    const labs = [...editor.querySelectorAll(".lab-choice")];
    const update = () => {
      const used = labs.filter(lab => lab.querySelector(":checked"));
      for (const lab of labs) lab.disabled = used.length === 1 && !used.includes(lab);
      editor.querySelector("[data-picked-count]").textContent =
        "Выбрано " + editor.querySelectorAll(".lab-choice :checked").length;
    };
    editor.addEventListener("change", update);
    update();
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