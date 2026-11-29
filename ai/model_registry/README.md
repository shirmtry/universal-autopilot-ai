# Model registry

`registry.json` is seeded into SQLite and exposed at `GET /api/models`. Status values:

- `validated_in_simulation` — covered by automated simulator tests;
- `demonstration` — illustrative only, no accuracy claim;
- `unavailable` — optional dependency not installed;
- `experimental` — not yet validated.

Adding a model requires a version, a contract and evidence. Real-world claims are out of scope.
