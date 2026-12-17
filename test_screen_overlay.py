
import json

import pyautogui
from PIL import Image, ImageDraw, ImageFont

from controllers.screen_controller import ScreenController


def main():

    screen = ScreenController()

    print("\n[JARVIS] Capturing desktop...")

    screenshot_path = screen.capture_screen()

    if not screenshot_path:
        print("[ERROR] Screenshot capture failed.")
        return

    print("\n[JARVIS] Analyzing desktop...")

    result = screen.analyze_screen(screenshot_path)

    if not result.get("success"):
        print("[ERROR] Screen analysis failed:")
        print(json.dumps(result, indent=4))
        return

    elements = result["analysis"].get("elements", [])

    print(f"\n[JARVIS] Detected {len(elements)} elements.")

    image = Image.open(screenshot_path).convert("RGB")
    draw = ImageDraw.Draw(image)

    try:
        font = ImageFont.truetype("arial.ttf", 16)
    except OSError:
        font = ImageFont.load_default()

    image_width, image_height = image.size

    for index, element in enumerate(elements, start=1):

        x = int(element.get("x", -1))
        y = int(element.get("y", -1))

        if not (0 <= x < image_width and 0 <= y < image_height):
            print(f"[SKIP] Invalid coordinates for {element.get('label')}")
            continue

        label = element.get("label", "Unknown")

        # Draw a visible marker at the detected center.
        radius = 8

        draw.ellipse(
            (
                x - radius,
                y - radius,
                x + radius,
                y + radius
            ),
            fill="red",
            outline="white",
            width=2
        )

        # Draw a crosshair.
        draw.line(
            (x - 13, y, x + 13, y),
            fill="yellow",
            width=2
        )

        draw.line(
            (x, y - 13, x, y + 13),
            fill="yellow",
            width=2
        )

        # Add the element's number and name.
        text = f"{index}. {label}"

        text_bbox = draw.textbbox((0, 0), text, font=font)

        text_width = text_bbox[2] - text_bbox[0]
        text_height = text_bbox[3] - text_bbox[1]

        label_x = min(x + 15, image_width - text_width - 8)
        label_y = min(y + 12, image_height - text_height - 8)

        label_x = max(4, label_x)
        label_y = max(4, label_y)

        draw.rectangle(
            (
                label_x - 3,
                label_y - 3,
                label_x + text_width + 5,
                label_y + text_height + 5
            ),
            fill="black"
        )

        draw.text(
            (label_x, label_y),
            text,
            fill="white",
            font=font
        )

        print(f"[{index}] {label}: ({x}, {y})")

    output_path = "logs/screenshots/annotated_screen.png"

    image.save(output_path)

    print("\n[JARVIS] Visual overlay saved:")
    print(output_path)

    print("\nOpen the image using:")
    print(f"start {output_path}")


if __name__ == "__main__":
    main()
