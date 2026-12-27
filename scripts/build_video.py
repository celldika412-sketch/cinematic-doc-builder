import json
import os
import subprocess
from pathlib import Path

CONFIG_PATH = "config/demon_core.json"
TEMP_DIR = Path("temp_clips")
MEDIA_DIR = Path("media")
OUTPUT_FILE = Path("output/final_video.mp4")

TEMP_DIR.mkdir(exist_ok=True)
OUTPUT_FILE.parent.mkdir(exist_ok=True)

def run_cmd(cmd):
    subprocess.run(cmd, check=True)

def render_scene(scene, width, height, fps):
    sid = scene["id"]
    duration = scene["duration"]
    motion = scene.get("motion", "zoom_in")
    frames = duration * fps
    out_clip = TEMP_DIR / f"scene_{sid:02d}.mp4"

    img_src = MEDIA_DIR / f"scene_{sid:02d}.jpg"
    vid_src = MEDIA_DIR / f"scene_{sid:02d}.mp4"

    # Cek mana file yang benar-benar ada
    if img_src.exists():
        media_type = "image"
        src = img_src
    elif vid_src.exists():
        media_type = "video"
        src = vid_src
    else:
        print(f"[SKIP] Scene {sid} dilewati karena file media tidak tersedia.")
        return None

    # Filter warna dokumenter dingin (archival cold)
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
            zp = f"zoompan=z='min(zoom+0.0008,1.15)':x='iw/2-(iw/zoom/2)':y='ih/2-(ih/zoom/2)':d={frames}:s={width}x{height}:fps={fps}"
        elif motion == "zoom_out":
            zp = f"zoompan=z='if(lte(zoom,1.0),1.15,max(1.0,zoom-0.0008))':x='iw/2-(iw/zoom/2)':y='ih/2-(ih/zoom/2)':d={frames}:s={width}x{height}:fps={fps}"
        else:
            zp = f"zoompan=z='1.12':x='if(lte(on,1),0,min(x+0.4,iw-iw/zoom))':y='ih/2-(ih/zoom/2)':d={frames}:s={width}x{height}:fps={fps}"

        vf = f"scale=2560:-1,{zp},{color_grade},format=yuv420p"
        if drawtext:
            vf += f",{drawtext}"
        vf += f",fade=t=in:st=0:d=0.5,fade=t=out:st={fade_out_start}:d=0.5"

        cmd = [
            "ffmpeg", "-y", "-loop", "1", "-i", str(src),
            "-t", str(duration), "-vf", vf,
            "-c:v", "libx264", "-preset", "medium", "-crf", "18",
            "-an", str(out_clip)
        ]
    else:
        vf = f"scale={width}:{height}:force_original_aspect_ratio=increase,crop={width}:{height},fps={fps},{color_grade},format=yuv420p"
        if drawtext:
            vf += f",{drawtext}"
        vf += f",fade=t=in:st=0:d=0.5,fade=t=out:st={fade_out_start}:d=0.5"

        cmd = [
            "ffmpeg", "-y", "-stream_loop", "-1", "-i", str(src),
            "-t", str(duration), "-vf", vf,
            "-c:v", "libx264", "-preset", "medium", "-crf", "18",
            "-an", str(out_clip)
        ]

    print(f"Rendering scene {sid} ({media_type})...")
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

    silent_video = TEMP_DIR / "video_merged.mp4"
    run_cmd([
        "ffmpeg", "-y", "-f", "concat", "-safe", "0", "-i", str(concat_file),
        "-c", "copy", str(silent_video)
    ])

    music = config.get("music")
    sfx = config.get("sfx_geiger")
    has_music = music and os.path.exists(music)
    has_sfx = sfx and os.path.exists(sfx)

    if has_music and has_sfx:
        run_cmd([
            "ffmpeg", "-y",
            "-i", str(silent_video),
            "-stream_loop", "-1", "-i", music,
            "-stream_loop", "-1", "-i", sfx,
            "-filter_complex", "[1:a]volume=0.22[m];[2:a]volume=0.10[s];[m][s]amix=inputs=2:duration=shortest[aout]",
            "-map", "0:v", "-map", "[aout]",
            "-c:v", "copy", "-c:a", "aac", "-b:a", "192k", "-shortest",
            str(OUTPUT_FILE)
        ])
    elif has_music:
        run_cmd([
            "ffmpeg", "-y",
            "-i", str(silent_video),
            "-stream_loop", "-1", "-i", music,
            "-filter_complex", "[1:a]volume=0.25[aout]",
            "-map", "0:v", "-map", "[aout]",
            "-c:v", "copy", "-c:a", "aac", "-b:a", "192k", "-shortest",
            str(OUTPUT_FILE)
        ])
    else:
        run_cmd(["ffmpeg", "-y", "-i", str(silent_video), "-c", "copy", str(OUTPUT_FILE)])

    print(f"Selesai! Video dokumenter tersimpan di: {OUTPUT_FILE}")

if __name__ == "__main__":
    build_final()
