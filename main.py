import os
import sys

# Futoshiki solver: bitmask domains, queue-driven propagation
# (singleton peer elimination, inequality bound arc-consistency,
# hidden singles per row/column), MRV branching.

_cache = {}


def tables(n):
    t = _cache.get(n)
    if t is not None:
        return t
    m = n * n
    peers = []
    for i in range(m):
        r, c = divmod(i, n)
        ps = [r * n + j for j in range(n) if j != c]
        ps += [j * n + c for j in range(n) if j != r]
        peers.append(tuple(ps))
    units = []
    for r in range(n):
        units.append(tuple(r * n + j for j in range(n)))
    for c in range(n):
        units.append(tuple(j * n + c for j in range(n)))
    cell_units = [(i // n, n + i % n) for i in range(m)]
    # below[v]: bits for values < v ; above[v]: bits for values > v
    below = [0] * (n + 2)
    above = [0] * (n + 2)
    for v in range(1, n + 1):
        below[v] = (1 << (v - 1)) - 1
        above[v] = ((1 << n) - 1) ^ ((1 << v) - 1)
    t = (peers, units, cell_units, below, above, (1 << n) - 1)
    _cache[n] = t
    return t


def solve_one(n, givens, edges):
    peers, units, cell_units, below, above, full = tables(n)
    m = n * n
    # inequality adjacency: ineq[i] = list of (other, i_is_smaller)
    ineq = [[] for _ in range(m)]
    succ = [[] for _ in range(m)]
    pred = [[] for _ in range(m)]
    for a, b in edges:  # a < b
        ineq[a].append((b, True))
        ineq[b].append((a, False))
        succ[a].append(b)
        pred[b].append(a)
    # longest chain bounds: lo = 1 + longest chain of predecessors,
    # hi = n - longest chain of successors
    lo = [0] * m
    hi = [0] * m

    def chain(i, adj, memo):
        v = memo[i]
        if v:
            return v
        memo[i] = -1  # cycle guard (should not happen)
        best = 0
        for j in adj[i]:
            w = chain(j, adj, memo)
            if w > best:
                best = w
        memo[i] = best + 1
        return best + 1

    dom = [full] * m
    for i in range(m):
        if succ[i] or pred[i]:
            l = chain(i, pred, lo)          # min value
            h = n - chain(i, succ, hi) + 1  # max value
            dom[i] = full & ~below[l] & ~above[h]
    for i, g in enumerate(givens):
        if g:
            dom[i] = 1 << (g - 1)

    def propagate(dom, stack):
        # stack: cells whose domain just shrank
        unit_dirty = bytearray(2 * n)
        unit_stack = []
        for i in stack:
            u, w = cell_units[i]
            if not unit_dirty[u]:
                unit_dirty[u] = 1
                unit_stack.append(u)
            if not unit_dirty[w]:
                unit_dirty[w] = 1
                unit_stack.append(w)
        while stack or unit_stack:
            while stack:
                i = stack.pop()
                d = dom[i]
                if not d:
                    return False
                if d & (d - 1) == 0:  # singleton: remove from peers
                    nd = ~d
                    for p in peers[i]:
                        pd = dom[p]
                        if pd & d:
                            pd &= nd
                            if not pd:
                                return False
                            dom[p] = pd
                            stack.append(p)
                            u, w = cell_units[p]
                            if not unit_dirty[u]:
                                unit_dirty[u] = 1
                                unit_stack.append(u)
                            if not unit_dirty[w]:
                                unit_dirty[w] = 1
                                unit_stack.append(w)
                # inequality bounds
                dmin = (d & -d).bit_length()      # smallest value
                dmax = d.bit_length()             # largest value
                for other, smaller in ineq[i]:
                    od = dom[other]
                    if smaller:  # i < other: other > dmin
                        nd = od & above[dmin]
                    else:        # other < i: other < dmax
                        nd = od & below[dmax]
                    if nd != od:
                        if not nd:
                            return False
                        dom[other] = nd
                        stack.append(other)
                        u, w = cell_units[other]
                        if not unit_dirty[u]:
                            unit_dirty[u] = 1
                            unit_stack.append(u)
                        if not unit_dirty[w]:
                            unit_dirty[w] = 1
                            unit_stack.append(w)
            while unit_stack:
                u = unit_stack.pop()
                unit_dirty[u] = 0
                once = 0
                twice = 0
                for i in units[u]:
                    d = dom[i]
                    twice |= once & d
                    once |= d
                if once != full:
                    return False
                singles = once & ~twice
                while singles:
                    bit = singles & -singles
                    singles ^= bit
                    for i in units[u]:
                        if dom[i] & bit:
                            if dom[i] != bit:
                                dom[i] = bit
                                stack.append(i)
                                a, b = cell_units[i]
                                if not unit_dirty[a]:
                                    unit_dirty[a] = 1
                                    unit_stack.append(a)
                                if not unit_dirty[b]:
                                    unit_dirty[b] = 1
                                    unit_stack.append(b)
                            break
                if stack:
                    break
        return True

    if not propagate(dom, list(range(m))):
        return dom

    # search depth is at most the number of cells (64), well under the
    # default recursion limit
    def search(dom):
        # MRV cell
        best = -1
        best_count = 99
        for i, d in enumerate(dom):
            c = d.bit_count()
            if 1 < c < best_count:
                best_count = c
                best = i
                if c == 2:
                    break
        if best < 0:
            return dom
        d = dom[best]
        while d:
            bit = d & -d
            d ^= bit
            nd = dom[:]
            nd[best] = bit
            if propagate(nd, [best]):
                r = search(nd)
                if r is not None:
                    return r
        return None

    return search(dom)


def run(data):
    it = iter(map(int, data.split()))
    try:
        t = next(it)
    except StopIteration:
        return b""
    out = bytearray()
    for _ in range(t):
        n = next(it)
        k = next(it)
        givens = [next(it) for _ in range(n * n)]
        edges = []
        for _ in range(k):
            r1 = next(it); c1 = next(it); r2 = next(it); c2 = next(it)
            edges.append((r1 * n + c1, r2 * n + c2))
        dom = solve_one(n, givens, edges)
        for r in range(n):
            base = r * n
            for c in range(n):
                if c:
                    out.append(32)
                out.append(48 + dom[base + c].bit_length())
            out.append(10)
    return bytes(out)


def main():
    in_dir = os.environ.get("MAKEFUN_INPUT_DIR") or "/input"
    out_dir = os.environ.get("MAKEFUN_OUTPUT_DIR") or "/output"
    names = []
    try:
        names = [x for x in os.listdir(in_dir) if x.endswith(".in")]
    except OSError:
        names = []
    if names:
        for name in names:
            with open(os.path.join(in_dir, name), "rb") as f:
                data = f.read()
            result = run(data)
            os.makedirs(out_dir, exist_ok=True)
            with open(os.path.join(out_dir, name[:-3] + ".out"), "wb") as f:
                f.write(result)
    else:
        sys.stdout.buffer.write(run(sys.stdin.buffer.read()))


if __name__ == "__main__":
    main()
