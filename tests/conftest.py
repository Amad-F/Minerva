import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))


class FakeRAG:
    """Returns fixed chunks instead of searching a real index."""

    def __init__(self, chunks=None):
        self.chunks = (
            chunks
            if chunks is not None
            else [
                {"text": "Gradient descent updates weights in the direction of the negative gradient.", "source": "week3.pptx"},
                {"text": "The learning rate controls the step size.", "source": "week3_notes.docx"},
            ]
        )
        self.queries = []

    def retrieve(self, query, k=7):
        self.queries.append((query, k))
        return self.chunks[:k]

    def needs_reindex(self):
        return False

    def index(self, status=print):
        pass
