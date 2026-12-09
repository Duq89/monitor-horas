#!/usr/bin/env python3
"""
Avisa por Telegram cuando la Dra. Yesenia Alarcón (Psicología infanto juvenil,
Hospital Clínico U. de Chile) deja de tener "Agenda completa".

Instalación (una sola vez):
    pip install requests beautifulsoup4

Uso:
    python monitor_yesenia.py --test    # prueba: hace UNA consulta y muestra qué ve
    python monitor_yesenia.py           # modo normal: revisa cada 2 minutos
"""
import hashlib
import os
import sys
import requests
from bs4 import BeautifulSoup

TELEGRAM_TOKEN = os.environ.get("TELEGRAM_TOKEN", "")
TELEGRAM_CHAT_ID = os.environ.get("TELEGRAM_CHAT_ID", "")

URL = "https://www.redclinica.cl/institucional/citas-web-presencial.aspx?id=1"
PREFIJO = "dnn$ctr10551$WCitawebmovil$"
NOMBRE_BUSQUEDA = "YESENIA CAROLINA"
APELLIDO_EN_TABLA = "ALARCON"     # para reconocer su fila en el resultado


def telegram(texto):
    r = requests.post(
        f"https://api.telegram.org/bot{TELEGRAM_TOKEN}/sendMessage",
        json={"chat_id": TELEGRAM_CHAT_ID, "text": texto},
        timeout=15,
    )
    r.raise_for_status()


def consultar():
    """Devuelve (estado, detalle). estado: 'completa', 'disponible' o 'no_aparece'."""
    s = requests.Session()
    s.headers["User-Agent"] = (
        "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
        "(KHTML, like Gecko) Chrome/124.0 Safari/537.36"
    )

    cab = {"Referer": URL, "Origin": "https://www.redclinica.cl"}

    def campos(html):
        """Copia todos los campos del formulario (viewstate, tokens, etc.)."""
        form = BeautifulSoup(html, "html.parser").find("form")
        d = {}
        for inp in form.find_all("input"):
            nombre = inp.get("name")
            if nombre and inp.get("type") not in ("submit", "button", "image"):
                d[nombre] = inp.get("value", "")
        return d

    def enviar(datos):
        # La página envía sus formularios en formato multipart, como el navegador
        partes = {k: (None, v) for k, v in datos.items()}
        r = s.post(URL, files=partes, timeout=30, headers=cab)
        r.raise_for_status()
        return r

    # 1) Abrir la página
    r = s.get(URL, timeout=30)
    r.raise_for_status()

    # 2) Primer paso: hacer clic en "Búsqueda" (cambia a "Búsqueda por Nombre o Apellido")
    datos = campos(r.text)
    datos["__EVENTTARGET"] = PREFIJO + "BusquedaMed"
    datos["__EVENTARGUMENT"] = ""
    r = enviar(datos)

    # 3) Segundo paso: escribir el nombre y presionar Buscar
    datos = campos(r.text)
    datos.update({
        "__EVENTTARGET": PREFIJO + "BtnbuscarProfesional",
        "__EVENTARGUMENT": "",
        PREFIJO + "txthcentro": "1",
        PREFIJO + "txthespecialidad": "37-Psicología",
        PREFIJO + "txthSubEspecialidad": "784-Psicología infanto - juvenil",
        PREFIJO + "TxtnombreProfesional": NOMBRE_BUSQUEDA,
    })
    r = enviar(datos)
    if "--test" in sys.argv:
        with open("ultima_respuesta.html", "w", encoding="utf-8") as f:
            f.write(r.text)

    # 4) Leer su fila en la tabla de resultados
    soup = BeautifulSoup(r.text, "html.parser")
    for fila in soup.find_all("tr"):
        texto = " ".join(fila.get_text(" ").split())
        if APELLIDO_EN_TABLA in texto.upper():
            if "agenda completa" in texto.lower():
                return "completa", texto
            return "disponible", texto
    if "error crítico" in r.text.lower():
        return "error_servidor", "La página rechazó la búsqueda"
    return "no_aparece", ""


ARCHIVO_ESTADO = "estado.txt"


def leer_ultimo():
    try:
        with open(ARCHIVO_ESTADO, encoding="utf-8") as f:
            return f.read().strip()
    except FileNotFoundError:
        return ""


def main():
    """Una sola revisión. Avisa solo cuando algo cambia."""
    if not TELEGRAM_TOKEN or not TELEGRAM_CHAT_ID:
        raise SystemExit("Faltan los secretos TELEGRAM_TOKEN y TELEGRAM_CHAT_ID")

    estado, detalle = consultar()
    print("Estado:", estado)

    if os.environ.get("PRUEBA") == "true":
        telegram(f"🧪 Prueba desde GitHub: estado = {estado}")

    if estado == "disponible":
        # Se guarda solo una huella del contenido (no el texto), para saber si cambió
        actual = "disponible:" + hashlib.sha256(detalle.encode()).hexdigest()[:12]
        if actual != leer_ultimo():
            telegram("🏥 ¡Posible hora con la Dra. Alarcón! Entra ya:\n"
                     + URL + "\n\n" + detalle)
        with open(ARCHIVO_ESTADO, "w", encoding="utf-8") as f:
            f.write(actual)
    elif estado == "completa":
        with open(ARCHIVO_ESTADO, "w", encoding="utf-8") as f:
            f.write("completa")
    else:
        # La página rechazó la búsqueda o cambió: hace fallar la ejecución,
        # y GitHub te avisa por correo.
        raise SystemExit(f"Estado inesperado: {estado}")


if __name__ == "__main__":
    main()
