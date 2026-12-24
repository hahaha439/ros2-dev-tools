# ros2node-kill

[简体中文](README.zh-CN.md)

A local process-control extension for ROS 2 Humble on Linux. It registers the `kill` verb through the [official ros2cli extension mechanism](https://github.com/ros2/ros2cli#add-new-verbs). The extension is installed separately from the ROS 2 distribution.

```bash
ros2 node kill /my_node
ros2 node kill --all
ros2 node kill --all --dry-run
```

**SIGINT goes to a process.** Stopping a process that hosts several ROS 2 nodes affects all of them. Use `--dry-run` to inspect the target PIDs first.

## Install

Run these commands from the root of the ROS 2 Dev Tools repository.

```bash
source /opt/ros/humble/setup.bash
colcon build --base-paths tools --symlink-install --packages-select ros2node_kill
source install/setup.bash
ros2 node kill --help
```

## Try it in an isolated domain

Choose an unused ROS domain ID and use the same value in both terminals. The example requires `demo_nodes_cpp`.

Terminal 1:

```bash
source /opt/ros/humble/setup.bash
export ROS_LOCALHOST_ONLY=1 ROS_DOMAIN_ID=106
ros2 run demo_nodes_cpp talker --ros-args -r __node:=kill_demo
```

Terminal 2:

```bash
source install/setup.bash
export ROS_LOCALHOST_ONLY=1 ROS_DOMAIN_ID=106
ros2 node kill /kill_demo --dry-run
ros2 node kill /kill_demo
```

In Bash, type `ros2 node kill /kill_` and press Tab to complete the **node name**. The verb uses the same node-name completer as [`ros2 node info`](https://github.com/ros2/ros2cli/blob/humble/ros2node/ros2node/verb/info.py). Source the ROS and workspace setup files in the current shell if ROS completion or the verb is missing.

For Gazebo Classic, use `ros2 node kill /gazebo --dry-run` to inspect the mapping to `gzserver`.

## Process matching

| Command | Behavior |
| --- | --- |
| `ros2 node kill /name` | Sends `SIGINT` to every verified local process hosting that exact graph name. Shared processes receive one signal. Reports unresolved entries. |
| `ros2 node kill --all` | Takes one discovery snapshot, signals each matched PID once, and reports unresolved targets. Returns a nonzero exit status when matching or signaling is incomplete. |
| Add `--dry-run` | Reports matching PIDs without sending a signal. |

The command combines live ROS graph data with same-user Linux process checks and sends the signal through a Linux PID file descriptor. It can resolve explicit node remaps and the Gazebo Classic `/gazebo` process. For default node names, it also has a version-specific fallback that uses the [Fast DDS 2.6.12 GUID layout](https://github.com/eProsima/Fast-DDS/blob/v2.6.12/src/cpp/rtps/common/GuidUtils.hpp). It skips ambiguous matches.

A successful result confirms signal delivery. The target process determines when it exits, and a launch supervisor configured to respawn it may start it again. To stop a whole launch, press Ctrl+C in the terminal that owns that launch.

## Duplicate node names

Two processes can register the same fully qualified ROS 2 node name. `ros2 node kill /name` stops all verified processes for that name. To stop just one of them, use the launch log or the process command line to identify its PID, inspect it with `ps -fp <PID>`, then send `kill -INT <PID>`. Substitute the PID you verified in both commands.

If both nodes share a PID, a process signal affects both. For a component loaded into a managed container, `ros2 component list` and `ros2 component unload <container> <ID>` can select a component by its load ID. [ROS 2 composition tutorial](https://github.com/ros2/ros2_documentation/blob/humble/source/Tutorials/Intermediate/Composition.rst#unloading-components)

## Compatibility

- **Verified** — ROS 2 Humble on Linux, Python 3.10, Fast DDS 2.6.12. The CLI and target must run under the same OS user and ROS domain with `ROS_LOCALHOST_ONLY=1` set before startup.
- **Other distributions** — Jazzy and Rolling still expose the `ros2node.verb` extension point. Runtime behavior has been tested only on Humble. The current DDS fallback recognizes Fast DDS 2.6.12, and the process filter checks `ROS_LOCALHOST_ONLY=1`. Test those paths before using the extension on a distribution with a different DDS version or discovery configuration. [Jazzy entry points](https://github.com/ros2/ros2cli/blob/jazzy/ros2node/setup.py) · [Rolling entry points](https://github.com/ros2/ros2cli/blob/rolling/ros2node/setup.py) · [ROS 2 discovery changes](https://github.com/ros2/ros2/issues/1359)

Isolated tests covered single-node signaling, Bash completion, stopping all exact-name matches, dry runs, default node names, multiple nodes per PID and separation between ROS domains. The Gazebo Classic mapping was verified with a dry run.

## Reproduce the same-name test

From the repository root after building and sourcing the workspace:

```bash
python3 tools/ros2node_kill/tests/smoke_same_name.py
```

The test starts temporary processes with unique names in separate, local-only ROS domains. It checks the PID preview, stopping two same-name processes, signaling a shared process once, and leaving unrelated nodes running.

## Related work

- [ROS 2 design issue #287](https://github.com/ros2/design/issues/287) proposes both `ros2 node kill` command forms.
- [ros-kill-all](https://github.com/iameijaz/ros-kill-all) is a standalone ROS 2 process cleanup tool with bulk and single-node modes.
- [Managed-node lifecycle](https://design.ros2.org/articles/node_lifecycle.html) defines a shutdown transition for lifecycle-managed nodes.

## License

[Apache-2.0](../../LICENSE)
