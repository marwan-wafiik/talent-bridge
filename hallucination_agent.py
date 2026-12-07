# hallucination_agent.py
import re
from datetime import datetime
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
        "tailwind": 2017,
        "nextjs": 2016, "next.js": 2016, "typescript": 2012, "pytorch": 2016,
        "tensorflow": 2015, "kubernetes": 2014, "docker": 2013, "langchain": 2022,
        "pydantic": 2017, "rust": 2010, "golang": 2009
    }
    
    for tech, birth_year in tech_birth_years.items():
        pattern = rf"(\d+)\+?\s*years?\s*(?:of\s*)?(?:experience\s*in\s*)?{re.escape(tech)}"
        matches = re.findall(pattern, raw_text, re.IGNORECASE)
        for match in matches:
            claimed_years = int(match)
            max_possible_years = datetime.now().year - birth_year
            if claimed_years > max_possible_years:
                alerts.append(f"Anomalous claim: Candidate claims {claimed_years} years in {tech.title()}, but {tech.title()} was released in {birth_year}.")

    return {
        "passed_audit": len(alerts) == 0,
        "flagged_issues": alerts
    }
