# Sistema de Gestión y Fondo Rotatorio — Línea Blanca Santa Eduvigis

Aplicación web desarrollada con **Python, Flask y SQLite** para administrar el financiamiento comunitario de electrodomésticos (línea blanca) en el sector Santa Eduvigis, La Guaira.

## Funcionalidades principales
- **Registro de vecinos:** Control de datos de contacto, dirección, límite de crédito base ($100.00 ajustables) y clasificación de plan (regular o adulto mayor).
- **Cálculo financiero automático:** Aplica un margen de ganancia fijo del 15% sobre el costo base y calcula automáticamente un abono inicial del 20% sobre el monto total.
- **Planes de cuotas quincenales:** 6 cuotas (3 meses) para vecinos regulares y 8 cuotas (4 meses) para adultos mayores, con opción de extender plazos sin recargos ante situaciones externas.
- **Fondo rotatorio:** Trazabilidad de ingresos por abonos iniciales y cuotas.

## Tecnologías utilizadas
- Python 3
- Flask
- SQLite3
- HTML5 / CSS3 / JavaScript