import base64
from email.message import EmailMessage

def _build_raw_message(to_email: str, subject: str, body: str) -> dict:
    message = EmailMessage()
    message.set_content(body)
    message["To"] = to_email
    message["Subject"] = subject
    encoded_bytes = base64.urlsafe_b64encode(message.as_bytes())
    return {"raw": encoded_bytes.decode("utf-8")}

def create_draft(gmail_service, to_email: str, subject: str, body: str) -> str:
    payload = _build_raw_message(to_email, subject, body)
    draft = gmail_service.users().drafts().create(
        userId="me",
        body={"message": payload}
    ).execute()
    return draft["id"]

def send_email(gmail_service, to_email: str, subject: str, body: str) -> str:
    payload = _build_raw_message(to_email, subject, body)
    sent = gmail_service.users().messages().send(
        userId="me",
        body=payload
    ).execute()
    return sent["id"]