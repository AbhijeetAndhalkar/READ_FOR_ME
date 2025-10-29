# AI Novel Listener - Operational Guide

This guide provides instructions on how to set up, run, and deploy the AI Novel Listener project.

## Project Structure

The project has the following key files and directories:

```
.
├── app.py              # Flask backend application
├── requirements.txt    # Python dependencies for the backend
├── vercel.json         # Vercel deployment configuration
├── run.bat             # Windows batch script to run the project locally
├── venv/               # Python virtual environment
│   └── index.html      # Frontend HTML file
└── venv/.gitignore     # Git ignore file for the virtual environment
```

## Local Setup and Running

Follow these steps to run the project on your local machine:

### 1. Activate Virtual Environment

First, activate the Python virtual environment.

```bash
.\venv\Scripts\activate
```

### 2. Install Dependencies

Install the required Python packages using pip:

```bash
pip install -r requirements.txt
```

### 3. Run the Project

You can use the provided `run.bat` script to start both the Flask backend and open the frontend in your browser.

```bash
.\run.bat
```

Alternatively, you can run them separately:

**Run Backend (Flask API):**

```bash
python app.py
```

**Open Frontend:**

Open the `venv/index.html` file in your web browser.

## Vercel Deployment

This project is configured for serverless deployment on Vercel, hosting both the static frontend and the Python API.

### 1. Project Structure for Vercel

Ensure your project structure matches the following for Vercel to correctly identify and deploy your application:

```
.
├── requirements.txt
├── vercel.json
├── venv/
│   └── index.html
└── app.py
```

### 2. Configuration Files

-   **`requirements.txt`**: Lists all Python dependencies for the serverless function.
    ```
    Flask
    requests
    beautifulsoup4
    python-readability
    flask-cors
    ```

-   **`vercel.json`**: Configures Vercel to use the Python runtime for `app.py` and routes traffic accordingly.
    ```json
    {
      "version": 2,
      "builds": [
        {
          "src": "app.py",
          "use": "@vercel/python"
        }
      ],
      "routes": [
        {
          "src": "/api/(.*)",
          "dest": "/app.py"
        },
        {
          "src": "/(.*)",
          "dest": "/venv/index.html"
        }
      ]
    }
    ```

### 3. Frontend URL Update

Before deploying, update the `BACKEND_URL` variable in `venv/index.html` to point to your deployed Vercel domain. Replace `YOUR_VERCEL_DOMAIN` with your actual Vercel domain.

```javascript
const BACKEND_URL = 'YOUR_VERCEL_DOMAIN/api';
```

### 4. Deployment Steps

1.  **Install Vercel CLI:** If you haven't already, install the Vercel CLI globally:
    ```bash
    npm install -g vercel
    ```
2.  **Login to Vercel:**
    ```bash
    vercel login
    ```
3.  **Deploy:** Navigate to your project's root directory in the terminal and run the deploy command:
    ```bash
    vercel
    ```
    Follow the prompts to link your project and deploy. Vercel will automatically detect the `vercel.json` configuration and deploy your Flask API as a serverless function and `venv/index.html` as a static asset.
