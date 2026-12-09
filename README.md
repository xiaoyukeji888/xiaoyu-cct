# Xiaoyu CCT

在 Home Assistant 中为支持小鱼调光扩展的 C6-R1 Lite 调整缓亮、缓灭、亮度渐变和色温渐变时间。四项参数的范围都是 0–5 秒，设为 0 时直接切换。常规开关、亮度和色温由 Home Assistant 的 Matter 集成控制。

## 安装

1. 将带小鱼 CCT Cluster 的 R1 主控添加到 Home Assistant 的 Matter 集成，确认原来的 Matter 灯实体可以控制。
2. 确认 Matter Server 已加载小鱼 CCT Cluster。首次安装或更换后端时，按下方步骤配置服务端。
3. 在 Home Assistant 2026.11 或更新版本，打开 **设置 → 市场 → 通过链接添加**，输入 `https://github.com/xiaoyukeji888/xiaoyu-cct`。如果系统提示，先连接 GitHub。安装 **Xiaoyu CCT** 并按市场提示重启 Home Assistant。
4. 新设备在 **设置 → 设备与服务 → 添加集成 → Xiaoyu CCT** 里按序列号选择。已有条目可直接沿用。

也可以把 `custom_components/xiaoyu_cct` 复制到 Home Assistant 配置目录的 `custom_components/`，然后重启 Home Assistant。

### Matter Server 首次配置

现有服务端扩展适配 Matter Server 应用 **9.3.0** 的 JavaScript 后端 **1.5.5**。市场只安装 Python 集成。首次安装需要在 Matter Server 所在的应用中加载扩展。

1. 将 [matter-server](matter-server) 中的两个 `.mjs` 文件放在 Matter Server 进程可读的同一目录。
2. 在 Matter Server 已有的 `NODE_OPTIONS` 末尾追加 `--import=/config/register-cct-v1.5.5.mjs`。示例以进程内 `/config` 为安装目录，请按实际路径填写，并保留 LD2402 等已有预加载项。
3. 重启 Matter Server，确认本次启动日志出现 `Xiaoyu CCT cluster registered`。对 R1 节点执行 **Interview**，确认端点 1 的 `0x115FFC02` 中可读取属性 0–3。

## 排查设备重试

- Matter 灯也不可用时，先恢复 R1 在 Matter 集成中的连接。
- Matter 灯能控制而四个调光参数不可用时，查看服务端注册日志和 Interview 后的 `0x115FFC02` 属性。Matter Server 更换版本后重新核对扩展兼容性。
- 同一个 Matter fabric 内重新配对造成节点号变化时，在 **添加集成 → Xiaoyu CCT** 再选该控制器的原序列号。集成会尝试更新原条目的节点号。
