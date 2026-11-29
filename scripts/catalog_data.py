"""Input and article normalization. No network access or third-party packages."""
import csv
import hashlib
import html
import json
import re
from datetime import date, datetime, timedelta
from pathlib import Path
from urllib.parse import parse_qs, urlencode, urlsplit, urlunsplit
from xml.etree import ElementTree as ET
from zipfile import ZipFile
from zoneinfo import ZoneInfo

TZ = ZoneInfo('Asia/Shanghai')
NAME_HEADERS = ('公众号名称', '公众号', '名称', '名字', 'name', 'account', 'account_name')
BIZ_HEADERS = ('biz', '__biz', '公众号标识')


class UpstreamError(RuntimeError):
    """An explicit source failure is not a schema compatibility fallback."""
    category = 'backend_error'


def clean_url(value):
    value = html.unescape(html.unescape(str(value or '').strip()))
    if value.startswith('//'): value = 'https:' + value
    if value.startswith('/'): value = 'https://mp.weixin.qq.com' + value
    try:
        u = urlsplit(value)
        if u.hostname != 'mp.weixin.qq.com' or u.scheme not in ('http', 'https') or u.username or u.password or u.port:
            return ''
        if not (u.path == '/s' or u.path.startswith('/s/') or u.path == '/mp/appmsg/show'):
            return ''
        q = parse_qs(u.query, keep_blank_values=True)
        allowed = ('__biz', 'mid', 'idx', 'sn', 'chksm', 'appmsgid', 'itemidx', 'sign')
        return urlunsplit(('https', 'mp.weixin.qq.com', u.path,
                          urlencode([(k, v) for k in allowed for v in q.get(k, [])]), ''))
    except ValueError:
        return ''


def publication(value):
    if value is None or isinstance(value, bool) or str(value).strip() == '':
        return None, '', 'unknown'
    try:
        if isinstance(value, (int, float)) or re.fullmatch(r'\d+(\.\d+)?', str(value)):
            ts = float(value)
            if ts > 100_000_000_000: ts /= 1000
            d = datetime.fromtimestamp(ts, TZ)
            if d.year < 1970 or d.year > 2200 or ts <= 0: raise ValueError()
            return int(ts), d.isoformat(timespec='seconds'), 'second'
        text = str(value).strip()
        if re.fullmatch(r'\d{4}-\d{2}-\d{2}', text):
            d = datetime.combine(date.fromisoformat(text), datetime.min.time(), TZ)
            return int(d.timestamp()), text, 'date'
        d = datetime.fromisoformat(text.replace('Z', '+00:00'))
        if d.tzinfo is None: d = d.replace(tzinfo=TZ)
        return int(d.timestamp()), d.astimezone(TZ).isoformat(timespec='seconds'), 'second'
    except (ValueError, TypeError, OverflowError, OSError):
        return None, '', 'unknown'


def article(raw, biz, name, source):
    title = html.unescape(str(raw.get('title') or '')).strip()
    url = clean_url(raw.get('url') or raw.get('content_url'))
    ts, published, precision = publication(raw.get('publish_time'))
    issues = []
    if not title: issues.append('missing_title')
    if not url: issues.append('missing_or_invalid_url')
    if ts is None: issues.append('missing_publish_time')
    if precision == 'date': issues.append('date_only')
    q = parse_qs(urlsplit(url).query)
    first = lambda key: q.get(key, [''])[0]
    link_biz = first('__biz')
    if (link_biz and link_biz != biz) or (raw.get('__biz') and str(raw['__biz']) != biz):
        issues.append('account_mismatch')
    mid = first('mid') or first('appmsgid')
    idx = first('idx') or first('itemidx')
    if mid and idx:
        identity = f'{biz}:{mid}:{idx}'
    elif url:
        identity = f'{biz}:{url}'
    else:
        text = json.dumps([title, published, str(raw.get('mid') or '')], ensure_ascii=False)
        identity = f'{biz}:invalid:{hashlib.sha256(text.encode()).hexdigest()}'
    return {'id': identity, 'account': name, 'biz': biz, 'title': title,
            'url': url, 'published_at': published, 'published_ts': ts,
            'time_precision': precision, 'source': source, 'issues': issues}


def date_window(start, end):
    a, b = date.fromisoformat(start), date.fromisoformat(end)
    if a > b: raise ValueError('开始日期不能晚于结束日期')
    return (int(datetime.combine(a, datetime.min.time(), TZ).timestamp()),
            int(datetime.combine(b + timedelta(days=1), datetime.min.time(), TZ).timestamp()))


def in_window(row, window):
    return row['published_ts'] is not None and window[0] <= row['published_ts'] < window[1]


def parse_page(data, mode, biz, name, cursor):
    if not isinstance(data, dict): raise ValueError('invalid_page_object')
    base_resp = data.get('base_resp')
    if base_resp is None: base_resp = {}
    if not isinstance(base_resp, dict): raise ValueError('invalid_base_resp')
    for code in (data.get('ret', 0), base_resp.get('ret', 0)):
        if code not in (0, '0'): raise UpstreamError('upstream_error')
    rows, problems = [], []
    if mode == 'author':
        items = data.get('articles')
        if not isinstance(items, list): raise ValueError('missing_articles_array')
        for item in items:
            if not isinstance(item, dict):
                problems.append('invalid_article_object')
                continue
            rows.append(article(item, biz, name, mode))
        next_cursor = str(items[-1].get('mid') or '') if items and isinstance(items[-1], dict) else ''
    else:
        group = data.get('general_msg_list')
        if isinstance(group, str):
            try: group = json.loads(group)
            except (ValueError, TypeError): raise ValueError('invalid_general_msg_list') from None
        if not isinstance(group, dict) or not isinstance(group.get('list'), list):
            raise ValueError('missing_message_list')
        items = group['list']
        for item in items:
            if not isinstance(item, dict):
                problems.append('invalid_message_object')
                continue
            common = item.get('comm_msg_info')
            if not isinstance(common, dict):
                problems.append('invalid_common_message_info')
                common = {}
            main = item.get('app_msg_ext_info')
            if not isinstance(main, dict):
                if common.get('type') in (1, 2, 3, 34, 43, 47): continue
                problems.append('unrecognized_message')
                continue
            children = main.get('multi_app_msg_item_list', [])
            if str(main.get('is_multi')) == '1' and not children:
                problems.append('missing_subarticles')
            if not isinstance(children, list):
                problems.append('invalid_subarticle_list')
                children = []
            for child in [main] + children:
                if not isinstance(child, dict):
                    problems.append('invalid_subarticle')
                    continue
                rows.append(article({**child, 'publish_time': common.get('datetime')}, biz, name, mode))
        next_cursor = str(data.get('next_offset', ''))
        if items:
            try:
                if int(next_cursor) <= int(cursor): next_cursor = ''
            except (ValueError, TypeError): next_cursor = ''
    return {'articles': rows, 'count': len(items), 'next': next_cursor, 'issues': problems}


def _rows_to_accounts(rows):
    if not rows: return []
    header = [str(x).strip() for x in rows[0]]
    name_index = next((i for i, v in enumerate(header) if v in NAME_HEADERS), None)
    biz_index = next((i for i, v in enumerate(header) if v in BIZ_HEADERS), None)
    if name_index is None:
        raise ValueError('表格需要“公众号名称”或 name 列；纯名单请使用每行一个名称的 TXT')
    return [{'name': str(row[name_index]).strip(),
             'biz': str(row[biz_index]).strip() if biz_index is not None and len(row) > biz_index else ''}
            for row in rows[1:] if len(row) > name_index and str(row[name_index]).strip()]


def load_accounts(path):
    path = Path(path)
    if path.suffix.lower() == '.csv':
        with path.open(encoding='utf-8-sig', newline='') as f:
            rows = _rows_to_accounts(list(csv.reader(f)))
    elif path.suffix.lower() == '.docx':
        with ZipFile(path) as z:
            if z.getinfo('word/document.xml').file_size > 10_000_000:
                raise ValueError('DOCX 名单过大')
            root = ET.fromstring(z.read('word/document.xml'))
        ns = {'w': 'http://schemas.openxmlformats.org/wordprocessingml/2006/main'}
        text = lambda node: ''.join(n.text or '' for n in node.findall('.//w:t', ns)).strip()
        rows = []
        tables = root.findall('.//w:tbl', ns)
        if tables:
            for table in tables:
                values = [[text(c) for c in r.findall('w:tc', ns)] for r in table.findall('w:tr', ns)]
                rows.extend(_rows_to_accounts(values))
        else:
            excluded = set(NAME_HEADERS) | {'序号', '二、公众号', '公众号名单'}
            rows = [{'name': text(p), 'biz': ''} for p in root.findall('.//w:p', ns)
                    if text(p) and text(p) not in excluded]
    elif path.suffix.lower() == '.txt':
        rows = [{'name': x.strip(), 'biz': ''} for x in path.read_text(encoding='utf-8-sig').splitlines()
                if x.strip() and not x.lstrip().startswith('#')]
    else:
        raise ValueError('名单格式仅支持 .docx / .csv / .txt')
    seen, output = set(), []
    for row in rows:
        key = (row['name'], row['biz'])
        if key not in seen: output.append(row); seen.add(key)
    if not output: raise ValueError('名单为空')
    return output


def match_accounts(requested, available):
    result = []
    for req in requested:
        matches = [a for a in available if (a['biz'] == req['biz'] if req['biz'] else a['name'] == req['name'])]
        row = {**req, 'resolved_name': '', 'status': 'unresolved'}
        if len(matches) > 1: row['status'] = 'ambiguous'
        elif len(matches) == 1:
            row.update(biz=matches[0]['biz'], resolved_name=matches[0]['name'], status='ready')
        result.append(row)
    return result
