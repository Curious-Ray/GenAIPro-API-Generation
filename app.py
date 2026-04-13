"""
GenAIPro Video Generator — Web UI

A Flask web app for generating videos/images via the GenAIPro Veo V2 API.
Upload start/end frames, enter prompts, choose modes — generated files
are downloaded to the local ./output directory automatically.
"""

import os
import time
import threading
from pathlib import Path

from dotenv import load_dotenv
from flask import Flask, render_template, request, jsonify, send_from_directory

from genaipro_client import (
    GenAIProClient,
    VIDEO_LANDSCAPE,
    VIDEO_PORTRAIT,
    IMAGE_LANDSCAPE,
    IMAGE_PORTRAIT,
)

load_dotenv()

app = Flask(__name__)

OUTPUT_DIR = Path(__file__).parent / "output"
UPLOAD_DIR = Path(__file__).parent / "uploads"
OUTPUT_DIR.mkdir(exist_ok=True)
UPLOAD_DIR.mkdir(exist_ok=True)

# In-memory state
tasks: dict[str, dict] = {}  # task_id -> {status, prompt, mode, file_urls, error}
_runtime_token: str | None = None  # token set via the UI (overrides .env)


def get_client() -> GenAIProClient:
    token = _runtime_token or os.environ.get("GENAIPRO_API_TOKEN", "")
    if not token:
        raise RuntimeError("No API key configured. Set it in the UI or in .env")
    return GenAIProClient(token)


def _save_upload(file) -> Path:
    """Save an uploaded file and return its path."""
    dest = UPLOAD_DIR / file.filename
    file.save(dest)
    return dest


def _guess_ext(url: str, mode: str) -> str:
    lower = url.lower()
    if ".mp4" in lower:
        return ".mp4"
    if ".png" in lower:
        return ".png"
    if ".jpg" in lower or ".jpeg" in lower:
        return ".jpg"
    if ".webp" in lower:
        return ".webp"
    return ".mp4" if "video" in mode else ".png"


def _poll_and_download(client: GenAIProClient, task_id: str, mode: str):
    """Background thread: poll task until done, then download files to output/."""
    try:
        result = client.poll_until_done(task_id, interval=5.0, timeout=600.0)
        tasks[task_id]["status"] = result.status
        tasks[task_id]["error"] = result.error
        tasks[task_id]["completed_at"] = time.time()

        if result.status == "completed" and result.file_urls:
            filenames = []
            for i, url in enumerate(result.file_urls):
                ext = _guess_ext(url, mode)
                filename = f"{mode}_{task_id[:8]}_{i}{ext}"
                dest = OUTPUT_DIR / filename
                client.download_file(url, dest)
                filenames.append(filename)
            tasks[task_id]["file_urls"] = filenames
    except Exception as e:
        tasks[task_id]["status"] = "failed"
        tasks[task_id]["error"] = str(e)
        tasks[task_id]["completed_at"] = time.time()


def _init_task(task_id: str, prompt: str, mode: str):
    """Create a task entry with timing metadata."""
    tasks[task_id] = {
        "status": "processing",
        "prompt": prompt,
        "mode": mode,
        "file_urls": [],
        "error": None,
        "submitted_at": time.time(),
        "completed_at": None,
    }


# ── Routes ───────────────────────────────────────────────────────────

@app.route("/")
def index():
    return render_template("index.html")


@app.route("/api/token", methods=["GET"])
def api_token_status():
    """Check whether an API token is currently configured (does not reveal the token)."""
    token = _runtime_token or os.environ.get("GENAIPRO_API_TOKEN", "")
    has_token = bool(token and token != "your_api_token_here")
    source = "ui" if _runtime_token else ("env" if has_token else "none")
    masked = f"...{token[-6:]}" if has_token and len(token) > 6 else ""
    return jsonify({"has_token": has_token, "source": source, "masked": masked})


@app.route("/api/token", methods=["POST"])
def api_token_set():
    """Set or update the API token at runtime (persists for this server session)."""
    global _runtime_token
    data = request.get_json()
    if not data or not data.get("token"):
        return jsonify({"error": "Provide {\"token\": \"...\"}"}), 400
    _runtime_token = data["token"].strip()
    return jsonify({"ok": True, "masked": f"...{_runtime_token[-6:]}"})


@app.route("/api/token", methods=["DELETE"])
def api_token_clear():
    """Clear the runtime token (falls back to .env)."""
    global _runtime_token
    _runtime_token = None
    return jsonify({"ok": True, "message": "Runtime token cleared. Using .env if available."})


@app.route("/api/credits")
def api_credits():
    try:
        client = get_client()
        credits = client.get_credits()
        return jsonify(credits)
    except Exception as e:
        return jsonify({"error": str(e)}), 500


@app.route("/api/generate", methods=["POST"])
def api_generate():
    """
    Accepts generation requests. Supports all 4 modes.
    For modes with images, use multipart/form-data.
    """
    try:
        client = get_client()
    except Exception as e:
        return jsonify({"error": str(e)}), 500

    mode = request.form.get("mode", "text-to-video")
    prompt = request.form.get("prompt", "")
    aspect_ratio = request.form.get("aspect_ratio", VIDEO_LANDSCAPE)
    number_of_videos = int(request.form.get("number_of_videos", "1"))

    if not prompt:
        return jsonify({"error": "Prompt is required"}), 400

    submitted_tasks = []

    try:
        if mode == "text-to-video":
            histories = client.text_to_video(
                prompt=prompt,
                aspect_ratio=aspect_ratio,
                number_of_videos=number_of_videos,
            )
            for h in histories:
                tid = h["id"]
                _init_task(tid, prompt, mode)
                submitted_tasks.append(tid)
                threading.Thread(target=_poll_and_download, args=(client, tid, mode), daemon=True).start()

        elif mode == "frames-to-video":
            start_file = request.files.get("start_image")
            end_file = request.files.get("end_image")

            if not start_file:
                return jsonify({"error": "Start image is required for frames-to-video"}), 400

            start_path = _save_upload(start_file)
            end_path = _save_upload(end_file) if end_file else None

            histories = client.frames_to_video(
                prompt=prompt,
                start_image=start_path,
                end_image=end_path,
                aspect_ratio=aspect_ratio,
                number_of_videos=number_of_videos,
            )
            for h in histories:
                tid = h["id"]
                _init_task(tid, prompt, mode)
                submitted_tasks.append(tid)
                threading.Thread(target=_poll_and_download, args=(client, tid, mode), daemon=True).start()

        elif mode == "ingredients-to-video":
            ref_files = request.files.getlist("reference_images")
            if not ref_files or len(ref_files) < 1:
                return jsonify({"error": "At least 1 reference image required"}), 400
            if len(ref_files) > 3:
                return jsonify({"error": "Maximum 3 reference images allowed"}), 400

            ref_paths = [_save_upload(f) for f in ref_files]

            histories = client.ingredients_to_video(
                prompt=prompt,
                reference_images=ref_paths,
                number_of_videos=number_of_videos,
            )
            for h in histories:
                tid = h["id"]
                _init_task(tid, prompt, mode)
                submitted_tasks.append(tid)
                threading.Thread(target=_poll_and_download, args=(client, tid, mode), daemon=True).start()

        elif mode == "create-image":
            number_of_images = int(request.form.get("number_of_images", "1"))
            ref_files = request.files.getlist("reference_images")
            ref_paths = [_save_upload(f) for f in ref_files] if ref_files else None

            result = client.create_image(
                prompt=prompt,
                aspect_ratio=aspect_ratio,
                number_of_images=number_of_images,
                reference_images=ref_paths,
            )
            tid = result["id"]
            tasks[tid] = {"status": "processing", "prompt": prompt, "mode": mode, "file_urls": [], "error": None}
            submitted_tasks.append(tid)
            threading.Thread(target=_poll_and_download, args=(client, tid, mode), daemon=True).start()

        else:
            return jsonify({"error": f"Unknown mode: {mode}"}), 400

    except Exception as e:
        return jsonify({"error": str(e)}), 500

    return jsonify({"tasks": submitted_tasks, "message": f"{len(submitted_tasks)} task(s) submitted. Polling and downloading in background."})


@app.route("/api/generate/batch", methods=["POST"])
def api_generate_batch():
    """
    Submit multiple prompts at once for the same mode/settings.
    Expects JSON body: { prompts: [...], mode, aspect_ratio, number_of_videos }
    For modes needing images, use the single /api/generate endpoint per prompt.
    """
    try:
        client = get_client()
    except Exception as e:
        return jsonify({"error": str(e)}), 500

    data = request.get_json()
    if not data or "prompts" not in data:
        return jsonify({"error": "JSON body with 'prompts' array required"}), 400

    prompts = data["prompts"]
    mode = data.get("mode", "text-to-video")
    aspect_ratio = data.get("aspect_ratio", VIDEO_LANDSCAPE)
    number_of_videos = data.get("number_of_videos", 1)

    if mode not in ("text-to-video",):
        return jsonify({"error": "Batch mode only supports text-to-video. For image-based modes, submit individually."}), 400

    submitted = []
    errors = []

    for prompt in prompts:
        try:
            histories = client.text_to_video(
                prompt=prompt,
                aspect_ratio=aspect_ratio,
                number_of_videos=number_of_videos,
            )
            for h in histories:
                tid = h["id"]
                _init_task(tid, prompt, mode)
                submitted.append({"id": tid, "prompt": prompt})
                threading.Thread(target=_poll_and_download, args=(client, tid, mode), daemon=True).start()
        except Exception as e:
            errors.append({"prompt": prompt, "error": str(e)})

    return jsonify({
        "submitted": submitted,
        "errors": errors,
        "message": f"{len(submitted)} task(s) submitted, {len(errors)} failed.",
    })


@app.route("/api/tasks")
def api_tasks():
    """Get all tracked tasks and their statuses."""
    return jsonify(tasks)


@app.route("/api/tasks/<task_id>")
def api_task(task_id):
    """Get a single task's status."""
    if task_id in tasks:
        return jsonify(tasks[task_id])
    return jsonify({"error": "Task not found"}), 404


@app.route("/api/history")
def api_history():
    """Get generation history from the API."""
    try:
        client = get_client()
        page = request.args.get("page", 1, type=int)
        page_size = request.args.get("page_size", 20, type=int)
        return jsonify(client.get_histories(page=page, page_size=page_size))
    except Exception as e:
        return jsonify({"error": str(e)}), 500


@app.route("/api/output/<path:filename>")
def serve_output(filename):
    """Serve a generated file from the output directory for browser download."""
    return send_from_directory(OUTPUT_DIR, filename, as_attachment=True)


if __name__ == "__main__":
    print(f"Output directory: {OUTPUT_DIR.resolve()}")
    print(f"Upload directory: {UPLOAD_DIR.resolve()}")
    app.run(debug=True, port=5000)
