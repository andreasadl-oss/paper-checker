# Release and thesis registration sequence

1. Build manual mode and the pipeline; the pilot on about 50 papers is part
   of this. No supervisor needed up to here.
2. The supervisor signs off on the analysis plan.
3. Tag the pipeline (e.g. `thesis-v1`), preregister on OSF citing that tag,
   and publish the pipeline, all together.
4. Register the thesis, which starts the 24-week clock.

The 24 weeks cover the full-corpus run, hand verification, analysis and
writing; most engineering happens before and does not count. Manual mode
goes public whenever it is ready. All public releases wait until early
release is cleared with the supervisor or the examination office.

**Update 2026-12-18 (user decision).** The repo, with manual mode, goes
public now, without waiting for that clearance: the user sees no reason
to hold it back, and someone taking the idea would be welcome. So the
pipeline will be public while it is being built, not first at step 3;
step 3's tag and OSF preregistration still fix the version the thesis
runs. The repo was made public on 2026-12-19.

## Considered Options

- **Pipeline released only at submission**: dropped. A public, tagged
  version makes the thesis run checkable, and the preregistration
  timestamps the plan before anyone else can run the pipeline.
