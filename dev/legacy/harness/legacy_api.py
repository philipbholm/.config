import json
import os
import subprocess
import sys
import time
import urllib.error
import urllib.request

SHIM = f"http://localhost:{os.environ['SHIM_PORT']}"
PORTS = {
    "cde": os.environ["CDE_PORT"],
    "stats": os.environ["STATS_PORT"],
    "import": os.environ["ASYNC_IMPORT_PORT"],
    "java": os.environ["SHIM_PORT"],
}
IMPORT_PATHS = {
    "upsert": "upsert_entries",
    "columns": "add_more_columns",
    "entries": "add_more_entries",
    "full": "full",
}


def token(user="offline-user"):
    return json.load(urllib.request.urlopen(f"{SHIM}/token?username={user}"))["token"]


def call(service, body, user="offline-user", path="/sync_async"):
    request = urllib.request.Request(
        f"http://localhost:{PORTS[service]}{path}",
        json.dumps({**body, "accessTokenStr": token(user)}).encode(),
        {"Content-Type": "application/json"},
    )
    try:
        return json.load(urllib.request.urlopen(request))
    except urllib.error.HTTPError as error:
        return {"httpError": error.code, "body": error.read().decode()[:2000]}


def query(sql, database=None):
    command = ["psql", "-h", "localhost", "-U", "postgres", "-d", database or os.environ["LEGACY_DB"], "-At", "-c", sql]
    return subprocess.check_output(command).decode().strip()


def main_entry_table(project_id):
    name = query(
        "select metadatajson::jsonb->>'dbTableName' from datasettype "
        f"where datasettypeid = (select datasettypeid from dataset where datasetid = {int(project_id)})"
    )
    return f"datasettypedynamic_active_{name}"


def element(column, label, name=None, variable_type="string", **more):
    variable = {"variableLabel": label, "variableType": variable_type, **more}
    if name is not None:
        variable["variableName"] = name
    return {"column": column, "variable": variable}


def wait_for_transactions(transaction_ids, timeout=120):
    results = []
    for transaction_id in transaction_ids:
        deadline = time.time() + timeout
        while True:
            row = query(
                "select progress_percentage, is_successful, response_json "
                f"from async_transactions where transaction_id = {transaction_id}"
            )
            percentage, successful, response = row.split("|", 2)
            if percentage == "100" or time.time() > deadline:
                break
            time.sleep(0.5)
        try:
            response = json.loads(response)
        except ValueError:
            pass
        results.append(
            {
                "transactionId": transaction_id,
                "finished": percentage == "100",
                "successful": successful == "1",
                "response": response,
            }
        )
    return results


def upload(content, file_name="import.csv", project=9001, user="offline-user"):
    if isinstance(content, str):
        content = content.encode()
    created = call("import", {"projectId": project, "fileName": file_name}, user, "/api/v1/upload_url/")
    if "fileId" not in created:
        raise RuntimeError(created)
    put = urllib.request.Request(created["url"], content, {"Content-Type": "text/csv"}, method="PUT")
    urllib.request.urlopen(put)
    suggested = call(
        "import", {"projectId": project, "fileId": created["fileId"]}, user, "/api/v1/suggest_variable_types/"
    )
    wait_for_transactions([suggested["transactionId"]])
    return created["fileId"]


def run_import(kind, content, elements, file_name="import.csv", project=9001, user="offline-user", **extra):
    file_id = upload(content, file_name, project, user)
    body = {"projectId": project, "fileId": file_id, "elements": elements, "organizationId": -1, **extra}
    started = call("import", body, user, f"/api/v1/start_import/{IMPORT_PATHS[kind]}/")
    transaction_ids = started.get("transactionIds") or (
        [started["transactionId"]] if "transactionId" in started else []
    )
    if not transaction_ids:
        return {"startResponse": started}
    return wait_for_transactions(transaction_ids)


if __name__ == "__main__":
    path = sys.argv[3] if len(sys.argv) > 3 else "/sync_async"
    print(json.dumps(call(sys.argv[1], json.loads(sys.argv[2]), path=path), indent=2))
