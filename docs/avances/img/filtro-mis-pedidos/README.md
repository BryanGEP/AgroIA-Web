# BK-33 · Prueba en el navegador del filtro por estado en «Mis pedidos»

**Fecha:** 6 de diciembre de 2026 · **Rama:** `feat/filtro-mis-pedidos`

Prueba hecha con Google Chrome (sin interfaz) controlado por Playwright, contra el entorno
local de `docker compose` (`web`, `svc-usuarios`, `svc-tienda`). Playwright se instaló en un
entorno temporal fuera del repositorio; no es una dependencia del proyecto.

## Datos

- Cuenta de demostración `cliente@demo.agroia.test` (`cargar_usuarios_demo`).
- Catálogo de demostración (`cargar_datos_demo`).
- 27 pedidos creados solo para esta prueba en la base local de svc-tienda: 1 pendiente,
  2 pagados, 1 enviado y 23 entregados (más de 20, para ver la paginación con filtro).
  Ninguno cancelado, para ver el estado vacío. Se borran con
  `limpiar_datos_prueba --usuarios <id>` de svc-tienda.

## Capturas

| Archivo | Qué muestra |
| --- | --- |
| `01-todos-escritorio.png` | Al entrar: chip «Todos» activo, 27 pedidos y el paginador. |
| `02-pendientes-htmx-escritorio.png` | Clic en «Pendientes de pago» con HTMX: solo el pedido pendiente; la URL cambia a `?estado=pendiente`. |
| `03-entregados-pagina-1.png` | «Entregados»: 20 pedidos y el paginador. |
| `04-entregados-pagina-2-htmx.png` | Página 2 desde el paginador: la URL conserva el filtro (`?estado=entregado&page=2`), 3 pedidos. |
| `05-cancelados-vacio.png` | Estado vacío del filtro: «No tienes pedidos cancelados» con «Ver todos tus pedidos». |
| `06-pagados-con-teclado.png` | Tab hasta «Pagados» y Enter: el foco sigue en el chip después del cambio (anillo de foco visible). |
| `07-estado-desconocido.png` | `?estado=borrado`: se ignora, «Todos» activo y se ven los pedidos. |
| `08-pagados-sin-javascript.png` | Sin JavaScript: el chip es un enlace normal y la página carga filtrada. |
| `09-todos-movil.png` | Celular (390 px): los chips se desplazan de lado. |
| `10-enviados-movil.png` | Celular: tocar «Enviados» filtra la lista. |

## Resultados

Las 21 comprobaciones de funcionamiento pasaron (`resultados.json`):

- El chip cambia la lista y la URL sin recargar la página (HTMX), y sin JavaScript funciona
  como enlace.
- El chip activo lleva `aria-current="page"` y se distingue también por el peso de la letra
  (700 contra 400) y el borde (2 px contra 1 px), no solo por el color.
- El paginador conserva el filtro; el botón Atrás vuelve a la página y al chip anteriores.
- Con teclado, el foco se queda en el chip elegido.
- Un estado desconocido se ignora.

Una comprobación falló: **errores de CSP en la consola** («Applying inline style violates
… style-src 'self'») al usar Atrás o Adelante del navegador. No los causa este cambio: el
catálogo da los mismos errores al volver atrás después de filtrar, y no aparecen al cargar
ni al filtrar. Pasan cuando HTMX restaura una página guardada en su historial. La página se
restaura bien (URL y chip correctos); queda como tarea aparte revisar qué estilo en línea
bloquea la CSP.
