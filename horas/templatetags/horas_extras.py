from django import template

register = template.Library()


@register.filter
def cop(value):
    """Formatea numero como pesos colombianos: $1.234.567 (sin decimales)."""
    if value is None or value == '':
        return '—'
    try:
        n = float(value)
    except (TypeError, ValueError):
        return '—'
    if n == 0:
        return '—'
    entero = int(round(n))
    # separador de miles con punto (estilo COP)
    s = f"{entero:,}".replace(',', '.')
    return f"${s}"


@register.filter
def horas2(value):
    """Redondea a 2 decimales, quitando ceros sobrantes."""
    if value is None:
        return '0'
    try:
        n = round(float(value), 2)
    except (TypeError, ValueError):
        return '0'
    if n == int(n):
        return str(int(n))
    return f"{n:.2f}"


@register.filter
def pct(value):
    """0.25 -> '25%', 1.10 -> '110%'."""
    try:
        n = float(value)
    except (TypeError, ValueError):
        return '—'
    return f"{round(n * 100)}%"
