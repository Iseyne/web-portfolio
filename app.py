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


def start_oauth(session_key, client_id, redirect_uri, challenge_method, **params):
    state = secrets.token_urlsafe(32)
    verifier = secrets.token_urlsafe(48)
    challenge = base64.urlsafe_b64encode(
        hashlib.sha256(verifier.encode()).digest()
    ).decode().rstrip("=")
    session[session_key] = {"state": state, "verifier": verifier, "started": time.time()}
    return urlencode({
        "response_type": "code",
        "client_id": client_id,
        "redirect_uri": redirect_uri,
        "state": state,
        "code_challenge": challenge,
        "code_challenge_method": challenge_method,
        **params,
    })


def matching_state(expected, received):
    return isinstance(received, str) and secrets.compare_digest(expected.encode(), received.encode())


def take_oauth(session_key):
    pending = session.pop(session_key, None)
    if (
        pending and time.time() - pending["started"] <= 600
        and matching_state(pending["state"], request.args.get("state"))
    ):
        return pending
    flash("Запрос на вход истёк. Попробуй войти ещё раз.")
    return None


def create_app(test_config=None):
    load_dotenv()
    app = Flask(__name__, static_folder=None)
    yandex_callback_url = os.environ.get(
        "YANDEX_REDIRECT_URI", "http://localhost:5000/auth/yandex/callback"
    )
    vk_client_id = os.environ.get("VK_CLIENT_ID")
    vk_callback_url = os.environ.get("VK_REDIRECT_URI", "http://localhost/auth/vk/callback")
    app.config.from_mapping(
        WORD_BOARD_DB=os.path.join(app.instance_path, "words.sqlite3"),
        SECRET_KEY=os.environ.get("SECRET_KEY") or secrets.token_hex(32),
        YANDEX_CLIENT_ID=os.environ.get("YANDEX_CLIENT_ID"),
        YANDEX_CLIENT_SECRET=os.environ.get("YANDEX_CLIENT_SECRET"),
        YANDEX_REDIRECT_URI=yandex_callback_url,
        VK_CLIENT_ID=vk_client_id,
        VK_REDIRECT_URI=vk_callback_url,
        SESSION_COOKIE_HTTPONLY=True,
        SESSION_COOKIE_SECURE=(
            urlsplit(yandex_callback_url).scheme == "https"
            or bool(vk_client_id and urlsplit(vk_callback_url).scheme == "https")
        ),
        SESSION_COOKIE_SAMESITE="Lax",
    )
    if test_config:
        app.config.update(test_config)
    init_board(app)

    def yandex_ready():
        return bool(app.config["YANDEX_CLIENT_ID"] and app.config["YANDEX_CLIENT_SECRET"])

    def vk_ready():
        return bool(app.config["VK_CLIENT_ID"])

    @app.after_request
    def prevent_private_caching(response):
        if request.path.startswith(("/magic", "/auth/")):
            response.cache_control.no_store = True
        if request.endpoint in {"yandex_callback", "vk_callback"}:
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
            auth_provider=session.get("auth_provider", "yandex"),
            yandex_login=session.get("yandex_login"),
            yandex_ready=yandex_ready(),
            vk_ready=vk_ready(),
            csrf=csrf_token() if "account_id" in session else "",
        )

    @app.get("/auth/yandex")
    def yandex_login():
        if not yandex_ready():
            flash("Вход через Яндекс ID пока не настроен.")
            return redirect(url_for("magic"))

        query = start_oauth(
            "oauth", app.config["YANDEX_CLIENT_ID"], app.config["YANDEX_REDIRECT_URI"],
            "S256", scope="login:info",
        )
        return redirect(f"https://oauth.yandex.ru/authorize?{query}")

    @app.get("/auth/yandex/callback")
    def yandex_callback():
        pending = take_oauth("oauth")
        code = request.args.get("code")
        if not pending:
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
        session["auth_provider"] = "yandex"
        if isinstance(login, str) and login.strip():
            session["yandex_login"] = login
        return redirect(url_for("magic"))

    @app.get("/auth/vk")
    def vk_login():
        if not vk_ready():
            flash("Вход через VK ID пока не настроен.")
            return redirect(url_for("magic"))

        query = start_oauth(
            "vk_oauth", app.config["VK_CLIENT_ID"], app.config["VK_REDIRECT_URI"], "s256"
        )
        return redirect(f"https://id.vk.ru/authorize?{query}")

    @app.get("/auth/vk/callback")
    def vk_callback():
        pending = take_oauth("vk_oauth")
        if not pending:
            return redirect(url_for("magic"))
        code = request.args.get("code")
        device_id = request.args.get("device_id")
        if not code or not device_id or request.args.get("error"):
            flash("Вход через VK ID не завершён.")
            return redirect(url_for("magic"))

        try:
            response = requests.post(
                "https://id.vk.ru/oauth2/auth",
                params={
                    "grant_type": "authorization_code",
                    "redirect_uri": app.config["VK_REDIRECT_URI"],
                    "client_id": app.config["VK_CLIENT_ID"],
                    "code_verifier": pending["verifier"],
                    "state": pending["state"],
                    "device_id": device_id,
                },
                data={"code": code},
                timeout=8,
                allow_redirects=False,
            )
            response.raise_for_status()
            token = response.json()
            if (
                not isinstance(token, dict) or token.get("error")
                or not matching_state(pending["state"], token.get("state"))
                or not isinstance(token.get("access_token"), str) or not token["access_token"]
                or type(token.get("user_id")) is not int or token["user_id"] <= 0
            ):
                raise ValueError("Invalid VK ID token response")
        except (requests.RequestException, ValueError):
            flash("Не удалось войти через VK ID. Попробуй ещё раз.")
            return redirect(url_for("magic"))

        session.clear()
        session["account_id"] = f"vk:{token['user_id']}"
        session["auth_provider"] = "vk"
        return redirect(url_for("magic"))

    @app.post("/auth/logout")
    def logout():
        require_csrf(request.form.get("csrf"))
        session.clear()
        return redirect(url_for("magic"), code=303)

    return app
