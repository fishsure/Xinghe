"""Audit and reproducibly package only the public source allowlist.

No Git history, host configuration, API credentials, models or runtime state are
read into an archive. Matches are reported as filenames/line numbers, not values.
"""
from __future__ import annotations
import argparse
import gzip
import hashlib
import io
import json
import os
from pathlib import Path
import re
import tarfile
import zipfile

ROOT = Path(__file__).resolve().parents[1]
DIRECTORIES = ('ai4ai', 'engines', 'plugins', 'scripts', 'tests', 'docs',
               '.dsh/skills', '.github', 'configs', 'data/examples')
ROOT_FILES = ('README.md', 'LICENSE', 'NOTICE', 'THIRD_PARTY_NOTICES.md',
              'ASSET_NOTICE.md', 'CHANGELOG.md', 'CONTRIBUTING.md', 'SECURITY.md',
              'AGENTS.md', '.gitignore', '.gitattributes', 'package.json',
              'package-lock.json', 'requirements-setup.txt',
              'requirements-training.example.txt')
EXCLUDED_PARTS = {'__pycache__', '.pytest_cache', 'node_modules', '.git', 'lib'}
BLOCKED_SUFFIXES = {'.pyc', '.log', '.pt', '.pth', '.safetensors', '.bin', '.gguf',
                    '.ckpt', '.onnx', '.parquet', '.sqlite', '.db', '.sock',
                    '.pem', '.key', '.zip', '.gz', '.tgz', '.bak'}
ALLOWED_DATA = {'data/examples/math.jsonl', 'data/examples/math-onpolicy.jsonl'}
# Hashes, placeholder strings and local test fixtures are not API credentials.
PATTERNS = {
    'private key': re.compile(r'-----BEGIN (?:RSA |EC |OPENSSH )?PRIVATE KEY-----'),
    'API credential': re.compile(r'\bsk-[A-Za-z0-9_-]{20,}\b'),
    'GitHub credential': re.compile(r'\b(?:gh[pousr]_[A-Za-z0-9]{30,}|github_pat_[A-Za-z0-9_]{40,})\b'),
    'AWS credential': re.compile(r'\bAKIA[A-Z0-9]{16}\b'),
    'tokenized URL': re.compile(r'https?://[^\s"\'<>]+[?&](?:token|api_key|access_token)=[A-Za-z0-9_.-]{16,}'),
    'host user path': re.compile(r'/(?:Users|home|root)/[^\s"\'<>]+'),
}


def source_files(root=ROOT):
    root = Path(root)
    files = {root / name for name in ROOT_FILES if (root / name).exists()}
    for directory in DIRECTORIES:
        base = root / directory
        if base.exists():
            files.update(p for p in base.rglob('*') if p.is_file() or p.is_symlink())
    selected = []
    for path in sorted(files):
        rel = path.relative_to(root)
        if any(part in EXCLUDED_PARTS for part in rel.parts):
            continue
        if path.name.startswith('._') or path.name == '.DS_Store':
            continue
        if rel.parts[0] == 'configs' and not path.name.endswith('.example.json'):
            continue
        selected.append(path)
    return selected


def audit(root=ROOT):
    root = Path(root)
    files = source_files(root)
    errors = []
    for path in files:
        rel = path.relative_to(root).as_posix()
        name = path.name.lower()
        if path.is_symlink():
            errors.append(f'{rel}: symlinks are not allowed'); continue
        if path.suffix in BLOCKED_SUFFIXES or name.startswith('.env') or any(
            word in name for word in ('api-key', 'credential', 'control-token')):
            errors.append(f'{rel}: forbidden release filename'); continue
        if path.stat().st_size > 10 * 1024 * 1024:
            errors.append(f'{rel}: source file exceeds 10 MiB'); continue
        if rel.startswith('data/') and rel not in ALLOWED_DATA:
            errors.append(f'{rel}: only bundled example datasets are allowed'); continue
        try:
            text = path.read_text(encoding='utf-8')
        except UnicodeDecodeError:
            if path.suffix not in {'.png', '.jpg', '.ico'}:
                errors.append(f'{rel}: unrecognized binary asset')
            continue
        for label, pattern in PATTERNS.items():
            for match in pattern.finditer(text):
                # The scanner's regex strings don't resemble actual paths/keys.
                line = text.count('\n', 0, match.start()) + 1
                errors.append(f'{rel}:{line}: possible {label}')
    for required in ['README.md', 'package.json', 'package-lock.json',
                     'THIRD_PARTY_NOTICES.md', 'SECURITY.md']:
        if not (root / required).is_file():
            errors.append(f'{required}: required release file is missing')
    if not (root / 'LICENSE').is_file():
        errors.append('LICENSE: project license selection is pending')
    return files, sorted(set(errors))


def build(root=ROOT, output=None):
    root = Path(root)
    files, errors = audit(root)
    if errors:
        raise ValueError('\n'.join(errors))
    version = json.loads((root / 'package.json').read_text())['version']
    prefix = 'AI4AI-' + version
    output = Path(output or root / 'dist')
    output.mkdir(parents=True, exist_ok=True)
    manifest = {'version': version, 'files': {
        p.relative_to(root).as_posix(): hashlib.sha256(p.read_bytes()).hexdigest()
        for p in files}}
    manifest_bytes = (json.dumps(manifest, indent=2, sort_keys=True) + '\n').encode()
    entries = [(p.relative_to(root).as_posix(), p.read_bytes(),
                0o755 if p.suffix == '.sh' else 0o644) for p in files]
    entries.append(('SOURCE_MANIFEST.json', manifest_bytes, 0o644))
    zip_path = output / (prefix + '-source.zip')
    with zipfile.ZipFile(zip_path, 'w', compression=zipfile.ZIP_DEFLATED) as archive:
        for name, data, mode in entries:
            info = zipfile.ZipInfo(prefix + '/' + name, date_time=(2026, 1, 1, 0, 0, 0))
            info.create_system = 3
            info.external_attr = (0o100000 | mode) << 16
            info.compress_type = zipfile.ZIP_DEFLATED
            archive.writestr(info, data)
    tgz_path = output / (prefix + '-source.tar.gz')
    with tgz_path.open('wb') as target:
        with gzip.GzipFile(fileobj=target, mode='wb', mtime=0, filename='') as compressed:
            with tarfile.open(fileobj=compressed, mode='w', format=tarfile.PAX_FORMAT) as archive:
                for name, data, mode in entries:
                    info = tarfile.TarInfo(prefix + '/' + name)
                    info.size, info.mode, info.mtime = len(data), mode, 0
                    info.uid = info.gid = 0
                    archive.addfile(info, io.BytesIO(data))
    (output / 'SOURCE_MANIFEST.json').write_bytes(manifest_bytes)
    sums = ''.join(hashlib.sha256(p.read_bytes()).hexdigest() + '  ' + p.name + '\n'
                   for p in [zip_path, tgz_path])
    (output / 'SHA256SUMS').write_text(sums)
    return [zip_path, tgz_path]


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('action', choices=['check', 'build'])
    parser.add_argument('--output', type=Path)
    args = parser.parse_args()
    if args.action == 'check':
        files, errors = audit()
        if errors:
            raise SystemExit('\n'.join(errors))
        print(f'Release audit passed: {len(files)} source files; no matched secrets or host paths')
    else:
        try:
            archives = build(output=args.output)
        except ValueError as error:
            raise SystemExit(str(error)) from error
        for path in archives:
            print(path.relative_to(ROOT) if path.is_relative_to(ROOT) else path)


if __name__ == '__main__':
    main()
