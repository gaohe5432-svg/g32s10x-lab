# THE HUB 编译时主题接口（API 1）

当前默认主题 `endfield`，主题版本 `1.0.0`；公共核心 `2.13`。一次构建只链接一个主题。`template` 是可编译、可触摸操作的开发起点，未启用毛玻璃和辉光管。电脑上的 Python 控制台外观不属于这套板端接口。2.13 的返回动画共享完整视频背景；主题仅绘制自己的展开/收拢覆盖层，不能用毛玻璃缩略图替代露出的投屏画面。

## 常用操作

以下命令在 Windows 的 `_usbdisp` 项目目录执行：

```powershell
# 查看主题，星号表示源码中的默认选择
python firmware_hub_v2/tools/theme.py --list

# 从简洁模板建立自己的主题；不复制公共核心，也不改变默认主题
python firmware_hub_v2/tools/theme.py --new my_theme

# 或从终末地主题开始改造，复用已有组件
python firmware_hub_v2/tools/theme.py --new my_theme --from endfield

# 改默认选择；也可以直接编辑 source/app/usb_display/theme_config.json
python firmware_hub_v2/tools/theme.py --select my_theme

# 构建时临时指定，不修改默认选择
python firmware_hub_v2/tools/sync_build.py --theme my_theme

# 不指定 --theme，就使用 theme_config.json
python firmware_hub_v2/tools/sync_build.py
```

`--new` 的两种示例二选一；同名目录存在时会拒绝覆盖。构建需要当前进程的 `HUB_SSH_PASSWORD` 环境变量，地址沿用 `127.0.0.1:2222`。可在 PowerShell 用下面的方式输入密码，工具不会将它写入文件：

```powershell
$env:HUB_SSH_PASSWORD = [Net.NetworkCredential]::new('', (Read-Host '虚拟机密码' -AsSecureString)).Password
```

输出分别位于 `firmware_hub_v2/artifacts/<主题ID>/`。烧录该目录的 **`spl_with_zero.bin` 到 0x0**；`build-info.json` 包含主题/核心版本、输入文件与固件校验值、堆容量，`build.log` 是该主题最近一次构建日志。每个主题只保留最新构建，不按每次编译建立新目录。构建失败时不会发布新固件；切换主题会重新配置 CMake。

直接在 VM 的 SDK 根目录构建也可以使用 `tools/imde/bin/imde -D HUB_THEME=endfield configure` 后再构建。CMake 的显式覆盖会保存在构建缓存；用 `-D HUB_THEME=` 清空覆盖后才重新读取源码默认值。Windows 构建工具每次都明确传入已解析的主题，因此不会误用上一次的选择。

## 文件职责

| 位置 | 职责 |
| --- | --- |
| `../hub_ui.c` / `../hub_ui.h` | 对投屏适配层保持稳定的界面接口与状态结构 |
| `core/hub_state.c` | 旋转、手势归属、拖动、动作、亮度/音量滑条、动画进度 |
| `core/hub_draw.c/.h` | RGB565、裁切、透明度、基本图形与文字 |
| `core/hub_version.h` | 公共核心版本的唯一源头 |
| `themes/<ID>/theme.json` | ID、名称、版本、接口版本、源文件与可选组件清单 |
| `themes/<ID>/layout.c` | 布局与命中区域，绘制和触摸共同使用 |
| `themes/<ID>/theme.c` | 页面、设置菜单、视觉动画及主题能力声明 |
| `themes/<ID>/hub_theme_ball.h` | 悬浮球配色/图案，在像素格式适配器内联，避免逐像素虚函数调用 |
| `widgets/hub_glass.*` | 可选的毛玻璃计算与缓存贴图；颜色/遮罩由主题传入 |
| `widgets/hub_nixie.*` / `widgets/nixie/` | 可选的辉光时钟与预烘焙图集 |
| `theme_build.cmake` | 明确枚举当前主题的源文件；未选主题不链接 |

主题图片等专用素材放在自己的 `assets/` 子目录，由该主题的源文件引用；新 `.c` 文件必须加入 `theme.json` 的 `sources`。相对路径允许子目录，禁止越出主题目录。需要扩展专用控件时可先放在主题内，真正通用后再提取到 `widgets`。

`widgets` 当前支持 `glass` 和 `nixie`，按需列出。例如 `[]` 不编译这两个模块，`["glass", "nixie"]` 则编译它们。新增通用组件时同步扩展 CMake 与 `theme_manifest.py` 的组件清单。公共中文字符子集由 `tools/build_font.py` 扫描各主题中文字面量生成；字体是共享资源，加入新中文文字后需要重新生成。辉光管图集生成器仍是 `tools/build_nixie.py`。

## 实现主题的约束

- 实现 `hub_theme.h` 的布局、按钮、绘制、背景生成接口和 `hub_theme` 常量；模板已提供完整例子。主题 ID/版本取生成头文件的宏，不在多处手写。
- `hub_theme.transition_ms` 为非零且不超过 1000ms；动画进度与手势屏蔽由核心统一处理，主题可以选择不同的视觉呈现。
- 按钮最多 16 个，返回公共的 `HUB_*` 动作。主题负责尺寸与位置，核心负责触摸、拖动和发出动作。不要在绘制函数里直接发 USB 命令或改变全局交互状态。
- 显示缓冲、JPEG 接收、DPU 提交和回收都由公共适配层管理。主题只绘制给定的原生方向 RGB565 缓冲；使用公共画布处理旋转、裁切与透明度。
- 悬浮球目前共用半径 25、边距 29 的触摸与恢复区域。可独立改图案、颜色，改变尺寸则需同时审查核心命中和适配层恢复区域，不能只扩大绘图。
- `home_glass` / `settings_glass` 控制公共层是否分配相应缓存；未启用时应返回背景生成失败，并自行绘制普通背景。模板就是这种路径。启用毛玻璃时保留 5Hz 更新、拖动时延后重建和缓存生命周期。
- 当前毛玻璃控件面向 480×854 屏，设置卡片不超过 558×508，切角不超过 14。主题修改卡片尺寸时运行相关边界测试；不适用的布局可以选择普通材质。
- 主题不需要自行处理电脑校时、02:00 校对、音量通信、性能统计或投屏模式，这些仍然共享。

## 验证与版本保存

在 VM 的 SDK 根目录执行：

```sh
# 完整回归：终末地、模板、硬件模拟、显示切换及 CMake 主题选择
PYTHONDONTWRITEBYTECODE=1 ASAN_OPTIONS=handle_segv=0 python3 app/usb_display/hub_tests/run_firmware_tests.py

# 新主题的通用布局、滑条、四方向、边界及隐藏页回归
PYTHONDONTWRITEBYTECODE=1 ASAN_OPTIONS=handle_segv=0 python3 app/usb_display/hub_tests/run_firmware_tests.py --theme my_theme
```

终末地带 `--previews` 生成离线预览后，Windows 运行 `tools/collect_previews.py` 和 `tools/verify_visuals.py`。后者对照获批 v2.11 的四张 PNG、两段 GIF 每一帧和时长；默认不自动更新基线。新主题若有特殊手势、缓存或材质，还应增加对应专项测试。

`firmware_hub_v2` 现为独立的本地 Git 仓库。`endfield-v2.11` 标签保留重构前源码，定版完整固件继续保存在 `../backups/endfield-v2.11-frozen.zip`。核心版本与各主题 `theme.json` 的版本分开维护；修改核心后重新构建/回归需要发布的主题。构建产物、日志和临时缓存不纳入 Git；确认正式发布时保留带校验值的固件包。

外部依据：[CMake target_sources](https://cmake.org/cmake/help/v3.28/command/target_sources.html)、[CMake JSON 读取](https://cmake.org/cmake/help/v3.28/command/string.html#json)。
