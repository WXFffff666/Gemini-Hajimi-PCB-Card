import math
from pathlib import Path

import cv2
import numpy as np
from PIL import Image

WORK_DIR = Path(r"D:\Works")
OUT_DIR = WORK_DIR / "output"
MONO_DIR = OUT_DIR / "mono_layers"
MONO_DIR.mkdir(parents=True, exist_ok=True)

DPI = 600
PX_PER_MM = DPI / 25.4
CANVAS_W_PX = 1441  # 61mm
CANVAS_H_PX = 2150  # 91mm
BOARD_W_MM = 60.0
BOARD_H_MM = 90.0
HOLE_X_MM = 24.0
HOLE_Y_MM = 39.0


def build_safe_masks():
    """
    生成安全区掩膜：
    - board_safe_mask: 距离 60x90mm 板边内缩 0.5mm 的安全区域（仅在此区域内放铜/开窗/丝印）
    - pad_clear_mask: 四角 5.0mm 焊盘外扩 0.35mm 净空区（避开焊盘防 DRC 间距/压焊盘问题）
    """
    cx, cy = CANVAS_W_PX / 2.0, CANVAS_H_PX / 2.0
    yy, xx = np.mgrid[0:CANVAS_H_PX, 0:CANVAS_W_PX]
    x_mm = (xx - cx) / PX_PER_MM
    y_mm = (cy - yy) / PX_PER_MM

    # 60x90mm (R3.0mm) 真实圆角矩形内缩 0.5mm => 半宽 29.5mm, 半高 44.5mm, 圆角 R2.5mm
    hw = BOARD_W_MM / 2.0 - 0.5
    hh = BOARD_H_MM / 2.0 - 0.5
    cr = 2.5
    ax = np.abs(x_mm)
    ay = np.abs(y_mm)
    in_rect = (ax <= hw) & (ay <= hh)
    # 圆角外切角检查
    corner_dx = np.maximum(ax - (hw - cr), 0.0)
    corner_dy = np.maximum(ay - (hh - cr), 0.0)
    board_safe = in_rect & (np.hypot(corner_dx, corner_dy) <= cr)

    # 避开四角 5.0mm 焊盘外扩 0.45mm 净空区 (2.5 + 0.45 = 2.95mm >> 6.9mil)
    r_pad = 2.95
    pad_clear = np.ones((CANVAS_H_PX, CANVAS_W_PX), dtype=bool)
    for sx in (-1.0, 1.0):
        for sy in (-1.0, 1.0):
            dist = np.hypot(x_mm - sx * HOLE_X_MM, y_mm - sy * HOLE_Y_MM)
            pad_clear &= dist >= r_pad

    return board_safe & pad_clear


def split_three_layers(src_png: Path, prefix: str, safe_mask: np.ndarray, is_front: bool):
    """
    将彩印图拆分为 3 层（白底 255、黑前景 0，供立创EDA convertImageToComplexPolygon 使用）：
    1. silkscreen: 纯白丝印（精细文字 + 人物/猫猫描边 + 星盘细线）
    2. soldermask: 阻焊开窗（无铅喷锡露银：高光星辰、装饰框、亮部）
    3. copper: 铜皮层（紫油下浅紫金属凸起纹理 + 覆盖全部阻焊开窗区以保证露银）
    """
    bgr = cv2.imread(str(src_png))
    if bgr is None:
        raise RuntimeError(f"读取失败: {src_png}")
    gray = cv2.cvtColor(bgr, cv2.COLOR_BGR2GRAY)
    hsv = cv2.cvtColor(bgr, cv2.COLOR_BGR2HSV)
    h_ch, s_ch, v_ch = cv2.split(hsv)

    # 1. 丝印层 (Silkscreen): 自适应局部高反差线条 + 最亮文字/星点
    # CLAHE 增强局部细节
    clahe = cv2.createCLAHE(clipLimit=2.5, tileGridSize=(16, 16))
    enhanced = clahe.apply(gray)
    # 局部自适应提取清晰亮线与文字
    adapt = cv2.adaptiveThreshold(
        enhanced, 255, cv2.ADAPTIVE_THRESH_GAUSSIAN_C, cv2.THRESH_BINARY, 15, -10
    )
    # 加上非常亮的文字与高光中心 (v > 210)
    bright_text = ((v_ch > 205) & (s_ch < 95)).astype(np.uint8) * 255
    silk = cv2.bitwise_or(adapt, bright_text)
    # 去噪点
    silk = cv2.morphologyEx(silk, cv2.MORPH_OPEN, np.ones((2, 2), np.uint8))

    # 2. 阻焊开窗层 (Solder Mask = 无铅喷锡露银):
    # 提取中高亮金属装饰、星体、边框花纹与高光块面
    if is_front:
        # 正面：保留文字与人物五官不被喷锡覆盖（避免丝印印在喷锡上糊掉）
        # 用中等阈值提取亮块面，并减去丝印精细文字核心带
        mask_raw = ((gray > 148) & (v_ch > 152)).astype(np.uint8) * 255
    else:
        # 背面：星盘、月亮、银河与外框花纹非常适合大片露银
        mask_raw = ((gray > 135) & (v_ch > 140)).astype(np.uint8) * 255

    # 闭运算让银色装饰块更饱满，开运算去除细碎噪点（喷锡开窗最小特征 >= 0.25mm ~ 6px）
    mask_raw = cv2.morphologyEx(mask_raw, cv2.MORPH_CLOSE, np.ones((4, 4), np.uint8))
    mask_raw = cv2.morphologyEx(mask_raw, cv2.MORPH_OPEN, np.ones((4, 4), np.uint8))

    # 保护文字区域不开窗（顶部和底部文字带），让文字用纯白丝印印在紫油上更清晰
    top_text_band = np.zeros_like(safe_mask, dtype=bool)
    top_text_band[int(CANVAS_H_PX * 0.04):int(CANVAS_H_PX * 0.16), int(CANVAS_W_PX * 0.20):int(CANVAS_W_PX * 0.80)] = True
    bot_text_band = np.zeros_like(safe_mask, dtype=bool)
    bot_text_band[int(CANVAS_H_PX * 0.85):int(CANVAS_H_PX * 0.94), int(CANVAS_W_PX * 0.22):int(CANVAS_W_PX * 0.78)] = True
    soldermask = mask_raw.copy()
    soldermask[top_text_band | bot_text_band] = 0

    # 3. 铜皮层 (Copper):
    # 紫油下的暗紫/浅紫对比：仅中等亮度以上纹理铺铜（紫油下呈亮紫色），深紫星空背景保持无铜深紫色
    # 同时必须覆盖全部阻焊开窗区（保证无铅喷锡露银）
    copper_base = (gray > 98).astype(np.uint8) * 255
    copper_base = cv2.morphologyEx(copper_base, cv2.MORPH_CLOSE, np.ones((4, 4), np.uint8))
    copper_base = cv2.morphologyEx(copper_base, cv2.MORPH_OPEN, np.ones((3, 3), np.uint8))
    copper = cv2.bitwise_or(copper_base, soldermask)

    # 应用安全区掩膜
    safe_u8 = (safe_mask.astype(np.uint8)) * 255
    silk = cv2.bitwise_and(silk, safe_u8)
    soldermask = cv2.bitwise_and(soldermask, safe_u8)
    copper = cv2.bitwise_and(copper, safe_u8)

    # 在四边中点 (±29.45mm, 0) 和 (0, ±44.45mm) 添加 3x3px 微型对齐锚点，
    # 锁定包围盒精确为 59.0mm x 89.0mm（距离 60x90mm 板边严格保持 0.5mm 安全间距）
    cx, cy = CANVAS_W_PX // 2, CANVAS_H_PX // 2
    dx_anchor = int(round(29.45 * PX_PER_MM))
    dy_anchor = int(round(44.45 * PX_PER_MM))
    for ax, ay in [(cx - dx_anchor, cy), (cx + dx_anchor, cy), (cx, cy - dy_anchor), (cx, cy + dy_anchor)]:
        for layer_arr in (silk, soldermask, copper):
            layer_arr[ay - 1:ay + 2, ax - 1:ax + 2] = 255

    # 转换为白底(255)黑前景(0) PNG 保存（符合 whiteAsBackgroundColor=True）
    outputs = {
        "silkscreen": 255 - silk,
        "soldermask": 255 - soldermask,
        "copper": 255 - copper,
    }
    paths = {}
    for layer_name, arr in outputs.items():
        p = MONO_DIR / f"{prefix}_{layer_name}.png"
        Image.fromarray(arr, mode="L").save(p, format="PNG", dpi=(DPI, DPI), optimize=True)
        paths[layer_name] = str(p)

    # 生成避开四角焊盘与板框的 3 个铜皮无报错分片 (center / left / right)
    # 坐标系：画布中心 (cx, cy)，物理尺寸 61mm x 91mm
    # center: x in [-20.5, +20.5] (41.0mm), y in [-44.2, +44.2] (88.4mm)
    # left:   x in [-29.2, -20.5] (8.7mm),  y in [-35.5, +35.5] (71.0mm)
    # right:  x in [+20.5, +29.2] (8.7mm),  y in [-35.5, +35.5] (71.0mm)
    cx_f, cy_f = CANVAS_W_PX / 2.0, CANVAS_H_PX / 2.0
    copper_inv = 255 - copper
    zones = {
        "center": (-20.5, 20.5, -44.2, 44.2),
        "left": (-29.2, -20.7, -35.5, 35.5),
        "right": (20.7, 29.2, -35.5, 35.5),
    }
    for zname, (x0_mm, x1_mm, y0_mm, y1_mm) in zones.items():
        px0 = int(round(cx_f + x0_mm * PX_PER_MM))
        px1 = int(round(cx_f + x1_mm * PX_PER_MM))
        py0 = int(round(cy_f - y1_mm * PX_PER_MM))
        py1 = int(round(cy_f - y0_mm * PX_PER_MM))
        crop = copper_inv[py0:py1, px0:px1].copy()
        # 在分片四边中点加 2x2px 锚点确保包围盒精确等于分片尺寸
        ch, cw = crop.shape
        crop[0:2, cw // 2:cw // 2 + 2] = 0
        crop[ch - 2:ch, cw // 2:cw // 2 + 2] = 0
        crop[ch // 2:ch // 2 + 2, 0:2] = 0
        crop[ch // 2:ch // 2 + 2, cw - 2:cw] = 0
        zp = MONO_DIR / f"{prefix}_copper_{zname}.png"
        Image.fromarray(crop, mode="L").save(zp, format="PNG", dpi=(DPI, DPI), optimize=True)
        paths[f"copper_{zname}"] = str(zp)

    # 生成一张紫油+无铅喷锡+白丝印的仿真效果图预览！
    # 模拟色彩：深紫基板 (42, 16, 62), 铺铜紫油 (78, 34, 112), 喷锡露银 (208, 212, 220), 白丝印 (248, 248, 252)
    sim = np.zeros((CANVAS_H_PX, CANVAS_W_PX, 3), dtype=np.uint8)
    sim[:, :] = (42, 16, 62)
    sim[copper > 127] = (78, 34, 112)
    sim[soldermask > 127] = (208, 212, 220)
    sim[silk > 127] = (248, 248, 252)
    sim_path = MONO_DIR / f"{prefix}_purple_hasl_sim.png"
    Image.fromarray(sim, mode="RGB").save(sim_path, format="PNG", dpi=(DPI, DPI), optimize=True)
    paths["sim_preview"] = str(sim_path)
    return paths


def main():
    safe_mask = build_safe_masks()
    front_paths = split_three_layers(OUT_DIR / "front_600dpi.png", "front", safe_mask, is_front=True)
    back_paths = split_three_layers(OUT_DIR / "back_600dpi.png", "back", safe_mask, is_front=False)
    print("MONO_LAYERS_SUCCESS")
    print("FRONT:", front_paths)
    print("BACK:", back_paths)


if __name__ == "__main__":
    main()
