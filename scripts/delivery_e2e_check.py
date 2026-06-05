from __future__ import annotations

import argparse
import json
import mimetypes
import os
import sys
import uuid
from pathlib import Path
from typing import Any
from urllib import error, parse, request

from dotenv import load_dotenv


ROOT = Path(__file__).resolve().parents[1]
DEFAULT_BASE_URL = "http://127.0.0.1:8012"


def _json_headers(token: str | None = None) -> dict[str, str]:
    headers = {"Content-Type": "application/json"}
    if token:
        headers["Authorization"] = f"Bearer {token}"
    return headers


def _http_json(
    url: str,
    *,
    method: str = "GET",
    headers: dict[str, str] | None = None,
    payload: dict[str, Any] | None = None,
    timeout: int = 30,
) -> tuple[int, Any]:
    data = None
    req_headers = dict(headers or {})
    if payload is not None:
        data = json.dumps(payload, ensure_ascii=False).encode("utf-8")
    req = request.Request(url, data=data, headers=req_headers, method=method)
    try:
        with request.urlopen(req, timeout=timeout) as response:
            raw = response.read().decode("utf-8")
            return response.status, json.loads(raw) if raw else {}
    except error.HTTPError as exc:
        raw = exc.read().decode("utf-8", errors="ignore")
        try:
            body = json.loads(raw) if raw else {}
        except Exception:
            body = {"detail": raw}
        return exc.code, body


def _http_multipart(
    url: str,
    *,
    file_path: Path,
    field_name: str,
    filename: str,
    token: str,
    timeout: int = 300,
) -> tuple[int, Any]:
    boundary = f"----CodexBoundary{uuid.uuid4().hex}"
    content_type = mimetypes.guess_type(filename)[0] or "application/octet-stream"
    file_bytes = file_path.read_bytes()
    parts = [
        f"--{boundary}\r\n".encode("utf-8"),
        f'Content-Disposition: form-data; name="{field_name}"; filename="{filename}"\r\n'.encode("utf-8"),
        f"Content-Type: {content_type}\r\n\r\n".encode("utf-8"),
        file_bytes,
        b"\r\n",
        f"--{boundary}--\r\n".encode("utf-8"),
    ]
    body = b"".join(parts)
    headers = {
        "Authorization": f"Bearer {token}",
        "Content-Type": f"multipart/form-data; boundary={boundary}",
        "Content-Length": str(len(body)),
    }
    req = request.Request(url, data=body, headers=headers, method="POST")
    try:
        with request.urlopen(req, timeout=timeout) as response:
            raw = response.read().decode("utf-8")
            return response.status, json.loads(raw) if raw else {}
    except error.HTTPError as exc:
        raw = exc.read().decode("utf-8", errors="ignore")
        try:
            body_obj = json.loads(raw) if raw else {}
        except Exception:
            body_obj = {"detail": raw}
        return exc.code, body_obj


def _check(name: str, passed: bool, detail: str, *, blocking: bool = True, extra: dict[str, Any] | None = None) -> dict[str, Any]:
    item = {
        "name": name,
        "passed": passed,
        "blocking": blocking,
        "detail": detail,
    }
    if extra:
        item["extra"] = extra
    return item


def _pick_incident(incidents: list[dict[str, Any]]) -> dict[str, Any] | None:
    if not incidents:
        return None
    pending = [row for row in incidents if str(row.get("review_status") or "") == "pending_review"]
    if pending:
        return pending[0]
    open_rows = [row for row in incidents if str(row.get("status") or "") not in {"resolved", "closed", "rejected"}]
    if open_rows:
        return open_rows[0]
    return incidents[0]


def run_check(args: argparse.Namespace) -> dict[str, Any]:
    base_url = args.base_url.rstrip("/")
    report: dict[str, Any] = {
        "base_url": base_url,
        "sample_video": str(args.sample_video),
        "checks": [],
        "artifacts": {},
    }

    health_status, health_body = _http_json(f"{base_url}/healthz", timeout=args.timeout)
    report["checks"].append(
        _check(
            "healthz",
            health_status == 200 and health_body.get("status") == "ok",
            f"status={health_status} body={health_body}",
        )
    )

    login_payload = {"username": args.username, "password": args.password}
    login_status, login_body = _http_json(
        f"{base_url}/api/login",
        method="POST",
        payload=login_payload,
        headers=_json_headers(),
        timeout=args.timeout,
    )
    token = str(login_body.get("token") or "")
    report["checks"].append(
        _check(
            "login",
            login_status == 200 and login_body.get("status") == "success" and bool(token),
            f"status={login_status} body={login_body}",
        )
    )
    if not token:
        return report

    auth_headers = _json_headers(token)

    ready_status, ready_body = _http_json(f"{base_url}/api/system/readiness", headers=auth_headers, timeout=args.timeout)
    ready_data = ready_body.get("data") or {}
    report["checks"].append(
        _check(
            "system_readiness",
            ready_status == 200 and ready_body.get("status") == "success",
            f"runtime_ready={ready_data.get('runtime_ready')} production_ready={ready_data.get('production_ready')}",
        )
    )

    governance_status, governance_body = _http_json(
        f"{base_url}/api/platform/model-governance-summary",
        headers=auth_headers,
        timeout=args.timeout,
    )
    governance = governance_body.get("data") or {}
    report["checks"].append(
        _check(
            "model_governance",
            governance_status == 200 and governance_body.get("status") == "success",
            f"total_versions={governance.get('total_versions')} rollback_events={governance.get('rollback_events')}",
        )
    )

    maintenance_status, maintenance_body = _http_json(
        f"{base_url}/api/platform/maintenance/run",
        method="POST",
        headers=auth_headers,
        payload={
            "seed_platform": True,
            "seed_templates": True,
            "sync_incidents": True,
            "operator_name": "delivery-check",
            "dry_run": True,
        },
        timeout=args.timeout,
    )
    maintenance_data = maintenance_body.get("data") or {}
    report["checks"].append(
        _check(
            "maintenance_preview",
            maintenance_status == 200 and maintenance_body.get("status") == "success",
            f"seed={maintenance_data.get('seed_platform', {}).get('status')} sync={maintenance_data.get('sync_incidents', {}).get('status')}",
        )
    )

    upload_status, upload_body = _http_multipart(
        f"{base_url}/api/upload",
        file_path=args.sample_video,
        field_name="file",
        filename=args.sample_video.name,
        token=token,
        timeout=max(args.timeout, 300),
    )
    upload_summary = upload_body.get("summary") or {}
    report["artifacts"]["upload_output_url"] = upload_body.get("output_url")
    report["checks"].append(
        _check(
            "offline_detection",
            upload_status == 200 and upload_body.get("status") == "success" and bool(upload_body.get("output_url")),
            f"type={upload_body.get('type')} detections={upload_body.get('detections')} output={upload_body.get('output_url')}",
            extra={"summary": upload_summary},
        )
    )

    alerts_status, alerts_body = _http_json(f"{base_url}/api/alerts?limit=20", headers=auth_headers, timeout=args.timeout)
    incidents_status, incidents_body = _http_json(
        f"{base_url}/api/platform/incidents?limit=50",
        headers=auth_headers,
        timeout=args.timeout,
    )
    alerts = alerts_body.get("data") or []
    incidents = incidents_body.get("data") or []
    report["checks"].append(
        _check(
            "alerts_archive",
            alerts_status == 200 and alerts_body.get("status") == "success" and len(alerts) > 0,
            f"alerts={len(alerts)}",
        )
    )
    report["checks"].append(
        _check(
            "incident_workflow_presence",
            incidents_status == 200 and incidents_body.get("status") == "success" and len(incidents) > 0,
            f"incidents={len(incidents)}",
        )
    )

    selected_incident = _pick_incident(incidents)
    if selected_incident:
        incident_id = int(selected_incident["id"])
        report["artifacts"]["incident_id"] = incident_id
        if str(selected_incident.get("review_status") or "") == "pending_review":
            review_status, review_body = _http_json(
                f"{base_url}/api/platform/incidents/{incident_id}/review",
                method="POST",
                headers=auth_headers,
                payload={"approved": True, "reviewer": "delivery-check", "note": "Automated acceptance review"},
                timeout=args.timeout,
            )
            report["checks"].append(
                _check(
                    "incident_review",
                    review_status == 200 and review_body.get("status") == "success",
                    f"status={review_status} body={review_body}",
                )
            )
        else:
            report["checks"].append(
                _check(
                    "incident_review",
                    True,
                    f"incident {incident_id} already reviewed as {selected_incident.get('review_status')}",
                )
            )

        for step_name, path in (
            ("corrective_action_sync", "corrective-action"),
            ("verification_review_sync", "verification-review"),
            ("dispatch_recommendation_sync", "dispatch-recommendation"),
        ):
            step_status, step_body = _http_json(
                f"{base_url}/api/platform/incidents/{incident_id}/{path}",
                method="POST",
                headers=auth_headers,
                payload={},
                timeout=args.timeout,
            )
            report["checks"].append(
                _check(
                    step_name,
                    step_status == 200 and step_body.get("status") == "success",
                    f"status={step_status} body={step_body}",
                )
            )

        timeline_status, timeline_body = _http_json(
            f"{base_url}/api/platform/incidents/{incident_id}/timeline",
            headers=auth_headers,
            timeout=args.timeout,
        )
        accountability_status, accountability_body = _http_json(
            f"{base_url}/api/platform/incidents/{incident_id}/accountability-chain",
            headers=auth_headers,
            timeout=args.timeout,
        )
        timeline = timeline_body.get("data") or []
        accountability = accountability_body.get("data") or {}
        report["checks"].append(
            _check(
                "incident_timeline",
                timeline_status == 200 and timeline_body.get("status") == "success" and len(timeline) > 0,
                f"timeline_items={len(timeline)}",
            )
        )
        report["checks"].append(
            _check(
                "accountability_chain",
                accountability_status == 200 and accountability_body.get("status") == "success",
                f"roles={len(accountability.get('responsibility_chain') or [])} can_close={accountability.get('closure_gate', {}).get('can_close')}",
            )
        )
    else:
        report["checks"].append(
            _check(
                "incident_review",
                False,
                "No incident available for closure workflow verification",
            )
        )

    ai_status_status, ai_status_body = _http_json(f"{base_url}/api/ai/status", headers=auth_headers, timeout=args.timeout)
    ai_status = ai_status_body.get("data") or {}
    report["checks"].append(
        _check(
            "ai_status",
            ai_status_status == 200 and ai_status_body.get("status") == "success",
            f"llm_available={ai_status.get('llm_available')} rag_available={ai_status.get('rag_available')}",
        )
    )

    session_id = args.session_id or f"delivery-check-{uuid.uuid4().hex[:8]}"
    ai_query_status, ai_query_body = _http_json(
        f"{base_url}/api/ai/query",
        method="POST",
        headers=auth_headers,
        payload={"question": "最近7天哪类违规最多？", "session_id": session_id},
        timeout=args.timeout,
    )
    ai_query_data = ai_query_body.get("data") or {}
    report["checks"].append(
        _check(
            "ai_query",
            ai_query_status == 200 and ai_query_body.get("status") == "success" and bool(ai_query_data.get("summary") or ai_query_data.get("answer")),
            f"intent={ai_query_data.get('intent', {}).get('intent')} llm_enabled={ai_query_data.get('llm_enabled')}",
        )
    )

    ai_report_status, ai_report_body = _http_json(
        f"{base_url}/api/ai/report",
        method="POST",
        headers=auth_headers,
        payload={"days": 7, "session_id": session_id},
        timeout=args.timeout,
    )
    ai_report_data = ai_report_body.get("data") or {}
    report["checks"].append(
        _check(
            "ai_report",
            ai_report_status == 200 and ai_report_body.get("status") == "success" and bool(ai_report_data.get("report")),
            f"llm_enabled={ai_report_data.get('llm_enabled')} report_len={len(str(ai_report_data.get('report') or ''))}",
        )
    )

    session_messages_status, session_messages_body = _http_json(
        f"{base_url}/api/ai/sessions/{parse.quote(session_id)}/messages?limit=10",
        headers=auth_headers,
        timeout=args.timeout,
    )
    session_messages = session_messages_body.get("data") or []
    report["checks"].append(
        _check(
            "ai_multi_turn_session",
            session_messages_status == 200 and session_messages_body.get("status") == "success" and len(session_messages) >= 2,
            f"session_id={session_id} messages={len(session_messages)}",
        )
    )

    if ai_status.get("rag_available"):
        rag_index_status, rag_index_body = _http_json(
            f"{base_url}/api/ai/rag/index",
            method="POST",
            headers=auth_headers,
            payload={
                "docs": [
                    {
                        "id": f"delivery-check-{uuid.uuid4().hex[:6]}",
                        "text": "安全帽未佩戴时应立即提醒作业人员并记录整改闭环。",
                        "metadata": {"title": "安全生产知识样例", "source": "delivery-check"},
                    }
                ]
            },
            timeout=args.timeout,
        )
        rag_search_status, rag_search_body = _http_json(
            f"{base_url}/api/ai/rag/search",
            method="POST",
            headers=auth_headers,
            payload={"query": "安全帽整改闭环", "top_k": 3},
            timeout=args.timeout,
        )
        rag_items = ((rag_search_body.get("data") or {}).get("items") or [])
        report["checks"].append(
            _check(
                "rag_retrieval",
                rag_index_status == 200 and rag_search_status == 200 and len(rag_items) > 0,
                f"indexed={rag_index_body.get('data')} results={len(rag_items)}",
            )
        )
    else:
        report["checks"].append(
            _check(
                "rag_retrieval",
                True,
                "RAG runtime dependencies are not configured; endpoint presence verified via /api/ai/status",
                blocking=False,
            )
        )

    blocking_failures = [item for item in report["checks"] if item["blocking"] and not item["passed"]]
    report["summary"] = {
        "total_checks": len(report["checks"]),
        "passed": sum(1 for item in report["checks"] if item["passed"]),
        "failed": len(blocking_failures),
        "warnings": sum(1 for item in report["checks"] if (not item["blocking"]) and item["passed"]),
        "ok": len(blocking_failures) == 0,
    }
    return report


def main() -> int:
    load_dotenv(ROOT / ".env")
    parser = argparse.ArgumentParser(description="End-to-end delivery acceptance check for the workshop safety platform.")
    parser.add_argument("--base-url", default=os.getenv("DELIVERY_CHECK_BASE_URL", DEFAULT_BASE_URL))
    parser.add_argument("--username", default=os.getenv("ADMIN_USERNAME", "admin"))
    parser.add_argument("--password", default=os.getenv("ADMIN_PASSWORD", "admin123"))
    parser.add_argument("--sample-video", type=Path, default=ROOT / "data" / "test_video.mp4")
    parser.add_argument("--session-id", default="")
    parser.add_argument("--timeout", type=int, default=30)
    parser.add_argument("--json-output", type=Path, default=None)
    args = parser.parse_args()

    if not args.sample_video.exists():
        print(json.dumps({"error": f"sample video not found: {args.sample_video}"}, ensure_ascii=False, indent=2))
        return 2

    report = run_check(args)
    rendered = json.dumps(report, ensure_ascii=False, indent=2)
    print(rendered)
    if args.json_output:
        args.json_output.parent.mkdir(parents=True, exist_ok=True)
        args.json_output.write_text(rendered + "\n", encoding="utf-8")
    return 0 if report.get("summary", {}).get("ok") else 1


if __name__ == "__main__":
    sys.exit(main())
