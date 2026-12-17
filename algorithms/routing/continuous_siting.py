"""Solve a fixed tower sequence as two sparse second-order cone programs."""

from time import perf_counter

import numpy as np
from scipy import sparse

from modeling.routing.types import Route
from .safe_corridor import heading_bounds, safe_radii
from .strict_seed import SearchBudgetExhausted


def _solver():
    try:
        import clarabel
    except ImportError as exc:
        raise RuntimeError("连续布塔需要 Clarabel。请按 markdown/LOCAL_RUN_GUIDE.md 安装选线依赖。") from exc
    return clarabel


def _constraints(xy, radii, problem, solver):
    """Variables are xy offsets (including the two fixed endpoints), then one length per span."""
    n = len(xy)
    m = n - 1
    c = problem.constraints
    low, high = heading_bounds(xy, c.max_turn_deg, problem.start_heading, problem.end_heading)
    if np.any(low > high):
        return None
    basis = sparse.eye(2 * n + m, format="csr")
    shifts, lengths = basis[:2 * n], basis[2 * n:]
    diff = shifts[2:] - shifts[:-2]
    delta = np.diff(xy, axis=0)
    rows = [lengths]
    rhs = [np.full(m, c.max_span_m - 1e-6)]
    for normals in (np.column_stack((np.sin(low), -np.cos(low))), np.column_stack((-np.sin(high), np.cos(high)))):
        rows.append(diff[0::2].multiply(normals[:, :1]) + diff[1::2].multiply(normals[:, 1:]))
        rhs.append(-np.sum(normals * delta, axis=1))
    # Support planes keep even non-neighboring tower disks apart. Endpoints have no tower footprint.
    a, b = np.triu_indices(n - 2, 1)
    a, b = a + 1, b + 1
    distance = np.linalg.norm(xy[b] - xy[a], axis=1)
    near = distance <= 2 * c.tower_radius_m + radii[a] + radii[b] + 1e-6
    if near.any():
        a, b, distance = a[near], b[near], distance[near]
        if np.any(distance == 0):
            return None
        normal = (xy[b] - xy[a]) / distance[:, None]
        rows.append((shifts[2*a] - shifts[2*b]).multiply(normal[:, :1]) +
                    (shifts[2*a + 1] - shifts[2*b + 1]).multiply(normal[:, 1:]))
        rhs.append(distance - 2 * c.tower_radius_m - 1e-6)

    cones = [solver.NonnegativeConeT(sum(map(len, rhs)))]
    for i, radius in enumerate(radii):
        shift = shifts[2*i:2*i+2]
        if radius == 0.:
            rows.append(shift)
            rhs.append(np.zeros(2))
            cones.append(solver.ZeroConeT(2))
        else:
            rows.extend((sparse.csr_matrix((1, basis.shape[1])), -shift))
            rhs.append([radius, 0., 0.])
            cones.append(solver.SecondOrderConeT(3))
    for i, edge in enumerate(delta):
        rows.extend((-lengths[i], -diff[2*i:2*i+2]))
        rhs.append([0., *edge])
        cones.append(solver.SecondOrderConeT(3))
    return sparse.vstack(rows, format="csc"), np.concatenate(rhs), cones, diff[2:] - diff[:-2]


def optimize_chain(problem, xy, settings, deadline, check, record):
    solver = _solver()
    radii = safe_radii(problem, xy, settings, check)
    record["movable"] = int((radii > 0).sum())
    if not record["movable"]:
        return None
    system = _constraints(xy, radii, problem, solver)
    if system is None:
        record["solver_status"] = ["empty_heading_intersection"]
        return None
    a, b, cones, second = system
    n = len(xy)
    q = np.r_[np.zeros(2*n), np.ones(n-1)]
    statuses = record["solver_status"] = []

    def solve(hessian, linear, matrix, rhs, blocks):
        check()
        options = solver.DefaultSettings()
        options.verbose = False
        options.max_threads = 1
        options.time_limit = deadline - perf_counter()
        if options.time_limit <= 0:
            raise SearchBudgetExhausted("time")
        optimizer = solver.DefaultSolver(hessian, linear, matrix, rhs, blocks, options)
        # Python exceptions must not unwind through a native callback.
        cancelled = []
        def interrupt(_info):
            try:
                check()
            except Exception as exc:
                cancelled.append(exc)
                return True
            return False
        optimizer.set_termination_callback(interrupt)
        result = optimizer.solve()
        if cancelled:
            raise cancelled[0]
        check()
        statuses.append(str(result.status))
        if result.status in (solver.SolverStatus.Solved, solver.SolverStatus.AlmostSolved):
            delta = np.array(result.x[:2*n]).reshape(-1, 2)
            if np.all(np.isfinite(delta)):
                return xy[1:-1] + delta[1:-1]
        return None

    solution = solve(sparse.csc_matrix((len(q), len(q))), q, a, b, cones)
    if solution is None:
        return None
    # Secondary smoothness cannot buy arbitrarily more length.
    line = np.vstack([problem.start, solution, problem.end])
    length = np.linalg.norm(np.diff(line, axis=0), axis=1).sum()
    hessian = sparse.triu(second.T @ second, format="csc")
    linear = second.T @ np.diff(xy, n=2, axis=0).ravel()
    refined = solve(hessian, linear, sparse.vstack([a, q[None]], format="csc"),
                    np.r_[b, length + settings.length_tolerance_m], cones + [solver.NonnegativeConeT(1)])
    return Route(solution if refined is None else refined)
