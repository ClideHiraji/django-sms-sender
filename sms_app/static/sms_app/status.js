// Poll /status/ while any message is still on its way, and swap in the updated status pills.
(() => {
  const EVERY_MS = 3000;
  const GIVE_UP_AFTER = 60; // about 3 minutes; the History page re-checks on every visit anyway
  let tries = 0;

  const tracking = () => [...document.querySelectorAll('[data-status-id][data-tracking="true"]')];
  // The result screen mirrors its pill's state so the whole screen (icon, title, buttons) follows TextBee
  const follow = pill => {
    const holder = pill.closest("[data-follow-status]");
    if (holder) holder.dataset.state = pill.dataset.state;
  };

  async function poll() {
    const els = tracking();
    if (!els.length) return;
    if (++tries > GIVE_UP_AFTER) {
      document.querySelectorAll("[data-follow-status]").forEach(h => { h.dataset.timedOut = "true"; });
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

  if (tracking().length) setTimeout(poll, 1500);
})();
