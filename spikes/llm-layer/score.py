# /// script
# requires-python = ">=3.12"
# dependencies = ["pydantic==2.*"]
# ///
"""Score the recorded runs under data/private/spike-40/.

Per library x provider:
- schema-valid on first try (the library was told not to retry);
- provenance pass rate: share of extracted values whose printed string,
  normalised, occurs (as a whole number, not inside a longer one) in the
  cell or span it points to; a bad pointer fails;
- field correctness: share of the 26 expected fields whose printed string
  matches the hand-written expected value (a trailing % ignored).
"""

from __future__ import annotations

import json
import re
import sys
import unicodedata

from common import OUT, Extraction, load_document
from expected import EXPECTED

DASHES = dict.fromkeys(map(ord, "\u2212\u2012\u2013\u2014\u2010\u2011\ufe63\uff0d"), "-")


def norm(s: str) -> str:
    s = unicodedata.normalize("NFKC", s).translate(DASHES).replace("\u00b7", ".")
    s = re.sub(r"(?<=\d),(?=\d)", ".", s)  # decimal comma
    return re.sub(r"\s+", " ", s).strip()


def occurs(printed: str, text: str) -> bool:
    p = norm(printed)
    if not p:
        return False
    return re.search(rf"(?<![\d.]){re.escape(p)}(?![\d]|\.\d)", norm(text)) is not None


def pointed_text(doc, src) -> tuple[str | None, str | None]:
    """(text pointed to, whole paragraph for spans) or (None, None) if the pointer is bad."""
    try:
        if src.kind == "cell":
            return doc.table(src.table).cell(src.row, src.col).text, None
        para = doc.paragraph(src.paragraph).text
        if not 0 <= src.start < src.end <= len(para):
            return None, para
        return para[src.start:src.end], para
    except KeyError:
        return None, None


def values(result) -> dict[str, object]:
    out = {"index_test": result.index_test}
    for f in ("tp", "fp", "fn", "tn", "n_with_condition", "n_without_condition", "n_total"):
        out[f] = getattr(result, f)
    for est in ("sensitivity", "specificity"):
        e = getattr(result, est)
        for part in ("point", "ci_lower", "ci_upper"):
            out[f"{est}.{part}"] = getattr(e, part) if e else None
    return out


def score_run(doc, parsed: dict) -> dict:
    ex = Extraction.model_validate(parsed)
    prov_total = prov_pass = span_total = span_pass = span_in_para = 0
    correct = 0
    matched: set[str] = set()
    for r in ex.results:
        vals = values(r)
        for v in vals.values():
            if v is None:
                continue
            text, para = pointed_text(doc, v.source)
            ok = text is not None and occurs(v.printed, text)
            prov_total += 1
            prov_pass += ok
            if v.source.kind == "span":
                span_total += 1
                span_pass += ok
                span_in_para += para is not None and occurs(v.printed, para)
        name = norm(r.index_test.printed).lower()
        key = next((k for k in EXPECTED if k in name), None)
        if key is None or key in matched:
            continue
        matched.add(key)
        for field, want in EXPECTED[key].items():
            got = vals.get(field)
            correct += got is not None and norm(got.printed).rstrip("%").strip() == want
    n_fields = sum(len(v) for v in EXPECTED.values())
    return {"prov_total": prov_total, "prov_pass": prov_pass, "span_total": span_total,
            "span_pass": span_pass, "span_in_para": span_in_para,
            "correct": correct, "n_fields": n_fields, "n_results": len(ex.results)}


def main() -> None:
    doc = load_document()
    rows = []
    for lib_dir in sorted(p for p in OUT.iterdir() if p.is_dir()):
        for prov_dir in sorted(p for p in lib_dir.iterdir() if p.is_dir()):
            runs = [json.loads(f.read_text()) for f in sorted(prov_dir.glob("run-*.json"))]
            agg = {"runs": len(runs), "valid": 0, "prov_total": 0, "prov_pass": 0, "span_total": 0,
                   "span_pass": 0, "span_in_para": 0, "correct": 0, "n_fields": 0, "extra": 0, "models": set(), "errors": []}
            for run in runs:
                agg["models"].add(run.get("model_reported"))
                if not run["ok"]:
                    agg["errors"].append(run["error"][:160])
                    continue
                agg["valid"] += 1
                s = score_run(doc, run["parsed"])
                for k in ("prov_total", "prov_pass", "span_total", "span_pass", "span_in_para", "correct", "n_fields"):
                    agg[k] += s[k]
                agg["extra"] += s["n_results"] != len(EXPECTED)
            rows.append((lib_dir.name, prov_dir.name, agg))
    for lib, prov, a in rows:
        pct = lambda x, y: f"{x}/{y} ({100 * x / y:.0f}%)" if y else "n/a"
        print(f"\n== {lib} / {prov}")
        print(f"schema-valid first try: {pct(a['valid'], a['runs'])}")
        print(f"provenance pass:        {pct(a['prov_pass'], a['prov_total'])} values (valid runs)")
        print(f"  spans: {pct(a['span_pass'], a['span_total'])}; printed string at least in the pointed paragraph: {pct(a['span_in_para'], a['span_total'])}")
        print(f"field correctness:      {pct(a['correct'], a['n_fields'])} over valid runs; "
              f"{pct(a['correct'], 26 * a['runs'])} over all runs")
        print(f"valid runs with other than {len(EXPECTED)} index-test entries: {a['extra']}")
        print(f"model ids reported:     {sorted(map(str, a['models']))}")
        for e in sorted(set(a["errors"])):
            print(f"  error x{a['errors'].count(e)}: {e}")


if __name__ == "__main__":
    sys.exit(main())
