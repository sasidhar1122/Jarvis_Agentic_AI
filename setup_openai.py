import getpass
import os
import win32cred
from core.openai_backend import CREDENTIAL


def main():
    print("JARVIS sends spoken commands after wake-up, AI requests (including requested")
    print("clipboard text), and screenshots needed for vision to OpenAI. API charges apply.")
    print("Get a key at https://platform.openai.com/api-keys")
    if os.getenv("OPENAI_API_KEY", "").strip():
        print("OPENAI_API_KEY is already set and takes priority. Restart JARVIS.")
        return
    key = getpass.getpass("OpenAI API key (hidden, Enter to cancel): ").strip()
    if not key:
        return
    if not key.startswith("sk-") or any(c.isspace() for c in key):
        print("Unexpected key format. Nothing saved.")
        return
    win32cred.CredWrite({
        "Type": win32cred.CRED_TYPE_GENERIC, "TargetName": CREDENTIAL,
        "UserName": "JARVIS", "CredentialBlob": key.encode("utf-8"),
        "Persist": win32cred.CRED_PERSIST_LOCAL_MACHINE,
    }, 0)
    print("Saved in Windows Credential Manager. Restart JARVIS.")


if __name__ == "__main__":
    main()
