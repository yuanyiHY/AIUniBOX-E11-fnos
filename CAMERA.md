# 自带摄像头：驱动全通了，传感器不应答 —— 求救

> 这是这台机器唯一没解决的问题。
> **驱动、DTB、供电、链路全部就位，但 sensor 在 I2C 上完全不应答。**
> 两台同型号机器表现一致，所以大概率不是软件问题，但我不确定卡在哪。
> 欢迎任何方向的意见。

---

## 一句话说清现状

```
sensor(SC2336/GC2083) → CSI2 D-PHY → MIPI-CSI2 → RKISP → V4L2
    ✗ 不应答 I2C          ✓ probe 成功    ✓ probe 成功   ✓ probe 成功
```

**除 sensor 之外的每一环都通了。** 驱动编译 0 错误，DTB 节点齐全，
`dmesg` 里能看到整条链路 probe 成功，但：

```
i2cdetect -y 2     →  0x30 / 0x37 都没有应答
```

---

## 硬件

从原厂 DTB 提取（不是猜的）：

| sensor | 型号 | 总线 / 地址 | 备注 |
|---|---|---|---|
| 主摄 | **GalaxyCore GC2083** | `i2c@fe5b0000` (I2C2) / `0x37` | mainline 和 Rockchip BSP **都没有**驱动 |
| 副摄 | **SmartSens SC2336** | `i2c@fe5b0000` (I2C2) / `0x30` | BSP 有驱动，已移植 |

其他相关节点：

```
/leds/camera                 补光灯
/reserved-memory/isp         128 MB DMA 池
/pinctrl/cam/cam-clkout0     sensor 像素时钟输出
/pinctrl/i2c2/i2c2m1-xfer    I2C2 引脚组
```

**物理链路**：`csi2-dphy1` → `rkisp-vir0`（**不是** rkcif）。
原厂 DTB 里 `rkcif` 和 `mipi-csi2` 都是 disabled，实际走 rkisp V21 直连。
这个发现让工作量减半。

---

## 已经做到的

### 驱动：四个模块在 fnOS 6.18 上编译成功，0 错误

```
video_rkisp.ko               13 MB
phy_rockchip_csi2_dphy.ko
phy_rockchip_csi2_dphy_hw.ko
sc2336.ko
```

从 Rockchip `develop-6.12` 移植，5 处改动（`firmware/camera-drv/patch_camera.sh`）：

1. `hw.c`: `vb2_cma_sg_memops` → `vb2_dma_sg_memops`
   （fnOS 没有 rk-dma-heap；但驱动只调标准 `vb2_dma_sg_plane_desc()`，语义等价）
2. `hw.c`: `devm_reset_control_array_get(dev,false,false)` → `(dev, RESET_CONTROL_EXCLUSIVE)`
   （6.18 签名改用 enum flags）
3. `dev.c`: `v4l2_async_notifier_clr_unready_dev()` 6.18 已删除 → 调试用 module_param 改 no-op
4. `dev.c`: `MODULE_IMPORT_NS(X)` → `MODULE_IMPORT_NS("X")`（6.18 去掉 `__stringify`）
5. `CONFIG_CPU_RK3568=1`

### DTB：整条链路都加进去了

```
/csi2-dphy1                    + ports/port@0/endpoint@2, port@1/endpoint@1
/i2c@fe5b0000/sc2336@30        + port/endpoint
/pinctrl/cam/cam-clkout0
/pinctrl/i2c2/i2c2m1-xfer
/rkisp-vir0                    + port/endpoint@0
/rkisp@fdff0000
/phy@fe870000                  compatible → rockchip,rk3568-csi2-dphy-hw
/i2c@fe5b0000                  disabled → okay
```

### dmesg：probe 全部成功

```
[  x.xxx] i2c 2-0030: probed                      ← I2C2 适配器 + sc2336 驱动绑定
[  x.xxx] rockchip-csi2-dphy-hw fe870000.phy: probed
[  x.xxx] rockchip-csi2-dphy1: probed
[  x.xxx] rkisp_hw fdff0000.rkisp: probed
[  x.xxx] rkisp-vir0: probed
```

**没有 probe 失败的节点。** 驱动层面一切正常。

---

## 卡在哪：sensor 不应答 I2C

### 试过的（全部无效）

| 尝试 | 结果 |
|---|---|
| `i2c2m0` / `i2c2m1` 两组引脚都试 | 都不应答 |
| pwdn / avdd **四种电源极性**组合 | 都不应答 |
| 手动拉起电源（`chk_sc2336_pwr.sh`） | 都不应答 |
| 排线重插 | 不应答 |
| 换到另一台**未拆机**的同型号机器 | **表现完全一致** |

### I2C 总线全扫结果

```
i2c-0:  0x20  0x40  0x4e     ← PMIC (rk809) + husb311
i2c-1:  (空)
i2c-2:  (空)                  ← 摄像头应该在这条上
i2c-3:  0x0c                  ← ACM8623 功放
i2c-4:  (空)
```

**i2c-0 和 i2c-3 上设备都能正常应答**，说明 I2C 控制器本身工作正常。

---

## 我的判断（可能错）

两台机器（含一台**完全没拆过**、摄像头排线原封不动的）表现一模一样，
所以我倾向于**不是软件问题**。几个怀疑方向：

1. **漏了某路供电或使能** —— 原厂 DTB 里 sensor 的供电走的是 PMIC 的某路 LDO，
   飞牛 DTB 里没有 PMIC regulators 子节点，我给的是 `/regulator-vcc-3v3` 之类的固定 regulator。
   可能在 fnOS 上电时序里 sensor 根本没上电。
   > **⚠️ 2026-12-12 更新：这条现在是最有可能的。** 见下面「关键线索」。

2. **sensor 型号不对** —— DTB 里写的是 SC2336，但实际贴的可能是 GC2083 或别的。
   GC2083 在 mainline 和 BSP 里**都没有驱动**，如果贴的是它，I2C 地址可能是 `0x37` 而不是 `0x30`。
   但我两个地址都扫过，都不应答。

3. **I2C2 的引脚被别的东西占了** —— 飞牛用 `gmac1m0`（GPIO3_2~15/20/21）做以太网，
   摄像头用 GPIO3_22/24/25 和 GPIO4_B4/B5。我核对过没有冲突，但没实际验证过。

4. **模组本身没焊 / 排线虚焊** —— 拆机那台有可能，但未拆机那台也一样…
   > **⚠️ 这条基本可以排除了** —— 下面那个项目在原厂安卓下拿到了画面。

---

## 🔑 关键线索：硬件是好的（2026-12-12 查到）

有人在**原厂安卓**下把这个摄像头跑通了：

**[yewenkai/aiunibox-e11-edge-camera](https://github.com/yewenkai/aiunibox-e11-edge-camera)**
—— AIUniBOX-E11 边缘摄像头 + 云台控制 + Home Assistant 集成

> Camera2 采集，当前以 640×480、目标 30fps 运行
> 摄像头：Android Camera2 可访问的内置前置摄像头

**这说明 sensor 硬件没问题，I2C 也能通。** 那我在 fnOS 上扫不到 `0x30`/`0x37`，
几乎肯定是**飞牛 DTB 漏了某路供电、使能，或者 I2C2 的 pinctrl/时钟没配对**。

### 从那个项目能借鉴的

| 项 | 值 | 对我们的意义 |
|---|---|---|
| 摄像头 | Android Camera2 可访问的**内置前置摄像头** | 硬件 OK |
| 云台 | **TMI8150B** 水平步进驱动，约 2986 步/圈 | 原厂 DTB 里可能也有这个节点，我们没加 |
| 灯光 | `/sys/class/leds` 下有 RGB、红外、补光、工作指示灯 | **补光灯和红外灯可能是 sensor 供电的一部分** |
| 设备标识 | `rk3566pro_w2356` / Android 11 | 和我们从 OTA 看到的一致 |
| 型号 | 设备树 `model = "Rockchip RK3566pro W-2356 Board"` | 不是裸 RK3566 |

### 下一步该查的

1. **原厂 DTB 里 sensor 相关的 regulator / enable GPIO** —— 对比我们的合并版，看漏了什么
2. **`/leds/camera`（补光灯）** —— 原厂有，我们没加。它可能和 sensor 的上电时序绑定
3. **云台 TMI8150B** —— 原厂 DTB 里如果有，它的 pinctrl 可能和 I2C2 有交互
4. **用原厂安卓实测** —— 刷回原厂固件，用 `i2cdetect` 确认 `0x30`/`0x37` 在安卓下能应答，
   然后 diff 两边的 regulator 配置。这是最直接的定位方法。

> 如果有人能提供**原厂 DTB 里 `/i2c@fe5b0000` 及其周边节点的完整定义**（含 regulator、
> enable GPIO、pinctrl），我可以直接对比出差了什么。

---

## 需要你帮忙的地方

### 最有价值的一条

**原厂安卓下摄像头是能用的**（[yewenkai/aiunibox-e11-edge-camera](https://github.com/yewenkai/aiunibox-e11-edge-camera)
用 Camera2 拿到了画面）。所以硬件没问题，**我在 fnOS 上漏了东西**。

如果你能帮忙：
- 提供原厂 DTB 里 `/i2c@fe5b0000` 及周边节点的完整定义（regulator / enable GPIO / pinctrl）
- 或者在原厂安卓下跑一次 `i2cdetect -y 2`，确认 `0x30` / `0x37` 应答
- 或者知道 `/leds/camera`（补光灯）和云台 TMI8150B 是否参与 sensor 上电时序

那就基本能定位了。

### 其他方向

- **熟悉 RK3566 CSI/ISP 的人**：能不能看出一份 DTB 少了什么？原厂 DTB 的摄像头部分我可以提供。
- **熟悉 SC2336 / GC2083 的人**：这两颗的上电时序、I2C 地址、pwdn 极性有没有坑？
- **有 RK3566 + 飞牛/其他 Debian 系 NAS 经验的人**：你们那边自带摄像头点亮了吗？怎么做的？

### 我能提供的

- 原厂 DTB（未改动的）
- 合并了摄像头节点的 DTB
- 四个编译好的 `.ko`
- 完整的 dmesg / i2cdetect 输出
- 排线、模组的照片（如果需要）

---

## 复现步骤

```sh
# 1. 打补丁并编译驱动
sh firmware/camera-drv/patch_camera.sh
# 2. 合并摄像头 DTB（脚本未收录在仓库，因为最终判定硬件无解，
#    需要的话我可以补上）
# 3. 加载模块
modprobe phy_rockchip_csi2_dphy_hw
modprobe phy_rockchip_csi2_dphy
modprobe video_rkisp
modprobe sc2336
# 4. 看 probe 结果
dmesg | grep -iE 'rkisp|csi2|sc2336|i2c'
# 5. 扫 I2C2
i2cdetect -y 2
```

---

## 目前的替代方案

**USB 摄像头**。`uvcvideo.ko` 飞牛内核里有，插上蓝色 USB-A 口就是 `/dev/video0`，
飞牛 NVR / Motion / ffmpeg 都能直接用。二十块钱，零风险。

我最终是这么解决的，但总觉得可惜——硬件明明在那儿。
