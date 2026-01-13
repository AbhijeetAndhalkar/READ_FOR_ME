# READ_FOR_ME

This is a Flask application that fetches content from a given URL, extracts readable text, detects chapters, and synthesizes speech using Google Cloud Text-to-Speech.

## Setup

1.  **Clone the repository:**
    ```bash
    git clone https://github.com/AbhijeetAndhalkar/READ_FOR_ME.git
    cd READ_FOR_ME
    ```

2.  **Create a virtual environment and install dependencies:**
    ```bash
    python -m venv venv
    # On Windows
    .\venv\Scripts\activate
    # On macOS/Linux
    source venv/bin/activate
    pip install -r requirements.txt
    ```

3.  **Google Cloud Text-to-Speech Setup:**
    *   Enable the Google Cloud Text-to-Speech API in your Google Cloud project.
    *   Create a service account key and download it as a JSON file.
    *   Set the `GOOGLE_APPLICATION_CREDENTIALS` environment variable to the path of your JSON key file.
        *   **Windows:** `$env:GOOGLE_APPLICATION_CREDENTIALS="C:\path\to\your\keyfile.json"`
        *   **macOS/Linux:** `export GOOGLE_APPLICATION_CREDENTIALS="/path/to/your/keyfile.json"`

## Running the Application

To run the Flask application:

```bash
python app.py
```

The application will be accessible at `http://127.0.0.1:5000/`.

## AI Client Configuration (Groq)

This application includes an AI client scaffold for Groq, which can be used for LLM functionalities like chat, generation, and embeddings (though embeddings are not directly supported by Groq's OpenAI-compatible API at this time).

### Environment Variables

To use the Groq provider, set the following environment variables:

*   `GROQ_API_KEY`: Your API key for Groq.
*   `GROQ_BASE_URL` (Optional): The base URL for the Groq API. Defaults to `https://api.groq.com/openai/v1`.

### Switching Providers

To enable the Groq provider, set the `USE_GROQ` environment variable to `true`.

*   **Windows:** `$env:USE_GROQ="true"`
*   **macOS/Linux:** `export USE_GROQ="true"`

When `USE_GROQ` is `true`, the application will attempt to use the `GroqProvider` for LLM operations. Otherwise, it will fall back to other configured providers (or raise an error if no other provider is configured for a specific LLM task).

### Secret Management

For production environments, it is highly recommended to manage your `GROQ_API_KEY` securely:

*   **GitHub Actions:** Use GitHub Secrets.
*   **Vault/Secret Manager:** Integrate with a dedicated secret management service like HashiCorp Vault or Google Secret Manager.
*   **Environment Variables:** For local development, setting environment variables directly is acceptable.

## API Endpoints

*   `/`: Serves the `index.html` file.
*   `/fetch_novel` (POST): Fetches content from a URL, extracts readable text, and detects chapters.
    *   **Request Body:** `{"url": "your_url_here"}`
    *   **Response:** `{"chapters": [{"title": "Chapter Title", "text": "Chapter content"}]}`
*   `/list_voices` (GET): Lists available Google Cloud Text-to-Speech voices.
    *   **Response:** `{"voices": [{"name": "voice_name", "languageCodes": ["en-US"], ...}]}`
*   `/fetch_chapters` (POST): Fetches and extracts chapters from a Project Gutenberg novel URL.
    *   **Request Body:** `{"url": "project_gutenberg_url_here"}`
    *   **Response:** `{"chapters": [{"title": "Chapter Title", "text": "Chapter content"}]}`
*   `/synthesize` (POST): Synthesizes speech from text using Google Cloud Text-to-Speech.
    *   **Request Body:** `{"text": "Your text here", "voiceName": "en-US-Standard-B", "languageCode": "en-US", "speakingRate": 1.0, "pitch": 0.0}`
    *   **Response:** MP3 audio file.
