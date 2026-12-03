"""Original synthetic fixtures, licensed with Pixel Forge. No third-party artwork."""

from pathlib import Path

from PIL import Image, ImageDraw


def generate(folder):
    folder = Path(folder)
    folder.mkdir(parents=True, exist_ok=True)
    robot = Image.new("RGBA", (48, 48))
    d = ImageDraw.Draw(robot)
    d.rectangle((14, 6, 33, 22), fill="#274866", outline="#0c182b", width=2)
    d.rectangle((17, 10, 30, 18), fill="#8edbde")
    d.rectangle((19, 12, 21, 14), fill="#163154")
    d.rectangle((27, 12, 29, 14), fill="#163154")
    d.rectangle((21, 19, 27, 20), fill="#d9e1e8")
    d.line((23, 5, 23, 2), fill="#d2b97d", width=2)
    d.point((23, 1), fill="#fff3b4")
    d.polygon(
        [(12, 24), (35, 24), (39, 36), (30, 39), (17, 39), (8, 36)],
        fill="#376385",
        outline="#12253e",
    )
    d.rectangle((18, 26, 29, 35), fill="#58bfa6")
    d.rectangle((21, 28, 26, 33), fill="#c5f8bb")
    for x in (13, 30):
        d.rectangle((x, 39, x + 5, 45), fill="#35405d")
        d.rectangle((x - 2, 45, x + 6, 47), fill="#92a4bc")
    robot.save(folder / "robot.png")
    shapes = Image.new("RGBA", (48, 32))
    d = ImageDraw.Draw(shapes)
    d.line((2, 28, 28, 2), fill="#32b9bd", width=2)
    d.ellipse((24, 10, 44, 30), fill="#d6a94d", outline="#633e2c", width=2)
    d.rectangle((2, 2, 14, 12), fill="#69769e")
    d.rectangle((6, 5, 10, 9), fill=(0, 0, 0, 0))
    shapes.save(folder / "diagonals.png")
    text = Image.new("RGBA", (80, 32))
    d = ImageDraw.Draw(text)
    d.rectangle((1, 1, 78, 30), fill="#284459", outline="#7ad3aa", width=1)
    d.text((5, 7), "PIXEL FORGE", fill="#f7eec7")
    text.save(folder / "lettering.png")
    scene = Image.new("RGB", (64, 48), "#18364d")
    d = ImageDraw.Draw(scene)
    for i, color in enumerate(["#c28b57", "#558e87", "#5b7398"]):
        x = 4 + i * 20
        d.rectangle((x, 18 - i * 4, x + 14, 43), fill=color)
        for y in range(22 - i * 4, 40, 6):
            d.rectangle((x + 3, y, x + 5, y + 2), fill="#f8e6a1")
    scene.save(folder / "scene.png")
    scene.save(folder / "scene.jpg", quality=85)


if __name__ == "__main__":
    generate(Path(__file__).resolve().parents[1] / "examples")
