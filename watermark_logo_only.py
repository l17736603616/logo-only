#!/usr/bin/env python3
"""
水印替换程序（仅logo部分） v2.0
────────────────────────────────────────────────────────────────
跟主程序 watermark_replacer.py 处理的是同一类水印卡片，但这个版本只做
一件事：替换原图里【logo+标题】这一块蓝色条（也就是顶部 header），其余
内容——无论是中间的灰色信息行，还是图片其他任何部分（包括如果原图本
来就带着底部"维保单位"条）——全部原样保留，不裁剪、不新增、不缩放
画布。

v1.x 早期版本曾经尝试在底部新增一条"维保单位"信息条，但围绕这条新增
内容该贴在哪、要不要裁剪原图、会不会留白/悬浮，来回调整了几轮还是不
够顺手，所以这一版直接把这部分去掉——只做"换 logo+标题"这一件事，
其余原图内容保持原样最简单、最不容易出错。

检测逻辑跟主程序保持同步：包括 v3.6 的蓝色信号精修右边界、v3.10 的
深色工作服误判修复、v3.11 针对蓝色电机/油泵等高饱和度蓝色背景的几何
比例兜底校验，全部沿用，确保跟主程序一样稳健。

依赖：pip install Pillow numpy
用法：
  python watermark_logo_only.py photo.jpg --site "..."
  python watermark_logo_only.py *.jpg --site "..." -o ./output

也可以不传 --site，直接编辑同目录下的 config.txt，然后双击程序或把
图片拖到程序图标上即可。
────────────────────────────────────────────────────────────────
"""

import sys, os, glob, argparse
import numpy as np
from PIL import Image, ImageDraw, ImageFont

if getattr(sys, "frozen", False):
    _DIR = os.path.dirname(os.path.abspath(sys.executable))
else:
    _DIR = os.path.dirname(os.path.abspath(__file__))

# header 素材图属于内置资源，参见主程序 v3.8 的说明：PyInstaller --onefile
# 用 --add-data 打进 exe 后运行时解压到 sys._MEIPASS，并不在 exe 旁边。
_RES_DIR = getattr(sys, "_MEIPASS", _DIR)

DEFAULT_HEADER = os.path.join(_RES_DIR, "header_tongfangtaider.jpg")
DEFAULT_OUT    = os.path.join(_DIR, "output")
CONFIG_PATH    = os.path.join(_DIR, "config.txt")

BLUE = (22, 110, 253)        # 品牌蓝（从原素材图采样得到）
WHITE_TEXT = (255, 255, 255)

FONT_CANDIDATES = [
    r"C:\Windows\Fonts\msyhbd.ttc",
    r"C:\Windows\Fonts\msyh.ttc",
    r"C:\Windows\Fonts\simhei.ttf",
    "/usr/share/fonts/opentype/noto/NotoSansCJK-Bold.ttc",
    "/usr/share/fonts/truetype/wqy/wqy-zenhei.ttc",
]


def resolve_font(font_arg):
    candidates = ([font_arg] if font_arg else []) + FONT_CANDIDATES
    for p in candidates:
        if p and os.path.exists(p):
            return p
    print("错误：找不到可用的中文字体文件，请用 --font 指定一个 .ttf/.ttc 路径")
    pause_if_frozen()
    sys.exit(1)


def pause_if_frozen():
    if getattr(sys, "frozen", False):
        try:
            input("\n按回车键关闭窗口...")
        except Exception:
            pass


def load_config():
    cfg = {}
    if os.path.exists(CONFIG_PATH):
        with open(CONFIG_PATH, "r", encoding="utf-8-sig") as f:
            for line in f:
                line = line.strip()
                if not line or line.startswith("#") or "=" not in line:
                    continue
                k, v = line.split("=", 1)
                cfg[k.strip()] = v.strip()
    return cfg


def write_config_template():
    with open(CONFIG_PATH, "w", encoding="utf-8") as f:
        f.write("# 在下面填好顶部标题并保存，以后双击程序或把图片拖到程序图标上即可自动使用。\n")
        f.write("# 命令行传了 --site 时，会优先用命令行的值，忽略这里的设置。\n")
        f.write("site=请将此处改成顶部标题，例如：中国农业银行北方数据中心\n")


# ════════════════════════════════════════════════════════════════
# 检测：只找顶部 logo+标题 蓝色条的位置
# ════════════════════════════════════════════════════════════════

# 判定"是否够蓝"的阈值。40 太低，深蓝色/藏青色工作服的 b-r 差值也能到
# 40~65 之间会被误判；真正卡片蓝色 b-r 差值普遍在 100 以上，80 能稳妥
# 区分两者（详见主程序 v3.10 的说明）。
BLUE_DIFF_THRESH = 80


def find_header(arr, w, h):
    """
    返回 header_box = (x1,y1,x2,y2)：顶部 logo+标题 蓝色条的位置。
    检测不到时返回 None。

    如果原图其实带着不止一段蓝色区域（比如本来就有完整的底部维保单位
    条），这里只取第一段（也就是顶部 header），其余蓝色区域不处理、
    不影响——这一版的设计就是只换 header，原图别的部分原样保留。
    """
    search_x2 = int(w * 0.65)
    search_y1 = int(h * 0.50)

    card_rows = []
    for y in range(search_y1, h):
        row = arr[y, 5:search_x2].astype(float)
        r, g, b = row[:,0], row[:,1], row[:,2]
        mn = np.minimum(np.minimum(r,g),b)
        mx = np.maximum(np.maximum(r,g),b)
        mask = ((mn > 130) & (mx-mn < 70)) | \
               ((b-r > 25) & (mn > 100))   | \
               ((b-r > 60) & (b > 150))
        if mask.mean() > 0.40:
            card_rows.append(y)

    if not card_rows:
        return None

    runs, s = [], card_rows[0]
    for i in range(1, len(card_rows)):
        if card_rows[i] - card_rows[i-1] > 30:
            runs.append((s, card_rows[i-1]))
            s = card_rows[i]
    runs.append((s, card_rows[-1]))

    merged = [list(runs[0])]
    for r in runs[1:]:
        if r[0] - merged[-1][1] < 50:
            merged[-1][1] = r[1]
        else:
            merged.append(list(r))

    cy1, cy2 = max(merged, key=lambda r: r[1]-r[0])
    if cy2 - cy1 < h * 0.05:
        return None

    col_scores = []
    for x in range(0, search_x2):
        col = arr[cy1:cy2, x].astype(float)
        r, g, b = col[:,0], col[:,1], col[:,2]
        mn = np.minimum(np.minimum(r,g),b)
        mx = np.maximum(np.maximum(r,g),b)
        mask = ((mn > 130) & (mx-mn < 70)) | \
               ((b-r > 25) & (mn > 100))   | \
               ((b-r > 60) & (b > 150))
        col_scores.append(mask.mean())
    col_scores = np.array(col_scores)
    light_cols = np.where(col_scores > 0.35)[0]
    if len(light_cols) == 0:
        return None

    # 跟行方向一样做 runs+merge，取最长连续段作为左右边界，避免孤立
    # 噪声列（图片边缘渐晕等）被误当成边界（参见主程序 v3.7）。
    col_runs, cs = [], int(light_cols[0])
    for i in range(1, len(light_cols)):
        if light_cols[i] - light_cols[i-1] > 30:
            col_runs.append((cs, int(light_cols[i-1])))
            cs = int(light_cols[i])
    col_runs.append((cs, int(light_cols[-1])))

    col_merged = [list(col_runs[0])]
    for r in col_runs[1:]:
        if r[0] - col_merged[-1][1] < 50:
            col_merged[-1][1] = r[1]
        else:
            col_merged.append(list(r))

    cx1, cx2 = max(col_merged, key=lambda r: r[1]-r[0])
    cx2 += 1

    # 在卡片范围内逐行扫描蓝色，定位 header 蓝色条的精确垂直范围。
    # 只取第一段（不管原图后面是否还有其他蓝色区域，比如已有的底部
    # 维保单位条——那部分不归这一版处理，原样留着）。
    blue_zones = []
    in_blue, zone_s = False, None
    for y in range(cy1, cy2):
        row = arr[y, cx1:cx2].astype(int)
        blue_r = np.mean(row[:,2] - row[:,0] > BLUE_DIFF_THRESH)
        is_blue = blue_r > 0.35
        if is_blue and not in_blue:
            zone_s = y
            in_blue = True
        elif not is_blue and in_blue:
            blue_zones.append((zone_s, y))
            in_blue = False
    if in_blue and zone_s:
        blue_zones.append((zone_s, cy2))

    if not blue_zones:
        return None

    gap_thresh = max(40, int(h * 0.015))
    merged_zones = [list(blue_zones[0])]
    for z in blue_zones[1:]:
        if z[0] - merged_zones[-1][1] < gap_thresh:
            merged_zones[-1][1] = z[1]
        else:
            merged_zones.append(list(z))
    blue_zones = merged_zones

    top_y1, top_y2 = blue_zones[0]

    # 用蓝色信号精修 header 的右边界（同主程序 v3.6），排除背景物体
    # 被宽泛亮度判定误带进来的情况。左边界这批图通常没有 bar 可用作
    # 可靠信号校验，沿用列方向 runs+merge 的结果。
    right = cx1
    for x in range(cx1, cx2):
        col = arr[top_y1:top_y2, x].astype(int)
        if np.mean(col[:, 2] - col[:, 0] > BLUE_DIFF_THRESH) > 0.5:
            right = x
    header_cx2 = right + 1
    if header_cx2 - cx1 < (cx2 - cx1) * 0.3:
        header_cx2 = cx2

    # 宽度合理性校验：蓝色信号失效时的兜底方案（同主程序 v3.11）。如果
    # 背景本身就是一台高饱和度蓝色的设备（比如蓝色电机/油泵），蓝色通
    # 道差异这个信号会被背景污染，校验出的右边界比卡片实际边缘宽出一
    # 截。改用一个跟颜色无关的几何约束兜底：同一品牌的水印卡片，
    # "宽度 / header 高度"这个比例非常稳定，在全部已知样本上测得集中
    # 在 4.28 左右（卡片贴着照片边缘的特例最高到 4.44，仍在容差范围
    # 内）。如果校验出的宽度明显超出按这个比例推算出的预期宽度（超过
    # 8%），就改用推算值，不再相信蓝色信号。
    header_h = top_y2 - top_y1
    expected_w = header_h * 4.28
    if (header_cx2 - cx1) > expected_w * 1.08:
        header_cx2 = cx1 + round(expected_w)

    return (cx1, top_y1, header_cx2, top_y2)


# ════════════════════════════════════════════════════════════════
# 素材 + 文字渲染（跟主程序完全一致）
# ════════════════════════════════════════════════════════════════

def extract_logo(header_img):
    arr = np.array(header_img.convert("RGB"))
    h, w = arr.shape[:2]
    y = h // 2
    row = arr[y].astype(int)
    is_white = np.minimum(np.minimum(row[:,0],row[:,1]),row[:,2]) > 200
    is_blue  = (row[:,2] - row[:,0] > 60)
    edge = None
    for x in range(w-1):
        if is_white[x] and is_blue[x+1]:
            edge = x+1
            break
    if edge is None:
        edge = int(w*0.23)
    return header_img.crop((0, 0, edge, h))


def _text_size(draw, text, font):
    bbox = draw.textbbox((0, 0), text, font=font)
    return bbox[2]-bbox[0], bbox[3]-bbox[1], bbox[1]


def fit_text_lines(draw, text, max_w, max_h, font_path, max_size=300, min_size=14):
    size = max_size
    while size >= min_size:
        font = ImageFont.truetype(font_path, size)
        tw, th, _ = _text_size(draw, text, font)
        if tw <= max_w and th <= max_h:
            return font, [text], th
        size -= 2

    n = len(text)
    if n < 2:
        font = ImageFont.truetype(font_path, min_size)
        return font, [text], _text_size(draw, text, font)[1]

    best = None
    for split in range(max(1, n//2 - 4), min(n-1, n//2 + 5)):
        l1, l2 = text[:split], text[split:]
        size = max_size
        while size >= min_size:
            font = ImageFont.truetype(font_path, size)
            w1, h1, _ = _text_size(draw, l1, font)
            w2, h2, _ = _text_size(draw, l2, font)
            line_gap = int(size * 0.25)
            total_h = h1 + h2 + line_gap
            if w1 <= max_w and w2 <= max_w and total_h <= max_h:
                cand = (size, l1, l2, font, h1, h2, line_gap)
                if best is None or cand[0] > best[0]:
                    best = cand
                break
            size -= 2

    if best is None:
        split = n // 2
        font = ImageFont.truetype(font_path, min_size)
        return font, [text[:split], text[split:]], _text_size(draw, text[:split], font)[1]

    size, l1, l2, font, h1, h2, line_gap = best
    return font, [l1, l2], (h1, h2, line_gap)


def render_header(box_w, box_h, logo_img, title_text, font_path):
    img = Image.new("RGB", (box_w, box_h), BLUE)
    logo_w = max(1, int(logo_img.width * box_h / logo_img.height))
    logo_resized = logo_img.resize((logo_w, box_h), Image.LANCZOS)
    img.paste(logo_resized, (0, 0))

    draw = ImageDraw.Draw(img)
    pad_x = max(10, int(box_w * 0.015))
    text_x0 = logo_w + pad_x
    max_w = box_w - text_x0 - pad_x
    max_h = int(box_h * 0.82)

    font, lines, hinfo = fit_text_lines(draw, title_text, max_w, max_h, font_path)

    if len(lines) == 1:
        tw, th, off = _text_size(draw, lines[0], font)
        y = (box_h - th) // 2 - off
        draw.text((text_x0, y), lines[0], font=font, fill=WHITE_TEXT)
    else:
        h1, h2, gap = hinfo
        total = h1 + h2 + gap
        y0 = (box_h - total) // 2
        _, _, off1 = _text_size(draw, lines[0], font)
        _, _, off2 = _text_size(draw, lines[1], font)
        draw.text((text_x0, y0 - off1), lines[0], font=font, fill=WHITE_TEXT)
        draw.text((text_x0, y0 + h1 + gap - off2), lines[1], font=font, fill=WHITE_TEXT)
    return img


# ════════════════════════════════════════════════════════════════
# 单图处理：只替换 header，原图其余部分原样保留
# ════════════════════════════════════════════════════════════════

def process_image(input_path, output_path, logo_img, site_text, font_path):
    try:
        img = Image.open(input_path).convert("RGB")
        arr = np.array(img)
        w, h = img.size
        print(f"  尺寸: {w}×{h}")

        header_box = find_header(arr, w, h)
        if header_box is None:
            print("  ⚠ 未检测到顶部水印区域，跳过")
            return False

        hx1, hy1, hx2, hy2 = header_box
        print(f"  顶部: ({hx1},{hy1})-({hx2},{hy2})  {hx2-hx1}×{hy2-hy1}px")

        header_img = render_header(hx2-hx1, hy2-hy1, logo_img, site_text, font_path)

        out = img.copy()
        out.paste(header_img, (hx1, hy1))

        os.makedirs(os.path.dirname(os.path.abspath(output_path)), exist_ok=True)
        out.save(output_path, quality=95)
        print(f"  ✓ {output_path}")
        return True

    except Exception as e:
        import traceback
        print(f"  ✗ 失败: {e}")
        traceback.print_exc()
        return False


# ════════════════════════════════════════════════════════════════
# 主程序
# ════════════════════════════════════════════════════════════════

def main():
    parser = argparse.ArgumentParser(
        description="同方泰德水印替换工具（仅logo部分）v2.0 —— 只替换顶部logo+标题，原图其余内容原样保留",
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog="""
示例:
  python watermark_logo_only.py photo.jpg --site "中国农业银行北方数据中心"
  python watermark_logo_only.py *.jpg --site "..." -o ./my_output

也可以不传 --site，直接编辑程序所在目录下的 config.txt 后双击运行，
或把图片/文件夹直接拖到 exe 图标上。
        """)
    parser.add_argument("inputs",            nargs="*",              help="输入图片（支持 *.jpg 通配符，也可以拖拽到exe图标上）")
    parser.add_argument("-o","--output-dir", default=DEFAULT_OUT,    help="输出目录（默认: ./output）")
    parser.add_argument("--suffix",          default="",             help="文件名后缀")
    parser.add_argument("--header",          default=DEFAULT_HEADER, help="顶部素材图（仅用于裁出logo，标题文字请用--site指定）")
    parser.add_argument("--site",            default=None,           help="顶部标题文字，不传则读取 config.txt 里的 site=")
    parser.add_argument("--font",            default=None,           help="中文字体文件路径(.ttf/.ttc)，不传则自动从常见路径里找")
    args = parser.parse_args()

    cfg = load_config()
    site = args.site or cfg.get("site")

    if not site or site.startswith("请将此处") or "请填写" in (site or ""):
        if not os.path.exists(CONFIG_PATH):
            write_config_template()
        print("提示：还没有设置顶部标题(site)。")
        print(f"已在程序所在目录生成配置文件：{CONFIG_PATH}")
        print("请用记事本打开它，把 site= 后面改成你需要的文字并保存，")
        print("然后重新双击程序，或把图片拖到程序图标上即可（也可以用 --site 命令行参数）。")
        pause_if_frozen()
        sys.exit(1)

    EXT = {".jpg",".jpeg",".png",".bmp",".webp"}
    files = []
    for p in args.inputs:
        matched = glob.glob(p)
        files.extend(matched if matched else ([p] if os.path.isfile(p) else []))
    files = [f for f in files if os.path.splitext(f)[1].lower() in EXT]

    if not files:
        print("错误：没有找到有效图片。")
        print("请把图片文件直接拖到本程序的图标上，或在命令行里传入图片路径。")
        pause_if_frozen()
        sys.exit(1)

    if not os.path.exists(args.header):
        print(f"错误：顶部素材图不存在 → {args.header}")
        pause_if_frozen()
        sys.exit(1)

    font_path = resolve_font(args.font)
    header_src = Image.open(args.header).convert("RGB")
    logo_img = extract_logo(header_src)
    os.makedirs(args.output_dir, exist_ok=True)

    print(f"字体:       {font_path}")
    print(f"Logo 尺寸:  {logo_img.size[0]}×{logo_img.size[1]}")
    print(f"标题文字:   {site}")
    print(f"输出目录:   {os.path.abspath(args.output_dir)}")
    print(f"共 {len(files)} 张\n{'─'*40}")

    ok = fail = 0
    for i, src in enumerate(files, 1):
        print(f"[{i}/{len(files)}] {os.path.basename(src)}")
        base, ext = os.path.splitext(os.path.basename(src))
        dst = os.path.join(args.output_dir, base + args.suffix + ext)
        if process_image(src, dst, logo_img, site, font_path):
            ok += 1
        else:
            fail += 1

    print(f"{'─'*40}\n完成：成功 {ok} 张，失败 {fail} 张")
    print(f"输出目录：{os.path.abspath(args.output_dir)}")
    pause_if_frozen()


if __name__ == "__main__":
    try:
        main()
    except SystemExit:
        raise
    except Exception:
        import traceback
        traceback.print_exc()
        pause_if_frozen()
        sys.exit(1)
