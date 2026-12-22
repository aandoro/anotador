import re

# Mismo conjunto que `\s` de Dart, para que backend y frontend coincidan
# (el `\s` de Python agrega \x1c-\x1f y \x85). La longitud cuenta code points.
_WS = (
    "\\t\\n\\v\\f\\r \u00a0\u1680\u2000-\u200a\u2028\u2029\u202f\u205f\u3000\ufeff"
)
_SYMBOL_RE = re.compile(f"[^A-Za-z0-9{_WS}]")

STRONG_PASSWORD_ERROR = (
    "La contraseña debe tener entre 8 y 128 caracteres, e incluir al menos "
    "una mayúscula, una minúscula, un número y un signo (ej. !@#$%)."
)


def validate_strong_password(password: str) -> str:
    """Valida la política unificada de contraseña segura sin recortar espacios."""
    if (
        not isinstance(password, str)
        or not (8 <= len(password) <= 128)
        or not re.search(r"[A-Z]", password)
        or not re.search(r"[a-z]", password)
        or not re.search(r"[0-9]", password)
        or not _SYMBOL_RE.search(password)
    ):
        raise ValueError(STRONG_PASSWORD_ERROR)
    return password
