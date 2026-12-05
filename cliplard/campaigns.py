"""Independent campaign preferences. No workers or publication side effects."""
from dataclasses import asdict, dataclass, replace
import sqlite3
from uuid import uuid4

MODES = ("manual", "semi_automatic", "autonomous")
_FIELDS = ("id", "name", "topic", "automation_mode", "paused",
           "daily_post_limit", "discovery_interval_minutes")
_COLUMNS = ", ".join(_FIELDS)


@dataclass(frozen=True)
class Campaign:
    id: str
    name: str
    topic: str = ""
    automation_mode: str = "manual"
    paused: bool = True
    daily_post_limit: int = 1
    discovery_interval_minutes: int = 60

    def __post_init__(self):
        if not isinstance(self.name, str) or not self.name.strip() or len(self.name) > 100:
            raise ValueError("Invalid campaign name")
        if not isinstance(self.topic, str) or len(self.topic) > 500:
            raise ValueError("Invalid campaign topic")
        if self.automation_mode not in MODES or type(self.paused) is not bool:
            raise ValueError("Invalid campaign state")
        if type(self.daily_post_limit) is not int or not 1 <= self.daily_post_limit <= 20:
            raise ValueError("Invalid daily post limit")
        if type(self.discovery_interval_minutes) is not int or not 5 <= self.discovery_interval_minutes <= 1440:
            raise ValueError("Invalid discovery interval")

    def to_dict(self) -> dict:
        return asdict(self)


def _from_row(row: tuple) -> Campaign:
    return Campaign(*row[:4], bool(row[4]), *row[5:])


def list_campaigns(conn: sqlite3.Connection) -> list[Campaign]:
    return [_from_row(row) for row in conn.execute(
        f"SELECT {_COLUMNS} FROM campaigns ORDER BY name, id"
    )]


def get_campaign(conn: sqlite3.Connection, campaign_id: str) -> Campaign:
    row = conn.execute(f"SELECT {_COLUMNS} FROM campaigns WHERE id = ?", (campaign_id,)).fetchone()
    if row is None:
        raise ValueError("Unknown campaign")
    return _from_row(row)


def create_campaign(conn: sqlite3.Connection, name: str, topic: str = "") -> Campaign:
    campaign = Campaign(uuid4().hex, name, topic)
    conn.execute(f"INSERT INTO campaigns ({_COLUMNS}) VALUES (?, ?, ?, ?, ?, ?, ?)",
                 tuple(campaign.to_dict().values()))
    return campaign


def update_campaign(conn: sqlite3.Connection, campaign_id: str, **changes) -> Campaign:
    allowed = {"name", "topic", "automation_mode", "daily_post_limit", "discovery_interval_minutes"}
    if not changes or not changes.keys() <= allowed:
        raise ValueError("Unsupported campaign changes")
    # An automation mode change requires a separate explicit resume.
    if "automation_mode" in changes:
        changes["paused"] = True
    updated = replace(get_campaign(conn, campaign_id), **changes)
    conn.execute("""UPDATE campaigns SET name=?, topic=?, automation_mode=?, paused=?,
        daily_post_limit=?, discovery_interval_minutes=? WHERE id=?""",
        (updated.name, updated.topic, updated.automation_mode, updated.paused,
         updated.daily_post_limit, updated.discovery_interval_minutes, updated.id))
    return updated


def set_paused(conn: sqlite3.Connection, campaign_id: str, paused: bool) -> Campaign:
    if type(paused) is not bool:
        raise ValueError("Invalid pause state")
    updated = replace(get_campaign(conn, campaign_id), paused=paused)
    conn.execute("UPDATE campaigns SET paused=? WHERE id=?", (paused, campaign_id))
    return updated


def duplicate_campaign(conn: sqlite3.Connection, campaign_id: str, name: str) -> Campaign:
    original = get_campaign(conn, campaign_id)
    copy = create_campaign(conn, name, original.topic)
    # Copies are always manual and paused, and carry no account authorizations.
    return update_campaign(conn, copy.id,
                           daily_post_limit=original.daily_post_limit,
                           discovery_interval_minutes=original.discovery_interval_minutes)
