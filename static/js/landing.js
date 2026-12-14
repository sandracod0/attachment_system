/*
 * Landing page behaviour (vanilla JavaScript, no framework).
 *  1. Fade sections in as they scroll into view
 *  2. Give the sticky navigation a border once the page scrolls
 *  3. Highlight the navigation link of the section being read
 *  4. Close the mobile menu after a link is chosen
 *  5. "Coming soon" message for placeholder links (social media)
 * Everything still works without JavaScript: content is only hidden for the
 * fade-in when the "js-lp" class is present (set in the page <head>).
 */
(function () {
  "use strict";

  const reduceMotion = window.matchMedia("(prefers-reduced-motion: reduce)").matches;

  // ---- 1. Reveal on scroll ------------------------------------------------
  const revealItems = document.querySelectorAll(".lp-reveal");
  const showAll = function () { revealItems.forEach(function (el) { el.classList.add("is-visible"); }); };
  if (reduceMotion || !("IntersectionObserver" in window)) {
    showAll();
  } else {
    const revealObserver = new IntersectionObserver(function (entries) {
      entries.forEach(function (entry) {
        if (entry.isIntersecting) {
          entry.target.classList.add("is-visible");
          revealObserver.unobserve(entry.target);
        }
      });
    }, { rootMargin: "0px 0px -8% 0px", threshold: 0.12 });
    revealItems.forEach(function (el) { revealObserver.observe(el); });
    // Safety net: if someone jumps straight to the footer, nothing stays hidden.
    window.addEventListener("hashchange", showAll, { once: true });
  }

  // ---- 2. Navigation border on scroll -------------------------------------
  const nav = document.getElementById("lp-nav");
  if (nav) {
    const onScroll = function () { nav.classList.toggle("is-scrolled", window.scrollY > 8); };
    onScroll();
    window.addEventListener("scroll", onScroll, { passive: true });
  }

  // ---- 3. Highlight the current section in the navigation -----------------
  const spyLinks = Array.from(document.querySelectorAll("[data-spy]"));
  if (spyLinks.length && "IntersectionObserver" in window) {
    const setActive = function (id) {
      spyLinks.forEach(function (link) {
        const active = link.getAttribute("data-spy") === id;
        link.classList.toggle("is-active", active);
        if (active) { link.setAttribute("aria-current", "location"); } else { link.removeAttribute("aria-current"); }
      });
    };
    const spyObserver = new IntersectionObserver(function (entries) {
      entries.forEach(function (entry) { if (entry.isIntersecting) { setActive(entry.target.id); } });
    }, { rootMargin: "-45% 0px -50% 0px" });
    spyLinks.forEach(function (link) {
      const section = document.getElementById(link.getAttribute("data-spy"));
      if (section) { spyObserver.observe(section); }
    });
  }

  // ---- 4. Close the mobile menu after choosing a link ---------------------
  const menu = document.getElementById("lp-menu");
  if (menu && window.bootstrap) {
    menu.querySelectorAll('a[href^="#"]').forEach(function (link) {
      link.addEventListener("click", function () {
        if (menu.classList.contains("show")) { window.bootstrap.Collapse.getOrCreateInstance(menu).hide(); }
      });
    });
  }

  // ---- 5. Placeholder links -----------------------------------------------
  let toast = null;
  let toastTimer = null;
  document.querySelectorAll("[data-placeholder]").forEach(function (link) {
    link.addEventListener("click", function (e) {
      e.preventDefault();
      if (!toast) {
        toast = document.createElement("div");
        toast.className = "lp-toast";
        toast.setAttribute("role", "status");
        toast.setAttribute("aria-live", "polite");
        document.body.appendChild(toast);
      }
      toast.textContent = link.getAttribute("data-placeholder");
      toast.classList.add("is-shown");
      clearTimeout(toastTimer);
      toastTimer = setTimeout(function () { toast.classList.remove("is-shown"); }, 2600);
    });
  });
})();
