# Plan de acción: autenticación para atletas y entrenadores

## 1. Estado actual observado

La autenticación ya existe de extremo a extremo con Supabase Auth:

- Backend: registro, login, refresh, recuperación de contraseña y perfil autenticado.
- Frontend: pantallas de registro, login y recuperación, restauración de sesión y almacenamiento local.
- Roles actuales: `admin` y `trainer`.
- Registro público: el frontend fija el rol `trainer` y el backend acepta únicamente `admin` o `trainer`.
- Perfil: se sincroniza en `public.profiles` y el rol se conserva en el perfil y en los metadatos de Supabase.
- Tokens: el access token se valida por firma JWT y el refresh token permite renovar la sesión.
- PRs: están asociados al `user_id` autenticado y actualmente solo pueden leerlos/modificarlos los dueños.

### Hallazgos relevantes

1. `trainer` está usado como rol de usuario genérico y debe migrarse semánticamente a `athlete`.
2. No existe un rol `athlete` en los tipos, validadores ni datos simulados.
3. No hay pantalla ni API para asignar roles a otros usuarios.
4. No existe una relación persistente entrenador-atleta.
5. No hay reglas que permitan a un entrenador consultar o administrar a sus atletas.
6. El registro público recibe un `role` enviado por el cliente, pero hoy solo permite dos valores conocidos. Esto no permite por sí mismo asignar administradores.
7. El modo mock siempre devuelve un usuario `trainer`; debe incluir datos representativos por rol.
8. Las políticas RLS actuales impiden que cualquier entrenador vea los récords de sus atletas.

## 2. Objetivo acordado para el plan

Ampliar la autenticación para que puedan iniciar sesión:

- `athlete`: usuario final, dueño de sus propios récords.
- `trainer`: entrenador con acceso autorizado a los atletas asignados.
- `admin`: administración global y gestión de usuarios.

El nombre `trainer` se reemplaza por `athlete` para los usuarios finales. Ambos tipos podrán autenticar; se recomienda que el registro público cree atletas y que las cuentas `trainer` sean dadas de alta de forma administrativa.

## 3. Modelo de roles propuesto

| Rol | Alta | Permisos iniciales |
|---|---|---|
| `athlete` | Registro público o invitación | Gestionar su perfil y sus propios PRs |
| `trainer` | Alta administrada | Ver perfil y consultar PRs de atletas relacionados |
| `admin` | Alta administrativa controlada | Gestionar roles, usuarios y asignaciones |

Reglas obligatorias:

- El backend nunca debe permitir que un usuario se declare `admin` o `trainer` desde el registro público.
- El registro público fija `athlete`.
- Los usuarios existentes con `role = trainer` deben migrarse a `athlete`, salvo las cuentas que realmente son entrenadores.
- El rol efectivo debe venir del perfil de la base de datos, no de datos editables enviados por el cliente.
- Toda autorización debe validar el rol y la relación entrenador-atleta en backend y RLS.

## 4. Modelo de datos propuesto

Agregar o verificar en Supabase:

```sql
CREATE TABLE public.trainer_athletes (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    trainer_id UUID NOT NULL REFERENCES public.profiles(id) ON DELETE CASCADE,
    athlete_id UUID NOT NULL REFERENCES public.profiles(id) ON DELETE CASCADE,
    created_at TIMESTAMPTZ NOT NULL DEFAULT now(),
    status TEXT NOT NULL DEFAULT 'active' CHECK (status IN ('active', 'ended')),
    ended_at TIMESTAMPTZ NULL,
    ended_by UUID NULL REFERENCES public.profiles(id)
);

CREATE UNIQUE INDEX uq_trainer_athletes_active_athlete
    ON public.trainer_athletes (athlete_id)
    WHERE status = 'active';

ALTER TABLE public.trainer_athletes ENABLE ROW LEVEL SECURITY;

CREATE TABLE public.trainer_unlink_requests (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    relationship_id UUID NOT NULL REFERENCES public.trainer_athletes(id),
    requested_by UUID NOT NULL REFERENCES public.profiles(id),
    confirmer_id UUID NOT NULL REFERENCES public.profiles(id),
    token_hash TEXT NOT NULL,
    status TEXT NOT NULL DEFAULT 'pending'
        CHECK (status IN ('pending', 'confirmed', 'cancelled', 'expired')),
    created_at TIMESTAMPTZ NOT NULL DEFAULT now(),
    expires_at TIMESTAMPTZ NOT NULL,
    confirmed_at TIMESTAMPTZ NULL
);

ALTER TABLE public.trainer_unlink_requests ENABLE ROW LEVEL SECURITY;
```

El entrenador podrá buscar atletas por nombre o apellido desde tres caracteres. La búsqueda devuelve únicamente los datos mínimos de atletas disponibles, sin exponer su email. Al seleccionar un resultado queda en una lista de destinatarios y el entrenador puede enviar las invitaciones desde un botón debajo de la lista. Si no hay coincidencias y el texto es un email válido, la interfaz permite agregar solo esa dirección para enviar una invitación de registro:

- email
- entrenador que invita
- token o enlace de aceptación de un solo uso
- vencimiento
- estado

El envío usará Supabase Auth. Si el email ya corresponde a un atleta, el enlace le permite iniciar sesión; si todavía no tiene cuenta, le permite registrarse como atleta. El callback consume la invitación usando el token exacto del enlace; el backend establece la relación automáticamente solo con una sesión autenticada cuyo email verificado coincide con el destinatario. No se aceptan invitaciones solo por coincidir el email. La búsqueda no otorga acceso al perfil ni a sus registros.

La regla funcional es un entrenador activo por atleta. Debe imponerse también en la base de datos (índice único parcial por `athlete_id` activo), no solo en el buscador. Los resultados deben excluir atletas con relación activa o invitación pendiente, y la aceptación debe manejar de forma segura una carrera si otro entrenador lo relacionó entretanto.

El atleta o su entrenador puede iniciar la desvinculación desde la app. La otra parte recibe un email con un enlace para confirmar; solo al confirmarlo se termina la relación y se revoca el acceso del entrenador. Mientras espera, la relación sigue activa. Se notifica por email a ambas partes al completarse. `admin` puede desvincular cualquier relación inmediatamente, sin esperar la confirmación bilateral, y notifica a ambas partes. Se conserva el historial.

## 5. Cambios backend

1. **Roles**
   - Cambiar `Literal["admin", "trainer"]` por `Literal["admin", "trainer", "athlete"]`.
   - Cambiar el fallback actual de `trainer` a `athlete`.
   - Actualizar `UserRole`, respuestas y pruebas.
   - Eliminar el envío libre de `role` desde el payload público de registro.

2. **Registro**
   - Forzar `role = "athlete"` al ejecutar `/auth/register`.
   - Mantener confirmación de email según configuración de Supabase.
   - Si Supabase no devuelve sesión por confirmación pendiente, conservar el perfil creado y responder sin sesión hasta que el usuario confirme e inicie sesión.

3. **Inicio de sesión**
   - Resolver perfil desde `public.profiles`.
   - Usar metadatos solo como fallback temporal.
   - No aceptar en el login un rol distinto del perfil persistido.
   - Mantener `athlete`, `trainer` y `admin` en modo mock.

4. **Manejo de roles**
   - Crear endpoints administrados para listar usuarios y cambiar rol.
   - Crear un endpoint protegido de búsqueda por nombre/apellido para entrenadores, con mínimo tres caracteres y resultados limitados a atletas disponibles (sin entrenador ni invitación pendiente).
   - Si el email no tiene perfil, permitir crear una invitación de registro sin perfil de atleta asociado todavía.
   - Crear un endpoint para que el entrenador seleccione un resultado y envíe la invitación por Supabase Auth. El enlace debe soportar login de una cuenta existente y registro de una cuenta nueva.
   - Al volver del enlace, consumir la invitación usando su token exacto y crear la relación automáticamente solo si la sesión está autenticada y el email verificado coincide; no aceptar invitaciones solo por email.
   - Permitir al entrenador consultar su lista de atletas relacionados.
   - Excluir de los resultados a atletas que ya tengan entrenador y repetir esa comprobación al aceptar para evitar asignaciones simultáneas.
   - Permitir que atleta o entrenador relacionado inicien una solicitud de desvinculación; la otra parte la confirma desde un enlace enviado por email.
   - Mantener la relación activa hasta la confirmación de la otra parte; al confirmarse, finalizarla, revocar el acceso del entrenador y notificar a ambas partes.
   - Permitir que `admin` finalice inmediatamente cualquier relación, sin confirmación bilateral, conservando historial y notificando a ambas partes.
   - Solo `admin` puede cambiar roles o asignar el rol `trainer`; el entrenador no puede promover usuarios ni crear relaciones sin aceptación.
   - Mantener búsqueda, invitaciones, aceptación y relaciones en `UserRepository`/repositorios específicos, con reglas de negocio en servicios y routers delgados.

5. **Autorización de datos**
   - Actualizar dependencias RBAC con tres roles.
   - Permitir que un atleta gestione solo sus propios datos.
   - Permitir que un entrenador consulte únicamente el perfil y los PRs de sus atletas relacionados.
   - Como las consultas backend actuales usan `service_role` (que omite RLS), comprobar explícitamente en servicios que cada `athlete_id` pertenece al entrenador autenticado antes de consultar datos.
   - Crear políticas RLS para accesos directos desde clientes Supabase, pero no tratarlas como sustituto de la autorización en servicios que usan `service_role`.
   - Mantener `service_role` solo en backend y nunca exponerlo al frontend.
   - Validar el token exacto de la invitación y que el email de la sesión esté verificado antes de asociarla.

6. **PRs y registros**
   - Conservar el filtrado por atleta en endpoints propios.
   - Agregar consultas de solo lectura de perfil/PRs por atleta, siempre tras comprobar la relación.
   - No permitir que el entrenador cree, edite o elimine PRs del atleta en esta feature.
   - Evitar acceso a cualquier dato de otro atleta adivinando su ID.

## 6. Cambios frontend Flutter

1. **Registro**
   - Cambiar el texto de creación de cuenta para registrar atletas.
   - Eliminar la selección de rol fija a `trainer`.
   - Retirar `role` del payload público y fijar el rol `athlete` en backend.
   - Exigir que el email de registro esté confirmado y consumir la invitación desde el enlace que contiene su token exacto.

2. **Modelos y estados**
   - Reemplazar valores por defecto `trainer` por `athlete`.
   - Extender `User` con los tres roles.
   - Agregar helpers como `isAthlete`, `isTrainer`, `isAdmin`.
   - Cambiar textos visibles que hoy dicen “Trainer” por “Atleta” o resolverlos por rol.

3. **Navegación**
   - Mantener las pantallas compartidas para perfil, recuperación y sesión.
   - Adaptar los destinos visibles de `AppShell` por rol: el entrenador tendrá su sección de atletas; el atleta conserva sus pantallas personales; las opciones administrativas no se agregan en esta feature salvo que se acuerde una UI de administración.
   - Mostrar funciones de entrenador solo cuando `role == trainer`.
   - Los atletas deben entrar a su propia vista de progreso por defecto.

4. **Gestión de atletas del entrenador**
   - Agregar una pantalla visible para el entrenador con la lista de los atletas que aceptaron su invitación.
   - Agregar un buscador con debounce por nombre/apellido desde tres caracteres. Mostrar los atletas disponibles para seleccionarlos; sin coincidencias, permitir agregar solo un email válido.
   - Si el email no corresponde a una cuenta, permitir enviar el enlace de Supabase Auth a ese email; el invitado completa el registro y queda relacionado al autenticarse desde el enlace con su token exacto.
   - La búsqueda solo permite encontrar candidatos: no da acceso a sus perfiles ni a sus PRs. La relación aparece después de completar la autenticación/verificación del enlace.
   - Desde esa lista, permitir abrir el detalle de un atleta con la información de perfil disponible y su progreso/PRs.
   - Incluir en el detalle una sección de rutinas con un botón deshabilitado y marcado “Próximamente”; no se implementan rutinas todavía.
   - Permitir solicitar la desvinculación desde las vistas de entrenador y atleta; mostrar el estado pendiente hasta que la otra parte confirme desde el enlace recibido por email.
   - Tras la confirmación, retirar la relación de las listas activas. La desvinculación administrativa es inmediata.

5. **Sesión**
   - Conservar refresh y restauración de sesión.
   - Limpiar correctamente tokens y usuario al cerrar sesión.
   - Validar compatibilidad de perfiles antiguos `trainer` durante la migración.

## 7. Migración de datos y SQL

Crear un script/migración idempotente nuevo en `backend/supabase/` con, como mínimo:

1. Verificar/crear la tabla `profiles.role`.
2. Agregar restricción CHECK para `admin`, `trainer`, `athlete`.
3. Migrar datos existentes:
   - por defecto: `trainer -> athlete`;
   - preservar temporalmente una lista separada de UUIDs que deban conservarse como `trainer`.
4. Crear `trainer_athletes` con FK, estado activo/finalizado e índice único parcial por `athlete_id` activo para garantizar un solo entrenador vigente y conservar historial.
5. Crear `trainer_invitations` con email normalizado, entrenador invitante, token almacenado de forma segura, expiración y estado; impedir invitaciones pendientes duplicadas.
6. Crear políticas RLS e índices para las nuevas tablas.
7. Actualizar políticas RLS de `personal_records` para acceso propio y lectura del entrenador relacionado, y las de `profiles` para limitar acceso.
8. Guardar historial de desvinculación (quién y cuándo; motivo opcional) y soportar una relación futura con otro entrenador.
9. Crear `trainer_unlink_requests` con token de un solo uso, destinatario, expiración y estado para confirmar desvinculaciones.

Para invitaciones y confirmaciones, configurar Resend en el backend (`RESEND_API_KEY` y `RESEND_FROM_EMAIL`) y las URLs de retorno web/móvil permitidas en Supabase Auth. `generate_link` crea la URL de acción pero no manda el correo; el backend la entrega a través de la API HTTPS de Resend. Los enlaces deben abrir la app, comprobar la sesión/email y llamar al backend para consumir la invitación o solicitud de desvinculación de forma idempotente. Para las notificaciones de desvinculación, el backend envía el correo por Resend (sin exponer credenciales al cliente).

Secuencia segura:

- Exportar los perfiles actuales y identificar cuáles son entrenadores reales.
- Convertir el resto a `athlete`.
- Resolver invitaciones pendientes y crear las relaciones aceptadas.
- Aplicar la restricción CHECK.
- Ejecutar pruebas RLS con usuarios reales o simulados.

El repositorio no tiene hoy un sistema de migraciones versionadas: `backend/supabase/` contiene scripts SQL de esquema. La implementación debe seguir ese patrón o establecer explícitamente una migración versionada; no se debe asumir que el SQL se aplica automáticamente al desplegar.

## 8. Pruebas requeridas

### Backend
- Registro público crea siempre `athlete`.
- Usuario registrado puede iniciar sesión y recuperar perfil.
- Entrenador puede iniciar sesión.
- Admin puede asignar el rol `trainer`.
- Usuario no admin recibe 403 al gestionar roles.
- La búsqueda devuelve solo coincidencias elegibles y datos mínimos; no filtra cuentas no atletas ni atletas ya relacionados o con invitación pendiente.
- La invitación solo puede aceptarla una sesión autenticada que presente el token exacto y cuyo email verificado corresponda al destinatario.
- Una invitación a un email sin cuenta permite registrarse y crea la relación al completar la autenticación/verificación.
- Invitaciones vencidas, canceladas, duplicadas o ya aceptadas no generan otra relación.
- Dos entrenadores intentando relacionar al mismo atleta simultáneamente no pueden crear dos relaciones.
- Atleta o entrenador relacionado puede iniciar la desvinculación; la otra parte la confirma por email y admin puede finalizarla inmediatamente.
- La relación queda activa mientras espera confirmación; al completarse se revoca el acceso y se notifica a ambas partes.
- La desvinculación mantiene el historial y permite una relación futura con otro entrenador.
- Atleta solo accede a sus propios PRs.
- Entrenador solo consulta perfil/PRs de atletas relacionados; no puede mutar sus PRs.
- Entrenador no accede a atletas no asignados.
- Refresh conserva el rol correcto.
- Cambio de rol revoca o limita permisos al siguiente request según diseño de caché.
- Recuperación de contraseña sigue disponible para los tres roles.

### Frontend
- Registro público crea una cuenta atleta.
- Login funciona con atleta, entrenador y admin.
- Restauración de sesión conserva el rol.
- Navegación adapta vistas por rol.
- El entrenador puede enviar una invitación por email y, tras completar la autenticación/verificación del enlace, el atleta aparece en su lista.
- El atleta y el entrenador pueden iniciar una desvinculación desde la app.
- La otra parte confirma la desvinculación desde un enlace de email; admin puede terminarla de inmediato.
- Ambas partes reciben email cuando termina la relación.
- El buscador por nombre/apellido muestra atletas disponibles sin exponer su email ni devolver atletas que ya estén relacionados.
- Encontrar un atleta no permite abrir su perfil ni consultar sus datos antes de completar la autenticación/verificación del enlace.
- El entrenador puede abrir el detalle de un atleta relacionado y ver la información disponible.
- El botón de rutinas está deshabilitado y marcado “Próximamente”.
- Atletas no ven controles de administración ni atletas ajenos.
- Mock auth permite escoger o simular cada rol.
- Los errores/cargas/vacíos están definidos para buscador, envío de invitación, aceptación y lista de atletas.

### Integración/Supabase
- RLS impide lectura/escritura cruzada.
- Migración conserva administradores existentes.
- Migración identifica correctamente cuentas `trainer` que deban convertirse en atletas.
- Invitaciones vencidas o inválidas no crean accesos.
- No puede haber más de una relación activa por atleta, pero se conserva el historial de relaciones anteriores.

## 9. Orden de implementación recomendado

1. Congelar la decisión de migración de cuentas existentes `trainer`.
2. Crear migración SQL y modelo de relación entrenador-atleta.
3. Extender roles en backend y mocks.
4. Cambiar registro público a `athlete`.
5. Implementar invitaciones/login por Supabase Auth, asociación automática, consulta y desvinculación de atletas relacionados.
6. Actualizar RLS y autorización por relación.
7. Actualizar modelos y construir la lista/detalle de atletas del entrenador.
8. Ejecutar migración y validaciones con datos reales.
9. Ejecutar suite backend, análisis Flutter y pruebas manuales por rol.

## 10. Criterios de aceptación

- [ ] Una cuenta nueva creada desde la aplicación tiene rol `athlete`.
- [ ] Un entrenador real puede iniciar sesión y recibe rol `trainer`.
- [ ] Un administrador puede gestionar roles y asignaciones.
- [ ] Las cuentas antiguas se migran sin perder acceso ni datos.
- [ ] Un atleta solo accede a su perfil y récords.
- [ ] Un entrenador accede únicamente a sus atletas asignados.
- [ ] Un entrenador puede buscar por nombre/apellido desde tres caracteres, seleccionar atletas disponibles en una lista y enviarles invitaciones.
- [ ] Si el email no tiene cuenta, el enlace de Supabase Auth permite registrarse y asociarse automáticamente tras verificar el email.
- [ ] Encontrar un atleta no concede acceso a sus datos; la relación solo se crea después de la autenticación/verificación del enlace.
- [ ] El entrenador puede consultar la lista y el detalle de sus atletas relacionados.
- [ ] Atleta o entrenador puede iniciar desvinculación; la otra parte confirma por email y admin puede desvincular inmediatamente.
- [ ] La relación permanece activa mientras espera confirmación y, al terminar, se revoca el acceso y se notifica a ambas partes.
- [ ] La sección de rutinas muestra un botón deshabilitado “Próximamente”; no se persisten ni cargan rutinas en esta fase.
- [ ] Un administrador conserva acceso global.
- [ ] La API rechaza asignaciones de rol y lecturas cruzadas no autorizadas.
- [ ] RLS y dependencias backend funcionan con los tres roles.
- [ ] Las pruebas automatizadas cubren los tres roles.

## 11. Decisiones acordadas antes de implementar

Decisiones ya definidas:

- Mantener como `trainer` la cuenta `kbeandoro@gmail.com`; migrar las demás cuentas antiguas según se confirme que no son entrenadores reales.
- Buscar cuentas existentes por email y permitir también invitar emails sin cuenta; si no existe perfil, no se muestra nombre hasta el registro.
- Usar Supabase Auth para generar enlaces de invitación/login y Resend desde el backend para entregarlos.
- El entrenador solo consulta PRs; no los edita.
- No agregar pantalla de administración de entrenadores en esta entrega.
- Mostrar datos básicos, sin email del atleta.
- Mostrar el botón de rutinas deshabilitado como “Próximamente”.
- Atleta o entrenador puede iniciar desvinculación; la otra parte confirma por email. Admin puede desvincular libremente sin aprobación bilateral.
- Mientras la solicitud espera confirmación, la relación sigue activa; al completarse, termina y ambas partes reciben notificación.
- Supabase Auth se usa para los enlaces; no se agrega una pantalla de administración.

## 12. Impacto confirmado en las features existentes

| Área | Cambio necesario |
|---|---|
| Backend auth/users | Añadir rol `athlete`, fijar registro público a atleta y mantener login/refresh por perfil persistido. |
| Backend de entrenadores | Añadir búsqueda por nombre/apellido, envío/aceptación de invitaciones, lista, detalle y verificación de pertenencia en servicios/repositorios. |
| Backend records | Añadir lectura de PRs de un atleta solo para su entrenador; las operaciones de escritura siguen siendo del atleta. |
| Flutter navegación | Actualizar `AppShell` para mostrar destinos por rol. |
| Flutter entrenador | Crear lista, buscador, envío/aceptación y detalle de atletas; rutinas como placeholder sin lógica ni persistencia. |
| Supabase SQL | Agregar tablas de invitaciones y relaciones, restricción de un entrenador activo por atleta, historial de desvinculación, índices y políticas RLS. |
| Feature docs | Actualizar `docs/features/01-menu-navegacion-responsivo.md` y `docs/features/06-persistencia-records-usuario.md`; agregar una nueva feature spec para gestión de atletas/invitaciones. |
