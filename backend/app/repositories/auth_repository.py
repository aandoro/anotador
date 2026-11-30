from typing import Dict, Any, Optional
from app.core.supabase import supabase_client, get_supabase_client


class AuthRepository:
    """
    Repositorio de datos para operaciones de autenticación.
    Única capa autorizada para invocar el cliente de Supabase Auth.
    """

    def __init__(self, client=None):
        self._client = client

    @property
    def client(self):
        return self._client or supabase_client or get_supabase_client()

    def sign_up(self, email: str, password: str, data: Dict[str, Any]):
        """Registra un nuevo usuario en Supabase Auth."""
        from app.core.config import settings

        return self.client.auth.sign_up({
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
        return self.client.auth.sign_in_with_password({
            "email": email,
            "password": password,
        })

    def refresh_session(self, refresh_token: str):
        """Renueva la sesión activa utilizando el refresh token en Supabase Auth."""
        return self.client.auth.refresh_session(refresh_token)

    def reset_password_for_email(self, email: str, redirect_to: str):
        """Envía correo de recuperación de contraseña."""
        return self.client.auth.reset_password_for_email(
            email,
            {"redirect_to": redirect_to},
        )

    def verify_otp(self, token: str, otp_type: str = "recovery"):
        """Verifica token OTP de recuperación o confirmación."""
        return self.client.auth.verify_otp({"token": token, "type": otp_type})

    def update_user(self, attributes: Dict[str, Any]):
        """Actualiza atributos del usuario actualmente autenticado (ej. password)."""
        return self.client.auth.update_user(attributes)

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
