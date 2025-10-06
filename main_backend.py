# File: main_backend.py (Final Consolidated Version)

# -----------------------------------------------------------
# 1. Imports
# -----------------------------------------------------------
import os
import json
import io
from typing import Optional, Annotated, Literal

# FastAPI Imports
from fastapi import FastAPI, UploadFile, File, Form, HTTPException, Security, Depends, status
from fastapi.middleware.cors import CORSMiddleware
from fastapi.security import HTTPBearer, HTTPAuthorizationCredentials

# Pydantic Imports
from pydantic import BaseModel, Field, conlist

# Google Gemini Imports
from google import genai
from google.genai import types

# Document Parsing Imports
from docx import Document
# from docx.shared import Inches # Not strictly needed as it's not used below

# Firebase Imports
import firebase_admin
from firebase_admin import credentials, auth


# -----------------------------------------------------------
# 2. Pydantic Schema
# -----------------------------------------------------------

class DomainTerm(BaseModel):
    """Schema for a single domain-specific term and its details."""
    term: str = Field(description="The original term identified.")
    translation: str = Field(description="The translation of the term.")
    definition: str = Field(description="A brief definition or meaning of the term.")

class TranslationOutput(BaseModel):
    """The complete structured output from the Gemini API."""
    translated_text: str = Field(
        description=(
            "The full translated content in the target language. "
            "CRUCIAL: Wrap every found translated domain term with the unique tag "
            "`<TERM>...</TERM>`."
        )
    )
    summary: Optional[str] = Field(
        default=None,
        description="An optional summary of the translated text, if requested."
    )
    domain_terms: conlist(DomainTerm, min_length=0) = Field(
        description="A list of all domain-specific terms found in the original text."
    )

# -----------------------------------------------------------
# 3. Gemini Client Initialization & Service Logic
# -----------------------------------------------------------

try:
    # Client will automatically read GEMINI_API_KEY from environment
    gemini_client = genai.Client()
except Exception as e:
    print(f"FATAL: Error initializing Gemini client: {e}")
    # Allow FastAPI to start, but the endpoint will fail if the key wasn't actually set.
    pass 

def get_translation_and_terms(source_text: str, target_lang: str, request_summary: bool) -> TranslationOutput:
    """
    Calls Gemini to perform all required tasks in a single structured request.
    """
    summary_instruction = (
        "AND, provide a concise summary of the translated text in the 'summary' field."
        if request_summary else "DO NOT provide a summary; set the 'summary' field to null."
    )
    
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
    
    config = types.GenerateContentConfig(
        response_mime_type="application/json",
        response_schema=TranslationOutput,
    )
    
    try:
        response = gemini_client.models.generate_content(
            model='gemini-2.5-flash',
            contents=prompt,
            config=config,
        )
        data = json.loads(response.text)
        return TranslationOutput(**data)
        
    except Exception as e:
        print(f"Error during Gemini API call: {e}")
        return TranslationOutput(translated_text="Service Error: Could not process the request.", summary=None, domain_terms=[])

# -----------------------------------------------------------
# 4. Firebase Security Initialization
# -----------------------------------------------------------

# The cred path is read from the environment variable set in Phase 1
FIREBASE_CREDENTIALS_PATH = os.getenv("FIREBASE_CREDENTIALS_PATH")

if FIREBASE_CREDENTIALS_PATH:
    try:
        # Initialize the Firebase app using the service account key
        cred = credentials.Certificate(FIREBASE_CREDENTIALS_PATH)
        firebase_admin.initialize_app(cred)
        print("Firebase Admin SDK initialized successfully.")
    except Exception as e:
        print(f"FATAL: Could not initialize Firebase Admin SDK. Check FIREBASE_CREDENTIALS_PATH and JSON file: {e}")
else:
    print("WARNING: FIREBASE_CREDENTIALS_PATH environment variable not set. Firebase auth will be bypassed.")


# -----------------------------------------------------------
# 5. Document Parsing Logic
# -----------------------------------------------------------

def extract_text_from_docx(file_content: bytes) -> str:
    """
    Reads the content of an uploaded DOCX file (bytes) and extracts all text.
    """
    try:
        # docx needs a file-like object, so we wrap the bytes in io.BytesIO
        document = Document(io.BytesIO(file_content))
        
        full_text = []
        for paragraph in document.paragraphs:
            # Clean up the text: replace smart quotes/dashes often found in documents
            text = paragraph.text.replace(u"\u2018", "'").replace(u"\u2019", "'")
            text = text.replace(u"\u201c", '"').replace(u"\u201d", '"')
            full_text.append(text)
            
        # Join all paragraphs into a single string for Gemini
        return "\n\n".join(full_text)
        
    except Exception as e:
        print(f"Error parsing DOCX file: {e}")
        raise HTTPException(status_code=400, detail="Invalid or corrupt DOCX file provided.")


# -----------------------------------------------------------
# 6. FastAPI Server Setup & Security Dependency
# -----------------------------------------------------------

# Initialize the FastAPI application
app = FastAPI(title="Secure AI Translator Backend POC")

# CORS Middleware setup (allows frontend to access the backend)
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

# Define a security scheme (expects "Bearer <token>" in the Authorization header)
security = HTTPBearer()

async def get_current_user(credentials: HTTPAuthorizationCredentials = Security(security)):
    """
    Dependency function to verify Firebase ID Token from the Authorization header or use mock token.
    """
    token = credentials.credentials
    
    # POC Mock Token Bypass
    if token == "MOCKED_TOKEN_12345":
        print("SECURITY BYPASS: Mock token used. Assuming authorized.")
        return {"uid": "MOCKED_UID", "email": "mocked@example.com"}

    # POC Safety Bypass (If Firebase failed to initialize)
    if not firebase_admin._apps:
        print("SECURITY BYPASS: Firebase not initialized. Assuming authorized.")
        return {"uid": "MOCKED_UID", "email": "mocked@example.com"}

    try:
        # Verify the token using Firebase Admin SDK
        decoded_token = auth.verify_id_token(token)
        uid = decoded_token['uid']
        print(f"Token verified successfully. User UID: {uid}")
        return decoded_token
        
    except Exception as e:
        print(f"Authentication failed: {e}")
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid or expired authentication token.",
            headers={"WWW-Authenticate": "Bearer"},
        )

# Define the data structure expected in the request body (for raw text input)
class TranslationRequest(BaseModel):
    source_text: str
    target_lang: Literal["Tamil", "English"]
    request_summary: bool = False

# -----------------------------------------------------------
# 7. FastAPI Endpoints
# -----------------------------------------------------------

# Health Check Endpoint
@app.get("/")
def read_root():
    return {"status": "Translator Backend is running!"}

# CORE ENDPOINT: Handles text input for immediate translation
@app.post("/api/translate/text", response_model=TranslationOutput)
async def translate_text_endpoint(
    request: TranslationRequest,
    current_user: dict = Depends(get_current_user) # Security applied
):
    """
    Handles translation requests for raw text input.
    """
    print(f"Received request from UID: {current_user['uid']} for translation to {request.target_lang}. Summary: {request.request_summary}")

    result = get_translation_and_terms(
        source_text=request.source_text,
        target_lang=request.target_lang,
        request_summary=request.request_summary
    )
    return result

# CORE ENDPOINT: Handles file upload for document translation
@app.post("/api/translate/file", response_model=TranslationOutput)
async def translate_file_endpoint(
    file: Annotated[UploadFile, File()],
    target_lang: Annotated[Literal["Tamil", "English"], Form()],
    request_summary: bool = Form(False),
    current_user: dict = Depends(get_current_user) # Security applied
):
    """
    Handles translation requests for DOCX file uploads.
    """
    # 1. Check file type (POC: only allow DOCX)
    if not file.filename.lower().endswith(('.docx')):
        raise HTTPException(status_code=400, detail="Unsupported file type. Please upload a .docx file.")

    print(f"Received file upload from UID: {current_user['uid']}: {file.filename}. Translating to {target_lang}.")

    # 2. Read file content as bytes
    file_bytes = await file.read()

    # 3. Extract clean text from the file
    source_text = extract_text_from_docx(file_bytes)

    # Check if text extraction yielded content
    if not source_text.strip():
        raise HTTPException(status_code=400, detail="Document contains no readable text.")

    # 4. Call the core Gemini function
    result = get_translation_and_terms(
        source_text=source_text,
        target_lang=target_lang,
        request_summary=request_summary
    )

    return result