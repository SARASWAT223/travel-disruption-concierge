from __future__ import annotations

import json
from datetime import datetime

from sqlalchemy.orm import Session

from app.models import MetricEvent, Notification
from app.services.events import event_bus


async def notify_member(
    db: Session,
    member_id: str,
    title: str,
    body: str,
    case_id: str | None = None,
    channels: list[str] | None = None,
) -> list[Notification]:
    channels = channels or ["app", "email", "sms"]
    created: list[Notification] = []
    for channel in channels:
        n = Notification(
            case_id=case_id,
            member_id=member_id,
            channel=channel,
            title=title,
            body=body,
        )
        db.add(n)
        created.append(n)
    db.commit()
    for n in created:
        db.refresh(n)
        await event_bus.publish(
            member_id,
            "notify.sent",
            {
                "id": n.id,
                "channel": n.channel,
                "title": n.title,
                "body": n.body,
                "case_id": case_id,
            },
        )
    return created


def record_metric(
    db: Session,
    name: str,
    value: float,
    labels: dict | None = None,
) -> MetricEvent:
    m = MetricEvent(name=name, value=value, labels_json=json.dumps(labels or {}))
    db.add(m)
    db.commit()
    return m
