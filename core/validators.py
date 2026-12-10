"""
Upload validation for documents.

Three independent checks, because any single check can be fooled:
1. Extension    - must be .pdf, .jpg/.jpeg, .png or .docx
2. Size         - at most 5 MB
3. Real content - the first bytes of the file ("magic numbers") must match
                  the extension. A program renamed to report.pdf fails here.
The Content-Type header sent by the browser is also checked, but only as an
extra hint, because the browser (or an attacker) can set it to anything.

We read magic bytes with the standard library instead of python-magic,
because python-magic needs the libmagic C library, which is awkward to
install on Windows.
"""

import os
import zipfile

from django.core.exceptions import ValidationError

MAX_UPLOAD_SIZE = 5 * 1024 * 1024  # 5 MB

ALLOWED_EXTENSIONS = {
    # extension: browser content types we accept for it
    "pdf": {"application/pdf"},
    "jpg": {"image/jpeg", "image/pjpeg"},
    "jpeg": {"image/jpeg", "image/pjpeg"},
    "png": {"image/png"},
    "docx": {"application/vnd.openxmlformats-officedocument.wordprocessingml.document",
             # some browsers send these generic types for .docx
             "application/zip", "application/octet-stream"},
}

# Content type we send back when the file is downloaded.
DOWNLOAD_CONTENT_TYPES = {
    "pdf": "application/pdf",
    "jpg": "image/jpeg",
    "jpeg": "image/jpeg",
    "png": "image/png",
    "docx": "application/vnd.openxmlformats-officedocument.wordprocessingml.document",
}


def _read_head(uploaded, n=8):
    uploaded.seek(0)
    head = uploaded.read(n)
    uploaded.seek(0)  # rewind so Django can still save the whole file
    return head


def _is_real_docx(uploaded):
    """A .docx is a ZIP archive that contains word/document.xml."""
    try:
        uploaded.seek(0)
        with zipfile.ZipFile(uploaded) as archive:
            return "word/document.xml" in archive.namelist()
    except (zipfile.BadZipFile, OSError):
        return False
    finally:
        uploaded.seek(0)


def content_matches_extension(uploaded, ext):
    head = _read_head(uploaded)
    if ext == "pdf":
        return head.startswith(b"%PDF-")
    if ext in ("jpg", "jpeg"):
        return head.startswith(b"\xff\xd8\xff")
    if ext == "png":
        return head.startswith(b"\x89PNG\r\n\x1a\n")
    if ext == "docx":
        return head.startswith(b"PK\x03\x04") and _is_real_docx(uploaded)
    return False


def validate_document_upload(uploaded):
    """Raise ValidationError if the uploaded file is not acceptable."""
    ext = os.path.splitext(uploaded.name)[1].lower().lstrip(".")
    if ext not in ALLOWED_EXTENSIONS:
        raise ValidationError("Only PDF, JPG, PNG and DOCX files are allowed.")
    if uploaded.size > MAX_UPLOAD_SIZE:
        raise ValidationError("The file is larger than 5 MB.")
    if uploaded.size == 0:
        raise ValidationError("The file is empty.")
    content_type = getattr(uploaded, "content_type", None)
    if content_type and content_type not in ALLOWED_EXTENSIONS[ext]:
        raise ValidationError("The file type does not match its extension.")
    if not content_matches_extension(uploaded, ext):
        raise ValidationError("The file content does not match its extension. It may be damaged or disguised.")
