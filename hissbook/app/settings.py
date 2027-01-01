"""Add-on configuration, read from the Supervisor options file and the environment."""

from __future__ import annotations

from functools import lru_cache
from pathlib import Path
from typing import Literal

from pydantic import Field
from pydantic_settings import (
    BaseSettings,
    JsonConfigSettingsSource,
    PydanticBaseSettingsSource,
    SettingsConfigDict,
)

OPTIONS_FILE = Path("/data/options.json")

# How the panel looks. The options set these for everyone; a keeper can pick
# their own on the Look page, see app/look.py.
Theme = Literal["auto", "light", "dark"]
Palette = Literal["terarium", "velin", "jarvis"]
Density = Literal["comfortable", "compact"]


class Settings(BaseSettings):
    """Runtime configuration.

    Values come from the Supervisor options file, overridden by environment
    variables prefixed with ``HERPKEEPER_``. The prefix keeps the add-on from
    picking up unrelated variables such as ``LANGUAGE``, which gettext defines.
    """

    model_config = SettingsConfigDict(
        env_prefix="HERPKEEPER_",
        json_file=OPTIONS_FILE,
        json_file_encoding="utf-8",
        extra="ignore",
    )

    language: Literal["auto", "cs", "en"] = "auto"
    # auto follows whatever the phone or the desktop is set to, which is what
    # Home Assistant's own theme follows too.
    theme: Theme = "auto"
    # Terárium is the warm palette with Space Grotesk headings, Velín the
    # cooler, darker one with Sora, Jarvis the dark cyan of the household's
    # Home Assistant dashboards (always dark); compact sets a little smaller type.
    palette: Palette = "terarium"
    density: Density = "comfortable"
    timezone: str = ""
    currency: str = Field(default="EUR", pattern=r"^[A-Z]{3}$")
    # The name printed as the breeder on a certificate of origin. Empty prints
    # none rather than a guess from a Home Assistant user name.
    breeder_name: str = Field(default="", max_length=128)
    database_path: Path = Path("/data/herpkeeper.db")
    # Only the Supervisor's own share is mapped into the add-on, so these
    # default to a folder inside it. A NAS added as network storage appears
    # under it as /share/<name>, and pointing these there is a change of one
    # option rather than a default that fails on a fresh install.
    media_path: Path = Path("/share/hissbook/media")
    backup_path: Path = Path("/share/hissbook/backup")
    # The housing description is small and belongs where a keeper can drop a
    # file, which is not necessarily where the photos are kept.
    housing_file: Path = Path("/share/hissbook/housing.yaml")
    backup_keep_days: int = Field(default=14, ge=1, le=365)
    # A folder of backups, or one database file, that a fresh install starts
    # from on its first start (`app.adopt`). Empty looks only in the usual places.
    restore_from: str = ""
    # Off in tests and in a throwaway container: a background task that wakes
    # in the small hours has no business in a test run.
    scheduled_backup: bool = True
    notify_service: str = ""
    # When the worked-out reminders go out, in the add-on's time zone. Nobody
    # wants to hear at midnight that a python is due to be fed today.
    notify_time: str = Field(default="08:00", pattern=r"^([01]\d|2[0-3]):[0-5]\d$")
    # How long an animal may go unweighed before it is a reminder; 0 = never.
    weigh_every_days: int = Field(default=30, ge=0, le=365)
    # Reading Home Assistant. Inside the add-on both are empty and the
    # Supervisor's own address and token are used; they exist for development
    # against a Home Assistant somewhere else.
    # Hear tags scanned by the companion app and answer on the phone.
    tag_scans: bool = True
    # Take records and questions from Home Assistant's scripts (`app.assist`).
    ha_requests: bool = True
    ha_url: str = ""
    ha_token: str = ""
    cricket_max_age_days: int = Field(default=14, ge=1, le=90)
    # The keeper's rule for the size of a prey item: this share of the
    # animal's last weighing, in per cent. The feed plan picks the size whose
    # typical weight is nearest to it.
    prey_percent: int = Field(default=10, ge=1, le=50)
    # Whether the add-on tells Home Assistant what the collection needs, as
    # entities: through MQTT discovery with a broker, the REST API without.
    ha_entities: bool = True
    # Where the way back to Home Assistant leads: a path of the Home Assistant
    # frontend such as /jarvis-mobil. Empty is "/", which Home Assistant itself
    # turns into the default dashboard of whoever is signed in, so every
    # household member lands on their own.
    # A path on Home Assistant's own origin and nothing else: "//host" would be
    # another site, so the first segment must start with a letter, digit or dash.
    dashboard_path: str = Field(
        default="", pattern=r"^(/([A-Za-z0-9_-][A-Za-z0-9_./-]*)?)?$", max_length=128
    )

    dev_mode: bool = False
    log_level: str = "INFO"
    log_format: Literal["text", "json"] = "text"
    ingress_client_ip: str = "172.30.32.2"

    @classmethod
    def settings_customise_sources(
        cls,
        settings_cls: type[BaseSettings],
        init_settings: PydanticBaseSettingsSource,
        env_settings: PydanticBaseSettingsSource,
        dotenv_settings: PydanticBaseSettingsSource,
        file_secret_settings: PydanticBaseSettingsSource,
    ) -> tuple[PydanticBaseSettingsSource, ...]:
        """Let the environment override the Supervisor options file."""
        return (
            init_settings,
            env_settings,
            JsonConfigSettingsSource(settings_cls),
            file_secret_settings,
        )


@lru_cache(maxsize=1)
def get_settings() -> Settings:
    """Return the configuration, parsed once per process."""
    return Settings()
