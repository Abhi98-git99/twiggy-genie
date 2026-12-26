"""Chat with Genie from the terminal.

python -m scripts.chat --base-url http://localhost:8000 --diet veg --city Bengaluru
Messages can also be passed as arguments, to replay a conversation.
"""

import argparse

from scripts.genie_client import GenieClient


def show(name: str, data: dict) -> None:
    if name == "text_delta":
        print(data["text"], end="", flush=True)
    elif name == "tool_start":
        print(f"\n  → {data['summary']}  {data['args']}")
    elif name == "tool_end":
        print(f"    {'ok' if data['ok'] else 'refused'}: {data['summary']}")
    elif name == "error":
        print(f"\n  ! {data['message']}")
    elif name == "done":
        print(f"\n  [{data['usage']}]")


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("messages", nargs="*")
    parser.add_argument("--base-url", default="http://localhost:8000")
    parser.add_argument("--diet", default="veg")
    parser.add_argument("--city", default="Bengaluru")
    parser.add_argument("--allergens", default="", help="comma separated")
    parser.add_argument("--budget", type=int)
    args = parser.parse_args()

    allergens = [a for a in args.allergens.split(",") if a]
    profile = {"diet": args.diet, "city": args.city, "allergens": allergens, "budget": args.budget}
    client = GenieClient(args.base_url, profile)
    queued = iter(args.messages)
    while True:
        message = next(queued, None) if args.messages else input("\nyou> ")
        if message is None or message in ("quit", "exit"):
            break
        if args.messages:
            print(f"\nyou> {message}")
        print("genie> ", end="")
        client.send(message, show)


if __name__ == "__main__":
    main()
