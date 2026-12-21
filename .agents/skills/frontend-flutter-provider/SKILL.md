---
name: frontend-flutter-provider
description: >-
  Usa esta skill al crear, modificar o depurar pantallas, widgets, providers,
  datasources, modelos o tests dentro de frontend/ en ForgiaLab (Flutter, Dart,
  Provider y diseño responsive mobile/web).
---

# Convenciones Frontend Flutter + Provider (`frontend-flutter-provider`)

Sigue estas convenciones reales de `frontend/` al implementar cambios en Dart/Flutter.

## 1. Estructura del Código
- `frontend/lib/core/`:
  - `constants/` (`api_endpoints.dart`, `app_colors.dart`, `supabase_config.dart`).
  - `layout/` (`app_shell.dart`).
  - `network/` (`api_client.dart`).
  - `theme/` (`app_theme.dart`).
  - `utils/` y `widgets/` reutilizables.
- `frontend/lib/features/<modulo>/`:
  - `data/`: `datasources/`, `models/`, `repositories/`.
  - `domain/`: `entities/`.
  - `presentation/`: `providers/`, `screens/`, `widgets/`.
- Módulos existentes: `auth`, `dashboard`, `health`, `profile`, `records`, `trainer`.

## 2. Estado, Networking y UI
- **State Management**: usa **`Provider`** (`MultiProvider` en `frontend/lib/main.dart`, `ChangeNotifier`). Registra nuevos providers en `main.dart` solo cuando necesiten alcance global.
- **Networking**:
  - Centraliza URLs en `ApiEndpoints` (`lib/core/constants/api_endpoints.dart`).
  - Realiza peticiones HTTP mediante `ApiClient` (`lib/core/network/api_client.dart`).
  - Mapea explícitamente campos JSON `snake_case` del backend a propiedades `camelCase` en Dart dentro de `data/models/`.
- **Responsive Design**:
  - Contempla **Mobile (`< 600px`)** y **Web/Desktop (`>= 600px`)** usando `LayoutBuilder` o `MediaQuery` y reutilizando `AppTheme` / `AppColors`.
  - Evita overflows horizontales o alturas rígidas en formularios y tablas.
- **Estados obligatorios**: maneja carga (`loading`), error legible (con opción de reintentar si aplica), estado vacío (`empty`) y éxito.
- **Limpieza de recursos**: en todo `StatefulWidget` o `ChangeNotifier`, libera `TextEditingController`, `ScrollController`, `FocusNode`, `AnimationController` y `StreamSubscription` en `dispose()`.

## 3. Pruebas (`frontend/test/`)
- Sigue el patrón existente en `frontend/test/` (por ejemplo `records_provider_test.dart`, `routine_screen_test.dart`, `auth_provider_test.dart`).
- Usa fakes/mocks para datasources o clientes HTTP: los tests no deben depender de backend ni Supabase en vivo.
- Verifica renderizado, transiciones de estado y casos de error/validación.

## 4. Verificación Obligatoria
Ejecuta desde `frontend/`:
```bash
flutter analyze
flutter test test/<archivo_o_carpeta_afectada>
```
Asegúrate de no introducir warnings ni errores en `flutter analyze`.
