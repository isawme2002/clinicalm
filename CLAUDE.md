# ClinicaLM

Ayyas's IIT Patna M.S. thesis project (Indian clinical notes → entities → codes → FHIR).

- **Before doing anything, read `PROGRESS.md`.** It holds the current state, decisions, pending
  items and next steps.
- **Keep `PROGRESS.md` up to date:** after every piece of work, update the relevant sections and add
  a dated line to its log, so work can be resumed from that file alone.
- Address Ayyas as "da" (casual Tanglish is fine).
- Use `.venv/bin/python`; run tests with `.venv/bin/python -m pytest -q`. Don't upgrade numpy to 2.x
  (scispaCy needs numpy < 2).
- Use only public or synthetic data, never real patient notes.
- Commit only when Ayyas asks. `admin/` holds signatures and is git-ignored. Keep it that way.
