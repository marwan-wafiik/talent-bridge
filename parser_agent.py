import re
import pymupdf  # Modern PyMuPDF import

def extract_text_from_pdf(pdf_path: str) -> str:
    """
    Extracts raw text from a PDF file using PyMuPDF.
    """
    text = ""
    try:
        with pymupdf.open(pdf_path) as doc:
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
    email_pattern = r'\b[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Z|a-z]{2,}\b'
    phone_pattern = r'\(?\+?[0-9 R-]{1,3}\)?[-.\s]?[0-9]{3,4}[-.\s]?[0-9]{4,6}'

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
        "raw_text_length": len(raw_text)
    }

if __name__ == "__main__":
    print("Parser agent module loaded successfully.")