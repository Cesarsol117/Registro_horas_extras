from decimal import Decimal, InvalidOperation
from datetime import datetime, date
from urllib.parse import quote

from django.shortcuts import render, redirect, get_object_or_404
from django.urls import reverse
from django.contrib import messages
from django.http import HttpResponse
from django.views.decorators.http import require_POST

from .models import (
    Registro, SalarioMensual, PrecioManual, Recargo, Colaborador,
    TIPOS_HORA, RECARGOS_DEFAULT, RECARGOS_PUROS, calcular_valor_hora,
)
from .forms import RegistroForm
from .exports.generar_reporte import generar as generar_reporte_xlsx

MESES_ES = [
    'enero', 'febrero', 'marzo', 'abril', 'mayo', 'junio',
    'julio', 'agosto', 'septiembre', 'octubre', 'noviembre', 'diciembre',
]

BADGE_CLASS = {
    'diurna': 'b-diurna',
    'nocturna': 'b-nocturna',
    'recargo_nocturno': 'b-nocturna',
    'recargo_festivo': 'b-festivo',
    'recargo_nocturno_festivo': 'b-festivo',
    'dominical': 'b-festivo',
    'festiva': 'b-festivo',
    'nocturna_festiva': 'b-festivo',
}

LABEL_CORTO = {
    'diurna': 'Extra diurna',
    'nocturna': 'Extra nocturna',
    'recargo_nocturno': 'Recargo nocturno',
    'recargo_festivo': 'Recargo festivo',
    'recargo_nocturno_festivo': 'Recargo nocturno festivo',
    'dominical': 'Extra dominical',
    'festiva': 'Extra festiva',
    'nocturna_festiva': 'Extra nocturna festiva',
}


def mes_label(mes_key):
    """'2026-08' -> 'agosto 2026'."""
    if not mes_key:
        return ''
    try:
        y, m = mes_key.split('-')
        return f"{MESES_ES[int(m) - 1]} {y}"
    except (ValueError, IndexError):
        return mes_key


def meses_disponibles():
    """Meses presentes en registros + salarios, ordenados desc.
    Si no hay ninguno, devuelve el mes actual."""
    fechas = Registro.objects.values_list('fecha', flat=True)
    meses = {f.strftime('%Y-%m') for f in fechas}
    meses.update(SalarioMensual.objects.values_list('mes', flat=True))
    if not meses:
        meses = {date.today().strftime('%Y-%m')}
    return sorted(meses, reverse=True)


def _tipos_context():
    """Lista de dicts (key, label, label_corto, badge) para los selects."""
    return [
        {
            'key': k,
            'label': label,
            'label_corto': LABEL_CORTO.get(k, label),
            'badge': BADGE_CLASS.get(k, ''),
        }
        for k, label in TIPOS_HORA
    ]


# --------------------- REGISTRO ---------------------

def registro(request):
    form = RegistroForm(initial={'fecha': date.today()})
    return _render_registro(request, form)


@require_POST
def registro_crear(request):
    form = RegistroForm(request.POST)
    if form.is_valid():
        form.save()
        messages.success(request, 'Registro guardado')
        return redirect('horas:registro')
    return _render_registro(request, form)


def registro_editar(request, pk):
    obj = get_object_or_404(Registro, pk=pk)
    if request.method == 'POST':
        form = RegistroForm(request.POST, instance=obj)
        if form.is_valid():
            form.save()
            messages.success(request, 'Registro actualizado')
            return redirect('horas:registro')
    else:
        form = RegistroForm(instance=obj)
    return _render_registro(request, form, editing=obj)


@require_POST
def registro_borrar(request, pk):
    obj = get_object_or_404(Registro, pk=pk)
    obj.delete()
    messages.success(request, 'Registro eliminado')
    return redirect('horas:registro')


def _render_registro(request, form, editing=None):
    registros = list(Registro.objects.all())
    filas = []
    for r in registros:
        filas.append({
            'obj': r,
            'badge': BADGE_CLASS.get(r.tipo, ''),
            'label_corto': LABEL_CORTO.get(r.tipo, r.get_tipo_display()),
        })
    ctx = {
        'active_tab': 'registro',
        'form': form,
        'filas': filas,
        'editing': editing,
        'tipos': _tipos_context(),
    }
    return render(request, 'horas/registro.html', ctx)


# --------------------- RESUMEN ---------------------

def resumen(request):
    meses = meses_disponibles()
    mes_sel = request.GET.get('mes') or meses[0]

    # Filtrar por mes en el query (fecha__startswith es indice-friendly con SQLite)
    registros = list(Registro.objects.filter(fecha__startswith=mes_sel))

    totales = {t[0]: {'horas': 0.0, 'valor': 0.0, 'label': t[1]} for t in TIPOS_HORA}
    for r in registros:
        h = r.horas
        v = r.valor_hora()
        totales[r.tipo]['horas'] += h
        totales[r.tipo]['valor'] += h * v

    tabla = []
    total_horas = 0.0
    total_dinero = 0.0
    for tipo, label in TIPOS_HORA:
        d = totales[tipo]
        if d['horas'] <= 0:
            continue
        # tomar el primer registro del mes/tipo para valor por hora de referencia
        ref = next((r for r in registros if r.tipo == tipo), None)
        v_hora = ref.valor_hora() if ref else 0.0
        tabla.append({
            'tipo': tipo,
            'label': label,
            'label_corto': LABEL_CORTO.get(tipo, label),
            'badge': BADGE_CLASS.get(tipo, ''),
            'horas': round(d['horas'], 2),
            'valor_hora': v_hora,
            'total': d['valor'],
        })
        total_horas += d['horas']
        total_dinero += d['valor']

    ctx = {
        'active_tab': 'resumen',
        'meses': [(m, mes_label(m)) for m in meses],
        'mes_sel': mes_sel,
        'mes_sel_label': mes_label(mes_sel),
        'tabla': tabla,
        'total_horas': round(total_horas, 2),
        'total_dinero': total_dinero,
        'num_registros': len(registros),
    }
    return render(request, 'horas/resumen.html', ctx)


# --------------------- PRECIOS ---------------------

def precios(request):
    meses = meses_disponibles()
    mes_sel = request.GET.get('mes') or meses[0]

    salario_obj = SalarioMensual.objects.filter(mes=mes_sel).first()
    salario_val = float(salario_obj.salario) if salario_obj else 0.0
    salario_str = f"{salario_val:.2f}" if salario_obj else ''
    base = salario_val / 210.0 if salario_val else 0.0

    # armar dict de precios manuales para lookup rapido
    # str con punto decimal, para inputs type=number (evita localizacion a coma)
    manuales = {p.tipo: f"{float(p.valor):.2f}"
                for p in PrecioManual.objects.filter(mes=mes_sel)}

    # fecha de referencia para consultar recargo vigente
    ref_fecha = date.today()
    try:
        y, m = mes_sel.split('-')
        ref_fecha = date(int(y), int(m), 1)
    except (ValueError, IndexError):
        pass

    filas = []
    for tipo, label in TIPOS_HORA:
        pct = float(Recargo.vigente(tipo, ref_fecha))
        auto = calcular_valor_hora(base, tipo, pct) if base else 0.0
        pct_100 = pct * 100
        es_puro = tipo in RECARGOS_PUROS
        filas.append({
            'tipo': tipo,
            'label': label,
            'label_corto': LABEL_CORTO.get(tipo, label),
            'badge': BADGE_CLASS.get(tipo, ''),
            'porcentaje': pct_100,
            'porcentaje_str': f"{pct_100:.2f}",  # con punto, para JS
            'valor_auto': auto,
            'valor_manual': manuales.get(tipo, ''),
            'formula': 'base × %' if es_puro else 'base × (1 + %)',
            'es_puro': es_puro,
        })

    ctx = {
        'active_tab': 'precios',
        'meses': [(m, mes_label(m)) for m in meses],
        'mes_sel': mes_sel,
        'mes_sel_label': mes_label(mes_sel),
        'salario_val': salario_val,
        'salario_str': salario_str,
        'filas': filas,
    }
    return render(request, 'horas/precios.html', ctx)


@require_POST
def guardar_salario(request):
    mes = request.POST.get('mes', '').strip()
    salario = request.POST.get('salario', '').strip()
    if not mes:
        messages.error(request, 'Falta el mes')
        return redirect('horas:precios')
    try:
        if salario:
            SalarioMensual.objects.update_or_create(
                mes=mes, defaults={'salario': Decimal(salario)},
            )
            messages.success(request, f'Salario de {mes_label(mes)} guardado')
        else:
            SalarioMensual.objects.filter(mes=mes).delete()
            messages.success(request, f'Salario de {mes_label(mes)} borrado')
    except InvalidOperation:
        messages.error(request, 'Salario invalido')
    return redirect(f"{reverse('horas:precios')}?mes={mes}")


@require_POST
def guardar_precios_manuales(request):
    mes = request.POST.get('mes', '').strip()
    if not mes:
        messages.error(request, 'Falta el mes')
        return redirect('horas:precios')

    for tipo, _label in TIPOS_HORA:
        campo = f'manual_{tipo}'
        raw = request.POST.get(campo, '').strip()
        if raw == '':
            PrecioManual.objects.filter(mes=mes, tipo=tipo).delete()
        else:
            try:
                PrecioManual.objects.update_or_create(
                    mes=mes, tipo=tipo,
                    defaults={'valor': Decimal(raw)},
                )
            except InvalidOperation:
                messages.warning(request, f'Valor invalido para {tipo}, se ignoro')
    messages.success(request, 'Precios manuales guardados')
    return redirect(f"{reverse('horas:precios')}?mes={mes}")


# --------------------- EXPORTAR EXCEL ---------------------

def exportar_excel(request):
    """Genera el reporte del mes en la plantilla xlsx de Bussie y lo
    devuelve como descarga."""
    meses = meses_disponibles()
    mes_sel = request.GET.get('mes') or meses[0]

    colaborador = Colaborador.get_default()
    # Bloquear la exportacion si faltan datos personales — la plantilla los
    # necesita en cada fila. Un archivo con esas columnas vacias no sirve.
    campos_faltantes = [n for n in ('nombre', 'cedula', 'codigo_meta4', 'compania')
                        if not getattr(colaborador, n)]
    if campos_faltantes:
        messages.error(
            request,
            'Configura tus datos personales primero en /admin/horas/colaborador/ '
            f'(faltan: {", ".join(campos_faltantes)}).'
        )
        return redirect(f"{reverse('horas:resumen')}?mes={mes_sel}")

    registros = list(
        Registro.objects.filter(fecha__startswith=mes_sel).order_by('fecha', 'inicio')
    )

    if not registros:
        messages.warning(request, f'No hay registros para {mes_label(mes_sel)}')
        return redirect(f"{reverse('horas:resumen')}?mes={mes_sel}")

    try:
        contenido, nombre_archivo = generar_reporte_xlsx(colaborador, registros, mes_sel)
    except FileNotFoundError:
        messages.error(request, 'No se encontro la plantilla xlsx. Revisa horas/exports/plantilla.xlsx')
        return redirect(f"{reverse('horas:resumen')}?mes={mes_sel}")

    response = HttpResponse(
        contenido,
        content_type='application/vnd.openxmlformats-officedocument.spreadsheetml.sheet',
    )
    # RFC 5987: filename* soporta caracteres no-ASCII correctamente
    response['Content-Disposition'] = (
        f"attachment; filename=\"reporte.xlsx\"; "
        f"filename*=UTF-8''{quote(nombre_archivo)}"
    )
    return response


# --------------------- RECARGO (edicion) ---------------------

@require_POST
def guardar_recargo(request):
    """Actualiza el recargo vigente para un tipo, creando una nueva entrada
    con vigente_desde = fecha indicada (por defecto, el primer dia del mes
    seleccionado)."""
    tipo = request.POST.get('tipo', '').strip()
    pct_raw = request.POST.get('porcentaje', '').strip()
    fecha_raw = request.POST.get('vigente_desde', '').strip()
    mes = request.POST.get('mes', '').strip()

    if not tipo or not pct_raw:
        messages.error(request, 'Falta tipo o porcentaje')
        return redirect('horas:precios')

    try:
        pct = Decimal(pct_raw) / Decimal('100')  # el form manda 25 -> 0.25
    except InvalidOperation:
        messages.error(request, 'Porcentaje invalido')
        return redirect('horas:precios')

    try:
        vigente = datetime.strptime(fecha_raw, '%Y-%m-%d').date() if fecha_raw else date.today()
    except ValueError:
        vigente = date.today()

    Recargo.objects.update_or_create(
        tipo=tipo, vigente_desde=vigente,
        defaults={'porcentaje': pct, 'observacion': 'Editado desde la app'},
    )
    messages.success(request, f'Recargo de {LABEL_CORTO.get(tipo, tipo)} actualizado')
    base = reverse('horas:precios')
    return redirect(f"{base}?mes={mes}" if mes else base)
