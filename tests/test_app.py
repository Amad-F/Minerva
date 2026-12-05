import pytest

pytest.importorskip("sqlalchemy")

from conftest import FakeRAG  # noqa: E402

import database  # noqa: E402
from agents import ExplainerAgent, QuizmasterAgent, SummarizerAgent  # noqa: E402
from app import create_app  # noqa: E402

QUIZ = {
    "quiz": [
        {
            "question": f"Question {i}?",
            "options": {"A": "1", "B": "2", "C": "3", "D": "4"},
            "correct_answer": "B",
            "explanation": f"Because of fact {i}.",
        }
        for i in range(5)
    ]
}


def make_client(tmp_path, llm_payloads):
    import json

    def llm(messages):
        return json.dumps(llm_payloads[messages[0]["content"][:20]])

    rag = FakeRAG()
    agents = {
        "explainer": ExplainerAgent(rag, llm),
        "summarizer": SummarizerAgent(rag, llm),
        "quizmaster": QuizmasterAgent(rag, llm),
    }
    app = create_app(rag=rag, agents=agents, start_indexing=False, db_url=f"sqlite:///{tmp_path / 'test.db'}")
    app.testing = True
    return app.test_client()


@pytest.fixture
def client(tmp_path):
    from agents import EXPLAINER_PROMPT, QUIZMASTER_PROMPT, SUMMARIZER_PROMPT

    payloads = {
        EXPLAINER_PROMPT[:20]: {"explanation": "Step downhill.", "sources": ["week3.pptx"]},
        SUMMARIZER_PROMPT[:20]: {"summary": {"overview": "o", "key_points": ["k"], "conclusion": "c"}},
        QUIZMASTER_PROMPT[:20]: QUIZ,
    }
    return make_client(tmp_path, payloads)


@pytest.mark.parametrize("path", ["/", "/explainer", "/summarizer", "/quizmaster", "/history", "/api/status"])
def test_pages_render(client, path):
    assert client.get(path).status_code == 200


def test_explain_saves_history(client):
    r = client.post("/api/explain", json={"question": "What is gradient descent?"})
    assert r.status_code == 200
    assert r.get_json()["sources"] == ["week3.pptx"]
    interactions, _ = database.history()
    assert interactions[0].agent_type == "explainer"
    assert interactions[0].agent_response == "Step downhill."
    assert "What is gradient descent?" in client.get("/history").get_data(as_text=True)


def test_summarize(client):
    r = client.post("/api/summarize", json={"topic": "optimisation"})
    assert r.get_json()["summary"]["overview"] == "o"


def test_quiz_is_saved_and_fed_back_next_time(client):
    assert len(client.post("/api/quiz", json={"topic": "Gradient Descent"}).get_json()["quiz"]) == 5
    assert database.past_questions("gradient descent")[:2] == ["Question 0?", "Question 1?"]


def test_quiz_hides_answers_until_submitted(client):
    data = client.post("/api/quiz", json={"topic": "Optimisation"}).get_json()
    assert isinstance(data["quiz_id"], int)
    assert all(set(q) == {"question", "options"} for q in data["quiz"])


def test_submit_grades_on_the_server_and_tracks_progress(client):
    quiz_id = client.post("/api/quiz", json={"topic": "Optimisation"}).get_json()["quiz_id"]

    r = client.post(f"/api/quiz/{quiz_id}/submit", json={"answers": {"0": "B", "1": "b", "2": "A"}})
    body = r.get_json()
    assert r.status_code == 200
    assert (body["score"], body["total"]) == (2, 5)
    assert [x["correct"] for x in body["results"]] == [True, True, False, False, False]
    assert body["results"][2] == {"chosen": "A", "correct": False, "correct_answer": "B", "explanation": "Because of fact 2."}
    assert body["results"][3]["chosen"] is None

    # a quiz can only be marked once: its answers are on screen afterwards
    again = client.post(f"/api/quiz/{quiz_id}/submit", json={"answers": {str(i): "B" for i in range(5)}})
    assert again.status_code == 409

    # trying again means a new quiz on the same topic
    quiz_id = client.post("/api/quiz", json={"topic": "optimisation"}).get_json()["quiz_id"]
    body = client.post(f"/api/quiz/{quiz_id}/submit", json={"answers": {str(i): "B" for i in range(5)}}).get_json()
    assert body["score"] == 5 and body["best"] == 100 and body["attempts"] == 2

    [row] = database.progress()
    assert (row["topic"], row["attempts"], row["latest"], row["best"], row["trend"]) == ("Optimisation", 2, 100, 100, [40, 100])
    page = client.get("/history").get_data(as_text=True)
    assert "Your Progress" in page and "40 → 100" in page


def test_progress_lists_weakest_topics_first(client):
    for topic, answers in (("Strong topic", {str(i): "B" for i in range(5)}), ("Weak topic", {"0": "B"})):
        quiz_id = client.post("/api/quiz", json={"topic": topic}).get_json()["quiz_id"]
        client.post(f"/api/quiz/{quiz_id}/submit", json={"answers": answers})
    assert [r["topic"] for r in database.progress()] == ["Weak topic", "Strong topic"]


def test_submit_errors(client):
    assert client.post("/api/quiz/999/submit", json={"answers": {}}).status_code == 404
    quiz_id = client.post("/api/quiz", json={"topic": "x"}).get_json()["quiz_id"]
    assert client.post(f"/api/quiz/{quiz_id}/submit", json={"answers": ["A"]}).status_code == 400


@pytest.mark.parametrize("body", [{}, {"question": ""}, {"question": 42}])
def test_missing_input_is_rejected(client, body):
    assert client.post("/api/explain", json=body).status_code == 400


def test_bad_llm_output_returns_502(tmp_path):
    from agents import EXPLAINER_PROMPT

    c = make_client(tmp_path, {EXPLAINER_PROMPT[:20]: ["not", "an", "object"]})
    r = c.post("/api/explain", json={"question": "hi"})
    assert r.status_code == 502
    assert "error" in r.get_json()
