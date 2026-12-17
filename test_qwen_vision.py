
import time
import json
import base64
import math
import re
import requests
import pyautogui

from pathlib import Path
from io import BytesIO
from PIL import Image, ImageDraw, ImageFont


# ==================================================
# JARVIS CONFIGURATION
# ==================================================

MODEL = "qwen3-vl:4b-instruct"
OLLAMA_URL = "http://localhost:11434/api/chat"

JPEG_QUALITY = 98

# Accuracy-focused, smaller image tiles
UPSCALE_FACTOR = 2
GRID_SIZE = 3
TILE_SIZE = 0.40

NUM_CONTEXT = 4096
NUM_BATCH = 512
MAX_OUTPUT_TOKENS = 128

KEEP_ALIVE = "30m"
REQUEST_TIMEOUT = 240

SCREENSHOT_DIR = Path("logs/screenshots")
SCREENSHOT_DIR.mkdir(parents=True, exist_ok=True)

ORIGINAL_PATH = SCREENSHOT_DIR / "qwen_original.jpg"
ANNOTATED_PATH = SCREENSHOT_DIR / "qwen_annotated.jpg"

SESSION = requests.Session()


# ==================================================
# SCREEN CAPTURE
# ==================================================

def capture_screen():

    print("\n[JARVIS] Capturing full desktop...")

    screenshot = pyautogui.screenshot().convert("RGB")

    screenshot.save(
        ORIGINAL_PATH,
        format="JPEG",
        quality=JPEG_QUALITY
    )

    print(
        f"[JARVIS] Original resolution: "
        f"{screenshot.width} x {screenshot.height}"
    )

    print(f"[JARVIS] Saved: {ORIGINAL_PATH}")

    return screenshot


# ==================================================
# TARGET-AWARE TILE ORDER
# ==================================================

def get_tile_order(target):

    target = target.lower()

    if any(word in target for word in [
        "settings", "setting", "gear", "cog"
    ]):
        preferred = (2, 0)

    elif any(word in target for word in [
        "vs code", "vscode", "visual studio code"
    ]):
        preferred = (0, 0)

    else:
        preferred = (0, 0)

    positions = [
        (row, col)
        for row in range(GRID_SIZE)
        for col in range(GRID_SIZE)
    ]

    positions.remove(preferred)
    positions.insert(0, preferred)

    return positions


# ==================================================
# CREATE NINE OVERLAPPING TILES
# ==================================================

def create_tiles(image, target):

    width, height = image.size

    tile_width = min(
        width,
        math.ceil(width * TILE_SIZE)
    )

    tile_height = min(
        height,
        math.ceil(height * TILE_SIZE)
    )

    max_x = width - tile_width
    max_y = height - tile_height

    x_positions = [
        round(max_x * i / (GRID_SIZE - 1))
        for i in range(GRID_SIZE)
    ]

    y_positions = [
        round(max_y * i / (GRID_SIZE - 1))
        for i in range(GRID_SIZE)
    ]

    tiles = []

    for row, col in get_tile_order(target):

        left = x_positions[col]
        top = y_positions[row]

        crop = image.crop(
            (
                left,
                top,
                left + tile_width,
                top + tile_height
            )
        )

        # Preserve the 2x enlargement for icon recognition.
        enlarged = crop.resize(
            (
                crop.width * UPSCALE_FACTOR,
                crop.height * UPSCALE_FACTOR
            ),
            Image.Resampling.LANCZOS
        )

        tiles.append({
            "image": enlarged,
            "left": left,
            "top": top,
            "width": crop.width,
            "height": crop.height,
            "row": row,
            "col": col
        })

    print(
        f"[JARVIS] Created {len(tiles)} overlapping tiles."
    )

    print(
        f"[JARVIS] Each model image: "
        f"{tile_width * UPSCALE_FACTOR} x "
        f"{tile_height * UPSCALE_FACTOR}"
    )

    return tiles


# ==================================================
# IMAGE ENCODING
# ==================================================

def encode_image(image):

    buffer = BytesIO()

    image.save(
        buffer,
        format="JPEG",
        quality=JPEG_QUALITY
    )

    return base64.b64encode(
        buffer.getvalue()
    ).decode("utf-8")


# ==================================================
# JSON PARSER
# ==================================================

def extract_json(response_text):

    if not response_text:
        return None

    response_text = response_text.strip()

    try:
        return json.loads(response_text)

    except json.JSONDecodeError:
        pass

    match = re.search(
        r"\{.*\}",
        response_text,
        re.DOTALL
    )

    if match:
        try:
            return json.loads(match.group())

        except json.JSONDecodeError:
            pass

    return None


# ==================================================
# TARGET DESCRIPTION
# ==================================================

def get_target_description(target):

    target_lower = target.lower()

    if any(word in target_lower for word in [
        "vs code", "vscode", "visual studio code"
    ]):

        return """
Look for the Visual Studio Code application logo.

It is a distinctive blue ribbon-shaped symbol.

It may appear on the Windows taskbar, desktop,
application title area, or application window.

Find the actual blue symbol, not code text.
"""

    if any(word in target_lower for word in [
        "settings", "setting", "gear", "cog"
    ]):

        return """
Look for the Windows Settings application icon.

It is a gear or cog-shaped symbol.

It may appear on the Windows taskbar, Start menu,
desktop, or an application sidebar.

Identify the actual gear symbol.
Do not confuse it with unrelated icons.
"""

    return f"""
Find the visual object described as: {target}.

Identify its actual appearance.
Do not confuse it with similar unrelated objects.
"""


# ==================================================
# QWEN VISION ANALYSIS
# ==================================================

def analyze_tile(tile, target):

    encoded_image = encode_image(
        tile["image"]
    )

    description = get_target_description(target)

    prompt = f"""
You are JARVIS, a precise desktop visual recognition system.

TARGET:
{target}

VISUAL DESCRIPTION:
{description}

TASK:
Carefully inspect the complete supplied image.

This is an enlarged crop from a Windows desktop.

IMPORTANT INSTRUCTIONS:

1. Examine the complete image, including its edges.
2. Search for the actual visual appearance of the target.
3. Small icons are valid targets.
4. Do not confuse text or code with application icons.
5. Return a tight bounding box around the target itself.
6. Do not return an entire panel or window.
7. Do not invent a location if the target is absent.
8. Report the target if it is genuinely visible.

COORDINATES:

Use normalized coordinates from 0 to 1000.

Coordinates refer to this supplied enlarged image.

If found, return:

{{
    "found": true,
    "bbox": [x1, y1, x2, y2]
}}

If not found, return:

{{
    "found": false,
    "bbox": null
}}

Return valid JSON only.
"""

    payload = {
        "model": MODEL,

        "messages": [
            {
                "role": "user",
                "content": prompt,
                "images": [encoded_image]
            }
        ],

        "stream": False,
        "format": "json",
        "think": False,
        "keep_alive": KEEP_ALIVE,

        "options": {
            "temperature": 0,
            "num_predict": MAX_OUTPUT_TOKENS,
            "num_ctx": NUM_CONTEXT,
            "num_batch": NUM_BATCH
        }
    }

    response = SESSION.post(
        OLLAMA_URL,
        json=payload,
        timeout=REQUEST_TIMEOUT
    )

    response.raise_for_status()

    result = response.json()

    content = result.get(
        "message", {}
    ).get("content", "")

    return extract_json(content), result


# ==================================================
# COORDINATE CONVERSION
# ==================================================

def convert_coordinates(data, tile, original_size):

    if not isinstance(data, dict):
        return None

    if data.get("found") is not True:
        return None

    bbox = data.get("bbox")

    if not isinstance(bbox, list) or len(bbox) != 4:
        return None

    try:
        x1, y1, x2, y2 = [
            float(value) for value in bbox
        ]

    except (ValueError, TypeError):
        return None

    if not all(
        0 <= value <= 1000
        for value in [x1, y1, x2, y2]
    ):
        return None

    if x1 >= x2 or y1 >= y2:
        return None

    original_width, original_height = original_size

    x1 = tile["left"] + (
        x1 / 1000 * tile["width"]
    )

    y1 = tile["top"] + (
        y1 / 1000 * tile["height"]
    )

    x2 = tile["left"] + (
        x2 / 1000 * tile["width"]
    )

    y2 = tile["top"] + (
        y2 / 1000 * tile["height"]
    )

    x1 = max(0, min(original_width - 1, round(x1)))
    y1 = max(0, min(original_height - 1, round(y1)))

    x2 = max(0, min(original_width - 1, round(x2)))
    y2 = max(0, min(original_height - 1, round(y2)))

    if x2 <= x1 or y2 <= y1:
        return None

    return {
        "x": (x1 + x2) // 2,
        "y": (y1 + y2) // 2,
        "bbox": (x1, y1, x2, y2)
    }


# ==================================================
# IMAGE ANNOTATION
# ==================================================

def annotate_image(image, detection, target):

    output = image.copy()

    draw = ImageDraw.Draw(output)

    try:
        font = ImageFont.truetype(
            "arial.ttf",
            20
        )

    except OSError:
        font = ImageFont.load_default()

    x = detection["x"]
    y = detection["y"]

    x1, y1, x2, y2 = detection["bbox"]

    # Bounding box
    draw.rectangle(
        (x1, y1, x2, y2),
        outline="red",
        width=4
    )

    # Center marker
    radius = 8

    draw.ellipse(
        (
            x - radius,
            y - radius,
            x + radius,
            y + radius
        ),
        fill="yellow",
        outline="red",
        width=3
    )

    # Crosshair
    draw.line(
        (x - 25, y, x + 25, y),
        fill="red",
        width=2
    )

    draw.line(
        (x, y - 25, x, y + 25),
        fill="red",
        width=2
    )

    label = f"{target} ({x}, {y})"

    draw.text(
        (x1, max(0, y1 - 28)),
        label,
        fill="yellow",
        font=font,
        stroke_width=2,
        stroke_fill="black"
    )

    output.save(
        ANNOTATED_PATH,
        "JPEG",
        quality=JPEG_QUALITY
    )

    print(
        f"\n[JARVIS] Annotated image: {ANNOTATED_PATH}"
    )


# ==================================================
# NOT FOUND ANNOTATION
# ==================================================

def save_not_found(image, target):

    output = image.copy()

    draw = ImageDraw.Draw(output)

    draw.rectangle(
        (5, 5, output.width - 5, 45),
        outline="red",
        width=3
    )

    draw.text(
        (15, 12),
        f"TARGET NOT FOUND: {target}",
        fill="red"
    )

    output.save(
        ANNOTATED_PATH,
        "JPEG",
        quality=JPEG_QUALITY
    )


# ==================================================
# PERFORMANCE REPORT
# ==================================================

def print_tile_performance(result, elapsed):

    load_time = result.get(
        "load_duration", 0
    ) / 1e9

    prompt_time = result.get(
        "prompt_eval_duration", 0
    ) / 1e9

    generation_time = result.get(
        "eval_duration", 0
    ) / 1e9

    print(f"Wall time: {elapsed:.2f} sec")
    print(f"Model load: {load_time:.2f} sec")
    print(f"Image/prompt processing: {prompt_time:.2f} sec")
    print(f"Text generation: {generation_time:.2f} sec")


# ==================================================
# MAIN DETECTION ENGINE
# ==================================================

def analyze_target(target):

    start_time = time.perf_counter()

    screenshot = capture_screen()

    tiles = create_tiles(
        screenshot,
        target
    )

    print("\n========================================")
    print("       JARVIS OPTIMIZED VISION")
    print("========================================")

    print(f"Model: {MODEL}")
    print(f"Target: {target}")
    print(f"Tiles: {len(tiles)}")
    print(f"Upscaling: {UPSCALE_FACTOR}x")
    print(f"Tile size: {TILE_SIZE * 100:.0f}%")

    detection = None

    total_load = 0
    total_prompt = 0
    total_generation = 0

    for index, tile in enumerate(tiles, start=1):

        print(
            f"\n[JARVIS] Scanning tile "
            f"{index}/{len(tiles)}"
        )

        print(
            f"[JARVIS] Tile position: "
            f"row={tile['row'] + 1}, "
            f"column={tile['col'] + 1}"
        )

        tile_start = time.perf_counter()

        try:

            result, raw_response = analyze_tile(
                tile,
                target
            )

            tile_elapsed = (
                time.perf_counter() - tile_start
            )

            total_load += raw_response.get(
                "load_duration", 0
            )

            total_prompt += raw_response.get(
                "prompt_eval_duration", 0
            )

            total_generation += raw_response.get(
                "eval_duration", 0
            )

            print("\n[TILE PERFORMANCE]")
            print_tile_performance(
                raw_response,
                tile_elapsed
            )

            detection = convert_coordinates(
                result,
                tile,
                screenshot.size
            )

            if detection:

                print("\n[TARGET FOUND]")

                print(f"X: {detection['x']}")
                print(f"Y: {detection['y']}")

                print(
                    f"Bounding box: "
                    f"{detection['bbox']}"
                )

                annotate_image(
                    screenshot,
                    detection,
                    target
                )

                break

            print("[JARVIS] Target not found in this tile.")

        except requests.RequestException as error:

            print(f"\n[OLLAMA ERROR] {error}")
            return

        except Exception as error:

            print(f"\n[ERROR] {error}")

    elapsed = time.perf_counter() - start_time

    print("\n========================================")
    print("             FINAL PERFORMANCE")
    print("========================================")

    print(f"Total time: {elapsed:.2f} seconds")
    print(f"Total model load: {total_load / 1e9:.2f} seconds")
    print(f"Total image processing: {total_prompt / 1e9:.2f} seconds")
    print(f"Total generation: {total_generation / 1e9:.2f} seconds")

    if detection:

        print("\n[JARVIS] Detection successful.")
        print(f"Annotated image: {ANNOTATED_PATH}")

    else:

        print("\n[JARVIS] TARGET NOT FOUND.")

        save_not_found(
            screenshot,
            target
        )

        print(f"Saved: {ANNOTATED_PATH}")


# ==================================================
# ENTRY POINT
# ==================================================

def main():

    print("\n========================================")
    print("       JARVIS LOCAL VISION ENGINE")
    print("========================================")

    print(f"Model: {MODEL}")
    print("GPU: Intel Vulkan through Ollama")
    print("Nine overlapping tiles: Enabled")
    print("Two-times enlargement: Enabled")
    print("Smaller tile processing: Enabled")
    print("Annotation: Enabled")
    print("Automatic clicking: Disabled")

    while True:

        target = input(
            "\nWhat should I find on screen? "
        ).strip()

        if target.lower() in ["exit", "quit"]:

            print("[JARVIS] Shutting down.")
            break

        if not target:
            print("[JARVIS] Enter a target.")
            continue

        analyze_target(target)


if __name__ == "__main__":
    main()
