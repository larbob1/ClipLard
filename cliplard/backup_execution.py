"""Explicit, non-overwriting snapshot execution after a matching advisory preflight."""
import hmac
import re

from .backup import DB_NAME, backup_database, restore_database
from .backup_preview import _path, _destination, preview, manifest_from_connection


def execute(source,destination,*,mode,preview_sha256,confirmed=False,trusted_source=False):
    if (confirmed is not True or type(trusted_source) is not bool
            or mode not in ("backup","restore")
            or not isinstance(preview_sha256,str) or not re.fullmatch(r"[0-9a-f]{64}",preview_sha256)
            or (mode=="restore" and not trusted_source)):
        raise ValueError("Explicit matching preview and confirmation required")
    current=preview(source,destination,mode=mode)
    if not hmac.compare_digest(preview_sha256,current["preview_sha256"]):
        raise ValueError("Snapshot preview changed; refresh before executing")
    if not current["execution_eligible"]:
        raise ValueError("Snapshot requires sufficient space, stopped workers and safe restore state")
    # Canonicalize again; existing exclusive creation remains authoritative.
    canonical_source=_path(source).resolve(strict=True)
    canonical_destination=_destination(destination,mode)/_path(destination).name
    # The copy must match the reviewed aggregate manifest. A matching token or
    # counts do not authenticate file contents or exclude a hostile path race.
    def verify(conn):
        if manifest_from_connection(conn)!=current["manifest"]:
            raise ValueError("Copied snapshot differs from preview; refresh")
    if mode=="backup":
        if canonical_source.name!=DB_NAME:
            raise ValueError("Expected current application database")
        audit=backup_database(canonical_source.parent,canonical_destination,validate_copy=verify)
    else:
        audit=restore_database(canonical_source,canonical_destination,validate_copy=verify)
    return {"schema_version":1,"mode":mode,"created":True,"observation_audit":audit,
            "database_only":True,"destination_overwritten":False,
            "activation_performed":False,"source_trust_verified":False,
            "preview_sha256":preview_sha256,"publishing_enabled":False}


def backup_confirmed(data_dir,destination,*,preview_sha256,confirmed=False):
    return execute(data_dir.expanduser()/DB_NAME,destination,mode="backup",
                   preview_sha256=preview_sha256,confirmed=confirmed)


def restore_confirmed(backup_file,new_data_dir,*,preview_sha256,confirmed=False,trusted_source=False):
    return execute(backup_file,new_data_dir,mode="restore",preview_sha256=preview_sha256,
                   confirmed=confirmed,trusted_source=trusted_source)
