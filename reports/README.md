# Reports

This directory holds **generated evidence packages** produced by simulation runs. It is
git-ignored on purpose: reports can be large, contain machine-specific paths and must never
be committed as source.

Each run writes:

```text
reports/<run_id>/
├── evidence.json
├── metrics.csv
└── events.csv
```

The dashboard and `/api/reports` list reports that are registered in SQLite. Deleting the
directory does not delete the run record; the API regenerates missing files on export.

To point evidence elsewhere, set `UAA_REPORTS_DIR`.

Reports are simulation evidence only. They are not real-world safety certification.