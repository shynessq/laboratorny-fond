(() => {
  const root = document.documentElement;
  const key = "labfond.theme";
  const system = matchMedia("(prefers-color-scheme: dark)");
  const names = {system: "Системная", light: "Светлая", dark: "Тёмная"};
  let mode = "system";

  function paint(value) {
    mode = Object.hasOwn(names, value) ? value : "system";
    const dark = mode === "dark" || (mode === "system" && system.matches);
    root.dataset.theme = dark ? "dark" : "light";
    root.dataset.mode = mode;
    document.querySelector('meta[name="theme-color"]').content = dark ? "#1b1b1b" : "#f7f5f0";
    document.querySelectorAll("[data-theme-picker]").forEach(radio => radio.checked = radio.value === mode);
    document.querySelectorAll("[data-mode-label]").forEach(label => label.textContent = names[mode]);
  }
  try { mode = localStorage.getItem(key); } catch { /* use the OS preference */ }
  paint(mode);
  system.addEventListener("change", () => paint(mode));
  window.addEventListener("storage", event => {
    if (event.key === key || event.key === null) paint(event.newValue);
  });

  function closeDrop(drop, focus = false) {
    drop.open = false;
    if (focus) drop.querySelector("summary").focus();
  }
  function keepPurpose() {
    const form = document.querySelector("[data-draft-key]");
    if (form) {
      try { sessionStorage.setItem(form.dataset.draftKey, form.elements.purpose.value); }
      catch { /* storage is optional */ }
    }
  }
  document.addEventListener("change", event => {
    const el = event.target;
    if (el.matches("[data-theme-picker]")) {
      paint(el.value);
      try { localStorage.setItem(key, mode); } catch { /* keep the in-page choice */ }
    }
    if (el.matches("[data-lab-filter]")) {
      const field = el.form.elements.asset;
      field.value = "";
      for (const option of field.options) option.hidden = Boolean(el.value && option.value && option.dataset.lab !== el.value);
    }
    if (el.closest("[data-date-form]") && el.validity.valid) {
      keepPurpose(); el.form.requestSubmit();
    }
  });
  document.addEventListener("click", event => {
    for (const drop of document.querySelectorAll("details.drop[open]")) {
      if (!drop.contains(event.target)) closeDrop(drop);
    }
    const toggle = event.target.closest(".pw-toggle");
    if (toggle) {
      const input = document.getElementById(toggle.getAttribute("aria-controls"));
      const show = input.type === "password";
      input.type = show ? "text" : "password";
      toggle.setAttribute("aria-pressed", String(show));
      toggle.setAttribute("aria-label", show ? "Скрыть пароль" : "Показать пароль");
    }
    if (event.target.closest("[data-keep-draft]")) keepPurpose();
    if (event.target.closest("[data-date-form] button")) keepPurpose();
    const slot = event.target.closest("[data-inline-slot]");
    const form = document.getElementById("request");
    if (slot && form && !event.ctrlKey && !event.metaKey && !event.shiftKey) {
      event.preventDefault();
      form.elements.start.value = slot.dataset.start;
      form.elements.end.value = slot.dataset.end;
      document.querySelectorAll("[data-inline-slot]").forEach(s => s.removeAttribute("aria-current"));
      slot.setAttribute("aria-current", "true");
      form.scrollIntoView({block: "center"});
      form.elements.purpose.focus({preventScroll:true});
    }
  });
  document.addEventListener("keydown", event => {
    if (event.key === "Escape") {
      const drop = document.querySelector("details.drop[open]");
      if (drop) { event.preventDefault(); closeDrop(drop, true); }
    }
  });
  // Keep the suggested start usable while the student is writing a purpose.
  // Stop following the clock as soon as the start field is edited.
  function followImmediateStart(form) {
    const current = document.querySelector("[data-inline-slot][data-immediate]");
    if (!current) return;
    const origin = Number(form.dataset.serverTime) * 1000;
    const start = form.elements.start;
    const end = form.elements.end;
    const minute = 60_000;
    const initialMinute = Math.floor(origin / minute);
    const baseTime = Date.parse(current.dataset.start + "Z");
    let following = start.value === current.dataset.start;
    start.addEventListener("input", () => { following = false; });
    current.addEventListener("click", () => { following = true; });
    const tick = () => {
      const elapsedMinutes = Math.floor((origin + performance.now()) / minute) - initialMinute;
      const value = new Date(baseTime + elapsedMinutes * minute).toISOString().slice(0, 16);
      if (value >= current.dataset.end) {
        current.removeAttribute("aria-current");
        current.removeAttribute("data-inline-slot");
        current.href = "?date=" + value.slice(0, 10) + "#schedule";
        current.setAttribute("data-keep-draft", "");
        current.textContent = "Обновить расписание";
        clearInterval(timer);
        return;
      }
      if (current.dataset.start === value) return;
      if (following && start.value === current.dataset.start && value < end.value) {
        start.value = value;
      }
      current.dataset.start = value;
      const time = current.querySelector(".slot-time");
      time.textContent = value.slice(11) + "–" + time.textContent.split("–")[1];
      current.setAttribute("aria-label", "Свободно " + time.textContent);
    };
    const timer = setInterval(tick, 1000);
  }

  document.addEventListener("DOMContentLoaded", () => {
    paint(mode);
    document.querySelectorAll("[data-date-form]").forEach(f => f.classList.add("enhanced"));
    const form = document.querySelector("[data-draft-key]");
    if (form) {
      try {
        const value = sessionStorage.getItem(form.dataset.draftKey);
        if (!form.elements.purpose.value && value) form.elements.purpose.value = value;
        sessionStorage.removeItem(form.dataset.draftKey);
      } catch { /* normal form submission remains available */ }
      const sync = () => {
        for (const slot of document.querySelectorAll("[data-inline-slot]")) {
          if (form.elements.start.value === slot.dataset.start && form.elements.end.value === slot.dataset.end)
            slot.setAttribute("aria-current", "true");
          else slot.removeAttribute("aria-current");
        }
      };
      sync();
      followImmediateStart(form);
      form.addEventListener("input", sync);
    }
  });
})();
