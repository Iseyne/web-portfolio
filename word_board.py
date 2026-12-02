import math
import sqlite3
import unicodedata
from contextlib import closing
from pathlib import Path
from uuid import uuid4

from flask import Blueprint, current_app, jsonify, request, session

from security import require_csrf

board = Blueprint("board", __name__)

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
        connection.execute(SCHEMA)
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

    with closing(connect_board()) as connection, connection:
        word = connection.execute(
            """
            INSERT INTO words (account_id, id, text, x, y, angle)
            VALUES (?, ?, ?, ?, ?, ?)
            ON CONFLICT(account_id) DO UPDATE SET
                text = excluded.text, x = excluded.x, y = excluded.y, angle = excluded.angle
            RETURNING *
            """,
            (account_id, uuid4().hex, text, x, y, angle),
        ).fetchone()
    return jsonify(public_word(word, account_id))
