# Mail queue: a workflow that sends email

A shop's outbox in SQLite. The app queues a row in `mail_queue`;
`workflow/send_mail.yaml` hands each pending one to the mail provider and marks
it `sent`. Mailpit, from `composer.yaml`, plays the provider: nothing leaves the
machine, and its web UI shows what arrived.

- A failed delivery is counted in `attempts` (with `last_error`) and retried with
  a backoff; after five the email is parked.
- One notification queued twice goes out once: `dedup:` claims
  `send_mail:<notification_id>` in `mail_done` before sending.
- The workflow is `start: manual`. Email leaves the app, so the desktop never
  sends it just because the project opened.

## Set up

```sh
./ingress.sh          # makes data/mail.db: 5 emails, 3 pending
```

Open the folder in Vantage UI. It starts Mailpit. The `local` profile is
`local: true`, but `send_mail` is manual: open the Services sheet and press
**Start** (or **Run once**) on `send_mail` under Workflows. The Outbox shows Ana's
and Dan's email `sent`, Ana's second copy still `pending`, and Cleo's parked at 5
attempts. Mailpit's web UI (its port is in the Services sheet) shows two emails.

![The outbox after a pass, and send_mail in the Services sheet](screenshots/services.png)

SQLite has no change feed, so the workflow polls every 30 s (`poll 30 s` on its row): an
email added in the Outbox goes out on the next poll.

## Server

```sh
vantage-server workflows send_mail               # runs until stopped
vantage-server run-workflow send_mail --once     # one pass, for cron
vantage-server run-workflow send_mail --cleanup-dedup
```

It runs as `mailer@shop.example` (`run_as`). The server doesn't start the
composer, so point `datasource/mailpit.yaml` at a provider it can reach.

## Tests

```sh
vantage-server test .
```
