import base64
import hashlib
import os
import secrets
import socket
import struct
import xml.etree.ElementTree as ET

from cryptography.hazmat.backends import default_backend
from cryptography.hazmat.primitives.ciphers import Cipher, algorithms, modes


class WeComCallbackCrypto:
    block_size = 32

    def __init__(self, token: str, encoding_aes_key: str, receive_id: str):
        if len(encoding_aes_key.strip()) != 43:
            raise ValueError("EncodingAESKey must be 43 characters")
        self.token = token.strip()
        self.receive_id = receive_id.strip()
        self.aes_key = base64.b64decode(encoding_aes_key.strip() + "=")
        self.iv = self.aes_key[:16]

    @staticmethod
    def generate_token(length: int = 24) -> str:
        return secrets.token_urlsafe(length)[:length]

    @staticmethod
    def generate_encoding_aes_key() -> str:
        return secrets.token_urlsafe(48).replace("-", "A").replace("_", "B")[:43]

    def verify_signature(self, msg_signature: str, timestamp: str, nonce: str, encrypted: str):
        parts = [self.token, timestamp, nonce, encrypted]
        parts.sort()
        sha = hashlib.sha1()
        sha.update("".join(parts).encode("utf-8"))
        return sha.hexdigest() == (msg_signature or "").strip()

    def _pkcs7_unpad(self, data: bytes) -> bytes:
        pad_len = data[-1]
        if pad_len < 1 or pad_len > self.block_size:
            pad_len = 0
        return data[:-pad_len] if pad_len else data

    def _pkcs7_pad(self, data: bytes) -> bytes:
        amount_to_pad = self.block_size - (len(data) % self.block_size)
        if amount_to_pad == 0:
            amount_to_pad = self.block_size
        return data + bytes([amount_to_pad]) * amount_to_pad

    def _decrypt(self, encrypted_text: str) -> bytes:
        cipher = Cipher(algorithms.AES(self.aes_key), modes.CBC(self.iv), backend=default_backend())
        decryptor = cipher.decryptor()
        encrypted = base64.b64decode(encrypted_text)
        decrypted = decryptor.update(encrypted) + decryptor.finalize()
        return self._pkcs7_unpad(decrypted)

    def decrypt_echo(self, encrypted_text: str) -> str:
        plain = self._decrypt(encrypted_text)
        content = plain[16:]
        xml_len = socket.ntohl(struct.unpack("I", content[:4])[0])
        message = content[4 : 4 + xml_len]
        receive_id = content[4 + xml_len :].decode("utf-8")
        if self.receive_id and receive_id != self.receive_id:
            raise ValueError("receive_id mismatch")
        return message.decode("utf-8")

    def parse_incoming_xml(self, body: bytes):
        root = ET.fromstring(body.decode("utf-8"))
        encrypt_node = root.find("Encrypt")
        if encrypt_node is None or not encrypt_node.text:
            raise ValueError("Encrypt field not found")
        encrypted_text = encrypt_node.text
        plain = self._decrypt(encrypted_text)
        content = plain[16:]
        xml_len = socket.ntohl(struct.unpack("I", content[:4])[0])
        xml_body = content[4 : 4 + xml_len]
        receive_id = content[4 + xml_len :].decode("utf-8")
        if self.receive_id and receive_id != self.receive_id:
            raise ValueError("receive_id mismatch")
        return ET.fromstring(xml_body.decode("utf-8"))


def build_wecom_crypto_from_env():
    token = os.getenv("WECOM_CALLBACK_TOKEN", "").strip()
    aes_key = os.getenv("WECOM_CALLBACK_AES_KEY", "").strip()
    receive_id = os.getenv("WECOM_CORP_ID", "").strip()
    if not token or not aes_key or not receive_id:
        return None
    return WeComCallbackCrypto(token=token, encoding_aes_key=aes_key, receive_id=receive_id)
