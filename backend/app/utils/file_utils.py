import io
import re
import uuid
from fastapi import HTTPException
from PIL import Image, ImageOps, UnidentifiedImageError

ALLOWED_IMAGE_FORMATS = {
    "JPEG": ("image/jpeg", "jpg"),
    "PNG": ("image/png", "png"),
    "WEBP": ("image/webp", "webp"),
}
ALLOWED_IMAGE_MIME_TYPES = {"image/jpeg", "image/png", "image/webp"}
MAX_IMAGE_SIZE_BYTES = 5 * 1024 * 1024  # 5 MB
MAX_IMAGE_PIXELS = 16_000_000
_INVALID_IMAGE_DETAIL = "Archivo de imagen inválido o formato no permitido. Solo JPG, PNG y WebP."
_OVERSIZE_IMAGE_DETAIL = "La imagen excede el tamaño máximo permitido de 5 MB."
_USER_ID_PATTERN = re.compile(r"[a-zA-Z0-9_-]+")
_ALLOWED_EXTENSIONS = {"jpg", "png", "webp"}


def validate_and_sanitize_image(file_bytes: bytes) -> tuple[bytes, str, str]:
    """
    Valida formato real por magic bytes/decodificación, dimensiones y tamaño,
    elimina metadata EXIF y re-codifica la imagen en JPG, PNG o WebP.
    """
    if not file_bytes:
        raise HTTPException(
            status_code=400,
            detail="El archivo de imagen está vacío.",
        )

    if len(file_bytes) > MAX_IMAGE_SIZE_BYTES:
        raise HTTPException(
            status_code=413,
            detail=_OVERSIZE_IMAGE_DETAIL,
        )

    try:
        with Image.open(io.BytesIO(file_bytes), formats=["JPEG", "PNG", "WEBP"]) as img:
            # Capturar el formato antes de exif_transpose, que no preserva .format
            detected_format = img.format
            if detected_format not in ALLOWED_IMAGE_FORMATS:
                raise ValueError("Formato no permitido")
            if (
                img.width <= 0
                or img.height <= 0
                or img.width * img.height > MAX_IMAGE_PIXELS
            ):
                raise ValueError("Dimensiones de imagen no permitidas")

            img.load()
            clean_img = ImageOps.exif_transpose(img)
            output = io.BytesIO()
            if detected_format == "JPEG":
                if clean_img.mode != "RGB":
                    clean_img = clean_img.convert("RGB")
                clean_img.save(output, format="JPEG", quality=85, optimize=True)
            elif detected_format == "PNG":
                clean_img.save(output, format="PNG", optimize=True)
            else:
                clean_img.save(output, format="WEBP", quality=85)

            sanitized_bytes = output.getvalue()
    except (
        UnidentifiedImageError,
        Image.DecompressionBombError,
        OSError,
        SyntaxError,
        ValueError,
    ) as exc:
        raise HTTPException(
            status_code=400,
            detail=_INVALID_IMAGE_DETAIL,
        ) from exc

    if len(sanitized_bytes) > MAX_IMAGE_SIZE_BYTES:
        raise HTTPException(
            status_code=413,
            detail=_OVERSIZE_IMAGE_DETAIL,
        )

    mime_type, extension = ALLOWED_IMAGE_FORMATS[detected_format]
    return sanitized_bytes, mime_type, extension


def generate_storage_file_path(user_id: str, extension: str) -> str:
    """Genera una ruta segura y única para Supabase Storage: <user_id>/<unique_id>.<ext>."""
    if not isinstance(user_id, str) or not _USER_ID_PATTERN.fullmatch(user_id):
        raise ValueError("Identificador de usuario inválido")
    if extension not in _ALLOWED_EXTENSIONS:
        raise ValueError("Extensión de imagen no permitida")
    return f"{user_id}/{uuid.uuid4().hex}.{extension}"
