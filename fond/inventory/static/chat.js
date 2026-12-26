const conversation = document.querySelector(".chat[data-open]");
if (conversation) {
  let pending = false;
  async function checkReplies() {
    if (pending || document.hidden || !conversation.hasAttribute("data-open")) return;
    pending = true;
    try {
      const cursor = conversation.lastElementChild?.dataset.message || "0";
      const response = await fetch("?after=" + encodeURIComponent(cursor), {cache: "no-store"});
      if (!response.ok || response.status === 204 || response.redirected) return;
      const update = await response.json();
      conversation.insertAdjacentHTML("beforeend", update.html);
      if (update.closed) {
        conversation.removeAttribute("data-open");
        document.querySelectorAll(".reply-actions").forEach(node => node.hidden = true);
        document.getElementById("closed-notice").hidden = false;
        const badge = document.querySelector(".pagehead .badge");
        badge.textContent = "Закрыто";
        badge.className = "badge good";
      }
    } catch {
      // The next check retries a transient network failure, keeping the draft intact.
    } finally { pending = false; }
  }
  window.setInterval(checkReplies, 8000);
  document.addEventListener("visibilitychange", checkReplies);
}

