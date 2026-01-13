import os
import json
import time
import requests
from functools import wraps

class APIError(Exception):
    """Custom exception for API errors."""
    def __init__(self, message, status_code=None, response_data=None):
        super().__init__(message)
        self.status_code = status_code
        self.response_data = response_data

def retry_with_exponential_backoff(max_retries=5, initial_delay=1.0):
    """
    Decorator for retrying API calls with exponential backoff.
    Handles 429 (Too Many Requests) and 5xx (Server Error) status codes.
    """
    def decorator(func):
        @wraps(func)
        def wrapper(*args, **kwargs):
            delay = initial_delay
            for i in range(max_retries):
                try:
                    response = func(*args, **kwargs)
                    if response.status_code == 429 or 500 <= response.status_code < 600:
                        raise APIError(f"API returned status {response.status_code}", response.status_code, response.json())
                    return response
                except APIError as e:
                    if e.status_code in [429, 500, 502, 503, 504] and i < max_retries - 1:
                        print(f"Retrying due to status {e.status_code}. Attempt {i+1}/{max_retries}. Waiting {delay:.2f} seconds...")
                        time.sleep(delay)
                        delay *= 2  # Exponential backoff
                    else:
                        raise
                except requests.exceptions.RequestException as e:
                    if i < max_retries - 1:
                        print(f"Retrying due to network error: {e}. Attempt {i+1}/{max_retries}. Waiting {delay:.2f} seconds...")
                        time.sleep(delay)
                        delay *= 2
                    else:
                        raise
            raise APIError("Max retries exceeded for API call.")
        return wrapper
    return decorator

class GroqProvider:
    def __init__(self):
        self.api_key = os.environ.get("GROQ_API_KEY")
        self.base_url = os.environ.get("GROQ_BASE_URL", "https://api.groq.com/openai/v1")
        if not self.api_key:
            raise ValueError("GROQ_API_KEY environment variable not set.")

        self.headers = {
            "Authorization": f"Bearer {self.api_key}",
            "Content-Type": "application/json"
        }

    @retry_with_exponential_backoff()
    def _make_request(self, endpoint, payload):
        url = f"{self.base_url}/{endpoint}"
        response = requests.post(url, headers=self.headers, json=payload)
        response.raise_for_status() # Raise HTTPError for bad responses (4xx or 5xx)
        return response

    def _normalize_chat_response(self, response_json):
        """Normalizes the chat completion response."""
        choice = response_json["choices"][0]
        message_content = choice["message"]["content"]
        usage = response_json["usage"]
        model = response_json["model"]
        return {
            "text": message_content,
            "usage": {
                "input_tokens": usage.get("prompt_tokens"),
                "output_tokens": usage.get("completion_tokens")
            },
            "model": model
        }

    def _normalize_generate_response(self, response_json):
        """Normalizes the text generation response (similar to chat for Groq)."""
        return self._normalize_chat_response(response_json)

    def _normalize_embed_response(self, response_json):
        """Normalizes the embedding response."""
        # Groq does not directly offer an embedding endpoint via OpenAI-compatible API.
        # This is a placeholder or would require a different service.
        # For demonstration, we'll return a mock or raise an error.
        raise NotImplementedError("Groq does not currently provide an embedding endpoint via the OpenAI-compatible API.")
        # Example if it did:
        # embedding = response_json["data"][0]["embedding"]
        # usage = response_json["usage"]
        # model = response_json["model"]
        # return {
        #     "embedding": embedding,
        #     "usage": {
        #         "prompt_tokens": usage.get("prompt_tokens"),
        #         "total_tokens": usage.get("total_tokens")
        #     },
        #     "model": model
        # }

    def chat(self, messages, opts=None):
        """
        Sends a chat completion request to Groq.
        :param messages: List of message objects, e.g., [{"role": "user", "content": "Hello"}]
        :param opts: Dictionary of optional parameters (e.g., model, temperature, max_tokens)
        :return: Normalized response dictionary { text, usage: { input_tokens, output_tokens }, model }
        """
        opts = opts or {}
        payload = {
            "messages": messages,
            "model": opts.get("model", "llama3-8b-8192"), # Default Groq model
            **opts
        }
        # Hook for metrics: Start latency timer
        response = self._make_request("chat/completions", payload)
        # Hook for metrics: End latency timer, record tokens
        return self._normalize_chat_response(response.json())

    def generate(self, prompt, opts=None):
        """
        Sends a text generation request to Groq (uses chat completion internally).
        :param prompt: The prompt string.
        :param opts: Dictionary of optional parameters.
        :return: Normalized response dictionary { text, usage: { input_tokens, output_tokens }, model }
        """
        messages = [{"role": "user", "content": prompt}]
        return self.chat(messages, opts)

    def embed(self, texts, opts=None):
        """
        Sends an embedding request. Groq does not support this via OpenAI-compatible API.
        :param texts: List of strings to embed.
        :param opts: Dictionary of optional parameters.
        :return: Normalized response dictionary { embedding, usage, model }
        """
        # Hook for metrics: Start latency timer
        # Groq does not have a direct embedding endpoint.
        # This call will raise NotImplementedError as defined in _normalize_embed_response
        # If a different embedding provider is used, this would be the place to call it.
        # Hook for metrics: End latency timer, record tokens
        return self._normalize_embed_response(None) # Pass None as response_json for now

# Unit test stub
if __name__ == "__main__":
    # Mock requests for testing
    class MockResponse:
        def __init__(self, json_data, status_code=200):
            self._json_data = json_data
            self.status_code = status_code
            self.headers = {}

        def json(self):
            return self._json_data

        def raise_for_status(self):
            if self.status_code >= 400:
                raise requests.exceptions.HTTPError(f"HTTP Error: {self.status_code}", response=self)

    def mock_post(*args, **kwargs):
        url = args[0]
        payload = kwargs.get('json', {})
        if "chat/completions" in url:
            if "error_test" in payload.get("messages", [{}])[0].get("content", ""):
                return MockResponse({"error": "Rate limit hit"}, 429)
            if "server_error" in payload.get("messages", [{}])[0].get("content", ""):
                return MockResponse({"error": "Internal Server Error"}, 500)
            return MockResponse({
                "id": "chatcmpl-xxxxxxxxxxxxxxxxx",
                "object": "chat.completion",
                "created": 1700000000,
                "model": payload.get("model", "llama3-8b-8192"),
                "choices": [
                    {
                        "index": 0,
                        "message": {
                            "role": "assistant",
                            "content": "This is a test response."
                        },
                        "logprobs": None,
                        "finish_reason": "stop"
                    }
                ],
                "usage": {
                    "prompt_tokens": 10,
                    "completion_tokens": 8,
                    "total_tokens": 18
                }
            })
        raise ValueError(f"Unknown URL: {url}")

    # Temporarily set environment variable for testing
    os.environ["GROQ_API_KEY"] = "test_api_key"

    try:
        # Replace requests.post with our mock
        original_post = requests.post
        requests.post = mock_post

        provider = GroqProvider()

        print("--- Testing chat function ---")
        chat_messages = [{"role": "user", "content": "Hello, Groq!"}]
        response = provider.chat(chat_messages, opts={"model": "llama3-70b-8192"})
        print(f"Chat Response: {response}")
        assert isinstance(response, dict)
        assert "text" in response
        assert "usage" in response
        assert "model" in response
        assert response["text"] == "This is a test response."
        assert response["model"] == "llama3-70b-8192"
        print("Chat test passed!")

        print("\n--- Testing generate function ---")
        generate_prompt = "Write a short story about a cat."
        response = provider.generate(generate_prompt)
        print(f"Generate Response: {response}")
        assert isinstance(response, dict)
        assert "text" in response
        assert "usage" in response
        assert "model" in response
        assert response["text"] == "This is a test response."
        print("Generate test passed!")

        print("\n--- Testing embedding (expected NotImplementedError) ---")
        try:
            provider.embed(["text to embed"])
            print("Embedding test FAILED: Expected NotImplementedError.")
        except NotImplementedError as e:
            print(f"Embedding test PASSED: {e}")

        print("\n--- Testing retry mechanism (429) ---")
        try:
            chat_messages_error = [{"role": "user", "content": "error_test"}]
            # This will trigger the 429 and retry logic
            requests.post = lambda *a, **kw: MockResponse({"error": "Rate limit hit"}, 429)
            provider.chat(chat_messages_error)
        except APIError as e:
            print(f"Retry test (429) PASSED: {e.status_code}")
        finally:
            requests.post = mock_post # Reset mock

        print("\n--- Testing retry mechanism (500) ---")
        try:
            chat_messages_server_error = [{"role": "user", "content": "server_error"}]
            # This will trigger the 500 and retry logic
            requests.post = lambda *a, **kw: MockResponse({"error": "Internal Server Error"}, 500)
            provider.chat(chat_messages_server_error)
        except APIError as e:
            print(f"Retry test (500) PASSED: {e.status_code}")
        finally:
            requests.post = mock_post # Reset mock

    except ValueError as e:
        print(f"Configuration Error: {e}")
    except AssertionError as e:
        print(f"Assertion Error: {e}")
    except Exception as e:
        print(f"An unexpected error occurred during testing: {e}")
    finally:
        # Clean up environment variable and mock
        del os.environ["GROQ_API_KEY"]
        requests.post = original_post
