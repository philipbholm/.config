import base64
import json
import os
import threading
import time
from pathlib import Path

from flask import Flask, Response, jsonify, request
from jose import jwt as jose_jwt

import offline_tokens

STATE_PATH = Path(os.environ["LEGACY_STATE"]) / "fake-java.json"
LOG_PATH = Path(os.environ["LEGACY_STATE"]) / "logs" / "shim-calls.log"
KEY_ID = "offline-kms-key-1"
ORGANIZATION = {"organizationId": 1, "organizationName": "Offline Org"}

app = Flask(__name__)
lock = threading.Lock()
file_service_handler = None


def load_state() -> dict:
    if STATE_PATH.exists():
        return json.loads(STATE_PATH.read_text())
    return {"nextProjectId": 9001, "projects": {}}


def save_state(state: dict) -> None:
    STATE_PATH.parent.mkdir(parents=True, exist_ok=True)
    STATE_PATH.write_text(json.dumps(state, indent=2))


def log_call(kind: str, name: str, method: str, known: bool) -> None:
    with LOG_PATH.open("a") as handle:
        handle.write(f"{time.strftime('%H:%M:%S')} {kind} {name} {method} {'ok' if known else 'UNKNOWN'}\n")


def username_of(payload: dict) -> str:
    token = payload.get("accessTokenStr")
    if not token:
        return os.environ["OFFLINE_USERNAME"]
    return jose_jwt.get_unverified_claims(token).get("cognito:username", os.environ["OFFLINE_USERNAME"])


def user_details(username: str) -> dict:
    return {
        "userid": username,
        "userId": username,
        "userFirstName": "Offline",
        "userSirName": "Tester",
        "emailAddress": f"{username}@example.test",
        "phoneNumber": "+4700000000",
        "address": "",
        "city": "Oslo",
        "country": "NO",
        "position": "",
        "department": "",
        "workplace": "",
        "organization": ORGANIZATION["organizationName"],
        "organizationId": ORGANIZATION["organizationId"],
        "licenseModel": "FULL",
        "status": "active",
        "userPreferences": {"dateTimeFormat": "24", "chosenLanguageCode": "EN"},
    }


def user_access() -> dict:
    keys = [
        "accessAnalysisAll", "accessAnalysisOwnonly", "accessAnalysisOrg",
        "accessEntriesAllRead", "accessEntriesAllWrite", "accessEntriesAllDelete",
        "accessEntriesOwnonlyRead", "accessEntriesOwnonlyWrite", "accessEntriesOwnonlyDelete",
        "accessEntriesOrgRead", "accessEntriesOrgWrite", "accessEntriesOrgDelete",
        "accessExport", "accessPersonalData", "accessProjectRead", "accessProjectWrite",
        "accessVariablesRead", "accessVariablesWrite", "accessModuleProjectDesign",
        "accessModuleCollaborators", "accessCodelistRead", "accessCodelistWrite", "accessCodelistExport",
    ]
    access = {key: True for key in keys}
    access["accessEntriesSingleentryWrite"] = False
    access["accessEntriesSingleentryWriteEntryId"] = ""
    access["statusTypeAccesses"] = []
    access["projectOrganizationAccesses"] = []
    return access


def project_view(project: dict, username: str) -> dict:
    owner = project["createdByUser"]
    return {
        **project,
        "userAccess": user_access(),
        "organizations": [ORGANIZATION],
        "defaultOrganization": ORGANIZATION,
        "license": {"licenseName": "FULL", "licenseLimitations": []},
        "projectOwnerDetails": {
            "userId": owner,
            "status": "active",
            "emailAddress": f"{owner}@example.test",
            "userFirstName": "Offline",
            "userSirName": "Tester",
            "license": {"licenseName": "FULL", "licenseLimitations": []},
        },
        "projectOwnerHasAccessEntriesAllTransferOwnership": True,
        "fileStorageLimit": 1000000000,
        "sharedWithUsers": [],
        "projectActions": {
            "canAddCollaborator": True,
            "canInviteExternalUser": False,
            "canRemoveCollaborator": True,
            "canExportDataSet": True,
        },
    }


def ok(body: dict | None = None) -> dict:
    return {"httpStatusCode": 200, "statusCode": "200", "ledidiStatusCode": "ok", **(body or {})}


def fake_java(service: str, payload: dict) -> dict:
    method = payload.get("method", "")
    username = username_of(payload)
    known = True
    with lock:
        state = load_state()
        projects = state["projects"]
        if method == "getUser":
            result = ok({"user": user_details(username)})
        elif method == "getUserSubscription":
            result = ok({"isNonSubscriber": True, "coveredUsers": [], "hasMetadataDefinition": False})
        elif method == "getListOfAllProjects":
            result = ok({"projects": [project_view(p, username) for p in projects.values() if p["status"] != "deleted"]})
        elif method == "getCollaboratorsForProjectList":
            result = ok({"projectUserTree": {pid: {username: {"userFirstName": "Offline", "userSirName": "Tester", "imageString": None}} for pid in projects}})
        elif method in ("getProjectInvitationsForUser", "getProjectInvitationsByProjectId"):
            result = ok({"projectInvitations": []})
        elif method == "addProject":
            project_id = state["nextProjectId"]
            state["nextProjectId"] += 1
            incoming = payload.get("project", {})
            codelist = bool(payload.get("codelistEnabled") or incoming.get("codelistEnabled") or payload.get("isCodelistEnabled"))
            project = {
                "projectId": project_id,
                "projectName": incoming.get("projectName", f"Project {project_id}"),
                "status": incoming.get("status", "ongoing"),
                "description": incoming.get("description", ""),
                "givenProjectNumber": incoming.get("givenProjectNumber", ""),
                "slideFolderURL": incoming.get("slideFolderURL", ""),
                "projectType": incoming.get("projectType", "CORE"),
                "projectEndDate": incoming.get("projectEndDate"),
                "metadata": incoming.get("metadata", {}),
                "lastModifiedDate": time.strftime("%Y-%m-%dT%H:%M:%S"),
                "createdByUser": username,
                "keyId": KEY_ID if codelist else None,
                "codelistEnabled": codelist,
            }
            projects[str(project_id)] = project
            save_state(state)
            result = ok({"projectId": project_id, "project": project_view(project, username)})
        elif method in ("getProject", "updateProject", "deleteProject"):
            incoming = payload.get("project", {})
            project_id = str(incoming.get("projectId", payload.get("projectId", "")))
            project = projects.get(project_id)
            if project is None or project["status"] == "deleted":
                result = {"httpStatusCode": 404, "statusCode": "404", "ledidiStatusCode": "error.notFound", "errorMessage": "Project not found"}
            else:
                if method == "updateProject":
                    for key in ("projectName", "description", "status", "givenProjectNumber", "projectEndDate", "metadata"):
                        if key in incoming:
                            project[key] = incoming[key]
                    if payload.get("codelistEnabled") or incoming.get("codelistEnabled"):
                        project["keyId"] = KEY_ID
                        project["codelistEnabled"] = True
                    save_state(state)
                if method == "deleteProject":
                    project["status"] = "deleted"
                    save_state(state)
                view = project_view(project, username)
                result = ok({"projectId": project["projectId"], "project": view, "projectActions": view["projectActions"]})
        elif method == "getProjectOrganizationCollaborators":
            me = {"userId": username, **user_details(username), "userAccess": user_access()}
            result = ok({"organizations": [{**ORGANIZATION, "organizationCollaborators": [me]}], "collaborators": [me]})
        elif method == "getCollaborators":
            result = ok({"collaborators": []})
        elif method == "getSnapshotsForProject":
            result = {"httpStatusCode": 200, "snapshots": []}
        elif method in ("getUsersByIds", "getUsersByUserIds", "getUsersByUserids"):
            ids = payload.get("userIds") or payload.get("userids") or [username]
            result = ok({"users": [user_details(uid) for uid in ids], "userIdsNotFound": [], "notSharedWith": []})
        elif method == "getNamesFromUserIds":
            ids = payload.get("userIds", [])
            result = ok({"namesFromUserIds": {uid: "Offline Tester" for uid in ids}})
        else:
            known = False
            result = ok({})
    log_call("java", service, method, known)
    return result


def cors(response: Response) -> Response:
    response.headers["Access-Control-Allow-Origin"] = request.headers.get("Origin", "*")
    response.headers["Access-Control-Allow-Headers"] = "*"
    response.headers["Access-Control-Allow-Methods"] = "*"
    return response


@app.after_request
def add_cors(response: Response) -> Response:
    return cors(response)


@app.route("/cognito/<region>/<pool>/.well-known/jwks.json")
def jwks(region: str, pool: str) -> Response:
    return jsonify(offline_tokens.jwks())


@app.route("/token")
def token() -> Response:
    return jsonify({"token": offline_tokens.user_token(request.args.get("username"))})


@app.route("/oauth2/token", methods=["POST"])
def oauth_token() -> Response:
    def part(value: dict) -> str:
        return base64.urlsafe_b64encode(json.dumps(value).encode()).rstrip(b"=").decode()

    scope = request.form.get("scope", "")
    denied_path = STATE_PATH.parent / "denied-oauth-scopes"
    if denied_path.exists():
        denied = denied_path.read_text().split()
        scope = " ".join(part for part in scope.split() if not any(text in part for text in denied))
    with LOG_PATH.open("a") as handle:
        handle.write(f"{time.strftime('%H:%M:%S')} oauth scope={scope}\n")
    access_token = f"{part({'alg': 'none', 'typ': 'JWT'})}.{part({'sub': 'offline-service', 'scope': scope})}."
    return jsonify({"access_token": access_token, "expires_in": 3600, "token_type": "Bearer"})


@app.route("/2015-03-31/functions/<name>/invocations", methods=["POST"])
def lambda_invoke(name: str) -> Response:
    global file_service_handler
    payload = json.loads(request.get_data() or b"{}")
    if name == "file-service":
        if file_service_handler is None:
            from services.file_service.fileService import handler

            file_service_handler = handler
        with lock:
            result = file_service_handler(payload, None)
        log_call("lambda", name, payload.get("method", ""), True)
    elif name in ("project-service", "user-service"):
        result = fake_java(name, payload)
    else:
        log_call("lambda", name, payload.get("method", ""), False)
        result = {}
    status = 202 if request.headers.get("X-Amz-Invocation-Type") == "Event" else 200
    return Response(json.dumps(result, default=str), status=status, content_type="application/json")


@app.route("/<service>", methods=["POST", "OPTIONS"])
def java_http(service: str) -> Response:
    if request.method == "OPTIONS":
        return Response(status=204)
    payload = request.get_json(force=True, silent=True) or {}
    return jsonify(fake_java(service, payload))


if __name__ == "__main__":
    app.run(port=int(os.environ["SHIM_PORT"]), threaded=True)
