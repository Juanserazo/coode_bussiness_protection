# Tiendas de ensayo (E01)

Tres empresas ficticias, cada una con una tienda que envía su inventario por la API. Usa el aviso
sintético `COODE-DEMO-001` sobre el componente `checkout-demo`. No modifica código de producción.

| Empresa | Tienda | Primera lectura | Estado |
|---|---|---|---|
| Empresa A (ensayo) | `tienda-a.example.com` | `1.0.0` | Aplica, abre caso |
| Empresa B (ensayo) | `tienda-b.example.com` | `2.0.0` | Descartado con evidencia |
| Empresa C (ensayo) | `tienda-c.example.com` | sin versión | Por confirmar |

## Con Docker

Desde la raíz de `coode_bussiness_protection`, con Docker en ejecución:

```sh
docker compose -f demo_stores/compose.yaml up -d --build --wait
docker compose -f demo_stores/compose.yaml exec api python demo_stores/demo.py seed
docker compose -f demo_stores/compose.yaml exec api python demo_stores/demo.py verify
docker compose -f demo_stores/compose.yaml exec api python demo_stores/demo.py close-a
docker compose -f demo_stores/compose.yaml exec api python demo_stores/demo.py verify
```

Los PDF quedan en `demo_stores/.runtime/pdf/`: `tienda-a-antes.pdf` y `tienda-a-despues.pdf`.
La API escucha en `127.0.0.1:8766`. Si el puerto está ocupado, define `DEMO_API_PORT` antes de `up`.

### Reinicio

```sh
docker compose -f demo_stores/compose.yaml down -v
docker compose -f demo_stores/compose.yaml up -d --wait
```

`down -v` borra la base de la demo. El siguiente `seed` detecta el reinicio y descarta las claves y
los PDF anteriores.

El reinicio reproduce las mismas empresas, tiendas, `event_id`, estados y transiciones. Las claves de
fuente, las fechas y los bytes del PDF cambian, porque una lectura de más de 24 horas deja de estar
vigente y por eso `observed_at` es la hora actual. Repetir `seed` o `close-a` sin reiniciar reenvía las
mismas lecturas y no duplica datos.

## Ver la demo en el portal (opcional)

Las empresas de la demo con Docker tienen dueños sintéticos sin inicio de sesión. Para verlas en el
portal, usa el backend y Keycloak locales con una base separada. No hace falta cambiar el frontend.
La API del contenedor no sirve para esto: desde dentro, `localhost:8080` no llega a Keycloak.

1. Detén la demo con Docker (`down`), levanta Keycloak e inicia el backend, en PowerShell:

   ```powershell
   docker compose -f compose.keycloak.yml up -d
   New-Item -ItemType Directory -Force demo_stores/.runtime/local
   $env:DEMO_RUNTIME_DIR = "demo_stores/.runtime/local"
   $env:COODE_DATABASE_URL = "sqlite:///demo_stores/.runtime/local/portal.sqlite3"
   uv run --locked --python 3.12 python -m alembic upgrade head
   uv run --locked --python 3.12 python -m uvicorn coode_portal.asgi:app --host 127.0.0.1 --port 8766
   ```

2. Inicia el frontend (`npm.cmd run dev`) y regístrate en `http://localhost:4321/portal/`.
   **No crees la empresa**: la crea `seed`.
3. En otra terminal, define las mismas dos variables y ejecuta:

   ```powershell
   uv run --locked --python 3.12 python demo_stores/demo.py seed --portal-user <tu-usuario>
   ```

4. Recarga el portal. Verás la tienda A; ejecuta `close-a` para ver el cierre y el segundo PDF.

Para reiniciar este modo, detén el backend y borra `demo_stores/.runtime/local/`.

## Qué comprueba `verify`

- Estado de las tres tiendas y caso de A abierto o cerrado.
- La empresa B no puede leer la tienda A ni descargar su PDF (capa de aplicación).
- La clave de la fuente B recibe 401 al escribir en la tienda A (HTTP).
- El texto de los PDF de A muestra la apertura y el cierre.

## Límites conocidos

- **Fecha de revisión del aviso: no aparece en el PDF.** El PDF muestra `Inventario observado`
  (fecha de la lectura) y `Fecha de corte` (cuándo se evaluó esa lectura). No muestra cuándo se revisó
  el aviso `COODE-DEMO-001`, que la regla P0 pide como segunda fecha. Requiere cambiar
  `coode_portal/infrastructure/reporting.py` y definir de dónde sale esa fecha.
- **No se registran avisos.** `COODE-DEMO-001` es una constante del dominio y se aplica al recibir
  cada lectura.
- Las empresas y conexiones se crean con los casos de uso, no por HTTP, porque el portal exige una
  sesión de navegador. El inventario sí entra por `POST /api/sources/{asset_id}/inventory`.
- `.runtime/` guarda las claves de fuente en texto plano. Está ignorado por Git.
