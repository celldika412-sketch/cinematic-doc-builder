import json
import os
import time
import requests
from pathlib import Path

CONFIG_PATH = "config/demon_core.json"
MEDIA_DIR = Path("media")
MEDIA_DIR.mkdir(exist_ok=True)

PIXABAY_API_KEY = os.getenv("PIXABAY_API_KEY")
HEADERS_WIKI = {
    "User-Agent": "CinematicDocBuilder/1.0 (https://github.com/celldika412-sketch/cinematic-doc-builder; contact: bot@example.com)"
}

def download_file(url, output_path, headers=None, retries=3):
    for attempt in range(retries):
        try:
            res = requests.get(url, headers=headers, stream=True, timeout=60)
            if res.status_code == 429:
                wait = (attempt + 1) * 8
                print(f"[WAIT] Kena limit 429, menunggu {wait} detik...")
                time.sleep(wait)
                continue
            res.raise_for_status()
            with open(output_path, "wb") as f:
                for chunk in res.iter_content(chunk_size=8192):
                    f.write(chunk)
            return True
        except Exception as e:
            print(f"[RETRY {attempt+1}/{retries}] Gagal unduh {url}: {e}")
            time.sleep(4)
    return False

def fetch_pixabay_video(query, output_path):
    url = (
        f"https://pixabay.com/api/videos/?key={PIXABAY_API_KEY}"
        f"&q={query}&per_page=3&safesearch=true"
    )
    res = requests.get(url, timeout=30).json()
    hits = res.get("hits", [])
    if hits:
        videos = hits[0].get("videos", {})
        best = videos.get("large") or videos.get("medium")
        if best and best.get("url"):
            if download_file(best["url"], output_path):
                print(f"[OK] Pixabay video: {output_path}")
                return True
    print(f"[GAGAL] Video tidak ditemukan: {query}")
    return False

def fetch_wikimedia_image(query, output_path):
    url = (
        "https://commons.wikimedia.org/w/api.php"
        f"?action=query&generator=search&gsrsearch={query}"
        "&gsrnamespace=6&gsrlimit=3&prop=imageinfo&iiprop=url|mime&iiurlwidth=1920&format=json"
    )
    res = requests.get(url, headers=HEADERS_WIKI, timeout=30).json()
    pages = res.get("query", {}).get("pages", {})
    for page in pages.values():
        info = page.get("imageinfo", [{}])[0]
        mime = info.get("mime", "")
        if mime.startswith("image/jpeg") or mime.startswith("image/png"):
            # Gunakan thumburl 1920px jika tersedia agar lebih ringan & jarang kena limit
            img_url = info.get("thumburl") or info.get("url")
            if download_file(img_url, output_path, headers=HEADERS_WIKI):
                print(f"[OK] Wikimedia archive: {output_path}")
                time.sleep(3)
                return True
    print(f"[GAGAL] Arsip Wikimedia tidak terunduh: {query}")
    return False

def main():
                if not ok:
                fb_query = scene.get("fallback_query", scene["query"])
                print(f"[FALLBACK] Mencari alternatif Pixabay untuk scene {sid}: {fb_query}")
                fetch_pixabay_video(fb_query, MEDIA_DIR / f"scene_{sid:02d}.mp4")


    for scene in config["scenes"]:
        sid = scene["id"]
        if scene["type"] == "image":
            out = MEDIA_DIR / f"scene_{sid:02d}.jpg"
            ok = fetch_wikimedia_image(scene["query"], out)
            if not ok:
                # Fallback ke Pixabay supaya build tetap jalan
                print(f"[FALLBACK] Mencari alternatif video Pixabay untuk scene {sid}...")
                fetch_pixabay_video(scene["query"], MEDIA_DIR / f"scene_{sid:02d}.mp4")
        else:
            out = MEDIA_DIR / f"scene_{sid:02d}.mp4"
            fetch_pixabay_video(scene["query"], out)
        time.sleep(2)

if __name__ == "__main__":
    main()
