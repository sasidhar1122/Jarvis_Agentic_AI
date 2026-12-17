
import os
import time
from pathlib import Path

from google import genai
from google.genai import types

from controllers.screen_controller import ScreenController

MODEL_NAME = "gemini-4-hydrogen"


def main():
    print("=" * 55)
    print("       J.A.R.V.I.S - GEMINI VISION DIAGNOSTIC")
    print("=" * 55)

    api_key = os.getenv("GEMINI_API_KEY")
    if not api_key:
        print("[ERROR] Gemini API key not detected.")
        return

    screen = ScreenController()

    print("\n[JARVIS] Capturing desktop...")
    capture_start = time.perf_counter()
    image_path = screen.capture_screen()
    capture_time = time.perf_counter() - capture_start

    if not image_path or not Path(image_path).exists():
        print("[ERROR] Screenshot capture failed.")
        return

    image_path = Path(image_path)
    print(f"[JARVIS] Screenshot: {image_path}")

    client = genai.Client(api_key=api_key)

    try:
        with open(image_path, "rb") as image_file:
            image_data = image_file.read()

        print(f"[JARVIS] Image size: {len(image_data) / 1024:.1f} KB")
        print("[JARVIS] Sending image to Gemini...")

        start = time.perf_counter()

        response = client.models.generate_content(
            model=MODEL_NAME,
            contents=[
                types.Part.from_bytes(
                    data=image_data,
                    mime_type="image/png"
                ),
                "Describe the main application visible on this screen "
                "in one short sentence."
            ],
            config=types.GenerateContentConfig(
                thinking_config=types.ThinkingConfig(
                    thinking_level="LOW"
                ),
                max_output_tokens=512
            )
        )

        elapsed = time.perf_counter() - start

        print("\n========== RESPONSE ==========")
        print("Text:", repr(response.text))

        print("\n========== CANDIDATE DETAILS ==========")

        if response.candidates:
            for index, candidate in enumerate(response.candidates):
                print(f"Candidate {index + 1}")
                print("Finish reason:", candidate.finish_reason)
                print("Content:", candidate.content)
        else:
            print("No candidates returned.")

        print("\n========== TOKEN USAGE ==========")

        usage = response.usage_metadata
        if usage:
            print("Prompt tokens:", usage.prompt_token_count)
            print("Output tokens:", usage.candidates_token_count)
            print("Thinking tokens:", usage.thoughts_token_count)
            print("Total tokens:", usage.total_token_count)
        else:
            print("No usage metadata returned.")

        print("\n========== TIMING ==========")
        print(f"Screenshot capture: {capture_time:.2f} seconds")
        print(f"Gemini response:    {elapsed:.2f} seconds")

    except Exception as error:
        print(f"\n[ERROR] {type(error).__name__}: {error}")

    finally:
        client.close()


if __name__ == "__main__":
    main()
