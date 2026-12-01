"""Integration tests: coverage report, container files and artifacts.

Run with ``uv run pytest tests/integration/raw/build_tabs --no-cov``.
"""
# Copyright (c) 2023, Fred Stober
# SPDX-License-Identifier: MIT

import pytest

from pyado import raw
from tests.integration.raw.build_tabs._support import _PREFIX, _suffix


def test_code_coverage_read(
    project_api_call: raw.ApiCall, build: raw.BuildDetails
) -> None:
    """get_code_coverage answers (an empty list when nothing was stored)."""
    summary = raw.get_code_coverage(project_api_call, build.id)
    assert isinstance(summary.coverage_data, list)


def test_container_files(
    org_url: str,
    token: str,
    container_id: int,
) -> None:
    """Upload, list and read back files whose paths contain a space."""
    org_call = raw.ApiCall(session=raw.get_session(pat=token), url=org_url)
    container = raw.get_container_api_call(org_call, container_id)
    folder = f"{_PREFIX}files {_suffix()}"
    text = "héllo wörld\n"
    binary = bytes([0, 0xFF, 0x1F, 0x8B, 0])
    raw.put_container_file(container, f"{folder}/a b.txt", text.encode())
    raw.put_container_file(container, f"{folder}/bin.dat", binary)

    paths = {item.path for item in raw.iter_container_items(container, folder)}
    assert f"{folder}/a b.txt" in paths
    assert raw.get_container_item_text(container, f"{folder}/a b.txt") == text
    assert raw.get_container_item_bytes(container, f"{folder}/bin.dat") == binary
    with pytest.raises(ValueError, match="empty"):
        raw.put_container_file(container, f"{folder}/empty", b"")


def test_publish_coverage_report(
    org_url: str,
    token: str,
    project_api_call: raw.ApiCall,
    container_id: int,
    build: raw.BuildDetails,
) -> None:
    """publish_coverage_report uploads the folder and links the artifact."""
    org_call = raw.ApiCall(session=raw.get_session(pat=token), url=org_url)
    html = b"<html><body><h1>pyado integration report</h1></body></html>"
    artifact = raw.publish_coverage_report(
        org_call,
        project_api_call,
        build.id,
        container_id,
        {"index.html": html, "sub/page.html": b"<html>page</html>"},
    )
    assert artifact.name == f"Code Coverage Report_{build.id}"
    assert artifact.name in {
        a.name
        for a in raw.list_build_artifacts(
            raw.get_build_api_call(project_api_call, build.id)
        )
    }
    container = raw.get_container_api_call(org_call, container_id)
    assert (
        raw.get_container_item_bytes(container, f"{artifact.name}/index.html") == html
    )
    with pytest.raises(ValueError, match=r"index\.html"):
        raw.publish_coverage_report(
            org_call, project_api_call, build.id, container_id, {"x.html": b"x"}
        )


def test_container_artifact_request(
    org_url: str,
    token: str,
    project_api_call: raw.ApiCall,
    container_id: int,
    build: raw.BuildDetails,
) -> None:
    """A folder in the build container is linked as an artifact by hand."""
    org_call = raw.ApiCall(session=raw.get_session(pat=token), url=org_url)
    container = raw.get_container_api_call(org_call, container_id)
    folder = f"{_PREFIX}artifact-{_suffix()}"
    content = b"artifact content"
    raw.put_container_file(container, f"{folder}/data.txt", content)

    assert (
        raw.make_container_artifact_data(container_id, folder)
        == f"#/{container_id}/{folder}"
    )
    request = raw.make_report_artifact_request(
        container_id, folder, size=len(content), browsable=False
    )
    artifact = raw.post_build_artifact(project_api_call, build.id, request)
    assert artifact.name == folder
