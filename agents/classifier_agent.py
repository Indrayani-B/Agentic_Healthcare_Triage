"""
classifier_agent.py
Standalone symptom classifier -- takes raw patient symptom text and
returns a structured decision: which department it belongs to, how
urgent it is, and why. No database or LangGraph wiring here yet --
this is Stage 2, tested in isolation before anything gets connected.
"""

import os
import json
from dotenv import load_dotenv
from langchain_groq import ChatGroq
from pydantic import BaseModel, Field
from langchain_core.output_parsers import PydanticOutputParser
from langchain_core.prompts import ChatPromptTemplate


load_dotenv()

GROQ_API_KEY = os.getenv("GROQ_API_KEY")
if not GROQ_API_KEY:
    raise ValueError("GROQ_API_KEY not found. Check your .env file.")


# ---------------------------------------------------------------------
# Structured output schema
# ---------------------------------------------------------------------

class TriageResult(BaseModel):
    department: str = Field(
        description="Must be exactly one of: 'general', 'emergency', 'psychiatric'"
    )
    urgency_score: int = Field(
        description="Urgency from 1 (can wait, minor issue) to 10 (life-threatening, immediate attention)"
    )
    reasoning: str = Field(
        description="One or two sentence explanation of why this department and urgency were chosen"
    )


parser = PydanticOutputParser(pydantic_object=TriageResult)

# ---------------------------------------------------------------------
# Prompt
# ---------------------------------------------------------------------

TRIAGE_PROMPT = ChatPromptTemplate.from_messages([
    ("system", """You are a hospital triage assistant. Your job is to read a patient's
described symptoms and decide two things:

1. Which department they should be routed to:
   - "emergency": life-threatening or urgent physical symptoms (chest pain, severe
     bleeding, difficulty breathing, loss of consciousness, stroke symptoms, severe
     injury, etc.)
   - "psychiatric": mental health concerns (suicidal ideation, severe anxiety/panic,
     psychosis, self-harm, severe depression, panic attacks, etc.)
   - "general": non-urgent physical symptoms (cold, mild fever, minor aches, routine
     checkups, mild ongoing conditions, etc.)

2. An urgency score from 1-10:
   - 1-3: can safely wait, minor/routine
   - 4-6: moderate, should be seen reasonably soon
   - 7-8: urgent, should be prioritized
   - 9-10: critical/life-threatening, needs immediate attention

Be conservative with safety: if symptoms suggest a possible emergency or psychiatric
crisis, route accordingly even if uncertain. It is safer to over-prioritize than to
under-prioritize a patient.

{format_instructions}

Respond with ONLY the JSON object, no other text."""),
    ("human", "Patient symptom description: {symptoms}")
])


# ---------------------------------------------------------------------
# Main function
# ---------------------------------------------------------------------

def classify_symptoms(symptom_description: str) -> dict:
    """
    Takes raw symptom text, returns a dict:
    { department, urgency_score, reasoning }

    Raises ValueError if the LLM output can't be parsed into the schema
    (caller should decide how to handle -- retry, flag for human review, etc.)
    """
    llm = ChatGroq(
        model="llama-3.3-70b-versatile",
        temperature=0,  # deterministic-ish, we want consistent triage not creativity
        api_key=GROQ_API_KEY
    )

    prompt = TRIAGE_PROMPT.partial(format_instructions=parser.get_format_instructions())
    chain = prompt | llm | parser

    try:
        result: TriageResult = chain.invoke({"symptoms": symptom_description})
        return {
            "department": result.department,
            "urgency_score": result.urgency_score,
            "reasoning": result.reasoning
        }
    except Exception as e:
        raise ValueError(f"Failed to classify symptoms: {e}")


# ---------------------------------------------------------------------
# Standalone test -- run this file directly to sanity check the classifier
# ---------------------------------------------------------------------

if __name__ == "__main__":
    test_cases = [
        "I have severe chest pain and I'm having trouble breathing",
        "I've had a mild headache and runny nose for two days",
        "I feel like I want to end my life, I can't take it anymore",
        "I twisted my ankle playing football, it's swollen",
        "I've been having panic attacks every day this week and can't sleep",
        "Just need a routine checkup for my annual physical",
    ]

    for symptoms in test_cases:
        print(f"\nSymptom: {symptoms}")
        try:
            result = classify_symptoms(symptoms)
            print(f"  -> Department: {result['department']}")
            print(f"  -> Urgency: {result['urgency_score']}/10")
            print(f"  -> Reasoning: {result['reasoning']}")
        except ValueError as e:
            print(f"  -> ERROR: {e}")