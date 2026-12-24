# ros2node-kill

[English](README.md)

在 Linux 上通过 ROS 2 节点名停止本机进程的 Humble 命令行扩展。它通过 [ros2cli 官方扩展机制](https://github.com/ros2/ros2cli#add-new-verbs) 注册 `kill` 子命令，作为独立软件包安装。

```bash
ros2 node kill /my_node
ros2 node kill --all
ros2 node kill --all --dry-run
```

**SIGINT 发给进程。** 如果多个 ROS 2 节点共用一个进程，停止该进程会影响其中所有节点。可以先用 `--dry-run` 核对 PID。

## 安装

在 ROS 2 Dev Tools 仓库根目录运行以下命令。

```bash
source /opt/ros/humble/setup.bash
colcon build --base-paths tools --symlink-install --packages-select ros2node_kill
source install/setup.bash
ros2 node kill --help
```

## 在独立 ROS 域试用

选一个空闲的 ROS 域 ID，两个终端使用同一个值。下面的示例需要 `demo_nodes_cpp`。

终端 1：

```bash
source /opt/ros/humble/setup.bash
export ROS_LOCALHOST_ONLY=1 ROS_DOMAIN_ID=106
ros2 run demo_nodes_cpp talker --ros-args -r __node:=kill_demo
```

终端 2：

```bash
source install/setup.bash
export ROS_LOCALHOST_ONLY=1 ROS_DOMAIN_ID=106
ros2 node kill /kill_demo --dry-run
ros2 node kill /kill_demo
```

在 Bash 里输入 `ros2 node kill /kill_` 后按 Tab，可以补全**节点名**。它和 [`ros2 node info`](https://github.com/ros2/ros2cli/blob/humble/ros2node/ros2node/verb/info.py) 使用同一个节点名补全器。如果当前终端找不到命令或补全，重新加载 ROS 和工作区的 setup 文件。

对于 Gazebo Classic，可以用 `ros2 node kill /gazebo --dry-run` 核对它匹配到的 `gzserver` 进程。

## 进程匹配

| 命令 | 行为 |
| --- | --- |
| `ros2 node kill /name` | 给所有能确认的同名本机进程发送 `SIGINT`。共用 PID 时只发一次，并报告无法确认的节点。 |
| `ros2 node kill --all` | 对一次发现结果中匹配到的每个 PID 只发一次信号。列出无法确认的节点，匹配或发信号未完整完成时返回非零退出码。 |
| 加 `--dry-run` | 列出匹配到的 PID。这个选项只做查询。 |

工具会读取实时 ROS 图，核对当前用户的 Linux 进程，并通过 Linux PID 文件描述符发送信号。它能使用明确的节点重映射或 Gazebo Classic 的 `/gazebo` 映射。对于使用默认名字的节点，还可以用 [Fast DDS 2.6.12 的 GUID 格式](https://github.com/eProsima/Fast-DDS/blob/v2.6.12/src/cpp/rtps/common/GuidUtils.hpp) 辅助识别。匹配有歧义时会跳过。

命令成功表示信号已发送。进程何时退出取决于自身的信号处理，配置了自动重启的 launch 也可能重新拉起节点。要停止整套 launch，可以在启动它的终端按 Ctrl+C。

## 遇到同名节点怎么办？

两个独立进程可以注册同一个 ROS 2 完整节点名。`ros2 node kill /name` 会停止所有确认匹配该名称的本机进程。如果只想停其中一个，可以从 launch 日志或进程命令行确定它的 PID，用 `ps -fp <PID>` 核对，再执行 `kill -INT <PID>`。两个命令都用实际查到的 PID。

两个节点共用同一个 PID 时，发进程信号会一起影响它们。如果是容器中动态加载的组件，可以用 `ros2 component list` 查看组件 ID，再用 `ros2 component unload <容器名> <ID>` 单独卸载。 [ROS 2 组件文档](https://github.com/ros2/ros2_documentation/blob/humble/source/Tutorials/Intermediate/Composition.rst#unloading-components)

## 兼容性

- **已验证** — Linux、ROS 2 Humble、Python 3.10、Fast DDS 2.6.12。命令和目标进程需属于同一用户、同一 ROS 域，并在启动前设置 `ROS_LOCALHOST_ONLY=1`。
- **其他发行版** — Jazzy 和 Rolling 也提供 `ros2node.verb` 扩展点，目前只在 Humble 上完成了运行验证。现有 DDS 回退逻辑识别 Fast DDS 2.6.12，进程筛选也检查 `ROS_LOCALHOST_ONLY=1`。换发行版后，DDS 版本和发现配置都需要单独验证。 [Jazzy 扩展点](https://github.com/ros2/ros2cli/blob/jazzy/ros2node/setup.py) · [Rolling 扩展点](https://github.com/ros2/ros2cli/blob/rolling/ros2node/setup.py) · [ROS 2 发现机制变更](https://github.com/ros2/ros2/issues/1359)

已在隔离 ROS 域验证单节点发信号、Bash 补全、批量停止同名节点、预览、默认节点名、共用 PID 和跨域隔离。Gazebo Classic 的 PID 映射用预览模式验证过。

## 复跑同名节点测试

在仓库根目录构建并加载工作区后运行：

```bash
python3 tools/ros2node_kill/tests/smoke_same_name.py
```

测试在独立的本机 ROS 域里启动带独有前缀的临时节点，验证 PID 预览、同名进程一起退出、共用 PID 只发一次信号，以及无关节点继续运行。

## 相关项目

- [ROS 2 上游提案 #287](https://github.com/ros2/design/issues/287) 提出了 `ros2 node kill` 和 `--all` 两种用法。
- [ros-kill-all](https://github.com/iameijaz/ros-kill-all) 是独立的 ROS 2 进程清理工具，提供按节点名清理和批量清理。
- [ROS 2 管理节点生命周期](https://design.ros2.org/articles/node_lifecycle.html) 为生命周期节点定义了 shutdown 状态转换。

## 许可证

[Apache-2.0](../../LICENSE)
