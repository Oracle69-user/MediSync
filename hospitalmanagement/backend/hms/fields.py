import base64
import hashlib
import os
from cryptography.fernet import Fernet, InvalidToken
from django.conf import settings
from django.db import models

def cipher():
    key=os.environ.get('HMS_FIELD_ENCRYPTION_KEY')
    if not key: key=base64.urlsafe_b64encode(hashlib.sha256(settings.SECRET_KEY.encode()).digest()).decode()
    return Fernet(key.encode())

class EncryptedTextField(models.TextField):
    """Encrypt clinical text at rest; plaintext is returned only to authorized API code."""
    prefix='hms:enc:v1:'
    def get_prep_value(self,value):
        value=super().get_prep_value(value)
        if value is None or value=='': return value
        if value.startswith(self.prefix): return value
        return self.prefix+cipher().encrypt(value.encode('utf-8')).decode('ascii')
    def from_db_value(self,value,expression,connection):
        if value is None or value=='' or not value.startswith(self.prefix): return value
        try: return cipher().decrypt(value[len(self.prefix):].encode('ascii')).decode('utf-8')
        except InvalidToken as exc: raise ValueError('Cannot decrypt hospital text; verify HMS_FIELD_ENCRYPTION_KEY.') from exc
