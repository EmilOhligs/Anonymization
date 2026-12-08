"""Exchangeable interface for the local model."""

from typing import Protocol, runtime_checkable


@runtime_checkable
class LocalModel(Protocol):
    """A local model that turns a prompt into a text answer."""

    def generate(self, prompt: str) -> str: ...
