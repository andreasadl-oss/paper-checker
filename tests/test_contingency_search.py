"""The 2x2 search against a slow reference, and how long it takes.

The reference below is the plain search the check used to run: every split
of n_total, then every TP x TN pair. It is too slow for large studies (with
only n_total and no sensitivity or specificity, about n^3 / 6 tables), but
it is obviously right, so the fast search must agree with it exactly: the
same tier, the same number of tables, and the same first witnesses in the
same order (by n_pos, then TP, then TN).
"""

import random
import signal
import time
from contextlib import contextmanager
from fractions import Fraction

import pytest

from dtacheck.checks.contingency import CELLS, METRICS, Table, check_two_by_two, fitting_tables
from dtacheck.reported import Reported
from dtacheck.result import Tier

NAMES = ("sensitivity", "specificity", "ppv", "npv", "accuracy", "prevalence")


def reference_tables(n_pos, n_neg, reported, reading, cells):
    for tp in range(n_pos + 1):
        for tn in range(n_neg + 1):
            t = Table(tp=tp, fp=n_neg - tn, fn=n_pos - tp, tn=tn)
            if any(getattr(t, c) != v for c, v in cells.items()):
                continue
            ok = True
            for name, rep in reported.items():
                x = METRICS[name](t)
                interval = reading(rep)
                if x is None or x not in interval:
                    ok = False
                    break
            if ok:
                yield t


def reference_search(splits, reported, reading, cells):
    found = [t for p, q in splits for t in reference_tables(p, q, reported, reading, cells)]
    return found[:20], len(found)


def splits_for(kwargs):
    pos, neg, total = kwargs.get("n_pos"), kwargs.get("n_neg"), kwargs.get("n_total")
    if pos is not None and neg is not None:
        return [(pos, neg)] if total is None or pos + neg == total else []
    if pos is not None:
        return [(pos, total - pos)] if pos <= total else []
    if neg is not None:
        return [(total - neg, neg)] if neg <= total else []
    return [(p, total - p) for p in range(total + 1)]


def random_value(rng, truth):
    """A printed value: often what some table gives, sometimes anything."""
    decimals = rng.choice([0, 0, 1, 2])
    percent = rng.random() < 0.6
    if truth is not None and rng.random() < 0.7:
        x = truth
    else:
        x = Fraction(rng.randint(0, 100), 100)
    scale = 100 if percent else 1
    shown = round(x * scale * 10**decimals + Fraction(rng.choice([0, 0, 0, -1, 1]), 3))
    text = f"{Fraction(shown, 10**decimals):.{decimals}f}" if decimals else str(shown)
    return Reported(text + ("%" if percent else ""))


def random_case(rng):
    n_pos, n_neg = rng.randint(0, 14), rng.randint(0, 14)
    tp, tn = rng.randint(0, n_pos), rng.randint(0, n_neg)
    truth = Table(tp=tp, fp=n_neg - tn, fn=n_pos - tp, tn=tn)
    kwargs = {}
    for name in rng.sample(NAMES, rng.randint(1, 4)):
        kwargs[name] = random_value(rng, METRICS[name](truth))
    sizes = rng.choice(["both", "total", "total", "pos", "neg"])
    if sizes == "both":
        kwargs |= dict(n_pos=n_pos, n_neg=n_neg)
    elif sizes == "total":
        kwargs["n_total"] = n_pos + n_neg
    elif sizes == "pos":
        kwargs |= dict(n_pos=n_pos, n_total=n_pos + n_neg)
    else:
        kwargs |= dict(n_neg=n_neg, n_total=n_pos + n_neg)
    if rng.random() < 0.2:
        kwargs |= {c: getattr(truth, c) for c in CELLS if rng.random() < 0.4}
    return kwargs


def expected(kwargs):
    reported = {name: kwargs[name] for name in NAMES if name in kwargs}
    cells = {c: kwargs[c] for c in CELLS if c in kwargs}
    splits = splits_for(kwargs)
    for reading, tier in ((Reported.conventional, Tier.FEASIBLE), (Reported.unusual, Tier.UNUSUAL_ROUNDING)):
        witnesses, count = reference_search(splits, reported, reading, cells)
        if count:
            return tier, witnesses, count
    return Tier.INFEASIBLE, [], 0


def test_search_agrees_with_the_slow_reference():
    rng = random.Random(20261223)
    for _ in range(3000):
        kwargs = random_case(rng)
        r = check_two_by_two(**kwargs, ppv_npv_from_sample=True)
        if any(n.code == "fits-balanced-accuracy" for n in r.notes):
            continue  # see the test below
        tier, witnesses, count = expected(kwargs)
        if r.tier is Tier.INFEASIBLE and tier is Tier.INFEASIBLE:
            continue  # cell conflicts give INFEASIBLE before any search
        assert (r.tier, r.n_witnesses, r.witnesses) == (tier, count, witnesses), kwargs


# Sensitivity, specificity and an accuracy that is balanced or not, with one of the two metrics often not
# printed. The reference tries every table: the accuracy as printed must be what the counts give, or be near it
# (values averaged after rounding). Anything the reference finds must not be flagged, and where a metric
# is missing nothing else may pass.
def test_balanced_accuracy_agrees_with_the_slow_reference():
    rng = random.Random(20261227)
    seen = 0
    for _ in range(1500):
        n_pos, n_neg = rng.randint(1, 12), rng.randint(1, 12)
        se, sp = Fraction(rng.randint(0, n_pos), n_pos), Fraction(rng.randint(0, n_neg), n_neg)
        metrics = {"sensitivity": Reported(f"{float(100 * se):.1f}%"), "specificity": Reported(f"{float(100 * sp):.1f}%")}
        metrics.pop(rng.choice(["sensitivity", "specificity", ""]), None)
        value = (se + sp) / 2 + Fraction(rng.choice([0, 0, rng.randint(-60, 60)]), 1000)
        if not 0 <= value <= 1:
            continue
        accuracy = Reported(f"{float(100 * value):.1f}%")
        sizes = rng.choice([dict(n_pos=n_pos, n_neg=n_neg), dict(n_total=n_pos + n_neg)])
        r = check_two_by_two(**sizes, **metrics, accuracy=accuracy)
        splits = splits_for(sizes)
        plain = reference_search(splits, {**metrics, "accuracy": accuracy}, Reported.conventional, {})[1]
        distances = [
            abs((Fraction(t.tp, p) + Fraction(t.tn, q)) / 2 - accuracy.exact().lo)
            for p, q in splits if p and q for t in reference_tables(p, q, metrics, Reported.conventional, {})
        ]
        nearest = min(distances, default=Fraction(1))
        if plain or nearest <= Fraction(5, 10000):  # half a unit of 0.1%
            assert r.tier is Tier.FEASIBLE, (sizes, metrics, accuracy)
        if len(metrics) == 1 and not plain and nearest > Fraction(20, 10000):  # truncated twice at most
            unusual = reference_search(splits, {**metrics, "accuracy": accuracy}, Reported.unusual, {})[1]
            loose = [t for p, q in splits if p and q for t in reference_tables(p, q, metrics, Reported.unusual, {})
                     if abs((Fraction(t.tp, p) + Fraction(t.tn, q)) / 2 - accuracy.exact().lo) <= Fraction(20, 10000)]
            if not unusual and not loose:
                assert r.tier is Tier.INFEASIBLE, (sizes, metrics, accuracy)
                seen += 1
    assert seen > 50


def test_fitting_tables_agree_with_the_slow_reference():
    rng = random.Random(20261224)
    for _ in range(1500):
        n_pos, n_neg = rng.randint(0, 14), rng.randint(0, 14)
        kwargs = random_case(rng)
        reported = {name: kwargs[name] for name in NAMES if name in kwargs}
        cells = {c: kwargs[c] for c in CELLS if c in kwargs}
        for reading in (Reported.conventional, Reported.unusual):
            got = list(fitting_tables(n_pos, n_neg, reported, reading, cells))
            assert got == list(reference_tables(n_pos, n_neg, reported, reading, cells)), (n_pos, n_neg, kwargs)


@contextmanager
def time_limit(seconds):
    """Fail, rather than hang the suite, if the block runs past `seconds`."""
    def stop(signum, frame):
        raise TimeoutError(f"took more than {seconds} s")
    old = signal.signal(signal.SIGALRM, stop)
    signal.alarm(seconds)
    try:
        yield
    finally:
        signal.alarm(0)
        signal.signal(signal.SIGALRM, old)


# Only n_total and metrics that leave TP and TN free: the plain search
# would try about 4 x 10^10 tables here.
@pytest.mark.parametrize("metrics", [
    dict(accuracy=Reported("86%")),
    dict(prevalence=Reported("30%")),
    dict(ppv=Reported("80%"), npv=Reported("95%")),
    dict(ppv=Reported("80%"), npv=Reported("95%"), prevalence=Reported("30%")),
    dict(accuracy=Reported("86%"), ppv=Reported("0.8")),
    dict(sensitivity=Reported("86%"), specificity=Reported("90%"), ppv=Reported("80%"), npv=Reported("95%")),
    dict(accuracy=Reported("0.861")),  # fits only truncated
])
def test_large_study_with_only_n_total_is_quick(metrics):
    with time_limit(5):
        start = time.perf_counter()
        r = check_two_by_two(n_total=6250, **metrics, ppv_npv_from_sample=True)
        elapsed = time.perf_counter() - start
    assert r.tier in (Tier.FEASIBLE, Tier.UNUSUAL_ROUNDING)
    assert len(r.witnesses) == 20
    assert elapsed < 1, elapsed


# The accuracy fits, if at all, only as a balanced one, with sensitivity or specificity not printed: every split
# of n_total has its own balanced accuracies.
@pytest.mark.parametrize("inputs", [
    dict(sensitivity="80.0%", prevalence="90%", accuracy="60.0%", ppv="99%", npv="99.0%"),
    dict(tp=100, tn=100, accuracy="60.0%", ppv="80%", npv="20%"),
    dict(accuracy="50.0071%"),
])
def test_balanced_accuracy_with_only_n_total_is_quick(inputs):
    inputs = {k: Reported(v) if isinstance(v, str) else v for k, v in inputs.items()}
    with time_limit(20):
        start = time.perf_counter()
        check_two_by_two(n_total=6250, **inputs)
        elapsed = time.perf_counter() - start
    assert elapsed < 3, elapsed


# Accuracy alone, worked by hand: with n_total = 10, "50%" (conventional:
# 0.495 to 0.505) needs TP + TN = 5 exactly. For each n_pos = p, TP can be
# max(0, 5 - (10 - p)) .. min(p, 5) and TN follows, so the count is
# p = 0..10: 1, 2, 3, 4, 5, 6, 5, 4, 3, 2, 1 = 36.
def test_accuracy_alone_counts_every_table():
    r = check_two_by_two(n_total=10, accuracy=Reported("50%"))
    assert r.tier is Tier.FEASIBLE
    assert r.n_witnesses == 36
