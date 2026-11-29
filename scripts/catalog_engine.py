"""Bounded, auditable pagination over a local metadata backend."""
import time
from datetime import datetime

from catalog_data import TZ, parse_page


def collect_account(api, account, mode='auto', interval=3.0, max_pages=2000,
                    previous=None, on_checkpoint=None):
    if max_pages < 1 or interval < 0: raise ValueError('invalid_limits')
    if mode not in ('auto', 'author', 'legacy'): raise ValueError('invalid_mode')
    if previous and previous.get('biz') != account['biz']:
        raise ValueError('checkpoint_account_mismatch')
    chosen = 'legacy' if mode == 'auto' else mode
    records = {a['id']: {**a, 'seen_this_pass': False} for a in (previous or {}).get('articles', [])}
    state = {'name': account['name'], 'biz': account['biz'], 'status': 'running',
             'mode': chosen, 'pages': [], 'fallbacks': [], 'articles': [],
             'started_at': datetime.now(TZ).isoformat(timespec='seconds'),
             'head_verified': False, 'issue_count': 0, 'next_cursor': '0' if chosen == 'legacy' else ''}
    seen_cursors, seen_pages = set(), set()
    head = None
    calls = 0
    parse_issues = []

    def checkpoint():
        state['articles'] = list(records.values())
        state['issue_count'] = len(parse_issues) + sum(bool(x['issues']) for x in records.values())
        if on_checkpoint: on_checkpoint(state)

    def fetch(cursor):
        nonlocal calls
        if calls: time.sleep(interval)
        calls += 1
        path = '/api/mp/msg/list' if chosen == 'legacy' else '/api/mp/article/list'
        param = {'offset': cursor} if chosen == 'legacy' else {'from_article_id': cursor}
        data = api.get(path, biz=account['biz'], **param)
        return parse_page(data, chosen, account['biz'], account['name'], cursor)

    def signature(page):
        return tuple((x['id'], x['title'], x['published_at']) for x in page['articles'])

    def fallback(reason):
        nonlocal chosen, head
        state['fallbacks'].append({'from': chosen, 'to': 'author', 'reason': reason})
        chosen = 'author'
        state.update(mode=chosen, next_cursor='')
        seen_cursors.clear(); seen_pages.clear(); head = None

    try:
        checkpoint()
        while len(state['pages']) < max_pages:
            cursor = state['next_cursor']
            try:
                page = fetch(cursor)
            except (ValueError, RuntimeError) as exc:
                # Only structural incompatibility/unsupported endpoint can switch routes.
                if mode == 'auto' and chosen == 'legacy' and not seen_cursors and (
                        isinstance(exc, ValueError) or getattr(exc, 'category', '') == 'unsupported_endpoint'):
                    fallback('legacy_unavailable'); continue
                raise
            state['pages'].append({'mode': chosen, 'cursor': cursor, 'next_cursor': page['next'],
                'items': page['count'], 'articles': len(page['articles']),
                'earliest': min((x['published_at'] for x in page['articles'] if x['published_at']), default=''),
                'latest': max((x['published_at'] for x in page['articles'] if x['published_at']), default='')})
            if page['count'] == 0:
                if not seen_cursors:
                    if mode == 'auto' and chosen == 'legacy':
                        fallback('legacy_empty_first_page'); continue
                    state['status'] = 'empty_unverified'; break
                # Confirm the same terminal position, then verify the head did not move.
                confirm = fetch(cursor)
                if confirm['count'] or confirm['issues']:
                    state['status'] = 'unstable_terminal'; break
                state['terminal_confirmed'] = True
                check_head = fetch('0' if chosen == 'legacy' else '')
                state['head_verified'] = signature(check_head) == head
                parse_issues.extend(check_head['issues'])
                if not state['head_verified']:
                    state['status'] = 'source_changed'; break
                stale = any(not r['seen_this_pass'] for r in records.values())
                bad = parse_issues or any(r['issues'] for r in records.values())
                state['status'] = 'needs_review' if stale or bad else 'complete_visible'
                break
            sig = signature(page)
            if head is None: head = sig
            parse_issues.extend(page['issues'])
            for row in page['articles']:
                old = records.get(row['id'])
                if old and old.get('seen_this_pass') and (old['title'], old['published_at']) != (row['title'], row['published_at']):
                    row['issues'] = sorted(set(row['issues'] + old['issues'] + ['conflicting_metadata']))
                elif old and old.get('seen_this_pass'):
                    row['issues'] = sorted(set(row['issues'] + old['issues']))
                records[row['id']] = {**row, 'seen_this_pass': True}
            if cursor in seen_cursors or (sig and sig in seen_pages) or not page['next'] or page['next'] == cursor or page['next'] in seen_cursors:
                state['status'] = 'cursor_stalled'; break
            seen_cursors.add(cursor)
            if sig: seen_pages.add(sig)
            state['next_cursor'] = page['next']
            checkpoint()
        else:
            state['status'] = 'page_limit'
    except KeyboardInterrupt:
        state['status'] = 'interrupted'
    except (ValueError, OSError, RuntimeError) as exc:
        state['status'] = getattr(exc, 'category', 'response_error')
        # Exceptions may contain credential-bearing URLs. Persist only controlled categories.
    state['requests'] = calls
    state['parse_issues'] = sorted(set(parse_issues))
    state['finished_at'] = datetime.now(TZ).isoformat(timespec='seconds')
    checkpoint()
    return state
