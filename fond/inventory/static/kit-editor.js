(() => {
  const panel = document.querySelector(".kit-editor");
  if (!panel) return;
  const lab = panel.querySelector("#picker-lab");
  const search = panel.querySelector(".picker-search");
  const input = search.elements.q;
  const list = panel.querySelector("[data-devices]");
  const basket = panel.querySelector(".kit-chosen");
  const template = panel.querySelector("#choice");
  const error = panel.querySelector("[data-picker-error]");
  const dialog = panel.querySelector(".change-lab");
  const choices = new Map([...basket.children].map(row => [row.querySelector("input").value, row]));
  let current = lab.value, timer, controller;

  function sync() {
    const filter = panel.querySelector("[data-in-set]");
    filter.closest("label").hidden = choices.size <= 5;
    if (choices.size <= 5) filter.value = "";
    filter.dispatchEvent(new Event("input"));
    for (const box of list.querySelectorAll("input")) box.checked = choices.has(box.value);
    panel.querySelectorAll("[data-count]").forEach(n => n.textContent = choices.size);
    panel.querySelector("[data-clear]").hidden = !choices.size;
    panel.querySelector("[data-minimum]").hidden = choices.size >= 2;
    panel.querySelector(".kit-basket button.primary").disabled = choices.size < 2;
    const all = list.querySelector("[data-page-add]");
    if (all) all.disabled = !list.querySelector("input:not(:checked)");
  }
  function add(box) {
    if (choices.has(box.value)) return;
    const row = template.content.firstElementChild.cloneNode(true);
    row.querySelector("input").value = box.value;
    row.querySelector("strong").textContent = box.dataset.title;
    row.querySelector("small").textContent = box.dataset.model + " · " + box.dataset.code;
    row.querySelector("button").setAttribute("aria-label", "Убрать " + box.dataset.code);
    choices.set(box.value, row);
    basket.append(row);
  }
  function remove(id) {
    choices.get(id)?.remove();
    choices.delete(id);
    sync();
  }
  async function load(page = 1, scroll = false) {
    clearTimeout(timer);
    controller?.abort();
    const run = controller = new AbortController();
    const url = new URL(search.action);
    url.search = new URLSearchParams({lab:current, q:input.value, page});
    error.hidden = true;
    list.setAttribute("aria-busy","true");
    list.inert = true;
    try {
      const response = await fetch(url, {signal: run.signal});
      if (response.redirected) return location.reload();
      if (!response.ok) throw new Error();
      const html = await response.text();
      if (run.signal.aborted) return;
      list.innerHTML = html;
      sync();
      if (scroll) search.scrollIntoView({block:"start"});
    } catch {
      if (run.signal.aborted) return;
      list.replaceChildren();
      error.textContent = "Не удалось получить приборы. Повторите поиск.";
      error.hidden = false;
    } finally {
      if (controller === run) {
        list.removeAttribute("aria-busy");
        list.inert = false;
      }
    }
  }
  function reset(next) {
    const clear = () => {
      choices.clear();
      basket.replaceChildren();
      sync();
      if (next !== current) {
        lab.value = current = next;
        input.value = "";
        load();
      }
    };
    if (!choices.size) return clear();
    dialog.returnValue = "stay";
    dialog.querySelector("p").textContent = next === current
      ? "Все выбранные приборы будут убраны из комплекта."
      : "Для другой лаборатории нужно выбрать приборы заново. Название сохранится.";
    dialog.addEventListener("close",()=>{ if (dialog.returnValue === "confirm") clear(); },{once:true});
    dialog.showModal();
  }
  lab.addEventListener("change", () => {
    const next = lab.value;
    lab.value = current;
    if (next !== current) reset(next);
  });
  search.addEventListener("submit", e => {e.preventDefault();load()});
  input.addEventListener("input", () => {
    clearTimeout(timer);
    controller?.abort();
    timer = setTimeout(()=>load(),220);
  });
  list.addEventListener("change", e => {
    if (!e.target.matches("input")) return;
    if (e.target.checked) add(e.target);
    else remove(e.target.value);
    sync();
  });
  list.addEventListener("click", e => {
    const button = e.target.closest("button");
    if (!button) return;
    if (button.dataset.page) load(button.dataset.page,true);
    if (button.hasAttribute("data-page-add")) {
      list.querySelectorAll("input:not(:checked)").forEach(add);
      sync();
    }
    if (button.hasAttribute("data-reset")) {input.value = "";input.focus();load()}
  });
  basket.addEventListener("click", e => {
    if (e.target.closest("button")) remove(e.target.closest(".choice").querySelector("input").value);
  });
  panel.querySelector("[data-clear]").addEventListener("click",()=>reset(current));
  if ("IntersectionObserver" in window) {
    const observer = new IntersectionObserver(([entry]) => {
      panel.classList.toggle("in-basket",entry.isIntersecting);
    }, {rootMargin:"0px 0px -110px 0px"});
    observer.observe(panel.querySelector(".kit-basket"));
  }
  sync();
})();
