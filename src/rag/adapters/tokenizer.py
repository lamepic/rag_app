"""Tokenizer backed by tiktoken, OpenAI's tokenizer library."""

import tiktoken


class TiktokenTokenizer:
    def __init__(self, encoding: str = "cl100k_base") -> None:
        # cl100k_base is the encoding text-embedding-3-small uses, so our counts match
        # what the embedding API will count. The first call downloads it (about 1.7 MB)
        # and caches it; later runs work offline.
        self._encoding = tiktoken.get_encoding(encoding)

    def encode(self, text: str) -> list[int]:
        # disallowed_special=() treats text like "<|endoftext|>" in a paper as plain text
        # instead of raising: papers about LLMs do contain it.
        return self._encoding.encode(text, disallowed_special=())

    def decode(self, tokens: list[int]) -> str:
        return self._encoding.decode(tokens)
