"""Exact Set Cover Benchmark: fast exact solver, Python 3.13,
standard library only.

Reads a batch of set-cover instances from <input>/<id>.in (the only
file in <input>) and writes one line per instance -- the exact
minimum number of subsets covering the universe, or -1 when some
element is in no subset -- to <output>/<id>.out, where <input> and
<output> are MAKEFUN_INPUT_DIR / MAKEFUN_OUTPUT_DIR when the harness
sets them and /input / /output otherwise.  Standard input is closed
and standard output is not read, so this program does file I/O only;
it fails loudly (exit 2) when no batch file is mounted instead of
blocking on stdin.

Method.  Subsets are Python-int bitmasks over at most 40 elements.
Dominated subsets are dropped and the instance is split into
connected components (elements linked by sharing a subset), each
solved apart and summed, with elements renumbered by increasing
degree.  A greedy cover (with redundant subsets removed) gives an
upper bound; a packing of pairwise incompatible elements gives a
first lower bound.

The search is iterative deepening on the cover size k, branching on
the uncovered element with the fewest still-available subsets: the
branches take one of those subsets and exclude the ones tried
before it, so the available-set mask shrinks along every path and
no cover is generated twice.  Dominated branches (whose newly
covered elements are a subset of an earlier branch's) are skipped,
and failed (uncovered, available) states are memoised.

Pruning uses dual weights: a weight per element such that the
weights in any one subset sum to at most 1, so the weights of the
uncovered elements lower-bound the subsets still needed.  The
weights start proportional to degree**-0.35, scaled to be feasible,
and at every search node they are raised again by coordinate ascent
(each uncovered element's weight grows until some available subset
containing it is tight), which is exactly the strengthening the
excluded subsets and covered elements make possible.  Loads (the
weight sum of each subset) are maintained incrementally down the
recursion, so a node costs a few big-int operations and small list
copies.  This bound is close to the fractional-cover optimum on
these instances without paying for a simplex solve per instance.

Parsing is the other half of the cost at up to 64 instances.  The
input format is fixed (plain decimal integers, one space between
numbers, LF line ends), so the bytes become a JSON array by swapping
the two separator bytes for commas, and the standard library's C
JSON scanner reads every integer exactly.  Any surprise in that
path falls back to map(int, data.split()).

The output file is written mode 0644; /output itself is never
chmod'ed.
"""

import gc
import math
import os
import sys

sys.setrecursionlimit(10000)

# degree -> degree**-0.35, the starting dual weights
POW035 = [0.0] + [d ** (-0.35) for d in range(1, 65)]

# both input separators (LF and space) become commas, in one
# translate pass instead of two replace passes over the batch
_SEPARATORS = bytes.maketrans(b"\n ", b",,")


def _parse(data):
    """Whole input file as bytes -> flat list of ints."""
    try:
        from _json import make_scanner

        class _Ctx:
            pass

        ctx = _Ctx()
        ctx.object_hook = None
        ctx.object_pairs_hook = None
        ctx.parse_int = int
        ctx.parse_float = float
        ctx.parse_constant = float
        ctx.strict = True
        ctx.memo = {}
        text = data.rstrip().translate(_SEPARATORS)
        return make_scanner(ctx)("[" + text.decode() + "]", 0)[0]
    except Exception:
        return list(map(int, data.split()))


def _maximal(sets):
    """Drop empty, duplicate and dominated subsets."""
    sets = sorted({m for m in sets if m})
    sets.sort(key=int.bit_count, reverse=True)
    keep = []
    for m in sets:
        if any(m & ~k == 0 for k in keep):
            continue
        keep.append(m)
    return keep


def _remove_redundant(chosen, full):
    """Drop subsets whose elements the others already cover."""
    i = len(chosen) - 1
    while i >= 0:
        rest = 0
        for j, o in enumerate(chosen):
            if j != i:
                rest |= o
        if rest == full:
            del chosen[i]
        i -= 1
    return chosen


def _solve_component(U, sets):
    """Exact minimum cover of one connected component.

    sets are maximal, their union is the whole universe of U
    elements (renumbered by increasing degree by the caller).
    """
    full = (1 << U) - 1
    M = len(sets)
    if full in sets:
        return 1
    elems = []
    elem_idx = [[] for _ in range(U)]
    for j, m in enumerate(sets):
        es = []
        y = m
        while y:
            b = y & -y
            e = b.bit_length() - 1
            es.append(e)
            elem_idx[e].append(j)
            y ^= b
        elems.append(tuple(es))
    conflict = [0] * U
    for e in range(U):
        c = 0
        for j in elem_idx[e]:
            c |= sets[j]
        conflict[e] = c
    # packing lower bound: greedily take elements no subset covers
    # two of (lowest degree first, by the caller's renumbering)
    cnt = 0
    y = full
    while y:
        b = y & -y
        cnt += 1
        y &= ~conflict[b.bit_length() - 1]
    maxsz = max(m.bit_count() for m in sets)
    lb = max(cnt, -(-U // maxsz))
    # greedy upper bound
    cov = 0
    chosen = []
    while cov != full:
        b = max(sets, key=lambda m: (m & ~cov).bit_count())
        chosen.append(b)
        cov |= b
    ub = len(_remove_redundant(chosen, full))
    if lb >= ub:
        return ub
    deg = [len(elem_idx[e]) for e in range(U)]
    w = [POW035[deg[e]] for e in range(U)]
    ml = max(sum(map(w.__getitem__, es)) for es in elems)
    if ml > 1.0:
        w = [v / ml for v in w]
    loads = [sum(map(w.__getitem__, es)) for es in elems]
    val = sum(w)
    # root coordinate ascent on the dual weights
    for e in range(U):
        delta = 1.0
        for j in elem_idx[e]:
            slack = 1.0 - loads[j]
            if slack < delta:
                delta = slack
        if delta > 1e-9:
            w[e] += delta
            val += delta
            for j in elem_idx[e]:
                loads[j] += delta
    if math.ceil(val - 1e-7) > lb:
        lb = math.ceil(val - 1e-7)
    if lb >= ub:
        return ub
    # heuristic cover: subsets in decreasing weight order
    set_w = [sum(map(w.__getitem__, es)) for es in elems]
    cov = 0
    chosen = []
    for j in sorted(range(M), key=set_w.__getitem__, reverse=True):
        if sets[j] & ~cov:
            chosen.append(sets[j])
            cov |= sets[j]
            if cov == full:
                break
    ub = min(ub, len(_remove_redundant(chosen, full)))
    if lb >= ub:
        return ub

    failed = {}

    def dfs(unc, avail_mask, avail_bool, counts, rem, wl, ld, wsum):
        # wl/ld are owned by this call (copies made by the parent)
        if unc == 0:
            return True
        if rem == 0:
            return False
        if rem == 1:
            y = avail_mask
            while y:
                b = y & -y
                j = b.bit_length() - 1
                y ^= b
                if sets[j] & unc == unc:
                    return True
            return False
        # raise dual weights by coordinate ascent over the uncovered
        # elements, against the still-available subsets only
        y = unc
        while y:
            b = y & -y
            e = b.bit_length() - 1
            y ^= b
            delta = 1.0
            has = False
            for j in elem_idx[e]:
                if avail_bool[j]:
                    has = True
                    slack = 1.0 - ld[j]
                    if slack < delta:
                        delta = slack
            if not has:
                return False
            if delta > 1e-9:
                wl[e] += delta
                wsum += delta
                for j in elem_idx[e]:
                    if avail_bool[j]:
                        ld[j] += delta
                if wsum > rem + 1e-7:
                    return False
        if wsum > rem + 1e-7:
            return False
        # packing bound
        cnt = 0
        y = unc
        while y:
            b = y & -y
            cnt += 1
            if cnt > rem:
                return False
            y &= ~conflict[b.bit_length() - 1]
        key = (unc, avail_mask)
        if failed.get(key, -1) >= rem:
            return False
        # branch on the uncovered element with fewest available subsets
        e = -1
        bestn = 999
        y = unc
        while y:
            b = y & -y
            ee = b.bit_length() - 1
            y ^= b
            n = counts[ee]
            if n < bestn:
                bestn = n
                e = ee
            if n <= 2:
                break
        if bestn == 0:
            return False
        cand = [j for j in elem_idx[e] if avail_bool[j]]
        gains = [sets[j] & unc for j in cand]
        pcs = [g.bit_count() for g in gains]
        order = sorted(range(len(cand)), key=pcs.__getitem__, reverse=True)
        seen = []
        excluded = []
        for i in order:
            j = cand[i]
            g = gains[i]
            dominated = False
            for h in seen:
                if g & ~h == 0:
                    dominated = True
                    break
            if dominated:
                excluded.append(j)
                continue
            seen.append(g)
            dw = 0.0
            y = g
            while y:
                b = y & -y
                dw += wl[b.bit_length() - 1]
                y ^= b
            if wsum - dw <= rem - 1 + 1e-7:
                removed = excluded + [j]
                child_bool = avail_bool[:]
                child_counts = counts[:]
                child_mask = avail_mask
                for r in removed:
                    child_bool[r] = False
                    child_mask &= ~(1 << r)
                    for ee in elems[r]:
                        child_counts[ee] -= 1
                child_w = wl[:]
                child_loads = ld[:]
                y = g
                while y:
                    b = y & -y
                    ee = b.bit_length() - 1
                    y ^= b
                    we = child_w[ee]
                    if we:
                        child_w[ee] = 0.0
                        for jj in elem_idx[ee]:
                            child_loads[jj] -= we
                if dfs(unc & ~sets[j], child_mask, child_bool,
                       child_counts, rem - 1, child_w, child_loads,
                       wsum - dw):
                    return True
            excluded.append(j)
        if failed.get(key, -1) < rem:
            failed[key] = rem
        return False

    avail_mask = (1 << M) - 1
    avail_bool = [True] * M
    k = lb
    while k < ub:
        if dfs(full, avail_mask, avail_bool[:], deg[:], k,
               w[:], loads[:], val):
            return k
        k += 1
    return ub


def _solve_instance(U, sets):
    full = (1 << U) - 1
    union = 0
    for m in sets:
        union |= m
    if union != full:
        return -1
    sets = _maximal(sets)
    elem_sets = [[] for _ in range(U)]
    for m in sets:
        y = m
        while y:
            b = y & -y
            elem_sets[b.bit_length() - 1].append(m)
            y ^= b
    conflict = [0] * U
    for e in range(U):
        c = 0
        for m in elem_sets[e]:
            c |= m
        conflict[e] = c
    comps = []
    seen = 0
    for e in range(U):
        if seen >> e & 1:
            continue
        comp = 0
        front = 1 << e
        while front:
            comp |= front
            nxt = 0
            y = front
            while y:
                b = y & -y
                nxt |= conflict[b.bit_length() - 1]
                y ^= b
            front = nxt & ~comp
        seen |= comp
        comps.append(comp)
    total = 0
    for comp in comps:
        elems_list = [e for e in range(U) if comp >> e & 1]
        elems_list.sort(key=lambda e: len(elem_sets[e]))
        remap = {old: new for new, old in enumerate(elems_list)}
        sub = []
        for m in sets:
            if m & comp:
                nm = 0
                y = m & comp
                while y:
                    b = y & -y
                    nm |= 1 << remap[b.bit_length() - 1]
                    y ^= b
                sub.append(nm)
        if len(comps) > 1:
            sub = _maximal(sub)
        total += _solve_component(len(elems_list), sub)
    return total


def solve(data):
    """Whole input file as bytes -> answer text, one line per instance."""
    nums = _parse(data)
    if not nums:
        return ""
    t = nums[0]
    i = 1
    out = []
    for _ in range(t):
        U = nums[i]
        M = nums[i + 1]
        i += 2
        sets = []
        for _ in range(M):
            k = nums[i]
            i += 1
            mask = 0
            for e in nums[i:i + k]:
                mask |= 1 << e
            i += k
            sets.append(mask)
        out.append(str(_solve_instance(U, sets)))
    return "\n".join(out) + "\n"


def main():
    gc.disable()
    in_dir = os.environ.get("MAKEFUN_INPUT_DIR") or "/input"
    out_dir = os.environ.get("MAKEFUN_OUTPUT_DIR") or "/output"
    if os.path.isfile(in_dir):
        in_path = in_dir
    else:
        try:
            names = os.listdir(in_dir)
        except OSError:
            names = []
        picked = None
        for name in names:
            if name.endswith(".in"):
                picked = name
                break
        if picked is None and len(names) == 1:
            picked = names[0]
        if picked is None:
            sys.stderr.write("exact-set-cover: no batch file in %s\n" % in_dir)
            return 2
        in_path = os.path.join(in_dir, picked)
    with open(in_path, "rb") as fh:
        data = fh.read()
    out_text = solve(data)
    base = os.path.basename(in_path)
    if base.endswith(".in"):
        base = base[:-3]
    try:
        os.makedirs(out_dir, exist_ok=True)
    except OSError:
        pass
    out_path = os.path.join(out_dir, base + ".out")
    with open(out_path, "wb") as fh:
        fh.write(out_text.encode("ascii"))
    try:
        os.chmod(out_path, 0o644)
    except OSError:
        pass
    return 0


if __name__ == "__main__":
    sys.exit(main())
