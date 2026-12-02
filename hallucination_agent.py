# hallucination_agent.py
import re

def audit_experience_timeline(raw_text: str) -> dict:
    """
    Audits resume text for potential timeline inconsistencies or experience exaggerations.
    """
    alerts = []
    
    # Check for tech framework age anomalies (e.g., claiming 10+ years in frameworks created recently)
    tech_birth_years = {
        "fastapi": 2018,
        "react": 2013,
        "flutter": 2017,
        "tailwind": 2017
    }
    
    for tech, birth_year in tech_birth_years.items():
        pattern = rf"(\d+)\+?\s*years?\s*(?:of\s*)?(?:experience\s*in\s*)?{tech}"
        matches = re.findall(pattern, raw_text, re.IGNORECASE)
        for match in matches:
            claimed_years = int(match)
            max_possible_years = 2026 - birth_year
            if claimed_years > max_possible_years:
                alerts.append(f"Anomalous claim: Candidate claims {claimed_years} years in {tech.title()}, but {tech.title()} was released in {birth_year}.")

    return {
        "passed_audit": len(alerts) == 0,
        "flagged_issues": alerts
    }