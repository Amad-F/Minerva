from datetime import datetime, timezone

from sqlalchemy import JSON, Column, DateTime, Integer, String, Text

from database import Base


def _now():
    return datetime.now(timezone.utc).replace(tzinfo=None)


class AgentInteraction(Base):
    __tablename__ = "agent_interactions"

    id = Column(Integer, primary_key=True, autoincrement=True)
    agent_type = Column(String(50), nullable=False)
    user_input = Column(Text, nullable=False)
    agent_response = Column(JSON, nullable=False)
    sources_json = Column(JSON, nullable=True)
    timestamp = Column(DateTime, default=_now)

    def __repr__(self):
        return f"<AgentInteraction {self.id}: {self.agent_type}>"


class GeneratedQuiz(Base):
    __tablename__ = "generated_quizzes"

    id = Column(Integer, primary_key=True, autoincrement=True)
    topic = Column(String(255), nullable=False)
    quiz_data_json = Column(JSON, nullable=False)
    timestamp = Column(DateTime, default=_now)

    def __repr__(self):
        return f"<GeneratedQuiz {self.id}: {self.topic}>"


class QuizAttempt(Base):
    __tablename__ = "quiz_attempts"

    id = Column(Integer, primary_key=True, autoincrement=True)
    quiz_id = Column(Integer, nullable=False, index=True)
    topic = Column(String(255), nullable=False)
    score = Column(Integer, nullable=False)
    total = Column(Integer, nullable=False)
    answers_json = Column(JSON, nullable=False)
    timestamp = Column(DateTime, default=_now)

    def __repr__(self):
        return f"<QuizAttempt {self.id}: {self.score}/{self.total} on {self.topic}>"
