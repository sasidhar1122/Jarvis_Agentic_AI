
import os
import time
import requests
import base64

MODEL = "gemini-4-hydrogen"

def main():
    api_key = os.getenv("GEMINI_API_KEY")

    if not api_key:
        print("[ERROR] API key not found.")
        return

    image_path = "logs/screenshots/current_screen.png"

    with open(image_path, "rb") as f:
        image_data = base64.b64encode(f.read()).decode("utf-8")

    url = (
        "https://generativelanguage.googleapis.com/v1beta/models/"
        f"{MODEL}:generateContent"
    )

    payload = {
        "contents": [{
            "parts": [
                {
                    "inline_data": {
                        "mime_type": "image/png",
                        "data": image_data
                    }
                },
                {
                    "text": (
                        "Identify the main application visible in this "
                        "screenshot. Answer in one short sentence."
                    )
                }
            ]
        }],
        "generationConfig": {
    "thinkingConfig": {
        "thinkingLevel": "LOW"
    },
    "maxOutputTokens": 512,
    "temperature": 0.1
}
    }

    print("[JARVIS] Sending direct REST request...")
    start = time.perf_counter()

    try:
        response = requests.post(
            url,
            headers={
                "x-goog-api-key": api_key,
                "Content-Type": "application/json"
            },
            json=payload,
            timeout=(15, 90)
        )

        elapsed = time.perf_counter() - start

        print("\nHTTP Status:", response.status_code)
        print("Response time:", round(elapsed, 2), "seconds")
        print("\nResponse body:")
        print(response.text[:5000])

    except requests.RequestException as error:
        print("\n[ERROR]", type(error).__name__, str(error))
        print("Elapsed:", round(time.perf_counter() - start, 2))

if __name__ == "__main__":
    main()
