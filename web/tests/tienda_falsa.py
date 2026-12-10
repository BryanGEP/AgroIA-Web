"""svc-tienda simulado para las pruebas de web (httpx.MockTransport)."""

import json

import httpx

CATEGORIAS = [
    {"id": 1, "nombre": "Fungicidas", "slug": "fungicidas", "descripcion": "", "activa": True},
    {"id": 2, "nombre": "Riego", "slug": "riego", "descripcion": "", "activa": True},
]


def producto(slug: str = "caldo-bordeles", **cambios) -> dict:
    datos = {
        "id": 1,
        "nombre": "Caldo bordelés 1 kg",
        "slug": slug,
        "categoria": "fungicidas",
        "descripcion": "Mezcla de sulfato de cobre y cal.",
        "precio": "1250.50",
        "stock": 35,
        "unidad": "kg",
        "imagen": None,
        "ficha_tecnica": {
            "ingrediente_activo": "Sulfato de cobre",
            "composicion": {"Cu": "25%", "Ca": "10%"},
            "tallas": ["M", "G"],
            "proteccion_uv": True,
        },
        "activo": True,
        "disponible": True,
        "creado_en": "2026-10-22T10:00:00-06:00",
    }
    datos.update(cambios)
    return datos


def resenas(*lista: dict, total: int | None = None, promedio: str | None = None) -> dict:
    """La respuesta de GET /productos/<slug>/resenas/: la página, el promedio y el reparto."""
    reparto = {str(n): sum(1 for r in lista if r["calificacion"] == n) for n in range(5, 0, -1)}
    return {
        "count": len(lista) if total is None else total,
        "next": None,
        "previous": None,
        "results": list(lista),
        "promedio": promedio,
        "distribucion": reparto,
    }


def resena(
    calificacion: int = 5, texto: str = "Funcionó muy bien.", id: int = 1, **cambios
) -> dict:
    datos = {
        "id": id,
        "calificacion": calificacion,
        "texto": texto,
        "autor": "Cliente verificado",
        "creado_en": "2026-12-07T13:20:00-06:00",
    }
    datos.update(cambios)
    return datos


class TiendaFalsa:
    """Responde como svc-tienda y guarda las peticiones que recibió."""

    def __init__(self):
        self.peticiones: list[httpx.Request] = []
        self.productos = [
            producto(),
            producto("manguera", nombre="Manguera de goteo", categoria="riego", stock=4),
        ]
        self.caida = False
        self.imagenes: dict[str, tuple[bytes, str]] = {}
        self.conteo: int | None = None  # para simular más páginas
        self.categorias = list(CATEGORIAS)  # se paginan de 20 en 20, como en svc-tienda
        self.resenas = resenas()  # las reseñas visibles de cualquier producto (BK-57)
        self.resenas_caidas = False  # svc-tienda responde 500 solo en las reseñas

    def __call__(self, peticion: httpx.Request) -> httpx.Response:
        self.peticiones.append(peticion)
        if self.caida:
            raise httpx.ConnectError("svc-tienda caído")
        ruta = peticion.url.path
        if ruta == "/api/v1/categorias/":
            pagina = int(peticion.url.params.get("page", "1"))
            inicio = (pagina - 1) * 20
            hay_mas = len(self.categorias) > inicio + 20
            return httpx.Response(
                200,
                json={
                    "count": len(self.categorias),
                    "next": f"http://svc-tienda:8000{ruta}?page={pagina + 1}" if hay_mas else None,
                    "previous": None,
                    "results": self.categorias[inicio : inicio + 20],
                },
            )
        if ruta == "/api/v1/productos/":
            if peticion.url.params.get("page", "1") not in ("1",):
                return httpx.Response(404, json={"error": "no_encontrado", "detalle": "x"})
            return httpx.Response(
                200,
                json={
                    "count": self.conteo or len(self.productos),
                    "next": None,
                    "previous": None,
                    "results": self.productos,
                },
            )
        if ruta.startswith("/api/v1/productos/") and ruta.endswith("/resenas/"):
            if self.resenas_caidas:
                return httpx.Response(500, json={"error": "error", "detalle": "x"})
            pagina = int(peticion.url.params.get("page", "1"))
            if pagina > 1 and pagina > -(-self.resenas["count"] // 20):
                return httpx.Response(404, json={"error": "no_encontrado", "detalle": "x"})
            return httpx.Response(200, json=self.resenas)
        if ruta.startswith("/api/v1/productos/"):
            slug = ruta.rstrip("/").rsplit("/", 1)[-1]
            for p in self.productos:
                if p["slug"] == slug:
                    return httpx.Response(200, json=p)
            return httpx.Response(404, json={"error": "no_encontrado", "detalle": "x"})
        if ruta.startswith("/media/"):
            clave = ruta.removeprefix("/media/")
            if clave in self.imagenes:
                contenido, tipo = self.imagenes[clave]
                return httpx.Response(200, content=contenido, headers={"content-type": tipo})
            return httpx.Response(404, text="no")
        return httpx.Response(404, text=json.dumps({"error": "no_encontrado"}))

    def parametros(self, indice: int = -1) -> dict:
        productos = [p for p in self.peticiones if p.url.path == "/api/v1/productos/"]
        return dict(productos[indice].url.params)
