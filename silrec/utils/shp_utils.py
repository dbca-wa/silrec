"""Shapefile attribute helpers.

Utilities for loading shapefiles (a ``.shp`` with its sibling ``.shx``/
``.dbf``/``.prj`` files, a ``.shz``/``.zip`` bundle, or a ``.gpkg``) and
applying the default attributes configured in ``ShapefileAttributeConfig`` so
the resulting GeoDataFrame carries every column the application type expects.

Typical use::

    from silrec.utils.shp_utils import apply_attrs_to_gdf

    gdf = apply_attrs_to_gdf('/home/user/Downloads/base_1/input.shp')
    gdf = apply_attrs_to_gdf('/home/user/Downloads/export.shz', example_gdf)
"""
from __future__ import annotations

import os
import tempfile
import zipfile

import geopandas as gpd

# Default value applied per configured ``data_type`` (mirrors
# ShapefileAttributeConfig.DATA_TYPE_CHOICES).
DEFAULT_BY_DATA_TYPE = {
    'string': '',
    'integer': 0,
    'float': 0.0,
    'boolean': False,
    'date': None,
    None: None,
}

# Sentinel meaning "no usable example value — fall back to the type default".
_NO_EXAMPLE = object()


def load_gdf(path):
    """Read a GeoDataFrame from a ``.shp``, ``.shz``/``.zip`` or ``.gpkg`` file.

    For a ``.shp`` path the sibling ``.shx``/``.dbf``/``.prj`` files are read
    automatically by GDAL. For a ``.shz``/``.zip`` bundle the archive is
    unpacked to a temporary directory and the ``.shp`` inside is loaded.
    """
    path = os.path.abspath(os.path.expanduser(str(path)))
    if not os.path.exists(path):
        raise FileNotFoundError(f'Shapefile not found: {path}')

    if path.lower().endswith(('.shz', '.zip')):
        with tempfile.TemporaryDirectory() as tmpdir:
            with zipfile.ZipFile(path) as zf:
                zf.extractall(tmpdir)
            return gpd.read_file(_find_shp(tmpdir))

    return gpd.read_file(path)


def _find_shp(directory):
    for root, _dirs, files in os.walk(directory):
        for name in files:
            if name.lower().endswith('.shp'):
                return os.path.join(root, name)
    raise ValueError('No .shp file found in the archive')


def get_attribute_configs(application_type=None):
    """Return ``ShapefileAttributeConfig`` rows, optionally filtered by type.

    ``application_type`` may be an ``ApplicationType`` instance, its pk (int),
    or its ``name`` (str). When omitted, configs for all application types are
    returned.
    """
    from silrec.components.proposals.models import ShapefileAttributeConfig

    qs = ShapefileAttributeConfig.objects.all()
    if application_type is not None:
        if isinstance(application_type, str):
            qs = qs.filter(application_type__name=application_type)
        else:
            qs = qs.filter(application_type=application_type)
    return list(qs.order_by('application_type', 'order', 'field_name'))


def _default_for(data_type):
    return DEFAULT_BY_DATA_TYPE.get(data_type)


def apply_attrs_to_gdf(shapefile_path, gdf=None, application_type=None, output_path=None):
    """Load a shapefile and add the configured default attributes.

    Args:
        shapefile_path: path to a ``.shp`` (sibling ``.shx``/``.dbf``/
            ``.prj`` read automatically), a ``.shz``/``.zip`` bundle, or a
            ``.gpkg``.
        gdf: optional example GeoDataFrame. For any attribute missing from the
            shapefile, its value is taken from ``gdf`` when that column exists
            there (a single-row example is broadcast to every row); otherwise
            the data-type default is used. Its CRS is also used as a fallback
            when the shapefile has no projection defined.
        application_type: optional ``ApplicationType`` instance, pk, or name.
            When omitted, attributes for all application types are applied
            (deduped by ``field_name``, first config wins).
        output_path: optional path to write the result as an ESRI shapefile
            (``.shp``/``.shx``/``.dbf``/``.prj``). If it ends in ``.shp`` it is
            used as the file path; otherwise it is treated as a folder (created
            if missing) and the shapefile is written inside, named after the
            folder.

    Returns:
        A GeoDataFrame with the configured attributes added. Columns already
        present in the shapefile are left untouched.
    """
    out = load_gdf(shapefile_path).copy()

    # If the shapefile carries no CRS (e.g. missing .prj), fall back to the
    # example gdf's CRS when one is provided, so the output stays usable.
    if out.crs is None and gdf is not None and gdf.crs is not None:
        out = out.set_crs(gdf.crs)

    seen = set()
    for cfg in get_attribute_configs(application_type):
        name = cfg.field_name
        if name in out.columns or name in seen:
            # Never overwrite an existing column; duplicate field names across
            # application types keep the first config's default.
            continue
        seen.add(name)

        if gdf is not None and name in gdf.columns:
            vals = _example_values(gdf[name], len(out))
            out[name] = _default_for(cfg.data_type) if vals is _NO_EXAMPLE else vals
        else:
            out[name] = _default_for(cfg.data_type)

    if output_path:
        out.to_file(_resolve_output_path(output_path), driver='ESRI Shapefile')

    return out


def _resolve_output_path(path):
    """Return the ``.shp`` path to write, creating the target folder.

    If ``path`` ends with ``.shp`` it is used as the shapefile path directly.
    Otherwise it is treated as a folder (created if missing) and the shapefile
    is written inside it, named after the folder's basename.
    """
    path = os.path.abspath(os.path.expanduser(str(path)))
    if path.lower().endswith('.shp'):
        shp_path = path
    else:
        folder = path.rstrip('/\\')
        basename = os.path.basename(folder) or 'output'
        shp_path = os.path.join(folder, basename + '.shp')
    os.makedirs(os.path.dirname(shp_path) or '.', exist_ok=True)
    return shp_path


def _example_values(series, n_rows):
    """Extract example values from ``series``, aligned to ``n_rows``.

    Returns a scalar (broadcast) or an array for assignment, or
    ``_NO_EXAMPLE`` when the example cannot be aligned.
    """
    if len(series) == 1:
        return series.iloc[0]
    if len(series) == n_rows:
        return series.values
    return _NO_EXAMPLE
