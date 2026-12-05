# Minerva

[![CI](https://github.com/Amad-F/Minerva/actions/workflows/ci.yml/badge.svg)](https://github.com/Amad-F/Minerva/actions/workflows/ci.yml)
![Python](https://img.shields.io/badge/python-3.10%2B-blue)
![License](https://img.shields.io/badge/license-MIT-green)

A study assistant that reads your own course material (lecture slides, notes, Jupyter notebooks, code) and gives you three AI tutors on top of it: one that explains, one that summarises and one that quizzes you. Every answer is grounded in your files, and the explanations tell you which file they came from.

<p align="center">
  <img src="static/images/explainer.jpg" width="31%" alt="The Explainer">
  <img src="static/images/summarizer.jpg" width="31%" alt="The Summarizer">
  <img src="static/images/quizmaster.jpg" width="31%" alt="The Quizmaster">
</p>

I built it for my own revision, which mostly meant searching through dozens of slide decks to find the one place a concept was explained. General chatbots answered confidently but often didn't match how the course taught things. Minerva only answers from the module's own material.

## The three oracles

| Oracle | You give it | You get back |
|---|---|---|
| **The Explainer** | a question | a structured explanation built only from your material, with the source files listed |
| **The Summarizer** | a topic | a one-line overview, 3 to 5 key points and a conclusion |
| **The Quizmaster** | a topic | five multiple-choice questions; submit them for a score, see which you got wrong and why, and avoid repeats of earlier quizzes on the same topic |

Everything is saved. The History page shows past questions, summaries and quizzes, plus a **progress table**: every topic you've been quizzed on, with your latest and best score and your scores over time, sorted so the topics that need revising come first.

<p align="center">
  <img src="docs/explainer-page.jpg" width="64%" alt="The Explainer's page">
  <img src="docs/quiz-scored.jpg" width="32%" alt="A marked quiz">
</p>

## How it works

```mermaid
flowchart LR
    F[Course folder<br/>pptx, docx, pdf, ipynb, py, md] --> C[Chunk<br/>1000 chars, 150 overlap]
    C --> E[Embed<br/>all-mpnet-base-v2]
    E --> V[(LanceDB)]
    Q[Question or topic] --> R[Retrieve top chunks]
    V --> R
    R --> A{Oracle}
    A --> L[LLM via LiteLLM<br/>JSON output]
    L --> UI[Web UI]
    L --> DB[(SQLite / MySQL<br/>history)]
```

- **Indexing runs in the background** when the app starts, and only when files in the folder have changed since last time (it compares modification times). The UI shows progress until it's done.
- **Each oracle has its own prompt and output schema.** The model is asked for JSON, and the response is checked before it reaches the browser: invented source names are removed from explanations, and quiz questions without exactly four options or with an invalid answer letter are dropped instead of showing a broken quiz.
- **Quizzes are marked on the server.** The browser only receives the questions and options. Answers and explanations stay in the database until you submit, then the server grades the attempt, stores it and returns per-question feedback. Each quiz can be marked once, since the marked quiz shows every answer; trying again means asking for a new quiz on the topic, which avoids repeating earlier questions. Each explanation is written from the course material, so a wrong answer becomes something to learn from, not just a red cross.
- **Retrieved chunks are labelled with their file name** so the model can cite them, and the Explainer is told to say plainly when the answer isn't in the material rather than falling back on general knowledge.
- **Any LLM provider works.** Calls go through [LiteLLM](https://github.com/BerriAI/litellm), so switching from DeepSeek to OpenAI, Gemini or a local model is a one-line change in `.env`.

## Running it

```bash
python -m venv venv
source venv/bin/activate          # Windows: venv\Scripts\activate
pip install -r requirements.txt
cp .env.example .env
```

In `.env`, set your API key (DeepSeek by default) and `DOCUMENT_DIRECTORY` to the folder holding your course material. Then:

```bash
python app.py
```

Open http://127.0.0.1:5001. The first start downloads the embedding model and indexes your files, which can take a few minutes for a large folder.

On Windows, `run_minerva.bat` creates the virtual environment, installs everything and starts the app.

History is stored in SQLite by default (`minerva.db`). To use MySQL instead, set `DATABASE_URL=mysql+pymysql://user:password@localhost:3306/minerva_db`; the database is created automatically if it doesn't exist.

## API

| Method | Path | |
|---|---|---|
| `POST` | `/api/explain` | `{"question": "..."}` → explanation and source files |
| `POST` | `/api/summarize` | `{"topic": "..."}` → overview, key points, conclusion |
| `POST` | `/api/quiz` | `{"topic": "..."}` → `quiz_id` and five questions (no answers) |
| `POST` | `/api/quiz/<id>/submit` | `{"answers": {"0": "B", ...}}` → score, per-question results with explanations, best score on the topic |
| `GET` | `/api/status` | indexing progress |

## Project layout

```
app.py          Flask app factory, routes and the oracles' descriptions
agents.py       the three oracles: prompts, LLM calls, output validation
rag_system.py   file reading, indexing and retrieval (LanceDB + sentence-transformers)
chunking.py     recursive text splitter
database.py     SQLAlchemy setup and history queries
models.py       interaction, quiz and quiz-attempt tables
config.py       settings from .env
templates/      Jinja pages
static/         CSS, JS and artwork
tests/
```

## Tests

```bash
pip install -r requirements-dev.txt
ruff check .
pytest
```

36 tests, all passing. They use a fake retriever and a fake LLM, so they need no API key or model download:

| File | Tests | Covers |
|---|---|---|
| `test_app.py` | 17 | every page and API route against a temporary SQLite database, server-side grading, a quiz marked only once, progress tracking, error responses |
| `test_agents.py` | 12 | JSON parsing, source filtering, quiz validation and explanations, quiz history sent back to the model |
| `test_chunking.py` | 5 | chunk sizes, overlap, nothing lost |
| `test_rag_system.py` | 2 | slide text read a paragraph at a time, files in different folders cited by their path |

The three oracle pages and the scored quiz flow were also tested in a browser against a real database.

## License

MIT
