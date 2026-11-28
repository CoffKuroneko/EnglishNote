
from flask import (
    Flask, request, redirect, url_for,
    render_template, Response, flash, abort
)
import sqlite3
from pathlib import Path
from datetime import datetime
import csv
import io
import os
import math

app = Flask(__name__)
app.secret_key = os.environ.get(
    "SECRET_KEY", os.urandom(32)
)

DB = Path(__file__).with_name("notes.db")


def connect():
    conn = sqlite3.connect(DB)
    conn.row_factory = sqlite3.Row
    return conn


def init_db():
    with connect() as conn:
        conn.execute("""
            CREATE TABLE IF NOT EXISTS notes (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                sentence TEXT NOT NULL UNIQUE,
                translation TEXT NOT NULL DEFAULT '',
                memo TEXT NOT NULL DEFAULT '',
                created_at TEXT NOT NULL
            )
        """)



@app.route("/")
def index():
    q = request.args.get("q", "").strip()
    page = max(1, request.args.get("page", 1, type=int))
    per_page = 30

    pattern = f"%{q}%"
    params = (pattern, pattern, pattern)

    with connect() as conn:
        total = conn.execute(
            "SELECT COUNT(*) FROM notes"
        ).fetchone()[0]

        filtered_total = conn.execute("""
            SELECT COUNT(*) FROM notes
            WHERE sentence LIKE ?
               OR translation LIKE ?
               OR memo LIKE ?
        """, params).fetchone()[0]

        total_pages = max(
            1, math.ceil(filtered_total / per_page)
        )

        page = min(page, total_pages)
        offset = (page - 1) * per_page

        notes = conn.execute("""
            SELECT * FROM notes
            WHERE sentence LIKE ?
               OR translation LIKE ?
               OR memo LIKE ?
            ORDER BY id DESC
            LIMIT ? OFFSET ?
        """, (*params, per_page, offset)).fetchall()

    return render_template(
        "index.html",
        notes=notes,
        q=q,
        total=total,
        filtered_total=filtered_total,
        page=page,
        total_pages=total_pages,
        per_page=per_page
    )



@app.route("/add", methods=["POST"])
def add():
    sentence = request.form.get("sentence", "").strip()
    translation = request.form.get("translation", "").strip()
    memo = request.form.get("memo", "").strip()

    if not sentence:
        flash("英文を入力してください。")
        return redirect(url_for("index"))

    try:
        with connect() as conn:
            conn.execute("""
                INSERT INTO notes
                (sentence, translation, memo, created_at)
                VALUES (?, ?, ?, ?)
            """, (
                sentence,
                translation,
                memo,
                datetime.now().strftime("%Y-%m-%d")
            ))
    except sqlite3.IntegrityError:
        flash("すでに登録されている英文です。")

    return redirect(url_for("index"))



@app.route("/edit/<int:note_id>", methods=["POST"])
def edit(note_id):
    sentence = request.form.get("sentence", "").strip()
    translation = request.form.get("translation", "").strip()
    memo = request.form.get("memo", "").strip()
    q = request.form.get("q", "")
    page = request.form.get("page", 1, type=int)

    if not sentence:
        flash("英文を入力してください。")
    else:
        try:
            with connect() as conn:
                conn.execute("""
                    UPDATE notes
                    SET sentence=?, translation=?, memo=?
                    WHERE id=?
                """, (
                    sentence, translation, memo, note_id
                ))
        except sqlite3.IntegrityError:
            flash("すでに登録されている英文です。")

    return redirect(url_for(
        "index",
        q=q,
        page=page,
        _anchor=f"note-{note_id}"
    ))




@app.route("/delete/<int:note_id>", methods=["POST"])
def delete(note_id):
    with connect() as conn:
        conn.execute(
            "DELETE FROM notes WHERE id=?",
            (note_id,)
        )

    return redirect(url_for(
        "index",
        q=request.form.get("q", ""),
        page=request.form.get("page", 1, type=int)
    ))


@app.route("/export")
def export_csv():
    with connect() as conn:
        notes = conn.execute("""
            SELECT sentence, translation, memo, created_at
            FROM notes
            ORDER BY id
        """).fetchall()

    output = io.StringIO()
    writer = csv.writer(output)

    writer.writerow([
        "sentence", "translation", "memo", "created_at"
    ])

    for note in notes:
        writer.writerow(tuple(note))

    return Response(
        "\ufeff" + output.getvalue(),
        mimetype="text/csv",
        headers={
            "Content-Disposition":
                "attachment; filename=english_notes.csv"
        }
    )


@app.route("/import", methods=["POST"])
def import_csv():
    file = request.files.get("file")

    if not file or not file.filename:
        flash("CSVファイルを選択してください。")
        return redirect(url_for("index"))

    try:
        content = file.read().decode("utf-8-sig")
        reader = csv.DictReader(io.StringIO(content))

        if not reader.fieldnames or "sentence" not in reader.fieldnames:
            flash("sentence列が必要です。")
            return redirect(url_for("index"))

        added = 0
        skipped = 0

        with connect() as conn:
            for row in reader:
                sentence = (row.get("sentence") or "").strip()

                if not sentence:
                    skipped += 1
                    continue

                cursor = conn.execute("""
                    INSERT OR IGNORE INTO notes
                    (sentence, translation, memo, created_at)
                    VALUES (?, ?, ?, ?)
                """, (
                    sentence,
                    (row.get("translation") or "").strip(),
                    (row.get("memo") or "").strip(),
                    (row.get("created_at") or "").strip()
                    or datetime.now().strftime("%Y-%m-%d")
                ))

                if cursor.rowcount:
                    added += 1
                else:
                    skipped += 1

        flash(f"{added}件追加、{skipped}件スキップしました。")

    except (UnicodeError, csv.Error):
        flash("CSVの読み込みに失敗しました。")

    return redirect(url_for("index"))


init_db()


if __name__ == "__main__":
    app.run(host="0.0.0.0", port=5004)
