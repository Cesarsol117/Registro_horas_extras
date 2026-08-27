from django.contrib import admin

from .models import Registro, SalarioMensual, PrecioManual, Recargo, Colaborador


@admin.register(Registro)
class RegistroAdmin(admin.ModelAdmin):
    list_display = ('fecha', 'inicio', 'fin', 'tipo', 'horas', 'observacion')
    list_filter = ('tipo', 'fecha')
    ordering = ('-fecha',)
    search_fields = ('observacion',)


@admin.register(SalarioMensual)
class SalarioMensualAdmin(admin.ModelAdmin):
    list_display = ('mes', 'salario')
    ordering = ('-mes',)


@admin.register(PrecioManual)
class PrecioManualAdmin(admin.ModelAdmin):
    list_display = ('mes', 'tipo', 'valor')
    list_filter = ('mes', 'tipo')
    ordering = ('-mes',)


@admin.register(Recargo)
class RecargoAdmin(admin.ModelAdmin):
    list_display = ('tipo', 'porcentaje_pct', 'vigente_desde', 'observacion')
    list_filter = ('tipo',)
    ordering = ('tipo', '-vigente_desde')

    def porcentaje_pct(self, obj):
        return f"{float(obj.porcentaje) * 100:.2f}%"
    porcentaje_pct.short_description = 'Porcentaje'


@admin.register(Colaborador)
class ColaboradorAdmin(admin.ModelAdmin):
    list_display = ('nombre', 'cedula', 'codigo_meta4', 'compania')
