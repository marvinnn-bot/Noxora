import io
import os
import re
from pypdf import PdfReader
import ollama
from googleapiclient.http import MediaIoBaseDownload
from src.auth import get_services

MODEL_NAME = "qwen3:4b"
DOWNLOAD_DIR = "downloads"


def _sanitize_name(name: str) -> str:
    """Removes characters that Windows forbids in folder or file names."""
    return re.sub(r'[<>:"/\\|?*]', "_", name).strip()


def download_drive_pdf(drive_svc, file_id: str, file_name: str, folder_name: str = "General") -> str:
    """Downloads a PDF from Google Drive into downloads/<folder_name>/ and returns its local path."""
    safe_folder = _sanitize_name(folder_name)
    safe_file = _sanitize_name(file_name)
    if not safe_file.lower().endswith(".pdf"):
        safe_file += ".pdf"

    target_dir = os.path.join(DOWNLOAD_DIR, safe_folder)
    os.makedirs(target_dir, exist_ok=True)
    local_path = os.path.join(target_dir, safe_file)

    request = drive_svc.files().get_media(fileId=file_id)
    with io.FileIO(local_path, "wb") as fh:
        downloader = MediaIoBaseDownload(fh, request)
        done = False
        while not done:
            _, done = downloader.next_chunk()

    return local_path


def extract_pdf_text(pdf_path: str, max_pages: int = 15) -> str:
    """Extracts clean text from up to `max_pages` of a PDF using pypdf."""
    reader = PdfReader(pdf_path)
    pages_text = []
    for page_num, page in enumerate(reader.pages[:max_pages], start=1):
        text = (page.extract_text() or "").strip()
        if text:
            pages_text.append(f"--- Page {page_num} ---\n{text}")
    return "\n\n".join(pages_text)


def summarize_pdf(pdf_path: str) -> str:
    """Reads a local PDF and generates structured study notes using qwen3:4b."""
    extracted_text = extract_pdf_text(pdf_path)
    if not extracted_text:
        return "No selectable text found in this PDF (it may be a scanned image)."

    prompt = (
        "You are Noxora, an academic study assistant. Summarize the following lecture or assignment PDF "
        "into clean bullet points covering:\n"
        "1. Core Topic & Purpose\n"
        "2. Key Concepts / Formulas / Requirements\n"
        "3. Any Action Items or Deadlines\n\n"
        f"Document Text:\n{extracted_text[:6000]}"
    )

    response = ollama.chat(
        model=MODEL_NAME,
        messages=[{"role": "user", "content": prompt}],
        think=False,
    )
    return response.message.content


def sync_and_summarize_drive_pdfs(max_files: int = 5):
    """Lists recent PDFs in Google Drive, lets you pick one, downloads it, and summarizes it."""
    _, classroom_svc, drive_svc = get_services()

    print("\n[Noxora] Searching Google Drive for recent PDFs...")
    results = drive_svc.files().list(
        q="mimeType='application/pdf' and trashed=false",
        pageSize=max_files,
        fields="files(id, name, modifiedTime)",
    ).execute()
    files = results.get("files", [])

    if not files:
        print("  No PDF files found in your Google Drive.")
        return

    print("\nRecent PDFs in Google Drive:")
    for idx, f in enumerate(files, start=1):
        print(f"  [{idx}] {f['name']}")

    choice = input("\nEnter the number of the PDF to download & summarize (or 'q' to quit): ").strip()
    if not choice.isdigit() or not (1 <= int(choice) <= len(files)):
        print("[Noxora] Exiting Drive reader.")
        return

    selected = files[int(choice) - 1]
    folder_name = input("Save under which course/folder name? (press Enter for 'General'): ").strip() or "General"

    print(f"\n[Noxora] Downloading '{selected['name']}'...")
    saved_path = download_drive_pdf(drive_svc, selected["id"], selected["name"], folder_name)
    print(f"  Saved to: {saved_path}")

    print("[Noxora] Reading PDF and generating study summary with qwen3:4b...")
    summary = summarize_pdf(saved_path)

    print("\n" + "=" * 55)
    print(f"NOXORA PDF SUMMARY: {selected['name']}")
    print("=" * 55)
    print(summary)
    print("=" * 55)


if __name__ == "__main__":
    sync_and_summarize_drive_pdfs()