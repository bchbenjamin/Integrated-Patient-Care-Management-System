from app.core.auth import hash_password, verify_password, validate_password


def test_password_hash_round_trip():
    hashed = hash_password("Str0ng!Passphrase")
    assert verify_password("Str0ng!Passphrase", hashed)
    assert not verify_password("wrong", hashed)


def test_password_policy():
    assert validate_password("Str0ng!Passphrase")[0]
    assert not validate_password("weak")[0]


def test_password_policy_rejects_bcrypt_overlength():
    assert validate_password("Aa1!" * 18)[0]
    assert not validate_password("Aa1!" * 19)[0]
    hashed = hash_password("Aa1!" * 18)
    assert not verify_password("Aa1!" * 19, hashed)
