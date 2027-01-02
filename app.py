import hashlib
import hmac
import logging
import os
import secrets
import time
from datetime import timedelta

from flask import (Flask, jsonify, make_response, redirect, render_template, request, send_from_directory,
                   session, url_for)

import db
import learn
import practice
import search
from words import LEVELS

app = Flask(__name__)
log = logging.getLogger(__name__)

# ---- access protection: one password for the whole site ----
# The password is read from the environment variable STICKY_PASSWORD (never put it in the code).
# Without it the site stays closed. A signed cookie keeps you signed in on the phone.


def _load_secret_key():
    """Key that signs the login cookie. Made once and kept in the file sticky.secret next to app.py
    (not in Git), so you stay signed in after the server restarts."""
    path = os.path.join(os.path.dirname(os.path.abspath(__file__)), "sticky.secret")
    key = secrets.token_hex(32)
    try:
        fd = os.open(path, os.O_CREAT | os.O_EXCL | os.O_WRONLY, 0o600)   # fails if the file already exists
        with os.fdopen(fd, "w") as f:
            f.write(key)
        return key
    except FileExistsError:
        with open(path) as f:
            return f.read().strip() or key
    except OSError:
        log.warning("Cannot write %s: you will be signed out when the server restarts", path)
        return key


app.secret_key = _load_secret_key()
app.config.update(
    SESSION_COOKIE_HTTPONLY=True,
    SESSION_COOKIE_SAMESITE="Lax",
    # Secure = the cookie travels only over HTTPS. For local http:// testing set STICKY_INSECURE_COOKIE=1.
    SESSION_COOKIE_SECURE=os.environ.get("STICKY_INSECURE_COOKIE") != "1",
    PERMANENT_SESSION_LIFETIME=timedelta(days=365),   # stay signed in on the phone
)

PUBLIC_ENDPOINTS = {"static", "service_worker", "offline", "login", "logout"}   # no private data in these


def _password():
    return os.environ.get("STICKY_PASSWORD", "")


def _fingerprint(password):
    """Stored in the cookie: when you change the password, every old sign-in stops working."""
    return hashlib.sha256(("sticky:" + password).encode()).hexdigest()[:16]


def _logged_in(password):
    return hmac.compare_digest(str(session.get("pw", "")), _fingerprint(password))


def _safe_next(value):
    """Where to go after signing in: only paths inside this site."""
    value = value or "/"
    if not value.startswith("/") or value.startswith("//") or "\\" in value or value.startswith("/login"):
        return "/"
    return value


@app.before_request
def require_login():
    if request.endpoint in PUBLIC_ENDPOINTS:
        return None
    password = _password()
    if not password:
        return make_response("The site is closed: the server has no STICKY_PASSWORD set.", 503)
    if _logged_in(password):
        return None
    opens_page = (request.method == "GET" and "text/html" in request.headers.get("Accept", "")
                  and not request.headers.get("HX-Request"))
    if opens_page:
        return redirect(url_for("login", next=request.full_path.rstrip("?")))
    resp = make_response("Please sign in.", 401)       # live search (htmx) and practice answers get this
    resp.headers["HX-Redirect"] = url_for("login")     # htmx then opens the sign-in page
    return resp


@app.route("/login", methods=["GET", "POST"])
def login():
    password = _password()
    if not password:
        return make_response("The site is closed: the server has no STICKY_PASSWORD set.", 503)
    target = _safe_next(request.values.get("next"))
    if request.method == "POST":
        given = request.form.get("password", "")
        if hmac.compare_digest(given.encode(), password.encode()):
            session.clear()
            session["pw"] = _fingerprint(password)
            session.permanent = True
            return redirect(target)
        time.sleep(1)    # slows down guessing
        return render_template("login.html", error="Wrong password.", next=target), 401
    if _logged_in(password):
        return redirect(target)
    return render_template("login.html", error=None, next=target)


@app.route("/logout", methods=["POST"])
def logout():
    session.clear()
    return redirect(url_for("login"))


# Create the database file and tables on startup (safe to run many times).
db.init_db()



@app.template_global("asset")
def asset(filename):
    """URL of a static file with ?v=<modification time>: after an update the phone must not reuse an old copy."""
    path = os.path.join(app.static_folder, filename)
    try:
        version = int(os.path.getmtime(path))
    except OSError:
        version = 0
    return url_for("static", filename=filename, v=version)


# One sticky color per level; words without a level are grey. Classes are defined in static/style.css.
LEVEL_COLORS = {"A1": "c2", "A2": "c3", "B1": "c0", "B2": "c5", "C1": "c1", "C2": "c4"}


@app.template_filter("color")
def sticky_color(level):
    return LEVEL_COLORS.get(level, "c-none")


@app.template_global("peel")
def peel_px(status, progress):
    """Size (px) of the peeling corner of a sticky: flat when the word is known, fully peeling at 0/5.
    Unknown values (e.g. a card that is only a preview) count as a new word."""
    if status == "known":
        return 0
    return (5 - int(progress or 0)) * 4


@app.route("/")
def index():
    return render_template("index.html", total=db.count_words())


@app.route("/search")
def search_words():
    """Called by HTMX while typing; returns only an HTML fragment."""
    result = search.search_local(request.args.get("q", ""))
    return render_template("_results.html", **result)


@app.route("/lookup")
def lookup_word():
    """Explicit lookup (button or Enter): saved card or online preview."""
    result = search.lookup(request.args.get("q", ""))
    return render_template("_lookup.html", result=result)


@app.route("/add", methods=["POST"])
def add_word():
    translation = request.form.get("translation", "").strip()[:200]
    result = search.add_to_dictionary(request.form.get("word", ""), translation)
    result["learning"] = None   # None = just added; True / False = "Learn" was pressed and worked / failed
    if result["status"] == "added" and request.form.get("action") == "learn":
        started = learn.start_learning(result["card"]["word"])   # one Claude request: 5 sentences
        result["learning"] = started["ok"]
        if started["ok"]:
            result["card"] = db.get_word_card(result["card"]["word"])   # now with status and progress
    return render_template("_lookup.html", result=result)


@app.route("/words")
def words_list():
    show = request.args.get("show")
    if show not in ("new", "known"):
        show = "learning"   # default tab
    words_found = db.list_all_words(show)
    return render_template("words.html", words=words_found, show=show)


@app.context_processor
def inject_due_count():
    """Number of words ready for practice, shown as a badge on the Practice tab."""
    return {"due_count": db.count_due()}


@app.route("/word/<word>")
def word_page(word):
    card = db.get_word_card(search.normalize_word(word))
    if card is None:
        return render_template("404.html"), 404
    return render_template("word.html", card=card, sentences=db.get_sentences(card["word"]))


# ---- editing and deleting cards ----

MAX_FORM_MEANINGS = 50


def parse_edit_form(form):
    """Read the edit form. Returns (phonetic, translation, rows); rows include blank/removed ones."""
    try:
        count = max(0, min(int(form.get("count", 0)), MAX_FORM_MEANINGS))
    except ValueError:
        count = 0
    rows = []
    for i in range(count):
        p = "m%d_" % i
        rows.append({
            "part_of_speech": form.get(p + "pos", "").strip()[:50],
            "definition": form.get(p + "definition", "").strip()[:1000],
            "example": form.get(p + "example", "").strip()[:500],
            "synonyms": form.get(p + "synonyms", "").strip()[:300],  # text, as typed
            "remove": (p + "remove") in form,
        })
    return form.get("phonetic", "").strip()[:100], form.get("translation", "").strip()[:200], rows


def rows_to_meanings(rows):
    """Keep rows that are not removed and have a definition; convert to DB format."""
    meanings = []
    for r in rows:
        if r["remove"] or not r["definition"]:
            continue
        synonyms = [s.strip() for s in r["synonyms"].split(",") if s.strip()]
        meanings.append({
            "part_of_speech": r["part_of_speech"] or None,
            "definition": r["definition"],
            "example": r["example"] or None,
            "synonyms": list(dict.fromkeys(synonyms))[:10],  # no repeats, keep order
        })
    return meanings


def parse_level(raw):
    """'b1' -> 'B1'; empty or unknown -> None."""
    level = (raw or "").strip().upper()
    return level if level in LEVELS else None


BLANK_ROW = {"part_of_speech": "", "definition": "", "example": "", "synonyms": "", "remove": False}


@app.route("/word/<word>/edit", methods=["GET", "POST"])
def edit_word(word):
    word = search.normalize_word(word)
    card = db.get_word_card(word)
    if card is None:
        return render_template("404.html"), 404

    error = None
    if request.method == "POST":
        phonetic, translation, rows = parse_edit_form(request.form)
        level = parse_level(request.form.get("level"))
        meanings = rows_to_meanings(rows)
        if meanings:
            db.update_word(word, phonetic or None, translation or None, meanings, level)
            return redirect(url_for("word_page", word=word))
        error = ("A word needs at least one meaning with a definition. "
                 "To remove the whole word, use Delete.")
    else:
        phonetic = card["phonetic"] or ""
        level = card["level"]
        translation = card["translation"] or ""
        rows = [
            {**m, "synonyms": ", ".join(m["synonyms"]), "part_of_speech": m["part_of_speech"] or "",
             "example": m["example"] or "", "remove": False}
            for m in card["meanings"]
        ] + [dict(BLANK_ROW)]  # one empty block for adding a new meaning
    return render_template("edit.html", word=word, phonetic=phonetic, translation=translation, level=level,
                           meanings=rows, error=error)


@app.route("/word/<word>/delete", methods=["GET", "POST"])
def delete_word(word):
    word = search.normalize_word(word)
    card = db.get_word_card(word)
    if card is None:
        return render_template("404.html"), 404
    if request.method == "POST":
        db.delete_word(word)
        return redirect(url_for("words_list"))
    return render_template("delete.html", card=card)


# ---- learning ----

LEARN_ERRORS = {
    "unavailable": "Could not create sentences right now. Try again in a minute.",
    "not_in_dictionary": "This word is not in your dictionary.",
}


# ---- status switch on the word page ----

@app.route("/word/<word>/status", methods=["POST"])
def change_status(word):
    """New / Learning / Known buttons. Answers HX-Refresh on success, or a short error text."""
    word = search.normalize_word(word)
    new_status = request.form.get("status")
    card = db.get_word_card(word)
    if card is None or new_status not in ("new", "learning", "known"):
        return "", 400
    if new_status == card["status"]:
        return "", 204
    if new_status == "learning":          # may create the sentences (one Claude request)
        result = learn.start_learning(word)
        if not result["ok"]:
            return LEARN_ERRORS.get(result["error"], "Something went wrong.")
    else:
        db.set_status(word, new_status)
    resp = make_response("")
    resp.headers["HX-Refresh"] = "true"
    return resp


@app.route("/word/<word>/reset", methods=["POST"])
def reset_word(word):
    word = search.normalize_word(word)
    if db.get_word_card(word) is None:
        return render_template("404.html"), 404
    db.reset_progress(word)
    return redirect(url_for("word_page", word=word))


# ---- practice ----

@app.route("/practice")
def practice_page():
    ex = practice.next_exercise()
    if ex is None:
        return render_template("practice.html", ex=None, **practice.summary())
    return render_template("practice.html", ex=ex)


@app.route("/practice/answer", methods=["POST"])
def practice_answer():
    """Called by static/practice.js after Check / Show answer."""
    word = search.normalize_word(request.form.get("word", ""))
    result = practice.record_answer(word, request.form.get("correct") == "1")
    if result is None:
        return jsonify(ok=False), 400
    return jsonify(ok=True, **result)


@app.route("/settings")
def settings_page():
    """Voice choice. Everything happens in the browser (static/settings.js), nothing is stored on the server."""
    return render_template("settings.html")


@app.route("/settings/about")
def about_page():
    return render_template("about.html")


@app.route("/offline")
def offline():
    """Shown by the service worker when the network is unavailable."""
    return render_template("offline.html")


@app.route("/sw.js")
def service_worker():
    """Served from the site root so the service worker controls the whole app (scope "/")."""
    resp = send_from_directory(app.static_folder, "sw.js", mimetype="application/javascript")
    resp.headers["Cache-Control"] = "no-cache"   # always pick up a new version
    return resp


@app.errorhandler(404)
def not_found(_error):
    return render_template("404.html"), 404
