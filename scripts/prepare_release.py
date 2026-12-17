"""Build a source-only archive locally. This script never contacts GitHub."""
import argparse
import json
from pathlib import Path
import re
import zipfile

ROOT_FILES = {'README.md', 'README.tr.md', 'LICENSE', 'THIRD_PARTY_NOTICES.md', '.gitignore', '.env.example', '.python-version'}
EXTENSIONS = {
    'static': {'.js', '.css', '.svg', '.png', '.jpg', '.webp', '.ico'},
    'templates': {'.html'}, 'tests': {'.py', '.cjs'}, 'scripts': {'.py', '.md'},
    'docs': {'.md', '.png', '.jpg', '.webp'}, 'notebooks': {'.ipynb', '.md'}, '.github': {'.yml', '.yaml'},
}
SECRET_PATTERNS = [
    re.compile(r'-----BEGIN (?:RSA |EC |OPENSSH )?PRIVATE KEY-----'),
    re.compile(r'\b(?:gh[pousr]_[A-Za-z0-9_]{20,}|github_pat_[A-Za-z0-9_]{20,})\b'),
    re.compile(r'\bAKIA[0-9A-Z]{16}\b'),
    re.compile(r'''(?im)^\s*(?:API_KEY|OMDB_API_KEY|SECRET_KEY|ACCESS_TOKEN|PASSWORD)\s*=\s*['"](?!['"])[^'"\r\n]+['"]'''),
]
PERSONAL_PATH = re.compile(r'[A-Za-z]:\\+Users\\+[^\\\s\"\']+|/(?:Users|home)/[^/\s]+')
MAX_FILE_BYTES = 5 * 1024 * 1024
MAX_TOTAL_BYTES = 20 * 1024 * 1024


def release_files(root):
    """Explicit source allowlist; external assets, secrets and temp files stay out."""
    root = Path(root).resolve()
    selected = []
    for path in root.iterdir():
        if path.is_symlink():
            continue
        if path.is_file() and (path.name in ROOT_FILES or path.suffix == '.py' or
                               (path.name.startswith('requirements') and path.suffix in ('.txt', '.lock'))):
            selected.append(path)
    for directory, extensions in EXTENSIONS.items():
        folder = root / directory
        if not folder.is_dir() or folder.is_symlink():
            continue
        candidates = folder.iterdir() if directory == 'tests' else folder.rglob('*')
        for path in candidates:
            if (not path.is_file() or path.is_symlink() or path.suffix not in extensions or
                    not path.resolve().is_relative_to(root)):
                continue
            parts = path.relative_to(root).parts
            if '__pycache__' in parts or '.ipynb_checkpoints' in parts or parts[:2] == ('docs', 'internal'):
                continue
            selected.append(path)
    return sorted(selected, key=lambda path: path.relative_to(root).as_posix())


def notebook_text(notebook):
    """Decoded cell sources and text outputs, so line-based patterns see real lines."""
    parts = []
    for cell in notebook['cells']:
        parts.append(''.join(cell.get('source', [])))
        for output in cell.get('outputs', []):
            parts.append(''.join(output.get('text', [])))
            parts.append(''.join(output.get('data', {}).get('text/plain', [])))
    return '\n'.join(parts)


def validate_release(root):
    root = Path(root).resolve()
    findings = []
    for name in ('README.md', 'LICENSE', 'THIRD_PARTY_NOTICES.md', 'requirements.lock', '.gitignore', '.env.example'):
        if not (root / name).is_file():
            findings.append(f'Missing required source file: {name}')
    total = 0
    for path in release_files(root):
        relative = path.relative_to(root).as_posix()
        size = path.stat().st_size
        total += size
        if size > MAX_FILE_BYTES:
            findings.append(f'File exceeds local release size budget: {relative}')
        if path.suffix in ('.png', '.jpg', '.webp', '.ico'):
            continue
        text = path.read_text(encoding='utf-8-sig')
        scanned = text
        if path.suffix == '.ipynb':
            try:
                scanned += '\n' + notebook_text(json.loads(text))
            except (ValueError, KeyError, TypeError, AttributeError):
                findings.append(f'Invalid notebook JSON: {relative}')
        if any(pattern.search(scanned) for pattern in SECRET_PATTERNS):
            findings.append(f'Possible secret/credential in {relative}')
        # Research notebooks are published exactly as they were run, so their
        # outputs and the author's local data paths are kept; secrets are not.
        if not relative.startswith('notebooks/') and PERSONAL_PATH.search(text):
            findings.append(f'Personal machine path in {relative}')
    if total > MAX_TOTAL_BYTES:
        findings.append('Source archive exceeds local release size budget')
    return findings


def create_archive(root, destination):
    root = Path(root).resolve()
    findings = validate_release(root)
    if findings:
        raise ValueError('\n'.join(findings))
    destination = Path(destination).resolve()
    if destination.exists():
        raise FileExistsError(f'Refusing to overwrite existing archive: {destination.name}')
    destination.parent.mkdir(parents=True, exist_ok=True)
    files = release_files(root)
    with zipfile.ZipFile(destination, 'x', compression=zipfile.ZIP_DEFLATED) as archive:
        for path in files:
            entry = zipfile.ZipInfo('cinematch/' + path.relative_to(root).as_posix(), (2020, 1, 1, 0, 0, 0))
            entry.compress_type = zipfile.ZIP_DEFLATED
            entry.external_attr = 0o100644 << 16
            archive.writestr(entry, path.read_bytes())
    return files


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--output', type=Path, help='Optional new ZIP path; without this only validate locally.')
    args = parser.parse_args(argv)
    root = Path(__file__).resolve().parents[1]
    findings = validate_release(root)
    if findings:
        for finding in findings:
            print(finding)
        return 1
    files = release_files(root)
    if args.output:
        try:
            create_archive(root, args.output)
        except (OSError, ValueError) as exc:
            parser.exit(1, str(exc) + '\n')
    print(json.dumps({'files': len(files), 'source_bytes': sum(p.stat().st_size for p in files),
                      'archive_created': bool(args.output), 'github_upload': False}))
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
