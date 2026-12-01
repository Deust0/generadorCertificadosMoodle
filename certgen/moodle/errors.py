class MoodleError(Exception):
    """Error controlado al hablar con Moodle; el mensaje se muestra al usuario."""

    def __init__(self, message: str, errorcode: str = "", function: str = ""):
        super().__init__(message)
        self.errorcode = errorcode
        self.function = function

    def __str__(self) -> str:
        msg = super().__str__()
        if self.errorcode == "accessexception":
            msg += " (el token no tiene permiso para esta función; revise el servicio externo)"
        elif self.errorcode == "invalidtoken":
            msg = "Token de Web Services inválido o vencido."
        return msg


RETRY_DELAYS = (2, 5)   # segundos entre reintentos ante cortes de red pasajeros


def network_message(exc: Exception) -> str:
    """Explicación en español de un error de red de `requests`."""
    text = str(exc)
    low = text.lower()
    if "10054" in text or "connection aborted" in low or "connectionreset" in low or "remotedisconnected" in low:
        why = ("el servidor cerró la conexión antes de responder. Suele ser pasajero; si se repite, "
               "lo más común es que el firewall del hosting haya bloqueado temporalmente la IP de este "
               "equipo, o que un antivirus/VPN/red corporativa esté cortando la conexión. Espere unos "
               "minutos, pruebe con otra red (por ejemplo, datos del celular) o pida al hosting que "
               "revise si la IP está bloqueada")
    elif "timed out" in low or "timeout" in low:
        why = "el servidor tardó demasiado en responder (red lenta o servidor ocupado). Reintente en unos minutos"
    elif "getaddrinfo" in low or "nameresolution" in low or "name or service not known" in low:
        why = "no se encontró el sitio: revise la conexión a Internet y la URL de Moodle"
    elif "ssl" in low or "certificate" in low:
        why = "falló la conexión segura (SSL). Revise la fecha y hora del equipo o el antivirus que inspecciona HTTPS"
    elif "10061" in text or "refused" in low:
        why = "el servidor rechazó la conexión: revise la URL de Moodle"
    else:
        why = "no se pudo comunicar con Moodle. Revise la conexión a Internet"
    return f"{why[0].upper()}{why[1:]}. (Detalle técnico: {text[:200]})"
