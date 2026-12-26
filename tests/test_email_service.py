from app.services import email_service


def test_doctor_invitation_escapes_name_and_reset_url(monkeypatch):
    captured = {}
    monkeypatch.setattr(email_service, "send_email", lambda to, subject, body: captured.update(body=body))
    email_service.send_doctor_invite_email("doctor@example.test", "<img src=x>", 'token"&x=1')
    assert "&lt;img src=x&gt;" in captured["body"]
    assert "token&quot;&amp;x=1" in captured["body"]
    assert "<img src=x>" not in captured["body"]


def test_pharmacy_email_escapes_user_content(monkeypatch):
    captured = {}
    monkeypatch.setattr(email_service, "send_email", lambda to, subject, body: captured.update(body=body))
    email_service.send_medicine_purchase_email(
        "patient@example.test", "<b>Ada</b>", "<script>alert(1)</script>"
    )
    assert "&lt;b&gt;Ada&lt;/b&gt;" in captured["body"]
    assert "&lt;script&gt;alert(1)&lt;/script&gt;" in captured["body"]
    assert "<script>" not in captured["body"]


def test_mock_email_does_not_log_personal_data_or_tokens(caplog):
    delivered = email_service.send_email(
        "patient@example.test",
        "Sensitive subject",
        "<p>Private medical detail and reset-token-123</p>",
    )
    assert delivered is False
    assert "patient@example.test" not in caplog.text
    assert "Sensitive subject" not in caplog.text
    assert "Private medical detail" not in caplog.text
    assert "reset-token-123" not in caplog.text
