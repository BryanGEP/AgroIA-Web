"""Carga categorías y productos de demostración para el cultivo del aguacate.

    docker compose exec svc-tienda python manage.py cargar_datos_demo

Se puede correr varias veces: actualiza por slug y no duplica. Restablece precio, stock
y ficha técnica de los productos de demostración a sus valores originales.
"""

from decimal import Decimal
from pathlib import Path

from django.core.management.base import BaseCommand
from django.db import transaction

from apps.catalogo.models import Categoria, Producto

CATEGORIAS = [
    ("fungicidas", "Fungicidas", "Prevención y control de antracnosis, roña y otras enfermedades."),
    ("fertilizantes", "Fertilizantes", "Nutrición al suelo y foliar para huertas de aguacate."),
    ("herramientas", "Herramientas", "Poda, cosecha y trabajo diario en la huerta."),
    ("riego", "Riego", "Riego por goteo y microaspersión."),
    ("proteccion", "Protección", "Equipo de protección personal y para el cultivo."),
]

# (slug, categoría, nombre, precio, stock, unidad, descripción, ficha técnica, foto)
PRODUCTOS = [
    (
        "oxicloruro-de-cobre-50-ph-1-kg",
        "fungicidas",
        "Oxicloruro de cobre 50% PH 1 kg",
        "245.00",
        40,
        "kg",
        (
            "Fungicida preventivo de contacto para antracnosis y roña del aguacate. "
            "Se aplica antes de que aparezcan los síntomas, al inicio de la temporada de "
            "lluvias, cuando el follaje está más expuesto. No penetra la hoja, así que hay "
            "que cubrir bien el envés. Sigue las indicaciones de la etiqueta para la dosis y "
            "el intervalo de seguridad."
        ),
        {
            "ingrediente_activo": "Oxicloruro de cobre 50%",
            "formulacion": "Polvo humectable",
            "dosis": "2 a 3 kg/ha",
            "intervalo_seguridad": "1 día",
            "presentacion": "Bolsa de 1 kg",
        },
        "oxicloruro.webp",
    ),
    (
        "caldo-bordeles-1-kg",
        "fungicidas",
        "Caldo bordelés 1 kg",
        "185.00",
        35,
        "kg",
        (
            "Mezcla de sulfato de cobre y cal, tradicional para prevenir hongos en follaje y "
            "fruto. Se prepara en el momento de la aplicación y se usa en huertas con historial "
            "de antracnosis. Es una opción de bajo costo para el manejo preventivo. No aplicar "
            "en floración abierta ni con sol intenso."
        ),
        {
            "ingrediente_activo": "Sulfato de cobre pentahidratado + cal",
            "dosis": "1 kg en 100 L de agua",
            "presentacion": "Bolsa de 1 kg",
        },
        "caldo-bordeles.webp",
    ),
    (
        "azoxistrobina-25-sc-1-l",
        "fungicidas",
        "Azoxistrobina 25% SC 1 L",
        "1150.00",
        12,
        "litro",
        (
            "Fungicida sistémico para el control de antracnosis en floración y amarre de "
            "fruto. Penetra la hoja y protege por más tiempo que los de contacto. Se usa "
            "cuando ya hay síntomas o cuando el clima favorece la enfermedad. Rota con otros "
            "modos de acción para evitar resistencia."
        ),
        {
            "ingrediente_activo": "Azoxistrobina 250 g/L",
            "formulacion": "Suspensión concentrada",
            "dosis": "0.5 a 0.75 L/ha",
            "intervalo_seguridad": "7 días",
            "categoria_toxicologica": "Ligeramente tóxico (banda verde)",
        },
        "azoxistrobina.webp",
    ),
    (
        "azufre-humectable-80-5-kg",
        "fungicidas",
        "Azufre humectable 80% 5 kg",
        "320.00",
        25,
        "kg",
        (
            "Fungicida y acaricida de contacto; también corrige deficiencias de azufre. "
            "Sirve para el control de roña y ácaros en el follaje. Se aplica con equipo de "
            "protección y sin mezclar con aceites. No aplicar con temperaturas mayores a "
            "30 °C para evitar quemaduras."
        ),
        {
            "ingrediente_activo": "Azufre elemental 80%",
            "dosis": "3 a 5 kg/ha",
            "presentacion": "Saco de 5 kg",
        },
        "azufre.webp",
    ),
    (
        "urea-46-costal-50-kg",
        "fertilizantes",
        "Urea 46% costal 50 kg",
        "690.00",
        60,
        "costal",
        (
            "Fertilizante nitrogenado de alta concentración para la etapa de crecimiento "
            "vegetativo. Aporta el nitrógeno que la huerta necesita para formar brotes y "
            "hojas nuevas. Se aplica al suelo o en fertirriego, según el análisis de suelo. "
            "No abusar: el exceso de nitrógeno favorece el follaje y reduce la floración."
        ),
        {
            "composicion": {"N": "46%"},
            "dosis": "Según análisis de suelo",
            "presentacion": "Costal de 50 kg",
        },
        "urea.webp",
    ),
    (
        "triple-17-costal-50-kg",
        "fertilizantes",
        "Fertilizante triple 17 costal 50 kg",
        "780.00",
        45,
        "costal",
        (
            "Fórmula balanceada de nitrógeno, fósforo y potasio para mantenimiento de la "
            "huerta. Aporta los tres nutrientes principales en partes iguales, ideal para "
            "etapas de crecimiento y producción. Se aplica al suelo, incorporándolo "
            "ligeramente. No sustituye el análisis de suelo: ajusta la dosis según lo "
            "que necesite tu huerta."
        ),
        {
            "composicion": {"N": "17%", "P2O5": "17%", "K2O": "17%"},
            "presentacion": "Costal de 50 kg",
        },
        "triple-17.webp",
    ),
    (
        "nitrato-de-potasio-25-kg",
        "fertilizantes",
        "Nitrato de potasio soluble 25 kg",
        "1350.00",
        20,
        "costal",
        (
            "Potasio y nitrógeno solubles para fertirriego en llenado de fruto. Se disuelve "
            "fácilmente en agua y se aplica por goteo o aspersión foliar. Ayuda a mejorar el "
            "tamaño, el peso y la calidad del fruto. No aplicar en exceso: el potasio en exceso "
            "puede bloquear la absorción de magnesio y calcio."
        ),
        {
            "composicion": {"N": "13.5%", "K2O": "46%"},
            "uso": "Fertirriego y aplicación foliar",
            "presentacion": "Saco de 25 kg",
        },
        "nitrato-potasio.webp",
    ),
    (
        "quelato-de-zinc-y-boro-1-l",
        "fertilizantes",
        "Quelato de zinc y boro 1 L",
        "295.00",
        30,
        "litro",
        (
            "Micronutrientes foliares para mejorar floración y amarre de fruto. El zinc "
            "y el boro son clave en la formación de flores y en la retención de frutos. "
            "Se aplica por aspersión foliar, preferiblemente en la mañana o al atardecer. "
            "No mezclar con productos de reacción alcalina."
        ),
        {"composicion": {"Zn": "5%", "B": "2%"}, "dosis": "1 a 2 L/ha", "aplicacion": "Foliar"},
        "quelato-zinc.webp",
    ),
    (
        "composta-de-lombriz-40-kg",
        "fertilizantes",
        "Composta de lombriz 40 kg",
        "210.00",
        50,
        "costal",
        (
            "Abono orgánico que mejora la estructura del suelo y la retención de humedad. "
            "Aporta materia orgánica y microorganismos benéficos que ayudan a las raíces. "
            "Se aplica al pie del árbol, mezclándolo con la tierra. Es una opción segura "
            "para huertas orgánicas y para recuperar suelos degradados."
        ),
        {
            "materia_organica": "≥ 30%",
            "presentacion": "Costal de 40 kg",
            "certificacion": "Orgánico",
        },
        "composta.webp",
    ),
    (
        "tijera-de-poda-profesional",
        "herramientas",
        "Tijera de poda profesional",
        "420.00",
        18,
        "pieza",
        (
            "Tijera de una mano con hojas de acero templado para ramas de hasta 2.5 cm. "
            "Sirve para poda de formación, saneamiento y cosecha. El mango ergonómico reduce "
            "la fatiga en jornadas largas. Mantén la hoja limpia y afilada para cortes limpios "
            "que cicatricen rápido."
        ),
        {"material": "Acero al carbono", "corte_maximo": "25 mm", "garantia": "1 año"},
        "tijera-poda.webp",
    ),
    (
        "serrote-de-poda-curvo",
        "herramientas",
        "Serrote de poda curvo 33 cm",
        "365.00",
        15,
        "pieza",
        (
            "Serrote de dientes triples para ramas gruesas de aguacate. La hoja curva permite "
            "cortar en ángulos difíciles sin forzar la muñeca. Se usa en poda de renovación y "
            "para retirar ramas secas o dañadas. Mantén la hoja limpia y engrasada para que el "
            "corte sea rápido y seguro."
        ),
        {"longitud_hoja": "33 cm", "material": "Acero SK5", "incluye": "Funda"},
        "serrote-poda.webp",
    ),
    (
        "cortador-de-aguacate-con-bolsa",
        "herramientas",
        "Cortador de aguacate con bolsa y garrocha",
        "780.00",
        10,
        "pieza",
        (
            "Gancho cortador con bolsa de lona para cosechar fruta alta sin golpearla. La "
            "garrocha extensible alcanza hasta 4 metros, ideal para árboles altos. La bolsa "
            "recibe el fruto y evita que caiga al suelo. Se recomienda limpiar la bolsa después "
            "de cada jornada para evitar hongos."
        ),
        {"longitud_garrocha": "Extensible hasta 4 m", "material": "Aluminio y lona"},
        "cortador-aguacate.webp",
    ),
    (
        "bomba-aspersora-de-mochila-20-l",
        "herramientas",
        "Bomba aspersora de mochila 20 L",
        "1250.00",
        8,
        "pieza",
        (
            "Aspersora manual para aplicación de fungicidas y foliares. La mochila de 20 L "
            "permite trabajar varias horas sin rellenar. Incluye boquillas de cono y abanico "
            "para distintos tipos de aplicación. Lava el tanque después de cada uso para "
            "evitar mezclas incompatibles."
        ),
        {"capacidad": "20 L", "presion_maxima": "6 bar", "boquillas": "Cono y abanico"},
        "aspersora.webp",
    ),
    (
        "manguera-de-goteo-16-mm-100-m",
        "riego",
        "Manguera de goteo 16 mm, rollo 100 m",
        "890.00",
        22,
        "pieza",
        (
            "Cintilla con goteros integrados cada 30 cm para riego por goteo. Ahorra agua al "
            "llevarla directamente a la zona de raíces. El rollo de 100 m cubre hileras largas "
            "de árboles. Revisa que la presión no exceda la recomendada para evitar fugas."
        ),
        {
            "diametro": "16 mm",
            "separacion_goteros": "30 cm",
            "caudal": "2 L/h",
            "longitud": "100 m",
        },
        "manguera-goteo.webp",
    ),
    (
        "microaspersor-giratorio-paquete-50",
        "riego",
        "Microaspersor giratorio (paquete de 50)",
        "650.00",
        16,
        "pieza",
        (
            "Microaspersores para cubrir la zona de raíces del árbol. El giro de 360° distribuye "
            "el agua de manera uniforme en un radio de 3 metros. El paquete de 50 piezas es "
            "ideal para huertas pequeñas y medianas. Ajusta el caudal a las necesidades del "
            "cultivo y revisa que no se tapen con frecuencia."
        ),
        {"caudal": "40 L/h", "radio": "3 m", "piezas": 50},
        "microaspersor.webp",
    ),
    (
        "filtro-de-anillos-1-pulgada",
        "riego",
        "Filtro de anillos 1 pulgada",
        "540.00",
        12,
        "pieza",
        (
            "Filtro para evitar que se tapen goteros y microaspersores. Retiene arena, limo y "
            "partículas que arrastra el agua de riego. Se instala antes de la línea de goteo y "
            "se limpia abriendo la tapa y lavando los anillos. Revisarlo cada semana alarga la "
            "vida de todo el sistema."
        ),
        {"conexion": "1 pulgada", "malla": "120 mesh", "caudal_maximo": "5 m³/h"},
        "filtro-anillos.webp",
    ),
    (
        "tensiometro-para-suelo-30-cm",
        "riego",
        "Tensiómetro para suelo 30 cm",
        "980.00",
        6,
        "pieza",
        (
            "Mide la humedad del suelo para decidir cuándo regar. Se entierra a 30 cm de "
            "profundidad, en la zona activa de raíces. La lectura ayuda a evitar riegos "
            "innecesarios y a detectar sequías a tiempo. Mantén el bulbo de cerámica limpio y "
            "cebado con agua para que la lectura sea confiable."
        ),
        {"profundidad": "30 cm", "rango": "0 a 100 cbar"},
        "tensiometro.webp",
    ),
    (
        "guantes-de-nitrilo-par",
        "proteccion",
        "Guantes de nitrilo para agroquímicos (par)",
        "85.00",
        100,
        "pieza",
        (
            "Guantes resistentes a químicos para preparar y aplicar productos. El nitrilo "
            "protege las manos de fungicidas, fertilizantes y otros agroquímicos. El puño "
            "largo de 33 cm evita que el producto escurra hacia el brazo. Lávalos después de "
            "cada uso y revisa que no tengan roturas antes de usarlos."
        ),
        {"material": "Nitrilo", "largo": "33 cm", "tallas": ["M", "G", "XG"]},
        "guantes-nitrilo.webp",
    ),
    (
        "mascarilla-con-filtros-para-vapores",
        "proteccion",
        "Mascarilla con filtros para vapores orgánicos",
        "560.00",
        14,
        "pieza",
        (
            "Media cara reutilizable con cartuchos para aplicación de agroquímicos. Filtra "
            "vapores orgánicos y partículas P95, que son los más comunes al aplicar productos. "
            "Ajusta la banda para que selle bien sobre la nariz y la boca. Cambia los cartuchos "
            "cuando notes olor o dificultad para respirar."
        ),
        {"filtros": "Vapores orgánicos y partículas P95", "incluye_cartuchos": True},
        "mascarilla.webp",
    ),
    (
        "malla-sombra-50-4x25-m",
        "proteccion",
        "Malla sombra 50%, 4 x 25 m",
        "1450.00",
        9,
        "pieza",
        (
            "Protege viveros y árboles jóvenes de sol intenso y granizo ligero. La malla al "
            "50% reduce la radiación sin oscurecer por completo. Se instala sobre estructuras "
            "o directamente entre postes. Revísala después de lluvias fuertes para que no se "
            "acumule agua ni se rasgue."
        ),
        {"sombra": "50%", "medidas": "4 x 25 m", "proteccion_uv": True},
        "malla-sombra.webp",
    ),
]


class Command(BaseCommand):
    help = "Carga categorías y productos de demostración (no duplica si se corre de nuevo)."

    @transaction.atomic
    def handle(self, *args, **options):
        # Copia las fotos de fotos_demo/ a media/productos/ usando default_storage
        from django.core.files.base import ContentFile
        from django.core.files.storage import default_storage

        origen = Path(__file__).parent / "fotos_demo"
        for foto in origen.glob("*.webp"):
            with open(foto, "rb") as f:
                contenido = f.read()
            ruta = f"productos/{foto.name}"
            if not default_storage.exists(ruta):
                default_storage.save(ruta, ContentFile(contenido))

        categorias = {}
        for slug, nombre, descripcion in CATEGORIAS:
            categorias[slug], _ = Categoria.objects.update_or_create(
                slug=slug, defaults={"nombre": nombre, "descripcion": descripcion, "activa": True}
            )

        creados = 0
        for slug, categoria, nombre, precio, stock, unidad, descripcion, ficha, foto in PRODUCTOS:
            _, creado = Producto.objects.update_or_create(
                slug=slug,
                defaults={
                    "categoria": categorias[categoria],
                    "nombre": nombre,
                    "precio": Decimal(precio),
                    "stock": stock,
                    "unidad": unidad,
                    "descripcion": descripcion,
                    "ficha_tecnica": ficha,
                    "imagen": f"productos/{foto}",
                    "activo": True,
                },
            )
            creados += creado
        self.stdout.write(
            self.style.SUCCESS(
                f"{len(CATEGORIAS)} categorías y {len(PRODUCTOS)} productos listos "
                f"({creados} productos nuevos)."
            )
        )
