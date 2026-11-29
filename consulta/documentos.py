"""Cálculos sin conexión sobre números de RUC y DNI."""

PESOS_RUC = [5, 4, 3, 2, 7, 6, 5, 4, 3, 2]


def digito_ruc(primeros_10: str) -> int:
    suma = sum(int(d) * p for d, p in zip(primeros_10, PESOS_RUC))
    digito = 11 - suma % 11
    return {10: 0, 11: 1}.get(digito, digito)


def ruc_desde_dni(dni: str) -> dict:
    if not (dni.isdigit() and len(dni) == 8):
        return {'valido': False, 'error': 'El DNI debe tener exactamente 8 dígitos.'}
    base = '10' + dni
    return {'valido': True, 'dni': dni, 'ruc': base + str(digito_ruc(base))}


TIPOS_RUC = {
    '10': 'Persona natural',
    '15': 'Persona natural no domiciliada / sucesión',
    '17': 'Persona natural no domiciliada',
    '20': 'Persona jurídica (empresa)',
}


def validar_ruc(ruc: str) -> dict:
    if not (ruc.isdigit() and len(ruc) == 11):
        return {'valido': False, 'error': 'El RUC debe tener exactamente 11 dígitos.'}
    esperado = digito_ruc(ruc[:10])
    correcto = esperado == int(ruc[10])
    resultado = {
        'valido': correcto,
        'ruc': ruc,
        'tipo': TIPOS_RUC.get(ruc[:2], 'Prefijo no reconocido ({})'.format(ruc[:2])),
        'digito_verificador': int(ruc[10]),
        'digito_esperado': esperado,
    }
    if ruc[:2] == '10':
        resultado['dni'] = ruc[2:10]
    if not correcto:
        resultado['error'] = 'El dígito verificador no coincide (debería ser {}).'.format(esperado)
    return resultado
