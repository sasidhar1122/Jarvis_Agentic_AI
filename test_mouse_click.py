
import pyautogui

from controllers.screen_controller import ScreenController


def main():

    pyautogui.FAILSAFE = True
    pyautogui.PAUSE = 0.2

    screen = ScreenController()

    print("\n[JARVIS] Analyzing desktop...")

    result = screen.analyze_screen()

    if not result.get("success"):
        print("[ERROR] Screen analysis failed.")
        print(result.get("error"))
        return

    elements = result["analysis"].get("elements", [])

    target = next(
        (
            element for element in elements
            if element.get("label", "").strip().lower() == "explorer"
        ),
        None
    )

    if target is None:
        print("[ERROR] Explorer was not detected.")
        return

    x = int(target["x"])
    y = int(target["y"])
    confidence = float(target.get("confidence", 0))

    screen_width, screen_height = pyautogui.size()

    if not (0 <= x < screen_width and 0 <= y < screen_height):
        print("[ERROR] Invalid screen coordinates.")
        return

    if confidence < 0.80:
        print("[ERROR] Detection confidence is too low.")
        return

    print("\n========== TARGET DETECTED ==========")
    print("Element:", target["label"])
    print("Coordinates:", x, y)
    print("Confidence:", confidence)
    print("=====================================")

    confirmation = input(
        "\nPress ENTER to click Explorer, or type N to cancel: "
    )

    if confirmation.strip().lower() == "n":
        print("[JARVIS] Click cancelled.")
        return

    try:
        pyautogui.moveTo(x, y, duration=0.5)
        pyautogui.click(x, y)

        print("\n[JARVIS] Explorer clicked.")
        print("[JARVIS] Check whether the sidebar toggled.")

    except pyautogui.FailSafeException:
        print("[JARVIS] Emergency stop activated.")

    except Exception as error:
        print("[MOUSE ERROR]", error)


if __name__ == "__main__":
    main()
