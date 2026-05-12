import json
from pathlib import Path
from services.workspace import get_reports_path

def log_security_event(job_id: str, file: str, issue: str, fix_applied: str, explanation: str, status: str = "FIXED") -> None:
    """
    Stores security intervention details in JSON for the frontend to display.
    This creates structured output of security actions taken during ingestion/upload.
    """
    reports_dir = get_reports_path(job_id)
    reports_dir.mkdir(parents=True, exist_ok=True)
    report_file = reports_dir / "frontend_security_events.json"
    
    data = []
    if report_file.exists():
        try:
            data = json.loads(report_file.read_text(encoding="utf-8"))
        except Exception:
            pass
            
    data.append({
        "file": file,
        "issue": issue,
        "fix_applied": fix_applied,
        "explanation": explanation,
        "status": status
    })
    
    report_file.write_text(json.dumps(data, indent=2), encoding="utf-8")
