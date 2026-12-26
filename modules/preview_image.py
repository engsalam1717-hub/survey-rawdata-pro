from __future__ import annotations

from pathlib import Path

from PIL import Image, ImageDraw

from .models import SurveyPoint


def render_preview_png(path: Path, points: list[SurveyPoint], *, width: int = 1400, height: int = 900, show_labels: bool = True, show_polygon: bool = True, show_polyline: bool = True, colors: dict[str, str] | None = None) -> Path:
    path.parent.mkdir(parents=True, exist_ok=True)
    colors = colors or {}
    point_color = colors.get('point', '#d9534f')
    polyline_color = colors.get('polyline', '#1f4e79')
    polygon_color = colors.get('polygon_fill', '#eef7ff')
    label_color = colors.get('label', '#222222')
    grid_color = colors.get('grid', '#ececec')

    image = Image.new('RGB', (width, height), 'white')
    draw = ImageDraw.Draw(image)
    for gx in range(40, width, 60):
        draw.line((gx, 20, gx, height - 20), fill=grid_color, width=1)
    for gy in range(40, height, 60):
        draw.line((20, gy, width - 20, gy), fill=grid_color, width=1)

    if not points:
        draw.text((40, 40), 'No preview points available', fill='#666666')
        image.save(path)
        return path

    min_e = min(p.easting for p in points)
    max_e = max(p.easting for p in points)
    min_n = min(p.northing for p in points)
    max_n = max(p.northing for p in points)
    span_e = max(max_e - min_e, 1.0)
    span_n = max(max_n - min_n, 1.0)
    margin = 70
    scale = min((width - 2 * margin) / span_e, (height - 2 * margin) / span_n)

    def map_xy(e: float, n: float):
        x = width / 2 + (e - (min_e + max_e) / 2) * scale
        y = height / 2 - (n - (min_n + max_n) / 2) * scale
        return x, y

    mapped = [map_xy(p.easting, p.northing) for p in points]
    if show_polygon and len(mapped) >= 3:
        draw.polygon(mapped, fill=polygon_color, outline=polyline_color)
    if show_polyline and len(mapped) >= 2:
        line_points = mapped + ([mapped[0]] if len(mapped) >= 3 else [])
        draw.line(line_points, fill=polyline_color, width=3)

    for idx, (pt, (x, y)) in enumerate(zip(points, mapped), start=1):
        r = 4
        draw.ellipse((x-r, y-r, x+r, y+r), fill=point_color, outline=point_color)
        if show_labels:
            draw.text((x + 8, y - 18), pt.point_name, fill=label_color)
            draw.text((x + 8, y + 2), f'Z={pt.elevation:.3f}', fill='#2f5597')
        draw.text((x - 14, y - 16), str(idx), fill='#555555')

    draw.rectangle((20,20,width-20,height-20), outline='#c0c0c0', width=1)
    draw.line((width-70,height-90,width-70,height-150), fill='#222222', width=3)
    draw.polygon([(width-76,height-150),(width-64,height-150),(width-70,height-162)], fill='#222222')
    draw.text((width-78,height-182), 'N', fill='#222222')
    image.save(path)
    return path
