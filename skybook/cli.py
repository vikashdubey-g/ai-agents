"""Chat with the agent in your terminal:  python cli.py"""

from airline_agent import build_agent


def main() -> None:
    agent = build_agent()  # default handler streams the reply to stdout
    print("SkyBook ✈  — ask me to find or book a flight. Type 'exit' to quit.\n")
    while True:
        try:
            user = input("You: ").strip()
        except (EOFError, KeyboardInterrupt):
            break
        if user.lower() in {"exit", "quit"}:
            break
        if not user:
            continue
        print("SkyBook: ", end="", flush=True)
        agent(user)
        print("\n")


if __name__ == "__main__":
    main()
