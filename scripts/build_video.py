import asyncio
import json
import os
import subprocess
import time
from pathlib import Path
import edge_tts
from gtts import gTTS

CONFIG_PATH = "config/demon_core.json"
TEMP_DIR = Path("temp_clips")
MEDIA_DIR = Path("media")
OUTPUT_FILE = Path("output/final_video.mp4")

TEMP_DIR.mkdir(exist_ok=True)
OUTPUT_FILE.parent.mkdir(exist_ok=True)

VOICE = "id-ID-ArdiNeural"

def run_cmd(cmd):
    subprocess.run(cmd, check=True)

async def try_edge_tts(text, out_mp3):
    communicate = edge_tts.Communicate(text, VOICE, rate="-5%")
    await communicate.save(str(out_mp3))

def generate_voice(text, out_mp3):
    for attempt in range(2):
        try:
            asyncio.run(try_edge_tts(text, out_mp3))
            return True
        except Exception as e:
            print(f"[RETRY edge-tts {attempt+1}/2] {e}")
            time.sleep(2)
    print("[FALLBACK] Beralih ke gTTS Bahasa Indonesia...")
    try:
        tts = gTTS(text=text, lang="id", slow=False)
        tts.save(str(out_mp3))
        return True
    except Exception as e:
        print(f"[GAGAL TTS] {e}")
        return False

def get_audio_duration(audio_path):
    res = subprocess.run(
        [
            "ffprobe", "-v", "error", "-show_entries", "format=duration",
            "-of", "default=noprint_wrappers=1:nokey=1", str(audio_path)
        ],
        capture_output=True, text=True, check=True
    )
    return float(res.stdout.strip())

def render_scene(scene, width, height, fps):
    sid = scene["id"]
    narration = scene.get("narration", "").strip()
    motion = scene.get("motion", "zoom_in")
    out_clip = TEMP_DIR / f"scene_{sid:02d}.mp4"
    audio_path = TEMP_DIR / f"voice_{sid:02d}.mp3"

    img_src = MEDIA_DIR / f"scene_{sid:02d}.jpg"
    vid_src = MEDIA_DIR / f"scene_{sid:02d}.mp4"

    if img_src.exists():
        media_type = "image"
        src = img_src
    elif vid_src.exists():
        media_type = "video"
        src = vid_src
    else:
        print(f"[SKIP] Scene {sid} dilewati karena file media tidak tersedia.")
        return None

    if narration:
        print(f"Membuat narasi scene {sid}...")
        if generate_voice(narration, audio_path):
            duration = get_audio_duration(audio_path) + 0.8
        else:
            duration = float(scene.get("duration", 10))
            audio_path = None
    else:
        duration = float(scene.get("duration", 8))
        audio_path = None

    frames = int(duration * fps)
    color_grade = "eq=contrast=1.18:brightness=-0.04:saturation=0.50,vignette=PI/4"
    label_text = scene.get("label", "").replace("'", "\\'")
    drawtext = (
        f"drawtext=text='{label_text}':fontcolor=white@0.85:fontsize=26:"
        f"x=50:y=h-70:box=1:boxcolor=black@0.45:boxborderw=8"
        if label_text else ""
    )
    fade_out_start = max(0, duration - 0.5)

    if media_type == "image":
        if motion == "zoom_in":
            zp = f"zoompan=z='min(zoom+0.0006,1.15)':x='iw/2-(iw/zoom/2)':y='ih/2-(ih/zoom/2)':d={frames}:s={width}x{height}:fps={fps}"
        elif motion == "zoom_out":
            zp = f"zoompan=z='if(lte(zoom,1.0),1.15,max(1.0,zoom-0.0006))':x='iw/2-(iw/zoom/2)':y='ih/2-(ih/zoom/2)':d={frames}:s={width}x{height}:fps={fps}"
        else:
            zp = f"zoompan=z='1.12':x='if(lte(on,1),0,min(x+0.35,iw-iw/zoom))':y='ih/2-(ih/zoom/2)':d={frames}:s={width}x{height}:fps={fps}"

        vf = f"scale=2560:-1,{zp},{color_grade},format=yuv420p"
        if drawtext:
            vf += f",{drawtext}"
        vf += f",fade=t=in:st=0:d=0.5,fade=t=out:st={fade_out_start}:d=0.5"
        video_in = ["-loop", "1", "-i", str(src)]
    else:
        vf = f"scale={width}:{height}:force_original_aspect_ratio=increase,crop={width}:{height},fps={fps},{color_grade},format=yuv420p"
        if drawtext:
            vf += f",{drawtext}"
        vf += f",fade=t=in:st=0:d=0.5,fade=t=out:st={fade_out_start}:d=0.5"
        video_in = ["-stream_loop", "-1", "-i", str(src)]

    if audio_path and audio_path.exists():
        cmd = [
            "ffmpeg", "-y", *video_in, "-i", str(audio_path),
            "-t", f"{duration:.2f}", "-vf", vf,
            "-c:v", "libx264", "-preset", "medium", "-crf", "18",
            "-c:a", "aac", "-b:a", "192k", "-ar", "44100", "-ac", "2",
            str(out_clip)
        ]
    else:
        cmd = [
            "ffmpeg", "-y", *video_in,
            "-f", "lavfi", "-i", "anullsrc=r=44100:cl=stereo",
            "-t", f"{duration:.2f}", "-vf", vf,
            "-c:v", "libx264", "-preset", "medium", "-crf", "18",
            "-c:a", "aac", "-b:a", "192k", "-shortest",
            str(out_clip)
        ]

    print(f"Rendering scene {sid} ({media_type}, {duration:.1f}s)...")
    run_cmd(cmd)
    return out_clip

def build_final():
    with open(CONFIG_PATH, "r", encoding="utf-8") as f:
        config = json.load(f)

    width, height = config["resolution"]
    fps = config.get("fps", 30)
    clip_paths = []

    for scene in config["scenes"]:
        clip = render_scene(scene, width, height, fps)
        if clip:
            clip_paths.append(clip)

    if not clip_paths:
        raise RuntimeError("Tidak ada satupun klip yang berhasil dirender.")

    concat_file = TEMP_DIR / "concat.txt"
    with open(concat_file, "w") as f:
        for p in clip_paths:
            f.write(f"file '{p.resolve()}'\n")

    merged_video = TEMP_DIR / "video_with_voice.mp4"
    run_cmd([
        "ffmpeg", "-y", "-f", "concat", "-safe", "0", "-i", str(concat_file),
        "-c", "copy", str(merged_video)
    ])

    music = config.get("music")
    sfx = config.get("sfx_geiger")
    has_music = music and os.path.exists(music)
    has_sfx = sfx and os.path.exists(sfx)

    if has_music and has_sfx:
        run_cmd([
            "ffmpeg", "-y",
            "-i", str(merged_video),
            "-stream_loop", "-1", "-i", music,
            "-stream_loop", "-1", "-i", sfx,
            "-filter_complex", "[0:a]volume=1.0[v];[1:a]volume=0.18[m];[2:a]volume=0.08[s];[v][m][s]amix=inputs=3:duration=first[aout]",
            "-map", "0:v", "-map", "[aout]",
            "-c:v", "copy", "-c:a", "aac", "-b:a", "192k", "-shortest",
            str(OUTPUT_FILE)
        ])
    elif has_music:
        run_cmd([
            "ffmpeg", "-y",
            "-i", str(merged_video),
            "-stream_loop", "-1", "-i", music,
            "-filter_complex", "[0:a]volume=1.0[v];[1:a]volume=0.18[m];[v][m]amix=inputs=2:duration=first[aout]",
            "-map", "0:v", "-map", "[aout]",
            "-c:v", "copy", "-c:a", "aac", "-b:a", "192k", "-shortest",
            str(OUTPUT_FILE)
        ])
    else:
        run_cmd(["ffmpeg", "-y", "-i", str(merged_video), "-c", "copy", str(OUTPUT_FILE)])

    print(f"Selesai! Video dokumenter bersuara tersimpan di: {OUTPUT_FILE}")

if __name__ == "__main__":
    build_final()
