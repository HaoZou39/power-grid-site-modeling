import numpy as np

from modeling import haul_projection


def test_direct_projection_uses_double_precision_for_float32_road_lengths():
    # Both endpoints lie exactly on x+y=36.25, but the squared length rounds in float32.
    shift = 2. ** -12
    road = np.array([[.03125, 36.21875, 34.53125 + shift, 1.71875 - shift]], dtype=np.float32)
    points = np.array([[17.75, 17.75]])
    contact, _ = haul_projection.nearest_on_segments(points, road)
    np.testing.assert_allclose(contact, [[18.125, 18.125]], rtol=0, atol=1e-14)


def test_indexed_contacts_match_exhaustive_for_ties_and_uncovered_gates(monkeypatch):
    segments = np.array([
        [1, 2.0 ** -26, 1, 2.0 ** -26], [1, 0, 1, 0],
        [9, 1, 11, 1], [11, 1, 9, 1], [20, 3, 20, 3],
        [90, 99, 99, 110], [103, 100, 103, 100],
    ])
    centers = np.array([[0, 0], [10, 0], [20, 0], [20, 1], [40, 0], [100, 100]], dtype=np.float64)
    exhaustive = haul_projection.nearest_on_segments
    expected_contacts, expected_edges = exhaustive(centers, segments)
    # The first two roads have different squared distances but their square roots tie.
    # At the last point only the more distant segment's envelope touches the query box.
    assert expected_edges.tolist() == [0, 2, 4, 4, 4, 6]
    fallback = []

    def observed(points, roads):
        fallback.extend(points.tolist())
        return exhaustive(points, roads)

    monkeypatch.setattr(haul_projection, "nearest_on_segments", observed)
    monkeypatch.setattr(haul_projection, "_MAX_QUERY_BOXES", 2)
    contacts, edges = haul_projection.project_gate_centers(centers, segments)
    assert contacts.tobytes() == expected_contacts.tobytes()
    np.testing.assert_array_equal(edges, expected_edges)
    assert fallback == centers[2:].tolist()
