(() => {
  const root = document.querySelector("[data-updates]");
  if (!root) return;
  const sync = root.querySelector("[data-sync]");
  const calendar = root.querySelector(".planner");
  const loans = root.querySelector("#current-loans");
  const toast = root.querySelector("[data-watch-toast]");
  const waiting = root.querySelector("[data-watch-list]");
  const bell = document.querySelector("[data-unread]");
  if (!calendar && !toast && !bell) return;
  const url = root.dataset.updates + (calendar || loans ? "?calendar=1" : waiting ? "?waiting=1" : "");
  const key = "fund.ready." + root.dataset.owner;
  const load = () => {
    try { return JSON.parse(sessionStorage.getItem(key) || "[]"); } catch { return []; }
  };
  let known = load(), signature = "", pending = false, timer, toastTimer;
  if (sync) {
    sync.hidden = false;
    sync.addEventListener("click", () => tick(true));
  }
  toast?.querySelector("button").addEventListener("click", () => { toast.hidden = true; });

  function notifications(data) {
    if (bell) {
      bell.hidden = !data.unread;
      bell.textContent = data.unread > 99 ? "99+" : data.unread;
      bell.closest("a").setAttribute("aria-label",data.unread ? "Уведомления, непрочитанных "+data.unread : "Уведомления");
      const news = root.querySelector("[data-inbox-changed]");
      if (news) news.hidden = Number(news.dataset.inboxChanged) === data.unread;
    }
    const ids = data.available.map(a => a.id);
    for (const badge of document.querySelectorAll("[data-ready-count]")) {
      badge.hidden = !ids.length;
      badge.textContent = ids.length;
      badge.setAttribute("aria-label", "Освободилось интервалов: " + ids.length);
    }
    const news = data.available.filter(a => !known.includes(a.id));
    if (toast && !waiting && news.length) {
      toast.querySelector("small").textContent = news.length === 1 ? news[0].name : "Доступно интервалов: " + news.length;
      toast.dataset.watch = news[0].id;
      toast.hidden = false;
      clearTimeout(toastTimer);
      toastTimer = setTimeout(() => { toast.hidden = true; }, 12000);
    }
    if (toast && !ids.includes(Number(toast.dataset.watch))) toast.hidden = true;
    known = ids;
    try { sessionStorage.setItem(key, JSON.stringify(ids)); } catch {}
  }

  async function refreshList(data, force) {
    const next = JSON.stringify([data.watching, data.available, data.blocked, data.now]);
    if (next === signature && !force) return;
    const response = await fetch(location.href, {headers: {"X-Calendar":"waiting"},cache:"no-store",signal:AbortSignal.timeout(12000)});
    if (!response.ok || response.redirected) throw Error();
    const html = await response.text();
    const expanded = [...waiting.querySelectorAll("details[open]")].map(node => node.closest("article").dataset.watch);
    const focus = document.activeElement;
    const wasOn = focus.closest("[data-watch]")?.dataset.watch;
    waiting.innerHTML = html;
    for (const id of expanded) {
      const node = waiting.querySelector('[data-watch="' + id + '"] details');
      if (node) node.open = true;
    }
    if (wasOn) waiting.querySelector('[data-watch="' + wasOn + '"] ' + focus.tagName)?.focus({preventScroll:true});
    signature = next;
  }

  async function refreshLoans(data) {
    if (loans.dataset.version === data.version) return;
    const response = await fetch(location.href,{cache:"no-store",signal:AbortSignal.timeout(12000)});
    if (!response.ok || response.redirected) throw Error();
    const doc = new DOMParser().parseFromString(await response.text(),"text/html");
    const fresh = doc.getElementById("current-loans");
    if (!fresh || fresh.closest("[data-owner]").dataset.owner!==root.dataset.owner) return;
    const active = document.activeElement;
    const id = active.closest("[data-loan]")?.dataset.loan;
    const link = active.getAttribute("href");
    for (const opened of loans.querySelectorAll("[data-loan] details[open]")) {
      const row = fresh.querySelector('[data-loan="'+opened.closest("[data-loan]").dataset.loan+'"] details');
      if (row) row.open = true;
    }
    loans.replaceChildren(...fresh.childNodes);
    loans.dataset.version = fresh.dataset.version;
    if (id) {
      const row = loans.querySelector('[data-loan="'+id+'"]');
      const control = link ? [...(row?.querySelectorAll("a") || [])].find(a=>a.getAttribute("href")===link) : row?.querySelector("summary");
      control?.focus({preventScroll:true});
    }
  }

  function report(text, failed) {
    if (!sync) return;
    sync.querySelector("span").textContent = text;
    sync.classList.toggle("offline",failed);
  }

  async function tick(force = false) {
    if (pending || document.hidden) return;
    pending = true;
    clearTimeout(timer);
    try {
      const response = await fetch(url, {cache:"no-store", signal:AbortSignal.timeout(12000)});
      if (!response.ok || response.redirected) throw Error();
      const data = await response.json();
      if (String(data.owner) !== root.dataset.owner) {
        location.reload();
        return;
      }
      notifications(data);
      if (loans) await refreshLoans(data);
      if (waiting) await refreshList(data, force);
      if (calendar) await window.refreshCalendar(data,force);
      report("Обновлено в " + data.now.slice(11),false);
    } catch {
      report("Нет связи · повторить",true);
    } finally {
      pending=false;
      timer=setTimeout(tick,calendar || waiting || loans ? 5000 : 12000);
    }
  }
  document.querySelector("[data-watch-set]")?.addEventListener("click", event => {
    const form=document.querySelector("#request");
    if (!form) return;
    const url=new URL(event.currentTarget.href);
    for (const field of ["start","end"]) url.searchParams.set(field,form.elements[field].value);
    event.currentTarget.href=url.href;
  });
  document.addEventListener("visibilitychange", () => { if (!document.hidden) tick(); });
  window.addEventListener("pageshow", () => tick());
  window.addEventListener("online", () => tick(true));
})();
