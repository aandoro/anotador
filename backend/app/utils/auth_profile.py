from typing import Any, Dict, Optional


def profile_fields_from_auth_metadata(metadata: Dict[str, Any]) -> Dict[str, Any]:
    full_name = str(metadata.get("full_name") or metadata.get("name") or "").strip()
    name_parts = full_name.split(maxsplit=1)

    first_name = (
        metadata.get("first_name")
        or metadata.get("given_name")
        or (name_parts[0] if name_parts else "")
    )
    last_name = (
        metadata.get("last_name")
        or metadata.get("family_name")
        or (name_parts[1] if len(name_parts) > 1 else "")
    )

    return {
        "first_name": str(first_name).strip(),
        "last_name": str(last_name).strip(),
        "profile_image_url": (
            metadata.get("profile_image_url")
            or metadata.get("avatar_url")
            or metadata.get("picture")
        ),
    }


def needs_profile_name_hydration(profile_data: Dict[str, Any]) -> bool:
    first = (profile_data.get("first_name") or "").strip()
    return not first or first.lower() == "usuario"


def build_profile_data_from_auth(
    user_id: str,
    email: str,
    metadata: Optional[Dict[str, Any]],
) -> Dict[str, Any]:
    fields = profile_fields_from_auth_metadata(
        metadata if isinstance(metadata, dict) else {}
    )
    return {
        "id": user_id,
        "email": email,
        **fields,
        "first_name": fields["first_name"] or "Usuario",
        "role": "athlete",
    }


def merge_profile_metadata(
    profile_data: Dict[str, Any],
    metadata: Optional[Dict[str, Any]],
) -> tuple[Dict[str, Any], bool]:
    updated = dict(profile_data)
    fields = profile_fields_from_auth_metadata(
        metadata if isinstance(metadata, dict) else {}
    )
    changed = False

    meta_first = fields["first_name"]
    if (
        needs_profile_name_hydration(updated)
        and meta_first
        and meta_first != updated.get("first_name")
    ):
        updated["first_name"] = meta_first
        changed = True

    meta_last = fields["last_name"]
    current_last = (updated.get("last_name") or "").strip()
    if not current_last and meta_last and meta_last != updated.get("last_name"):
        updated["last_name"] = meta_last
        changed = True

    meta_image = fields["profile_image_url"]
    current_image = updated.get("profile_image_url")
    if (
        (not current_image or (isinstance(current_image, str) and not current_image.strip()))
        and isinstance(meta_image, str)
        and meta_image.strip()
        and meta_image != current_image
    ):
        updated["profile_image_url"] = meta_image
        changed = True

    return updated, changed


def email_verified_from_jwt_payload(payload: Dict[str, Any]) -> bool:
    """Indicador informativo de verificación leído del JWT.

    ``user_metadata.email_verified`` es editable por el propio usuario en
    Supabase, por lo que NO debe usarse para autorizar acciones sensibles;
    para eso usar la dependencia ``require_verified_user``.
    """
    user_metadata = payload.get("user_metadata")
    if isinstance(user_metadata, dict) and user_metadata.get("email_verified") is True:
        return True
    for key in ("email_confirmed_at", "confirmed_at"):
        value = payload.get(key)
        if isinstance(value, str) and value.strip():
            return True
    return False
