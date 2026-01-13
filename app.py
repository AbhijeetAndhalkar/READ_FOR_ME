from flask import Flask, request, jsonify, send_file, send_from_directory
from flask_cors import CORS
import requests
from readability import Document
import re
from bs4 import BeautifulSoup
from google.cloud import texttospeech
import os
import hashlib
import json
import time
from datetime import datetime, timedelta
import logging
import os

# Import the GroqProvider
from ai_client.groq_provider import GroqProvider, APIError

app = Flask(__name__)
CORS(app)

# Configure logging
logging.basicConfig(level=logging.INFO, format='%(asctime)s - %(levelname)s - %(message)s')

# Google Cloud Text-to-Speech client
try:
    tts_client = texttospeech.TextToSpeechClient()
    logging.info("Google Cloud Text-to-Speech client initialized.")
except Exception as e:
    logging.error(f"Failed to initialize Google Cloud Text-to-Speech client: {e}")
    tts_client = None # Set to None if initialization fails

HEADERS = {
    'User-Agent': 'Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/91.0.4472.124 Safari/537.36'
}

# Caching for synthesized audio
AUDIO_CACHE_DIR = 'audio_cache'
if not os.path.exists(AUDIO_CACHE_DIR):
    os.makedirs(AUDIO_CACHE_DIR)

# Rate limiting (one synthesis per minute per user session - simplified for now)
last_synthesis_time = {} # {session_id: timestamp}

# Default TTS settings
DEFAULT_VOICE_NAME = "en-US-Standard-B"
DEFAULT_LANGUAGE_CODE = "en-US"
DEFAULT_SPEAKING_RATE = 1.0
DEFAULT_PITCH = 0.0

# Initialize AI Provider
ai_provider = None
if os.environ.get("USE_GROQ", "false").lower() == "true":
    try:
        ai_provider = GroqProvider()
        logging.info("Groq AI Provider initialized.")
    except ValueError as e:
        logging.error(f"Failed to initialize Groq AI Provider: {e}")
else:
    logging.info("Groq AI Provider not enabled. Set USE_GROQ=true to enable.")

# Chapter detection patterns
CHAPTER_PATTERNS = [
    re.compile(r'(?:Chapter|CHAPTER)\s+(?:\d+|[IVXLCDM]+|[A-Z])(?:\s*[:.-]?\s*.*)?', re.IGNORECASE),
    re.compile(r'(?:Prologue|Epilogue|Part)\s*(?:\d+|[IVXLCDM]+|[A-Z])?', re.IGNORECASE),
    re.compile(r'^\s*\d+\.\s+.*', re.MULTILINE), # e.g., "1. The Beginning"
    re.compile(r'^\s*<h[1-3][^>]*>(.*?)</h[1-3]>\s*$', re.IGNORECASE | re.DOTALL | re.MULTILINE) # HTML headings
]

# Cache for available voices
_available_voices_cache = []
_last_voice_fetch_time = None
VOICE_CACHE_DURATION = timedelta(hours=6) # Cache voices for 6 hours

def get_filtered_voices():
    global _available_voices_cache, _last_voice_fetch_time

    if tts_client is None:
        logging.error("TTS client not initialized, cannot fetch voices.")
        return []

    # Check if cache is valid
    if _available_voices_cache and _last_voice_fetch_time and \
       (datetime.now() - _last_voice_fetch_time) < VOICE_CACHE_DURATION:
        logging.info("Serving voices from cache.")
        return _available_voices_cache

    logging.info("Fetching fresh list of voices from Google Cloud TTS.")
    try:
        voices_response = tts_client.list_voices()
        filtered_voices = []
        for voice in voices_response.voices:
            # Filter for standard voices and exclude Wavenet, Studio, Gemini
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
        logging.info(f"Fetched and cached {len(filtered_voices)} standard voices.")
        return filtered_voices
    except Exception as e:
        logging.error(f"Error fetching voices from Google Cloud TTS: {e}")
        return []

def detect_chapters(text_content, html_content):
    chapters = []
    current_chapter_title = "Introduction"
    current_chapter_text = []

    # First, try to detect chapters using HTML structure if available
    soup = BeautifulSoup(html_content, 'html.parser')
    body_content = soup.find('body')
    if not body_content:
        body_content = soup # Fallback if no body tag

    elements = body_content.find_all(['h1', 'h2', 'h3', 'p', 'div']) # Consider common tags

    for element in elements:
        element_text = element.get_text(strip=True)
        if not element_text:
            continue

        is_chapter_title = False
        for pattern in CHAPTER_PATTERNS:
            if pattern.search(element_text):
                is_chapter_title = True
                break
        
        if is_chapter_title and element.name in ['h1', 'h2', 'h3']:
            if current_chapter_text:
                chapters.append({
                    "title": current_chapter_title,
                    "text": "\n".join(current_chapter_text).strip()
                })
            current_chapter_title = element_text
            current_chapter_text = []
        elif element.name == 'p' or (element.name == 'div' and len(element_text.split()) > 10): # Heuristic for text blocks
            current_chapter_text.append(element_text)
        else:
            # For other tags, if they contain significant text, add them to current chapter
            if len(element_text.split()) > 5: # Add if it's more than just a few words
                current_chapter_text.append(element_text)

    if current_chapter_text or not chapters: # Add the last chapter or if no chapters were found
        chapters.append({
            "title": current_chapter_title,
            "text": "\n".join(current_chapter_text).strip()
        })
    
    # Fallback if HTML parsing didn't yield good chapters, try regex on plain text
    if len(chapters) <= 1 and text_content:
        chapters = []
        current_chapter_title = "Introduction"
        current_chapter_text = []
        
        lines = text_content.split('\n')
        for line in lines:
            line_strip = line.strip()
            if not line_strip:
                continue

            is_chapter_title = False
            for pattern in CHAPTER_PATTERNS:
                if pattern.search(line_strip):
                    is_chapter_title = True
                    break
            
            if is_chapter_title and len(line_strip.split()) < 15: # Heuristic: title lines are usually shorter
                if current_chapter_text:
                    chapters.append({
                        "title": current_chapter_title,
                        "text": "\n".join(current_chapter_text).strip()
                    })
                current_chapter_title = line_strip
                current_chapter_text = []
            else:
                current_chapter_text.append(line_strip)
        
        if current_chapter_text or not chapters:
            chapters.append({
                "title": current_chapter_title,
                "text": "\n".join(current_chapter_text).strip()
            })

    # Ensure unique titles if possible, or add index
    for i, chapter in enumerate(chapters):
        if not chapter["title"] or chapter["title"].lower() == "introduction":
            chapter["title"] = f"Chapter {i+1}"
        else:
            # Clean up titles
            chapter["title"] = re.sub(r'\s+', ' ', chapter["title"]).strip()
            if len(chapter["title"]) > 100: # Truncate long titles
                chapter["title"] = chapter["title"][:97] + "..."

    return chapters


@app.route('/')
def serve_index():
    return send_from_directory('venv', 'index.html')

@app.route('/fetch_novel', methods=['POST'])
def fetch_novel():
    data = request.get_json()
    url = data.get('url')

    if not url:
        return jsonify({"error": "URL is required."}), 400

    try:
        response = requests.get(url, headers=HEADERS, timeout=15)
        response.raise_for_status()

        doc = Document(response.text)
        clean_text_html = doc.summary()
        
        soup = BeautifulSoup(clean_text_html, 'html.parser')
        clean_text = soup.get_text(separator='\n')
        
        clean_text = re.sub(r'\s*\n\s*', '\n', clean_text)
        clean_text = re.sub(r'\n{3,}', '\n\n', clean_text)
        clean_text = clean_text.strip()

        chapters = detect_chapters(clean_text, response.text)

        return jsonify({"chapters": chapters})

    except requests.exceptions.RequestException as e:
        logging.error(f"Failed to fetch URL {url}: {e}")
        return jsonify({"error": f"Failed to fetch URL. Check the address or site restrictions. ({e})"}), 500
    except Exception as e:
        logging.error(f"An unexpected error occurred during novel extraction for {url}: {e}", exc_info=True)
        return jsonify({"error": f"An unexpected error occurred during extraction: {str(e)}"}), 500

@app.route('/summarize', methods=['POST'])
def summarize_text():
    if ai_provider is None:
        return jsonify({"error": "AI Provider not initialized or enabled."}), 500

    data = request.get_json()
    text_content = data.get('text')
    summary_length = data.get('length', 'short') # 'short', 'medium', 'long'

    if not text_content:
        return jsonify({"error": "Text content is required for summarization."}), 400

    prompt_messages = [
        {"role": "system", "content": "You are a helpful assistant that summarizes text."},
        {"role": "user", "content": f"Please provide a {summary_length} summary of the following text:\n\n{text_content}"}
    ]

    try:
        response = ai_provider.chat(prompt_messages, opts={"temperature": 0.7, "max_tokens": 500})
        return jsonify({"summary": response["text"], "usage": response["usage"], "model": response["model"]})
    except APIError as e:
        logging.error(f"AI summarization failed: {e.message}", exc_info=True)
        return jsonify({"error": f"AI summarization failed: {e.message}"}), e.status_code if e.status_code else 500
    except Exception as e:
        logging.error(f"An unexpected error occurred during summarization: {e}", exc_info=True)
        return jsonify({"error": f"An unexpected error occurred: {str(e)}"}), 500

@app.route('/list_voices', methods=['GET'])
def list_voices():
    voices = get_filtered_voices()
    if not voices:
        return jsonify({"error": "Could not fetch voices. Check backend logs for details."}), 500
    return jsonify({"voices": voices})

@app.route('/fetch_chapters', methods=['POST'])
def fetch_chapters():
    """Fetch and extract chapters from a Project Gutenberg novel URL."""
    data = request.get_json()
    url = data.get("url", "").strip()
    if not url:
        return jsonify({"error": "No URL provided"}), 400

    try:
        res = requests.get(url)
        res.encoding = 'utf-8'
        soup = BeautifulSoup(res.text, 'html.parser')
        text = soup.get_text(separator="\n", strip=True)

        # Split chapters by typical Gutenberg structure
        chapters = re.split(r'\bCHAPTER [IVXLCDM0-9]+\b', text, flags=re.IGNORECASE)
        chapter_titles = re.findall(r'\bCHAPTER [IVXLCDM0-9]+\b', text, flags=re.IGNORECASE)

        extracted = []
        # Ensure chapter_titles matches the number of chapters after split
        # If split results in N parts, there are N-1 delimiters (titles)
        # The first part of chapters list is usually intro before first chapter
        for i, content in enumerate(chapters[1:], start=1):
            title = chapter_titles[i-1].strip() if (i-1) < len(chapter_titles) else f"Chapter {i}"
            extracted.append({
                "title": title,
                "text": content.strip()[:10000]  # limit text for free-tier safety
            })

        if not extracted:
            return jsonify({"error": "No chapters found in the provided URL."}), 404

        return jsonify({"chapters": extracted})
    except Exception as e:
        return jsonify({"error": str(e)}), 500

@app.route('/qa', methods=['POST'])
def answer_question():
    if ai_provider is None:
        return jsonify({"error": "AI Provider not initialized or enabled."}), 500

    data = request.get_json()
    context = data.get('context')
    question = data.get('question')

    if not context or not question:
        return jsonify({"error": "Context and question are required for Q&A."}), 400

    prompt_messages = [
        {"role": "system", "content": "You are a helpful assistant that answers questions based on provided context."},
        {"role": "user", "content": f"Context: {context}\n\nQuestion: {question}\n\nAnswer:"}
    ]

    try:
        response = ai_provider.chat(prompt_messages, opts={"temperature": 0.0, "max_tokens": 200})
        return jsonify({"answer": response["text"], "usage": response["usage"], "model": response["model"]})
    except APIError as e:
        logging.error(f"AI Q&A failed: {e.message}", exc_info=True)
        return jsonify({"error": f"AI Q&A failed: {e.message}"}), e.status_code if e.status_code else 500
    except Exception as e:
        logging.error(f"An unexpected error occurred during Q&A: {e}", exc_info=True)
        return jsonify({"error": f"An unexpected error occurred: {str(e)}"}), 500

@app.route('/synthesize', methods=['POST'])
def synthesize_speech():
    if tts_client is None:
        return jsonify({"error": "Google Cloud Text-to-Speech client not initialized. Check API key and environment variable."}), 500

    data = request.get_json()
    text = data.get('text')
    voice_name = data.get('voiceName', DEFAULT_VOICE_NAME)
    language_code = data.get('languageCode', DEFAULT_LANGUAGE_CODE)
    speaking_rate = float(data.get('speakingRate', DEFAULT_SPEAKING_RATE))
    pitch = float(data.get('pitch', DEFAULT_PITCH))

    if not text:
        return jsonify({"error": "Text is required for synthesis."}), 400

    # Simple rate limiting (per IP for now, can be improved with session management)
    session_id = request.remote_addr # Using IP as a simple session ID
    if session_id in last_synthesis_time and \
       (datetime.now() - last_synthesis_time[session_id]) < timedelta(minutes=1):
        return jsonify({"error": "Rate limit exceeded. Please wait a minute before another synthesis."}), 429
    last_synthesis_time[session_id] = datetime.now()

    # Generate a unique hash for the text and voice parameters for caching
    text_hash = hashlib.md5(f"{text}-{voice_name}-{language_code}-{speaking_rate}-{pitch}".encode('utf-8')).hexdigest()
    cache_file_path = os.path.join(AUDIO_CACHE_DIR, f"{text_hash}.mp3")

    if os.path.exists(cache_file_path):
        logging.info(f"Serving audio from cache: {cache_file_path}")
        return send_file(cache_file_path, mimetype='audio/mpeg')

    try:
        # Google Cloud TTS has a limit of 5000 characters per request.
        # We'll chunk the text to stay within limits (using 4500 for safety).
        text_chunks = [text[i:i+4500] for i in range(0, len(text), 4500)]
        
        audio_content_parts = []
        for i, chunk in enumerate(text_chunks):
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

            response = tts_client.synthesize_speech(
                input=synthesis_input,
                voice=voice_params,
                audio_config=audio_config
            )
            audio_content_parts.append(response.audio_content)
            logging.info(f"Synthesized chunk {i+1}/{len(text_chunks)}")

        # Merge all audio content parts
        full_audio_content = b"".join(audio_content_parts)

        # Save to cache
        with open(cache_file_path, 'wb') as out:
            out.write(full_audio_content)
            logging.info(f"Audio saved to cache: {cache_file_path}")

        return send_file(cache_file_path, mimetype='audio/mpeg')

    except Exception as e:
        logging.error(f"Error during speech synthesis: {e}", exc_info=True)
        return jsonify({"error": f"Speech synthesis failed: {str(e)}. Ensure voice name and language code are valid."}), 500

if __name__ == '__main__':
    print("Starting local Flask server...")
    app.run(debug=True, port=5000)
