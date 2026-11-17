import base64
import hashlib
import os
from cryptography.fernet import Fernet, InvalidToken
from django.conf import settings
from django.db import models


def _cipher():
    configured = os.environ.get('MEDISYNC_FIELD_ENCRYPTION_KEY')
    key = configured.encode() if configured else base64.urlsafe_b64encode(hashlib.sha256(settings.SECRET_KEY.encode()).digest())
    return Fernet(key)


class EncryptedTextField(models.TextField):
    """Fernet-encrypted text at rest; accepts plaintext legacy rows during migration."""
    prefix = 'enc:v1:'

    def get_prep_value(self, value):
        value = super().get_prep_value(value)
        if value is None or value == '':
            return value
        token = _cipher().encrypt(value.encode('utf-8')).decode('ascii')
        return self.prefix + token

    def from_db_value(self, value, expression, connection):
        if value is None or value == '' or not value.startswith(self.prefix):
            return value
        try:
            return _cipher().decrypt(value[len(self.prefix):].encode('ascii')).decode('utf-8')
        except InvalidToken as exc:
            raise ValueError('Unable to decrypt MediSync clinical data. Check MEDISYNC_FIELD_ENCRYPTION_KEY.') from exc
