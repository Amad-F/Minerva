"""Split documents into overlapping chunks that end at natural boundaries where possible."""

SEPARATORS = ["\n\n", "\n", ". ", " ", ""]


def _split(text: str, size: int, separators: list[str]) -> list[str]:
    if len(text) <= size:
        return [text]
    sep, rest = separators[0], separators[1:]
    if sep == "":
        return [text[i : i + size] for i in range(0, len(text), size)]
    pieces = text.split(sep)
    out: list[str] = []
    for i, piece in enumerate(pieces):
        if i < len(pieces) - 1:
            piece += sep
        out.extend([piece] if len(piece) <= size else _split(piece, size, rest or [""]))
    return out


def chunk_text(text: str, size: int = 1000, overlap: int = 150) -> list[str]:
    if size <= 0 or not 0 <= overlap < size:
        raise ValueError("need size > 0 and 0 <= overlap < size")
    text = text.strip()
    if not text:
        return []

    chunks: list[str] = []
    current = ""
    for piece in _split(text, size, SEPARATORS):
        if len(current) + len(piece) <= size:
            current += piece
            continue
        if current.strip():
            chunks.append(current.strip())
        tail = current[-overlap:] if overlap else ""
        if " " in tail:
            tail = tail[tail.index(" ") + 1 :]
        current = tail + piece if len(tail) + len(piece) <= size else piece
    if current.strip():
        chunks.append(current.strip())
    return chunks
