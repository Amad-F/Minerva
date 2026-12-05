from urllib.parse import urlparse, urlunparse

from sqlalchemy import create_engine, text
from sqlalchemy.orm import declarative_base, sessionmaker

from config import Config

Base = declarative_base()
_engine = None
_Session = None


def ensure_mysql_database(db_url: str) -> None:
    """MySQL won't create the database for us, so connect to the server and create it if needed."""
    parsed = urlparse(db_url)
    db_name = parsed.path.lstrip("/")
    if not db_name:
        raise ValueError("Database name is missing from DATABASE_URL")
    server = create_engine(urlunparse(parsed._replace(path="")))
    try:
        with server.connect() as conn:
            conn.execute(text(f"CREATE DATABASE IF NOT EXISTS `{db_name}` CHARACTER SET utf8mb4 COLLATE utf8mb4_unicode_ci"))
            conn.commit()
    finally:
        server.dispose()


def init_db(db_url: str | None = None) -> None:
    """Create the engine and tables. Safe to call more than once."""
    global _engine, _Session
    url = db_url or Config.DATABASE_URL
    if url.startswith("mysql"):
        ensure_mysql_database(url)
    _engine = create_engine(url)

    import models  # noqa: F401  (registers the tables on Base)

    Base.metadata.create_all(_engine)
    _Session = sessionmaker(bind=_engine, expire_on_commit=False)


def get_session():
    if _Session is None:
        init_db()
    return _Session()


def save_interaction(agent_type: str, user_input: str, response, sources=None) -> None:
    from models import AgentInteraction

    with get_session() as session:
        session.add(AgentInteraction(agent_type=agent_type, user_input=user_input, agent_response=response, sources_json=sources))
        session.commit()


def save_quiz(topic: str, quiz: list) -> int:
    from models import GeneratedQuiz

    with get_session() as session:
        record = GeneratedQuiz(topic=topic, quiz_data_json=quiz)
        session.add(record)
        session.commit()
        return record.id


def get_quiz(quiz_id: int):
    from models import GeneratedQuiz

    with get_session() as session:
        return session.get(GeneratedQuiz, quiz_id)


def quiz_submitted(quiz_id: int) -> bool:
    """True once a quiz has been marked. The answers are shown after marking, so a second submission would be a free 100%."""
    from models import QuizAttempt

    with get_session() as session:
        return session.query(QuizAttempt.id).filter(QuizAttempt.quiz_id == quiz_id).first() is not None


def save_attempt(quiz_id: int, topic: str, score: int, total: int, answers: dict) -> None:
    from models import QuizAttempt

    with get_session() as session:
        session.add(QuizAttempt(quiz_id=quiz_id, topic=topic, score=score, total=total, answers_json=answers))
        session.commit()


def progress() -> list[dict]:
    """One row per topic: attempts, best and latest score, oldest-first trend. Weakest topics first."""
    from models import QuizAttempt

    with get_session() as session:
        attempts = session.query(QuizAttempt).order_by(QuizAttempt.id.asc()).all()

    by_topic: dict[str, dict] = {}
    for a in attempts:
        key = a.topic.strip().lower()
        pct = round(100 * a.score / a.total) if a.total else 0
        row = by_topic.setdefault(key, {"topic": a.topic, "attempts": 0, "best": 0, "latest": 0, "trend": []})
        row["attempts"] += 1
        row["best"] = max(row["best"], pct)
        row["latest"] = pct
        row["trend"].append(pct)
        row["last_attempt"] = a.timestamp
    return sorted(by_topic.values(), key=lambda r: (r["latest"], r["topic"].lower()))


def past_questions(topic: str, limit: int = 2) -> list[str]:
    """Question texts from the most recent quizzes on the same topic, so the Quizmaster doesn't repeat itself."""
    from models import GeneratedQuiz

    with get_session() as session:
        quizzes = (
            session.query(GeneratedQuiz)
            .filter(GeneratedQuiz.topic.ilike(topic.strip()))
            .order_by(GeneratedQuiz.id.desc())
            .limit(limit)
            .all()
        )
    return [q["question"] for quiz in quizzes for q in (quiz.quiz_data_json or []) if isinstance(q, dict) and q.get("question")]


def history() -> tuple[list, list]:
    from models import AgentInteraction, GeneratedQuiz

    with get_session() as session:
        interactions = session.query(AgentInteraction).order_by(AgentInteraction.id.desc()).all()
        quizzes = session.query(GeneratedQuiz).order_by(GeneratedQuiz.id.desc()).all()
    return interactions, quizzes
