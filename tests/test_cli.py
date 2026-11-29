import csv
import json
import os
import subprocess
import sys
import tempfile
import threading
import unittest
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import parse_qs, urlsplit
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'scripts'))
from catalog_api import LocalAPI, APIError
import wechat_catalog as cli


class Handler(BaseHTTPRequestHandler):
    fail_accounts = False
    empty_accounts = False
    second_account = False
    fail_articles = False
    def log_message(self, *args): pass
    def do_GET(self):
        u = urlsplit(self.path); q = parse_qs(u.query)
        if u.path == '/api/mp/list' and Handler.fail_accounts:
            self.send_response(401); self.end_headers(); return
        if u.path == '/api/mp/article/list' and Handler.fail_articles:
            self.send_response(401); self.end_headers(); return
        if u.path == '/api/status': data = {'version': 'fixture-only'}
        elif u.path == '/api/mp/list':
            data = {'list': [{'biz': 'BIZ', 'nickname': '示例甲', 'is_effective': True,
                'links': [{'uri': 'https://mp.weixin.qq.com/?key=SECRET'}]}], 'total': 1, 'page': 1, 'page_size': 200}
            if Handler.second_account:
                data['list'].append({'biz': 'BIZ2', 'nickname': '示例乙'})
                data['total'] = 2
            if Handler.empty_accounts: data.update(list=[], total=0)
        elif u.path == '/api/mp/article/list':
            data = {'ret': 0, 'articles': []}
            if not q.get('from_article_id'):
                data['articles'] = [
                    {'__biz': 'BIZ', 'title': '=SUM(1,2)', 'mid': '100', 'publish_time': 1704038400,
                     'url': 'https://mp.weixin.qq.com/s?__biz=BIZ&mid=100&idx=1&sn=abc&key=SECRET'},
                    {'__biz': 'BIZ', 'title': '副文', 'mid': '100', 'publish_time': 1704124799,
                     'url': 'https://mp.weixin.qq.com/s?__biz=BIZ&mid=100&idx=2&sn=def'},
                    {'__biz': 'BIZ', 'title': '次日', 'mid': '99', 'publish_time': 1704124800,
                     'url': 'https://mp.weixin.qq.com/s?__biz=BIZ&mid=99&idx=1&sn=ghi'}]
                if q.get('biz') == ['BIZ2']:
                    for row in data['articles']:
                        row['__biz'] = 'BIZ2'
                        row['url'] = row['url'].replace('__biz=BIZ&', '__biz=BIZ2&')
        elif u.path == '/redirect':
            self.send_response(302); self.send_header('Location', 'https://example.com/'); self.end_headers(); return
        else:
            self.send_response(404); self.end_headers(); return
        body = json.dumps({'code': 0, 'data': data}).encode()
        self.send_response(200); self.send_header('Content-Type', 'application/json')
        self.end_headers(); self.wfile.write(body)


class CLITests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.server = ThreadingHTTPServer(('127.0.0.1', 0), Handler)
        cls.thread = threading.Thread(target=cls.server.serve_forever, daemon=True); cls.thread.start()
        cls.base = f'http://127.0.0.1:{cls.server.server_port}'
    @classmethod
    def tearDownClass(cls):
        cls.server.shutdown(); cls.server.server_close(); cls.thread.join()

    def test_api_only_returns_safe_account_fields(self):
        rows = LocalAPI(self.base).accounts()
        self.assertEqual(rows, [{'name': '示例甲', 'biz': 'BIZ', 'is_effective': True}])

    def test_remote_host_and_redirect_rejected(self):
        for base in ['https://example.com', 'http://127.0.0.1@evil.test', 'http://127.0.0.1:2132/?token=x']:
            with self.assertRaises(ValueError): LocalAPI(base)
        with self.assertRaises(APIError): LocalAPI(self.base).get('/redirect')

    def test_cli_outputs_dates_multis_and_all_account_statuses(self):
        with tempfile.TemporaryDirectory() as td:
            root = Path(td); accounts = root/'accounts.txt'; out = root/'out'
            accounts.write_text('示例甲\n未识别号\n', encoding='utf-8')
            command = [sys.executable, str(ROOT/'scripts/wechat_catalog.py'), 'collect', '--accounts', str(accounts),
                '--start', '2024-01-01', '--end', '2024-01-01', '--base-url', self.base,
                '--mode', 'author', '--interval', '0', '--out', str(out)]
            run = subprocess.run(command, text=True, capture_output=True)
            self.assertEqual(run.returncode, 2, run.stderr + run.stdout)
            with (out/'articles.csv').open(encoding='utf-8-sig', newline='') as f: rows=list(csv.DictReader(f))
            self.assertEqual(len(rows), 2)
            self.assertEqual(rows[0]['文章标题'], "'=SUM(1,2)")
            self.assertEqual(rows[1]['发布时间'], '2024-01-01T23:59:59+08:00')
            report = json.loads((out/'report.json').read_text())
            self.assertEqual([r['status'] for r in report['accounts']], ['complete_visible', 'unresolved'])
            self.assertFalse(report['all_visible_complete'])
            table = out / report['accounts'][0]['table']
            with table.open(encoding='utf-8-sig', newline='') as f:
                reader = csv.DictReader(f)
                self.assertEqual(reader.fieldnames, ['文章标题', '发布时间', '文章链接'])
                self.assertEqual(list(reader), [{k:r[k] for k in reader.fieldnames} for r in rows])
            with (out/report['accounts'][1]['table']).open(encoding='utf-8-sig', newline='') as f:
                self.assertEqual(list(csv.DictReader(f)), [])
            for p in out.rglob('*'):
                if p.is_file(): self.assertNotIn('SECRET', p.read_text())
            again = subprocess.run(command + ['--resume'], text=True, capture_output=True)
            self.assertEqual(again.returncode, 2, again.stderr)
            self.assertEqual(len(json.loads((out/'articles.json').read_text())), 2)
            with table.open(encoding='utf-8-sig', newline='') as f:
                self.assertEqual(len(list(csv.DictReader(f))), 2)
            refused = subprocess.run(command, text=True, capture_output=True)
            self.assertEqual(refused.returncode, 3)

    def test_cli_success_exit_is_only_visible_list_completion(self):
        with tempfile.TemporaryDirectory() as td:
            p=Path(td); (p/'a.txt').write_text('示例甲',encoding='utf-8')
            run=subprocess.run([sys.executable,str(ROOT/'scripts/wechat_catalog.py'),'collect',
                '--accounts',str(p/'a.txt'),'--start','2024-01-01','--end','2024-01-01',
                '--base-url',self.base,'--mode','author','--interval','0','--out',str(p/'out')],capture_output=True,text=True)
            self.assertEqual(run.returncode,0,run.stderr)
            report=json.loads((p/'out/report.json').read_text())
            self.assertFalse(report['absolute_completeness_proven'])

    def test_resume_auth_failure_preserves_previously_exported_articles(self):
        with tempfile.TemporaryDirectory() as td:
            p=Path(td); (p/'a.txt').write_text('示例甲',encoding='utf-8')
            command=[sys.executable,str(ROOT/'scripts/wechat_catalog.py'),'collect',
                '--accounts',str(p/'a.txt'),'--start','2024-01-01','--end','2024-01-01',
                '--base-url',self.base,'--mode','author','--interval','0','--out',str(p/'out')]
            self.assertEqual(subprocess.run(command,capture_output=True).returncode, 0)
            Handler.fail_accounts=True
            try: run=subprocess.run(command+['--resume'],capture_output=True,text=True)
            finally: Handler.fail_accounts=False
            self.assertEqual(run.returncode,3,run.stderr)
            rows=json.loads((p/'out/articles.json').read_text())
            self.assertEqual(len(rows),2)
            self.assertTrue(all(not row['seen_this_pass'] for row in rows))
            self.assertFalse(json.loads((p/'out/report.json').read_text())['all_visible_complete'])

    def test_invalid_service_address_not_persisted(self):
        with tempfile.TemporaryDirectory() as td:
            p=Path(td); (p/'a.txt').write_text('示例甲',encoding='utf-8')
            run=subprocess.run([sys.executable,str(ROOT/'scripts/wechat_catalog.py'),'collect',
                '--accounts',str(p/'a.txt'),'--start','2024-01-01','--end','2024-01-01',
                '--base-url','http://127.0.0.1:2132/?token=REPRO_SECRET','--out',str(p/'out')],capture_output=True,text=True)
            self.assertEqual(run.returncode,3)
            for f in p.rglob('*'):
                if f.is_file(): self.assertNotIn('REPRO_SECRET',f.read_text())

    def test_resume_unresolved_keeps_existing_articles(self):
        with tempfile.TemporaryDirectory() as td:
            p=Path(td); (p/'a.txt').write_text('示例甲',encoding='utf-8')
            command=[sys.executable,str(ROOT/'scripts/wechat_catalog.py'),'collect',
                '--accounts',str(p/'a.txt'),'--start','2024-01-01','--end','2024-01-01',
                '--base-url',self.base,'--mode','author','--interval','0','--out',str(p/'out')]
            self.assertEqual(subprocess.run(command,capture_output=True).returncode, 0)
            Handler.empty_accounts=True
            try: run=subprocess.run(command+['--resume'],capture_output=True,text=True)
            finally: Handler.empty_accounts=False
            self.assertEqual(run.returncode,2,run.stderr)
            self.assertEqual(len(json.loads((p/'out/articles.json').read_text())),2)
            self.assertEqual(json.loads((p/'out/report.json').read_text())['accounts'][0]['status'],'unresolved')

    def test_resume_stopped_batch_keeps_not_attempted_account(self):
        with tempfile.TemporaryDirectory() as td:
            p=Path(td); (p/'a.txt').write_text('示例甲\n示例乙',encoding='utf-8')
            command=[sys.executable,str(ROOT/'scripts/wechat_catalog.py'),'collect',
                '--accounts',str(p/'a.txt'),'--start','2024-01-01','--end','2024-01-01',
                '--base-url',self.base,'--mode','author','--interval','0','--out',str(p/'out')]
            Handler.second_account=True
            try:
                self.assertEqual(subprocess.run(command,capture_output=True).returncode, 0)
                Handler.fail_articles=True
                run=subprocess.run(command+['--resume'],capture_output=True,text=True)
            finally:
                Handler.second_account=False; Handler.fail_articles=False
            self.assertEqual(run.returncode,2,run.stderr)
            rows=json.loads((p/'out/articles.json').read_text())
            self.assertEqual(len(rows),4)
            self.assertTrue(all(not row['seen_this_pass'] for row in rows))
            self.assertEqual([s['status'] for s in json.loads((p/'out/report.json').read_text())['accounts']],
                ['auth_required','not_attempted'])

    def test_resume_interrupt_during_account_resolution_updates_report(self):
        with tempfile.TemporaryDirectory() as td:
            p=Path(td); (p/'a.txt').write_text('示例甲',encoding='utf-8')
            args=['collect','--accounts',str(p/'a.txt'),'--start','2024-01-01','--end','2024-01-01',
                '--base-url',self.base,'--mode','author','--interval','0','--out',str(p/'out')]
            self.assertEqual(subprocess.run([sys.executable,str(ROOT/'scripts/wechat_catalog.py')]+args,
                capture_output=True).returncode,0)
            with patch.object(cli,'connect') as connect:
                connect.return_value.accounts.side_effect=KeyboardInterrupt()
                self.assertEqual(cli.main(args+['--resume']),2)
            rows=json.loads((p/'out/articles.json').read_text())
            self.assertEqual(len(rows),2)
            self.assertTrue(all(not row['seen_this_pass'] for row in rows))
            report=json.loads((p/'out/report.json').read_text())
            self.assertFalse(report['all_visible_complete'])
            self.assertEqual(report['accounts'][0]['status'],'interrupted')

if __name__ == '__main__': unittest.main()
