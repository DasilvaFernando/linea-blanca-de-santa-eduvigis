# Importamos las herramientas necesarias de Flask, fechas y nuestra base de datos.
from datetime import date, timedelta
from flask import Flask, flash, redirect, render_template, request, url_for
from database import inicializar_bd, obtener_conexion

# Creamos la aplicación web con Flask.
app = Flask(__name__)
app.secret_key = "santa-eduvigis-dev-key"

# Inicializamos todas las tablas en santa_eduvigis.db al arrancar el servidor.
inicializar_bd()


# Función auxiliar para generar cuotas quincenales en la tabla 'cuotas'.
# Divide el saldo pendiente entre el total de cuotas sin agregar recargos,
# incluso si se suman cuotas extra por alguna situación externa.
def generar_cuotas_quincenales(cursor, pedido_id, monto_total, inicial, cuotas_totales, fecha_inicio):
    # Saldo pendiente después de restar el abono inicial automático (20% del total).
    saldo_financiar = round(max(monto_total - inicial, 0.0), 2)

    if cuotas_totales <= 0 or saldo_financiar <= 0:
        return

    # Monto base de cada cuota quincenal.
    monto_cuota = round(saldo_financiar / cuotas_totales, 2)
    acumulado = 0.0

    # Creamos cada cuota separada por 15 días (quincena).
    for numero in range(1, cuotas_totales + 1):
        fecha_vencimiento = (fecha_inicio + timedelta(days=15 * numero)).isoformat()

        # En la última cuota ajustamos centavos restantes para que el total cuadre exacto.
        if numero < cuotas_totales:
            valor_cuota = monto_cuota
            acumulado = round(acumulado + valor_cuota, 2)
        else:
            valor_cuota = round(saldo_financiar - acumulado, 2)

        cursor.execute(
            """
            INSERT INTO cuotas (
                pedido_id, numero_cuota, monto_cuota, fecha_vencimiento, pagada
            )
            VALUES (?, ?, ?, ?, 0)
            """,
            (pedido_id, numero, valor_cuota, fecha_vencimiento),
        )

# Calcula cuánto debe realmente un vecino (suma de cuotas pendientes).
def obtener_deuda_vecino(cursor, vecino_id):
    fila = cursor.execute(
        """
        SELECT COALESCE(SUM(cuotas.monto_cuota), 0.0) AS deuda
        FROM cuotas
        JOIN pedidos ON cuotas.pedido_id = pedidos.id
        WHERE pedidos.vecino_id = ?
          AND cuotas.pagada = 0
        """,
        (vecino_id,),
    ).fetchone()
    return round(float(fila["deuda"] or 0.0), 2)


# Marca una cuota como pagada y registra el ingreso en movimientos_fondo.
@app.route("/cuotas/<int:cuota_id>/pagar", methods=["POST"])
def pagar_cuota(cuota_id):
    conexion = obtener_conexion()
    cursor = conexion.cursor()
    try:
        cuota = cursor.execute(
            """
            SELECT cuotas.*, pedidos.electrodomestico, vecinos.nombre AS vecino_nombre
            FROM cuotas
            JOIN pedidos ON cuotas.pedido_id = pedidos.id
            JOIN vecinos ON pedidos.vecino_id = vecinos.id
            WHERE cuotas.id = ?
            """,
            (cuota_id,),
        ).fetchone()

        if cuota and cuota["pagada"] == 0:
            hoy = date.today().isoformat()
            cursor.execute(
                "UPDATE cuotas SET pagada = 1, fecha_pago = ? WHERE id = ?",
                (hoy, cuota_id),
            )
            cursor.execute(
                """
                INSERT INTO movimientos_fondo (tipo, monto, descripcion, fecha)
                VALUES ('ingreso_cuota', ?, ?, ?)
                """,
                (
                    cuota["monto_cuota"],
                    f"Cuota #{cuota['numero_cuota']} pedido #{cuota['pedido_id']} ({cuota['electrodomestico']}) - {cuota['vecino_nombre']}",
                    hoy,
                ),
            )

            pendientes = cursor.execute(
                "SELECT COUNT(*) AS total FROM cuotas WHERE pedido_id = ? AND pagada = 0",
                (cuota["pedido_id"],),
            ).fetchone()["total"]
            if pendientes == 0:
                cursor.execute(
                    "UPDATE pedidos SET estado = 'pagado' WHERE id = ?",
                    (cuota["pedido_id"],),
                )

            conexion.commit()
            flash("Cuota registrada como pagada e ingresada al fondo rotatorio.")
    finally:
        conexion.close()
    return redirect(url_for("inicio"))


# Reagenda una cuota por emergencia (+15 días sin recargo).
# modo='cascada' corre también las cuotas pendientes siguientes del pedido.
@app.route("/cuotas/<int:cuota_id>/reagendar", methods=["POST"])
def reagendar_cuota(cuota_id):
    modo = request.form.get("modo", "cascada")
    motivo = request.form.get("motivo", "Emergencia reportada por el vecino").strip() or "Emergencia"

    conexion = obtener_conexion()
    cursor = conexion.cursor()
    try:
        cuota = cursor.execute(
            "SELECT * FROM cuotas WHERE id = ?",
            (cuota_id,),
        ).fetchone()

        if not cuota or cuota["pagada"] == 1:
            flash("Solo se pueden reagendar cuotas pendientes.")
            return redirect(url_for("inicio"))

        nueva_fecha = (date.fromisoformat(cuota["fecha_vencimiento"]) + timedelta(days=15)).isoformat()

        cursor.execute(
            """
            UPDATE cuotas
            SET fecha_vencimiento = ?,
                reagendada = 1,
                veces_reagendada = veces_reagendada + 1,
                motivo_reagenda = ?
            WHERE id = ?
            """,
            (nueva_fecha, motivo, cuota_id),
        )

        if modo == "cascada":
            posteriores = cursor.execute(
                """
                SELECT id, fecha_vencimiento, veces_reagendada
                FROM cuotas
                WHERE pedido_id = ?
                  AND numero_cuota > ?
                  AND pagada = 0
                ORDER BY numero_cuota ASC
                """,
                (cuota["pedido_id"], cuota["numero_cuota"]),
            ).fetchall()

            for p in posteriores:
                fecha_corrida = (date.fromisoformat(p["fecha_vencimiento"]) + timedelta(days=15)).isoformat()
                cursor.execute(
                    """
                    UPDATE cuotas
                    SET fecha_vencimiento = ?,
                        reagendada = 1,
                        veces_reagendada = ?,
                        motivo_reagenda = ?
                    WHERE id = ?
                    """,
                    (
                        fecha_corrida,
                        p["veces_reagendada"] + 1,
                        f"Corrimiento por emergencia en cuota #{cuota['numero_cuota']}",
                        p["id"],
                    ),
                )

        conexion.commit()
        flash(
            "Cuota y siguientes pendientes movidas +15 días sin recargo."
            if modo == "cascada"
            else "Cuota movida +15 días sin recargo."
        )
    finally:
        conexion.close()
    return redirect(url_for("inicio"))


# Elimina un vecino solo si su deuda pendiente es $0.00.
@app.route("/vecinos/<int:vecino_id>/eliminar", methods=["POST"])
def eliminar_vecino(vecino_id):
    conexion = obtener_conexion()
    cursor = conexion.cursor()
    try:
        vecino = cursor.execute(
            "SELECT * FROM vecinos WHERE id = ?",
            (vecino_id,),
        ).fetchone()
        if not vecino:
            return redirect(url_for("inicio"))

        deuda = obtener_deuda_vecino(cursor, vecino_id)
        if deuda > 0:
            flash(f"No se puede eliminar a {vecino['nombre']}: aún tiene ${deuda:.2f} pendientes.")
            return redirect(url_for("inicio"))

        pedido_ids = [
            r["id"]
            for r in cursor.execute("SELECT id FROM pedidos WHERE vecino_id = ?", (vecino_id,)).fetchall()
        ]
        if pedido_ids:
            placeholders = ",".join("?" for _ in pedido_ids)
            cursor.execute(f"DELETE FROM cuotas WHERE pedido_id IN ({placeholders})", pedido_ids)
            cursor.execute(f"DELETE FROM pedidos WHERE id IN ({placeholders})", pedido_ids)

        cursor.execute("DELETE FROM vecinos WHERE id = ?", (vecino_id,))
        conexion.commit()
        flash(f"Vecino {vecino['nombre']} eliminado (estaba solvente).")
    finally:
        conexion.close()
    return redirect(url_for("inicio"))

# Ruta principal: muestra vecinos y pedidos, y permite registrar nuevos vecinos.
@app.route("/", methods=["GET", "POST"])
def inicio():
    conexion = obtener_conexion()

    if request.method == "POST":
        nombre = request.form.get("nombre", "").strip()
        cedula = request.form.get("cedula", "").strip()
        telefono = request.form.get("telefono", "").strip()
        direccion = request.form.get("direccion", "").strip()

        # Límite de crédito base de $100.0 (ajustable manualmente).
        limite_texto = request.form.get("limite_credito", "").strip().replace(",", ".")
        limite_credito = float(limite_texto) if limite_texto else 100.0

        # Botones de opción separados: 'adulto_mayor' -> 1, 'regular' -> 0.
        tipo_vecino = request.form.get("tipo_vecino", "regular")
        es_adulto_mayor = 1 if tipo_vecino == "adulto_mayor" else 0

        if nombre and cedula:
            conexion.execute(
                """
                INSERT INTO vecinos (
                    nombre, cedula, telefono, direccion, limite_credito, es_adulto_mayor
                )
                VALUES (?, ?, ?, ?, ?, ?)
                """,
                (nombre, cedula, telefono, direccion, limite_credito, es_adulto_mayor),
            )
            conexion.commit()

        conexion.close()
        return redirect(url_for("inicio"))

    vecinos = conexion.execute(
        "SELECT * FROM vecinos ORDER BY id ASC"
    ).fetchall()

    pedidos = conexion.execute(
        """
        SELECT
            pedidos.*,
            vecinos.nombre AS vecino_nombre,
            vecinos.cedula AS vecino_cedula,
            vecinos.es_adulto_mayor AS vecino_adulto_mayor
        FROM pedidos
        JOIN vecinos ON pedidos.vecino_id = vecinos.id
        ORDER BY pedidos.id DESC
        """
    ).fetchall()

    cursor = conexion.cursor()
    deuda_por_vecino = {
        v["id"]: obtener_deuda_vecino(cursor, v["id"]) for v in vecinos
    }

    cuotas = conexion.execute(
        """
        SELECT
            cuotas.*,
            pedidos.electrodomestico,
            vecinos.nombre AS vecino_nombre
        FROM cuotas
        JOIN pedidos ON cuotas.pedido_id = pedidos.id
        JOIN vecinos ON pedidos.vecino_id = vecinos.id
        ORDER BY cuotas.fecha_vencimiento ASC, cuotas.numero_cuota ASC
        """
    ).fetchall()

    conexion.close()
    return render_template(
        "index.html",
        vecinos=vecinos,
        pedidos=pedidos,
        cuotas=cuotas,
        deuda_por_vecino=deuda_por_vecino,
    )

# Ruta para registrar un pedido de línea blanca.
@app.route("/pedidos", methods=["POST"])
def crear_pedido():
    conexion = obtener_conexion()
    cursor = conexion.cursor()

    try:
        vecino_id = int(request.form.get("vecino_id", "0"))
        electrodomestico = request.form.get("electrodomestico", "").strip()

        costo_texto = request.form.get("costo_base", "0").strip().replace(",", ".")
        cuotas_extra_texto = request.form.get("cuotas_extra", "0").strip()

        costo_base = float(costo_texto) if costo_texto else 0.0
        cuotas_extra = int(cuotas_extra_texto) if cuotas_extra_texto else 0

        vecino = cursor.execute(
            "SELECT * FROM vecinos WHERE id = ?",
            (vecino_id,),
        ).fetchone()

        if vecino and electrodomestico and costo_base > 0:
            # 1. Total con el 15% de ganancia sobre el costo base.
            monto_total = round(costo_base * 1.15, 2)

            # 2. Abono inicial automático: 20% del costo total (ya con el 15% de ganancia).
            inicial = round(monto_total * 0.20, 2)

            # Plan base: 8 cuotas (4 meses) para adulto mayor, 6 cuotas (3 meses) para regular.
            cuotas_base = 8 if vecino["es_adulto_mayor"] == 1 else 6

            # Si hay situación externa, sumamos cuotas extra sin recargo adicional.
            if cuotas_extra < 0:
                cuotas_extra = 0
            cuotas_totales = cuotas_base + cuotas_extra

            hoy = date.today()
            fecha_hoy = hoy.isoformat()

            cursor.execute(
                """
                INSERT INTO pedidos (
                    vecino_id, electrodomestico, costo_base, monto_total,
                    inicial, cuotas_totales, estado, fecha_registro
                )
                VALUES (?, ?, ?, ?, ?, ?, 'activo', ?)
                """,
                (
                    vecino_id,
                    electrodomestico,
                    round(costo_base, 2),
                    monto_total,
                    inicial,
                    cuotas_totales,
                    fecha_hoy,
                ),
            )

            pedido_id = cursor.lastrowid

            # Generamos las cuotas quincenales sin recargo extra.
            generar_cuotas_quincenales(
                cursor=cursor,
                pedido_id=pedido_id,
                monto_total=monto_total,
                inicial=inicial,
                cuotas_totales=cuotas_totales,
                fecha_inicio=hoy,
            )

            # Registramos el abono inicial calculado como ingreso en el fondo.
            if inicial > 0:
                cursor.execute(
                    """
                    INSERT INTO movimientos_fondo (tipo, monto, descripcion, fecha)
                    VALUES ('ingreso_inicial', ?, ?, ?)
                    """,
                    (
                        inicial,
                        f"Inicial (20%) pedido #{pedido_id} ({electrodomestico}) - {vecino['nombre']}",
                        fecha_hoy,
                    ),
                )

            conexion.commit()

    finally:
        conexion.close()

    return redirect(url_for("inicio"))


# Arrancamos el servidor de desarrollo de Flask en el puerto 5000.
if __name__ == "__main__":
    app.run(debug=True, port=5000)