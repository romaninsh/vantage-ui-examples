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
- **Image URLs come from actions** (ADR 0022), no URL columns: `ticket_images(ids)` for a
  page of tickets (through the ticket and image rules, so unreadable tickets give
  nothing), `draft_urls(ids)` for the caller's own drafts (through `draft_image`; any
  other id refuses the call), and `make_thumbnail`'s `thumb_url`. A URL that can't be
  signed comes back from make_thumbnail as `thumb_url_error`; the thumbnail is stored
  either way. Scripts return maps, so the lists come as `#{ images: [...] }` and
  `#{ drafts: [...] }`.
- **files_route.base_url is a literal** (`http://127.0.0.1:<port>`): the Dev app gives the
  API a free port on every run, and `profiles.local` takes no extra keys. Update it after
  a restart.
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
| 9 | One call returns the thumbnail URLs; the same image gets the same URL within the hour | pass (deviation) | `ticket_images` (ADR 0022: an action, not the list query); the same URL from two calls (live); the list's thumbnails (screenshot 2-list). 50 tickets cost 102 queries, 0.61 s: over the per-row budget (FEEDBACK.md) |
| 10 | Clean up drafts removes drafts older than 5 minutes, rows and files | pass | `delete_and_cleanup.yaml#cleanup` (+4m keeps, +6m deletes 8); live toolbar run deleted a 10-minute-old draft, kept newer ones |
| 11 | Deleting a ticket removes its image rows atomically, then the files; a failed file delete is reported | partial | `delete_and_cleanup.yaml#delete` (ticket, members, images in one atomic run; a member is refused). The file step doesn't exist in the DB store (the bytes go with the rows), so nothing can fail to report |
| 12 | The same with storage local, gcs and db | n/a | one store (owner's ruling) |
| 13 | The admin reaches every image from its ticket, sees both sizes, opens either in the browser, runs Make thumbnail on any | pass | desktop Tickets → Images tab; Images page (state, draft or attached, original and thumbnail size); Make thumbnail row action (live, toast); Open original ran without error after the secret was set, and the signed URLs answer 200 (curl). "Each store's objects": n/a |

## Deviations from the spec

- **Image URLs come from actions** (ADR 0022): `ticket_images(ids, full?)`,
  `draft_urls(ids)` and make_thumbnail's `thumb_url`, not `image_urls`/`url` columns.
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
  is ready and no failed one is left. Signed URLs are cut to path and query.
- **Images in the list and view** come from one `ticket_images` call: thumbnails only
  for the list page, `full: true` for the ticket page.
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
  sign-in. They write rows; reseed before and after. Screenshots are a separate project.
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

`ticket_images` is N+1: each `get_url` reads its row again through the session's rules
before it signs (one query per URL). There is no batch form, and the app has no other way
to sign (FEEDBACK.md). `full` halves it for the list, which signs thumbnails only; the
ticket page asks for `full: true` for its one ticket.
