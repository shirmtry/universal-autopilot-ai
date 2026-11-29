# Evaluation extension point

Metric definitions and the evaluator live in `backend/app/evaluation/`. Every metric must
declare a formula, unit, period, data source and validity. Evidence is written to
`reports/<run_id>/` and is excluded from source control.

Evaluation is an observer: it never commands the vehicle. Results are simulation evidence and
must not be presented as real-world safety proof.
