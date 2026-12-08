import asyncio
import csv
import json
import tempfile
import unittest
from collections import Counter
from pathlib import Path
from unittest.mock import AsyncMock, patch

import demo_seed


class DemoSeedPlanTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.plan = demo_seed.build_plan()

    def test_account_and_property_distribution(self):
        role_counts = Counter(user["role"] for user in self.plan["users"])
        self.assertEqual(role_counts, {"TENANT": 25, "OWNER": 20, "ADMIN": 2})

        property_counts = Counter(
            (row["city"], row["property_type"])
            for row in self.plan["properties"]
        )
        for city in ("Hyderabad", "Bengaluru", "Chennai"):
            self.assertEqual(property_counts[(city, "HOSTEL")], 25)
            self.assertEqual(property_counts[(city, "FLAT")], 25)

        rooms_per_property = Counter(row["property_id"] for row in self.plan["rooms"])
        self.assertEqual(len(self.plan["properties"]), 150)
        self.assertEqual(len(self.plan["rooms"]), 450)
        self.assertEqual(set(rooms_per_property.values()), {3})

    def test_variable_gallery_counts_match_declared_image_total(self):
        room_counts = Counter(row["image_count"] for row in self.plan["rooms"])
        property_images = sum(row["kind"] == "property" for row in self.plan["image_targets"])
        room_images = sum(row["kind"] == "room" for row in self.plan["image_targets"])

        self.assertTrue({2, 3, 5}.issubset(room_counts))
        self.assertEqual(property_images, 300)
        self.assertEqual(room_images, 912)
        self.assertEqual(len(self.plan["image_targets"]), demo_seed.ASSET_TARGET_COUNT)

    def test_booking_statuses_and_stay_dates_are_coherent(self):
        status_counts = Counter(row["status"] for row in self.plan["bookings"])
        self.assertEqual(
            status_counts,
            {"REQUESTED": 20, "REJECTED": 10, "ACTIVE": 12, "COMPLETED": 8, "CANCELLED": 5},
        )

        today = demo_seed.datetime.now(demo_seed.timezone.utc).date()
        for booking in self.plan["bookings"]:
            if booking["status"] == "ACTIVE":
                self.assertLessEqual(booking["move_in_date"], today)
                self.assertGreater(booking["expected_move_out_date"], today)
                self.assertEqual(booking["updated_at"], booking["moved_in_at"])
            elif booking["status"] == "COMPLETED":
                self.assertLessEqual(booking["expected_move_out_date"], today)
                self.assertEqual(booking["completed_at"], booking["updated_at"])

    def test_deterministic_ids_and_freshness_ages(self):
        first = self.plan["properties"][0]
        self.assertEqual(
            first["id"],
            str(demo_seed.deterministic_id("property", first["key"])),
        )
        self.assertEqual(
            demo_seed.deterministic_id("property", first["key"]),
            demo_seed.deterministic_id("property", first["key"]),
        )
        self.assertNotEqual(
            demo_seed.deterministic_id("property", first["key"]),
            demo_seed.deterministic_id("room", first["key"]),
        )

        age_days = {
            (demo_seed.datetime.now(demo_seed.timezone.utc) - row["verified_at"]).days
            for row in self.plan["properties"]
        }
        self.assertEqual(age_days, {10, 38, 60})


class DemoSeedSafetyTests(unittest.TestCase):
    def test_signed_storage_url_resolves_storage_api_prefix(self):
        base_url = "https://example.supabase.co"
        self.assertEqual(
            demo_seed.resolve_signed_storage_url(base_url, "/object/sign/bucket/image.jpg?token=redacted"),
            f"{base_url}/storage/v1/object/sign/bucket/image.jpg?token=redacted",
        )
        self.assertEqual(
            demo_seed.resolve_signed_storage_url(base_url, "/storage/v1/object/sign/bucket/image.jpg"),
            f"{base_url}/storage/v1/object/sign/bucket/image.jpg",
        )
        self.assertEqual(
            demo_seed.resolve_signed_storage_url(base_url, "https://cdn.example/image.jpg"),
            "https://cdn.example/image.jpg",
        )

    def test_license_filter_accepts_attribution_licenses_only(self):
        self.assertTrue(demo_seed.is_allowed_license("by"))
        self.assertTrue(demo_seed.is_allowed_license("by-sa"))
        self.assertTrue(demo_seed.is_allowed_license("cc0"))
        self.assertTrue(demo_seed.is_allowed_license("pdm"))
        self.assertFalse(demo_seed.is_allowed_license("by-nc"))
        self.assertFalse(demo_seed.is_allowed_license("by-nd"))
        self.assertFalse(demo_seed.is_allowed_license("All rights reserved"))

    def test_attribution_caption_is_bounded_and_includes_source_and_license(self):
        caption = demo_seed.attribution_caption(
            {
                "title": "A demo hostel room",
                "creator": "Photographer Name",
                "license": "CC BY-SA 4.0",
                "source_page": "https://www.flickr.com/photos/example/123",
            },
        )
        self.assertLessEqual(len(caption), 200)
        self.assertIn("A demo hostel room", caption)
        self.assertIn("Photographer Name", caption)
        self.assertIn("CC BY-SA 4.0", caption)
        self.assertIn("https://www.flickr.com/photos/example/123", caption)

    def test_openverse_license_labels_and_flickr_host_allowlist(self):
        self.assertEqual(demo_seed.openverse_license_name("by", "4.0"), "CC BY 4.0")
        self.assertEqual(demo_seed.openverse_license_name("by-sa", "2.0"), "CC BY-SA 2.0")
        self.assertTrue(demo_seed.is_allowed_license_url(
            "by-sa", "https://creativecommons.org/licenses/by-sa/2.0/"
        ))
        self.assertTrue(demo_seed.is_allowed_license_url(
            "cc0", "https://creativecommons.org/publicdomain/zero/1.0/"
        ))
        self.assertFalse(demo_seed.is_allowed_license_url(
            "by-sa", "https://creativecommons.org/licenses/by-nc/4.0/"
        ))
        self.assertTrue(demo_seed.is_flickr_image_url("https://live.staticflickr.com/1/image.jpg"))
        self.assertFalse(demo_seed.is_flickr_image_url("https://staticflickr.com.attacker.test/image.jpg"))
        self.assertTrue(demo_seed.is_flickr_page_url("https://www.flickr.com/photos/creator/123"))
        self.assertFalse(demo_seed.is_flickr_page_url("https://flickr.com.attacker.test/photos/1"))

    def test_openverse_discovery_uses_allowed_source_and_resumes_pagination(self):
        class FakeResponse:
            def raise_for_status(self):
                return None

            def json(self):
                return {
                    "page_count": 1,
                    "results": [{
                        "id": "new-source-id",
                        "title": "A licensed room",
                        "source": "flickr",
                        "provider": "flickr",
                        "license": "by-sa",
                        "license_version": "2.0",
                        "license_url": "https://creativecommons.org/licenses/by-sa/2.0/",
                        "foreign_landing_url": "https://www.flickr.com/photos/artist/123",
                        "url": "https://live.staticflickr.com/1/2_image_b.jpg",
                        "creator": "Image Artist",
                        "creator_url": "https://www.flickr.com/photos/artist/",
                        "detail_url": "https://api.openverse.org/v1/images/new-source-id/",
                    }],
                }

        class FakeClient:
            def __init__(self):
                self.requests = []

            async def get(self, url, *, params, headers):
                self.requests.append({"url": url, "params": params, "headers": headers})
                return FakeResponse()

        existing = [
            {"source_id": f"existing-{index}"}
            for index in range(300)
        ]
        manifest = {"source_candidates": existing}
        client = FakeClient()
        with tempfile.TemporaryDirectory() as directory:
            with patch.object(demo_seed, "MANIFEST_PATH", Path(directory) / "manifest.json"):
                with patch("demo_seed.asyncio.sleep", new=AsyncMock()):
                    candidates = asyncio.run(
                        demo_seed.discover_openverse_assets(client, 1, manifest)
                    )

        self.assertEqual(len(client.requests), 1)
        self.assertEqual(client.requests[0]["params"]["source"], "flickr")
        self.assertEqual(client.requests[0]["params"]["page_size"], 20)
        self.assertEqual(client.requests[0]["params"]["license"], "by,by-sa,cc0,pdm")
        self.assertEqual(candidates[-1]["license"], "CC BY-SA 2.0")
        self.assertEqual(manifest["source_search_index"], 1)
        self.assertEqual(manifest["completed_source_searches"], [demo_seed.ASSET_SEARCHES[0]])

    def test_openverse_resumes_malformed_search_index_at_next_unsearched_term(self):
        class FakeResponse:
            def raise_for_status(self):
                return None

            def json(self):
                return {
                    "page_count": 1,
                    "results": [{
                        "id": "resumed-source-id",
                        "title": "A licensed room",
                        "source": "flickr",
                        "provider": "flickr",
                        "license": "by-sa",
                        "license_version": "2.0",
                        "license_url": "https://creativecommons.org/licenses/by-sa/2.0/",
                        "foreign_landing_url": "https://www.flickr.com/photos/artist/123",
                        "url": "https://live.staticflickr.com/1/2_image_b.jpg",
                        "creator": "Image Artist",
                        "detail_url": "https://api.openverse.org/v1/images/resumed-source-id/",
                    }],
                }

        class FakeClient:
            def __init__(self):
                self.requests = []

            async def get(self, url, *, params, headers):
                self.requests.append({"url": url, "params": params, "headers": headers})
                return FakeResponse()

        manifest = {
            "source_candidates": [
                {"source_id": f"existing-{index}", "search": demo_seed.ASSET_SEARCHES[0]}
                for index in range(300)
            ],
            "source_search_index": len(demo_seed.ASSET_SEARCHES) + 6,
            "source_next_page": 6,
        }
        client = FakeClient()
        with tempfile.TemporaryDirectory() as directory:
            with patch.object(demo_seed, "MANIFEST_PATH", Path(directory) / "manifest.json"):
                with patch("demo_seed.asyncio.sleep", new=AsyncMock()):
                    asyncio.run(demo_seed.discover_openverse_assets(client, 1, manifest))

        self.assertEqual(len(client.requests), 1)
        self.assertEqual(client.requests[0]["params"]["q"], demo_seed.ASSET_SEARCHES[1])

    def test_openverse_advances_to_each_search_term_after_its_last_page(self):
        class FakeResponse:
            def __init__(self, source_id):
                self.source_id = source_id

            def raise_for_status(self):
                return None

            def json(self):
                return {
                    "page_count": 1,
                    "results": [{
                        "id": self.source_id,
                        "title": "A licensed room",
                        "source": "flickr",
                        "provider": "flickr",
                        "license": "by-sa",
                        "license_version": "2.0",
                        "license_url": "https://creativecommons.org/licenses/by-sa/2.0/",
                        "foreign_landing_url": f"https://www.flickr.com/photos/artist/{self.source_id}",
                        "url": "https://live.staticflickr.com/1/2_image_b.jpg",
                        "creator": "Image Artist",
                        "detail_url": f"https://api.openverse.org/v1/images/{self.source_id}/",
                    }],
                }

        class FakeClient:
            def __init__(self):
                self.requests = []

            async def get(self, url, *, params, headers):
                self.requests.append({"url": url, "params": params, "headers": headers})
                return FakeResponse(f"source-{len(self.requests)}")

        client = FakeClient()
        manifest = {}
        with tempfile.TemporaryDirectory() as directory:
            with patch.object(demo_seed, "MANIFEST_PATH", Path(directory) / "manifest.json"):
                with patch("demo_seed.asyncio.sleep", new=AsyncMock()):
                    candidates = asyncio.run(
                        demo_seed.discover_openverse_assets(client, 1, manifest)
                    )

        self.assertEqual(len(candidates), len(demo_seed.ASSET_SEARCHES))
        self.assertEqual(
            [request["params"]["q"] for request in client.requests],
            list(demo_seed.ASSET_SEARCHES),
        )
        self.assertEqual(
            manifest["completed_source_searches"],
            sorted(demo_seed.ASSET_SEARCHES),
        )

    def test_download_asset_retries_transient_server_error(self):
        image_url = "https://live.staticflickr.com/1/2_image_b.jpg"

        class FakeResponse:
            def __init__(self, status_code):
                self.status_code = status_code
                self.headers = {"content-type": "image/jpeg"}
                self.url = image_url
                self.content = b"jpeg-image-bytes"

            def raise_for_status(self):
                if self.status_code >= 400:
                    raise AssertionError(f"Unexpected status failure: {self.status_code}")

        class FakeClient:
            def __init__(self):
                self.calls = 0

            async def get(self, url, *, headers):
                self.calls += 1
                return FakeResponse(500 if self.calls == 1 else 200)

        client = FakeClient()
        source = {
            "source_id": "transient-source",
            "download_url": image_url,
            "extension": ".jpg",
        }
        with tempfile.TemporaryDirectory() as directory:
            with patch("demo_seed.asyncio.sleep", new=AsyncMock()) as sleep:
                result = asyncio.run(
                    demo_seed.download_asset(client, source, Path(directory))
                )

        self.assertEqual(client.calls, 2)
        sleep.assert_awaited_once_with(1)
        self.assertIsNotNone(result)
        self.assertEqual(result["size_bytes"], len(b"jpeg-image-bytes"))

    def test_download_asset_skips_source_after_repeated_server_errors(self):
        image_url = "https://live.staticflickr.com/1/2_image_b.jpg"

        class FakeResponse:
            status_code = 503
            headers = {}
            url = image_url
            content = b""

            def raise_for_status(self):
                raise AssertionError("Server errors should be retried before raising.")

        class FakeClient:
            def __init__(self):
                self.calls = 0

            async def get(self, url, *, headers):
                self.calls += 1
                return FakeResponse()

        client = FakeClient()
        source = {
            "source_id": "unavailable-source",
            "download_url": image_url,
            "extension": ".jpg",
        }
        with tempfile.TemporaryDirectory() as directory:
            with patch("demo_seed.asyncio.sleep", new=AsyncMock()) as sleep:
                result = asyncio.run(
                    demo_seed.download_asset(client, source, Path(directory))
                )

        self.assertIsNone(result)
        self.assertEqual(client.calls, 3)
        self.assertEqual(
            [call.args[0] for call in sleep.await_args_list],
            [1, 2],
        )

    def test_openverse_daily_budget_stops_before_another_request(self):
        class FakeClient:
            async def get(self, *args, **kwargs):
                raise AssertionError("The daily budget should stop before a request.")

        manifest = {
            "openverse_api_usage": {
                "date": demo_seed.datetime.now(demo_seed.timezone.utc).date().isoformat(),
                "requests": demo_seed.OPENVERSE_DAILY_REQUEST_LIMIT,
            },
        }
        with tempfile.TemporaryDirectory() as directory:
            with patch.object(demo_seed, "MANIFEST_PATH", Path(directory) / "manifest.json"):
                with self.assertRaisesRegex(RuntimeError, "daily request budget"):
                    asyncio.run(demo_seed.discover_openverse_assets(FakeClient(), 1, manifest))

    def test_existing_unrelated_credentials_are_not_overwritten(self):
        user = demo_seed.expected_users()[0]
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "credentials.csv"
            original = "email,full_name,role,password\nother@example.com,Other,TENANT,unchanged\n"
            path.write_text(original, encoding="utf-8")
            with self.assertRaisesRegex(RuntimeError, "unrelated rows"):
                demo_seed.write_credentials(path, [user], {})
            self.assertEqual(path.read_text(encoding="utf-8"), original)

    def test_existing_accounts_without_password_file_are_not_rotated(self):
        user = demo_seed.expected_users()[0]
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "credentials.csv"
            with self.assertRaisesRegex(RuntimeError, "credential file is missing"):
                demo_seed.write_credentials(path, [user], {user["email"]: {"id": "existing"}})
            self.assertFalse(path.exists())

    def test_duplicate_credential_rows_are_rejected(self):
        user = demo_seed.expected_users()[0]
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "credentials.csv"
            with path.open("w", encoding="utf-8", newline="") as stream:
                writer = csv.DictWriter(stream, fieldnames=("email", "full_name", "role", "password"))
                writer.writeheader()
                row = {**user, "password": "temporary-test-value"}
                writer.writerow(row)
                writer.writerow(row)
            with self.assertRaisesRegex(RuntimeError, "duplicate email rows"):
                demo_seed.write_credentials(path, [user], {})

    def test_wrong_project_manifest_is_refused(self):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "manifest.json"
            path.write_text(json.dumps({
                "dataset_id": demo_seed.DATASET_ID,
                "target_project": "unexpected-project",
            }), encoding="utf-8")
            with patch.object(demo_seed, "MANIFEST_PATH", path):
                with self.assertRaisesRegex(RuntimeError, "different dataset or Supabase project"):
                    demo_seed.load_manifest()


if __name__ == "__main__":
    unittest.main()
