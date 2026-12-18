from ops_copilot.models import Decision, Report


def readable(report: Report, decision: Decision | None) -> str:
    lines = [
        "OPS COPILOT — SYNTHETIC INCIDENT REPORT",
        report.disclaimer,
        "",
        f"Incident: {report.title}",
        f"Service: {report.service}",
        f"Severity: {report.severity}",
        f"Investigation: {report.actual_mode.value}",
        f"Status: {report.status}",
        "",
        "Evidence",
    ]
    for e in report.evidence:
        lines.extend([f"{e.id} | {e.tool.value} | {e.summary}", *e.details])
    lines += ["", "Hypotheses"]
    lines += [f"{h.title}: {h.rationale} ({', '.join(h.evidence_ids)})" for h in report.hypotheses] or [
        "No corroborated hypothesis."
    ]
    lines += [
        "",
        "Proposed simulation",
        report.proposal.action,
        report.proposal.verification,
        report.proposal.safety_note,
        "",
        f"Review: {decision.outcome if decision else 'Pending'}",
        decision.message if decision else "No approval recorded.",
        "",
        "Tool trace",
    ]
    lines.extend(f"{e.stage}: {e.detail}" for e in report.events)
    return "\n".join(lines)
