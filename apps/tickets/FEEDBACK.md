# Feedback: gaps hit in Vantage while building tickets

Each entry: what happened, where in the framework, and what the app does instead.

## File URLs

1. **A `lazy:` column can't sign another table's files** (vantage-lib
   `vantage-backend/src/file_actions.rs:100-124`, `lazy_build_cx`; a `lazy:` script has no
   `table(..)`). Decided in ADR 0022: URLs come from actions (`ticket_images`,
   `draft_urls`, make_thumbnail's `thumb_url`); URL columns stay an open gap. Superseded
   by media routes (VAN-708): the pages build `/media/thumbs/<id>`, and those actions are gone.
2. **`get_url` reads its row on every call** (`file_actions.rs:306-310`,
   `visible_row`), with no batch form. `ticket_images` for 50 tickets and 100 images is
   1 + 1 + 200 queries, 1.07 s: over the "none per row" budget, and the app has no
   cheaper way to sign. A batch `get_url` over rows the caller just read would fix it.
   Superseded by media routes (VAN-708): the web app no longer signs; see 30 for what a
   media request costs.
3. **No stable address for `files_route.base_url`.** The Dev app gives the API a free port
   on every run, and `profiles.<p>` takes no extra keys (`api_public_url:` there makes
   application.yaml invalid). The app writes the current address literally and must be
   edited after each restart.
4. **Scenario tests have no file-route signer.** A scenario run never sets file settings
   (vantage-lib `vantage-backend/src/scenario/` has no `set_files`), so `presign_put` and
   `get_url` can't be tested. `uploads.yaml#start` and `urls.yaml` are skipped and proved
   live; make_thumbnail reports the missing signer as `thumb_url_error`.
5. **A draft's URL keeps working after the draft is attached.** URLs signed through
   `draft_image` still answer 200 once the row has a ticket (the route doesn't read
   through the key's rule). Harmless here (the uploader already had it, and it expires),
   but a key's rule doesn't bound its URLs.

## Access tests

4. **Commit-time set checks don't run.** The runner rolls the case back without
   `tx.run_deferred_checks()` (vantage-lib `vantage-access-tester/src/run/round_trip.rs:85-97`),
   so an insert that lands outside the identity's set reports "allowed, then not visible".
   A real write is refused ("record does not belong to this set"). Case kept in
   `tests/access/zz_known_gaps.yaml`; the ticket rule adds a `before_insert` for the
   reporter so that case is caught without the commit check.
5. **False "dirty" on a refused delete of a table with binary columns.** Cleo's delete of
   Ben's draft is refused, then the runner says "`image_db` record … isn't as it was
   after the revert"; the row in Postgres is unchanged. Probably the before/after compare
   of binary cells (list without bytes vs get with them). In `zz_known_gaps.yaml`.
6. **MCP data tools lose the project after `access_test_run`.** `run_data_script` answers
   "no project is open yet" and `list_models` `[]` until a datasource file's content
   changes. Every run, in the Dev build.

## Rules

7. **`set_password` / `end_all` bind the identity id as text.** `end_rows_of` filters the
   session table with `CborValue::Text(identity_id)` (vantage-lib
   `vantage-backend/src/session/actions.rs:392`); with an integer link column Postgres
   refuses `bigint = text`. The session table's `uid` is text here, with no foreign key.
8. **`null()` fails rule validation.** Rule scripts are compiled with `Engine::new_raw()`
   and no `null_token_hook` (vantage-lib `vantage-spec/src/kinds/datasource.rs:213-216`),
   so the documented `where("ticket_id", "is", null())` logs `'null' is a reserved
   keyword` and the file is `valid=false`. It runs correctly at runtime.
9. **Chained `t.where(..).where(..)` in a relation closure.** `t.where` returns an
   expression with no `where` (vantage `vantage-sql/src/rhai_engine/relation.rs:498-522`):
   "Function not found: where (RhaiExpr…, &str, &str, Null)". The spec's image rule is
   written with `and(..)` instead.
10. **`exists()` only over has_many.** `t.ref("ticket").exists()` on a has_one fails
    "isn't a has_many relation" (vantage `vantage-table/src/table/impls/relation.rs:135-150`).
    The app declares `of_ticket: { kind: has_many, keys: { id: ticket_id } }`. A first
    try with `foreign_key: id, narrow_via: ticket_id` dropped the relation without a log
    line ("has no relation `of_ticket`").
11. **Scenario memory refuses `or()`, `and()` and `t.where()`** (vantage
    `vantage-memory/src/rule_vocab.rs:27-29`). So the spec's ticket and image rules can't
    be built by a signed-in scenario session. The image and ticket actions are excepted
    from those rules and check access in their bodies (NOTES.md).
12. **Scenario memory keeps one store per table key.** Two keys over one `table:`
    (`draft_image` and `image_db`, `ticket_access` and `ticket_member`) don't share rows
    in a test, so a second key can't stand in for the first there.
13. **A self-granting insert.** The set is judged on the stored rows after the write, so a
    `ticket_member` row for yourself is inside your set once written. The rule refuses
    adding yourself explicitly. Worth a line in `multi-tenant.md`.
14. **Compare and set (ADR 0020).** A narrowed patch reads first and updates by id
    (vantage `vantage-sql/src/table_writes.rs:310-353`, `guard_patch`). The round-1
    `where("epoch", e).patch(..)` was nonetheless refused under a live race: after the
    UPDATE, `refetch_after_patch` (`:527-541`) re-reads the row through the narrowed set,
    misses it once another save raised the epoch, and the patch fails inside the atomic
    run. That is an implementation detail, not a contract, so save_ticket now does it
    explicitly: a first write takes the row lock, then a fresh read checks the epoch.
    Proved with `tests/epoch_race.sh`. Worth documenting as the pattern in
    `vantage-actions` (a lock write then a read inside `atomic`), since the skills say no
    Rhai verb takes a row lock.

## Skills

15. The skills don't document `type: binary`, `files_route:`, the DB store's native
    actions (`table(..).action("head"|"put_file"|"save_to_file"|"get_url"|"presign_put", ..)`)
    or `get_url`/`head` in `lazy:` columns; only `vantage-actions/references/forms.md`
    shows one `put_file` call. This app worked from the vantage-lib source.
16. `vantage-queries/references/columns.md` says `default: "${now()}"` is Rhai; in a
    table file it fails ("only profile.* and secret.* may be read here").
17. `vantage-rhai`: constants declared in a `lib/*.rhai` module aren't visible inside the
    module's own functions ("unknown name `TYPES` in scope").

## Other

18. A `get` of the identity table (seen in the query log while loading a session) selects
    `password_hash`, though the skills say hidden identity columns are never selected.
    Internal read; worth a look.
19. `api: { list: false }` doesn't show in `/v1/schema`, so a client can't tell, and this
    run couldn't check the refusal without a WebSocket client.
20. Colima shares only the home folder with its VM; a bind mount of `$TMPDIR/vantage-files`
    is an empty directory in the container. The thumbnail runner uses `docker cp`.
21. **The web dev container can't start for a project outside the engine's shared
    folders.** `web_dev_start` failed: "invalid mount config for type "bind": bind source
    path does not exist: /private/tmp/ex-682/apps/tickets/web/tickets". The project lives
    under `/tmp`, which Colima doesn't share (a `docker run -v` of the same path shows an
    empty folder). No `web_dev_*` or `web_run` works here, so the frontend can't be built or
    tested until the folder is shared (Colima `mounts:`) or the project moves under
    `$HOME`. The error could name the engine's shared folders.
22. Signed URLs are absolute (`files_route.base_url`). A page served from another origin
    (the Playwright container reaches the API at its own address) gets URLs for
    `127.0.0.1:<port>`; the frontend keeps only the path and query
    (`web/tickets/src/lib/upload.ts`, `sameOrigin`), which works because the signature
    covers the path and query, not the host.
23. **A `files_route` change doesn't reach the signer at once.** After the move the API got
    port 55192; `base_url` was edited (twice) and `get_url`/`presign_put` kept signing
    `http://127.0.0.1:52858/...` for a while; later in the session, after other files had
    reloaded, they signed 55192. Saving application.yaml alone didn't do it. The web app is
    unaffected (it keeps the path); the desktop's Open original would open a stale port.
29. **The published server (1.16.6) refuses the app.** It skips `image_db` and
    `draft_image` (`type: binary` fails its schema) and `upload_image_form` (`type: file`),
    then stops: "API `tickets` is invalid: entity `drafts` observes unknown table
    `draft_image`". The binary inside reports `vantage-server-bin 1.14.10` for the 1.16.6
    tag. Expected until the file-storage PRs are released; deploy/README.md says so.
24. **The fixed `container_name: tickets-magick`** in composer.yaml (kept on purpose: the
    `magick` cmd table runs `docker exec`/`docker cp` against that name). When the folder
    moved, the new compose project couldn't start until the old stack's stopped container
    of the same name was removed. A cmd datasource can't learn a compose service's
    container name, so the fixed name stays; two checkouts of this app can't run at once.
25. **An empty `in` list renders `IN ()`.** `db.members.where({ ticket_id: [] })` (the list
    page before its tickets load) fails in Postgres with a syntax error: vantage
    `vantage-sql/src/sql_vista/narrow.rs:145-158` builds `in_list` with no empty-list
    case. The page sends `[-1]` instead.
26. **Loading a reference by an integer key is refused.** `ticket.reporter.value` (a
    `LazyReference` from the int column `reporter_id`) made the server answer
    "bad `open_records` frame: data error at line 0, column 0": `open_records` takes
    `ids: Vec<String>` (vantage-server `crates/server/src/protocol.rs:164-168`), and the
    refusals stopped once the page stopped following those references, so the client
    (0.7.4) most likely sends the key as a number. The pages read names from one `people`
    collection instead.
27. `where({ col: { like: … } })` means "contains, any case" (the server adds the
    wildcards and escapes `%`); a `%da%` pattern matches nothing. vantage-client's docs
    list `like` without saying so.
28. The `principal` the web client sees is the person's name only, so the page can't
    tell who it is (the id) from the connection; `sign_in` returns `uid` and `name`
    beside the token.
30. **A cold media request costs three queries** (vantage-server 1.18.0, VAN-708). 100
    thumbnails for a new session logged 100 `app_session` gets, 100 `app_user` gets
    (selecting `password_hash`, see 18) and 100 `image_db` gets: the cookie's session is
    loaded again for every request (spec §5 step 2 says cached as for every request), and
    the access read selects the whole row with its `creator.name` and `ticket.title`
    subqueries, not id and `content_type` (§5 step 3). 405 ms for the 100, within budget
    here, but it grows with the page.
31. **The Dev app's web container regenerates `vantage.gen.ts` with client 0.7.4.** On a
    schema change it runs codegen from its bundled tarball, which has no `media` export,
    so `import { media }` breaks the build until the file is regenerated with client
    0.8.0 by hand (done here). Goes away when vantage-ui bundles 0.8.0.
