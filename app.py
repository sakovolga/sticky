from flask import Flask, redirect, render_template, request, send_from_directory, url_for

import db
import search

app = Flask(__name__)

# Create the database file and tables on startup (safe to run many times).
db.init_db()

STICKY_COLORS = 6  # keep in sync with .c0 ... .c5 in static/style.css


@app.template_filter("color")
def sticky_color(word):
    """Same word -> same sticky color every time (unlike Python's salted hash())."""
    return "c%d" % (sum(ord(ch) for ch in word) % STICKY_COLORS)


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
    return render_template("_lookup.html", result=result)


@app.route("/words")
def words_list():
    return render_template("words.html", words=db.list_all_words())


@app.route("/word/<word>")
def word_page(word):
    card = db.get_word_card(search.normalize_word(word))
    if card is None:
        return render_template("404.html"), 404
    return render_template("word.html", card=card)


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
        meanings = rows_to_meanings(rows)
        if meanings:
            db.update_word(word, phonetic or None, translation or None, meanings)
            return redirect(url_for("word_page", word=word))
        error = ("A word needs at least one meaning with a definition. "
                 "To remove the whole word, use Delete.")
    else:
        phonetic = card["phonetic"] or ""
        translation = card["translation"] or ""
        rows = [
            {**m, "synonyms": ", ".join(m["synonyms"]), "part_of_speech": m["part_of_speech"] or "",
             "example": m["example"] or "", "remove": False}
            for m in card["meanings"]
        ] + [dict(BLANK_ROW)]  # one empty block for adding a new meaning
    return render_template("edit.html", word=word, phonetic=phonetic, translation=translation,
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
