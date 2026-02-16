from pydantic import BaseModel
from typing import List, Optional, Any

class NovelRequest(BaseModel):
    url: str

class Chapter(BaseModel):
    title: str
    text: str

class NovelResponse(BaseModel):
    chapters: List[Chapter]

class SummaryRequest(BaseModel):
    text: str
    length: str = "short"

class Usage(BaseModel):
    input_tokens: Optional[int] = None
    output_tokens: Optional[int] = None
    prompt_tokens: Optional[int] = None
    completion_tokens: Optional[int] = None
    total_tokens: Optional[int] = None

class AIResponse(BaseModel):
    text: Optional[str] = None
    summary: Optional[str] = None
    answer: Optional[str] = None
    usage: Optional[Usage] = None
    model: Optional[str] = None

class QARequest(BaseModel):
    context: str
    question: str

class TTSRequest(BaseModel):
    text: str
    voiceName: str = "en-US-Standard-B"
    languageCode: str = "en-US"
    speakingRate: float = 1.0
    pitch: float = 0.0
