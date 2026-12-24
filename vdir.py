"""vdirsyncer for the online accounts, whose password or token sync.py hands over
in the environment, with one more way to sign in: auth = "bearer", for Google.

Its own Google support would keep the sign-in in a plain file.
"""

import vdirsyncer.http
import vdirsyncer.storage.dav
from vdirsyncer.cli import app


class BearerAuthMethod(vdirsyncer.http.BasicAuthMethod):
    def get_auth_header(self, _method, _url):
        return "Bearer " + self.password


def prepare_auth(auth, username, password, _usual=vdirsyncer.http.prepare_auth):
    return BearerAuthMethod(username, password) if auth == "bearer" else _usual(auth, username, password)


vdirsyncer.http.prepare_auth = vdirsyncer.storage.dav.prepare_auth = prepare_auth

if __name__ == "__main__":
    app()
