# Download Clean Video Collection

A Codex skill for building timestamped collections of recent popular short
videos, cleaning fixed platform overlays, verifying each output, and deleting
the watermarked downloads after successful processing. Finished daily
collections are delivered under the Windows Downloads folder in a `codex`
subfolder, with one timestamped folder per day.

Use this workflow only for videos you own or have permission to modify and
redistribute. Do not use it to remove ownership or attribution information from
third-party content without authorization.

## Included

- `SKILL.md` with the 24-hour, three-minute, Top 20 daily workflow.
- `scripts/clean_video_set.py` for Big-Lama cleanup, high-quality H.264
  encoding, full-file validation, CSV manifests, and gated source deletion.
- `scripts/download_model.py` for retrieving the compatible public TorchScript
  model without storing model weights in Git.

## Install

Clone this repository into the Codex skills directory:

```powershell
git clone https://github.com/dantejoe2026/download-clean-video-collection.git "$HOME\.codex\skills\download-clean-video-collection"
Set-Location "$HOME\.codex\skills\download-clean-video-collection"
python -m pip install -r requirements.txt
python scripts\download_model.py
```

FFmpeg and FFprobe must be available on `PATH`, or passed explicitly with
`--ffmpeg` and `--ffprobe`.

## Process a collection

```powershell
$downloads = (Get-ItemProperty 'HKCU:\Software\Microsoft\Windows\CurrentVersion\Explorer\User Shell Folders').'{374DE290-123F-4565-9164-39C4925E467B}'
$collection = Join-Path $downloads 'codex\2026-12-15_09-00_24小时热门-3分钟内Top20\B站'
python scripts\clean_video_set.py work\job\watermarked $collection --layout-json work\job\layouts.json --metadata-json work\job\ranking.json --infer-interval 8 --crf 18
```

Resolve Downloads from the Windows known-folder registry value because Windows
may redirect it to another drive. On the current machine it resolves to
`D:\Downloads`. Keep watermarked staging files in the workspace `work`
directory and deliver only verified results under `<Downloads>\codex\`.

Add `--delete-originals` only after a representative sample passes visual
inspection. The script then deletes each exact watermarked source only after
all cleaned outputs pass duration, stream, resolution, codec, and full-decode
validation.

The cleanup workflow changes pixels, so fixed-overlay removal requires
re-encoding. "No compression" in this project means no ZIP, RAR, or 7z
packaging. Cleaned videos stay as individual files at source resolution, with
unchanged audio when the source contains audio.

## Model

`download_model.py` retrieves the public Big-Lama TorchScript model used by
IOPaint's model release. Model weights are intentionally excluded from Git.
