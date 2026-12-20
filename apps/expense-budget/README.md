# Expense budget: one action calling another

Team expense claims with a monthly team budget of 1000. Each person sees their own expenses
(`owner_id` rule, `must_be: session.uid`). `submit_expense` must see the whole team's
submitted total, so the rule has the exception `{ type: action, name: submit_expense }`.
`submit_all` calls `actions.submit_expense(record)` for each of the caller's drafts.

People (password `flags-demo-pw`): Ana (id 1, login `ana`), Ben (id 2, login `ben`).

| id | owner | amount | status |
|---|---|---|---|
| 1 | Ana | 300 | submitted |
| 2 | Ana | 200 | draft |
| 3 | Ben | 600 | submitted |

The team has 900 submitted, so Ana's 200 draft must be refused:
`over the team budget: 900 + 200 > 1000`. A refusal that says `300` (or a submit that goes
through) means `submit_expense` read only Ana's rows: its exception didn't apply.

## Results

| Ana runs … | desktop | server (REST) | scenario tests |
|---|---|---|---|
| `submit_expense` on her draft | refused, saw 900 | `422` "over the team budget: 900 + 200 > 1000" | refused, saw 900 |
| `submit_all`, which calls `submit_expense` | refused, saw 900 | `422` "over the team budget: 900 + 200 > 1000" | refused, saw 900 |

Measured 2026-11-24 without the `local` profile: its `deny_by_name` policy denies `submit_all`
(see "Policy denies").

```sh
./ingress.sh
```

`ingress.sh` drops and recreates the tables in place, so run it between cases while the
desktop or the server is open.

## Scenario tests

```sh
vantage-server test . -v
```

`tests/scenarios/budget.yaml`: `direct` (the row action), `via-submit-all` (API session) and
`via-submit-all-desktop`. Each expects the refusal with 900.

## Server

```sh
./ingress.sh
vantage-server serve --project . --api team --port 8097
```

```sh
A=http://127.0.0.1:8097/api/team
T=$(curl -s -X POST -H 'Content-Type: application/json' \
  -d '{"login":"ana","password":"flags-demo-pw"}' $A/auth/sign_in | jq -r .token)
curl -s -X POST -H "Authorization: Bearer $T" $A/expenses/2/submit   # direct
curl -s -X POST -H "Authorization: Bearer $T" $A/submit_all          # nested
```

## Desktop

The desktop is Ana (`desktop: '#{ uid: 1, name: "Ana" }'`, `desktop_full_access: false`).
On My expenses, run the row action Submit on "Ana: hotel" (direct), then `./ingress.sh` and
the toolbar's Submit all (nested). Check the row's status afterwards.

## Policy denies

Two policy files, one per case. `application.yaml` binds one of them to the `local` profile;
change the name and run `./ingress.sh` between runs. The desktop reloads on save.

- `policy/deny_by_name.yaml`: `kinds: [action], names: [submit_all]`, `deny: { actions: [invoke] }`
- `policy/deny_by_table.yaml`: `kinds: [action], tables: [expense]`, `deny: { actions: [invoke] }`

`tests/scenarios/policy.yaml` expects what the server answers: `by-name-*` hold under
`deny_by_name`, `by-table-*` under `deny_by_table`.

Desktop runs are `actions.<name>()` through MCP `run_data_script` (Ana); the page hides
the denied entries, so they can't be pressed. Server runs are as `ana`.

| case | desktop | server | scenario |
|---|---|---|---|
| by name, `submit_all` | Submit all hidden. Refused: ``action `submit_all` is denied by a policy (forbidden: submit_all, rule: policy/deny_by_name.yaml#no-submit-all)`` | 403 ``action `submit_all` is denied``, `rule: policy/deny_by_name.yaml#no-submit-all` | fails: ran, got `over the team budget: 900 + 200 > 1000` |
| by name, `submit_expense` | Submit shown. Allowed, budget refuses: `over the team budget: 900 + 200 > 1000`; row 2 draft | 422 `over the team budget: 900 + 200 > 1000`; row 2 draft | passes |
| by table, `submit_expense` | Submit hidden. Allowed through MCP, budget refuses: `over the team budget: 900 + 200 > 1000` | 403 ``action `submit_expense` is denied``, `rule: policy/deny_by_table.yaml#no-expense-actions` | fails: ran, got `over the team budget: 900 + 200 > 1000` |
| by table, `submit_all` → `submit_expense` | Submit all hidden. Allowed through MCP: `{"results":[{"id":"2","team_total":300}]}`, row 2 submitted | 403 ``actions.submit_expense: action `submit_expense` is denied``, `rule: policy/deny_by_table.yaml#no-expense-actions`; row 2 draft | fails: ran, got `over the team budget: 900 + 200 > 1000` |

The OpenAPI document (`/api/team/openapi.json`; a REST API has no `/v1/schema`) drops the
denied route: `/submit_all` under `deny_by_name`, `/expenses/{id}/submit` under
`deny_by_table`.

`team_total: 300` in the last desktop row is not the policy: with no policy bound, both the
MCP call and the toolbar's Submit all submit row 2 the same way.
