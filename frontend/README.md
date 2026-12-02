# Mio App - Frontend Flutter

Aplicación cliente en Flutter para la plataforma **Mio**, estructurada bajo Clean Architecture (Domain, Data, Presentation) y Material 3.

## Prerrequisitos
- Flutter SDK (versión >= 3.0.0)
- Navegador Google Chrome (para desarrollo web) o entorno C++ Desktop para Windows

## Instalación y Ejecución

### 1. Descargar dependencias
```bash
flutter pub get
```

### 2. Análisis estático y linter
```bash
flutter analyze
```

### 3. Ejecución de pruebas unitarias
```bash
flutter test
```

### 4. Levantar la aplicación
Asegúrate de que el Backend esté ejecutándose en `http://127.0.0.1:8000`.

- Para ejecutar en Google Chrome (fijando el puerto configurado en CORS):
```bash
flutter run -d chrome --web-port=3000
```

- Para ejecutar en Windows Desktop:
```bash
flutter run -d windows
```

## Configuración de Red
La URL base del backend se inyecta en compile-time con `--dart-define=API_BASE_URL=...` (ver `lib/core/constants/api_endpoints.dart`). Sin ese define, el default es `http://127.0.0.1:8000`.

## Acceso con Google

El frontend usa Supabase Auth para iniciar sesión o crear una cuenta con Google. Configurá `SUPABASE_URL` y `SUPABASE_ANON_KEY` con el Project URL y la clave publicable (anon) del proyecto; nunca uses la `service_role` en el frontend. En **Authentication → URL Configuration** de Supabase, agregá los orígenes locales y de producción como Redirect URLs permitidas.

El registro por email inicia sesión y abre el dashboard si Supabase devuelve una sesión. Si está activada la confirmación de email, la app confirma que la cuenta se creó y pide verificar el correo; no abre el dashboard hasta que el usuario pueda autenticarse.

Para desarrollo web local:

```bash
flutter run -d chrome --web-port=3000 \
  --dart-define=SUPABASE_URL=https://YOUR_PROJECT_REF.supabase.co \
  --dart-define=SUPABASE_ANON_KEY=YOUR_PUBLISHABLE_OR_ANON_KEY
```

En Vercel, definí `SUPABASE_URL` y `SUPABASE_ANON_KEY` en Environment Variables junto con `API_BASE_URL`. El script de build las pasa a Flutter como `--dart-define`.

## Despliegue en Vercel
1. Root Directory del proyecto: `frontend`.
2. En el panel de Vercel, definir `API_BASE_URL` = URL pública del backend en Render (sin barra final).
3. El build usa `scripts/vercel_build.sh` + `vercel.json` (output `build/web`, rewrite SPA).

Detalle completo: [`docs/despliegue_cloud_y_pwa.md`](../docs/despliegue_cloud_y_pwa.md).
