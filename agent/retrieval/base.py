from dataclasses import dataclass


@dataclass(frozen=True)
class Chunk:
    chunk_id: str
    title: str
    content: str


@dataclass(frozen=True)
class ScoredChunk:
    chunk: Chunk
    score: float
