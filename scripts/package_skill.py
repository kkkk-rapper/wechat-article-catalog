#!/usr/bin/env python3
"""Build a reproducible, explicitly allowlisted distribution without user data."""
import hashlib
import json
import os
from pathlib import Path
from zipfile import ZipFile, ZipInfo, ZIP_DEFLATED

ROOT = Path(__file__).resolve().parents[1]
NAME = 'wechat-article-catalog'
FILES = (
    'SKILL.md', 'README.md', 'LICENSE', 'THIRD_PARTY_NOTICES.md', '.gitignore',
    'agents/openai.yaml', 'assets/accounts.example.csv',
    'references/backend.md', 'references/completeness.md', 'docs/validation.md',
    'scripts/catalog_api.py', 'scripts/catalog_data.py', 'scripts/catalog_engine.py',
    'scripts/catalog_output.py', 'scripts/wechat_catalog.py', 'scripts/package_skill.py',
    'tests/test_cli.py', 'tests/test_data.py', 'tests/test_engine.py',
)


def build():
    contents = {}
    for relative in FILES:
        source = ROOT / relative
        if source.is_symlink() or not source.resolve().is_relative_to(ROOT):
            raise ValueError('Package sources must be local regular files: ' + relative)
        contents[relative] = source.read_bytes()
    manifest = {'skill': NAME, 'files': {
        path: hashlib.sha256(data).hexdigest() for path, data in sorted(contents.items())}}
    contents['MANIFEST.json'] = (json.dumps(manifest, indent=2) + '\n').encode()
    out = ROOT / 'dist'; out.mkdir(exist_ok=True)
    archive = out / (NAME + '.zip'); temporary = out / (NAME + '.zip.tmp')
    try:
        with ZipFile(temporary, 'w', compression=ZIP_DEFLATED, compresslevel=9) as z:
            for relative, data in sorted(contents.items()):
                info = ZipInfo(NAME + '/' + relative, date_time=(2026, 11, 29, 0, 0, 0))
                info.compress_type = ZIP_DEFLATED
                info.create_system = 3
                info.external_attr = 0o100644 << 16
                z.writestr(info, data)
        os.replace(temporary, archive)
    finally:
        temporary.unlink(missing_ok=True)
    digest = hashlib.sha256(archive.read_bytes()).hexdigest()
    checksum = archive.with_suffix('.zip.sha256')
    checksum.write_text(digest + '  ' + archive.name + '\n', encoding='utf-8')
    print(json.dumps({'archive': str(archive), 'files': len(contents), 'sha256': digest}, indent=2))


if __name__ == '__main__': build()
