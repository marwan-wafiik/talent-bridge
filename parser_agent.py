import re
import fitz


def validate_pdf_bytes(data: bytes, max_bytes: int = 5 * 1024 * 1024) -> None:
    """Validate that uploaded PDF bytes are non-empty, <= max_bytes, and start with %PDF-."""
    if not data:
        raise ValueError("Uploaded PDF file is empty.")
    if len(data) > max_bytes:
        raise ValueError(f"Uploaded PDF exceeds maximum allowed size of {max_bytes} bytes.")
    if not data.startswith(b"%PDF-"):
        raise ValueError("Invalid PDF file: missing %PDF- magic header.")


def extract_text_from_pdf(pdf_path: str) -> str:
    """
    Extracts raw text from a PDF file using PyMuPDF.
    """
    text = ""
    try:
        with fitz.open(pdf_path) as doc:
            for page in doc:
                text += page.get_text("text") + "\n"
        return text
    except Exception as e:
        print(f"Error reading PDF {pdf_path}: {e}")
        return ""

def extract_contact_info(text: str) -> dict:
    """
    Extracts email addresses and phone numbers using regular expressions.
    """
    email_pattern = r'\b[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}\b'
    phone_pattern = r'(?:\+?\d{1,3}[\s.-]?)?\(?\d{2,4}\)?[\s.-]?\d{3,4}[\s.-]?\d{4}'

    emails = re.findall(email_pattern, text)
    phones = re.findall(phone_pattern, text)

    return {
        "email": emails[0] if emails else None,
        "phone": phones[0] if phones else None
    }

def parse_resume(pdf_path: str) -> dict:
    """
    Main orchestration function for the parsing micro-agent.
    """
    print(f"[*] Parsing resume: {pdf_path}")
    raw_text = extract_text_from_pdf(pdf_path)

    if not raw_text.strip():
        return {"error": "Empty or unreadable PDF text."}

    contact_info = extract_contact_info(raw_text)

    # Extract name (Simple heuristic: first non-empty line)
    lines = [line.strip() for line in raw_text.splitlines() if line.strip()]
    candidate_name = lines[0] if lines else "Unknown"

    return {
        "name": candidate_name,
        "email": contact_info["email"],
        "phone": contact_info["phone"],
        "raw_text_length": len(raw_text),
        "full_text": raw_text
    }

if __name__ == "__main__":
    # Test block for local standalone execution
    print("Parser Agent ready. Call parse_resume('path/to/resume.pdf') to test.")
