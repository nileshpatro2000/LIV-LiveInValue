import asyncio

import httpx

from app.integrations.supabase_storage import SupabaseStorage, storage_metadata


def test_storage_signed_urls_and_object_metadata(settings):
    requests = []

    def handler(request: httpx.Request) -> httpx.Response:
        requests.append(request)
        if "/upload/sign/" in request.url.path:
            return httpx.Response(200, json={"url": "/object/upload/sign/property-media/pending/file.png?token=upload"})
        if "/object/sign/" in request.url.path:
            return httpx.Response(200, json={"signedURL": "/object/sign/property-media/final/file.png?token=read"})
        if request.url.path.endswith("/object/list/property-media"):
            return httpx.Response(
                200,
                json=[
                    {
                        "name": "file.png",
                        "id": "storage-object-id",
                        "created_at": "2026-01-01T00:00:00Z",
                        "metadata": {"size": 21, "mimetype": "image/png"},
                    }
                ],
            )
        return httpx.Response(404)

    async def exercise() -> None:
        async with httpx.AsyncClient(transport=httpx.MockTransport(handler)) as client:
            storage = SupabaseStorage(settings, client)
            upload_url = await storage.create_signed_upload_url("pending/file.png")
            read_url = await storage.create_signed_read_url("final/file.png")
            item = await storage.get_object("pending/file.png")
            assert upload_url.startswith("https://example.supabase.co/storage/v1/object/upload/sign/")
            assert read_url.startswith("https://example.supabase.co/storage/v1/object/sign/")
            assert item is not None
            assert storage_metadata(item)[:2] == (21, "image/png")

    asyncio.run(exercise())
    assert all(request.headers["apikey"] == "test-secret-key" for request in requests)
    assert all(request.headers["authorization"] == "Bearer test-secret-key" for request in requests)
