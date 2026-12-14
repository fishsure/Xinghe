"""Workspace-local, repeatable setup and read-only environment diagnostics.

No system packages, device drivers, model downloads, credentials or training jobs
are managed here. Harness is installed from the repository lockfile.
"""
from __future__ import annotations
import hashlib
import json
import os
from pathlib import Path
import platform
import re
import shutil
import socket
import subprocess
import sys
import tarfile
import tempfile
import time
import urllib.request
import uuid

PACKAGES = ('torch', 'torch_npu', 'transformers', 'verl', 'safetensors', 'pyarrow')


def python_in(env):
    return Path(env) / ('Scripts/python.exe' if os.name == 'nt' else 'bin/python')


def checked_run(argv, root, env=None, **kwargs):
    return subprocess.run([str(v) for v in argv], cwd=root, env=env, check=True, **kwargs)


def node_version(node):
    try:
        value = subprocess.run([str(node), '--version'], capture_output=True, text=True, timeout=10, check=True).stdout.strip()
        match = re.fullmatch(r'v(\d+)\.(\d+)\.(\d+)', value)
        return tuple(map(int, match.groups())) if match else (0, 0, 0)
    except (OSError, subprocess.SubprocessError):
        return (0, 0, 0)


def node_platform(system=None, machine=None):
    system = (system or platform.system()).lower()
    machine = (machine or platform.machine()).lower()
    systems = {'linux': 'linux', 'darwin': 'darwin'}
    machines = {'x86_64': 'x64', 'amd64': 'x64', 'arm64': 'arm64', 'aarch64': 'arm64'}
    if system not in systems or machine not in machines:
        raise ValueError('自动安装 Node 支持 Linux/macOS 的 x64/arm64；请先自行安装 Node.js >=24.9 和 npm。')
    return systems[system] + '-' + machines[machine]


def extract_node(archive, destination, prefix):
    """Reject traversal and escaping links before extracting a verified archive."""
    destination = Path(destination).resolve()
    with tarfile.open(archive, 'r:gz') as bundle:
        for member in bundle.getmembers():
            if member.name != prefix and not member.name.startswith(prefix + '/'):
                raise ValueError('Node archive has an unexpected root')
            target = (destination / member.name).resolve()
            if not target.is_relative_to(destination / prefix):
                raise ValueError('Node archive path escapes its destination')
            if member.isdev() or member.isfifo():
                raise ValueError('Node archive contains a special device')
            if member.issym() or member.islnk():
                link = (target.parent / member.linkname).resolve() if member.issym() else (destination / member.linkname).resolve()
                if not link.is_relative_to(destination / prefix):
                    raise ValueError('Node archive link escapes its root')
        # Member paths and link targets were validated above, including on Python 3.10.
        bundle.extractall(destination, **({'filter': 'data'} if sys.version_info >= (3, 12) else {}))


def download_node(root, emit=print):
    flavor = node_platform()
    with urllib.request.urlopen('https://nodejs.org/dist/index.json', timeout=30) as response:
        releases = json.load(response)
    versions = [r['version'] for r in releases if re.fullmatch(r'v24\.\d+\.\d+', r['version'])]
    if not versions:
        raise ValueError('Node 官方索引没有可用的 Node 24 版本')
    version = max(versions, key=lambda s: tuple(map(int, s[1:].split('.'))))
    prefix = f'node-{version}-{flavor}'
    filename = prefix + '.tar.gz'
    base = f'https://nodejs.org/dist/{version}/'
    with urllib.request.urlopen(base + 'SHASUMS256.txt', timeout=30) as response:
        lines = response.read().decode().splitlines()
    checksum = next((line.split()[0] for line in lines if line.split()[-1] == filename), None)
    if not checksum or not re.fullmatch('[a-f0-9]{64}', checksum):
        raise ValueError('未找到目标 Node 压缩包的官方 SHA-256')
    tools = root / 'runtime/tools'
    tools.mkdir(parents=True, exist_ok=True)
    emit(f'下载工作区私有 Node {version}（不会修改系统 Node）…')
    with tempfile.TemporaryDirectory(dir=tools) as temp:
        temp = Path(temp)
        archive = temp / filename
        digest = hashlib.sha256()
        with urllib.request.urlopen(base + filename, timeout=60) as response, archive.open('wb') as out:
            size = 0
            while True:
                chunk = response.read(1024 * 1024)
                if not chunk:
                    break
                size += len(chunk)
                if size > 256 * 1024**2:
                    raise ValueError('Node 下载超出预期大小')
                digest.update(chunk)
                out.write(chunk)
        if digest.hexdigest() != checksum:
            raise ValueError('Node 下载的 SHA-256 与官方记录不一致')
        extract_node(archive, temp, prefix)
        target = tools / 'node'
        if target.exists():
            raise ValueError('runtime/tools/node 已存在但不可用，请先检查该目录，不会自动覆盖。')
        (temp / prefix).rename(target)
    return target / 'bin/node'


def ensure_node(root, allow_download=True, emit=print):
    private = root / 'runtime/tools/node/bin/node'
    candidates = [private, shutil.which('node')]
    for candidate in candidates:
        if not candidate or node_version(candidate) < (24, 9, 0):
            continue
        node = Path(candidate).absolute()
        npm = node.parent / 'npm'
        if not npm.is_file():
            npm = Path(shutil.which('npm') or '/nonexistent')
        if npm.is_file():
            return node, npm
    if not allow_download:
        raise ValueError('缺少 Node.js >=24.9 / npm；去掉 --no-download 可安装工作区私有 Node。')
    node = download_node(root, emit)
    return node, node.parent / 'npm'


def npm_argv(node, npm, *args):
    return ([str(node), str(npm)] if str(npm).endswith('.js') else [str(npm)]) + [str(a) for a in args]


def ensure_npm(node, npm, root, env, allow_download, emit):
    """Use npm 12 so the committed version-specific allowScripts policy applies."""
    managed = root / 'runtime/tools/npm/node_modules/npm/bin/npm-cli.js'
    for candidate in [managed, npm]:
        if not candidate.is_file():
            continue
        result = subprocess.run(npm_argv(node, candidate, '--version'), cwd=root, env=env, capture_output=True, text=True, check=True)
        match = re.match(r'(\d+)\.', result.stdout.strip())
        if match and int(match[1]) >= 12:
            return candidate
    if not allow_download:
        raise ValueError('需要 npm >=12 以应用仓库 allowScripts 策略；去掉 --no-download 可安装私有 npm。')
    emit('安装工作区私有 npm 12，沿用锁文件的安装脚本策略…')
    checked_run(npm_argv(node, npm, 'install', '--prefix', root / 'runtime/tools/npm', '--ignore-scripts', '--no-audit', '--no-fund', 'npm@12.2.3'), root, env)
    if not managed.is_file():
        raise ValueError('私有 npm 安装未生成预期入口')
    return managed


def module_probe(executable, root):
    code = 'import importlib.util,json;print(json.dumps({k:importlib.util.find_spec(k) is not None for k in ' + repr(PACKAGES) + '}))'
    try:
        result = subprocess.run([str(executable), '-c', code], cwd=root, capture_output=True, text=True, timeout=20, check=True)
        return json.loads(result.stdout)
    except (OSError, ValueError, subprocess.SubprocessError):
        return {name: False for name in PACKAGES}


def discover_training_python(root):
    candidates = [os.environ.get('CONDA_PREFIX'), os.environ.get('VIRTUAL_ENV'), root / '.venv-training']
    executables = [python_in(p) for p in candidates if p]
    executables += [sys.executable, shutil.which('python3')]
    seen = set()
    for value in executables:
        if not value or str(value) in seen:
            continue
        seen.add(str(value))
        modules = module_probe(value, root)
        if modules['torch'] and modules['transformers']:
            return str(value)
    return sys.executable


def update_config(root, training_python=None, model_path=None, teacher_path=None):
    path = root / 'configs/local.json'
    exists = path.exists()
    original = json.loads(path.read_text()) if exists else json.loads((root / 'configs/platform.example.json').read_text())
    config = json.loads(json.dumps(original))
    if training_python is not None or not exists:
        selected = training_python or discover_training_python(root)
        resolved = shutil.which(str(selected)) if not Path(selected).is_absolute() else str(selected)
        if not resolved or not Path(resolved).is_file() or not os.access(resolved, os.X_OK):
            raise ValueError('training-python 不是可执行的解释器路径')
        config['training_python'] = str(Path(resolved).resolve())
    for argument, section, key in [(model_path, 'models', 'qwen3-0.6b'), (teacher_path, 'teachers', 'qwen3-4b')]:
        if argument is not None:
            location = Path(argument).expanduser()
            location = location if location.is_absolute() else root / location
            if not (location / 'config.json').is_file():
                raise ValueError(f'{section} 路径必须包含 Hugging Face config.json')
            config[section][key]['path'] = str(location.resolve()) if not location.resolve().is_relative_to(root.resolve()) else str(location.resolve().relative_to(root.resolve()))
    if exists and config == original:
        return False
    if exists:
        backups = root / 'runtime/config-backups'
        backups.mkdir(parents=True, exist_ok=True, mode=0o700)
        backup = backups / f'local-{time.time_ns()}-{uuid.uuid4().hex[:6]}.json'
        backup.write_bytes(path.read_bytes())
        backup.chmod(0o600)
    path.parent.mkdir(exist_ok=True)
    fd, temp_name = tempfile.mkstemp(prefix='.local-', suffix='.tmp', dir=path.parent)
    temp = Path(temp_name)
    try:
        with os.fdopen(fd, 'w') as out:
            json.dump(config, out, ensure_ascii=False, indent=2)
            out.write('\n')
        os.replace(temp, path)
    finally:
        temp.unlink(missing_ok=True)
    path.chmod(0o600)
    return True


def progress(message):
    print(message, flush=True)


def setup(root, allow_download=True, training_python=None, model_path=None, teacher_path=None, emit=progress):
    if sys.version_info < (3, 10):
        raise ValueError('需要 Python >=3.10')
    root = Path(root).resolve()
    node, npm = ensure_node(root, allow_download, emit)
    env = os.environ.copy()
    env['PATH'] = str(node.parent) + os.pathsep + env.get('PATH', '')
    env['DSH_HOME'] = str(root / 'harness-home')
    npm = ensure_npm(node, npm, root, env, allow_download, emit)
    runtime = root / 'runtime'
    runtime.mkdir(exist_ok=True)
    setup_python = python_in(root / '.venv')
    if not setup_python.is_file():
        emit('创建工作区设置环境…')
        checked_run([sys.executable, '-m', 'venv', root / '.venv'], root, env)
    yaml_ready = subprocess.run([str(setup_python), '-c', 'import yaml'], cwd=root, env=env, capture_output=True).returncode == 0
    if not yaml_ready:
        if not allow_download:
            raise ValueError('设置环境缺少 PyYAML；去掉 --no-download 后重试。')
        emit('安装设置依赖（不安装或覆盖训练环境）…')
        checked_run([setup_python, '-m', 'pip', 'install', '-r', root / 'requirements-setup.txt'], root, env)
    stamp = runtime / 'harness-install.sha256'
    fingerprint = hashlib.sha256((root / 'package.json').read_bytes() + (root / 'package-lock.json').read_bytes()).hexdigest()
    entry = root / 'harness-runtime/node_modules/@deepseek-ai/dsh/lib/bin.js'
    if not entry.is_file() or not stamp.exists() or stamp.read_text().strip() != fingerprint:
        if not allow_download:
            raise ValueError('Harness 尚未按当前锁文件安装；去掉 --no-download 后重试。')
        emit('按锁文件安装 Harness 与插件基础依赖…')
        destination = root / 'harness-runtime'
        destination.mkdir(exist_ok=True)
        for name in ['package.json', 'package-lock.json']:
            shutil.copyfile(root / name, destination / name)
        checked_run(npm_argv(node, npm, 'ci', '--prefix', destination, '--no-audit', '--no-fund'), root, env)
        checked_run([node, destination / 'node_modules/@deepseek-ai/dsh-subprocess-local/scripts/ensure-spawn-helper.mjs'], root, env)
        stamp.write_text(fingerprint + '\n')
    changed = update_config(root, training_python, model_path, teacher_path)
    emit('已创建或更新本地模型配置。' if changed else '保留已有本地模型配置。')
    profile = root / 'harness-home/profiles/web/cordis.patch.yml'
    if not profile.exists():
        emit('自动初始化 Harness Web profile（不启动服务）…')
        checked_run([node, entry, '--profile', 'web', '--dump-default-config'], root, env, stdout=subprocess.DEVNULL)
    if not profile.exists():
        raise ValueError('Harness 未生成预期 Web profile；请查看上一步错误。')
    emit('构建并注册训练工具、品牌和工作台…')
    checked_run([setup_python, root / 'scripts/configure-harness.py'], root, env)
    return env


def doctor(root):
    root = Path(root).resolve()
    config_path = root / 'configs/local.json'
    config = json.loads(config_path.read_text()) if config_path.is_file() else {}
    executable = config.get('training_python') or sys.executable
    modules = module_probe(executable, root)
    models = {}
    for section in ['models', 'teachers']:
        for key, value in config.get(section, {}).items():
            path = Path(value['path']).expanduser()
            path = path if path.is_absolute() else root / path
            models[key] = {'registered': True, 'config_present': (path / 'config.json').is_file(), 'weights_present': any(path.glob('*.safetensors'))}
    profile = root / 'harness-home/profiles/web/cordis.patch.yml'
    installed = (root / 'harness-runtime/node_modules/@deepseek-ai/dsh/lib/bin.js').is_file()
    plugins = profile.is_file() and all(name in profile.read_text() for name in ['ai4ai-training', 'ai4ai-branding', 'ai4ai-workbench'])
    return {'platform': platform.system(), 'python': platform.python_version(), 'workspace_configured': config_path.is_file(), 'harness_installed': installed, 'plugins_registered': plugins, 'ui_configured': bool(config_path.is_file() and installed and plugins), 'training_python': str(executable), 'training_packages': modules, 'npu_smi_available': bool(shutil.which('npu-smi')), 'models': models, 'scope': 'Package/path detection only; actual training still requires device and method preflight.'}


def require_free_ports(ports):
    handles = []
    try:
        for port in ports:
            handle = socket.socket()
            handles.append(handle)
            handle.bind(('127.0.0.1', port))
    except OSError as error:
        raise ValueError(f'本机端口 {port} 已占用，未停止任何已有服务；请先检查该工作区是否已启动。') from error
    finally:
        for handle in handles:
            handle.close()
