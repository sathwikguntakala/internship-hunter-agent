"""Turn an uploaded resume into text and a small profile."""
import io
import re

from pypdf import PdfReader

from .skills import extract_skills


def read_resume(filename, content):
    if filename.lower().endswith(".pdf"):
        try:
            text = "\n".join(page.extract_text() or "" for page in PdfReader(io.BytesIO(content)).pages)
        except Exception as exc:
            raise ValueError("This PDF could not be read.") from exc
    elif filename.lower().endswith((".txt", ".md")):
        text = content.decode("utf-8", errors="replace")
    else:
        raise ValueError("Upload a PDF, TXT or MD file.")
    if len(text.strip()) < 50:
        raise ValueError("No text found. A scanned PDF has no text layer, so export it from Word or Docs.")
    return text.strip()


def build_profile(text):
    first_line = next((line.strip() for line in text.splitlines() if line.strip()), "")
    email = re.search(r"[\w.+-]+@[\w-]+\.[\w.-]+", text)
    # The first line is only treated as a name if it looks like one.
    name = first_line if re.fullmatch(r"[A-Za-z][A-Za-z .'-]{1,50}", first_line) else ""
    return {"name": name.title() if name.isupper() else name,
            "email": email.group(0) if email else "", "skills": extract_skills(text)}
