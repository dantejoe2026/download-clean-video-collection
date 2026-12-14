#!/usr/bin/env python3
"""Remove fixed watermark/signature regions and verify a video collection."""

from __future__ import annotations

import argparse
import csv
import json
import os
import shutil
import subprocess
import sys
import time
from concurrent.futures import ProcessPoolExecutor, as_completed
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

import cv2
import numpy as np
import torch

for stream in (sys.stdout, sys.stderr):
    if hasattr(stream, "reconfigure"):
        stream.reconfigure(encoding="utf-8", errors="replace")


VIDEO_EXTENSIONS = {".mp4", ".mkv", ".mov", ".webm", ".flv", ".avi"}
SCRIPT_DIR = Path(__file__).resolve().parent
DEFAULT_MODEL = SCRIPT_DIR.parent / "models" / "big-lama.pt"
_MODEL_CACHE: dict[tuple[str, int], torch.jit.ScriptModule] = {}


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description=(
            "Remove fixed watermark and creator-signature regions with Big-Lama, "
            "encode high-quality H.264 outputs, and verify every result."
        )
    )
    parser.add_argument("source_dir", type=Path)
    parser.add_argument("output_dir", type=Path)
    parser.add_argument(
        "--layout-json",
        type=Path,
        required=True,
        help="JSON object keyed by source filename.",
    )
    parser.add_argument(
        "--metadata-json",
        type=Path,
        help=(
            "Optional JSON list or object with rank, video ID, creator, upload "
            "time, heat, source URL, and time-window metadata."
        ),
    )
    parser.add_argument(
        "--model",
        type=Path,
        default=DEFAULT_MODEL,
        help="TorchScript Big-Lama model.",
    )
    parser.add_argument("--ffmpeg", default="ffmpeg")
    parser.add_argument("--ffprobe", default="ffprobe")
    parser.add_argument("--crf", type=int, default=18)
    parser.add_argument("--preset", default="medium")
    parser.add_argument(
        "--video-encoder",
        default="libx264",
        help=(
            "H.264 encoder supported by FFmpeg, such as libx264 or h264_amf. "
            "The CRF value is used as a constant QP with AMF."
        ),
    )
    parser.add_argument(
        "--infer-interval",
        type=int,
        default=8,
        help=(
            "Run LaMa every N frames for each region. Intermediate frames use "
            "tracked repair pixels. Use 1 for the highest temporal consistency."
        ),
    )
    parser.add_argument(
        "--static-hold",
        action="store_true",
        help=(
            "Reuse the previous repaired region between LaMa inferences. "
            "This is faster for stationary overlays and requires visual review."
        ),
    )
    parser.add_argument(
        "--workers",
        type=int,
        default=1,
        help="Number of videos to process concurrently.",
    )
    parser.add_argument(
        "--delete-originals",
        action="store_true",
        help="Delete exact source files only after every output passes validation.",
    )
    parser.add_argument(
        "--overwrite",
        action="store_true",
        help="Replace existing cleaned files with the same names.",
    )
    return parser.parse_args()


@dataclass(frozen=True)
class RemovalRegion:
    box: tuple[float, float, float, float]
    mode: str = "lama"
    label: str = ""
    color: tuple[int, int, int] | None = None

    @classmethod
    def parse(cls, value: Any) -> "RemovalRegion":
        if isinstance(value, str):
            return cls(box=parse_box(value))
        if not isinstance(value, dict):
            raise ValueError(f"Region must be a box string or object: {value!r}")
        box_value = value.get("box", value.get("box_xywh"))
        if box_value is None:
            raise ValueError(f"Region object has no box: {value!r}")
        mode = str(value.get("mode", "lama"))
        allowed = {
            "lama",
            "lama_sparse",
            "lama_dynamic_sparse",
            "fill_color",
            "sample_down",
            "linear_fill",
        }
        if mode not in allowed:
            raise ValueError(f"Unsupported region mode {mode!r}")
        color = value.get("color")
        if color is not None:
            if not isinstance(color, list) or len(color) != 3:
                raise ValueError("fill_color regions require color=[b,g,r]")
            color = tuple(max(0, min(255, int(part))) for part in color)
        if mode == "fill_color" and color is None:
            raise ValueError("fill_color regions require color=[b,g,r]")
        return cls(
            box=parse_box(box_value),
            mode=mode,
            label=str(value.get("label", "")),
            color=color,
        )


def parse_box(value: Any) -> tuple[float, float, float, float]:
    if isinstance(value, str):
        parts = [float(part.strip()) for part in value.split(",")]
    elif isinstance(value, (list, tuple)) and len(value) == 4:
        parts = [float(part) for part in value]
    else:
        raise ValueError(f"Expected normalized x,y,w,h: {value!r}")
    x, y, w, h = parts
    if min(parts) < 0 or max(parts) > 1:
        raise ValueError(f"Box coordinates must be between 0 and 1: {value!r}")
    if w <= 0 or h <= 0 or x + w > 1.000001 or y + h > 1.000001:
        raise ValueError(f"Box must fit inside the frame: {value!r}")
    return x, y, w, h


@dataclass
class FrameRegion:
    x0: int
    y0: int
    x1: int
    y1: int
    rx0: int
    ry0: int
    rx1: int
    ry1: int
    model_width: int
    model_height: int
    mask: np.ndarray
    alpha: np.ndarray
    spec: RemovalRegion
    prev_source: np.ndarray | None = None
    prev_clean: np.ndarray | None = None
    frame_count: int = 0
    infer_count: int = 0
    tracked_count: int = 0


@dataclass
class TaskConfig:
    model_path: str
    ffmpeg: str
    ffprobe: str
    crf: int
    preset: str
    video_encoder: str
    infer_interval: int
    static_hold: bool
    torch_threads: int
    overwrite: bool


def executable_path(value: str) -> str:
    resolved = shutil.which(value)
    if resolved:
        return resolved
    path = Path(value).expanduser()
    if path.is_file():
        return str(path.resolve())
    raise FileNotFoundError(f"Executable not found: {value}")


def run_command(command: list[str]) -> subprocess.CompletedProcess[str]:
    return subprocess.run(
        command,
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
    )


def probe(ffprobe: str, video_path: Path) -> dict[str, Any]:
    result = run_command(
        [
            ffprobe,
            "-v",
            "error",
            "-show_entries",
            "format=duration,size",
            "-show_entries",
            "stream=index,codec_type,codec_name,width,height,avg_frame_rate,"
            "r_frame_rate,channels,sample_rate",
            "-of",
            "json",
            str(video_path),
        ]
    )
    if result.returncode != 0:
        raise RuntimeError(f"ffprobe failed for {video_path}:\n{result.stderr}")
    return json.loads(result.stdout)


def first_stream(metadata: dict[str, Any], codec_type: str) -> dict[str, Any] | None:
    return next(
        (
            stream
            for stream in metadata.get("streams", [])
            if stream.get("codec_type") == codec_type
        ),
        None,
    )


def video_shape(metadata: dict[str, Any]) -> tuple[int, int]:
    stream = first_stream(metadata, "video")
    if stream is None:
        raise RuntimeError("No video stream found")
    return int(stream["width"]), int(stream["height"])


def frame_rate(metadata: dict[str, Any]) -> str:
    stream = first_stream(metadata, "video")
    if stream is None:
        raise RuntimeError("No video stream found")
    value = stream.get("avg_frame_rate") or stream.get("r_frame_rate")
    if not value or value == "0/0":
        raise RuntimeError("ffprobe could not determine the video frame rate")
    return str(value)


def duration(metadata: dict[str, Any]) -> float:
    try:
        return float(metadata["format"]["duration"])
    except (KeyError, TypeError, ValueError) as error:
        raise RuntimeError("ffprobe did not report a format duration") from error


def round_multiple(value: float, multiple: int, minimum: int) -> int:
    return max(minimum, int(round(value / multiple) * multiple))


def build_regions(
    shape: tuple[int, int],
    specs: list[RemovalRegion],
    model_max_width: int = 896,
    model_max_height: int = 384,
) -> list[FrameRegion]:
    height, width = shape
    regions: list[FrameRegion] = []
    for spec in specs:
        x, y, w, h = spec.box
        bx0 = max(0, round(x * width))
        by0 = max(0, round(y * height))
        bx1 = min(width, round((x + w) * width))
        by1 = min(height, round((y + h) * height))
        if bx1 - bx0 < 8 or by1 - by0 < 8:
            raise RuntimeError(f"Removal region is too small: {spec.box}")

        pad_x = max(8, round((bx1 - bx0) * 0.03))
        pad_y = max(14, round((by1 - by0) * 0.24))
        mx0 = max(0, bx0 - pad_x)
        my0 = max(0, by0 - pad_y)
        mx1 = min(width, bx1 + pad_x)
        my1 = min(height, by1 + pad_y)

        margin_x = max(56, round((mx1 - mx0) * 0.32))
        margin_y = max(48, round((my1 - my0) * 0.90))
        rx0 = max(0, mx0 - margin_x)
        ry0 = max(0, my0 - margin_y)
        rx1 = min(width, mx1 + margin_x)
        ry1 = min(height, my1 + margin_y)
        crop_width = rx1 - rx0
        crop_height = ry1 - ry0

        mask = np.zeros((crop_height, crop_width), np.uint8)
        mask[my0 - ry0 : my1 - ry0, mx0 - rx0 : mx1 - rx0] = 255
        alpha = cv2.GaussianBlur(
            mask.astype(np.float32) / 255,
            (0, 0),
            1.8,
        )[..., None]

        scale = min(
            model_max_width / crop_width,
            model_max_height / crop_height,
            1.0,
        )
        model_width = round_multiple(crop_width * scale, 32, 32)
        model_height = round_multiple(crop_height * scale, 32, 32)
        regions.append(
            FrameRegion(
                x0=bx0,
                y0=by0,
                x1=bx1,
                y1=by1,
                rx0=rx0,
                ry0=ry0,
                rx1=rx1,
                ry1=ry1,
                model_width=model_width,
                model_height=model_height,
                mask=mask,
                alpha=alpha,
                spec=spec,
            )
        )
    return regions


def load_model(model_path: Path, torch_threads: int) -> torch.jit.ScriptModule:
    key = (str(model_path.resolve()), torch_threads)
    if key not in _MODEL_CACHE:
        torch.set_num_threads(torch_threads)
        _MODEL_CACHE[key] = torch.jit.load(
            str(model_path),
            map_location="cpu",
        ).eval()
    return _MODEL_CACHE[key]


def infer_lama(
    model: torch.jit.ScriptModule,
    image: np.ndarray,
    mask: np.ndarray,
    output_width: int,
    output_height: int,
) -> np.ndarray:
    small_image = cv2.resize(
        image,
        (output_width, output_height),
        interpolation=cv2.INTER_AREA,
    )
    small_mask = cv2.resize(
        mask,
        (output_width, output_height),
        interpolation=cv2.INTER_NEAREST,
    )
    image_tensor = (
        torch.from_numpy(cv2.cvtColor(small_image, cv2.COLOR_BGR2RGB))
        .permute(2, 0, 1)
        .unsqueeze(0)
        .float()
        .div_(255.0)
    )
    mask_tensor = (
        torch.from_numpy(small_mask)
        .unsqueeze(0)
        .unsqueeze(0)
        .float()
        .div_(255.0)
    )
    with torch.inference_mode():
        prediction = model(image_tensor, mask_tensor)
    generated = (
        prediction[0]
        .clamp(0, 1)
        .mul(255)
        .permute(1, 2, 0)
        .cpu()
        .numpy()
        .astype(np.uint8)
    )
    generated = cv2.cvtColor(generated, cv2.COLOR_RGB2BGR)
    return cv2.resize(
        generated,
        (image.shape[1], image.shape[0]),
        interpolation=cv2.INTER_CUBIC,
    )


def track_previous_repair(
    region: FrameRegion,
    current_crop: np.ndarray,
) -> np.ndarray | None:
    if region.prev_source is None or region.prev_clean is None:
        return None
    previous_source = region.prev_source
    if previous_source.shape != current_crop.shape:
        return None
    previous_gray = cv2.cvtColor(previous_source, cv2.COLOR_BGR2GRAY)
    current_gray = cv2.cvtColor(current_crop, cv2.COLOR_BGR2GRAY)
    feature_mask = np.where(region.mask > 0, 0, 255).astype(np.uint8)
    points = cv2.goodFeaturesToTrack(
        previous_gray,
        maxCorners=300,
        qualityLevel=0.01,
        minDistance=7,
        mask=feature_mask,
        blockSize=7,
    )
    if points is None or len(points) < 8:
        return None
    tracked, status, _ = cv2.calcOpticalFlowPyrLK(
        previous_gray,
        current_gray,
        points,
        None,
        winSize=(21, 21),
        maxLevel=3,
        criteria=(
            cv2.TERM_CRITERIA_EPS | cv2.TERM_CRITERIA_COUNT,
            30,
            0.01,
        ),
    )
    if tracked is None:
        return None
    good = status.reshape(-1) == 1
    old_points = points.reshape(-1, 2)[good]
    new_points = tracked.reshape(-1, 2)[good]
    if len(old_points) < 8:
        return None
    affine, _ = cv2.estimateAffinePartial2D(
        old_points,
        new_points,
        method=cv2.LMEDS,
        ransacReprojThreshold=2.0,
        maxIters=1000,
        confidence=0.995,
        refineIters=10,
    )
    if affine is None:
        return None
    width = current_crop.shape[1]
    height = current_crop.shape[0]
    warped_clean = cv2.warpAffine(
        region.prev_clean,
        affine,
        (width, height),
        flags=cv2.INTER_LINEAR,
        borderMode=cv2.BORDER_REFLECT,
    )
    warped_source = cv2.warpAffine(
        previous_source,
        affine,
        (width, height),
        flags=cv2.INTER_LINEAR,
        borderMode=cv2.BORDER_REFLECT,
    )
    valid = region.mask == 0
    difference = np.abs(
        current_gray.astype(np.int16)
        - cv2.cvtColor(warped_source, cv2.COLOR_BGR2GRAY).astype(np.int16)
    )
    if not valid.any():
        return None
    mean_difference = float(np.mean(difference[valid]))
    changed_ratio = float(np.mean(difference[valid] > 12))
    if mean_difference > 7.0 or changed_ratio > 0.12:
        return None
    return warped_clean


def feather_alpha(shape: tuple[int, int], feather: int = 4) -> np.ndarray:
    height, width = shape
    mask = np.full((height, width), 255, np.uint8)
    feather = min(feather, max(1, min(height, width) // 4))
    mask[:feather, :] = 0
    mask[-feather:, :] = 0
    mask[:, :feather] = 0
    mask[:, -feather:] = 0
    return cv2.GaussianBlur(mask.astype(np.float32) / 255, (0, 0), 1.6)[..., None]


def highlight_stroke_mask(
    crop: np.ndarray,
    allowed_mask: np.ndarray,
) -> np.ndarray:
    """Detect small bright strokes inside an allowed overlay area."""
    gray = cv2.cvtColor(crop, cv2.COLOR_BGR2GRAY)
    background = cv2.GaussianBlur(gray, (0, 0), sigmaX=5.0, sigmaY=5.0)
    bright = cv2.subtract(gray, background)
    _, mask = cv2.threshold(bright, 5, 255, cv2.THRESH_BINARY)
    mask = cv2.bitwise_and(mask, allowed_mask)
    kernel = np.ones((3, 3), np.uint8)
    mask = cv2.morphologyEx(mask, cv2.MORPH_CLOSE, kernel)
    mask = cv2.dilate(mask, kernel, iterations=2)
    return cv2.bitwise_and(mask, allowed_mask)


def sparse_highlight_mask(
    crop: np.ndarray,
    allowed_mask: np.ndarray,
) -> np.ndarray:
    """Return a sparse overlay mask, falling back to the configured region."""
    mask = highlight_stroke_mask(crop, allowed_mask)
    allowed_pixels = int(np.count_nonzero(allowed_mask))
    if np.count_nonzero(mask) < max(24, round(allowed_pixels * 0.002)):
        return allowed_mask.copy()
    return mask


def small_highlight_mask(
    crop: np.ndarray,
    allowed_mask: np.ndarray,
) -> np.ndarray:
    """Detect small transient overlay strokes while avoiding large captions."""
    mask = highlight_stroke_mask(crop, allowed_mask)
    component_count, labels, stats, _ = cv2.connectedComponentsWithStats(
        mask,
        connectivity=8,
    )
    if component_count <= 1:
        return np.zeros_like(mask)

    max_height = max(12, round(crop.shape[0] * 0.35))
    max_width = max(12, round(crop.shape[1] * 0.25))
    filtered = np.zeros_like(mask)
    for label in range(1, component_count):
        _, _, width, height, area = stats[label]
        if height <= max_height and width <= max_width and area >= 4:
            filtered[labels == label] = 255
    if not np.any(filtered):
        return filtered
    return cv2.dilate(filtered, np.ones((3, 3), np.uint8), iterations=1)


def estimate_static_sparse_mask(source: Path, region: FrameRegion) -> np.ndarray:
    """Estimate a fixed overlay stroke mask from samples across the video."""
    capture = cv2.VideoCapture(str(source))
    if not capture.isOpened():
        raise RuntimeError(f"Could not open video for sparse-mask sampling: {source}")
    frame_count = int(capture.get(cv2.CAP_PROP_FRAME_COUNT))
    if frame_count <= 0:
        capture.release()
        raise RuntimeError(f"Could not determine frame count: {source}")

    sample_count = min(36, max(12, frame_count // 150))
    positions = np.linspace(0.04, 0.96, sample_count)
    frequencies = np.zeros(region.mask.shape, np.float32)
    samples = 0
    for position in positions:
        capture.set(cv2.CAP_PROP_POS_FRAMES, int(frame_count * position))
        ok, frame = capture.read()
        if not ok:
            continue
        crop = frame[region.ry0 : region.ry1, region.rx0 : region.rx1]
        if crop.shape[:2] != region.mask.shape:
            continue
        detected = highlight_stroke_mask(crop, region.mask)
        frequencies += detected > 0
        samples += 1
    capture.release()

    if samples == 0:
        raise RuntimeError(f"Could not sample sparse overlay mask: {source}")
    required = max(2, round(samples * 0.30))
    mask = np.where(frequencies >= required, 255, 0).astype(np.uint8)
    mask = cv2.dilate(mask, np.ones((3, 3), np.uint8), iterations=1)
    mask = cv2.bitwise_and(mask, region.mask)
    allowed_pixels = int(np.count_nonzero(region.mask))
    if np.count_nonzero(mask) < max(24, round(allowed_pixels * 0.002)):
        raise RuntimeError(
            f"Stationary overlay strokes were not detected: {source.name}"
        )
    return mask


def direct_repair(frame: np.ndarray, region: FrameRegion) -> np.ndarray:
    target = frame[region.y0 : region.y1, region.x0 : region.x1]
    mode = region.spec.mode
    if mode == "fill_color":
        repaired = np.empty_like(target)
        repaired[:] = region.spec.color
    elif mode == "sample_down":
        height, width = target.shape[:2]
        shift = max(12, round(height * 0.75))
        source_y0 = min(frame.shape[0] - height, region.y1 + shift)
        if source_y0 < 0:
            source_y0 = max(0, region.y0 - height - shift)
        repaired = frame[
            source_y0 : source_y0 + height,
            region.x0 : region.x1,
        ].copy()
        if repaired.shape[:2] != target.shape[:2]:
            repaired = cv2.resize(
                repaired,
                (width, height),
                interpolation=cv2.INTER_LINEAR,
            )
    elif mode == "linear_fill":
        height, width = target.shape[:2]
        above_y0 = max(0, region.y0 - 3)
        above_y1 = max(1, region.y0)
        below_y0 = min(frame.shape[0] - 1, region.y1)
        below_y1 = min(frame.shape[0], region.y1 + 3)
        above = frame[
            above_y0:above_y1,
            region.x0 : region.x1,
        ].astype(np.float32).mean(axis=0)
        below = frame[
            below_y0:below_y1,
            region.x0 : region.x1,
        ].astype(np.float32).mean(axis=0)
        weights = np.linspace(0, 1, height, dtype=np.float32)[:, None, None]
        repaired = above[None, :, :] * (1 - weights) + below[None, :, :] * weights
        repaired = np.clip(repaired, 0, 255).astype(np.uint8)
    else:
        raise RuntimeError(f"Direct repair called for mode {mode!r}")
    alpha = feather_alpha(target.shape[:2])
    edge = min(4, alpha.shape[0], alpha.shape[1])
    if region.x0 == 0:
        alpha[:, :edge] = 1.0
    if region.x1 == frame.shape[1]:
        alpha[:, -edge:] = 1.0
    if region.y0 == 0:
        alpha[:edge, :] = 1.0
    if region.y1 == frame.shape[0]:
        alpha[-edge:, :] = 1.0
    return np.clip(
        repaired.astype(np.float32) * alpha
        + target.astype(np.float32) * (1 - alpha),
        0,
        255,
    ).astype(np.uint8)


def repair_frame(
    frame: np.ndarray,
    regions: list[FrameRegion],
    model: torch.jit.ScriptModule,
    infer_interval: int,
    static_hold: bool,
) -> np.ndarray:
    result = frame.copy()
    for region in regions:
        if region.spec.mode not in {
            "lama",
            "lama_sparse",
            "lama_dynamic_sparse",
        }:
            result[
                region.y0 : region.y1,
                region.x0 : region.x1,
            ] = direct_repair(frame, region)
            continue

        crop = frame[region.ry0 : region.ry1, region.rx0 : region.rx1]
        region.frame_count += 1
        repaired: np.ndarray | None = None
        if region.spec.mode == "lama_dynamic_sparse":
            dynamic_mask = small_highlight_mask(crop, region.mask)
            dynamic_alpha = cv2.GaussianBlur(
                dynamic_mask.astype(np.float32) / 255,
                (0, 0),
                1.2,
            )[..., None]
        else:
            dynamic_mask = region.mask
            dynamic_alpha = region.alpha
        if region.frame_count % infer_interval != 0:
            if static_hold and region.prev_clean is not None:
                repaired = region.prev_clean
            else:
                repaired = track_previous_repair(region, crop)

        if repaired is None:
            repaired = infer_lama(
                model,
                crop,
                dynamic_mask,
                region.model_width,
                region.model_height,
            )
            region.infer_count += 1
        else:
            region.tracked_count += 1

        target = result[region.ry0 : region.ry1, region.rx0 : region.rx1]
        blended = (
            repaired.astype(np.float32) * dynamic_alpha
            + target.astype(np.float32) * (1 - dynamic_alpha)
        )
        result[region.ry0 : region.ry1, region.rx0 : region.rx1] = np.clip(
            blended,
            0,
            255,
        ).astype(np.uint8)
        region.prev_source = crop.copy()
        region.prev_clean = repaired.copy()
    return result


def load_layout(path: Path, sources: list[Path]) -> dict[str, list[RemovalRegion]]:
    try:
        raw_layouts = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as error:
        raise RuntimeError(f"Could not read layout JSON {path}: {error}") from error
    if not isinstance(raw_layouts, dict):
        raise RuntimeError("Layout JSON must be an object keyed by filename")
    expected_names = {source.name for source in sources}
    unknown_names = sorted(set(raw_layouts) - expected_names)
    missing_names = sorted(expected_names - set(raw_layouts))
    if unknown_names:
        raise RuntimeError("Unknown filenames in layout: " + ", ".join(unknown_names))
    if missing_names:
        raise RuntimeError("Missing filenames in layout: " + ", ".join(missing_names))

    layouts: dict[str, list[RemovalRegion]] = {}
    for name, value in raw_layouts.items():
        if not isinstance(value, dict):
            raise RuntimeError(f"Layout for {name!r} must be an object")
        raw_regions = value.get("regions", value.get("boxes"))
        if not isinstance(raw_regions, list) or not raw_regions:
            raise RuntimeError(f"Layout for {name!r} needs a non-empty regions list")
        layouts[name] = [RemovalRegion.parse(item) for item in raw_regions]
    return layouts


def unique_output_paths(
    sources: list[Path],
    output_dir: Path,
) -> dict[Path, Path]:
    mapping = {source: output_dir / f"{source.stem}.mp4" for source in sources}
    if len(set(mapping.values())) != len(mapping):
        raise RuntimeError("Multiple source files map to one cleaned filename")
    return mapping


def load_manifest_metadata(path: Path | None) -> list[dict[str, Any]]:
    if path is None:
        return []
    try:
        value = json.loads(path.expanduser().resolve().read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as error:
        raise RuntimeError(f"Could not read metadata JSON {path}: {error}") from error
    if isinstance(value, dict):
        items = []
        for source_name, item in value.items():
            if not isinstance(item, dict):
                raise RuntimeError(
                    f"Metadata for {source_name!r} must be a JSON object"
                )
            items.append({"source_name": source_name, **item})
        return items
    if isinstance(value, list) and all(isinstance(item, dict) for item in value):
        return value
    raise RuntimeError("Metadata JSON must be an object or a list of objects")


def metadata_for_source(
    source_name: str,
    items: list[dict[str, Any]],
) -> dict[str, Any]:
    exact = [
        item
        for item in items
        if str(item.get("source_name", item.get("filename", ""))) == source_name
    ]
    if exact:
        return exact[0]

    identifier_keys = ("video_id", "bvid", "aweme_id", "vid")
    matching = []
    for item in items:
        for key in identifier_keys:
            identifier = str(item.get(key, "")).strip()
            if identifier and identifier in source_name:
                matching.append(item)
                break
    if len(matching) == 1:
        return matching[0]
    if len(matching) > 1:
        raise RuntimeError(f"Multiple metadata rows match source {source_name!r}")
    return {}


def enrich_manifest_row(
    row: dict[str, Any],
    metadata: dict[str, Any],
) -> dict[str, Any]:
    def first(*keys: str) -> Any:
        for key in keys:
            value = metadata.get(key)
            if value is not None and value != "":
                return value
        return ""

    descriptive = {
        "rank": first("selection_rank", "rank"),
        "video_id": first("bvid", "aweme_id", "video_id", "vid"),
        "title": first("title", "caption", "description"),
        "creator": first("author", "creator", "nickname"),
        "upload_time": first("pubdate", "upload_time", "create_time"),
        "heat_value": first("view_count", "heat", "digg_count"),
        "source_url": first("url", "source_url"),
        "time_window": first("window", "time_window"),
    }
    return {**descriptive, **row}


def full_decode_check(ffmpeg: str, path: Path) -> None:
    result = run_command(
        [
            ffmpeg,
            "-v",
            "error",
            "-i",
            str(path),
            "-map",
            "0:v:0",
            "-map",
            "0:a?",
            "-f",
            "null",
            "-",
        ]
    )
    if result.returncode != 0 or result.stderr.strip():
        raise RuntimeError(
            f"Full decode check failed for {path.name}:\n{result.stderr}"
        )


def validate_output(
    source_metadata: dict[str, Any],
    output_metadata: dict[str, Any],
    output: Path,
    ffmpeg: str,
) -> None:
    source_duration = duration(source_metadata)
    output_duration = duration(output_metadata)
    tolerance = max(0.5, source_duration * 0.003)
    if abs(output_duration - source_duration) > tolerance:
        raise RuntimeError(
            f"Duration mismatch for {output.name}: "
            f"source={source_duration:.3f}s output={output_duration:.3f}s"
        )
    if first_stream(output_metadata, "video") is None:
        raise RuntimeError(f"Output has no video stream: {output.name}")
    if (
        first_stream(source_metadata, "audio") is not None
        and first_stream(output_metadata, "audio") is None
    ):
        raise RuntimeError(f"Output lost its audio stream: {output.name}")
    if video_shape(source_metadata) != video_shape(output_metadata):
        raise RuntimeError(f"Output resolution changed: {output.name}")
    if first_stream(output_metadata, "video").get("codec_name") != "h264":
        raise RuntimeError(f"Output is not H.264: {output.name}")
    full_decode_check(ffmpeg, output)


def process_one(
    source: Path,
    output: Path,
    specs: list[RemovalRegion],
    config: TaskConfig,
) -> dict[str, Any]:
    source_metadata = probe(config.ffprobe, source)
    width, height = video_shape(source_metadata)
    source_duration = duration(source_metadata)
    source_rate = frame_rate(source_metadata)
    regions = build_regions((height, width), specs)
    for region in regions:
        if region.spec.mode != "lama_sparse":
            continue
        region.mask = estimate_static_sparse_mask(source, region)
        region.alpha = cv2.GaussianBlur(
            region.mask.astype(np.float32) / 255,
            (0, 0),
            1.2,
        )[..., None]
    model = load_model(Path(config.model_path), config.torch_threads)

    output.parent.mkdir(parents=True, exist_ok=True)
    partial = output.with_name(f"{output.stem}.partial.mp4")
    log_path = output.with_name(f"{output.stem}.ffmpeg.log")
    if partial.exists():
        partial.unlink()
    if output.exists() and not config.overwrite:
        raise RuntimeError(
            f"Cleaned output already exists: {output}. Pass --overwrite to replace it."
        )

    decoder = [
        config.ffmpeg,
        "-v",
        "error",
        "-i",
        str(source),
        "-map",
        "0:v:0",
        "-f",
        "rawvideo",
        "-pix_fmt",
        "bgr24",
        "pipe:1",
    ]
    if config.video_encoder == "h264_amf":
        video_options = [
            "-c:v",
            "h264_amf",
            "-quality",
            "quality",
            "-rc",
            "cqp",
            "-qp_i",
            str(config.crf),
            "-qp_p",
            str(min(51, config.crf + 2)),
            "-qp_b",
            str(min(51, config.crf + 4)),
        ]
    else:
        video_options = [
            "-c:v",
            config.video_encoder,
            "-preset",
            config.preset,
            "-crf",
            str(config.crf),
        ]
    encoder = [
        config.ffmpeg,
        "-y",
        "-v",
        "error",
        "-f",
        "rawvideo",
        "-pix_fmt",
        "bgr24",
        "-s",
        f"{width}x{height}",
        "-framerate",
        source_rate,
        "-i",
        "pipe:0",
        "-i",
        str(source),
        "-map",
        "0:v:0",
        "-map",
        "1:a?",
        *video_options,
        "-pix_fmt",
        "yuv420p",
        "-c:a",
        "copy",
        "-map_metadata",
        "1",
        "-movflags",
        "+faststart",
        str(partial),
    ]

    print(f"[clean] {source.name}", flush=True)
    started = time.perf_counter()
    decode_process = subprocess.Popen(
        decoder,
        stdout=subprocess.PIPE,
        stderr=subprocess.DEVNULL,
    )
    with log_path.open("wb") as error_log:
        encode_process = subprocess.Popen(
            encoder,
            stdin=subprocess.PIPE,
            stderr=error_log,
        )
        frame_size = width * height * 3
        frame_number = 0
        try:
            assert decode_process.stdout is not None
            assert encode_process.stdin is not None
            while True:
                data = decode_process.stdout.read(frame_size)
                if len(data) != frame_size:
                    break
                frame = np.frombuffer(data, np.uint8).reshape(height, width, 3).copy()
                cleaned = repair_frame(
                    frame,
                    regions,
                    model,
                    config.infer_interval,
                    config.static_hold,
                )
                encode_process.stdin.write(cleaned.tobytes())
                frame_number += 1
                if frame_number % 300 == 0:
                    elapsed = time.perf_counter() - started
                    print(
                        f"  {source.name}: {frame_number} frames, {elapsed:.1f}s",
                        flush=True,
                    )
        except Exception:
            encode_process.kill()
            decode_process.kill()
            raise
        finally:
            if encode_process.stdin and not encode_process.stdin.closed:
                encode_process.stdin.close()
            encode_process.wait()
            decode_process.wait()

    if decode_process.returncode != 0 or encode_process.returncode != 0:
        if partial.exists():
            partial.unlink()
        details = log_path.read_text(encoding="utf-8", errors="replace")
        raise RuntimeError(f"ffmpeg failed for {source.name}:\n{details}")
    if frame_number == 0:
        partial.unlink()
        raise RuntimeError(f"No frames decoded from {source.name}")

    output_metadata = probe(config.ffprobe, partial)
    validate_output(source_metadata, output_metadata, partial, config.ffmpeg)
    if output.exists():
        output.unlink()
    partial.replace(output)
    log_path.unlink(missing_ok=True)

    elapsed = time.perf_counter() - started
    print(
        f"[verified] {output.name} ({frame_number} frames, {elapsed:.1f}s)",
        flush=True,
    )
    return {
        "source_name": source.name,
        "output_name": output.name,
        "duration_seconds": round(duration(output_metadata), 3),
        "source_duration_seconds": round(source_duration, 3),
        "resolution": f"{width}x{height}",
        "source_video_codec": first_stream(source_metadata, "video").get(
            "codec_name",
            "",
        ),
        "output_video_codec": first_stream(output_metadata, "video").get(
            "codec_name",
            "",
        ),
        "source_audio_codec": (
            first_stream(source_metadata, "audio") or {}
        ).get("codec_name", ""),
        "output_audio_codec": (
            first_stream(output_metadata, "audio") or {}
        ).get("codec_name", ""),
        "frames": frame_number,
        "regions": "; ".join(
            f"{region.spec.mode}:{region.spec.box}:{region.spec.label}"
            for region in regions
        ),
        "lama_inferences": sum(region.infer_count for region in regions),
        "tracked_frames": sum(region.tracked_count for region in regions),
        "size_mb": round(output.stat().st_size / 1024 / 1024, 3),
        "processing_seconds": round(elapsed, 1),
        "status": "verified",
    }


def process_task(payload: dict[str, Any]) -> dict[str, Any]:
    config = TaskConfig(**payload["config"])
    specs = [RemovalRegion.parse(item) for item in payload["regions"]]
    return process_one(
        Path(payload["source"]),
        Path(payload["output"]),
        specs,
        config,
    )


def write_manifest(output_dir: Path, rows: list[dict[str, Any]]) -> Path:
    manifest = output_dir / "合集清单.csv"
    temporary = manifest.with_suffix(".csv.partial")
    with temporary.open("w", encoding="utf-8-sig", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=list(rows[0]))
        writer.writeheader()
        writer.writerows(rows)
    temporary.replace(manifest)
    return manifest


def main() -> int:
    args = parse_args()
    source_dir = args.source_dir.expanduser().resolve()
    output_dir = args.output_dir.expanduser().resolve()
    layout_path = args.layout_json.expanduser().resolve()
    metadata_path = args.metadata_json.expanduser().resolve() if args.metadata_json else None
    model_path = args.model.expanduser().resolve()
    if not source_dir.is_dir():
        raise RuntimeError(f"Source directory does not exist: {source_dir}")
    if source_dir == output_dir:
        raise RuntimeError("Source and output directories must be different")
    if not layout_path.is_file():
        raise RuntimeError(f"Layout JSON does not exist: {layout_path}")
    if not model_path.is_file():
        raise RuntimeError(f"Big-Lama model does not exist: {model_path}")
    if args.infer_interval < 1:
        raise RuntimeError("--infer-interval must be at least 1")
    if args.workers < 1:
        raise RuntimeError("--workers must be at least 1")

    ffmpeg = executable_path(args.ffmpeg)
    ffprobe = executable_path(args.ffprobe)
    sources = sorted(
        path
        for path in source_dir.rglob("*")
        if path.is_file() and path.suffix.lower() in VIDEO_EXTENSIONS
    )
    if not sources:
        raise RuntimeError(f"No supported videos found in {source_dir}")
    if len({source.name for source in sources}) != len(sources):
        raise RuntimeError("Source filenames must be unique across subdirectories")

    output_dir.mkdir(parents=True, exist_ok=True)
    outputs = unique_output_paths(sources, output_dir)
    existing = [path for path in outputs.values() if path.exists()]
    if existing and not args.overwrite:
        raise RuntimeError(
            "Cleaned outputs already exist: "
            + ", ".join(path.name for path in existing)
            + ". Pass --overwrite only for an intentional replacement."
        )

    layouts = load_layout(layout_path, sources)
    metadata_items = load_manifest_metadata(metadata_path)
    torch_threads = max(1, (os.cpu_count() or 4) // args.workers)
    config = TaskConfig(
        model_path=str(model_path),
        ffmpeg=ffmpeg,
        ffprobe=ffprobe,
        crf=args.crf,
        preset=args.preset,
        video_encoder=args.video_encoder,
        infer_interval=args.infer_interval,
        static_hold=args.static_hold,
        torch_threads=torch_threads,
        overwrite=args.overwrite,
    )
    payloads = [
        {
            "source": str(source),
            "output": str(outputs[source]),
            "regions": [
                {
                    "box": region.box,
                    "mode": region.mode,
                    "label": region.label,
                    "color": list(region.color) if region.color else None,
                }
                for region in layouts[source.name]
            ],
            "config": config.__dict__,
        }
        for source in sources
    ]

    rows_by_source: dict[Path, dict[str, Any]] = {}
    try:
        if args.workers == 1:
            for payload in payloads:
                source = Path(payload["source"])
                rows_by_source[source] = process_task(payload)
        else:
            with ProcessPoolExecutor(max_workers=args.workers) as executor:
                futures = {
                    executor.submit(process_task, payload): Path(payload["source"])
                    for payload in payloads
                }
                for future in as_completed(futures):
                    source = futures[future]
                    rows_by_source[source] = future.result()
    except Exception:
        print(
            "Processing stopped. No watermarked source files were deleted.",
            file=sys.stderr,
        )
        raise

    rows = [
        enrich_manifest_row(
            rows_by_source[source],
            metadata_for_source(source.name, metadata_items),
        )
        for source in sources
    ]
    manifest = write_manifest(output_dir, rows)
    if args.delete_originals:
        for source in sources:
            source.unlink()
        print(f"[deleted] {len(sources)} verified watermarked files", flush=True)

    print(f"[complete] {len(rows)} videos verified", flush=True)
    print(f"[collection] {output_dir}", flush=True)
    print(f"[manifest] {manifest}", flush=True)
    return 0


if __name__ == "__main__":
    try:
        raise SystemExit(main())
    except Exception as error:
        print(f"ERROR: {error}", file=sys.stderr)
        raise SystemExit(1)
