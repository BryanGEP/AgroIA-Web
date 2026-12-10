"""Outbox de eventos de negocio (BK-68). Ver docs/eventos.md, «Outbox».

App de Django compartida: un servicio la activa con `agroia_comun.outbox` en
INSTALLED_APPS y migra su base. `publicar_al_confirmar` guarda el evento en la tabla
`outbox_evento` dentro de la transacción de negocio; `relevo` lo publica en Redis.
"""
