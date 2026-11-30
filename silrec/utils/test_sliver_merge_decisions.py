"""
Standalone tests for the two-stage sliver-merge decisions.

Run directly (no Django test DB required — pure geometry):

    source venv/bin/activate
    python silrec/utils/test_sliver_merge_decisions.py

These tests verify:
  1. identify_merge_candidates enumerates the slivers and their neighbours.
  2. find_and_merge WITHOUT decisions (auto mode) reproduces the original
     longest-boundary auto-merge behaviour (regression guard).
  3. find_and_merge WITH decisions honours 'skip' and explicit neighbour choice.
"""
import os
import sys

# Make the ``silrec`` package importable when run directly (repo root on path).
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))))

import geopandas as gpd
from shapely.geometry import Polygon

from silrec.utils.sliver_merge import (
    find_and_merge,
    identify_merge_candidates,
)


def build_fixture():
    """Two thin slivers, each adjacent to one or two large neighbours.

    - [0] sliver (2x1) shares a LONG edge (len 2) with [1] and a short edge
      (len 1) with [2] -> longest-boundary neighbour is [1].
    - [3] sliver (2x1) shares an edge (len 2) with [1] only.
    - [1], [2] are large (ratio > threshold) so they are NOT slivers.
    """
    polygons = [
        Polygon([(0, 0), (2, 0), (2, 1), (0, 1)]),    # 0 sliver
        Polygon([(0, 1), (2, 1), (2, 11), (0, 11)]),  # 1 big neighbour
        Polygon([(2, 0), (12, 0), (12, 3), (2, 3)]),  # 2 big neighbour
        Polygon([(0, 11), (2, 11), (2, 12), (0, 12)]),  # 3 sliver
    ]
    return gpd.GeoDataFrame({'id': range(4)}, geometry=polygons, crs='EPSG:28350')


THRESHOLD = 0.5


def test_identify_candidates():
    gdf = build_fixture()
    candidates = identify_merge_candidates(gdf, THRESHOLD)
    idx = sorted(c['index'] for c in candidates)
    assert idx == [0, 3], f'expected slivers [0, 3], got {idx}'

    c0 = next(c for c in candidates if c['index'] == 0)
    neigh_keys = [n['index'] for n in c0['neighbours']]
    # ordered by shared boundary length descending -> [1] (len 2) before [2] (len 1)
    assert neigh_keys[0] == 1, f'longest neighbour should be 1, got {neigh_keys}'
    assert set(neigh_keys) == {1, 2}, f'neighbours should be {1,2}, got {set(neigh_keys)}'

    c3 = next(c for c in candidates if c['index'] == 3)
    assert [n['index'] for n in c3['neighbours']] == [1]

    print('test_identify_candidates: PASS')


def test_auto_merge_regression():
    """find_and_merge with no decisions must behave exactly as before."""
    gdf = build_fixture()
    result = find_and_merge(gdf, THRESHOLD)
    ids = sorted(result['id'].tolist())
    # both slivers (0, 3) merged into their longest-boundary neighbours; 1, 2 remain
    assert ids == [1, 2], f'expected remaining ids [1, 2], got {ids}'
    # neighbour 1 absorbed both slivers 0 and 3 -> area grew by 2+2 = 4 sq units
    area_1 = result.loc[result['id'] == 1, 'geometry'].iloc[0].area
    assert abs(area_1 - 24.0) < 1e-6, f'expected area 24, got {area_1}'
    print('test_auto_merge_regression: PASS')


def test_decisions_skip_and_choose():
    gdf = build_fixture()
    candidates = identify_merge_candidates(gdf, THRESHOLD)
    c0 = next(c for c in candidates if c['index'] == 0)
    c3 = next(c for c in candidates if c['index'] == 3)
    # neighbour 2 of sliver 0 (the short-edge neighbour, NOT the default)
    neigh_2_key = next(n for n in c0['neighbours'] if n['index'] == 2)['key']
    # neighbour 1 of sliver 3
    neigh_1_key = c3['neighbours'][0]['key']

    decisions = {
        c0['key']: neigh_2_key,   # merge sliver 0 into neighbour 2 (explicit choice)
        c3['key']: 'skip',        # do NOT merge sliver 3
    }
    result = find_and_merge(gdf, THRESHOLD, decisions=decisions)
    ids = sorted(result['id'].tolist())
    # sliver 0 merged (gone), sliver 3 kept, neighbours 1, 2 kept
    assert ids == [1, 2, 3], f'expected remaining ids [1, 2, 3], got {ids}'
    # sliver 0 merged into neighbour 2, so neighbour 2 grew (10x3=30 -> +2 = 32)
    area_2 = result.loc[result['id'] == 2, 'geometry'].iloc[0].area
    assert abs(area_2 - 32.0) < 1e-6, f'expected area 32, got {area_2}'
    print('test_decisions_skip_and_choose: PASS')


if __name__ == '__main__':
    test_identify_candidates()
    test_auto_merge_regression()
    test_decisions_skip_and_choose()
    print('\nAll sliver-merge decision tests passed.')
