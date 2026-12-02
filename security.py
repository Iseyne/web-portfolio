import secrets

from flask import abort, session


def csrf_token():
    if "csrf_token" not in session:
        session["csrf_token"] = secrets.token_urlsafe(32)
    return session["csrf_token"]


def require_csrf(token):
    expected = session.get("csrf_token")
    if not expected or not token or not secrets.compare_digest(expected.encode(), token.encode()):
        abort(403)
