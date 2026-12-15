# Download Clean Video Collection

A Codex skill for building timestamped multi-platform collections of recent
popular short videos from Bilibili, Douyin, and Xiaohongshu and curating them
for someone launching a new creator account. The daily defaults are 20
Bilibili, 10 Douyin, and 10 Xiaohongshu videos per platform. It
filters ads, official promotions, sponsorships, and unsuitable high-barrier
content, scores beginner-account viral fit, cleans fixed platform overlays,
verifies each output, and deletes the watermarked downloads after successful
processing. Finished daily collections are delivered under the Windows
Downloads folder in a `codex` subfolder, with one timestamped folder per day.

Use this workflow only for videos you own or have permission to modify and
redistribute. Do not use it to remove ownership or attribution information from
third-party content without authorization.

## Included

- `SKILL.md` with the daily 09:00 workflow, per-platform quotas, three-minute
  duration cap, 24-hour priority window, limited 72-hour fallback, platform
  ranking verification rules, ad hard filter, and beginner-account suitability
  rubric.
- `scripts/clean_video_set.py` for Big-Lama cleanup, high-quality H.264
  encoding, full-file validation, CSV manifests, and gated source deletion.
- `scripts/download_model.py` for retrieving the compatible public TorchScript
  model without storing model weights in Git.

## Curation

The skill separates technical cleanup from editorial selection. A video must
pass both gates before it stays in the delivery folder.

The promotional hard filter excludes commercial ads, official game or film
promotions, ambassador and sponsorship campaigns, product placement with clear
brand evidence, shopping and download calls to action, public-service campaign
films, and production or financing promos. A brand or game IP appearing in a
review, tutorial, news item, or fan work is not enough by itself to call it a
paid ad. Each exclusion records the actual evidence and the review folder keeps
the original file for audit.

Non-promotional candidates are scored from 1 to 5 for hook strength, completion
potential, interaction potential, newcomer replication feasibility, and
audience breadth or niche viability. They receive one of three tiers.

- `核心推荐` for a transferable format that a newcomer can realistically adapt
  with ordinary equipment.
- `条件型参考` for a strong hook or topic that depends on a specific skill,
  pet, cast, audience, or production capability. The manifest states the
  precondition and which part is transferable.
- `不推荐` for sensitive news, authoritative political reporting, major
  copyrighted IP productions, professional animation or effects, and other
  high-barrier formats. These files move to the workspace review area.

The final manifest contains only delivered MP4 files. A separate screening CSV
records every evaluated candidate with promotional classification, evidence,
target niche, five scores, overall suitability, reason, replication
requirements, risks, and isolation location. If fewer than the requested count
are genuinely suitable, the skill delivers the verified actual count and does
not pad the folder with ads or high-barrier content presented as beginner
templates.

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
$collection = Join-Path $downloads 'codex\2026-12-15_09-00_24小时热门-3分钟内_B20-D10-X10\B站'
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

Excluded videos and the original manifest stay in the workspace
`curation_review` area. Editorial exclusion does not delete the cleaned file,
and delivered files keep the same SHA-256 hash they had before curation.

## Model

`download_model.py` retrieves the public Big-Lama TorchScript model used by
IOPaint's model release. Model weights are intentionally excluded from Git.
