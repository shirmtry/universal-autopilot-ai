# Prediction extension point

The active predictor is `backend/app/prediction/engine.py`: 2 s constant-velocity horizon,
uncertainty growth with time and reduced visibility, and route-corridor conflict scoring.

Uncertainty values are synthetic model outputs, not calibrated statistical guarantees.
