from flask import Flask, request, jsonify
from flask_cors import CORS
from openai import OpenAI
from youtube_transcript_api import (
    YouTubeTranscriptApi,
    TranscriptsDisabled,
    NoTranscriptFound
)
from urllib.parse import urlparse, parse_qs
from dotenv import load_dotenv
import fitz
import os
import re
import traceback

# ==============================
# Load Environment
# ==============================
load_dotenv()

api_key = os.getenv("OPENAI_API_KEY")
if not api_key:
    raise ValueError("OPENAI_API_KEY not found in environment variables.")

client = OpenAI(api_key=api_key)

app = Flask(__name__)
CORS(app, origins="http://localhost:3000")

# ==============================
# OpenAI Summary Function
# ==============================
def get_summary(prompt):
    try:
        response = client.chat.completions.create(
            model="gpt-4o-mini",
            messages=[
                {
                    "role": "system",
                    "content": "You are a precise assistant that summarizes content clearly and concisely."
                },
                {"role": "user", "content": prompt}
            ],
            max_tokens=300
        )

        return response.choices[0].message.content

    except Exception as e:
        raise RuntimeError(f"OpenAI Error: {str(e)}")


# ==============================
# Extract YouTube Video ID
# ==============================
def extract_video_id(url):
    parsed = urlparse(url)

    if "youtu.be" in parsed.netloc:
        return parsed.path.lstrip("/")

    if "youtube.com" in parsed.netloc:
        if parsed.path == "/watch":
            return parse_qs(parsed.query).get("v", [None])[0]

        match = re.search(r"/(shorts|embed)/([^/?]+)", parsed.path)
        if match:
            return match.group(2)

    return None


# ==============================
# TEXT SUMMARY
# ==============================
@app.route('/summarize/text', methods=['POST'])
def summarize_text():
    data = request.get_json()

    if not data or 'text' not in data:
        return jsonify({"error": "No text provided"}), 400

    text = data['text'].strip()
    if not text:
        return jsonify({"error": "Empty text provided"}), 400

    try:
        # Prevent extremely large inputs
        text = text[:12000]

        prompt = f"Summarize the following text:\n{text}"
        summary = get_summary(prompt)

        return jsonify({'summary': summary})

    except Exception as e:
        traceback.print_exc()
        return jsonify({"error": str(e)}), 500


# ==============================
# PDF SUMMARY
# ==============================
@app.route('/summarize/pdf', methods=['POST'])
def summarize_pdf():

    if 'file' not in request.files:
        return jsonify({"error": "No file uploaded"}), 400

    file = request.files['file']

    try:
        doc = fitz.open(stream=file.read(), filetype="pdf")

        text = ""
        for page in doc:
            text += page.get_text()

        if not text.strip():
            return jsonify({"error": "PDF contains no extractable text"}), 400

        text = text[:12000]  # Limit size

        prompt = f"Summarize the following PDF content:\n{text}"
        summary = get_summary(prompt)

        return jsonify({'summary': summary})

    except Exception as e:
        traceback.print_exc()
        return jsonify({"error": f"PDF processing failed: {str(e)}"}), 500


# ==============================
# YOUTUBE SUMMARY
# ==============================
@app.route('/summarize/youtube', methods=['POST'])
def summarize_youtube():

    data = request.get_json()

    if not data or 'url' not in data:
        return jsonify({"error": "No URL provided"}), 400

    url = data['url'].strip()
    video_id = extract_video_id(url)

    if not video_id:
        return jsonify({"error": "Invalid YouTube URL format"}), 400

    try:
        # NEW API SYNTAX
        transcript = YouTubeTranscriptApi().fetch(video_id)

        text = " ".join([snippet.text for snippet in transcript])

        if not text.strip():
            return jsonify({"error": "Transcript is empty"}), 400

        # Prevent OpenAI token overflow
        text = text[:12000]

        prompt = f"Summarize this YouTube video transcript:\n{text}"
        summary = get_summary(prompt)

        return jsonify({'summary': summary})

    except Exception as e:
        import traceback
        traceback.print_exc()
        return jsonify({"error": f"YouTube processing failed: {str(e)}"}), 500

    data = request.get_json()

    if not data or 'url' not in data:
        return jsonify({"error": "No URL provided"}), 400

    url = data['url'].strip()
    video_id = extract_video_id(url)

    if not video_id:
        return jsonify({"error": "Invalid YouTube URL format"}), 400

    try:
        # Force English transcript (most stable)
        transcript = YouTubeTranscriptApi().fetch(video_id)

        text = " ".join([t['text'] for t in transcript])

        if not text.strip():
            return jsonify({"error": "Transcript is empty"}), 400

        # Limit transcript length to prevent token overflow
        text = text[:12000]

        prompt = f"Summarize this YouTube video transcript:\n{text}"
        summary = get_summary(prompt)

        return jsonify({'summary': summary})

    except TranscriptsDisabled:
        return jsonify({"error": "Transcripts are disabled for this video"}), 400

    except NoTranscriptFound:
        return jsonify({"error": "No English transcript available"}), 400

    except Exception as e:
        traceback.print_exc()
        return jsonify({"error": f"YouTube processing failed: {str(e)}"}), 500


# ==============================
# RUN SERVER
# ==============================
if __name__ == '__main__':
    app.run(debug=True)