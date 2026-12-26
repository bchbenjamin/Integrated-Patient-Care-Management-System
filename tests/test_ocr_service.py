import io
import pytest
from PIL import Image
from app.services.ocr_service import process_uploaded_file, extract_text_from_pdf


def test_rejects_empty_upload():
    with pytest.raises(ValueError, match="empty"):
        process_uploaded_file(b"")


def test_rejects_unknown_file_signature():
    with pytest.raises(ValueError, match="invalid or unreadable"):
        process_uploaded_file(b"not an image or PDF")


def test_rejects_pdf_without_pdf_signature():
    with pytest.raises(ValueError, match="invalid"):
        extract_text_from_pdf(b"not a pdf")


def test_accepts_valid_png_and_returns_text():
    image = Image.new("RGB", (600, 140), "white")
    output = io.BytesIO()
    image.save(output, format="PNG")
    # Tesseract may return an empty string for a blank page; it must not crash.
    result = process_uploaded_file(output.getvalue(), "fake.pdf", "application/pdf")
    assert isinstance(result, str)


def test_handwriting_runtime_is_not_loaded_when_disabled(monkeypatch):
    from app.services.ocr_service import _load_handwriting_model

    monkeypatch.setenv("OCR_RUNTIME_ENABLED", "false")
    monkeypatch.setenv("HANDWRITING_OCR_MODEL", "/models/test-handwriting-model")
    _load_handwriting_model.cache_clear()
    try:
        assert _load_handwriting_model() is None
    finally:
        _load_handwriting_model.cache_clear()


def test_tiff_upload_is_rejected_before_pillow_image_processing():
    import io

    import pytest
    from PIL import Image

    from app.services.ocr_service import process_uploaded_file

    buffer = io.BytesIO()
    Image.new("I", (1, 1), -2147483648).save(buffer, format="TIFF")
    with pytest.raises(ValueError, match="invalid or unreadable|Unsupported image format"):
        process_uploaded_file(buffer.getvalue(), filename="crafted.tiff", content_type="image/tiff")
