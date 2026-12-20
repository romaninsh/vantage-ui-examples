# Feedback

## A server environment variable can't reach a script or a web page (1.20.8)

Wanted: the public page shows which radio station serves it, set by `STATION=…` in the
server's environment. A `kind: script` action can't read it: `profile.station` fails with
"unknown name `profile` in scope", `env("STATION")` with "Function not found", and
`"${profile.station}"` stays literal in a body. Used instead: `/config/settings.json`
mounted per server (`vantage-deploy`, "Settings that differ per environment").
