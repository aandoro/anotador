# [FEAT-008] Relaciones atleta-entrenador e invitaciones verificadas

## 1. Objetivo y alcance

Permitir que un entrenador invite a un atleta por email, consulte los datos básicos y PRs únicamente después de establecer una relación verificada, y solicite la desvinculación mediante confirmación de la otra persona. El historial de relaciones se conserva. No incluye rutinas ni una interfaz administrativa.

## 2. Roles y privacidad

- El registro público siempre crea `athlete`; nunca acepta un rol desde el cliente.
- `trainer` se asigna por provisionamiento administrativo/backend. La migración preserva `kbeandoro@gmail.com` como entrenador y convierte los demás usuarios `trainer` existentes en `athlete`.
- El buscador consulta por nombre o apellido desde tres caracteres, con debounce. Solo muestra atletas elegibles y datos básicos; no expone email ni records. El entrenador selecciona uno o varios resultados y los envía desde una lista inferior. Si no hay coincidencias y el texto es un email válido, ofrece ese email sin datos adicionales para invitar una cuenta nueva.
- Una invitación solo se consume tras autenticar una cuenta cuyo email haya sido verificado en Supabase Auth y coincida exactamente con el destinatario. La app consume la invitación usando el token exacto del enlace; no se aceptan invitaciones solo por coincidir el email. El token es aleatorio, de un solo uso, expira en siete días y solo se conserva su hash.
- Hay como máximo un entrenador activo por atleta. La restricción única parcial de PostgreSQL es la autoridad frente a carreras; las relaciones finalizadas permanecen en historial.
- Entrenadores pueden leer nombre, imagen y PRs de sus atletas relacionados, nunca escribir sus PRs. La autorización se valida explícitamente en servicios del backend que consultan con `service_role`.

## 3. Desvinculación

Atleta o entrenador puede iniciar la solicitud. Se envía un enlace de un solo uso al email verificado de la otra parte; la relación permanece activa mientras espera confirmación. Solo la persona destinataria autenticada puede confirmar. Al completarse se finaliza la relación, se revoca el acceso y se notifica a ambas partes. Admin puede finalizar inmediatamente mediante el endpoint protegido, sin confirmación bilateral. Los registros de relación no se borran.

## 4. Contrato API

- `GET /api/v1/trainers/search?q=...`: atletas disponibles coincidentes por nombre/apellido (mínimo tres caracteres).
- `POST /api/v1/trainers/invitations`: crea token y envía enlace para un `athlete_id` seleccionado o un `email` sin cuenta.
- `POST /api/v1/trainers/invitations/accept`: consumo autenticado y verificado del token exacto recibido en el enlace.
- `GET /api/v1/trainers/athletes`: lista activa para entrenador o atleta.
- `GET /api/v1/trainers/athletes/{athlete_id}`: detalle/PRs; 404 para relación inexistente o ajena.
- `POST /api/v1/trainers/relationships/{relationship_id}/unlink`: envía solicitud de confirmación.
- `POST /api/v1/trainers/unlink/confirm`: el destinatario autenticado consume el token.
- `POST /api/v1/trainers/admin/relationships/{relationship_id}/end`: cierre administrativo inmediato.

Los valores de email se normalizan en backend. La API no devuelve emails en resultados o detalles de atletas. Los endpoints administrativos no tienen UI en la aplicación.

## 5. Persistencia y despliegue

Aplicar manualmente `backend/supabase/schema_trainer_athletes.sql` después de exportar/respaldar perfiles. El SQL es repetible, añade constraints/tablas/índices parciales y funciones transaccionales para aceptación y confirmación; no elimina perfiles ni records. Los datos legacy `trainer` se migran manteniendo la cuenta confirmada y convirtiendo el resto en atletas.

Configurar en el backend `FRONTEND_AUTH_CALLBACK_URL` y las variables `SMTP_HOST`, `SMTP_PORT`, `SMTP_USERNAME`, `SMTP_PASSWORD`, `SMTP_FROM_EMAIL`, `SMTP_USE_TLS` y, para SSL implícito (comúnmente puerto 465), `SMTP_USE_SSL=true` junto con `SMTP_USE_TLS=false`. Supabase Auth `generate_link` solo genera el enlace: el backend lo envía por su propio SMTP, independiente del mailer configurado en Supabase. En Supabase, agregar el callback a las URLs permitidas de redirect. La cuenta nueva confirma primero su email; si el registro no devuelve una sesión, la app informa que debe verificar el correo e iniciar sesión. El callback Flutter admite la confirmación de desvinculación desde web.

El callback web de Flutter consume tokens de invitación y confirmación de desvinculación una vez que existe una sesión. La app actual no tiene plugin ni configuración de universal/app links nativos. Para Android/iOS, el callback y los enlaces de email deben abrir la app mediante configuración nativa de deep links antes del despliegue móvil. Sin SMTP y URLs de redirect configuradas, las operaciones de invitación y notificación fallan explícitamente (503); no se considera un envío simulado. Un éxito significa que el relay aceptó el mensaje, no que el destinatario lo recibió en su bandeja: revisar logs de entrega del proveedor, spam, dominio/from verificado, credenciales y puerto/TLS si no llega.

## 6. Pruebas y criterios de aceptación

- Registro sin campo `role`, y perfil Auth persistido como `athlete`.
- Solo candidatos elegibles devuelven nombre; no se exponen datos antes de autenticar.
- Invitaciones con token hasheado, destino exacto, vencimiento y consumo único.
- Verificación de email, permiso de rol y relación exigidos al aceptar.
- Índice único parcial impide dos entrenadores activos; aceptación transaccional trata la carrera.
- Entrenador lee solo PRs del atleta relacionado, y todas las escrituras conservan propiedad del atleta.
- Solo la parte opuesta puede confirmar desvinculación; admin cierra inmediatamente; historial y aviso a las partes.
- Navegación diferencia atletas/entrenadores; rutinas aparece como “Próximamente” deshabilitado.
