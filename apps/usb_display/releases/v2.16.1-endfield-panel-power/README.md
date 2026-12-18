# G32S107 USB 副屏 · THE HUB 2.16.1 Endfield

这一版把「测试图案」替换成副屏背光开关。Windows 控制台主窗口在前台时，按空格也能切换。息屏不停止投屏，亮屏恢复显示。控制台中央保留主题地图，投屏期间不再显示桌面预览。固件和 Windows 程序需配套。

1. 从 [artifacts](artifacts/) 下载 Windows 便携 ZIP 和带 SPL 的固件，用 [SHA256SUMS.txt](artifacts/SHA256SUMS.txt) 校验。
2. 按板卡原有流程烧录 [spl_with_zero.bin](artifacts/spl_with_zero.bin)。镜像使用 G32S107 EVB 的 NAND eFuse 792 MHz SPL；请确认与目标板的配置一致。
3. 完整解压 Windows ZIP，运行目录里的 G32Launcher.exe。程序自带 Python；设备连接需要 WinUSB，用副屏扩展模式还需已安装的虚拟显示驱动。全屏镜像走现有主屏。
4. 在主控制台点左侧第三张卡片，或者按空格键，切换副屏背光。

[windows](windows/) 是 Windows 程序源码和启动器；[firmware](firmware/) 是板端应用源码及离线测试；[sdk](sdk/) 是构建该应用所需的 SDK 适配补丁。应用来源：[DeathFlag/g32s10x-lab](https://github.com/DeathFlag/g32s10x-lab/tree/main/apps/usb_display)。

使用 im_s10 基线 112b62698fd97b705f2a4c84175feda29eb7b11d：将 firmware 的内容放入 SDK 的 code/usb_display/，在 SDK 根目录应用 sdk/im_s10-sdk-support.patch，并使用现有板卡配置或 code/usb_display/g32s107_evb_usb_display_defconfig。示例配置中的静态 IP 为文档保留地址，用到网络时请自行配置。RISC-V 工具链环境就绪后，在 SDK 根目录运行：

    python3 tools/imde/imde.py -D SDK_APP_DIR=code/usb_display configure --fresh
    python3 tools/imde/imde.py build

构建产物位于 build/artifacts/spl_with_zero.bin。需要加载示例配置时，先运行：

    python3 tools/imde/imde.py use-defconfig code/usb_display/g32s107_evb_usb_display_defconfig

此目录不包含完整的 S10 SDK。Windows 界面和板端固件均通过离线回归。
