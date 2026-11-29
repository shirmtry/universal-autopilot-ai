# AI Extension Area

This directory is for model artefacts, datasets and integration contracts. The working
pipeline lives in `backend/app/{perception,prediction,planning,control}` and is deliberately
transparent and rule-based.

No trained weights or recorded datasets are shipped. Optional models are registered in
`ai/model_registry/registry.json` with honest status values. See
[docs/AI_PIPELINE.md](../docs/AI_PIPELINE.md).

**Simulation-only.** No extension here may connect to real vehicle hardware.
