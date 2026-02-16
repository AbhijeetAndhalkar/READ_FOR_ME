from fastapi import APIRouter, HTTPException, BackgroundTasks
from fastapi.responses import FileResponse
from app.models.schemas import (
    NovelRequest, NovelResponse, SummaryRequest, SummaryResponse,
    QARequest, QAResponse, TTSRequest, Chapter
)
from app.services.scraper import extract_novel, fetch_gutenberg_chapters
from app.services.ai_client import GroqProvider, APIError
from app.services.tts import tts_service
from app.core.config import get_settings

router = APIRouter()
settings = get_settings()
ai_provider = GroqProvider() if settings.USE_GROQ else None

@router.post("/fetch_novel", response_model=NovelResponse)
async def fetch_novel_endpoint(request: NovelRequest):
    try:
        chapters = await extract_novel(request.url)
        return NovelResponse(chapters=chapters)
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))

@router.post("/fetch_chapters", response_model=NovelResponse)
async def fetch_chapters_endpoint(request: NovelRequest):
    try:
        chapters = await fetch_gutenberg_chapters(request.url)
        if not chapters:
            raise HTTPException(status_code=404, detail="No chapters found")
        return NovelResponse(chapters=chapters)
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))

@router.post("/summarize", response_model=SummaryResponse)
async def summarize_endpoint(request: SummaryRequest):
    if not ai_provider:
        raise HTTPException(status_code=503, detail="AI Provider not enabled")
    
    prompt_messages = [
        {"role": "system", "content": "You are a helpful assistant that summarizes text."},
        {"role": "user", "content": f"Please provide a {request.length} summary of the following text:\n\n{request.text}"}
    ]
    
    try:
        response = await ai_provider.chat(prompt_messages, opts={"temperature": 0.7, "max_tokens": 500})
        return SummaryResponse(**response)
    except APIError as e:
        raise HTTPException(status_code=e.status_code, detail=f"AI Error: {str(e)}")
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))

@router.post("/qa", response_model=QAResponse)
async def qa_endpoint(request: QARequest):
    if not ai_provider:
        raise HTTPException(status_code=503, detail="AI Provider not enabled")

    prompt_messages = [
        {"role": "system", "content": "You are a helpful assistant that answers questions based on provided context."},
        {"role": "user", "content": f"Context: {request.context}\n\nQuestion: {request.question}\n\nAnswer:"}
    ]
    
    try:
        response = await ai_provider.chat(prompt_messages, opts={"temperature": 0.0, "max_tokens": 200})
        return QAResponse(answer=response["text"], usage=response["usage"], model=response["model"])
    except APIError as e:
        raise HTTPException(status_code=e.status_code, detail=f"AI Error: {str(e)}")
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))

@router.get("/list_voices")
async def list_voices_endpoint():
    voices = tts_service.get_filtered_voices()
    if not voices:
        raise HTTPException(status_code=500, detail="Could not fetch voices")
    return {"voices": voices}

@router.post("/synthesize")
async def synthesize_endpoint(request: TTSRequest):
    try:
        file_path = tts_service.synthesize(
            request.text, 
            request.voiceName, 
            request.languageCode, 
            request.speakingRate, 
            request.pitch
        )
        return FileResponse(file_path, media_type="audio/mpeg", filename="speech.mp3")
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))
