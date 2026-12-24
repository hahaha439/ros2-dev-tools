"""Send SIGINT to live ROS 2 processes in the current local domain."""

from argparse import Namespace
from collections import Counter, defaultdict
from dataclasses import dataclass
import os
from pathlib import Path
import signal
import time

import rclpy
from ros2cli.node.direct import DirectNode
from ros2node.api import get_node_names, NodeNameCompleter
from ros2node.verb import VerbExtension


SHELL_EXECUTABLES = {'bash', 'dash', 'fish', 'sh', 'zsh'}
DISCOVERY_LIMIT = 5.0


@dataclass(frozen=True)
class Process:
    path: Path
    started: str
    executable: str
    remapped_name: str | None

    @property
    def pid(self):
        return int(self.path.name)


def remapped_name(argv):
    """Read global node-name and namespace remaps supplied as ROS arguments."""
    values = {'__node': set(), '__ns': set()}
    in_ros_args = False
    for arg, next_arg in zip(argv, argv[1:]):
        if arg in ('--ros-args', '--'):
            in_ros_args = arg == '--ros-args'
        if not in_ros_args or arg not in ('-r', '--remap'):
            continue
        key, sep, val = next_arg.partition(':=')
        if key == '__name':
            key = '__node'
        if sep and key in values:
            values[key].add(val)
    if len(values['__node']) != 1 or len(values['__ns']) > 1:
        return None
    namespace = next(iter(values['__ns']), '/').rstrip('/')
    return namespace + '/' + next(iter(values['__node']))


def start_time(proc):
    # Everything after the closing parenthesis starts at field 3 of /proc/PID/stat.
    return (proc / 'stat').read_text().rsplit(')', 1)[1].split()[19]


def local_processes(domain):
    owner = os.geteuid()
    own_pid = str(os.getpid())
    for proc in Path('/proc').iterdir():
        if not proc.name.isdecimal() or proc.name == own_pid:
            continue
        try:
            if proc.stat().st_uid != owner:
                continue
            started = start_time(proc)
            exe = Path(os.readlink(proc / 'exe')).name
            argv = (proc / 'cmdline').read_bytes().rstrip(b'\0').decode(
                errors='surrogateescape').split('\0')
            if exe in SHELL_EXECUTABLES or any(
                Path(arg).name == 'ros2' for arg in argv[:2]
            ):
                continue
            env = dict(item.split(b'=', 1) for item in
                       (proc / 'environ').read_bytes().split(b'\0') if b'=' in item)
            if env.get(b'ROS_LOCALHOST_ONLY') != b'1':
                continue
            if int(env.get(b'ROS_DOMAIN_ID') or b'0') != domain:
                continue
        except (OSError, ValueError, IndexError):
            continue

        name = '/gazebo' if exe.split('-', 1)[0] == 'gzserver' else remapped_name(argv)
        if name:
            try:
                if b'/librcl.so' not in (proc / 'maps').read_bytes():
                    continue
            except OSError:
                continue
        yield Process(proc, started, exe, name)


def graph_counts(graph):
    return Counter(
        node.full_name for node in get_node_names(node=graph, include_hidden_nodes=True)
        if not node.name.startswith('_ros2cli_')
    )


def discover(graph, target, expected):
    """Stop waiting when the target has settled, or the bulk snapshot is quiet."""
    deadline = time.monotonic() + DISCOVERY_LIMIT
    previous = Counter()
    quiet_since = time.monotonic()
    while True:
        rclpy.spin_once(graph.node, timeout_sec=0.08)
        current = graph_counts(graph)
        now = time.monotonic()
        if current != previous:
            previous = current
            quiet_since = now
        if now >= deadline:
            return current
        if target:
            if current[target] >= max(1, len(expected.get(target, ()))) and now - quiet_since >= 0.24:
                return current
        elif current and expected.keys() <= current.keys() and now - quiet_since >= 0.72:
            return current


def has_fastdds(path):
    try:
        libraries = (path / 'maps').read_bytes()
        return (b'/librcl.so' in libraries and b'/libfastrtps.so.2.6.12' in libraries
                and os.readlink(path / 'ns/pid') == os.readlink('/proc/self/ns/pid'))
    except OSError:
        return False


def fastdds_matches(graph, names, processes):
    """Resolve default names via verified local Fast DDS 2.6.12 endpoint metadata."""
    if not names or not has_fastdds(Path('/proc/self')):
        return {}
    own_gid = next(
        (bytes(endpoint.endpoint_gid)
         for endpoint in graph.get_publishers_info_by_topic('/parameter_events')
         if endpoint.node_name == graph.get_name()
         and endpoint.node_namespace == graph.get_namespace()),
        b'',
    )
    # Fast DDS 2.6.12 uses bytes 4–5 for the low 16 bits of the PID.
    # Validate the convention on our own writer before using a peer GID.
    if own_gid[4:6] != (os.getpid() & 0xffff).to_bytes(2, 'little'):
        return {}
    by_short_pid = defaultdict(list)
    for process in processes:
        by_short_pid[process.pid & 0xffff].append(process)
    matches = defaultdict(set)
    candidate_cache = {}
    topics = {'/parameter_events', '/rosout'}
    topics.update(topic for topic, _ in graph.get_topic_names_and_types())
    for topic in topics:
        endpoints = graph.get_publishers_info_by_topic(topic)
        endpoints += graph.get_subscriptions_info_by_topic(topic)
        for endpoint in endpoints:
            full_name = endpoint.node_namespace.rstrip('/') + '/' + endpoint.node_name
            gid = bytes(endpoint.endpoint_gid)
            if full_name not in names or gid[:4] != own_gid[:4]:
                continue
            short_pid = int.from_bytes(gid[4:6], 'little')
            if short_pid not in candidate_cache:
                candidate_cache[short_pid] = [
                    process for process in by_short_pid[short_pid] if has_fastdds(process.path)
                ]
            candidates = candidate_cache[short_pid]
            if len(candidates) == 1:
                matches[full_name].add(candidates[0])
    return matches


def send_interrupt(process):
    try:
        fd = os.pidfd_open(process.pid)
        try:
            if start_time(process.path) != process.started:
                return f'PID {process.pid} changed before signaling.'
            signal.pidfd_send_signal(fd, signal.SIGINT)
        finally:
            os.close(fd)
    except OSError as exc:
        return f'Could not signal PID {process.pid}: {exc}'


def report_targets(targets, dry_run):
    failed = False
    for process in sorted(targets, key=lambda item: item.pid):
        names_text = ', '.join(targets[process])
        description = f'PID {process.pid} ({process.executable}) for {names_text}'
        if dry_run:
            print(f'{description}; would send SIGINT')
            continue
        error = send_interrupt(process)
        if error:
            print(error)
            failed = True
        else:
            print(f'Sent SIGINT to {description}.')
    return failed


def remaining_entries(graph, name):
    deadline = time.monotonic() + 2.0
    while time.monotonic() < deadline:
        rclpy.spin_once(graph.node, timeout_sec=0.08)
        remaining = graph_counts(graph)[name]
        if remaining == 0:
            return 0
    return graph_counts(graph)[name]


class KillVerb(VerbExtension):
    """Send SIGINT to a node process or to verified processes in this local domain."""

    def add_arguments(self, parser, cli_name):
        targets = parser.add_mutually_exclusive_group(required=True)
        node_name = targets.add_argument(
            'node_name', nargs='?', help='Signal processes matching this fully qualified node name')
        node_name.completer = NodeNameCompleter()
        targets.add_argument('--all', action='store_true', help='Signal verified local node processes')
        parser.add_argument('--dry-run', action='store_true', help='Show the PIDs without signaling')

    def main(self, *, args):
        if args.node_name and not args.node_name.startswith('/'):
            return 'Use a fully qualified node name, e.g. /gazebo.'
        if os.environ.get('ROS_LOCALHOST_ONLY') != '1':
            return 'This command needs ROS_LOCALHOST_ONLY=1 to verify local node ownership.'
        domain = int(os.environ.get('ROS_DOMAIN_ID') or '0')

        processes = list(local_processes(domain))
        explicit = defaultdict(set)
        for process in processes:
            if process.remapped_name:
                explicit[process.remapped_name].add(process)

        with DirectNode(Namespace(spin_time=0.001)) as graph:
            counts = discover(graph, args.node_name, explicit)
            if args.node_name and not counts[args.node_name]:
                return f'Node {args.node_name} was not found in ROS domain {domain}.'
            names = {args.node_name} if args.node_name else set(counts)
            matches = {name: set(explicit[name]) for name in names}
            unresolved = {name for name, group in matches.items() if len(group) != counts[name]}
            endpoint_matches = fastdds_matches(graph, unresolved, processes)
            for name, group in endpoint_matches.items():
                matches[name].update(group)

            targets = defaultdict(list)
            missing = []
            check_disappearance = False
            for name in sorted(names):
                group = matches[name]
                if len(group) != counts[name]:
                    # Multiple graph entries can share a PID. Signal only PIDs
                    # verified by active endpoints if the full mapping is unclear.
                    if args.node_name and 0 < len(group) < counts[name] and endpoint_matches.get(name):
                        group = endpoint_matches[name]
                        check_disappearance = True
                    else:
                        missing.append(name)
                        continue
                for process in group:
                    targets[process].append(name)

            if missing:
                print('Could not match all PIDs for: ' + ', '.join(missing))
            if not targets:
                return f'No verified local node processes in ROS domain {domain}.'

            if args.node_name and counts[args.node_name] > 1:
                print(f'Found {counts[args.node_name]} graph entries for {args.node_name}; '
                      f'identified {len(targets)} local PID(s).')

            failed = report_targets(targets, args.dry_run)
            if check_disappearance and args.dry_run:
                return ('Some graph entries may share a process or be unresolved. '
                        'Only verified PIDs are shown.')
            if check_disappearance and not failed:
                remaining = remaining_entries(graph, args.node_name)
                if remaining:
                    return f'{remaining} graph entries still present for {args.node_name}.'
            return 1 if failed or missing else 0
