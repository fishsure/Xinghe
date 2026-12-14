#!/usr/bin/env python3
"""One command to prepare and run the workspace; never starts model training."""
from pathlib import Path
import argparse
import json
import os
import signal
import subprocess
import sys
import time

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from ai4ai.onboarding import setup, doctor, require_free_ports


def show_status(report):
    print('\n环境检查：', flush=True)
    print('  界面与插件：' + ('已配置' if report['ui_configured'] else '尚未配置'), flush=True)
    missing = [name for name, ready in report['training_packages'].items() if not ready]
    print('  训练解释器：' + report['training_python'], flush=True)
    print('  训练依赖：' + ('缺少 ' + ', '.join(missing) if missing else '已检测到；仍需实际方法预检'), flush=True)
    absent = [key for key, value in report['models'].items() if not value['config_present'] or not value['weights_present']]
    print('  本地权重：' + ('待配置 ' + ', '.join(absent) if absent else '请在工作台核对注册模型'), flush=True)
    print('  昇腾设备：' + ('找到 npu-smi；实际空闲状态由预检确认' if report['npu_smi_available'] else '未找到 npu-smi；可先使用流程体验'), flush=True)


def serve(root, env, port):
    require_free_ports([3090, port])
    children = []
    interrupted = False
    def stop_requested(_signum, _frame):
        nonlocal interrupted
        interrupted = True
    old = {s: signal.signal(s, stop_requested) for s in [signal.SIGINT, signal.SIGTERM]}
    try:
        print(f'\n启动本工作区服务：控制端口 3090，Web http://127.0.0.1:{port}', flush=True)
        print('按 Ctrl+C 停止本入口启动的两个服务。不会启动模型训练。', flush=True)
        children.append(subprocess.Popen([sys.executable, str(root / 'scripts/control.py'), 'serve'], cwd=root, env=env, start_new_session=True))
        time.sleep(.3)
        if children[0].poll() is not None:
            raise RuntimeError('控制服务启动失败；未启动 Harness。')
        env = dict(env, HARNESS_PORT=str(port))
        children.append(subprocess.Popen(['bash', str(root / 'scripts/start-harness.sh')], cwd=root, env=env, start_new_session=True))
        while not interrupted:
            if any(child.poll() is not None for child in children):
                raise RuntimeError('一个服务已退出；正在关闭本入口启动的另一个服务。')
            time.sleep(.2)
    finally:
        for child in reversed(children):
            if child.poll() is None:
                try:
                    os.killpg(child.pid, signal.SIGINT)
                except ProcessLookupError:
                    pass  # Child exited between poll and signal.
        for child in reversed(children):
            try:
                child.wait(timeout=40)
            except subprocess.TimeoutExpired:
                print(f'服务 {child.pid} 仍在清理；未强制杀进程，请检查本工作区状态。', file=sys.stderr)
        for sig, previous in old.items():
            signal.signal(sig, previous)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--setup-only', action='store_true', help='只安装、初始化和检查，不启动服务')
    parser.add_argument('--check', action='store_true', help='只读环境检查，不安装或启动服务')
    parser.add_argument('--json', action='store_true', help='以 JSON 输出只读检查结果；需与 --check 一起使用')
    parser.add_argument('--no-download', action='store_true', help='不下载 Node、Harness 或 Python 设置依赖')
    parser.add_argument('--training-python', help='复用现有训练解释器，自动注册到本机配置')
    parser.add_argument('--model-path', help='注册 Qwen3-0.6B 模型所在目录')
    parser.add_argument('--teacher-path', help='注册 Qwen3-4B 教师所在目录')
    parser.add_argument('--port', type=int, default=3080, help='Harness Web 端口，默认 3080')
    args = parser.parse_args()
    if args.json and not args.check:
        parser.error('--json 需要与 --check 一起使用')
    if not 1024 <= args.port <= 65535 or args.port == 3090:
        parser.error('Web 端口需在 1024..65535 范围内，且不能为控制端口 3090')
    if args.check:
        report = doctor(ROOT)
        print(json.dumps(report, ensure_ascii=False, indent=2)) if args.json else show_status(report)
        return
    require_free_ports([3090, args.port])
    env = setup(ROOT, not args.no_download, args.training_python, args.model_path, args.teacher_path)
    show_status(doctor(ROOT))
    if args.setup_only:
        print('\n设置完成。运行 python3 scripts/quickstart.py 启动，打开左侧“流程体验”即可先看界面。', flush=True)
    else:
        serve(ROOT, env, args.port)


if __name__ == '__main__':
    try:
        main()
    except KeyboardInterrupt:
        print('\n已停止设置；可重新运行继续。', file=sys.stderr)
        raise SystemExit(130)
    except (ValueError, RuntimeError, OSError, subprocess.CalledProcessError) as error:
        print(f'\n启动未完成：{error}\n修正后可重复运行；已有配置和模型不会被自动清空。', file=sys.stderr)
        raise SystemExit(1)
