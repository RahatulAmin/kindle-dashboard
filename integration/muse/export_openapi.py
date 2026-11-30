"""Build the public connector contract served by the Worker."""

import json
from pathlib import Path


def obj(properties, required=(), **kwargs):
    return {"type": "object", "additionalProperties": False, "properties": properties,
            **({"required": list(required)} if required else {}), **kwargs}


def text(maximum, minimum=1):
    return {"type": "string", "minLength": minimum, "maxLength": maximum}


def number(minimum, maximum):
    return {"type": "integer", "minimum": minimum, "maximum": maximum}


def ref(name):
    return {"$ref": "#/components/schemas/" + name}


def response(description, schema, retry=False):
    value = {"description": description, "content": {"application/json": {"schema": schema}}}
    if retry:
        value["headers"] = {"Retry-After": {"schema": {"type": "integer"}, "description": "Wait this many seconds."}}
    return value


def build():
    boolean = {"type": "boolean"}
    day = {"type": "string", "format": "date"}
    stamp = {"type": "string", "format": "date-time"}
    identifier = number(1, 9007199254740991)
    nullable = lambda schema: {"anyOf": [schema, {"type": "null"}]}
    pair = {"dependentRequired": {"source": ["external_ref"], "external_ref": ["source"]}}
    lobby = {
        "completed": boolean, "due_from": day, "due_to": day, "source": text(80), "external_ref": text(160),
        "updated_since": stamp, "limit": {**number(1, 25), "default": 10},
        "offset": {**number(0, 10000), "default": 0},
    }
    entry = {
        "title": text(160), "description": text(4000, 0), "priority": {"enum": ["low", "normal", "high"]},
        "kindle_visible": boolean, "source": text(80), "external_ref": text(160), "expected_updated_at": stamp,
    }
    task = {**entry, "due_date": nullable(day), "position": number(0, 999999)}
    deadline = {**entry, "due_date": day, "archived": boolean, "due_time": nullable({
        "type": "string", "pattern": r"^([01]\d|2[0-3]):[0-5]\d(:[0-5]\d(\.\d{1,6})?)?$",
        "description": "Toronto local time, without a timezone.",
    })}
    version = {"id": identifier, "expected_updated_at": stamp}
    inputs = {
        "list_tasks": obj(lobby),
        "create_task": obj({**task, "completed": boolean}, **pair, anyOf=[
            {"required": ["source", "external_ref"]},
            {"required": ["title"], "not": {"required": ["expected_updated_at"]}},
        ]),
        "update_task": obj({**task, **version}, version, **pair, minProperties=3),
        "complete_task": obj(version, version),
        "reopen_task": obj(version, version),
        "list_deadlines": obj(lobby),
        "create_deadline": obj({**deadline, "completed": boolean}, **pair, anyOf=[
            {"required": ["source", "external_ref"]},
            {"required": ["title", "due_date"], "not": {"required": ["expected_updated_at"]}},
        ]),
        "update_deadline": obj({**deadline, **version, "completed": boolean}, version, **pair, minProperties=3),
        "read_briefing": obj({}),
        "publish_briefing": obj({
            "title": text(80), "lines": {"type": "array", "maxItems": 6, "items": text(100)},
        }, ("title", "lines")),
    }
    uuid = {"type": "string", "format": "uuid"}
    result = obj({
        "http_status": number(200, 599), "data": {},
        "error": {"enum": ["dashboard_conflict", "dashboard_rejected", "outcome_unknown",
                           "invalid_local_request", "retry_limit"]},
        "current_updated_at": stamp, "resource_id": identifier, "reconciled": boolean,
    }, ("http_status",), description=(
        "A success has data. List data contains items and next_offset. Briefing data is null or title, lines and updated_at. "
        "A failure has an error and can include the current record version and ID."
    ))
    errors = {
        "400": response("Invalid JSON, query or idempotency key.", ref("Error")),
        "401": response("Muse connector Bearer credential required.", ref("Error")),
        "404": response("Job does not exist.", ref("Error")),
        "409": response("Idempotency key already used with a different request.", ref("Error")),
        "410": response("Job or result expired.", ref("Error")),
        "413": response("Request exceeds 16 KiB.", ref("Error")),
        "415": response("JSON request required.", ref("Error")),
        "422": response("Unsupported operation or invalid input.", ref("Error")),
        "429": response("Rate or queue limit reached.", ref("Error"), retry=True),
        "503": response("Relay temporarily unavailable.", ref("Error"), retry=True),
    }
    return {
        "openapi": "3.1.0",
        "info": {
            "title": "Kindle Dashboard for Meta Muse",
            "version": "0.4.0",
            "description": "Submit authorized dashboard operations to a queue and poll their results. NAS access is outbound only.",
        },
        "servers": [{"url": "https://{worker}.{account}.workers.dev", "variables": {
            "worker": {"default": "kindle-muse-relay"}, "account": {"default": "your-subdomain"},
        }}],
        "security": [{"MuseBearer": []}],
        "paths": {
            "/v1/jobs": {"post": {
                "operationId": "submitDashboardJob",
                "description": "Queue one requested operation. Reuse the key and identical JSON when retrying the same intent.",
                "parameters": [{
                    "name": "Idempotency-Key", "in": "header", "required": True,
                    "schema": {"type": "string", "pattern": "^[A-Za-z0-9._~-]{8,128}$"},
                    "description": "Unique opaque key per user intent. Reuse only for retries.",
                }],
                "requestBody": {"required": True, "content": {"application/json": {
                    "schema": {"oneOf": [obj({"operation": {"const": key}, "input": ref(key)}, ("operation", "input"))
                                         for key in inputs]},
                    "example": {"operation": "list_tasks", "input": {"completed": False, "limit": 10}},
                }}},
                "responses": {
                    "200": response("The request was previously queued.", ref("Job"), retry=True),
                    "202": response("Queued for execution. Poll using job_id.", ref("Job"), retry=True),
                    **{key: errors[key] for key in ("400", "401", "409", "410", "413", "415", "422", "429", "503")},
                },
            }},
            "/v1/jobs/{job_id}": {"get": {
                "operationId": "getDashboardJob",
                "description": "Poll while queued or running. A successful HTTP response can still contain a failed job.",
                "parameters": [{"name": "job_id", "in": "path", "required": True, "schema": uuid}],
                "responses": {"200": response("Current status and any available result.", ref("Job"), retry=True),
                              **{key: errors[key] for key in ("400", "401", "404", "410", "429", "503")}},
            }},
        },
        "components": {
            "securitySchemes": {"MuseBearer": {"type": "http", "scheme": "bearer", "bearerFormat": "Opaque"}},
            "schemas": {
                **inputs,
                "Job": obj({"job_id": uuid, "operation": {"enum": list(inputs)},
                            "status": {"enum": ["queued", "running", "succeeded", "failed"]},
                            "result": ref("Result")}, ("job_id", "operation", "status")),
                "Result": result,
                "Error": obj({"error": {"type": "string"}, "job_id": uuid}, ("error",)),
            },
        },
    }


if __name__ == "__main__":
    (Path(__file__).parent / "worker" / "openapi.json").write_text(json.dumps(build(), indent=2) + "\n")
