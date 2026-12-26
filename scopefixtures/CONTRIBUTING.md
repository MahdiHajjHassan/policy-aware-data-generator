# Contributing

Start with a small fictional example. For a bug report, include the policy, Python
version, exact command, expected columns and actual columns. Remove any customer
information, credentials or employer material before sharing.

Run the tests from the directory containing pyproject.toml.

```sh
python -m unittest discover -s tests -v
python -m scopefixtures check examples/tickets.json examples/columns.json
```

For a new field type, include a valid case, an invalid case and a test showing
that an excluded field stays absent. For a change to example permissions,
explain who gains or loses each column and include the reviewed snapshot diff.
Avoid changing seeded output for unaffected fields.
