(() => {
  const page = document.querySelector("[data-updates]");
  if (!page) return;

  // POSTs express a desired state, so retries cannot undo a saved bookmark.
  page.addEventListener("submit", async event => {
    const form = event.target;
    if (!form.matches(".bookmark") || form.closest(".saved-list")) return;
    event.preventDefault();
    const button = form.querySelector("button");
    if (button.disabled) return;
    const body = new FormData(form);
    body.set("save", button.value);
    button.disabled = true;
    try {
      const response = await fetch(form.action, {
        method:"POST", body, headers:{"X-Favorite":"1"}, signal:AbortSignal.timeout(10000)
      });
      if (!response.ok || response.redirected) throw Error();
      const {saved, count} = await response.json();
      button.value = saved ? "0" : "1";
      button.title = saved ? "Убрать из избранного" : "В избранное";
      button.setAttribute("aria-label",button.title+" · "+button.dataset.label);
      button.setAttribute("aria-pressed",String(saved));
      for (const badge of page.querySelectorAll("[data-saved-count]")) {
        badge.textContent = count;
        badge.hidden = !count;
      }
      page.querySelector(".bookmark-error")?.remove();
    } catch {
      const error = page.querySelector(".bookmark-error") || document.createElement("p");
      error.className = "bookmark-error notice error";
      error.setAttribute("role","alert");
      error.textContent = "Не удалось изменить избранное. Проверьте соединение и повторите.";
      page.prepend(error);
      setTimeout(()=>error.remove(),5500);
    } finally {
      button.disabled = false;
    }
  });

  const extension = page.querySelector(".extension-form");
  if (extension) {
    const input = extension.elements.until;
    const choices = extension.querySelectorAll("[data-until]");
    const reflect = () => {
      for (const chip of choices) chip.setAttribute("aria-pressed",String(chip.dataset.until === input.value));
    };
    for (const chip of choices) chip.onclick = () => {
      input.value = chip.dataset.until;
      reflect();
    };
    input.addEventListener("input", reflect);
    reflect();
  }
  window.addEventListener("pageshow",event=>{
    if (event.persisted && page.querySelector(".bookmark,.extension-panel,.loan-list,.inbox-page")) location.reload();
  });
})();
