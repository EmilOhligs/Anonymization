"""Deterministic stand-in for the local model, for tests."""

from collections.abc import Mapping


class FakeModel:
    """Answers each prompt from a fixed table and records every prompt."""

    def __init__(self, responses: Mapping[str, str], default: str | None = None) -> None:
        self._responses = dict(responses)
        self._default = default
        self.prompts: list[str] = []

    def generate(self, prompt: str) -> str:
        """Return the fixed answer for ``prompt``, else the default."""
        self.prompts.append(prompt)
        if prompt in self._responses:
            return self._responses[prompt]
        if self._default is None:
            # The prompt may contain document content, so it stays out of the message.
            raise KeyError(f"no fixed answer for prompt of length {len(prompt)}")
        return self._default
