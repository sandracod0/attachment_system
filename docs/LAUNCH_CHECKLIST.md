# Launch checklist: the 20 "vibe coding" red flags, checked for DAMS

DAMS is a **server-rendered Django site** (not an API-only app, not React/Vite), so the
frontend items apply too. Each item below was checked with an automated audit that signs in
as every role and visits all 41 pages, plus tests in `landing/tests/test_seo.py`.

| # | Red flag | Status | How DAMS handles it |
|---|---|---|---|
| 1 | `*.vercel.app` URL | ⏳ at deploy | Host on a real domain (e.g. a university subdomain). Then set `SITE_URL`, `ALLOWED_HOSTS` and `CSRF_TRUSTED_ORIGINS` in `.env`. |
| 2 | View-source empty | ✅ | Django renders the full HTML on the server; "View source" shows the whole page. |
| 3 | No 404 page | ✅ | `templates/404.html`, `403.html`, `500.html`. Tested with `DEBUG=False` (`ErrorPagesTests`). Django only uses them when `DEBUG=False`. |
| 4 | Vite + React in the browser | ✅ N/A | Django templates, Bootstrap and small vanilla-JS files. |
| 5 | Same page titles | ✅ | Every template sets `{% block title %}`; the audit found no duplicates. Format: "Page · DAMS". |
| 6 | No meta description | ✅ | `base.html` has a default `{% block meta_description %}`; the landing and sign-in pages have their own. |
| 7 | No og:image | ✅ | `static/img/og-image.png` (1200×630) plus the Open Graph and Twitter tags in `templates/partials/_seo.html`. |
| 8 | No structured data | ✅ | schema.org JSON-LD (`WebSite` + `SoftwareApplication`) on the landing page, built in `landing/views.py`. |
| 9 | Multiple H1s | ✅ | Audit: exactly one `<h1>` on every page. |
| 10 | No H1 | ✅ | Same audit. |
| 11 | No canonical tag | ✅ | `<link rel="canonical">` on public pages (landing, sign-in). Private pages are `noindex` instead. |
| 12 | No llms.txt | ✅ | `/llms.txt`: a Markdown summary for AI assistants, generated from `landing/content.py`. |
| 13 | AI blocked in robots.txt | ✅ | `/robots.txt` allows all crawlers (`User-agent: *`, `Allow: /`), blocks only login-only areas, and links the sitemap. |
| 14 | No favicon | ✅ | SVG icon, `/favicon.ico` (16/32/48 px), Apple touch icon and a web app manifest (`/site.webmanifest`). |
| 15 | No sitemap.xml | ✅ | `/sitemap.xml` via `django.contrib.sitemaps`, listing the public pages. |
| 16 | No lang attribute | ✅ | `<html lang="en">` on every page, including the stand-alone 500 page. |
| 17 | Missing alt text | ✅ | The audit found no `<img>` without `alt`. Decorative icons are `aria-hidden`; the hero preview has a text description. |
| 18 | Source maps exposed | ✅ | DAMS ships no source maps. The stray `sourceMappingURL` comments in Bootstrap's files were removed (they caused 404s in developer tools). |
| 19 | Console errors | ✅ | Audit: no console errors or failed requests on any DAMS page, including under the new Content-Security-Policy. |
| 20 | Massive JS bundles | ✅ | About 65 KB gzipped in total (Bootstrap 23 KB + anime.js 39 KB + our code 3 KB). The landing page skips anime.js (about 26 KB). |

## Security headers added

| Header | What it does |
|---|---|
| `Content-Security-Policy` | The browser only runs scripts, styles, fonts and images from this site, and only submits forms to it. There are no inline scripts (all JavaScript is in `/static/js/`), so an injected `<script>` would not run. Set in `core/middleware.py`. |
| `Permissions-Policy` | Turns off camera, microphone, location, payment and USB access, which DAMS never uses. |
| `X-Frame-Options: DENY` + `frame-ancestors 'none'` | Other sites cannot embed DAMS in a frame (stops "clickjacking"). |
| `X-Content-Type-Options: nosniff` | Browsers must trust the declared file type, so an upload cannot be run as a script. |
| `Referrer-Policy: same-origin` | Addresses of DAMS pages are not leaked to other websites. |
| `Strict-Transport-Security` (with `SECURE_SSL=True`) | Browsers will only connect over HTTPS. |
| `/.well-known/security.txt` | Tells security researchers whom to contact (`SECURITY_CONTACT_EMAIL` in `.env`). |

## Before going live

1. **Domain and HTTPS:** set in `.env`:
   ```
   DEBUG=False
   SITE_URL=https://dams.your-university.ac.ke
   ALLOWED_HOSTS=dams.your-university.ac.ke
   CSRF_TRUSTED_ORIGINS=https://dams.your-university.ac.ke
   SECURE_SSL=True
   SECURITY_CONTACT_EMAIL=attachments@your-university.ac.ke
   ```
2. **Static files:** run `python manage.py collectstatic` and serve `/static/` from the web server (Nginx) or WhiteNoise, with gzip/brotli compression.
3. **Never serve `/media/` publicly.** Uploaded files are only downloaded through DAMS's permission-checked view.
4. **Real email:** configure SMTP (see `docs/EMAIL_SETUP.md`).
5. **Check:** run `python manage.py check --deploy` (only the optional HSTS-preload note should remain) and `python manage.py test`.
6. **Search engines:** add the site to Google Search Console and Bing Webmaster Tools, and submit `https://…/sitemap.xml`.
7. **Preview the share card** with the LinkedIn Post Inspector or the Facebook Sharing Debugger after deploying (they cache old images).
8. **Backups:** schedule a daily `mysqldump` of the database and a copy of the `media/` folder.
9. **Replace placeholders:** contact details in `landing/content.py`, and the assessment criteria marked "[placeholder]".
