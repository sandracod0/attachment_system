/* Loaded in <head> before the page is drawn: marks that JavaScript is running,
   so the landing page only hides its fade-in content when it can show it again.
   Kept as a file (not an inline <script>) so the Content-Security-Policy can
   forbid all inline scripts. */
document.documentElement.classList.add("js-lp");
