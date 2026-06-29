"""
Unit tests for resumable chunked upload API endpoints
"""
import hashlib
import io
import pytest
from fastapi.testclient import TestClient
from backend.main import app
from backend.api.db import get_db_connection

client = TestClient(app)

def test_chunked_upload_workflow():
    # Ensure SQLite tables are initialized
    from backend.api.db import init_db
    init_db()

    # 1. Initiate chunked upload
    init_payload = {
        "user_id": "test-user-uuid",
        "filename": "test_chunked_upload.pdf",
        "file_size": 3000
    }
    
    response = client.post("/upload/initiate", json=init_payload)
    assert response.status_code == 200
    data = response.json()
    assert "document_id" in data
    document_id = data["document_id"]
    
    # 2. Upload chunk parts
    chunk1 = b"Hello, this is part 1 of a chunked PDF file upload."
    chunk2 = b" And this is part 2, which contains more binary content."
    chunk3 = b" Finally, this is part 3 that concludes the resumable upload test."
    
    chunks = [chunk1, chunk2, chunk3]
    
    for index, chunk in enumerate(chunks):
        md5_hash = hashlib.md5(chunk).hexdigest()
        
        # Prepare files and form data
        files = {
            "file": ("part.bin", io.BytesIO(chunk), "application/octet-stream")
        }
        form_data = {
            "document_id": document_id,
            "chunk_index": index,
            "chunk_hash": md5_hash
        }
        
        chunk_response = client.post("/upload/chunk", data=form_data, files=files)
        assert chunk_response.status_code == 200
        assert chunk_response.json()["status"] == "success"
        
    # 3. Assemble chunks
    # Combine chunks locally to calculate total MD5 hash
    assembled_bytes = chunk1 + chunk2 + chunk3
    expected_hash = hashlib.md5(assembled_bytes).hexdigest()
    
    assemble_payload = {
        "document_id": document_id,
        "expected_hash": expected_hash
    }
    
    assemble_response = client.post("/upload/assemble", json=assemble_payload)
    assert assemble_response.status_code == 200
    assemble_data = assemble_response.json()
    assert assemble_data["status"] == "success"
    assert "document_id" in assemble_data
    
    # 4. Verify SQLite record reflects successful assembly and physical file exists
    import os
    with get_db_connection() as conn:
        doc = conn.execute("SELECT * FROM documents WHERE id = ?", (document_id,)).fetchone()
        assert doc is not None
        assert os.path.exists(doc["file_path"])
        assert doc["md5_hash"] == expected_hash
        assert doc["status"] in ("ASSEMBLED", "PROCESSING", "COMPLETED", "FAILED")
        assert doc["md5_hash"] == expected_hash


def test_gzipped_upload_workflow():
    import gzip
    
    # 1. Initiate chunked upload
    init_payload = {
        "user_id": "test-user-uuid",
        "filename": "test_gzipped_upload.pdf.gz",
        "file_size": 5000
    }
    
    response = client.post("/upload/initiate", json=init_payload)
    assert response.status_code == 200
    document_id = response.json()["document_id"]
    
    # 2. Compress payload text locally using gzip
    raw_text = b"This is a raw text payload that will be compressed using standard GZIP before multi-part upload."
    gzipped_data = gzip.compress(raw_text)
    
    # Split gzipped bytes into 2 parts
    mid = len(gzipped_data) // 2
    part1 = gzipped_data[:mid]
    part2 = gzipped_data[mid:]
    
    parts = [part1, part2]
    
    for index, part in enumerate(parts):
        md5_hash = hashlib.md5(part).hexdigest()
        
        files = {
            "file": ("part.bin.gz", io.BytesIO(part), "application/octet-stream")
        }
        form_data = {
            "document_id": document_id,
            "chunk_index": index,
            "chunk_hash": md5_hash
        }
        
        chunk_response = client.post("/upload/chunk", data=form_data, files=files)
        assert chunk_response.status_code == 200
        
    # 3. Assemble chunks
    # Note: compiled MD5 hash submitted must match the merged gzipped data on disk
    expected_hash = hashlib.md5(gzipped_data).hexdigest()
    
    assemble_payload = {
        "document_id": document_id,
        "expected_hash": expected_hash
    }
    
    assemble_response = client.post("/upload/assemble", json=assemble_payload)
    assert assemble_response.status_code == 200
    
    # 4. Verify that the file on disk was transparently decompressed back to raw text
    import os
    with get_db_connection() as conn:
        doc = conn.execute("SELECT * FROM documents WHERE id = ?", (document_id,)).fetchone()
        assert doc is not None
        file_path = doc["file_path"]
        assert os.path.exists(file_path)
        
        # Read the file on disk. It should match the original RAW uncompressed text!
        with open(file_path, "rb") as f:
            disk_content = f.read()
        assert disk_content == raw_text

