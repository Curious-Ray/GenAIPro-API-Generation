#!/usr/bin/env python3
"""
GenAIPro Video Generator — CLI tool for batch video generation via Veo V2.

Supports all generation modes:
  1. Text-to-Video         — prompt only
  2. Frames-to-Video       — start frame + optional end frame + prompt
  3. Ingredients-to-Video   — 1-3 reference images + prompt
  4. Create Image           — prompt + optional reference images

Features:
  - Multiple prompts in one run (batch)
  - Start & end frame images per prompt
  - Automatic polling until completion
  - Auto-download of generated files

Usage:
  python generate_videos.py                       # interactive mode
  python generate_videos.py --config batch.json   # batch mode from JSON file
  python generate_videos.py --credits             # check remaining credits

Environment:
  Set GENAIPRO_API_TOKEN or pass --token.
"""

import argparse
import json
import os
import sys
from pathlib import Path

from genaipro_client import (
    GenAIProClient,
    VIDEO_LANDSCAPE,
    VIDEO_PORTRAIT,
    IMAGE_LANDSCAPE,
    IMAGE_PORTRAIT,
)

# ── Constants ────────────────────────────────────────────────────────

MODES = {
    "1": "text-to-video",
    "2": "frames-to-video",
    "3": "ingredients-to-video",
    "4": "create-image",
}

ASPECT_RATIOS_VIDEO = {
    "1": ("Landscape", VIDEO_LANDSCAPE),
    "2": ("Portrait", VIDEO_PORTRAIT),
}

ASPECT_RATIOS_IMAGE = {
    "1": ("Landscape", IMAGE_LANDSCAPE),
    "2": ("Portrait", IMAGE_PORTRAIT),
}


# ── Interactive helpers ──────────────────────────────────────────────

def prompt_choice(label: str, options: dict[str, str | tuple]) -> str:
    """Prompt user to pick from numbered options. Returns the key."""
    print(f"\n{label}")
    for key, val in options.items():
        display = val[0] if isinstance(val, tuple) else val
        print(f"  [{key}] {display}")
    while True:
        choice = input("  > ").strip()
        if choice in options:
            return choice
        print(f"  Invalid choice. Pick one of: {', '.join(options)}")


def prompt_int(label: str, min_val: int, max_val: int, default: int) -> int:
    raw = input(f"{label} [{default}]: ").strip()
    if not raw:
        return default
    val = int(raw)
    if not min_val <= val <= max_val:
        raise ValueError(f"Must be between {min_val} and {max_val}")
    return val


def prompt_file(label: str, required: bool = True) -> str | None:
    """Prompt for a file path. Returns None if optional and skipped."""
    while True:
        raw = input(f"{label}: ").strip().strip('"').strip("'")
        if not raw and not required:
            return None
        if raw and Path(raw).exists():
            return raw
        if not raw:
            print("  This field is required.")
        else:
            print(f"  File not found: {raw}")


def prompt_files(label: str, min_count: int, max_count: int) -> list[str]:
    """Prompt for multiple file paths."""
    print(f"{label} (enter paths one per line, blank line to finish)")
    paths = []
    while len(paths) < max_count:
        raw = input(f"  [{len(paths)+1}/{max_count}] ").strip().strip('"').strip("'")
        if not raw:
            if len(paths) >= min_count:
                break
            print(f"  Need at least {min_count} file(s).")
            continue
        if Path(raw).exists():
            paths.append(raw)
        else:
            print(f"  File not found: {raw}")
    return paths


# ── Interactive mode ─────────────────────────────────────────────────

def interactive_mode(client: GenAIProClient, output_dir: Path):
    """Run the interactive prompt-based generation flow."""

    mode_key = prompt_choice("Choose generation mode:", {
        "1": "Text-to-Video — generate video from a text prompt",
        "2": "Frames-to-Video — animate between start/end frame images",
        "3": "Ingredients-to-Video — generate video from reference images",
        "4": "Create Image — generate AI images from a text prompt",
    })
    mode = MODES[mode_key]

    # Collect prompts (batch support)
    print("\nEnter your prompt(s). Type each prompt and press Enter.")
    print("Enter a blank line when done.")
    prompts = []
    while True:
        p = input(f"  Prompt {len(prompts)+1}: ").strip()
        if not p:
            if prompts:
                break
            print("  Enter at least one prompt.")
            continue
        prompts.append(p)

    # Mode-specific config
    jobs = []

    if mode == "text-to-video":
        ar_key = prompt_choice("Aspect ratio:", ASPECT_RATIOS_VIDEO)
        aspect_ratio = ASPECT_RATIOS_VIDEO[ar_key][1]
        num_videos = prompt_int("Number of videos per prompt (1-4)", 1, 4, 1)

        for prompt in prompts:
            jobs.append({
                "mode": mode,
                "prompt": prompt,
                "aspect_ratio": aspect_ratio,
                "number_of_videos": num_videos,
            })

    elif mode == "frames-to-video":
        ar_key = prompt_choice("Aspect ratio:", ASPECT_RATIOS_VIDEO)
        aspect_ratio = ASPECT_RATIOS_VIDEO[ar_key][1]
        num_videos = prompt_int("Number of videos per prompt (1-4)", 1, 4, 1)

        for i, prompt in enumerate(prompts):
            print(f"\n--- Prompt {i+1}: \"{prompt}\" ---")
            start = prompt_file("  Start frame image (required)")
            end = prompt_file("  End frame image (optional, press Enter to skip)", required=False)
            jobs.append({
                "mode": mode,
                "prompt": prompt,
                "aspect_ratio": aspect_ratio,
                "number_of_videos": num_videos,
                "start_image": start,
                "end_image": end,
            })

    elif mode == "ingredients-to-video":
        num_videos = prompt_int("Number of videos per prompt (1-4)", 1, 4, 1)

        for i, prompt in enumerate(prompts):
            print(f"\n--- Prompt {i+1}: \"{prompt}\" ---")
            refs = prompt_files("  Reference images (1-3)", 1, 3)
            jobs.append({
                "mode": mode,
                "prompt": prompt,
                "number_of_videos": num_videos,
                "reference_images": refs,
            })

    elif mode == "create-image":
        ar_key = prompt_choice("Aspect ratio:", ASPECT_RATIOS_IMAGE)
        aspect_ratio = ASPECT_RATIOS_IMAGE[ar_key][1]
        num_images = prompt_int("Number of images per prompt (1-4)", 1, 4, 1)
        use_refs = input("Include reference images? (y/N): ").strip().lower() == "y"

        for i, prompt in enumerate(prompts):
            job = {
                "mode": mode,
                "prompt": prompt,
                "aspect_ratio": aspect_ratio,
                "number_of_images": num_images,
            }
            if use_refs:
                print(f"\n--- Prompt {i+1}: \"{prompt}\" ---")
                refs = prompt_files("  Reference images (0-5)", 0, 5)
                if refs:
                    job["reference_images"] = refs
            jobs.append(job)

    run_jobs(client, jobs, output_dir)


# ── Batch mode (JSON config) ────────────────────────────────────────

def batch_mode(client: GenAIProClient, config_path: str, output_dir: Path):
    """
    Run jobs from a JSON config file.

    Expected format:
    {
      "jobs": [
        {
          "mode": "text-to-video",
          "prompt": "A drone flying over mountains",
          "aspect_ratio": "VIDEO_ASPECT_RATIO_LANDSCAPE",
          "number_of_videos": 2
        },
        {
          "mode": "frames-to-video",
          "prompt": "Animate this scene with gentle motion",
          "start_image": "./frames/start.jpg",
          "end_image": "./frames/end.jpg",
          "aspect_ratio": "VIDEO_ASPECT_RATIO_PORTRAIT",
          "number_of_videos": 1
        },
        {
          "mode": "ingredients-to-video",
          "prompt": "Create a video featuring these products",
          "reference_images": ["./refs/product1.jpg", "./refs/product2.jpg"],
          "number_of_videos": 1
        },
        {
          "mode": "create-image",
          "prompt": "A futuristic city at night",
          "aspect_ratio": "IMAGE_ASPECT_RATIO_LANDSCAPE",
          "number_of_images": 4,
          "reference_images": ["./refs/style.jpg"]
        }
      ]
    }
    """
    with open(config_path) as f:
        config = json.load(f)

    jobs = config["jobs"]
    print(f"Loaded {len(jobs)} job(s) from {config_path}")
    run_jobs(client, jobs, output_dir)


# ── Job execution engine ────────────────────────────────────────────

def run_jobs(client: GenAIProClient, jobs: list[dict], output_dir: Path):
    """Submit all jobs, collect task IDs, poll until done, download results."""

    # Phase 1: Submit all jobs
    all_tasks = []  # list of (task_id, prompt, mode)
    print(f"\n{'='*60}")
    print(f"Submitting {len(jobs)} job(s)...")
    print(f"{'='*60}")

    for i, job in enumerate(jobs):
        mode = job["mode"]
        prompt = job["prompt"]
        print(f"\n[{i+1}/{len(jobs)}] {mode}: \"{prompt[:60]}{'...' if len(prompt)>60 else ''}\"")

        try:
            if mode == "text-to-video":
                histories = client.text_to_video(
                    prompt=prompt,
                    aspect_ratio=job.get("aspect_ratio", VIDEO_LANDSCAPE),
                    number_of_videos=job.get("number_of_videos", 1),
                )
                for h in histories:
                    all_tasks.append((h["id"], prompt, mode))
                    print(f"  -> Task {h['id']} submitted")

            elif mode == "frames-to-video":
                histories = client.frames_to_video(
                    prompt=prompt,
                    start_image=job["start_image"],
                    end_image=job.get("end_image"),
                    aspect_ratio=job.get("aspect_ratio", VIDEO_LANDSCAPE),
                    number_of_videos=job.get("number_of_videos", 1),
                )
                for h in histories:
                    all_tasks.append((h["id"], prompt, mode))
                    print(f"  -> Task {h['id']} submitted")

            elif mode == "ingredients-to-video":
                histories = client.ingredients_to_video(
                    prompt=prompt,
                    reference_images=job["reference_images"],
                    number_of_videos=job.get("number_of_videos", 1),
                )
                for h in histories:
                    all_tasks.append((h["id"], prompt, mode))
                    print(f"  -> Task {h['id']} submitted")

            elif mode == "create-image":
                result = client.create_image(
                    prompt=prompt,
                    aspect_ratio=job.get("aspect_ratio", IMAGE_LANDSCAPE),
                    number_of_images=job.get("number_of_images", 1),
                    reference_images=job.get("reference_images"),
                )
                task_id = result["id"]
                all_tasks.append((task_id, prompt, mode))
                print(f"  -> Task {task_id} submitted")

            else:
                print(f"  !! Unknown mode: {mode}, skipping")

        except Exception as e:
            print(f"  !! Failed to submit: {e}")

    if not all_tasks:
        print("\nNo tasks were submitted.")
        return

    # Phase 2: Poll all tasks until done
    print(f"\n{'='*60}")
    print(f"Polling {len(all_tasks)} task(s)... (checking every 5s)")
    print(f"{'='*60}")

    results = {}  # task_id -> TaskResult
    pending = {t[0] for t in all_tasks}

    while pending:
        for task_id in list(pending):
            try:
                result = client.get_task(task_id)
                if result.status in ("completed", "failed"):
                    results[task_id] = result
                    pending.discard(task_id)
                    status_icon = "+" if result.status == "completed" else "x"
                    print(f"  [{status_icon}] {task_id} -> {result.status}")
            except Exception as e:
                print(f"  [!] Error polling {task_id}: {e}")

        if pending:
            remaining = len(pending)
            print(f"  ... {remaining} task(s) still processing")
            import time
            time.sleep(5)

    # Phase 3: Download completed files
    print(f"\n{'='*60}")
    print("Downloading results...")
    print(f"{'='*60}")

    download_count = 0
    for task_id, prompt, mode in all_tasks:
        result = results.get(task_id)
        if not result:
            continue

        if result.status == "failed":
            print(f"\n  [FAILED] {task_id}: {result.error or 'Unknown error'}")
            print(f"    Prompt: \"{prompt[:80]}\"")
            print(f"    (Credits are automatically refunded for failed tasks)")
            continue

        if not result.file_urls:
            print(f"\n  [NO FILES] {task_id}")
            continue

        for j, url in enumerate(result.file_urls):
            ext = _guess_extension(url, mode)
            filename = f"{mode}_{task_id[:8]}_{j}{ext}"
            dest = output_dir / filename
            try:
                client.download_file(url, dest)
                print(f"  -> {dest}")
                download_count += 1
            except Exception as e:
                print(f"  !! Download failed for {url}: {e}")

    # Summary
    completed = sum(1 for r in results.values() if r.status == "completed")
    failed = sum(1 for r in results.values() if r.status == "failed")
    print(f"\n{'='*60}")
    print(f"Done! {completed} completed, {failed} failed, {download_count} file(s) downloaded")
    print(f"Output directory: {output_dir.resolve()}")
    print(f"{'='*60}")


def _guess_extension(url: str, mode: str) -> str:
    """Guess file extension from URL or mode."""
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


# ── CLI entry point ──────────────────────────────────────────────────

def main():
    parser = argparse.ArgumentParser(
        description="GenAIPro Veo V2 — Video & Image Generator",
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog="""
Examples:
  python generate_videos.py                         # interactive mode
  python generate_videos.py --config batch.json     # batch from JSON
  python generate_videos.py --credits               # check credits
  python generate_videos.py --history               # view generation history

Batch JSON format:
  {
    "jobs": [
      {"mode": "text-to-video", "prompt": "...", "aspect_ratio": "VIDEO_ASPECT_RATIO_LANDSCAPE", "number_of_videos": 2},
      {"mode": "frames-to-video", "prompt": "...", "start_image": "start.jpg", "end_image": "end.jpg", ...},
      {"mode": "ingredients-to-video", "prompt": "...", "reference_images": ["a.jpg", "b.jpg"], ...},
      {"mode": "create-image", "prompt": "...", "number_of_images": 4, ...}
    ]
  }
        """,
    )
    parser.add_argument(
        "--token",
        default=os.environ.get("GENAIPRO_API_TOKEN"),
        help="API token (or set GENAIPRO_API_TOKEN env var)",
    )
    parser.add_argument(
        "--config",
        help="Path to batch JSON config file",
    )
    parser.add_argument(
        "--output", "-o",
        default="./output",
        help="Output directory for downloads (default: ./output)",
    )
    parser.add_argument(
        "--credits",
        action="store_true",
        help="Show remaining Veo credits and exit",
    )
    parser.add_argument(
        "--history",
        action="store_true",
        help="Show recent generation history and exit",
    )
    parser.add_argument(
        "--poll",
        metavar="TASK_ID",
        help="Poll a specific task ID until completion",
    )
    args = parser.parse_args()

    # Token validation
    token = args.token
    if not token:
        print("Error: No API token provided.")
        print("  Set GENAIPRO_API_TOKEN environment variable, or pass --token <token>")
        sys.exit(1)

    client = GenAIProClient(token)
    output_dir = Path(args.output)
    output_dir.mkdir(parents=True, exist_ok=True)

    # Credits check
    if args.credits:
        credits = client.get_credits()
        print("\nVeo Credits:")
        for i, pkg in enumerate(credits):
            remaining = pkg["quota"] - pkg["used"]
            print(f"  Package {i+1}: {remaining}/{pkg['quota']} remaining (expires {pkg.get('expires_at', 'N/A')})")
        return

    # History
    if args.history:
        data = client.get_histories(page=1, page_size=10)
        print(f"\nRecent history ({data.get('total', '?')} total):")
        for item in data.get("data", []):
            status = item["status"]
            urls = len(item.get("file_urls", []))
            print(f"  [{status}] {item['id'][:12]}... | \"{item['prompt'][:50]}\" | {urls} file(s)")
        return

    # Single task poll
    if args.poll:
        print(f"Polling task {args.poll}...")
        result = client.poll_until_done(args.poll)
        print(f"Status: {result.status}")
        if result.file_urls:
            for url in result.file_urls:
                print(f"  -> {url}")
        if result.error:
            print(f"  Error: {result.error}")
        return

    # Batch mode or interactive
    if args.config:
        batch_mode(client, args.config, output_dir)
    else:
        interactive_mode(client, output_dir)


if __name__ == "__main__":
    main()
