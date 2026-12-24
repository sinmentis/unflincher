"""Builds the snapshot-less jobs that v0.1 wrote. No production path creates these any more, but a
database can still hold one, and a running one is the simplest way to occupy the single-job slot."""


def start_legacy_regen_job(conn, prompt_version_id, entry_ids, *, report=True) -> int:
    job_id = conn.execute(
        "INSERT INTO regen_job (prompt_version_id, status, started_at) "
        "VALUES (?, 'running', datetime('now'))",
        (prompt_version_id,),
    ).lastrowid
    targets = [("entry_commentary", entry_id) for entry_id in entry_ids]
    if report:
        targets.append(("aggregate_report", None))
    conn.executemany(
        "INSERT INTO regen_job_item (job_id, target_type, entry_id) VALUES (?, ?, ?)",
        [(job_id, *target) for target in targets],
    )
    return job_id
