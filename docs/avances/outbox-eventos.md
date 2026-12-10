# BK-68 · Patrón outbox para los eventos de negocio

**Problema:** `publicar_al_confirmar` publicaba en Redis después del commit. Si Redis estaba caído, o el proceso moría entre el commit y el `XADD`, el evento se perdía (solo quedaba una línea de log).

**Qué se hizo**
- App compartida `agroia_comun.outbox` (tabla `outbox_evento`, migración en `comun`), activada en svc-usuarios y svc-tienda.
- `publicar_al_confirmar` guarda el sobre en la tabla dentro de la transacción de negocio y, al confirmar, intenta publicarlo enseguida.
- Relevo (`agroia_comun.outbox.relevo`): publica los pendientes con `SELECT … FOR UPDATE SKIP LOCKED`, con espera creciente (hasta 30 s) si Redis sigue caído, y borra lo publicado a las 24 h. Corre como hilo en `svc-usuarios-eventos` y en el contenedor nuevo `svc-tienda-eventos` (`manage.py publicar_outbox`). Son 14 contenedores.
- Garantía al menos una vez: un duplicado lleva el mismo id de sobre y los consumidores ya lo descartan.
- Sin cambios en svc-contenido ni svc-ia (sus solicitudes de IA tienen su propio ciclo de reintentos).

**Pruebas:** pedido creado con Redis caído y evento publicado una sola vez al volver; registro con Redis caído; rollback sin evento; duplicado con el mismo id; tipo desconocido que no detiene al resto; orden y lotes; limpieza; comando `--una-vez`.

**Más detalle:** `docs/eventos.md`, «Outbox».
