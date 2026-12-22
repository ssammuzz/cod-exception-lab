import pytest

from cod_exception_lab.access import Role, find_user, hash_key, read_users


def test_a_key_belongs_to_one_user():
    users = read_users(f"shop:store:{hash_key('a')}, ana:reviewer:{hash_key('b')}")
    assert find_user(users, "a").name == "shop"
    assert find_user(users, "b").role == Role.REVIEWER
    assert find_user(users, "c") is None


@pytest.mark.parametrize(
    "text",
    ["shop", "shop:store", "shop:boss:" + "0" * 64, "shop:store:plain-key", ":store:" + "0" * 64],
)
def test_a_wrong_setting_is_refused_without_repeating_it(text):
    with pytest.raises(ValueError, match="name:role:hash") as error:
        read_users(text)
    assert "plain-key" not in str(error.value)
