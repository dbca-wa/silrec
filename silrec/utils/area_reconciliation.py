"""
Area reconciliation for shapefile cuts.

Reverse out the original (pre-first-cut) area of each historical polygon
touched by a proposal's shapefile cut, and verify area conservation against the
current ``polygon`` / ``cohort`` / ``assign_cht_to_ply`` tables.

The original area is lost from ``polygon.area_ha`` on the first cut (it is
overwritten with the reduced value), so ``Polygon.area_ha_orig`` +
``Polygon.orig_polygon_id`` act as the base markers: they are captured at the
first cut and inherited unchanged by every descendant piece, letting the
original area be reversed out after any number of subsequent cuts.

For polygons processed before those markers existed, the reconciliation falls
back to the stored per-iteration ``cht_init`` / ``cht_new`` output captured in
``Proposal.geojson_data_processed_iters``.
"""

import json
import logging

import pandas as pd

from silrec.components.forest_blocks.models import AssignChtToPly, Polygon

logger = logging.getLogger(__name__)

# Maximum absolute difference (ha) treated as a pass. Sliver removal and planar
# enforcement drop tiny fragments (> 1 m2), so sub-metre discrepancies are expected.
DEFAULT_TOLERANCE_HA = 0.01


def _stored_cht(proposal):
    """Yield (cht_init_df, cht_new_df) for every processed iteration."""
    iters = proposal.geojson_data_processed_iters or {}
    for key, value in iters.items():
        if not str(key).startswith('geometry_'):
            continue
        if not isinstance(value, dict):
            continue
        cht_init = value.get('cht_init')
        cht_new = value.get('cht_new')
        init_df = None
        new_df = None
        try:
            init_df = pd.DataFrame(json.loads(cht_init)) if cht_init else None
        except Exception:
            init_df = None
        try:
            new_df = pd.DataFrame(json.loads(cht_new)) if cht_new else None
        except Exception:
            new_df = None
        yield init_df, new_df


def reverse_out_original_area(proposal, tolerance=DEFAULT_TOLERANCE_HA):
    """Reverse out the original area of each historical polygon cut by this proposal.

    Returns a list of dicts, one per original polygon family:
      orig_polygon_id, name, area_ha_orig, pieces[], sum_area_ha, diff, pass
    """
    # 1. Original polygons cut by this proposal (from stored cht_init), with the
    #    area prior to this cut (area_ha_orig) as the immediate fallback.
    originals = {}   # polygon_id -> {'name': ..., 'area_ha_orig': ...}
    pieces_by_orig = {}  # polygon_id -> set(poly_id_new) for status_current=True
    for init_df, new_df in _stored_cht(proposal):
        if init_df is not None and not init_df.empty and 'polygon_id' in init_df.columns:
            for _, r in init_df.iterrows():
                try:
                    pid = int(r['polygon_id'])
                except (TypeError, ValueError):
                    continue
                area = r.get('area_ha_orig')
                try:
                    area = float(area) if pd.notna(area) else None
                except (TypeError, ValueError):
                    area = None
                originals.setdefault(pid, {'name': r.get('name'), 'area_ha_orig': area})

        if new_df is not None and not new_df.empty and 'polygon_id' in new_df.columns and 'poly_id_new' in new_df.columns:
            for _, r in new_df.iterrows():
                if not bool(r.get('status_current')):
                    continue
                try:
                    pid = int(r['polygon_id'])
                    new_id = int(r['poly_id_new'])
                except (TypeError, ValueError):
                    continue
                pieces_by_orig.setdefault(pid, set()).add(new_id)

    rows = []
    for pid in sorted(originals):
        meta = originals[pid]
        poly = Polygon.objects.filter(polygon_id=pid).first()
        root_id = (poly.orig_polygon_id if poly and poly.orig_polygon_id is not None else pid)
        orig_area = (poly.area_ha_orig if poly and poly.area_ha_orig is not None else meta['area_ha_orig'])

        # Resolve the current pieces. Prefer the DB base-marker lineage; fall back
        # to the stored cht_new (poly_id_new) for legacy polygons without markers.
        family = None
        if poly is not None and poly.orig_polygon_id is not None:
            family = Polygon.objects.filter(orig_polygon_id=root_id).order_by('polygon_id')
        if family is None or not family.exists():
            piece_ids = pieces_by_orig.get(pid, {pid})
            family = Polygon.objects.filter(polygon_id__in=piece_ids).order_by('polygon_id')

        pieces = []
        total = 0.0
        for p in family:
            ac2p = (
                AssignChtToPly.objects
                .filter(polygon_id=p.polygon_id, status_current=True)
                .select_related('cohort')
                .first()
            )
            pieces.append({
                'polygon_id': p.polygon_id,
                'name': p.name,
                'area_ha': float(p.area_ha) if p.area_ha is not None else None,
                'cohort_id': ac2p.cohort_id if ac2p else None,
                'obj_code': (ac2p.cohort.obj_code if ac2p and ac2p.cohort else None),
            })
            total += float(p.area_ha or 0.0)

        orig_area_f = float(orig_area) if orig_area is not None else None
        diff = (round(total - orig_area_f, 6) if orig_area_f is not None else None)
        rows.append({
            'orig_polygon_id': root_id,
            'name': meta.get('name') or (poly.name if poly else None),
            'area_ha_orig': orig_area_f,
            'pieces': pieces,
            'sum_area_ha': round(total, 6),
            'diff': diff,
            'pass': (abs(diff) <= tolerance) if diff is not None else None,
        })

    return rows


def backfill_base_markers():
    """Seed base markers (area_ha_orig + orig_polygon_id) from stored cht_init/cht_new.

    For polygons cut before these fields existed, the original area was already
    overwritten in ``polygon.area_ha``. This reconstructs it from the stored
    per-iteration output: the FIRST proposal to cut a polygon records its true
    original area in ``cht_init.area_ha_orig``. Idempotent — only fills null
    markers — and safe to run repeatedly.

    Returns the number of polygon records updated.
    """
    from silrec.components.proposals.models import Proposal

    updated = 0
    qs = Proposal.objects.filter(geojson_data_processed_iters__isnull=False).order_by('id')
    for proposal in qs:
        originals = {}  # polygon_id -> area_ha_orig (first cut == true original)
        pieces = {}     # parent polygon_id -> set(child poly_id_new)
        for init_df, new_df in _stored_cht(proposal):
            if init_df is not None and not init_df.empty and 'polygon_id' in init_df.columns:
                for _, r in init_df.iterrows():
                    try:
                        pid = int(r['polygon_id'])
                    except (TypeError, ValueError):
                        continue
                    if pid in originals:
                        continue
                    area = r.get('area_ha_orig')
                    try:
                        area = float(area) if pd.notna(area) else None
                    except (TypeError, ValueError):
                        area = None
                    originals[pid] = area

            if new_df is not None and not new_df.empty and 'polygon_id' in new_df.columns and 'poly_id_new' in new_df.columns:
                for _, r in new_df.iterrows():
                    try:
                        pid = int(r['polygon_id'])
                        new_id = int(r['poly_id_new'])
                    except (TypeError, ValueError):
                        continue
                    if new_id != pid:
                        pieces.setdefault(pid, set()).add(new_id)

        # 1. Mark the original (pre-cut) polygons.
        for pid, orig_area in originals.items():
            poly = Polygon.objects.filter(polygon_id=pid).first()
            if poly is None:
                continue
            changed = False
            if poly.area_ha_orig is None and orig_area is not None:
                poly.area_ha_orig = orig_area
                changed = True
            if poly.orig_polygon_id is None:
                poly.orig_polygon_id = pid
                changed = True
            if changed:
                poly.save(update_fields=['area_ha_orig', 'orig_polygon_id'])
                updated += 1

        # 2. Inherit markers onto the cut pieces.
        for parent_pid, children in pieces.items():
            parent = Polygon.objects.filter(polygon_id=parent_pid).first()
            if parent is None:
                continue
            for child_id in children:
                child = Polygon.objects.filter(polygon_id=child_id).first()
                if child is None:
                    continue
                changed = False
                if child.area_ha_orig is None and parent.area_ha_orig is not None:
                    child.area_ha_orig = parent.area_ha_orig
                    changed = True
                if child.orig_polygon_id is None and parent.orig_polygon_id is not None:
                    child.orig_polygon_id = parent.orig_polygon_id
                    changed = True
                if changed:
                    child.save(update_fields=['area_ha_orig', 'orig_polygon_id'])
                    updated += 1

    return updated
