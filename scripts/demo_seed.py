from __future__ import annotations

import argparse
import asyncio
import csv
import hashlib
import html
import json
import os
import random
import re
import secrets
import subprocess
import sys
import uuid
from datetime import date, datetime, time, timedelta, timezone
from html.parser import HTMLParser
from pathlib import Path
from typing import Any
from urllib.parse import quote, urlsplit

import asyncpg
import httpx
from dotenv import dotenv_values


ROOT = Path(__file__).resolve().parents[1]
DATASET_ID = "liv-demo-data-v1"
EXPECTED_PROJECT_REF = "oybvsyvsyxpwjvlrdypl"
MANIFEST_PATH = ROOT / "SteeringFiles" / "demo_dataset_manifest.json"
DEFAULT_ASSETS_DIR = Path.home() / "Documents" / "LIV-demo-images"
DEFAULT_CREDENTIALS_PATH = Path.home() / "Documents" / "LIV-demo-account-credentials.csv"
MAX_IMAGE_BYTES = 512 * 1024
MINIMUM_FREE_STORAGE_BUDGET = 900 * 1024 * 1024
ASSET_TARGET_COUNT = 1212
OPENVERSE_API_URL = "https://api.openverse.org/v1/images/"
OPENVERSE_DAILY_REQUEST_LIMIT = 900
OPENVERSE_REQUEST_INTERVAL_SECONDS = 1.0
ASSET_SEARCHES = (
    "bedroom interior",
    "dormitory bedroom",
    "hostel room",
    "apartment bedroom",
    "room interior bed",
    "residential building India",
    "apartment exterior",
    "house interior living room",
    "hostel building India",
    "modern kitchen interior",
    "student accommodation room",
)

CITIES = (
    {
        "name": "Hyderabad",
        "state": "Telangana",
        "lat": 17.3850,
        "lon": 78.4867,
        "pin": "500",
        "areas": ("Gachibowli", "Madhapur", "Kondapur", "Kukatpally", "HITEC City"),
    },
    {
        "name": "Bengaluru",
        "state": "Karnataka",
        "lat": 12.9716,
        "lon": 77.5946,
        "pin": "560",
        "areas": ("Indiranagar", "Whitefield", "Koramangala", "Marathahalli", "Electronic City"),
    },
    {
        "name": "Chennai",
        "state": "Tamil Nadu",
        "lat": 13.0827,
        "lon": 80.2707,
        "pin": "600",
        "areas": ("T. Nagar", "Velachery", "OMR", "Anna Nagar", "Adyar"),
    },
)

TENANT_NAMES = (
    "Aarav Mehta", "Ananya Rao", "Dev Patel", "Ira Nair", "Kabir Shah",
    "Kiara Menon", "Mihir Joshi", "Nisha Reddy", "Rohan Iyer", "Sana Khan",
    "Tara Kapoor", "Vikram Das", "Aditi Bose", "Arjun Kulkarni", "Diya Sen",
    "Ishaan Verma", "Kavya Pillai", "Neel Chawla", "Pooja Bhat", "Reyansh Ghosh",
    "Samar Jain", "Tanya Sood", "Uma Krishnan", "Varun Malhotra", "Zoya Fernandes",
)
OWNER_NAMES = (
    "Meera Anand", "Rahul Desai", "Sanjay Rao", "Leela Nambiar", "Karan Bedi",
    "Nandita Shah", "Prakash Menon", "Ritu Kapoor", "Arvind Iyer", "Shreya Reddy",
    "Vivek Sethi", "Anjali Bose", "Manoj Kulkarni", "Deepa Nair", "Harish Das",
    "Neha Pillai", "Sameer Khan", "Divya Chawla", "Ajay Bhat", "Maya Fernandes",
)
ADMIN_NAMES = ("LIV Demo Administrator One", "LIV Demo Administrator Two")


class PlainTextParser(HTMLParser):
    def __init__(self) -> None:
        super().__init__(convert_charrefs=True)
        self.parts: list[str] = []
        self.hidden_depth = 0

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        if tag.lower() in {"script", "style"}:
            self.hidden_depth += 1

    def handle_endtag(self, tag: str) -> None:
        if tag.lower() in {"script", "style"} and self.hidden_depth:
            self.hidden_depth -= 1

    def handle_data(self, data: str) -> None:
        if not self.hidden_depth:
            self.parts.append(data)


def sanitize_html(value: Any) -> str:
    if not isinstance(value, str):
        return ""
    parser = PlainTextParser()
    parser.feed(value)
    return " ".join(html.unescape(" ".join(parser.parts)).split())


def deterministic_id(kind: str, key: str) -> uuid.UUID:
    return uuid.uuid5(uuid.NAMESPACE_URL, f"{DATASET_ID}:{kind}:{key}")


def expected_users() -> list[dict[str, str]]:
    users: list[dict[str, str]] = []
    for role, names in (
        ("TENANT", TENANT_NAMES),
        ("OWNER", OWNER_NAMES),
        ("ADMIN", ADMIN_NAMES),
    ):
        prefix = role.lower()
        for index, name in enumerate(names, start=1):
            users.append({
                "email": f"demo.{prefix}.{index:02d}@liv-demo.example.com",
                "full_name": name,
                "role": role,
            })
    return users


def build_plan() -> dict[str, Any]:
    rng = random.Random(20261017)
    now = datetime.now(timezone.utc)
    users = expected_users()
    tenants = [user for user in users if user["role"] == "TENANT"]
    owners = [user for user in users if user["role"] == "OWNER"]
    properties: list[dict[str, Any]] = []
    rooms: list[dict[str, Any]] = []
    freshness_days = (10, 38, 60)
    property_index = 0

    for city_index, city in enumerate(CITIES):
        for area_index, area in enumerate(city["areas"]):
            for property_type in ("HOSTEL", "FLAT"):
                for listing_index in range(1, 6):
                    property_index += 1
                    key = f"{city['name']}:{area}:{property_type}:{listing_index}"
                    owner = owners[(property_index - 1) % len(owners)]
                    title = (
                        f"{area} Garden Hostel {listing_index}"
                        if property_type == "HOSTEL"
                        else f"{area} Maple Apartments {listing_index}"
                    )
                    age = freshness_days[(property_index - 1) % len(freshness_days)]
                    verified_at = now - timedelta(days=age)
                    property_id = deterministic_id("property", key)
                    property_row = {
                        "id": str(property_id),
                        "key": key,
                        "owner_email": owner["email"],
                        "name": title,
                        "description": (
                            f"A comfortable, well-maintained {property_type.lower()} near "
                            f"transit, shops, and everyday services in {area}."
                        ),
                        "property_type": property_type,
                        "gender_preference": ("ANY", "FEMALE", "MALE")[(property_index - 1) % 3],
                        "address_line1": f"No. {listing_index + area_index * 5 + 1}, {area} Main Road",
                        "address_line2": None,
                        "locality": area,
                        "city": city["name"],
                        "state": city["state"],
                        "pincode": f"{city['pin']}{(area_index * 5 + listing_index):03d}",
                        "latitude": round(city["lat"] + rng.uniform(-0.035, 0.035), 6),
                        "longitude": round(city["lon"] + rng.uniform(-0.035, 0.035), 6),
                        "rules": json.dumps({
                            "visitors_allowed": True,
                            "quiet_hours": "10:00 PM - 6:00 AM",
                            "smoking_allowed": False,
                            "demo_dataset": DATASET_ID,
                        }),
                        "contact_phone": None,
                        "verified_at": verified_at,
                        "created_at": verified_at - timedelta(days=45),
                        "updated_at": verified_at,
                        "city_index": city_index,
                        "area_index": area_index,
                        "property_index": property_index,
                    }
                    properties.append(property_row)

                    for room_index in range(1, 4):
                        room_key = f"{key}:room:{room_index}"
                        room_id = deterministic_id("room", room_key)
                        image_count = 2
                        if city_index == 0 and area_index == 0 and listing_index == 1 and property_type == "HOSTEL":
                            image_count = (2, 3, 5)[room_index - 1]
                        elif 2 <= property_index <= 9 and room_index == 1:
                            image_count = 3
                        room_type, beds = (
                            ("SINGLE", 1) if room_index == 1
                            else ("DOUBLE_SHARING", 2) if room_index == 2
                            else ("TRIPLE_SHARING", 3)
                        )
                        base_rent = (
                            (8_000 + city_index * 1_000 + area_index * 500)
                            if property_type == "HOSTEL"
                            else (12_000 + city_index * 1_500 + area_index * 800)
                        )
                        rent_rupees = base_rent + room_index * 1_000
                        room_age = age
                        rooms.append({
                            "id": str(room_id),
                            "key": room_key,
                            "property_id": str(property_id),
                            "property_key": key,
                            "room_number": f"{listing_index}{room_index:02d}",
                            "title": f"{('Single', 'Double-sharing', 'Triple-sharing')[room_index - 1]} room",
                            "description": "Bright, furnished room with secure access and shared amenities.",
                            "room_type": room_type,
                            "floor_number": (listing_index + room_index) % 6,
                            "furnishing_status": "FURNISHED" if room_index != 3 else "SEMI_FURNISHED",
                            "has_attached_bathroom": room_index == 1,
                            "has_balcony": room_index == 2,
                            "monthly_rent_paise": rent_rupees * 100,
                            "security_deposit_paise": rent_rupees * 200,
                            "booking_deposit_paise": 500_000,
                            "total_beds": beds,
                            "occupied_beds": 0,
                            "reserved_beds": 0,
                            "verified_at": verified_at - timedelta(days=room_age % 7),
                            "created_at": verified_at - timedelta(days=30),
                            "updated_at": verified_at,
                            "image_count": image_count,
                            "room_index": room_index,
                        })

    status_order = (
        ["REQUESTED"] * 20
        + ["REJECTED"] * 10
        + ["ACTIVE"] * 12
        + ["COMPLETED"] * 8
        + ["CANCELLED"] * 5
    )
    bookings: list[dict[str, Any]] = []
    for index, status in enumerate(status_order):
        room = rooms[index]
        property_row = next(row for row in properties if row["key"] == room["property_key"])
        tenant = tenants[(index * 7 + 3) % len(tenants)]
        requested = now - timedelta(days=90 - index)
        if status == "REQUESTED":
            requested = now - timedelta(days=index % 5)
        elif status == "REJECTED":
            requested -= timedelta(days=10)
        elif status == "CANCELLED":
            requested -= timedelta(days=20)
        if status == "ACTIVE":
            move_in = now.date() - timedelta(days=10 + index % 25)
            requested = datetime.combine(move_in - timedelta(days=7), time(hour=9), tzinfo=timezone.utc)
        elif status == "COMPLETED":
            move_in = now.date() - timedelta(days=110 + index % 45)
            requested = datetime.combine(move_in - timedelta(days=14), time(hour=9), tzinfo=timezone.utc)
        else:
            move_in = requested.date() + timedelta(days=7)
        moved_in_at = (
            datetime.combine(move_in, time(hour=10), tzinfo=timezone.utc)
            if status in {"ACTIVE", "COMPLETED"}
            else None
        )
        cancelled_at = requested + timedelta(hours=6) if status == "CANCELLED" else None
        completed_at = (
            datetime.combine(move_in + timedelta(days=90), time(hour=10), tzinfo=timezone.utc)
            if status == "COMPLETED"
            else None
        )
        updated_at = (
            moved_in_at if status == "ACTIVE"
            else completed_at if status == "COMPLETED"
            else requested + timedelta(hours=2) if status == "REJECTED"
            else cancelled_at if status == "CANCELLED"
            else requested
        )
        booking_id = deterministic_id("booking", f"{index + 1:03d}")
        owner_email = property_row["owner_email"]
        rent = room["monthly_rent_paise"]
        bookings.append({
            "id": str(booking_id),
            "index": index,
            "tenant_email": tenant["email"],
            "owner_email": owner_email,
            "property_id": room["property_id"],
            "room_id": room["id"],
            "beds_requested": 1,
            "status": status,
            "move_in_date": move_in,
            "expected_move_out_date": move_in + timedelta(days=90) if status in {"ACTIVE", "COMPLETED"} else None,
            "monthly_rent_per_bed_paise": rent,
            "total_monthly_rent_paise": rent,
            "booking_deposit_per_bed_paise": room["booking_deposit_paise"],
            "total_booking_deposit_paise": room["booking_deposit_paise"],
            "security_deposit_per_bed_paise": room["security_deposit_paise"],
            "total_security_deposit_paise": room["security_deposit_paise"],
            "tenant_message": f"Demo scenario: I would like to stay near {property_row['locality']}.",
            "owner_response_note": "Demo scenario: response recorded for the walkthrough.",
            "cancellation_reason": "Demo scenario: tenant withdrew before approval." if status == "CANCELLED" else None,
            "requested_at": requested,
            "owner_responded_at": requested + timedelta(hours=2) if status in {"REJECTED", "ACTIVE", "COMPLETED"} else None,
            "confirmed_at": requested + timedelta(hours=4) if status in {"ACTIVE", "COMPLETED"} else None,
            "moved_in_at": moved_in_at,
            "cancelled_at": cancelled_at,
            "completed_at": completed_at,
            "created_at": requested,
            "updated_at": updated_at,
        })

    bookings_by_room = {row["room_id"]: row for row in bookings}
    for room in rooms:
        booking = bookings_by_room.get(room["id"])
        if booking and booking["status"] == "ACTIVE":
            room["occupied_beds"] = booking["beds_requested"]

    property_images: list[dict[str, Any]] = []
    room_images: list[dict[str, Any]] = []
    for property_row in properties:
        for order in range(2):
            property_images.append({
                "kind": "property",
                "entity_id": property_row["id"],
                "entity_key": property_row["key"],
                "display_order": order,
                "is_cover": order == 0,
                "description": "Exterior view" if order == 0 else "Common area",
                "search": (
                    "residential building India"
                    if order == 0
                    else "house interior living room"
                ),
            })
    for room in rooms:
        for order in range(room["image_count"]):
            room_images.append({
                "kind": "room",
                "entity_id": room["id"],
                "entity_key": room["key"],
                "display_order": order,
                "is_cover": False,
                "description": ("Bedroom interior", "Sleeping area", "Window and desk", "Room details", "Room view")[order % 5],
                "search": ASSET_SEARCHES[(room["room_index"] + order) % 5],
            })
    image_targets = property_images + room_images
    if len(properties) != 150 or len(rooms) != 450 or len(image_targets) != ASSET_TARGET_COUNT:
        raise ValueError(
            "The deterministic seed plan has unexpected totals: "
            f"{len(properties)} properties, {len(rooms)} rooms, {len(image_targets)} images."
        )

    return {
        "dataset_id": DATASET_ID,
        "target_project": EXPECTED_PROJECT_REF,
        "status": "planned",
        "users": users,
        "properties": properties,
        "rooms": rooms,
        "bookings": bookings,
        "image_targets": image_targets,
        "source_candidates": [],
        "downloaded_assets": [],
        "downloaded_source_ids": [],
        "rejected_source_ids": [],
        "images": [],
        "created_at": datetime.now(timezone.utc).isoformat(),
    }


def load_env(service: str) -> dict[str, str]:
    values = dotenv_values(ROOT / service / ".env")
    result = {key: value for key, value in values.items() if isinstance(value, str)}
    return result


def database_dsn(service: str) -> str:
    env = load_env(service)
    value = env.get("DATABASE_URL")
    if not value:
        raise RuntimeError(f"{service} is missing DATABASE_URL.")
    if value.startswith("postgresql+asyncpg://"):
        value = value.replace("postgresql+asyncpg://", "postgresql://", 1)
    return value


async def connect_db(service: str) -> asyncpg.Connection:
    try:
        return await asyncpg.connect(database_dsn(service), timeout=15)
    except Exception as exc:
        raise RuntimeError(f"{service} database connection failed ({type(exc).__name__}).") from exc


def supabase_config() -> tuple[str, str, str]:
    env = load_env("AuthenticationService")
    base_url = env.get("SUPABASE_URL", "").rstrip("/")
    api_key = env.get("SUPABASE_SECRET_KEY", "")
    host = urlsplit(base_url).hostname or ""
    project_ref = host.split(".", 1)[0]
    if not base_url or not api_key or not project_ref:
        raise RuntimeError("AuthenticationService .env is missing Supabase connection settings.")
    return base_url, api_key, project_ref


async def storage_inventory(client: httpx.AsyncClient, base_url: str, api_key: str) -> tuple[int, int, list[str]]:
    headers = {"apikey": api_key, "Authorization": f"Bearer {api_key}"}
    response = await client.get(f"{base_url}/storage/v1/bucket", headers=headers)
    response.raise_for_status()
    buckets = response.json()
    if not isinstance(buckets, list):
        raise RuntimeError("Supabase Storage returned an invalid bucket list.")
    bucket_names = [str(item.get("name")) for item in buckets if isinstance(item, dict) and item.get("name")]
    object_count = 0
    total_bytes = 0
    for bucket in bucket_names:
        queue = [""]
        visited: set[str] = set()
        while queue:
            prefix = queue.pop()
            if prefix in visited:
                continue
            visited.add(prefix)
            offset = 0
            while True:
                listing = await client.post(
                    f"{base_url}/storage/v1/object/list/{quote(bucket, safe='')}",
                    headers=headers,
                    json={"prefix": prefix, "limit": 500, "offset": offset},
                )
                listing.raise_for_status()
                items = listing.json()
                if not isinstance(items, list):
                    raise RuntimeError("Supabase Storage returned an invalid object listing.")
                for item in items:
                    name = item.get("name")
                    if not isinstance(name, str) or not name:
                        continue
                    if item.get("id") is None and not item.get("metadata"):
                        queue.append(prefix + name.strip("/") + "/")
                        continue
                    object_count += 1
                    metadata = item.get("metadata") or {}
                    try:
                        size = metadata.get("size")
                        if size is None:
                            size = metadata.get("contentLength")
                        if size is None:
                            raise ValueError
                        total_bytes += int(size)
                    except (TypeError, ValueError) as exc:
                        raise RuntimeError(
                            f"Supabase Storage did not report a measurable size for an object in bucket {bucket}."
                        ) from exc
                if len(items) < 500:
                    break
                offset += 500
    return object_count, total_bytes, bucket_names


async def storage_prefix_paths(
    client: httpx.AsyncClient,
    base_url: str,
    api_key: str,
    bucket: str,
    prefix: str,
) -> set[str]:
    headers = {"apikey": api_key, "Authorization": f"Bearer {api_key}"}
    queue = [prefix]
    visited: set[str] = set()
    paths: set[str] = set()
    while queue:
        current = queue.pop()
        if current in visited:
            continue
        visited.add(current)
        offset = 0
        while True:
            response = await client.post(
                f"{base_url}/storage/v1/object/list/{quote(bucket, safe='')}",
                headers=headers,
                json={"prefix": current, "limit": 500, "offset": offset},
            )
            response.raise_for_status()
            items = response.json()
            if not isinstance(items, list):
                raise RuntimeError("Supabase Storage returned an invalid object listing.")
            for item in items:
                name = item.get("name")
                if not isinstance(name, str) or not name:
                    continue
                if item.get("id") is None and not item.get("metadata"):
                    queue.append(current + name.strip("/") + "/")
                else:
                    paths.add(current + name)
            if len(items) < 500:
                break
            offset += 500
    return paths


async def discover_openverse_assets(
    client: httpx.AsyncClient,
    required: int,
    manifest: dict[str, Any],
) -> list[dict[str, Any]]:
    candidates = manifest.setdefault("source_candidates", [])
    known_source_ids = {item["source_id"] for item in candidates if item.get("source_id")}
    target_candidate_count = (
        required
        + max(300, required // 2)
        + len(manifest.get("downloaded_source_ids", []))
    )
    search_index = int(manifest.get("source_search_index", 0))
    next_page = int(manifest.get("source_next_page", 1))
    completed_searches = set(manifest.get("completed_source_searches", []))
    if search_index >= len(ASSET_SEARCHES):
        completed_searches.update(
            item.get("search")
            for item in candidates
            if item.get("search") in ASSET_SEARCHES
        )
        search_index = next(
            (
                index
                for index, search in enumerate(ASSET_SEARCHES)
                if search not in completed_searches
            ),
            len(ASSET_SEARCHES),
        )
        next_page = 1
    while (
        search_index < len(ASSET_SEARCHES)
        and ASSET_SEARCHES[search_index] in completed_searches
    ):
        search_index += 1
        next_page = 1
    today = datetime.now(timezone.utc).date().isoformat()
    usage = manifest.get("openverse_api_usage") or {}
    if usage.get("date") != today:
        usage = {"date": today, "requests": 0}
    request_count = int(usage.get("requests", 0))
    headers = {
        "User-Agent": "LIVDemoSeeder/1.0 (LIV demo asset preparation; respects Openverse API limits)"
    }
    while search_index < len(ASSET_SEARCHES) and len(candidates) < target_candidate_count:
        search = ASSET_SEARCHES[search_index]
        page = next_page
        if request_count >= OPENVERSE_DAILY_REQUEST_LIMIT:
            manifest["openverse_api_usage"] = {"date": today, "requests": request_count}
            save_manifest(manifest)
            raise RuntimeError(
                "The conservative Openverse daily request budget was reached. "
                "Resume after the UTC daily limit resets."
            )
        await asyncio.sleep(OPENVERSE_REQUEST_INTERVAL_SECONDS)
        request_count += 1
        manifest["openverse_api_usage"] = {"date": today, "requests": request_count}
        save_manifest(manifest)
        response = await client.get(
            OPENVERSE_API_URL,
            params={
                "q": search,
                "source": "flickr",
                "license": "by,by-sa,cc0,pdm",
                "page_size": 20,
                "page": page,
                "format": "json",
            },
            headers=headers,
        )
        response.raise_for_status()
        payload = response.json()
        results = payload.get("results", [])
        if not isinstance(results, list):
            raise RuntimeError("Openverse returned an invalid image search response.")
        page_count = int(payload.get("page_count", page))
        for result in results:
            source_id = str(result.get("id", ""))
            if (
                not source_id
                or source_id in known_source_ids
                or result.get("source") != "flickr"
                or result.get("provider") != "flickr"
                or not is_allowed_license(str(result.get("license", "")))
            ):
                continue
            image_url = result.get("url")
            source_page = result.get("foreign_landing_url")
            license_url = result.get("license_url")
            extension = Path(urlsplit(image_url).path).suffix.lower() if isinstance(image_url, str) else ""
            if (
                not isinstance(image_url, str)
                or not is_flickr_image_url(image_url)
                or not isinstance(source_page, str)
                or not is_flickr_page_url(source_page)
                or not isinstance(license_url, str)
                or not is_allowed_license_url(result["license"], license_url)
                or extension not in {".jpg", ".jpeg", ".png", ".webp"}
            ):
                continue
            creator = sanitize_html(result.get("creator", ""))
            if result["license"] in {"by", "by-sa"} and not creator:
                continue
            known_source_ids.add(source_id)
            candidates.append({
                "source_id": source_id,
                "title": sanitize_html(result.get("title", "")),
                "search": search,
                "creator": creator,
                "creator_url": result.get("creator_url"),
                "license_code": result["license"],
                "license_version": str(result.get("license_version") or ""),
                "license": openverse_license_name(
                    result["license"],
                    str(result.get("license_version") or ""),
                ),
                "license_url": license_url,
                "source_page": source_page,
                "openverse_page": result.get("detail_url"),
                "download_url": image_url,
                "extension": extension,
            })
        if not results or page >= page_count:
            completed_searches.add(search)
            search_index += 1
            next_page = 1
        else:
            next_page = page + 1
        manifest["source_candidates"] = candidates
        manifest["completed_source_searches"] = sorted(completed_searches)
        manifest["source_search_index"] = search_index
        manifest["source_next_page"] = next_page
        save_manifest(manifest)
    if len(candidates) < required:
        raise RuntimeError(
            f"Openverse returned only {len(candidates)} eligible Flickr image records; "
            f"{required} are required. No Supabase records have been created."
        )
    return candidates


def is_allowed_license(value: str) -> bool:
    normalized = " ".join(value.lower().split())
    return normalized in {"by", "by-sa", "cc0", "pdm", "cc0 1.0", "public domain"}


def openverse_license_name(code: str, version: str) -> str:
    if code == "by":
        return f"CC BY {version}".strip()
    if code == "by-sa":
        return f"CC BY-SA {version}".strip()
    if code == "cc0":
        return f"CC0 {version}".strip()
    if code == "pdm":
        return "Public Domain Mark"
    raise ValueError(f"Unsupported Openverse license code: {code}")


def is_allowed_license_url(code: str, value: str) -> bool:
    expected_path = {
        "by": "/licenses/by/",
        "by-sa": "/licenses/by-sa/",
        "cc0": "/publicdomain/zero/",
        "pdm": "/publicdomain/mark/",
    }.get(code)
    parsed = urlsplit(value)
    return (
        expected_path is not None
        and parsed.scheme == "https"
        and parsed.hostname == "creativecommons.org"
        and parsed.path.startswith(expected_path)
    )


def is_flickr_page_url(value: str) -> bool:
    parsed = urlsplit(value)
    host = (parsed.hostname or "").lower()
    return parsed.scheme == "https" and (host == "flickr.com" or host.endswith(".flickr.com"))


def is_flickr_image_url(value: str) -> bool:
    parsed = urlsplit(value)
    host = (parsed.hostname or "").lower()
    return parsed.scheme == "https" and (
        host == "staticflickr.com" or host.endswith(".staticflickr.com")
    )


def attribution_caption(source: dict[str, Any]) -> str:
    title = re.sub(r"\s+", " ", source["title"]).strip() or "Untitled photo"
    creator = re.sub(r"\s+", " ", source["creator"]).strip() or "creator not listed"
    suffix = f" — {source['license']}; {source['source_page']}"
    available = 200 - len(suffix) - len(" by ")
    if available < 2:
        raise ValueError("The source URL and license leave no room for required image attribution.")
    title_budget = min(len(title), max(1, available // 2))
    creator_budget = max(1, available - title_budget)
    title = title[:title_budget].rstrip()
    creator = creator[:creator_budget].rstrip()
    caption = f'"{title}" by {creator}{suffix}'
    if len(caption) > 200:
        raise ValueError("An attribution caption exceeded the image caption limit.")
    return caption


async def download_asset(
    client: httpx.AsyncClient,
    source: dict[str, Any],
    assets_dir: Path,
) -> dict[str, Any] | None:
    headers = {
        "User-Agent": "LIVDemoSeeder/1.0 (LIV demo asset preparation; Openverse-discovered Flickr image)"
    }
    if not is_flickr_image_url(source["download_url"]):
        raise RuntimeError("Refusing to download an image from an unapproved host.")
    response: httpx.Response | None = None
    for attempt in range(3):
        try:
            response = await client.get(source["download_url"], headers=headers)
        except (httpx.TimeoutException, httpx.NetworkError) as exc:
            if attempt == 2:
                raise RuntimeError(
                    f"Image download failed after three network attempts for source {source['source_id']}."
                ) from exc
            await asyncio.sleep(2**attempt)
            continue
        if response.status_code == 429:
            if attempt == 2:
                response.raise_for_status()
            retry_after = response.headers.get("Retry-After", "2")
            try:
                delay = max(1.0, float(retry_after))
            except ValueError:
                delay = 2.0
            await asyncio.sleep(delay)
            continue
        if 500 <= response.status_code < 600:
            if attempt == 2:
                print(
                    f"Skipping source {source['source_id']} after three image-server errors "
                    f"(HTTP {response.status_code})."
                )
                return None
            await asyncio.sleep(2**attempt)
            continue
        response.raise_for_status()
        break
    if response is None:
        raise RuntimeError(f"No response received while downloading source {source['source_id']}.")
    if not is_flickr_image_url(str(response.url)):
        raise RuntimeError("The image download redirected to an unapproved host.")
    content = response.content
    if len(content) > MAX_IMAGE_BYTES or len(content) == 0:
        return None
    media_type = response.headers.get("content-type", "").split(";", 1)[0].lower()
    expected_type = {
        ".jpg": "image/jpeg",
        ".jpeg": "image/jpeg",
        ".png": "image/png",
        ".webp": "image/webp",
    }[source["extension"]]
    if media_type != expected_type:
        return None
    digest = hashlib.sha256(content).hexdigest()
    path = assets_dir / f"openverse-{source['source_id']}-{digest[:16]}{source['extension']}"
    if path.exists() and hashlib.sha256(path.read_bytes()).hexdigest() != digest:
        raise RuntimeError("A local image filename collision contains different bytes.")
    if not path.exists():
        path.write_bytes(content)
    result = dict(source)
    result.update({
        "local_path": str(path),
        "sha256": digest,
        "size_bytes": len(content),
        "content_type": {
            ".jpg": "image/jpeg",
            ".jpeg": "image/jpeg",
            ".png": "image/png",
            ".webp": "image/webp",
        }[source["extension"]],
    })
    return result


async def prepare_images(
    client: httpx.AsyncClient,
    plan: dict[str, Any],
    assets_dir: Path,
    manifest: dict[str, Any],
) -> None:
    assets_dir.mkdir(parents=True, exist_ok=True)
    targets = plan["image_targets"]
    cached = manifest.get("images", [])
    if len(cached) == len(targets) and all(Path(item.get("local_path", "")).is_file() for item in cached):
        for item in cached:
            data = Path(item["local_path"]).read_bytes()
            if hashlib.sha256(data).hexdigest() != item["sha256"]:
                raise RuntimeError("A cached image does not match its source manifest checksum.")
        return

    candidates = await discover_openverse_assets(client, len(targets), manifest)
    downloaded = manifest.setdefault("downloaded_assets", [])
    downloaded_source_ids = set(manifest.get("downloaded_source_ids", []))
    rejected_source_ids = set(manifest.get("rejected_source_ids", []))
    retained: list[dict[str, Any]] = []
    unique_assets: list[dict[str, Any]] = []
    hashes: set[str] = set()
    for image in downloaded:
        path = Path(image.get("local_path", ""))
        if not path.is_file() or hashlib.sha256(path.read_bytes()).hexdigest() != image.get("sha256"):
            downloaded_source_ids.discard(image.get("source_id", ""))
            continue
        retained.append(image)
        if image["sha256"] not in hashes:
            hashes.add(image["sha256"])
            unique_assets.append(image)
    manifest["downloaded_assets"] = downloaded = retained

    for source in candidates:
        source_id = source["source_id"]
        if len(unique_assets) >= len(targets):
            break
        if source_id in downloaded_source_ids or source_id in rejected_source_ids:
            continue
        await asyncio.sleep(OPENVERSE_REQUEST_INTERVAL_SECONDS)
        image = await download_asset(client, source, assets_dir)
        downloaded_source_ids.add(source_id)
        if image is None:
            rejected_source_ids.add(source_id)
        else:
            downloaded.append(image)
            if image["sha256"] not in hashes:
                hashes.add(image["sha256"])
                unique_assets.append(image)
        manifest["downloaded_source_ids"] = sorted(downloaded_source_ids)
        manifest["rejected_source_ids"] = sorted(rejected_source_ids)
        if len(downloaded_source_ids) % 25 == 0 or len(unique_assets) == len(targets):
            save_manifest(manifest)
            print(
                f"Checked {len(downloaded_source_ids)} source images; "
                f"{len(unique_assets)}/{len(targets)} are unique, usable photos."
            )

    if len(unique_assets) < len(targets):
        raise RuntimeError(
            f"Only {len(unique_assets)} unique Flickr files passed license, format, size, and checksum checks; "
            f"{len(targets)} are required. Resume image preparation before any Supabase data writes."
        )

    images: list[dict[str, Any]] = []
    for index, (target, source) in enumerate(zip(targets, unique_assets, strict=True), start=1):
        path_part = (
            f"properties/{target['entity_id']}/property-{target['display_order']:02d}"
            if target["kind"] == "property"
            else f"rooms/{target['entity_id']}/room-{target['display_order']:02d}"
        )
        storage_path = f"demo/{DATASET_ID}/{path_part}-{source['sha256'][:12]}{source['extension']}"
        images.append({
            **target,
            **source,
            "id": str(deterministic_id("image", f"{target['kind']}:{target['entity_key']}:{target['display_order']}")),
            "storage_path": storage_path,
            "caption": attribution_caption(source),
            "uploaded": False,
            "asset_number": index,
        })
    manifest["images"] = images
    manifest["status"] = "images_prepared"
    save_manifest(manifest)


def save_manifest(manifest: dict[str, Any]) -> None:
    MANIFEST_PATH.parent.mkdir(parents=True, exist_ok=True)
    temp_path = MANIFEST_PATH.with_suffix(".json.tmp")
    temp_path.write_text(
        json.dumps(
            manifest,
            indent=2,
            ensure_ascii=False,
            default=lambda value: value.isoformat() if isinstance(value, (date, datetime)) else str(value),
        ) + "\n",
        encoding="utf-8",
    )
    temp_path.replace(MANIFEST_PATH)


def load_manifest() -> dict[str, Any]:
    if not MANIFEST_PATH.exists():
        return build_plan()
    manifest = json.loads(MANIFEST_PATH.read_text(encoding="utf-8"))
    if manifest.get("dataset_id") != DATASET_ID or manifest.get("target_project") != EXPECTED_PROJECT_REF:
        raise RuntimeError("The existing dataset manifest targets a different dataset or Supabase project.")
    expected = build_plan()
    for key in ("users", "properties", "rooms", "bookings", "image_targets"):
        if len(manifest.get(key, [])) != len(expected[key]):
            raise RuntimeError(f"The existing manifest has an unexpected {key} count.")
    for row in manifest["properties"]:
        for field in ("verified_at", "created_at", "updated_at"):
            row[field] = datetime.fromisoformat(row[field])
    for row in manifest["rooms"]:
        for field in ("verified_at", "created_at", "updated_at"):
            row[field] = datetime.fromisoformat(row[field])
    for row in manifest["bookings"]:
        for field in (
            "requested_at", "owner_responded_at", "confirmed_at", "moved_in_at",
            "cancelled_at", "completed_at", "created_at", "updated_at",
        ):
            if row.get(field):
                row[field] = datetime.fromisoformat(row[field])
        for field in ("move_in_date", "expected_move_out_date"):
            if row.get(field):
                row[field] = date.fromisoformat(row[field])
    return manifest


def write_credentials(path: Path, users: list[dict[str, str]], existing_demo_users: dict[str, dict[str, Any]]) -> dict[str, str]:
    resolved = path.resolve()
    if ROOT in resolved.parents or resolved == ROOT:
        raise RuntimeError("The generated password file must be outside the workspace.")
    if path.is_symlink():
        raise RuntimeError("The private password file cannot be a symbolic link.")
    path.parent.mkdir(parents=True, exist_ok=True)
    credentials: dict[str, str] = {}
    if path.exists():
        with path.open("r", encoding="utf-8", newline="") as stream:
            seen_emails: set[str] = set()
            for row in csv.DictReader(stream):
                if row.get("email") and row.get("password"):
                    email = row["email"].lower()
                    if email in seen_emails:
                        raise RuntimeError("The selected password file contains duplicate email rows.")
                    seen_emails.add(email)
                    credentials[email] = row["password"]
        expected = {user["email"].lower(): user for user in users}
        if any(email not in expected for email in credentials):
            raise RuntimeError("The selected password file contains unrelated rows; refusing to replace it.")
        with path.open("r", encoding="utf-8", newline="") as stream:
            for row in csv.DictReader(stream):
                user = expected.get(str(row.get("email", "")).lower())
                if user and (row.get("full_name") != user["full_name"] or row.get("role") != user["role"]):
                    raise RuntimeError("The selected password file contains a mismatched account row.")
        for email in existing_demo_users:
            if email.lower() not in credentials:
                raise RuntimeError(
                    "An existing demo account has no saved password. Refusing to rotate credentials automatically."
                )
    else:
        if existing_demo_users:
            raise RuntimeError(
                "Demo accounts already exist but the private credential file is missing. "
                "Refusing to reset or recreate account passwords."
            )
        fd = os.open(path, os.O_CREAT | os.O_EXCL | os.O_WRONLY, 0o600)
        os.close(fd)

    if os.name == "nt":
        account = os.environ.get("USERDOMAIN", "") + "\\" + os.environ.get("USERNAME", "")
        result = subprocess.run(
            ["icacls", str(path), "/inheritance:r", "/grant:r", f"{account}:(F)"],
            capture_output=True,
            text=True,
            check=False,
        )
        if result.returncode != 0:
            raise RuntimeError("Could not restrict the demo password file to the current Windows user.")

    for user in users:
        credentials.setdefault(user["email"].lower(), secrets.token_urlsafe(27))
    with path.open("w", encoding="utf-8", newline="") as stream:
        writer = csv.DictWriter(stream, fieldnames=("email", "full_name", "role", "password"))
        writer.writeheader()
        for user in users:
            writer.writerow({
                **user,
                "password": credentials[user["email"].lower()],
            })
    if os.name == "nt":
        result = subprocess.run(["icacls", str(path)], capture_output=True, text=True, check=False)
        if result.returncode != 0:
            raise RuntimeError("Could not verify the private demo password file permissions.")
    return credentials


async def admin_users(client: httpx.AsyncClient, base_url: str, api_key: str) -> dict[str, dict[str, Any]]:
    headers = {"apikey": api_key, "Authorization": f"Bearer {api_key}"}
    found: dict[str, dict[str, Any]] = {}
    page = 1
    while True:
        response = await client.get(
            f"{base_url}/auth/v1/admin/users",
            headers=headers,
            params={"page": page, "per_page": 100},
        )
        response.raise_for_status()
        payload = response.json()
        users = payload.get("users", []) if isinstance(payload, dict) else []
        if not isinstance(users, list):
            raise RuntimeError("Supabase Auth returned an invalid admin user list.")
        for user in users:
            if not isinstance(user, dict):
                continue
            email = str(user.get("email", "")).lower()
            if email.startswith("demo.") and email.endswith("@liv-demo.example.com"):
                found[email] = {
                    "id": str(user.get("id", "")),
                    "email": email,
                    "app_metadata": user.get("app_metadata") or {},
                }
        if len(users) < 100:
            break
        page += 1
    return found


async def ensure_accounts(
    client: httpx.AsyncClient,
    base_url: str,
    api_key: str,
    users: list[dict[str, str]],
    credentials_path: Path,
    manifest: dict[str, Any],
) -> dict[str, str]:
    existing = await admin_users(client, base_url, api_key)
    expected_by_email = {item["email"].lower(): item for item in users}
    for email, user in existing.items():
        if email in expected_by_email:
            metadata = user.get("app_metadata") or {}
            if metadata.get("demo_dataset") != DATASET_ID:
                raise RuntimeError("A planned demo email collides with an unmarked Supabase Auth account.")
            if metadata.get("role") != expected_by_email[email]["role"]:
                raise RuntimeError("A marked demo account has an unexpected trusted role.")

    credentials = write_credentials(credentials_path, users, {
        email: user for email, user in existing.items() if email in expected_by_email
    })
    headers = {"apikey": api_key, "Authorization": f"Bearer {api_key}"}
    user_ids: dict[str, str] = {}
    for user in users:
        email = user["email"].lower()
        auth_user = existing.get(email)
        if auth_user is None:
            response = await client.post(
                f"{base_url}/auth/v1/admin/users",
                headers=headers,
                json={
                    "email": email,
                    "password": credentials[email],
                    "email_confirm": True,
                    "user_metadata": {
                        "full_name": user["full_name"],
                        "demo_dataset": DATASET_ID,
                    },
                },
            )
            response.raise_for_status()
            payload = response.json()
            auth_user = payload.get("user", payload) if isinstance(payload, dict) else {}
            auth_user = {
                "id": str(auth_user.get("id", "")),
                "email": email,
                "app_metadata": auth_user.get("app_metadata") or {},
            }
        user_id = auth_user.get("id")
        if not user_id:
            raise RuntimeError("Supabase Auth did not return an ID for a demo account.")
        metadata = auth_user.get("app_metadata") or {}
        if metadata.get("role") != user["role"] or metadata.get("demo_dataset") != DATASET_ID:
            response = await client.put(
                f"{base_url}/auth/v1/admin/users/{quote(user_id, safe='')}",
                headers=headers,
                json={"app_metadata": {"role": user["role"], "demo_dataset": DATASET_ID}},
            )
            response.raise_for_status()
            payload = response.json()
            verified_user = payload.get("user", payload) if isinstance(payload, dict) else {}
            metadata = verified_user.get("app_metadata") or {}
            if metadata.get("role") != user["role"] or metadata.get("demo_dataset") != DATASET_ID:
                raise RuntimeError("Supabase Auth did not persist the trusted demo role metadata.")
        user_ids[email] = user_id
        manifest.setdefault("account_ids", {})[email] = user_id
        save_manifest(manifest)

    connection = await connect_db("AuthenticationService")
    try:
        async with connection.transaction():
            for user_index, user in enumerate(users):
                email = user["email"].lower()
                user_id = uuid.UUID(user_ids[email])
                city = CITIES[user_index % len(CITIES)]
                email_collision = await connection.fetchrow(
                    "SELECT id FROM profile.user_profiles WHERE lower(email) = $1 AND id <> $2",
                    email,
                    user_id,
                )
                if email_collision is not None:
                    raise RuntimeError("A planned demo profile email already belongs to a different profile.")
                await connection.execute(
                    """
                    INSERT INTO profile.user_profiles
                        (id, email, full_name, city, state, role, account_status, email_verified_at)
                    VALUES ($1, $2, $3, $4, $5, $6::profile.app_role, 'ACTIVE'::profile.account_status, now())
                    ON CONFLICT (id) DO NOTHING
                    """,
                    user_id,
                    email,
                    user["full_name"],
                    city["name"],
                    city["state"],
                    user["role"],
                )
                row = await connection.fetchrow(
                    "SELECT email, full_name, role::text AS role FROM profile.user_profiles WHERE id = $1",
                    user_id,
                )
                if (
                    row is None
                    or row["email"].lower() != email
                    or row["full_name"] != user["full_name"]
                    or row["role"] != user["role"]
                ):
                    raise RuntimeError("A demo profile mirror is missing or does not match its Auth account.")
        manifest["status"] = "accounts_created"
        save_manifest(manifest)
    finally:
        await connection.close()
    return user_ids


def image_asset_path(image: dict[str, Any]) -> Path:
    path = Path(image["local_path"])
    if not path.is_file():
        raise RuntimeError("A prepared image file is missing; rerun image preparation before seeding.")
    content = path.read_bytes()
    if hashlib.sha256(content).hexdigest() != image["sha256"]:
        raise RuntimeError("A prepared image checksum does not match the attribution manifest.")
    if len(content) > MAX_IMAGE_BYTES:
        raise RuntimeError("A prepared image exceeds the conservative per-object size limit.")
    return path


def resolve_signed_storage_url(base_url: str, signed_path: str) -> str:
    if signed_path.startswith(("http://", "https://")):
        return signed_path
    if signed_path.startswith("/storage/v1/"):
        return f"{base_url}{signed_path}"
    if signed_path.startswith("/"):
        return f"{base_url}/storage/v1{signed_path}"
    raise RuntimeError("Supabase Storage returned an invalid signed URL path.")


async def ensure_property_rows(
    manifest: dict[str, Any],
    user_ids: dict[str, str],
) -> dict[str, str]:
    connection = await connect_db("PropertyService")
    try:
        amenity_rows = await connection.fetch("SELECT id, name FROM property.amenities WHERE is_active = true")
        wanted = (
            ("Wi-Fi", "CONNECTIVITY"),
            ("Laundry", "UTILITIES"),
            ("Security", "SAFETY"),
            ("Housekeeping", "SERVICES"),
            ("Parking", "TRANSPORT"),
            ("Meals", "DINING"),
        )
        amenity_ids = {row["name"]: row["id"] for row in amenity_rows}
        async with connection.transaction():
            for name, category in wanted:
                if name in amenity_ids:
                    continue
                amenity_id = deterministic_id("amenity", name)
                await connection.execute(
                    """
                    INSERT INTO property.amenities (id, name, category, description, is_active)
                    VALUES ($1, $2, $3, $4, true)
                    ON CONFLICT (name) DO NOTHING
                    """,
                    amenity_id,
                    name,
                    category,
                    f"{name} available at selected {DATASET_ID} demo listings.",
                )
            amenity_rows = await connection.fetch("SELECT id, name FROM property.amenities WHERE is_active = true")
            amenity_ids = {row["name"]: row["id"] for row in amenity_rows}
            existing_ids = await connection.fetch(
                "SELECT id, name, city, locality, owner_id FROM property.properties WHERE id = ANY($1::uuid[])",
                [uuid.UUID(row["id"]) for row in manifest["properties"]],
            )
            existing_by_id = {str(row["id"]): row for row in existing_ids}
            planned_keys = {(row["name"], row["city"], row["locality"]) for row in manifest["properties"]}
            collision_keys = sorted(planned_keys)
            collisions = await connection.fetch(
                """
                SELECT id, name, city, locality
                FROM property.properties
                WHERE (name, city, locality) IN (
                    SELECT * FROM unnest($1::text[], $2::text[], $3::text[])
                )
                """,
                [item[0] for item in collision_keys],
                [item[1] for item in collision_keys],
                [item[2] for item in collision_keys],
            ) if planned_keys else []
            planned_ids = {row["id"] for row in manifest["properties"]}
            if any(str(row["id"]) not in planned_ids for row in collisions):
                raise RuntimeError("A planned property name collides with an existing listing; no property was overwritten.")
            for property_row in manifest["properties"]:
                existing = existing_by_id.get(property_row["id"])
                if existing and (
                    existing["name"] != property_row["name"]
                    or existing["city"] != property_row["city"]
                    or existing["locality"] != property_row["locality"]
                    or str(existing["owner_id"]) != user_ids[property_row["owner_email"]]
                ):
                    raise RuntimeError("A deterministic property ID is already occupied by unrelated data.")
            await connection.executemany(
                """
                INSERT INTO property.properties
                    (id, owner_id, name, description, property_type, gender_preference,
                     address_line1, address_line2, locality, city, state, pincode,
                     latitude, longitude, rules, contact_phone, listing_status,
                     details_verified_at, created_at, updated_at)
                VALUES ($1, $2, $3, $4, $5::property.property_type, $6::property.gender_preference,
                        $7, $8, $9, $10, $11, $12, $13, $14, $15::jsonb, $16,
                        'DRAFT'::property.listing_status, $17, $18, $19)
                ON CONFLICT (id) DO NOTHING
                """,
                [
                    (
                        uuid.UUID(row["id"]),
                        uuid.UUID(user_ids[row["owner_email"]]),
                        row["name"],
                        row["description"],
                        row["property_type"],
                        row["gender_preference"],
                        row["address_line1"],
                        row["address_line2"],
                        row["locality"],
                        row["city"],
                        row["state"],
                        row["pincode"],
                        row["latitude"],
                        row["longitude"],
                        row["rules"],
                        row["contact_phone"],
                        row["verified_at"],
                        row["created_at"],
                        row["updated_at"],
                    )
                    for row in manifest["properties"]
                ],
            )
            active_by_room = {
                row["room_id"]: row["beds_requested"]
                for row in manifest["bookings"]
                if row["status"] == "ACTIVE"
            }
            existing_room_ids = await connection.fetch(
                "SELECT id, property_id, room_number FROM property.rooms WHERE id = ANY($1::uuid[])",
                [uuid.UUID(row["id"]) for row in manifest["rooms"]],
            )
            existing_rooms = {str(row["id"]): row for row in existing_room_ids}
            for room in manifest["rooms"]:
                existing = existing_rooms.get(room["id"])
                if existing and (
                    str(existing["property_id"]) != room["property_id"]
                    or existing["room_number"] != room["room_number"]
                ):
                    raise RuntimeError("A deterministic room ID is already occupied by unrelated data.")
            await connection.executemany(
                """
                INSERT INTO property.rooms
                    (id, property_id, room_number, title, description, room_type, floor_number,
                     furnishing_status, has_attached_bathroom, has_balcony, monthly_rent_paise,
                     security_deposit_paise, booking_deposit_paise, total_beds, occupied_beds,
                     reserved_beds, available_from, listing_status, details_verified_at,
                     rent_verified_at, availability_verified_at, created_at, updated_at)
                VALUES ($1, $2, $3, $4, $5, $6::property.room_type, $7,
                        $8::property.furnishing_status, $9, $10, $11, $12, $13,
                        $14, $15, 0, NULL, 'DRAFT'::property.listing_status,
                        $16, $16, $16, $17, $18)
                ON CONFLICT (id) DO NOTHING
                """,
                [
                    (
                        uuid.UUID(room["id"]),
                        uuid.UUID(room["property_id"]),
                        room["room_number"],
                        room["title"],
                        room["description"],
                        room["room_type"],
                        room["floor_number"],
                        room["furnishing_status"],
                        room["has_attached_bathroom"],
                        room["has_balcony"],
                        room["monthly_rent_paise"],
                        room["security_deposit_paise"],
                        room["booking_deposit_paise"],
                        room["total_beds"],
                        active_by_room.get(room["id"], 0),
                        room["verified_at"],
                        room["created_at"],
                        room["updated_at"],
                    )
                    for room in manifest["rooms"]
                ],
            )
            links: list[tuple[uuid.UUID, uuid.UUID]] = []
            amenity_names = [name for name, _ in wanted]
            for index, property_row in enumerate(manifest["properties"]):
                for offset in range(3):
                    name = amenity_names[(index + offset) % len(amenity_names)]
                    if name in amenity_ids:
                        links.append((uuid.UUID(property_row["id"]), amenity_ids[name]))
            await connection.executemany(
                """
                INSERT INTO property.property_amenities (property_id, amenity_id)
                VALUES ($1, $2) ON CONFLICT DO NOTHING
                """,
                links,
            )
        manifest["status"] = "listings_draft"
        save_manifest(manifest)
        return {name: str(amenity_id) for name, amenity_id in amenity_ids.items()}
    finally:
        await connection.close()


async def upload_assets(
    client: httpx.AsyncClient,
    base_url: str,
    api_key: str,
    manifest: dict[str, Any],
) -> None:
    headers = {"apikey": api_key, "Authorization": f"Bearer {api_key}"}
    bucket_name = load_env("PropertyService").get("PROPERTY_MEDIA_BUCKET", "property-media")
    semaphore = asyncio.Semaphore(5)

    async def upload(image: dict[str, Any]) -> None:
        file_path = image_asset_path(image)
        body = file_path.read_bytes()
        url = (
            f"{base_url}/storage/v1/object/{quote(bucket_name, safe='')}/"
            f"{quote(image['storage_path'], safe='/')}"
        )
        request_headers = {
            **headers,
            "Content-Type": image["content_type"],
            "Cache-Control": "3600",
            "x-upsert": "false",
        }
        if image.get("uploaded"):
            existing = await client.get(url, headers=headers)
            if existing.is_success:
                if hashlib.sha256(existing.content).hexdigest() != image["sha256"]:
                    raise RuntimeError("A previously uploaded demo image no longer matches its saved checksum.")
                return
            if existing.status_code not in {404, 400}:
                raise RuntimeError(f"Could not verify an existing demo image (HTTP {existing.status_code}).")
            image["uploaded"] = False
        async with semaphore:
            response = await client.post(url, headers=request_headers, content=body)
        if response.is_success:
            image["uploaded"] = True
            return
        if response.status_code in {400, 409}:
            existing = await client.get(url, headers=headers)
            if existing.is_success and hashlib.sha256(existing.content).hexdigest() == image["sha256"]:
                image["uploaded"] = True
                return
            raise RuntimeError("A storage path collision contains different bytes; refusing to overwrite it.")
        raise RuntimeError(f"Supabase Storage rejected an image upload (HTTP {response.status_code}).")

    for start in range(0, len(manifest["images"]), 25):
        batch = manifest["images"][start:start + 25]
        await asyncio.gather(*(upload(image) for image in batch if not image.get("uploaded")))
        save_manifest(manifest)
        print(f"Uploaded or verified {min(start + len(batch), len(manifest['images']))}/{len(manifest['images'])} demo photos.")


async def ensure_image_rows_and_publish(manifest: dict[str, Any]) -> None:
    await capture_visit_aggregate_baseline(manifest)
    connection = await connect_db("PropertyService")
    try:
        async with connection.transaction():
            property_image_rows = [
                image for image in manifest["images"] if image["kind"] == "property"
            ]
            room_image_rows = [image for image in manifest["images"] if image["kind"] == "room"]
            property_image_ids = [uuid.UUID(image["id"]) for image in property_image_rows]
            room_image_ids = [uuid.UUID(image["id"]) for image in room_image_rows]
            existing_property_images = await connection.fetch(
                "SELECT id, storage_path FROM property.property_images WHERE id = ANY($1::uuid[])",
                property_image_ids,
            )
            existing_room_images = await connection.fetch(
                "SELECT id, storage_path FROM property.room_images WHERE id = ANY($1::uuid[])",
                room_image_ids,
            )
            image_paths = {image["id"]: image["storage_path"] for image in manifest["images"]}
            if any(image_paths[str(row["id"])] != row["storage_path"] for row in existing_property_images + existing_room_images):
                raise RuntimeError("A deterministic image record is already attached to an unrelated storage path.")
            await connection.executemany(
                """
                INSERT INTO property.property_images
                    (id, property_id, storage_path, caption, display_order, is_cover)
                VALUES ($1, $2, $3, $4, $5, $6)
                ON CONFLICT (id) DO NOTHING
                """,
                [
                    (
                        uuid.UUID(image["id"]),
                        uuid.UUID(image["entity_id"]),
                        image["storage_path"],
                        image["caption"],
                        image["display_order"],
                        image["is_cover"],
                    )
                    for image in property_image_rows
                ],
            )
            await connection.executemany(
                """
                INSERT INTO property.room_images
                    (id, room_id, storage_path, caption, display_order)
                VALUES ($1, $2, $3, $4, $5)
                ON CONFLICT (id) DO NOTHING
                """,
                [
                    (
                        uuid.UUID(image["id"]),
                        uuid.UUID(image["entity_id"]),
                        image["storage_path"],
                        image["caption"],
                        image["display_order"],
                    )
                    for image in room_image_rows
                ],
            )
            await connection.execute(
                """
                UPDATE property.properties
                SET listing_status = 'PUBLISHED'::property.listing_status,
                    updated_at = now()
                WHERE id = ANY($1::uuid[])
                """,
                [uuid.UUID(row["id"]) for row in manifest["properties"]],
            )
            await connection.execute(
                """
                UPDATE property.rooms
                SET listing_status = 'PUBLISHED'::property.listing_status,
                    updated_at = now()
                WHERE property_id = ANY($1::uuid[])
                """,
                [uuid.UUID(row["id"]) for row in manifest["properties"]],
            )
        manifest["status"] = "listings_published"
        save_manifest(manifest)
    finally:
        await connection.close()
    await ensure_demo_visit_events(manifest)


async def ensure_demo_visit_events(manifest: dict[str, Any]) -> None:
    property_visit_ids = [
        deterministic_id("visit", f"{row['id']}:{visit_index}")
        for row in manifest["properties"]
        for visit_index in range(6 + row["property_index"] % 11)
    ]
    portal_visit_ids = [
        deterministic_id("portal-visit", str(visit_index))
        for visit_index in range(120)
    ]
    expected_property_delta = len(property_visit_ids)
    expected_portal_delta = len(portal_visit_ids)
    baseline = manifest.get("visit_aggregate_baseline")
    if not isinstance(baseline, dict):
        raise RuntimeError("The visit aggregate baseline is missing; refusing to seed visit events.")

    analytics_connection = await connect_db("AnalyticsService")
    try:
        current_portal_visits = int(await analytics_connection.fetchval(
            "SELECT portal_visit_count FROM analytics.v_visit_overview"
        ) or 0)
        current_property_visits = int(await analytics_connection.fetchval(
            "SELECT coalesce(sum(visit_count), 0) "
            "FROM analytics.v_property_visit_summary WHERE property_id = ANY($1::uuid[])",
            [uuid.UUID(row["id"]) for row in manifest["properties"]],
        ) or 0)
    finally:
        await analytics_connection.close()

    portal_delta = current_portal_visits - int(baseline["portal"])
    property_delta = current_property_visits - int(baseline["properties"])
    if (portal_delta, property_delta) == (expected_portal_delta, expected_property_delta):
        manifest["status"] = "visits_seeded"
        save_manifest(manifest)
        return
    if portal_delta != 0 or property_delta != 0:
        raise RuntimeError(
            "Visit aggregates changed unexpectedly since the seed baseline; "
            f"portal delta={portal_delta}, property delta={property_delta}. "
            "No visit events were added."
        )

    now = datetime.now(timezone.utc)
    events: list[tuple[uuid.UUID, uuid.UUID | None, datetime]] = []
    for property_row in manifest["properties"]:
        for visit_index in range(6 + property_row["property_index"] % 11):
            event_id = deterministic_id(
                "visit",
                f"{property_row['id']}:{visit_index}",
            )
            age = (property_row["property_index"] * 7 + visit_index * 11) % 60
            events.append((
                event_id,
                uuid.UUID(property_row["id"]),
                now - timedelta(days=age, hours=visit_index % 18),
            ))
    for visit_index in range(120):
        events.append((
            deterministic_id("portal-visit", str(visit_index)),
            None,
            now - timedelta(days=(visit_index * 13) % 90, hours=visit_index % 20),
        ))

    connection = await connect_db("PropertyService")
    try:
        async with connection.transaction():
            await connection.executemany(
                """
                INSERT INTO property.visit_events (event_id, property_id, created_at)
                VALUES ($1, $2, $3)
                """,
                events,
            )
    finally:
        await connection.close()
    manifest["status"] = "visits_seeded"
    save_manifest(manifest)


async def capture_visit_aggregate_baseline(manifest: dict[str, Any]) -> None:
    if "visit_aggregate_baseline" in manifest:
        return
    connection = await connect_db("AnalyticsService")
    try:
        property_ids = [uuid.UUID(row["id"]) for row in manifest["properties"]]
        portal_visits = await connection.fetchval(
            "SELECT portal_visit_count FROM analytics.v_visit_overview"
        )
        property_visits = await connection.fetchval(
            "SELECT coalesce(sum(visit_count), 0) "
            "FROM analytics.v_property_visit_summary WHERE property_id = ANY($1::uuid[])",
            property_ids,
        )
        manifest["visit_aggregate_baseline"] = {
            "portal": int(portal_visits or 0),
            "properties": int(property_visits or 0),
        }
        save_manifest(manifest)
    finally:
        await connection.close()


def booking_history(booking: dict[str, Any], user_ids: dict[str, str]) -> list[tuple[Any, ...]]:
    requested = booking["requested_at"]
    tenant_id = uuid.UUID(user_ids[booking["tenant_email"]])
    owner_id = uuid.UUID(user_ids[booking["owner_email"]])
    base = (booking["id"], None, "REQUESTED", tenant_id, "TENANT", "Demo scenario: booking request created.", requested)
    if booking["status"] == "REQUESTED":
        return [base]
    if booking["status"] in {"REJECTED", "CANCELLED"}:
        final = booking["status"]
        note = (
            "Demo scenario: owner declined the request."
            if final == "REJECTED"
            else "Demo scenario: tenant withdrew before approval."
        )
        return [
            base,
            (booking["id"], "REQUESTED", final, owner_id if final == "REJECTED" else tenant_id,
             "OWNER" if final == "REJECTED" else "TENANT", note, booking["updated_at"]),
        ]
    return [
        base,
        (booking["id"], "REQUESTED", "APPROVED_PENDING_PAYMENT", owner_id, "OWNER",
         "Demo scenario: owner approved the request.", requested + timedelta(hours=2)),
        (booking["id"], "APPROVED_PENDING_PAYMENT", "CONFIRMED", tenant_id, "TENANT",
         "Demo scenario: synthetic mock payment recorded.", requested + timedelta(hours=4)),
        (booking["id"], "CONFIRMED", "ACTIVE", owner_id, "OWNER",
         "Demo scenario: tenant checked in.", booking["moved_in_at"]),
        *(
            [(booking["id"], "ACTIVE", "COMPLETED", tenant_id, "TENANT",
              "Demo scenario: stay completed.", booking["completed_at"])]
            if booking["status"] == "COMPLETED"
            else []
        ),
    ]


async def ensure_bookings(manifest: dict[str, Any], user_ids: dict[str, str]) -> None:
    connection = await connect_db("BookingService")
    try:
        async with connection.transaction():
            booking_ids = [uuid.UUID(row["id"]) for row in manifest["bookings"]]
            existing_bookings = await connection.fetch(
                "SELECT id, tenant_id, owner_id, property_id, room_id, status::text AS status "
                "FROM booking.bookings WHERE id = ANY($1::uuid[])",
                booking_ids,
            )
            expected_bookings = {row["id"]: row for row in manifest["bookings"]}
            for existing in existing_bookings:
                planned = expected_bookings[str(existing["id"])]
                if (
                    str(existing["tenant_id"]) != user_ids[planned["tenant_email"]]
                    or str(existing["owner_id"]) != user_ids[planned["owner_email"]]
                    or str(existing["property_id"]) != planned["property_id"]
                    or str(existing["room_id"]) != planned["room_id"]
                    or existing["status"] != planned["status"]
                ):
                    raise RuntimeError("A deterministic booking ID is already occupied by unrelated data.")
            await connection.executemany(
                """
                INSERT INTO booking.bookings
                    (id, tenant_id, owner_id, property_id, room_id, beds_requested, status,
                     move_in_date, expected_move_out_date, monthly_rent_per_bed_paise,
                     total_monthly_rent_paise, booking_deposit_per_bed_paise,
                     total_booking_deposit_paise, security_deposit_per_bed_paise,
                     total_security_deposit_paise, tenant_message, owner_response_note,
                     cancellation_reason, requested_at, owner_responded_at, confirmed_at,
                     moved_in_at, cancelled_at, completed_at, created_at, updated_at)
                VALUES
                    ($1, $2, $3, $4, $5, $6, $7::booking.booking_status,
                     $8, $9, $10, $11, $12, $13, $14, $15, $16, $17, $18,
                     $19, $20, $21, $22, $23, $24, $25, $26)
                ON CONFLICT (id) DO NOTHING
                """,
                [
                    (
                        uuid.UUID(row["id"]),
                        uuid.UUID(user_ids[row["tenant_email"]]),
                        uuid.UUID(user_ids[row["owner_email"]]),
                        uuid.UUID(row["property_id"]),
                        uuid.UUID(row["room_id"]),
                        row["beds_requested"],
                        row["status"],
                        row["move_in_date"],
                        row["expected_move_out_date"],
                        row["monthly_rent_per_bed_paise"],
                        row["total_monthly_rent_paise"],
                        row["booking_deposit_per_bed_paise"],
                        row["total_booking_deposit_paise"],
                        row["security_deposit_per_bed_paise"],
                        row["total_security_deposit_paise"],
                        row["tenant_message"],
                        row["owner_response_note"],
                        row["cancellation_reason"],
                        row["requested_at"],
                        row["owner_responded_at"],
                        row["confirmed_at"],
                        row["moved_in_at"],
                        row["cancelled_at"],
                        row["completed_at"],
                        row["created_at"],
                        row["updated_at"],
                    )
                    for row in manifest["bookings"]
                ],
            )
            histories = [
                (
                    deterministic_id("booking-history", f"{row['id']}:{sequence}"),
                    uuid.UUID(row["id"]),
                    from_status,
                    to_status,
                    actor_user_id,
                    actor_role,
                    note,
                    created_at,
                )
                for row in manifest["bookings"]
                for sequence, (
                    _booking_id, from_status, to_status, actor_user_id, actor_role, note, created_at
                ) in enumerate(booking_history(row, user_ids))
            ]
            await connection.executemany(
                """
                INSERT INTO booking.booking_status_history
                    (id, booking_id, from_status, to_status, actor_user_id, actor_role, note, created_at)
                VALUES ($1, $2, $3::booking.booking_status, $4::booking.booking_status,
                        $5, $6::profile.app_role, $7, $8)
                ON CONFLICT (id) DO NOTHING
                """,
                histories,
            )
            paid_bookings = [
                row for row in manifest["bookings"] if row["status"] in {"ACTIVE", "COMPLETED"}
            ]
            payment_ids: dict[str, uuid.UUID] = {}
            for row in paid_bookings:
                payment_ids[row["id"]] = deterministic_id("payment", row["id"])
            await connection.executemany(
                """
                INSERT INTO booking.payments
                    (id, booking_id, provider, provider_order_id, provider_payment_id,
                     amount_paise, currency, status, paid_at, created_at, updated_at)
                VALUES ($1, $2, 'RAZORPAY', $3, $4, $5, 'INR',
                        'CAPTURED'::booking.payment_status, $6, $7, $6)
                ON CONFLICT (id) DO NOTHING
                """,
                [
                    (
                        payment_ids[row["id"]],
                        uuid.UUID(row["id"]),
                        f"demo_mock_order_{uuid.UUID(row['id']).hex}",
                        f"demo_mock_payment_{uuid.UUID(row['id']).hex}",
                        row["total_booking_deposit_paise"],
                        row["confirmed_at"],
                        row["requested_at"],
                    )
                    for row in paid_bookings
                ],
            )
            await connection.executemany(
                """
                INSERT INTO booking.payment_events
                    (id, payment_id, event_type, payload_redacted, signature_verified, processed_at, created_at)
                VALUES ($1, $2, 'demo.mock_payment.captured', $3::jsonb, false, $4, $4)
                ON CONFLICT (id) DO NOTHING
                """,
                [
                    (
                        deterministic_id("payment-event", row["id"]),
                        payment_ids[row["id"]],
                        json.dumps({
                            "demo_dataset": DATASET_ID,
                            "provider_call_made": False,
                            "synthetic": True,
                        }),
                        row["confirmed_at"],
                    )
                    for row in paid_bookings
                ],
            )
        manifest["status"] = "bookings_created"
        save_manifest(manifest)
    finally:
        await connection.close()


async def ensure_inventory(manifest: dict[str, Any]) -> None:
    connection = await connect_db("PropertyService")
    try:
        reservations = [
            row for row in manifest["bookings"] if row["status"] in {"ACTIVE", "COMPLETED"}
        ]
        async with connection.transaction():
            await connection.executemany(
                """
                INSERT INTO property.room_inventory_reservations
                    (id, room_id, booking_id, tenant_id, beds, status, expires_at,
                     converted_at, released_at, created_at, updated_at)
                VALUES ($1, $2, $3, $4, $5, $6::property.inventory_reservation_status,
                        $7, $8, $9, $10, $11)
                ON CONFLICT (id) DO NOTHING
                """,
                [
                    (
                        deterministic_id("reservation", row["id"]),
                        uuid.UUID(row["room_id"]),
                        uuid.UUID(row["id"]),
                        uuid.UUID(row["tenant_id"]),
                        row["beds_requested"],
                        "CONVERTED_TO_OCCUPANCY" if row["status"] == "ACTIVE" else "RELEASED",
                        row["confirmed_at"] + timedelta(minutes=30),
                        row["moved_in_at"],
                        row["completed_at"],
                        row["requested_at"],
                        row["completed_at"] or row["moved_in_at"],
                    )
                    for row in reservations
                ],
            )
        manifest["status"] = "inventory_consistent"
        save_manifest(manifest)
    finally:
        await connection.close()


async def ensure_complaints_and_reviews(
    manifest: dict[str, Any],
    user_ids: dict[str, str],
) -> None:
    connection = await connect_db("ComplaintService")
    try:
        active = [row for row in manifest["bookings"] if row["status"] == "ACTIVE"]
        completed = [row for row in manifest["bookings"] if row["status"] == "COMPLETED"]
        category_cycle = ("WIFI", "WATER", "MAINTENANCE", "CLEANLINESS", "ELECTRICITY")
        complaint_statuses = ("OPEN", "ACKNOWLEDGED", "IN_PROGRESS", "RESOLVED", "USER_CONFIRMED")
        complaint_rows: list[dict[str, Any]] = []
        history_rows: list[tuple[Any, ...]] = []
        for index, booking in enumerate(active[:10]):
            status = complaint_statuses[index % len(complaint_statuses)]
            created_at = booking["moved_in_at"] + timedelta(days=2 + index)
            category = category_cycle[index % len(category_cycle)]
            complaint_id = deterministic_id("complaint", booking["id"])
            complaint_rows.append({
                "id": complaint_id,
                "booking": booking,
                "status": status,
                "category": category,
                "priority": ("LOW", "MEDIUM", "HIGH")[index % 3],
                "created_at": created_at,
                "resolved_at": created_at + timedelta(days=2) if status in {"RESOLVED", "USER_CONFIRMED"} else None,
                "confirmed_at": created_at + timedelta(days=3) if status == "USER_CONFIRMED" else None,
            })
            statuses = ["OPEN"]
            if status in {"ACKNOWLEDGED", "IN_PROGRESS", "RESOLVED", "USER_CONFIRMED"}:
                statuses.append("ACKNOWLEDGED")
            if status in {"IN_PROGRESS", "RESOLVED", "USER_CONFIRMED"}:
                statuses.append("IN_PROGRESS")
            if status in {"RESOLVED", "USER_CONFIRMED"}:
                statuses.append("RESOLVED")
            if status == "USER_CONFIRMED":
                statuses.append("USER_CONFIRMED")
            previous = None
            for step, next_status in enumerate(statuses):
                actor_email = booking["tenant_email"] if next_status in {"OPEN", "USER_CONFIRMED"} else booking["owner_email"]
                actor_role = "TENANT" if actor_email == booking["tenant_email"] else "OWNER"
                history_rows.append((
                    deterministic_id("complaint-history", f"{complaint_id}:{step}"),
                    complaint_id,
                    previous,
                    next_status,
                    uuid.UUID(user_ids[actor_email]),
                    actor_role,
                    "Demo scenario: status update for dashboard walkthrough.",
                    created_at + timedelta(hours=step * 4),
                ))
                previous = next_status

        async with connection.transaction():
            await connection.executemany(
                """
                INSERT INTO complaint.complaints
                    (id, tenant_id, owner_id, property_id, room_id, booking_id, title, description,
                     category, predicted_category, priority, predicted_priority, sentiment,
                     predicted_sentiment, classification_confidence, classification_model_version,
                     classification_status, classification_attempts, classification_updated_at,
                     status, resolution_note, created_at, updated_at, acknowledged_at,
                     resolved_at, user_confirmed_at)
                VALUES
                    ($1, $2, $3, $4, $5, $6, $7, $8, $9::complaint.complaint_category,
                     $9::complaint.complaint_category, $10::complaint.complaint_priority,
                     $10::complaint.complaint_priority, 'NEUTRAL'::complaint.sentiment_label,
                     'NEUTRAL'::complaint.sentiment_label, 0.91, 'demo-seed',
                     'COMPLETED'::complaint.classification_status, 1, $11,
                     $12::complaint.complaint_status, $13, $14, $15, $16, $17, $18)
                ON CONFLICT (id) DO NOTHING
                """,
                [
                    (
                        item["id"],
                        uuid.UUID(user_ids[item["booking"]["tenant_email"]]),
                        uuid.UUID(user_ids[item["booking"]["owner_email"]]),
                        uuid.UUID(item["booking"]["property_id"]),
                        uuid.UUID(item["booking"]["room_id"]),
                        uuid.UUID(item["booking"]["id"]),
                        f"Demo: {item['category'].replace('_', ' ').title()} follow-up",
                        "Demo scenario: a tenant reported an issue and the owner response is recorded for the dashboard walkthrough.",
                        item["category"],
                        item["priority"],
                        item["created_at"],
                        item["status"],
                        "Demo scenario: issue addressed." if item["resolved_at"] else None,
                        item["created_at"],
                        item["created_at"],
                        item["created_at"] if item["status"] in {"ACKNOWLEDGED", "IN_PROGRESS", "RESOLVED", "USER_CONFIRMED"} else None,
                        item["resolved_at"],
                        item["confirmed_at"],
                    )
                    for item in complaint_rows
                ],
            )
            await connection.executemany(
                """
                INSERT INTO complaint.complaint_status_history
                    (id, complaint_id, from_status, to_status, actor_user_id, actor_role, note, created_at)
                VALUES ($1, $2, $3::complaint.complaint_status, $4::complaint.complaint_status,
                        $5, $6::profile.app_role, $7, $8)
                ON CONFLICT (id) DO NOTHING
                """,
                history_rows,
            )
            await connection.executemany(
                """
                INSERT INTO complaint.reviews
                    (id, booking_id, tenant_id, property_id, overall_rating,
                     cleanliness_rating, food_rating, wifi_rating, maintenance_rating,
                     location_rating, comment, moderation_status, created_at, updated_at)
                VALUES ($1, $2, $3, $4, $5, $6, $7, $8, $9, $10, $11,
                        'VISIBLE'::complaint.review_moderation_status, $12, $12)
                ON CONFLICT (booking_id) DO NOTHING
                """,
                [
                    (
                        deterministic_id("review", booking["id"]),
                        uuid.UUID(booking["id"]),
                        uuid.UUID(user_ids[booking["tenant_email"]]),
                        uuid.UUID(booking["property_id"]),
                        (4, 5, 4, 3, 5, 4, 5, 4)[index],
                        4,
                        4 if index % 2 == 0 else None,
                        4,
                        4,
                        5 if index % 3 else 4,
                        "Demo scenario: a clean, comfortable stay with helpful communication.",
                        booking["completed_at"],
                    )
                    for index, booking in enumerate(completed)
                ],
            )
        manifest["status"] = "complaints_and_reviews_created"
        save_manifest(manifest)
    finally:
        await connection.close()


async def verify_seed(
    client: httpx.AsyncClient,
    base_url: str,
    api_key: str,
    manifest: dict[str, Any],
) -> dict[str, int]:
    report: dict[str, int] = {}
    property_visit_ids = [
        deterministic_id("visit", f"{row['id']}:{visit_index}")
        for row in manifest["properties"]
        for visit_index in range(6 + row["property_index"] % 11)
    ]
    portal_visit_ids = [
        deterministic_id("portal-visit", str(visit_index))
        for visit_index in range(120)
    ]
    checks = (
        ("AuthenticationService", "profiles", "SELECT count(*) FROM profile.user_profiles WHERE id = ANY($1::uuid[])", [uuid.UUID(value) for value in manifest.get("account_ids", {}).values()]),
        ("PropertyService", "properties", "SELECT count(*) FROM property.properties WHERE id = ANY($1::uuid[])", [uuid.UUID(row["id"]) for row in manifest["properties"]]),
        ("PropertyService", "published_properties", "SELECT count(*) FROM property.properties WHERE id = ANY($1::uuid[]) AND listing_status = 'PUBLISHED'", [uuid.UUID(row["id"]) for row in manifest["properties"]]),
        ("PropertyService", "rooms", "SELECT count(*) FROM property.rooms WHERE id = ANY($1::uuid[])", [uuid.UUID(row["id"]) for row in manifest["rooms"]]),
        ("PropertyService", "published_rooms", "SELECT count(*) FROM property.rooms WHERE id = ANY($1::uuid[]) AND listing_status = 'PUBLISHED'", [uuid.UUID(row["id"]) for row in manifest["rooms"]]),
        ("PropertyService", "property_images", "SELECT count(*) FROM property.property_images WHERE id = ANY($1::uuid[])", [uuid.UUID(row["id"]) for row in manifest["images"] if row["kind"] == "property"]),
        ("PropertyService", "room_images", "SELECT count(*) FROM property.room_images WHERE id = ANY($1::uuid[])", [uuid.UUID(row["id"]) for row in manifest["images"] if row["kind"] == "room"]),
        ("BookingService", "bookings", "SELECT count(*) FROM booking.bookings WHERE id = ANY($1::uuid[])", [uuid.UUID(row["id"]) for row in manifest["bookings"]]),
        ("BookingService", "payments", "SELECT count(*) FROM booking.payments WHERE booking_id = ANY($1::uuid[])", [uuid.UUID(row["id"]) for row in manifest["bookings"] if row["status"] in {"ACTIVE", "COMPLETED"}]),
        ("BookingService", "synthetic_payments", "SELECT count(*) FROM booking.payments WHERE booking_id = ANY($1::uuid[]) AND provider_order_id LIKE 'demo_mock_order_%' AND provider_payment_id LIKE 'demo_mock_payment_%'", [uuid.UUID(row["id"]) for row in manifest["bookings"] if row["status"] in {"ACTIVE", "COMPLETED"}]),
        ("BookingService", "synthetic_payment_events", "SELECT count(*) FROM booking.payment_events e JOIN booking.payments p ON p.id = e.payment_id WHERE p.booking_id = ANY($1::uuid[]) AND e.event_type = 'demo.mock_payment.captured' AND e.payload_redacted->>'provider_call_made' = 'false' AND e.payload_redacted->>'synthetic' = 'true'", [uuid.UUID(row["id"]) for row in manifest["bookings"] if row["status"] in {"ACTIVE", "COMPLETED"}]),
        ("PropertyService", "reservations", "SELECT count(*) FROM property.room_inventory_reservations WHERE booking_id = ANY($1::uuid[])", [uuid.UUID(row["id"]) for row in manifest["bookings"] if row["status"] in {"ACTIVE", "COMPLETED"}]),
        ("ComplaintService", "complaints", "SELECT count(*) FROM complaint.complaints WHERE id = ANY($1::uuid[])", [deterministic_id("complaint", row["id"]) for row in manifest["bookings"] if row["status"] == "ACTIVE"][:10]),
        ("ComplaintService", "reviews", "SELECT count(*) FROM complaint.reviews WHERE booking_id = ANY($1::uuid[])", [uuid.UUID(row["id"]) for row in manifest["bookings"] if row["status"] == "COMPLETED"]),
    )
    for service, label, query, values in checks:
        connection = await connect_db(service)
        try:
            report[label] = int(await connection.fetchval(query, values))
        finally:
            await connection.close()
    connection = await connect_db("BookingService")
    try:
        booking_ids = [uuid.UUID(row["id"]) for row in manifest["bookings"]]
        for status in ("REQUESTED", "REJECTED", "ACTIVE", "COMPLETED", "CANCELLED"):
            report[f"bookings_{status.lower()}"] = int(await connection.fetchval(
                "SELECT count(*) FROM booking.bookings "
                "WHERE id = ANY($1::uuid[]) AND status = $2::booking.booking_status",
                booking_ids,
                status,
            ))
    finally:
        await connection.close()
    connection = await connect_db("PropertyService")
    try:
        room_ids = [uuid.UUID(row["id"]) for row in manifest["rooms"]]
        room_image_rows = await connection.fetch(
            "SELECT room_id, count(*) AS image_count FROM property.room_images "
            "WHERE room_id = ANY($1::uuid[]) GROUP BY room_id",
            room_ids,
        )
        actual_room_images = {str(row["room_id"]): int(row["image_count"]) for row in room_image_rows}
        expected_room_images = {
            row["id"]: row["image_count"] for row in manifest["rooms"]
        }
        if actual_room_images != expected_room_images:
            raise RuntimeError("Seeded room galleries do not match the variable photo counts in the manifest.")
        report["rooms_with_expected_images"] = len(actual_room_images)

        property_ids = [uuid.UUID(row["id"]) for row in manifest["properties"]]
        property_image_rows = await connection.fetch(
            "SELECT property_id, count(*) AS image_count FROM property.property_images "
            "WHERE property_id = ANY($1::uuid[]) GROUP BY property_id",
            property_ids,
        )
        actual_property_images = {
            str(row["property_id"]): int(row["image_count"]) for row in property_image_rows
        }
        expected_property_images = {row["id"]: 2 for row in manifest["properties"]}
        if actual_property_images != expected_property_images:
            raise RuntimeError("Seeded property galleries do not contain the planned two images each.")
        report["properties_with_expected_images"] = len(actual_property_images)

        reservations = await connection.fetch(
            "SELECT booking_id, room_id, tenant_id, beds, status::text AS status "
            "FROM property.room_inventory_reservations "
            "WHERE booking_id = ANY($1::uuid[])",
            [uuid.UUID(row["id"]) for row in manifest["bookings"] if row["status"] in {"ACTIVE", "COMPLETED"}],
        )
        expected_reservations = {
            row["id"]: (
                row["room_id"],
                row["tenant_id"],
                row["beds_requested"],
                "CONVERTED_TO_OCCUPANCY" if row["status"] == "ACTIVE" else "RELEASED",
            )
            for row in manifest["bookings"]
            if row["status"] in {"ACTIVE", "COMPLETED"}
        }
        actual_reservations = {
            str(row["booking_id"]): (
                str(row["room_id"]),
                str(row["tenant_id"]),
                int(row["beds"]),
                row["status"],
            )
            for row in reservations
        }
        if actual_reservations != expected_reservations:
            raise RuntimeError("Seeded inventory reservations do not match the planned booking lifecycle.")

        room_rows = await connection.fetch(
            "SELECT id, occupied_beds, reserved_beds FROM property.rooms WHERE id = ANY($1::uuid[])",
            room_ids,
        )
        expected_occupied: dict[str, int] = {}
        for booking in manifest["bookings"]:
            if booking["status"] == "ACTIVE":
                room_id = booking["room_id"]
                expected_occupied[room_id] = (
                    expected_occupied.get(room_id, 0) + booking["beds_requested"]
                )
        if any(
            int(row["occupied_beds"]) != expected_occupied.get(str(row["id"]), 0)
            or int(row["reserved_beds"]) != 0
            for row in room_rows
        ):
            raise RuntimeError("Room occupancy counters do not match active demo bookings.")
    finally:
        await connection.close()
    baseline = manifest.get("visit_aggregate_baseline")
    if not isinstance(baseline, dict):
        raise RuntimeError("The visit aggregate baseline is missing; refusing to claim visit verification.")
    connection = await connect_db("AnalyticsService")
    try:
        current_portal_visits = int(await connection.fetchval(
            "SELECT portal_visit_count FROM analytics.v_visit_overview"
        ) or 0)
        current_property_visits = int(await connection.fetchval(
            "SELECT coalesce(sum(visit_count), 0) "
            "FROM analytics.v_property_visit_summary WHERE property_id = ANY($1::uuid[])",
            [uuid.UUID(row["id"]) for row in manifest["properties"]],
        ) or 0)
        report["portal_visit_delta"] = current_portal_visits - int(baseline["portal"])
        report["property_visit_delta"] = current_property_visits - int(baseline["properties"])
    finally:
        await connection.close()
    if any(not image.get("uploaded") for image in manifest["images"]):
        raise RuntimeError("At least one planned image is not recorded as uploaded.")
    if any(image_asset_path(image).stat().st_size != image["size_bytes"] for image in manifest["images"]):
        raise RuntimeError("A local image no longer matches its saved size.")
    if base_url and api_key:
        headers = {"apikey": api_key, "Authorization": f"Bearer {api_key}"}
        bucket_name = load_env("PropertyService").get("PROPERTY_MEDIA_BUCKET", "property-media")
        prefix = f"demo/{DATASET_ID}/"
        paths = await storage_prefix_paths(client, base_url, api_key, bucket_name, prefix)
        report["storage_objects"] = len(paths)
        expected_paths = {image["storage_path"] for image in manifest["images"]}
        if paths != expected_paths:
            raise RuntimeError("Supabase Storage paths do not match the image attribution manifest.")
        representative_images = [
            next(image for image in manifest["images"] if image["kind"] == kind)
            for kind in ("property", "room")
        ]
        for image in representative_images:
            path = quote(image["storage_path"], safe="/")
            sign = await client.post(
                f"{base_url}/storage/v1/object/sign/{quote(bucket_name, safe='')}/{path}",
                headers=headers,
                json={"expiresIn": 300},
            )
            sign.raise_for_status()
            signed_path = sign.json().get("signedURL") or sign.json().get("signedUrl")
            if not isinstance(signed_path, str) or not signed_path:
                raise RuntimeError("Supabase Storage did not return a signed URL for a seeded image.")
            image_response = await client.get(resolve_signed_storage_url(base_url, signed_path))
            image_response.raise_for_status()
            if hashlib.sha256(image_response.content).hexdigest() != image["sha256"]:
                raise RuntimeError("A signed image URL returned bytes that do not match the source manifest.")
    expected = {
        "profiles": 47,
        "properties": 150,
        "published_properties": 150,
        "rooms": 450,
        "published_rooms": 450,
        "property_images": 300,
        "room_images": 912,
        "property_visit_delta": len(property_visit_ids),
        "portal_visit_delta": len(portal_visit_ids),
        "bookings": 55,
        "payments": 20,
        "synthetic_payments": 20,
        "synthetic_payment_events": 20,
        "reservations": 20,
        "bookings_requested": 20,
        "bookings_rejected": 10,
        "bookings_active": 12,
        "bookings_completed": 8,
        "bookings_cancelled": 5,
        "rooms_with_expected_images": 450,
        "properties_with_expected_images": 150,
        "complaints": 10,
        "reviews": 8,
        "storage_objects": ASSET_TARGET_COUNT,
    }
    for key, count in expected.items():
        if report.get(key) != count:
            raise RuntimeError(f"Demo verification mismatch for {key}: got {report.get(key)}, expected {count}.")
    manifest["verified_counts"] = report
    manifest["verified_at"] = datetime.now(timezone.utc).isoformat()
    manifest["status"] = "verified"
    save_manifest(manifest)
    return report


async def seed(args: argparse.Namespace) -> None:
    base_url, api_key, project_ref = supabase_config()
    if project_ref != EXPECTED_PROJECT_REF or args.confirm_project != project_ref:
        raise RuntimeError(
            "Project confirmation did not match the expected Supabase project. No cloud writes were attempted."
        )
    had_manifest = MANIFEST_PATH.exists()
    manifest = load_manifest()
    async with httpx.AsyncClient(timeout=60, follow_redirects=True) as client:
        storage_count, storage_bytes, buckets = await storage_inventory(client, base_url, api_key)
        bucket_name = load_env("PropertyService").get("PROPERTY_MEDIA_BUCKET", "property-media")
        existing_demo_paths = await storage_prefix_paths(
            client,
            base_url,
            api_key,
            bucket_name,
            f"demo/{DATASET_ID}/",
        )
        if existing_demo_paths and not had_manifest:
            raise RuntimeError(
                "The reserved demo storage prefix already contains objects without a matching manifest."
            )
        maximum_budget = ASSET_TARGET_COUNT * MAX_IMAGE_BYTES
        if storage_bytes + maximum_budget > MINIMUM_FREE_STORAGE_BUDGET:
            raise RuntimeError(
                "The maximum image-size estimate exceeds the 900 MiB safety budget. "
                "No demo accounts, records, or object writes were attempted."
            )
        print(
            f"Storage preflight: {storage_count} existing objects, {storage_bytes} bytes across "
            f"{len(buckets)} bucket(s); maximum demo image estimate {maximum_budget} bytes."
        )
        if not manifest.get("images"):
            targets = len(manifest["image_targets"])
            print(f"Preparing {targets} licensed Openverse images before any Supabase writes.")
            await prepare_images(client, manifest, args.assets_dir, manifest)
        budget = sum(item["size_bytes"] for item in manifest["images"])
        if storage_bytes + budget > MINIMUM_FREE_STORAGE_BUDGET:
            raise RuntimeError(
                "The conservative image upload estimate exceeds the 900 MiB safety budget. "
                "No new Supabase records have been created."
            )
        print(
            f"Prepared image total: {budget} bytes across {len(manifest['images'])} images."
        )
        if args.prepare_only:
            print("Preparation complete; no Supabase data or object writes were made.")
            return

        existing_auth = await admin_users(client, base_url, api_key)
        expected_emails = {row["email"].lower() for row in manifest["users"]}
        collisions = [
            email for email in expected_emails
            if email in existing_auth and (existing_auth[email].get("app_metadata") or {}).get("demo_dataset") != DATASET_ID
        ]
        if collisions:
            raise RuntimeError("At least one planned demo email collides with an unmarked Auth account.")
        credentials = args.credentials_path
        user_ids = await ensure_accounts(
            client,
            base_url,
            api_key,
            manifest["users"],
            credentials,
            manifest,
        )
        for booking in manifest["bookings"]:
            booking["tenant_id"] = user_ids[booking["tenant_email"]]
            booking["owner_id"] = user_ids[booking["owner_email"]]

        await ensure_property_rows(manifest, user_ids)
        await upload_assets(client, base_url, api_key, manifest)
        await ensure_image_rows_and_publish(manifest)
        await ensure_bookings(manifest, user_ids)
        await ensure_inventory(manifest)
        await ensure_complaints_and_reviews(manifest, user_ids)
        report = await verify_seed(client, base_url, api_key, manifest)
        print("Verified demo seed counts:")
        for key, count in report.items():
            print(f"  {key}: {count}")
        print(f"Private credentials: {credentials}")
        print(f"Attribution and resumable manifest: {MANIFEST_PATH}")


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description="Seed the approved, non-destructive LIV demo dataset into Supabase."
    )
    parser.add_argument("--confirm-project", required=True, help="Must exactly match the expected Supabase project ref.")
    parser.add_argument("--assets-dir", type=Path, default=DEFAULT_ASSETS_DIR)
    parser.add_argument("--credentials-path", type=Path, default=DEFAULT_CREDENTIALS_PATH)
    parser.add_argument("--prepare-only", action="store_true", help="Download licensed assets and check storage; do not create cloud records.")
    return parser.parse_args()


if __name__ == "__main__":
    try:
        asyncio.run(seed(parse_args()))
    except Exception as error:
        print(f"Demo seed stopped: {error}", file=sys.stderr)
        raise SystemExit(1) from error
