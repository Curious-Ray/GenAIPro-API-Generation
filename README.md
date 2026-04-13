# GenAIPro Video & Image Studio

A Python toolkit for generating AI videos and images via the [GenAIPro](https://genaipro.vn) Veo V2 API. Includes a Flask web UI and a CLI for batch generation.

## Features

- **Text-to-Video** — generate videos from text prompts
- **Frames-to-Video** — animate between start/end frame images
- **Ingredients-to-Video** — generate videos from 1–3 reference images
- **Create Image** — generate AI images with optional reference images
- **Web UI** — browser-based studio with real-time task tracking and file downloads
- **CLI** — interactive and batch (JSON config) modes
- **API Client** — reusable Python client for all Veo V2 endpoints

## Prerequisites

- Python 3.10+
- A GenAIPro API token ([genaipro.vn](https://genaipro.vn))

## Installation

```bash
pip install -r requirements.txt
```

## Configuration

Set your API token via environment variable or a `.env` file:

```bash
# .env
GENAIPRO_API_TOKEN=your_api_token_here
```

## Usage

### Web UI

```bash
python app.py
```

Open [http://localhost:5000](http://localhost:5000) in your browser. You can also set or update your API token directly from the UI.

### CLI — Interactive

```bash
python generate_videos.py
```

Follow the prompts to choose a generation mode, enter prompts, and configure options.

### CLI — Batch

```bash
python generate_videos.py --config batch.json
```

Example `batch.json`:

```json
{
  "jobs": [
    {
      "mode": "text-to-video",
      "prompt": "A drone flying over mountains at sunset",
      "aspect_ratio": "VIDEO_ASPECT_RATIO_LANDSCAPE",
      "number_of_videos": 2
    },
    {
      "mode": "create-image",
      "prompt": "A futuristic city at night",
      "aspect_ratio": "IMAGE_ASPECT_RATIO_LANDSCAPE",
      "number_of_images": 4
    }
  ]
}
```

### CLI — Utilities

```bash
python generate_videos.py --credits          # check remaining Veo credits
python generate_videos.py --history          # view recent generation history
python generate_videos.py --poll TASK_ID     # poll a specific task until done
```

## Project Structure

```
.
├── app.py                 # Flask web UI server
├── genaipro_client.py     # Reusable API client library
├── generate_videos.py     # CLI tool (interactive & batch)
├── requirements.txt       # Python dependencies
├── templates/
│   └── index.html         # Web UI frontend
└── API documentation/     # OpenAPI specs
    ├── api-1.json
    └── api-1.yaml
```

## API Endpoints (Web UI)

| Method   | Path                     | Description                          |
|----------|--------------------------|--------------------------------------|
| `GET`    | `/`                      | Web UI                               |
| `GET`    | `/api/token`             | Check if an API token is configured  |
| `POST`   | `/api/token`             | Set API token at runtime             |
| `DELETE` | `/api/token`             | Clear runtime token                  |
| `GET`    | `/api/credits`           | Get Veo credit quota and usage       |
| `POST`   | `/api/generate`          | Submit a generation task             |
| `POST`   | `/api/generate/batch`    | Submit multiple text-to-video tasks  |
| `GET`    | `/api/tasks`             | List all tracked tasks               |
| `GET`    | `/api/tasks/<task_id>`   | Get a single task's status           |
| `GET`    | `/api/history`           | Get generation history from the API  |
| `GET`    | `/api/output/<filename>` | Download a generated file            |

## License

This project is provided as-is for personal use.
