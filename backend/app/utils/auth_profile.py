from typing import Any, Dict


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
