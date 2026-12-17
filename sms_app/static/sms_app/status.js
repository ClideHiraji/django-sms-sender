// Poll /status/ while any message is still on its way, and swap in the updated status pills.
(() => {
  const EVERY_MS = 3000;
  const GIVE_UP_AFTER = 60; // about 3 minutes; the History page re-checks on every visit anyway
  let tries = 0;

  const tracking = () => [...document.querySelectorAll('[data-status-id][data-tracking="true"]')];
  // The result screen mirrors its pill's state so the whole screen (icon, title, buttons) follows TextBee
  const follow = pill => {
    const holder = pill.closest("[data-follow-status]");
    if (!holder) return;
    holder.dataset.state = pill.dataset.state;
    const reason = holder.querySelector(".sent-reason"); // a send that fails later shows the phone's reason too
    if (reason) reason.textContent = pill.querySelector(".item-detail")?.textContent || "";
  };

  async function poll() {
    const els = tracking();
    if (!els.length) { setTimeout(poll, EVERY_MS); return; } // a live search may hide them for a moment
    if (++tries > GIVE_UP_AFTER) {
      document.querySelectorAll("[data-follow-status]").forEach(h => { h.dataset.timedOut = "true"; });
      running = false;
      return;
    }
    try {
      const ids = els.map(el => el.dataset.statusId).join(",");
      const res = await fetch(`/status/?ids=${ids}`, { headers: { Accept: "application/json" } });
      if (res.ok) {
        const pills = await res.json();
        for (const el of els) {
          const html = pills[el.dataset.statusId];
          if (!html) continue;
          const next = document.createRange().createContextualFragment(html.trim()).firstElementChild;
          if (next.innerHTML !== el.innerHTML) {
            next.classList.add("changed");
            el.replaceWith(next);
            follow(next);
          }
        }
      }
    } catch {
      // offline for a moment; try again next tick
    }
    setTimeout(poll, EVERY_MS);
  }

  let running = false;
  function start() {
    tries = 0;
    if (!running) { running = true; setTimeout(poll, 500); }
  }
  if (tracking().length) start();
  document.addEventListener("status:track", start); // send.js: a message just went out without a page load
})();
