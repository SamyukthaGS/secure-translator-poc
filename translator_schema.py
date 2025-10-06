# File: translator_schema.py

from pydantic import BaseModel, Field, conlist
from typing import Optional

# 1. Schema for a single domain-specific term
class DomainTerm(BaseModel):
    """Schema for a single domain-specific term and its details."""
    term: str = Field(description="The original term identified.")
    translation: str = Field(description="The translation of the term.")
    definition: str = Field(description="A brief definition or meaning of the term.")

# 2. The main output schema
class TranslationOutput(BaseModel):
    """The complete structured output from the Gemini API."""
    translated_text: str = Field(
        description=(
            "The full translated content in the target language. "
            "CRUCIAL: Wrap every found translated domain term with the unique tag "
            "`<TERM>...</TERM>`. E.g., if 'plaintiff' is a term, the Tamil text should contain `<TERM>வாதி</TERM>`."
        )
    )
    summary: Optional[str] = Field(
        default=None,
        description="An optional summary of the translated text, if requested."
    )
    domain_terms: conlist(DomainTerm, min_length=0) = Field(
        description="A list of all domain-specific terms found in the original text."
    )

print("Pydantic schema defined successfully in translator_schema.py.")