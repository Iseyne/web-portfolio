import base64
import hashlib
import os
import secrets
import time
from urllib.parse import urlencode, urlsplit

import requests
from dotenv import load_dotenv
from flask import (
    Flask, flash, redirect, render_template, request, send_from_directory,
    session, url_for,
)

from security import csrf_token, require_csrf
from word_board import init_board


def create_app(test_config=None):
    load_dotenv()
    app = Flask(__name__, static_folder=None)
    callback = os.environ.get(
        "YANDEX_REDIRECT_URI", "http://localhost:5000/auth/yandex/callback"
    )
    app.config.from_mapping(
        WORD_BOARD_DB=os.path.join(app.instance_path, "words.sqlite3"),
        SECRET_KEY=os.environ.get("SECRET_KEY") or secrets.token_hex(32),
        YANDEX_CLIENT_ID=os.environ.get("YANDEX_CLIENT_ID"),
        YANDEX_CLIENT_SECRET=os.environ.get("YANDEX_CLIENT_SECRET"),
        YANDEX_REDIRECT_URI=callback,
        SESSION_COOKIE_HTTPONLY=True,
        SESSION_COOKIE_SECURE=urlsplit(callback).scheme == "https",
        SESSION_COOKIE_SAMESITE="Lax",
    )
    if test_config:
        app.config.update(test_config)
    init_board(app)

    def oauth_ready():
        return bool(app.config["YANDEX_CLIENT_ID"] and app.config["YANDEX_CLIENT_SECRET"])

    @app.before_request
    def discard_unsupported_sessions():
        if (
            request.path.startswith(("/magic", "/auth/"))
            and session.get("auth_provider", "yandex") != "yandex"
        ):
            session.clear()

    @app.after_request
    def prevent_private_caching(response):
        if request.path.startswith(("/magic", "/auth/")):
            response.cache_control.no_store = True
        if request.endpoint == "yandex_callback":
            response.headers["Referrer-Policy"] = "no-referrer"
        return response

    @app.get("/")
    def index():
        return send_from_directory(app.root_path, "index.html")

    @app.get("/assets/<path:filename>")
    def assets(filename):
        return send_from_directory(os.path.join(app.root_path, "assets"), filename)

    @app.get("/css/<path:filename>")
    def styles(filename):
        return send_from_directory(os.path.join(app.root_path, "css"), filename)

    @app.get("/js/<path:filename>")
    def scripts(filename):
        return send_from_directory(os.path.join(app.root_path, "js"), filename)

    @app.get("/magic")
    def magic():
        return render_template(
            "magic.html",
            signed_in="account_id" in session,
            yandex_login=session.get("yandex_login"),
            oauth_ready=oauth_ready(),
            csrf=csrf_token() if "account_id" in session else "",
        )

    @app.get("/auth/yandex")
    def yandex_login():
        if not oauth_ready():
            flash("Вход через Яндекс ID пока не настроен.")
            return redirect(url_for("magic"))

        state = secrets.token_urlsafe(32)
        verifier = secrets.token_urlsafe(48)
        challenge = base64.urlsafe_b64encode(
            hashlib.sha256(verifier.encode()).digest()
        ).decode().rstrip("=")
        session["oauth"] = {"state": state, "verifier": verifier, "started": time.time()}
        query = urlencode({
            "response_type": "code",
            "client_id": app.config["YANDEX_CLIENT_ID"],
            "redirect_uri": app.config["YANDEX_REDIRECT_URI"],
            "scope": "login:info",
            "state": state,
            "code_challenge": challenge,
            "code_challenge_method": "S256",
        })
        return redirect(f"https://oauth.yandex.ru/authorize?{query}")

    @app.get("/auth/yandex/callback")
    def yandex_callback():
        pending = session.pop("oauth", None)
        state = request.args.get("state", "")
        code = request.args.get("code")
        if (
            not pending or time.time() - pending["started"] > 600
            or not secrets.compare_digest(pending["state"].encode(), state.encode())
        ):
            flash("Запрос на вход истёк. Попробуй войти ещё раз.")
            return redirect(url_for("magic"))
        if not code or request.args.get("error"):
            flash("Вход через Яндекс ID не завершён.")
            return redirect(url_for("magic"))

        try:
            token = requests.post(
                "https://oauth.yandex.ru/token",
                auth=(app.config["YANDEX_CLIENT_ID"], app.config["YANDEX_CLIENT_SECRET"]),
                data={
                    "grant_type": "authorization_code",
                    "code": code,
                    "code_verifier": pending["verifier"],
                },
                timeout=8,
            )
            token.raise_for_status()
            profile = requests.get(
                "https://login.yandex.ru/info",
                params={"format": "json"},
                headers={"Authorization": f'OAuth {token.json()["access_token"]}'},
                timeout=8,
            )
            profile.raise_for_status()
            user_info = profile.json()
            account_id = user_info["id"]
            if not isinstance(account_id, str) or not account_id:
                raise ValueError("Invalid Yandex ID")
            login = user_info.get("login")
        except (requests.RequestException, KeyError, TypeError, ValueError):
            flash("Не удалось войти через Яндекс ID. Попробуй ещё раз.")
            return redirect(url_for("magic"))

        session.clear()
        session["account_id"] = account_id
        if isinstance(login, str) and login.strip():
            session["yandex_login"] = login
        return redirect(url_for("magic"))

    @app.post("/auth/logout")
    def logout():
        require_csrf(request.form.get("csrf"))
        session.clear()
        return redirect(url_for("magic"), code=303)

    return app
