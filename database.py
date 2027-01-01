# Importamos sqlite3, que ya viene incluido en Python para manejar bases de datos locales.
import sqlite3

# Nombre del archivo único donde se guardará toda la información del proyecto.
NOMBRE_DB = "santa_eduvigis.db"


# Abre la conexión a SQLite, activa claves foráneas y permite leer columnas por nombre.
def obtener_conexion():
    # Crea o abre el archivo santa_eduvigis.db en la carpeta del proyecto.
    conexion = sqlite3.connect(NOMBRE_DB)

    # Permite acceder a los datos como diccionario: fila["nombre"], fila["direccion"], etc.
    conexion.row_factory = sqlite3.Row

    # Activa las relaciones entre tablas (FOREIGN KEY) en esta conexión.
    conexion.execute("PRAGMA foreign_keys = ON")

    # Devuelve la conexión lista para usar.
    return conexion


# Crea todas las tablas necesarias si todavía no existen.
def inicializar_bd():
    # Abrimos la conexión usando nuestra función auxiliar.
    conexion = obtener_conexion()
    cursor = conexion.cursor()

    # 1. TABLA VECINOS: datos del vecino, límite de crédito base ($100) y plan base.
    # es_adulto_mayor: 0 = adulto regular (3 meses / 6 cuotas quincenales)
    #                  1 = adulto mayor (4 meses / 8 cuotas quincenales)
    cursor.execute("""
        CREATE TABLE IF NOT EXISTS vecinos (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            nombre TEXT NOT NULL,
            cedula TEXT NOT NULL UNIQUE,
            telefono TEXT,
            direccion TEXT,
            limite_credito REAL NOT NULL DEFAULT 100.0,
            es_adulto_mayor INTEGER NOT NULL DEFAULT 0
        )
    """)

    # 2. TABLA PEDIDOS: electrodomésticos solicitados y cálculo del 15% de margen.
    cursor.execute("""
        CREATE TABLE IF NOT EXISTS pedidos (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            vecino_id INTEGER NOT NULL,
            electrodomestico TEXT NOT NULL,
            costo_base REAL NOT NULL,
            monto_total REAL NOT NULL,
            inicial REAL NOT NULL DEFAULT 0.0,
            cuotas_totales INTEGER NOT NULL,
            estado TEXT NOT NULL DEFAULT 'activo',
            fecha_registro TEXT NOT NULL,
            FOREIGN KEY (vecino_id) REFERENCES vecinos (id)
        )
    """)

    # 3. TABLA CUOTAS: detalle de cada cuota quincenal (incluye prórrogas sin recargo).
    cursor.execute("""
        CREATE TABLE IF NOT EXISTS cuotas (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            pedido_id INTEGER NOT NULL,
            numero_cuota INTEGER NOT NULL,
            monto_cuota REAL NOT NULL,
            fecha_vencimiento TEXT NOT NULL,
            pagada INTEGER NOT NULL DEFAULT 0,
            fecha_pago TEXT,
            reagendada INTEGER NOT NULL DEFAULT 0,
            veces_reagendada INTEGER NOT NULL DEFAULT 0,
            motivo_reagenda TEXT,
            FOREIGN KEY (pedido_id) REFERENCES pedidos (id)
        )
    """)

    # 4. TABLA MOVIMIENTOS_FONDO: ingresos por cuotas/iniciales y salidas por compras.
    cursor.execute("""
        CREATE TABLE IF NOT EXISTS movimientos_fondo (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            tipo TEXT NOT NULL,
            monto REAL NOT NULL,
            descripcion TEXT,
            fecha TEXT NOT NULL
        )
    """)

    # 5. TABLA CORTES_MENSUALES: cierre y control mensual del fondo rotatorio.
    cursor.execute("""
        CREATE TABLE IF NOT EXISTS cortes_mensuales (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            mes TEXT NOT NULL UNIQUE,
            total_recaudado REAL NOT NULL DEFAULT 0.0,
            total_compras REAL NOT NULL DEFAULT 0.0,
            saldo_disponible REAL NOT NULL DEFAULT 0.0,
            fecha_corte TEXT NOT NULL
        )
    """)

    # Migración segura si la tabla cuotas ya existe en santa_eduvigis.db.
    columnas_cuotas = {
        fila["name"] for fila in cursor.execute("PRAGMA table_info(cuotas)").fetchall()
    }
    if "reagendada" not in columnas_cuotas:
        cursor.execute("ALTER TABLE cuotas ADD COLUMN reagendada INTEGER NOT NULL DEFAULT 0")
    if "veces_reagendada" not in columnas_cuotas:
        cursor.execute("ALTER TABLE cuotas ADD COLUMN veces_reagendada INTEGER NOT NULL DEFAULT 0")
    if "motivo_reagenda" not in columnas_cuotas:
        cursor.execute("ALTER TABLE cuotas ADD COLUMN motivo_reagenda TEXT")
    
    # Guardamos los cambios y cerramos la conexión.
    conexion.commit()
    conexion.close()


# Permite probar este archivo directamente con: py database.py
if __name__ == "__main__":
    inicializar_bd()
    print("Base de datos santa_eduvigis.db creada correctamente.")