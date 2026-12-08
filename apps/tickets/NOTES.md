# Notes

## Decisions

- **DB store only** (owner ruling): one image table, `image_db`, with `content` and
  `thumb_content` as `type: binary` (Postgres `bytea`). No `storage` column, no
  `local_files` or `s3` datasources. Deleting a row deletes its bytes, so delete_ticket
  and cleanup_drafts have no file step that could fail.
- **One Postgres datasource, no datasource rules.** The session and identity tables need
  a datasource without `invariants:`; every ruled table carries its own rule on `id`.
- **People.** `user` (physical `app_user`) is the identity table; only the desktop opens
  it. `person` is a read-only second key over the same rows (`deny:` every write) for
  pickers and names. Users are added on the desktop (`add_user`: insert, then
  `session.set_password`).
- **Session `uid` is text.** `session.set_password` binds the identity id as text when it
  signs the person out, which Postgres refuses against a bigint column (FEEDBACK.md). The
  session table's `uid` is text with no foreign key, and rules read
  `parse_int(session.uid)`.
- **Rules as in spec §17, with three changes forced by the framework:**
  - `ticket` reads its members through `ticket_access`, a read-only second key over
    `ticket_member` whose rule is `user_id = me`. Through `ticket_member` itself the two
    rules would reach each other through relations, which is refused as a cycle.
  - A rule's `exists()` follows has_many only, so `ticket_member` and `image_db` reach
    their ticket through `of_ticket: { kind: has_many, keys: { id: ticket_id } }`.
  - `t.where(a).where(b)` doesn't chain inside a relation closure; the image rule uses
    `and(t.where(..), t.where(..))`.
- **Adding yourself is refused** (`ticket_member` before_insert). The set is judged on the
  stored rows after the write, so a membership row for yourself would put its own ticket
  into your set: without the check a stranger could join any ticket.
- **Action exceptions.** Scenario memory refuses `or()`, so no scenario can build
  `ticket` or `image_db` as a signed-in user. The actions that touch them (start_upload,
  confirm_upload, delete_draft, make_thumbnail, save_ticket, delete_ticket) are excepted
  from those rules, and each body checks ownership and membership itself. Scenarios prove
  those checks; access tests prove the rules on every other path. add_member keeps the
  rule (no exception).
- **Drafts.** `draft_image` is the API's read-only view (own drafts, `ticket_id` null),
  served by id only (`api: { list: false }`). Uploads write `image_db`.
- **Upload checks.** confirm_upload compares `head`'s size with the announced size and
  sniffs the first bytes (JPEG, PNG, WebP magic) against the announced type.
- **Images show through media routes** (VAN-708), not signed URLs: `api/tickets.yaml`
  `media:` serves `/media/thumbs/<id>` (`thumb_content`) and `/media/images/<id>`
  (`content`), both `signed_in`. The server reads the `image_db` row as the requester,
  through its rule, so a draft is its uploader's alone and an attached image follows its
  ticket. The rows come from the read-only `images` entity (filter `ticket_id`); the
  pages build `media.thumbs + id`. `ticket_images`, `draft_urls` and make_thumbnail's
  `thumb_url` are gone; `draft_image` lost its binary columns (they were there for
  `draft_urls`). The desktop's Open original/thumbnail still use `get_url`.
- **The media cookie.** `<img>` can't send the token, so the page posts it to
  `POST /v1/session/cookie` (`setMediaCookie`, `db.ts`). `SignInGate` does it for every
  token it sees (sign-in, a reload, a test's injected token) and holds the pages until it
  answers, so no image asks without the cookie. The API serves the page, so every path
  stays relative (no Vite proxy, no API prefix). Sign out (new `sign_out` action, button
  in the header) ends the session, then `DELETE /v1/session/cookie`.
- **files_route.base_url is a literal** (`http://127.0.0.1:<port>`): the Dev app gives the
  API a free port on every run, and `profiles.local` takes no extra keys. Update it after
  a restart. Only uploads (`presign_put`) and the desktop's Open actions use it now; the
  web app keeps just the path of the PUT URL.
- **Epoch, safe against concurrent saves.** There is no compare-and-set patch (ADR 0020).
  save_ticket's first write to the ticket (`saved_at: now()`) takes the row's lock for the
  rest of the atomic run; the `get` after it is a new statement, so under READ COMMITTED it
  sees every save committed before the lock was granted. A second save from the same epoch
  waits on the lock, then reads the raised epoch and fails; its rollback undoes the lock
  write. Proved live with `tests/epoch_race.sh` (a psql transaction that raises the epoch
  and holds the row): the save waited 3.9 s, then failed "saved by someone else", and
  the other editor's title stood.
- **Thumbnails.** One `magick` cmd datasource runs `scripts/thumbnail <in> <out>`
  (`-thumbnail 320x320>` plus the logo bottom right), which picks where ImageMagick runs:
  the `tickets-magick` container when docker reaches it (the desktop), else a local
  `magick` or `convert` (the cloud image). One datasource and no per-profile switch was
  simpler than two datasources (plan 5 Task 4's choice). On the desktop the files go in and
  out with `docker cp`: Colima shares only the home folder with its VM, and the desktop's
  temp dir is under `/var/folders`, so a same-path bind mount can't work even with the app
  under `$HOME`. The container's logo is baked in (`docker/magick/Dockerfile`).
  make_thumbnail writes over a second `save_to_file` copy, so the scenario stub of
  `render_thumbnail` leaves a copy of the original as the "thumbnail". The cmd table
  refuses any path outside a run's temp dir.
- **Descriptions** are cleaned with `html::text`, then every `![…](…)` that isn't an
  `image:<uuid>` token is dropped (`lib/tokens.rhai`).

## Acceptance (spec §17, DB store only)

| # | Check | Result | Evidence |
|---|---|---|---|
| 1 | The admin creates a user, who signs in and creates a ticket; a non-admin can't create users | pass | desktop Users → Add user (ui_interact), then `sign_in` as the new user (live); e2e "a saved ticket shows its images…" and scenario `save.yaml#new-ticket` create tickets; access `user.yaml` "no signed-in session creates a user" (all four identities). The admin is the desktop (deviation below) |
| 2 | A stranger gets nothing (list, by id); the assignee becomes a member; a member adds another user; no path removes yourself | pass | access `tickets.yaml` (stranger by id and list, member and reporter add, "nobody removes themselves", "a stranger can't add themselves"); `save.yaml#new-ticket` (assignee → member); e2e `share.e2e.ts` (add, no remove button). Runner gap: `zz_known_gaps.yaml` (refused for real, reported allowed) |
| 3 | A saved description holds only text and tokens; the view shows the images in their place | pass | `save.yaml#edit` (markup and a foreign `![…](http…)` stripped); e2e "a saved ticket shows its images in place of the tokens" (img loads, no token text); screenshot 4-view |
| 4 | A draft is readable by its uploader only and in no list; a member added later sees the images | partial | access `drafts.yaml` (uploader reads; others don't; Dan's list empty; `draft_image` never serves an attached image or someone else's draft). Not shown: the `drafts` entity refusing a list at the protocol level (no `list` flag in `/v1/schema`), and "added later" as its own case (the member case reads through the same relation) |
| 5 | Presigned PUT uploads; confirm refuses a size or type mismatch; the desktop upload works with a plain file | partial | PUT: curl 200 (live, both ports) and every e2e upload; `uploads.yaml` size-mismatch, type-mismatch, nothing-sent; desktop `upload_image` opens its dialog, but MCP can't fill a file field, so the upload is unchecked (by hand) |
| 6 | make_thumbnail makes a thumbnail with the logo; another user's draft is refused; open views update when the row turns ready | partial | live: 1200x800 → 320x213 JPEG with the logo (rounds 1, 4); `thumbnails.yaml` (own, someone else's, attached, unconfirmed, failing, admin); the editor follows each draft by id (`FollowDraft`), but an update arriving in a second open view isn't tested |
| 7 | Two editors from one epoch: the second fails and changes nothing; not-ready or someone else's draft fails; a removed image is deleted; attached images can't be fetched by id | pass | `save.yaml#edit`, `#draft-not-ready`, `#someone-elses-draft`; e2e conflict test; `tests/epoch_race.sh` live (the save waited for the lock, then failed; the other editor's title stood); access `drafts.yaml` "never serves an attached image" |
| 8 | The frontend deletes its own failed draft (row and file) | pass | e2e "three images…" (Remove → `delete_draft`); `uploads.yaml#delete` and `#delete-someone-elses` |
| 9 | One call returns the thumbnail URLs; the same image gets the same URL within the hour | pass (superseded) | now one `images` query and `/media/thumbs/<id>`, the same path forever (row M1). Before: `ticket_images`, 102 queries and 0.61 s for 50 tickets |
| 10 | Clean up drafts removes drafts older than 5 minutes, rows and files | pass | `delete_and_cleanup.yaml#cleanup` (+4m keeps, +6m deletes 8); live toolbar run deleted a 10-minute-old draft, kept newer ones |
| 11 | Deleting a ticket removes its image rows atomically, then the files; a failed file delete is reported | partial | `delete_and_cleanup.yaml#delete` (ticket, members, images in one atomic run; a member is refused). The file step doesn't exist in the DB store (the bytes go with the rows), so nothing can fail to report |
| 12 | The same with storage local, gcs and db | n/a | one store (owner's ruling) |
| M1 | Media: the list loads its thumbnails with one entity query and no action call; 50 tickets: 0.73 s cold, 0.26 s warm, against Phase 1's ~1 s | pass | Performance (media routes) below: one `images` window query, no action; sign-in to 100 thumbnails shown 0.73 s (cold), a reload 0.26 s (warm). Per thumbnail the server still reads 3 rows on a cold load (FEEDBACK.md 30) |
| M2 | Media: a member gets the file, a non-member 404, no cookie 401, after sign-out 401 | pass | e2e `media.e2e.ts` "a member gets the files…" (Cleo 200 on both routes, `image/png`; Dan 404; no cookie 401) and "after sign-out…" (401, and 401 for the old cookie sent again by hand); access `drafts.yaml` member/stranger cases (the same rule) |
| M3 | Media: a draft's thumbnail is its uploader's only; after attaching it follows the ticket | pass | e2e "a draft's thumbnail is its uploader's alone" (Ben 200; Dan and Cleo 404 before the save) and "once saved, … follows the ticket" (Cleo, the new assignee, 200 in a new session: the server keeps her earlier 404 for up to 30 s in its decision cache); access `drafts.yaml` "once attached, an image follows its ticket, not its uploader" (Dan's image on ticket 1) |
| M4 | Media: changing the Dev app's API port changes nothing in how images show | manual | owner check 1 below. The pages hold no address (relative `/media/…` paths) |
| M5 | Media: `<video>` on a `public` route seeks in Safari and Chrome | manual | owner check 2 below; this app has no video and no public route |
| M6 | Media: an uploaded `.svg` or `.html` is answered as `attachment` with `Content-Security-Policy: sandbox` | pass (server) | vantage-server `media_svg_is_attachment` (`crates/server/tests/media_route.rs`). Not in this app: `start_upload` and `confirm_upload` accept only JPEG, PNG and WebP (sniffed), so no svg or html row can exist here |
| M7 | Media: `If-None-Match` from a session that lost access gets 404, not 304 | pass (server) | vantage-server `media_304_after_access_lost_is_404` (`crates/server/tests/media_route.rs`). Not in this app: no web path takes access away (only the desktop admin removes members), and the 30 s decision cache would put the test over the 5 s limit |
| 13 | The admin reaches every image from its ticket, sees both sizes, opens either in the browser, runs Make thumbnail on any | pass | desktop Tickets → Images tab; Images page (state, draft or attached, original and thumbnail size); Make thumbnail row action (live, toast); Open original ran without error after the secret was set, and the signed URLs answer 200 (curl). "Each store's objects": n/a |

## Deviations from the spec

- **Images show through media routes** (VAN-708), not `image_urls`/`url` columns or the
  Phase 1 URL actions.
- **Rules restructured:** `ticket` reads membership through `ticket_access`; has_many
  `of_ticket` relations for `exists()`; `and(..)` instead of chained `t.where`. Six actions
  are excepted from the ticket/member/image rules and check access in their bodies, so
  scenario tests can run them (memory refuses `or()`).
- **Adding yourself to a ticket is refused** (a self-granting insert otherwise).
- **Users are added on the desktop** (`add_user` + `session.set_password`): the identity
  table refuses every signed-in session, the web admin's too.
- **Session `uid` is text** (set_password binds the id as text).
- **Thumbnails via `scripts/thumbnail`**: `docker cp` + `docker exec` on the desktop (Colima
  shares no temp folder), a local `convert`/`magick` in the cloud image.
- **Epoch check** is a lock write then a fresh read inside the atomic run (no
  compare-and-set patch, ADR 0020).
- **Demo users on the sign-in screen** (sample logins and password, hard-coded, demo only).
- **DB store only**: no `storage` column, no local or GCS store.

## Web app (Task 8)

- **Routes:** `/` list (mockup a), `/new` and `/t/:id/edit` editor (b, d), `/t/:id` view
  (c) with the share dialog (e). Sign-in first: the API is `auth: session`.
- **Sign-in** keeps the token and `{ id, name }` (sign_in returns `uid` and `name`; the
  connection's principal is the name only) in sessionStorage, then reconnects. The demo
  users (seed logins, demo password) are hard-coded beside the form, marked demo-only, and
  sign in with one click.
- **Uploads:** per file `start_upload` → XHR PUT (progress bar) → `confirm_upload` →
  `make_thumbnail`. The draft's token goes into the description as soon as it exists. While
  its thumbnail is made the card follows the draft by id through the `drafts` entity
  (`FollowDraft`), so `ready`/`failed` shows whoever made it. Remove (or Cancel while
  uploading) calls `delete_draft` and takes the token out. Save is off until every image
  is ready and no failed one is left. The signed PUT URL is cut to path and query. A
  ready draft shows from `/media/thumbs/<id>` (the uploader may read their draft).
- **Images in the list and view** come from the `images` entity (one query per page,
  live), shown from `/media/thumbs/<id>` (list, editor) and `/media/images/<id>` (view).
- **Conflict:** a save failing with "saved by someone else" shows the banner (mockup d);
  nothing is written, the text stays, and Reload ticket loads theirs and keeps this
  editor's drafts.
- **Share:** people narrow on the server (`like` on name); `add_member`; no remove button
  anywhere.
- **Names** come from one `people` collection, not from each ticket's `reporter` /
  `assignee` references (refused by the server, FEEDBACK.md).
- **Tests** (`web/tickets/e2e`, project `tests`, each well under 5 s): three uploads with a
  failing thumbnail and Remove, Save gating, the token swap on the view page, the
  conflict banner, sharing without remove buttons, the list per user, the one-click demo
  sign-in, and the media routes (`media.e2e.ts`: 200 / 404 / 401, sign-out, a draft
  following its ticket). They write rows; reseed before and after. Screenshots are a
  separate project (1440×900).
- **The seed holds image bytes:** both attached images on ticket 1 (Ben's, and one Dan
  attached before he was taken off) carry `assets/logo.png` as both sizes; the perf seed
  copies it into its 100 images.
- **Bug the tests caught:** two uploads finishing `start_upload` in the same tick lost a
  token (the description was appended from a stale copy); now a functional update.

## Surprises

- `${now()}` as a column `default:` fails the table ("only profile.* and secret.*"); the
  actions set `created_at` themselves.
- Module constants in `lib/*.rhai` aren't visible inside the module's functions.
- After every `access_test_run`, `run_data_script` and `list_models` answer "no project
  is open yet" until a datasource file's content changes.
- A file field can't be filled over MCP ("file fields are chosen by the person"), so
  upload_image is checked by hand only.

## Performance (Task 6)

Measured with `query_log` and `query_stats`, 52 tickets (`sh ingress.sh <project> perf`),
each perf ticket with two attached images.

| page / read | queries on open | slowest | notes |
|---|---|---|---|
| desktop Tickets (52 rows) | 2 window queries on `ticket` (2 rows, then 50) | 4.5 ms | no per-row query; reporter and assignee names come from the cached `person` dropdown |
| API list as Cleo, 50 rows (`run_data_script` as app `tickets`) | 1 window query on `ticket` with the rule's `OR EXISTS` | 5 ms | |
| idle | 0 per second | | |
| `ticket_images`, 50 tickets / 100 images (as Cleo), before `full` | 1 `ticket` list + 1 `image_db` list + **200** one-row `image_db` reads | 11 ms | 1.07 s in all; over budget |
| `ticket_images` thumbnails only (the list; `full` left out) | 1 + 1 + **100** one-row reads | 11 ms | 0.61 s |
| `ticket_images` with `full: true` | 1 + 1 + 200 | 11 ms | 1.09 s; the ticket page asks for one ticket only, so 1 + 1 + 2 per image there |

`ticket_images` was N+1: each `get_url` read its row again through the session's rules
before it signed (one query per URL). Gone with the media routes, below.

## Performance (media routes, VAN-708)

Same perf seed (`sh ingress.sh <project> perf`, now with bytes), Cleo, 50 tickets and 100
thumbnails on the page. Timed with Playwright (1440×900, a fresh browser context, no
browser cache) and `query_log`.

| load | queries | time | notes |
|---|---|---|---|
| list page, entity side | 1 `images` window (the rule's `OR EXISTS` and `ticket_id IN (…)`), plus `tickets`, `members`, `people` windows; **no action call** | 4 ms per query | a few repeats as the connection reopens signed in (StrictMode effects, reconnect) |
| 100 thumbnails, cold (new session, no browser cache) | per thumbnail 1 `image_db` get (the access read), 1 `app_session` get, 1 `app_user` get: **300** | 405 ms from first to last thumbnail, 404 ms slowest | bytes from the server's byte cache (no binary read logged) |
| sign-in click → all 100 thumbnails shown | the two rows above | **0.73 s** | Phase 1: 0.61 s for `ticket_images` alone, ~1 s with the page |
| reload, same session | entity windows only; thumbnails from the browser cache (`private, max-age=300`) | **0.26 s** | 0 media requests reach the server |

The list itself meets the budget (one entity query, no action). The cold thumbnails don't
scale as well as they could: each media request reloads the session and its person from
the cookie (no principal cache across requests), and the access read selects the whole
row with its `creator.name`/`ticket.title` subqueries rather than id and `content_type`
(FEEDBACK.md 30). Repeat views inside the 30 s decision cache and the 300 s browser cache
cost nothing.

`make_thumbnail` on an existing row (the desktop's Make thumbnail on an attached image)
writes new `thumb_content` under the same id; the server's byte cache and browsers may
serve the old thumbnail until they let go of it (owner-acknowledged gap, not worked
around). The editor never hits it: a new upload is a new id and is shown only once ready.

## Manual checks for the owner (media routes)

1. Restart the Dev app (the API gets a new port), open the web app, sign in: the list's
   thumbnails and the ticket page's images still show. (Uploads need `files_route.base_url`
   updated to the new port first, as before.)
2. In a scratch project, a `public` media route over a table with a video in a binary
   column, and a page with `<video controls src="/media/<route>/<id>">`: in Safari and
   Chrome it plays and seeks (Range, 206).
