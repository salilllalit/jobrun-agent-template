from __future__ import annotations

import json
import secrets
import time
import urllib.parse
import urllib.request
import webbrowser
from http.server import BaseHTTPRequestHandler
from pathlib import Path
from socketserver import TCPServer
from typing import Any

from .storage import read_json, write_json


SCOPES = [
    "https://www.googleapis.com/auth/drive.file",
    "https://www.googleapis.com/auth/gmail.compose",
]


class GoogleAuthError(RuntimeError):
    pass


class GoogleOAuth:
    def __init__(self, client_secret_path: Path, token_path: Path):
        self.client_secret_path = client_secret_path
        self.token_path = token_path
        self.client = self._load_client()

    def _load_client(self) -> dict[str, Any]:
        if not self.client_secret_path.exists():
            raise GoogleAuthError(
                "Google OAuth client file is missing. Save it at "
                f"{self.client_secret_path} and run setup-google-oauth.ps1."
            )
        with self.client_secret_path.open("r", encoding="utf-8") as handle:
            data = json.load(handle)
        client = data.get("installed") or data.get("web")
        if not client:
            raise GoogleAuthError("OAuth JSON must contain an 'installed' or 'web' client.")
        for key in ("client_id", "client_secret", "auth_uri", "token_uri"):
            if not client.get(key):
                raise GoogleAuthError(f"OAuth client is missing '{key}'.")
        return client

    def access_token(self, interactive: bool = False) -> str:
        token = read_json(self.token_path, {})
        if token and not self._token_scopes_are_current(token):
            if not interactive:
                raise GoogleAuthError(
                    "Google OAuth token was created with older/broader scopes. "
                    "Run setup-google-oauth.ps1 again to authorize the safer scope set."
                )
            token = {}
        if token.get("access_token") and token.get("expires_at", 0) > time.time() + 90:
            return token["access_token"]
        if token.get("refresh_token"):
            refreshed = self._refresh(token["refresh_token"])
            token.update(refreshed)
            if "refresh_token" not in token:
                token["refresh_token"] = read_json(self.token_path, {}).get("refresh_token")
            write_json(self.token_path, token)
            return token["access_token"]
        if interactive:
            token = self._interactive_authorize()
            write_json(self.token_path, token)
            return token["access_token"]
        raise GoogleAuthError("Google OAuth is not configured. Run setup-google-oauth.ps1 first.")

    def _token_scopes_are_current(self, token: dict[str, Any]) -> bool:
        scope_text = token.get("scope", "")
        if not scope_text:
            return False
        granted = set(scope_text.split())
        return granted == set(SCOPES)

    def _refresh(self, refresh_token: str) -> dict[str, Any]:
        payload = {
            "client_id": self.client["client_id"],
            "client_secret": self.client["client_secret"],
            "refresh_token": refresh_token,
            "grant_type": "refresh_token",
        }
        token = self._token_request(payload)
        token["expires_at"] = int(time.time()) + int(token.get("expires_in", 3600))
        return token

    def _interactive_authorize(self) -> dict[str, Any]:
        state = secrets.token_urlsafe(24)
        capture: dict[str, str] = {}

        class CallbackHandler(BaseHTTPRequestHandler):
            def do_GET(self) -> None:  # noqa: N802 - stdlib callback name
                parsed = urllib.parse.urlparse(self.path)
                params = urllib.parse.parse_qs(parsed.query)
                capture["code"] = params.get("code", [""])[0]
                capture["state"] = params.get("state", [""])[0]
                capture["error"] = params.get("error", [""])[0]
                self.send_response(200)
                self.send_header("Content-Type", "text/html; charset=utf-8")
                self.end_headers()
                self.wfile.write(
                    b"<html><body><h2>Google authorization complete.</h2>"
                    b"<p>You can close this tab and return to the terminal.</p></body></html>"
                )

            def log_message(self, format: str, *args: object) -> None:
                return

        with TCPServer(("127.0.0.1", 0), CallbackHandler) as server:
            port = server.server_address[1]
            redirect_uri = f"http://127.0.0.1:{port}/"
            auth_url = self._auth_url(redirect_uri, state)
            print("Opening Google authorization URL in your browser.")
            print(auth_url)
            webbrowser.open(auth_url)
            server.handle_request()

        if capture.get("error"):
            raise GoogleAuthError(f"Google authorization failed: {capture['error']}")
        if capture.get("state") != state:
            raise GoogleAuthError("Google authorization failed: state mismatch.")
        if not capture.get("code"):
            raise GoogleAuthError("Google authorization failed: no code returned.")

        token = self._exchange_code(capture["code"], redirect_uri)
        token["expires_at"] = int(time.time()) + int(token.get("expires_in", 3600))
        return token

    def _auth_url(self, redirect_uri: str, state: str) -> str:
        params = {
            "client_id": self.client["client_id"],
            "redirect_uri": redirect_uri,
            "response_type": "code",
            "scope": " ".join(SCOPES),
            "access_type": "offline",
            "prompt": "consent",
            "state": state,
        }
        return f"{self.client['auth_uri']}?{urllib.parse.urlencode(params)}"

    def _exchange_code(self, code: str, redirect_uri: str) -> dict[str, Any]:
        payload = {
            "client_id": self.client["client_id"],
            "client_secret": self.client["client_secret"],
            "code": code,
            "grant_type": "authorization_code",
            "redirect_uri": redirect_uri,
        }
        return self._token_request(payload)

    def _token_request(self, payload: dict[str, str]) -> dict[str, Any]:
        data = urllib.parse.urlencode(payload).encode("utf-8")
        request = urllib.request.Request(
            self.client["token_uri"],
            data=data,
            headers={
                "Content-Type": "application/x-www-form-urlencoded",
                "Accept": "application/json",
            },
            method="POST",
        )
        try:
            with urllib.request.urlopen(request, timeout=30) as response:
                return json.loads(response.read().decode("utf-8", errors="replace"))
        except Exception as exc:
            raise GoogleAuthError(f"Google token request failed: {exc}") from exc
