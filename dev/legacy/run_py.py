import os
import runpy
import sys

from libs.common.service_clients.cognito_oauth_client import cognito_oauth_client

original_init = cognito_oauth_client.CognitoOAuth2Client.__init__


def init_with_local_token_url(self, *args, **kwargs):  # type: ignore[no-untyped-def]
    original_init(self, *args, **kwargs)
    self.token_url = f"http://localhost:{os.environ['SHIM_PORT']}/oauth2/token"


cognito_oauth_client.CognitoOAuth2Client.__init__ = init_with_local_token_url

target = sys.argv[1]
sys.argv = sys.argv[1:]
if target == "async_import":
    import uvicorn

    uvicorn.run(
        "services.async_import.service:starlette_app",
        host="127.0.0.1",
        port=int(os.environ["ASYNC_IMPORT_PORT"]),
        log_level="info",
    )
else:
    runpy.run_module(target, run_name="__main__")
