from django.db import models
from datetime import datetime, timedelta
from decimal import Decimal

TIPOS_HORA = [
    ('diurna', 'Hora extra diurna'),
    ('nocturna', 'Hora extra nocturna'),
    ('recargo_nocturno', 'Recargo nocturno'),
    ('recargo_festivo', 'Recargo festivo'),
    ('recargo_nocturno_festivo', 'Recargo nocturno festivo'),
    ('dominical', 'Hora extra dominical'),
    ('festiva', 'Hora extra festiva'),
    ('nocturna_festiva', 'Hora extra nocturna festiva'),
]

# Valores por defecto (Colombia, referencia). Se pueden editar desde el admin
# via el modelo Recargo — este dict solo se usa como fallback si no hay
# ningun Recargo cargado para ese tipo.
RECARGOS_DEFAULT = {
    'diurna': Decimal('0.25'),
    'nocturna': Decimal('0.75'),
    'recargo_nocturno': Decimal('0.35'),
    'recargo_festivo': Decimal('0.75'),
    'recargo_nocturno_festivo': Decimal('1.10'),
    'dominical': Decimal('1.00'),
    'festiva': Decimal('1.00'),
    'nocturna_festiva': Decimal('1.50'),
}

# Tipos que se pagan SOLO como adicional (base * porcentaje), no como
# hora completa mas recargo. Aplica cuando la hora ya esta cubierta por
# el salario ordinario (turnos nocturnos o festivos dentro de la jornada
# normal), y solo se paga el sobreprecio legal.
# Los demas tipos se pagan como hora extra completa: base * (1 + porcentaje).
RECARGOS_PUROS = {
    'recargo_nocturno',
    'recargo_festivo',
    'recargo_nocturno_festivo',
}


def calcular_valor_hora(base, tipo, pct):
    """Aplica la formula correcta segun el tipo:
    - Recargos puros: base * pct   (solo el adicional)
    - Horas extras:   base * (1 + pct)   (hora completa + recargo)
    """
    if tipo in RECARGOS_PUROS:
        return base * pct
    return base * (1 + pct)


class Recargo(models.Model):
    """Porcentaje de recargo por tipo, vigente desde una fecha.

    Se aplica sobre el valor de hora ordinaria (salario / 240).
    Cuando cambie la ley, se crea una nueva fila con vigente_desde = fecha
    del cambio y se conserva el historico.
    """
    tipo = models.CharField(max_length=30, choices=TIPOS_HORA)
    porcentaje = models.DecimalField(
        max_digits=5, decimal_places=4,
        help_text="Fraccion (0.25 = 25%). El valor final es hora_base * (1 + porcentaje).",
    )
    vigente_desde = models.DateField(
        help_text="Este recargo aplica a horas trabajadas en o despues de esta fecha.",
    )
    observacion = models.CharField(max_length=255, blank=True)

    class Meta:
        ordering = ['tipo', '-vigente_desde']
        unique_together = ('tipo', 'vigente_desde')

    def __str__(self):
        pct = f"{float(self.porcentaje) * 100:.0f}%"
        return f"{self.get_tipo_display()} — {pct} (desde {self.vigente_desde})"

    @classmethod
    def vigente(cls, tipo, fecha):
        """Devuelve el porcentaje vigente para (tipo, fecha).

        Cae a RECARGOS_DEFAULT si no hay ningun registro anterior a la fecha.
        """
        row = (cls.objects
               .filter(tipo=tipo, vigente_desde__lte=fecha)
               .order_by('-vigente_desde')
               .first())
        if row:
            return row.porcentaje
        return RECARGOS_DEFAULT.get(tipo, Decimal('0'))


class Registro(models.Model):
    fecha = models.DateField()
    inicio = models.TimeField()
    fin = models.TimeField()
    tipo = models.CharField(max_length=30, choices=TIPOS_HORA)
    observacion = models.CharField(max_length=255, blank=True)

    class Meta:
        ordering = ['-fecha', '-inicio']

    def __str__(self):
        return f"{self.fecha} - {self.get_tipo_display()}"

    @property
    def horas(self):
        inicio_dt = datetime.combine(self.fecha, self.inicio)
        fin_dt = datetime.combine(self.fecha, self.fin)
        if fin_dt <= inicio_dt:
            fin_dt += timedelta(days=1)
        delta = fin_dt - inicio_dt
        return round(delta.total_seconds() / 3600, 2)

    @property
    def mes(self):
        return self.fecha.strftime('%Y-%m')

    def valor_hora(self):
        """Valor por hora aplicando la prioridad:
        1) PrecioManual del mes/tipo (override)
        2) SalarioMensual con formula segun tipo (ver calcular_valor_hora)
        3) 0 si no hay salario configurado.
        """
        mes = self.mes
        manual = PrecioManual.objects.filter(mes=mes, tipo=self.tipo).first()
        if manual:
            return float(manual.valor)

        salario = SalarioMensual.objects.filter(mes=mes).first()
        if not salario:
            return 0.0

        base = float(salario.salario) / 210.0
        pct = float(Recargo.vigente(self.tipo, self.fecha))
        return calcular_valor_hora(base, self.tipo, pct)

    def total(self):
        return round(self.horas * self.valor_hora(), 2)


class SalarioMensual(models.Model):
    mes = models.CharField(max_length=7, unique=True)  # formato "2025-07"
    salario = models.DecimalField(max_digits=12, decimal_places=2)

    class Meta:
        ordering = ['-mes']

    def __str__(self):
        return f"{self.mes}: {self.salario}"

    @property
    def valor_hora_base(self):
        return float(self.salario) / 210


class PrecioManual(models.Model):
    """Override opcional: fija un valor absoluto por hora para un mes+tipo,
    ignorando el calculo automatico (salario * recargo).
    """
    mes = models.CharField(max_length=7)
    tipo = models.CharField(max_length=30, choices=TIPOS_HORA)
    valor = models.DecimalField(max_digits=12, decimal_places=2)

    class Meta:
        unique_together = ('mes', 'tipo')
        ordering = ['-mes', 'tipo']

    def __str__(self):
        return f"{self.mes} - {self.tipo}: {self.valor}"
