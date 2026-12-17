
import time
import json
import base64
import requests
import pyautogui

from pathlib import Path
from io import BytesIO
from PIL import Image, ImageDraw


# ==========================================
# JARVIS CONFIGURATION
# ==========================================

SERVER_URL = "http://127.0.0.1:11435"

CHAT_URL = f"{SERVER_URL}/v1/chat/completions"
MODELS_URL = f"{SERVER_URL}/v1/models"

MAX_WIDTH = 1400
MAX_HEIGHT = 1400

JPEG_QUALITY = 100
MAX_OUTPUT_TOKENS = 64

REQUEST_TIMEOUT = 240

SCREENSHOT_DIR = Path("logs/screenshots")

SESSION = requests.Session()


# ==========================================
# CAPTURE SCREEN
# ==========================================

def capture_screen():

    start = time.perf_counter()

    screenshot = pyautogui.screenshot()

    original_width, original_height = screenshot.size

    elapsed = time.perf_counter() - start

    return (
        screenshot,
        original_width,
        original_height,
        elapsed
    )


# ==========================================
# PREPARE IMAGE
# ==========================================

def prepare_image(screenshot):

    start = time.perf_counter()

    screenshot.thumbnail(
        (MAX_WIDTH, MAX_HEIGHT),
        Image.Resampling.LANCZOS
    )

    screenshot = screenshot.convert("RGB")

    width, height = screenshot.size

    buffer = BytesIO()

    screenshot.save(
        buffer,
        format="JPEG",
        quality=JPEG_QUALITY
    )

    image_bytes = buffer.getvalue()

    image_data = base64.b64encode(
        image_bytes
    ).decode("utf-8")

    SCREENSHOT_DIR.mkdir(
        parents=True,
        exist_ok=True
    )

    image_path = SCREENSHOT_DIR / "llama_qwen_vision.jpg"

    image_path.write_bytes(image_bytes)

    elapsed = time.perf_counter() - start

    return (
        image_data,
        screenshot,
        width,
        height,
        elapsed,
        len(image_bytes)
    )


# ==========================================
# MODEL INFORMATION
# ==========================================

def get_model_id():

    response = SESSION.get(
        MODELS_URL,
        timeout=10
    )

    response.raise_for_status()

    models = response.json().get("data", [])

    if not models:
        raise RuntimeError("No model loaded.")

    return models[0]["id"]


# ==========================================
# NORMALIZED POINT CONVERSION
# ==========================================

def convert_point(point, width, height):

    if not isinstance(point, list) or len(point) != 2:
        return None

    x, y = point

    if any(
        isinstance(v, bool) or not isinstance(v, (int, float))
        for v in point
    ):
        return None

    if not (0 <= x <= 1000 and 0 <= y <= 1000):
        return None

    # Reject suspicious top-left default output.
    if x == 0 and y == 0:
        return None

    pixel_x = round(x / 1000 * (width - 1))
    pixel_y = round(y / 1000 * (height - 1))

    return pixel_x, pixel_y


# ==========================================
# ANNOTATE DETECTION
# ==========================================

def annotate_point(image, point):

    x, y = point

    annotated = image.copy()

    draw = ImageDraw.Draw(annotated)

    radius = 9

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

    output_path = (
        SCREENSHOT_DIR / "llama_qwen_annotated.jpg"
    )

    annotated.save(
        output_path,
        format="JPEG",
        quality=95
    )

    return output_path


# ==========================================
# VISUAL ANALYSIS
# ==========================================

def analyze_target(target):

    (
        screenshot,
        original_width,
        original_height,
        capture_time
    ) = capture_screen()

    (
        image_data,
        processed_image,
        image_width,
        image_height,
        preparation_time,
        image_size
    ) = prepare_image(screenshot)

    try:

        model_id = get_model_id()

    except requests.RequestException as error:

        print("[SERVER ERROR]", error)
        return

    # Native Qwen point-grounding format.
    prompt = f"""
You are JARVIS, a precise visual grounding assistant.

USER REQUEST:
Locate this exact element:

{target}

IMPORTANT:
Locate the actual icon or object, not its adjacent text,
sidebar heading, parent panel, or surrounding window.

COORDINATE SYSTEM:
Use Qwen3-VL normalized 2D coordinates from 0 to 1000.

- [0, 0] is the top-left corner.
- [1000, 1000] is the bottom-right corner.
- First value is horizontal position.
- Second value is vertical position.

Return the CENTER POINT of the requested visible object.

OUTPUT FORMAT:

For a clearly visible target:
{{"found":true,"point_2d":[null,null],"label":"description"}}

If the target is unclear or invisible:
{{"found":false,"point_2d":null,"label":""}}

RULES:
- Use normalized 0-1000 coordinates.
- Point to the actual visual object.
- Do not return a bounding box.
- Do not return pixel coordinates.
- Never invent or guess a point.
- Never use default coordinates.
- If uncertain, return found=false.
- Return valid JSON only.
"""

    payload = {

        "model": model_id,

        "messages": [
            {
                "role": "user",
                "content": [
                    {
                        "type": "text",
                        "text": prompt
                    },
                    {
                        "type": "image_url",
                        "image_url": {
                            "url": (
                                f"data:image/jpeg;base64,{image_data}"
                            )
                        }
                    }
                ]
            }
        ],

        "temperature": 0,
        "max_tokens": MAX_OUTPUT_TOKENS,
        "stream": False,

        "response_format": {
            "type": "json_object"
        }
    }

    print("\n[JARVIS] Sending screenshot to llama.cpp...")
    print("Model:", model_id)
    print("Target:", target)

    print(
        "Resolution:",
        f"{image_width}x{image_height}"
    )

    print("Detection: Native point grounding")

    request_start = time.perf_counter()

    try:

        response = SESSION.post(
            CHAT_URL,
            json=payload,
            timeout=REQUEST_TIMEOUT
        )

        response.raise_for_status()

        http_time = time.perf_counter() - request_start

        response_data = response.json()

        choices = response_data.get("choices", [])

        if not choices:
            print("[ERROR] Empty response.")
            return

        answer = (
            choices[0]
            .get("message", {})
            .get("content", "")
        )

        print("\n========== RAW RESPONSE ==========")
        print(answer)

        result = json.loads(answer)

        if not isinstance(result, dict):
            print("[ERROR] Invalid JSON.")
            return

        found = result.get("found")

        print("\n========== JARVIS RESULT ==========")
        print("Found:", found)

        if found is True:

            normalized_point = result.get("point_2d")

            converted = convert_point(
                normalized_point,
                image_width,
                image_height
            )

            if converted is None:

                print("[ERROR] Invalid point coordinates.")
                print("Returned point:", normalized_point)
                print("[SAFETY] No mouse action performed.")

            else:

                image_x, image_y = converted

                screen_x = round(
                    image_x * original_width / image_width
                )

                screen_y = round(
                    image_y * original_height / image_height
                )

                annotation_path = annotate_point(
                    processed_image,
                    converted
                )

                print("Normalized point:", normalized_point)

                print(
                    "Image coordinates:",
                    image_x,
                    image_y
                )

                print(
                    "Desktop coordinates:",
                    screen_x,
                    screen_y
                )

                print("Annotated image:", annotation_path)

                print("[SAFETY] No mouse action performed.")

        elif found is False:

            print("[JARVIS] Target not identified.")

        else:

            print("[ERROR] Invalid found value.")
            return

        # ==================================
        # PERFORMANCE REPORT
        # ==================================

        print("\n========== PERFORMANCE ==========")

        print(
            "Screenshot capture:",
            round(capture_time, 3),
            "sec"
        )

        print(
            "Image preparation:",
            round(preparation_time, 3),
            "sec"
        )

        print(
            "HTTP request:",
            round(http_time, 3),
            "sec"
        )

        timings = response_data.get("timings", {})

        if timings:

            print("\nLLAMA.CPP INTERNAL TIMINGS")

            print(
                "Prompt processing:",
                round(timings.get("prompt_ms", 0) / 1000, 3),
                "sec"
            )

            print(
                "Prompt speed:",
                round(
                    timings.get("prompt_per_second", 0),
                    2
                ),
                "tokens/sec"
            )

            print(
                "Response generation:",
                round(timings.get("predicted_ms", 0) / 1000, 3),
                "sec"
            )

            print(
                "Generation speed:",
                round(
                    timings.get("predicted_per_second", 0),
                    2
                ),
                "tokens/sec"
            )

        usage = response_data.get("usage", {})

        print("\nPrompt tokens:", usage.get("prompt_tokens"))
        print("Output tokens:", usage.get("completion_tokens"))

        print("==================================")


    except requests.exceptions.Timeout:

        print("[ERROR] Request timed out.")

    except requests.exceptions.ConnectionError:

        print("[ERROR] llama.cpp server unavailable.")

    except requests.exceptions.HTTPError as error:

        print("[HTTP ERROR]", error)
        print(response.text[:2000])

    except requests.exceptions.RequestException as error:

        print("[REQUEST ERROR]", error)

    except json.JSONDecodeError as error:

        print("[JSON ERROR]", error)


# ==========================================
# MAIN
# ==========================================

def main():

    print("\n======================================")
    print("      JARVIS QWEN POINT GROUNDING")
    print("======================================")

    target = input(
        "\nWhat should I find on screen? "
    ).strip()

    if not target:
        print("[JARVIS] No target specified.")
        return

    analyze_target(target)


if __name__ == "__main__":
    main()
