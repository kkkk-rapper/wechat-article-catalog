"""Atomic, credential-free run artifacts."""
import csv
import io
import json
import os
import tempfile
from datetime import datetime
from pathlib import Path

from catalog_data import TZ, date_window, in_window


def atomic_text(path, text):
    path = Path(path); path.parent.mkdir(parents=True, exist_ok=True)
    fd, tmp = tempfile.mkstemp(prefix='.' + path.name, dir=path.parent)
    try:
        with os.fdopen(fd, 'w', encoding='utf-8', newline='') as f:
            f.write(text); f.flush(); os.fsync(f.fileno())
        os.replace(tmp, path)
    finally:
        if os.path.exists(tmp): os.unlink(tmp)


def write_json(path, value):
    atomic_text(path, json.dumps(value, ensure_ascii=False, indent=2, allow_nan=False) + '\n')


def safe_cell(value):
    value = str(value if value is not None else '')
    return "'" + value if value.lstrip().startswith(('=', '+', '-', '@')) or value.startswith(('\t', '\r', '\n')) else value


def write_csv(path, headers, rows):
    buf = io.StringIO(newline=''); w = csv.writer(buf)
    w.writerow(headers)
    for row in rows: w.writerow([safe_cell(x) for x in row])
    atomic_text(path, '\ufeff' + buf.getvalue())


def export_run(out, config, states):
    out = Path(out); window = date_window(config['start'], config['end'])
    # Persist all accounts before derived exports, including accounts not attempted yet.
    write_json(out/'progress.json', states)
    rows, exceptions, coverage = [], [], []
    for index, state in enumerate(states, start=1):
        matched = [a for a in state.get('articles', []) if in_window(a, window)]
        usable = [a for a in matched if a['url'] and a['title'] and 'account_mismatch' not in a['issues']]
        usable.sort(key=lambda x: (x['published_ts'], x['id']))
        # Separate account tables keep the user's deliverable to exactly three columns.
        name = ''.join(c if c.isalnum() or c in ('-', '_') else '_' for c in state['name'])[:70] or 'account'
        table = f'tables/{index:02d}_{name}_{config["start"]}_{config["end"]}.csv'
        write_csv(out/table, ['文章标题', '发布时间', '文章链接'],
                  [[a['title'], a['published_at'], a['url']] for a in usable])
        rows.extend(usable)
        exceptions.extend(a for a in state.get('articles', []) if a['issues'] or not a.get('seen_this_pass', True))
        coverage.append({'name': state['name'], 'biz': state.get('biz', ''),
            'status': state['status'], 'mode': state.get('mode', ''), 'matched': len(usable),
            'known_articles': len(state.get('articles', [])), 'pages': len(state.get('pages', [])),
            'issue_count': state.get('issue_count', 0),
            'previous_only': sum(not x.get('seen_this_pass', True) for x in state.get('articles', [])),
            'head_verified': state.get('head_verified', False), 'fallbacks': state.get('fallbacks', []),
            'table': table})
    rows.sort(key=lambda x: (x['account'], x['published_ts'], x['id']))
    closed = datetime.now(TZ).timestamp() >= window[1]
    all_complete = bool(coverage) and all(x['status'] == 'complete_visible' for x in coverage)
    report = {'schema_version': 1, 'start': config['start'], 'end': config['end'], 'timezone': 'Asia/Shanghai',
        'generated_at': datetime.now(TZ).isoformat(timespec='seconds'), 'period_closed': closed,
        'all_visible_complete': all_complete, 'absolute_completeness_proven': False,
        'article_count': len(rows), 'scope': '当前接口可见列表；仍需对照公众号原生历史列表核验', 'accounts': coverage}
    write_csv(out/'articles.csv', ['公众号名称', '文章标题', '发布时间', '文章链接'],
              [[a['account'], a['title'], a['published_at'], a['url']] for a in rows])
    write_csv(out/'coverage.csv', ['公众号名称', '公众号标识', '状态', '期间文章数', '已知文章数', '读取页数', '异常数', '仅历史检查点存在'],
              [[a['name'], a['biz'], a['status'], a['matched'], a['known_articles'], a['pages'], a['issue_count'], a['previous_only']] for a in coverage])
    write_json(out/'articles.json', rows); write_json(out/'exceptions.json', exceptions)
    write_json(out/'report.json', report)
    return report
