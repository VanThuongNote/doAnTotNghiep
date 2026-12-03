import os
from PIL import Image, ImageDraw, ImageFont
from django.conf import settings


def _load_font(size: int, bold: bool = False):
    candidates = (
        [
            "C:/Windows/Fonts/segoeuib.ttf",
            "C:/Windows/Fonts/arialbd.ttf",
            "C:/Windows/Fonts/tahomabd.ttf",
        ]
        if bold
        else [
            "C:/Windows/Fonts/segoeui.ttf",
            "C:/Windows/Fonts/arial.ttf",
            "C:/Windows/Fonts/tahoma.ttf",
        ]
    )
    for path in candidates:
        if os.path.exists(path):
            try:
                return ImageFont.truetype(path, size)
            except Exception:
                pass
    return ImageFont.load_default()


def _wrap_text(draw, text: str, font, max_width: int):
    words = text.split()
    lines = []
    current = ""
    for w in words:
        test = f"{current} {w}".strip()
        bbox = draw.textbbox((0, 0), test, font=font)
        if bbox[2] - bbox[0] <= max_width:
            current = test
        else:
            if current:
                lines.append(current)
            current = w
    if current:
        lines.append(current)
    return lines


def generate_tech_banner(
    rel_path: str,
    title: str,
    subtitle: str,
    tag: str,
    palette: tuple,
    size=(1200, 630),
) -> str:
    """Tạo ảnh banner công nghệ thông tin sắc nét lưu vào MEDIA_ROOT/rel_path."""
    full_path = os.path.join(settings.MEDIA_ROOT, rel_path)
    os.makedirs(os.path.dirname(full_path), exist_ok=True)

    w, h = size
    c1, c2, accent = palette
    img = Image.new("RGB", (w, h), c1)
    draw = ImageDraw.Draw(img, "RGBA")

    for y in range(h):
        ratio = y / max(1, h - 1)
        r = int(c1[0] * (1 - ratio) + c2[0] * ratio)
        g = int(c1[1] * (1 - ratio) + c2[1] * ratio)
        b = int(c1[2] * (1 - ratio) + c2[2] * ratio)
        draw.line([(0, y), (w, y)], fill=(r, g, b, 255))

    grid_color = (255, 255, 255, 18)
    for gx in range(0, w, 60):
        draw.line([(gx, 0), (gx, h)], fill=grid_color, width=1)
    for gy in range(0, h, 60):
        draw.line([(0, gy), (w, gy)], fill=grid_color, width=1)

    draw.ellipse([w - 420, -120, w + 120, 420], fill=(accent[0], accent[1], accent[2], 45))
    draw.ellipse([w - 320, 220, w + 80, 620], fill=(255, 255, 255, 22))
    draw.ellipse([w - 260, 80, w - 40, 300], outline=(accent[0], accent[1], accent[2], 140), width=4)

    nodes = [(w - 350, 140), (w - 220, 140), (w - 160, 220), (w - 280, 320), (w - 140, 380)]
    for i in range(len(nodes) - 1):
        draw.line([nodes[i], nodes[i + 1]], fill=(accent[0], accent[1], accent[2], 130), width=3)
    for nx, ny in nodes:
        draw.ellipse([nx - 8, ny - 8, nx + 8, ny + 8], fill=(accent[0], accent[1], accent[2], 230))

    draw.rounded_rectangle(
        [36, 36, w - 36, h - 36],
        radius=24,
        outline=(255, 255, 255, 45),
        width=2,
    )

    font_tag = _load_font(22, bold=True)
    font_title = _load_font(46, bold=True)
    font_sub = _load_font(25, bold=False)
    font_footer = _load_font(20, bold=True)

    tag_text = f"  {tag.upper()}  "
    tb = draw.textbbox((0, 0), tag_text, font=font_tag)
    tw, th = tb[2] - tb[0] + 24, tb[3] - tb[1] + 18
    draw.rounded_rectangle([76, 78, 76 + tw, 78 + th], radius=12, fill=(accent[0], accent[1], accent[2], 230))
    draw.text((88, 84), tag_text, fill=(15, 23, 42, 255), font=font_tag)

    lines = _wrap_text(draw, title, font_title, w - 260)
    y_text = 165
    for line in lines[:3]:
        draw.text((78, y_text), line, fill=(255, 255, 255, 255), font=font_title)
        y_text += 62

    sub_lines = _wrap_text(draw, subtitle, font_sub, w - 280)
    y_text += 14
    for sline in sub_lines[:2]:
        draw.text((78, y_text), sline, fill=(203, 213, 225, 240), font=font_sub)
        y_text += 38

    draw.rounded_rectangle([76, h - 110, 640, h - 62], radius=10, fill=(15, 23, 42, 165))
    draw.text(
        (96, h - 98),
        "CNTT & Chuyển Đổi Số  •  ĐH Kiến Trúc Đà Nẵng (DAU)",
        fill=(accent[0], accent[1], accent[2], 255),
        font=font_footer,
    )

    img.save(full_path, quality=92)
    return rel_path
