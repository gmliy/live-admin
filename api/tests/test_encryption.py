from app.security import decrypt_secret, encrypt_secret


def test_encrypt_roundtrip():
    plain = "cookie-secret-value"
    cipher = encrypt_secret(plain)
    assert cipher != plain
    assert decrypt_secret(cipher) == plain
