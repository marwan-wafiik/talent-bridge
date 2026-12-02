import os
from google import genai
from google.genai import types

class ExplanationAgent:
    def __init__(self):
        """
        Initializes the Gemini client.
        Ensure your GEMINI_API_KEY is set in your environment variables.
        """
        self.client = genai.Client()

    def generate_match_explanation(self, job_description: str, candidate_resume: str, match_score: float) -> str:
        """
        Calls Gemini to generate a transparent, plain-language breakdown 
        explaining why a candidate received a specific hybrid match score.
        """
        prompt = f"""
        You are an expert AI recruitment assistant for TalentBridge. 
        Analyze the following Job Description and Candidate Resume. 
        The hybrid matching engine assigned an overall match score of {match_score * 100:.1f}%.

        Job Description:
        {job_description}

        Candidate Resume:
        {candidate_resume}

        Provide a concise, transparent, and objective breakdown for this score:
        1. Key matching skills and strengths.
        2. Identified skill gaps or missing requirements.
        3. A constructive, human-readable summary statement explaining the score.
        
        Keep the tone professional and strictly objective to support human decision-making.
        """

        try:
            response = self.client.models.generate_content(
                model='gemini-2.5-flash',
                contents=prompt,
            )
            return response.text
        except Exception as e:
            return f"Error generating explanation: {e}"

# --- Example Testing Block ---
if __name__ == "__main__":
    # Ensure you set your API key in your terminal or IDE environment:
    # export GEMINI_API_KEY="your-api-key"
    
    agent = ExplanationAgent()
    
    sample_jd = "Looking for a backend cloud developer with experience in Python and AWS Lambda."
    sample_cv = "Experienced software engineer skilled in Python 3.11, Docker, and AWS Lambda serverless deployments."
    
    # Uncomment below to test live call:
    # explanation = agent.generate_match_explanation(sample_jd, sample_cv, 0.92)
    # print("\n--- AI Explanation Output ---\n", explanation)
    
    print("Explanation Agent module loaded successfully. Ready for Visual Studio integration.")