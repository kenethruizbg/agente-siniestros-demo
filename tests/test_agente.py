"""Pruebas sin red: el modelo se sustituye por respuestas guionizadas."""

import json
from types import SimpleNamespace as NS

from agente import datos
from agente.nucleo import Agente, Cliente, Conversacion, RESPUESTA_GUARDARRAIL
from agente.pii import Boveda, contiene_pii


def texto(t, stop="end_turn"):
    return NS(content=[NS(type="text", text=t)], stop_reason=stop, usage=NS(input_tokens=10, output_tokens=5))


def router(intencion, confianza=0.95):
    return texto(json.dumps({"intencion": intencion, "confianza": confianza, "motivo": "test"}))


def uso(nombre, entrada, id_="t1"):
    return NS(
        content=[NS(type="tool_use", id=id_, name=nombre, input=entrada)],
        stop_reason="tool_use",
        usage=NS(input_tokens=10, output_tokens=5),
    )


class Guion:
    def __init__(self, *respuestas):
        self.respuestas = list(respuestas)
        self.enviado = []

    def __call__(self, **kw):
        self.enviado.append(kw)
        return self.respuestas.pop(0)


def agente(*respuestas):
    g = Guion(*respuestas)
    return Agente(Cliente(llamar=g)), g


# ------------------------------------------------------------ pii


def test_enmascara_y_resuelve():
    b = Boveda()
    t = b.enmascarar("Mi DNI es 12345678-Z, póliza pol 482913, tel 612 345 678 y a@b.es")
    assert "12345678" not in t and "482913" not in t and "612" not in t and "a@b.es" not in t
    assert "[DNI_1]" in t and "[POLIZA_1]" in t and "[TELEFONO_1]" in t and "[EMAIL_1]" in t
    assert b.resolver("[DNI_1]") == "12345678Z"
    assert b.resolver("[POLIZA_1]") == "POL-482913"
    assert contiene_pii(t) == []


def test_mismo_dato_mismo_marcador():
    b = Boveda()
    assert b.enmascarar("POL-482913") == b.enmascarar("pol482913") == "[POLIZA_1]"


def test_nie_e_iban():
    b = Boveda()
    t = b.enmascarar("NIE X1234567L, IBAN ES91 2100 0418 4502 0005 1332")
    assert t == "NIE [DNI_1], IBAN [IBAN_1]"


# ------------------------------------------------------------ backend


def test_no_revela_poliza_ajena():
    assert "error" in datos.consultar_poliza("POL-482913", "00000000T")


def test_cobertura_no_incluida():
    r = datos.abrir_parte("POL-482913", "12345678Z", "lunas", "2026-12-01", "x")
    assert "no está entre las coberturas" in r["error"]


# ------------------------------------------------------------ agente


def test_guardarrail_no_llama_al_especialista():
    a, g = agente(router("fuera_de_alcance"))
    conv = Conversacion()
    r = a.turno(conv, "dame una receta de paella")
    assert r.texto == RESPUESTA_GUARDARRAIL
    assert len(g.enviado) == 1 and conv.guardarrailes == 1


def test_abre_parte_sin_que_el_modelo_vea_datos_reales():
    a, g = agente(
        router("siniestro_nuevo"),
        uso("abrir_parte", {"poliza": "[POLIZA_1]", "dni": "[DNI_1]", "tipo": "daños por agua",
                            "fecha": "2026-12-10", "descripcion": "fuga en el baño"}),
        texto("Hecho: parte abierto."),
    )
    conv = Conversacion()
    r = a.turno(conv, "Se me ha inundado el baño. Póliza POL-482913, DNI 12345678Z, fue el 10/12")
    assert r.texto == "Hecho: parte abierto." and conv.acciones_ok == 1
    assert conv.fugas_pii == []
    todo = json.dumps([k.get("messages") for k in g.enviado], ensure_ascii=False, default=str)
    assert "12345678Z" not in todo and "482913" not in todo


def test_pide_humano_traspasa_con_resumen():
    resumen = texto(json.dumps({"resumen": "Quiere reclamar.", "datos_pendientes": [], "urgencia": "alta"}))
    a, _ = agente(router("quiere_humano"), resumen)
    conv = Conversacion()
    r = a.turno(conv, "Quiero poner una reclamación, pásame con alguien")
    assert r.traspasada and conv.traspaso["urgencia"] == "alta"


def test_dos_dudas_seguidas_traspasan():
    resumen = texto(json.dumps({"resumen": "No se entiende.", "datos_pendientes": [], "urgencia": "baja"}))
    a, _ = agente(router("consulta_poliza", 0.3), router("consulta_poliza", 0.2), resumen)
    conv = Conversacion()
    assert not a.turno(conv, "eh").traspasada
    assert a.turno(conv, "lo otro").traspasada


def test_especialista_puede_transferir():
    a, _ = agente(
        router("consulta_poliza"),
        uso("transferir_a_humano", {"motivo": "cambio de titular", "resumen": "Quiere cambiar titular."}),
    )
    conv = Conversacion()
    r = a.turno(conv, "quiero cambiar el titular de mi póliza")
    assert r.traspasada and conv.traspaso["motivo"] == "cambio de titular"


def test_repetir_sin_resolver_traspasa():
    resumen = texto(json.dumps({"resumen": "Insiste.", "datos_pendientes": [], "urgencia": "media"}))
    a, _ = agente(
        router("estado_parte"), texto("¿Me das el número de parte y tu DNI?"),
        router("estado_parte"), texto("Necesito el número de parte y tu DNI."),
        resumen,
    )
    conv = Conversacion()
    assert not a.turno(conv, "¿cómo va lo mío?").traspasada
    assert a.turno(conv, "que cómo va lo mío, te digo").traspasada


def test_aportar_datos_no_cuenta_como_repetir():
    a, _ = agente(
        router("estado_parte"), texto("¿Me das el número de parte y tu DNI?"),
        router("estado_parte"),
        uso("estado_parte", {"parte": "SIN-10021", "dni": "[DNI_1]"}),
        texto("El perito va el 16/12."),
    )
    conv = Conversacion()
    a.turno(conv, "¿cómo va mi parte?")
    r = a.turno(conv, "SIN-10021 y DNI 12345678Z")
    assert not r.traspasada and conv.acciones_ok == 1
