import json
import uuid
from datetime import UTC, datetime

from app.consumer.events import parse_incident_status_changed


def test_parse_incident_status_changed() -> None:
    event_id = uuid.uuid4()
    incident_id = uuid.uuid4()
    actor = uuid.uuid4()
    body = json.dumps(
        {
            "event_id": str(event_id),
            "event_type": "incident.reported",
            "occurred_at": datetime.now(tz=UTC).isoformat(),
            "payload": {
                "incident_id": str(incident_id),
                "actor_identity_id": str(actor),
                "status": "reported",
            },
        }
    ).encode()
    evt = parse_incident_status_changed(body)
    assert evt.event_id == event_id
    assert evt.incident_id == incident_id
    assert evt.status == "reported"
