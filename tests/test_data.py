import json
import sys
import tempfile
import unittest
from pathlib import Path
from zipfile import ZipFile

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'scripts'))
from catalog_data import (article, date_window, in_window, load_accounts,
                          parse_page, match_accounts, clean_url, UpstreamError)

BIZ = 'TEST_BIZ'
URL = 'https://mp.weixin.qq.com/s?__biz=TEST_BIZ&mid=100&idx=1&sn=abc'


class DataTests(unittest.TestCase):
    def test_group_expands_subarticles_with_same_mid(self):
        payload = {'ret': 0, 'general_msg_list': json.dumps({'list': [{
            'comm_msg_info': {'datetime': 1704067200, 'type': 49},
            'app_msg_ext_info': {'title': '主文', 'content_url': URL,
                'multi_app_msg_item_list': [{'title': '副文',
                    'content_url': URL.replace('idx=1', 'idx=2')}]} }]}),
            'next_offset': 10, 'can_msg_continue': 0, 'msg_count': 1}
        page = parse_page(payload, 'legacy', BIZ, '示例', '0')
        self.assertEqual([x['title'] for x in page['articles']], ['主文', '副文'])
        self.assertNotEqual(page['articles'][0]['id'], page['articles'][1]['id'])
        self.assertEqual(page['next'], '10')

    def test_author_cursor_uses_last_mid_not_max_id(self):
        page = parse_page({'ret': 0, 'max_article_id': '999', 'articles': [
            {'title': 'A', 'url': URL, 'mid': '100', 'publish_time': 1704067200}
        ]}, 'author', BIZ, '示例', '')
        self.assertEqual(page['next'], '100')

    def test_same_title_different_urls_survive(self):
        a = article({'title': '同名', 'url': URL, 'publish_time': 1704067200}, BIZ, '示例', 'author')
        b = article({'title': '同名', 'url': URL.replace('100', '101'), 'publish_time': 1704067200}, BIZ, '示例', 'author')
        self.assertNotEqual(a['id'], b['id'])

    def test_old_links_keep_item_index(self):
        a = article({'title': '旧文', 'url': 'https://mp.weixin.qq.com/mp/appmsg/show?__biz=TEST_BIZ&appmsgid=7&itemidx=2&sign=x', 'publish_time': 1704067200}, BIZ, '示例', 'legacy')
        self.assertEqual(a['id'], 'TEST_BIZ:7:2')

    def test_tracking_does_not_change_id_or_leak_credentials(self):
        url = URL + '&amp;key=SECRET&pass_ticket=PRIVATE&scene=1#rd'
        a = article({'title': 'A', 'url': url, 'publish_time': 1704067200}, BIZ, '示例', 'author')
        self.assertEqual(a['id'], 'TEST_BIZ:100:1')
        self.assertNotIn('SECRET', a['url'])
        self.assertNotIn('PRIVATE', a['url'])
        self.assertIn('sn=abc', a['url'])

    def test_midnight_window_is_inclusive_days(self):
        window = date_window('2024-01-01', '2024-01-01')
        self.assertEqual(window, (1704038400, 1704124800))
        for timestamp, expected in [(1704038399, False), (1704038400, True), (1704124799, True), (1704124800, False)]:
            a = article({'title': 'A', 'url': URL, 'publish_time': timestamp}, BIZ, '示例', 'author')
            self.assertEqual(in_window(a, window), expected)
        with self.assertRaises(ValueError): date_window('2024-01-02', '2024-01-01')

    def test_missing_publication_never_uses_update_time(self):
        a = article({'title': 'A', 'url': URL, 'update_time': 1704067200}, BIZ, '示例', 'author')
        self.assertIsNone(a['published_ts'])
        self.assertIn('missing_publish_time', a['issues'])

    def test_date_only_stays_date_only(self):
        a = article({'title': 'A', 'url': URL, 'publish_time': '2024-01-01'}, BIZ, '示例', 'author')
        self.assertEqual(a['published_at'], '2024-01-01')
        self.assertEqual(a['time_precision'], 'date')
        self.assertIn('date_only', a['issues'])

    def test_cross_account_and_invalid_url_are_flagged(self):
        a = article({'title': 'A', 'url': URL.replace('TEST_BIZ', 'OTHER'), 'publish_time': 1704067200}, BIZ, '示例', 'author')
        self.assertIn('account_mismatch', a['issues'])
        self.assertEqual(clean_url('https://evil.test/s/x'), '')

    def test_schema_change_is_not_empty_success(self):
        for payload in [{}, {'articles': None}, {'articles': 'bad'}]:
            with self.assertRaises(ValueError): parse_page(payload, 'author', BIZ, '示例', '')
        with self.assertRaises(UpstreamError):
            parse_page({'ret': -3, 'articles': []}, 'author', BIZ, '示例', '')

    def test_docx_table_name_column_avoids_serial_numbers(self):
        xml = '<w:document xmlns:w="http://schemas.openxmlformats.org/wordprocessingml/2006/main"><w:body><w:p><w:r><w:t>二、公众号</w:t></w:r></w:p><w:tbl>'
        for cells in [('序号', '名称'), ('1', '示例甲'), ('2', '示例乙')]:
            xml += '<w:tr>' + ''.join('<w:tc><w:p><w:r><w:t>'+x+'</w:t></w:r></w:p></w:tc>' for x in cells) + '</w:tr>'
        xml += '</w:tbl></w:body></w:document>'
        with tempfile.TemporaryDirectory() as td:
            p = Path(td) / 'list.docx'
            with ZipFile(p, 'w') as z: z.writestr('word/document.xml', xml)
            self.assertEqual(load_accounts(p), [{'name': '示例甲', 'biz': ''}, {'name': '示例乙', 'biz': ''}])

    def test_ambiguous_name_and_missing_account_are_not_guessed(self):
        resolved = match_accounts([{'name': '重名', 'biz': ''}, {'name': '未知', 'biz': ''}],
            [{'name': '重名', 'biz': '1'}, {'name': '重名', 'biz': '2'}])
        self.assertEqual([x['status'] for x in resolved], ['ambiguous', 'unresolved'])

    def test_explicit_id_selects_without_fuzzy_matching(self):
        resolved = match_accounts([{'name': '用户别名', 'biz': '1'}], [{'name': '当前名', 'biz': '1'}])
        self.assertEqual(resolved[0]['biz'], '1')
        self.assertEqual(resolved[0]['status'], 'ready')
        self.assertEqual(resolved[0]['resolved_name'], '当前名')

if __name__ == '__main__': unittest.main()
