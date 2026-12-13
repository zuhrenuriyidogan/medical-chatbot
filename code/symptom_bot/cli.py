"""Command-line chat:  python -m symptom_bot"""
from __future__ import annotations

from .dialogue import Session


def main():
    s = Session()
    print("=" * 70)
    for m in s.greeting():
        print(f"\nBOT: {m}")
    while True:
        try:
            text = input("\nYOU: ")
        except (EOFError, KeyboardInterrupt):
            print("\nBye! Take care.")
            return
        if text.strip().lower() in {"quit", "exit"}:
            print("\nBOT: Bye! Take care.")
            return
        for m in s.handle(text):
            print(f"\nBOT: {m}")


if __name__ == "__main__":
    main()
