"""Shapefile processing report (.docx).

For each historical polygon a shapefile intersected, generate a report showing
the initial state (before the cut) and final state (after the cut) of the
``polygon``, ``assign_cht_to_ply`` and ``cohort`` tables, accompanied by
labelled geometry maps.

Initial state is read from the ``silrec.baseline_*`` savepoint tables (populated
by ``create_savepoint()`` just before processing). Final state is read from the
live tables.
"""
import io

from django.db import connection

import geopandas as gpd
import numpy as np
import matplotlib

matplotlib.use('Agg')
import matplotlib.pyplot as plt

from docx import Document
from docx.shared import Inches, Pt, RGBColor
from docx.enum.text import WD_ALIGN_PARAGRAPH
from docx.enum.table import WD_TABLE_ALIGNMENT
from docx.enum.section import WD_ORIENT
from docx.oxml.ns import nsdecls, qn
from docx.oxml import parse_xml
from shapely import wkt as shapely_wkt

# Curated, consistently-named columns (identical in baseline_* and live tables).
POLYGON_COLS = ['polygon_id', 'name', 'area_ha', 'area_ha_orig', 'orig_polygon_id', 'zclosed', 'zfea_id']
AC2P_COLS = ['cht2ply_id', 'polygon_id', 'cohort_id', 'status_current']
COHORT_COLS = ['cohort_id', 'obj_code', 'species', 'target_ba_m2ha', 'resid_ba_m2ha',
               'resid_spha', 'target_spha', 'op_date', 'regen_date', 'treatments', 'stand']


def _fetch(sql, params=()):
    with connection.cursor() as cur:
        cur.execute(sql, list(params))
        return [c[0] for c in cur.description], cur.fetchall()


def _initial_polygon_ids(proposal):
    """Historical polygon ids that the shapefile intersected (from geojson_data_hist)."""
    hist = proposal.geojson_data_hist
    ids = set()
    if isinstance(hist, dict):
        for feat in hist.get('features', []):
            props = feat.get('properties', {}) if isinstance(feat, dict) else {}
            pid = props.get('polygon_id')
            if pid is not None:
                ids.add(pid)
    return sorted(ids)


def _final_polygon_ids(initial_ids):
    """Live polygon ids representing the final state.

    The originals themselves plus any cut pieces that reference them via
    ``orig_polygon_id``.
    """
    sql = (
        'SELECT polygon_id FROM silrec.polygon '
        'WHERE polygon_id = ANY(%s) OR orig_polygon_id = ANY(%s) '
        'ORDER BY polygon_id'
    )
    _, rows = _fetch(sql, [initial_ids, initial_ids])
    return [r[0] for r in rows]


def _snapshot(table, cols, ids):
    """Fetch `cols` from `table` (schema-qualified) for the given polygon ids.

    ``table`` is a table name like ``silrec.baseline_polygon`` or
    ``silrec.polygon``. For polygon tables the filter is on ``polygon_id``; for
    the other two tables it is on ``polygon_id`` as well (assign_cht_to_ply).
    """
    col_list = ', '.join(cols)
    sql = f'SELECT {col_list} FROM {table} WHERE polygon_id = ANY(%s)'
    return _fetch(sql, [ids])


def _cohort_snapshot(table, cohort_ids):
    col_list = ', '.join(COHORT_COLS)
    sql = f'SELECT {col_list} FROM {table} WHERE cohort_id = ANY(%s) ORDER BY cohort_id'
    return _fetch(sql, [cohort_ids])


def _gdf_from_geom(table, id_col, ids):
    """Build a GeoDataFrame of polygon geometries + labels from a DB table."""
    sql = f'SELECT {id_col} AS polygon_id, name, ST_AsText(geom) AS wkt FROM {table} WHERE {id_col} = ANY(%s)'
    _, rows = _fetch(sql, [ids])
    recs = []
    for pid, name, wkt in rows:
        try:
            geom = shapely_wkt.loads(wkt)
        except Exception:
            continue
        recs.append({'polygon_id': pid, 'name': name, 'geometry': geom})
    return gpd.GeoDataFrame(recs, geometry='geometry', crs='EPSG:28350')


def _render_map(gdf, title):
    """Render a labelled map to PNG bytes (None if no geometries).

    Polygons are colour-coded and listed in a legend (readable, never
    overlapping); a short numeric marker links each polygon to its legend row.
    """
    if gdf is None or gdf.empty:
        return None
    gdf = gdf.copy().reset_index(drop=True)
    gdf['num'] = gdf.index + 1
    gdf['label'] = gdf.apply(
        lambda r: f"{r['num']:02d}. {int(r['polygon_id'])}  {str(r['name']).strip()}"
        if r.get('name') else f"{r['num']:02d}. {int(r['polygon_id'])}",
        axis=1,
    )
    fig, ax = plt.subplots(figsize=(15, 8))
    gdf.plot(
        ax=ax,
        column='label',
        categorical=True,
        cmap='tab20',
        edgecolor='black',
        linewidth=0.6,
        legend=True,
        legend_kwds={
            'loc': 'center left',
            'bbox_to_anchor': (1.0, 0.5),
            'fontsize': 10,
            'frameon': False,
        },
    )
    _place_numbered_labels(ax, gdf)
    ax.set_title(title, fontsize=15)
    ax.set_axis_off()
    # Reserve right-hand space for the legend.
    fig.subplots_adjust(left=0.02, right=0.68, top=0.93, bottom=0.02)
    buf = io.BytesIO()
    fig.savefig(buf, format='png', dpi=_MAP_DPI)
    plt.close(fig)
    buf.seek(0)
    return buf


def _place_numbered_labels(ax, gdf):
    """Place small numeric markers with overlap repulsion + leader lines.

    Pushes colliding markers apart (so they stay legible) and draws a thin
    leader line back to each polygon's representative point.
    """
    reps = gdf.geometry.representative_point()
    pts = np.array([[p.x, p.y] for p in reps], dtype=float)

    if len(pts) == 0:
        return
    if len(pts) == 1:
        ax.annotate('1', (pts[0, 0], pts[0, 1]), ha='center', va='center',
                    fontsize=9, fontweight='bold', color='black',
                    bbox=dict(boxstyle='circle,pad=0.25', fc='white', ec='black', linewidth=0.6, alpha=0.95),
                    zorder=6)
        return

    extent = pts.max(axis=0) - pts.min(axis=0)
    min_dist = max(extent.max(), 1e-9) * 0.07
    adjusted = pts.copy()
    for _ in range(400):
        moved = False
        for i in range(len(adjusted)):
            for j in range(i + 1, len(adjusted)):
                d = adjusted[j] - adjusted[i]
                dist = float(np.hypot(d[0], d[1]))
                if dist < min_dist:
                    if dist < 1e-9:
                        # Identical points — spread deterministically.
                        angle = np.radians((i * 47 + j * 71) % 360)
                        unit = np.array([np.cos(angle), np.sin(angle)])
                    else:
                        unit = d / dist
                    push = (min_dist - dist) / 2
                    adjusted[i] -= push * unit
                    adjusted[j] += push * unit
                    moved = True
        if not moved:
            break

    for i in range(len(adjusted)):
        if not np.allclose(pts[i], adjusted[i], atol=1e-6):
            ax.plot([pts[i, 0], adjusted[i, 0]], [pts[i, 1], adjusted[i, 1]],
                    color='#666666', linewidth=0.6, alpha=0.8, zorder=5)
        ax.annotate(str(i + 1), (adjusted[i, 0], adjusted[i, 1]),
                    ha='center', va='center', fontsize=8, fontweight='bold', color='black',
                    bbox=dict(boxstyle='circle,pad=0.25', fc='white', ec='black', linewidth=0.6, alpha=0.95),
                    zorder=6)


_MAP_DPI = 100


def _shapefile_gdf(proposal):
    """Load the proposal's shapefile geometry, reprojected to GDA94 (EPSG:28350)."""
    if not proposal.shapefile_json:
        return None
    from silrec.components.proposals.models import _geojson_to_gdf
    gdf = _geojson_to_gdf(proposal.shapefile_json)
    if gdf is None or gdf.empty:
        return None
    if gdf.crs is None:
        gdf = gdf.set_crs('EPSG:4326')
    if gdf.crs.to_epsg() != 28350:
        gdf = gdf.to_crs('EPSG:28350')
    return gdf


def _render_overlay_map(hist_gdf, shape_gdf, title):
    """Render the shapefile boundary overlaid on the historical polygons."""
    if hist_gdf is None or hist_gdf.empty:
        return None
    from matplotlib.patches import Patch
    fig, ax = plt.subplots(figsize=(15, 8))
    hist_gdf.plot(ax=ax, color='#5B9BD5', edgecolor='#1F4E79', linewidth=0.8, alpha=0.6)
    if shape_gdf is not None and not shape_gdf.empty:
        shape_gdf.plot(ax=ax, color='#D6496B', edgecolor='#7B0F28', linewidth=1.6, alpha=0.55)

    hist = hist_gdf.copy().reset_index(drop=True)
    hist['num'] = hist.index + 1
    _place_numbered_labels(ax, hist)

    if shape_gdf is not None and not shape_gdf.empty:
        sp = shape_gdf.geometry.union_all().representative_point()
        ax.annotate('Shapefile', (sp.x, sp.y), ha='center', va='center',
                    fontsize=11, fontweight='bold', color='white',
                    bbox=dict(boxstyle='round,pad=0.35', fc='#C00000', ec='#7B0F28', linewidth=1.2),
                    zorder=7)

    handles = [
        Patch(facecolor='#5B9BD5', edgecolor='#1F4E79', label='Historical polygons'),
        Patch(facecolor='#D6496B', edgecolor='#7B0F28', label='Shapefile (source)'),
    ]
    ax.legend(handles=handles, loc='upper right', fontsize=11, frameon=False)
    ax.set_title(title, fontsize=15)
    ax.set_axis_off()
    fig.subplots_adjust(left=0.02, right=0.98, top=0.93, bottom=0.02)
    buf = io.BytesIO()
    fig.savefig(buf, format='png', dpi=_MAP_DPI)
    plt.close(fig)
    buf.seek(0)
    return buf


def _add_map(doc, png, page_break=False, max_w=15.0, max_h=8.0):
    """Add a map image to the document, scaled to fit the page without cropping.

    ``page_break=True`` starts the image on a fresh page (via page-break-before
    on the picture's own paragraph, avoiding the blank page a standalone page
    break leaves after a full-page image).
    """
    from PIL import Image
    png.seek(0)
    img = Image.open(png)
    w_px, h_px = img.size
    w_in = w_px / _MAP_DPI
    h_in = h_px / _MAP_DPI
    scale = min(max_w / w_in, max_h / h_in, 1.0)
    png.seek(0)
    doc.add_picture(png, width=Inches(w_in * scale))
    if page_break:
        doc.paragraphs[-1].paragraph_format.page_break_before = True


# ---- docx helpers ---------------------------------------------------------

def _set_cell(cell, text, bold=False, size=9, color='000000', bg=None, align=WD_ALIGN_PARAGRAPH.LEFT):
    cell.text = ''
    p = cell.paragraphs[0]
    p.alignment = align
    run = p.add_run('' if text is None else str(text))
    run.font.size = Pt(size)
    run.font.bold = bold
    run.font.color.rgb = RGBColor.from_string(color)
    p.paragraph_format.space_before = Pt(0)
    p.paragraph_format.space_after = Pt(0)
    if bg:
        cell._tc.get_or_add_tcPr().append(parse_xml(f'<w:shd {nsdecls("w")} w:fill="{bg}"/>'))


def _set_cell_margins(cell, top=20, bottom=20, left=50, right=50):
    tcPr = cell._tc.get_or_add_tcPr()
    tcMar = parse_xml(
        f'<w:tcMar {nsdecls("w")}>'
        f'<w:top w:w="{top}" w:type="dxa"/>'
        f'<w:bottom w:w="{bottom}" w:type="dxa"/>'
        f'<w:start w:w="{left}" w:type="dxa"/>'
        f'<w:end w:w="{right}" w:type="dxa"/>'
        f'</w:tcMar>'
    )
    tcPr.append(tcMar)


def _fmt(v):
    """Format a DB value for display (int for whole floats, 4dp otherwise)."""
    if v is None:
        return ''
    if isinstance(v, float):
        return int(v) if v.is_integer() else round(v, 4)
    if isinstance(v, int):
        return v
    s = str(v).strip()
    # Drop the redundant midnight time from datetime values.
    if len(s) == 19 and s[10] == ' ' and s[11:19] == '00:00:00':
        s = s[:10]
    # Decimal / numeric-as-string
    try:
        f = float(s)
        return int(f) if f == int(f) else round(f, 4)
    except (TypeError, ValueError):
        return s


def _compute_col_widths(cols, rows):
    """Content-based column widths (inches) so tables don't stretch full page."""
    widths = []
    for i, col in enumerate(cols):
        maxlen = len(str(col))
        for r in rows:
            if i < len(r):
                maxlen = max(maxlen, len(str(_fmt(r[i]))))
        widths.append(max(0.7, min(2.6, maxlen * 0.08 + 0.3)))
    return widths


def _set_table_widths(table, widths):
    """Fix the table to explicit column widths (no autofit, not full page)."""
    table.autofit = False
    tbl = table._tbl
    tblPr = tbl.tblPr

    # Fixed layout.
    for el in tblPr.findall(qn('w:tblLayout')):
        tblPr.remove(el)
    tblPr.append(parse_xml(f'<w:tblLayout {nsdecls("w")} w:type="fixed"/>'))

    # Table width = sum of columns (twips: 1 inch = 1440).
    total_dxa = int(sum(widths) * 1440)
    for el in tblPr.findall(qn('w:tblW')):
        tblPr.remove(el)
    tblPr.append(parse_xml(f'<w:tblW {nsdecls("w")} w:w="{total_dxa}" w:type="dxa"/>'))

    # Grid column widths.
    grid = tbl.find(qn('w:tblGrid'))
    if grid is not None:
        for gc, w in zip(grid.findall(qn('w:gridCol')), widths):
            gc.set(qn('w:w'), str(int(w * 1440)))

    # Cell widths.
    for row in table.rows:
        for i, w in enumerate(widths):
            if i < len(row.cells):
                row.cells[i].width = Inches(w)


def _add_table(doc, cols, rows, header_bg='2C3E50'):
    if not cols:
        return
    table = doc.add_table(rows=1, cols=len(cols))
    table.style = 'Table Grid'
    table.alignment = WD_TABLE_ALIGNMENT.CENTER
    hdr = table.rows[0]
    for i, c in enumerate(cols):
        _set_cell(hdr.cells[i], c, bold=True, size=9, color='FFFFFF', bg=header_bg, align=WD_ALIGN_PARAGRAPH.CENTER)
        _set_cell_margins(hdr.cells[i])
    for r in rows:
        cells = table.add_row().cells
        for i, v in enumerate(r):
            _set_cell(cells[i], _fmt(v), size=8)
            _set_cell_margins(cells[i])
    widths = _compute_col_widths(cols, rows)
    _set_table_widths(table, widths)
    return table


def _add_heading(doc, text, level=1, page_break=False):
    p = doc.add_heading(text, level=level)
    p.paragraph_format.space_before = Pt(8 if level <= 1 else 4)
    p.paragraph_format.space_after = Pt(3)
    if page_break:
        p.paragraph_format.page_break_before = True
    return p


# ---- main -----------------------------------------------------------------

def generate_shapefile_report(proposal):
    """Build the .docx report for a processed proposal and return BytesIO."""
    initial_ids = _initial_polygon_ids(proposal)
    if not initial_ids:
        raise ValueError('No intersecting historical polygons found for this proposal.')

    final_ids = _final_polygon_ids(initial_ids)

    # --- initial state (baseline) ---
    poly_cols, poly_rows = _snapshot('silrec.baseline_polygon', POLYGON_COLS, initial_ids)
    ac2p_cols, ac2p_rows = _snapshot('silrec.baseline_assign_cht_to_ply', AC2P_COLS, initial_ids)
    cohort_ids = sorted({r[2] for r in ac2p_rows}) if ac2p_rows else []
    ch_cols, ch_rows = _cohort_snapshot('silrec.baseline_cohort', cohort_ids) if cohort_ids else (COHORT_COLS, [])

    # --- final state (live) ---
    fpoly_cols, fpoly_rows = _snapshot('silrec.polygon', POLYGON_COLS, final_ids)
    fac2p_cols, fac2p_rows = _snapshot('silrec.assign_cht_to_ply', AC2P_COLS, final_ids)
    fcohort_ids = sorted({r[2] for r in fac2p_rows}) if fac2p_rows else []
    fch_cols, fch_rows = _cohort_snapshot('silrec.cohort', fcohort_ids) if fcohort_ids else (COHORT_COLS, [])

    # --- maps ---
    before_gdf = _gdf_from_geom('silrec.baseline_polygon', 'polygon_id', initial_ids)
    after_gdf = _gdf_from_geom('silrec.polygon', 'polygon_id', final_ids)
    before_png = _render_map(before_gdf, 'Initial state — historical polygons (before cut)')
    after_png = _render_map(after_gdf, 'Final state — processed polygons (after cut)')
    shape_gdf = _shapefile_gdf(proposal)
    overlay_png = _render_overlay_map(before_gdf, shape_gdf, 'Shapefile overlaid on historical polygons')

    # --- build document ---
    doc = Document()
    section = doc.sections[0]
    section.orientation = WD_ORIENT.LANDSCAPE
    section.page_width = Inches(16)
    section.page_height = Inches(9)
    section.top_margin = Inches(0.4)
    section.bottom_margin = Inches(0.4)
    section.left_margin = Inches(0.4)
    section.right_margin = Inches(0.4)

    title = doc.add_heading(f'Shapefile Processing Report — Proposal {proposal.id}', level=0)
    title.paragraph_format.space_after = Pt(2)
    meta = doc.add_paragraph(
        f'Intersected historical polygons: {len(initial_ids)}  |  '
        f'Processed polygons (final): {len(final_ids)}'
    )
    meta.runs[0].font.size = Pt(11)
    meta.paragraph_format.space_after = Pt(4)

    # Section 1: initial state (tables)
    _add_heading(doc, '1. Initial State (Before Intersection)', level=1)
    _add_heading(doc, 'Polygon', level=2)
    _add_table(doc, poly_cols, poly_rows)
    _add_heading(doc, 'assign_cht_to_ply', level=2)
    _add_table(doc, ac2p_cols, ac2p_rows)
    _add_heading(doc, 'Cohort', level=2)
    _add_table(doc, ch_cols, ch_rows)

    # Map 1 on its own page
    if before_png:
        _add_map(doc, before_png, page_break=True)

    # Overlay map (shapefile + historical) on its own page
    if overlay_png:
        _add_map(doc, overlay_png, page_break=True)

    # Section 2: final state (tables)
    _add_heading(doc, '2. Final State (After Intersection)', level=1, page_break=True)
    _add_heading(doc, 'Polygon', level=2)
    _add_table(doc, fpoly_cols, fpoly_rows)
    _add_heading(doc, 'assign_cht_to_ply', level=2)
    _add_table(doc, fac2p_cols, fac2p_rows)
    _add_heading(doc, 'Cohort', level=2)
    _add_table(doc, fch_cols, fch_rows)

    # Map 2 on its own page
    if after_png:
        _add_map(doc, after_png, page_break=True)

    buf = io.BytesIO()
    doc.save(buf)
    buf.seek(0)
    return buf
