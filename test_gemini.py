
import os
import time
from google import genai
from google.genai import types


def main():
    api_key = os.getenv("GEMINI_API_KEY")

    if not api_key:
        print("[ERROR] API key not detected.")
        return

    client = genai.Client(api_key=api_key)

    try:
        print("[JARVIS] Testing Gemini 4 Hydrogen...")

        start = time.perf_counter()

        response = client.models.generate_content(
            model="gemini-4-hydrogen",
            contents="Reply with exactly: JARVIS ONLINE",
            config=types.GenerateContentConfig(
                thinking_config=types.ThinkingConfig(
                    thinking_level="LOW"
                ),
                max_output_tokens=256
            )
        )

        elapsed = time.perf_counter() - start

        print("\n========== RESPONSE ==========")
        print("Text:", repr(response.text))

        print("\n========== CANDIDATES ==========")

        for candidate in response.candidates or []:
            print("Finish reason:", candidate.finish_reason)
            print("Content:", candidate.content)

        print("\n========== USAGE ==========")
        if response.usage_metadata:
            print(response.usage_metadata)

        print("\n========== TIMING ==========")
        print(f"Response time: {elapsed:.2f} seconds")

    except Exception as error:
        print(f"\n[ERROR] {type(error).__name__}: {error}")

    finally:
        client.close()


if __name__ == "__main__":
    main()
