(() => {
  const form = document.getElementById("calendar-search");
  const date = form.elements.date;
  const filter = form.querySelector(".window-filter");

  // A picker selection should navigate immediately. Avoid submitting partial
  // dates when someone is typing a year one digit at a time.
  date.addEventListener("change", () => {
    if (date.validity.valid && date.value.length === 10 && Number(date.value.slice(0, 4)) >= 1000)
      form.requestSubmit();
  });
  // Keep the native picker for touch and keyboard use while allowing long names to wrap.
  const lab = form.elements.lab;
  const labName = form.querySelector(".lab-value span");
  const syncLab = () => { labName.textContent = lab.selectedOptions[0].textContent; };
  lab.closest("label").classList.add("enhanced");
  window.addEventListener("pageshow", syncLab);
  lab.addEventListener("change", () => {
    syncLab();
    form.requestSubmit();
  });
  filter.addEventListener("toggle", () => {
    if (!filter.open) {
      for (const input of filter.querySelectorAll("input")) input.value = input.defaultValue;
    }
  });

  document.querySelectorAll("[data-times]").forEach(link => {
    const dialog = document.getElementById(link.dataset.times);
    if (!dialog || !dialog.showModal) return;
    link.addEventListener("click", event => {
      if (event.ctrlKey || event.metaKey || event.shiftKey || event.altKey) return;
      event.preventDefault();
      dialog.showModal();
    });
  });
  document.querySelectorAll(".day-detail").forEach(dialog => {
    dialog.addEventListener("click", event => {
      const r = dialog.getBoundingClientRect();
      if (event.target === dialog && (event.clientX < r.left || event.clientX > r.right ||
          event.clientY < r.top || event.clientY > r.bottom)) dialog.close();
    });
  });
})();