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
