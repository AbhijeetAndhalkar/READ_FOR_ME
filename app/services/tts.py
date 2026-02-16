import os
import hashlib
import logging
from datetime import datetime, timedelta
from typing import List, Dict, Any
from google.cloud import texttospeech
from app.core.config import get_settings

settings = get_settings()
logger = logging.getLogger(__name__)

# Caching for synthesized audio
AUDIO_CACHE_DIR = 'audio_cache'
if not os.path.exists(AUDIO_CACHE_DIR):
    os.makedirs(AUDIO_CACHE_DIR)

# Cache for available voices
_available_voices_cache = []
_last_voice_fetch_time = None
VOICE_CACHE_DURATION = timedelta(hours=6)

class TTSService:
    def __init__(self):
        try:
            self.client = texttospeech.TextToSpeechClient()
            logger.info("Google Cloud TTS client initialized.")
        except Exception as e:
            logger.error(f"Failed to initialize Google Cloud TTS client: {e}")
            self.client = None

    def get_filtered_voices(self) -> List[Dict[str, Any]]:
        global _available_voices_cache, _last_voice_fetch_time

        if not self.client:
            return []

        if _available_voices_cache and _last_voice_fetch_time and \
           (datetime.now() - _last_voice_fetch_time) < VOICE_CACHE_DURATION:
            return _available_voices_cache

        try:
            voices_response = self.client.list_voices()
            filtered_voices = []
            for voice in voices_response.voices:
                if any("STANDARD" in name.upper() for name in voice.name.split('-')) and \
                   not any(tier in voice.name.upper() for tier in ["WAVENET", "STUDIO", "GEMINI"]):
                    filtered_voices.append({
                        "name": voice.name,
                        "languageCodes": voice.language_codes,
                        "ssmlGender": texttospeech.SsmlVoiceGender(voice.ssml_gender).name,
                        "naturalSampleRateHertz": voice.natural_sample_rate_hertz
                    })
            _available_voices_cache = filtered_voices
            _last_voice_fetch_time = datetime.now()
            return filtered_voices
        except Exception as e:
            logger.error(f"Error fetching voices: {e}")
            return []

    def synthesize(self, text: str, voice_name: str, language_code: str, speaking_rate: float, pitch: float) -> str:
        if not self.client:
            raise Exception("TTS Client not initialized")

        text_hash = hashlib.md5(f"{text}-{voice_name}-{language_code}-{speaking_rate}-{pitch}".encode('utf-8')).hexdigest()
        cache_file_path = os.path.join(AUDIO_CACHE_DIR, f"{text_hash}.mp3")

        if os.path.exists(cache_file_path):
            return cache_file_path

        try:
            # Chunking for 5000 char limit
            text_chunks = [text[i:i+4500] for i in range(0, len(text), 4500)]
            audio_content_parts = []
            
            for chunk in text_chunks:
                synthesis_input = texttospeech.SynthesisInput(text=chunk)
                voice_params = texttospeech.VoiceSelectionParams(
                    language_code=language_code,
                    name=voice_name
                )
                audio_config = texttospeech.AudioConfig(
                    audio_encoding=texttospeech.AudioEncoding.MP3,
                    speaking_rate=speaking_rate,
                    pitch=pitch
                )
                response = self.client.synthesize_speech(
                    input=synthesis_input,
                    voice=voice_params,
                    audio_config=audio_config
                )
                audio_content_parts.append(response.audio_content)

            full_audio_content = b"".join(audio_content_parts)
            with open(cache_file_path, 'wb') as out:
                out.write(full_audio_content)
            
            return cache_file_path
        except Exception as e:
             logger.error(f"TTS Synthesis failed: {e}")
             raise e

tts_service = TTSService()
