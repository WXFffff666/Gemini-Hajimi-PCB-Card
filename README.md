# Gemini · 哈基米星光典藏版 PCB 艺术卡 (Starlight Edition)

一套基于 **立创EDA专业版 CLI + Python OpenCV/ezdxf** 全自动生成的 `60mm × 90mm` 双面 PCB 艺术卡片工程，同时提供 **方案 B（普通免费券 · 紫油无铅喷锡版）** 与 **方案 A（彩色丝印免费券 · 全彩 UV 版）** 两套工程，均通过嘉立创 100×100mm 免费打样规范与立创EDA DRC 0 报错校验。

---

## 视觉预览

| 方案 B · 紫油 + 无铅喷锡（本月普通免费券可用） | 方案 A · 白油 + 全彩丝印（彩色丝印券可用） |
| :---: | :---: |
| ![正面紫油喷锡预览](assets/mono_layers/front_purple_hasl_sim.png) | ![正面全彩预览](assets/color_600dpi/front_600dpi.png) |
| ![背面紫油喷锡预览](assets/mono_layers/back_purple_hasl_sim.png) | ![背面全彩预览](assets/color_600dpi/back_600dpi.png) |

---

## 目录结构

```text
Gemini-Hajimi-PCB-Card/
├── exports/                               # 【一键复用/直接下单】已导出的 Gerber 制版压缩包
│   ├── Gerber_PlanB_Purple_HASL_Mono.zip  # 方案 B Gerber（本月普通免费券+无铅喷锡直接上传）
│   └── Gerber_PlanA_ColorSilkscreen.zip   # 方案 A 彩色丝印 Gerber（下月彩印券直接上传）
├── assets/
│   ├── card_preview.jpeg                  # 原图参考
│   ├── board_outline.dxf                  # 60×90mm R3.0mm 闭合板框 DXF
│   ├── layout_spec.json                   # 坐标与孔位对齐规格
│   ├── color_600dpi/                      # 方案 A 600 DPI 彩印图 (含 0.5mm 出血)
│   └── mono_layers/                       # 方案 B 紫油喷锡三层单色图 + 仿真预览
├── projects/
│   ├── PlanB_Purple_HASL_Mono/            # 【本月推荐】普通免费券 + 无铅喷锡工程
│   │   ├── Gemini_Hajimi_Card_Mono_v1.epro2
│   │   └── Gemini_Hajimi_Card_Mono_v1_eprj3/
│   └── PlanA_ColorSilkscreen/             # 【下月备用】彩色丝印免费券工程
│       ├── Gemini_Hajimi_Card_v1.epro2
│       └── Gemini_Hajimi_Card_v1_eprj3/
└── scripts/                               # 自动化切图、分色与 LCEDA Pro CLI 建板脚本
```

---

## 嘉立创免费打样下单参数对照表（¥0 / 不做 SMT）

### 方案 B：本月普通 2 层免费券（推荐 · 紫油 + 无铅喷锡）
直接打开 `projects/PlanB_Purple_HASL_Mono/Gemini_Hajimi_Card_Mono_v1.epro2`，点击 **下单 → PCB下单**：
- **板材 / 层数**：`FR-4` / `2层`
- **尺寸 / 数量**：`60.0mm × 90.0mm` / `5 片`
- **板厚 / 铜厚**：`1.6mm` / `1 oz`
- **阻焊颜色**：**`紫色`**（推荐，也可改黑色/蓝色；不同色油墨均正常双面两用）
- **字符颜色**：`白色`
- **表面处理**：**`无铅喷锡`**（也可根据当期免费券支持选有铅喷锡，**不要选沉金**）
- **嘉立创客编**：选择 **`指定位置加客编`**（已预留在背面右下角 `JLCJLCJLCJLC`）
- **SMT 贴片 / 钢网**：**均不勾选**
- **优惠券**：结算页选择 **普通 PCB 免费打样券** → 总价 **`¥0.00`**

### 方案 A：彩色丝印专属免费券（保留待下月使用）
直接打开 `projects/PlanA_ColorSilkscreen/Gemini_Hajimi_Card_v1.epro2`，下单勾选：
- **阻焊颜色**：**`白色`**
- **字符颜色**：**`彩色丝印`**（正反面均选）
- **表面处理**：`有铅喷锡` 或 `无铅喷锡`（以彩色丝印免费券支持为准）
- **嘉立创客编**：**`指定位置加客编`**
- **SMT 贴片 / 钢网**：**均不勾选**
