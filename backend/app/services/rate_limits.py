"""Rate limits shared by invitations and connection requests."""
from uuid import UUID

from psycopg import Connection


def outbound_requests_today(conn: Connection, student_id: UUID) -> int:
    conn.execute(
        "SELECT pg_advisory_xact_lock(hashtext(%s)::bigint)",
        (str(student_id),),
    )
    row = conn.execute(
        """SELECT
             (SELECT count(*) FROM invitations
              WHERE sender_id = %s AND created_at > now() - interval '1 day')
             +
             (SELECT count(*) FROM connections
              WHERE requester_id = %s AND created_at > now() - interval '1 day') AS count""",
        (student_id, student_id),
    ).fetchone()
    return row["count"]
