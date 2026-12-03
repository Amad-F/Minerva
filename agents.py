"""The three oracles. Each one retrieves context from the index and asks the LLM for a strict JSON answer."""

import json

from config import Config


class AgentError(Exception):
    pass


def format_context(chunks: list[dict]) -> str:
    return "\n\n---\n\n".join(f"[{c['source']}]\n{c['text']}" for c in chunks)


def unique_sources(chunks: list[dict]) -> list[str]:
    return list(dict.fromkeys(c["source"] for c in chunks))


def parse_json(raw: str) -> dict:
    """Parse the model's reply, tolerating a ```json fence around it."""
    text = raw.strip()
    if text.startswith("```"):
        text = text.split("\n", 1)[1] if "\n" in text else ""
        text = text.rsplit("```", 1)[0]
    try:
        data = json.loads(text)
    except json.JSONDecodeError as exc:
        raise AgentError("The model returned something that wasn't valid JSON. Please try again.") from exc
    if not isinstance(data, dict):
        raise AgentError("Unexpected response format from the model.")
    return data


class BaseAgent:
    k = 8

    def __init__(self, rag, llm=None):
        self.rag = rag
        self._llm = llm  # injectable for tests

    def call_llm(self, system: str, user: str) -> dict:
        messages = [{"role": "system", "content": system}, {"role": "user", "content": user}]
        if self._llm is not None:
            return parse_json(self._llm(messages))

        from litellm import completion

        try:
            response = completion(
                model=Config.LLM_MODEL, messages=messages, response_format={"type": "json_object"}, temperature=0.3
            )
        except Exception as exc:
            raise AgentError(f"The language model could not be reached: {exc}") from exc
        return parse_json(response.choices[0].message.content)


EXPLAINER_PROMPT = """You are a patient university lecturer who explains things clearly and accurately, using only the course \
material provided.

Rules:
1. Find every part of the CONTEXT that is relevant to the question.
2. Combine them into one clear explanation. If the material uses steps, lists or a particular structure, follow it.
3. Do not add facts, examples or interpretations that are not in the CONTEXT.
4. If the CONTEXT does not answer the question, the explanation must be exactly: \
"The answer to that question is not available in the provided documents." and sources must be empty.
5. Each chunk in the CONTEXT starts with its file name in square brackets. List the files you actually used.

Reply with a single JSON object:
{"explanation": "<your explanation>", "sources": ["<file name>", ...]}"""

SUMMARIZER_PROMPT = """You are a technical writer who distils course material into short, structured summaries for a \
student revising before an exam.

Rules:
1. Read the whole CONTEXT before writing.
2. Only use information from the CONTEXT. No opinions or outside knowledge.

Reply with a single JSON object:
{"summary": {"overview": "<one sentence on the core idea>", \
"key_points": ["<3 to 5 crucial takeaways>"], \
"conclusion": "<one or two sentences on why it matters>"}}"""

QUIZMASTER_PROMPT = """You are an experienced examiner writing multiple-choice questions for a university course.

Rules:
1. Write exactly 5 questions on the TOPIC, each testing a different important fact or concept from the CONTEXT.
2. Every question and correct answer must be answerable from the CONTEXT alone.
3. Each question has one clearly correct option and three plausible but wrong distractors of similar length.
4. Mix recall questions with questions that apply a concept.
5. Do not repeat or lightly reword any of the PREVIOUS QUESTIONS.
6. For each question, write a one or two sentence explanation of why the correct answer is right, based on the \
CONTEXT. The student sees it after answering, so it should teach, not just restate the answer.

Reply with a single JSON object:
{"quiz": [{"question": "...", "options": {"A": "...", "B": "...", "C": "...", "D": "..."}, "correct_answer": "A", \
"explanation": "..."}, ...]}"""


class ExplainerAgent(BaseAgent):
    k = 10

    def run(self, question: str) -> dict:
        chunks = self.rag.retrieve(question, k=self.k)
        if not chunks:
            return {"explanation": "I couldn't find anything relevant in the indexed documents.", "sources": []}
        data = self.call_llm(EXPLAINER_PROMPT, f"CONTEXT:\n{format_context(chunks)}\n\nQUESTION:\n{question}")
        allowed = set(unique_sources(chunks))
        sources = [s for s in data.get("sources", []) if s in allowed]  # drop anything the model made up
        return {"explanation": str(data.get("explanation", "")).strip(), "sources": sources}


class SummarizerAgent(BaseAgent):
    k = 15

    def run(self, topic: str) -> dict:
        chunks = self.rag.retrieve(topic, k=self.k)
        if not chunks:
            return {"summary": None, "message": "I couldn't find anything on that topic in the indexed documents."}
        data = self.call_llm(SUMMARIZER_PROMPT, f"TOPIC: {topic}\n\nCONTEXT:\n{format_context(chunks)}")
        summary = data.get("summary") or {}
        if not isinstance(summary, dict):
            raise AgentError("The summary came back in an unexpected format. Please try again.")
        return {
            "summary": {
                "overview": str(summary.get("overview", "")),
                "key_points": [str(p) for p in summary.get("key_points", [])][:5],
                "conclusion": str(summary.get("conclusion", "")),
            },
            "sources": unique_sources(chunks),
        }


def valid_question(q) -> bool:
    if not isinstance(q, dict) or not q.get("question"):
        return False
    options = q.get("options")
    answer = str(q.get("correct_answer", "")).strip().upper()
    return isinstance(options, dict) and set(options) == {"A", "B", "C", "D"} and answer in options


def grade(quiz: list[dict], answers: dict) -> tuple[int, list[dict]]:
    """Mark a submitted quiz on the server, so the score can't be faked from the browser.

    `answers` maps question index (as a string, since it arrives as JSON) to the chosen letter.
    """
    results, score = [], 0
    for i, q in enumerate(quiz):
        chosen = str(answers.get(str(i), "")).strip().upper() or None
        correct = chosen == q["correct_answer"]
        score += correct
        results.append(
            {
                "chosen": chosen,
                "correct": correct,
                "correct_answer": q["correct_answer"],
                "explanation": q.get("explanation", ""),
            }
        )
    return score, results


class QuizmasterAgent(BaseAgent):
    k = 10

    def run(self, topic: str, previous: list[str] | None = None) -> dict:
        chunks = self.rag.retrieve(topic, k=self.k)
        if not chunks:
            return {"quiz": []}
        prev = "\n".join(f"- {q}" for q in previous or []) or "(none)"
        data = self.call_llm(
            QUIZMASTER_PROMPT, f"TOPIC: {topic}\n\nPREVIOUS QUESTIONS:\n{prev}\n\nCONTEXT:\n{format_context(chunks)}"
        )
        quiz = []
        for q in data.get("quiz", []):
            if valid_question(q):  # skip malformed questions rather than showing a broken quiz
                quiz.append(
                    {
                        "question": str(q["question"]),
                        "options": {k: str(q["options"][k]) for k in "ABCD"},
                        "correct_answer": str(q["correct_answer"]).strip().upper(),
                        "explanation": str(q.get("explanation") or "").strip(),
                    }
                )
        return {"quiz": quiz}
