from flask import Flask, request, jsonify
from flask_cors import CORS
import requests
from readability import Document
import re
from bs4 import BeautifulSoup

app = Flask(__name__)
CORS(app)

HEADERS = {
    'User-Agent': 'Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/91.0.4472.124 Safari/537.36'
}

@app.route('/extract_text', methods=['POST'])
def extract_text():
    data = request.get_json()
    url = data.get('url')

    if not url:
        return jsonify({"error": "URL is required."}), 400

    try:
        # 1. Fetch the raw HTML content
        response = requests.get(url, headers=HEADERS, timeout=15)
        response.raise_for_status() # Raise an HTTPError for bad responses (4xx or 5xx)

        # 2. Use the readability library to extract the main article content
        doc = Document(response.text)
        clean_text_html = doc.summary() 
        
        # 3. Explicitly strip all HTML elements to return pure, clean text
        soup = BeautifulSoup(clean_text_html, 'html.parser')
        clean_text = soup.get_text(separator='\n')
        
        clean_text = re.sub(r'\s*\n\s*', '\n', clean_text) # Consolidate newlines
        clean_text = re.sub(r'\n{3,}', '\n\n', clean_text) # Limit to double newline breaks
        clean_text = clean_text.strip() # Remove leading/trailing whitespace

        # 4. Return the clean text
        return jsonify({"text": clean_text})

    except requests.exceptions.RequestException as e:
        return jsonify({"error": f"Failed to fetch URL. Check the address or site restrictions. ({e})"}), 500
    except Exception as e:
        return jsonify({"error": f"An unexpected error occurred during extraction: {str(e)}"}), 500

if __name__ == '__main__':
    print("Starting local Flask server...")
    app.run(debug=True, port=5000)
