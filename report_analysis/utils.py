import os
import re
import shutil
from io import BytesIO

import pymupdf
import pytesseract
from PIL import Image, ImageEnhance, ImageFilter, ImageOps


# Configure Tesseract installation path on Windows if present
_WINDOWS_TESSERACT = r"C:\Program Files\Tesseract-OCR\tesseract.exe"
if os.path.exists(_WINDOWS_TESSERACT):
    pytesseract.pytesseract.tesseract_cmd = _WINDOWS_TESSERACT
elif shutil.which("tesseract"):
    pytesseract.pytesseract.tesseract_cmd = shutil.which("tesseract")


def _alnum_count(text: str) -> int:
    return len(re.findall(r"[A-Za-z0-9]", text or ""))


def preprocess_image_for_ocr(image: Image.Image) -> Image.Image:
    """
    Improve readability of scanned lab reports before passing to Tesseract OCR.
    """
    img = ImageOps.exif_transpose(image)
    if img.mode != "L":
        img = img.convert("L")

    width, height = img.size
    if width < 1400 and width > 0:
        scale = min(2.5, 1600.0 / float(width))
        new_size = (int(width * scale), int(height * scale))
        img = img.resize(new_size, Image.Resampling.LANCZOS)

    img = ImageEnhance.Contrast(img).enhance(1.45)
    img = img.filter(ImageFilter.SHARPEN)
    return img


def _run_tesseract_on_image(image: Image.Image) -> str:
    processed = preprocess_image_for_ocr(image)
    text_psm6 = pytesseract.image_to_string(processed, lang="eng", config="--psm 6") or ""
    if _alnum_count(text_psm6) >= 40:
        return text_psm6.strip()

    # Fallback to PSM 4 (single column / table layout) if sparse
    text_psm4 = pytesseract.image_to_string(processed, lang="eng", config="--psm 4") or ""
    if _alnum_count(text_psm4) > _alnum_count(text_psm6):
        return text_psm4.strip()
    return text_psm6.strip()


def extract_pdf_with_details(file_path: str) -> dict:
    """
    Extract text from a PDF using PyMuPDF.
    Automatically falls back to Tesseract OCR for scanned/image-only PDF pages.
    """
    warnings = []
    page_texts = []
    used_ocr = False
    used_direct = False
    page_count = 0

    try:
        with pymupdf.open(file_path) as pdf:
            page_count = len(pdf)
            if page_count == 0:
                return {
                    "text": "",
                    "method": "PDF Text",
                    "page_count": 0,
                    "warnings": ["The PDF file contains no pages."],
                }

            for idx, page in enumerate(pdf, start=1):
                direct_text = (page.get_text("text") or "").strip()
                if _alnum_count(direct_text) >= 40:
                    used_direct = True
                    page_texts.append(direct_text)
                else:
                    # Scanned page or low selectable text: render at 300 DPI and run OCR
                    used_ocr = True
                    try:
                        matrix = pymupdf.Matrix(300 / 72, 300 / 72)
                        pix = page.get_pixmap(matrix=matrix, alpha=False)
                        img = Image.open(BytesIO(pix.tobytes("png")))
                        ocr_text = _run_tesseract_on_image(img)
                        if ocr_text:
                            page_texts.append(ocr_text)
                        elif direct_text:
                            page_texts.append(direct_text)
                        else:
                            warnings.append(
                                f"Page {idx} yielded very little readable text after OCR."
                            )
                    except Exception as ocr_err:
                        warnings.append(
                            f"OCR fallback failed on PDF page {idx}: {ocr_err}"
                        )
                        if direct_text:
                            page_texts.append(direct_text)

    except Exception as error:
        return {
            "text": "",
            "method": "PDF Text",
            "page_count": page_count,
            "warnings": [f"Unable to read PDF file: {error}"],
        }

    if used_ocr and used_direct:
        method = "PDF Text + OCR"
        warnings.append(
            "Some PDF pages contained scanned images and were processed with OCR; verify extracted values."
        )
    elif used_ocr:
        method = "PDF OCR"
        warnings.append(
            "Scanned PDF detected; text was extracted via OCR. Please verify values against the original report."
        )
    else:
        method = "PDF Text"

    combined_text = "\n".join(t for t in page_texts if t).strip()
    if not combined_text:
        warnings.append("No readable text could be extracted from the uploaded PDF.")

    return {
        "text": combined_text,
        "method": method,
        "page_count": page_count,
        "warnings": warnings,
    }


def extract_image_with_details(file_path: str) -> dict:
    """
    Extract text from a medical report image (PNG, JPG, JPEG) using Pillow + Tesseract OCR.
    """
    warnings = []
    try:
        with Image.open(file_path) as image:
            extracted_text = _run_tesseract_on_image(image)
    except Exception as error:
        return {
            "text": "",
            "method": "Image OCR",
            "page_count": 1,
            "warnings": [f"Image OCR failed: {error}"],
        }

    if not extracted_text:
        warnings.append(
            "No readable text was detected in the image. Ensure the report photo is sharp, well-lit, and upright."
        )
    elif _alnum_count(extracted_text) < 25:
        warnings.append(
            "Very little text was extracted from the image; the scan may be blurry or low resolution."
        )

    return {
        "text": extracted_text,
        "method": "Image OCR",
        "page_count": 1,
        "warnings": warnings,
    }


def extract_text_from_report(file_path: str) -> dict:
    """
    Dispatch extraction based on file extension (.pdf, .png, .jpg, .jpeg).
    """
    ext = os.path.splitext(file_path)[1].lower()
    if ext == ".pdf":
        return extract_pdf_with_details(file_path)
    if ext in {".png", ".jpg", ".jpeg"}:
        return extract_image_with_details(file_path)
    return {
        "text": "",
        "method": "Unsupported",
        "page_count": 0,
        "warnings": [f"Unsupported file format: {ext or 'unknown'}."],
    }


def extract_pdf_text(file_path: str) -> str:
    """Backward-compatible helper returning extracted PDF text string."""
    return extract_pdf_with_details(file_path)["text"]


def extract_image_text(file_path: str) -> str:
    """Backward-compatible helper returning extracted image OCR text string."""
    return extract_image_with_details(file_path)["text"]
