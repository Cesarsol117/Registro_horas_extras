from django import forms
from .models import Registro, SalarioMensual


class RegistroForm(forms.ModelForm):
    class Meta:
        model = Registro
        fields = ['fecha', 'inicio', 'fin', 'tipo', 'observacion']
        widgets = {
            'fecha': forms.DateInput(attrs={'type': 'date'}),
            'inicio': forms.TimeInput(attrs={'type': 'time'}),
            'fin': forms.TimeInput(attrs={'type': 'time'}),
            'observacion': forms.TextInput(attrs={'placeholder': 'Ej: Ajuste cramsa'}),
        }


class SalarioForm(forms.Form):
    mes = forms.CharField(max_length=7)  # "2026-08"
    salario = forms.DecimalField(max_digits=12, decimal_places=2, required=False)
