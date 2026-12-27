"""Simulated phone lines. A Twilio or Exotel adapter would offer the same three methods."""


class Phone:
    """Base phone that records everything said on the call."""

    def __init__(self):
        self.turns: list[dict] = []

    def dial(self) -> bool:
        """Return True if the customer picks up."""
        raise NotImplementedError

    def _hear(self) -> str | None:
        raise NotImplementedError

    def say(self, text: str) -> None:
        self.turns.append({"speaker": "agent", "text": text})

    def listen(self) -> str | None:
        """Return the key pressed or words spoken, or None for silence."""
        reply = (self._hear() or "").strip() or None
        self.turns.append({"speaker": "customer", "text": reply or "(silence)"})
        return reply


class ScriptedPhone(Phone):
    """Plays a fixed list of replies. A script of None means nobody picks up."""

    def __init__(self, script: list[str | None] | None):
        super().__init__()
        self.answers = script is not None
        self.replies = iter(script or [])

    def dial(self) -> bool:
        if not self.answers:
            self.turns.append({"speaker": "system", "text": "(no answer)"})
        return self.answers

    def _hear(self) -> str | None:
        return next(self.replies, None)


class ConsolePhone(Phone):
    """You play the customer in the terminal."""

    def dial(self) -> bool:
        picked_up = input("\n☎  Phone is ringing. Pick up? [Y/n] ").strip().lower() != "n"
        if not picked_up:
            self.turns.append({"speaker": "system", "text": "(no answer)"})
        return picked_up

    def say(self, text: str) -> None:
        super().say(text)
        print(f"Agent:    {text}")

    def _hear(self) -> str | None:
        return input("Customer: ")
