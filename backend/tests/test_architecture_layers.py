import io
import pytest
from fastapi import HTTPException
from PIL import Image
from app.models.user import ProfileModel, UserModel
from app.utils.file_utils import (
    validate_and_sanitize_image,
    generate_storage_file_path,
    MAX_IMAGE_SIZE_BYTES,
)
from app.services.auth_service import AuthService, get_auth_service
from app.services.user_service import UserService, get_user_service
from app.repositories.auth_repository import AuthRepository
from app.repositories.user_repository import UserRepository


def _make_image_bytes(fmt: str) -> bytes:
    buf = io.BytesIO()
    img = Image.new("RGB", (8, 8), color=(120, 40, 200))
    img.save(buf, format=fmt)
    return buf.getvalue()


def test_models_profile_and_user_creation():
    """Valida la creación y tipos de las entidades de dominio en app/models."""
    profile = ProfileModel(
        id="user-123",
        email="test@mio.app",
        first_name="Test",
        last_name="User",
        role="coach",
    )
    assert profile.id == "user-123"
    assert profile.role == "coach"

    user = UserModel(id="user-123", email="test@mio.app", profile=profile)
    assert user.profile.first_name == "Test"


def test_file_utils_image_validation_valid_formats():
    """Verifica decodificación y re-codificación de imágenes reales PNG, WebP y JPEG."""
    for fmt, expected_mime, expected_ext in (
        ("PNG", "image/png", "png"),
        ("WEBP", "image/webp", "webp"),
        ("JPEG", "image/jpeg", "jpg"),
    ):
        sanitized, mime, ext = validate_and_sanitize_image(_make_image_bytes(fmt))
        assert sanitized
        assert mime == expected_mime
        assert ext == expected_ext


def test_file_utils_image_validation_invalid_type_and_oversize():
    """Verifica rechazo con HTTPException 400 ante bytes inválidos y 413 ante tamaño excesivo."""
    with pytest.raises(HTTPException) as exc_type:
        validate_and_sanitize_image(b"fakebytes")
    assert exc_type.value.status_code == 400

    oversized_bytes = b"0" * (MAX_IMAGE_SIZE_BYTES + 1)
    with pytest.raises(HTTPException) as exc_size:
        validate_and_sanitize_image(oversized_bytes)
    assert exc_size.value.status_code == 413


def test_file_utils_storage_path_generation():
    """Verifica que la ruta generada contenga el user_id y preserve extensión validada."""
    path = generate_storage_file_path("user-abc-123", "png")
    assert path.startswith("user-abc-123/")
    assert path.endswith(".png")


def test_services_and_repositories_dependency_injection():
    """Verifica que los servicios instancien e inyecten correctamente los repositorios."""
    auth_service = get_auth_service()
    assert isinstance(auth_service, AuthService)
    assert isinstance(auth_service.auth_repo, AuthRepository)
    assert isinstance(auth_service.user_repo, UserRepository)

    user_service = get_user_service()
    assert isinstance(user_service, UserService)
    assert isinstance(user_service.user_repo, UserRepository)
