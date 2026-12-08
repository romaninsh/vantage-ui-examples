# Tickets: file storage in a Jira-like tracker

Tickets whose descriptions hold images. People sign in to the `tickets` API's web app,
drop images into a ticket, and see each other's tickets only when they are on them. The
images live in the database (`image_db`, bytes in the row); ImageMagick makes their
thumbnails. The desktop is the admin: users, tickets, images, members.

People (password `flags-demo-pw` for each; the web sign-in lists them as demo users):

| login | name | sees |
|---|---|---|
| ada | Ada Admin | every ticket (admin) |
| ben | Ben Brook | ticket 1, which he reported |
| cleo | Cleo Croft | ticket 1 (member, assignee) and ticket 2 (hers) |
| dan | Dan Doyle | nothing |

## Set up

1. Open the folder in Vantage; it starts `composer.yaml` (Postgres on 127.0.0.1:5446 and
   the `tickets-magick` ImageMagick container). Read the compose project name from the
   Services sheet.
2. Load the schema and sample data:

   ```sh
   sh ingress.sh <compose project> seed
   ```

3. Set `SECRET_FILES_ROUTE_KEY` (32 or more random bytes) for the `local` profile in
   Project Secrets; it signs the upload URLs (the pages show images through the API's
   `/media/` routes, which need neither). Set `files_route.base_url` in
   `application.yaml` to the `tickets` API's address from the Services sheet: the Dev app
   picks a new port on every run.

## Thumbnails workflow

`workflow/make_thumbnails.yaml` makes the thumbnail of every `uploaded` image that has
none: the uploads whose editor closed before it asked. The `local` profile is
`local: true`, so the desktop starts it with the project (Services sheet, under
Workflows). On a server it runs as `worker@tickets`, a seeded admin with no password:

```sh
vantage-server workflows make_thumbnails
```

## Web app

`web/tickets/`, served by the `tickets` API. Start its build container from the desktop
(Services) or with `web_dev_start api: tickets, playwright: true`, then open the API's URL.

## Tests

```sh
# with Vantage's MCP tools
test_run                 # tests/scenarios: uploads, thumbnails, save, delete, clean-up
access_test_run          # tests/access: who sees and changes what
web_run npx playwright test --project tests        # browser tests
web_run npx playwright test --project screenshots  # web/tickets/screenshots/*.png
```

The browser tests and screenshots write rows: run `sh ingress.sh <compose project> seed`
before and after. `tests/epoch_race.sh <compose project> <ticket id>` holds a competing
save of a ticket; a save from the old epoch made meanwhile must fail.

## Deploy

`Dockerfile` and `deploy/README.md` (Cloud Run). The published vantage-server doesn't load
this app yet: it predates binary columns and the file route.

Decisions, the acceptance table and measurements: `NOTES.md`. Gaps found in Vantage:
`FEEDBACK.md`.
