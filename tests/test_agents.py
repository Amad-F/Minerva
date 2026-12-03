import json

import pytest
from conftest import FakeRAG

from agents import AgentError, ExplainerAgent, QuizmasterAgent, SummarizerAgent, format_context, grade, parse_json


def llm_returning(payload, seen=None):
    def fake(messages):
        if seen is not None:
            seen.append(messages)
        return payload if isinstance(payload, str) else json.dumps(payload)

    return fake


def test_parse_json_handles_code_fences():
    assert parse_json('```json\n{"a": 1}\n```') == {"a": 1}
    assert parse_json('{"a": 1}') == {"a": 1}


@pytest.mark.parametrize("bad", ["not json", "[1, 2]", "```\n```"])
def test_parse_json_rejects_garbage(bad):
    with pytest.raises(AgentError):
        parse_json(bad)


def test_context_labels_chunks_with_their_source():
    ctx = format_context([{"text": "abc", "source": "a.pdf"}])
    assert ctx == "[a.pdf]\nabc"


def test_explainer_keeps_only_real_sources():
    seen = []
    agent = ExplainerAgent(
        FakeRAG(), llm=llm_returning({"explanation": "It's an optimiser.", "sources": ["week3.pptx", "made_up.pdf"]}, seen)
    )
    result = agent.run("What is gradient descent?")
    assert result == {"explanation": "It's an optimiser.", "sources": ["week3.pptx"]}
    user_message = seen[0][1]["content"]
    assert "[week3.pptx]" in user_message and "What is gradient descent?" in user_message


def test_explainer_without_context_skips_the_llm():
    def boom(messages):
        raise AssertionError("LLM should not be called")

    result = ExplainerAgent(FakeRAG(chunks=[]), llm=boom).run("anything")
    assert result["sources"] == []


def test_summarizer_shapes_output():
    payload = {
        "summary": {"overview": "GD minimises loss.", "key_points": ["a", "b", "c", "d", "e", "f"], "conclusion": "Useful."}
    }
    result = SummarizerAgent(FakeRAG(), llm=llm_returning(payload)).run("gradient descent")
    assert result["summary"]["key_points"] == ["a", "b", "c", "d", "e"]
    assert result["sources"] == ["week3.pptx", "week3_notes.docx"]


def test_summarizer_rejects_wrong_shape():
    with pytest.raises(AgentError):
        SummarizerAgent(FakeRAG(), llm=llm_returning({"summary": "just a string"})).run("x")


def test_quizmaster_drops_malformed_questions_and_sends_history():
    good = {
        "question": "What sets step size?",
        "options": {"A": "LR", "B": "Loss", "C": "Bias", "D": "Epoch"},
        "correct_answer": "a",
    }
    missing_option = {"question": "Broken", "options": {"A": "1", "B": "2", "C": "3"}, "correct_answer": "A"}
    bad_answer = {"question": "Broken", "options": {"A": "1", "B": "2", "C": "3", "D": "4"}, "correct_answer": "E"}
    seen = []
    agent = QuizmasterAgent(FakeRAG(), llm=llm_returning({"quiz": [good, missing_option, bad_answer]}, seen))
    result = agent.run("gradient descent", previous=["What is a gradient?"])
    assert len(result["quiz"]) == 1
    assert result["quiz"][0]["correct_answer"] == "A"
    assert "- What is a gradient?" in seen[0][1]["content"]


def test_quiz_keeps_explanations():
    options = {"A": "1", "B": "2", "C": "3", "D": "4"}
    q = {"question": "Q?", "options": options, "correct_answer": "C", "explanation": " Because. "}
    result = QuizmasterAgent(FakeRAG(), llm=llm_returning({"quiz": [q]})).run("t")
    assert result["quiz"][0]["explanation"] == "Because."


def test_grade_counts_and_normalises_letters():
    quiz = [{"correct_answer": "A", "explanation": "e1"}, {"correct_answer": "D", "explanation": ""}]
    score, results = grade(quiz, {"0": " a ", "1": "B"})
    assert score == 1
    assert results[0] == {"chosen": "A", "correct": True, "correct_answer": "A", "explanation": "e1"}
    assert results[1]["correct"] is False
    assert grade(quiz, {})[0] == 0
