import math
import re
import sqlite3
import unicodedata
from contextlib import closing
from pathlib import Path
from uuid import uuid4

from flask import Blueprint, current_app, jsonify, request, session

from security import require_csrf

board = Blueprint("board", __name__)

COLOR = re.compile(r"#[0-9a-fA-F]{6}")
STYLE_COLUMNS = {
    "font_size": "INTEGER NOT NULL DEFAULT 22",
    "text_color": "TEXT NOT NULL DEFAULT '#242f23'",
    "background_color": "TEXT DEFAULT '#fff3cc'",
}

SCHEMA = """
CREATE TABLE IF NOT EXISTS words (
    account_id TEXT PRIMARY KEY NOT NULL,
    id TEXT UNIQUE NOT NULL,
    text TEXT NOT NULL,
    x REAL NOT NULL,
    y REAL NOT NULL,
    angle REAL NOT NULL
)
"""


def init_board(app):
    database = Path(app.config["WORD_BOARD_DB"])
    database.parent.mkdir(parents=True, exist_ok=True)
    with closing(sqlite3.connect(database)) as connection, connection:
        connection.execute("BEGIN IMMEDIATE")
        connection.execute(SCHEMA)
        columns = {row[1] for row in connection.execute("PRAGMA table_info(words)")}
        for name, definition in STYLE_COLUMNS.items():
            if name not in columns:
                connection.execute(f"ALTER TABLE words ADD COLUMN {name} {definition}")
        if "author_login" not in columns:
            connection.execute("ALTER TABLE words ADD COLUMN author_login TEXT")
        if "background_color" not in columns:
            connection.execute("""
                UPDATE words SET background_color = CASE
                    WHEN substr(id, 2, 1) IN ('1', '5', '9', 'd') THEN '#caeed8'
                    WHEN substr(id, 2, 1) IN ('2', '6', 'a', 'e') THEN '#f8d5be'
                    WHEN substr(id, 2, 1) IN ('3', '7', 'b', 'f') THEN '#e2e4ff'
                    ELSE background_color
                END
            """)
    app.register_blueprint(board)


def connect_board():
    connection = sqlite3.connect(current_app.config["WORD_BOARD_DB"])
    connection.row_factory = sqlite3.Row
    return connection


def public_word(row, account_id):
    return {
        "id": row["id"],
        "text": row["text"],
        "x": row["x"],
        "y": row["y"],
        "angle": row["angle"],
        "nickname": row["author_login"] or f"Участник-{row['id'][:8].upper()}",
        "font_size": row["font_size"],
        "text_color": row["text_color"],
        "background_color": row["background_color"],
        "mine": row["account_id"] == account_id,
    }


@board.get("/magic/words")
def list_words():
    account_id = session.get("account_id")
    with closing(connect_board()) as connection:
        rows = connection.execute("SELECT * FROM words ORDER BY rowid").fetchall()
    return jsonify([public_word(row, account_id) for row in rows])


def in_range(value, minimum, maximum):
    return type(value) in (float, int) and minimum <= value <= maximum and math.isfinite(value)


def is_color(value):
    return isinstance(value, str) and COLOR.fullmatch(value) is not None


@board.put("/magic/words/me")
def save_word():
    account_id = session.get("account_id")
    if account_id is None:
        return jsonify(error="Войди через Яндекс ID, чтобы сохранить слово."), 401
    require_csrf(request.headers.get("X-CSRF-Token"))

    data = request.get_json(silent=True)
    if not isinstance(data, dict):
        return jsonify(error="Не удалось прочитать слово."), 400

    text = data.get("text")
    text = unicodedata.normalize("NFC", text.strip()) if isinstance(text, str) else ""
    if not 1 <= len(text) <= 24 or any(
        char.isspace() or unicodedata.category(char).startswith("C") for char in text
    ):
        return jsonify(error="Введи одно слово до 24 символов без пробелов."), 400

    x, y, angle = (data.get(key) for key in ("x", "y", "angle"))
    if not in_range(x, 0, 100) or not in_range(y, 0, 100) or not in_range(angle, -180, 180):
        return jsonify(error="Положение слова выходит за пределы холста."), 400

    font_size = data.get("font_size", 22)
    if type(font_size) is not int or not 12 <= font_size <= 48:
        return jsonify(error="Выбери размер шрифта от 12 до 48."), 400
    text_color = data.get("text_color", "#242f23")
    background_color = data.get("background_color", "#fff3cc")
    if not is_color(text_color) or (background_color is not None and not is_color(background_color)):
        return jsonify(error="Выбери цвет текста и фона в редакторе."), 400

    author_login = session.get("yandex_login") if data.get("publish_login") is True else None
    with closing(connect_board()) as connection, connection:
        word = connection.execute(
            """
            INSERT INTO words (
                account_id, id, text, x, y, angle, font_size, text_color, background_color, author_login
            )
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            ON CONFLICT(account_id) DO UPDATE SET
                text = excluded.text, x = excluded.x, y = excluded.y, angle = excluded.angle,
                author_login = COALESCE(excluded.author_login, words.author_login),
                font_size = CASE WHEN ? THEN excluded.font_size ELSE words.font_size END,
                text_color = CASE WHEN ? THEN excluded.text_color ELSE words.text_color END,
                background_color = CASE WHEN ? THEN excluded.background_color ELSE words.background_color END
            RETURNING *
            """,
            (
                account_id, uuid4().hex, text, x, y, angle, font_size, text_color, background_color, author_login,
                *[name in data for name in STYLE_COLUMNS],
            ),
        ).fetchone()
    return jsonify(public_word(word, account_id))
