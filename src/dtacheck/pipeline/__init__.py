"""The pipeline from a paper record to results (spec #54, issue #46).

    read     printed strings as check inputs (decimal marks, thousands)
    mapper   a verified paper record -> check calls, in code (ADR 0002)
    export   check calls -> a paper.toml that `dtacheck run` accepts
    runner   records + JATS -> verify -> map -> run -> per-paper JSON and
             a corpus summary (`python -m dtacheck.pipeline`)
    inventory  what each paper contains, for the denominators (#47;
             `python -m dtacheck.pipeline.inventory`)
"""
