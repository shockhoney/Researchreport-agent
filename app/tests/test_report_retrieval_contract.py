from __future__ import annotations

import json
import time
import base64
from io import BytesIO
from zipfile import ZIP_DEFLATED, ZipFile

from sqlalchemy import text

from app.db import get_engine


def wait_for_terminal_status(client, job_id: str, *, timeout_seconds: float = 5.0) -> dict:
    deadline = time.time() + timeout_seconds
    last_body: dict | None = None
    while time.time() < deadline:
        response = client.get(f"/api/jobs/{job_id}/status")
        assert response.status_code == 200
        last_body = response.json()
        if last_body["status"] != "running":
            return last_body
        time.sleep(0.05)

    raise AssertionError(f"Job {job_id} did not reach a terminal state. Last body: {last_body}")


def _create_completed_job(
    client,
    *,
    topic: str,
    goal: str,
    focus_points: list[str],
    output_language: str = "en",
    template_filename: str | None = None,
    template_content_base64: str | None = None,
) -> str:
    payload = {
        "topic": topic,
        "goal": goal,
        "focus_points": focus_points,
        "output_language": output_language,
    }
    if template_filename and template_content_base64:
        payload["template_filename"] = template_filename
        payload["template_content_base64"] = template_content_base64
    response = client.post(
        "/api/jobs",
        json=payload,
    )
    assert response.status_code == 201
    job_id = response.json()["job_id"]
    wait_for_terminal_status(client, job_id)
    return job_id


def _build_template_docx_bytes() -> bytes:
    document_xml = """<?xml version="1.0" encoding="UTF-8" standalone="yes"?>
<w:document xmlns:w="http://schemas.openxmlformats.org/wordprocessingml/2006/main">
  <w:body>
    <w:p><w:r><w:t>Company Research Template</w:t></w:r></w:p>
    <w:p><w:r><w:t>{{report_title}}</w:t></w:r></w:p>
    <w:p><w:r><w:t>{{research_report}}</w:t></w:r></w:p>
    <w:sectPr><w:pgSz w:w="12240" w:h="15840"/></w:sectPr>
  </w:body>
</w:document>"""
    buffer = BytesIO()
    with ZipFile(buffer, "w", ZIP_DEFLATED) as archive:
        archive.writestr("[Content_Types].xml", """<?xml version="1.0" encoding="UTF-8" standalone="yes"?>
<Types xmlns="http://schemas.openxmlformats.org/package/2006/content-types">
  <Default Extension="rels" ContentType="application/vnd.openxmlformats-package.relationships+xml"/>
  <Default Extension="xml" ContentType="application/xml"/>
  <Override PartName="/word/document.xml" ContentType="application/vnd.openxmlformats-officedocument.wordprocessingml.document.main+xml"/>
</Types>""")
        archive.writestr("_rels/.rels", """<?xml version="1.0" encoding="UTF-8" standalone="yes"?>
<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships">
  <Relationship Id="rId1" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/officeDocument" Target="word/document.xml"/>
</Relationships>""")
        archive.writestr("word/document.xml", document_xml)
        archive.writestr("word/_rels/document.xml.rels", """<?xml version="1.0" encoding="UTF-8" standalone="yes"?>
<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships"/>""")
    return buffer.getvalue()


def _build_style_only_template_docx_bytes() -> bytes:
    document_xml = """<?xml version="1.0" encoding="UTF-8" standalone="yes"?>
<w:document xmlns:w="http://schemas.openxmlformats.org/wordprocessingml/2006/main">
  <w:body>
    <w:p><w:r><w:t>Company Blank Template</w:t></w:r></w:p>
    <w:p><w:r><w:t>Executive research report style guide</w:t></w:r></w:p>
    <w:sectPr><w:pgSz w:w="12240" w:h="15840"/></w:sectPr>
  </w:body>
</w:document>"""
    styles_xml = """<?xml version="1.0" encoding="UTF-8" standalone="yes"?>
<w:styles xmlns:w="http://schemas.openxmlformats.org/wordprocessingml/2006/main">
  <w:style w:type="paragraph" w:styleId="Normal"><w:name w:val="Normal"/></w:style>
  <w:style w:type="paragraph" w:styleId="Title"><w:name w:val="Title"/></w:style>
  <w:style w:type="paragraph" w:styleId="Heading1"><w:name w:val="Heading 1"/></w:style>
  <w:style w:type="paragraph" w:styleId="Heading2"><w:name w:val="Heading 2"/></w:style>
  <w:style w:type="paragraph" w:styleId="Heading3"><w:name w:val="Heading 3"/></w:style>
  <w:style w:type="paragraph" w:styleId="ListParagraph"><w:name w:val="List Paragraph"/></w:style>
</w:styles>"""
    buffer = BytesIO()
    with ZipFile(buffer, "w", ZIP_DEFLATED) as archive:
        archive.writestr("[Content_Types].xml", """<?xml version="1.0" encoding="UTF-8" standalone="yes"?>
<Types xmlns="http://schemas.openxmlformats.org/package/2006/content-types">
  <Default Extension="rels" ContentType="application/vnd.openxmlformats-package.relationships+xml"/>
  <Default Extension="xml" ContentType="application/xml"/>
  <Override PartName="/word/document.xml" ContentType="application/vnd.openxmlformats-officedocument.wordprocessingml.document.main+xml"/>
  <Override PartName="/word/styles.xml" ContentType="application/vnd.openxmlformats-officedocument.wordprocessingml.styles+xml"/>
</Types>""")
        archive.writestr("_rels/.rels", """<?xml version="1.0" encoding="UTF-8" standalone="yes"?>
<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships">
  <Relationship Id="rId1" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/officeDocument" Target="word/document.xml"/>
</Relationships>""")
        archive.writestr("word/document.xml", document_xml)
        archive.writestr("word/styles.xml", styles_xml)
        archive.writestr("word/_rels/document.xml.rels", """<?xml version="1.0" encoding="UTF-8" standalone="yes"?>
<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships">
  <Relationship Id="rIdStyles" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/styles" Target="styles.xml"/>
</Relationships>""")
    return buffer.getvalue()


def _build_format_requirements_docx_bytes() -> bytes:
    document_xml = """<?xml version="1.0" encoding="UTF-8" standalone="yes"?>
<w:document xmlns:w="http://schemas.openxmlformats.org/wordprocessingml/2006/main">
  <w:body>
    <w:p><w:r><w:t>1. Board decision memo</w:t></w:r></w:p>
    <w:p><w:r><w:t>2. Market sizing requirements</w:t></w:r></w:p>
    <w:p><w:r><w:t>3. Recommendations and next steps</w:t></w:r></w:p>
    <w:p><w:r><w:t>4. References</w:t></w:r></w:p>
    <w:sectPr><w:pgSz w:w="12240" w:h="15840"/></w:sectPr>
  </w:body>
</w:document>"""
    buffer = BytesIO()
    with ZipFile(buffer, "w", ZIP_DEFLATED) as archive:
        archive.writestr("[Content_Types].xml", """<?xml version="1.0" encoding="UTF-8" standalone="yes"?>
<Types xmlns="http://schemas.openxmlformats.org/package/2006/content-types">
  <Default Extension="rels" ContentType="application/vnd.openxmlformats-package.relationships+xml"/>
  <Default Extension="xml" ContentType="application/xml"/>
  <Override PartName="/word/document.xml" ContentType="application/vnd.openxmlformats-officedocument.wordprocessingml.document.main+xml"/>
</Types>""")
        archive.writestr("_rels/.rels", """<?xml version="1.0" encoding="UTF-8" standalone="yes"?>
<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships">
  <Relationship Id="rId1" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/officeDocument" Target="word/document.xml"/>
</Relationships>""")
        archive.writestr("word/document.xml", document_xml)
        archive.writestr("word/_rels/document.xml.rels", """<?xml version="1.0" encoding="UTF-8" standalone="yes"?>
<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships"/>""")
    return buffer.getvalue()


def _extract_report_body(payload: dict) -> dict:
    nested_report = payload.get("report")
    if isinstance(nested_report, dict):
        return nested_report
    return payload


def _extract_markdown(payload: dict) -> str:
    report_body = _extract_report_body(payload)
    markdown = (
        payload.get("markdown_content")
        or payload.get("content_md")
        or report_body.get("markdown_content")
        or report_body.get("content_md")
    )
    assert isinstance(markdown, str)
    return markdown


def _extract_job_id(payload: dict) -> str:
    report_body = _extract_report_body(payload)
    job_id = payload.get("job_id") or report_body.get("job_id")
    assert isinstance(job_id, str)
    return job_id


def _extract_citation_map(payload: dict) -> list[dict]:
    report_body = _extract_report_body(payload)
    citation_map = report_body.get("citation_map")
    assert isinstance(citation_map, list)
    return citation_map


def test_report_retrieval_returns_metadata_and_markdown_without_llm_provider(client):
    job_id = _create_completed_job(
        client,
        topic="AI market research",
        goal="Build a research-ready market snapshot for the team",
        focus_points=["market size", "competitors", "risks"],
    )

    response = client.get(f"/api/jobs/{job_id}/report")

    assert response.status_code == 200
    body = response.json()
    report_body = _extract_report_body(body)
    markdown = _extract_markdown(body)

    assert _extract_job_id(body) == job_id
    assert report_body.get("id")
    assert report_body.get("title")
    assert report_body.get("status") in {"outline_ready", "draft_ready", "ready"}
    assert markdown.strip()
    assert markdown.startswith("# ")
    assert "AI market research" in markdown
    assert "##" in markdown
    assert any(keyword in markdown for keyword in ("Search coverage", "Market research framework coverage"))
    assert "## Sources" not in markdown
    assert "## References" not in markdown
    assert "Market research framework coverage" in markdown
    assert "TAM / SAM / SOM" in markdown
    assert "Porter's Five Forces" in markdown

    citation_map = _extract_citation_map(body)
    assert citation_map
    first_entry = citation_map[0]
    assert "section" in first_entry
    assert isinstance(first_entry.get("evidence_items"), list)
    assert first_entry["evidence_items"]

    first_evidence = first_entry["evidence_items"][0]
    assert first_evidence["label"].startswith("S")
    assert first_evidence["source_id"]
    assert first_evidence["source_title"]
    assert first_evidence["source_url"].startswith("https://")
    assert first_evidence["source_domain"]
    assert first_evidence["search_query"]
    assert first_evidence["snippet"]
    assert any(token in first_evidence["snippet"] for token in ("Snippet for", "Readable content extracted"))


def test_report_retrieval_is_deterministic_when_llm_provider_is_not_configured(client):
    first_job_id = _create_completed_job(
        client,
        topic="Fintech payments",
        goal="Prepare a repeatable market snapshot for interview prep",
        focus_points=["market size", "competition", "regulation"],
    )
    second_job_id = _create_completed_job(
        client,
        topic="Fintech payments",
        goal="Prepare a repeatable market snapshot for interview prep",
        focus_points=["market size", "competition", "regulation"],
    )

    first_response = client.get(f"/api/jobs/{first_job_id}/report")
    second_response = client.get(f"/api/jobs/{second_job_id}/report")

    assert first_response.status_code == 200
    assert second_response.status_code == 200

    first_markdown = _extract_markdown(first_response.json())
    second_markdown = _extract_markdown(second_response.json())

    assert first_markdown == second_markdown


def test_report_retrieval_returns_404_for_missing_job_or_missing_report(client, settings):
    missing_job_response = client.get("/api/jobs/does-not-exist/report")
    assert missing_job_response.status_code == 404

    job_id = _create_completed_job(
        client,
        topic="Healthcare AI",
        goal="Prepare a focused market snapshot for interviews",
        focus_points=["market size", "buyer type"],
    )

    engine = get_engine(settings.resolved_database_url)
    with engine.begin() as connection:
        connection.execute(text("DELETE FROM reports WHERE job_id = :job_id"), {"job_id": job_id})

    missing_report_response = client.get(f"/api/jobs/{job_id}/report")
    assert missing_report_response.status_code == 404


def test_report_retrieval_normalizes_legacy_citation_map_entries(client, settings):
    job_id = _create_completed_job(
        client,
        topic="Legacy citation map",
        goal="Verify old citation payloads still serialize through the report API",
        focus_points=["backward compatibility", "traceability"],
    )

    legacy_citation_map = [
        {
            "section": "Executive summary",
            "source_ids": ["legacy-source-1"],
            "source_urls": ["https://legacy.example.com/summary"],
            "source_titles": ["Legacy summary source"],
        }
    ]

    engine = get_engine(settings.resolved_database_url)
    with engine.begin() as connection:
        connection.execute(
            text("UPDATE reports SET citation_map = :citation_map WHERE job_id = :job_id"),
            {"job_id": job_id, "citation_map": json.dumps(legacy_citation_map)},
        )

    response = client.get(f"/api/jobs/{job_id}/report")

    assert response.status_code == 200
    body = response.json()
    citation_map = _extract_citation_map(body)
    assert len(citation_map) == 1
    assert citation_map[0]["section"] == "Executive summary"
    assert citation_map[0]["evidence_items"] == [
        {
            "label": "S1",
            "source_id": "legacy-source-1",
            "source_title": "Legacy summary source",
            "source_url": "https://legacy.example.com/summary",
            "source_domain": None,
            "search_query": None,
            "snippet": None,
        }
    ]


def test_report_markdown_download_returns_attachment_headers_and_markdown(client):
    job_id = _create_completed_job(
        client,
        topic="Markdown export",
        goal="Verify the downloadable markdown contract",
        focus_points=["export", "attachments"],
    )

    response = client.get(f"/api/jobs/{job_id}/report.md")

    assert response.status_code == 200
    assert response.headers["content-type"].startswith("text/markdown")
    assert response.headers["content-disposition"].startswith("attachment;")
    assert response.headers["content-disposition"].endswith('.md"')
    assert response.text.strip()
    assert response.text.startswith("# ")
    assert "Markdown export" in response.text


def test_report_docx_download_returns_openable_word_package(client):
    job_id = _create_completed_job(
        client,
        topic="Word export",
        goal="Verify the downloadable Word document contract",
        focus_points=["export", "citations"],
    )

    response = client.get(f"/api/jobs/{job_id}/report.docx")

    assert response.status_code == 200
    assert response.headers["content-type"].startswith(
        "application/vnd.openxmlformats-officedocument.wordprocessingml.document"
    )
    assert response.headers["content-disposition"].startswith("attachment;")
    assert response.headers["content-disposition"].endswith('.docx"')

    with ZipFile(BytesIO(response.content)) as archive:
        names = set(archive.namelist())
        assert "[Content_Types].xml" in names
        assert "word/document.xml" in names
        document_xml = archive.read("word/document.xml").decode("utf-8")

    assert "Word export" in document_xml
    assert "Sources and Citation Map" not in document_xml


def test_report_docx_download_fills_uploaded_word_template(client):
    template_bytes = _build_template_docx_bytes()
    job_id = _create_completed_job(
        client,
        topic="Templated Word export",
        goal="Verify reports can be filled into an uploaded Word template",
        focus_points=["template", "export"],
        template_filename="leadership-template.docx",
        template_content_base64=base64.b64encode(template_bytes).decode("ascii"),
    )

    detail_response = client.get(f"/api/jobs/{job_id}")
    assert detail_response.status_code == 200
    assert detail_response.json()["template_filename"] == "leadership-template.docx"
    assert detail_response.json()["template_type"] == "docx"

    response = client.get(f"/api/jobs/{job_id}/report.docx")

    assert response.status_code == 200
    with ZipFile(BytesIO(response.content)) as archive:
        document_xml = archive.read("word/document.xml").decode("utf-8")

    assert "Company Research Template" in document_xml
    assert "{{research_report}}" not in document_xml
    assert "Templated Word export" in document_xml
    assert "Sources and Citation Map" not in document_xml


def test_report_docx_post_fills_export_time_word_template(client):
    template_bytes = _build_template_docx_bytes()
    job_id = _create_completed_job(
        client,
        topic="Export-time Word template",
        goal="Verify users can choose a template only when exporting",
        focus_points=["template", "export"],
    )

    response = client.post(
        f"/api/jobs/{job_id}/report.docx",
        json={
            "template_filename": "final-export-template.docx",
            "template_content_base64": base64.b64encode(template_bytes).decode("ascii"),
        },
    )

    assert response.status_code == 200
    assert response.headers["content-type"].startswith(
        "application/vnd.openxmlformats-officedocument.wordprocessingml.document"
    )
    with ZipFile(BytesIO(response.content)) as archive:
        document_xml = archive.read("word/document.xml").decode("utf-8")

    assert "Company Research Template" in document_xml
    assert "{{research_report}}" not in document_xml
    assert "Export-time Word template" in document_xml
    assert "Sources and Citation Map" not in document_xml


def test_report_docx_post_applies_style_only_word_template_without_placeholders(client):
    template_bytes = _build_style_only_template_docx_bytes()
    job_id = _create_completed_job(
        client,
        topic="Style-only Word template",
        goal="Verify exported reports inherit a Word template style even without placeholders",
        focus_points=["template style", "export"],
    )

    response = client.post(
        f"/api/jobs/{job_id}/report.docx",
        json={
            "template_filename": "style-only-template.docx",
            "template_content_base64": base64.b64encode(template_bytes).decode("ascii"),
        },
    )

    assert response.status_code == 200
    with ZipFile(BytesIO(response.content)) as archive:
        document_xml = archive.read("word/document.xml").decode("utf-8")

    assert "Company Blank Template" not in document_xml
    assert "Executive research report style guide" not in document_xml
    assert "Style-only Word template" in document_xml
    assert '<w:pStyle w:val="Heading1"' in document_xml
    assert '<w:pStyle w:val="ListParagraph"' in document_xml


def test_report_draft_uses_job_template_format_requirements(client):
    template_text = "\n".join(
        [
            "1. Board decision memo",
            "2. Market sizing requirements",
            "3. Recommendations and next steps",
            "4. References",
        ]
    )
    job_id = _create_completed_job(
        client,
        topic="Template-aware report drafting",
        goal="Verify the writer uses uploaded format requirements while drafting",
        focus_points=["format requirements", "source grounding"],
        template_filename="format-requirements.txt",
        template_content_base64=base64.b64encode(template_text.encode("utf-8")).decode("ascii"),
    )

    response = client.get(f"/api/jobs/{job_id}/report")

    assert response.status_code == 200
    markdown = _extract_markdown(response.json())
    assert "## Board decision memo" in markdown
    assert "## Market sizing requirements" in markdown
    assert "## Recommendations and next steps" in markdown
    assert "## References" not in markdown
    assert "Uploaded template / format requirements" not in markdown
    assert "Template file:" not in markdown


def test_report_docx_post_restructures_export_from_uploaded_word_requirements(client):
    template_bytes = _build_format_requirements_docx_bytes()
    job_id = _create_completed_job(
        client,
        topic="Export-time format requirements",
        goal="Verify final Word export rewrites the report around uploaded Word requirements",
        focus_points=["format requirements", "docx export"],
    )

    response = client.post(
        f"/api/jobs/{job_id}/report.docx",
        json={
            "template_filename": "board-format-requirements.docx",
            "template_content_base64": base64.b64encode(template_bytes).decode("ascii"),
        },
    )

    assert response.status_code == 200
    with ZipFile(BytesIO(response.content)) as archive:
        document_xml = archive.read("word/document.xml").decode("utf-8")

    assert "Board decision memo" in document_xml
    assert "Market sizing requirements" in document_xml
    assert "Recommendations and next steps" in document_xml
    assert "Export-time format requirements" in document_xml
    assert "Uploaded template / format requirements" not in document_xml
    assert "Template file:" not in document_xml


def test_report_docx_post_uses_text_template_without_exporting_template_notes(client):
    template_text = "\n".join(
        [
            "1. Decision memo",
            "2. Market proof points",
            "3. Action plan",
        ]
    )
    job_id = _create_completed_job(
        client,
        topic="Text template export",
        goal="Verify text format requirements do not appear as report appendix",
        focus_points=["template requirements", "docx export"],
    )

    response = client.post(
        f"/api/jobs/{job_id}/report.docx",
        json={
            "template_filename": "format-requirements.txt",
            "template_content_base64": base64.b64encode(template_text.encode("utf-8")).decode("ascii"),
        },
    )

    assert response.status_code == 200
    with ZipFile(BytesIO(response.content)) as archive:
        document_xml = archive.read("word/document.xml").decode("utf-8")

    assert "Decision memo" in document_xml
    assert "Market proof points" in document_xml
    assert "Text template export" in document_xml
    assert "模板/格式要求" not in document_xml
    assert "Template / Format Requirements" not in document_xml
    assert "Template file:" not in document_xml


def test_markdown_export_downloads_report_with_attachment_headers(client):
    job_id = _create_completed_job(
        client,
        topic="Cloud security",
        goal="Prepare a concise security market snapshot",
        focus_points=["market drivers", "competition"],
    )

    response = client.get(f"/api/jobs/{job_id}/report.md")

    assert response.status_code == 200
    assert response.headers["content-type"].startswith("text/markdown")
    assert "attachment;" in response.headers["content-disposition"]
    assert response.headers["content-disposition"].endswith('.md"')
    assert response.text.startswith("# ")
    assert "## Sources" not in response.text
    assert "## References" not in response.text


def test_markdown_export_returns_404_for_missing_job_or_missing_report(client, settings):
    missing_job_response = client.get("/api/jobs/does-not-exist/report.md")
    assert missing_job_response.status_code == 404
    missing_docx_job_response = client.get("/api/jobs/does-not-exist/report.docx")
    assert missing_docx_job_response.status_code == 404

    job_id = _create_completed_job(
        client,
        topic="Healthcare AI",
        goal="Prepare a focused market snapshot for interviews",
        focus_points=["market size", "buyer type"],
    )

    engine = get_engine(settings.resolved_database_url)
    with engine.begin() as connection:
        connection.execute(text("DELETE FROM reports WHERE job_id = :job_id"), {"job_id": job_id})

    missing_report_response = client.get(f"/api/jobs/{job_id}/report.md")
    assert missing_report_response.status_code == 404
    missing_docx_report_response = client.get(f"/api/jobs/{job_id}/report.docx")
    assert missing_docx_report_response.status_code == 404
