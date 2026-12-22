import asyncio
import hashlib
import logging
import secrets
from datetime import datetime, timedelta, timezone
from urllib.parse import urlencode, urlsplit, urlunsplit, parse_qsl

from fastapi import HTTPException

from app.core.config import settings
from app.repositories.auth_repository import AuthRepository, get_auth_repository
from app.repositories.personal_record_repository import (
    get_personal_record_repository,
)
from app.repositories.trainer_repository import TrainerRepository, get_trainer_repository
from app.repositories.routine_repository import RoutineRepository, get_routine_repository
from app.schemas.personal_record import PersonalRecordResponse
from app.schemas.routine import RoutineVersionResponse
from app.schemas.trainer import (
    AthleteDetailResponse,
    AthleteSummary,
    RelationshipResponse,
    UnlinkRequestResponse,
)
from app.schemas.user import UserProfileResponse
from app.utils.email_sender import send_action_email

logger = logging.getLogger(__name__)


class TrainerService:
    def __init__(
        self,
        repository: TrainerRepository = None,
        record_repository=None,
        auth_repository: AuthRepository = None,
        routine_repository: RoutineRepository = None,
    ):
        self.repository = repository or get_trainer_repository()
        self.record_repository = record_repository or get_personal_record_repository()
        self.auth_repository = auth_repository or get_auth_repository()
        self.routine_repository = routine_repository or get_routine_repository()

    @staticmethod
    def _require_role(user: UserProfileResponse, role: str) -> None:
        if user.role != role:
            raise HTTPException(status_code=403, detail="No tienes permisos para esta acción")

    @staticmethod
    def _hash_token(token: str) -> str:
        return hashlib.sha256(token.encode("utf-8")).hexdigest()

    @staticmethod
    def _action_url(flow: str, token: str) -> str:
        if not settings.FRONTEND_AUTH_CALLBACK_URL:
            raise RuntimeError("FRONTEND_AUTH_CALLBACK_URL no configurado")
        parts = urlsplit(settings.FRONTEND_AUTH_CALLBACK_URL)
        query = dict(parse_qsl(parts.query, keep_blank_values=True))
        query.update({"relationship_flow": flow, "relationship_token": token})
        return urlunsplit((parts.scheme, parts.netloc, parts.path, urlencode(query), parts.fragment))

    async def list_athletes(self, user: UserProfileResponse):
        if user.role not in {"coach", "athlete"}:
            raise HTTPException(status_code=403, detail="No tienes permisos para esta acción")
        relationships = await asyncio.to_thread(
            self.repository.list_relationships, user.id, user.role
        )
        if not relationships:
            return []
        other_ids = [
            relation["athlete_id"] if user.role == "coach" else relation["trainer_id"]
            for relation in relationships
        ]
        rel_ids = [relation["id"] for relation in relationships]
        profiles_by_id, pending_unlink_ids = await asyncio.gather(
            asyncio.to_thread(self.repository.get_profiles_by_ids, other_ids),
            asyncio.to_thread(self.repository.pending_unlink_relationship_ids, rel_ids),
        )
        response = []
        for relation, other_id in zip(relationships, other_ids):
            profile = profiles_by_id.get(other_id)
            if profile:
                response.append(
                    AthleteSummary(
                        id=profile["id"],
                        first_name=profile["first_name"],
                        last_name=profile["last_name"],
                        profile_image_url=profile.get("profile_image_url"),
                        relationship_id=relation["id"],
                        unlink_pending=relation["id"] in pending_unlink_ids,
                    )
                )
        return response

    async def get_athlete_detail(self, user: UserProfileResponse, athlete_id: str):
        self._require_role(user, "coach")
        if not await asyncio.to_thread(
            self.repository.has_coach_relationship, user.id, athlete_id
        ):
            raise HTTPException(status_code=404, detail="Atleta no encontrado")
        profile = await asyncio.to_thread(self.repository.get_profile, athlete_id)
        if not profile or profile.get("role") != "athlete":
            raise HTTPException(status_code=404, detail="Atleta no encontrado")
        records, routine_model = await asyncio.gather(
            asyncio.to_thread(self.record_repository.list_by_user_id, athlete_id),
            asyncio.to_thread(self.routine_repository.active_routine, athlete_id),
        )
        return AthleteDetailResponse(
            athlete=AthleteSummary(
                id=profile["id"],
                first_name=profile["first_name"],
                last_name=profile["last_name"],
                profile_image_url=profile.get("profile_image_url"),
            ),
            records=[PersonalRecordResponse(**record.model_dump()) for record in records],
            routine=(
                RoutineVersionResponse(**routine_model.model_dump())
                if routine_model
                else None
            ),
        )

    async def link_by_code(self, user: UserProfileResponse, code: str):
        self._require_role(user, "athlete")
        normalized = code.strip().upper()
        if not normalized:
            raise HTTPException(status_code=422, detail="Ingresa un código de entrenador")
        try:
            return RelationshipResponse(**await asyncio.to_thread(
                self.repository.link_athlete_by_code, user.id, normalized
            ))
        except ValueError as exc:
            raise HTTPException(status_code=409, detail=str(exc)) from exc
        except Exception as exc:
            raise HTTPException(status_code=503, detail="No se pudo vincular el entrenador") from exc

    async def request_unlink(self, user: UserProfileResponse, relationship_id: str):
        relation = await asyncio.to_thread(self.repository.get_relationship, relationship_id)
        if not relation or user.id not in {relation["trainer_id"], relation["athlete_id"]}:
            raise HTTPException(status_code=404, detail="Relación no encontrada")
        confirmer_id = (
            relation["athlete_id"] if user.id == relation["trainer_id"] else relation["trainer_id"]
        )
        recipient = await asyncio.to_thread(self.repository.get_profile, confirmer_id)
        if not recipient:
            raise HTTPException(status_code=404, detail="Destinatario no encontrado")
        token = secrets.token_urlsafe(48)
        expires_at = datetime.now(timezone.utc) + timedelta(hours=48)
        try:
            await asyncio.to_thread(
                self.repository.create_unlink_request,
                {
                    "relationship_id": relationship_id,
                    "requested_by": user.id,
                    "confirmer_id": confirmer_id,
                    "recipient_email": recipient["email"].lower(),
                    "token_hash": self._hash_token(token),
                    "status": "pending",
                    "expires_at": expires_at.isoformat(),
                },
            )
            auth_link = await asyncio.to_thread(
                self.auth_repository.generate_email_action_link,
                recipient["email"],
                "magiclink",
                self._action_url("unlink", token),
            )
            await asyncio.to_thread(
                send_action_email,
                recipient["email"],
                "Confirma la desvinculación de tu relación de entrenamiento",
                f"{user.first_name} {user.last_name} solicitó finalizar la relación. "
                "La relación seguirá activa hasta que confirmes desde este enlace. "
                "El enlace vence en 48 horas.",
                auth_link,
                "Confirmar desvinculación",
            )
        except Exception as exc:
            try:
                await asyncio.to_thread(self.repository.cancel_unlink_request, self._hash_token(token))
            except Exception:
                logger.exception("No se pudo cancelar la solicitud de desvinculación fallida")
            if getattr(exc, "code", None) == "23505" or "duplicate key" in str(exc).lower():
                raise HTTPException(
                    status_code=409,
                    detail="Ya existe una solicitud de desvinculación pendiente",
                ) from exc
            raise HTTPException(status_code=503, detail="No se pudo enviar la confirmación") from exc
        return UnlinkRequestResponse(
            message="Solicitud enviada; la relación sigue activa hasta la confirmación.",
            unlink_pending=True,
        )

    async def confirm_unlink(self, user: UserProfileResponse, token: str):
        if not user.email_verified:
            raise HTTPException(status_code=403, detail="Debes verificar tu correo antes de confirmar")
        try:
            relationship = await asyncio.to_thread(
                self.repository.confirm_unlink,
                self._hash_token(token),
                user.id,
                user.email.strip().lower(),
            )
            if not relationship.pop("_already_confirmed", False):
                await self._notify_unlink_complete(relationship)
            return {"message": "Relación finalizada."}
        except ValueError as exc:
            raise HTTPException(status_code=409, detail=str(exc)) from exc

    async def admin_unlink(self, user: UserProfileResponse, relationship_id: str):
        if user.role != "admin":
            raise HTTPException(status_code=403, detail="Se requieren permisos de administrador")
        relation = await asyncio.to_thread(self.repository.end_relationship, relationship_id, user.id)
        if not relation:
            raise HTTPException(status_code=404, detail="Relación activa no encontrada")
        await self._notify_unlink_complete(relation)
        return {"message": "Relación finalizada por administración."}

    async def _notify_unlink_complete(self, relation):
        try:
            profiles_by_id = await asyncio.to_thread(
                self.repository.get_profiles_by_ids,
                [relation["trainer_id"], relation["athlete_id"]],
            )
        except Exception:
            logger.exception(
                "No se pudieron cargar perfiles para notificar desvinculación de relación %s",
                relation.get("id"),
            )
            return
        for user_id in dict.fromkeys((relation["trainer_id"], relation["athlete_id"])):
            profile = profiles_by_id.get(user_id)
            if profile and profile.get("email"):
                try:
                    await asyncio.to_thread(
                        send_action_email,
                        profile["email"],
                        "La relación de entrenamiento ha finalizado",
                        "La relación de entrenamiento fue finalizada. El acceso compartido ha sido revocado.",
                    )
                except Exception:
                    logger.exception(
                        "No se pudo enviar notificación de desvinculación para relación %s",
                        relation.get("id"),
                    )


def get_trainer_service() -> TrainerService:
    return TrainerService()
