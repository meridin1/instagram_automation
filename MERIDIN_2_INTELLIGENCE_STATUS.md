# Meridin 2.0 experimental branch

Implemented: expanded corpus (synthetic, see provenance), combined word/character TF-IDF trainer, cached model loading, provisional ML top-two margin guard, numbered catalogue choices, bounded clarification, conservative read-only compound planning, numeric and URL output checks, unit regression tests.

Not complete: calibrated per-intent thresholds; robust multi-product and multi-intent state; semantic entailment validation; admin review/training UI; production model packaging; end-to-end purchase workflow, payment, stock reservation and reconciliation; live Instagram and recovery worker validation. The existing joblib remains until retrained and packaged. No automatic learning on private messages is enabled. Do not merge until independently tested.

Run: python -m app.ml.train_intent; python -m app.ml.evaluate_intent; python -m pytest -q.

Human review: clients can suggest a manually de-identified, consented rewritten example; admin approval and CSV export are implemented. Export remains manual; no automatic retraining from customer data. Full semantic validation and checkout/order lifecycle are still pending. The branch-only package job attempts to commit the tested model after successful CI, without merging main.
