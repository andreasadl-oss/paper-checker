# The LLM only extracts; deterministic code decides

An LLM is the only practical way to pull reported numbers out of papers at
corpus scale, but a flag must be reproducible and defensible. So the LLM
only extracts, with **provenance** for every value, and never judges.
Deterministic **checks** decide, and a human verifies every tier-1 flag.

Checks never see raw papers or call an LLM: they take **schema** objects
only. A new input format is a new adapter, and nothing downstream changes.
