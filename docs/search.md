# Search engines and link previews

What search engines may read, and what a shared link shows.

## Settings

`NEXT_PUBLIC_SITE_URL` is the public address of the website, e.g. `https://ackgate.example`. Only its
origin is used (any path is dropped). Empty means `http://localhost:3000`, so set it when hosting:
robots.txt, the sitemap, canonical links and the preview image all use it.

## What is public

| Address | Indexed | Where it comes from |
|---|---|---|
| `/`, `/status` | yes | `PUBLIC_PAGES` in `frontend/src/lib/site.ts`, listed in `/sitemap.xml` |
| `/login`, `/register` and the other sign-in pages | no (`noindex`, links followed) | `src/app/(auth)/layout.tsx` |
| Everything signed-in (`/orgs/...`, `/dashboard`, `/invite/...`) | no (`noindex, nofollow`, and disallowed in robots.txt) | `src/app/(app)/layout.tsx`, `src/app/robots.ts` |

A new public page goes in `PUBLIC_PAGES`. A new signed-in area lives under `(app)`, so it is kept
out without further work.

## Previews and structured data

- `src/app/opengraph-image.tsx` draws the 1200×630 preview image with the dark theme's colours
  (a test checks they are the tokens in `globals.css`).
- The home page carries `SoftwareApplication` structured data with the name, description and
  address only. Never add ratings, reviews, prices or download counts unless they are real and
  measured; a test refuses them.
