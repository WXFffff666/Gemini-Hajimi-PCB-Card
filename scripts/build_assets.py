import json
import math
import os
from pathlib import Path

import cv2
import ezdxf
import numpy as np
from PIL import Image, ImageCms


WORK_DIR = Path(r"D:\Works")
OUT_DIR = WORK_DIR / "output"
OUT_DIR.mkdir(parents=True, exist_ok=True)

# 优先使用 card_preview.png，若不存在则使用当前目录生成的原图
CANDIDATES = [
    WORK_DIR / "card_preview.png",
    WORK_DIR / "Gemini_Generated_Image_6ddco36ddco36ddc.jpeg",
]
SRC_PATH = next((p for p in CANDIDATES if p.exists()), None)
if SRC_PATH is None:
    raise FileNotFoundError("未找到 card_preview.png 或源图文件")

DPI = 600
MM_PER_INCH = 25.4
PX_PER_MM = DPI / MM_PER_INCH  # 23.622047244

BOARD_W_MM = 60.0
BOARD_H_MM = 90.0
CORNER_R_MM = 3.0
BLEED_MM = 0.5

CANVAS_W_MM = BOARD_W_MM + 2 * BLEED_MM  # 61.0
CANVAS_H_MM = BOARD_H_MM + 2 * BLEED_MM  # 91.0
CANVAS_W_PX = round(CANVAS_W_MM * PX_PER_MM)  # 1441
CANVAS_H_PX = round(CANVAS_H_MM * PX_PER_MM)  # 2150

HOLE_X_MM = 24.0  # 30.0 - 6.0
HOLE_Y_MM = 39.0  # 45.0 - 6.0
HOLE_DRILL_MM = 3.0
HOLE_PAD_MM = 5.0


def detect_card_bbox(img_bgr: np.ndarray, x_start: int, x_end: int):
    """检测半幅图像中的紫色卡片外边界 (x, y, w, h)。"""
    sub = img_bgr[:, x_start:x_end]
    b, g, r = cv2.split(sub.astype(np.int16))
    purple_score = (r + b) / 2.0 - g
    mask = (purple_score > 12).astype(np.uint8)
    kernel = np.ones((15, 15), np.uint8)
    mask = cv2.morphologyEx(mask, cv2.MORPH_CLOSE, kernel)
    mask = cv2.morphologyEx(mask, cv2.MORPH_OPEN, kernel)
    num, _, stats, _ = cv2.connectedComponentsWithStats(mask)
    if num <= 1:
        raise RuntimeError("未能检测到卡片连通域")
    best = 1 + int(np.argmax(stats[1:, cv2.CC_STAT_AREA]))
    bx, by, bw, bh, _ = stats[best]
    return x_start + int(bx), int(by), int(bw), int(bh)


def detect_corner_rings(card_bgr: np.ndarray):
    """
    检测卡片四角金属圆环的精确中心坐标 (TL, TR, BL, BR)。
    先用 HoughCircles 检测，再用对称性校验并回退/精修异常点。
    """
    bh, bw = card_bgr.shape[:2]
    gray = cv2.cvtColor(card_bgr, cv2.COLOR_BGR2GRAY)
    rois = {
        "TL": (0, int(bw * 0.20), 0, int(bh * 0.15)),
        "TR": (int(bw * 0.80), bw, 0, int(bh * 0.15)),
        "BL": (0, int(bw * 0.20), int(bh * 0.85), bh),
        "BR": (int(bw * 0.80), bw, int(bh * 0.85), bh),
    }
    found = {}
    for name, (cx0, cx1, cy0, cy1) in rois.items():
        roi = cv2.GaussianBlur(gray[cy0:cy1, cx0:cx1], (5, 5), 1.0)
        # 优先在最靠近角落的区域找亮环
        circles = cv2.HoughCircles(
            roi,
            cv2.HOUGH_GRADIENT,
            dp=1.1,
            minDist=20,
            param1=80,
            param2=18,
            minRadius=14,
            maxRadius=30,
        )
        if circles is not None:
            # 选择最靠近外角顶点的圆
            corner_x = 0 if "L" in name else (cx1 - cx0)
            corner_y = 0 if "T" in name else (cy1 - cy0)
            best_c = min(
                circles[0],
                key=lambda c: math.hypot(c[0] - corner_x, c[1] - corner_y),
            )
            found[name] = (cx0 + float(best_c[0]), cy0 + float(best_c[1]))

    # 对称性校验：如果某个角未检测到或偏离对称位置超过 8px，用其他三个角推算
    if len(found) >= 3:
        if "TL" in found and "TR" in found:
            y_top = 0.5 * (found["TL"][1] + found["TR"][1])
            x_left = found["TL"][0]
            x_right = found["TR"][0]
        else:
            x_left = found.get("TL", found.get("BL"))[0]
            x_right = found.get("TR", found.get("BR"))[0]
            y_top = found.get("TL", found.get("TR"))[1]

        if "BL" in found and "BR" in found:
            y_bot = 0.5 * (found["BL"][1] + found["BR"][1])
        else:
            y_bot = found.get("BL", found.get("BR"))[1]

        expected = {
            "TL": (x_left, y_top),
            "TR": (x_right, y_top),
            "BL": (x_left, y_bot),
            "BR": (x_right, y_bot),
        }
        for k, exp_pt in expected.items():
            if k not in found or math.hypot(found[k][0] - exp_pt[0], found[k][1] - exp_pt[1]) > 8.0:
                found[k] = exp_pt

    return found


def sample_edge_purple_color(card_bgr: np.ndarray) -> tuple[int, int, int]:
    """采样卡片外缘深紫色底色（避开圆角与高光边框）。"""
    h, w = card_bgr.shape[:2]
    samples = np.vstack(
        [
            card_bgr[6:14, int(w * 0.3):int(w * 0.7)].reshape(-1, 3),
            card_bgr[h - 14:h - 6, int(w * 0.3):int(w * 0.7)].reshape(-1, 3),
            card_bgr[int(h * 0.3):int(h * 0.7), 6:14].reshape(-1, 3),
            card_bgr[int(h * 0.3):int(h * 0.7), w - 14:w - 6].reshape(-1, 3),
        ]
    )
    med = np.median(samples, axis=0)
    return int(med[0]), int(med[1]), int(med[2])


def boost_dark_purple_uv_compensation(rgb_img: np.ndarray, boost_pct: float = 0.065) -> np.ndarray:
    """
    适度提亮暗紫背景（约 6.5%），补偿 UV 彩印在白油基板上的吸墨偏暗问题，
    同时保护高光（人物肤色/白色线条）不过曝。
    """
    arr = rgb_img.astype(np.float32) / 255.0
    # 阴影权重：越暗的区域提亮越多，高光几乎不变
    luma = 0.2126 * arr[..., 0] + 0.7152 * arr[..., 1] + 0.0722 * arr[..., 2]
    shadow_weight = np.clip(1.0 - luma, 0.0, 1.0) ** 1.4
    lifted = arr + boost_pct * shadow_weight[..., None] * (1.0 - arr)
    # 轻微伽马校正 (gamma=0.95) 保持色彩通透
    lifted = np.clip(lifted, 0.0, 1.0) ** 0.96
    return np.clip(np.round(lifted * 255.0), 0, 255).astype(np.uint8)


def align_and_render_card(card_bgr: np.ndarray, rings: dict, out_path: Path, mirror_out_path: Path | None = None):
    """
    将卡片四角圆环精确映射到目标 61mm x 91mm (1441 x 2150 px @ 600 DPI) 画布上的
    (±24.0mm, ±39.0mm)，外圈用深紫色无缝填充作为安全边距与 0.5mm 出血。
    """
    bh, bw = card_bgr.shape[:2]
    bg_bgr = sample_edge_purple_color(card_bgr)

    # 先去掉原图最外侧 8px 可能存在的抗锯齿阴影边，用纯正紫底色替代
    clean_card = card_bgr.copy()
    clean_card[:8, :] = bg_bgr
    clean_card[-8:, :] = bg_bgr
    clean_card[:, :8] = bg_bgr
    clean_card[:, -8:] = bg_bgr

    # 目标画布中四个孔心的像素坐标（画布中心为 (CANVAS_W_PX/2, CANVAS_H_PX/2)）
    cx = CANVAS_W_PX / 2.0
    cy = CANVAS_H_PX / 2.0
    dx_px = HOLE_X_MM * PX_PER_MM
    dy_px = HOLE_Y_MM * PX_PER_MM

    src_pts = np.float32(
        [
            rings["TL"],
            rings["TR"],
            rings["BL"],
            rings["BR"],
        ]
    )
    dst_pts = np.float32(
        [
            [cx - dx_px, cy - dy_px],
            [cx + dx_px, cy - dy_px],
            [cx - dx_px, cy + dy_px],
            [cx + dx_px, cy + dy_px],
        ]
    )

    M = cv2.getPerspectiveTransform(src_pts, dst_pts)
    warped_bgr = cv2.warpPerspective(
        clean_card,
        M,
        (CANVAS_W_PX, CANVAS_H_PX),
        flags=cv2.INTER_LANCZOS4,
        borderMode=cv2.BORDER_CONSTANT,
        borderValue=bg_bgr,
    )

    # 计算实际对齐误差
    transformed = cv2.perspectiveTransform(src_pts.reshape(-1, 1, 2), M).reshape(-1, 2)
    errors_mm = [
        float(math.hypot(t[0] - d[0], t[1] - d[1]) / PX_PER_MM)
        for t, d in zip(transformed, dst_pts)
    ]

    # BGR -> RGB + UV 吸墨提亮补偿
    rgb = cv2.cvtColor(warped_bgr, cv2.COLOR_BGR2RGB)
    rgb = boost_dark_purple_uv_compensation(rgb, boost_pct=0.065)

    # 嵌入标准 sRGB ICC profile 并保存 600 DPI PNG
    srgb_profile = ImageCms.createProfile("sRGB")
    icc_bytes = ImageCms.ImageCmsProfile(srgb_profile).tobytes()

    pil_img = Image.fromarray(rgb, mode="RGB")
    pil_img.save(out_path, format="PNG", dpi=(DPI, DPI), icc_profile=icc_bytes, optimize=True)

    if mirror_out_path is not None:
        pil_mirror = pil_img.transpose(Image.Transpose.FLIP_LEFT_RIGHT)
        pil_mirror.save(mirror_out_path, format="PNG", dpi=(DPI, DPI), icc_profile=icc_bytes, optimize=True)

    return {
        "ring_centers_src_px": {k: [round(v[0], 2), round(v[1], 2)] for k, v in rings.items()},
        "max_alignment_error_mm": round(max(errors_mm), 4),
        "canvas_px": [CANVAS_W_PX, CANVAS_H_PX],
        "canvas_mm": [CANVAS_W_MM, CANVAS_H_MM],
        "dpi": DPI,
        "bg_sample_bgr": list(bg_bgr),
    }


def generate_board_outline_dxf(dxf_path: Path):
    """
    生成 60mm x 90mm, 圆角 R3.0mm, 中心 (0, 0) 的闭合 DXF 板框，
    并在 HOLES_REF 层标注四角 (±24.0, ±39.0) 孔位参考。
    """
    doc = ezdxf.new("R2010")
    doc.units = ezdxf.units.MM
    msp = doc.modelspace()

    hw = BOARD_W_MM / 2.0  # 30.0
    hh = BOARD_H_MM / 2.0  # 45.0
    r = CORNER_R_MM        # 3.0
    # 90度圆弧凸度 bulge = tan(pi/8) = sqrt(2) - 1
    bulge = math.tan(math.pi / 8.0)

    # 逆时针闭合圆角矩形顶点 (x, y, start_width, end_width, bulge)
    # 直线段 bulge=0，圆弧段 bulge=+0.41421356
    pts = [
        (-hw + r, -hh, 0, 0, 0.0),
        (hw - r, -hh, 0, 0, bulge),
        (hw, -hh + r, 0, 0, 0.0),
        (hw, hh - r, 0, 0, bulge),
        (hw - r, hh, 0, 0, 0.0),
        (-hw + r, hh, 0, 0, bulge),
        (-hw, hh - r, 0, 0, 0.0),
        (-hw, -hh + r, 0, 0, bulge),
    ]
    doc.layers.add("BOARD_OUTLINE", color=7)
    msp.add_lwpolyline(pts, format="xyseb", close=True, dxfattribs={"layer": "BOARD_OUTLINE"})

    # 孔位参考层
    doc.layers.add("HOLES_REF", color=1)
    for sx in (-1.0, 1.0):
        for sy in (-1.0, 1.0):
            hx, hy = sx * HOLE_X_MM, sy * HOLE_Y_MM
            msp.add_circle((hx, hy), radius=HOLE_DRILL_MM / 2.0, dxfattribs={"layer": "HOLES_REF"})
            msp.add_circle((hx, hy), radius=HOLE_PAD_MM / 2.0, dxfattribs={"layer": "HOLES_REF"})

    doc.saveas(dxf_path)


def main():
    img_bgr = cv2.imread(str(SRC_PATH))
    if img_bgr is None:
        raise RuntimeError(f"无法读取图像: {SRC_PATH}")
    h, w = img_bgr.shape[:2]

    # 检测左右卡片
    lx, ly, lw, lh = detect_card_bbox(img_bgr, 0, w // 2)
    rx, ry, rw, rh = detect_card_bbox(img_bgr, w // 2, w)

    front_raw = img_bgr[ly:ly + lh, lx:lx + lw]
    back_raw = img_bgr[ry:ry + rh, rx:rx + rw]

    cv2.imwrite(str(OUT_DIR / "front_raw.png"), front_raw)
    cv2.imwrite(str(OUT_DIR / "back_raw.png"), back_raw)

    front_rings = detect_corner_rings(front_raw)
    back_rings = detect_corner_rings(back_raw)

    front_info = align_and_render_card(
        front_raw,
        front_rings,
        OUT_DIR / "front_600dpi.png",
    )
    back_info = align_and_render_card(
        back_raw,
        back_rings,
        OUT_DIR / "back_600dpi.png",
        mirror_out_path=OUT_DIR / "back_600dpi_mirror.png",
    )

    dxf_path = OUT_DIR / "board_outline.dxf"
    generate_board_outline_dxf(dxf_path)

    spec = {
        "source_image": str(SRC_PATH),
        "source_size_px": [w, h],
        "board": {
            "width_mm": BOARD_W_MM,
            "height_mm": BOARD_H_MM,
            "corner_radius_mm": CORNER_R_MM,
            "bleed_mm": BLEED_MM,
            "origin": [0.0, 0.0],
        },
        "holes": [
            {"id": "TL", "x_mm": -HOLE_X_MM, "y_mm": HOLE_Y_MM, "drill_mm": HOLE_DRILL_MM, "pad_mm": HOLE_PAD_MM},
            {"id": "TR", "x_mm": HOLE_X_MM, "y_mm": HOLE_Y_MM, "drill_mm": HOLE_DRILL_MM, "pad_mm": HOLE_PAD_MM},
            {"id": "BL", "x_mm": -HOLE_X_MM, "y_mm": -HOLE_Y_MM, "drill_mm": HOLE_DRILL_MM, "pad_mm": HOLE_PAD_MM},
            {"id": "BR", "x_mm": HOLE_X_MM, "y_mm": -HOLE_Y_MM, "drill_mm": HOLE_DRILL_MM, "pad_mm": HOLE_PAD_MM},
        ],
        "front": front_info,
        "back": back_info,
        "notes": {
            "lceda_bottom_silkscreen_mirror": "在立创EDA专业版中，底层(Bottom)丝印/彩印在编辑区从顶面透视查看时为水平镜像，在3D视图背面查看时为正向可读。使用官方API或导入图片到底层时，默认传入正向图 back_600dpi.png 并在3D视图核验；若底层工具链不自动镜像，则改用 back_600dpi_mirror.png。"
        },
    }
    with open(OUT_DIR / "layout_spec.json", "w", encoding="utf-8") as f:
        json.dump(spec, f, ensure_ascii=False, indent=2)

    print("BUILD_ASSETS_SUCCESS")
    print(json.dumps(spec, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
