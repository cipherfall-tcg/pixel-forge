"""Reproduce Pixel Forge's original pixel-art application icon and native sizes."""

from pathlib import Path

from PIL import Image, ImageDraw

ROOT = Path(__file__).resolve().parents[1]


def main():
    image = Image.new("RGBA", (64, 64))
    draw = ImageDraw.Draw(image)
    draw.rounded_rectangle((1, 1, 62, 62), radius=12, fill="#060b18", outline="#20526d", width=2)
    draw.line((8, 49, 55, 49), fill="#162c46", width=2)
    # An anvil and stepped pedestal, shaded in Cipherfall navy and steel blue.
    draw.polygon(
        [
            (9, 35),
            (54, 35),
            (49, 41),
            (39, 41),
            (37, 49),
            (46, 51),
            (46, 55),
            (18, 55),
            (18, 51),
            (26, 49),
            (24, 41),
            (15, 41),
        ],
        fill="#294865",
    )
    draw.rectangle((13, 35, 51, 37), fill="#b8dbea")
    draw.rectangle((18, 38, 45, 39), fill="#5586a2")
    draw.rectangle((27, 42, 30, 48), fill="#5586a2")
    draw.rectangle((20, 52, 44, 53), fill="#6c9db9")
    # Artwork being forged: a faceted pixel tile, cyan on one side and magenta on the other.
    draw.polygon([(20, 17), (31, 11), (43, 17), (43, 29), (32, 35), (20, 29)], fill="#071421")
    draw.polygon([(22, 18), (31, 13), (40, 18), (31, 23)], fill="#8df8ff")
    draw.polygon([(22, 20), (30, 25), (30, 32), (22, 28)], fill="#00e5ff")
    draw.polygon([(33, 25), (41, 20), (41, 28), (33, 32)], fill="#cc00ff")
    draw.rectangle((24, 21, 26, 23), fill="#d8eeff")
    draw.rectangle((37, 24, 39, 26), fill="#f493ff")
    # Pixel hammer and bright sparks.
    draw.line((42, 11, 52, 21), fill="#b37752", width=4)
    draw.polygon([(36, 7), (41, 7), (48, 14), (48, 18), (44, 18), (36, 10)], fill="#ffbd2e")
    draw.line((38, 8, 45, 15), fill="#fff1b8", width=2)
    for x, y, color in [
        (14, 12, "#ffbd2e"),
        (10, 24, "#00e5ff"),
        (49, 29, "#ffbd2e"),
        (16, 28, "#cc00ff"),
        (52, 9, "#cc00ff"),
    ]:
        draw.rectangle((x, y, x + 2, y + 2), fill=color)
    folder = ROOT / "pixel_forge/assets"
    folder.mkdir(exist_ok=True)
    large = image.resize((1024, 1024), Image.Resampling.NEAREST)
    large.save(folder / "icon.png")
    large.save(folder / "icon.icns")
    large.save(
        folder / "icon.ico", sizes=[(16, 16), (32, 32), (48, 48), (64, 64), (128, 128), (256, 256)]
    )
    # Vector master: exact pixel runs, resolution independent and directly usable by Qt.
    from pixel_forge.artwork import pixel_perfect

    (folder / "icon.svg").write_bytes(pixel_perfect(image))
    (folder / "check.svg").write_text(
        '<svg xmlns="http://www.w3.org/2000/svg" width="20" height="20" viewBox="0 0 20 20">'
        '<path d="M4 10 L8 14 L16 5" fill="none" stroke="#04131e" stroke-width="3" '
        'stroke-linecap="square" stroke-linejoin="miter"/></svg>\n'
    )
    print(folder)


if __name__ == "__main__":
    main()
