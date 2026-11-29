import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'scripts'))
from catalog_engine import collect_account

ACCOUNT = {'name': '示例', 'biz': 'BIZ'}


def item(mid, idx=1, timestamp=1704067200):
    return {'title': '文章'+str(mid), 'mid': str(mid), 'publish_time': timestamp,
            'url': f'https://mp.weixin.qq.com/s?__biz=BIZ&mid={mid}&idx={idx}&sn=s'}


class Pages:
    def __init__(self, pages): self.pages = pages
    def get(self, path, **params):
        cursor = str(params.get('from_article_id', params.get('offset', '')))
        val = self.pages[cursor]
        if isinstance(val, Exception): raise val
        return val


class EngineTests(unittest.TestCase):
    def run_pages(self, pages, **kwargs):
        return collect_account(Pages(pages), ACCOUNT, mode='author', interval=0, **kwargs)

    def test_all_pages_include_duplicate_and_older_then_newer_dates(self):
        result = self.run_pages({'': {'articles': [item(3), item(2, timestamp=1600000000)]},
            '2': {'articles': [item(2, timestamp=1600000000), item(1)]}, '1': {'articles': []}})
        self.assertEqual(result['status'], 'complete_visible')
        self.assertEqual(len(result['articles']), 3)
        self.assertTrue(result['head_verified'])

    def test_empty_first_page_never_means_zero_articles(self):
        result = self.run_pages({'': {'articles': []}})
        self.assertEqual(result['status'], 'empty_unverified')

    def test_stalled_cursor_preserves_articles(self):
        result = self.run_pages({'': {'articles': [item(1)]}, '1': {'articles': [item(1)]}})
        self.assertEqual(result['status'], 'cursor_stalled')
        self.assertEqual(len(result['articles']), 1)

    def test_page_budget_never_means_complete(self):
        result = self.run_pages({'': {'articles': [item(2)]}, '2': {'articles': [item(1)]}}, max_pages=1)
        self.assertEqual(result['status'], 'page_limit')

    def test_missing_fields_block_complete_after_terminal(self):
        result = self.run_pages({'': {'articles': [{**item(1), 'publish_time': None}]}, '1': {'articles': []}})
        self.assertEqual(result['status'], 'needs_review')

    def test_no_progress_on_error_keeps_checkpoint(self):
        saved = []
        result = self.run_pages({'': {'articles': [item(2)]}, '2': ValueError('bad')}, on_checkpoint=lambda state: saved.append(len(state['articles'])))
        self.assertEqual(result['status'], 'response_error')
        self.assertIn(1, saved)
        self.assertEqual(len(result['articles']), 1)

    def test_source_changed_while_scanning_is_detected(self):
        class Moving:
            def __init__(self): self.n = 0
            def get(self, path, **params):
                if not params.get('from_article_id'):
                    self.n += 1
                    return {'articles': [item(3 if self.n > 1 else 2)]}
                return {'articles': []}
        result = collect_account(Moving(), ACCOUNT, mode='author', interval=0)
        self.assertEqual(result['status'], 'source_changed')

    def test_resume_rescans_head_and_preserves_old_until_observed(self):
        first = self.run_pages({'': {'articles': [item(2)]}}, max_pages=1)
        second = self.run_pages({'': {'articles': [item(3), item(2)]}, '2': {'articles': [item(1)]}, '1': {'articles': []}}, previous=first)
        self.assertEqual(second['status'], 'complete_visible')
        self.assertEqual(len(second['articles']), 3)

    def test_legacy_empty_switches_to_author(self):
        class Both:
            def get(self, path, **params):
                if path.endswith('/msg/list'):
                    return {'ret': 0, 'general_msg_list': '{"list":[]}', 'next_offset': 0}
                return {'articles': [] if params.get('from_article_id') else [item(1)]}
        result = collect_account(Both(), ACCOUNT, interval=0)
        self.assertEqual(result['status'], 'complete_visible')
        self.assertEqual(result['mode'], 'author')
        self.assertEqual(len(result['fallbacks']), 1)

    def test_keyboard_interrupt_returns_saved_partial(self):
        class Interrupted:
            def get(self, path, **params):
                if params.get('from_article_id'): raise KeyboardInterrupt()
                return {'articles': [item(1)]}
        result = collect_account(Interrupted(), ACCOUNT, mode='author', interval=0)
        self.assertEqual(result['status'], 'interrupted')
        self.assertEqual(len(result['articles']), 1)

    def test_missing_subarticle_array_prevents_complete(self):
        import json
        class MissingMulti:
            def get(self, path, **params):
                if str(params.get('offset')) == '0':
                    return {'ret': 0, 'general_msg_list': json.dumps({'list': [{
                        'comm_msg_info': {'type': 49, 'datetime': 1704067200},
                        'app_msg_ext_info': {'title': '主文', 'content_url': item(1)['url'], 'is_multi': 1}}]}), 'next_offset': 1}
                return {'ret': 0, 'general_msg_list': '{"list":[]}', 'next_offset': 1}
        result = collect_account(MissingMulti(), ACCOUNT, mode='legacy', interval=0)
        self.assertEqual(result['status'], 'needs_review')

    def test_nested_schema_change_becomes_controlled_failure(self):
        result = self.run_pages({'': {'articles': [item(1)], 'base_resp': 'changed'}})
        self.assertEqual(result['status'], 'response_error')

    def test_invalid_common_message_is_reported(self):
        pages = {'0': {'general_msg_list': {'list': [{'comm_msg_info': 'changed',
            'app_msg_ext_info': {'title': '文章', 'content_url': item(1)['url']}}]}, 'next_offset': 1},
            '1': {'general_msg_list': {'list': []}, 'next_offset': 1}}
        result = collect_account(Pages(pages), ACCOUNT, mode='legacy', interval=0)
        self.assertEqual(result['status'], 'needs_review')
        self.assertIn('invalid_common_message_info', result['parse_issues'])

    def test_upstream_error_does_not_switch_to_another_endpoint(self):
        class Failed:
            def __init__(self): self.calls = 0
            def get(self, path, **params):
                self.calls += 1
                return {'ret': -3, 'general_msg_list': '{"list":[]}', 'articles': []}
        api = Failed()
        result = collect_account(api, ACCOUNT, interval=0)
        self.assertEqual(result['status'], 'backend_error')
        self.assertEqual(api.calls, 1)
        self.assertEqual(result['fallbacks'], [])

if __name__ == '__main__': unittest.main()
