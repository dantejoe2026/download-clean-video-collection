# Download Clean Video Collection

A Codex skill for building daily multi-platform collections of recent popular
content from Bilibili, Douyin, and Xiaohongshu and curating it for someone
launching a new creator account. The daily target maxima are 20 Bilibili
videos, 10 Douyin videos, and 10 Xiaohongshu items. Xiaohongshu items may be
videos, image posts, or text posts; only its videos are limited to three
minutes. Selection uses per-video verified circulation fields such as plays
or views, likes, shares or forwards, and comments rather than generic
hot-topic cards or recommendation-feed order. For Douyin, it prioritizes
high-circulation current affairs and news, emotional exchange, everyday life,
standout dance or stage performance, and clear breakout videos. The skill
filters ads, official promotions, sponsorships, and brand placements,
separates directly adaptable formats from high-traffic case references,
removes fixed platform overlays and adjacent creator signatures, verifies
each output, and deletes only the watermarked sources that passed
verification. Finished collections live under the Windows Downloads folder in
`codex`, with one `YYYY-MM-DD` folder per day and fixed `B站`, `抖音`, and
`小红书` subfolders.

Use this workflow only for videos you own or have permission to modify and
redistribute. Do not use it to remove ownership or attribution information from
third-party content without authorization.

## Included

- `SKILL.md` with the daily 09:00 Asia/Shanghai workflow, per-platform target
  maxima, the three-minute video cap, no duration cap for Xiaohongshu image
  and text posts, the 24-hour priority window, limited 72-hour fallback,
  video-level performance verification rules, Douyin topic-card exclusions
  and editorial priorities, personalized-feed sample disclosure, ad hard
  filter, and editorial suitability rubric.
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
audience breadth or niche viability. They receive one of four tiers.

- `核心推荐` for a transferable format that a newcomer can realistically adapt
  with ordinary equipment.
- `条件型参考` for a strong hook or topic that depends on a specific skill,
  pet, cast, audience, or production capability. The manifest states the
  precondition and which part is transferable.
- `高传播案例参考` for user-prioritized news, standout dance or stage
  performance, and breakout videos with verified high circulation whose
  direct recreation needs specialist skill or production resources. The
  report states what can be learned and what is not directly transferable.
  These are delivered as propagation and execution case studies, never
  mislabeled as easy beginner templates.
- `不推荐` for items with materially damaged cleanup, unverifiable important
  factual claims in news, misleading engagement bait without substantive
  payoff, or no defensible propagation or creative-reference value.

For Douyin, `/hot` topic cards, trend words, hashtag or challenge pages,
recommendation-feed positions, and unexplained display heat values are not
video-level ranking evidence. They may only seed a targeted search. Every
candidate must be verified from its own record with a stable `aweme_id`,
upload time, duration, and numeric performance fields. If play count is
unavailable, the report names the exact available like, share or forward, and
comment fields and the fixed transparent sort rule. A search-derived pool is
labeled by scope and is not called a platform-wide Top list.

The final manifest contains only delivered MP4 files or verified Xiaohongshu
post packages. A separate screening CSV records every evaluated candidate with
content type, promotional classification, evidence, target niche, five scores,
overall suitability, reason, raw performance fields, sort rule, verification
evidence, replication requirements, risks, and isolation location. If fewer
than the target are genuinely eligible, the skill delivers the verified actual
count and does not pad the folder with ads, topic-only hot cards, or records
without video-level performance evidence. High-barrier news, dance, and
breakout videos can still be delivered as conditional or high-traffic case
references when their evidence supports that tier.

Xiaohongshu image and text packages keep original-order images, `正文.md`, and
`元数据.json`. Original images are copied byte-for-byte. A logged-in
personalized Explore feed can supply a bounded sample when no global ranking
is available, provided the report names it as a personalized sample, states
the snapshot and method for verifying publish time and interactions, and ranks
only within that sample.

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
$collection = Join-Path $downloads 'codex\2026-12-15\B站'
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

For each new run, build cleaned videos or post packages in workspace staging,
validate the complete platform output, then replace only that platform's
subfolder in the current date folder. Never replace another date's folder.

The cleanup workflow changes pixels, so fixed-overlay removal requires
re-encoding. "No compression" in this project means no ZIP, RAR, or 7z
packaging. Cleaned videos stay as individual files at source resolution, with
unchanged audio when the source contains audio.

Excluded items and the original manifest stay in the workspace
`curation_review` area. Editorial exclusion does not delete the cleaned file,
and delivered files keep the same SHA-256 hash they had before curation.

## Model

`download_model.py` retrieves the public Big-Lama TorchScript model used by
IOPaint's model release. Model weights are intentionally excluded from Git.
