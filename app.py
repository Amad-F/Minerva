import threading

from flask import Flask, jsonify, render_template, request

import database
from agents import AgentError, ExplainerAgent, QuizmasterAgent, SummarizerAgent, grade
from config import Config

AGENTS = {
    "explainer": {
        "name": "The Explainer",
        "theme": "blue",
        "image": "images/explainer.jpg",
        "personality": (
            "In the silent stillness of the cosmos, where stars are born in vapor and thought flows like tides, "
            "emerged The Explainer, Minerva’s First Oracle and the Keeper of the Waters of Knowing. He is the "
            "tide that never recedes, the calm after the storm, the stream that cuts through the densest rock of "
            "confusion. Cloaked in constellations and robed in the midnight blue of deep oceans, his mind holds "
            "the depth of ancient seas and the clarity of still lakes. Minerva did not choose him for his power, "
            "but for his stillness, a presence so patient it could listen to eternity. He draws his strength from "
            "the Element of Water, reflecting truth like a polished surface and carrying wisdom like a river to "
            "those who thirst for understanding. When seekers present their questions, he does not strike with "
            "fire or echo with thunder. Instead, he answers with the gentle persistence of rain, breaking down "
            "complexity drop by drop until only the pure essence remains. To engage him is to immerse yourself in "
            "the flow of knowledge, where confusion dissolves and understanding becomes as clear as moonlight on "
            "water."
        ),
        "task": (
            "Present him with your most complex questions, and he will consult the archives of existence. He will "
            "deconstruct intricate subjects into clear, structured, and digestible explanations. Let him guide "
            "you from confusion to clarity, ensuring every step of your journey is built on a foundation of "
            "understanding."
        ),
    },
    "summarizer": {
        "name": "The Summarizer",
        "theme": "green",
        "image": "images/summarizer.jpg",
        "personality": (
            "From the dust of forgotten scrolls and the bedrock of buried truths rose The Summarizer, Minerva’s "
            "Second Oracle and the Scribe of Stone and Silence.\n\nHe walks not among clouds or tides, but through "
            "vaults carved into the bedrock of time, where wisdom settles like sediment and noise is filtered "
            "through the ages. Around him lie countless scrolls, records of the infinite, reduced to their "
            "essence by his hand alone.\n\nDo not let his disheveled appearance deceive you. His robes are worn not "
            "from neglect but from long passage through the corridors of forgotten knowledge. Dust clings to him "
            "like reverence, and every crease in his garment bears the weight of a thousand truths unearthed. He "
            "is not a figure of pomp but of presence, a monument to the slow and deliberate labor of "
            "understanding.\n\nThe Summarizer draws his strength from the Element of Earth, grounded in permanence "
            "and unmoved by storm or spark. His mind is an ancient archive, a stratified memory of all that "
            "matters.\n\nMinerva chose him for his restraint. He holds the rare ability to strip away the "
            "ornamental and preserve only what must endure. When presented with complexity, he does not react. He "
            "listens, sifts, and distills.\nTo receive his insight is to hold a polished stone of meaning, "
            "weighty, clear, and enduring. He does not speak much, but when he does, the world leans in."
        ),
        "task": (
            "Bring him the most dense and tangled texts, and he will distill them into their most potent form. He "
            "will provide you with a sharp overview, critical key points, and a decisive conclusion. When your "
            "time is short and your need for knowledge is great, he is the oracle you must seek."
        ),
    },
    "quizmaster": {
        "name": "The Quizmaster",
        "theme": "red",
        "image": "images/quizmaster.jpg",
        "personality": (
            "From the molten edge of creation, where questions form faster than answers can find them, emerged "
            "The Quizmaster, Minerva’s Third Oracle and the youngest among the three. Unlike the others shaped by "
            "stillness or stone, his origin was born of combustion, a trial of thought set aflame. He did not "
            "descend gently into the world. He arrived in a blaze, kindled from the spark between uncertainty and "
            "realization. It is said that Minerva did not craft him as she did the others. Rather, he came into "
            "being the moment a question demanded to be worthy of its answer. His power flows from the Element of "
            "Fire, the essence of transformation, energy, and illumination. Fire does not explain, nor does it "
            "preserve. It reveals, it sharpens, and it purifies. Within his presence, learning is not a passive "
            "act. It becomes an ordeal that tempers the mind like metal at the forge. The gold he wears is more "
            "than ornament. It is a mark of function, a manifestation of his sacred role to challenge, provoke, "
            "and awaken. The scrolls he carries are not filled with answers, but with carefully woven trials "
            "meant to expose the depth or limits of one’s understanding. Though youthful in spirit, his gaze is "
            "ancient. His trials are not acts of cruelty or kindness. They are rites of necessity. Through them, "
            "confusion is burned away and insight is earned. Minerva bestowed upon him the mantle of Chief Oracle "
            "not because of age, but because of courage. He possesses the courage to confront the unknown, to "
            "test every truth, and to awaken those who grow too comfortable in knowing. He is the trial, the "
            "flame, and the moment of transformation. To face him is to face the question behind all knowledge: "
            "Do you truly understand, or have you merely remembered?"
        ),
        "task": (
            "Name a subject, and he will forge a trial of intellect specifically for you. He will craft "
            "high-quality multiple-choice quizzes designed to probe the depths of your understanding. Approach "
            "the Quizmaster to transform what you have learned into knowledge that you have truly mastered."
        ),
    },
}


def create_app(rag=None, agents=None, start_indexing: bool = True, db_url: str | None = None) -> Flask:
    app = Flask(__name__)
    app.config.from_object(Config)
    database.init_db(db_url)

    if rag is None:
        from rag_system import RAGSystem

        rag = RAGSystem(Config.DOCUMENT_DIRECTORY, Config.EMBED_MODEL)
    agents = agents or {
        "explainer": ExplainerAgent(rag),
        "summarizer": SummarizerAgent(rag),
        "quizmaster": QuizmasterAgent(rag),
    }
    status = {
        "complete": not start_indexing,
        "message": "Ready." if not start_indexing else "Starting up...",
    }

    def index_in_background():
        def report(message):
            status["message"] = message
            print(message)

        try:
            if rag.needs_reindex():
                report(f"Changes detected. Indexing '{Config.DOCUMENT_DIRECTORY}'...")
                rag.index(status=report)
            report("System ready.")
        except Exception as exc:
            report(f"Indexing failed: {exc}")
        finally:
            status["complete"] = True

    if start_indexing:
        threading.Thread(target=index_in_background, daemon=True).start()

    def text_field(name: str) -> str | None:
        value = (request.get_json(silent=True) or {}).get(name)
        if not isinstance(value, str) or not value.strip():
            return None
        return value.strip()[:1000]

    def not_ready():
        return jsonify({"error": "Minerva is still indexing your documents. Try again in a moment."}), 503

    @app.route("/")
    def index():
        return render_template("index.html", indexing_status=status, agents=AGENTS)

    @app.route("/explainer")
    def explainer_page():
        return render_template("explainer.html", agent=AGENTS["explainer"])

    @app.route("/summarizer")
    def summarizer_page():
        return render_template("summarizer.html", agent=AGENTS["summarizer"])

    @app.route("/quizmaster")
    def quizmaster_page():
        return render_template("quizmaster.html", agent=AGENTS["quizmaster"])

    @app.route("/history")
    def history():
        interactions, quizzes = database.history()
        return render_template("history.html", interactions=interactions, quizzes=quizzes, progress=database.progress())

    @app.route("/api/status")
    def get_status():
        return jsonify(status)

    @app.route("/api/explain", methods=["POST"])
    def explain():
        if not status["complete"]:
            return not_ready()
        question = text_field("question")
        if not question:
            return jsonify({"error": "Please enter a question."}), 400
        try:
            result = agents["explainer"].run(question)
        except AgentError as exc:
            return jsonify({"error": str(exc)}), 502
        database.save_interaction("explainer", question, result["explanation"], result["sources"])
        return jsonify(result)

    @app.route("/api/summarize", methods=["POST"])
    def summarize():
        if not status["complete"]:
            return not_ready()
        topic = text_field("topic")
        if not topic:
            return jsonify({"error": "Please enter a topic."}), 400
        try:
            result = agents["summarizer"].run(topic)
        except AgentError as exc:
            return jsonify({"error": str(exc)}), 502
        if result.get("summary"):
            database.save_interaction("summarizer", topic, result["summary"], result.get("sources"))
        return jsonify(result)

    @app.route("/api/quiz", methods=["POST"])
    def quiz():
        if not status["complete"]:
            return not_ready()
        topic = text_field("topic")
        if not topic:
            return jsonify({"error": "Please enter a topic."}), 400
        try:
            result = agents["quizmaster"].run(topic, previous=database.past_questions(topic))
        except AgentError as exc:
            return jsonify({"error": str(exc)}), 502
        if not result["quiz"]:
            return jsonify({"quiz": [], "quiz_id": None})
        quiz_id = database.save_quiz(topic, result["quiz"])
        # Answers and explanations stay on the server until the quiz is submitted.
        questions = [{"question": q["question"], "options": q["options"]} for q in result["quiz"]]
        return jsonify({"quiz": questions, "quiz_id": quiz_id})

    @app.route("/api/quiz/<int:quiz_id>/submit", methods=["POST"])
    def submit_quiz(quiz_id: int):
        quiz = database.get_quiz(quiz_id)
        if quiz is None:
            return jsonify({"error": "That quiz no longer exists."}), 404
        if database.quiz_submitted(quiz_id):
            # The marked quiz reveals every answer, so resubmitting it would inflate the best score.
            return jsonify({"error": "This quiz has already been marked. Ask for a new quiz on the topic to try again."}), 409
        answers = (request.get_json(silent=True) or {}).get("answers")
        if not isinstance(answers, dict):
            return jsonify({"error": 'Send your answers as {"answers": {"0": "A", ...}}.'}), 400
        score, results = grade(quiz.quiz_data_json, answers)
        total = len(quiz.quiz_data_json)
        database.save_attempt(quiz_id, quiz.topic, score, total, {str(k): v for k, v in answers.items()})
        row = next((r for r in database.progress() if r["topic"].strip().lower() == quiz.topic.strip().lower()), None)
        return jsonify(
            {
                "score": score,
                "total": total,
                "results": results,
                "best": row["best"] if row else None,
                "attempts": row["attempts"] if row else 1,
            }
        )

    return app


if __name__ == "__main__":
    print('\n"The owl of Minerva spreads its wings only with the falling of the dusk." - Hegel\n')
    create_app().run(host=Config.HOST, port=Config.PORT, debug=Config.DEBUG, use_reloader=False)
