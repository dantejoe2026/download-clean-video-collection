---
name: download-clean-video-collection
description: Download, clean, and curate authorized Bilibili, Douyin, and Xiaohongshu viral-content collections for launching a new account. Select recent popular videos within 180 seconds; on Xiaohongshu also accept image and text posts without a duration cap. Exclude ads, official promotions, sponsorships, and unsuitable high-barrier content, assess beginner viral potential, remove fixed platform overlays and adjacent creator signatures, delete watermarked downloads after verification, and organize uncompressed results in one dated folder per day under Downloads/codex. Supports the daily 09:00 Asia/Shanghai workflow with target maxima of 20 Bilibili, 10 Douyin, and 10 Xiaohongshu items.
---

# Download Clean Video Collection

Use this skill when the requested deliverable is a dated folder of individually cleaned videos or Xiaohongshu viral posts that are also screened for ads and practical potential as templates or references for a new creator account. It covers recurring discovery jobs that select recent popular videos by views or substantiated heat, upload time, and duration. On Xiaohongshu, image posts, text posts, and videos all qualify as content items; only videos are subject to the 180-second cap. Use the workflow for content the user owns or is authorized to modify.

The default workflow keeps separate high-quality cleaned MP4 files, removes promotional and clearly unsuitable items from the delivery folder, retains an auditable screening record, deletes the watermarked downloads after successful technical and visual verification, and never packages the result as a ZIP, RAR, or 7z archive.

Cleaning and editorial screening are separate gates. Passing technical cleanup does not make an item suitable for delivery. A video in the delivery folder must pass cleanup and verification, pass the ad/promotional hard filter, and receive a beginner-fit tier of core recommendation or conditional reference. A Xiaohongshu image or text post must instead be verified in the original image order with its caption, metadata, and visible interaction snapshot, pass the same editorial gates, and carry no platform watermark or account signature on the delivered images.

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

- Use these default daily target maxima unless the user explicitly overrides them for the current run: Bilibili (`B站`) 20 videos, Douyin (`抖音`) 10 videos, and Xiaohongshu (`小红书`) 10 content items. On Xiaohongshu an item may be a video, image post, or text post. Process each requested platform separately and retain any per-platform target the user specifies.
- Prefer content published during the previous 24 hours for the daily run. If fewer than the requested count of eligible items are available, extend the pool only as far as 72 hours before the run time to fill the remaining places, and label each row with the window actually used. Outside a daily run, use the window explicitly requested by the user.
- Require every selected Bilibili or Douyin item and every selected Xiaohongshu video to be no longer than 3 minutes, interpreted as a maximum duration of 180 seconds. Xiaohongshu image posts and text posts have no duration cap.
- Rank eligible items by view count or the platform's heat metric for the selection window. Use platform data that can substantiate the ranking actually claimed. A generic keyword search, a partial recommendation feed, or an unverified filter result is not a global popularity ranking. When the only accessible source is a personalized feed sample, name it as a sample, state that it is not a global Top list, verify each item's publish time and actual interaction fields, and perform editorial ranking within that sample.
- Apply the ad and promotional hard filter before counting the final selections. Ads and promotional items do not consume a requested place. Continue down the verified heat ranking and take the next non-promotional candidates until the requested count is reached or the eligible pool is exhausted.
- Inspect non-promotional candidates for beginner-account viral fit. Deliver only items classified as core recommendation or conditional reference, and record why every other item in the screened candidate set was excluded.
- Resolve the user's Windows Downloads known folder from `HKCU:\Software\Microsoft\Windows\CurrentVersion\Explorer\User Shell Folders`, value `{374DE290-123F-4565-9164-39C4925E467B}`. Do not assume `~\Downloads` exists because Windows may redirect Downloads to another drive. Create `<Downloads>\codex\` as the delivery root. On the current machine this is `D:\Downloads\codex\`.
- Use exactly one date folder per day: `<Downloads>\codex\YYYY-MM-DD`, using the `Asia/Shanghai` calendar date. On this machine an example is `D:\Downloads\codex\2026-12-15`. Do not add a time-of-day suffix. Repeated or later runs on the same date reuse that date folder and may replace only the affected platform subfolder; never overwrite another date.
- Put all platform results for that day in the same date folder under the fixed subfolders `B站/`, `抖音/`, and `小红书/`. Never merge platform rankings. Create all three platform folders even when a platform yields zero trustworthy results, and put its manifest and failure note there.
- Download into a scoped staging directory such as `work/<job>/watermarked`.
- Keep temporary and watermarked downloads in the workspace staging directory. Build the complete replacement platform folder in staging, validate it, and only then replace `<Downloads>\codex\YYYY-MM-DD\<platform>` so a failed repeat run cannot destroy the previous delivery for that day. Produce individual cleaned MP4 files or original-order Xiaohongshu image/post folders, CSV manifests, reports, and failure notes in the dated collection directory under `<Downloads>\codex\`. Do not deliver new collections to the project's `outputs/` directory.
- Include a CSV manifest with recommendation rank, source heat rank in the named source, platform item ID, content type, source URL, creator, upload time, view or heat value and metric, source filename or image count, output filename or folder, duration where applicable, resolution where applicable, removal boxes where applicable, verification status, ad classification and evidence, recommendation tier, target niche, suitability scores, reasons, replication requirements, and risks or limits.
- Record the time window actually used for every row, such as `24小时` or `72小时内扩展补足`. Also record the platform, its requested quota, the substantiated heat metric, and the snapshot time used for ranking.
- Keep the cleaned files as separate source-quality deliverables. Do not create an archive unless the user later asks for one.
- After every output passes verification, delete only the exact watermarked source files that were processed.
- Keep excluded non-deliverable videos and the original manifest in a workspace review folder. Do not delete them merely because they fail editorial screening.

Watermark removal changes pixels and therefore requires video re-encoding. Treat "do not compress" as "do not package files in an archive". Keep the audio stream unchanged, use visually high-quality encoding, and do not downscale.

## Daily discovery

For a recurring job, run once every day at 09:00 in the `Asia/Shanghai` timezone. At each run:

1. Read platform discovery data for items published during the previous 24 hours. Use target maxima of Bilibili 20, Douyin 10, and Xiaohongshu 10 unless the user overrides them. If a platform's eligible set is short, extend only that platform's deficit to at most 72 hours before the run time and label those rows. For a recurring 09:00 run, interpret the preferred window as the preceding 24 hours.
2. Exclude duplicate platform item IDs. Exclude videos longer than 180 seconds from every platform. Apply no duration limit to Xiaohongshu image posts or text posts; a Xiaohongshu video over 180 seconds is excluded just like a Bilibili or Douyin video.
3. Sort the eligible pool by view count or substantiated platform heat, and state the exact metric. For Xiaohongshu, likes, favorites, and comments are acceptable explicit interaction metrics when views are unavailable; do not call them views. If the only defensible source is a logged-in personalized Explore/discovery feed sample, state that scope prominently and rank only within the sample.
4. Apply the ad and promotional hard filter. Excluded ads do not count toward the requested number. Continue down the heat ranking to backfill with non-promotional candidates within the allowed window.
5. Download and clean video candidates to the workspace staging area, inspect overlays, and verify every output before source deletion. For Xiaohongshu image or text posts, verify publish time, caption, tags, image order, and visible interactions, check every image for platform or creator marks, copy original files without re-encoding, and copy nothing with a removable platform mark left in place.
6. Review the cleaned or verified non-promotional candidates for beginner-account fit. Keep core recommendations and clearly labeled conditional references in the platform delivery folder. Move unsuitable high-barrier or sensitive items to a workspace review folder and record the reason. A Xiaohongshu image/text package keeps its own subfolder with original-order images, `正文.md`, and `元数据.json`.
7. Stage the cleaned videos or verified post packages, curated manifest, full screening CSV, report, and failure notes, validate them, then replace only the corresponding platform subfolder under `<Downloads>\codex\YYYY-MM-DD`. All three platforms for a calendar day share that one dated folder; multiple runs on the same day do not create separate time folders and never touch another date.
8. If fewer than the requested number of genuinely suitable videos remain, deliver the verified actual count and report the shortfall. Never pad the collection with ads, confirmed promotions, or high-barrier content presented as beginner-friendly.
9. Report the dated collection path, ad/promotional removal count, core and conditional recommendation counts, content types, time windows used, any unavailable items, and any remaining visual artifacts. For Xiaohongshu, include the source scope, especially when it is a personalized Explore sample rather than a global ranking, and identify whether the delivered selection is video, image, text, or mixed.

If login expiry, CAPTCHA, an unavailable API, or an unverifiable ranking prevents a platform from producing a trustworthy ranking, stop that platform and report the reason and actual count. Continue every unaffected platform and the rest of the workflow. Never fill a platform quota with recommendations, keyword-search hits, topic pages, or another platform's videos when those items cannot be verified as video-level candidates within the requested upload window and ordered by a defensible heat metric.

## Platform discovery checks

- Bilibili: use video-level search, ranking, or feed responses that expose a stable video ID, upload timestamp, duration, and view count or another explicit platform heat metric. Record the endpoint or page snapshot and sorting key.
- Douyin: use video-level list or ranked-card responses with `aweme_id`, upload time, duration, and play, like, comment, share, or another explicit platform heat field. A hot-topic list without per-video upload time, duration, and performance data is not a video ranking. A recommendation feed is not a global Top 10 unless the platform explicitly presents it as one. If the app or browser session is required and cannot be restored safely, stop and write the exact failure point and HTTP or session error to `抖音/抓取失败说明.txt`.
- Xiaohongshu: accept video notes, image notes, and text-heavy notes. Verify a stable note ID, publish time, note type, caption and tags, visible interactions, and image order. Require a video duration of at most 180 seconds only for notes that are videos; image and text notes have no duration cap. Use the platform's actual view count if available. Otherwise state the explicit metric returned, such as likes, favorites, and comments, and do not call it views or an official heat index. A logged-in personalized Explore/discovery feed may be used as a bounded sample when the user has authorized that session and a global ranking is unavailable. Name it `发现页个性化推荐样本`, state the snapshot time and number of cards reviewed, verify publish time and interactions by opening each candidate, and rank only within the verified sample; never present it as a platform-wide Top list. Use `note_id` or another independently checked field for publish time when page metadata is overwritten with capture time, and disclose the method. If even a verifiable sample cannot be obtained, create the platform folder and write the exact failure point to `小红书/抓取失败说明.txt`.

Platform metadata snapshots and ranking evidence belong in the workspace audit directory. Credentials and session cookies must never be written into manifests, reports, logs, or the repository.

## Ad and promotional hard filter

Treat the following as promotional and exclude them from the delivery folder. Apply this gate to videos, Xiaohongshu image posts, and text posts alike.

- Official brand, game, film, or IP-account posts that announce a launch, public beta, pre-download, version update, sale, event benefit, reservation reward, or release trailer.
- Paid ambassador campaigns, sponsorships, co-branding, product placement, affiliate offers, shopping links, discount codes, or calls to buy, download, install, pre-order, register, reserve, or claim a benefit.
- Project financing, production recruitment, investment, or promotional trailers whose main purpose is to advertise an upcoming slate or solicit partners.
- Public-service campaign films and official public-warning videos when the collection is intended as creator-account references. Label them as public-service promotional content rather than mislabeling every item as a paid commercial.

Do not infer a paid ad from a brand name, game IP, reviewed product, or fan work alone. Reviews, tutorials, news reports, and fan creations may mention brands or copyrighted works without being ads. Record the actual evidence. If a sponsored partnership or placement is strongly supported by repeated brand materials, product demonstrations, or conversion prompts but the platform has no sponsorship label, call it `品牌合作或植入，按广告排除` and state that paid placement is not independently confirmed. Send ambiguous promotional content to review instead of presenting it as a neutral recommendation.

Ads and promotional items fail the hard gate before suitability scoring. They should not receive a beginner-fit score that suggests they are merely "low fit". Record the promotional category, evidence, original heat rank, and isolation location.

## Beginner-account viral fit

Review every cleaned non-promotional video or verified Xiaohongshu image/text post as a possible template or reference for a new account. For video, inspect the first 2 seconds, the opening promise or conflict, progression and payoffs, ending, comment or voting prompt, save/share triggers, and evidence of observable interaction. For an image or text post, inspect the cover and every delivered image in order, the opening claim or visual contrast, information progression across slides or paragraphs, ending prompt, save/share potential, and visible interactions. Use play, like, favorite, share, reply, and other explicit heat metrics as supporting evidence while accounting for snapshot timing, content type, and niche size.

Score each dimension from 1 to 5 and keep the rationale concise.

- Hook strength. Whether the first frames establish a person, conflict, benefit, shocking claim, or open question quickly.
- Completion potential. Whether the opening promise is clear and repeatedly paid off without a long dead section.
- Interaction potential. Whether the content naturally triggers comments, votes, identity claims, saves for practical value, or shares to a relevant person.
- Replication feasibility for a newcomer. Required skill, equipment, cast, location, props, production time, licensing, and ability to reproduce consistently. High technical polish by itself is not low-cost replication.
- Audience breadth or niche viability. Broad mass appeal, or a clear niche that can sustain a focused new account.

Use three editorial tiers.

- `核心推荐`. A non-promotional video or Xiaohongshu post whose transferable structure can realistically be adapted by a newcomer in a defined niche with ordinary equipment and manageable effort.
- `条件型参考`. A useful hook, topic, or interaction structure, but delivery is conditional on a specific audience, skill, cast, pet, or production capability. State the exact precondition and whether only the topic or script structure is transferable.
- `不推荐`. Do not deliver as a model. Typical reasons include reliance on major copyrighted IP, professional animation or visual effects, advanced drawing, scripted acting with trained animals, celebrity or institutional authority, sensitive disasters or political news, or cleanup damage that materially harms the content.

Avoid calling a professionally animated, heavily IP-dependent, celebrity, or high-production video a universal beginner template. Offer a lower-cost adaptation only when it preserves the transferable structure honestly. Sensitive disasters, casualties, and authoritative political news may be truthful reporting but should not be marketed as growth templates for new accounts.

The scores are editorial estimates, not guaranteed virality predictions. State the rubric and evidence in the report. Do not let high view counts override an ad gate, a serious licensing barrier, or a high production requirement.

## Workflow

1. Scope the platform, ranking window, duration limit, content types, and Asia/Shanghai collection date. Resolve the Windows Downloads known folder and create `<Downloads>\codex\` as the delivery root. The only final collection path is `<Downloads>\codex\YYYY-MM-DD`, with `B站`, `抖音`, and `小红书` inside it. Keep downloaded originals in the workspace staging directory until processing succeeds.
2. Inspect metadata, descriptions, account identity, visible brand calls to action, and early, middle, and late frames. Run the ad and promotional hard filter before editorial scoring. Record evidence for every exclusion and do not infer paid sponsorship from brand or IP appearance alone.
3. Inspect frames for overlays. Watermarks may fade in or out, and creator signatures may be left of the platform mark.
4. Define a removal box that covers both the platform mark and its adjacent creator signature. Add 1-3% padding around the visible text.
5. If marks are disjoint, pass one box per region. If their position is stable across the set, use the same normalized boxes for every file.
6. Run a short sample first and inspect the repaired frames for residue and obvious smearing.
7. Run the full set with [scripts/clean_video_set.py](scripts/clean_video_set.py). If `models/big-lama.pt` is missing, run [scripts/download_model.py](scripts/download_model.py) first. Use GPU acceleration only when the configured TorchScript model is known to support it. The tested default is CPU inference.
8. Run without `--delete-originals` first. The script checks duration, required video/audio streams, resolution, H.264 output, and complete MP4 decoding, then writes the base CSV manifest.
9. Spot-check early, middle, and late frames in every finished video. Inspect every delivered Xiaohongshu image for platform marks, account signatures, and adjacent credits. Delete only the exact staging source files that passed technical and visual verification; retain failed sources for retry and audit.
10. Review non-promotional cleaned videos and verified Xiaohongshu posts for beginner-account fit. Score hook strength, completion potential, interaction potential, replication feasibility, and audience breadth or niche viability from 1 to 5. Assign `核心推荐`, `条件型参考`, or `不推荐`, and write the transferable structure, required resources, licensing or skill limits, and any residual cleanup defects.
11. Back up the original generated manifest in the workspace review folder. Move ads, promotional content, and `不推荐` videos out of the delivery folder into separate review directories. Keep core and conditional references in delivery, with recommendation rank and source heat rank clearly distinguished.
12. Rewrite the delivery manifest so its rows match the actual delivered files and post folders. Put the full screening record for every evaluated candidate in a separate CSV. Add a concise report explaining criteria, recommendations, exclusions, evidence, source scope, content types, and residual defects. For each Xiaohongshu image or text post, retain original-ordered images, `正文.md`, and `元数据.json`; copy originals byte-for-byte without re-encoding, and do not package a zip, rar, 7z, or equivalent archive. Validate row counts, file counts, hashes, and that no archive was created.
13. Build the replacement platform folders in the workspace staging area, validate them, then replace only the corresponding platform subfolder in `<Downloads>\codex\YYYY-MM-DD`. Multiple runs on one calendar day share the dated folder. Never overwrite another date and never delete earlier timestamped folders unless the user explicitly requests cleanup.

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
$collection = Join-Path $downloads 'codex\2026-12-15\B站'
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

The optional metadata JSON may be a list of ranking records or an object keyed by source filename. It is matched to source files by exact filename, `video_id`, `bvid`, or `aweme_id`, and supplies the rank, title, creator, upload time, heat value, source URL, and time-window columns in the base CSV manifest. Apply the ad/promotional and suitability columns during editorial curation, then rewrite the final manifest to contain only delivered videos.

For large daily batches, use a verified hardware H.264 encoder to leave CPU capacity for Big-Lama, for example `--video-encoder h264_amf` with the CRF value used as constant QP on AMD GPUs. Keep `libx264` as the portable default, and confirm the hardware encoder works with a short sample before a full run.

Use a separate temporary source directory only for smoke tests. The full job must use the exact downloaded files so the final deletion can be scoped by source filename.

## Deletion gate

Delete watermarked downloads only after all cleaned files decode completely, preserve the source duration, retain the source audio when present, keep the original resolution, use a high-quality H.264 encode, and pass visual spot checks. If any file fails, keep every watermarked source file so the job can be retried or corrected.

Delete only the exact source files processed by the job. Never delete the cleaned collection, unrelated files, or platform-hosted source videos.

When a daily collection fails partway through, preserve staging files and any completed cleaned outputs. Retry the missing downloads or processing steps without replacing earlier successful collections.

## Final response

Link the dated collection folder `<Downloads>\codex\YYYY-MM-DD` and each platform's curated manifest, full screening CSV, and screening report. State the requested target and actual delivered count for Bilibili, Douyin, and Xiaohongshu separately, including any platform that produced zero trustworthy results and its exact blocker. For Xiaohongshu, report how many delivered items are video, image, or text posts, the verification method, and the exact source scope. Name a personalized feed as a sample and never claim it is a global Top list. Report how many candidates were removed as ads or promotional content, how many were excluded as unsuitable, and how many core and conditional recommendations remain. Summarize the best two or three options, their transferable structure, realistic replication requirements, and limits. State whether the 24-hour window was sufficient or the fallback window was used. Confirm that source downloads were deleted only after technical and visual verification, that no archive was created, and disclose any remaining embedded marks, creator signatures, or localized inpainting artifacts. Use verified actual counts when the eligible pool is short and never pad a platform to its target. When third-party content is delivered as reference material, state that the collection does not grant redistribution rights.
