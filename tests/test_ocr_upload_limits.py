import io
import pytest
from PIL import Image
from app.services.ocr_service import process_uploaded_file


def test_tiff_is_rejected_by_decoder_allowlist():
    data = io.BytesIO()
    Image.new("I", (2, 2), -1).save(data, format="TIFF")
    with pytest.raises(ValueError):
        process_uploaded_file(data.getvalue(), "upload.tiff", "image/tiff")


def test_supported_png_is_accepted():
    data = io.BytesIO()
    Image.new("RGB", (16, 16), "white").save(data, format="PNG")
    # The Tesseract binary is present in the runtime test image.
    result = process_uploaded_file(data.getvalue(), "upload.png", "image/png")
    assert isinstance(result, str)
