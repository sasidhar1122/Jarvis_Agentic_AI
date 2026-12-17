
from core.llm_engine import LLMEngine

jarvis_ai = LLMEngine()

print("\nJARVIS AI is ready!")

while True:
    message = input("\nYou: ").strip()

    if message.lower() in ["exit", "quit"]:
        print("JARVIS: Shutting down.")
        break

    if not message:
        continue

    response = jarvis_ai.generate_response(message)

    print(f"\nJARVIS: {response}")
