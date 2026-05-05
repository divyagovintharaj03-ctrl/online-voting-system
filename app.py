from flask import Flask, render_template, request, redirect, url_for, session, jsonify
import json
import os
import uuid
from datetime import datetime

app = Flask(__name__)
app.secret_key = os.environ.get("SECRET_KEY", "silent_class_voting_secret_2024")

# ── In-memory store (resets on dyno restart; swap with DB for persistence) ──
polls = {}

def get_all_polls():
    return polls

# ── Routes ─────────────────────────────────────────────────────────────────

@app.route("/")
def index():
    active_polls = {k: v for k, v in polls.items() if v.get("active")}
    closed_polls = {k: v for k, v in polls.items() if not v.get("active")}
    return render_template("index.html", active_polls=active_polls, closed_polls=closed_polls)


@app.route("/create", methods=["GET", "POST"])
def create_poll():
    if request.method == "POST":
        question = request.form.get("question", "").strip()
        options_raw = request.form.getlist("option")
        options = [o.strip() for o in options_raw if o.strip()]
        poll_type = request.form.get("poll_type", "single")

        if not question or len(options) < 2:
            return render_template("create.html", error="Please provide a question and at least 2 options.")

        poll_id = str(uuid.uuid4())[:8]
        polls[poll_id] = {
            "id": poll_id,
            "question": question,
            "options": options,
            "votes": {opt: 0 for opt in options},
            "voters": [],          # track by session id
            "poll_type": poll_type,
            "active": True,
            "created_at": datetime.utcnow().strftime("%Y-%m-%d %H:%M UTC"),
        }
        return redirect(url_for("view_poll", poll_id=poll_id))

    return render_template("create.html", error=None)


@app.route("/poll/<poll_id>")
def view_poll(poll_id):
    poll = polls.get(poll_id)
    if not poll:
        return render_template("404.html"), 404

    voter_id = session.get("voter_id", str(uuid.uuid4()))
    session["voter_id"] = voter_id
    has_voted = voter_id in poll["voters"]

    total_votes = sum(poll["votes"].values())
    percentages = {}
    for opt, count in poll["votes"].items():
        percentages[opt] = round((count / total_votes * 100) if total_votes else 0, 1)

    return render_template("poll.html", poll=poll, has_voted=has_voted,
                           total_votes=total_votes, percentages=percentages)


@app.route("/vote/<poll_id>", methods=["POST"])
def vote(poll_id):
    poll = polls.get(poll_id)
    if not poll or not poll["active"]:
        return jsonify({"error": "Poll not found or closed"}), 404

    voter_id = session.get("voter_id", str(uuid.uuid4()))
    session["voter_id"] = voter_id

    if voter_id in poll["voters"]:
        return jsonify({"error": "Already voted"}), 400

    selected = request.form.getlist("choice")
    if poll["poll_type"] == "single" and len(selected) > 1:
        selected = [selected[0]]

    for choice in selected:
        if choice in poll["votes"]:
            poll["votes"][choice] += 1

    poll["voters"].append(voter_id)

    total_votes = sum(poll["votes"].values())
    percentages = {opt: round((cnt / total_votes * 100) if total_votes else 0, 1)
                   for opt, cnt in poll["votes"].items()}

    return jsonify({"success": True, "votes": poll["votes"],
                    "percentages": percentages, "total": total_votes})


@app.route("/close/<poll_id>", methods=["POST"])
def close_poll(poll_id):
    poll = polls.get(poll_id)
    if poll:
        poll["active"] = False
    return redirect(url_for("view_poll", poll_id=poll_id))


@app.route("/results/<poll_id>")
def results(poll_id):
    poll = polls.get(poll_id)
    if not poll:
        return render_template("404.html"), 404
    total_votes = sum(poll["votes"].values())
    percentages = {opt: round((cnt / total_votes * 100) if total_votes else 0, 1)
                   for opt, cnt in poll["votes"].items()}
    winner = max(poll["votes"], key=poll["votes"].get) if total_votes else None
    return render_template("results.html", poll=poll, total_votes=total_votes,
                           percentages=percentages, winner=winner)


@app.route("/api/poll/<poll_id>/live")
def live_poll(poll_id):
    poll = polls.get(poll_id)
    if not poll:
        return jsonify({"error": "Not found"}), 404
    total_votes = sum(poll["votes"].values())
    percentages = {opt: round((cnt / total_votes * 100) if total_votes else 0, 1)
                   for opt, cnt in poll["votes"].items()}
    return jsonify({"votes": poll["votes"], "percentages": percentages, "total": total_votes, "active": poll["active"]})


if __name__ == "__main__":
    port = int(os.environ.get("PORT", 5000))
    app.run(host="0.0.0.0", port=port, debug=False)
