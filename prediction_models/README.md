# Prediction models

`backtest.py` builds DCFs at past dates and scores each base case three ways: forecast against
first-reported results, valuation against later returns, and valuation against the same model fed
what really happened. It uses the builder in `dcf_builder/`.

```
python prediction_models/run_backtest.py
python -m pytest prediction_models/tests
```

The backtest has not been run on real companies yet; the assumptions are under review.
