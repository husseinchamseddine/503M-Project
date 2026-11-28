from app.security.policy import authorize


def test_unconfigured_policy_denies_access():
    assert authorize(subject={"role": "buyer"}, action="checkout") is False
