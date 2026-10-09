# Strange Spoon bot

Monta y sube a YouTube los Shorts del canal **Strange Spoon**.

Cada hora (GitHub Actions) revisa la carpeta de Google Drive:

```
Strange Spoon/
├── Pending/
│   └── 2026-10-10_1/
│       ├── short.json   ← lo deja Claude cada mañana
│       ├── clip1.mp4    ← tú subes aquí los clips de Veo / Sora
│       └── clip2.mp4
└── Published/           ← aquí acaban los ya subidos (con published.txt y el enlace)
```

Cuando una carpeta tiene `short.json` y todos sus clips, el bot:
1. Pasa los clips a vertical 1080×1920 y los une (por orden alfabético: clip1, clip2…).
2. Genera la voz del narrador (Edge TTS, gratis) y la acelera un poco si no cabe.
3. Baja el sonido de los clips de fondo, añade subtítulos palabra a palabra y el gancho en el primer segundo (la "miniatura").
4. Lo sube a YouTube programado a `publish_at`, marcado como contenido sintético.
5. Mueve la carpeta a `Published`.

Si algo falla, deja un `ERROR.txt` en la carpeta. Arréglalo y borra ese archivo para reintentar.

## Formato de `short.json`

```json
{
  "title": "Romans Paid a Tax on Pee",
  "hook": "Rome taxed your pee?",
  "narration": "Unas 35-40 palabras en inglés (≈16 s)...",
  "description": "Texto de la descripción con #hashtags",
  "tags": ["history", "rome", "facts"],
  "publish_at": "2026-10-10T13:00:00+02:00",
  "clips": 2,
  "prompts": ["prompt del clip 1", "prompt del clip 2"]
}
```

## Secretos necesarios (Settings → Secrets and variables → Actions)

| Nombre | Valor |
|---|---|
| `GOOGLE_CLIENT_ID` | ID de cliente OAuth |
| `GOOGLE_CLIENT_SECRET` | Secreto del cliente |
| `GOOGLE_REFRESH_TOKEN` | Refresh token del OAuth Playground |
| `DRIVE_FOLDER_ID` | ID de la carpeta "Strange Spoon" de Drive (lo que va tras `/folders/` en la URL) |

## Ajustes opcionales (variables de entorno en `shorts.yml`)

- `VOICE` (por defecto `en-US-AndrewNeural`). Otras: `en-US-ChristopherNeural` (grave), `en-GB-RyanNeural` (británico).
- `CLIP_VOLUME` (0.18): volumen del sonido de los clips bajo la voz.
- `MAX_PER_RUN` (3): máximo de vídeos por ejecución.

## Prueba local

```
python bot.py --local carpeta_con_short_json_y_clips
```
