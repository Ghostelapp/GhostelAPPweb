"""Offline tests of the real application functions, no production services."""
import ast
import csv
import hashlib
import io
import sys
import unittest
from datetime import datetime, timedelta, timezone
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import AsyncMock

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from safe_csv import SpreadsheetSafeWriter, spreadsheet_safe


class HTTPException(Exception):
    def __init__(self, status_code, detail, headers=None):
        self.status_code = status_code
        self.headers = headers


def functions(names, env):
    source = Path(__file__).resolve().parents[1] / 'server.py'
    tree = ast.parse(source.read_text())
    items = [node for node in tree.body if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)) and node.name in names]
    for node in items:
        node.decorator_list = []
    exec(compile(ast.Module(body=items, type_ignores=[]), str(source), 'exec'), env)
    return env


class CSVTests(unittest.IsolatedAsyncioTestCase):
    def test_formula_like_text_is_neutralized_without_changing_normal_fields(self):
        dangerous = ['=1+1', '+1+1', '-1+1', '@SUM(1)', ' \t=1', '\ufeff \ufeff=1', '＝1+1', '\rtext', '\ntext']
        for value in dangerous:
            with self.subTest(value=value):
                self.assertEqual(spreadsheet_safe(value), "'" + value)
        for original in ('normal', 'a@example.com', 'a,b', 'a"b', '', 42, -4, None):
            self.assertEqual(spreadsheet_safe(original), original)

    def test_csv_escaping_preserves_one_cell(self):
        stream = io.StringIO()
        SpreadsheetSafeWriter(stream).writerow(['normal', '=1,2', 'a"b', 'line\nbreak'])
        self.assertEqual(next(csv.reader(io.StringIO(stream.getvalue()))), ['normal', "'=1,2", 'a"b', 'line\nbreak'])

    async def test_real_support_export_applies_safe_writer_and_admin_guard(self):
        cursor = SimpleNamespace(to_list=AsyncMock(return_value=[{'name':'=1+1','subject':'normal'}]))
        cursor.sort = lambda *a: cursor
        require_admin = AsyncMock()
        env = functions({'export_csv'}, dict(Request=object, require_admin=require_admin, io=io,
            SpreadsheetSafeWriter=SpreadsheetSafeWriter, db=SimpleNamespace(support_tickets=SimpleNamespace(find=lambda *a: cursor)),
            HTTPException=HTTPException, StreamingResponse=lambda body, **kwargs: ''.join(body)))
        result = await env['export_csv']('support', object())
        rows = list(csv.reader(io.StringIO(result)))
        self.assertEqual(rows[1][rows[0].index('name')], "'=1+1")
        self.assertEqual(rows[1][rows[0].index('subject')], 'normal')
        require_admin.assert_awaited_once()
        require_admin.side_effect = HTTPException(403, 'Forbidden')
        with self.assertRaises(HTTPException):
            await env['export_csv']('support', object())
        cursor.to_list.assert_awaited_once()


class ProxyTests(unittest.IsolatedAsyncioTestCase):
    async def test_limit_key_ignores_raw_forwarded_headers(self):
        counts = {}
        async def increment(query, update, **kwargs):
            key = query['key']; counts[key] = counts.get(key, 0) + 1
            return {'count': counts[key]}
        env = functions({'_client_ip', '_enforce_rate_limit'}, dict(Request=object, datetime=datetime,
            timedelta=timedelta, timezone=timezone, hashlib=hashlib, HTTPException=HTTPException,
            ReturnDocument=SimpleNamespace(AFTER=True), DuplicateKeyError=type('DuplicateKeyError', (Exception,), {}),
            db=SimpleNamespace(rate_limits=SimpleNamespace(find_one_and_update=increment))))
        def request(peer, forwarded):
            return SimpleNamespace(client=SimpleNamespace(host=peer) if peer else None, headers={'x-forwarded-for':forwarded})
        for peer in ('127.0.0.1', '::1', '203.0.113.7'):
            self.assertEqual(env['_client_ip'](request(peer, '198.51.100.1')), peer)
        self.assertEqual(env['_client_ip'](request(None, '198.51.100.1')), 'unknown')
        for forwarded in ('198.51.100.1', '198.51.100.2'):
            await env['_enforce_rate_limit']('support-ip', env['_client_ip'](request('127.0.0.1', forwarded)), limit=2, window_seconds=60)
        with self.assertRaises(HTTPException) as result:
            await env['_enforce_rate_limit']('support-ip', env['_client_ip'](request('127.0.0.1', '198.51.100.3')), limit=2, window_seconds=60)
        self.assertEqual(result.exception.status_code, 429)
        self.assertEqual(result.exception.headers['Retry-After'], '60')
        await env['_enforce_rate_limit']('support-ip', env['_client_ip'](request('203.0.113.7', '198.51.100.3')), limit=2, window_seconds=60)


if __name__ == '__main__':
    unittest.main()
