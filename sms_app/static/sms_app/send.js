// Compose form: number formatting, live validation, counter, sending state, "send another".
// The server re-checks everything; this only makes feedback instant.
(() => {
  const form = document.getElementById("sms-form");
  if (!form) return;

  const limits = JSON.parse(document.getElementById("sms-limits").textContent);
  const gsm = new Set(limits.gsm);
  const phone = document.getElementById("id_recipient");
  const box = document.getElementById("id_message");
  const counter = document.getElementById("message-counter");
  const countEl = counter.querySelector(".count");
  const maxEl = counter.querySelector(".max");
  const sendBtn = document.getElementById("send-btn");
  const announcer = document.getElementById("announcer");
  const iconTpl = document.getElementById("error-icon");
  const fields = {
    phone: { input: phone, field: document.getElementById("recipient-field"), error: document.getElementById("recipient-error") },
    box: { input: box, field: document.getElementById("message-field"), error: document.getElementById("message-error") },
  };

  const announce = text => { announcer.textContent = ""; requestAnimationFrame(() => { announcer.textContent = text; }); };

  function setError(f, message) {
    const had = f.field.classList.contains("has-error");
    f.field.classList.toggle("has-error", Boolean(message));
    f.input.closest(".control").classList.toggle("is-invalid", Boolean(message));
    f.input.setAttribute("aria-invalid", Boolean(message));
    if (message) {
      if (f.error.textContent.trim() !== message) {
        f.error.replaceChildren(iconTpl.content.cloneNode(true), Object.assign(document.createElement("span"), { textContent: message }));
      }
    } else if (had) {
      // let the fade-out finish before emptying, so the text doesn't vanish mid-transition
      setTimeout(() => { if (!f.field.classList.contains("has-error")) f.error.replaceChildren(); }, 200); // just past --t2
    }
  }

  const shake = el => { el.classList.remove("shake"); void el.offsetWidth; el.classList.add("shake"); };

  // ---------- Phone ----------

  function phoneDigits(raw) {
    let d = raw.replace(/[^0-9]/g, "");
    if (raw.trim().startsWith("+63") || (d.startsWith("63") && d.length > 10)) d = d.slice(2);
    if (d.startsWith("0")) d = d.slice(1);
    return d.slice(0, 10);
  }

  // final = blur/submit: also report states that are only "not finished yet"
  function phoneProblem(d, final) {
    if (d && d[0] !== "9") return "Mobile numbers start with 9, like 917 123 4567.";
    if (!final) return "";
    if (!d) return "Enter the recipient's mobile number.";
    if (d.length < 10) return `That's ${d.length} of 10 digits. Add ${10 - d.length} more.`;
    return "";
  }

  function checkPhone(final) {
    const raw = phone.value;
    const hadLetters = /[^0-9\s+]/.test(raw);
    const d = phoneDigits(raw);
    const formatted = [d.slice(0, 3), d.slice(3, 6), d.slice(6)].filter(Boolean).join(" ");
    if (phone.value !== formatted) phone.value = formatted;
    const showing = fields.phone.field.classList.contains("has-error");
    const problem = phoneProblem(d, final || showing);
    setError(fields.phone, hadLetters ? "Only numbers can go here." : problem);
    return phoneProblem(d, true);
  }

  // ---------- Message ----------

  let lastMax = limits.max;

  function messageState() {
    const text = box.value.trim();
    const unicode = [...text].some(c => !gsm.has(c));
    const max = unicode ? limits.unicodeMax : limits.max;
    // .length counts UTF-16 units, like the phone network and the server: most emoji count as 2
    return { count: text.length, max, unicode };
  }

  function messageProblem(s, final) {
    if (s.count > s.max) {
      return s.unicode
        ? `Too long for one SMS with emoji: ${s.count} of ${s.max} characters.`
        : `Too long for one SMS: ${s.count} of ${s.max} characters.`;
    }
    if (final && !s.count) return "Write a message first.";
    return "";
  }

  function checkMessage(final) {
    const s = messageState();
    const left = s.max - s.count;
    countEl.textContent = s.count;
    maxEl.textContent = s.max;
    counter.classList.toggle("is-near", left >= 0 && left <= 10);
    counter.classList.toggle("is-over", left < 0);

    if (s.max !== lastMax) {
      maxEl.classList.remove("pop"); void maxEl.offsetWidth; maxEl.classList.add("pop");
      announce(s.unicode ? "Emoji detected. This message can hold 70 characters." : "Limit is back to 160 characters.");
      lastMax = s.max;
    } else if (left === 10) {
      announce("10 characters left.");
    }

    const showing = fields.box.field.classList.contains("has-error");
    setError(fields.box, messageProblem(s, final || showing));
    return messageProblem(s, true);
  }

  // Auto-grow where CSS field-sizing isn't supported
  const autoGrow = !CSS.supports("field-sizing", "content");
  const grow = () => { if (autoGrow) { box.style.height = "auto"; box.style.height = `${box.scrollHeight}px`; } };

  phone.addEventListener("input", () => checkPhone(false));
  phone.addEventListener("blur", () => { if (phone.value) checkPhone(true); });
  box.addEventListener("input", () => { checkMessage(false); grow(); });
  box.addEventListener("blur", () => { if (box.value) checkMessage(true); });

  box.addEventListener("keydown", e => {
    if (e.key === "Enter" && (e.ctrlKey || e.metaKey)) { e.preventDefault(); form.requestSubmit(); }
  });

  form.addEventListener("submit", e => {
    const problems = [checkPhone(true), checkMessage(true)];
    if (problems.some(Boolean)) {
      e.preventDefault();
      [fields.phone, fields.box].forEach((f, i) => { if (problems[i]) shake(f.input.closest(".control")); });
      (problems[0] ? phone : box).focus();
      return;
    }
    // Valid: show the sending state and block a second submit (which would send twice)
    sendBtn.classList.add("is-busy");
    sendBtn.disabled = true;
    form.setAttribute("aria-busy", "true");
    announce("Sending your message…");
  });

  // Back/forward cache can restore the page mid-"Sending"
  window.addEventListener("pageshow", e => {
    if (!e.persisted) return;
    sendBtn.classList.remove("is-busy");
    sendBtn.disabled = false;
    form.removeAttribute("aria-busy");
  });

  // ---------- After a successful send ----------

  const sentState = document.getElementById("sent-state");
  const compose = document.getElementById("compose");
  if (sentState) {
    document.getElementById("sent-title").focus({ preventScroll: true });
    // "Send another" keeps the number; "Try again" (after a failure) keeps the message too
    const backToCompose = keepMessage => e => {
      e.preventDefault();
      const message = e.currentTarget.dataset.message; // read now: currentTarget is gone once the transition runs
      const swap = () => {
        sentState.hidden = true;
        compose.hidden = false;
        if (keepMessage) { box.value = message; checkMessage(false); grow(); }
        (keepMessage ? sendBtn : box).focus(); // after unhiding, or focus has nowhere to go
      };
      if (document.startViewTransition && !matchMedia("(prefers-reduced-motion: reduce)").matches) {
        document.startViewTransition(swap);
      } else {
        swap();
      }
    };
    document.getElementById("send-another").addEventListener("click", backToCompose(false));
    document.getElementById("try-again").addEventListener("click", backToCompose(true));
  }

  // Initial state (also covers values re-rendered after a server-side error)
  if (phone.value) checkPhone(fields.phone.field.classList.contains("has-error"));
  checkMessage(fields.box.field.classList.contains("has-error"));
  grow();
})();
