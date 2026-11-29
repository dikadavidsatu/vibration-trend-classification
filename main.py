"""Vibration trend classification and onset estimation.

Reads one JSON line {"timestamps": [...], "values": [...]} from a .in file in
MAKEFUN_INPUT_DIR (default /input) and writes {"label": ..., "onset_time": ...}
to the matching .out file in MAKEFUN_OUTPUT_DIR (default /output).
Python 3.13 standard library only. Deterministic.
"""
import json
import math
import os

def median(a):
    s = sorted(a)
    n = len(s)
    if n == 0:
        return 0.0
    if n % 2:
        return s[n // 2]
    return 0.5 * (s[n // 2 - 1] + s[n // 2])


def pct(a, p):
    """p-th percentile (0..100) with linear interpolation."""
    s = sorted(a)
    n = len(s)
    if n == 0:
        return 0.0
    if n == 1:
        return s[0]
    i = (n - 1) * p / 100.0
    lo = int(i)
    hi = min(lo + 1, n - 1)
    f = i - lo
    return s[lo] * (1.0 - f) + s[hi] * f


def active_readings(t, y):
    """Split readings into active vs low floor (inactive) readings.

    The floor is a per-series low level, far below the active level, logged
    while the machine is inactive.  It is found as a large gap in the sorted
    log values below a high percentile (so it is found even when floor
    readings are the majority).  A low cluster only counts as floor when it
    is interleaved with active readings, or when it is one block whose
    readings are much sparser than the active ones (a step's pre-level is
    dense, a floor stretch is sparse).
    Returns (ta, ya) lists of active times and log values.
    """
    n = len(t)
    s = sorted(y)
    # reference level: a high percentile, so the gap is found even when
    # floor readings are the majority of the series
    ref = pct(s, 95)
    log_thr = None
    best = 0.7
    for i in range(n - 1):
        g = s[i + 1] - s[i]
        if g > best and (s[i] + s[i + 1]) / 2.0 < ref:
            best = g
            log_thr = s[i + 1]
    low = [False] * n
    if log_thr is not None:
        low = [yi < log_thr for yi in y]
        runs = []
        i = 0
        while i < n:
            if low[i]:
                j = i
                while j + 1 < n and low[j + 1]:
                    j += 1
                runs.append((i, j))
                i = j + 1
            else:
                i += 1
        floor_like = False
        if len(runs) >= 2:
            floor_like = True
        elif len(runs) == 1:
            a, b = runs[0]
            span = t[b] - t[a]
            d_low = (b - a + 1) / span if span > 0 else 1e9
            hi = [k for k in range(n) if not low[k]]
            if len(hi) >= 2:
                d_hi = len(hi) / (t[hi[-1]] - t[hi[0]])
            else:
                d_hi = 1e9
            vmax = max(math.exp(y[k]) for k in range(a, b + 1))
            floor_like = (best >= 1.8
                          and (vmax <= 0.25 or d_low < 0.7 * d_hi))
        if not floor_like:
            low = [False] * n
    act = [True] * n
    i = 0
    while i < n:
        if low[i]:
            j = i
            while j + 1 < n and low[j + 1]:
                j += 1
            # a long low run is an inactive stretch; isolated lows are glitches
            if t[j] - t[i] >= 1.0 or j - i + 1 >= 3:
                for k in range(i, j + 1):
                    act[k] = False
            i = j + 1
        else:
            i += 1
    ta = [t[i] for i in range(n) if act[i]]
    ya = [y[i] for i in range(n) if act[i]]
    return ta, ya


def level_curve(ya, half, p):
    """Smoothed level (p-th percentile over +-half readings) at sample points.

    Returns (sample indices, values) sampled at up to ~250 points.
    """
    m = len(ya)
    stride = max(1, m // 250)
    idxs = list(range(0, m, stride))
    if idxs[-1] != m - 1:
        idxs.append(m - 1)
    vals = []
    for i in idxs:
        w = sorted(ya[max(0, i - half):i + half + 1])
        vals.append(w[int(p * (len(w) - 1) / 100.0)])
    return idxs, vals


def fwd_level(ya, ta, i):
    """Upper level of the next few readings: 70th percentile of the next
    up to 5 readings (at most ~7 days ahead).  Robust when low and high
    operating levels alternate, unlike a plain median, and it looks only
    a couple of readings ahead so the onset is not pulled early."""
    vals = []
    j = i
    while j < len(ya) and len(vals) < 5 and ta[j] - ta[i] <= 7.0:
        vals.append(ya[j])
        j += 1
    while len(vals) < 3 and j < len(ya):
        vals.append(ya[j])
        j += 1
    vals.sort()
    return vals[int(0.7 * (len(vals) - 1))]


def spike_scan(ta, ya, b0):
    """Find a short elevation the level curve may miss: a run of at least 3
    consecutive readings clearly above baseline, spanning at least 2 days,
    after which the level returns near baseline.  Returns the onset index
    or None."""
    m = len(ta)
    hot = [v > b0 + 0.30 for v in ya]
    i = 0
    while i < m:
        if hot[i]:
            j = i
            while j + 1 < m and hot[j + 1]:
                j += 1
            if j - i + 1 >= 3 and ta[j] - ta[i] >= 2.0:
                # must return near baseline afterwards, for a good while
                after = ya[j + 1:]
                if len(after) >= 7:
                    tail = median(after[-7:])
                    if tail - b0 < 0.15:
                        return i
            i = j + 1
        else:
            i += 1
    return None


def classify(t, v):
    y = [math.log(x) for x in v]
    ta, ya = active_readings(t, y)
    m = len(ta)
    if m < 15:
        return "insufficient_data", None
    if ta[-1] - ta[0] < 14.0:
        return "insufficient_data", None

    # Level curves (log space).  The wide curve tracks the upper operating
    # level even when low readings alternate with high ones; the narrow
    # curve tracks the shape of a change.
    w_idx, w_val = level_curve(ya, 25, 70)
    n_idx, n_val = level_curve(ya, 7, 70)
    span = ta[-1] - ta[0]
    early = [w_val[k] for k in range(len(w_idx))
             if ta[w_idx[k]] <= ta[0] + min(20.0, 0.25 * span)]
    b0 = pct(early, 10) if early else pct(w_val, 10)
    bmax = max(n_val)
    d = bmax - b0

    if d >= 0.15:
        thr = max(0.08, 0.10 * d)
        # candidate onsets: runs where the forward level leaves the baseline
        fwd = [fwd_level(ya, ta, i) for i in range(m)]
        hot = [fwd[i] - b0 > thr for i in range(m)]
        runs = []
        i = 0
        while i < m:
            if hot[i]:
                j = i
                gap = 0
                k = i
                while k + 1 < m:
                    if hot[k + 1]:
                        j = k + 1
                        gap = 0
                    elif gap < 2:
                        gap += 1
                    else:
                        break
                    k += 1
                runs.append((i, j))
                i = j + 1
            else:
                i += 1
        for (a, b) in runs:
            # a run must last at least ~2 days of readings (not a glitch)
            if ta[b] - ta[a] < 2.0 and b < m - 1:
                continue
            if a < 6:
                continue
            if ta[a - 1] - ta[0] < 10.0:
                continue
            if m - a < 7:
                continue
            if ta[-1] - ta[a] < 14.0:
                continue
            post = [(n_idx[k], n_val[k]) for k in range(len(n_idx))
                    if ta[n_idx[k]] >= ta[a]]
            if len(post) < 3:
                continue
            post_v = [x[1] for x in post]
            post_t = [ta[x[0]] for x in post]
            # the departure must be local to this onset: the level just
            # after it must sit above the level just before it.  A noise
            # excursion before a real (later) change fails this, while a
            # real step or rise passes it.
            before = [n_val[k] for k in range(len(n_idx))
                      if ta[a] - 10.0 <= ta[n_idx[k]] < ta[a]]
            after = [n_val[k] for k in range(len(n_idx))
                     if ta[a] <= ta[n_idx[k]] <= ta[a] + 10.0]
            if len(after) >= 2 and len(before) >= 2:
                if median(after) - median(before) <= 0.08:
                    continue
            onset = ta[a]
            peak = max(post_v)
            end = median(post_v[-max(1, len(post_v) // 5):])
            # spike: a sustained elevation near the peak, then a clear
            # decline to an end level well below the peak (a step's brief
            # overshoot is not sustained, a step/rise never declines)
            if peak - b0 > 0.35 and peak - end > 0.25 \
                    and end - b0 < 0.6 * (peak - b0):
                lvl70 = b0 + 0.7 * (peak - b0)
                el = [(post_t[k], post_v[k]) for k in range(len(post_v))
                      if post_v[k] > lvl70]
                dur = el[-1][0] - el[0][0] if len(el) >= 2 else 0.0
                if len(el) >= 5 and dur >= 2.0:
                    # a restart transient decays; a spike holds its level
                    if dur < 3.0:
                        h = len(el) // 2
                        if h and (median([x[1] for x in el[:h]])
                                  - median([x[1] for x in el[h:]]) > 0.15):
                            continue
                    return "spike_recovery", round(onset, 4)
            # step / rise: the post-onset level stays clearly above baseline
            if median(post_v) - b0 > 0.12 or end - b0 > 0.15:
                # rise vs step: when is 90% of the end level reached?
                target = b0 + 0.9 * (end - b0)
                t90 = None
                for k in range(len(post_v)):
                    if post_v[k] >= target:
                        t90 = post_t[k]
                        break
                if t90 is None:
                    t90 = post_t[-1]
                span2 = ta[-1] - onset
                frac = (t90 - onset) / span2 if span2 > 0 else 1.0
                # end slope: is the level still climbing in the last fifth?
                last = post_v[-max(1, len(post_v) // 5):]
                prev = post_v[-2 * max(1, len(post_v) // 5):
                             -max(1, len(post_v) // 5)] or last
                rising = median(last) - median(prev) > 0.08
                if frac > 0.45 or rising:
                    return "sustained_rise", round(onset, 4)
                return "step_stable", round(onset, 4)
    # a short spike the level curve may have missed
    si = spike_scan(ta, ya, b0)
    if si is not None and si >= 6 and ta[si - 1] - ta[0] >= 10.0 \
            and m - si >= 7 and ta[-1] - ta[si] >= 14.0:
        return "spike_recovery", round(ta[si], 4)
    # Rule C: a clear upward departure only at the very end, 2-5 elevated
    # active readings, less than 7 days from the gap midpoint to the end.
    tail = 0
    for k in range(m - 1, -1, -1):
        if ya[k] > b0 + 0.30:
            tail += 1
        else:
            break
    if 2 <= tail <= 5:
        k = m - tail
        pre = ya[max(0, k - 7):k]
        if pre and abs(median(pre) - b0) < 0.15:
            mid = 0.5 * (ta[k - 1] + ta[k]) if k > 0 else ta[k]
            if ta[-1] - mid < 7.0:
                # not a restart transient (decaying) or a return to an
                # earlier high regime
                if ya[-1] > b0 + 0.15:
                    early = median(ya[:max(1, m // 5)])
                    if abs(median(ya[k:]) - early) > 0.15:
                        return "insufficient_data", None
    return "no_change", None


def main():
    in_dir = os.environ.get("MAKEFUN_INPUT_DIR", "/input")
    out_dir = os.environ.get("MAKEFUN_OUTPUT_DIR", "/output")
    os.makedirs(out_dir, exist_ok=True)
    names = sorted(os.listdir(in_dir))
    for name in names:
        if not name.endswith(".in"):
            continue
        stem = name[:-3]
        with open(os.path.join(in_dir, name), "r", encoding="utf-8") as fh:
            data = json.loads(fh.read())
        label, onset = classify(data["timestamps"], data["values"])
        out = {"label": label, "onset_time": onset}
        with open(os.path.join(out_dir, stem + ".out"), "w",
                  encoding="utf-8") as fh:
            fh.write(json.dumps(out) + "\n")


if __name__ == "__main__":
    main()
