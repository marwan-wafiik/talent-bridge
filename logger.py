# logger.py
import logging
from datetime import datetime

# Configure file and terminal logging
logging.basicConfig(
    filename='talentbridge_system.log',
    level=logging.INFO,
    format='%(asctime)s - [%(levelname)s] - %(message)s'
)

def log_event(component: str, message: str):
    """Logs standard operational information."""
    formatted_msg = f"[{component}] {message}"
    logging.info(formatted_msg)
    print(f"[LOG] {formatted_msg}")

def log_error(component: str, error_msg: str):
    """Logs critical exceptions and alerts for troubleshooting."""
    formatted_msg = f"[{component}] CRITICAL ERROR: {error_msg}"
    logging.error(formatted_msg)
    print(f"[!] ALERT: {formatted_msg}")