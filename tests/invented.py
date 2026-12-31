"""Invented papers for the rules on comparisons and tests: JATS, and the
record a faithful extractor would make of it.

`paper(sections, tables, comparisons, tests)` takes the paper as printed.
A record entry names a place by its words: `quote(...)` in a comparison or
test is found in the paper (`words @ place` picks one of several: a
paragraph "p2", a table's "t1 caption", "t1 fn1" or "t1[0,2]").
"""

from html import escape

from dtacheck.adapters.jats import parse_jats
from dtacheck.pipeline.runner import run_paper
from dtacheck.schema.record import PaperRecord


def _table(id, rows, caption="", footnotes=(), head=1):
    """`rows`: lists of cell texts, the first `head` of them headers; a cell
    "text^1" cites the first footnote."""
    def cell(text, tag):
        text, _, cited = text.partition("^")
        link = f'<xref ref-type="table-fn" rid="{id}fn{cited}">{cited}</xref>' if cited else ""
        return f"<{tag}>{escape(text)}{link}</{tag}>"

    trs = ["<tr>" + "".join(cell(t, "th" if k < head else "td") for t in row) + "</tr>" for k, row in enumerate(rows)]
    notes = "".join(f'<fn id="{id}fn{k}"><label>{k}</label><p>{escape(t)}</p></fn>' for k, t in enumerate(footnotes, 1))
    return (f'<table-wrap id="{id}"><caption><p>{escape(caption)}</p></caption><table><thead>{"".join(trs[:head])}'
            f'</thead><tbody>{"".join(trs[head:])}</tbody></table><table-wrap-foot>{notes}</table-wrap-foot></table-wrap>')


def document(sections, tables=(), abstract=""):
    """`sections`: {title: paragraph or list of paragraphs}; paragraphs are
    p1, p2, ... in order; the tables t1, t2, ... stand in the last section."""
    body, k = [], 0
    for title, texts in sections.items():
        paragraphs = ""
        for text in [texts] if isinstance(texts, str) else texts:
            k += 1
            paragraphs += f'<p id="p{k}">{escape(text)}</p>'
        body.append(f'<sec id="s{len(body) + 1}"><title>{escape(title)}</title>{paragraphs}</sec>')
    wraps = "".join(_table(f"t{n}", **t) for n, t in enumerate(tables, 1))
    body[-1] = body[-1].removesuffix("</sec>") + wraps + "</sec>"
    front = f'<abstract><p id="a1">{escape(abstract)}</p></abstract>' if abstract else ""
    return parse_jats(('<article><front><article-meta><article-id pub-id-type="pmcid">P1</article-id>'
                       f'{front}</article-meta></front><body>{"".join(body)}</body></article>').encode())


def _places(doc):
    for p in doc.paragraphs:
        yield p.id, {"kind": "text", "paragraph": p.id}, p.text
    for t in doc.tables:
        yield f"{t.id} caption", {"kind": "caption", "table": t.id}, t.caption
        for f in t.footnotes:
            yield f"{t.id} fn{f.id.split('fn')[-1]}", {"kind": "footnote", "table": t.id, "footnote": f.id}, f.text
        for c in t.cells:
            yield f"{t.id}[{c.row},{c.col}]", {"kind": "cell", "table": t.id, "row": c.row, "col": c.col}, c.text


def _found(doc, words):
    """The occurrence of "words" or "words @ place"."""
    words, _, at = words.partition(" @ ")
    for name, source, text in _places(doc):
        if words in text and at in ("", name):
            return {"text": words, "source": source}
    raise AssertionError(f"{words!r} is not printed at {at or 'any place'}")


def record(doc, comparisons=(), tests=(), summaries=(), regressions=()):
    def item(prefix, k, fields):
        out = {"id": f"{prefix}{k}"}
        for name, given in fields.items():
            if name == "qualifiers":
                out[name] = [{"kind": kind, "value": [_found(doc, w)]} for kind, w in given]
            elif name == "counts":
                out[name] = [[[_found(doc, w)] for w in row] for row in given]
            else:
                out[name] = [_found(doc, w) for w in ([given] if isinstance(given, str) else given)]
        return out

    return PaperRecord.model_validate({
        "document": "P1", "comparisons": [item("c", k, c) for k, c in enumerate(comparisons, 1)],
        "summaries": [item("s", k, s) for k, s in enumerate(summaries, 1)],
        "tests": [item("h", k, t) for k, t in enumerate(tests, 1)],
        "regressions": [item("b", k, r) for k, r in enumerate(regressions, 1)]})


def run(doc, **items):
    result = run_paper("p", record(doc, **items), doc)
    assert not result.record.failures
    return result


def result_of(run, check, metric=None, item=None):
    """The one JSON result of a check, with its tier, inputs and rule."""
    found = [(c, o) for c, o in run.outcomes if c.check == check and c.metric == metric and item in (None, c.item)]
    ((call, outcome),) = found
    return call, outcome.result
