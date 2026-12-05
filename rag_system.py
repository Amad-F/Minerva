"""Indexes a folder of course material into LanceDB and retrieves relevant chunks for the agents."""

import json
import os
from pathlib import Path

from chunking import chunk_text

DB_DIR = "lancedb_data"
TABLE = "minerva_docs"
STATE_FILE = os.path.join(DB_DIR, "index_state.json")
EXTENSIONS = (".pptx", ".docx", ".pdf", ".ipynb", ".txt", ".py", ".md")


def read_file(path: str) -> str:
    """Extract plain text from lecture slides, documents, notebooks and code."""
    try:
        if path.endswith(".pptx"):
            from pptx import Presentation

            slides = Presentation(path).slides
            # One line per paragraph, not per run: a run ends wherever the formatting changes (a bold word,
            # a link), so joining runs with newlines would break sentences apart.
            return "\n".join(
                para.text
                for slide in slides
                for shape in slide.shapes
                if shape.has_text_frame
                for para in shape.text_frame.paragraphs
                if para.text.strip()
            )
        if path.endswith(".docx"):
            import docx

            return "\n".join(p.text for p in docx.Document(path).paragraphs)
        if path.endswith(".pdf"):
            from pypdf import PdfReader

            return "\n".join(page.extract_text() or "" for page in PdfReader(path).pages)
        if path.endswith(".ipynb"):
            import nbformat

            with open(path, encoding="utf-8") as f:
                nb = nbformat.read(f, as_version=4)
            return "\n\n".join(cell.source for cell in nb.cells if cell.cell_type in ("markdown", "code"))
        with open(path, encoding="utf-8", errors="ignore") as f:
            return f.read()
    except Exception as exc:
        print(f"Could not read {path}: {exc}")
        return ""


class RAGSystem:
    def __init__(self, directory: str, embed_model: str):
        self.directory = directory
        self.embed_model_name = embed_model
        self._model = None
        self.table = None
        try:
            self.table = self._db().open_table(TABLE)
        except Exception:
            pass  # nothing indexed yet

    @property
    def model(self):
        if self._model is None:
            from sentence_transformers import SentenceTransformer

            self._model = SentenceTransformer(self.embed_model_name)
        return self._model

    @staticmethod
    def _db():
        import lancedb

        return lancedb.connect(DB_DIR)

    def folder_state(self) -> dict[str, float]:
        state = {}
        for root, _, files in os.walk(self.directory):
            for name in files:
                if name.endswith(EXTENSIONS):
                    path = os.path.join(root, name)
                    try:
                        state[path] = os.path.getmtime(path)
                    except FileNotFoundError:
                        continue
        return state

    def source_name(self, path: str) -> str:
        """How a file is cited: its path inside the course folder, so week1/notes.md and week2/notes.md stay distinct."""
        return Path(os.path.relpath(path, self.directory)).as_posix()

    def needs_reindex(self) -> bool:
        if self.table is None:
            return True
        if not os.path.exists(STATE_FILE):
            return True
        with open(STATE_FILE, encoding="utf-8") as f:
            return json.load(f) != self.folder_state()

    def index(self, status=print) -> None:
        state = self.folder_state()
        if not state:
            status(f"No supported files found in '{self.directory}'.")
            return

        docs = []
        for i, path in enumerate(sorted(state), start=1):
            status(f"Reading {i}/{len(state)}: {os.path.basename(path)}")
            for chunk in chunk_text(read_file(path)):
                docs.append({"text": chunk, "source": self.source_name(path)})
        if not docs:
            status("Could not extract any text from the files.")
            return

        status(f"Embedding {len(docs)} chunks...")
        vectors = self.model.encode([d["text"] for d in docs], batch_size=32, normalize_embeddings=True, show_progress_bar=True)
        for doc, vec in zip(docs, vectors):
            doc["vector"] = vec.tolist()

        status("Saving the index...")
        self.table = self._db().create_table(TABLE, data=docs, mode="overwrite")
        Path(DB_DIR).mkdir(exist_ok=True)
        with open(STATE_FILE, "w", encoding="utf-8") as f:
            json.dump(state, f, indent=2)
        status(f"Indexed {len(docs)} chunks from {len(state)} files.")

    def retrieve(self, query: str, k: int = 7) -> list[dict]:
        """Top-k chunks as [{"text": ..., "source": ...}], best first."""
        if self.table is None:
            return []
        vector = self.model.encode(query, normalize_embeddings=True).tolist()
        return [{"text": r["text"], "source": r["source"]} for r in self.table.search(vector).limit(k).to_list()]
