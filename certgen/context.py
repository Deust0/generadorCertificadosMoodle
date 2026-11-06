"""Estado compartido de la aplicación: configuración y conexiones a Moodle."""

from __future__ import annotations

from .config import Settings
from .moodle import CustomCertManager, MoodleError, MoodleWebSession, MoodleWS


class AppContext:
    def __init__(self, settings: Settings):
        self.settings = settings
        self._ws: MoodleWS | None = None
        self._web: MoodleWebSession | None = None

    def reset(self) -> None:
        """Descarta las conexiones (p. ej. tras cambiar la configuración)."""
        if self._web:
            self._web.logout()
        self._ws = None
        self._web = None

    def ws(self) -> MoodleWS:
        if self._ws is None:
            s = self.settings
            self._ws = MoodleWS(s.base_url, s.ws_token, verify=s.verify_ssl)
        return self._ws

    def admin_web(self) -> MoodleWebSession:
        """Sesión web del administrador; inicia sesión de nuevo si expiró."""
        s = self.settings
        if not s.admin_user or not s.admin_password:
            raise MoodleError("Configure el usuario y la contraseña del administrador en 'Conexión'.")
        if self._web is None or not self._web.is_logged_in():
            web = MoodleWebSession(s.base_url, verify=s.verify_ssl)
            web.login(s.admin_user, s.admin_password)
            self._web = web
        return self._web

    def manager(self) -> CustomCertManager:
        return CustomCertManager(self.admin_web())
