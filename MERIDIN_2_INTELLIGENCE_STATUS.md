# Meridin 2.0 experimental branch

Implemented: expanded corpus (synthetic, see provenance), combined word/character TF-IDF trainer, cached model loading, provisional ML top-two margin guard, numbered catalogue choices, bounded clarification, conservative read-only compound planning, numeric and URL output checks, unit regression tests.

Not complete: calibrated per-intent thresholds; robust multi-product and multi-intent state; semantic entailment validation; admin review/training UI; production model packaging; end-to-end purchase workflow, payment, stock reservation and reconciliation; live Instagram and recovery worker validation. The existing joblib remains until retrained and packaged. No automatic learning on private messages is enabled. Do not merge until independently tested.

Run: python -m app.ml.train_intent; python -m app.ml.evaluate_intent; python -m pytest -q.
