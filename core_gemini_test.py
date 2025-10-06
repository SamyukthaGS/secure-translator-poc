# File: core_gemini_test.py

import os
import json
from google import genai
from google.genai import types
from translator_schema import TranslationOutput # Import the Pydantic model

# 0. Initialize Gemini Client
# This will automatically use your GEMINI_API_KEY environment variable.
try:
    client = genai.Client()
except Exception as e:
    print(f"Error initializing Gemini client: {e}")
    print("FATAL: Please ensure GEMINI_API_KEY is set correctly in your CMD session.")
    exit()

def get_translation_and_terms(source_text: str, target_lang: str, request_summary: bool) -> TranslationOutput:
    """
    Calls Gemini to perform all required tasks in a single structured request.
    """
    # Define instructions for the prompt based on user request
    summary_instruction = (
        "AND, provide a concise summary of the translated text in the 'summary' field."
        if request_summary else "DO NOT provide a summary; set the 'summary' field to null."
    )
    
    # 1. Construct the powerful, multi-step prompt
    prompt = f"""
    You are an expert, secure, and professional document translator specializing in legal and technical texts.
    
    TASK 1: Translate the following source text accurately into {target_lang}.
    TASK 2: Identify all legal/technical terms in the **ORIGINAL** text. For each, provide the original term, its translation, and a brief definition.
    TASK 3 (CRITICAL FOR UI): In the final translated text (for the 'translated_text' field), you **MUST** wrap every translated domain term with the unique tag `<TERM>...</TERM>`.
    
    {summary_instruction}

    Source Text:
    ---
    {source_text}
    ---
    """
    
    # 2. Configure the Model to return JSON using the Pydantic Schema
    config = types.GenerateContentConfig(
        response_mime_type="application/json",
        response_schema=TranslationOutput, # Tells Gemini the required JSON structure
    )
    
    print(f"--- Calling gemini-2.5-flash for translation to {target_lang}...")
    
    # 3. Execute the API Call
    try:
        response = client.models.generate_content(
            model='gemini-2.5-flash',
            contents=prompt,
            config=config,
        )
        
        # 4. Parse the JSON response into our Pydantic model
        # The response.text is guaranteed to be a JSON string due to the config.
        data = json.loads(response.text)
        # Use the Pydantic model to validate and return the structured data
        return TranslationOutput(**data)
        
    except Exception as e:
        print(f"An error occurred during the Gemini API call: {e}")
        # Return an error structure so the program doesn't crash
        return TranslationOutput(translated_text="Error in processing.", summary=None, domain_terms=[])

# --- POC TEST EXECUTION ---
if __name__ == "__main__":
    # Test Input (Example of legal text)
    source_input = (
        "The plaintiff shall furnish an Affidavit of Title, ensuring that the conveyance "
        "is free from all encumbrances. This action is paramount to establishing "
        "clear jurisdiction over the real property asset."
    )
    
    # Run the function
    result = get_translation_and_terms(
        source_text=source_input, 
        target_lang="Tamil", # Targeting the local language is a great POC demonstration!
        request_summary=True
    )
    
    # Display the structured output to confirm success
    print("\n--- GEMINI STRUCTURED OUTPUT (RAW) ---")
    # This prints the raw, clean JSON response received from the model
    print(result.model_dump_json(indent=2))
    
    print("\n=======================================")
    print("--- SIMULATED FRONTEND DISPLAY DATA ---")
    print("=======================================")
    
    print("\n[Translated Text for Rendering (Note the <TERM> tags)]")
    # This is the formatted text the UI would display.
    print(result.translated_text)
    
    if result.summary:
        print("\n[Summary of Translation]")
        print(result.summary)
        
    print("\n[Extracted Domain Terms for Tooltip/Modal Data]")
    # This data is used to populate the interactive tooltips.
    for i, term in enumerate(result.domain_terms):
        print(f"  {i+1}. Original Term: {term.term}")
        print(f"     Tamil Translation: {term.translation}")
        print(f"     Definition: {term.definition}")