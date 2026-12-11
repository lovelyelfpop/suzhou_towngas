"""Generate the Towngas Home Assistant brand icon assets."""

from __future__ import annotations

from pathlib import Path

from PIL import Image, ImageChops, ImageDraw, ImageFilter, ImageOps


ROOT = Path(__file__).resolve().parents[1]
OUTPUT = ROOT / "custom_components" / "towngas" / "brand"
SIZE = 256
SCALE = 4

FLAME_OUTER = {
    "start": (128, 210),
    "segments": (
        ((102, 206), (82, 191), (79, 166)),
        ((77, 143), (91, 123), (104, 103)),
        ((110, 94), (114, 82), (113, 68)),
        ((128, 82), (139, 100), (143, 120)),
        ((150, 110), (155, 98), (154, 85)),
        ((176, 110), (188, 136), (181, 162)),
        ((176, 190), (154, 207), (128, 210)),
    ),
}

FLAME_INNER = {
    "start": (128, 187),
    "segments": (
        ((113, 184), (102, 173), (104, 158)),
        ((106, 146), (118, 136), (120, 121)),
        ((131, 133), (145, 148), (147, 165)),
        ((149, 177), (141, 186), (128, 187)),
    ),
}


def _cubic_points(
    start: tuple[int, int],
    segments: tuple[tuple[tuple[int, int], ...], ...],
) -> list[tuple[float, float]]:
    points = [start]
    current = start
    for control_1, control_2, end in segments:
        for step in range(1, 25):
            t = step / 24
            inverse = 1 - t
            points.append(
                (
                    inverse**3 * current[0]
                    + 3 * inverse**2 * t * control_1[0]
                    + 3 * inverse * t**2 * control_2[0]
                    + t**3 * end[0],
                    inverse**3 * current[1]
                    + 3 * inverse**2 * t * control_1[1]
                    + 3 * inverse * t**2 * control_2[1]
                    + t**3 * end[1],
                )
            )
        current = end
    return points


def _gradient(
    size: tuple[int, int],
    colors: tuple[str, str],
    *,
    diagonal: bool = False,
) -> Image.Image:
    gradient = Image.linear_gradient("L")
    if diagonal:
        gradient = gradient.rotate(45, resample=Image.Resampling.BICUBIC)
    gradient = gradient.resize(size, Image.Resampling.BICUBIC)
    return ImageOps.colorize(gradient, black=colors[0], white=colors[1]).convert(
        "RGBA"
    )


def _path_svg(path: dict[str, object]) -> str:
    start = path["start"]
    segments = path["segments"]
    commands = [f"M {start[0]} {start[1]}"]
    for control_1, control_2, end in segments:
        commands.append(
            "C "
            f"{control_1[0]} {control_1[1]} "
            f"{control_2[0]} {control_2[1]} "
            f"{end[0]} {end[1]}"
        )
    commands.append("Z")
    return " ".join(commands)


def _write_svg() -> None:
    outer_path = _path_svg(FLAME_OUTER)
    inner_path = _path_svg(FLAME_INNER)
    svg = f"""<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 256 256" role="img" aria-label="Towngas gas flame icon">
  <defs>
    <linearGradient id="badge" x1="28" y1="24" x2="224" y2="238" gradientUnits="userSpaceOnUse">
      <stop stop-color="#0B2B44"/>
      <stop offset="0.58" stop-color="#075867"/>
      <stop offset="1" stop-color="#0A7B76"/>
    </linearGradient>
    <linearGradient id="flame" x1="128" y1="66" x2="128" y2="210" gradientUnits="userSpaceOnUse">
      <stop stop-color="#E9FFF9"/>
      <stop offset="0.48" stop-color="#79F2D6"/>
      <stop offset="1" stop-color="#22C9AE"/>
    </linearGradient>
    <linearGradient id="rim" x1="52" y1="32" x2="207" y2="224" gradientUnits="userSpaceOnUse">
      <stop stop-color="#9BFFEA" stop-opacity="0.82"/>
      <stop offset="0.5" stop-color="#3ADBC1" stop-opacity="0.28"/>
      <stop offset="1" stop-color="#B6FFF1" stop-opacity="0.56"/>
    </linearGradient>
    <filter id="shadow" x="-30%" y="-30%" width="160%" height="170%">
      <feDropShadow dx="0" dy="9" stdDeviation="9" flood-color="#001A25" flood-opacity="0.48"/>
    </filter>
    <filter id="flameShadow" x="-40%" y="-35%" width="180%" height="190%">
      <feDropShadow dx="0" dy="7" stdDeviation="6" flood-color="#001A25" flood-opacity="0.38"/>
    </filter>
  </defs>
  <rect x="12" y="12" width="232" height="232" rx="58" fill="url(#badge)" filter="url(#shadow)"/>
  <rect x="16" y="16" width="224" height="224" rx="54" fill="none" stroke="url(#rim)" stroke-width="3"/>
  <path d="{outer_path} {inner_path}" fill="url(#flame)" fill-rule="evenodd" filter="url(#flameShadow)"/>
</svg>
"""
    (OUTPUT / "icon.svg").write_text(svg, encoding="utf-8")


def _rounded_mask(size: int, box: tuple[int, int, int, int], radius: int):
    mask = Image.new("L", (size, size), 0)
    ImageDraw.Draw(mask).rounded_rectangle(box, radius=radius, fill=255)
    return mask


def _flame_mask(size: int, scale: float) -> Image.Image:
    outer = Image.new("L", (size, size), 0)
    inner = Image.new("L", (size, size), 0)
    outer_points = [
        (round(x * scale), round(y * scale))
        for x, y in _cubic_points(**FLAME_OUTER)
    ]
    inner_points = [
        (round(x * scale), round(y * scale))
        for x, y in _cubic_points(**FLAME_INNER)
    ]
    ImageDraw.Draw(outer).polygon(outer_points, fill=255)
    ImageDraw.Draw(inner).polygon(inner_points, fill=255)
    return ImageChops.subtract(outer, inner)


def _render_png(size: int, output_name: str) -> None:
    canvas_size = size * SCALE
    shape_scale = canvas_size / SIZE
    icon = Image.new("RGBA", (canvas_size, canvas_size), (0, 0, 0, 0))

    badge_mask = _rounded_mask(
        canvas_size,
        (
            round(12 * shape_scale),
            round(12 * shape_scale),
            round(244 * shape_scale),
            round(244 * shape_scale),
        ),
        round(58 * shape_scale),
    )
    badge = _gradient(
        (canvas_size, canvas_size),
        ("#0B2B44", "#0A7B76"),
        diagonal=True,
    )
    icon.alpha_composite(Image.composite(badge, Image.new("RGBA", badge.size), badge_mask))

    draw = ImageDraw.Draw(icon, "RGBA")
    draw.rounded_rectangle(
        (
            round(16 * shape_scale),
            round(16 * shape_scale),
            round(240 * shape_scale),
            round(240 * shape_scale),
        ),
        radius=round(54 * shape_scale),
        outline=(126, 255, 230, 120),
        width=round(3 * shape_scale),
    )

    flame_mask = _flame_mask(canvas_size, shape_scale)
    shadow = Image.new("RGBA", icon.size, (0, 25, 37, 0))
    blur = max(1, round(5 * shape_scale))
    shadow.putalpha(flame_mask.filter(ImageFilter.GaussianBlur(blur)))
    shadow = shadow.filter(ImageFilter.GaussianBlur(blur))
    icon.alpha_composite(shadow, (0, round(7 * shape_scale)))

    flame = _gradient(
        (canvas_size, canvas_size),
        ("#E9FFF9", "#22C9AE"),
    )
    icon.alpha_composite(Image.composite(flame, Image.new("RGBA", flame.size), flame_mask))

    icon = icon.resize((size, size), Image.Resampling.LANCZOS)
    icon.save(OUTPUT / output_name, optimize=True)


def main() -> None:
    OUTPUT.mkdir(parents=True, exist_ok=True)
    _write_svg()
    _render_png(256, "icon.png")
    _render_png(512, "icon@2x.png")


if __name__ == "__main__":
    main()
