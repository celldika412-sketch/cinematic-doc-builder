import json
import os
import requests
from pathlib import Path

CONFIG_PATH = "config/demon_core.json"
MEDIA_DIR = Path("media")
MEDIA_DIR.mkdir(exist_ok=True)

PIXABAY_API_KEY = os.getenv("PIXABAY_API_KEY")
HEADERS_WIKI = {"User-Agent": "CinematicDocBot/1.0 (documentary-project)"}

def download_file(url, output_path, headers=None):
    res = requests.get(url, headers=headers, stream=True, timeout=60)
    res.raise_for_status()
    with open(output_path, "wb") as f:
        for chunk in res.iter_content(chunk_size=8192):
            f.write(chunk)

def fetch_pixabay_video(query, output_path):
    url = (
        f"https://pixabay.com/api/videos/?key={PIXABAY_API_KEY}"
        f"&q={query}&per_page=3&safesearch=true"
    )
    res = requests.get(url, timeout=30).json()
    hits = res.get("hits", [])
    if hits:
        videos = hits[0].get("videos", {})
        # Prioritaskan large (Full HD/HD), fallback ke medium
        best = videos.get("large") or videos.get("medium")
        if best and best.get("url"):
            download_file(best["url"], output_path)
            print(f"[OK] Pixabay video: {output_path}")
            return True
    print(f"[GAGAL] Video tidak ditemukan: {query}")
    return False

def fetch_wikimedia_image(query, output_path):
    url = (
        "https://commons.wikimedia.org/w/api.php"
        f"?action=query&generator=search&gsrsearch={query}"
        "&gsrnamespace=6&gsrlimit=3&prop=imageinfo&iiprop=url|mime&format=json"
    )
    res = requests.get(url, headers=HEADERS_WIKI, timeout=30).json()
    pages = res.get("query", {}).get("pages", {})
    for page in pages.values():
        info = page.get("imageinfo", [{}])[0]
        mime = info.get("mime", "")
        if mime.startswith("image/jpeg") or mime.startswith("image/png"):
            download_file(info["url"], output_path, headers=HEADERS_WIKI)
            print(f"[OK] Wikimedia archive: {output_path}")
            return True
    print(f"[GAGAL] Arsip tidak ditemukan: {query}")
    return False

def main():
    with open(CONFIG_PATH, "r", encoding="utf-8") as f:
        config = json.load(f)

    for scene in config["scenes"]:
        sid = scene["id"]
        if scene["type"] == "image":
            out = MEDIA_DIR / f"scene_{sid:02d}.jpg"
            fetch_wikimedia_image(scene["query"], out)
        else:
            out = MEDIA_DIR / f"scene_{sid:02d}.mp4"
            fetch_pixabay_video(scene["query"], out)

if __name__ == "__main__":
    main()
