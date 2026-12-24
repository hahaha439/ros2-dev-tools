"""Exercise named stops with temporary local ROS 2 processes."""
import os
from pathlib import Path
import signal
import subprocess
import sys
import tempfile
import time
import uuid


WORKER = """
from pathlib import Path
import sys

import rclpy
from rclpy.executors import ExternalShutdownException, SingleThreadedExecutor

name, count, ready = sys.argv[1:4]
rclpy.init(args=sys.argv[4:])
nodes = [rclpy.create_node(name) for _ in range(int(count))]
executor = SingleThreadedExecutor()
for node in nodes:
    executor.add_node(node)
Path(ready).touch()
try:
    executor.spin()
except (KeyboardInterrupt, ExternalShutdownException):
    pass
finally:
    executor.shutdown()
    for node in nodes:
        node.destroy_node()
    rclpy.try_shutdown()
"""


def spawn(processes, work, env, name, count=1, remap=False):
    ready = work / f'ready-{len(processes)}'
    args = [sys.executable, '-c', WORKER, name, str(count), str(ready)]
    if remap:
        args.extend(['--ros-args', '-r', f'__node:={name}'])
    process = subprocess.Popen(args, env=env)
    processes.append(process)
    deadline = time.monotonic() + 6.0
    while not ready.exists():
        if process.poll() is not None or time.monotonic() >= deadline:
            raise RuntimeError(f'Test process {name} failed to start')
        time.sleep(0.02)
    return process


def stop(env, name, *args):
    result = subprocess.run(
        ['ros2', 'node', 'kill', '/' + name, *args],
        env=env, text=True, capture_output=True, timeout=12,
    )
    print(result.stdout, end='')
    if result.returncode:
        raise RuntimeError(result.stderr or result.stdout)
    return result.stdout


def remove_workers(processes):
    for process in processes:
        if process.poll() is None:
            process.send_signal(signal.SIGINT)
    for process in processes:
        try:
            process.wait(timeout=3)
        except subprocess.TimeoutExpired:
            process.terminate()
            process.wait(timeout=3)


def main():
    prefix = f'kill_smoke_{uuid.uuid4().hex[:8]}'
    duplicate = prefix + '_duplicate'
    shared = prefix + '_shared'
    env = dict(os.environ, ROS_LOCALHOST_ONLY='1', ROS_DOMAIN_ID='120')
    processes = []
    with tempfile.TemporaryDirectory(prefix='ros2node-kill-') as directory:
        work = Path(directory)
        env['ROS_LOG_DIR'] = str(work / 'log')
        try:
            first = spawn(processes, work, env, duplicate, remap=True)
            second = spawn(processes, work, env, duplicate, remap=True)
            unrelated = spawn(processes, work, env, prefix + '_other', remap=True)
            other_domain = spawn(
                processes, work, dict(env, ROS_DOMAIN_ID='121'), duplicate, remap=True,
            )

            preview = stop(env, duplicate, '--dry-run')
            assert preview.count('would send SIGINT') == 2, preview
            assert all(f'PID {process.pid} (' in preview for process in (first, second)), preview
            assert all(process.poll() is None for process in processes)

            stop(env, duplicate)
            assert all(process.wait(timeout=5) == 0 for process in (first, second))

            container = spawn(processes, work, env, shared, count=2)
            result = stop(env, shared)
            assert result.count('Sent SIGINT') == 1 and f'PID {container.pid} (' in result
            assert container.wait(timeout=5) == 0
            assert unrelated.poll() is None and other_domain.poll() is None
        finally:
            remove_workers(processes)
    print('Passed: dry run, duplicate names, shared PID, and isolation.')


if __name__ == '__main__':
    main()
