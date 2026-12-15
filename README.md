# AIUniBOX-E11 刷飞牛 fnOS：全记录

> 把中国联通 AIUniBOX-E11（RK3566 / 2GB / 32GB eMMC）刷成飞牛 fnOS，
> 并把**内屏、WiFi、音频、实体音量键、eMMC 分区、NPU、自带摄像头、水平云台**
> 全部打通的全过程。
>
> 摄像头细节与还原方法 → **[CAMERA.md](CAMERA.md)**

```
┌──────────────────────────────────────────────────────────────────┐
│  成果                                                            │
├──────────────────────────────────────────────────────────────────┤
│  内屏 720×1280    ✅ 点亮并固化（开机自动，方向正确）             │
│  WiFi RTL8822ES   ✅ 官方驱动移植到 6.18，开机自动连              │
│  音频 ACM8623     ✅ 手写驱动（公开渠道没有），内置喇叭出声       │
│  实体音量键        ✅ ADC 按键 → ALSA，±3dB/次，麦克风键静音      │
│  eMMC 分区        ✅ 系统 10G + 18.7G 存储空间给应用/Docker       │
│  NPU              ✅ rknpu 0.9.8，200~600MHz，实测真推理 600MHz   │
│  自带摄像头        ✅ GC2083 点亮，1080p RAW10 采集 30fps          │
│  PDM 麦克风        ✅ 补上 pdm 节点，录音正常（有环境声）          │
│  水平云台          ✅ ONVIF + TMI8150B，EasyNVR 网页左右转        │
│  实体按键扩展      ✅ 接听键拍照 / 电源键双击关机                  │
│  控制面板（fpk）    ✅ fnOS 应用：音乐/摄像头/云台/录像/按键         │
│  Type-C 主机模式   ✅ 接 U 盘/OTG，USB 2.0 480Mbps，实测 34MB/s      │
│  USB3.0 硬盘兼容   ✅ 0bda:9220 改 BOT，解决 0 B / UAS 复位反复        │
└──────────────────────────────────────────────────────────────────┘
```

---

## 这个仓库是什么

不是教程，是**踩坑记录 + 可复现的产物**。每一条结论背后都有具体的失败原因和验证方法，
所有脚本都带自检，失败会明确告诉你错在哪。

如果你也有这台机器，或者正在做类似的事（RK3566 + 魔改 DTB + 飞牛/其他 NAS 系统），
这里的坑应该能省你几天时间。

---

## 硬件

| 项 | 值 |
|---|---|
| SoC | Rockchip RK3566（4×Cortex-A55） |
| 内存 | 2GB LPDDR4 |
| 存储 | 32GB eMMC（实际可用 29.88 GiB） |
| 内屏 | 720×1280 MIPI DSI（竖屏） |
| WiFi | Realtek RTL8822ES（SDIO `024C:A822`） |
| 功放 | ACME ACM8623（2×14W，I2C3 `0x0c`，音频走 I2S1） |
| 摄像头 | GC2083（主，I2C2 `0x37`，**已点亮**）+ SC2336（副，`0x30`，未验证） |
| 触摸 | Goodix GT1X（I2C `0x14`）—— 未验证 |

系统：飞牛 fnOS 1.2.1011，内核 `6.18.18.c1202-trim`（aarch64）。

---

## 快速上手

### ⭐ 从零到可用：完整步骤

全新机器从头到尾一共 8 步。**每步都给了预期结果**，对不上就别往下走。

#### 第 1 步：下载

从 [Releases](https://github.com/yuanyiHY/AIUniBOX-E11-fnos/releases/tag/v1.0) 下载：

- `fnos_from_32mb_e11p16.img.gz`（1.82 GB）
- `fnos_gpt_0_33_p16.bin`（17 KB）
- 仓库里的 `images/cx3566z_boot_0x40_to_32mb.bin`（32 MB）

```sh
gunzip fnos_from_32mb_e11p16.img.gz     # → 3.59 GB
```

#### 第 2 步：刷机

RKDevTool，**三行全勾**，每行勾「强制按地址写」：

| 存储 | 地址 | 文件 |
|---|---|---|
| EMMC | `0x00000000` | `fnos_gpt_0_33_p16.bin` |
| EMMC | `0x00000040` | `cx3566z_boot_0x40_to_32mb.bin` |
| EMMC | `0x00010000` | `fnos_from_32mb_e11p16.img` |

进 Loader：断电 → 按住「电源 + 音量+」→ 插 Type-C → 插 12V → 5 秒松手。

**预期**：RKDevTool 三行都显示「下载成功」，断电重启。

#### 第 3 步：首次开机

浏览器打开 `http://<设备IP>:5666`，走飞牛初始化向导（设管理员账号、设备名）。

**预期**：能看到飞牛桌面，SSH 能连上。

> 这时候**屏幕还不亮**（面板驱动在 rootfs 里，第 5 步才装），用 HDMI 或网口操作。

#### 第 4 步：开 SSH + 传补丁包

飞牛界面 → 设置 → SSH → 启用。然后：

```sh
scp patches/*.tar.gz admin@<设备IP>:/tmp/
ssh admin@<设备IP>
```

**预期**：`ls /tmp/*.tar.gz` 看到三个文件。

#### 第 5 步：装内屏补丁

```sh
cd /tmp && tar xzf e11-panel-patch.tar.gz && cd e11-panel-patch
sudo ./install.sh --no-boot    # ⚠️ 必须 --no-boot，否则会覆盖 DTB
sudo reboot
```

**预期**（重启后）：

```sh
cat /sys/class/drm/card0-DSI-1/status      # connected
cat /sys/class/graphics/fbcon/rotate       # 3
dmesg | grep 'nobody cared'               # 无输出
```

屏幕亮了，方向正确。**这一步之后才有屏幕可用**。

#### 第 6 步：装 WiFi 补丁

```sh
cd /tmp && tar xzf e11-wifi-patch.tar.gz && cd e11-wifi-patch
sudo ./install.sh
```

**预期**：

```sh
lsmod | grep 88x2es                      # 有
ip -br addr show wlan0                   # 有 wlan0
sudo nmcli device wifi connect '<SSID>' password '<密码>' ifname wlan0
```

#### 第 7 步：装音频补丁

```sh
cd /tmp && tar xzf e11-audio-patch.tar.gz && cd e11-audio-patch
sudo ./install.sh
sudo ./verify.sh                          # 12 项检查
```

**预期**：

```
✓ rockchip,i2s1-sound = card N
✓ Playback Volume Left/Right 可用  (128 = -40 dB)
✓ 按键输入设备: /dev/input/eventN
✓ e11-volkeys.service  active=active enabled=enabled
通过 12 项，失败 0 项
```

⚠️ **如果提示「DTB 缺 /sound、/adc-keys」**，说明 DTB 没生效——
回去确认第 2 步刷的是 `fnos_from_32mb_e11p16.img` 而不是 p15。

试音：`aplay -D hw:<card号>,0 -f S16_LE -r 48000 -c 2 your.wav`

#### 第 8 步（可选）：缩分区拿存储空间

装完是**旧分区布局**——p2 占满整盘，25G 是 btrfs slack，
fnOS 界面里看不到可用空间，**应用中心和 Docker 用不了**。

想要存储空间就做这步（**唯一有风险的操作**，详见
[`docs/01-刷机与系统/存储空间与eMMC分区.md`](docs/01-刷机与系统/存储空间与eMMC分区.md)）：

```sh
# 1. 缩 btrfs（在线，会自己校验用量够不够）
sudo btrfs filesystem resize 10G /

# 2. 缩分区（parted 缩不动在用的分区，要用 sfdisk）
sudo sfdisk -d /dev/mmcblk0 > /tmp/gpt_orig.txt
#    把 p2 的 size= 改成 21102592（= 10304 MiB）
sudo sfdisk --no-reread --force /dev/mmcblk0 < /tmp/gpt_new.txt

# 3. 重启（内核挂载时不重读分区表）
sudo reboot
```

**预期**（重启后）：

```sh
parted -s /dev/mmcblk0 unit MiB print free
#   2  428MiB → 10732MiB  10304MiB  btrfs
#      10732MiB → 29880MiB  19148MiB  Free Space   ← 18.7 GiB
```

然后飞牛界面 → 设置 → 存储空间 → 创建 → 选系统盘 → **Basic** → 确认格式化。

**预期**：

```sh
df -h /vol1                # 19G
docker info | grep 'Root Dir'   # /vol1/docker
```

---

### 刷机（全新机器）

**先解压** `fnos_from_32mb_e11p16.img.gz`（1.82 GB → 3.59 GB）：

```sh
gunzip fnos_from_32mb_e11p16.img.gz
```

RKDevTool，**每行都要勾「强制按地址写」**：

| 地址 | 文件 |
|---|---|
| `0x00000000` | `images/fnos_gpt_0_33_p16.bin` |
| `0x00000040` | `images/cx3566z_boot_0x40_to_32mb.bin` |
| `0x00010000` | `fnos_from_32mb_e11p16.img` |

进 Loader：断电 → 按住「电源 + 音量+」→ 插 Type-C → 插 12V → 5 秒松手。

> **`fnos_from_32mb_e11p16.img` = 原版 fnOS 基础镜像 + 我们的 p16 boot**。
> 装完开机就是飞牛系统，DTB 里音频/音量键节点已经在了。
> **不含任何用户数据**（主机名、WiFi 密码、账号都是首次开机时你自己设）。
>
> ⚠️ 装完是**旧分区布局**（p2 占满整盘，25G 是 btrfs slack）。
> 想要存储空间给应用/Docker，按
> [`docs/01-刷机与系统/存储空间与eMMC分区.md`](docs/01-刷机与系统/存储空间与eMMC分区.md) 缩分区。

### 已经有 fnOS 的机器（只换 boot）

只刷一个文件：

| 地址 | 文件 |
|---|---|
| `0x00010000` | `boot_part_e11p16.img` |

**只勾这一行**，其余不勾。然后装三个补丁包。

### boot 镜像（GitHub Releases）

| 文件 | 用途 |
|---|---|
| `fnos_from_32mb_e11p16.img.gz` | ⭐ **全新机器装系统**（原版 fnOS + p16 boot） |
| `boot_part_e11p16.img` | 已有 fnOS 的机器换 boot（内屏+音频+按键 DTB） |
| `boot_part_e11p15.img` | 只要内屏（无音频/按键 DTB 节点） |
| `boot_part_e11p5.img` | 救砖底板（无面板节点，HDMI 一定正常） |

### 补丁包（SSH 装，不用刷机）

```sh
tar xzf patches/e11-panel-patch.tar.gz && cd e11-panel-patch
sudo ./install.sh --no-boot    # ⚠️ 必须 --no-boot，否则会覆盖 DTB
sudo reboot

tar xzf patches/e11-wifi-patch.tar.gz && cd e11-wifi-patch
sudo ./install.sh              # 自动 depmod + blacklist 错误的驱动

tar xzf patches/e11-audio-patch.tar.gz && cd e11-audio-patch
sudo ./install.sh              # 驱动 + 音量键守护进程 + 加 audio/input 组
sudo ./verify.sh               # 12 项检查
```

三个包**互不干扰**，都是纯 rootfs 叠加安装。

> ⚠️ **音频补丁要在 DTB 生效之后装**（换完 DTB 先重启）。
> 它的环境检查读的是**运行中的设备树** `/sys/firmware/devicetree/base`，
> 不是磁盘上的 DTB。

---

## 六个大坑（每个都卡了很久）

### 1. `rockchip,pins` 第四个值是 phandle，不是裸配置值

改 DTB 加节点时照抄原厂的 pinctrl：

```dts
rockchip,pins = <1 4 4 0x126>;    /* 第四个 0x126 看起来像配置值 */
```

实际上它是 **phandle**，指向 `/pinctrl/pcfg-*` 节点。
原厂的 `0x126`（`pcfg-pull-none-smt`）在飞牛的 DTB 里是 `0xbb`，
`0x121`（`pcfg-pull-none`）是 `0xb6`。照抄 → 指向空节点 → I2C2 一 probe 就崩。

**症状**：设备起不来，ping 不通。

**修法**：按节点名自动重映射 phandle（`firmware/dtb_merge_keys.py` 里就是这么做的）。

### 2. 改 DTB 时漏了「启用父总线」

`dtb_merge_audio.py` 只加 `acm8623@0c` 子节点，**不启用 `/i2c@fe5c0000`（I2C3）**。
而 p15 原版里 I2C3 是 `disabled`。结果生成一个「自检全过但装上没声」的 DTB。

**症状**：`install.sh` 全部 ✓，但 `aplay -l` 没有声卡。

**修法**：先跑 `dtb_enable_i2c.py /i2c@fe5c0000`，再跑合并脚本。
**四步流程，漏一步就白干**：

```sh
py -3.13 firmware/dtb_enable_i2c.py  <p15.dtb>  s1.dtb  /i2c@fe5c0000
py -3.13 firmware/dtb_merge_audio.py   s1.dtb  s2.dtb
py -3.13 firmware/dtb_merge_keys.py    s2.dtb  s3.dtb
py -3.13 firmware/dtb_merge_nospdif.py s3.dtb  s4.dtb
```

### 3. `gpio1-4` 被 SPDIF 抢引脚 —— 这是个竞态

RK3566 的 `gpio1-4` 是复用脚，四个功能都能选：

| func | 用途 |
|---|---|
| 1 | `i2s1m0-sclkrx` ← 我们要的（ACM8623 走 I2S1） |
| 2 | `uart4m0-xfer` |
| 3 | `pdmm0-clk1` |
| 4 | `spdifm0-tx` ← 抢路的 |

飞牛 DTB 里 `/spdif@fe460000` 和 `/i2s@fe410000` **都是 `status=okay`**，
两个驱动 probe 时都申请这根脚，**先到先得**。I2S1 输了就是：

```
pin gpio1-4 already requested by fe460000.spdif; cannot claim for fe410000.i2s
platform sound: deferred probe pending: asoc-simple-card: parse error
```

声卡退化成 `SPDIF`，喇叭不出声。

**这是定时炸弹**——同一份 DTB，三次开机两次 I2S1 赢一次 SPDIF 赢。

**修法**：`dtb_merge_nospdif.py` 把 `/spdif@fe460000` + `/spdif-sound` 都 `disabled`
（这台机器声音走 I2S1 → ACM8623，SPDIF 硬件上没接东西）。

### 4. SAR ADC 强依赖 `vref-supply`

音量键是 ADC 按键（不是 GPIO），原厂 `/adc-keys` 节点飞牛 DTB 里根本没有。
加了节点但没加 `vref-supply`：

```
rockchip-saradc fe720000.saradc: supply vref not found, using dummy regulator
rockchip-saradc fe720000.saradc: probe with driver rockchip-saradc failed with error -22
platform adc-keys: deferred probe pending: supplier fe720000.saradc not ready
```

驱动拿 dummy regulator，电压读成 0，直接 `-EINVAL`。

**修法**：原厂指向 PMIC 的 `LDO_REG7`（1.8V），飞牛 DTB 没有 PMIC regulators 子节点，
但有等价的 **`/regulator-vcca-1v8`**（phandle `0x1c`，1.8V）。
指过去就通，实测 `in_voltage_scale = 1.7578125 µV/LSB`，
1023 × 1.758 = 1.798V，**和原厂基准一致，按键阈值不用改**。

### 5. btrfs slack ≠ 未分区空间

fnOS 的存储空间是 **LVM + PostgreSQL `mount` 表一行 + 挂到 `/volN`**，
它要的是**未分区空间**。

装机时 p2 建了 28.46 GiB，但里面的 btrfs 只建了 3.19 GiB，
剩下 25.26 GiB 是 **btrfs slack**——`btrfs filesystem resize max /` 一条命令就能拿回来，
安全、立刻见效、零风险。

**但那是错的方向**。做完之后整盘只剩 312 MiB 未分区，fnOS 界面里看不到可用空间，
卷还是建不出来。正确做法是：

```
缩 btrfs 到 10G → 缩 p2 分区 → 重启 → fnOS 界面建卷
```

**另外**：`parted` 缩不动在用的分区（确认提示不吃管道，`-s` 和 `echo Yes` 都不行），
要用 `sfdisk -d` 导出 → 改 `size=` → `sfdisk --no-reread --force` 写回。
而且 sfdisk 输出是**空格对齐**的，sed 匹配不上，要用正则容忍空白。

### 6. 声卡编号每次重启都可能变

一台机器上 HDMI 声卡和我们的声卡抢 card 0：

```
重启前:  0 [HDMI]                 1 [rockchip,i2s1-sound]
重启后:  0 [rockchip,i2s1-sound]  1 [HDMI]
```

守护进程里写死 `CARD = "0"` 会时灵时不灵。**必须按声卡名探测**：

```python
CARD_NAME = "rockchip,i2s1-sound"
for line in open("/proc/asound/cards"):
    if CARD_NAME in line:
        return line.split("[", 1)[0].strip()
```

---

## 音频驱动的四个坑（手写驱动时必读）

ACM8623 **公开渠道没有任何现成驱动**（mainline / Rockchip BSP / AICSemi SDK 都没有），
`firmware/audio-drv/acm8623.c` 是照 **ACM8625P Datasheet V1.0 第 13 章**手写的。

**1. 芯片上电在「数字关机」** —— `0x04 STATE_CTRL` 的 `CTRL_STATE[1:0]`
复位值是 `00` = Digital Off，I2S 数据进来了也不处理。写 `0x03` = Play 才有声音。
**这是最关键的一步。**

**2. I2S 主从配反** —— ACM8623 是纯接收端不产 BCLK/LRCK，必须 CPU（I2S1）当主。
且 `bitclock-master` / `frame-master` **两个属性必须存在**，删了 `asoc-simple-card` probe 就失败。

**3. 没挂 drvdata** —— `snd_soc_component_set_drvdata()` 没调用，ALSA 控件全报 I/O error。

**4. `SOC_SINGLE_EXT_TLV` 的 `private_value` 不是寄存器号** ——
它是**指向 `struct soc_mixer_control` 的指针**：

```c
struct soc_mixer_control *mc = (struct soc_mixer_control *)kcontrol->private_value;
regmap_read(priv->regmap, mc->reg, &v);
```

拿错 → `amixer cget` 报 I/O error，但 `amixer scontrols` 能列出来（`snd_soc_info_volsw` 解得开）。
**这个现象很有欺骗性。**

---

## 内屏点亮的四个根因

1. panel probe 同步 `mipi_dsi_attach` → DRM 聚合 bind -22 → Oops + 卡启动
   → 改 delayed_work 延迟 3 秒 attach
2. `rockchip_pwm_apply()` 的 PCLK 时序 bug：写寄存器在开时钟之前，
   复位态已 enabled → 时钟永不开、所有 PWM 写入静默丢失（debugfs 的 actual 是假象）
3. GPIO0 的 IOMUX 在 **PMU_GRF（0xfdc20000）不在 GRF**，且 Rockchip GRF 是
   **hiword 写掩码**，普通 writel 被硬件忽略 → 必须写 `(mask<<16)|data`
4. 光有时钟+IOMUX+寄存器还不够，**必须 rebind pwm4** 让驱动重新 probe
   （且要先 insmod 持有时钟，否则 unbind 会 WARNING）

另外两处：USB-C `husb311@4e` 的 compatible 改回真实芯片消除 IRQ 风暴；
`/boot/fnEnv.txt` 加 `fbcon=rotate:3` 修正旋转。

---

## 目录

```
├── CAMERA.md                  ⭐ 摄像头 GC2083 点亮全过程（已解决）
├── docs/
│   ├── 00-总索引.md
│   ├── NPU打通记录.md          ⭐ NPU 四层坑 + AI 引擎安装/验证/卸载全记录
│   ├── 01-刷机与系统/          刷机过程 / 存储空间与 eMMC 分区 / 镜像迭代
│   ├── 02-硬件与外设/          ⭐ 音频 WiFi 摄像头调查报告（最详细）
│   │   ├── 摄像头与外设适配总结-2026-12-13.md  ⭐⭐ 云台/按键/EasyNVR 验收
│   │   └── E11-fnOS-USB3.0硬盘兼容与自动重启复现指南.md  ⭐⭐⭐ 0B 根因：UAS→BOT
│   ├── 03-内屏显示/            内屏点亮终局 / 补丁包方案
│   ├── 04-应用与面板/          ⭐ E11 控制面板（fpk 应用）使用与更新说明
│   ├── 05-排障记录/            ⭐⭐ 系统假死/掉线排查（btrfs 坏文件 → 死循环）
│   └── archive/               过程记录（部分结论已被推翻，留作对照）
├── firmware/
│   ├── fdt_tool.py            DTB 解析/序列化/往返校验（自研，零依赖）
│   ├── dtb_enable_i2c.py      启用 I2C 控制器
│   ├── dtb_merge_audio.py     加 ACM8623 + /sound
│   ├── dtb_merge_keys.py      加 ADC 按键 + vref-supply
│   ├── dtb_merge_nospdif.py   关 SPDIF（让出 gpio1-4）
│   ├── dtb_merge_npu.py       加 NPU 节点 + 电源域 + OPP + 调压（17 项自检）
│   ├── e11p15_s5_npu.dtb      打好 NPU 的成品 DTB（两台机器验证过）
│   ├── audio-drv/             ACM8623 驱动源码
│   ├── panel-drv/             内屏 + 背光驱动源码
│   ├── camera-drv/            早期 rkisp 路线（历史记录）
│   └── camera57/              ⭐ 摄像头完整实现（GC2083
│       ├── e11gc.c/rkcif/dw-mipi-csi2rx + 三阶段 DTB + scripts
│       └── reproduce/         第二台机复现流程 + EasyNVR 接入
│   └── e11panel/              ⭐ E11 控制面板（fpk 应用源码 + 1.2.0 安装包）
│   └── typec57/               ⭐ Type-C 主机模式（脚本 + 两份 DTB + 备份）
│   └── troubleshoot/          ⭐ 系统假死排查脚本（诊断 / 定位坏文件 / 修复 / 验证）
├── patches/                   三个一键补丁包
├── images/                    GPT + 引导
└── scripts/
    ├── ai-runtime/            AI 引擎验证 / 诊断 / 修复 / 清理 / 双机搬运
    ├── diag_usb_disk.sh       USB 盘掉线 / emergency_ro 诊断
    └── verify_after_update.sh 35 项检查，系统升级后跑一次
```

---

## NPU / AI 引擎

**NPU 已经打通**：`[drm] Initialized rknpu 0.9.8 for fde40000.npu`，
200/300/400/600 MHz 四档调频，实测 RKNN 真推理能拉满 600 MHz
（face_det 640×640 约 400 ms/次）。**内屏、音频、音量键、背光都不受影响**，
两台机器验证过。

飞牛 DTB 缺四层东西，层层递进：NPU 设备节点 → `power-domain@6` →
`interrupt-names` / OPP 的 leakage → 可调压的 `rknpu-supply`
（`regulator-fixed` 没有 `set_voltage`，得换 pwm-regulator，
还要剥掉 PWM2 的 pinctrl 免得抢音频的电源脚）。
完整推导见 **[docs/NPU打通记录.md](docs/NPU打通记录.md)**。

```sh
py -3.13 firmware/dtb_merge_npu.py e11p15_s4_final.dtb e11p15_s5_npu.dtb
# 刷进 /boot/dtb/rockchip/rk3566-box-demo.dtb 后重启
```

**AI 引擎请走官方应用商店安装。** 手动装我们完整跑通过（模型能加载、
官方 `face_det.bin` 能起服务），但 **ai_manager 的硬件识别那一环并不会因此通过**——
它甚至自己去下载了 NVIDIA 的运行时包，联动不生效。绕过 wizard 就绕过了
依赖注册、服务注册这些钩子。

运维脚本在 **[`scripts/ai-runtime/`](scripts/ai-runtime/)**：

```sh
sudo sh scripts/ai-runtime/verify_npu.sh        # NPU + 模型 + 真推理一体验证
sudo sh scripts/ai-runtime/diag_ai_manager.sh   # ai_manager 不认设备时排查
sudo sh scripts/ai-runtime/remove_ai_runtime.sh # 重装官方版之前清理
```

⚠️ **2 GB 内存 + `cma=256M` 的硬限制**：人脸识别三个模型（0.7 / 8.4 / 83 MB）够用，
以文搜图的文本向量模型（340 MB）塞不进 CMA。而且 CMA 会随运行时间碎片化——
实测一台跑 19 小时后 `CmaFree` 只剩 14 MB，原本能用的模型也加载不了。

---

## 几个可能有用的自研工具

**`firmware/fdt_tool.py`** —— 零依赖的 DTB 读写库。做过 phandle 映射、
FDT 序列化器、往返校验。**关键是校验必须严格**：
早期用 `dtb_tree.parse_tree` 遇到非法 token 会**静默跳过**，
所以每次都显示「校验通过」，实际文件已损坏，据此连续做出错误结论。
现在校验 token 序列完整性 + `FDT_END` + 节点数比对。

**`scripts/verify_after_update.sh`** —— 35 项检查，按「被冲掉的概率」排序，
跑完告诉你哪一项掉了、怎么修。系统升级或重刷后跑一次就行。

---

## 已知问题 / 没做的

| 项 | 状态 |
|---|---|
| **NPU** | ✅ 已打通（rknpu 0.9.8 + 四档调频 + 真推理验证） |
| **AI 引擎联动** | ⚠️ 需官方商店安装后实测；手动装联动不生效（它会去下 NVIDIA 运行时） |
| **以文搜图** | ⚠️ 文本向量模型 340 MB 超过 256M CMA，跑不了 |
| **USB 外接盘** | ⚠️ 会欠压掉线导致卷 `emergency_ro`，运行时别装 USB 盘上 |
| **自带摄像头** | ✅ GC2083 点亮，1080p RAW10 30fps → [CAMERA.md](CAMERA.md) |
| **水平云台** | ✅ ONVIF + TMI8150B，EasyNVR 网页左右转（仅试验机） |
| **按键扩展** | ✅ 接听键拍照、电源键双击关机（仅试验机） |
| **PDM 麦克风** | ✅ 已补 `pdm@fe440000` 节点，录音正常（占 `card1`） |
| 触摸 GT1X | ❓ 未验证，无驱动 |
| 飞牛在线更新 | ⚠️ 实测 1.2.1202 在这台机器上**起不来**，重刷 boot 更省事 |

---

## 免责声明

- 这些镜像和补丁**只在这台 AIUniBOX-E11 上验证过**，别的 RK3566 设备别直接刷
- 刷机有风险，会清空 eMMC，操作前自己判断
- 内屏/WiFi/音频的改动都是**叠加**的，理论上不影响原厂功能，但没在原厂安卓上回归测试过

## 致谢

- 飞牛 fnOS 团队
- Realtek 官方 88x2es 驱动（`Cohen0415/rtl8822cs-driver`）
- Rockchip BSP 内核源码（摄像头驱动移植的基础）
- ACME ACM8625P Datasheet

## License

MIT（驱动源码各自遵循原厂协议）
