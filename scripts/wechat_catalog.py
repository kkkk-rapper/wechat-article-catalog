#!/usr/bin/env python3
"""Mac WeChat metadata catalog. Run --help for all commands."""
import argparse
import hashlib
import json
import os
import sys
from pathlib import Path

from catalog_api import APIError, LocalAPI, connect
from catalog_data import date_window, load_accounts, match_accounts
from catalog_engine import collect_account
from catalog_output import export_run, write_csv, write_json


def parser():
    p = argparse.ArgumentParser(description='公众号文章目录：标题、发布时间、链接和覆盖报告。Python 3.10+。')
    commands = p.add_subparsers(dest='command', required=True)
    doctor = commands.add_parser('doctor', help='检查本机采集服务（不安装软件或更改系统设置）')
    doctor.add_argument('--base-url')
    for name in ('prepare', 'resolve', 'collect'):
        sub = commands.add_parser(name, help={'prepare':'将 DOCX/CSV/TXT 名单转为 CSV', 'resolve':'将名称与本机已识别公众号精确匹配', 'collect':'逐页采集并导出'}[name])
        sub.add_argument('--accounts', required=True, type=Path)
        sub.add_argument('--out', required=True, type=Path)
        if name != 'prepare': sub.add_argument('--base-url')
        if name == 'collect':
            sub.add_argument('--start', required=True, help='YYYY-MM-DD，包含当天')
            sub.add_argument('--end', required=True, help='YYYY-MM-DD，包含当天')
            sub.add_argument('--mode', choices=['auto', 'legacy', 'author'], default='auto')
            sub.add_argument('--interval', type=float, default=3.0, help='请求间隔秒，默认 3；0 仅供本机模拟测试')
            sub.add_argument('--max-pages', type=int, default=2000, help='保护性页数上限，达到时报告未完成')
            sub.add_argument('--resume', action='store_true', help='保留检查点记录，从头重扫并去重，以核验偏移变化')
    return p


def collect(args, requested):
    date_window(args.start, args.end)
    if not (0 <= args.interval <= 3600) or args.max_pages < 1:
        raise ValueError('间隔必须为 0–3600 秒；页数上限必须为正数')
    # Validate before writing any configuration, especially credential-bearing URLs.
    base_url = LocalAPI(args.base_url).base if args.base_url else None
    out = args.out.resolve()
    out.mkdir(parents=True, exist_ok=True)
    manifest = out/'run.json'
    if any(out.iterdir()) and not args.resume:
        raise ValueError('结果目录非空：使用新目录，或以相同名单/日期加 --resume 续采')
    config = {'schema_version': 1, 'accounts': requested, 'start': args.start,
              'end': args.end, 'mode': args.mode, 'base_url': base_url}
    if args.resume:
        if not manifest.exists() or json.loads(manifest.read_text(encoding='utf-8')) != config:
            raise ValueError('检查点的名单、日期、模式或服务地址与本次不同；请使用新目录')
    try: lock_fd = os.open(out/'.collect.lock', os.O_CREAT | os.O_EXCL | os.O_WRONLY, 0o600)
    except FileExistsError: raise ValueError('目录已被采集任务锁定；确认旧任务退出后才可移除 .collect.lock') from None
    os.close(lock_fd)
    states = [{'name': a['name'], 'biz': a['biz'], 'status': 'pending', 'articles': []} for a in requested]
    try:
        if args.resume:
            progress = out/'progress.json'
            if progress.exists():
                states = json.loads(progress.read_text(encoding='utf-8'))
                if not isinstance(states, list) or len(states) != len(requested) or any(
                        s.get('name') != a['name'] for s, a in zip(states, requested)):
                    raise ValueError('检查点与名单不一致；请保留旧目录并使用新目录')
            for i, state in enumerate(states):
                if state.get('biz'):
                    key = hashlib.sha256((state['name']+'|'+state['biz']).encode()).hexdigest()[:24]
                    checkpoint = out/'checkpoints'/(key+'.json')
                    if checkpoint.exists():
                        state = json.loads(checkpoint.read_text(encoding='utf-8'))
                        if state.get('name') != states[i]['name'] or state.get('biz') != states[i]['biz']:
                            raise ValueError('公众号检查点不匹配')
                        states[i] = state
                state.update(status='pending', head_verified=False, terminal_confirmed=False)
                state['articles'] = [{**a, 'seen_this_pass': False} for a in state.get('articles', [])]
        write_json(manifest, config)
        export_run(out, config, states)
        try:
            api = connect(args.base_url)
            resolved = match_accounts(requested, api.accounts())
        except KeyboardInterrupt:
            for state in states: state['status'] = 'interrupted'
            export_run(out, config, states)
            print(json.dumps({'status': 'interrupted', 'out': str(out)}, ensure_ascii=False))
            return 2
        except APIError as exc:
            for state in states: state['status'] = exc.category
            export_run(out, config, states)
            print(json.dumps({'status': exc.category, 'out': str(out)}, ensure_ascii=False))
            return 3
        write_csv(out/'accounts.resolved.csv', ['name', 'biz', 'resolved_name', 'status'],
                  [[a[k] for k in ('name', 'biz', 'resolved_name', 'status')] for a in resolved])
        for i, account in enumerate(resolved):
            if account['status'] != 'ready':
                states[i]['status'] = account['status']
                states[i]['resolved_name'] = account['resolved_name']
                continue
            if states[i].get('biz') and states[i]['biz'] != account['biz']:
                states[i]['status'] = 'identity_changed'
                continue
            key = hashlib.sha256((account['name']+'|'+account['biz']).encode()).hexdigest()[:24]
            state_path = out/'checkpoints'/(key+'.json')
            previous = states[i] if args.resume and states[i].get('biz') else None
            def save(state, i=i, path=state_path):
                states[i] = state
                write_json(path, state)
                export_run(out, config, states)
            states[i] = collect_account(api, account, mode=args.mode, interval=args.interval,
                max_pages=args.max_pages, previous=previous, on_checkpoint=save)
            print(f"[{i+1}/{len(resolved)}] {account['name']}: {states[i]['status']}", flush=True)
            if states[i]['status'] in ('interrupted', 'rate_limited', 'verification_required', 'auth_required'):
                for state in states[i+1:]:
                    if state['status'] == 'pending': state['status'] = 'not_attempted'
                break
        report = export_run(out, config, states)
        print(json.dumps({'articles': report['article_count'], 'all_visible_complete': report['all_visible_complete'],
                          'absolute_completeness_proven': False,
                          'tables': [str(out/a['table']) for a in report['accounts']],
                          'out': str(out)}, ensure_ascii=False))
        return 0 if report['all_visible_complete'] and report['period_closed'] else 2
    finally:
        (out/'.collect.lock').unlink(missing_ok=True)


def main(argv=None):
    args = parser().parse_args(argv)
    try:
        if args.command == 'doctor':
            api = connect(args.base_url); available = api.accounts()
            print(json.dumps({'status': 'ready', 'base_url': api.base, 'recognized_accounts': len(available),
                              'live_collection_tested': False}, ensure_ascii=False)); return 0
        requested = load_accounts(args.accounts)
        if args.command == 'collect': return collect(args, requested)
        if args.out.exists(): raise ValueError('输出文件已存在，请选择新文件名')
        if args.command == 'prepare':
            write_csv(args.out, ['name', 'biz'], [[a['name'], a['biz']] for a in requested])
        else:
            resolved = match_accounts(requested, connect(args.base_url).accounts())
            write_csv(args.out, ['name', 'biz', 'resolved_name', 'status'],
                      [[a[k] for k in ('name', 'biz', 'resolved_name', 'status')] for a in resolved])
        print(json.dumps({'accounts': len(requested), 'out': str(args.out)}, ensure_ascii=False)); return 0
    except APIError as exc:
        print(json.dumps({'status': exc.category}, ensure_ascii=False), file=sys.stderr); return 3
    except (ValueError, OSError) as exc:
        # ValueError messages are local input validation only; HTTP errors use APIError.
        print(f'配置或文件错误：{exc}', file=sys.stderr); return 3
    except KeyboardInterrupt:
        print('已中断；请检查结果和检查点后使用 --resume。', file=sys.stderr); return 2


if __name__ == '__main__':
    sys.exit(main())
