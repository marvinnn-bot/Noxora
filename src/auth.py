import os
os.environ["OAUTHLIB_RELAX_TOKEN_SCOPE"] = "1"

import os
from google.auth.transport.requests import Request
from google.oauth2.credentials import Credentials
from google_auth_oauthlib.flow import InstalledAppFlow
from googleapiclient.discovery import build

# Exact permissions Noxora requests from your Google Account
SCOPES = [
    "https://www.googleapis.com/auth/gmail.readonly",
    "https://www.googleapis.com/auth/gmail.compose",
    "https://www.googleapis.com/auth/classroom.courses.readonly",
    "https://www.googleapis.com/auth/classroom.coursework.me.readonly",
    "https://www.googleapis.com/auth/classroom.announcements.readonly",
    "https://www.googleapis.com/auth/classroom.courseworkmaterials.readonly",
    "https://www.googleapis.com/auth/drive.readonly",
]

def get_google_credentials():
    """Loads existing token.json or opens browser OAuth login if missing/expired."""
    creds = None

    if os.path.exists("token.json"):
        creds = Credentials.from_authorized_user_file("token.json", SCOPES)

    if not creds or not creds.valid:
        if creds and creds.expired and creds.refresh_token:
            creds.refresh(Request())
        else:
            if not os.path.exists("credentials.json"):
                raise FileNotFoundError(
                    "Missing 'credentials.json'. Download it from Google Cloud Console and place it in the root Noxora folder."
                )
            flow = InstalledAppFlow.from_client_secrets_file("credentials.json", SCOPES)
            creds = flow.run_local_server(port=0)

        # Save token.json locally so future runs don't require browser login
        with open("token.json", "w") as token_file:
            token_file.write(creds.to_json())

    return creds

def get_services():
    """Returns authenticated API clients for Gmail, Classroom, and Drive."""
    creds = get_google_credentials()
    gmail = build("gmail", "v1", credentials=creds)
    classroom = build("classroom", "v1", credentials=creds)
    drive = build("drive", "v3", credentials=creds)
    return gmail, classroom, drive

if __name__ == "__main__":
    print("Testing Noxora Google Authentication...")
    gmail_svc, classroom_svc, drive_svc = get_services()

    profile = gmail_svc.users().getProfile(userId="me").execute()
    print(f"Connected successfully as: {profile['emailAddress']}")