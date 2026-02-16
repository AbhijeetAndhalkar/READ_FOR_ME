import httpx
import re
from readability import Document
from bs4 import BeautifulSoup
import logging
from app.models.schemas import Chapter

logger = logging.getLogger(__name__)

HEADERS = {
    'User-Agent': 'Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/91.0.4472.124 Safari/537.36'
}

CHAPTER_PATTERNS = [
    re.compile(r'(?:Chapter|CHAPTER)\s+(?:\d+|[IVXLCDM]+|[A-Z])(?:\s*[:.-]?\s*.*)?', re.IGNORECASE),
    re.compile(r'(?:Prologue|Epilogue|Part)\s*(?:\d+|[IVXLCDM]+|[A-Z])?', re.IGNORECASE),
    re.compile(r'^\s*\d+\.\s+.*', re.MULTILINE),
    re.compile(r'^\s*<h[1-3][^>]*>(.*?)</h[1-3]>\s*$', re.IGNORECASE | re.DOTALL | re.MULTILINE)
]

async def fetch_url_content(url: str):
    async with httpx.AsyncClient(follow_redirects=True) as client:
        try:
            response = await client.get(url, headers=HEADERS, timeout=15.0)
            response.raise_for_status()
            return response.text
        except httpx.RequestError as e:
            logger.error(f"Failed to fetch {url}: {e}")
            raise Exception(f"Failed to fetch URL: {e}")
        except httpx.HTTPStatusError as e:
            logger.error(f"HTTP Error {e.response.status_code} for {url}")
            raise Exception(f"HTTP Error: {e.response.status_code}")

def detect_chapters(text_content, html_content) -> list[Chapter]:
    chapters = []
    current_chapter_title = "Introduction"
    current_chapter_text = []

    soup = BeautifulSoup(html_content, 'html.parser')
    body_content = soup.find('body') or soup

    elements = body_content.find_all(['h1', 'h2', 'h3', 'p', 'div'])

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
                chapters.append(Chapter(
                    title=current_chapter_title,
                    text="\n".join(current_chapter_text).strip()
                ))
            current_chapter_title = element_text
            current_chapter_text = []
        elif element.name == 'p' or (element.name == 'div' and len(element_text.split()) > 10):
            current_chapter_text.append(element_text)
        else:
             if len(element_text.split()) > 5:
                current_chapter_text.append(element_text)

    if current_chapter_text or not chapters:
        chapters.append(Chapter(
            title=current_chapter_title,
            text="\n".join(current_chapter_text).strip()
        ))
    
    # Fallback to plain text regex if HTML parsing fails
    if len(chapters) <= 1 and text_content:
        # Simplistic fallback similar to original
        pass 

    # Clean up
    for i, chapter in enumerate(chapters):
        if not chapter.title or chapter.title.lower() == "introduction":
            chapter.title = f"Chapter {i+1}"
        else:
            chapter.title = re.sub(r'\s+', ' ', chapter.title).strip()
            if len(chapter.title) > 100:
                chapter.title = chapter.title[:97] + "..."
    
    return chapters

async def extract_novel(url: str):
    html = await fetch_url_content(url)
    doc = Document(html)
    clean_html = doc.summary()
    soup = BeautifulSoup(clean_html, 'html.parser')
    clean_text = soup.get_text(separator='\n')
    
    # Basic cleanup
    clean_text = re.sub(r'\s*\n\s*', '\n', clean_text)
    clean_text = re.sub(r'\n{3,}', '\n\n', clean_text)
    clean_text = clean_text.strip()
    
    chapters = detect_chapters(clean_text, html)
    return chapters

async def fetch_gutenberg_chapters(url: str):
    html = await fetch_url_content(url)
    soup = BeautifulSoup(html, 'html.parser')
    text = soup.get_text(separator="\n", strip=True)

    chapters = re.split(r'\bCHAPTER [IVXLCDM0-9]+\b', text, flags=re.IGNORECASE)
    chapter_titles = re.findall(r'\bCHAPTER [IVXLCDM0-9]+\b', text, flags=re.IGNORECASE)

    extracted = []
    for i, content in enumerate(chapters[1:], start=1):
        title = chapter_titles[i-1].strip() if (i-1) < len(chapter_titles) else f"Chapter {i}"
        extracted.append(Chapter(
            title=title,
            text=content.strip()[:10000]
        ))
    return extracted
