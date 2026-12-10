import os

os.environ["OAUTHLIB_RELAX_TOKEN_SCOPE"] = "1"
os.environ["OAUTHLIB_INSECURE_TRANSPORT"] = "1"

from urllib.parse import unquote
from google.auth.transport.requests import Request
from google.oauth2.credentials import Credentials
from google_auth_oauthlib.flow import Flow
from googleapiclient.discovery import build

SCOPES = [
    "https://www.googleapis.com/auth/gmail.readonly",
    "https://www.googleapis.com/auth/gmail.compose",
    "https://www.googleapis.com/auth/classroom.courses.readonly",
    "https://www.googleapis.com/auth/classroom.coursework.me.readonly",
    "https://www.googleapis.com/auth/classroom.announcements.readonly",
    "https://www.googleapis.com/auth/classroom.courseworkmaterials.readonly",
    "https://www.googleapis.com/auth/drive.readonly",
]

TOKENS_DIR = "tokens"
REDIRECT_URI = "http://localhost"
_PENDING_FLOWS = {}


def _token_path(chat_id: int) -> str:
    os.makedirs(TOKENS_DIR, exist_ok=True)
    return os.path.join(TOKENS_DIR, f"token_{chat_id}.json")


def get_auth_url(chat_id: int) -> str:
    """Generates a Google OAuth URL and stores the PKCE flow for this user."""
    flow = Flow.from_client_secrets_file(
        "credentials.json",
        scopes=SCOPES,
        redirect_uri=REDIRECT_URI,
    )
    auth_url, _ = flow.authorization_url(
        prompt="select_account consent",
        access_type="offline",
    )
    _PENDING_FLOWS[chat_id] = flow
    return auth_url


def finish_auth_with_url_or_code(chat_id: int, user_reply: str):
    """Exchanges the redirected localhost URL or decoded code for Google OAuth tokens."""
    text = user_reply.strip()
    flow = _PENDING_FLOWS.pop(chat_id, None) or Flow.from_client_secrets_file(
        "credentials.json",
        scopes=SCOPES,
        redirect_uri=REDIRECT_URI,
    )

    if text.startswith("http://") or text.startswith("https://"):
        flow.fetch_token(authorization_response=text)
    else:
        code = unquote(text.split("code=")[1].split("&")[0]) if "code=" in text else unquote(text)
        flow.fetch_token(code=code)

    with open(_token_path(chat_id), "w") as f:
        f.write(flow.credentials.to_json())


def get_services_for_user(chat_id: int):
    """Returns authenticated (gmail, classroom, drive) clients for a specific Telegram user."""
    path = _token_path(chat_id)
    if not os.path.exists(path):
        return None, None, None

    creds = Credentials.from_authorized_user_file(path, SCOPES)
    if creds and creds.expired and creds.refresh_token:
        creds.refresh(Request())
        with open(path, "w") as f:
            f.write(creds.to_json())

    gmail = build("gmail", "v1", credentials=creds)
    classroom = build("classroom", "v1", credentials=creds)
    drive = build("drive", "v3", credentials=creds)
    return gmail, classroom, drive