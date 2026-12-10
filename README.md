# Xiaoyu CCT

在 Home Assistant 中调整小鱼 Matter 控制器的渐变时间。常规开关、亮度和色温由 Home Assistant 的 Matter 集成控制。

| 控制器 | Xiaoyu CCT 提供的设置 |
| --- | --- |
| C6-R1 Lite | 按控制器调整缓亮、缓灭、亮度渐变和色温渐变 |
| YD-RP2040 + W5500 | 八组双色温灯各自调整亮度渐变和色温渐变，共 16 个设置 |

设置范围为 0–5 秒，输入步长为 0.1 秒，设为 0 秒时对应变化立即执行。RP2040 固件 0.1.1 起，默认亮度渐变为 0.5 秒、色温渐变为 1 秒，并在设备上保存每组灯的设置。绝对亮度或色温命令的时间为 0 时，固件使用该组灯保存的默认时间。带非零时间的命令沿用原生 Matter 处理。RP2040 的缓亮和缓灭在 Matter 设备页的「配置」中调整，对应标准 Level Control 的 `OnTransitionTime` 和 `OffTransitionTime`。

## 安装

1. 将带小鱼 CCT Cluster 的 R1 主控或已更新固件的 RP2040 Matter ETH 添加到 Home Assistant 的 Matter 集成，确认 Matter 灯实体可以控制。
2. 确认 Matter Server 已加载小鱼 CCT Cluster。首次安装或更换后端时，按下方步骤配置服务端。
3. 在 Home Assistant 2026.11 或更新版本，打开 **设置 → 市场 → 通过链接添加**。旧版 Home Assistant 也可在 **HACS → 自定义仓库** 选择集成类型。仓库地址为 `https://github.com/xiaoyukeji888/xiaoyu-cct`。安装 **Xiaoyu CCT** 后重启 Home Assistant。
4. 新设备在 **设置 → 设备与服务 → 添加集成 → Xiaoyu CCT** 里按序列号选择。已有条目可直接沿用。

也可以把 `custom_components/xiaoyu_cct` 复制到 Home Assistant 配置目录的 `custom_components/`，然后重启 Home Assistant。

### Matter Server 首次配置

现有服务端扩展适配 Matter Server 应用 **9.3.0** 的 JavaScript 后端 **1.5.5**。市场安装 Python 集成。首次安装需要在 Matter Server 所在的应用中加载扩展。已有 R1 安装可更新这两个服务端文件来增加对 RP2040 的支持。

HAOS 可从 [GitHub 发行页](https://github.com/xiaoyukeji888/xiaoyu-cct/releases/latest) 下载 **Source code (zip)**，上传到 HA 的 `/share` 并解压。进入解压后的仓库目录，在 HA Terminal 执行 `bash install.sh`。脚本会校验文件、备份原配置、配置 Matter Server 并安装同版本的 HA 集成。安装会短暂重启 Matter Server 和 Home Assistant Core。

也可以手动配置服务端。

1. 将发行版源码中 `matter-server` 目录下的两个 `.mjs` 文件放在 Matter Server 进程可读的同一目录。
2. 在 Matter Server 已有的 `NODE_OPTIONS` 末尾追加 `--import=/config/register-cct-v1.5.5.mjs`。示例以进程内 `/config` 为安装目录，请按实际路径填写，并保留 LD2402 等已有预加载项。
3. 重启 Matter Server，确认本次启动日志出现 `Xiaoyu CCT cluster registered`。对节点执行 **Interview**。R1 的端点 1 在集群 `0x115FFC02` 中应能读取属性 0–3。RP2040 的端点 1–8 应各自能读取属性 2–3，且 Basic Information 中应有产品名 `Xiaoyu RP2040 Matter ETH` 和设备序列号。

如果此前已手动配置过 Xiaoyu CCT 扩展，在原目录覆盖两个 `.mjs` 文件，沿用原有小鱼扩展的 `--import` 路径。

## 排查设备重试

- Matter 灯不可用时，先恢复控制器在 Matter 集成中的连接。
- Matter 灯能控制而渐变设置不可用时，查看服务端注册日志和 Interview 后的 `0x115FFC02` 属性。Matter Server 更换版本后重新核对扩展兼容性。
- 同一个 Matter fabric 内重新配对造成节点号变化时，在 **添加集成 → Xiaoyu CCT** 再选该控制器的原序列号。集成会尝试更新原条目的节点号。
