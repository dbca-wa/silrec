"""SQL Query tool backend.

A SQL console against ``settings.DATABASES['default']``. Read-only (SELECT/SHOW/
EXPLAIN) for every authenticated user; superusers additionally get read-write
(any DML/DDL). Every run is recorded in ``SqlQueryHistory`` so recent queries
can be recalled from the UI.
"""
import re
from datetime import datetime, date, time
from decimal import Decimal

from django.conf import settings
from django.db import connection
from rest_framework.views import APIView
from rest_framework.response import Response
from rest_framework.permissions import IsAuthenticated
from rest_framework import status

from silrec.components.main.models import SqlQueryHistory

MAX_ROWS = 1000

_WRITE_KEYWORDS = {
    'INSERT', 'UPDATE', 'DELETE', 'MERGE', 'CREATE', 'ALTER', 'DROP',
    'TRUNCATE', 'GRANT', 'REVOKE', 'VACUUM', 'REINDEX', 'COMMENT', 'CALL',
    'COPY', 'SET', 'REFRESH', 'BEGIN', 'COMMIT', 'ROLLBACK', 'LOCK', 'ANALYZE',
}


def _strip_comments(sql):
    sql = re.sub(r'/\*.*?\*/', ' ', sql, flags=re.DOTALL)
    sql = re.sub(r'--[^\n]*', ' ', sql)
    return sql.strip()


def is_write_query(sql):
    """Return True if any statement in ``sql`` modifies data."""
    cleaned = _strip_comments(sql or '')
    if not cleaned:
        return False
    for stmt in cleaned.split(';'):
        stmt = stmt.strip()
        if not stmt:
            continue
        m = re.match(r'([A-Za-z]+)', stmt)
        if not m:
            continue
        kw = m.group(1).upper()
        if kw in _WRITE_KEYWORDS:
            return True
        if kw == 'WITH':
            # A CTE can be read-only (WITH ... SELECT) or a write
            # (WITH ... INSERT/UPDATE/DELETE ...).
            body = stmt[len(m.group(0)):]
            if re.search(r'\b(INSERT|UPDATE|DELETE|MERGE)\b', body, flags=re.IGNORECASE):
                return True
    return False


def _jsonify(value):
    if value is None or isinstance(value, (bool, int, float, str)):
        return value
    if isinstance(value, Decimal):
        return float(value)
    if isinstance(value, (memoryview, bytes, bytearray)):
        return bytes(value).decode('utf-8', 'replace')
    if isinstance(value, (datetime, date, time)):
        return str(value)
    return str(value)


def _access_level(user):
    """Return 'rw' (superuser), 'ro' (Silrec Admin group), or None (no access)."""
    if not user.is_authenticated:
        return None
    if user.is_superuser:
        return 'rw'
    if user.groups.filter(name=settings.ADMIN_GROUP).exists():
        return 'ro'
    return None


def _history_payload(user, limit=100):
    rows = SqlQueryHistory.objects.filter(user=user).order_by('-created')[:limit]
    return [
        {
            'id': h.id,
            'query': h.query,
            'is_write': h.is_write,
            'row_count': h.row_count,
            'error': h.error,
            'created': str(h.created) if h.created else None,
        }
        for h in rows
    ]


# ---- psql-style meta-commands (always read-only) ---------------------------

def _table_exists(name):
    with connection.cursor() as c:
        c.execute(
            "SELECT 1 FROM information_schema.tables "
            "WHERE table_name = %s AND table_schema NOT IN ('pg_catalog', 'information_schema') LIMIT 1",
            [name],
        )
        return c.fetchone() is not None


def _list_tables(pattern=None):
    where = "table_schema NOT IN ('pg_catalog', 'information_schema')"
    params = []
    if pattern:
        like = pattern.replace('*', '%').replace('?', '_')
        where += ' AND table_name LIKE %s'
        params.append(like)
    sql = (
        'SELECT table_schema AS schema, table_name AS name, '
        "CASE table_type WHEN 'BASE TABLE' THEN 'table' WHEN 'VIEW' THEN 'view' "
        "ELSE lower(table_type) END AS type "
        f'FROM information_schema.tables WHERE {where} '
        'ORDER BY table_schema, table_name'
    )
    with connection.cursor() as c:
        c.execute(sql, params)
        cols = [d[0] for d in c.description]
        rows = [list(r) for r in c.fetchall()]
    return cols, rows


def _describe_table(name):
    sql = (
        'SELECT column_name AS column, '
        "CASE WHEN data_type = 'USER-DEFINED' THEN udt_name ELSE data_type END AS type, "
        'is_nullable AS nullable, column_default AS default '
        'FROM information_schema.columns WHERE table_name = %s ORDER BY ordinal_position'
    )
    with connection.cursor() as c:
        c.execute(sql, [name])
        cols = [d[0] for d in c.description]
        rows = [list(r) for r in c.fetchall()]
    if not rows:
        raise ValueError(f'No table or view named {name!r}')
    return cols, rows


def _list_databases():
    with connection.cursor() as c:
        c.execute('SELECT datname AS name FROM pg_database WHERE datistemplate = false ORDER BY datname')
        cols = [d[0] for d in c.description]
        rows = [list(r) for r in c.fetchall()]
    return cols, rows


def _list_schemas():
    with connection.cursor() as c:
        c.execute(
            "SELECT schema_name AS name FROM information_schema.schemata "
            "WHERE schema_name NOT IN ('pg_catalog', 'information_schema') ORDER BY schema_name"
        )
        cols = [d[0] for d in c.description]
        rows = [list(r) for r in c.fetchall()]
    return cols, rows


def _meta_help():
    return (['command', 'description'], [
        ['\\d', 'List all tables and views'],
        ['\\d <table>', 'Describe a table (columns, types, nullability, defaults)'],
        ['\\d <pattern>', 'List tables matching a pattern (* = any chars, ? = one char)'],
        ['\\l', 'List databases'],
        ['\\dn', 'List schemas'],
        ['\\?', 'Show this help'],
    ])


def _handle_meta(sql):
    """Run a psql-style backslash command; return (columns, rows). Raises
    ValueError for unknown commands or a non-existent table."""
    stripped = (sql or '').strip()
    if not stripped.startswith('\\'):
        return None
    parts = stripped.split()
    cmd = parts[0]
    arg = parts[1] if len(parts) > 1 else None

    if cmd in ('\\d', '\\dt'):
        if arg is None:
            return _list_tables()
        if '*' in arg or '?' in arg:
            return _list_tables(pattern=arg)
        if _table_exists(arg):
            return _describe_table(arg)
        # No exact match — fall back to a prefix listing.
        return _list_tables(pattern=arg + '*')
    if cmd == '\\l':
        return _list_databases()
    if cmd == '\\dn':
        return _list_schemas()
    if cmd == '\\?':
        return _meta_help()
    raise ValueError(f'Unsupported meta-command: {cmd} (try \\? for help)')


class SqlQueryView(APIView):
    """Run a SQL statement and return its results (records history)."""

    permission_classes = [IsAuthenticated]

    def get(self, request):
        level = _access_level(request.user)
        if level is None:
            return Response(
                {'error': 'You do not have access to the SQL Query tool.'},
                status=status.HTTP_403_FORBIDDEN,
            )
        return Response({
            'is_superuser': request.user.is_superuser,
            'is_readonly': level == 'ro',
            'history': _history_payload(request.user),
        })

    def post(self, request):
        level = _access_level(request.user)
        if level is None:
            return Response(
                {'error': 'You do not have access to the SQL Query tool.'},
                status=status.HTTP_403_FORBIDDEN,
            )
        sql = (request.data.get('sql') or '').strip()
        if not sql:
            return Response({'error': 'SQL is required'}, status=status.HTTP_400_BAD_REQUEST)

        # psql-style meta-commands (\d, \dt, \l, \dn, \?) are always read-only,
        # but \l (databases) and \dn (schemas) are restricted to superusers.
        if sql.startswith('\\'):
            meta_cmd = sql.strip().split()[0]
            if meta_cmd in ('\\l', '\\dn') and level != 'rw':
                return Response(
                    {'error': 'Only superusers may run this command.'},
                    status=status.HTTP_403_FORBIDDEN,
                )
            try:
                columns, rows = _handle_meta(sql)
            except ValueError as e:
                SqlQueryHistory.objects.create(query=sql, user=request.user, is_write=False, error=str(e))
                return Response({'error': str(e)}, status=status.HTTP_400_BAD_REQUEST)
            data_rows = [[_jsonify(v) for v in row] for row in rows]
            SqlQueryHistory.objects.create(query=sql, user=request.user, is_write=False, row_count=len(rows))
            return Response({
                'is_superuser': request.user.is_superuser,
                'is_readonly': level == 'ro',
                'is_write': False,
                'columns': columns,
                'rows': data_rows,
                'row_count': len(rows),
                'truncated': False,
                'history': _history_payload(request.user),
            })

        is_write = is_write_query(sql)
        if is_write and level != 'rw':
            return Response(
                {'error': 'Read-only access — only superusers may run statements that modify data.'},
                status=status.HTTP_403_FORBIDDEN,
            )

        try:
            with connection.cursor() as cursor:
                cursor.execute(sql)
                if cursor.description:
                    columns = [c[0] for c in cursor.description]
                    rows = cursor.fetchmany(MAX_ROWS + 1)
                    truncated = len(rows) > MAX_ROWS
                    rows = rows[:MAX_ROWS]
                    row_count = len(rows)
                else:
                    columns = []
                    rows = []
                    truncated = False
                    row_count = cursor.rowcount if cursor.rowcount >= 0 else 0
        except Exception as e:
            SqlQueryHistory.objects.create(
                query=sql, user=request.user, is_write=is_write, error=str(e),
            )
            return Response({'error': str(e)}, status=status.HTTP_400_BAD_REQUEST)

        SqlQueryHistory.objects.create(
            query=sql, user=request.user, is_write=is_write, row_count=row_count,
        )

        return Response({
            'is_superuser': request.user.is_superuser,
            'is_readonly': level == 'ro',
            'is_write': is_write,
            'columns': columns,
            'rows': [[_jsonify(v) for v in row] for row in rows],
            'row_count': row_count,
            'truncated': truncated,
            'history': _history_payload(request.user),
        })


class SqlQueryHistoryClearView(APIView):
    """Clear the current user's query history."""

    permission_classes = [IsAuthenticated]

    def delete(self, request):
        level = _access_level(request.user)
        if level is None:
            return Response(
                {'error': 'You do not have access to the SQL Query tool.'},
                status=status.HTTP_403_FORBIDDEN,
            )
        SqlQueryHistory.objects.filter(user=request.user).delete()
        return Response({'success': True, 'history': []})
