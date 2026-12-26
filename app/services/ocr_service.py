"""Bounded OCR. Handwriting outputs are candidates and require clinician verification."""

from __future__ import annotations
import io
import os
import logging
from functools import lru_cache
from PIL import Image, ImageFilter, ImageOps, UnidentifiedImageError

MAX_UPLOAD_BYTES = int(os.getenv("MAX_UPLOAD_BYTES", str(12 * 1024 * 1024)))
MAX_IMAGE_PIXELS = 20_000_000
MAX_PDF_PAGES = 10
Image.MAX_IMAGE_PIXELS = MAX_IMAGE_PIXELS


def _open_image(data: bytes) -> Image.Image:
    try:
        image = Image.open(io.BytesIO(data), formats=("JPEG", "PNG", "WEBP"))
        if image.format not in {"JPEG", "PNG", "WEBP"}:
            raise ValueError("Unsupported image format. Use JPEG, PNG or WebP.")
        image.verify()
        image = Image.open(io.BytesIO(data), formats=("JPEG", "PNG", "WEBP"))
        if image.width * image.height > MAX_IMAGE_PIXELS:
            raise ValueError("Image dimensions exceed the processing limit.")
        if image.mode == "I":
            raise ValueError("32-bit integer image modes are not accepted.")
        return image.convert("RGB")
    except (UnidentifiedImageError, OSError) as exc:
        raise ValueError("The uploaded image is invalid or unreadable.") from exc


def _tesseract(image: Image.Image) -> str:
    import pytesseract

    gray = ImageOps.autocontrast(ImageOps.grayscale(image)).filter(ImageFilter.SHARPEN)
    results = [
        pytesseract.image_to_string(gray, lang="eng", config=f"--oem 1 --psm {mode}") for mode in (6, 11)
    ]
    return max(results, key=lambda item: len(item.strip())).strip()


@lru_cache(maxsize=1)
def _load_handwriting_model():
    enabled = os.getenv("OCR_RUNTIME_ENABLED", "false").strip().lower() in {"1", "true", "yes"}
    model_path = os.getenv("HANDWRITING_OCR_MODEL", "").strip()
    if not enabled or not model_path:
        return None
    from transformers import TrOCRProcessor, VisionEncoderDecoderModel
    import torch

    torch.set_num_threads(max(1, int(os.getenv("OCR_THREADS", "1"))))
    processor = TrOCRProcessor.from_pretrained(model_path, local_files_only=True, use_fast=False)
    model = VisionEncoderDecoderModel.from_pretrained(model_path, local_files_only=True)
    model.eval()
    return processor, model


def _handwriting_candidate(image: Image.Image) -> str:
    loaded = _load_handwriting_model()
    if loaded is None:
        return ""
    import torch

    processor, model = loaded
    pixels = processor(images=image, return_tensors="pt").pixel_values
    with torch.inference_mode():
        tokens = model.generate(
            pixels, max_new_tokens=int(os.getenv("OCR_MAX_NEW_TOKENS", "32")), num_beams=1
        )
    return processor.batch_decode(tokens, skip_special_tokens=True)[0].strip()


def _handwriting_word_candidates(image: Image.Image) -> list[dict]:
    """Use Tesseract only for word boxes; TrOCR was fine-tuned on word crops."""
    if _load_handwriting_model() is None:
        return []
    import pytesseract
    from pytesseract import Output

    gray = ImageOps.autocontrast(ImageOps.grayscale(image))
    data = pytesseract.image_to_data(gray, lang="eng", config="--oem 1 --psm 11", output_type=Output.DICT)
    words = []
    for index, raw_text in enumerate(data["text"]):
        text = raw_text.strip()
        try:
            confidence = float(data["conf"][index])
        except (TypeError, ValueError):
            continue
        if not text or confidence < 0:
            continue
        left, top = int(data["left"][index]), int(data["top"][index])
        width, height = int(data["width"][index]), int(data["height"][index])
        if width < 8 or height < 8:
            continue
        words.append((confidence, text, left, top, width, height))
    words.sort(key=lambda item: item[0])
    candidates = []
    limit = max(1, min(40, int(os.getenv("OCR_MAX_WORDS", "12"))))
    for confidence, text, left, top, width, height in words[:limit]:
        pad = max(2, int(min(width, height) * 0.12))
        crop = image.crop(
            (
                max(0, left - pad),
                max(0, top - pad),
                min(image.width, left + width + pad),
                min(image.height, top + height + pad),
            )
        )
        candidate = _handwriting_candidate(crop)
        if candidate:
            candidates.append(
                {
                    "source_text": text,
                    "candidate_text": candidate,
                    "tesseract_confidence": round(confidence, 1),
                    "box": [left, top, width, height],
                }
            )
    return candidates


def extract_text_from_image(image_bytes: bytes) -> str:
    image = _open_image(image_bytes)
    printed = _tesseract(image)
    if os.getenv("HANDWRITING_OCR_MODEL", "").strip():
        try:
            candidates = _handwriting_word_candidates(image)
            if candidates:
                lines = [
                    "Medicine-name candidates only — unverified; do not use for strength, dosage or frequency:"
                ]
                for item in candidates:
                    lines.append(
                        f"- Tesseract '{item['source_text']}' (confidence {item['tesseract_confidence']}) "
                        f"→ TrOCR candidate '{item['candidate_text']}'"
                    )
                return "Printed OCR candidate — verify:\n" + printed + "\n\n" + "\n".join(lines)
        except Exception:
            logging.getLogger(__name__).exception("Optional handwriting OCR failed")
    return printed


def extract_text_from_pdf(pdf_bytes: bytes) -> str:
    if not pdf_bytes.startswith(b"%PDF-"):
        raise ValueError("The uploaded PDF is invalid.")
    import fitz

    doc = fitz.open(stream=pdf_bytes, filetype="pdf")
    try:
        if doc.page_count > MAX_PDF_PAGES:
            raise ValueError(f"PDF exceeds the {MAX_PDF_PAGES}-page limit.")
        parts = []
        for index, page in enumerate(doc):
            text = page.get_text().strip()
            if not text:
                render_scale = 200 / 72
                estimated_pixels = page.rect.width * page.rect.height * render_scale**2
                if estimated_pixels > MAX_IMAGE_PIXELS:
                    raise ValueError("PDF page dimensions exceed the processing limit.")
                pixmap = page.get_pixmap(dpi=200, alpha=False)
                if pixmap.width * pixmap.height > MAX_IMAGE_PIXELS:
                    raise ValueError("Rendered PDF page exceeds the processing limit.")
                text = extract_text_from_image(pixmap.tobytes("png"))
            if text:
                parts.append(f"--- Page {index + 1} ---\n{text}")
        return "\n\n".join(parts) if parts else "No text could be extracted."
    finally:
        doc.close()


def process_uploaded_file(file_bytes: bytes, filename: str = "upload", content_type: str = "") -> str:
    if not file_bytes:
        raise ValueError("The uploaded file is empty.")
    if len(file_bytes) > MAX_UPLOAD_BYTES:
        raise ValueError("The uploaded file exceeds the size limit.")
    if file_bytes.startswith(b"%PDF-"):
        return extract_text_from_pdf(file_bytes)
    _open_image(file_bytes)  # Validate actual format and dimensions, not client MIME metadata.
    return extract_text_from_image(file_bytes)
