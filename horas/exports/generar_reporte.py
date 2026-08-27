"""Genera el reporte mensual en la plantilla xlsx de Bussie.

La plantilla original vive en la misma carpeta que este modulo
(plantilla.xlsx). Se abre con openpyxl, se llenan las filas desde la
9-fila-de-encabezados + 1, y se devuelve el binario del workbook listo
para bajar en la respuesta HTTP.

Layout de la plantilla:
- Fila 6: titulo (mergeado A:Q)
- Fila 7: 'Total: N Colaboradores'
- Fila 8: codigos de columna (030-039)
- Fila 9: encabezados
- Fila 10 en adelante: datos, una fila por Registro

Mapeo tipo -> columna de horas:
    diurna                    -> K (030)
    nocturna                  -> L (031)
    recargo_nocturno          -> M (032)
    dominical, festiva        -> N (033)  (misma columna en la plantilla)
    nocturna_festiva          -> O (034)
    recargo_nocturno_festivo  -> P (035)
    recargo_festivo           -> Q (039)
"""
from copy import copy
from io import BytesIO
from pathlib import Path
from datetime import datetime

from openpyxl import load_workbook

PLANTILLA_PATH = Path(__file__).resolve().parent / 'plantilla.xlsx'

# Fila donde arrancan los datos (la 9 es encabezados)
FILA_INICIO = 10

# Minimo de filas con formato en el archivo exportado, para que quede
# espacio con bordes/estilo listo para editar manualmente.
MIN_FILAS_FORMATO = 60

# Columna donde va cada tipo. Dominical y festiva comparten columna.
TIPO_A_COLUMNA = {
    'diurna': 'K',
    'nocturna': 'L',
    'recargo_nocturno': 'M',
    'dominical': 'N',
    'festiva': 'N',
    'nocturna_festiva': 'O',
    'recargo_nocturno_festivo': 'P',
    'recargo_festivo': 'Q',
}


def _fmt_mes_es(mes_key):
    """'2026-02' -> 'FEBRERO 2026' (para el nombre de archivo)."""
    meses = ['ENERO', 'FEBRERO', 'MARZO', 'ABRIL', 'MAYO', 'JUNIO',
             'JULIO', 'AGOSTO', 'SEPTIEMBRE', 'OCTUBRE', 'NOVIEMBRE', 'DICIEMBRE']
    try:
        y, m = mes_key.split('-')
        return f"{meses[int(m) - 1]} {y}"
    except (ValueError, IndexError):
        return mes_key


def generar(colaborador, registros, mes_key):
    """Rellena la plantilla con los registros del mes y devuelve
    (bytes, nombre_archivo).

    - colaborador: instancia de Colaborador (o None -> se dejan datos vacios)
    - registros: iterable de Registro ya filtrado y ordenado por fecha
    - mes_key: string 'YYYY-MM' del mes que se esta reportando
    """
    if not PLANTILLA_PATH.exists():
        raise FileNotFoundError(f'No se encuentra la plantilla en {PLANTILLA_PATH}')

    wb = load_workbook(PLANTILLA_PATH)
    ws = wb.active  # 'Hoja1'

    COLUMNAS_DATOS = 'ABCDEFGHIJKLMNOPQRS'

    # Antes de limpiar, guardar el estilo de la fila de referencia (10)
    # para poder propagarlo a filas que queden vacias mas abajo.
    estilos_ref = {}
    for col in COLUMNAS_DATOS:
        c = ws[f'{col}{FILA_INICIO}']
        estilos_ref[col] = {
            'font': copy(c.font),
            'fill': copy(c.fill),
            'border': copy(c.border),
            'alignment': copy(c.alignment),
            'number_format': c.number_format,
        }

    # Limpiar cualquier dato residual de la plantilla en las filas de datos.
    ultima_fila = max(ws.max_row, FILA_INICIO + len(registros))
    for row in range(FILA_INICIO, ultima_fila + 1):
        for col in COLUMNAS_DATOS:
            ws[f'{col}{row}'].value = None

    # Datos fijos del colaborador
    codigo = colaborador.codigo_meta4 if colaborador else ''
    cedula = colaborador.cedula if colaborador else ''
    nombre = colaborador.nombre if colaborador else ''
    compania = colaborador.compania if colaborador else ''

    fila = FILA_INICIO
    for r in registros:
        ws[f'A{fila}'] = codigo
        ws[f'B{fila}'] = cedula
        ws[f'C{fila}'] = nombre
        ws[f'D{fila}'] = compania

        # Fecha como datetime (Excel la mostrara segun formato de la celda)
        ws[f'E{fila}'] = datetime(r.fecha.year, r.fecha.month, r.fecha.day)

        # F: Turno realizado - se deja en blanco a proposito
        ws[f'G{fila}'] = r.inicio
        ws[f'H{fila}'] = r.fin

        horas = r.horas
        ws[f'I{fila}'] = horas

        # J: 'Horas Extra' - vacia (parece ser etiqueta general en la plantilla)

        # Columna del tipo especifico
        col = TIPO_A_COLUMNA.get(r.tipo)
        if col:
            ws[f'{col}{fila}'] = horas

        # R: Fecha Inicio Aplicacion - vacia

        ws[f'S{fila}'] = r.observacion or ''
        fila += 1

    # Actualiza el contador de la fila 7 (siempre 1 colaborador por ahora)
    ws['B7'] = 1

    # Propagar el estilo de la fila de referencia a todas las filas hasta
    # completar al menos MIN_FILAS_FORMATO filas con bordes/alineacion.
    fila_final_formato = FILA_INICIO + MIN_FILAS_FORMATO - 1
    for row in range(FILA_INICIO, fila_final_formato + 1):
        for col in COLUMNAS_DATOS:
            c = ws[f'{col}{row}']
            estilo = estilos_ref[col]
            c.font = copy(estilo['font'])
            c.fill = copy(estilo['fill'])
            c.border = copy(estilo['border'])
            c.alignment = copy(estilo['alignment'])
            c.number_format = estilo['number_format']

    # Guardar en buffer de memoria
    buf = BytesIO()
    wb.save(buf)
    buf.seek(0)

    nombre_archivo = f"LAYOUT_HORAS_EXTRAS {nombre or 'REPORTE'} {_fmt_mes_es(mes_key)}.xlsx"
    return buf.getvalue(), nombre_archivo
