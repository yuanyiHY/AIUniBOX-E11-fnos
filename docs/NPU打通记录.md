# NPU 打通记录（让飞牛 356x AI 引擎能用）

> 完成时间：2026-12-12，试验机 .57
> 目标：让飞牛的「356x AI 引擎」（相册人脸识别 / 以文搜图走 NPU）能用起来

---

## 一、结论

| 项 | 结果 |
|---|---|
| 内核驱动 `rknpu` | ✅ 绑定成功（`driver = RKNPU`） |
| DRM 节点 | ✅ `card0` + `renderD128` |
| devfreq | ✅ `rknpu_ondemand`，200/300/400/600 MHz |
| efuse leakage | ✅ 读到 `leakage=3` |
| IOMMU | ⚠️ non-iommu mode（飞牛 DTB 没有 `/iommu@fde4b000`） |
| 音频 / 内屏 / 按键 / WiFi | ✅ 全部未受影响 |

```
[drm] Initialized rknpu 0.9.8 for fde40000.npu on minor 0
RKNPU fde40000.npu: bin=0
RKNPU fde40000.npu: leakage=3
RKNPU fde40000.npu: avs=0
```

---

## 二、为什么一开始用不了

飞牛 DTB **缺四个东西**，而且是层层递进的——每补一个就暴露出下一个。

参考：[ophub/fnnas#643](https://github.com/ophub/fnnas/issues/643)

> 飞牛的356x的ai引擎在应用商店上线了，但是很多设备的dtb没有npu数据，有大佬会修复dtb么？

### 起点：`rknpu.ko` 加载了但没设备可绑

```
rknpu    69632  0        ← 模块在，引用计数 0
/dev/rknpu              ✗ 没有
/sys/devices/platform/*npu*  ✗ 没有平台设备
dmesg 里的 NPU          0 行
```

DTB 里只有 `/pinctrl/npu`（引脚组），**没有 `/npu@fde40000` 设备节点**。

---

## 三、四层坑，逐个解决

### 第 1 层：DTB 缺 NPU 节点

原厂 DTB 的定义（地址是 `fde40000`，不是常见的 `fdab0000`）：

```dts
npu: npu@fde40000 {
    compatible = "rockchip,rk3568-rknpu", "rockchip,rknpu";
    reg = <0x0 0xfde40000 0x0 0x10000>;
    interrupts = <0 151 4>;              /* GIC SPI 151, level high */
    clocks = <&scmi 2 &cru 35 &cru 40 &cru 41>;
    clock-names = "scmi_clk", "clk", "aclk", "hclk";
    assigned-clocks = <&cru 35>;
    assigned-clock-rates = <600000000>;
    resets = <&cru 43 &cru 44>;
    reset-names = "srst_a", "srst_h";
    power-domains = <&pmu 6>;            /* RK3568_PD_NPU */
    operating-points-v2 = <&npu_opp_table>;
    iommus = <&iommu@fde4b000>;
    rknpu-supply = <&pmic DCDC_REG4>;
    status = "okay";
};
```

**clock/reset ID 可以直接照抄**——两版 DTB 的 `clock-controller@fdd20000`
compatible 都是 `rockchip,rk3568-cru`，ID 含义一致。

补上之后：

```
RKNPU fde40000.npu: deferred probe timeout, ignoring dependency
RKNPU fde40000.npu: probe with driver RKNPU failed with error -110
```

`-110` = ETIMEDOUT，在等 supplier。

### 第 2 层：power-controller 缺 `power-domain@6`

查 supplier 链接，NPU 在等两个：

```
supplier:platform:firmware:scmi                               ✓ 有驱动
supplier:platform:fdd90000.power-management:power-controller  ← 等这个
```

`rockchip-pm-domain` 驱动其实**在**，但飞牛的 power-controller 只有 8 个子节点：

```
原厂: pd_npu@6 pd_gpu@7 pd_vi@8 pd_vo@9 pd_rga@a pd_vpu@b
      pd_rkvdec@d pd_rkvenc@e pd_pipe@f            ← 9 个，有 @6
飞牛: power-domain@7 @8 @9 @a @b @d @e @f           ← 8 个，缺 @6
```

NPU 的 `power-domains = <&pmu 6>` 指向一个**不存在的 genpd**
→ `dev_pm_domain_attach` 失败 → deferred → 超时。

补上（照抄原厂）：

```dts
pd_npu: power-domain@6 {
    reg = <0x6>;
    clocks = <&cru 39 &cru 37 &cru 38>;   /* 0x27 0x25 0x26 */
    pm_qos = <&qos@fe180000>;
};
```

补上之后驱动跑起来了，但报三个错：

```
error -ENXIO: IRQ npu_irq not found
Failed to get leakage
error -ENODEV: _opp_set_regulators: no regulator (rknpu) found
```

### 第 3 层：驱动要的三个 DT 属性

从 `rknpu.ko` 里抠出的必需名字：

```
npu_irq / npu0_irq / npu1_irq / npu2_irq   ← platform_get_irq_byname
rknpu-supply                               ← _opp_set_regulators
leakage                                    ← nvmem-cell-names
```

对应补三处：

1. **`interrupt-names = "npu_irq"`** —— 驱动按名字取中断，没有就 `-ENXIO`
2. **OPP 表加 `nvmem-cells = <&npu-leakage>` + `nvmem-cell-names = "leakage"`**
   —— 飞牛 efuse 里有 `/efuse@fe38c000/nvmem-layout/npu-leakage@1c`，但**没有 phandle**，要分配
3. **`rknpu-supply`** —— 见下一层

### 第 4 层：`regulator-fixed` 没有 `set_voltage`

第一版我用 `regulator-fixed`（0.85V），结果：

```
RKNPU: failed to set RK356x NPU boot voltage: -22
RKNPU: probe with driver RKNPU failed with error -22
```

`-22` = EINVAL。查 sysfs：

```
/sys/class/regulator/regulator.2
    name = rknpu
    microvolts = 850000
    min_uV / max_uV = 空      ← fixed regulator 不暴露约束
```

**`regulator-fixed` 根本没有 `set_voltage` 操作**，驱动设不了启动电压。

查 mailing list 找到原厂 PMIC 的定义：

```
vdd_npu: DCDC_REG4 {
    regulator-name = "vdd_npu";
    regulator-min-microvolt = <500000>;
    regulator-max-microvolt = <1350000>;
    regulator-init-microvolt = <900000>;    ← 启动电压 0.9V
};
```

> the typical npu regulator on rk356x **defaults to 0.5v, yet needs to be around 0.9v during npu probe**

所以要的是**可调压的范围 regulator**。飞牛 DTB 没有 PMIC regulators 子节点，
但有现成的 **`pwm-regulator`**（`/regulator-vdd-logic`，0.8~1.1V，**有 set_voltage**）。

**解法：新建一个 pwm-regulator 顶替**：

```dts
rknpu-regulator {
    compatible = "pwm-regulator";
    pwms = <&pwm2 0 5000 1>;
    regulator-name = "rknpu";
    regulator-min-microvolt = <500000>;
    regulator-max-microvolt = <1350000>;
    regulator-init-microvolt = <900000>;
    regulator-always-on;
    regulator-boot-on;
    regulator-settling-time-up-us = <250>;
};
```

#### ⚠️ 这里有个陷阱：PWM2 的引脚被音频占着

```
/pwm@fdd70020  status=disabled  pinctrl-0 = <&pwm2m0-pins>
/pinctrl/pwm2/pwm2m0-pins  →  gpio0_17 func=1
```

而 **ACM8623 的 `pwdn-gpios` 正是 `gpio0_17`**（音频靠它上电）。

直接启用 PWM2 会抢走音频的电源控制脚。**所以启用时必须剥掉
`pinctrl-0` / `pinctrl-names`**——让 PWM 控制器只在内部工作，不去 mux 引脚。

脚本里有对应自检：

```
✓ /pwm@fdd70020 已启用（无 status 属性）
✓ /pwm@fdd70020 的 pinctrl 已剥掉（不抢 gpio0_17）
✓ ACM8623 的 pwdn-gpios 未受影响
```

---

## 四、最终状态

```
[drm] Initialized rknpu 0.9.8 for fde40000.npu on minor 0
RKNPU fde40000.npu: bin=0
RKNPU fde40000.npu: leakage=3
RKNPU fde40000.npu: avs=0
devfreq fde40000.npu: Couldn't update frequency transition information.
```

```
/dev/dri/   card0 (RKNPU)  card1 (rockchip-drm)  renderD128

devfreq fde40000.npu:
    governor  = rknpu_ondemand
    cur_freq  = 200000000
    available = 200000000 300000000 400000000 600000000
    min/max   = 200000000 / 600000000
```

**副作用**：NPU 抢了 `card0`，显示自动挪到 `card1`：

```
card0 = RKNPU (fde40000.npu)
card1 = rockchip-drm (display-subsystem)
card1-DSI-1: connected      ← 内屏正常
fbcon rotate = 3            ← 方向正确
```

所以验证脚本里写死 `card0-DSI-1` 的地方要改成 `card1-DSI-1`（或按名字找）。

---

## 五、复现

```sh
# 在 p15 + 音频 + 按键 + 关 spdif 的基础上
py -3.13 dtb_merge_npu.py e11p15_s4_final.dtb e11p15_s5_npu.dtb

# 刷 + 重启
scp e11p15_s5_npu.dtb admin@<IP>:/tmp/
ssh admin@<IP> "sudo sh /tmp/apply_npu.sh"
```

脚本带完整自检（17 项），任何一项不过就中止不写文件。

---

## 六、已知限制

| 项 | 说明 |
|---|---|
| **IOMMU** | non-iommu mode。飞牛 DTB 没有 `/iommu@fde4b000`，驱动自动降级 |
| **电压校准** | OPP 表没做 pvtm/leakage 电压校准（飞牛 efuse 缺 `core-pvtm` / `mbist-vmin`），只用固定电压 |
| **频率上限** | 只给到 600 MHz。原厂有 200~1000 MHz，但更高频需要更高电压，而 pwm-regulator 是"假"的（实际供电靠 PMIC，DT 里只是让驱动以为能调） |
| **devfreq 警告** | `Couldn't update frequency transition information.` —— 不影响使用 |

---

## 七、下一步

1. **去应用商店看 356x AI 引擎出现了没**（`appcenter-cli list` 只列已装应用，看不到商店）
2. 装了之后试相册的人脸识别 / 以文搜图，看有没有走 NPU
3. 如果要跑更高频率，得把 PMIC 的 regulators 节点补进 DTB（飞牛 DTB 现在完全没有）
