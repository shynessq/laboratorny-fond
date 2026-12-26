(() => {
  const key = "labfond.theme";
  const system = window.matchMedia("(prefers-color-scheme: dark)");
  const modes = ["system", "light", "dark"];
  let preference = "system";
  try {
    preference = localStorage.getItem(key) || "system";
  } catch {
    // The current page still supports switching when storage is disabled.
  }

  function apply(value) {
    preference = modes.includes(value) ? value : "system";
    const dark = preference === "dark" || (preference === "system" && system.matches);
    document.documentElement.dataset.theme = dark ? "dark" : "light";
    document.querySelector('meta[name="theme-color"]').content = dark ? "#171619" : "#f7f6f5";
    for (const picker of document.querySelectorAll("[data-theme-picker]")) {
      picker.value = preference;
    }
  }

  apply(preference);
  system.addEventListener("change", () => apply(preference));
  window.addEventListener("storage", event => {
    if (event.key === key || event.key === null) apply(event.newValue);
  });
  document.addEventListener("change", event => {
    if (!event.target.matches("[data-theme-picker]")) return;
    apply(event.target.value);
    try {
      localStorage.setItem(key, preference);
    } catch {
      // Keep the selected theme for this page.
    }
  });
  document.addEventListener("DOMContentLoaded", () => {
    apply(preference);
    const account = document.querySelector("details.account");
    if (account) {
      document.addEventListener("click", event => {
        if (!account.contains(event.target)) account.open = false;
      });
      document.addEventListener("keydown", event => {
        if (event.key === "Escape" && account.open) {
          account.open = false;
          account.querySelector("summary").focus();
        }
      });
    }
  });
})();
