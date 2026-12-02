from io import StringIO
from unittest.mock import patch

import pytest

from conan.api.input import UserInput
from conan.errors import ConanException


class TestUserInput:

    @patch("conan.api.input.UserInput.get_username", return_value="username")
    @patch("conan.api.input.UserInput.get_password", return_value="passwd")
    def test_request_login(self, m1, m2):
        user_input = UserInput(non_interactive=False)

        # Use mocked ones
        u, p = user_input.request_login(remote_name="lol")
        assert u == "username"
        assert p == "passwd"

        # Use from argument
        username = "it's me!"
        u, p = user_input.request_login(remote_name="lol", username=username)
        assert u == username
        assert p == "passwd"

    def test_request_closed_stdin(self):
        # request_boolean() used to loop forever printing "is not a valid answer"
        with patch("sys.stdin", StringIO("")):
            user_input = UserInput(non_interactive=False)
            with pytest.raises(ConanException) as exc:
                user_input.request_string("Remove? (yes/no)")
        assert str(exc.value) == ("Unable to read user input, the standard input is closed. "
                                  "Use '-c' to skip confirmations")

    def test_request_login_closed_stdin(self):
        user_input = UserInput(non_interactive=False)
        with patch("sys.stdin", StringIO("")), pytest.raises(ConanException) as exc:
            user_input.request_login(remote_name="lol")
        assert str(exc.value) == "Unable to read user input, the standard input is closed"
