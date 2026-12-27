# 峰形

XPS 峰形由物理寿命展宽（Lorentzian）和仪器分辨率（Gaussian）共同决定。

## GL Sum：Gaussian–Lorentzian 加和（默认）

计算形式为 `(1-m)·Gaussian + m·Lorentzian`。`mix` 参数表示 Lorentzian 百分比：0 为纯 Gaussian，100 为纯 Lorentzian。

- 常用起始值：`mix = 30`（GL(30)）。
- 氧化物或绝缘体的宽峰可增加 Gaussian 成分；金属峰常需要更多 Lorentzian 成分。

## GL Product：乘积形式

CasaXPS 使用的 GL(m) 乘积近似与加和形式相似，但峰尾不同。复现其他研究时，应采用与原研究相同的定义。

## Voigt

Gaussian 与 Lorentzian 的卷积。物理意义明确；很多实际分析中 GL 近似也足够。此处 `mix` 表示总 FWHM 中 Lorentzian 宽度所占比例。

## GL + Tail：非对称峰

对 GL 峰与指向高结合能一侧的指数尾进行卷积。`asym` 控制衰减长度（eV）；为 0 时退化为对称 GL 峰。

## Doniach–Šunjić：金属非对称峰

导带电子屏蔽使金属峰通常在高结合能一侧具有非对称尾。`asym` 为 α，0 对应 Lorentzian。可用于 Ni、Pt、Ru、Ir 等金属峰。

> 若用对称峰拟合金属峰，高结合能侧残差可能被误解释为氧化物峰，导致氧化物含量偏高。

## FWHM 建议

- 同类化学组分通常应关联 FWHM。
- 常见范围约为 0.7–2.5 eV；绝缘体或 multiplet 包络可能更宽。
- FWHM 异常增大可能表示模型缺少组分或存在充电问题。

#### 参考文献
- S. Doniach, M. Šunjić, *J. Phys. C* 3 (1970) 285
- G. K. Wertheim, S. B. DiCenzo, *J. Electron Spectrosc.* 37 (1985) 57
- CasaXPS 峰形文档：casaxps.com
