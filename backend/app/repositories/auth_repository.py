from typing import Dict, Any, Optional, Callable
from app.core.supabase import create_ephemeral_supabase_client


class AuthRepository:
    """
    Repositorio de datos para operaciones de autenticación.
    Única capa autorizada para invocar el cliente de Supabase Auth.
    """

    def __init__(self, client=None, client_factory: Optional[Callable[[], Any]] = None):
        self._client = client
        self._client_factory = client_factory

    def _new_auth_client(self):
        if self._client is not None:
            return self._client
        factory = self._client_factory or create_ephemeral_supabase_client
        return factory()

    def sign_up(self, email: str, password: str, data: Dict[str, Any]):
        """Registra un nuevo usuario en Supabase Auth."""
        from app.core.config import settings

        return self._new_auth_client().auth.sign_up({
            "email": email,
            "password": password,
            "options": {
                "data": data,
                **(
                    {"email_redirect_to": settings.FRONTEND_AUTH_CALLBACK_URL}
                    if settings.FRONTEND_AUTH_CALLBACK_URL
                    else {}
                ),
            },
        })

    def sign_in_with_password(self, email: str, password: str):
        """Inicia sesión con email y contraseña en Supabase Auth."""
        return self._new_auth_client().auth.sign_in_with_password({
            "email": email,
            "password": password,
        })

    def refresh_session(self, refresh_token: str):
        """Renueva la sesión activa utilizando el refresh token en Supabase Auth."""
        return self._new_auth_client().auth.refresh_session(refresh_token)

    def reset_password_for_email(self, email: str, redirect_to: str):
        """Envía correo de recuperación de contraseña."""
        return self._new_auth_client().auth.reset_password_for_email(
            email,
            {"redirect_to": redirect_to},
        )

    def reset_password_with_otp(
        self,
        token: str,
        new_password: str,
        otp_type: str = "recovery",
    ) -> None:
        """Verifica el OTP y actualiza la contraseña sobre una única sesión efímera."""
        client = self._new_auth_client()
        verify_res = client.auth.verify_otp({"token": token, "type": otp_type})
        if not verify_res or not getattr(verify_res, "session", None):
            raise ValueError("Token inválido o expirado")
        client.auth.update_user({"password": new_password})

    def generate_email_action_link(
        self,
        email: str,
        link_type: str,
        redirect_to: str,
        user_data: Optional[Dict[str, Any]] = None,
    ) -> str:
        """Genera un enlace Auth de Supabase para entregarlo mediante Resend."""
        from app.core.supabase import get_supabase_admin_client, supabase_admin_client

        admin_client = supabase_admin_client or get_supabase_admin_client()
        response = admin_client.auth.admin.generate_link(
            {
                "type": link_type,
                "email": email,
                "options": {
                    "redirect_to": redirect_to,
                    "data": user_data or {},
                },
            }
        )
        return response.properties.action_link

    def get_user_by_id(self, user_id: str):
        """Obtiene el usuario Auth para validar su estado de verificación."""
        from app.core.supabase import get_supabase_admin_client, supabase_admin_client

        admin_client = supabase_admin_client or get_supabase_admin_client()
        return admin_client.auth.admin.get_user_by_id(user_id)

    def update_user_password(self, user_id: str, password: str) -> None:
        from app.core.supabase import get_supabase_admin_client, supabase_admin_client

        admin_client = supabase_admin_client or get_supabase_admin_client()
        admin_client.auth.admin.update_user_by_id(
            user_id,
            {"password": password},
        )

# Instancia por defecto / singleton para inyección de dependencias
auth_repository = AuthRepository()


def get_auth_repository() -> AuthRepository:
    return auth_repository
