"""The system prompt: a versioned file in this package, in English.

A change to the prompt is a new file, so an eval report can name the version
it ran and the hash of exactly that text.
"""

import hashlib
from dataclasses import dataclass
from importlib.resources import files

SYSTEM_PROMPT_VERSION = "v1"


@dataclass(frozen=True)
class SystemPrompt:
    version: str
    text: str

    @property
    def sha256(self) -> str:
        """The hash of the prompt's text, as the eval runner records it."""
        return hashlib.sha256(self.text.encode("utf-8")).hexdigest()


def system_prompt(version: str = SYSTEM_PROMPT_VERSION) -> SystemPrompt:
    """The prompt of this version, the current one by default."""
    text = files("agent_core.prompts").joinpath(f"system-{version}.md").read_text("utf-8")
    return SystemPrompt(version=version, text=text)
