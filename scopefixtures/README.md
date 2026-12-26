# ScopeFixtures

Generate synthetic test rows for each role and region, then catch changes to
visible columns in CI. Runs on Python 3.10+ with no runtime dependencies.

A billing page works in the north. In the south it crashes because the API
omits `customer_email`. A fixture with every field populated hides that bug.
ScopeFixtures generates the two response shapes from one JSON policy.

## Install from GitHub

In a Python 3.10+ virtual environment with Git installed, run the following
commands in an empty directory. The first command installs the current main
branch. The second saves the bundled sample policy.

```sh
python -m pip install "git+https://github.com/MahdiHajjHassan/policy-aware-data-generator.git@main#subdirectory=scopefixtures"
scopefixtures example > tickets.json
scopefixtures generate tickets.json --role billing --region south --count 2 --format csv
```

To review future changes, save the initial column list with
`scopefixtures snapshot tickets.json > columns.json`. After editing the policy,
run `scopefixtures check tickets.json columns.json` to see the diff.

## Try it in a checkout

Run these commands from the directory containing `pyproject.toml`. No install
or network connection is needed.

```sh
python -m scopefixtures generate examples/tickets.json --role billing --region south --count 2 --format csv
```

```csv
ticket_id,region,refund_cents,resolved
5a5d9976-1,south,4327,True
df23839c-2,south,707,True
```

Switch to `--region north` to see the email column. Try `--role vendor --region south`
to see a denied request. A denied request produces no rows or CSV header.

| Role | North | South |
| --- | --- | --- |
| Agent | ID, region, priority, email, resolved | ID, region, priority, resolved |
| Billing | ID, region, email, refund, resolved | ID, region, refund, resolved |
| Vendor | ID, region, priority, resolved | Denied |

Use `--format json` (default), `jsonl` or `csv`. The default is five rows.
Choose 1 to 100,000 rows per command. The same policy and seed reproduce the
same values. Adding or reordering fields leaves values in other fields intact.
IDs are unique within a generated batch. Separate runs with identical inputs
intentionally repeat them.

## Check a change in CI

```sh
python -m scopefixtures check examples/tickets.json examples/columns.json
```

In [tickets.json](https://github.com/MahdiHajjHassan/policy-aware-data-generator/blob/main/scopefixtures/examples/tickets.json), add `"customer_email"` to the south
region's allow list. Run the check again. The diff will show two new exposures,
one for agents and one for billing. A reviewer can decide whether both are intended.

| Exit code | Meaning |
| --- | --- |
| 0 | Check passed or generation succeeded |
| 1 | The reviewed snapshot differs |
| 2 | Invalid input, unreadable file or denied scope |

The [snapshot](https://github.com/MahdiHajjHassan/policy-aware-data-generator/blob/main/scopefixtures/examples/columns.json) records permitted role/region pairs and
ordered column names. It does not track field types, values or actual API responses.
For an intentional change, inspect a candidate before replacing the baseline.

```sh
python -m scopefixtures snapshot examples/tickets.json > candidate.json
diff -u examples/columns.json candidate.json
```

## Use it in a Python test

```python
from scopefixtures import Policy

policy = Policy.load("examples/tickets.json")
tickets = list(policy.rows("billing", "south", count=10, seed=42))
assert all("customer_email" not in ticket for ticket in tickets)
assert all("refund_cents" in ticket for ticket in tickets)
```

The [billing report tests](https://github.com/MahdiHajjHassan/policy-aware-data-generator/blob/main/scopefixtures/tests/test_report.py) exercise the same report with
both shapes. The southern report falls back to “Unavailable” for the contact
while still showing the refund amount.

To install the CLI in a virtual environment, run `python -m pip install .`.
Then use `scopefixtures` in place of `python -m scopefixtures`.

## Write your own policy

Start from the [ticket example](https://github.com/MahdiHajjHassan/policy-aware-data-generator/blob/main/scopefixtures/examples/tickets.json). Version 1 accepts
`fields`, `roles` and `regions`. Names start with a letter or underscore and
can contain ASCII letters, digits, underscores and hyphens.

1. Declare each field once. Its position determines column order.
2. List the regions each role can request. Unlisted pairs are denied.
3. Give each role and region an explicit `allow` list. A field must appear
   in both lists. An optional `deny` list on either side overrides both grants.

Unknown references, duplicate JSON keys, extra options and permitted pairs with
zero visible fields are errors. Only visible fields are generated.

| Field type | Options | Generated value |
| --- | --- | --- |
| `id` | None | Opaque prefix and row number |
| `region` | None | Requested region name |
| `integer` | `min`, `max` | Integer within the inclusive range |
| `choice` | `values` | One of the supplied nonempty strings |
| `boolean` | None | True or false |
| `email` | None | Synthetic address under `example.invalid` |

## Boundaries

Use fictional configuration only. Choice values and region names are copied
verbatim into output. Treat CSV as data when importing into spreadsheets.
The caller chooses the role and region. Keep authorization checks in your
application. This tool neither authenticates users nor sanitizes existing records.

See [contributing](https://github.com/MahdiHajjHassan/policy-aware-data-generator/blob/main/scopefixtures/CONTRIBUTING.md) for test commands and [LICENSE](https://github.com/MahdiHajjHassan/policy-aware-data-generator/blob/main/scopefixtures/LICENSE)
for the MIT terms covering this tool.
