from email import message_from_bytes

from bloodhound_f14.multipart import multipart_request


def test_request_is_valid_multipart():
    files = [("a.html", b"<p>1</p>\r\n", "text/html"), ("b.bin", b"\x00\xff", "application/x-b")]
    request = multipart_request("http://api/documents", "files", files)
    assert request.get_method() == "POST" and request.full_url == "http://api/documents"

    # parsed by the standard library's MIME parser, independent of our own code
    header = f"Content-Type: {request.headers['Content-type']}\r\n\r\n".encode()
    parts = message_from_bytes(header + request.data).get_payload()
    assert [p.get_filename() for p in parts] == ["a.html", "b.bin"]
    assert [p.get_param("name", header="content-disposition") for p in parts] == ["files"] * 2
    assert [p.get_content_type() for p in parts] == ["text/html", "application/x-b"]
    assert (
        b"\r\n\r\n<p>1</p>\r\n\r\n--" in request.data and b"\r\n\r\n\x00\xff\r\n--" in request.data
    )
