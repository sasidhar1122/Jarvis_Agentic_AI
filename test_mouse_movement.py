
import pyautogui

from controllers.screen_controller import ScreenController


def main():

    # Keep PyAutoGUI's emergency stop enabled.
    pyautogui.FAILSAFE = True
    pyautogui.PAUSE = 0.1

    screen = ScreenController()

    print("\n[JARVIS] Capturing the desktop...")

    result = screen.analyze_screen()

    if not result.get("success"):
        print("[ERROR] Gemini screen analysis failed.")
        print(result.get("error"))
        return

    elements = result["analysis"].get("elements", [])

    # Find the Explorer icon.
    target = next(
        (
            element for element in elements
            if element.get("label", "").strip().lower() == "explorer"
        ),
        None
    )

    if target is None:
        print("[ERROR] Explorer was not detected.")
        print("Detected elements:")

        for element in elements:
            print("-", element.get("label"))

        return

    x = int(target["x"])
    y = int(target["y"])
    confidence = float(target.get("confidence", 0))

    screen_width, screen_height = pyautogui.size()

    # Validate coordinates before moving.
    if not (0 <= x < screen_width and 0 <= y < screen_height):
        print("[ERROR] Gemini returned out-of-screen coordinates.")
        return

    if confidence < 0.80:
        print("[ERROR] Detection confidence is too low.")
        print("Confidence:", confidence)
        return

    print("\n[JARVIS] Explorer detected.")
    print("Coordinates:", x, y)
    print("Confidence:", confidence)

    input(
        "\nPress ENTER to move the mouse to Explorer. "
        "Press Ctrl+C to cancel..."
    )

    try:
        pyautogui.moveTo(
            x,
            y,
            duration=0.7
        )

        print("\n[JARVIS] Mouse moved successfully.")
        print("[JARVIS] No click was performed.")

    except pyautogui.FailSafeException:
        print("\n[JARVIS] Emergency stop activated.")

    except Exception as error:
        print("\n[MOUSE ERROR]", error)


if __name__ == "__main__":
    main()
