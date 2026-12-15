---
name: download-clean-video-collection
description: Download and process authorized short-video collections when the user wants recent popular videos selected by upload time and duration, fixed platform overlays removed, verified individual files retained, watermarked downloads deleted, and results organized in timestamped folders without archive packaging. Also supports a daily 09:00 workflow for the hottest videos from the previous 24 hours.
---

# Download Clean Video Collection

Use this skill when the requested deliverable is a folder of individual videos with fixed platform overlays removed. It also covers recurring short-video discovery jobs that select recent, popular videos by views, upload time, and duration. Use the workflow for content the user owns or is authorized to modify.

The default workflow keeps separate high-quality cleaned MP4 files, removes the watermarked downloads after successful technical and visual verification, and never packages the result as a ZIP, RAR, or 7z archive.

## Setup

Install this repository as a Codex skill by placing the repository directory at
`~/.codex/skills/download-clean-video-collection`. Install Python dependencies
and fetch the Big-Lama TorchScript model before the first cleanup:

```bash
python -m pip install -r requirements.txt
python scripts/download_model.py
```

The model downloader downloads the public Big-Lama TorchScript asset used by
IOPaint's model release. Pass `--model` to `clean_video_set.py` when using a
different compatible model.

## Required outcome

- Determine the target platform from the user's request. The common cases are Bilibili and Douyin. Process each requested platform separately.
- Use only videos uploaded in the previous 24 hours. If fewer than the requested count are available, return the actual verified count and record the shortfall.
- Require every selected video to be no longer than 3 minutes, interpreted as a maximum duration of 180 seconds.
- Rank eligible videos by view count or the platform's heat metric for the selection window, then take the top 20 unique videos. Use platform data that can substantiate the requested ranking. A generic keyword search, a partial recommendation feed, or an unverified filter result is not a global popularity ranking.
- Resolve the user's Windows Downloads known folder from `HKCU:\Software\Microsoft\Windows\CurrentVersion\Explorer\User Shell Folders`, value `{374DE290-123F-4565-9164-39C4925E467B}`. Do not assume `~\Downloads` exists because Windows may redirect Downloads to another drive. Create `<Downloads>\codex\` as the delivery root. On the current machine this is `D:\Downloads\codex\`.
- Create one collection folder directly under `<Downloads>\codex\`, named from the run time in the `Asia/Shanghai` timezone, using `YYYY-MM-DD_HH-mm_24小时热门-3分钟内Top20`. For example, `D:\Downloads\codex\2026-12-15_09-00_24小时热门-3分钟内Top20`. Each day's finished download goes in its own timestamped folder inside `codex`.
- Put platform results in separate subfolders when more than one platform is requested, such as `B站/` and `抖音/`. Never merge the two rankings or overwrite a previous timestamped collection.
- Download into a scoped staging directory such as `work/<job>/watermarked`.
- Keep temporary and watermarked downloads in the workspace staging directory. Produce the individual cleaned MP4 files, CSV manifests, and failure notes in the timestamped collection directory under `<Downloads>\codex\`. Do not deliver new collections to the project's `outputs/` directory.
- Include a CSV manifest with rank, platform video ID, source URL, creator, upload time, view or heat value, source filename, cleaned filename, duration, resolution, removal boxes, and verification status.
- Record the time window as `24小时` for every row.
- Keep the cleaned files as separate source-quality deliverables. Do not create an archive unless the user later asks for one.
- After every output passes verification, delete only the exact watermarked source files that were processed.

Watermark removal changes pixels and therefore requires video re-encoding. Treat "do not compress" as "do not package files in an archive". Keep the audio stream unchanged, use visually high-quality encoding, and do not downscale.

## Daily discovery

For a recurring job, run once every day at 09:00 in the `Asia/Shanghai` timezone. At each run:

1. Read platform discovery data for videos uploaded during the previous 24 hours.
2. Exclude videos longer than 180 seconds and duplicate video IDs.
3. Sort by view count or heat for the period and keep the top 20.
4. If the 24-hour pool contains fewer than 20 eligible videos, keep the verified records and report the shortfall. Do not widen the time window.
5. Download to staging, inspect the overlay layout, clean and verify every output, then delete the exact watermarked downloads.
6. Put the cleaned videos, CSV manifests, and failure notes into a new timestamped collection folder directly under `<Downloads>\codex\`. Never overwrite an earlier daily collection.
7. Report the collection path, selected video count, any unavailable videos, and any remaining visual artifacts.

If login expiry, CAPTCHA, an unavailable API, or an unverifiable ranking prevents a platform from producing a trustworthy Top 20, stop that platform and report the reason and actual count. Continue the other platform and the rest of the workflow.

## Workflow

1. Scope the platform, ranking window, duration limit, and collection timestamp. Resolve the Windows Downloads known folder and create `<Downloads>\codex\` as the delivery root. Keep downloaded originals in the workspace staging directory until processing succeeds.
2. Inspect frames from early, middle, and late parts of each video. Watermarks may fade in or out, and creator signatures may be left of the platform mark.
3. Define a removal box that covers both the platform mark and its adjacent creator signature. Add 1-3% padding around the visible text.
4. If marks are disjoint, pass one box per region. If their position is stable across the set, use the same normalized boxes for every file.
5. Run a short sample first and inspect the repaired frames for residue and obvious smearing.
6. Run the full set with [scripts/clean_video_set.py](scripts/clean_video_set.py). If `models/big-lama.pt` is missing, run [scripts/download_model.py](scripts/download_model.py) first. Use GPU acceleration only when the configured TorchScript model is known to support it. The tested default is CPU inference.
7. Run without `--delete-originals` first. The script checks duration, required video/audio streams, resolution, H.264 output, and complete MP4 decoding, then writes the CSV manifest.
8. Spot-check early, middle, and late frames in every finished file. Delete the exact staging sources only after the collection passes those visual checks. If the workflow explicitly allows automatic deletion, `--delete-originals` may be passed after a representative sample confirms the layout.
9. Report any remaining creator marks elsewhere in the frame or visible inpainting artifacts.

## Removal boxes

Create a JSON object keyed by exact source filename. Each value contains a `regions` list. Boxes use normalized `x,y,w,h` coordinates in the range 0-1 and are relative to each video, so one platform layout can be reused across resolutions.

Example for a top-right platform mark with an adjacent creator signature:

```json
{
  "example.mp4": {
    "regions": [
      {
        "box": "0.70,0.001,0.285,0.12",
        "mode": "lama",
        "label": "platform mark and adjacent creator signature"
      }
    ]
  }
}
```

Use Big-Lama for textured or moving backgrounds. It uses a fixed rectangular mask with surrounding context and optical-flow tracking between model passes. Increase inferred pixels if residue remains. Decrease `--infer-interval` from the default `8` when tracking causes temporal flicker.

Special background modes are available per region:

- `fill_color` for a known flat background, with `color: [b,g,r]`.
- `linear_fill` for a smooth vertical gradient, such as sky.
- `sample_down` for a stable repeated texture that can be copied from a nearby clean area.

Inspect a representative sample before processing the full set. Do not use FFmpeg `delogo`, OpenCV Telea/NS, direct blur, or sparse text masks for this workflow when the bundled Big-Lama model is available. Those methods were tested and left visible residue or distorted neighboring content.

Pass an explicit complete FFmpeg build when `ffmpeg` and `ffprobe` are not on `PATH`:

```powershell
$downloads = (Get-ItemProperty 'HKCU:\Software\Microsoft\Windows\CurrentVersion\Explorer\User Shell Folders').'{374DE290-123F-4565-9164-39C4925E467B}'
$collection = Join-Path $downloads 'codex\2026-12-15_09-00_24小时热门-3分钟内Top20\B站'
python scripts/clean_video_set.py `
  work/job/watermarked `
  $collection `
  --layout-json work/job/layouts.json `
  --metadata-json work/job/ranking.json `
  --ffmpeg C:\path\to\ffmpeg.exe `
  --ffprobe C:\path\to\ffprobe.exe `
  --infer-interval 8 `
  --workers 4 `
  --crf 18
```

The optional metadata JSON may be a list of ranking records or an object keyed by source filename. It is matched to source files by exact filename, `video_id`, `bvid`, or `aweme_id`, and supplies the rank, title, creator, upload time, heat value, source URL, and time-window columns in the CSV manifest.

For large daily batches, use a verified hardware H.264 encoder to leave CPU capacity for Big-Lama, for example `--video-encoder h264_amf` with the CRF value used as constant QP on AMD GPUs. Keep `libx264` as the portable default, and confirm the hardware encoder works with a short sample before a full run.

Use a separate temporary source directory only for smoke tests. The full job must use the exact downloaded files so the final deletion can be scoped by source filename.

## Deletion gate

Delete watermarked downloads only after all cleaned files decode completely, preserve the source duration, retain the source audio when present, keep the original resolution, use a high-quality H.264 encode, and pass visual spot checks. If any file fails, keep every watermarked source file so the job can be retried or corrected.

Delete only the exact source files processed by the job. Never delete the cleaned collection, unrelated files, or platform-hosted source videos.

When a daily collection fails partway through, preserve staging files and any completed cleaned outputs. Retry the missing downloads or processing steps without replacing earlier successful collections.

## Final response

Link the timestamped cleaned collection folder and CSV manifest. State the actual count and reason for every requested platform, including a platform that produced zero trustworthy results. Confirm that the selection used the 24-hour window, that watermarked source downloads were removed only after verification, that no archive was created, and disclose any remaining embedded marks or localized inpainting artifacts.
