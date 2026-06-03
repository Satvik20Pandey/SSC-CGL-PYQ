"""Exam evaluation: scoring, weak/strong areas, Lucent GK & Maths focus topics."""

from __future__ import annotations

SECTION_NAMES = {
    "reasoning": "General Intelligence & Reasoning",
    "gk": "General Awareness",
    "quant": "Quantitative Aptitude",
    "english": "English Comprehension",
}

CUTOFF = 160
MARKS_CORRECT = 2
MARKS_WRONG = -0.5


def evaluate_exam(paper: dict, responses: dict) -> dict:
    """
    responses: {question_id(str): {"answer": "a"|None, "marked_review": bool}}
    """
    questions = paper["questions"]
    section_stats: dict[str, dict] = {}
    topic_stats: dict[str, dict] = {}
    answers_detail = []
    correct = wrong = unattempted = 0
    score = 0.0

    for q in questions:
        qid = str(q["id"])
        section = q["section"]
        topic = q.get("topic", "General")
        resp = responses.get(qid, {})
        user_ans = (resp.get("answer") or "").lower().strip()
        correct_ans = (q.get("correct_answer") or "").lower().strip()
        marked_review = bool(resp.get("marked_review", False))

        if section not in section_stats:
            section_stats[section] = {"correct": 0, "wrong": 0, "unattempted": 0, "score": 0.0, "total": 0}
        section_stats[section]["total"] += 1

        if topic not in topic_stats:
            topic_stats[topic] = {"correct": 0, "wrong": 0, "total": 0, "section": section}
        topic_stats[topic]["total"] += 1

        status = "unattempted"
        q_score = 0.0

        if not user_ans:
            unattempted += 1
            section_stats[section]["unattempted"] += 1
        elif user_ans == correct_ans and correct_ans:
            correct += 1
            q_score = MARKS_CORRECT
            score += MARKS_CORRECT
            status = "correct"
            section_stats[section]["correct"] += 1
            section_stats[section]["score"] += MARKS_CORRECT
            topic_stats[topic]["correct"] += 1
        else:
            wrong += 1
            q_score = MARKS_WRONG
            score += MARKS_WRONG
            status = "wrong"
            section_stats[section]["wrong"] += 1
            section_stats[section]["score"] += MARKS_WRONG
            topic_stats[topic]["wrong"] += 1

        answers_detail.append({
            "id": q["id"],
            "section": section,
            "section_name": SECTION_NAMES.get(section, section),
            "question": q["text"][:500],
            "options": q.get("options", {}),
            "your_answer": user_ans.upper() if user_ans else "—",
            "correct_answer": correct_ans.upper() if correct_ans else "—",
            "status": status,
            "marks_obtained": q_score,
            "marked_review": marked_review,
            "topic": topic,
            "lucent_reference": q.get("lucent_reference", topic),
            "explanation": q.get("explanation", ""),
        })

    weak_areas = []
    strong_areas = []
    focus_topics = []

    for topic, stats in sorted(topic_stats.items(), key=lambda x: x[1]["wrong"], reverse=True):
        if stats["total"] == 0:
            continue
        accuracy = stats["correct"] / stats["total"] * 100
        entry = {
            "topic": topic,
            "section": SECTION_NAMES.get(stats["section"], stats["section"]),
            "accuracy": round(accuracy, 1),
            "correct": stats["correct"],
            "wrong": stats["wrong"],
            "total": stats["total"],
        }
        if accuracy < 50 and stats["wrong"] >= 1:
            weak_areas.append(entry)
            focus_topics.append({
                "topic": topic,
                "book": "Lucent GK" if stats["section"] == "gk" else (
                    "Lucent Mathematics / RS Aggarwal" if stats["section"] == "quant" else (
                        "Lucent English" if stats["section"] == "english" else "Lucent Reasoning"
                    )
                ),
                "priority": "High" if accuracy < 30 else "Medium",
            })
        elif accuracy >= 75:
            strong_areas.append(entry)

    section_scores = {
        k: {
            "name": SECTION_NAMES.get(k, k),
            "score": round(v["score"], 2),
            "max_score": v["total"] * MARKS_CORRECT,
            "correct": v["correct"],
            "wrong": v["wrong"],
            "unattempted": v["unattempted"],
            "accuracy": round(v["correct"] / v["total"] * 100, 1) if v["total"] else 0,
        }
        for k, v in section_stats.items()
    }

    passed = score >= CUTOFF

    return {
        "score": round(score, 2),
        "max_score": 200,
        "cutoff": CUTOFF,
        "passed": passed,
        "correct": correct,
        "wrong": wrong,
        "unattempted": unattempted,
        "accuracy": round(correct / len(questions) * 100, 1) if questions else 0,
        "section_scores": section_scores,
        "weak_areas": weak_areas[:10],
        "strong_areas": strong_areas[:10],
        "focus_topics": focus_topics[:15],
        "answers_detail": answers_detail,
        "pass_message": (
            f"Congratulations! You scored {round(score, 2)}/200 and cleared the cutoff of {CUTOFF}."
            if passed else
            f"You scored {round(score, 2)}/200. Cutoff is {CUTOFF}. Keep practicing!"
        ),
    }
