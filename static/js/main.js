/*
 * Small progressive-enhancement scripts. The site works fully without them;
 * they only add polish and convenience.
 *
 *  1. Staggered fade-in of page sections     (anime.js)
 *  2. Count-up numbers on dashboard cards     (anime.js)
 *  3. Spotlight glow that follows the mouse   (vanilla JS + CSS variables)
 *  4. Confirmation prompt for dangerous buttons (data-confirm)
 *  5. Show/hide role-specific fields on the "create user" form
 *  6. Live running total on the assessment form
 *  7. Show/hide password button
 *  8. "Caps Lock is on" warning on password fields
 *  9. Disable a form's submit button after the first click (no double submits)
 */
(function () {
  "use strict";

  const reduceMotion = window.matchMedia("(prefers-reduced-motion: reduce)").matches;
  // `anime` is the global created by anime.umd.min.js (v4 API).
  const hasAnime = typeof window.anime !== "undefined" && !reduceMotion;

  // ---- 1. Staggered reveal -------------------------------------------------
  if (hasAnime) {
    document.documentElement.classList.add("js-anim");
    const { animate, stagger } = window.anime;
    document.querySelectorAll("[data-reveal]").forEach(function (group) {
      const targets = group.classList.contains("reveal-self") ? [group] : Array.from(group.children);
      animate(targets, {
        opacity: [0, 1],
        translateY: [14, 0],
        duration: 650,
        delay: stagger(70),
        ease: "outCubic",
      });
    });
  }

  // ---- 2. Count-up numbers -------------------------------------------------
  document.querySelectorAll("[data-count]").forEach(function (el) {
    const target = parseInt(el.getAttribute("data-count"), 10) || 0;
    if (!hasAnime || target === 0) {
      el.textContent = target;
      return;
    }
    const counter = { value: 0 };
    window.anime.animate(counter, {
      value: target,
      duration: 1200,
      ease: "outExpo",
      onUpdate: function () { el.textContent = Math.round(counter.value); },
    });
  });

  // ---- 3. Spotlight cards --------------------------------------------------
  document.querySelectorAll(".spotlight-card").forEach(function (card) {
    card.addEventListener("pointermove", function (e) {
      const rect = card.getBoundingClientRect();
      card.style.setProperty("--mx", e.clientX - rect.left + "px");
      card.style.setProperty("--my", e.clientY - rect.top + "px");
    });
  });

  // ---- 4. Confirm dangerous actions ---------------------------------------
  document.addEventListener("submit", function (e) {
    const msg = e.target.getAttribute("data-confirm");
    if (msg && !window.confirm(msg)) {
      e.preventDefault();
    }
  });

  // Same idea for a single button (e.g. "Save and submit" next to "Save draft").
  document.addEventListener("click", function (e) {
    const button = e.target.closest("[data-confirm-click]");
    if (button && !window.confirm(button.getAttribute("data-confirm-click"))) {
      e.preventDefault();
    }
  });

  // Print buttons ([data-print]) - no inline onclick, so the CSP can block inline scripts.
  document.addEventListener("click", function (e) {
    if (e.target.closest("[data-print]")) { window.print(); }
  });

  // ---- 5. Role-specific fields on the user form ----------------------------
  const roleSelect = document.getElementById("id_role");
  if (roleSelect) {
    const sections = document.querySelectorAll("[data-role-section]");
    const update = function () {
      sections.forEach(function (section) {
        const roles = section.getAttribute("data-role-section").split(" ");
        section.hidden = !roles.includes(roleSelect.value);
      });
    };
    roleSelect.addEventListener("change", update);
    update();
  }

  // ---- 6. Live assessment total --------------------------------------------
  // Only a convenience for the supervisor: the real total is always
  // calculated again on the server when the form is saved.
  const scoreInputs = document.querySelectorAll(".score-input");
  const totalEl = document.getElementById("live-total");
  if (scoreInputs.length && totalEl) {
    const recalc = function () {
      let total = 0;
      scoreInputs.forEach(function (input) {
        const value = parseFloat(input.value);
        const max = parseFloat(input.getAttribute("data-max"));
        input.classList.toggle("is-invalid", !isNaN(value) && (value < 0 || value > max));
        if (!isNaN(value)) { total += value; }
      });
      totalEl.textContent = Math.round(total * 100) / 100;
    };
    scoreInputs.forEach(function (input) { input.addEventListener("input", recalc); });
    recalc();
  }

  // ---- 7. Show/hide password -----------------------------------------------
  document.querySelectorAll("[data-password-toggle]").forEach(function (button) {
    const input = document.getElementById(button.getAttribute("data-password-toggle"));
    if (!input) { return; }
    button.hidden = false;  // only shown when JavaScript can make it work
    button.addEventListener("click", function () {
      const show = input.type === "password";
      input.type = show ? "text" : "password";
      button.setAttribute("aria-pressed", String(show));
      button.setAttribute("aria-label", show ? "Hide password" : "Show password");
      button.querySelector("i").className = show ? "bi bi-eye-slash" : "bi bi-eye";
      input.focus();
    });
  });

  // ---- 8. Caps Lock warning ------------------------------------------------
  const capsWarning = document.getElementById("caps-warning");
  if (capsWarning) {
    document.querySelectorAll('input[type="password"]').forEach(function (input) {
      const check = function (e) {
        if (e.getModifierState) { capsWarning.hidden = !e.getModifierState("CapsLock"); }
      };
      input.addEventListener("keydown", check);
      input.addEventListener("keyup", check);
      input.addEventListener("blur", function () { capsWarning.hidden = true; });
    });
  }

  // ---- 9. Submit once ------------------------------------------------------
  document.querySelectorAll("form[data-submit-once]").forEach(function (form) {
    form.addEventListener("submit", function () {
      const button = form.querySelector('button[type="submit"]');
      if (!button) { return; }
      // Wait one tick so the browser sends the form before the button is disabled.
      setTimeout(function () {
        button.disabled = true;
        const text = button.getAttribute("data-loading-text");
        if (text) {
          button.innerHTML = '<span class="spinner-border spinner-border-sm me-2" aria-hidden="true"></span>' + text;
        }
      }, 0);
    });
  });
})();
