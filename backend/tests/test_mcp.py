import asyncio
import sys

from mcp import ClientSession, StdioServerParameters
from mcp.client.stdio import stdio_client


def test_official_mcp_stdio_client():
    async def exercise():
        settings = StdioServerParameters(
            command=sys.executable,
            args=["-m", "app.mcp_server"],
            env={"COMPLIANCEIQ_MCP_ROLE": "employee"},
        )
        async with (
            stdio_client(settings) as (reader, writer),
            ClientSession(reader, writer) as session,
        ):
            await session.initialize()
            tools = await session.list_tools()
            assert len(tools.tools) == 10
            assert all(tool.inputSchema for tool in tools.tools)
            assert all(tool.outputSchema for tool in tools.tools)
            response = await session.call_tool("list_compliance_controls", {})
            assert not response.isError
            assert len(response.structuredContent["data"]) >= 10
            response = await session.call_tool(
                "get_document_metadata", {"document_id": "privileged-access-register"}
            )
            assert response.structuredContent["error"]["code"] == "NOT_FOUND"
            response = await session.call_tool(
                "retrieve_policy_evidence", {"query": "Who approves high-risk vendors?"}
            )
            assert not response.isError
            citations = response.structuredContent["data"]["citations"]
            assert any(item["document_id"] == "vendor-onboarding" for item in citations)
            for name, arguments in [
                ("search_enterprise_documents", {"query": "customer data retention"}),
                ("get_active_policy_version", {"policy_key": "access-management"}),
                ("assess_control_evidence", {"control_id": "CTL-BKP-01"}),
                ("detect_policy_conflicts", {}),
                ("list_compliance_findings", {}),
                ("generate_evidence_checklist", {}),
            ]:
                response = await session.call_tool(name, arguments)
                assert not response.isError, (name, response)
                assert response.structuredContent["data"]
            response = await session.call_tool(
                "create_review_request",
                {
                    "finding_id": "example",
                    "reason": "Review the source evidence.",
                },
            )
            assert response.structuredContent["error"]["code"] == "FORBIDDEN"
            response = await session.call_tool(
                "search_enterprise_documents",
                {
                    "query": "data retention",
                    "top_k": 99,
                },
            )
            assert response.isError

    asyncio.run(asyncio.wait_for(exercise(), timeout=45))


def test_mcp_authorized_review_request_is_idempotent():
    async def exercise():
        settings = StdioServerParameters(
            command=sys.executable,
            args=["-m", "app.mcp_server"],
            env={"COMPLIANCEIQ_MCP_ROLE": "compliance"},
        )
        async with (
            stdio_client(settings) as (reader, writer),
            ClientSession(reader, writer) as session,
        ):
            await session.initialize()
            result = await session.call_tool("list_compliance_findings", {})
            first = result.structuredContent["data"][0]
            arguments = {
                "finding_id": first["id"],
                "reason": "Review supporting evidence.",
            }
            created = await session.call_tool("create_review_request", arguments)
            retried = await session.call_tool("create_review_request", arguments)
            assert not created.isError
            assert not retried.isError
            assert created.structuredContent == retried.structuredContent
            assert created.structuredContent["data"]["status"] == "Open"
            assert created.structuredContent["data"]["finding_id"] == first["id"]

    asyncio.run(asyncio.wait_for(exercise(), timeout=45))
